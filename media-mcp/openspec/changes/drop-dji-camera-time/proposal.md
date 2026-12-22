# Proposal

## Why

DJI drone cameras name photos and videos `DJI_yyyyMMddHHmmss_nnnn_D.JPG` and `.MP4`. The name is proposed whole after the capture time, `20260301-143239.DJI_20260301143238_0001_D.mp4`, so the day and time appear twice. The library holds 10 such files (a video from 2026/02 and videos and photos from 2026/03). Their capture time matches the time in the name to within two seconds, and the user decided that the repeated day and time should be left out, as for DJI Mimo names.

## What Changes

- A stem `DJI_`, a day and time `yyyyMMddHHmmss`, `_` and more text keeps only that text when the day and time are from ten seconds before the capture time to three seconds after it, the window that other names use.
- A time outside the window, another day, digits right after the time, an empty rest, a stem with no `_` after the time and other prefixes are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the day and time in a DJI camera name are left out when they match.

## Impact

- `media_server/normalization.py`: the DJI Mimo check also accepts the DJI camera pattern.
- `README.md` and the `get_rename_candidates` description.
