# Design

## Context

See proposal.md for motivation. Today a root identifier flows from `config.json` (`media_roots` object) through `Libraries` (an identifier → path map), `MediaFileService` (every method takes `root_id`, `_validated_roots` map, inventory under `catalog_root/<root_id>`), `MediaIndexReconciler` (`root_ids` list, `_requested` set, `_next_light` map, work items carrying root lists, mutation commands carrying `root_id`), `KnowledgeBase` (identifier → `RootKnowledge` map, listeners called with `root_id`), `CaptureDateReader` (cache keyed by `(root_id, path)`), `CandidateWorker` (results and debounce windows per root) and the MCP tools. `MediaIndexDiagnostic` and the status, stats and candidates responses also carry `root_id`.

Constraints: the Python typing rules in `.github/instructions/python-typing.instructions.md` apply to new and edited code (no `None` fields standing in for states; unions of frozen dataclasses handled with exhaustive `match`).

## Goals / Non-Goals

**Goals:**
- Remove the root identifier everywhere, not just hide it behind a default, so no code path still loops over or looks up roots.
- Keep every single-root behavior (confinement, link rejection, index states, light/full scheduling, candidate debounce, mutation acknowledgment) unchanged apart from the removed field and parameter.

**Non-Goals:**
- No change to index state semantics, scheduling intervals, naming rules or candidate computation.
- No automatic migration of the existing catalog directory or the old configuration format.
- No merge of `KnowledgeBase` into `RootKnowledge` or other restructuring beyond what removing the identifier requires.

## Decisions

### D1 `media_root` replaces `Libraries` with a single-path value

`config.py` parses `media_root` as a non-empty string into a `MediaRoot` (frozen dataclass holding the unresolved `Path`, with `resolve()` performing today's absolute / no-link / exists / is-directory checks and messages without an identifier). `Libraries` and `libraries.py` are removed; `MediaConfiguration.libraries` becomes `media_root`. The accepted top-level keys become `media_root`, `catalog_root`, `index`, `timezone`, `quicktime_local_time`. If `media_roots` is present, the error says it was replaced by a single `media_root` path, so the deployed config fails with an actionable message rather than the generic "must contain exactly" one.

Alternative considered: keep the `media_roots` object and require exactly one entry. Rejected by the user: it keeps an identifier with no purpose.

### D2 Tools and service methods lose `root_id`

Every `MediaFileService` method drops its `root_id` parameter; `configured_roots()` and `index_root_bindings()` are removed, along with the `list_configured_roots` tool. `_validated_roots: dict[str, Path]` becomes `_validated_root: Path | None`, a cache of the latest resolution; `None` there means "not resolved yet", a lookup that found nothing, which the typing rules allow. `FilesystemObserver` (the reconciler's protocol) drops `configured_roots` and the parameter on every method.

### D3 Diagnostics and responses drop `root_id`

`MediaIndexDiagnostic` becomes `(relative_path, code, message)`. `RootKnowledge.status()` stops emitting `root_id`, so `get_media_index_status` and `get_media_stats` lose it; `CandidateWorker.candidates()` stops emitting it. Log messages that formatted `"%s/%s" % (root_id, path)` log the relative path only.

### D4 Reconciler scheduling for one root

Work items become `FullCycle()`, `RequestedPass()` and `LightPass()` with no root lists, still a `type _Work` union handled by `match`. `_requested: set[str]` becomes a boolean flag guarded by the queue lock; `_next_light: dict` becomes one float (infinite until the first full pass ends). `MutationCommand` drops `root_id`. `_dispatch`, `_scan`, `_light` and `_walk_subtree` drop the parameter. `WorkerFailed` is dispatched once.

### D5 `KnowledgeBase` wraps one `RootKnowledge`

`KnowledgeBase()` takes no identifiers and holds one `RootKnowledge` behind the existing lock; query and `handle` methods drop `root_id`; listeners become `Callable[[], None]`. The "Unknown media root" error disappears with the map. `RootKnowledge` drops its `root_id` field. The knowledge messages and events (`knowledge/messages.py`, `events.py`) carry no root identifier today and stay unchanged.

### D6 Rename candidates for one root

`CaptureDateReader` keys its cache by relative path. `CandidateWorker` keeps one `RootCandidates` result and one debounce window. The window is modelled per the typing rules as a union `Quiet | Dirty(first, last)` rather than `tuple | None`, since "no pending change" is a state, not a failed lookup. `notify()` takes no argument; `candidates()` takes none.

### D7 Inventory directly under `catalog_root`

`create_inventory` writes `<catalog_root>/<relative path>.json`. The catalog/media overlap check compares the catalog with the one root. Alternative considered: keep a fixed subdirectory (for example the old `rodzinne`). Rejected: it would preserve an identifier the configuration no longer has; a one-time manual move is simpler (see Migration Plan).

### D8 Tests and verification tooling

Tests that only exercise multi-root behavior are removed (`test_mutation_on_one_root_during_another_roots_pass_is_kept`, the "other roots continue" part of `test_incomplete_root_retains_records_and_other_roots_continue`, unknown-root tests in `test_server.py`, `test_libraries.py`). Configuration tests switch to `media_root` and gain cases for `media_roots` and non-string `media_root`. `.claude/skills/verify/drive.py` uses one sandbox root: the `dated` tree sits at its top level (the naming rules need root-level `yyyy/MM` folders) and the former `alpha` and `zeta` files move into non-dated folders; it calls tools without `root_id`, and replaces its `media_roots` startup cases with `media_root` ones. Its SKILL.md notes that a pre-change baseline differs in every tool signature.

## Risks / Trade-offs

- [Existing catalog records under `catalog_root/rodzinne/` are no longer seen, so `create_inventory` recreates every record at the new location] → README and the migration plan tell the operator to move the directory's contents up one level before the next `create_inventory`.
- [The deployed `config.json` is rejected after upgrade] → the startup error names `media_root`; the local `config.json` is updated in the same change.
- [MCP clients or saved prompts still pass `root_id`] → the SDK's argument model ignores unknown arguments, so such calls keep working on the one root; `list_configured_roots` calls fail as an unknown tool. The README documents the new signatures, and a server test pins that a stray `root_id` is ignored.
- [Unarchived `refresh-candidates-during-computation` also modifies "Rename candidate tool"] → archive it before this change; this delta already includes its text.

## Migration Plan

1. Archive `refresh-candidates-during-computation`.
2. Merge this change; update `media_server/config.json` to `"media_root": "/mnt/media/source/Rodzinne"`.
3. On the host, move `/mnt/media/catalog/rodzinne/*` to `/mnt/media/catalog/` and remove the empty `rodzinne` directory.
4. Rebuild the `media-mcp` container and reconnect clients.

Rollback: revert the commit, restore the `media_roots` configuration and move the catalog records back under `rodzinne/`.
