# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, judge a leading `WP_yyyyMMdd_nnn` as `yyyyMMdd_nnn` (design D1, D2). Verify with `tests/test_normalization.py` cases for a matching day, a rest after the counter, another day, four digits, a day alone and the Windows 10 Mobile form.
- [x] 1.2 Verify that the proposed names are stable, that `20130319-093616.WP_20130319_001.jpg` is a format fix that `required_name` accepts, and that `build_lists` proposes `20130319-093616.001.jpg`.
- [x] 1.3 Document the form in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2013/03/WP_20130319_001.jpg` is proposed as `20130319-093616.001.jpg`.
