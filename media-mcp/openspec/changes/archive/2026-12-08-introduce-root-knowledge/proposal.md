# Proposal

## Why

What the server knows about the files of a root, and the rules for changing that knowledge, are scattered: `IndexCoordinator` mixes deciding when to look at the filesystem, looking at it, and deciding which observations it may accept (epochs, path protection after mutations, "incomplete observations never prove deletion"), while `IndexView` holds the records together with a lifecycle state machine hidden in the conditions of `activity()` and `begin_pass()`. Modelling the knowledge of one root as an aggregate, in the spirit of an Axon aggregate or a persistent Akka actor, gives those rules one pure, thread-free owner that receives commands and observations and tells the rest of the server what changed, and separates it from finding files.

## What Changes

- Introduce `RootKnowledge`, one aggregate per configured root, that owns the indexed records, the per-root observation epochs and path protections, the mutation-failure marker and the lifecycle state (`scanning`, `reconciling`, `ready`, `degraded`, `error`, verification, errors). It performs no I/O, reads no clock and starts no threads; it accepts commands and observation facts and returns the knowledge events they cause.
- Rename `IndexCoordinator` to `MediaIndexReconciler` (module `media_index_reconciler.py`). It keeps the worker thread, the command queue and scheduling, runs the filesystem observations and feeds their results to `RootKnowledge` as facts, and acts on the events it gets back (for example a reconciliation request).
- Give the observation side a name: the reconciler depends on a narrow `FilesystemObserver` protocol (walking a root, observing one path) that `MediaFileService` already satisfies.
- Replace `IndexView` with `KnowledgeBase`, which holds the knowledge of all roots and serves MCP tools and `CandidateWorker` with unchanged read methods (`paths`, `snapshot_paths`, `record`, `status`, `stats`, `subscribe`).
- Prefix every index type and module with `Media`, matching `MediaFileService` and the external `get_media_index_status`: `index.py` becomes `media_index.py`, and `IndexConfiguration`, `IndexDiagnostic`, `IndexState`, `IndexMutationError` and `IndexStartupError` become `MediaIndexConfiguration`, `MediaIndexDiagnostic`, `MediaIndexState`, `MediaIndexMutationError` and `MediaIndexStartupError`. Method names (`walk_index`, `index_file_info`, `resolve_index_root`) stay.
- Keep the word "index" for everything visible from outside (MCP tools, status fields, the `index` configuration key, specs); "knowledge" names the internal model.
- No behaviour change: same tool names, arguments, results and status fields, same reconciliation and mutation semantics.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is a pure internal refactor; the change sets `skip_specs: true`.

## Impact

- Code: new `media_server/knowledge.py` (`RootKnowledge`, `KnowledgeBase`, messages and events); `media_server/index_coordinator.py` becomes `media_server/media_index_reconciler.py`; `media_server/index.py` becomes `media_server/media_index.py` and keeps only the shared data types and the statistics summary; `media_server/server.py` and `media_server/rename_candidates.py` follow the renames, as do `filesystem.py`, `config.py` and every other importer of the renamed types.
- Tests: new given/when/then tests for `RootKnowledge`; lifecycle and accounting tests in `tests/test_index.py` (renamed `tests/test_media_index.py`) move to them; `tests/test_index_coordinator.py` becomes `tests/test_media_index_reconciler.py` with its behavioural assertions kept as the safety net; tests reaching into private attributes (`_commands`, `_queue_lock`, `_stop`) follow the rename.
- Sequencing: builds on `remove-live-change-notifications`, which is implemented first; this change assumes notifications, change hints and the `live_notifications` status field are already gone.
- Unaffected: MCP tool names, arguments and results; `config.json` format, including its `index` key; spec requirements.
