"""Automatic reconciliation and acknowledged mutations on one owned worker."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Generator
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from media_server.errors import MediaAccessError
from media_server.knowledge import (
    AcknowledgeMutation,
    ErrorsAbsorbed,
    FilesForgotten,
    FilesLearned,
    FilesObserved,
    FilesUpdated,
    ForgetProtections,
    KnowledgeBase,
    KnowledgeMessage,
    MutationFailureMarked,
    MutationNotIndexed,
    PassCancelled,
    PassCompleted,
    PassFailed,
    PassIncomplete,
    PassOpened,
    PassStarted,
    PassSucceeded,
    PathsObservedAbsent,
    PathsProtected,
    ProtectionsForgotten,
    ReconciliationNeeded,
    RevisionAdvanced,
    StateChanged,
    WorkerFailed,
)
from media_server.media_index import FileMetadata, MediaIndexConfiguration, MediaIndexDiagnostic

logger = logging.getLogger(__name__)


class FilesystemObserver(Protocol):
    """The filesystem side of the index: what roots exist, walking a root and observing one path. Satisfied by MediaFileService."""

    def configured_roots(self) -> list[dict[str, str]]: ...

    def walk_index(self, root_id: str, start: str = "") -> Generator[FileMetadata | MediaIndexDiagnostic | None, None, None]: ...

    def index_file_info(self, root_id: str, relative_path: str) -> FileMetadata | None: ...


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
    """Decides when and what to observe; the knowledge decides what an observation may change.

    The worker thread is the only writer of the knowledge; mutations reach it through one queue.
    """

    def __init__(self, service: FilesystemObserver, configuration: MediaIndexConfiguration, batch_size: int = 128) -> None:
        if batch_size < 1:
            raise ValueError("Index batch size must be positive.")
        self.service = service
        self.configuration = configuration
        self.batch_size = batch_size
        self.root_ids = [root["root_id"] for root in service.configured_roots()]
        self.view = KnowledgeBase(self.root_ids)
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

    def _command(self, command: MutationCommand) -> None:
        try:
            record = self.service.index_file_info(command.root_id, command.destination)
        except OSError, MediaAccessError:
            logger.exception("Index mutation %s/%s -> %s failed", command.root_id, command.source, command.destination)
            diagnostic = MediaIndexDiagnostic(
                command.root_id, command.destination, "mutation_failed", "Filesystem operation completed, but indexing failed."
            )
            self._dispatch(command.root_id, MutationNotIndexed(command.source, command.destination, diagnostic))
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
            self._dispatch(command.root_id, AcknowledgeMutation(command.source, command.destination, record))
            command.result.set_result(None)

    def _dispatch(self, root_id: str, message: KnowledgeMessage) -> int:
        """Hand a fact or command to the knowledge and react to what it decided; answers a started pass's token."""
        token = 0
        for event in self.view.dispatch(root_id, message):
            match event:
                case ReconciliationNeeded():
                    self.request_reconciliation(root_id)
                case PassOpened(as_of):
                    token = as_of
                case (
                    FilesLearned()
                    | FilesUpdated()
                    | FilesForgotten()
                    | RevisionAdvanced()
                    | StateChanged()
                    | PassSucceeded()
                    | ErrorsAbsorbed()
                    | PathsProtected()
                    | MutationFailureMarked()
                    | ProtectionsForgotten()
                ):
                    pass
        return token

    # Reconciliation.
    def _remove_unseen(self, root_id: str, seen: set[str], as_of: int) -> bool:
        """After a complete observation, report the known paths it did not see, in batches with checkpoints between them."""
        stale = [path for path in self.view.paths(root_id) if path not in seen]
        for start in range(0, len(stale), self.batch_size):
            if not self._checkpoint():
                return False
            self._dispatch(root_id, PathsObservedAbsent(tuple(stale[start : start + self.batch_size]), as_of))
        return not self._stop.is_set()

    def _scan(self, root_id: str) -> None:
        errors: list[MediaIndexDiagnostic] = []
        error_count = 0
        seen: set[str] = set()
        as_of = self._dispatch(root_id, PassStarted())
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
                        self._dispatch(root_id, FilesObserved(tuple(batch), as_of))
                        batch.clear()
                        steps = 0
                if not self._checkpoint():
                    return
                self._dispatch(root_id, FilesObserved(tuple(batch), as_of))
            finally:
                observations.close()
            if errors:
                if error_count > len(errors):
                    errors.append(
                        MediaIndexDiagnostic(root_id, ".", "more_errors", f"{error_count - len(errors)} additional observations failed.")
                    )
                self._dispatch(root_id, PassIncomplete(as_of, tuple(errors)))
                return
            if not self._remove_unseen(root_id, seen, as_of):
                return
            self._dispatch(root_id, PassCompleted(as_of, datetime.now(timezone.utc).isoformat()))
        except OSError, MediaAccessError:
            logger.exception("Index reconciliation for %s failed", root_id)
            self._dispatch(
                root_id,
                PassFailed(MediaIndexDiagnostic(root_id, ".", "reconciliation_failed", "Index reconciliation failed; it will retry.")),
            )
        finally:
            self._dispatch(root_id, ForgetProtections())
            if self._stop.is_set():
                self._dispatch(root_id, PassCancelled(MediaIndexDiagnostic(root_id, ".", "cancelled", "Reconciliation was cancelled.")))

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
                diagnostic = MediaIndexDiagnostic(root_id, ".", "worker_failed", "Index worker failed; see stderr for operational details.")
                self._dispatch(root_id, WorkerFailed(diagnostic))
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
