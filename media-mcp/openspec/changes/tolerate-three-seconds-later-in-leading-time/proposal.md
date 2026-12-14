# Proposal

## Why

A leading day and full time in a stem count as the capture time only when they are within one second of it, so names whose time is two or three seconds later than the capture time keep the repeated date in their stem. The user observed that the time written in a file name, when it differs, is later than the capture time, by up to three seconds. The only earlier case seen is the phone recorder file `2011/11/data-2011-11-6-17-50-58.3gp`, captured at 17:50:59, one second earlier.

## What Changes

- A day and full time at the start of a stem match the name date when they are from one second before it to three seconds after it, in place of one second either way. This holds for every form judged as `yyyyMMdd_HHmmss`: that form itself, `yyyy-MM-dd HH.mm.ss`, `IMG_`/`VID_yyyyMMdd_HHmmss` and `data-yyyy-M-d-H-m-s`. `20061020_201157_001.jpg` captured at 20:11:54 becomes `20061020-201154.001.jpg`.
- Across midnight the neighbouring day counts with its time inside that window: the next day for up to three seconds later, the previous day for one second earlier. A day without a time must still be the capture day.
- A time four or more seconds later, or two or more seconds earlier, keeps the stem.
- Files already renamed with the long names become format fixes with the short names, and `rename_media_file` accepts those renames.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a leading day and full time match from one second before to three seconds after the name date, for the `yyyyMMdd_HHmmss` form and the forms judged as it.

## Impact

- `media_server/normalization.py`: the tolerance offsets and the `without_matching_date` docstring.
- `media_server/server.py`: the `get_rename_candidates` description.
- `README.md`: the table of leading-date examples and the paragraph that explains the tolerance.
- `tests/test_normalization.py`: cases within the new window, and examples of a differing time moved outside it.
- No change to the MCP tool signatures, configuration or the index.
