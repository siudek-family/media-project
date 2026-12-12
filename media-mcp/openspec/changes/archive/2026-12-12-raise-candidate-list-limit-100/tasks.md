# Tasks

## 1. Raise the list limit

- [x] 1.1 Set `LIST_LIMIT` in `media_server/normalization.py` to 100 and leave `LOOKUP_BATCH` at 40 (design D1, D2). Adapt the five cases of `tests/test_normalization.py` that assume 50, and rename those whose name says "fifty": truncation in path order (130 files, 100 listed), the walk that stops once both lists are truncated (101 files for each, and the expected number of reads), the walk that reads on while one list is not truncated (more than 100 proposals), the progress copies (more than 100 files, with the expected lengths per batch), and the format-fix total (113 fixes, 100 listed). Verify with `uv run pytest tests/test_normalization.py`.
- [x] 1.2 Adapt the cases of `tests/test_candidate_worker.py` whose subject is a full or truncated list (design D3): `test_list_beyond_fifty_files_is_truncated` and `test_proposals_and_misplaced_files_appear_during_discovery` get more than 100 files and expect 100 listed, with three-digit names where the count passes 99 and the expected number of reads updated; `test_renames_during_the_first_computation_restart_it` gets 175 files so that the list after the restart is still full (100 files from IMG_040). Leave the cases that hold the second batch and expect 40 entries as they are. Verify with `uv run pytest tests/test_candidate_worker.py`.
- [x] 1.3 Change the limit in the `get_rename_candidates` tool description in `media_server/server.py` (three places) and in `README.md` (the paragraph on path order, including "51st", and the fields `rename_candidates`, `misplaced` and `format_fixes`). Verify by searching both files that no text still gives 50 or 51 as the length of a candidate list; the 50 for `by_extension` in the statistics stays.

## 2. Integration checks

- [x] 2.1 Run the `verify` skill's `happy` scenario, `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`; verify all pass.

## Workflow follow-up

- Archive `read-userdata-date` before this change; both modify `media-filename-normalization`.
- Rebuild the `media-mcp` container and reconnect MCP clients, then check that `get_rename_candidates` returns more than 50 entries on the deployed library and that the client shows the response without a size warning or truncation.
- Archive this change after review.
