# Design

## Context

See proposal.md for motivation and `specs/media-filename-normalization/spec.md` for the required behavior. The index (`IndexView`) holds per-root records in a dict plus a sorted `keys` list and bumps `revision` on every `publish`. One worker thread (`IndexCoordinator`) owns traversal, notification hints and mutation acknowledgements. Traversal was recently tuned to save single `lstat` calls on slow mounts (WSL drvfs/9p), so anything that adds I/O to the worker would undo that work. The image is `python:3.15-slim` with no exiftool. Configuration parsing rejects unknown top-level keys.

## Goals / Non-Goals

**Goals:**
- Keep the index worker free of content reads; metadata work runs beside it and reads a snapshot.
- Make recomputation cheap enough to run after every notification-driven change: path filtering in memory, metadata cached, one long-lived exiftool process.

**Non-Goals:**
- Performing renames or moves; the existing `rename_media_file` stays the only way to change names.
- Stripping other date formats from original names, or reading metadata of files outside `yyyy/MM` folders.
- Persisting the metadata cache across restarts.

## Decisions

### D1. A separate candidate worker driven by index revisions

A new `CandidateWorker` thread per server (not per root) waits for a signal that `IndexView.publish` raises when a root's revision changes, plus the end-of-pass transition to verified. It debounces (about 2 s after the last change, at most 10 s during a continuous burst), takes a snapshot of the root's sorted keys and records, and recomputes both lists. It does nothing for a root whose first pass in this process has not been verified, so exiftool never competes with initial discovery. After that, it also runs during reconciliation, because cached metadata keeps those runs cheap.

*Alternative:* computing inside `IndexCoordinator._scan` while walking. Rejected: it would add content reads and exiftool latency to traversal and notification handling, and walk order is not path order.

### D2. Path filter on the in-memory snapshot

Candidates are keys matching `^(\d{4})/(0[1-9]|1[0-2])/([^/]+)$` whose name does not match `^\d{8}-\d{6}(-\d+)?\.`. The keys are already sorted in code-point order, which gives the deterministic order the spec requires without any extra sort.

### D3. One persistent exiftool process, batched requests

`exiftool -stay_open True -@ -` is started lazily on first need and kept for the server's life. Candidates are sent in batches of up to 20 per `-execute`, with these options:

```
-j -G1 -fast -api QuickTimeUTC=0 -charset filename=utf8
-EXIF:DateTimeOriginal -Keys:CreationDate -EXIF:CreateDate
-QuickTime:CreateDate -QuickTime:MediaCreateDate -H264:DateTimeOriginal
-XMP:DateCreated -PNG:CreationTime
```

The worker reads candidates in path order. Each list holds the first 10 qualifying files; an 11th sets the list's `truncated` flag. The walk stops after the batch in which both lists became truncated: the response reports "more than 10", not a total, so the remaining candidates need not be read. Until a root has its first complete result, the worker publishes the lists found so far after each batch, with `state` `computing`, so the first walk of a large library shows results early; later recomputations keep the previous complete result until the new one is ready. Stopping the worker abandons a walk between batches. Each response has a timeout. On timeout or a crash, the process is killed and restarted, and that batch's files are treated as having no usable date for this run, without being cached.

The group names that `-G1` reports were pinned by a spike (task 2.1) with exiftool 13.50, on files generated in the dev container: a JPEG with tags written by exiftool, a hand-built MP4, the same file as MOV with Keys added, a PNG, and a JPEG with all metadata stripped.

| Spec tag | `-G1` key | Time base | Observed |
|---|---|---|---|
| EXIF `DateTimeOriginal` | `ExifIFD:DateTimeOriginal` | local | yes |
| Keys `CreationDate` | `Keys:CreationDate` (value carries `+HH:MM`) | local as written | yes |
| EXIF `CreateDate` | `ExifIFD:CreateDate` | local | yes |
| QuickTime `CreateDate` | `QuickTime:CreateDate` | UTC | yes, `0000:00:00 00:00:00` when the movie header time is zero |
| QuickTime `MediaCreateDate` | `Track<N>:MediaCreateDate` (per track, e.g. `Track1`) | UTC | yes |
| H.264 `DateTimeOriginal` | `H264:DateTimeOriginal` | local as written | no sample (no MTS encoder available); group name from exiftool's tag documentation |
| XMP `DateCreated` | `XMP-photoshop:DateCreated` (any `XMP-*` group accepted) | local as written | yes, with and without an offset |
| PNG `CreationTime` | `PNG:CreationTime` | local | yes |

HEIC stores ordinary EXIF, so it reports the same `ExifIFD:` keys as JPEG; no HEIC sample could be generated to confirm this. A stripped JPEG returns only `SourceFile`. `MediaCreateDate` is matched across `Track<N>` groups, with the lowest track number winning.

