# Proposal

## Why

The Mi Note 10 Pro names a photo when the shutter is pressed and writes its EXIF `DateTimeOriginal` when the 108 MP photo is saved, one to six seconds later: `2020/03/20200318_200837.jpg` was captured at 20:08:40 and `2020/03/20200324_135207.jpg` at 13:52:13. A day and full time in a stem repeat the capture time only from two seconds before it, so 22 photos in 2020/03 would become names such as `20200318-200840.20200318_200837.jpg`, which repeat the date. The user chose to accept a time up to ten seconds before the capture time.

## What Changes

- A leading day and full time, in every form judged as `yyyyMMdd_HHmmss`, repeat the capture time from ten seconds before it to three seconds after it, instead of from two seconds before it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the window for a leading day and full time starts ten seconds before the capture time.

## Impact

- `media_server/normalization.py`: the time tolerance, also used for `yyyyMMdd_HHmmssfff_iOS` names in other zones.
- `README.md` and the `get_rename_candidates` description.
- A stem whose time is three to ten seconds before the capture time now loses its date. A name that is later than the capture time keeps the three-second limit and the later-save rule.
