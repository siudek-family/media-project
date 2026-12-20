# Tasks

## 1. Copy marker after a matching full time

- [x] 1.1 In `media_server/normalization.py`, leave out a stem of only a matching `yyyyMMdd_HHmmss` followed by a one- or two-digit number without a leading zero after whitespace, in parentheses or after `_`. Verify with `tests/test_normalization.py` cases for a copy next to its original, a marker in parentheses, a Samsung `_1` and `_12`, the only version, a leading zero, three digits, a time outside the window, a later save time, a lone day and more text, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2021/08/20210818_145545 1.jpg` is proposed as `20210818-145550-1.jpg` and `2021/10/20211023_140438_1.jpg` as `20211023-140439.jpg`, save a rename log and rename the 11 files.
