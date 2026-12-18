# Tasks

## 1. Later save time

- [x] 1.1 In `media_server/normalization.py`, leave out a stem of only `yyyyMMdd_HHmmss` (or with whitespace) more than three seconds after the capture time. Verify with `tests/test_normalization.py` cases for a copy next to its original, the only version, the first second past the window, an earlier time, more text, `IMG_`, a copy marker, an invalid time and an already renamed copy, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2017/12/20171218_152951.jpeg` is proposed as `20171218-152933.jpeg`, and rename it.
