# Tasks

## 1. Android screenshot names

- [x] 1.1 In `media_server/normalization.py`, keep only `Screenshot` and the rest of a stem `Screenshot_yyyyMMdd[-_]HHmmss[_rest]` whose time is from fifteen seconds before the capture time to three seconds after it. Verify with `tests/test_normalization.py` cases for both separators, an app with a space, no app, both window edges, times outside the window, another day, digits or letters after the time, another word and a second screenshot at the same time, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2022/10/Screenshot_20221019-090628_Maps.jpg` is proposed as `20221019-090639.Screenshot_Maps.jpg`, save a rename log and rename the screenshots.
