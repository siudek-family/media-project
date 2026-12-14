# Proposal

## Why

Names written by Dropbox Camera Upload carry a time one second later than the capture time in the photo: `2010-08-27 17.19.26.jpg` was captured at 17:19:25. Change `recognize-more-date-prefixes` (design D3) kept such stems on purpose, so all ten `yyyy-MM-dd HH.mm.ss` files in the current batch (`2010/08`, `2010/09`) would get names like `20100827-171925.2010-08-27_17.19.26.jpg`, which repeat the date. The user decided to reverse D3 and accept a one-second difference for both ways of writing the time.

## What Changes

- A day and full time at the start of a stem match the name date when they are within one second of it, before or after, in both forms: `yyyyMMdd_HHmmss` and `yyyy-MM-dd HH.mm.ss`. `2010-08-27 17.19.26.jpg` captured at 17:19:25 becomes `20100827-171925.jpg`, and `20061020_201155_001.jpg` captured at 20:11:54 becomes `20061020-201154.001.jpg`.
- Across midnight the day of the time one second away counts too: `20061021_000000_x.jpg` captured at 2006-10-20 23:59:59 becomes `20061020-235959.x.jpg`. A day without a time must still be the capture day.
- A difference of two seconds or more keeps the stem, as before.
- Files already renamed with the long names become format fixes with the short names, and `rename_media_file` accepts those renames.
- The space rule (decision D7 of `drop-matching-date-prefix-from-stem`) is unchanged: `20091212 DSC_3096.jpg` still takes two renames.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: leading day and full time match within one second.

## Impact

- `media_server/normalization.py`: `without_matching_date` and its docstring.
- `media_server/server.py`: the `get_rename_candidates` description.
- `README.md`: the table of leading-date examples.
- `tests/test_normalization.py`: one-second cases, midnight cases, format fixes; examples of a differing time move from one to two seconds.
- No change to the MCP tool signatures, configuration or the index.
