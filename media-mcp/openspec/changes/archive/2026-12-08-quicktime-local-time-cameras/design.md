# Design

## Context

`exiftool.py` reads a fixed list of date tags with `-G1`, so values arrive under `group:tag` keys, and `-api QuickTimeUTC=0` leaves the raw QuickTime values untouched. `normalization.capture_date(tags, zone)` walks `_TAG_PRIORITY`, whose boolean marks `QuickTime:CreateDate` and `Track(\d+):MediaCreateDate` as UTC to convert. `CaptureDateReader` caches results in memory per path, size and modification time; the zone comes from `MediaConfiguration.timezone` through `MediaFileService.timezone`.

Evidence from the motivating file: `exiftool -a -G1 -s -time:all DSCN1853.MOV` shows only `QuickTime:*`, `Track1:*` and `Track2:*` dates, all `2006:12:31 23:52:57`, and no EXIF or Nikon date tag. The exact group and spelling of its `Make` and `Model` are not yet known.

## Goals / Non-Goals

**Goals:**
- Per-file choice between UTC conversion and as-written for the two QuickTime tags, driven by a user-maintained camera list.
- No extra exiftool invocation and no change to the cache's lifetime rules.

**Non-Goals:**
- Guessing local time automatically (comparing with file modification time, or with `Keys:CreationDate` absence). Rejected by the user in favour of an explicit list.
- Writing corrected metadata into files.
- Pattern or prefix matching of models (`COOLPIX *`); exact names only.
- Reporting in `get_rename_candidates` whether a date was converted. `source_tag` stays as it is.

## Decisions

**D1. Read `-Make` and `-Model` in the same exiftool call.** Appending them to `DATE_TAGS` (renamed or extended to the tag arguments) costs nothing measurable and keeps one read per batch. With `-G1` they arrive under whatever group holds them (`IFD0:Make`, `UserData:Make`, `Nikon:Make`, ...), so matching uses every key whose tag part is `Make` or `Model`, not a fixed group. Alternative: a second `-Make -Model` read only for files whose date came from a QuickTime tag. Rejected: an extra round trip for every video, for no gain.

**D2. Camera as a frozen dataclass, list as a frozenset.** `LocalTimeCamera(make: str, model: str)` holds values already normalized with `strip().casefold()`. The configuration carries `frozenset[LocalTimeCamera]`, empty by default. A file matches when some pair `(make, model)` from its reported values, normalized the same way, is in the set. exiftool is asked to quote every JSON value (`-api StructFormat=JSONQ`), so a model such as `1.50` arrives as text rather than as the number 1.5. Exact equality keeps the rule predictable; case and whitespace are ignored because exiftool reports padded or differently cased values across groups.

**D3. `capture_date(tags, zone, local_cameras)` stays pure.** It first decides whether the file is from a listed camera, then walks `_TAG_PRIORITY` as now and skips the UTC conversion for the UTC-flagged tags when it is. The tag order and all other tags are unchanged. `CaptureDateReader` receives the set beside the zone at construction in `server.py`, as it receives the zone now.

**D4. Configuration key `quicktime_local_time` at top level,** parsed by a `_parse_local_time_cameras` helper next to `_parse_timezone`, added to the accepted key set and to its error message. A malformed value raises `MediaConfigurationError` naming the key, before indexing starts.

**D5. No cache invalidation logic.** The configuration is read only at startup and the cache lives in memory, so a restart with a new list recomputes every date. Within a process the list cannot change.

## Risks / Trade-offs

- [The listed make or model does not match what exiftool reports, so nothing changes] → README tells the user to copy the values from `exiftool -a -G1 -s -Make -Model <file>`; the user checks that `2006/12/DSCN1853.MOV` leaves the misplaced list after restart.
- [A file reports different makes or models in different groups] → any reported make combined with any reported model may match (D2); a false match needs both values to equal a listed camera, which is unlikely.
- [Listing a camera that stores UTC] → its videos get times one or two hours early. The list is the user's decision; the README states the consequence.
- [Videos already renamed with a shifted hour] → not detected: a prefixed name keeps its date (format fixes keep the prefix). Out of scope; the user renamed no Nikon video yet.

## Migration Plan

Deploy by rebuilding the `media-mcp` container. Configurations without the key behave as before. Rollback: remove the key or redeploy the previous image.
