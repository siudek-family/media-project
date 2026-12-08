# Proposal

## Why

The server treats QuickTime `CreateDate` and `MediaCreateDate` as UTC, as the QuickTime specification requires, and converts them to the configured time zone. Many older cameras ignore the specification and store local wall-clock time there, so their videos get capture times one or two hours late. A Nikon COOLPIX video recorded on New Year's Eve, `2006/12/DSCN1853.MOV` (QuickTime `CreateDate` `2006:12:31 23:52:57`, file modified `2006-12-31 23:52:56+01:00`, no EXIF and no other date tag), is reported as misplaced into `2007/01`, and the same shift would put a wrong hour into every normalized name of such videos. The tag itself carries no time zone, so the server cannot tell the two cases apart from the file alone: the user has to say which cameras store local time.

## What Changes

- New optional top-level configuration key `quicktime_local_time`: a list of cameras, each an object with a `make` and a `model` string, whose QuickTime `CreateDate` and `MediaCreateDate` hold local wall-clock time.
- The server reads each candidate's `Make` and `Model` together with its date tags. For a file whose make and model match a listed camera (case-insensitively, ignoring surrounding whitespace), QuickTime `CreateDate` and `MediaCreateDate` are used as written, without conversion. Files from other cameras keep the UTC conversion.
- The order of date tags does not change, and no other tag is affected. Files are never modified.
- Existing configurations without the key remain valid; a malformed list is a configuration error at startup.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the local-time requirement gains an exception for listed cameras, and the configuration requirements gain the `quicktime_local_time` list.

## Impact

- `media_server/config.py`: parse and validate `quicktime_local_time`.
- `media_server/exiftool.py`: also read `Make` and `Model`.
- `media_server/normalization.py`: `capture_date` decides per file whether QuickTime tags are UTC.
- `media_server/rename_candidates.py`, `media_server/server.py`: pass the camera list through.
- Tests for configuration, tag parsing and real exiftool reads; README section on rename candidates.
- After the server restarts with a new list, cached capture dates are rebuilt (the cache lives in memory only), so affected files get corrected dates and names.
