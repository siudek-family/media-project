# Proposal

## Why

Android phones name a video after its start, `20231007_134558.mp4`, and write the end of recording, in UTC, into QuickTime `CreateDate`. The server keeps the name time only when the converted date minus `Duration` is within three seconds of it. Phones of 2022 and 2023 name videos 3.2 to 5.3 seconds before that computed start: `20231007_134558.mp4` ended at 13:48:55 and lasted 173.8 seconds, so it started at 13:46:01.2 by the tags, 3.2 seconds after its name. Eight such videos from 2022/12 to 2023/12 were proposed with the end time, up to three minutes after the start, and with the date repeated in the stem: `20231007-134855.20231007_134558.mp4`. Another phone video app names a video `yyyyMMddHHmmss.mp4` without the `_`, as `2023/07/20230719225127.mp4`, whose tags confirm its start within two seconds, but the server did not read that form as a start or leave it out of the stem. The user chose to allow six seconds and to read the compact form.

## What Changes

- The time in the name of an Android video or a voice recording is confirmed when it is within six seconds, instead of three, of the converted QuickTime date minus `Duration`, and on a trip of the UTC date minus `Duration` or the UTC date itself at another offset.
- A video name that starts with `yyyyMMddHHmmss`, not followed by a digit, is judged as a start of recording like `yyyyMMdd_HHmmss`.
- A leading `yyyyMMddHHmmss` not followed by a digit is judged as `yyyyMMdd_HHmmss` when the stem is shortened, so `20230719225127.mp4` becomes `20230719-225127.mp4`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the start in a recording name is confirmed within six seconds, and a leading `yyyyMMddHHmmss` is read like `yyyyMMdd_HHmmss`.

## Impact

- `media_server/normalization.py`: `_RECORDING_START`, `_RECORDING_START_TOLERANCE` and `_OTHER_DATE_FORMS`.
- `README.md` and the `get_rename_candidates` description.
- Already prefixed names give no new format fixes: `find_format_fixes` over the 64,785 paths of the library finds none before and after the change.
