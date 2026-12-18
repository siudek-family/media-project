# Proposal

## Why

The Lumia 640 XL named one photo of 2016-12-03, taken without a camera mode, `20161203_14_29_48.jpg`; its EXIF time is 14:29:51. The name has the form of a camera mode name without the mode, which no rule recognizes, so the photo would become `20161203-142951.14_29_48.jpg`, which repeats the time. It is the only such file in the library. The user chose to treat the bare form like a camera mode name.

## What Changes

- A stem of only `yyyyMMdd_HH_mm_ss` is left out when its time is in the camera mode window, from four seconds before the capture time to two minutes after it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a stem of only the Lumia Camera day and time is left out in the camera mode window.

## Impact

- `media_server/normalization.py`: one more case in the leading date check.
- `README.md` and the `get_rename_candidates` description.
- A copy of such a photo with a marker such as ` 1` keeps its stem, as copies whose stem would be empty do today.
