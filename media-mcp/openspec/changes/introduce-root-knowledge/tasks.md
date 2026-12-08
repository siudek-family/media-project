# Tasks

Every task keeps the full check suite green, run from `media-mcp/`: `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy`, `uv run pytest`. "Checks pass" below means that suite. This change starts after `remove-live-change-notifications` is implemented.

## 1. Rename without logic changes

- [x] 1.1 In one commit with no logic change, rename `IndexCoordinator` to `MediaIndexReconciler`, `IndexConfiguration`, `IndexDiagnostic`, `IndexState`, `IndexMutationError` and `IndexStartupError` to their `MediaIndex` forms, modules `index_coordinator.py` to `media_index_reconciler.py` and `index.py` to `media_index.py`, and tests `tests/test_index_coordinator.py` to `tests/test_media_index_reconciler.py` and `tests/test_index.py` to `tests/test_media_index.py`, updating every importer; keep method names, the `index` configuration key, tool names and status fields; verify with `git diff -M --stat` showing renames, `grep -rnwE "Index(Coordinator|Configuration|Diagnostic|State|MutationError|StartupError)" media_server tests` finding nothing, and checks pass.
- [ ] 1.2 Add the `FilesystemObserver` protocol (`walk_index`, `index_file_info`) in `media_index_reconciler.py` and type the reconciler's service dependency with it; verify that mypy accepts `MediaFileService` as a `FilesystemObserver` and checks pass.
- [x] 1.3 Enable the `exhaustive-match` error code in `[tool.mypy]` of `pyproject.toml` (design: Messages); verify that checks pass.
- [x] 1.4 Add the repository rule "make illegal states unrepresentable" as `.github/instructions/python-typing.instructions.md` (front matter `applyTo: "**/*.py"` and a `description` like the other instruction files) and import it in the root `CLAUDE.md` beside the existing imports. The rule says: model alternatives as a union of frozen dataclasses, one class per state, each carrying only the fields valid in that state, instead of one class whose optional fields or flags must agree; do not use `None` for a field that only applies in some states; name the union with a `type` alias and handle it with `match`, one `case` per member, so mypy reports an unhandled member; apply the rule to new and edited code without refactoring unrelated code. `None` as the result of a lookup that finds nothing stays allowed. Verify that the file exists with that front matter, that `CLAUDE.md` contains the line `@.github/instructions/python-typing.instructions.md`, and that each rule item is a single line, as the markdown formatting rule requires.

## 2. RootKnowledge: records and accounting

- [ ] 2.1 Create `media_server/knowledge.py` with `RootKnowledge` holding records, sorted keys, revision and extension totals, the message and knowledge-event types for observed files and forgotten paths, and `handle()` and `_evolve()` built as `match` statements over named message and event unions (design: Aggregate style, Messages); verify that removing one `case` makes `uv run mypy` report `exhaustive-match`, and with given/when/then tests in `tests/test_knowledge.py` that port `test_revision_changes_only_with_content`, `test_prefix_snapshots_include_only_descendants`, `test_extension_totals_follow_add_resize_rename_and_removal` and `test_stats_match_recomputation_after_random_changes`.
- [ ] 2.2 Add per-root epochs, exact path protections, the mutation-failure marker and `ForgetProtections` to `RootKnowledge` (design: Per-root epochs); verify with tests that an observation older than a protection is ignored, that absence facts are ignored after a newer mutation failure, and that a root's protections are dropped when its own pass ends.

## 3. RootKnowledge: lifecycle state machine

- [ ] 3.1 Implement the lifecycle messages (`PassStarted`, `PassCompleted`, `PassIncomplete`, `PassCancelled`, `PassFailed`, `MutationNotIndexed`, `WorkerFailed`) as the state machine in the design, including the sticky `error` state, the 101-error cap and `ReconciliationNeeded`; verify with tests that port `test_new_root_is_scanning_unverified_and_empty`, `test_record_accessor_and_status_states`, `test_pass_after_success_is_reconciling_and_stays_verified`, `test_reconciling_pass_that_does_not_succeed_drops_verification`, and `test_pass_in_error_state_keeps_the_error`, plus one test per transition drawn in the design.

## 4. KnowledgeBase replaces IndexView

- [ ] 4.1 Add `KnowledgeBase` to `knowledge.py` with `dispatch(root_id, message)`, the lock, listeners and the query methods of `IndexView` with unchanged signatures and results, including unknown-root errors; verify with tests that port the stats tests of `tests/test_media_index.py` (`test_stats_of_a_verified_root`, `test_stats_while_scanning_and_for_unknown_root`, `test_per_extension_breakdown_is_capped_with_a_remainder`, `test_ties_are_ordered_by_extension`) and that checks pass.
- [ ] 4.2 Test the listener contract of `KnowledgeBase`: listeners are called after content changes and lifecycle changes, and not after a pass start or an `error` absorbing `scanning` or `degraded`; verify the new tests pass.

## 5. Move acceptance rules out of the reconciler

- [ ] 5.1 Switch `MediaIndexReconciler`, `CandidateWorker` and `server.py` from `IndexView` to `KnowledgeBase`, with the reconciler sending facts and commands through `dispatch` and reacting to `ReconciliationNeeded`; remove `_epoch`, the invalidation tables, `_protected`, `_mutation_failures` and `_clear_invalidations` from the reconciler; verify that every test in `tests/test_media_index_reconciler.py`, `tests/test_index_integration.py`, `tests/test_candidate_worker.py` and `tests/test_server.py` passes without changing its assertions.
- [ ] 5.2 Add a reconciler test where a mutation lands on one root while another root is in a pass, followed by a pass of the first root, and verify the mutation is kept (design: Risks, per-root clearing of protections).
- [ ] 5.3 Remove `IndexView`, `RootView` and the moved tests from `media_index.py` and `tests/test_media_index.py`, leaving the shared types and the statistics summary; verify that `grep -rnw "IndexView\|RootView" media_server tests` finds nothing and checks pass.

## 6. Integration check

- [ ] 6.1 Run the `media-mcp:verify` skill against HEAD and verify that `get_media_index_status`, `get_media_stats`, `get_rename_candidates`, `rename_media_file` and `move_media_file` give the same results as before the change.
