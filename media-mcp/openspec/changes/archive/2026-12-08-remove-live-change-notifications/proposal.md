# Proposal

## Why

The only deployment serves a OneDrive folder on a Windows drive, bind-mounted through WSL2 (drvfs over 9p). Tests on that mount showed that changes made in Windows produce no inotify events at all, so live change notifications never report the changes that matter. They still cost: installing recursive watches on the library takes minutes and blocks the index worker, and status reports `live_notifications: true` although nothing is delivered. Freshness on this mount comes only from periodic reconciliation, so the notification machinery is cost without benefit.

## What Changes

- Remove live filesystem change notifications: the server no longer subscribes to native notifications for any root, and the `watchdog` dependency is dropped.
- Remove the notification-driven path of the index: change hints, their debouncing, the re-observation of hinted paths and subtrees, notification loss and overflow handling, and the `notifications_unavailable` diagnostic.
- **BREAKING**: `get_media_index_status` and `get_media_stats` no longer return the `live_notifications` field.
- External changes reach the index only through periodic full reconciliation; MCP renames and moves still update the index before they return.
- Prompt reconciliation outside the schedule is still requested after an index failure following an MCP mutation.
- README describes the index without notifications.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-index`: remove the live change notification and notification failure requirements; periodic reconciliation becomes the only source of external changes; status drops the live notification state; the remaining requirements lose their references to notifications.
- `media-filename-normalization`: candidate lists follow full passes and MCP mutations, no longer notification-driven changes.

## Impact

- Code: `media_server/watcher.py` removed; `media_server/index_coordinator.py` loses hints, debouncing, settlement and notification setup; `media_server/index.py` loses the notification fields of a root and of its status; `media_server/server.py` comments; `pyproject.toml` and `uv.lock` drop `watchdog`.
- Tests: `tests/test_watcher.py` removed; notification tests in `tests/test_index_coordinator.py`, `tests/test_index.py`, `tests/test_server.py` and `tests/test_index_integration.py` removed or adjusted.
- MCP clients: the `live_notifications` status field disappears; every other tool name, argument and result is unchanged.
- Sequencing: this change builds on the completed but unarchived changes `distinguish-reconciling-from-scanning`, `replace-file-listings-with-media-stats` and `enforce-normalized-media-names`, which must be archived first; `introduce-root-knowledge` follows this change.
