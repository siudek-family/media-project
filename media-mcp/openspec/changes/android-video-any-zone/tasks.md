# Tasks

## 1. Start in another zone

- [x] 1.1 In `media_server/normalization.py`, let `capture_date` keep the start time of an Android video name when the UTC QuickTime date minus `Duration`, or the UTC date itself, is within three seconds of it at an offset of whole quarter hours from UTC-12:00 to UTC+14:00 other than the configured one, reported with ` at UTC+hh:mm`. Verify with `tests/test_normalization.py` cases from the eight real files of 2019/08, an end of recording, offsets of +05:30 and -04:00, another configured zone, dates four seconds off, an offset beyond +14:00, a minute that is no quarter hour and a voice recording.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the eight videos in `2019/08` are proposed as `20190804-111512.mp4`, `20190805-110803.mp4`, `20190806-132352.mp4`, `20190806-132438.mp4`, `20190809-213228.mp4`, `20190809-213311.mp4`, `20190809-222408.mp4` and `20190810-194026.mp4`, and rename them.
