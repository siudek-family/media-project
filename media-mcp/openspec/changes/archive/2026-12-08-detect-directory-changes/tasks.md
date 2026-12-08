# Tasks

Every task keeps the full check suite green, run from `media-mcp/`: `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy`, `uv run pytest`. "Checks pass" below means that suite. This change starts after `remove-live-change-notifications` and `introduce-root-knowledge` are implemented. New types follow the repository typing rule: unions of frozen dataclasses handled by `match`, no `None` for state-dependent fields.

## 1. Configuration

- [x] 1.1 Add `light_pass_interval_seconds` (default 30) to `MediaIndexConfiguration`, change the default of `reconcile_interval_seconds` to 600, and make `config.py` accept exactly these two keys in `index`, each positive and finite (design: Configuration); verify with tests in `tests/test_config.py` for the defaults of a two-key configuration, an invalid light pass interval, and an unknown `index` key whose error names both accepted keys, and that checks pass.

## 2. Directory observations

- [x] 2.1 Make `MediaFileService.walk_index` yield a `DirectoryMetadata(relative_path, modified_at_ns, excluded)` for every directory it lists (from the `lstat` taken before `scandir`) and for every directory it finds excluded by a marker, including the root (design: Observation API); verify with tests in `tests/test_filesystem.py` that a walk reports every directory with its `st_mtime_ns`, marks a marked directory as excluded without reporting its descendants, and still yields the same file records and diagnostics as before.
- [x] 2.2 Add `observe_directory` and `list_directory` to `MediaFileService` and to the `FilesystemObserver` protocol, applying confinement, link and marker rules (design: Observation API); verify with tests that `observe_directory` returns the directory time or a diagnostic for a missing path, a link or a file, and that `list_directory` returns the time, the marker flag, eligible files, subdirectory names and per-entry diagnostics, marking the listing incomplete when an entry fails.

## 3. Directory knowledge in RootKnowledge

- [x] 3.1 Add directory knowledge to `RootKnowledge` with `DirectoriesObserved` and the forgetting of unseen directories after a successful full pass (design: Knowledge of directories); verify with given/when/then tests in `tests/test_knowledge.py` that a full pass records directories, a successful pass forgets unseen ones, and an incomplete pass forgets none.
- [x] 3.2 Add `LightPassStarted`, `DirectoryListed`, `DirectoryUnobservable`, `SubtreeWalked` and `LightPassEnded` with the events `DirectoriesForgotten` and `UnknownDirectoriesFound` (design: Knowledge of directories); verify with given/when/then tests for: a new file learned, a missing file forgotten, a missing subdirectory forgotten with its subtree, an unknown subdirectory reported, a marker forgetting the subtree and marking the directory excluded, an incomplete listing forgetting nothing, a path protected by a newer MCP mutation left untouched, and an incomplete subtree walk forgetting nothing.

## 4. State union and status

- [x] 4.1 Replace the lifecycle fields of `RootKnowledge` with `type RootState = Scanning | Reconciling | Ready | Degraded | Error` and the transitions of the design table, including `LightPassEnded` (design: State union); verify with one given/when/then test per table row and that removing a `case` in `_evolve` makes `uv run mypy` report `exhaustive-match`.
- [x] 4.2 Render the state in `status()` and `stats()` as `{"name": ..., ...fields}` with UTC ISO 8601 times, without `verified` and `last_successful_reconciliation_at` and with no `None` values; switch `CandidateWorker` to `KnowledgeBase.full_pass_ended(root_id)` and derive its `verified` from the state (design: State union); verify with tests that cover every spec scenario of "Index status exposes completeness and freshness" and "Reconciliation keeps a verified root verified", a test that walks every value of a status response and finds no `None`, and that `tests/test_candidate_worker.py` and `tests/test_server.py` pass after updating their status assertions to the new shape.
- [x] 4.3 Keep light-pass diagnostics apart from full-pass diagnostics, replace them on each light pass, clear them when a full pass ends, report both in `errors`, and return `ReconciliationNeeded` for a light-pass failure only in `Ready` (design: Light pass errors); verify with given/when/then tests for a failure in `Ready`, a failure in `Degraded`, and recovery on the next light pass.

## 5. Light pass in the reconciler

- [x] 5.1 Schedule light passes per root in `MediaIndexReconciler`: first after the root's first full pass ends, then measured from the end of the previous light pass, never during a full pass, skipped in `Scanning`, `Reconciling` and `Error`, and postponed by one interval when a full cycle runs (design: Scheduling); verify with reconciler tests using a fake clock or short intervals that cover each of these rules.
- [x] 5.2 Implement the light pass loop: known directories parents first, one checkpoint per directory, `observe_directory`, `list_directory` for changed ones, walking every `UnknownDirectoriesFound` subtree with `walk_index(start=...)`, and `LightPassEnded` (design: Light pass algorithm); verify with tests on `tmp_path` that use `os.utime` and real file operations for: added, deleted, renamed and moved files; a new directory with files; a deleted and a renamed directory; an added and a removed marker; an unchanged tree causing no `list_directory` call; an in-place file modification not reflected until the next full pass; and an MCP rename during a light pass not undone.

## 6. Documentation and verification

- [x] 6.1 Update `media-mcp/README.md`: the `index` configuration example and defaults, a "Light pass" section (what it detects and what it does not), full passes in the reconciliation section, the new status shape with an example per state, and the removal of `verified` and `last_successful_reconciliation_at`; verify that `grep -n "last_successful_reconciliation_at\|\"verified\"" media-mcp/README.md` finds nothing and that the documented example responses match a status response produced in a test.
- [x] 6.2 Update the `media-mcp:verify` skill so that its external-change probe relies on a light pass (long full pass interval, short light pass interval) and its expectations use the new status shape; verify by running the skill against HEAD and checking that the only differences are the status shape and the probe.
- [x] 6.3 Run the `media-mcp:verify` skill end to end and verify that a file created outside MCP appears in `get_media_stats` within one light pass interval plus a few seconds, without a full pass.

## Workflow follow-up

- Archive `remove-live-change-notifications` and `introduce-root-knowledge` before this change (design: Migration Plan).
- Rebuild the `media-mcp` image after merging.
