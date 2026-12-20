# Tasks

## 1. Dashed time in a recording name

- [x] 1.1 In `media_server/normalization.py`, read `yyyy-MM-dd HH-mm-ss` as the start of an `.m4a` recording and judge a leading `yyyy-MM-dd HH-mm-ss` as `yyyyMMdd_HHmmss` in the stem. Verify with `tests/test_normalization.py` cases from two real recordings of 2025/11, a recording confirmed by a date near its start, a name that is no `.m4a`, an hour that is no time and a time that does not match.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the two recordings in `2025/11` named `2025-11-30 22-03-40 (phone) …` and `2025-11-30 22-06-51 (phone) …` are proposed as `20251130-220340.(phone)_…` and `20251130-220651.(phone)_…`, save a rename log and rename them.
