# Proposal

## Why

The Google Pixel 2 names photos with the UTC time and milliseconds, `yyyyMMdd_HHmmssfff`, sometimes with a mode after a dot: `2021/01/20210113_090544479.jpg` was captured at 10:05:44 (`OffsetTimeOriginal` `+01:00`) and `2020/12/20201204_190319447.NIGHT.jpg` at 20:03:19. Only the day is read as a date, so the names would become `20210113-100544.090544479.jpg` and `20201204-200319.190319447.NIGHT.jpg`, which repeat the time in UTC. The library holds 32 such names. The user chose to convert them like the `_iOS` names.

Four iPhone videos, `2019/12/20191207 IMG_1214.mp4` and `2020/01/20200125 IMG_1328.mp4`, `IMG_1329.MP4` and `IMG_1330.MP4`, have an XMP `DateCreated` of 12:00:00 that only corrects their day, while UserData `DateTimeOriginal` holds the recorded time on that day (11:55:48, 14:21:56, 14:22:53, 14:23:58). XMP is read first, so they would be named at noon. The user chose to read UserData in that case.

## What Changes

- A leading `yyyyMMdd_HHmmssfff` with no digit after it is converted from UTC to the configured time zone and left out when it then matches the capture time, within the window of a leading full time.
- A mode after a dot that follows it, such as `.NIGHT`, is kept without the dot.
- An XMP `DateCreated` of exactly 12:00:00 gives way to UserData `DateTimeOriginal` on the same day.
- Unlike `_iOS` names, it is not judged at other offsets, since nothing in the name says it is a UTC time; a name that does not match is judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a Pixel UTC time at the start of a stem is left out when it matches, and a noon XMP date gives way to a UserData time on the same day.

## Impact

- `media_server/normalization.py`, `README.md` and the `get_rename_candidates` description.
- The milliseconds leave the name.
- A video whose real capture time is exactly noon and that also has a UserData time on that day takes the UserData time; no such video is known.