*Alternative:* a Python library such as Pillow or pyexiv2. Rejected: none covers QuickTime Keys, H.264 SEI and XMP together as reliably as exiftool, and the user wants exiftool.

### D4. Tag priority and time zone handling in Python, not exiftool

Raw tag strings are parsed in Python in the order the spec defines. Zero and unparseable values are skipped. Offsets present in the value are dropped and the wall time is kept. Only QuickTime `CreateDate` and `MediaCreateDate` (UTC by specification) are converted with `zoneinfo` to the configured `timezone`. `QuickTimeUTC=0` keeps exiftool from doing its own conversion with the container's time zone. The result records which tag supplied the date, and the tool returns it (`source_tag`) so wrong guesses can be spotted.

### D5. Safety before each read

Immediately before a batch, each candidate is re-validated through the same root confinement and link checks as `get_file_info` (`lstat`, regular file, no link components). Paths containing a newline or carriage return are skipped, because the exiftool argument stream is line-based. Paths are passed as absolute validated paths, so they never start with `-`. Errors and logs use root-relative paths only.

### D6. In-memory metadata cache

The cache is a `dict[(root_id, relative_path)] -> (size_bytes, modified_at, result)`. Here `result` is a capture time with its source tag, or "no usable date". The worker uses a cached entry when size and mtime match the index record. Entries whose path is no longer indexed are dropped at the end of each recomputation. Nothing is persisted, matching the index's memory-only rule.

### D7. Collision resolution against the index

For a proposed name, the worker checks the index records of the same folder and the names already proposed in the current run. It picks the lowest `-N` suffix not in use. The live filesystem is not consulted: `rename_media_file` already refuses to overwrite, which covers races.

### D8. Tool response shape

`get_rename_candidates(root_id)` returns JSON:

```
{
  "root_id": "rodzinne",
  "state": "ready" | "pending" | "computing" | "unavailable",
  "index_revision": 412, "computed_revision": 412, "current": true, "verified": true,
  "rename_candidates": [{"relative_path": "2020/05/IMG_1234.JPG", "proposed_name": "20200512-143015.IMG_1234.jpg",
                         "capture_time": "2020-05-12T14:30:15", "source_tag": "EXIF:DateTimeOriginal"}],
  "rename_candidates_truncated": false,
  "misplaced": [{"relative_path": "2020/05/IMG_9.jpg", "capture_time": "2019-03-02T10:00:00",
                 "expected_folder": "2019/03", "source_tag": "EXIF:DateTimeOriginal"}],
  "misplaced_truncated": false,
  "error": null
}
```

`pending` means no list has been computed yet, for example while the first pass runs. `unavailable` is used when exiftool cannot be started, with `error` explaining why. `current` is true only when `computed_revision == index_revision` and the root is verified.

### D9. Configuration and dependencies

`parse_media_configuration` accepts an optional top-level `timezone` string, validated with `zoneinfo.ZoneInfo`, defaulting to `Europe/Warsaw`, and stores it in `MediaConfiguration`. The `tzdata` PyPI package is added so `zoneinfo` works in the slim image whether or not system zone data is installed. `libimage-exiftool-perl` is installed via apt in `Dockerfile` and in the dev container definition. The exiftool process is stopped in the server lifespan's shutdown path after the index worker.

## Risks / Trade-offs

- [exiftool on a slow mount reads more than headers for some formats, such as MOV with `moov` at the end, or MTS] → Only candidates are read, results are cached by size and mtime, and `-fast` avoids JPEG trailer scans.
- [No total count of qualifying files] → Truncation flags only say "more than 10". Counting would require reading metadata of every not-yet-normalized file in `yyyy/MM` folders, while stopping early limits reads when both lists fill up; a list with fewer than 10 entries still requires reading every candidate.
- [Lists computed during a reconciliation may be based on a partly refreshed index] → `current` and `verified` in the response make this visible; the next recomputation after the pass corrects it.
- [Wrong camera clock produces confident but wrong names] → Month mismatches go to the misplaced list instead of getting a name, and `source_tag` is exposed. Same-month clock errors remain undetectable.
- [UTC conversion uses one configured zone for videos shot abroad] → Accepted. Tags with explicit offsets (iPhone Keys) are preferred and avoid it.
- [Bounded path list sits beside the "no file enumeration tools" rule from `replace-file-listings-with-media-stats`] → The tool returns at most 20 selected paths for review and cannot enumerate a root. This is stated in the proposal as a deliberate exception.
- [A filename with a newline is never examined] → Accepted. Such names are pathological, and skipping them is safer than escaping the argument stream.

## Migration Plan

Additive: there are no configuration edits and no tool changes for existing clients. Rebuild the `media-mcp` image so it contains exiftool. Rolling back to the previous image removes the tool, and nothing persisted needs cleanup.
