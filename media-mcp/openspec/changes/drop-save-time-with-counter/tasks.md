# Tasks

## 1. Later save time with a counter

- [x] 1.1 In `media_server/normalization.py`, leave out a stem of only `yyyyMMdd_HHmmss_0n` (n from 1 to 9) whose time is more than three seconds and at most two minutes later than the capture time. Verify with `tests/test_normalization.py` cases for the only version, a copy next to its original, a matching time, a time too late and earlier, a counter of 10, three digits and more text, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2020/09/20200905_100800_01.jpg` is proposed as `20200905-100734.jpg`, save a rename log and rename the 6 files.
