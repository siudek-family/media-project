# Media MCP server

This folder (`media-mcp/`) holds the media MCP server: the `media_server` package, its tests, OpenSpec artifacts and the container image. The project exposes media-library operations exclusively through local MCP servers; the media server reads and changes files only inside explicitly configured roots.

## Media MCP server

The current server provides tools to:

- list configured root identifiers and read details of individual files;
- calculate SHA-256 checksums;
- create per-file JSON inventory records in a separate catalog directory;
- rename files (in the dated `yyyy/MM` folders only to their normalized date-based name) and move them between existing directories in the same root;
- inspect automatic in-memory index status and collection statistics (file counts and bytes per media kind and extension);
- review proposed date-based names for files in `yyyy/MM` folders, and files whose capture date contradicts their folder.

The server does not enumerate files: libraries are too large for listings to be useful to MCP clients, and users browse media files directly. Tools that work on one file take a relative path the client already knows. The one bounded exception is `get_rename_candidates`, which returns at most 10 + 10 + 10 selected paths for review.

It does not read arbitrary file contents (only embedded date metadata of rename candidates, see below), delete or copy files, follow symbolic links/reparse points, create destination directories for move operations, or overwrite files. Directories containing `no_media.json` are excluded from inventory generation. Existing catalog records are preserved and reported as skipped. Rename and move tools execute immediately after validation; they do not have a separate confirmation step.

### Configure and start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make its `uv` command available to VS Code. Check it with `uv --version`. `uv` uses a compatible Python 3.15+ interpreter, downloading one if needed.
2. Edit `media_server/config.json`, adding only trusted, absolute media directories and an existing catalog directory, for example:

   ```json
   {
     "media_roots": {
       "family": "/mnt/media/Family"
     },
     "catalog_root": "/mnt/media/catalog"
   }
   ```

   The server validates at startup that every configured path is absolute, exists, and is a directory. It exits with an error if a directory is missing or if the catalog overlaps a media root. Create the catalog directory before starting the server.

   The optional top-level `timezone` key names the IANA time zone (default `Europe/Warsaw`) used to express capture times that videos store in UTC as local time for rename candidates, for example `"timezone": "Europe/Warsaw"`. An unknown zone or a non-string value is a configuration error at startup.
3. Grant the Windows account running VS Code only the filesystem permissions required for the configured media and catalog directories. Application path validation is not a replacement for operating-system ACL isolation.
4. Start/restart `media-files` in VS Code. `.vscode/mcp.json` invokes `uv run --locked media-mcp` with `media-mcp/` as the working directory. `uv` creates `.venv` if missing, synchronizes the local package and its runtime dependencies from `uv.lock`, then starts the server over stdio. No manual environment setup or `pip` command is needed for normal use.

### Dev container: two containers

The dev container (`../.devcontainer/`) runs as two Docker Compose services so that the AI tools in the workspace cannot read the media library directly:

- `dev` runs VS Code, Claude Code and Copilot CLI. It does **not** mount `/mnt/media`.
- `media-mcp` is the only container that mounts the library. It runs this server from an image built from `media-mcp/Dockerfile` (build context: this folder), with `MEDIA_MCP_TRANSPORT=streamable-http`, and serves `http://media-mcp:8000/mcp` on the internal compose network only. The repository-root `.mcp.json` points Claude Code at that URL.

The server code is copied into the `media-mcp` image when it is built, so code changes made in `dev` take effect only after you rebuild that container. Review changes to `media_server/` before rebuilding. The index is held in memory only and needs no volume; it is rebuilt each time the container starts.

To rebuild the `media-mcp` container, run this on the host (the `dev` container has no Docker access) from the repository root:

```bash
docker compose -f .devcontainer/docker-compose.yml up -d --build media-mcp
```

This rebuilds the image from `media-mcp/Dockerfile` and replaces only the running `media-mcp` container; `dev` keeps running. Add `--no-cache` to `docker compose -f .devcontainer/docker-compose.yml build media-mcp` first if you need a clean build. **Dev Containers: Rebuild Container** in VS Code also works but rebuilds both containers. After a rebuild, reconnect `media_files` in Claude Code with `/mcp` if the connection dropped.

Outside the container, `uv run --locked media-mcp` still serves over stdio. `MEDIA_MCP_TRANSPORT` (`stdio` or `streamable-http`), `MEDIA_MCP_HOST`, `MEDIA_MCP_PORT` and `MEDIA_MCP_ALLOWED_HOSTS` (comma-separated `Host` header patterns such as `media-mcp:*`, in addition to localhost) configure the HTTP transport.

