# Tasks

## 1. Capture date order

- [x] 1.1 Move XMP `DateCreated` right after EXIF `CreateDate` in `_TAG_PRIORITY` (`media_server/normalization.py`) and in `DATE_TAGS` (`media_server/exiftool.py`), and update the comment on primary and fallback tags; verify with the existing tests in `tests/test_normalization.py` and `tests/test_exiftool.py`
- [x] 1.2 Add tests to `tests/test_normalization.py`: XMP wins over QuickTime `CreateDate`, `MediaCreateDate` and H.264 `DateTimeOriginal`; EXIF `DateTimeOriginal`, Keys `CreationDate` and EXIF `CreateDate` win over XMP; a date-only XMP value is skipped in favour of QuickTime `CreateDate`; verify that they pass and that the first one fails with the old order
- [x] 1.3 Add a test with a real MP4 to `tests/test_exiftool.py`: write XMP-photoshop `DateCreated` with an offset next to a different `CreateDate`, read it through `ExiftoolClient` and check the capture time and that `CreateDate` is unchanged; verify that it passes
- [x] 1.4 Update the tag order in `README.md` and describe adding `XMP-photoshop:DateCreated` with exiftool to a video with a wrong date, including the required time and time zone; verify by running the documented command on a test MP4

## 2. Integration checks

- [x] 2.1 Run the full test suite, mypy and the linter configured in `.github/workflows/python-checks.yml`; verify that all pass
- [x] 2.2 Run `openspec validate prefer-xmp-date-created --strict`; verify that it reports no problems

## Workflow follow-up

- Before deployment, the owner lists the videos that already have XMP `DateCreated` and reviews them.
- Rebuild the `media-mcp` container, add the tag to one video and check that it leaves the misplaced list.
- Archive the change after it is reviewed.
