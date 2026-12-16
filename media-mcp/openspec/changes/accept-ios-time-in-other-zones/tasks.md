# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, when a leading `yyyyMMdd_HHmmssfff_iOS` does not match in the configured zone, judge it with every other offset of whole quarter hours from UTC−12:00 to UTC+14:00 except zero (design D1, D2). Verify with `tests/test_normalization.py` cases for UTC+3, a quarter-hour offset, both tolerance ends, an offset beyond +14:00, a non-quarter-hour difference, offset zero and a rest after `_iOS`.
- [x] 1.2 Verify that `build_lists` proposes `20150812-164119.jpg` for `2015/08/Grecja/20150812_134119217_iOS.jpg` captured at 16:41:19 in Europe/Warsaw, and that `required_name` accepts that name and the format fix of the long stem.
- [x] 1.3 Document the rule in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2015/08/Grecja/20150812_134119217_iOS.jpg` is proposed as `20150812-164119.jpg`.
