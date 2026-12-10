# Tasks

## 1. Raise the list limit

- [x] 1.1 Set `LIST_LIMIT` in `media_server/normalization.py` to 50 and leave `LOOKUP_BATCH` at 40 (design D1, D2). Adapt the five cases of `tests/test_normalization.py` that assume 20: truncation in path order (80 files), the walk that stops once both lists are truncated (51 files for each), the walk that reads on while one list is not truncated (more than 50 proposals), the progress copies (more than 50 files), and the format-fix total (63 fixes, 50 listed); verify with `uv run pytest tests/test_normalization.py`.
- [x] 1.2 Adapt the eleven cases of `tests/test_candidate_worker.py` that assume 20 as in design D3: while the second batch is held, expect the 40 entries of the first one, not truncated; use more than 50 files where truncation is the subject, and keep what each case checks about restarts and repeated reads; verify with `uv run pytest tests/test_candidate_worker.py`.
- [x] 1.3 Change the limit in the `get_rename_candidates` tool description in `media_server/server.py` (three places) and in `README.md` (the paragraph on path order, including "21st", and the fields `rename_candidates`, `misplaced` and `format_fixes`); verify by searching both files that no text still gives 20 as the length of a list.

## 2. Integration checks

- [x] 2.1 Run the `verify` skill's `happy` scenario, `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`; verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container and reconnect MCP clients, then check that `get_rename_candidates` returns more than 20 entries on the deployed library.
- Archive `list-candidates-during-scan` first, then this change after review.
