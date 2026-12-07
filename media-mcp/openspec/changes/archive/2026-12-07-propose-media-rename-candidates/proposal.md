# Proposal

## Why

Files in the dated part of the library (`yyyy/MM` folders) should be named `yyyyMMdd-hhmmss.<original name>` so that they sort chronologically, but many still carry camera or app names such as `IMG_1234.JPG`. Before the server offers to rename them, it must show which files qualify and what name each would get, and it must flag files whose capture date contradicts the folder they sit in.

## What Changes

- After each index pass, and after notification-driven index changes, the server picks rename candidates from the in-memory index by path alone. A candidate sits directly in a `yyyy/MM` folder at the root and its name does not already start with the normalized prefix.
- For candidates in relative-path order, the server reads the capture date from embedded metadata with exiftool. It uses the most common date tags first and the less common ones only as fallbacks. Each list shows the first 10 qualifying files and is marked truncated when there are more; reading stops once both lists are truncated.
- A file whose capture month matches its folder goes to the rename-candidate list with its proposed name: `yyyyMMdd-hhmmss.` (plus `-N` on collision), the original name, and the extension in lower case.
- A file whose capture month does not match its folder goes to a separate list of misplaced files, together with its capture date and the folder it belongs in.
- A new read-only MCP tool `get_rename_candidates(root_id)` returns both lists (each at most 10 entries) with their truncation flags and freshness. It performs no rename; renaming stays with the existing `rename_media_file`.
- Capture times stored in UTC (QuickTime) are converted to a configured time zone. A new optional top-level `timezone` configuration key defaults to `Europe/Warsaw`.
- Directory traversal itself still reads no file contents. Reading metadata becomes an explicit, bounded exception for candidates only, with results cached in memory by path, size and modification time.
- exiftool becomes a runtime dependency of the server image and the dev container. If it is missing, only the new tool reports an error, and the rest of the server works as before.

## Capabilities

### New Capabilities

- `media-filename-normalization`: Decides which media files qualify for a date-based filename, derives the capture date and proposed name from embedded metadata, detects files whose capture date contradicts their `yyyy/MM` folder, and exposes bounded lists of both through an MCP tool.

### Modified Capabilities

- `media-file-index`: Adds a requirement allowing one bounded kind of content read: embedded date metadata of rename candidates, after indexing has observed them and outside traversal and notification handling. Automatic indexing itself still reads no contents.

## Impact

- Code: new candidate selection, exiftool client and metadata cache in `media_server/`; hook from `IndexCoordinator` (pass end and published notification changes) to trigger recomputation; new tool in `server.py`; `timezone` parsing in `config.py`.
- Dependencies: system package `libimage-exiftool-perl` in `Dockerfile` and the dev container; time zone data (`tzdata`) for `zoneinfo` in the slim image.
- API: one new MCP tool. Existing tools are unchanged.
- Spec interplay: the in-flight change `replace-file-listings-with-media-stats` forbids file enumeration tools. The new tool returns at most 20 selected paths for review and does not enumerate a root or directory. This is a deliberate bounded exception.
- Performance: only candidates are read, the scan stops once each list has seen an 11th qualifying file, and a persistent exiftool process plus the cache keep repeated recomputation cheap on slow mounts.
