# Media MCP server

This folder (`media-mcp/`) holds the media MCP server: the `media_server` package, its tests, OpenSpec artifacts and the container image. The project exposes media-library operations exclusively through local MCP servers; the media server reads and changes files only inside one explicitly configured media root.

## Media MCP server

The current server provides tools to:

- read details of individual files;
- calculate SHA-256 checksums;
- create per-file JSON inventory records in a separate catalog directory;
- rename files (in the dated `yyyy/MM` folders only to their normalized date-based name) and move them, under an unchanged name, to the same place in another month, or into a month folder when they are outside one;
- inspect automatic in-memory index status and collection statistics (file counts and bytes per media kind and extension);
- review proposed date-based names for files in `yyyy/MM` folders, and files whose capture date contradicts their folder.

Every tool works on the one configured media root, so none takes a root identifier. The server does not enumerate files: libraries are too large for listings to be useful to MCP clients, and users browse media files directly. Tools that work on one file take a relative path the client already knows. The one bounded exception is `get_rename_candidates`, which returns at most 20 + 20 + 20 selected paths for review.

It does not read arbitrary file contents (only embedded date metadata of rename candidates, see below), delete or copy files, follow symbolic links/reparse points, create destination directories for move operations, or overwrite files. Directories containing `no_media.json` are excluded from inventory generation. Existing catalog records are preserved and reported as skipped. Rename and move tools execute immediately after validation; they do not have a separate confirmation step.

### Configure and start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make its `uv` command available to VS Code. Check it with `uv --version`. `uv` uses a compatible Python 3.15+ interpreter, downloading one if needed.
2. Edit `media_server/config.json`, naming one trusted, absolute media directory and an existing catalog directory, for example:

   ```json
   {
     "media_root": "/mnt/media/Family",
     "catalog_root": "/mnt/media/catalog"
   }
   ```

   The server serves exactly one media root. It validates at startup that both configured paths are absolute, exist, and are directories. It exits with an error if a directory is missing or if the catalog overlaps the media root. Create the catalog directory before starting the server. A configuration that still uses the former `media_roots` object is rejected with an error asking for `media_root`.

   Upgrading from `media_roots`: inventory records used to be written to `catalog_root/<root id>/`; they are now written directly in `catalog_root`. Move the contents of the old `catalog_root/<root id>/` directory up one level before the next `create_inventory`, or it creates every record again.

   The optional top-level `timezone` key names the IANA time zone (default `Europe/Warsaw`) used to express capture times that videos store in UTC as local time for rename candidates, for example `"timezone": "Europe/Warsaw"`. An unknown zone or a non-string value is a configuration error at startup.

   The optional top-level `quicktime_local_time` key lists cameras that, against the QuickTime specification, store local wall-clock time instead of UTC in QuickTime `CreateDate` and `MediaCreateDate`; their videos would otherwise get capture times one or two hours late. Each entry has exactly a `make` and a `model`:

   ```json
   "quicktime_local_time": [{"make": "NIKON DIGITAL CAMERA", "model": "S3"}]
   ```

   Copy the values that `exiftool -a -G1 -s -Make -Model <file>` reports for one of the camera's videos; they are often not the marketing name: a Nikon Coolpix S3 reports make `NIKON DIGITAL CAMERA` and model `S3` in the `Nikon` group. A file matches when any make and any model it reports equal an entry, ignoring case and surrounding spaces; there are no wildcards. Listing a camera that does store UTC makes its videos one or two hours early, so list only cameras whose videos you have checked, for example against the file modification time. Anything other than a list of such objects is a configuration error at startup. The list is read at startup, so restart the server after changing it.
3. Grant the Windows account running VS Code only the filesystem permissions required for the configured media and catalog directories. Application path validation is not a replacement for operating-system ACL isolation.
4. Start/restart `media-files` in VS Code. `.vscode/mcp.json` invokes `uv run --locked media-mcp` with `media-mcp/` as the working directory. `uv` creates `.venv` if missing, synchronizes the local package and its runtime dependencies from `uv.lock`, then starts the server over stdio. No manual environment setup or `pip` command is needed for normal use.

### Dev container: three containers

The dev container (`../.devcontainer/`) runs as three Docker Compose services so that the AI tools in the workspace cannot change the media library directly:

