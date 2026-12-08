# Design

## Context

See proposal.md for motivation. This design starts from the code after `remove-live-change-notifications` and `introduce-root-knowledge`: `MediaIndexReconciler` runs full passes on one worker thread and feeds facts to `RootKnowledge` through `KnowledgeBase.dispatch`; `RootKnowledge` owns records, per-root epochs and path protections, the mutation-failure marker and the lifecycle; `FilesystemObserver` (satisfied by `MediaFileService`) offers `walk_index` and `index_file_info`.

Relevant observations:

- `MediaFileService.walk_index` already `lstat`s every directory before `os.scandir`, so a directory's modification time is available during a full pass at no extra cost. It also already detects `no_media.json` inside a listed directory and accepts a `start` directory to walk one subtree.
- On the deployed mount (Windows drive over drvfs/9p) a directory's modification time changes immediately when Windows creates, renames or deletes an entry in it, with 100 ns resolution. A walk with `stat` of every entry takes about 110 s for 64,760 entries; listing the 531 directories takes about 4 s.
- The status lifecycle today: `verified` is true exactly in `ready` and `reconciling`; `last_successful_reconciliation_at` is set on every successful full pass and never cleared. `CandidateWorker` skips a root while that time is unset and reports `verified` in `get_rename_candidates`.

## Goals / Non-Goals

**Goals:**

- Added, deleted, renamed and moved files and directories, and marker changes, reach the index within about one light pass interval plus its duration.
- Light passes never weaken the guarantees of full passes: incomplete observations still never prove deletion, and acknowledged MCP mutations are never undone by older observations.
- Status represents each state with only the fields valid in it, without `null`.

**Non-Goals:**

- Detecting files modified in place between full passes.
- Parallel traversal of a full pass.
- Changing other tool responses, such as `get_rename_candidates`, beyond reading the new state.

## Decisions

### Light pass algorithm

```
 light pass of root R (state ready or degraded, no full pass running)
   token = dispatch(R, LightPassStarted)
   for each known directory D of R (sorted, parents before children):
       checkpoint                           # mutations are handled between directories
       m = observe_directory(R, D)          # one lstat
       if m failed:            dispatch(R, DirectoryUnobservable(D, diagnostic, token)); continue
       if m == recorded(D):    continue
       listing = list_directory(R, D)       # lstat D first, then scandir + lstat of entries
       dispatch(R, DirectoryListed(D, listing, token))
           -> events: FilesLearned/Updated/Forgotten, DirectoriesForgotten,
                      UnknownDirectoriesFound(subdirs)
       for each S in UnknownDirectoriesFound:
           walk_index(R, start=S)           # same as a full pass, limited to S
           dispatch(R, FilesObserved(...), DirectoriesObserved(...), SubtreeWalked(S, complete, token))
   dispatch(R, LightPassEnded(token, timestamp))
```

- The recorded time of a directory is the time read **before** it is listed. A change that lands between the `lstat` and the listing is then either in the listing or detected by the next light pass, because the next `lstat` sees a time different from the recorded one.
- Times are compared for inequality, not order, so a directory restored with an older time is still re-listed.
- Known directories are those a full pass or a light pass observed: every listed directory, including the root and directories without eligible files, and directories excluded by a marker (recorded as excluded; their descendants are not known). A directory whose marker disappears is therefore re-listed and its subtree walked.
- A directory that no longer exists fails `observe_directory`; it is reported only as unobservable and nothing is forgotten. Its parent, whose time changed, is re-listed in the same pass and its complete listing proves the directory gone, so its subtree is forgotten then. Parents are visited before children so that this happens before the vanished child is reached; a child already forgotten by its parent's listing is skipped.
- Directories are checked one per checkpoint, so an MCP rename or move waits at most for one `lstat`, one listing or one subtree walk step.

Alternative: list every directory on each light pass (about 4 s measured, like `find -type d`). Rejected as the default because one `lstat` per directory is cheaper and needs no listing of unchanged directories; listing everything would also not detect in-place modifications, so it buys nothing.

### Observation API

`FilesystemObserver` grows two methods, implemented by `MediaFileService` with the same confinement, link and marker rules as `walk_index`:

- `observe_directory(root_id, relative) -> DirectoryMetadata | MediaIndexDiagnostic`: one `lstat`; a link, reparse point or non-directory is a diagnostic.
- `list_directory(root_id, relative) -> DirectoryListing | MediaIndexDiagnostic`: `lstat` of the directory, `scandir`, `lstat` of each entry; returns the directory's time, whether it holds a `no_media.json` marker, its eligible files as `FileMetadata`, its subdirectory names, and per-entry diagnostics. A listing with entry diagnostics is incomplete.

`walk_index` additionally yields a `DirectoryMetadata(relative_path, modified_at_ns, excluded)` for every directory it lists or finds excluded, so a full pass records every known directory. `modified_at_ns` is `st_mtime_ns`, compared exactly.

### Knowledge of directories in RootKnowledge

`RootKnowledge` keeps `directories: dict[str, DirectoryKnowledge]`, each with the recorded time and whether it is excluded. Rules:

