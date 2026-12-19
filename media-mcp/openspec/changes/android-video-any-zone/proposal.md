# Proposal

## Why

An Android phone names a video after its local start, `20190804_111512.mp4`, and writes QuickTime `CreateDate` in UTC. The server converts that date to the configured zone, `Europe/Warsaw`, and keeps the name time only when the converted date minus `Duration` confirms it. Eight videos of 2019/08 were recorded in Cyprus, at UTC+03:00, by a phone that wrote the start, not the end, into `CreateDate`: `20190804_111512.mp4` has `CreateDate` `2019:08:04 08:15:12`, exactly 3:00 before the name. The server proposed `20190804-101512.mp4`, an hour early. iPhone and iPad videos of the same days write `+03:00` in `Keys:CreationDate`, and Pixel 2 photos of the same minutes have local times that match the names. The user chose to judge the name at any real offset, as is already done for a leading `yyyyMMdd_HHmmssfff_iOS`.

## What Changes

- When an Android video name `yyyyMMdd_HHmmss` or `VID_yyyyMMdd_HHmmss` is not confirmed in the configured zone, the time in the name is the capture time when it is within three seconds of the UTC QuickTime date minus `Duration`, or of the UTC date itself, at an offset of whole quarter hours from UTC-12:00 to UTC+14:00 other than the configured zone's.
- The offset UTC+00:00 also covers cameras without a time zone that write local time as if it were UTC, such as a wildlife camera in 2024/04 whose clips the Warsaw offset put two hours late.
- The source is reported with the offset: `QuickTime:CreateDate at UTC+03:00` or `QuickTime:CreateDate - QuickTime:Duration at UTC+03:00`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: Android videos also take the start time from their name when the UTC date confirms it in another time zone.

## Impact

- `media_server/normalization.py`: `capture_date` and `_recording_start`.
- `README.md` and the `get_rename_candidates` description.
- Voice recordings `yyyy-MM-dd-HHmmss.m4a` and files of listed local-time cameras are judged as before.