- `dev` runs VS Code, Claude Code and Copilot CLI. It mounts the library **read-only** at `/mnt/media-ro`, for exiftool lookups, so the AI tools in it can read every file of the library but not change it.
- `media-mcp` is the only container that can write to the library, mounted at `/mnt/media`. It runs this server from an image built from `media-mcp/Dockerfile` (build context: this folder), with `MEDIA_MCP_TRANSPORT=streamable-http`, and serves `http://media-mcp:8000/mcp` on the internal compose network only. The repository-root `.mcp.json` points Claude Code at that URL.
- `telemetry` runs the Aspire Dashboard, which shows what `media-mcp` is doing (see [Telemetry](#telemetry)). It does not mount the library, but the telemetry it receives names media-relative paths.

The server code is copied into the `media-mcp` image when it is built, so code changes made in `dev` take effect only after you rebuild that container. Review changes to `media_server/` before rebuilding. The index is held in memory only and needs no volume; it is rebuilt each time the container starts.

To rebuild the `media-mcp` container, run this on the host (the `dev` container has no Docker access) from the repository root:

```bash
docker compose -f .devcontainer/docker-compose.yml up -d --build media-mcp
```

This rebuilds the image from `media-mcp/Dockerfile` and replaces only the running `media-mcp` container; `dev` keeps running. Add `--no-cache` to `docker compose -f .devcontainer/docker-compose.yml build media-mcp` first if you need a clean build. **Dev Containers: Rebuild Container** in VS Code also works but rebuilds `dev` as well. After a rebuild, reconnect `media_files` in Claude Code with `/mcp` if the connection dropped.

Outside the container, `uv run --locked media-mcp` still serves over stdio. `MEDIA_MCP_TRANSPORT` (`stdio` or `streamable-http`), `MEDIA_MCP_HOST`, `MEDIA_MCP_PORT` and `MEDIA_MCP_ALLOWED_HOSTS` (comma-separated `Host` header patterns such as `media-mcp:*`, in addition to localhost) configure the HTTP transport.

The environment is checked on every start; synchronized packages are reused without requesting upgrades. Installation may require internet access and makes the first start slower. `uv` writes setup output to stderr so stdout remains reserved for MCP messages. If setup fails or the lockfile is out of date, `uv` reports the error and does not start the server. Only runtime dependencies are installed; test dependencies remain a separate development step. The server uses the MCP Python SDK 2.x (`MCPServer`) and is restricted to `mcp>=2.3,<3`. It reports the `media-mcp` package version from `pyproject.toml` as its MCP `serverInfo.version`. The index is started once per process and shared by every client session, and synchronous tools run on SDK worker threads, so a long checksum does not block other clients. Media errors (invalid paths, indexing failures) reach the client as tool errors with their message; other failures are reported without details.

### Media index

The server keeps a list of every eligible file, and of every directory with its modification time, in memory. It is never written to disk: each start builds it from scratch with a background discovery pass, and two kinds of periodic pass keep it current while the server runs. A light pass checks directory times every 30 seconds and lists only the directories that changed, so files created, deleted, renamed or moved outside this server's tools appear within about one light pass interval. A full pass traverses the whole root every 10 minutes and catches what a light pass cannot see, such as a file edited in place.

#### Configuration

Existing two-key configurations remain valid. The optional `index` object accepts only `reconcile_interval_seconds` and `light_pass_interval_seconds`:

```json
"index": {
  "reconcile_interval_seconds": 600,
  "light_pass_interval_seconds": 30
}
```

Insert this object alongside `media_root` and `catalog_root`. `reconcile_interval_seconds` is the time between full passes, measured **after** each full cycle ends, and defaults to 600 seconds. `light_pass_interval_seconds` is the time between light passes, measured after the previous light or full pass ends, and defaults to 30 seconds. Both must be positive finite numbers, not booleans.

Any other key in `index` is rejected at startup. Old `.media-index/` directories and the `media_project-media-index` Docker volume are no longer read or written, and the server never deletes them; remove them when convenient.

#### Startup and discovery

Discovery starts automatically, outside MCP request handling. Until the first full pass succeeds in the current process, its state is `scanning`, with the count of records found so far. Records become visible in batches as they are discovered. For large libraries, wait for a state with `verified_at` (`ready` or `reconciling`) before treating statistics as complete.

Eligible regular files include extensionless and arbitrary-extension files. No background checksums, content reads, or JSON inventory writes occur. `no_media.json` excludes its directory and descendants; links/reparse points are never followed.

#### Full passes

The root is fully traversed again once `reconcile_interval_seconds` has passed since the previous full cycle **ended**, so on a large library where one pass takes longer than the interval, passes do not run back to back. An index failure after a rename or move, or a light pass that cannot check a directory of a `ready` root, requests a prompt full pass that does not wait for the interval. Successful full passes reflect stable external creates, edits, deletions, moves, directory renames and marker changes. The server does not subscribe to filesystem change events: they are unreliable on Docker/WSL2 bind mounts of Windows drives and network shares, so periodic passes are the only source of external updates. Paths are the identifiers: there are no stable file identities or operation-history guarantees.

#### Light passes

Adding, removing or renaming an entry changes the modification time of the directory that holds it. A light pass reads the time of every known directory, parents first, with one `lstat` each, and lists only the directories whose time differs from the one recorded when they were last listed. From a listing it learns new files, forgets files and subdirectories (with everything below them) that are gone, and walks any subdirectory it did not know, such as a directory moved or copied in from elsewhere. Adding a `no_media.json` marker forgets the directory's subtree; removing it makes the subtree known again.

A light pass detects created, deleted, renamed and moved files and directories, and added or removed markers. It does not detect a file edited in place, whose size or time changes without changing its directory; such changes appear after the next full pass. A light pass runs only after the root's first full pass has ended in this process, never during a full pass, and only while the root is `ready` or `degraded`. A light pass that cannot check or list a directory forgets nothing: its errors appear in the status `errors` until the next light pass, and a `ready` root asks for a prompt full pass.

One inaccessible, rejected, or disappearing path makes coverage degraded. Observed additions/updates still publish, but records the pass did not see are removed only after a completely successful, uncancelled pass. Previously indexed records therefore remain during incomplete observations. An unavailable root is retried by later passes.

#### Rename and move

`move_media_file` takes the file's path and an existing destination folder, and moves the file to the same place in another month, or into a month folder when it is outside one. It never changes the file name; only `rename_media_file` does.

| File | Allowed destination folder |
| --- | --- |
| `2001/02/a.jpg` | `yyyy/MM` |
| `2001/02/Sylwester/a.jpg` | `yyyy/MM/Sylwester`; the same holds for deeper folders |
| anywhere else, such as `import/a.jpg` or `2001/a.jpg` | `yyyy/MM` |

A move is also refused when the folder does not exist (it is never created), when it already has an entry with the file's name, or when the source file name is not spelled as it is on disk, including case. A misplaced file directly in a month folder has an `expected_folder` that can be passed as the destination folder. A misplaced file in an event folder has none: take the year and month from its `capture_time` and keep the event folder, for example `2003/10/wakacje`.

Rename/move success waits for the index update: the source disappears and an eligible destination is indexed before the file's new path is returned. Moves into marked subtrees remove the source without indexing the destination; moves out add it. Older overlapping scan results cannot reverse an acknowledged update.

If the filesystem changes but the destination cannot be indexed, the tool raises an explicit error beginning **"Filesystem operation succeeded but indexing failed"**. The file remains at its actual destination, the index reports failure, and reconciliation retries indexing. **Do not blindly retry the filesystem operation**: inspect the destination and index status instead. The server never repeats or reverses the filesystem mutation automatically. Failed filesystem validation performs no index mutation.

### Index MCP tools

`get_media_index_status()` returns a JSON object containing `record_count`, `revision`, `state` and `errors`. No field is ever `null`. Errors contain `relative_path`, `code`, and `message`; public diagnostics never contain configured absolute directories. They list the errors of the latest full pass that did not succeed and those of the latest light pass.

`state` is an object whose `name` is one of the states below and which carries only the fields valid in that state. Times are UTC ISO 8601 timestamps from this process: `verified_at` is when the full pass that verified the root ended, and `lists_checked_at` is when the latest full or light pass that confirmed the directory listings ended.

| State | Fields | Meaning |
| --- | --- | --- |
| `scanning` | none | A full pass is in progress and no earlier pass has verified the root: initial discovery, or the pass after degraded coverage. |
| `reconciling` | `verified_at`, `lists_checked_at` | A full pass is rechecking a root whose previous full pass succeeded; the root stays verified. |
| `ready` | `verified_at`, `lists_checked_at` | The latest full pass succeeded in this process. |
| `degraded` | `lists_checked_at` | The latest full pass had incomplete coverage or was cancelled; prior records are retained. |
| `error` | none | A mutation's index update, a full pass, or the worker failed. |

```json
{"name": "scanning"}
{"name": "reconciling", "verified_at": "2026-01-01T00:00:00+00:00", "lists_checked_at": "2026-01-01T00:04:30+00:00"}
{"name": "ready", "verified_at": "2026-01-01T00:00:00+00:00", "lists_checked_at": "2026-01-01T00:04:30+00:00"}
{"name": "degraded", "lists_checked_at": "2026-01-01T00:04:30+00:00"}
{"name": "error"}
```

A root is verified exactly when its state has `verified_at`, which is never a real-time guarantee. It stays verified while a later full pass is `reconciling` and changes only when that pass ends, so clients deciding whether statistics are complete should check for `verified_at` rather than compare the name with `ready`. A light pass moves only `lists_checked_at`. Restart resets everything: the index is empty and the state is `scanning` until the first full pass ends. Mutation errors remain visible until a successful full pass clears them.

`get_media_stats()` summarizes the media root from the in-memory index. It returns the same status fields plus `total` and `media` (file count and bytes; `media` covers every kind except `other`), `by_kind` (always `image`, `video`, `audio` and `other`), `by_extension` and `other_extensions`. For example, a ready root with two photos, one video and one sidecar looks like:

```json
{
  "record_count": 4,
  "revision": 4,
  "state": {"name": "ready", "verified_at": "2026-01-01T00:00:00+00:00", "lists_checked_at": "2026-01-01T00:00:00+00:00"},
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

Classification only affects statistics; every eligible file is still indexed. `by_extension` lists at most 50 extensions, ordered by descending file count and then by extension; any further extensions are summed in `other_extensions` with their count. Statistics are computed from in-memory totals without traversing media. Until the state has `verified_at` they cover only the records found so far.

Existing filesystem tools still validate live paths, rather than trusting cached records. Explicit checksums and JSON inventory creation are unchanged, and existing catalog JSON is not synchronized after mutations. Index exclusions do not prohibit rename or move operations in marked directories; a move there follows the same destination rule as elsewhere.

The background worker exists only during the server lifespan. Shutdown cancels further passes, rejects pending updates, and joins the worker off the event loop. Cancellation does not mark a pass complete. A blocked operating-system filesystem call must return before cooperative shutdown can finish. Operational logs go to stderr; stdout remains exclusively MCP protocol traffic.

### Rename candidates

The server proposes normalized names of the form `yyyyMMdd-HHmmss.<normalized stem>.<extension>` (or `yyyyMMdd-HHmmss.<extension>` when the stem only repeats that day or that day and time) but never renames anything itself. Apply a proposal or a format fix with `rename_media_file`, which accepts nothing else in the dated folders (see [Naming rules for rename_media_file](#naming-rules-for-rename_media_file)).

The **dated library** has two zones: files directly in a root-level month folder `yyyy/MM` (a four-digit year and a `01`–`12` month), and files in an **event folder** at any depth below it, such as `2003/08/wakacje/` or `2003/08/wakacje/dzien1/`. A file in `yyyy/MM` must have a capture date in that month. A file in an event folder may also be from the previous or the following month, so a holiday from 28 August to 3 September fits in both `2003/08/wakacje` and `2003/09/wakacje`, `2006/12/sylwester` accepts January 2007 and `2007/01/sylwester` accepts December 2006. Files directly in a year folder (`2003/a.jpg`) are reserved: they have no naming rule yet. All other paths have no naming rule.

A file in the dated library is a **candidate** when its name does not already start with the date prefix `yyyyMMdd-HHmmss.` or `yyyyMMdd-HHmmss-N.`. Candidates are chosen from the in-memory index by path alone.

For candidates only, the server reads the capture date with [exiftool](https://exiftool.org/), which must be installed (`libimage-exiftool-perl`; the `media-mcp` image and the dev container include it). Tags are tried in this order, and the first valid one wins:

1. EXIF `DateTimeOriginal`, QuickTime Keys `CreationDate` (iPhone videos), EXIF `CreateDate`, XMP `DateCreated`, QuickTime UserData `DateTimeOriginal`;
2. only as fallbacks: QuickTime `CreateDate`, QuickTime `MediaCreateDate`, H.264 `DateTimeOriginal` (AVCHD `.MTS`), PNG `CreationTime`, Nikon `DateTimeOriginal` (Nikon `.AVI`), RIFF `DateTimeOriginal`, RIFF `DateCreated` with `TimeCreated` (`.WAV`).

Zero dates (`0000:00:00 00:00:00`) and malformed values are skipped. Filesystem dates are never used, so a file without a usable tag (for example one whose metadata a messaging app stripped) appears in neither list. Times are local wall-clock times: values with or without an offset are used as written, and only QuickTime `CreateDate` and `MediaCreateDate`, which are stored in UTC, are converted to the configured `timezone` (default `Europe/Warsaw`). For videos from a camera listed in `quicktime_local_time` these two tags are used as written too. Android phones write the end of recording into QuickTime `CreateDate` and name the video after its start, as `yyyyMMdd_HHmmss.mp4`, `VID_yyyyMMdd_HHmmss.mp4` or, in some video apps, `yyyyMMddHHmmss.mp4`: when the time in such a name is within six seconds of the converted date minus QuickTime `Duration`, the time in the name is the capture time, and `source_tag` reads `QuickTime:CreateDate - QuickTime:Duration`. A video that lasted 13 seconds and ended at 09:25:54, `VID_20170423_092541.mp4`, so becomes `20170423-092541.mp4`. Phones of 2022 and 2023 name a video up to five seconds before that computed start: `20231007_134558.mp4`, 2:54 long and ended at 13:48:55, keeps 13:45:58. When the name does not match in the configured zone, a phone may have been on a trip: the time in the name is still the capture time when it is within six seconds of the UTC date minus `Duration`, or of the UTC date itself, at another offset of whole quarter hours from UTC−12:00 to UTC+14:00, and `source_tag` adds the offset, as `QuickTime:CreateDate at UTC+03:00`. A phone in Cyprus that wrote the start 08:15:12 UTC into `20190804_111512.mp4` so keeps 11:15:12 and the video becomes `20190804-111512.mp4`, not `20190804-101512.mp4` at the Warsaw offset. The offset UTC+00:00 also covers cameras without a time zone that write local time as if it were UTC, as a wildlife camera does: `20240416_192119_028.MP4`, 30 seconds long with `CreateDate` `2024:04:16 19:21:49`, keeps 19:21:19 and becomes `20240416-192119.028.mp4` (`source_tag` `QuickTime:CreateDate - QuickTime:Duration at UTC+00:00`), where the Warsaw offset gave 21:21:49. The iPhone voice recorder export names an `.m4a` recording `yyyy-MM-dd-HHmmss.m4a` (or `yyyy-MM-dd HH-mm-ss….m4a`, as a call recorder does) after its local start and writes into QuickTime `CreateDate` either the end or a time up to a minute before the start: the time in the name is the capture time when the converted date minus `Duration` is within six seconds of it (`source_tag` `QuickTime:CreateDate - QuickTime:Duration`), or the converted date itself is from a minute before it to three seconds after it (`source_tag` `file name near QuickTime:CreateDate`). So `2018-09-08-120331.m4a`, 5:17 long and ended at 12:08:48, becomes `20180908-120331.m4a`. Videos that record their start, as Lumia phones do, keep the QuickTime time. The make and model are read in the same exiftool call as the dates, from whichever metadata group reports them.

A video can carry a wrong QuickTime `CreateDate`, for example because a converter replaced it with the conversion date or the camera wrote local time instead of UTC. Converters that replace it often keep the recorded time, with its UTC offset, in QuickTime UserData `DateTimeOriginal`, which is read before the QuickTime dates, so such videos need no correction; check with `exiftool -G1 -s -UserData:DateTimeOriginal clip.MP4`. Otherwise, to correct the date without changing the existing tags, add XMP `DateCreated`, which is read before both:

```bash
exiftool -P '-XMP-photoshop:DateCreated=2022-07-31T22:17:28+02:00' clip.MP4
```

Give the full local time and its UTC offset (in Poland `+02:00` in summer and `+01:00` in winter). A value without hours, minutes and seconds is valid XMP, but the server skips it, because a file name needs the time. A time of exactly 12:00:00 is read as such a day too, when UserData `DateTimeOriginal` falls on the same day: that time is used instead, as for iPhone videos whose day was corrected with noon. `-P` keeps the file modification time, and exiftool leaves the original next to the file as `clip.MP4_original`. The server indexes that copy like any other file and still sees the wrong date in it, so delete it once you have checked the video. The tag has no effect on files with EXIF `DateTimeOriginal`, Keys `CreationDate` or EXIF `CreateDate`. The server itself never writes metadata.

The **normalized name** is the date in 24-hour form, a dot, the normalized stem and the original final extension in lower case. The stem is the original name without its extension, transformed in this order:

1. UTF-8 text that was mis-decoded as Windows-1252 is repaired, so `Obraz Å¼Ã³Å‚w` becomes `Obraz żółw`. Text that does not decode this way exactly is kept, so correct names such as `Café` or `żółw` never change. Characters already replaced by `�` cannot be repaired.
2. Unicode is normalized to NFC.
3. Leading and trailing whitespace is removed.
4. Every run of whitespace, including no-break spaces, becomes a single `_`.

So `2006/10/Obraz 002 .JPG` captured at 2006-10-19 08:22:40 becomes `20061019-082240.Obraz_002.jpg`.

A date at the start of the stem that only repeats the name date is left out, together with the separators after it. `_`, `-` and whitespace are separators, so a name such as `20180630 IMG-0101.JPG` (as some photo exports name iPhone photos) keeps only `IMG-0101`, but a counter in parentheses right after the day or the full time after it, or digits after a dot that end the stem, are kept without the day and the parentheses or dot. The day may be written as `yyyyMMdd` or `ddMMyyyy`, and a day and time as `yyyy-MM-dd HH.mm.ss` (as Dropbox Camera Upload names photos), `IMG_yyyyMMdd_HHmmss` or `VID_yyyyMMdd_HHmmss` (as Android cameras do) `data-yyyy-M-d-H-mm-ss` (as some phone recorders do, without leading zeros), `yyyy-MM-dd-HHmmss` or `yyyy-MM-dd HH-mm-ss` (as voice recorder exports do), `yyyyMMdd HH.mm.ss` (as some photo exports do) or `yyyyMMddHHmmss` with no digit after it (as some phone video apps do), each judged like `yyyyMMdd_HHmmss` and kept as written when it does not match. A leading `yyyyMMdd_HHmmssfff_iOS` (as OneDrive names iPhone camera uploads) is a UTC time: it is converted to the configured `timezone` first, then judged the same way. When it does not match there, it is judged at every other offset of whole quarter hours from UTC−12:00 to UTC+14:00, since a phone takes the time zone it is in on a trip. A leading `yyyyMMdd_HHmmssfff` with no digit after it (as the Pixel camera names photos, sometimes with `.NIGHT` or another mode after it) is a UTC time as well, converted to the configured `timezone` only; a mode after a dot is kept without the dot. A leading `WP_yyyyMMdd_nnn` (as Windows Phone cameras name photos) is judged as `yyyyMMdd_nnn`, so only the counter `nnn` is kept. A leading `WP_yyyyMMdd_HH_mm_ss_SmartShoot` (as the Windows Phone Smart Shoot lens names a photo it saves after combining a burst) is left out down to `SmartShoot` when its time is from one second before the capture time to a minute after it. Likewise a leading `yyyyMMdd_HH_mm_ss_` before `Selfie`, `Pro`, `Smart` or `Rich` (as the Lumia Camera app names photos taken in those modes) is left out when its time is from four seconds before the capture time to two minutes after it. A stem of only `yyyyMMdd_HH_mm_ss`, as the same app names a photo taken without a mode, is left out in the same window. A stem of only `yyyyMMdd_HHmmss` (or with a space instead of `_`) that is later than the capture time by more than three seconds is the time a phone gallery saved the photo again, as Xiaomi phones name an edited or re-saved copy, and is left out too: the copy gets the capture time alone, or the next free `-N` suffix next to the original. So is such a stem followed by `_` and a counter from `01` to `09` (as the Mi Note 10 Pro gallery names a photo it saves again) when it is more than three seconds and at most two minutes later than the capture time. A screenshot named `Screenshot_yyyyMMdd-HHmmss_app` or `Screenshot_yyyyMMdd_HHmmss_app`, with or without the app (as Android phones name screenshots), keeps only `Screenshot` and the app when its time is from fifteen seconds before the capture time to three seconds after it, since the phone writes the EXIF time when it saves the image. A name `dji_mimo_yyyyMMdd_HHmmss_rest` (as the DJI Mimo app names photos and videos it saves) keeps only `rest` when its day and time are from ten seconds before the capture time to three seconds after it. So does `DJI_yyyyMMddHHmmss_rest` (as DJI drone cameras name photos and videos). A counter followed by `_`, a day or a range of days in one month written `d[-d].M.yyyy` and optionally `_` and a title (as album exports name photos, for example `001_15-17.08.2014_Kazimierz`) keeps only the counter when the capture day is in that range. A copy marker that ends the stem, whitespace and digits as file managers add to a second copy, is left out together with such a date when something else remains, so the copy gets the original's name with the next free `-N` suffix: `20061020_001 1.jpg` becomes `20061020-201154-1.001.jpg` next to `20061020-201154.001.jpg`. A stem of only a matching `yyyyMMdd_HHmmss` (or with `IMG_` or `VID_` before it, as Android cameras name photos and videos) followed by a copy marker, a number of one or two digits without a leading zero after whitespace, in parentheses, after `_` (as Samsung phones name a second photo taken in the same second) or after `~` (as the Google Photos editor names an edited copy), is left out whole: `20061020_201154 1.jpg`, `20061020_201154_1.jpg` and `20061020_201154~2.jpg` become `20061020-201154-1.jpg` (and `IMG_20061020_201154_1.jpg` too) next to `20061020-201154.jpg`, while a counter with a leading zero such as `20061020_201154 001.jpg` is kept. A name `IMGyyyyMMddHHmmss` or `VIDyyyyMMddHHmmss` (as some Android cameras name photos and videos, without `_`) followed by such a copy marker, with its time from ten seconds before the capture time to three seconds after it, keeps the stem without the marker as the original has it: `IMG20061020201154 1.jpg` becomes `20061020-201154-1.IMG20061020201154.jpg` next to `20061020-201154.IMG20061020201154.jpg`. For files captured at 2006-10-20 20:11:54:

| Stem starts with | Original name | Normalized name |
| --- | --- | --- |
| The same day | `20061020_DSCN1111.MOV` | `20061020-201154.DSCN1111.mov` |
| The same day written as `ddMMyyyy` | `20102006_DSCN1111.MOV`, `20102006.jpg` | `20061020-201154.DSCN1111.mov`, `20061020-201154.jpg` |
| The same day, or day and time, and a counter in parentheses | `20061020(002).jpg`, `20102006(002).jpg`, `20061020_201154(002).jpg` | `20061020-201154.002.jpg` |
| The same day and a counter after a dot | `20061020.2.jpg`, `20102006.2.jpg` | `20061020-201154.2.jpg` |
| The same day, a dot and anything but digits | `20061020.DSCN1111.jpg`, `20061020.2_kopia.jpg` | `20061020-201154.20061020.DSCN1111.jpg`, `20061020-201154.20061020.2_kopia.jpg` |
| The same day and anything else in parentheses | `20061020(kopia).jpg` | `20061020-201154.20061020(kopia).jpg` |
| The same day and full time (`HHmmss`), or a time up to three seconds later or ten seconds earlier | `20061020_201154_001.jpg`, `20061020_201157_001.jpg`, `20061020_201144_001.jpg` | `20061020-201154.001.jpg` |
| The same day and time written as `yyyy-MM-dd HH.mm.ss` | `2006-10-20 20.11.54.jpg`, `2006-10-20 20.11.54_DSCN1111.jpg` | `20061020-201154.jpg`, `20061020-201154.DSCN1111.jpg` |
| The same day and time written as `IMG_yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss`, `data-yyyy-M-d-H-mm-ss` or `yyyy-MM-dd-HHmmss` | `IMG_20061020_201154.jpg`, `VID_20061020_201155_HDR.mp4`, `data-2006-10-20-20-11-54.3gp`, `2006-10-20-201154.m4a` | `20061020-201154.jpg`, `20061020-201154.HDR.mp4`, `20061020-201154.3gp`, `20061020-201154.m4a` |
| The same day and time in UTC written as `yyyyMMdd_HHmmssfff_iOS` (Europe/Warsaw, UTC+2 in October) | `20061020_181154000_iOS.jpg`, `20061020_181154000_iOS_HDR.jpg` | `20061020-201154.jpg`, `20061020-201154.HDR.jpg` |
| The same day and time in UTC written as `yyyyMMdd_HHmmssfff_iOS`, taken by a phone in another time zone (UTC+3) | `20061020_171154000_iOS.jpg` | `20061020-201154.jpg` |
| The same day and time in UTC written as `yyyyMMdd_HHmmssfff`, as the Pixel camera names photos, also before a mode after a dot (Europe/Warsaw, UTC+2 in October) | `20061020_181154123.jpg`, `20061020_181154123.NIGHT.jpg` | `20061020-201154.jpg`, `20061020-201154.NIGHT.jpg` |
| The same day with a Windows Phone counter, `WP_yyyyMMdd_nnn` | `WP_20061020_001.jpg`, `WP_20061020_001_HDR.jpg` | `20061020-201154.001.jpg`, `20061020-201154.001_HDR.jpg` |
| A Windows Phone Smart Shoot photo, `WP_yyyyMMdd_HH_mm_ss_SmartShoot`, saved up to a minute later or one second earlier | `WP_20061020_20_12_30_SmartShoot.jpg` | `20061020-201154.SmartShoot.jpg` |
| A Lumia Camera mode photo, `yyyyMMdd_HH_mm_ss_Selfie`, `_Pro`, `_Smart` or `_Rich`, also with the `WP_` prefix of the phone's own copy, saved up to two minutes later or four seconds earlier | `20061020_20_13_10_Selfie.jpg`, `20061020_20_11_55_Pro.jpg`, `WP_20061020_20_11_55_Pro.jpg` | `20061020-201154.Selfie.jpg`, `20061020-201154.Pro.jpg`, `20061020-201154.Pro.jpg` |
| The same day and time written as `yyyyMMdd HH.mm.ss` | `20061020 20.11.55.jpg` | `20061020-201154.jpg` |
| A Lumia Camera photo without a mode, only `yyyyMMdd_HH_mm_ss`, saved up to two minutes later or four seconds earlier | `20061020_20_11_50.jpg` | `20061020-201154.jpg` |
| Only a day and time saved more than three seconds later, `yyyyMMdd_HHmmss`, next to the original captured at 20:11:54 and alone | `20061020_201230.jpg`, `20061021_093000.jpg` | `20061020-201154-1.jpg`, `20061020-201154.jpg` |
| The same with `_01` to `_09` after it, saved up to two minutes later, alone and next to the original | `20061020_201230_01.jpg` | `20061020-201154.jpg`, `20061020-201154-1.jpg` |
| An Android screenshot taken up to fifteen seconds before the capture time, with and without the app | `Screenshot_20061020-201150_Maps.jpg`, `Screenshot_20061020_201154.jpg` | `20061020-201154.Screenshot_Maps.jpg`, `20061020-201154.Screenshot.jpg` |
| A DJI Mimo or DJI camera name with a matching day and time | `dji_mimo_20061020_201154_0_1748714238879_photo.jpg`, `DJI_20061020201153_0001_D.MP4` | `20061020-201154.0_1748714238879_photo.jpg`, `20061020-201154.0001_D.mp4` |
| A copy marker after a date that is left out, next to the original | `20061020_001 1.jpg`, `20061020_001 (2).jpg` | `20061020-201154-1.001.jpg` |
| A copy marker after a matching full time, next to the original | `20061020_201154 1.jpg`, `20061020_201154_1.jpg`, `20061020_201154~2.jpg`, `IMG_20061020_201154_1.jpg` | `20061020-201154-1.jpg` |
| A copy marker after a matching `IMGyyyyMMddHHmmss`, next to the original | `IMG20061020201154 1.jpg` | `20061020-201154-1.IMG20061020201154.jpg` |
| A copy marker after a full time, with the copy listed before the original in path order (`20240728_114232 1.heic`, `20240728_114232.heic`) | the original and its copy | the original takes `20240728-114232.heic`, the copy `20240728-114232-1.heic`, whatever the order |
| A counter, a range of days that holds the capture day and a title, `nnn_d-d.M.yyyy_title` | `001_19-21.10.2006_Kazimierz.jpg`, `001_20.10.2006.jpg` | `20061020-201154.001.jpg` |
| A day and time written as `yyyy-MM-dd HH.mm.ss` more than three seconds later or ten seconds earlier than the capture time | `2006-10-20 20.11.58.jpg` | `20061020-201154.2006-10-20_20.11.58.jpg` |
| The same day and a shorter number, which may be a counter | `20061020_2011.jpg`, `20061020_0012.jpg` | `20061020-201154.2011.jpg`, `20061020-201154.0012.jpg` |
| Nothing but the date | `20061020.jpg`, `20061020_201154.jpg`, `20061020 201154.jpg` | `20061020-201154.jpg` |
| The same day, a space and a name | `20061020 Wakacje.jpg` | `20061020-201154.Wakacje.jpg` |
| The same day and six digits more than three seconds later or ten seconds earlier than the capture time | `20061020_201158_001.jpg`, `20061020_201143_001.jpg` | `20061020-201154.20061020_201158_001.jpg`, `20061020-201154.20061020_201143_001.jpg` |
| A range of days, also when the last day is written alone | `20061020-20061022_Wycieczka.jpg`, `20061020-21.jpg` | `20061020-201154.20061020-20061022_Wycieczka.jpg`, `20061020-201154.20061020-21.jpg` |
| The same day, a hyphen and a counter that ends the stem: three digits, or one or two no greater than the day | `20061020-001.jpg`, `20061020-2.jpg` | `20061020-201154.001.jpg`, `20061020-201154.2.jpg` |
| A Google Camera burst or portrait photo, `BURSTyyyyMMddHHmmssfff`, with the same day and time | `00000IMG_00000_BURST20061020201154123_COVER.jpg`, `00000PORTRAIT_00000_BURST20061020201154123.jpg` | `20061020-201154.00000IMG_00000_BURST_COVER.jpg`, `20061020-201154.00000PORTRAIT_00000_BURST.jpg` |

A time up to three seconds later or ten seconds earlier still counts as the capture time, because names given by Dropbox Camera Upload and phone cameras can be a few seconds later than the time in the photo, and a phone recorder named a video one second earlier, the Lenovo K6 Note camera names photos two seconds earlier and the Mi Note 10 Pro names a photo when the shutter is pressed, up to six seconds before it writes the EXIF time; at midnight that time may belong to the neighbouring day (`20061021_000002_x.jpg` captured at 2006-10-20 23:59:59 becomes `20061020-235959.x.jpg`). A stem that starts with another day is kept whole too, so a difference from the capture date remains visible. Dates elsewhere in a name (such as `Foto_20261202_230315.jpg`), and `IMG_` with a day alone (`IMG_20061020.jpg`), are kept unchanged, except a matching day and time after `BURST`, which Google Camera adds to every photo of a burst. A name without an extension that holds nothing but the date keeps its stem. A file renamed earlier with such a day kept, such as `20061020-201154.20061020_Wakacje.jpg`, is listed as a format fix to `20061020-201154.Wakacje.jpg`.

If the name is already taken by another file in the folder (compared case-insensitively) or proposed for another file there, the lowest free suffix is used: `20200512-143015-1.IMG_1234.jpg`. A file whose stem is empty after normalization gets no name.

A candidate whose capture month is not allowed in its folder gets no name. It is listed as **misplaced**: in a month folder together with the folder that matches its capture date, in an event folder together with the three allowed months. A file that already has a date prefix whose month is not allowed is listed as misplaced too, with `filename` as its date source; its metadata is not read.

A file that already has a date prefix followed by a stem and an extension, whose prefix month is allowed, but whose name differs from its normalized name (spaces, an upper-case extension, mis-decoded letters, a `-N` suffix that is no longer needed, or a stem that starts by repeating the prefix date, such as `20061020-201154.20061020_DSCN1111.mov`) is listed as a **format fix**. Its normalized name keeps the date from the prefix. No two format fixes or proposals in a folder get the same name. Format fixes come from paths alone, so they are counted in full and returned even when exiftool is unavailable.

Files are examined in relative-path order, and each list holds the first 100 matching files. A list is marked truncated when a 101st file matches. Only format fixes report a total; for the other two lists reading stops once both are truncated, so the remaining candidates are not read. Lists are available while the first full pass is still running: they are computed from the files found so far, starting at most about 10 s after the first ones, and computed again as the pass finds more. The pass visits folders in path order, so early entries are usually close to the final ones, but the lists, truncation flags and `format_fixes_total` describe only part of the library until the pass has ended, and a list can briefly get shorter when a computation starts again. Until a computation that started after the first pass has finished, `state` is `computing`, format fixes are returned at once and the other lists as they are found. A list never contains a file the index no longer holds: a file renamed or moved since the lists were computed is left out at once. When the index changes during a computation, that computation is abandoned and a new one starts from the current index once the changes settle; capture dates already read are reused, so during a long first computation the next files appear a few seconds after the listed ones are renamed. Files found by the first full pass and a later full pass that changes nothing do not abandon a computation, they only cause another one after it; the end of the first pass does abandon it, so that the next one covers the whole library. Lists are computed on a separate thread that directory traversal never waits for, though reading capture dates during the first pass shares the disk with it. After the first pass, the lists are recomputed about 2 s after each full pass or index change settles (at most 10 s during a continuous burst). One persistent `exiftool -stay_open` process reads files in batches, and results are cached in memory by path, size and modification time, so unchanged files are not read again. Before each read, the path is checked like `get_file_info` (confinement, regular file, no links), and names containing line breaks are skipped.

`get_rename_candidates()` returns:

| Field | Meaning |
| --- | --- |
| `state` | `pending` (no computation has started yet, e.g. in the first seconds), `computing` (also between computations until the first one over the whole library has finished), `ready`, or `unavailable` (exiftool cannot run or computation failed; see `error`). |
| `index_revision`, `computed_revision` | The index revision now and the revision the lists were computed from (`null` until a computation that started after the first full pass has finished). |
| `current` | True only when the lists are `ready`, the root is verified and no index change is waiting to be applied. |
| `verified` | True when the index state is `ready` or `reconciling`, that is when it has `verified_at`. |
| `rename_candidates` | Up to 100 entries with `relative_path`, `proposed_name`, `capture_time` (local, ISO 8601 without offset) and `source_tag` (the exiftool `group:tag` the date came from). |
| `rename_candidates_truncated` | More files qualify than are listed. |
| `misplaced` | Up to 100 entries with `relative_path`, `capture_time`, `source_tag` (`filename` for a date taken from the name's prefix) and either `expected_folder` (`yyyy/MM`, month folders) or `allowed_months` (three `yyyy/MM` values, event folders). |
| `misplaced_truncated` | More misplaced files exist than are listed. |
| `format_fixes` | Up to 100 entries with `relative_path` and `proposed_name`. |
| `format_fixes_truncated` | More format fixes exist than are listed. |
| `format_fixes_total` | The number of format fixes in the root. |
| `error` | A root-relative explanation when `state` is `unavailable`, otherwise `null`. |

If exiftool is missing, this tool reports `unavailable` (still with format fixes), and `rename_media_file` refuses renames that need a capture date; indexing and every other tool keep working. Lists may briefly mention a file that was just renamed or deleted; `rename_media_file` revalidates the live filesystem and never overwrites.

### Naming rules for rename_media_file

`rename_media_file` enforces the naming rule of the dated library before it touches the filesystem:

| Source path | Accepted destination |
| --- | --- |
| `yyyy/MM/<file>`, or `<file>` at any depth below `yyyy/MM` | Only the file's normalized name in the same folder. |
| `yyyy/<file>` | None: no naming rule is defined there yet, so every rename is refused. |
| Anything else | Any same-folder name, as before. |

In the dated library:

- For a file without a date prefix, the date in the destination must be its capture date. The tool reuses the date cached by `get_rename_candidates` when the file's size and modification time are unchanged, and otherwise reads that one file with exiftool. The rename is refused when the file has no usable capture date or exiftool is unavailable.
- A file with a date prefix keeps that date and may only be renamed to its normalized form (a format fix). No metadata is read.
- The rename is refused when the date is not allowed in the file's folder (move the file first), when the file already has its normalized name, or when its stem is empty after normalization.
- The `-N` suffix of the expected name is chosen against the folder's current entries on disk, so renaming several files of one folder in a row does not depend on the index catching up. The same name with any other free `-N` suffix is accepted too, so proposals that `get_rename_candidates` numbered can be applied in any order.
- A name that has only a word without a dot after the date prefix (`20200501-120000.JPG`, or a short name such as `20261202-230315.jpg`) is left as it is and cannot be renamed.
- A change of extension case only (`….JPG` to `….jpg`) works on case-insensitive filesystems such as Windows drives mounted in WSL.

A refused rename is reported as a tool error that names the expected path, for example `In the dated library 2003/08/HPIM0225.JPG may only be renamed to its normalized name: 2003/08/20030825-155628.HPIM0225.jpg`, or says why the file cannot be renamed. Nothing changes on disk or in the index.

### Telemetry

The server can export OpenTelemetry traces, logs and metrics over OTLP/HTTP. In the dev container setup this is on, and the Aspire Dashboard shows the data live at <http://localhost:18888>. Start or update both containers on the host from the repository root:

```bash
docker compose -f .devcontainer/docker-compose.yml up -d --build media-mcp telemetry
```

Telemetry is on only when `OTEL_EXPORTER_OTLP_ENDPOINT` is set and `OTEL_SDK_DISABLED` is not `true`, so a server started over stdio exports nothing by default. The other standard `OTEL_*` variables, such as `OTEL_SERVICE_NAME`, `OTEL_BSP_SCHEDULE_DELAY` and `OTEL_METRIC_EXPORT_INTERVAL`, apply as well; `docker-compose.yml` shortens the export intervals for live viewing. The server works normally while the endpoint is unreachable: it logs each batch it gives up on to stderr, and waits at most 3 seconds at shutdown to send what is left.

| Span | Meaning |
| --- | --- |
| `tools/call <tool>` | One MCP tool call, opened by the MCP SDK (other requests, such as `tools/list`, get one too). Tools that work on files add `media.path`, or `media.source_path` with `media.destination_path` for a rename and `media.destination_folder` for a move, as the client sent them. |
| `index.acknowledge_mutation` | The part of a rename or move spent waiting for the index to record it. |
| `index.full_pass`, `index.light_pass` | One index pass, with its outcome (`completed`, `incomplete`, `failed` or `cancelled`) and counts of files, directories and errors. |
| `rename_candidates.compute` | One computation of the rename proposals, with its outcome (`ready`, `partial` when it started before the first full pass had ended, `unavailable`, or `abandoned` because the index changed or the server is stopping). |
| `exiftool.read_tags` | One exiftool batch, with the numbers of files requested and read. |

In Claude Code, `/telemetry <view>` opens a prepared view in the browser, for example `/telemetry tools`, `/telemetry errors` or `/telemetry index`; asking to see what the server is doing works as well. The views are defined in `../.agents/skills/telemetry/`.

Log messages written during a span carry its trace ID, so the dashboard can show the logs of a trace. The server logs the end of every tool call (as a warning with the reason when it fails), of every full index pass and of every successful computation of the rename proposals. A light pass is logged only when it listed files or met errors, because most find nothing.

A span is exported when it ends, so the first full pass of a large library appears only once it has finished.

| Metric | Meaning |
| --- | --- |
| `mcp.server.operation.duration` | Duration of tool calls, by tool and error type |
| `media.index.pass.duration` | Duration of index passes, by kind and outcome |
| `media.exiftool.duration` | Duration of exiftool batches |
| `media.index.files`, `media.index.size` | Files and bytes in the index |

Spans and log messages contain media-relative paths and file names; metrics never do. The dashboard needs no login and keeps data in memory only, so restarting its container clears it. Its port is published on the host's loopback interface only, but anyone using that computer, and every program in the `dev` container (at `http://telemetry:18888`, including its `/api/telemetry/` read API), can read the data.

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