- `DirectoriesObserved(directories, as_of)` from a full pass or a subtree walk records them; a successful full pass also forgets directories it did not see, under the same conditions as unseen files.
- `DirectoryListed(D, listing, as_of)` with a complete listing replaces the direct children of `D`: files of `D` not in the listing are forgotten and listed files learned or updated, known subdirectories not in the listing are forgotten with their whole subtree of files and directories, and unknown subdirectories are returned as `UnknownDirectoriesFound`. A marker makes `D` excluded and forgets its whole subtree. Paths protected after `as_of` by an MCP mutation are left untouched, as for full passes.
- An incomplete listing records what it saw, forgets nothing and is reported like `DirectoryUnobservable`.
- `SubtreeWalked(S, complete, as_of)` forgets known paths under `S` that the walk did not see only when the walk was complete.

The decisions stay in `RootKnowledge`; `MediaIndexReconciler` only decides when to observe and which directories to walk next.

### State union

The lifecycle becomes a union of frozen dataclasses, following the repository rule "make illegal states unrepresentable" (task 1.4 of `introduce-root-knowledge`):

```python
type RootState = Scanning | Reconciling | Ready | Degraded | Error
# Reconciling(verified_at, lists_checked_at), Ready(verified_at, lists_checked_at), Degraded(lists_checked_at)
```

| From | Message | To |
|---|---|---|
| `Ready(v, l)` | `PassStarted` | `Reconciling(v, l)` |
| any other | `PassStarted` | `Scanning`, except `Error`, which stays `Error` |
| `Scanning`, `Reconciling`, `Error` | `PassCompleted(t)` | `Ready(t, t)` |
| `Scanning`, `Reconciling` | `PassIncomplete(t)` | `Degraded(t)` |
| `Error` | `PassIncomplete` / `PassCancelled` | `Error` (errors appended, at most 101) |
| `Scanning`, `Reconciling` | `PassCancelled` | `Degraded(t)` where `t` is the cancellation time, as today's `cancelled` diagnostic |
| `Ready(v, l)` / `Degraded(l)` | `LightPassEnded(t)` | `Ready(v, t)` / `Degraded(t)` |
| any | `MutationNotIndexed`, `PassFailed`, `WorkerFailed` | `Error` |

`Degraded` always has `lists_checked_at`: it is entered only when a full pass ends, which confirmed the listings it could read. The JSON form is `{"name": "<state>", ...fields}`, with times as UTC ISO 8601 strings. `CandidateWorker` keeps its behaviour through a `KnowledgeBase.full_pass_ended(root_id) -> bool` query (set once the first full pass of the root ends in any way) instead of reading a timestamp, and reports `verified` in `get_rename_candidates` as "state is `ready` or `reconciling`".

### Light pass errors

Light-pass diagnostics are kept apart from full-pass diagnostics in `RootKnowledge` and both are reported in `errors`. Each light pass replaces the previous light-pass diagnostics; a full pass that ends clears them. A light-pass failure in `Ready` returns `ReconciliationNeeded`; in `Degraded` it does not, because a permanently failing directory would otherwise trigger a full pass every light pass interval.

### Scheduling

`MediaIndexReconciler` keeps one schedule per root for light passes (next due time, measured from the end of that root's previous light pass) beside the existing full cycle schedule (measured from the end of the previous full cycle). When both are due, the full cycle runs first and the light passes of roots it covers are postponed by one light interval after it ends. A root becomes eligible for light passes when its first full pass ends; a light pass is skipped while the root is `Scanning`, `Reconciling` or `Error`.

### Configuration

`MediaIndexConfiguration` gets `light_pass_interval_seconds: float = 30` and the default of `reconcile_interval_seconds` becomes 600. `config.py` accepts both keys in `index`, each positive and finite, and rejects every other key with an error that names both.

## Risks / Trade-offs

- [In-place modifications stay invisible for up to about two full pass durations plus the 600 s interval] → Accepted; such modifications are rare in a photo library and the full pass still catches them.
- [A filesystem that does not update directory times on entry changes] → Light passes then miss changes and full passes remain the safety net; measured behaviour on the deployed mount is correct.
- [A directory renamed and a new one created under the old name between two light passes] → The old name's time differs, so it is re-listed and its contents replace the old knowledge; the parent's listing finds the moved directory as unknown and walks it.
- [Status shape change breaks a client] → BREAKING note, README update; the only client is the user's MCP setup.
- [Light pass work competes with MCP mutations on the worker thread] → One directory per checkpoint keeps waits short; about 531 `lstat` calls per root every 30 s.

## Migration Plan

1. Implement and archive `remove-live-change-notifications` and `introduce-root-knowledge` first; this change uses `RootKnowledge`, `KnowledgeBase` and the `exhaustive-match` rule they introduce, and modifies the status requirement in the form `remove-live-change-notifications` introduces.
2. Implement this change and rebuild the `media-mcp` image. No configuration edit is needed; the deployed `config.json` has no `index` object and gets the new defaults.
3. Rollback: rebuild the previous image; configurations that set `light_pass_interval_seconds` must drop it, because the previous version rejects unknown `index` keys.
