# Design

## Context

See `proposal.md` for motivation and `specs/media-file-index/spec.md` for the behavior contract.

Current structure (observed):

- `media_server/index.py`:
  - `IndexStorage` holds SQLite state: schema, owner lock, per-root `revision` and `generation`, and `records`.
  - `IndexView` is the lock-protected in-memory map plus a sorted key list. It already serves `status()` and `page()`.
- `media_server/index_coordinator.py`:
  - `IndexCoordinator` owns a single non-daemon worker thread that opens storage, loads persisted batches (`_load`), scans roots (`_scan`), and drains `MutationCommand`s between bounded steps (`_checkpoint`).
  - Overlapping scans cannot undo acknowledged mutations, because the epoch-based `_invalidations` map protects those paths.
  - Deletions are found by a generation sweep (`unseen_batch`) after an error-free pass.
- `MediaFileService.walk_index` / `index_file_info` (`filesystem.py`) already give live, confined, link-rejecting, marker-aware observations. They stay unchanged.
- `config.py` parses `index.database_path` / `reconcile_interval_seconds`. `validate_index_location` checks the database location.
- The media library is mounted in the `media-mcp` container at `/mnt/media` on a WSL2 host. Whether inotify events reach that bind mount depends on the source filesystem. Windows drives and network drives typically deliver none.
- `watchdog` 7.1.1 imports on Python 3.15 and selects `InotifyObserver` on Linux. It is pure Python (inotify via ctypes), so no build toolchain is needed in the slim image.

## Goals / Non-Goals

**Goals:**
- Keep one worker thread as the only writer of `IndexView`. Notifications, scans and mutation acknowledgments are all serialized through it, so the existing epoch and invalidation reasoning still holds.
- Remove all persistence code paths rather than leaving a disabled storage layer.
- Treat notifications as hints that cause a live re-observation, never as data.

