# Tasks

## 1. Filter stale entries

- [x] 1.1 In `CandidateWorker.candidates()`, drop rename-candidate, misplaced and format-fix entries whose `relative_path` has no record in `self.view` (design D3), keeping truncation flags and `format_fixes_total` as computed; verify with a `tests/test_candidate_worker.py` case that renames a listed file in the knowledge base (`PathsObservedAbsent` for the old path, `FilesObserved` for the new one) while the reader is gated and checks that the old path is no longer returned and `current` is false.
- [x] 1.2 Verify the same for complete lists: after the lists are `ready`, remove a listed file from the knowledge base and check that the next response omits it before the recomputation finishes.

## 2. Abandon a computation on index change

- [x] 2.1 Add `_Superseded` beside `_Stopped` and raise it from the `lookup` closure in `_compute` when the root is in `self._dirty` (design D1); catch it in `_compute` and return without replacing `self._results[root_id]`; verify with `uv run mypy`.
- [x] 2.2 Verify the spec scenario "Renames during the first computation" in `tests/test_candidate_worker.py`: with 65 qualifying files (enough for a lookup batch after the renames, where the walk can be abandoned) and a gated reader, wait for ten partial candidates, rename those ten in the knowledge base to their proposed names, release the gate, and check that the next response lists `IMG_10` … `IMG_19` before the reader has been asked for the remaining files of the original walk, then that the lists become `ready` and `current`.
- [x] 2.3 Verify "Restarted computation reuses read dates": in the same or a separate test, check from `FakeReader.reads` that no file read before the restart is read again after it.
- [x] 2.4 Check that `test_first_computation_publishes_partial_results`, `test_stop_ends_the_thread` and the other worker tests still pass unchanged.

## 3. Documentation and checks

- [x] 3.1 Update the "Rename candidates" paragraph in `README.md`: entries for files no longer indexed are omitted, and a computation restarts after index changes, reusing cached dates.
- [x] 3.2 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 3.3 Use the `media-mcp:verify` skill to run the server from the working tree and check that, during a first computation, renaming the listed candidates makes the next ones appear.
