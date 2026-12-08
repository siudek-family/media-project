"""Automatic reconciliation and acknowledged mutations on one owned worker."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timezone

from media_server.errors import MediaAccessError
from media_server.filesystem import MediaFileService
from media_server.media_index import FileMetadata, IndexView, MediaIndexConfiguration, MediaIndexDiagnostic

logger = logging.getLogger(__name__)


class MediaIndexMutationError(MediaAccessError):
    """The filesystem changed but the index acknowledgment failed."""


class MediaIndexStartupError(Exception):
    """The index worker could not start."""


@dataclass
class MutationCommand:
    root_id: str
    source: str
    destination: str
    result: Future[None] = field(default_factory=Future)


class MediaIndexReconciler:
    """The worker thread is the only writer of the view; mutations reach it through one queue."""

    def __init__(self, service: MediaFileService, configuration: MediaIndexConfiguration, batch_size: int = 128) -> None:
        if batch_size < 1:
            raise ValueError("Index batch size must be positive.")
        self.service = service
        self.configuration = configuration
        self.batch_size = batch_size
        self.root_ids = [root["root_id"] for root in service.configured_roots()]
        self.view = IndexView(self.root_ids)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._started = threading.Event()
        self._queue_lock = threading.Lock()
        self._commands: deque[MutationCommand] = deque()
        self._requested: set[str] = set()
        self._next_full = 0.0
        self._accepting = False
        self._startup_error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, name="media-index", daemon=False)
        self._epoch = 0
        # Paths settled by an acknowledged mutation at an epoch; older observations must not override them.
        self._invalidations: dict[tuple[str, str], int] = {}
        self._mutation_failures: dict[str, int] = {}

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    def start(self) -> None:
        self._thread.start()
        self._started.wait()
        if self._startup_error is not None:
            self._thread.join()
            raise MediaIndexStartupError("Media index startup failed; see stderr for details.") from self._startup_error

    def stop(self) -> None:
        with self._queue_lock:
            self._accepting = False
            self._stop.set()
        self._wake.set()
        if self._thread.ident is not None:
            self._thread.join()

    def request_reconciliation(self, root_id: str | None = None) -> None:
        with self._queue_lock:
            self._requested.update(self.root_ids if root_id is None else [root_id])
        self._wake.set()

    def _enqueue(self, item: MutationCommand) -> bool:
        with self._queue_lock:
            if not self._accepting:
                return False
            self._commands.append(item)
        self._wake.set()
        return True

    def acknowledge_mutation(self, root_id: str, source: str, destination: str) -> None:
        command = MutationCommand(root_id, source, destination)
        if not self._enqueue(command):
            raise MediaIndexMutationError(
                "Filesystem operation succeeded but indexing failed: index worker is unavailable. Do not blindly retry."
            )
        command.result.result()

    def _error(self, root_id: str, code: str, message: str, path: str = ".") -> None:
        self.view.activity(root_id, "error", errors=(MediaIndexDiagnostic(root_id, path, code, message),))

    # Worker-side queue handling.
    def _checkpoint(self) -> bool:
        """Handle queued mutation commands. False once stopping."""
        while not self._stop.is_set():
            with self._queue_lock:
                if not self._commands:
                    break
                command = self._commands.popleft()
            self._command(command)
        return not self._stop.is_set()

    def _invalidate(self, root_id: str, path: str) -> None:
        self._epoch += 1
        self._invalidations[(root_id, path)] = self._epoch

    def _protected(self, root_id: str, path: str, epoch: int) -> bool:
        return self._invalidations.get((root_id, path), 0) > epoch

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
                MediaIndexMutationError(
                    "Filesystem operation succeeded but indexing failed. The file remains at the destination; "
                    "reconciliation will retry indexing. Do not blindly retry the filesystem operation."
                )
            )
        except Exception:
            command.result.set_exception(
                MediaIndexMutationError("Filesystem operation succeeded but indexing failed: index worker failed. Do not blindly retry.")
            )
            raise
        else:
            command.result.set_result(None)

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
        errors: list[MediaIndexDiagnostic] = []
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
                    elif isinstance(observation, MediaIndexDiagnostic):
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
                        MediaIndexDiagnostic(root_id, ".", "more_errors", f"{error_count - len(errors)} additional observations failed.")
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
            self._invalidations.clear()
            if self._stop.is_set():
                self.view.activity(
                    root_id, "degraded", errors=(MediaIndexDiagnostic(root_id, ".", "cancelled", "Reconciliation was cancelled."),)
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
            self._wake.wait(min(max(self._next_full - time.monotonic(), 0), threading.TIMEOUT_MAX))
        return [], False

    def _run(self) -> None:
        try:
            with self._queue_lock:
                self._accepting = not self._stop.is_set()
            self._started.set()
            while not self._stop.is_set():
                roots, full = self._wait()
                try:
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
                pending = list(self._commands)
                self._commands.clear()
            for command in pending:
                command.result.set_exception(
                    MediaIndexMutationError(
                        "Filesystem operation succeeded but indexing failed: index worker stopped. Do not blindly retry."
                    )
                )
            self._started.set()
