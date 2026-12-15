# Proposal

## Why

The Windows Phone Smart Shoot lens takes a burst of shots that the user looks through and combines into one photo ([Windows Central](https://www.windowscentral.com/smart-shoot-nokia-helping-you-put-your-best-photo-forward), [Windows Blog](https://blogs.windows.com/devices/2013/05/14/smarter-and-brighter-imaging-on-the-nokia-lumia-925/)). It names the result `WP_yyyyMMdd_HH_mm_ss_SmartShoot`, with the time the photo was saved, 16–35 seconds after the capture time in the library. The library holds at least 5 such photos in `2013/07`–`2013/08`, and their proposals repeat the date: `WP_20130727_17_00_11_SmartShoot.jpg` would become `20130727-165947.WP_20130727_17_00_11_SmartShoot.jpg`. The user chose to keep only `SmartShoot`: `20130727-165947.SmartShoot.jpg`.

## What Changes

- A stem that starts with `WP_yyyyMMdd_HH_mm_ss_SmartShoot` loses everything before `SmartShoot` when the written time is from one second before the capture time to a minute after it.
- Otherwise the stem is kept as written.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a leading Windows Phone Smart Shoot date and time is left out down to `SmartShoot`.

## Impact

- `media_server/normalization.py`: the Smart Shoot form in `without_matching_date`.
- `README.md` and the `get_rename_candidates` description.
- `tests/test_normalization.py`.
- No change to the MCP tool signatures, configuration or the index.
