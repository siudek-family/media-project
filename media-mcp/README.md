# Media MCP server

This folder (`media-mcp/`) holds the media MCP server: the `media_server` package, its tests, OpenSpec artifacts and the container image. The project exposes media-library operations exclusively through local MCP servers; the media server reads and changes files only inside explicitly configured roots.

## Media MCP server

The current server provides tools to:

- list configured root identifiers, file metadata, and individual file details;
- calculate SHA-256 checksums;
- create per-file JSON inventory records in a separate catalog directory;
- rename files and move them between existing directories in the same root;
- inspect automatic persistent-index status and recursive, paginated metadata.

It does not read arbitrary file contents, delete or copy files, follow symbolic links/reparse points, create destination directories for move operations, or overwrite files. Directories containing `no_media.json` are excluded from inventory generation. Existing catalog records are preserved and reported as skipped. Rename and move tools execute immediately after validation; they do not have a separate confirmation step.

### Configure and start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
   make its `uv` command available to VS Code. Check it with `uv --version`.
   `uv` uses a compatible Python 3.10+ interpreter, downloading one if needed.
2. Edit `media_server/config.json`, adding only trusted, absolute media
   directories and an existing catalog directory, for example:

   ```json
   {
     "media_roots": {
       "family": "/mnt/media/Family"
     },
     "catalog_root": "/mnt/media/catalog"
   }
   ```

   The server validates at startup that every configured path is absolute,
   exists, and is a directory. It exits with an error if a directory is
   missing or if the catalog overlaps a media root. Create the catalog
   directory before starting the server.
3. Grant the Windows account running VS Code only the filesystem permissions
   required for the configured media and catalog directories. Application
   path validation is not a replacement for operating-system ACL isolation.
4. Start/restart `media-files` in VS Code. `.vscode/mcp.json` invokes
   `uv run --locked media-mcp` with `media-mcp/` as the working directory. `uv`
   creates `.venv` if missing, synchronizes the local package and its runtime
   dependencies from `uv.lock`, then starts the server over stdio. No manual
   environment setup or `pip` command is needed for normal use.

### Dev container: two containers

The dev container (`../.devcontainer/`) runs as two Docker Compose services so that
the AI tools in the workspace cannot read the media library directly:

- `dev` runs VS Code, Claude Code and Copilot CLI. It does **not** mount
  `/mnt/media`.
- `media-mcp` is the only container that mounts the library. It runs
  this server from an image built from `media-mcp/Dockerfile` (build context: this folder),
  with `MEDIA_MCP_TRANSPORT=streamable-http`, and serves
  `http://media-mcp:8000/mcp` on the internal compose network only.
  The repository-root `.mcp.json` points Claude Code at that URL.

The server code is copied into the `media-mcp` image when it is built, so code
changes made in `dev` take effect only after you rebuild that container. Review
changes to `media_server/` before rebuilding. The index database lives in the
`media_project-media-index` volume.

Outside the container, `uv run --locked media-mcp` still serves over stdio.
`MEDIA_MCP_TRANSPORT` (`stdio` or `streamable-http`), `MEDIA_MCP_HOST`,
`MEDIA_MCP_PORT` and `MEDIA_MCP_ALLOWED_HOSTS` (comma-separated `Host` header
patterns such as `media-mcp:*`, in addition to localhost) configure the HTTP transport.

The environment is checked on every start; synchronized packages are reused
without requesting upgrades. Installation may require internet access and makes
the first start slower. `uv` writes setup output to stderr so stdout remains
reserved for MCP messages. If setup fails or the lockfile is out of date, `uv`
reports the error and does not start the server. Only runtime dependencies are installed;
test dependencies remain a separate development step. The server uses the MCP
Python SDK 2.x (`MCPServer`) and is restricted to `mcp>=2.3,<3`. It reports the
`media-mcp` package version from `pyproject.toml` as its MCP `serverInfo.version`.
The index is started once per process and shared by every client session, and
synchronous tools run on SDK worker threads, so a long checksum does not block
other clients. Media errors (invalid paths, indexing failures) reach the client
as tool errors with their message; other failures are reported without details.

### Persistent index configuration

Existing two-key configurations remain valid. The optional `index` object
accepts only `database_path` and `reconcile_interval_seconds`:

```json
"index": {
  "database_path": "/var/lib/media-files/index/index.sqlite3",
  "reconcile_interval_seconds": 60
}
```

Insert this object alongside `media_roots` and `catalog_root`. Omitted settings
default to `.media-index/index.sqlite3` beside the configuration file and a
60-second delay **after** each reconciliation cycle. The interval must be a
positive finite number, not a boolean; scan time adds to change-detection latency.
An explicit database path must be absolute. Its dedicated directory must be
separate from media roots and the JSON catalog; links/reparse points and invalid
existing destinations are rejected. Only the dedicated state directory may be
created automatically, never missing media or catalog directories.

Keep state on writable **local** storage. If the configuration lives on a share
or in an unwritable directory, supply an absolute local override. The default
`.media-index/` directory is ignored by Git.

Committed metadata survives shutdown and process termination. Restart restores
all currently bound roots in bounded batches into memory before reconciliation.
Removed roots and identifiers rebound to another directory do not expose former
records. Restored data is unverified; the last successful reconciliation time is
historical and does not prove current filesystem availability.

