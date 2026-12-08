# Tasks

## 1. Pass state in the index view

- [x] 1.1 Add `"reconciling"` to `IndexState` in `media_server/index.py` and add `IndexView.begin_pass(root_id)` applying the transition table from design.md (`ready` → `reconciling` keeping `verified`, errors and `last_success`; `error` stays `error` with `verified` false; otherwise `scanning`, unverified, errors cleared); verify with new `tests/test_index.py` cases for each starting state, including that `last_successful_reconciliation_at` is preserved, and run `uv run pytest tests/test_index.py`
- [x] 1.2 Call `begin_pass` instead of `activity(root_id, "scanning")` in `IndexCoordinator._scan`; verify in `tests/test_index_coordinator.py` that the first pass reports `scanning`/`verified: false`, a pass after a successful one reports `reconciling`/`verified: true` while it is blocked mid-walk, it ends `ready` with a newer timestamp, and a reconciling pass that hits an inaccessible path ends `degraded` and unverified; run `uv run pytest tests/test_index_coordinator.py`

## 2. Interval measured from the end of a full cycle

- [x] 2.1 In `IndexCoordinator._due_roots` set `_next_full` to infinity when a full cycle is handed out, and in `_run` set `_next_full = time.monotonic() + interval` after the cycle's root loop in a `finally`; verify with a `tests/test_index_coordinator.py` case where a blocked walk outlasts a short interval and, after release, the root stays `ready` with an unchanged timestamp for most of the interval before the next cycle starts, and confirm `test_overflow_requests_prompt_reconciliation` still passes for both parametrized intervals
- [x] 2.2 Review helpers that wait for `state == "ready"` in `tests/test_index_coordinator.py` and `tests/test_index_integration.py` so they cannot hang or pass vacuously when a pass is `reconciling`; verify with `uv run pytest`

## 3. Documentation

- [x] 3.1 Update `README.md` "Index MCP tools": add `reconciling` to the state table, restrict `scanning` to discovery without a verified earlier pass, and state that `verified` stays true during `reconciling` and that clients should read `verified` rather than the state name; confirm the "Periodic reconciliation" and configuration paragraphs describe the interval as idle time after a full cycle; verify with `grep -n "reconciling" README.md`

## 4. Integration checks

- [x] 4.1 Run `uv run pytest` and `uv run mypy media_server` and verify both pass; run `openspec validate distinguish-reconciling-from-scanning --strict` and verify it passes
- [x] 4.2 Run the `media-mcp:verify` skill against the working tree and confirm `get_media_index_status` reports `ready` after the first pass and `reconciling` with `verified: true` during a later pass

## Workflow follow-up

- Rebuild the `media-mcp` container so the running server picks up the change.
- Archive the change after review.
