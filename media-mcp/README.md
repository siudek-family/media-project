# Media MCP server

This folder (`media-mcp/`) holds the media MCP server: the `media_server` package, its tests, OpenSpec artifacts and the container image. The project exposes media-library operations exclusively through local MCP servers; the media server reads and changes files only inside explicitly configured roots.

## Media MCP server

The current server provides tools to:

- list configured root identifiers, file metadata, and individual file details;
- calculate SHA-256 checksums;
- create per-file JSON inventory records in a separate catalog directory;
- rename files and move them between existing directories in the same root;
- inspect automatic in-memory index status and recursive, paginated metadata.

It does not read arbitrary file contents, delete or copy files, follow symbolic links/reparse points, create destination directories for move operations, or overwrite files. Directories containing `no_media.json` are excluded from inventory generation. Existing catalog records are preserved and reported as skipped. Rename and move tools execute immediately after validation; they do not have a separate confirmation step.

### Configure and start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
   make its `uv` command available to VS Code. Check it with `uv --version`.
   `uv` uses a compatible Python 3.15+ interpreter, downloading one if needed.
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
changes to `media_server/` before rebuilding. The index is held in memory only
and needs no volume; it is rebuilt each time the container starts.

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

### Media index

The server keeps a list of every eligible file in memory. It is never written
to disk: each start builds it from scratch with a background discovery pass,
and native change notifications plus periodic reconciliation keep it current
while the server runs.

#### Configuration

Existing two-key configurations remain valid. The optional `index` object
accepts only `reconcile_interval_seconds`:

```json
"index": {
  "reconcile_interval_seconds": 60
}
```

Insert this object alongside `media_roots` and `catalog_root`. The interval
defaults to 60 seconds **after** each full reconciliation cycle and must be a
positive finite number, not a boolean.

Any other key in `index` is rejected at startup. Old `.media-index/` directories and the
`media_project-media-index` Docker volume are no longer read or written, and
the server never deletes them; remove them when convenient.

#### Startup and discovery

Discovery starts automatically for every root, outside MCP request handling.
Until the first pass of a root succeeds in the current process, its status is
`scanning` and `verified: false`, with the count of records found so far.
Records become visible in batches as they are discovered. For large libraries,
wait for `verified: true` before treating a listing as complete.

Eligible regular files include extensionless and arbitrary-extension files. No
background checksums, content reads, or JSON inventory writes occur.
`no_media.json` excludes its directory and descendants; links/reparse points are
never followed.

#### Live change notifications

For every root, the server subscribes to native recursive filesystem
notifications (inotify on Linux, via `watchdog`). A created, modified, deleted,
renamed or moved file or directory, or an added or removed `no_media.json`, is
re-observed on the live filesystem after a short debounce (0.5 s, at most 2 s
during a continuous burst). The index normally reflects such a change within a
second or two, without waiting for the next reconciliation. Notifications are
treated as hints only: confinement, link rejection and marker rules apply exactly
as during discovery.

`live_notifications: true` in status means the subscription was established,
not that the operating system actually delivers events. Docker/WSL2 bind mounts
of Windows drives and network shares typically deliver **no** events while
reporting success; on such mounts the periodic reconciliation below is the only
source of updates.

If a subscription cannot be established (for example
`fs.inotify.max_user_watches` is exhausted: one watch per directory), the root
reports `live_notifications: false` with a `notifications_unavailable` error,
and setup is retried once per reconciliation interval. Other roots are not
affected. Raise the limit on the host if needed, for example
`sysctl fs.inotify.max_user_watches=524288`; in containers this is a host-wide
setting. If the kernel reports dropped notifications (queue overflow), the
affected root is reconciled immediately.

#### Periodic reconciliation

Every interval, each root is fully traversed. Successful passes reflect stable
external creates, edits, deletions, moves, directory renames and marker
changes, including any that notifications missed. Paths are the identifiers:
there are no stable file identities or operation-history guarantees.

One inaccessible, rejected, or disappearing path makes coverage degraded for
its root. Observed additions/updates still publish, but records the pass did not
see are removed only after a completely successful, uncancelled pass of that
root. Previously indexed records therefore remain during incomplete
observations. Unavailable roots retry independently without preventing other
roots from reconciling.

#### Rename and move

Rename/move success waits for the index update: the source disappears and an
eligible destination is indexed before the unchanged destination-path result is
returned. Moves into marked subtrees remove the source without indexing the
destination; moves out add it. Older overlapping scan or notification results
cannot reverse an acknowledged update.

If the filesystem changes but the destination cannot be indexed, the tool
raises an explicit error beginning **"Filesystem operation succeeded but
indexing failed"**. The file remains at its actual destination, the index
reports failure, and reconciliation retries indexing. **Do not blindly retry the
filesystem operation**: inspect the destination and index status instead. The
server never repeats or reverses the filesystem mutation automatically. Failed
filesystem validation performs no index mutation.

### Index MCP tools

`get_media_index_status(root_id)` returns a JSON object containing `root_id`,
`record_count`, `revision`, `state`, `verified`, `live_notifications`,
`last_successful_reconciliation_at` (UTC timestamp in this process, or `null`),
and `errors`. Errors contain `root_id`, `relative_path`, `code`, and `message`;
public diagnostics never contain configured absolute directories.

| State | Meaning |
| --- | --- |
| `scanning` | Initial discovery or another full observation is in progress. |
| `ready` | The latest full observation succeeded in this process. |
| `degraded` | Filesystem coverage was incomplete; prior records are retained. |
| `error` | A mutation's index update, a reconciliation, or the worker failed. |

`verified` is true only after a successful latest full observation in this
process, never a real-time guarantee. Restart resets everything: the index is
empty, `verified` is false and the last reconciliation time is `null` until the
first pass succeeds. Mutation errors remain visible until a successful
reconciliation clears them; `notifications_unavailable` remains while
notifications are inactive.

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
  "live_notifications": true,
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
without traversing media. Different requests can have different
revisions: restart pagination if the revision changes; there is no frozen
multi-request snapshot.

Existing filesystem tools still validate live paths, rather than trusting cached
records. `list_media_files` remains a single-directory listing; explicit
checksums and JSON inventory creation are unchanged, and existing catalog JSON
is not synchronized after mutations. Index exclusions do not prohibit rename or
move operations within marked directories.

The background worker exists only during the server lifespan. Shutdown cancels
further passes, stops change notifications, rejects pending updates, and joins
the notification observer and the worker off the event loop. Cancellation does not mark a pass complete.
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