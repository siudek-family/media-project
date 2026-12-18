# Tasks

## 1. Recording start

- [x] 1.1 In `media_server/exiftool.py`, read `QuickTime:Duration#`. Verify with `tests/test_exiftool.py` that a fixture video reports `QuickTime:Duration`.
- [x] 1.2 In `media_server/normalization.py`, let `capture_date` take the file name and use the start time written in it when the converted QuickTime date minus `Duration` is within three seconds. Verify with `tests/test_normalization.py` cases from real files of 2017 and 2018, a copy marker, a Lumia video, a four-second gap, a missing, invalid or zero length, an invalid day, another prefix, an XMP date and a local-time camera.
- [x] 1.3 Pass the file name from `media_server/rename_candidates.py` in the list walk and the rename check. Verify with a test that reads a fixture video named `VID_…` with exiftool.
- [x] 1.4 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2017/04/Obóz bokserski/VID_20170423_092541.mp4` is proposed as `20170423-092541.mp4`, with source `QuickTime:CreateDate - QuickTime:Duration`, and rename the 15 held Android videos of April and May 2017.
