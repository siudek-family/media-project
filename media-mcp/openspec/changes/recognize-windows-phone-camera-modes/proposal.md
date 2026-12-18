# Proposal

## Why

The Lumia 640 XL saved many photos taken in the Pro mode twice: `20160426_14_21_45_Pro.jpg` and the phone's own copy `WP_20160426_14_21_45_Pro.jpg`, the same picture with the same size but other bytes. The library holds 190 such `WP_` copies, mostly in 2016 and 2017. The camera mode rule leaves out the date only without the prefix, so the copy would become `20160426-142146.WP_20160426_14_21_45_Pro.jpg`, which repeats the date. The user chose to give the copy the name of the photo with the next `-N` suffix, `20160426-142146-1.Pro.jpg`.

Four Pro mode files written in 2016, such as `20160615_14_41_25_Pro.jpg` captured at 14:41:28, carry a name time two or three seconds before the capture time, beyond the one second the rule allows. The user chose to widen the window to three seconds before.

About 1260 files end in a Windows copy marker such as ` (2)`: nine in `2016/03`, such as `20160308_001 (2).jpg`, which a second phone took, and 1220 in `2025/03`. The rule for a copy marker knows only whitespace and digits, so `20160308_001 (2).jpg` would become `20160308-083301.001_(2).jpg`. The user chose to treat ` (N)` like ` N`.

## What Changes

- A leading `WP_yyyyMMdd_HH_mm_ss_` before `Selfie`, `Pro` or `Smart` is left out like `yyyyMMdd_HH_mm_ss_`, with the same window.
- The window of the camera mode rule starts three seconds before the capture time instead of one.
- A trailing copy marker may also be whitespace and digits in parentheses.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a camera mode name with the `WP_` prefix keeps only the mode, and the window starts three seconds before the capture time; a copy marker may be written ` (N)`.

## Impact

- `media_server/normalization.py`: the camera mode pattern and window in `without_matching_date`, and the copy marker pattern of `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
- Files already renamed with the long stem become format fixes.
