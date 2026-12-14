# Proposal

## Why

Android cameras name files `IMG_yyyyMMdd_HHmmss.jpg` or `VID_yyyyMMdd_HHmmss.mp4`, and a phone recorder in the library named videos `data-yyyy-M-d-H-mm-ss.3gp`, with no leading zeros. The rule only leaves out a date at the very start of a stem, so the eight such files in `2011/11` get names like `20111116-230040.IMG_20111116_230041.jpg` and `20111106-175059.data-2011-11-6-17-50-58.3gp`, which repeat the date. The user decided to treat these forms like the Dropbox form.

## What Changes

- A stem that starts with `IMG_` or `VID_`, then `yyyyMMdd_HHmmss`, is judged as if written `yyyyMMdd_HHmmss`, with the one-second tolerance: `IMG_20111116_230041.jpg` captured at 23:00:40 becomes `20111116-230040.jpg`.
- A stem that starts with `data-` and a date and time written `yyyy-M-d-H-m-s`, with one or two digits in each field after the year, is judged the same way: `data-2011-11-6-17-50-58.3gp` captured at 17:50:59 becomes `20111106-175059.3gp`.
- A stem in these forms that does not match keeps its whole stem as written, `IMG_` included. `IMG_` with a day but no time is kept too.
- In every other form, including `yyyy-MM-dd HH.mm.ss`, the seconds must end the number: `2010-08-28 17.59.385.jpg` keeps its stem, where it used to become `20100828-175938.1759385.jpg`.
- Files already renamed with the long names become format fixes with the short names.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: phone camera and recorder dates at the start of a stem are left out when they match.

## Impact

- `media_server/normalization.py`: the other date forms in `without_matching_date`.
- `media_server/server.py`: the `get_rename_candidates` description.
- `README.md`: the table of leading-date examples.
- `tests/test_normalization.py`: the new forms, their stability and format fixes.
- No change to the MCP tool signatures, configuration or the index.
