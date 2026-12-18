# Proposal

## Why

Photos exported from an iPhone in 2018 and 2019 are named `yyyyMMdd IMG_nnnn.JPG`, with a space after the day: `20180630 IMG-0101.JPG`, `20180805 IMG_0019.JPG`, `20180909 IMG_0145.mp4`. A space next to a leading day kept the stem, so such a file became `20180630-133911.20180630_IMG-0101.jpg`, with the day twice. In that name the space is an `_`, so the next scan listed it as a format fix to `20180630-133911.IMG-0101.jpg`: every file was renamed twice. The library holds at least 30 such names, mostly from 2018 and 2019.

## What Changes

- Whitespace after a leading day, and after a full time that follows it, separates like `_` and `-`. `20180630 IMG-0101.JPG` becomes `20180630-133911.IMG-0101.jpg` at once, which is the name the format fix gave in a second step.
- A day that differs, another six-digit time and a day range such as `20061020 - 21 Wycieczka` keep the stem as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: whitespace after a matching leading day no longer keeps the stem.

## Impact

- `media_server/normalization.py`: `without_matching_date` judges the stem with whitespace as `_`, and returns it as written when nothing is left out.
- `README.md` and the `get_rename_candidates` description.
- Format fixes do not change: they already judged the `_` written for a space as a separator.
- `20141026 1.jpg`, only a day and a copy marker, becomes `20141026-094654.1.jpg`, the name its format fix gave before.
