# Proposal

## Why

Android phones, from the Lenovo K6 Note of 2017 to the phones of 2024, name a video after the start of recording, `20170423_092541.mp4` or `VID_20170423_092541.mp4`, and write the end of recording, in UTC, into QuickTime `CreateDate`. In every sampled file from 2016 to 2024 that date converted to local time, minus QuickTime `Duration`, gives the time in the name within one or two seconds. The server took the end time, so `VID_20170423_092541.mp4`, 13 seconds long, would become `20170423-092554.VID_20170423_092541.mp4`: the time is the end of the clip and the name repeats the date. The library holds about 1,550 videos named this way. The user chose to take the start time from the name when the tags confirm it.

## What Changes

- exiftool also reads QuickTime `Duration` as a number.
- When the capture date comes from a QuickTime date converted from UTC, and the file name starts with `yyyyMMdd_HHmmss` or `VID_yyyyMMdd_HHmmss` whose time is within three seconds of that date minus `Duration`, the time in the name is the capture time. Its source is reported as `QuickTime:CreateDate - QuickTime:Duration`.
- The leading date then repeats the capture time and is left out, so the video becomes `20170423-092541.mp4`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: Android videos take their capture time from the start written in their name when QuickTime `CreateDate` minus `Duration` confirms it.

## Impact

- `media_server/exiftool.py`: one more tag in the batch read.
- `media_server/normalization.py`: `capture_date` takes the file name.
- `media_server/rename_candidates.py`: passes the file name in both the list walk and the rename check.
- `README.md` and the `get_rename_candidates` description.
- Lumia videos, which record their start in QuickTime `CreateDate`, and videos with XMP `DateCreated` or any other primary date keep their capture time.
