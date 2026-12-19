# Tasks

## 1. Naming rule

- [x] 1.1 In `media_server/normalization.py`, convert a leading `yyyyMMdd_HHmmssfff` from UTC and leave it out when it matches. Verify with `tests/test_normalization.py` cases from 2020/12 and 2021/01, a `.NIGHT` mode, a mode after `_` across midnight, a name in local time, a name at another offset and ten digits.
- [x] 1.2 In `capture_date`, read UserData `DateTimeOriginal` instead of an XMP `DateCreated` at 12:00:00 on the same day. Verify with the `IMG_1328.mp4` tags, a UserData time on another day, a time one second after noon and no UserData time.
- [x] 1.3 Document both rules in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2021/01/20210113_090544479.jpg` is proposed as `20210113-100544.jpg`, that `2020/01/20200125 IMG_1328.mp4` is proposed as `20200125-142156.IMG_1328.mp4`, and rename the held Pixel 2 photos and the four videos.
