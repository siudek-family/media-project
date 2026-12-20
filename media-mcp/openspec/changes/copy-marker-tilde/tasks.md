# Tasks

## 1. Copy marker after `~`

- [x] 1.1 In `media_server/normalization.py`, accept `~` before the number of a copy marker after a matching full time. Verify with `tests/test_normalization.py` cases for two edited copies next to their originals, two only versions, a leading zero, letters after the number and a time outside the window, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every sorted path of the library and verify that the rule adds only the format fix of `2019/03/20190314-105208.20190314_105207~2.jpg`, to `20190314-105208-1.jpg` next to its original.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2020/01/20200122_171706~2.jpg` is proposed as `20200122-171706-1.jpg`, save a rename log and rename the 4 files, then the 7 other `~2` copies from 2024 to 2026 and the 2019/03 format fix.
