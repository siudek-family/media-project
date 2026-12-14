# Tasks

## 1. UserData date tag

- [x] 1.1 In `media_server/exiftool.py`, add `-UserData:DateTimeOriginal` to `DATE_TAGS` after `-XMP:DateCreated` (design D3). Verify with a `tests/test_exiftool.py` case that writes an MP4 with QuickTime `CreateDate` 2020-11-09 11:00:28 and UserData `DateTimeOriginal` `2019:08:10 17:51:36+03:00`, reads it with `ExiftoolClient`, and gets `UserData:DateTimeOriginal` back as written and a capture date of 2019-08-10 17:51:36 from that tag.
- [x] 1.2 In `media_server/normalization.py`, add `UserData:DateTimeOriginal` to `_TAG_PRIORITY` after XMP `DateCreated`, used as written (design D1, D2). Verify with `tests/test_normalization.py` cases for each new spec scenario: the UserData date corrects a converted video and yields `20190810-175136.IMG_0927.mp4` in `2019/08`; an added XMP date precedes it; a value without a time is skipped. Also verify that EXIF `DateTimeOriginal`, Keys `CreationDate`, EXIF `CreateDate` and XMP `DateCreated` precede it, that it precedes QuickTime `CreateDate`, `MediaCreateDate` and H.264 `DateTimeOriginal`, and that a camera listed in `quicktime_local_time` does not change it.
- [x] 1.3 Document the tag in `README.md`: add UserData `DateTimeOriginal` to the tag order after XMP `DateCreated`, and say in the note on wrong video dates that converted videos often keep the recorded time there, so no XMP date is needed for them. Verify that the README order matches the spec delta.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the 14 videos in `2019/07/2019 07-08 Cypr Wakacje`, `2019/09` and `2019/10` are no longer misplaced, for example that `2019/09/20190926 IMG_1057.MP4` gets a capture time of 2019-09-26 18:54:45.
- Archive the change after review.
