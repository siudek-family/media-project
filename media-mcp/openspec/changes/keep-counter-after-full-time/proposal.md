# Proposal

## Why

Samsung galleries name a copy of a photo after its capture time with a counter in parentheses, `20180830_082214(0).jpg`. A counter in parentheses was kept alone only right after a matching day (`20080805(002).jpg` becomes `20080805-181558.002.jpg`), so after a matching full time the whole stem stayed and the name repeated the date: `20180830-082214.20180830_082214(0).jpg`. The user chose to keep the counter alone after a full time too.

## What Changes

- A counter in parentheses right after a matching leading day and full time is kept without the day, the time and the parentheses: `20180830_082214(0).jpg` becomes `20180830-082214.0.jpg`.
- A full time that differs, or parentheses that hold anything but digits, still keep the stem.
- The earlier scenario that kept `20061020_201154(0).jpg` whole is replaced.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a counter in parentheses after a matching full time is kept alone.

## Impact

- `media_server/normalization.py`: `_without_leading_days`.
- `README.md` and the `get_rename_candidates` description.
