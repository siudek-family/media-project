# Tasks

## 1. Naming rules

- [x] 1.1 In `media_server/normalization.py`, leave out the day and time after `BURST` when they match. Verify with `tests/test_normalization.py` cases from 2019/07 and 2020/04, at -10 s and +3 s, outside the window, without milliseconds, and a Huawei `IMG…_BURST001` name.
- [x] 1.2 Keep only a counter after a matching day and `-`. Verify with `20200216-1.JPEG`, `20200531-003.jpg`, a `ddMMyyyy` day, a number greater than the day, a counter followed by text, four digits, spaces around the hyphen and a day that does not match.
- [x] 1.3 Document both rules in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the 21 burst photos and the 6 counter photos get names without the repeated date, and rename them.
