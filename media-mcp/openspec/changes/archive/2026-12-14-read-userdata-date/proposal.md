# Proposal

## Why

Some video converters replace QuickTime `CreateDate` with the date of the conversion. The real recording time stays in QuickTime UserData `DateTimeOriginal` (the `date` atom), together with its UTC offset, for example `2019:08:10 17:51:36+03:00`. The server does not read that tag, so 14 videos in the family library (`2019/07/2019 07-08 Cypr Wakacje`, `2019/09`, `2019/10`) are reported as misplaced in `2020/10` or `2020/11`. Correcting each one by adding XMP `DateCreated` means guessing times that the files already hold.

## What Changes

- Read QuickTime UserData `DateTimeOriginal` as a capture date tag.
- Try it after XMP `DateCreated` and before the QuickTime `CreateDate` fallbacks, so that an added XMP date still corrects any video, and the recorded time wins over a conversion date.
- Use its value as written, as for Keys `CreationDate` and XMP `DateCreated`: the time before the offset is the local wall-clock time where the video was recorded.
- Document the new tag in the README and in the tag order of the spec.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the requirement "Capture date comes from embedded metadata with ordered fallbacks" gains UserData `DateTimeOriginal` between XMP `DateCreated` and QuickTime `CreateDate`.

## Impact

- `media_server/exiftool.py`: one more tag in `DATE_TAGS`.
- `media_server/normalization.py`: one more entry in `_TAG_PRIORITY`.
- Tests in `tests/test_normalization.py` and `tests/test_exiftool.py`.
- `README.md`: the tag order and the note on correcting a wrong video date.
- No stored state changes. After the `media-mcp` container is rebuilt, the 14 videos leave the misplaced list and are proposed under their recorded times. Files already renamed are not affected, because candidates are chosen by path.
