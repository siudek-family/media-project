# Proposal

## Why

Once live change notifications are gone (`remove-live-change-notifications`), external changes reach the index only through full passes, and a full pass of the deployed library (64,760 entries on a Windows drive mounted over 9p) takes about 110 s, so a new photo synced by OneDrive appears only after several minutes. Measurements on the same mount show that a directory's modification time changes immediately when Windows adds, deletes or renames an entry in it, and that checking all 531 directories takes about 4 s. Comparing directory modification times therefore detects new, deleted, renamed and moved files in well under a minute, at a small fraction of the cost of a full pass.

## What Changes

- Add a **light pass**: at a configurable interval, the server checks the modification time of every directory it knows and re-lists only directories whose time differs from the one it recorded, walking newly appearing subdirectories in full. It detects added, deleted, renamed and moved files and directories and added or removed `no_media.json` markers, but not files modified in place.
- The existing periodic traversal becomes the **full pass**; it still detects everything, including files modified in place, and is the only pass that verifies a root.
- **BREAKING** (configuration): the default `index.reconcile_interval_seconds` changes from 60 to 600; the `index` object accepts the new optional `light_pass_interval_seconds` (default 30).
- **BREAKING** (status): `state` becomes an object whose `name` is `scanning`, `reconciling`, `ready`, `degraded` or `error` and whose other fields depend on the state: `verified_at` (time of the full pass that verifies the root) in `reconciling` and `ready`, and `lists_checked_at` (time directory listings were last confirmed by a full or light pass) in `reconciling`, `ready` and `degraded`. The `verified` and `last_successful_reconciliation_at` fields are removed; no field is ever `null`. This applies to `get_media_index_status` and `get_media_stats`.
- Light passes run only after a root's first full pass in this process has ended, never during a full pass and not in the `scanning`, `reconciling` or `error` states; they run in `ready` and `degraded`.
- A failed light-pass observation is reported in `errors` and never proves deletion; in `ready` it requests a prompt full pass.
- Rename-candidate lists are also recomputed after light passes that change the index.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-index`: adds the light pass; periodic reconciliation consists of full and light passes; the configuration accepts the light pass interval and changes the full pass default; status reports the state as an object with state-specific fields and without `verified` or `last_successful_reconciliation_at`; incomplete light-pass observations do not prove deletion.
- `media-filename-normalization`: candidate lists follow index changes made by light passes.

## Impact

- Code: `media_server/filesystem.py` reports directory observations during walks and observes and lists single directories; `media_server/knowledge.py` holds directory knowledge, the light pass messages and the state union; `media_server/media_index_reconciler.py` schedules light passes; `media_server/config.py` and `media_index.py` accept the new interval; `media_server/rename_candidates.py` reads the state union.
- MCP clients: status and statistics responses change shape (see What Changes).
- Configuration: existing files stay valid; roots without an `index` object get full passes every 600 s and light passes every 30 s.
- Docs and tooling: `media-mcp/README.md` and the `media-mcp:verify` skill.
- Sequencing: builds on `remove-live-change-notifications` and `introduce-root-knowledge`, which are implemented and archived first.
