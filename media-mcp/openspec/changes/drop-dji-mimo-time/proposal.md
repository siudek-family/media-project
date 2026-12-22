# Proposal

## Why

The DJI Mimo app names the photos and videos it saves `dji_mimo_yyyyMMdd_HHmmss_0_<timestamp>_photo.jpg`, `..._video.mp4` and so on. The name is proposed whole after the capture time, `20250531-190116.dji_mimo_20250531_190116_0_1748714238879_photo.jpg`, so the day and time appear twice. For photos the EXIF time matches the time in the name to the second, or is one second off. The library holds 7 such photos from 2025/05 and 2025/06, and the user decided that the repeated day and time should be left out.

## What Changes

- A stem `dji_mimo_`, a day `yyyyMMdd`, `_`, a time `HHmmss`, `_` and more text keeps only that text when the day and time are from ten seconds before the capture time to three seconds after it, the window that other names use.
- A time outside the window, another day, digits right after the time, an empty rest and other prefixes such as `dji_export_` are judged as before. DJI Mimo videos whose name time differs from the capture time by more than the window therefore still keep the whole stem.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the day and time in a DJI Mimo name are left out when they match.

## Impact

- `media_server/normalization.py`: one more check in `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
