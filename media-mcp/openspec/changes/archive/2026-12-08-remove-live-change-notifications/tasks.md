# Tasks

Every task keeps the full check suite green, run from `media-mcp/`: `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy`, `uv run pytest`. "Checks pass" below means that suite.

## 1. Remove the hint path from the index worker

- [x] 1.1 Remove `hint()`, `notifications_lost()`, `NotificationsLost`, `_lost()`, the `_hints` buffer, `debounce_seconds`, `debounce_cap_seconds`, `_hint_deadline()`, `_settling`, `_settle_hints()`, `_settle()`, `_settle_subtree()`, `_prefix_invalidations`, `_active_root` and `NO_MEDIA_MARKER` from `index_coordinator.py`; make the queue hold only `MutationCommand` and `_wait()` sleep until the next full cycle or a wake-up (design: Reconciler after removal); remove the notification tests of `tests/test_index_coordinator.py` (`test_notifications_reflect_file_changes_without_reconciliation`, `test_notifications_reflect_directory_changes_and_markers`, `test_notifications_never_index_links`, `test_hints_are_coalesced_and_debounced`, `test_overflow_requests_prompt_reconciliation`); verify that `test_mutation_cannot_be_undone_by_older_batches` and `test_successful_pass_removes_unseen_paths_except_newer_mutations` pass unchanged and checks pass.

## 2. Remove the watcher and its dependency

- [x] 2.1 Delete `media_server/watcher.py` and `tests/test_watcher.py`; remove `_ensure_notifications()`, the `MediaWatcher` member and its stop call from the index worker, and the watcher comment in `server.py`; remove `test_unavailable_notifications_fall_back_per_root` and `test_ended_subscription_is_reported_and_retried`, and adjust `test_shutdown_stops_watcher_and_worker`, the `media-index-watcher` thread checks in `tests/test_server.py` and `tests/test_index_integration.py`, and `test_lifespan_starts_when_notifications_are_unavailable` (remove it); verify that `grep -rn "watchdog\|MediaWatcher\|ChangeHint\|media-index-watcher" media_server tests` finds nothing and checks pass.
- [x] 2.2 Remove `watchdog` from `dependencies` in `pyproject.toml` and refresh `uv.lock` with `uv lock`; verify that `uv sync --locked --extra dev` succeeds, `uv.lock` no longer lists `watchdog`, and checks pass.

## 3. Status without live notifications

- [x] 3.1 Remove `RootView.notifications`, `RootView.notification_error`, `IndexView.notifications()`, `IndexView.notifications_active()` and the `live_notifications` field from `status()` and therefore `stats()`; remove `test_notification_state_survives_pass_transitions` from `tests/test_index.py` and the `live_notifications` assertions elsewhere; add a test that the responses of `get_media_index_status` and `get_media_stats` contain no `live_notifications` key (spec: Index status exposes completeness and freshness, scenario "No live notification state"); verify the new test passes, `grep -rn "live_notifications\|notifications_unavailable" media_server tests` finds nothing, and checks pass.

## 4. Documentation and verification skill

- [x] 4.1 Update `media-mcp/README.md`: remove the "Live change notifications" section and the notification parts of the index overview, reconciliation, mutation, status (field list, example, `notifications_unavailable`), shutdown and rename-candidate paragraphs; state that external changes appear after the next successful periodic pass; verify that `grep -n -i "notification\|watchdog\|inotify" media-mcp/README.md` finds nothing.
- [x] 4.2 Replace the `sub/live.jpg` live-notification probe in `.claude/skills/verify/drive.py` with a probe that an external file appears after a reconciliation pass (short interval), and remove the notification expectations from `.claude/skills/verify/SKILL.md`; verify by running the `media-mcp:verify` skill against HEAD and checking that the only reported differences are the missing `live_notifications` field and the changed probe.

## Workflow follow-up

- Archive `distinguish-reconciling-from-scanning`, `replace-file-listings-with-media-stats` and `enforce-normalized-media-names` before archiving this change (design: Migration Plan).
- Rebuild the `media-mcp` image after merging.
- Update `introduce-root-knowledge` to build on this change.
