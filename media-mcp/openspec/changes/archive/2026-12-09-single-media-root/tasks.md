# Tasks

## 1. Configuration and filesystem service

- [x] 1.1 Replace `Libraries` with a `MediaRoot` value in `media_server/` (design D1), delete `libraries.py`, and move its resolution checks and their tests from `tests/test_libraries.py` into a test of `MediaRoot` (messages without an identifier); verify with `uv run pytest tests -k "media_root or MediaRoot"`
- [x] 1.2 Parse `media_root` in `config.py`: accepted keys `media_root`, `catalog_root`, `index`, `timezone`, `quicktime_local_time`; a dedicated error naming `media_root` when `media_roots` is present; an error for a non-string or empty `media_root`. Update `tests/test_config.py` (every `media_roots` fixture, the invalid-configuration table, new cases for `media_roots` and non-string values) and verify `uv run pytest tests/test_config.py` passes
- [x] 1.3 Drop `root_id` from every `MediaFileService` method, remove `configured_roots` and `index_root_bindings`, turn `_validated_roots` into `_validated_root` (design D2), and write inventory records directly under `catalog_root` (design D7). Update `tests/test_filesystem.py`, including an assertion that `create_inventory` writes `<catalog>/<relative path>.json`, and verify `uv run pytest tests/test_filesystem.py` passes
- [x] 1.4 Remove `root_id` from `MediaIndexDiagnostic` and from the diagnostics and log lines `filesystem.py` produces (design D3); verify `uv run pytest tests/test_filesystem.py` still passes and `grep -n root_id media_server/filesystem.py media_server/media_index.py` finds nothing
- [x] 1.5 Update the configuration section of `README.md` (example with `media_root`, startup validation wording, the `index` paragraph that says "alongside `media_roots`", and a one-time catalog migration note: move `catalog_root/<old id>/*` up one level) and verify no `media_roots` remains in it except in that migration note

## 2. Index knowledge

- [x] 2.1 Make `KnowledgeBase` hold one `RootKnowledge` with no identifiers, drop `root_id` from its methods and from `RootKnowledge` and its `status()` output, and make listeners take no argument (design D5). Update `tests/test_knowledge.py` and `tests/test_light_pass.py` and verify both pass

## 3. Reconciler

- [x] 3.1 Rework `MediaIndexReconciler` for one root (design D4): work items `FullCycle`, `RequestedPass`, `LightPass` without root lists in an exhaustively matched union, a boolean requested flag, one next-light time, `MutationCommand` and `acknowledge_mutation` without `root_id`, and `FilesystemObserver` without `configured_roots` or root parameters. Verify `uv run mypy` reports no errors for the module
- [x] 3.2 Update `tests/test_media_index_reconciler.py` and `tests/test_index_integration.py`: remove `test_mutation_on_one_root_during_another_roots_pass_is_kept`, reduce `test_incomplete_root_retains_records_and_other_roots_continue` to the single-root retention behavior, switch fixtures to `media_root`, and verify both files pass

## 4. Rename candidates

- [x] 4.1 Key the `CaptureDateReader` cache by relative path and drop `root_id` from `lookup`, `capture_date_of`, `purge` and `cached`; give `CandidateWorker` one result and a `Quiet | Dirty(first, last)` debounce window, with `notify()` and `candidates()` taking no argument and the response without `root_id` (design D6). Update `tests/test_candidate_worker.py` and verify it passes

## 5. MCP tools

- [x] 5.1 Remove `list_configured_roots` and the `root_id` parameter of every tool in `server.py`, including `_capture_date`, `_check_rename` and `_mutate_media_file`. Update `tests/test_server.py` (tool-name list without `list_configured_roots`, no unknown-root tests, an assertion that no tool schema has a `root_id` property, and a call through the MCP layer with a stray `root_id` argument that still returns the configured root's result) and verify it passes
- [x] 5.2 Update the tool sections of `README.md`: the feature list (no root listing; moves "within the media root"), `get_media_index_status()`, `get_media_stats()` and `get_rename_candidates()` signatures, response examples and tables without `root_id`, error objects with `relative_path`, `code` and `message` only, and no "unknown roots fail" or "other roots" sentences. Verify `grep -n "root_id\|roots" README.md` finds only the migration note

## 6. Tooling, local configuration and integration

- [x] 6.1 Rewrite `.claude/skills/verify/drive.py` for one sandbox root (design D8): one `media_root`, no `list_configured_roots`, tool calls without `root_id`, startup cases for `media_roots`, non-string and empty `media_root` instead of the old `media_roots` cases. Note in `.claude/skills/verify/SKILL.md` that a baseline from before this change differs in every tool signature and in its configuration. Verify `drive.py new/pkg happy` and `drive.py new/pkg startup` run to completion against the working tree as the skill describes
- [x] 6.2 Change the local `media_server/config.json` to `"media_root": "/mnt/media/source/Rodzinne"`, keeping `catalog_root` and the `index` settings, and verify `uv run python -c "from media_server.config import load_media_configuration; print(load_media_configuration())"` parses it
- [x] 6.3 Run the whole suite and static checks: `uv run pytest`, `uv run mypy` and `uv run ruff check` pass; `uv run ruff format --check` reports only `.claude/skills/verify/drive.py`, which was already unformatted at HEAD and is left as is; `grep -rn "root_id\|media_roots\|configured_roots\|Libraries" media_server tests` finds only the `media_roots` rejection in `config.py` and the tests that assert it and the absence of `root_id`

## Workflow follow-up

- Archive `refresh-candidates-during-computation` before archiving this change: both modify the "Rename candidate tool" requirement and this delta is written on top of that change's version.
- When archiving, update the Purpose of `openspec/specs/media-file-index/spec.md` from "configured media roots" to "the configured media root".
- On the host, before the next `create_inventory`: move `/mnt/media/catalog/rodzinne/*` to `/mnt/media/catalog/`, then rebuild the `media-mcp` container and reconnect MCP clients.