**Non-Goals:**
- Persisting or snapshotting the index in any form, including cache files and pickles.
- Polling-based observers (`watchdog`'s `PollingObserver`). The periodic full pass already plays that role.
- Changing tool signatures, record fields, pagination, or JSON inventory behavior.
- Making the periodic interval adaptive. The default stays at 60 s.

## Decisions

### 1. Delete `IndexStorage`; `IndexView` becomes the store

Remove `IndexStorage`, `IndexStorageError`, the SQLite imports, `IndexConfiguration.database_path`, `restore_status`, load cursors and `_load`. `IndexView` keeps its lock, record dict, sorted keys and `page()`/`status()`.

`IndexView.publish(root_id, records, removed)` increments `revision` by 1 whenever content changes. It no longer receives an externally computed revision, because there is no durable revision to stay ahead of. Revisions restart at 0 in each process. That is acceptable because the spec promises only change detection between pages, not cross-process monotonicity.

`IndexState` becomes `"scanning" | "ready" | "degraded" | "error"`. Initial state is `scanning`, with `verified=False` and `last_success=None`.

*Alternative considered:* keep SQLite as an optional cache. Rejected because the user explicitly wants it gone, and an optional cache keeps every failure mode.

### 2. Set-based deletion per successful pass

Replace the generation column with an in-memory set. During `_scan` the worker accumulates `seen: set[str]` of the relative paths yielded as `FileMetadata`.

If the pass finishes with no diagnostics, no mutation failure since its start, and no cancellation, the worker computes `stale = view.paths(root) - seen`. It then removes the stale paths that are not protected by `_invalidations` newer than the pass's start epoch. Removal is done in batches of `batch_size`, with `_checkpoint()` between batches, so mutations stay responsive.

`IndexView` gains a `paths(root_id)` snapshot accessor (a copy of the keys taken under the lock).

Memory cost is one extra set of path strings per pass. Path strings are shared with the view where interned by the walker; otherwise the cost is proportional to the record count, the same order as the index itself. Incomplete passes remove nothing, preserving "Incomplete observations do not prove deletion".

### 3. Watcher module feeding the worker queue

Add `media_server/watcher.py` with a `RootWatcher` that wraps one `watchdog` `Observer`. It schedules one recursive watch per root on the resolved root path. The handler runs on watchdog's thread, does no filesystem or index work, and only:

1. Converts `event.src_path` (and `dest_path` for moves) to a POSIX relative path under its root. It drops anything outside the root or equal to the root itself.
2. Enqueues a `ChangeHint(root_id, relative_path, is_directory)` into the coordinator's existing command queue, so it shares `_queue_lock` and `_wake`. A move enqueues hints for both its source and its destination.
3. On an overflow signal (`IN_Q_OVERFLOW`, which watchdog surfaces as an `EventsLostEvent`), requests a prompt reconciliation of that root. The subscription itself survives an overflow, so notifications stay active. If the watched root itself is deleted or moved, the subscription has ended: the root's notifications are marked inactive, a reconciliation is requested, and setup is retried at the next periodic cycle. Directory `modified`/`attrib` events and open/close-without-write events are dropped, because they say nothing about which descendant changed.

Event classes all collapse to "re-observe this path". Created, modified, deleted, moved and closed events need no different handling because the live filesystem is the source of truth.

*Alternative considered:* apply the event contents directly, e.g. delete on `FileDeletedEvent`. Rejected because events reorder, coalesce and race with MCP mutations. Re-observing is idempotent and reuses the existing validation.

### 4. Worker handling of hints (coalesced, after a short debounce)

The worker drains hints in `_checkpoint()` alongside mutation commands. Hints are coalesced into a per-root `dict[path, is_directory]` and processed once no new hint has arrived for `debounce_seconds` (default 0.5 s, internal and not configurable). The debounce also has an upper bound (2 s) so a constant stream of events cannot starve processing.

Processing for each coalesced path:

- **File-like path (`is_directory=False`)**: run `service.index_file_info(root, path)`. If it returns a record, publish it. If it returns `None` (ineligible), removes it, or raises `FileNotFoundError`/`MediaAccessError`/`InvalidMediaPath`, remove the path. Treat any other `OSError` as a diagnostic: the record is retained and the root goes to `degraded`, with a reconciliation requested.
- **Directory path, or the `no_media.json` filename**: rescan the subtree of that directory (for the marker, its parent).
  - Add `MediaFileService.walk_index(root_id, start="")` with an optional relative start directory. It walks from there, using the same confinement and marker checks, and also checks the start directory's ancestors for markers.
  - After an error-free subtree walk, remove the view paths under that prefix that were not seen (set-based, as in Decision 2, scoped by prefix).
  - If the directory no longer exists, remove every view path under the prefix.
- Each processed hint bumps `_epoch` and records `_invalidations[(root, path)]`, the same as a mutation. A full scan running at the same time therefore cannot resurrect or delete paths the hint just settled using older observations.

A subtree rescan runs inside the worker but checkpoints between batches like `_scan`. Running it means "pause the current full pass, settle the hint, resume", which the epoch logic already supports.

Hints received while a full pass is running for the same root are still processed immediately. They are not deferred to the end of the pass.

### 5. Notification state and failure handling

`RootView` gains `notifications: bool`, reported in status as `"live_notifications": true|false`.

The coordinator starts the watcher after the worker is accepting commands. That way the first events are not lost, and the initial scan covers anything earlier.

If `Observer.schedule` or `start` raises (for example `OSError: inotify watch limit reached`, `ENOSPC`, or an unsupported filesystem), the coordinator:
- logs the error to stderr;
- leaves `live_notifications=false`;
- adds an `IndexDiagnostic(root, ".", "notifications_unavailable", ...)` to the root's errors without changing its verification state;
- continues with periodic reconciliation.

Watch setup happens per root, so one failing root does not affect others.

The coordinator does not retry notification setup on every pass. It retries once per reconciliation interval at most. A successful retry flips the flag back.

*Known limitation, recorded rather than solved:* on bind mounts that silently deliver no events, setup succeeds and `live_notifications` reads `true`, but nothing arrives. The spec handles this through periodic reconciliation. README documents that `live_notifications` means "subscribed", not "proven to be delivered".

### 6. Mutation acknowledgment unchanged except storage

`_command` keeps its structure: it bumps the epoch, invalidates source and destination, runs `index_file_info(destination)`, and publishes with source removed. The `sqlite3.Error`/`IndexStorageError` branches go away. `OSError`/`MediaAccessError` from observing the destination still produce the explicit partial-success `IndexMutationError` and request reconciliation. A notification for the same paths afterwards re-observes them and converges to the same state.

### 7. Configuration

`parse_media_configuration` accepts `index` with only `reconcile_interval_seconds`. A leftover `database_path` gets the same generic unknown-key error as any other key; there is no removal-specific message.

Remove `validate_index_location` and its call in `load_media_service`. `IndexConfiguration` keeps only `reconcile_interval_seconds`.

### 8. Lifecycle

`IndexCoordinator.stop()`:
1. stops accepting commands;
2. stops and joins the observer threads, so no new hints arrive;
3. sets the stop event, then joins the worker.

Pending mutation commands fail exactly as today. `start()` no longer can fail on storage. It still propagates an unexpected worker crash before `_started`. Server lifespan comments about "exclusive database lock" are updated.

## Risks / Trade-offs

- [Large libraries are unverified for minutes after every restart] → Status already exposes `scanning`/`verified=false` and the growing count. This trade-off was explicitly accepted. Records still appear incrementally.
- [inotify watch limit (one watch per directory) exceeded on big trees] → Setup failure degrades to periodic-only, with an explicit diagnostic. README documents raising `fs.inotify.max_user_watches` on the host. In containers that sysctl is host-wide.
- [Bind mount delivers no events while reporting subscribed] → Periodic reconciliation (60 s default) stays as the safety net. The limitation is documented in README and in the status field description.
- [Event storms (bulk copy of thousands of files) cause many re-observations] → Coalescing by path, debounce with a cap, and one `lstat`-level observation per path. For a directory-creation storm, a single subtree rescan covers the children.
- [Watchdog thread overhead and a new dependency] → One observer thread per process, and a pure-Python package pinned via `uv.lock`.
- [Watch on a directory that is later replaced by a symlink] → Hints are only paths. `index_file_info`/`walk_index` reject link components, so nothing behind a link is indexed. The inotify emitter is created with `follow_symlink=False`, its default.

## Migration Plan

1. Deploy the new image. On start the server ignores any existing `.media-index/` directory or volume and runs initial discovery.
2. Operators remove `index.database_path` from `config.json` if present. Otherwise startup fails with the generic unknown-key configuration error.
3. Optionally delete the old `.media-index/` directory and the `media_project-media-index` volume, and drop the volume from `../.devcontainer/docker-compose.yml`.
4. Rollback means redeploying the previous image. Its SQLite database will be stale and gets reconciled by its own periodic pass.

## Open Questions

- Whether to raise the default `reconcile_interval_seconds` once notifications are proven reliable on the actual mount. This can be tuned later through configuration without changing specs or tasks.
