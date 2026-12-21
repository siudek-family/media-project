# Proposal

## Why

An Android camera marks a second copy of a photo or video by a copy marker after the full name: `IMG_20230608_121610_1.jpg` next to the original `IMG_20230608_121610.jpg`, and `VID_20230612_053228 1.mp4` next to `VID_20230612_053228.mp4`. A copy marker after a bare `yyyyMMdd_HHmmss` is already left out whole and replaced by `-N`, but the `IMG_` and `VID_` prefix keeps the stem from matching, so the six photos of the 2023 Cyprus trip and one video were proposed as `20230607-082902.1.jpg` and `20230612-053228.1.mp4`, with the marker kept as part of the name. All seven have the original in the same folder, so the user decided that they get `-N` names like other copies.

## What Changes

- The stem of a copy marker rule (`yyyyMMdd_HHmmss` followed by whitespace, `_` or `~` and a number) may have `IMG_` or `VID_` before the day. When the time repeats the capture time, the file gets the capture time alone, or the next free `-N` suffix next to the original.
- A leading zero, letters after the number, and a time outside the window are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: `IMG_` and `VID_` may precede the full time of a stem with a copy marker.

## Impact

- `media_server/normalization.py`: `_FULL_TIME_COPY` and the docstring of `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
- Already prefixed names give no new format fixes.
