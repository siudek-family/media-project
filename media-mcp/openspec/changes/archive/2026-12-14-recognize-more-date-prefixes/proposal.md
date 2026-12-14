# Proposal

## Why

Two kinds of names in the library still repeat their date after normalization, because the leading-date rules do not recognize their form. `2010-08-28 17.59.38.jpg` (the form Dropbox Camera Upload gives) would become `20100828-175938.2010-08-28_17.59.38.jpg`, and `20100826.2.JPG` (a day with a counter after a dot) would become `20100826-183504.20100826.2.jpg`. Four files in `2010/08` are held back for this, and the same forms are likely in later years.

## What Changes

- A stem that starts with the name date written as `yyyy-MM-dd HH.mm.ss` (a space or `_` between the day and the time) is treated like the same day and time written as `yyyyMMdd_HHmmss`: when both the day and the time match the name date exactly, they are left out under the existing rules. `2010-08-28 17.59.38.jpg` captured at 2010-08-28 17:59:38 becomes `20100828-175938.jpg`.
- When that time differs from the name date, even by one second, the stem is kept, as for a differing `yyyyMMdd_HHmmss` time. `2010-08-27 17.19.26.jpg` captured at 17:19:25 keeps its stem.
- A matching leading day, in either existing form, followed by a dot and digits that end the stem is treated as a counter, like `(002)`: `20100826.2.JPG` captured on 2010-08-26 at 18:35:04 becomes `20100826-183504.2.jpg`. A dot followed by anything else still keeps the stem (`20061020.DSCN1111.jpg`).
- Files already renamed with the long names are listed as format fixes with the short names, and `rename_media_file` accepts those renames.
- The `get_rename_candidates` tool description names the two new forms.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the leading-date rules also recognize `yyyy-MM-dd HH.mm.ss` and a dot counter after the day.

## Impact

- `media_server/normalization.py`: `without_matching_date` and its docstring.
- `media_server/server.py`: the `get_rename_candidates` description.
- `tests/test_normalization.py`: new cases for proposals, format fixes and stability.
- No change to the MCP tool signatures, configuration or the index.
