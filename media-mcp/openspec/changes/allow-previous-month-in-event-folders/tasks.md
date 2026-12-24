# Tasks

## 1. Allowed months

- [x] 1.1 Add the previous month to `Location.allowed_months` for event folders in `media_server/normalization.py`, update `tests/test_normalization.py` and `tests/test_candidate_worker.py` (previous month, January boundary, three months in misplaced entries), and verify `uv run pytest -q` passes
- [x] 1.2 Describe the previous month in the dated-library paragraph and the `misplaced` row of `README.md`, and verify no other text still says event folders have two months (`grep -rn "two" README.md media_server`)

## 2. Verification

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check`, `uv run mypy`, `openspec validate allow-previous-month-in-event-folders` and `find_format_fixes` over the library paths (expected 0), and verify all pass
