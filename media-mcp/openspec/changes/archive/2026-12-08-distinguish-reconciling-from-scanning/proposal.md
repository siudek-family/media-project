# Proposal

## Why

On a real library (~64,000 files, ~900 GB) the first full pass takes well over 20 minutes, much longer than the default 60-second reconciliation interval. The worker schedules the next full cycle from the *start* of the previous one, so passes run back to back, and every pass reports `state: "scanning"` with `verified: false`. A client therefore sees a complete, verified index as permanently "partial": after the first pass finished at 20:32:03, status flipped back to `scanning`/`false` within seconds, and a client polling for `verified: true` missed the moment entirely. The README already promises that the interval runs *after* each cycle, so the code also disagrees with the documentation.

## What Changes

- Add a `reconciling` index state for a full pass of a root whose previous pass ended `ready`. During `reconciling`, `verified` stays `true`, so statistics remain trustworthy while the pass rechecks the filesystem.
- Keep `scanning` (with `verified: false`) for the first pass after start and for passes that follow `degraded` coverage. A root in `error` keeps its current behavior: it stays in `error` until a pass succeeds.
- Schedule the next periodic full cycle `reconcile_interval_seconds` after the previous full cycle *ends*, not after it starts, so a long pass is followed by an idle `ready` period instead of an immediate new pass. Prompt reconciliations requested after a notification overflow or a mutation failure are unchanged.
- Update the README state table and the description of `verified`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-index`: the status requirement lists `reconciling` among the distinguishable states; two added requirements keep a verified root verified while a pass rechecks it and define the periodic interval as idle time after a full cycle ends.

## Impact

- Code: `media_server/index.py` (`IndexState`, new `IndexView.begin_pass`), `media_server/index_coordinator.py` (`_scan`, `_due_roots`, `_run`).
- API: `get_media_index_status` and `get_media_stats` can now return `state: "reconciling"`. Clients that treat any state other than `ready` as "not verified" keep working, but should read `verified` rather than the state name.
- Tests: `tests/test_index.py`, `tests/test_index_coordinator.py`.
- Docs: `README.md` "Index MCP tools" state table and `verified` paragraph.
- No configuration changes; `reconcile_interval_seconds` keeps its name and default.
- The unarchived change `replace-file-listings-with-media-stats` also modifies `media-file-index`, but touches different requirements; the two do not conflict.