The environment is checked on every start; synchronized packages are reused without requesting upgrades. Installation may require internet access and makes the first start slower. `uv` writes setup output to stderr so stdout remains reserved for MCP messages. If setup fails or the lockfile is out of date, `uv` reports the error and does not start the server. Only runtime dependencies are installed; test dependencies remain a separate development step. The server uses the MCP Python SDK 2.x (`MCPServer`) and is restricted to `mcp>=2.3,<3`. It reports the `media-mcp` package version from `pyproject.toml` as its MCP `serverInfo.version`. The index is started once per process and shared by every client session, and synchronous tools run on SDK worker threads, so a long checksum does not block other clients. Media errors (invalid paths, indexing failures) reach the client as tool errors with their message; other failures are reported without details.

### Media index

The server keeps a list of every eligible file in memory. It is never written to disk: each start builds it from scratch with a background discovery pass, and native change notifications plus periodic reconciliation keep it current while the server runs.

#### Configuration

Existing two-key configurations remain valid. The optional `index` object accepts only `reconcile_interval_seconds`:

```json
"index": {
  "reconcile_interval_seconds": 60
}
```

Insert this object alongside `media_roots` and `catalog_root`. The interval defaults to 60 seconds **after** each full reconciliation cycle and must be a positive finite number, not a boolean.

Any other key in `index` is rejected at startup. Old `.media-index/` directories and the `media_project-media-index` Docker volume are no longer read or written, and the server never deletes them; remove them when convenient.

#### Startup and discovery

Discovery starts automatically for every root, outside MCP request handling. Until the first pass of a root succeeds in the current process, its status is `scanning` and `verified: false`, with the count of records found so far. Records become visible in batches as they are discovered. For large libraries, wait for `verified: true` before treating statistics as complete.

Eligible regular files include extensionless and arbitrary-extension files. No background checksums, content reads, or JSON inventory writes occur. `no_media.json` excludes its directory and descendants; links/reparse points are never followed.

#### Live change notifications

For every root, the server subscribes to native recursive filesystem notifications (inotify on Linux, via `watchdog`). A created, modified, deleted, renamed or moved file or directory, or an added or removed `no_media.json`, is re-observed on the live filesystem after a short debounce (0.5 s, at most 2 s during a continuous burst). The index normally reflects such a change within a second or two, without waiting for the next reconciliation. Notifications are treated as hints only: confinement, link rejection and marker rules apply exactly as during discovery.

`live_notifications: true` in status means the subscription was established, not that the operating system actually delivers events. Docker/WSL2 bind mounts of Windows drives and network shares typically deliver **no** events while reporting success; on such mounts the periodic reconciliation below is the only source of updates.

If a subscription cannot be established (for example `fs.inotify.max_user_watches` is exhausted: one watch per directory), the root reports `live_notifications: false` with a `notifications_unavailable` error, and setup is retried once per reconciliation interval. Other roots are not affected. Raise the limit on the host if needed, for example `sysctl fs.inotify.max_user_watches=524288`; in containers this is a host-wide setting. If the kernel reports dropped notifications (queue overflow), the affected root is reconciled immediately.

#### Periodic reconciliation

Each root is fully traversed again once the interval has passed since the previous full cycle **ended**, so on a large library where one pass takes longer than the interval, passes do not run back to back. A notification overflow or an index failure after a rename or move requests a prompt pass that does not wait for the interval. Successful passes reflect stable external creates, edits, deletions, moves, directory renames and marker changes, including any that notifications missed. Paths are the identifiers: there are no stable file identities or operation-history guarantees.

One inaccessible, rejected, or disappearing path makes coverage degraded for its root. Observed additions/updates still publish, but records the pass did not see are removed only after a completely successful, uncancelled pass of that root. Previously indexed records therefore remain during incomplete observations. Unavailable roots retry independently without preventing other roots from reconciling.

#### Rename and move

Rename/move success waits for the index update: the source disappears and an eligible destination is indexed before the unchanged destination-path result is returned. Moves into marked subtrees remove the source without indexing the destination; moves out add it. Older overlapping scan or notification results cannot reverse an acknowledged update.

