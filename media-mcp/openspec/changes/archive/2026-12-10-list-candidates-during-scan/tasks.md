# Tasks

## 1. Discovery in path order

- [x] 1.1 Make `MediaFileService.walk_index` visit subdirectories in ascending path order as in design D5; verify with `tests/test_filesystem.py` cases in which `os.scandir` returns folders in another order, for nested folders, and for the folders `a` and `a b`, whose files must come in the index's path order.

## 2. Kinds of index change

- [x] 2.1 Add the `IndexChange` union of design D1 and pass one member per notifying command to listeners, adapting `CandidateWorker.notify` without changing its behaviour yet; verify with `tests/test_knowledge.py` cases for a discovery batch, a mutation during discovery, the first full pass ending as completed, incomplete, failed and cancelled, a later full pass with and without content changes, and a light pass that changes the index.

## 3. Lists during discovery

- [x] 3.1 Replace the debounce state as in design D2, so that only superseding changes abandon a computation; verify with `tests/test_candidate_worker.py` cases that a later full pass without changes lets a running computation finish, that a content change abandons it, and that after a rename the restart waits for further renames but not for discovery batches.
- [x] 3.2 Remove the `full_pass_ended` gate and add provisional computations as in design D3 and D4; replace `test_lists_wait_for_first_verified_pass_then_appear` and add cases for proposals and a misplaced file before the pass ends, discovery batches during a held read, partial results after a finished provisional computation, the end of discovery abandoning a computation, no date read twice across these restarts, and a cached date of a file not yet indexed surviving a provisional computation; verify they pass.
- [x] 3.3 Give the computation span the outcome `partial` for a provisional computation, without the "computed" log record; verify with a `tests/test_telemetry.py` case.
- [x] 3.4 Update the class description of `CandidateWorker`, the comment at `media_server/server.py:45`, the `get_rename_candidates` tool description, and `README.md` (the paragraph on computing lists, the fields `state` and `computed_revision`, and the telemetry outcomes); verify no text there still says that lists are computed only after the first pass.

## 4. Integration checks

- [x] 4.1 Add a `tests/test_index_integration.py` case in which the walk is held midway through the first pass: the coordinator and worker together return a proposal, a rename of that file succeeds, and the lists become current after the walk is released; verify it passes.
- [ ] 4.2 Run the server from the working tree on the deployed library, read-only, and record in design.md the time to the first proposal, the duration of the first full pass and the time of the first misplaced entry, next to the 323 s measured before; verify the first proposal appears before the pass ends. If the library is not reachable from the development container, do this with the user after the container is rebuilt.
- [x] 4.3 Run the `verify` skill's `happy` scenario, `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`; verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container and reconnect MCP clients, then check that `get_rename_candidates` returns entries while `get_media_index_status` still reports `scanning`.
- Archive the change after review.
