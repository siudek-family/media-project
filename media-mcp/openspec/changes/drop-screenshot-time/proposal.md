# Proposal

## Why

Android phones name a screenshot by the day and time it was taken and the app on screen: `Screenshot_20221017-213359_Maps.jpg`, or `Screenshot_20241018_081733_Zepp Life.jpg` on newer phones. The name is proposed whole after the capture time, `20221017-213359.Screenshot_20221017-213359_Maps.jpg`, so the day and time appear twice. The EXIF time is written when the phone saves the image, from the same second to 11 seconds after the time in the name. The library holds 48 such screenshots with an EXIF time, from 2022 to 2024, and the user decided that they keep only `Screenshot` and the app.

## What Changes

- A stem `Screenshot_`, a day `yyyyMMdd`, `-` or `_`, a time `HHmmss` and optionally `_` and the rest keeps only `Screenshot` and the rest when the time is from fifteen seconds before the capture time to three seconds after it. Whitespace in the app becomes `_` as in any stem.
- A time outside the window, another day, digits or letters right after the time, and other words before the date are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the time in an Android screenshot name is left out when it matches.

## Impact

- `media_server/normalization.py`: one more check in `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