If the filesystem changes but the destination cannot be indexed, the tool raises an explicit error beginning **"Filesystem operation succeeded but indexing failed"**. The file remains at its actual destination, the index reports failure, and reconciliation retries indexing. **Do not blindly retry the filesystem operation**: inspect the destination and index status instead. The server never repeats or reverses the filesystem mutation automatically. Failed filesystem validation performs no index mutation.

### Index MCP tools

`get_media_index_status(root_id)` returns a JSON object containing `root_id`, `record_count`, `revision`, `state`, `verified`, `live_notifications`, `last_successful_reconciliation_at` (UTC timestamp in this process, or `null`), and `errors`. Errors contain `root_id`, `relative_path`, `code`, and `message`; public diagnostics never contain configured absolute directories.

| State | Meaning |
| --- | --- |
| `scanning` | A full observation is in progress and no earlier pass has verified the root: initial discovery, or the pass after degraded coverage. |
| `reconciling` | A full observation is rechecking a root whose previous pass succeeded; the root stays verified. |
| `ready` | The latest full observation succeeded in this process. |
| `degraded` | Filesystem coverage was incomplete; prior records are retained. |
| `error` | A mutation's index update, a reconciliation, or the worker failed. |

`verified` is true only after a successful latest full observation in this process, never a real-time guarantee. It stays true while a later pass is `reconciling` and changes only when that pass ends, so clients deciding whether statistics are complete should read `verified` rather than compare `state` with `ready`. Restart resets everything: the index is empty, `verified` is false and the last reconciliation time is `null` until the first pass succeeds. Mutation errors remain visible until a successful reconciliation clears them; `notifications_unavailable` remains while notifications are inactive.

`get_media_stats(root_id)` summarizes one root from the in-memory index. It returns the same status fields plus `total` and `media` (file count and bytes; `media` covers every kind except `other`), `by_kind` (always `image`, `video`, `audio` and `other`), `by_extension` and `other_extensions`. For example, a ready root with two photos, one video and one sidecar looks like:

```json
{
  "root_id": "family",
  "record_count": 4,
  "revision": 4,
  "state": "ready",
  "verified": true,
  "live_notifications": true,
  "last_successful_reconciliation_at": "2026-01-01T00:00:00+00:00",
  "errors": [],
  "total": {"files": 4, "bytes": 135},
  "media": {"files": 3, "bytes": 130},
  "by_kind": {
    "image": {"files": 2, "bytes": 30},
    "video": {"files": 1, "bytes": 100},
    "audio": {"files": 0, "bytes": 0},
    "other": {"files": 1, "bytes": 5}
  },
  "by_extension": [
    {"extension": ".jpg", "kind": "image", "files": 2, "bytes": 30},
    {"extension": ".json", "kind": "other", "files": 1, "bytes": 5},
    {"extension": ".mp4", "kind": "video", "files": 1, "bytes": 100}
  ],
  "other_extensions": {"extensions": 0, "files": 0, "bytes": 0}
}
```

The media kind comes from the lowercased last extension of the filename, using a fixed table:

| Kind | Extensions |
| --- | --- |
| `image` | `.jpg .jpeg .png .gif .bmp .tif .tiff .webp .heic .heif .avif .dng .cr2 .cr3 .nef .arw .orf .rw2 .raf .srw .pef` |
| `video` | `.mp4 .m4v .mov .avi .mkv .wmv .mpg .mpeg .mts .m2ts .3gp .webm .flv .vob` |
| `audio` | `.mp3 .m4a .aac .wav .flac .ogg .opus .wma .aiff .aif .amr` |
| `other` | everything else, including files without an extension such as `README` or `.DS_Store` (reported under the empty extension `""`) |

Classification only affects statistics; every eligible file is still indexed. `by_extension` lists at most 50 extensions, ordered by descending file count and then by extension; any further extensions are summed in `other_extensions` with their count. Statistics are computed from in-memory totals without traversing media. Until `verified` is true they cover only the records found so far. Unknown roots fail explicitly.

Existing filesystem tools still validate live paths, rather than trusting cached records. Explicit checksums and JSON inventory creation are unchanged, and existing catalog JSON is not synchronized after mutations. Index exclusions do not prohibit rename or move operations within marked directories.

The background worker exists only during the server lifespan. Shutdown cancels further passes, stops change notifications, rejects pending updates, and joins the notification observer and the worker off the event loop. Cancellation does not mark a pass complete. A blocked operating-system filesystem call must return before cooperative shutdown can finish. Operational logs go to stderr; stdout remains exclusively MCP protocol traffic.

### Rename candidates

