# Proposal

## Why

The media index already serves every query from memory. Its SQLite persistence layer exists only to restore that memory after a restart. In exchange it adds a schema, generation bookkeeping, an exclusive owner lock, corruption handling, a configurable database location with overlap and link validation, and a Docker volume. The list must be built and kept current while the application runs, so the durable copy costs more than it is worth.

Separately, external changes currently appear only after the next periodic full rescan (default 60 s). We want the in-memory list to follow filesystem changes promptly while the server runs.

## What Changes

- **BREAKING**: Remove SQLite persistence of the media index. On every start the server builds the index from scratch with a background discovery pass. Until that pass succeeds for a root, status reports the root as scanning and unverified, with the count of records discovered so far.
- **BREAKING**: Remove the `index.database_path` configuration option. A configuration that still contains it is rejected at startup by the existing unknown-key validation. `index.reconcile_interval_seconds` remains, as do two-key configurations.
- Remove the `loading` activity state and the persistence-failure / load-failure diagnostics from index status.
- Add native filesystem change notifications for every configured root. Created, modified, deleted, renamed and moved files and directories, and added or removed `no_media.json` markers, are re-observed and applied to the in-memory index shortly after the change.
- Keep the periodic full reconciliation as a safety net for missed, overflowed or unsupported notifications (for example Docker or WSL2 bind mounts of Windows or network drives). A successful pass now removes every record of that root that the pass did not observe.
- Status reports whether live change notifications are active for each root. If notifications cannot be started, the root falls back to periodic reconciliation only.
- MCP rename/move acknowledgment keeps its current behavior: the index is updated before success is reported, older observations cannot undo it, and partial success is reported explicitly. Index updates are now in memory only.
- Add the `watchdog` runtime dependency.
- Remove the index state directory from the container image. Existing `.media-index/` directories and the `media_project-media-index` volume are no longer used, and the server never deletes them.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `media-file-index`: drop durable restart recovery and persistence configuration and failure requirements. Discovery runs on every start. External changes are applied through native notifications backed by periodic reconciliation. Status reports live-notification state instead of loading and persistence states. Mutations update memory only.

## Impact

- **Code**: `media_server/index.py` (remove `IndexStorage`, `IndexDelta` revision plumbing, the `loading` state; add set-based pass completion support), `media_server/index_coordinator.py` (remove storage, loading and generation logic; consume watcher events), a new watcher module, `media_server/config.py` (drop `database_path` and `validate_index_location`), `media_server/server.py` (lifespan comments about database locks), `media_server/filesystem.py` (`IndexConfiguration` import only).
- **Tests**: remove SQLite tests in `tests/test_index.py`; rewrite the persistence and restart parts of `tests/test_index_coordinator.py`, `tests/test_index_integration.py` and `tests/test_config.py`; add watcher tests.
- **Dependencies**: add `watchdog` to `pyproject.toml` and `uv.lock`.
- **Deployment**: `Dockerfile` (no `.media-index` directory). `../.devcontainer/docker-compose.yml` (outside this OpenSpec root) should drop the `media-index` volume.
- **Docs and tooling**: `README.md` persistent-index sections, `.gitignore` entry, and `.claude/skills/verify` (sandbox config uses `database_path`).
- **Operations**: after every restart, large libraries are unverified until the first full pass completes. Notification watches use inotify watches (one per directory) and count against `fs.inotify.max_user_watches`.
