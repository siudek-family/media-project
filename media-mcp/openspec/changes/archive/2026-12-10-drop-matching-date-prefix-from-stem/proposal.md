# Proposal

## Why

Many files in the library already start with the day they were taken, for example `20061020_DSCN1111.MOV`. The normalized name keeps the whole old stem after the date prefix, so the day appears twice: `20061020-201154.20061020_DSCN1111.mov`. The rule that drops a repeated date covers only a stem that is exactly `yyyyMMdd_HHmmss`, so it does not help here.

## What Changes

- When the stem starts with the day of the name date, that day is left out and only the rest is kept: `20061020_DSCN1111.MOV` captured at 2006-10-20 20:11:54 becomes `20061020-201154.DSCN1111.mov`.
- A full time (`HHmmss`) that follows the day is left out too when it matches the name date: `20061020_201154_001.jpg` becomes `20061020-201154.001.jpg`. A shorter number is kept even when it matches part of the time, since it may be a counter: `20061020_20.jpg` becomes `20061020-201154.20.jpg`.
- Only `_` and `-` separate the date from the rest. After a space the stem is kept: `20061020 Wakacje.jpg` becomes `20061020-201154.20061020_Wakacje.jpg`.
- When nothing remains, the name is just the date prefix and the extension: `20061020.jpg` and `20061020_201154.jpg` become `20061020-201154.jpg`.
- The whole stem is kept, as today, when its day differs from the name date or when it holds a complete time that differs: `20061020_201155.jpg` becomes `20061020-201154.20061020_201155.jpg`. The difference stays visible.
- A day range such as `20061020-21_Wycieczka` is kept whole.
- The existing scenario for `20261202_230315_001.jpg` changes: its normalized name becomes `20261202-230315.001.jpg`.
- The rule is part of the normalized name, so proposals, format fixes and `rename_media_file` all follow it. A file already renamed to `20061020-201154.20061020_DSCN1111.mov` becomes a format fix.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the rule for a stem that repeats the name date is extended from an exact match to any matching leading date and time.

## Impact

- `media_server/normalization.py`: `normalized_name`.
- `media_server/server.py`: `get_rename_candidates` tool description.
- `tests/test_normalization.py`, `tests/test_server.py`: new cases and one changed expectation.
- `README.md`: naming sections.
- Files already renamed with a repeated day appear as format fixes after the next computation of the lists.
