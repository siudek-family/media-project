# Proposal

## Why

The Lumia 640 XL names photos taken with Rich Capture like the other camera modes: `20161015_20_01_37_Rich.jpg`, captured at 20:01:38. The library holds 28 such files, one in `2016/07` and 27 in `2016/10`. The camera mode rule knows only `Selfie`, `Pro` and `Smart`, so the photo would become `20161015-200138.20_01_37_Rich.jpg`, which repeats the time. In `2016/10` each photo also has the phone's own copy `WP_…_Rich.jpg` and a smaller second version `… (2).jpg` of the same size in pixels, and the second version was proposed under the main name. The user chose to treat `Rich` as a camera mode like `Pro`.

## What Changes

- `Rich` is a camera mode like `Selfie`, `Pro` and `Smart`, with the same window and the same optional `WP_` prefix.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a camera mode name may also end in `Rich`.

## Impact

- `media_server/normalization.py`: the camera mode pattern.
- `README.md` and the `get_rename_candidates` description.
- The photo, its `WP_` copy and its ` (2)` version share the name `yyyyMMdd-HHmmss.Rich.jpg` with `-N` suffixes; which file gets which suffix is chosen at rename time.
