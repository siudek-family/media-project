"""Automatic reconciliation and acknowledged mutations on one owned worker."""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timezone

from media_server.index import IndexConfiguration
from media_server.errors import MediaAccessError
from media_server.filesystem import MediaFileService
from media_server.index import FileMetadata, IndexDelta, IndexDiagnostic, IndexStorage, IndexStorageError, IndexView

logger = logging.getLogger(__name__)


class IndexMutationError(MediaAccessError):
    """The filesystem changed but the durable index acknowledgment failed."""


@dataclass
class MutationCommand:
    root_id: str
    source: str
    destination: str
    result: Future[None] = field(default_factory=Future)


class IndexCoordinator:
    def __init__(self, service: MediaFileService, configuration: IndexConfiguration, batch_size: int = 128) -> None:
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
        self._reconcile = threading.Event()
        self._queue_lock = threading.Lock()
        self._commands: deque[MutationCommand] = deque()
        self._accepting = False
        self._startup_error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, name="media-index", daemon=False)
        self._store: IndexStorage | None = None
        self._epoch = 0
        self._invalidations: dict[tuple[str, str], int] = {}
        self._mutation_failures: dict[str, int] = {}
        self._active_root: str | None = None
        self._active_generation = 0
        self._load_cursors = {root_id: "" for root_id in self.root_ids}
        self._loaded = False

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    @property
    def storage(self) -> IndexStorage:
        if self._store is None:
            raise IndexStorageError("Index worker storage is unavailable.")
        return self._store

    def start(self) -> None:
        self._thread.start()
        self._started.wait()
        if self._startup_error is not None:
            self._thread.join()
            raise IndexStorageError("Media index startup failed; see stderr for storage details.") from self._startup_error

    def stop(self) -> None:
        with self._queue_lock:
            self._accepting = False
            self._stop.set()
        self._wake.set()
        if self._thread.ident is not None:
            self._thread.join()

    def request_reconciliation(self) -> None:
        self._reconcile.set()
        self._wake.set()

    def acknowledge_mutation(self, root_id: str, source: str, destination: str) -> None:
        command = MutationCommand(root_id, source, destination)
        with self._queue_lock:
            if not self._accepting:
                raise IndexMutationError(
                    "Filesystem operation succeeded but indexing failed: index worker is unavailable. Do not blindly retry."
                )
            self._commands.append(command)
        self._wake.set()
        command.result.result()

    def _error(self, root_id: str, code: str, message: str, path: str = ".") -> None:
        self.view.activity(root_id, "error", errors=(IndexDiagnostic(root_id, path, code, message),))

    def _checkpoint(self) -> bool:
        while not self._stop.is_set():
            with self._queue_lock:
                if not self._commands:
                    return True
                command = self._commands.popleft()
            self._command(command)
        return False

    def _protected(self, root_id: str, path: str, epoch: int) -> bool:
        return self._invalidations.get((root_id, path), 0) > epoch

    def _publish(self, root_id: str, records: tuple[FileMetadata, ...] = (), removed: tuple[str, ...] = (), generation: int = 0) -> None:
        delta = self.storage.apply(root_id, records, removed, generation, self.view.next_revision(root_id))
        # Explicit inputs also populate paths not reached yet by persisted loading.
        self.view.publish(root_id, IndexDelta(records, removed, delta.revision))

    def _command(self, command: MutationCommand) -> None:
        self._epoch += 1
        for path in (command.source, command.destination):
            self._invalidations[(command.root_id, path)] = self._epoch
        try:
            record = self.service.index_file_info(command.root_id, command.destination)
            generation = self._active_generation if command.root_id == self._active_root else 0
            self._publish(command.root_id, () if record is None else (record,), (command.source,), generation)
        except (OSError, MediaAccessError, sqlite3.Error, IndexStorageError):
            logger.exception("Index mutation %s/%s -> %s failed", command.root_id, command.source, command.destination)
            self._mutation_failures[command.root_id] = self._epoch
            self._error(command.root_id, "mutation_failed", "Filesystem operation completed, but indexing failed.", command.destination)
            self.request_reconciliation()
            command.result.set_exception(IndexMutationError(
                "Filesystem operation succeeded but indexing failed. The file remains at the destination; "
                "reconciliation will retry indexing. Do not blindly retry the filesystem operation."
            ))
        except Exception:
            command.result.set_exception(IndexMutationError(
                "Filesystem operation succeeded but indexing failed: index worker failed. Do not blindly retry."
            ))
            raise
        else:
            command.result.set_result(None)

    def _load(self) -> bool:
        for root_id in self.root_ids:
            while self._checkpoint():
                batch = self.storage.load_batch(root_id, self._load_cursors[root_id], self.batch_size)
                if not self._checkpoint():
                    return False
                if not batch:
                    break
                self.view.publish(root_id, IndexDelta(tuple(
                    record for record in batch if not self._protected(root_id, record.relative_path, 0)
                )))
                self._load_cursors[root_id] = batch[-1].relative_path
            if self._stop.is_set():
                return False
        self._loaded = True
        self._invalidations.clear()
        return True

    def _scan(self, root_id: str) -> None:
        epoch = self._epoch
        self._active_root = root_id
        errors: list[IndexDiagnostic] = []
        error_count = 0
        self.view.activity(root_id, "scanning")
        try:
            self._active_generation = self.storage.begin_pass(root_id)
            batch: list[FileMetadata] = []
            steps = 0
            observations = self.service.walk_index(root_id)
            try:
                for observation in observations:
                    if not self._checkpoint():
                        return
                    if isinstance(observation, FileMetadata):
                        batch.append(observation)
                    elif isinstance(observation, IndexDiagnostic):
                        error_count += 1
                        if len(errors) < 100:
                            errors.append(observation)
                    steps += 1
                    if steps >= self.batch_size:
                        self._scan_batch(root_id, batch, epoch)
                        batch.clear()
                        steps = 0
                if not self._checkpoint():
                    return
                self._scan_batch(root_id, batch, epoch)
            finally:
                observations.close()
            if self._mutation_failures.get(root_id, 0) > epoch:
                return
            if errors:
                if error_count > len(errors):
                    errors.append(IndexDiagnostic(
                        root_id, ".", "more_errors", f"{error_count - len(errors)} additional observations failed."
                    ))
                self.view.activity(root_id, "degraded", errors=tuple(errors))
                return
            after = ""
            while self._checkpoint():
                unseen = self.storage.unseen_batch(root_id, self._active_generation, after, self.batch_size)
                if not self._checkpoint():
                    return
                if self._mutation_failures.get(root_id, 0) > epoch:
                    return
                if not unseen:
                    break
                self._publish(root_id, removed=tuple(path for path in unseen if not self._protected(root_id, path, epoch)))
                after = unseen[-1]
            if self._stop.is_set():
                return
            timestamp = datetime.now(timezone.utc).isoformat()
            self.storage.finish_pass(root_id, timestamp)
            self.view.activity(root_id, "ready", verified=True, timestamp=timestamp)
            self._mutation_failures.pop(root_id, None)
        except (sqlite3.Error, IndexStorageError, OSError):
            logger.exception("Index reconciliation for %s failed", root_id)
            self._error(root_id, "persistence_failed", "Index persistence failed; reconciliation will retry.")
        finally:
            self._active_root = None
            self._active_generation = 0
            self._invalidations.clear()
            if self._stop.is_set():
                self.view.activity(
                    root_id, "degraded", errors=(IndexDiagnostic(root_id, ".", "cancelled", "Reconciliation was cancelled."),)
                )

    def _scan_batch(self, root_id: str, batch: list[FileMetadata], epoch: int) -> None:
        if not self._checkpoint():
            return
        records = tuple(record for record in batch if not self._protected(root_id, record.relative_path, epoch))
        if records:
            self._publish(root_id, records, generation=self._active_generation)

    def _wait(self) -> None:
        deadline = time.monotonic() + self.configuration.reconcile_interval_seconds
        while not self._stop.is_set():
            self._wake.clear()
            if not self._checkpoint() or self._reconcile.is_set():
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self._wake.wait(min(remaining, threading.TIMEOUT_MAX))

    def _run(self) -> None:
        try:
            self._store = IndexStorage(self.configuration.database_path, self.service.index_root_bindings())
            for root_id in self.root_ids:
                self.view.restore_status(root_id, *self.storage.root_state(root_id))
            with self._queue_lock:
                self._accepting = not self._stop.is_set()
            self._started.set()
            while not self._stop.is_set():
                self._reconcile.clear()
                if not self._loaded:
                    try:
                        if not self._load():
                            break
                    except (sqlite3.Error, IndexStorageError, OSError):
                        logger.exception("Media index loading failed")
                        for root_id in self.root_ids:
                            self._error(root_id, "load_failed", "Persisted index loading failed; loading will retry.")
                        self._wait()
                        continue
                for root_id in self.root_ids:
                    if not self._checkpoint():
                        break
                    self._scan(root_id)
                self._wait()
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
                command.result.set_exception(IndexMutationError(
                    "Filesystem operation succeeded but indexing failed: index worker stopped. Do not blindly retry."
                ))
            if self._store is not None:
                self._store.close()
                self._store = None
            self._started.set()
