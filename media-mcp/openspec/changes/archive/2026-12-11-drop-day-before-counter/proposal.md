# Proposal

## Why

Photos from an old phone in the library are named after their day followed by a counter in parentheses, such as `20080805(002).jpg`, or by their day written as `ddMMyyyy`, such as `04082008(002).jpg`. The leading-day rule recognizes only `yyyyMMdd` followed by `_`, `-` or the end of the stem, so these names keep the day twice: `20080805-181558.20080805(002).jpg` and `20080804-210907.04082008(002).jpg`. In `2008/08` alone 43 of the next 50 proposals look like this, and they fill every rename batch until the rule changes.

## What Changes

- A matching leading day directly followed by a number in parentheses is left out together with the parentheses, and the number is kept: `20080805(002).jpg` captured at 2008-08-05 18:15:58 becomes `20080805-181558.002.jpg`. Whatever follows the closing parenthesis is kept after the number.
- The leading day may also be written as `ddMMyyyy`. It is left out under the same rules as `yyyyMMdd`, but only when it equals the day of the name date: `04082008.jpg` captured at 2008-08-04 21:08:38 becomes `20080804-210838.jpg`, and `04082008(002).jpg` becomes `20080804-210907.002.jpg`.
- Everything else stays as it is. A day directly followed by anything other than `(digits)` keeps the stem (`20061020DSCN1111.jpg`), a day that differs from the name date keeps the stem, and parentheses that hold anything but digits keep the stem (`20080805(kopia).jpg`).
- The rule is part of the normalized name, so proposals, format fixes and `rename_media_file` all follow it. A file already renamed to `20080805-181558.20080805(002).jpg` becomes a format fix to `20080805-181558.002.jpg`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the requirement "A leading day that matches the name date is left out" is extended to a day written as `ddMMyyyy` and to a day directly followed by a counter in parentheses.

## Impact

- `media_server/normalization.py`: `without_matching_date` and its docstring.
- `media_server/server.py`: `get_rename_candidates` tool description.
- `tests/test_normalization.py`, `tests/test_server.py`: new cases.
- `README.md`: the table of leading-date examples.
- After the server is rebuilt, the 43 photos in `2008/08` get short names, and any file already renamed with such a repeated day appears as a format fix.