Only one server may own a database at a time. A session-exclusive SQLite
`.owner` sidecar lock has a bounded acquisition timeout and remains held across
data commits. Separate instances require separate dedicated databases. Do not
remove or replace ownership/state files while a server is running.

An open failure is a startup error: the storage details go to stderr and the
process exits non-zero (over HTTP, uvicorn reports "Application startup failed").
Later loading/writing failures are visible
as index errors and logged to stderr; committed memory is not replaced with a
false empty/complete result. Recoverable failures are retried. Corrupt,
unrecognized, or unsupported storage is **never reset automatically**: stop the
server, preserve the state, and recover from a trusted backup or resolve the
reported storage problem before restarting.

Discovery starts automatically after persisted loading, outside MCP request
handling. Eligible regular files include extensionless and arbitrary-extension
files. No background checksums, content reads, or JSON inventory writes occur.
`no_media.json` excludes its directory and descendants; links/reparse points are
never followed. Files become visible in committed batches during discovery.

Periodic polling provides **eventual consistency**, not a live filesystem
snapshot or a fixed freshness bound. Successful passes reflect stable external
creates, edits, deletions, moves, directory renames, and marker changes. Paths
are the identifiers: there are no native notifications, stable file identities,
or operation-history guarantees.

One inaccessible, rejected, or disappearing path makes coverage degraded for
its root. Observed additions/updates still publish, but unseen records are
pruned only after a completely successful, uncancelled pass of that root.
Previously indexed records therefore remain during incomplete observations.
Unavailable roots retry independently without preventing other roots from
reconciling. Status retains historical freshness times and explicitly reports
current progress and failed coverage.

Rename/move success now waits for a committed index update: the source disappears
and an eligible destination is indexed before the unchanged destination-path
result is returned. Moves into marked subtrees remove the source without
indexing the destination; moves out add it. Older overlapping loading/scan
results cannot reverse an acknowledged update.

If the filesystem changes but index metadata/persistence fails, the tool raises
an explicit error beginning **"Filesystem operation succeeded but indexing
failed"**. The file remains at its actual destination, the index reports failure,
and reconciliation retries indexing. **Do not blindly retry the filesystem
operation**: inspect the destination and index status instead. The server never
repeats or reverses the filesystem mutation automatically. Failed filesystem
validation performs no successful index mutation.

### Index MCP tools

`get_media_index_status(root_id)` returns a JSON object containing `root_id`,
`record_count`, `revision`, `state`, `verified`,
`last_successful_reconciliation_at` (UTC timestamp or `null`), and `errors`.
Errors contain `root_id`, `relative_path`, `code`, and `message`; public
diagnostics never contain configured absolute directories or database filenames.

| State | Meaning |
| --- | --- |
| `loading` | Persisted records are being restored; the visible count may be partial. |
| `scanning` | Initial discovery or another full observation is in progress. |
| `ready` | Loading and the latest full observation succeeded in this process. |
| `degraded` | Filesystem coverage was incomplete; prior records are retained. |
| `error` | Loading, persistence, a mutation update, or the worker failed. |

`verified` is true only after complete loading and a successful latest full
observation in this process, never a real-time guarantee. Restart resets it to
false even when a historical successful timestamp exists. Persistence errors
remain visible during recovery until a successful reconciliation clears them.

`list_indexed_media_files(root_id, offset=0, limit=100)` returns the same status
fields plus `records`, `offset`, `limit`, and `total_count`. Each record contains
`filename`, POSIX-form `relative_path`, `size_bytes`, and UTC `modified_at`.
For example, a ready one-record page looks like:

```json
{
  "root_id": "family",
  "record_count": 1,
  "revision": 1,
  "state": "ready",
  "verified": true,
  "last_successful_reconciliation_at": "2026-01-01T00:00:00+00:00",
  "errors": [],
  "offset": 0,
  "limit": 100,
  "total_count": 1,
  "records": [
    {
      "filename": "photo.jpg",
      "relative_path": "album/photo.jpg",
      "size_bytes": 1234,
      "modified_at": "2026-01-01T00:00:00+00:00"
    }
  ]
}
```

Pages are recursive and ordered by relative path. Offset must be a non-negative
integer; limit must be an integer from 1 through 1000 (booleans and coerced
strings/floats are rejected). Unknown roots fail explicitly. An offset at or
beyond the count returns an empty page. Queries copy one coherent in-memory view
without traversing media or reading SQLite. Different requests can have different
revisions: restart pagination if the revision changes; there is no frozen
multi-request snapshot.

Existing filesystem tools still validate live paths, rather than trusting cached
records. `list_media_files` remains a single-directory listing; explicit
checksums and JSON inventory creation are unchanged, and existing catalog JSON
is not synchronized after mutations. Index exclusions do not prohibit rename or
move operations within marked directories.

The background worker exists only during the server lifespan. Shutdown cancels
further passes, rejects pending updates, joins the worker off the event loop,
and closes storage on that worker. Cancellation does not mark a pass complete.
A blocked operating-system filesystem call must return before cooperative
shutdown can finish. Operational logs go to stderr; stdout remains exclusively
MCP protocol traffic.

### Run tests

From this `media-mcp/` folder, sync the development dependencies and run
the tests and type checker with `uv`:

```sh
uv sync --extra dev
uv run pytest
uv run mypy media_server
```

The Dev Container installs `uv`; run the commands above to set up development dependencies.
The test suite uses temporary directories and does not require access to the
configured media collection.