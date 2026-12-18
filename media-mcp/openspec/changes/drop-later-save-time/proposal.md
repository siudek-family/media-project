# Proposal

## Why

Xiaomi phones (Redmi 4X, Mi Note 10 Pro) name a photo that the gallery saves again, edited or re-encoded, after the time of saving: `20171025_181755.jpg` keeps the EXIF capture time 18:17:10 of the original `20171025_181710.jpg`. The name therefore no longer repeats the capture time, so the copy became `20171025-181710.20171025_181755.jpg`. A scan of the library found about 30 such files from 2017 to 2022, saved from seven seconds to several days after the capture. Some are copies of a photo that is still there, others are the only version. The save time is only in the name, and the user does not want to keep it: the four copies already renamed this way were renamed by hand to `-1` names.

## What Changes

- A stem of only `yyyyMMdd_HHmmss`, or with whitespace instead of `_`, later than the capture time by more than the three seconds that still count as the same time is left out. The file gets the capture time alone, or the next free `-N` suffix next to the original.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a later save time as the whole stem is left out.

## Impact

- `media_server/normalization.py`: one more check in `normalized_name`, so prefixed names such as `20171025-181710.20171025_181755.jpg` become format fixes to `20171025-181710-1.jpg`.
- `README.md` and the `get_rename_candidates` description.
- A stem with more text, another form (`IMG_`, `_iOS`), a copy marker or an earlier time is judged as before.
