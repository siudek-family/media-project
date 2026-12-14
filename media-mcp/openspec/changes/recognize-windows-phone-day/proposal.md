# Proposal

## Why

Windows Phone cameras name photos `WP_yyyyMMdd_nnn`, the day and a counter ([Windows Central forum](https://forums.windowscentral.com/threads/camera-filenaming-convention.238102)). The library holds at least 28 such photos in `2013/03`–`2013/05`, and their proposals repeat the day: `WP_20130319_001.jpg` would become `20130319-093616.WP_20130319_001.jpg`. The user chose to keep only the counter: `20130319-093616.001.jpg`.

## What Changes

- A stem that starts with `WP_yyyyMMdd_` and three digits is judged as if written `yyyyMMdd_nnn`, under the existing rules for a leading day: when the day matches, only the counter and the rest are kept.
- When it does not match, the stem is kept as written.
- The later Windows 10 Mobile form `WP_yyyyMMdd_HH_mm_ss_Pro` is not recognized and keeps its stem.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a leading Windows Phone day and counter is left out down to the counter.

## Impact

- `media_server/normalization.py`: the Windows Phone form in `without_matching_date`.
- `README.md` and the `get_rename_candidates` description.
- `tests/test_normalization.py`.
- No change to the MCP tool signatures, configuration or the index.
