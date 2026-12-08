# Design

## Context

See proposal.md for motivation. Measurements on the deployed library (a OneDrive folder on Windows drive `X:`, mounted in WSL2 at `/mnt/x` over drvfs/9p and bind-mounted into the `media-mcp` container):

- `inotifywait` on a directory of the mount reports a `touch` made in WSL, but nothing for files created or deleted by a Windows process (`powershell.exe`).
- `inotifywait -r` spends minutes in "Setting up watches" on the library tree; watchdog 7.1.1 installs recursive inotify watches synchronously in `observer.schedule()` (`BaseThread.start()` calls `on_thread_start()`), that is on the index worker inside `_ensure_notifications()`, so passes, hints and mutation acknowledgments wait meanwhile.
- A sequential traversal with `stat` of all 64,760 entries takes about 110 s; listing the 531 directories alone takes about 4 s.

Notification-only code in `index_coordinator.py`: `hint()`, `notifications_lost()`, `NotificationsLost`, `_lost()`, the `_hints` buffer and its debounce (`debounce_seconds`, `debounce_cap_seconds`, `_hint_deadline`), `_settle_hints()`, `_settle()`, `_settle_subtree()`, `_ensure_notifications()`, subtree invalidations (`_prefix_invalidations`), `_active_root` (used only to decide whether settling may clear invalidations) and `NO_MEDIA_MARKER`. In `index.py`: `RootView.notifications`, `RootView.notification_error`, `IndexView.notifications()`, `IndexView.notifications_active()` and the `live_notifications` status field. The README already warns that Windows bind mounts under WSL2 deliver no events while reporting success.

## Goals / Non-Goals

**Goals:**

- No code path that subscribes to, receives or reacts to filesystem notifications.
- Status no longer claims a freshness the server cannot provide.
- Reconciliation, mutation acknowledgment and the protection of acknowledged mutations against older scan observations behave as today.

**Non-Goals:**

- Faster detection of external changes. A cheaper pass that compares directory modification times and re-lists only changed directories is a separate, later change.
- Changing the default reconciliation interval.
- The knowledge aggregate refactor (`introduce-root-knowledge`), which follows this change and becomes simpler with it.

## Decisions

### Remove notifications entirely rather than make them optional per root

The only deployment cannot receive notifications for the changes that matter, and keeping an opt-in watcher keeps its code, tests, status field and the synchronous watch installation for a configuration nobody uses. Alternative: a per-root `live_notifications` switch in configuration. Rejected: it adds a configuration key and keeps the whole hint path alive for no current user; if a Linux-native deployment appears, notifications can be designed again for it.

### Remove the hint pipeline with the watcher

Without the watcher, change hints, debouncing and path or subtree settlement have no producer. Alternative: keep them as the entry point for a future cheaper pass. Rejected: it is untested dead code until then, and the cheaper pass will report what a directory contains rather than a path to re-observe, which fits the knowledge aggregate planned in `introduce-root-knowledge` better than the settlement code.

### Drop the status field instead of reporting it as always false

A field with a constant value tells clients nothing and invites the reading that notifications might come back. Alternative: keep `live_notifications: false` for compatibility. Rejected: the only client is the user's own MCP setup, and the BREAKING note covers the change.

### Reconciler after removal

- The queue holds only `MutationCommand`; `_checkpoint()` drains and handles commands between scan batches as today, without a settlement step.
- `_wait()` sleeps until the next full cycle or a wake-up; the hint deadline disappears from its timeout.
- Exact path invalidations stay: an MCP mutation during a pass must still win over older observations of that pass. They are cleared at the end of each pass as today. Subtree invalidations and `_active_root` go, because only subtree settlement created or consulted them.
- Prompt reconciliation stays for the remaining trigger: an index failure after an MCP mutation.
- Shutdown no longer stops or joins a watcher; pending commands still fail with the "index worker stopped" error.

### Verification skill

`.claude/skills/verify/drive.py` uses a one-hour interval so that its `sub/live.jpg` probe can pass only through live notifications. The probe is replaced by one that checks an external file appears after a reconciliation pass, and the skill text loses the notification expectations.

## Risks / Trade-offs

- [External changes take up to roughly two pass durations plus the interval to appear, about 4 minutes on the measured library] → Accepted for now; the follow-up cheaper pass targets well under a minute. MCP renames and moves remain immediate.
- [A client reads `live_notifications`] → Documented as BREAKING; the README status example and field list are updated in the same change.
- [Removing subtree invalidations weakens mutation protection] → Only subtree settlement created them; the tests that pin mutation protection against older scan batches (`test_mutation_cannot_be_undone_by_older_batches`, `test_successful_pass_removes_unseen_paths_except_newer_mutations`) stay unchanged and must pass.
- [A future Linux-native deployment wants notifications] → Reintroduce them as a change of their own, outside the index worker's thread for watch installation.

## Migration Plan

1. Archive the completed changes `distinguish-reconciling-from-scanning`, `replace-file-listings-with-media-stats` and `enforce-normalized-media-names` first: this change modifies requirements in the form they introduce (for example "Reconciliation interval runs after each full cycle" and "Media statistics tool").
2. Implement and archive this change.
3. Rebuild the `media-mcp` image; the new image no longer installs `watchdog`. Rollback is rebuilding the previous image.