The server proposes normalized names of the form `yyyyMMdd-HHmmss.<normalized stem>.<extension>` but never renames anything itself. Apply a proposal or a format fix with `rename_media_file`, which accepts nothing else in the dated folders (see [Naming rules for rename_media_file](#naming-rules-for-rename_media_file)).

The **dated library** has two zones: files directly in a root-level month folder `yyyy/MM` (a four-digit year and a `01`–`12` month), and files directly in an **event folder** one level below it, such as `2003/08/wakacje/`. A file in `yyyy/MM` must have a capture date in that month. A file in an event folder may also be from the following month, so a holiday from 28 August to 3 September fits in `2003/08/wakacje`, and `2006/12/sylwester` accepts January 2007. Files directly in a year folder (`2003/a.jpg`) or nested deeper than an event folder are reserved: they have no naming rule yet. All other paths have no naming rule.

A file in the dated library is a **candidate** when its name does not already start with the date prefix `yyyyMMdd-HHmmss.` or `yyyyMMdd-HHmmss-N.`. Candidates are chosen from the in-memory index by path alone.

For candidates only, the server reads the capture date with [exiftool](https://exiftool.org/), which must be installed (`libimage-exiftool-perl`; the `media-mcp` image and the dev container include it). Tags are tried in this order, and the first valid one wins:

1. EXIF `DateTimeOriginal`, QuickTime Keys `CreationDate` (iPhone videos), EXIF `CreateDate`;
2. only as fallbacks: QuickTime `CreateDate`, QuickTime `MediaCreateDate`, H.264 `DateTimeOriginal` (AVCHD `.MTS`), XMP `DateCreated`, PNG `CreationTime`.

Zero dates (`0000:00:00 00:00:00`) and malformed values are skipped. Filesystem dates are never used, so a file without a usable tag (for example one whose metadata a messaging app stripped) appears in neither list. Times are local wall-clock times: values with or without an offset are used as written, and only QuickTime `CreateDate` and `MediaCreateDate`, which are stored in UTC, are converted to the configured `timezone` (default `Europe/Warsaw`).

The **normalized name** is the date in 24-hour form, a dot, the normalized stem and the original final extension in lower case. The stem is the original name without its extension, transformed in this order:

1. UTF-8 text that was mis-decoded as Windows-1252 is repaired, so `Obraz Å¼Ã³Å‚w` becomes `Obraz żółw`. Text that does not decode this way exactly is kept, so correct names such as `Café` or `żółw` never change. Characters already replaced by `�` cannot be repaired.
2. Unicode is normalized to NFC.
3. Leading and trailing whitespace is removed.
4. Every run of whitespace, including no-break spaces, becomes a single `_`.

So `2006/10/Obraz 002 .JPG` captured at 2006-10-19 08:22:40 becomes `20061019-082240.Obraz_002.jpg`. Other date formats in a name (such as `IMG_20200512_143015.jpg`) are kept unchanged after the prefix. If the name is already taken by another file in the folder (compared case-insensitively) or proposed for another file there, the lowest free suffix is used: `20200512-143015-1.IMG_1234.jpg`. A file whose stem is empty after normalization gets no name.

A candidate whose capture month is not allowed in its folder gets no name. It is listed as **misplaced**: in a month folder together with the folder that matches its capture date, in an event folder together with the two allowed months. A file that already has a date prefix whose month is not allowed is listed as misplaced too, with `filename` as its date source; its metadata is not read.

A file that already has a date prefix followed by a stem and an extension, whose prefix month is allowed, but whose name differs from its normalized name (spaces, an upper-case extension, mis-decoded letters, or a `-N` suffix that is no longer needed) is listed as a **format fix**. Its normalized name keeps the date from the prefix. No two format fixes or proposals in a folder get the same name. Format fixes come from paths alone, so they are counted in full and returned even when exiftool is unavailable.

Files are examined in relative-path order, and each list holds the first 10 matching files. A list is marked truncated when an 11th file matches. Only format fixes report a total; for the other two lists reading stops once both are truncated, so the remaining candidates are not read. During a root's first computation, format fixes are returned at once and the other lists as they are found, with `state` `computing`. Lists are computed on a separate thread, never during directory traversal or notification handling. The first computation runs after a root's first successful pass in this process; after that, the lists are recomputed about 2 s after index changes settle (at most 10 s during a continuous burst). One persistent `exiftool -stay_open` process reads files in batches, and results are cached in memory by path, size and modification time, so unchanged files are not read again. Before each read, the path is checked like `get_file_info` (confinement, regular file, no links), and names containing line breaks are skipped.

`get_rename_candidates(root_id)` returns:

| Field | Meaning |
| --- | --- |
| `root_id` | The requested root. |
| `state` | `pending` (not computed yet, e.g. during the first pass), `computing`, `ready`, or `unavailable` (exiftool cannot run or computation failed; see `error`). |
| `index_revision`, `computed_revision` | The index revision now and the revision the lists were computed from (`null` before the first computation). |
| `current` | True only when the lists are `ready`, the root is `verified` and no index change is waiting to be applied. |
| `verified` | The index `verified` flag of the root. |
| `rename_candidates` | Up to 10 entries with `relative_path`, `proposed_name`, `capture_time` (local, ISO 8601 without offset) and `source_tag` (the exiftool `group:tag` the date came from). |
| `rename_candidates_truncated` | More files qualify than are listed. |
| `misplaced` | Up to 10 entries with `relative_path`, `capture_time`, `source_tag` (`filename` for a date taken from the name's prefix) and either `expected_folder` (`yyyy/MM`, month folders) or `allowed_months` (two `yyyy/MM` values, event folders). |
| `misplaced_truncated` | More misplaced files exist than are listed. |
| `format_fixes` | Up to 10 entries with `relative_path` and `proposed_name`. |
| `format_fixes_truncated` | More format fixes exist than are listed. |
| `format_fixes_total` | The number of format fixes in the root. |
| `error` | A root-relative explanation when `state` is `unavailable`, otherwise `null`. |

If exiftool is missing, this tool reports `unavailable` (still with format fixes), and `rename_media_file` refuses renames that need a capture date; indexing and every other tool keep working. Unknown roots fail explicitly. Lists may briefly mention a file that was just renamed or deleted; `rename_media_file` revalidates the live filesystem and never overwrites.

### Naming rules for rename_media_file

`rename_media_file` enforces the naming rule of the dated library before it touches the filesystem:

| Source path | Accepted destination |
| --- | --- |
| `yyyy/MM/<file>` or `yyyy/MM/<event folder>/<file>` | Only the file's normalized name in the same folder. |
| `yyyy/<file>`, or deeper than one event folder | None: no naming rule is defined there yet, so every rename is refused. |
| Anything else | Any same-folder name, as before. |

In the dated library:

- For a file without a date prefix, the date in the destination must be its capture date. The tool reuses the date cached by `get_rename_candidates` when the file's size and modification time are unchanged, and otherwise reads that one file with exiftool. The rename is refused when the file has no usable capture date or exiftool is unavailable.
- A file with a date prefix keeps that date and may only be renamed to its normalized form (a format fix). No metadata is read.
- The rename is refused when the date is not allowed in the file's folder (move the file first), when the file already has its normalized name, or when its stem is empty after normalization.
- The `-N` suffix of the expected name is chosen against the folder's current entries on disk, so renaming several files of one folder in a row does not depend on the index catching up. The same name with any other free `-N` suffix is accepted too, so proposals that `get_rename_candidates` numbered can be applied in any order.
- A name that has only a word without a dot after the date prefix (`20200501-120000.JPG`) is left as it is and cannot be renamed.
- A change of extension case only (`….JPG` to `….jpg`) works on case-insensitive filesystems such as Windows drives mounted in WSL.

A refused rename is reported as a tool error that names the expected path, for example `In the dated library 2003/08/HPIM0225.JPG may only be renamed to its normalized name: 2003/08/20030825-155628.HPIM0225.jpg`, or says why the file cannot be renamed. Nothing changes on disk or in the index.

### Development checks

From this `media-mcp/` folder, sync the development dependencies and run linting, formatting checks, strict type checking, and tests with `uv`:

```sh
uv sync --extra dev
uv run ruff check media_server tests
uv run ruff format --check media_server tests
uv run mypy
uv run pytest
```

Use `uv run ruff check --fix media_server tests` to apply safe lint fixes and `uv run ruff format media_server tests` to format code. Ruff uses the repository's 140-character line limit; mypy checks production code in strict mode. GitHub Actions runs the same checks on pushes and pull requests that affect this package.

The Dev Container installs `uv`; run the commands above to set up development dependencies. The test suite uses temporary directories and does not require access to the configured media collection. Tests that read real metadata need `exiftool` on `PATH` and are skipped without it.