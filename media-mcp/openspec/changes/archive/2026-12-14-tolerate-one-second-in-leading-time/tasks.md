# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, replace the exact time comparison in `without_matching_date` with the set of day-and-time pairs from design D1, and accept a neighbouring day only with its time (D2). Update the docstring. Verify with `tests/test_normalization.py` cases for every scenario of the modified requirements: one second before and after, across midnight, the next day without its time, and two seconds off.
- [x] 1.2 Move the examples of a differing time from one to two seconds (D3) in `tests/test_normalization.py`, and verify the stability tests still pass for every new example.
- [x] 1.3 Verify the list paths: `find_format_fixes` lists `2010/08/20100827-171925.2010-08-27_17.19.26.jpg` as a fix to `20100827-171925.jpg`, and `required_name` accepts that name; `20061020-201154.20061020_201155_001.jpg` becomes a format fix to `20061020-201154.001.jpg`.
- [x] 1.4 Document the tolerance in the `README.md` table of leading-date examples and in the `get_rename_candidates` description in `server.py`.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Archive `recognize-more-date-prefixes` before this change, since the delta modifies a requirement it adds.
- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2010/08/2010-08-27 17.19.26.jpg` is proposed as `20100827-171925.jpg` and the nine `2010/09` files of that form get names without a stem.
