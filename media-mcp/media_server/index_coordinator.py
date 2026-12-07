"""Automatic reconciliation, live change notifications and acknowledged mutations on one owned worker."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath

from media_server.errors import InvalidMediaPath, MediaAccessError
from media_server.filesystem import MediaFileService
from media_server.index import FileMetadata, IndexConfiguration, IndexDiagnostic, IndexView
from media_server.watcher import ChangeHint, MediaWatcher

logger = logging.getLogger(__name__)

NO_MEDIA_MARKER = "no_media.json"


class IndexMutationError(MediaAccessError):
    """The filesystem changed but the index acknowledgment failed."""


class IndexStartupError(Exception):
    """The index worker could not start."""


@dataclass
class MutationCommand:
    root_id: str
    source: str
    destination: str
    result: Future[None] = field(default_factory=Future)


@dataclass(frozen=True)
class NotificationsLost:
    root_id: str
    subscription_ended: bool


class IndexCoordinator:
    """The worker thread is the only writer of the view; notifications and mutations reach it through one queue."""

    def __init__(
        self,
        service: MediaFileService,
        configuration: IndexConfiguration,
        batch_size: int = 128,
        debounce_seconds: float = 0.5,
        debounce_cap_seconds: float = 2.0,
    ) -> None:
        if batch_size < 1:
            raise ValueError("Index batch size must be positive.")
        self.service = service
        self.configuration = configuration
        self.batch_size = batch_size
        self.debounce_seconds = debounce_seconds
        self.debounce_cap_seconds = debounce_cap_seconds
        self.root_ids = [root["root_id"] for root in service.configured_roots()]
        self.view = IndexView(self.root_ids)
        self.watcher = MediaWatcher(self)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._started = threading.Event()
        self._queue_lock = threading.Lock()
        self._commands: deque[MutationCommand | ChangeHint | NotificationsLost] = deque()
        self._requested: set[str] = set()
        self._next_full = 0.0
        self._accepting = False
        self._startup_error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, name="media-index", daemon=False)
        self._epoch = 0
        # Paths (exact) and directory subtrees (prefix) settled at an epoch; older observations must not override them.
        self._invalidations: dict[tuple[str, str], int] = {}
        self._prefix_invalidations: dict[tuple[str, str], int] = {}
        self._mutation_failures: dict[str, int] = {}
        self._active_root: str | None = None
        self._hints: dict[str, dict[str, bool]] = {}
        self._hints_first = 0.0
        self._hints_last = 0.0
        self._settling = False

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    def start(self) -> None:
        self._thread.start()
        self._started.wait()
        if self._startup_error is not None:
            self._thread.join()
            raise IndexStartupError("Media index startup failed; see stderr for details.") from self._startup_error

    def stop(self) -> None:
        with self._queue_lock:
            self._accepting = False
            self._stop.set()
        self._wake.set()
        self.watcher.stop()
        if self._thread.ident is not None:
            self._thread.join()

    def request_reconciliation(self, root_id: str | None = None) -> None:
        with self._queue_lock:
            self._requested.update(self.root_ids if root_id is None else [root_id])
        self._wake.set()

    def _enqueue(self, item: MutationCommand | ChangeHint | NotificationsLost) -> bool:
        with self._queue_lock:
            if not self._accepting:
                return False
            self._commands.append(item)
        self._wake.set()
        return True

    # Watchdog-thread callbacks: enqueue only.
    def hint(self, hint: ChangeHint) -> None:
        self._enqueue(hint)

    def notifications_lost(self, root_id: str, *, subscription_ended: bool) -> None:
        self._enqueue(NotificationsLost(root_id, subscription_ended))

    def acknowledge_mutation(self, root_id: str, source: str, destination: str) -> None:
        command = MutationCommand(root_id, source, destination)
        if not self._enqueue(command):
            raise IndexMutationError(
                "Filesystem operation succeeded but indexing failed: index worker is unavailable. Do not blindly retry."
            )
        command.result.result()

    def _error(self, root_id: str, code: str, message: str, path: str = ".") -> None:
        self.view.activity(root_id, "error", errors=(IndexDiagnostic(root_id, path, code, message),))

    # Worker-side queue handling.
    def _checkpoint(self) -> bool:
        """Drain the queue; settle debounced hints unless already settling. False once stopping."""
        while not self._stop.is_set():
            with self._queue_lock:
                if not self._commands:
                    break
                item = self._commands.popleft()
            if isinstance(item, MutationCommand):
                self._command(item)
            elif isinstance(item, ChangeHint):
                now = time.monotonic()
                if not self._hints:
                    self._hints_first = now
                self._hints_last = now
                root_hints = self._hints.setdefault(item.root_id, {})
                root_hints[item.relative_path] = root_hints.get(item.relative_path, False) or item.directory
            else:
                self._lost(item)
        if self._stop.is_set():
            return False
        if not self._settling and self._hint_deadline() <= time.monotonic():
            self._settle_hints()
        return not self._stop.is_set()

    def _hint_deadline(self) -> float:
        if not self._hints:
            return float("inf")
        return min(self._hints_last + self.debounce_seconds, self._hints_first + self.debounce_cap_seconds)

    def _lost(self, item: NotificationsLost) -> None:
        if item.subscription_ended:
            logger.warning("Live change notifications for %s ended; relying on periodic reconciliation", item.root_id)
            self.view.notifications(
                item.root_id,
                False,
                IndexDiagnostic(
                    item.root_id,
                    ".",
                    "notifications_unavailable",
                    "Live change notifications ended; changes are picked up by periodic reconciliation.",
                ),
            )
        self.request_reconciliation(item.root_id)

    def _invalidate(self, root_id: str, path: str, *, subtree: bool = False) -> int:
        self._epoch += 1
        (self._prefix_invalidations if subtree else self._invalidations)[(root_id, path)] = self._epoch
        return self._epoch

    def _protected(self, root_id: str, path: str, epoch: int) -> bool:
        if self._invalidations.get((root_id, path), 0) > epoch:
            return True
        if self._prefix_invalidations:
            parts = path.split("/")
            for depth in range(len(parts)):
                if self._prefix_invalidations.get((root_id, "/".join(parts[:depth])), 0) > epoch:
                    return True
        return False

    def _clear_invalidations(self) -> None:
        self._invalidations.clear()
        self._prefix_invalidations.clear()

    def _command(self, command: MutationCommand) -> None:
        for path in (command.source, command.destination):
            self._invalidate(command.root_id, path)
        try:
            record = self.service.index_file_info(command.root_id, command.destination)
            self.view.publish(command.root_id, () if record is None else (record,), (command.source,))
        except OSError, MediaAccessError:
            logger.exception("Index mutation %s/%s -> %s failed", command.root_id, command.source, command.destination)
            self._mutation_failures[command.root_id] = self._epoch
            self._error(command.root_id, "mutation_failed", "Filesystem operation completed, but indexing failed.", command.destination)
            self.request_reconciliation(command.root_id)
            command.result.set_exception(
                IndexMutationError(
                    "Filesystem operation succeeded but indexing failed. The file remains at the destination; "
                    "reconciliation will retry indexing. Do not blindly retry the filesystem operation."
                )
            )
        except Exception:
            command.result.set_exception(
                IndexMutationError("Filesystem operation succeeded but indexing failed: index worker failed. Do not blindly retry.")
            )
            raise
        else:
            command.result.set_result(None)

    # Live change notifications.
    def _settle_hints(self) -> None:
        hints, self._hints = self._hints, {}
        self._settling = True
        try:
            for root_id, paths in hints.items():
                for path, directory in paths.items():
                    if not self._checkpoint():
                        return
                    self._settle(root_id, path, directory)
        finally:
            self._settling = False
            if self._active_root is None:
                self._clear_invalidations()

    def _settle(self, root_id: str, path: str, directory: bool) -> None:
        """Make the index match the live state of one hinted path (and its subtree when it is or was a directory)."""
        if PurePosixPath(path).name == NO_MEDIA_MARKER:
            parent = PurePosixPath(path).parent.as_posix()
            path, directory = ("" if parent == "." else parent), True
        subtree = directory
        if path:
            self._invalidate(root_id, path)
            try:
                record = self.service.index_file_info(root_id, path)
            except FileNotFoundError, NotADirectoryError:
                record = None
            except InvalidMediaPath:
                # Not a regular file (for example now a directory) or unsafe: never indexed as this path.
                record, subtree = None, True
            except (OSError, MediaAccessError) as error:
                logger.warning("Change notification for %s/%s could not be observed: %s", root_id, path, error)
                self.request_reconciliation(root_id)
                return
            self.view.publish(root_id, () if record is None else (record,), () if record is not None else (path,))
            subtree = subtree or self.view.has_descendants(root_id, path)
        if subtree:
            self._settle_subtree(root_id, path)

    def _settle_subtree(self, root_id: str, prefix: str) -> None:
        epoch = self._invalidate(root_id, prefix, subtree=True)
        seen: set[str] = set()
        batch: list[FileMetadata] = []
        incomplete = False
        observations = self.service.walk_index(root_id, prefix)
        try:
            for observation in observations:
                if not self._checkpoint():
                    return
                if isinstance(observation, FileMetadata):
                    seen.add(observation.relative_path)
                    batch.append(observation)
                elif isinstance(observation, IndexDiagnostic):
                    incomplete = True
                if len(batch) >= self.batch_size:
                    self._publish_observed(root_id, batch, epoch)
                    batch.clear()
            self._publish_observed(root_id, batch, epoch)
        finally:
            observations.close()
        if incomplete:
            # Incomplete observations never prove deletion; the next full pass reports the diagnostics.
            self.request_reconciliation(root_id)
            return
        self._remove_unseen(root_id, prefix, seen, epoch)

    def _ensure_notifications(self) -> None:
        """Subscribe roots without live notifications; called at most once per reconciliation interval."""
        for root_id in self.root_ids:
            if self.view.notifications_active(root_id):
                continue
            try:
                self.watcher.watch(root_id, self.service.resolve_index_root(root_id))
            except (OSError, MediaAccessError) as error:
                logger.warning("Live change notifications for %s are unavailable: %s", root_id, error)
                self.view.notifications(
                    root_id,
                    False,
                    IndexDiagnostic(
                        root_id,
                        ".",
                        "notifications_unavailable",
                        "Live change notifications are unavailable; changes are picked up by periodic reconciliation.",
                    ),
                )
            else:
                self.view.notifications(root_id, True)

    # Reconciliation.
    def _publish_observed(self, root_id: str, batch: list[FileMetadata], epoch: int) -> None:
        records = tuple(record for record in batch if not self._protected(root_id, record.relative_path, epoch))
        if records:
            self.view.publish(root_id, records)

    def _remove_unseen(self, root_id: str, prefix: str, seen: set[str], epoch: int) -> bool:
        """After a complete observation, remove indexed paths it did not see, unless settled more recently."""
        stale = [path for path in self.view.paths(root_id, prefix) if path not in seen]
        for start in range(0, len(stale), self.batch_size):
            if not self._checkpoint() or self._mutation_failures.get(root_id, 0) > epoch:
                return False
            removed = tuple(path for path in stale[start : start + self.batch_size] if not self._protected(root_id, path, epoch))
            if removed:
                self.view.publish(root_id, removed=removed)
        return not self._stop.is_set()

    def _scan(self, root_id: str) -> None:
        epoch = self._epoch
        self._active_root = root_id
        errors: list[IndexDiagnostic] = []
        error_count = 0
        seen: set[str] = set()
        self.view.begin_pass(root_id)
        try:
            batch: list[FileMetadata] = []
            steps = 0
            observations = self.service.walk_index(root_id)
            try:
                for observation in observations:
                    if not self._checkpoint():
                        return
                    if isinstance(observation, FileMetadata):
                        seen.add(observation.relative_path)
                        batch.append(observation)
                    elif isinstance(observation, IndexDiagnostic):
                        error_count += 1
                        if len(errors) < 100:
                            errors.append(observation)
                    steps += 1
                    if steps >= self.batch_size:
                        if not self._checkpoint():
                            return
                        self._publish_observed(root_id, batch, epoch)
                        batch.clear()
                        steps = 0
                if not self._checkpoint():
                    return
                self._publish_observed(root_id, batch, epoch)
            finally:
                observations.close()
            if self._mutation_failures.get(root_id, 0) > epoch:
                return
            if errors:
                if error_count > len(errors):
                    errors.append(
                        IndexDiagnostic(root_id, ".", "more_errors", f"{error_count - len(errors)} additional observations failed.")
                    )
                self.view.activity(root_id, "degraded", errors=tuple(errors))
                return
            if not self._remove_unseen(root_id, "", seen, epoch):
                return
            timestamp = datetime.now(timezone.utc).isoformat()
            self.view.activity(root_id, "ready", verified=True, timestamp=timestamp)
            self._mutation_failures.pop(root_id, None)
        except OSError, MediaAccessError:
            logger.exception("Index reconciliation for %s failed", root_id)
            self._error(root_id, "reconciliation_failed", "Index reconciliation failed; it will retry.")
        finally:
            self._active_root = None
            self._clear_invalidations()
            if self._stop.is_set():
                self.view.activity(
                    root_id, "degraded", errors=(IndexDiagnostic(root_id, ".", "cancelled", "Reconciliation was cancelled."),)
                )

    def _due_roots(self) -> tuple[list[str], bool]:
        """Roots to reconcile now, and whether this is a full periodic cycle."""
        now = time.monotonic()
        with self._queue_lock:
            if now >= self._next_full:
                # Rescheduled by _run when the cycle ends, so the interval is idle time between cycles.
                self._next_full = float("inf")
                self._requested.clear()
                return list(self.root_ids), True
            if self._requested:
                roots = [root_id for root_id in self.root_ids if root_id in self._requested]
                self._requested.clear()
                return roots, False
        return [], False

    def _wait(self) -> tuple[list[str], bool]:
        while not self._stop.is_set():
            self._wake.clear()
            if not self._checkpoint():
                break
            roots, full = self._due_roots()
            if roots:
                return roots, full
            deadline = min(self._next_full, self._hint_deadline())
            self._wake.wait(min(max(deadline - time.monotonic(), 0), threading.TIMEOUT_MAX))
        return [], False

    def _run(self) -> None:
        try:
            with self._queue_lock:
                self._accepting = not self._stop.is_set()
            self._started.set()
            while not self._stop.is_set():
                roots, full = self._wait()
                try:
                    if full:
                        self._ensure_notifications()
                    for root_id in roots:
                        if not self._checkpoint():
                            break
                        self._scan(root_id)
                finally:
                    if full:
                        with self._queue_lock:
                            self._next_full = time.monotonic() + self.configuration.reconcile_interval_seconds
        except Exception as error:
            logger.exception("Media index worker failed")
            if not self._started.is_set():
                self._startup_error = error
            for root_id in self.root_ids:
                self._error(root_id, "worker_failed", "Index worker failed; see stderr for operational details.")
        finally:
            with self._queue_lock:
                self._accepting = False
                pending = [item for item in self._commands if isinstance(item, MutationCommand)]
                self._commands.clear()
            for command in pending:
                command.result.set_exception(
                    IndexMutationError("Filesystem operation succeeded but indexing failed: index worker stopped. Do not blindly retry.")
                )
            self.watcher.stop()
            self._started.set()
