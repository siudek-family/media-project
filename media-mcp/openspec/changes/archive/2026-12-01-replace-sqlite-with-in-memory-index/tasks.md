# Tasks

## 1. Dependency

- [x] 1.1 Add `watchdog` (`>=7,<8`) to `[project].dependencies` in `pyproject.toml` and run `uv lock`. Verify `uv run --locked python -c "from watchdog.observers import Observer; print(Observer)"` prints `InotifyObserver`.

## 2. Configuration without persistence

- [x] 2.1 In `media_server/index.py`, reduce `IndexConfiguration` to `reconcile_interval_seconds`. In `media_server/config.py`, accept `index` with only that key so a leftover `database_path` is rejected as an unknown key. Remove `validate_index_location` and its call in `load_media_service`. Verify with updated `tests/test_config.py`: defaults, overrides, invalid interval, and the unknown-key error (including `database_path`). Delete the unsafe-location and linked-database tests.
- [x] 2.2 Remove `.media-index` handling from `Dockerfile` (the `mkdir`/`chown`). Keep the `**/.media-index` line in `.dockerignore` and the root `../.gitignore` entry, so leftover local databases are never committed or copied into images. Verify `grep -rn "media-index\|sqlite" Dockerfile media_server` returns nothing.

## 3. In-memory index store

- [x] 3.1 In `media_server/index.py`:
  - delete `IndexStorage`, `IndexStorageError` and the `sqlite3` import;
  - drop `loading` from `IndexState` and default `RootView.state` to `scanning`;
  - remove `restore_status` and `next_revision`;
  - make `publish(root_id, records, removed)` self-increment `revision`;
  - add `paths(root_id, prefix="")`;
  - add a `notifications` flag to `RootView`, exposed as `live_notifications` in `status()`/`page()`.

  Verify by rewriting `tests/test_index.py` around `IndexView`: revision bumps only on change, prefix snapshot, coherent pages, and the status fields with no absolute paths.

## 4. Coordinator without storage

- [x] 4.1 In `media_server/index_coordinator.py`:
  - remove storage open/close, `_load`, load cursors, generations, `storage` and the `sqlite3`/`IndexStorageError` exception branches;
  - start directly with scanning;
  - implement set-based stale removal after an error-free pass (batched, checkpointed, honoring `_invalidations`).

  Verify by updating `tests/test_index_coordinator.py`. Keep discovery, convergence, marker, incomplete-root, mutation and older-batch tests. Remove persistence and loading tests. Add a test that a degraded pass removes nothing, and one that a successful pass removes unseen paths except those protected by a mutation acknowledged during the pass.
- [x] 4.2 Keep mutation acknowledgment semantics with in-memory publication only (partial-success error on `OSError`/`MediaAccessError`, reconciliation requested). Verify with `test_partial_success_keeps_filesystem_outcome_and_recovers`, adapted to an observation failure instead of a storage failure.

## 5. Subtree observation

- [x] 5.1 Add an optional relative `start` directory to `MediaFileService.walk_index`. It walks only that subtree, applies confinement and link rejection, and yields nothing (with no diagnostic) when an ancestor holds a `no_media.json` marker. Verify with new `tests/test_filesystem.py` cases: a subtree under a marked ancestor, a missing start directory, a link in the start path, and normal subtree enumeration.

## 6. Live change notifications

- [x] 6.1 Create `media_server/watcher.py`, as in design Decision 3:
  - a `RootWatcher` that schedules one recursive watchdog watch per resolved root;
  - conversion of event paths to root-relative POSIX hints, with outside-root paths dropped;
  - source and destination hints for moves;
  - overflow and emitter errors reported through a callback.

  Verify with unit tests that feed synthetic watchdog events to the handler and assert the enqueued hints and the callbacks.
- [x] 6.2 Integrate hints into the coordinator queue:
  - coalescing per root and path, with a 0.5 s debounce capped at 2 s;
  - file re-observation via `index_file_info`;
  - directory and `no_media.json` handling via a subtree walk plus prefix-scoped stale removal;
  - epoch and invalidation updates per processed hint.

  Verify with coordinator tests using a real temp directory and a long reconcile interval (for example 3600 s), so changes can only come from notifications: create, modify, delete, file rename, directory rename, directory delete, marker add/remove, and a symlink created inside the root (not indexed). Each must be reflected within a bounded wait.
- [x] 6.3 Handle notification lifecycle and failures (design Decision 5):
  - start watches after the worker accepts commands;
  - per-root setup failure sets `live_notifications=false` and adds a `notifications_unavailable` diagnostic, with periodic passes continuing;
  - retry at most once per interval;
  - overflow triggers an immediate reconciliation of that root;
  - `stop()` stops and joins the observer before the worker.

  Verify with tests that monkeypatch `Observer.schedule` to raise (the root is still reconciled periodically, and other roots stay live), that inject an overflow (a reconciliation pass starts without waiting for the interval), and that check shutdown leaves no observer or worker threads alive.

## 7. Server, docs and tooling

- [x] 7.1 Update `media_server/server.py` lifespan comments and the `main()` comment that refer to database locks or storage failures. Verify `uv run --locked pytest tests/test_server.py` passes.
- [x] 7.2 Rewrite `tests/test_index_integration.py`:
  - stdio discovery and cleanup with no state files created in the config directory;
  - an external file created after startup appearing via notification while the interval is long;
  - a restart showing `scanning`/unverified and then converging.

  Verify the test passes.
- [x] 7.3 Update `README.md`:
  - replace the "Persistent index configuration" sections with in-memory behavior;
  - document `reconcile_interval_seconds`, unknown `index` keys being rejected, `live_notifications`, the bind-mount caveat, and `fs.inotify.max_user_watches`;
  - remove the database volume paragraph.

  Verify `grep -n -i "sqlite\|database" README.md` returns no index-storage references.
- [x] 7.4 Update `.claude/skills/verify/SKILL.md` and `drive.py`: drop `database_path` from the sandbox config and replace the `index-in-root` negative case with an unknown-index-key case (`database_path`). Verify by running the `/verify` skill and confirming every scenario reports as expected.

## 8. Integration check

- [x] 8.1 Run `uv run --locked pytest` and `uv run --locked mypy media_server`, and run `openspec validate replace-sqlite-with-in-memory-index --strict`. All must pass.

## Workflow follow-up

- `../.devcontainer/docker-compose.yml` is outside this OpenSpec root. Remove the `media-index:/app/media_server/.media-index` mount and the `media-index` volume declaration there, then rebuild the `media-mcp` container.
- After the container is rebuilt, check the real `/mnt/media` mount: touch a file and see whether `live_notifications` updates arrive before the periodic pass. If they do not, consider lowering `reconcile_interval_seconds`.
- Archive the change after review and implementation.
