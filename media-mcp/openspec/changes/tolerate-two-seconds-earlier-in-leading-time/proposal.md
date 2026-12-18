# Proposal

## Why

The Lenovo K6 Note camera names a photo two seconds before its EXIF `DateTimeOriginal`: `20170422_085713.jpg` and its copy `IMG_20170422_085713.jpg` in `2017/04/Obóz bokserski` were captured at 08:57:15. A day and full time in a stem repeat the capture time only from one second before it to three seconds after it, so the photo would become `20170422-085715.20170422_085713.jpg`, which repeats the date. The user chose to accept a time two seconds before the capture time.

## What Changes

- A leading day and full time, in every form judged as `yyyyMMdd_HHmmss`, repeat the capture time from two seconds before it to three seconds after it, instead of from one second before it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the window for a leading day and full time starts two seconds before the capture time.

## Impact

- `media_server/normalization.py`: the time tolerance, also used for `yyyyMMdd_HHmmssfff_iOS` names in other zones.
- `README.md` and the `get_rename_candidates` description.
- A stem whose time is exactly two seconds before the capture time now loses its date; such names are rare outside the Lenovo photos.
