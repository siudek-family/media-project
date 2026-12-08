"""Automatic full and light passes and acknowledged mutations on one owned worker."""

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

from media_server import knowledge as k
from media_server.errors import MediaAccessError
from media_server.media_index import (
    DirectoryListing,
    DirectoryMetadata,
    ExcludedDirectory,
    FileMetadata,
    MediaIndexConfiguration,
    MediaIndexDiagnostic,
)

logger = logging.getLogger(__name__)


class FilesystemObserver(Protocol):
    """The filesystem side of the index: roots, walks, single paths and single directories. Satisfied by MediaFileService."""

    def configured_roots(self) -> list[dict[str, str]]: ...

    def walk_index(
        self, root_id: str, start: str = ""
    ) -> Generator[FileMetadata | DirectoryMetadata | MediaIndexDiagnostic | None, None, None]: ...

    def index_file_info(self, root_id: str, relative_path: str) -> FileMetadata | None: ...

    def observe_directory(self, root_id: str, relative: str) -> DirectoryMetadata | MediaIndexDiagnostic: ...

    def list_directory(self, root_id: str, relative: str) -> DirectoryListing | ExcludedDirectory | MediaIndexDiagnostic: ...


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


@dataclass(frozen=True)
class FullCycle:
    """The periodic full pass of every root."""

    roots: list[str]


@dataclass(frozen=True)
class RequestedPasses:
    """Full passes requested without waiting for the interval, for example after a failed mutation."""

    roots: list[str]


@dataclass(frozen=True)
class LightPasses:
    roots: list[str]


type _Work = FullCycle | RequestedPasses | LightPasses


@dataclass
class _Walk:
    """What one walk saw: files and directories, and its diagnostics (at most 100 kept)."""

    files: set[str] = field(default_factory=set)
    directories: set[str] = field(default_factory=set)
    errors: list[MediaIndexDiagnostic] = field(default_factory=list)
    error_count: int = 0

    def diagnostics(self, root_id: str) -> tuple[MediaIndexDiagnostic, ...]:
        if self.error_count > len(self.errors):
            more = MediaIndexDiagnostic(
                root_id, ".", "more_errors", f"{self.error_count - len(self.errors)} additional observations failed."
            )
            return (*self.errors, more)
        return tuple(self.errors)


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
        self.view = k.KnowledgeBase(self.root_ids)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._started = threading.Event()
        self._queue_lock = threading.Lock()
        self._commands: deque[MutationCommand] = deque()
        self._requested: set[str] = set()
        self._next_full = 0.0
        # Next light pass per root; infinite until the root's first full pass ends. Only the worker thread uses it.
        self._next_light: dict[str, float] = dict.fromkeys(self.root_ids, float("inf"))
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
            self._dispatch(command.root_id, k.MutationNotIndexed(command.source, command.destination, diagnostic))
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
            self._dispatch(command.root_id, k.AcknowledgeMutation(command.source, command.destination, record))
            command.result.set_result(None)

    def _dispatch(self, root_id: str, message: k.KnowledgeMessage) -> list[k.KnowledgeEvent]:
        """Hand a fact or command to the knowledge and react to what it decided."""
        events = self.view.dispatch(root_id, message)
        for event in events:
            match event:
                case k.ReconciliationNeeded():
                    self.request_reconciliation(root_id)
                case (
                    k.FilesLearned()
                    | k.FilesUpdated()
                    | k.FilesForgotten()
                    | k.RevisionAdvanced()
                    | k.DirectoriesRecorded()
                    | k.DirectoriesForgotten()
                    | k.UnknownDirectoriesFound()
                    | k.PassOpened()
                    | k.LightPassOpened()
                    | k.StateChanged()
                    | k.FullPassEnded()
                    | k.PassSucceeded()
                    | k.ErrorsAbsorbed()
                    | k.LightDiagnosticsNoted()
                    | k.LightPassClosed()
                    | k.PathsProtected()
                    | k.MutationFailureMarked()
                    | k.ProtectionsForgotten()
                ):
                    pass
        return events

    def _open(self, root_id: str, message: k.PassStarted | k.LightPassStarted) -> int:
        """Open a pass and answer the token its observations carry."""
        for event in self._dispatch(root_id, message):
            match event:
                case k.PassOpened(as_of) | k.LightPassOpened(as_of):
                    return as_of
                case _:
                    pass
        raise AssertionError("The knowledge did not open the pass.")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # Observation shared by full passes and light-pass subtree walks.
    def _observe_walk(self, root_id: str, start: str, as_of: int) -> _Walk | None:
        """Walk a root or subtree and report what it saw in batches; None once stopping."""
        walk = _Walk()
        files: list[FileMetadata] = []
        directories: list[DirectoryMetadata] = []
        steps = 0
        observations = self.service.walk_index(root_id, start)
        try:
            for observation in observations:
                if not self._checkpoint():
                    return None
                match observation:
                    case FileMetadata(relative_path=path):
                        walk.files.add(path)
                        files.append(observation)
                    case DirectoryMetadata(relative_path=path):
                        walk.directories.add(path)
                        directories.append(observation)
                    case MediaIndexDiagnostic():
                        walk.error_count += 1
                        if len(walk.errors) < 100:
                            walk.errors.append(observation)
                    case None:
                        pass
                steps += 1
                if steps >= self.batch_size:
                    if not self._checkpoint():
                        return None
                    self._report(root_id, files, directories, as_of)
                    steps = 0
            if not self._checkpoint():
                return None
            self._report(root_id, files, directories, as_of)
        finally:
            observations.close()
        return walk

    def _report(self, root_id: str, files: list[FileMetadata], directories: list[DirectoryMetadata], as_of: int) -> None:
        if directories:
            self._dispatch(root_id, k.DirectoriesObserved(tuple(directories), as_of))
        if files:
            self._dispatch(root_id, k.FilesObserved(tuple(files), as_of))
        files.clear()
        directories.clear()

    # Full passes.
    def _remove_unseen(self, root_id: str, walk: _Walk, as_of: int) -> bool:
        """After a complete full pass, report the known files and directories it did not see, in batches with checkpoints."""
        stale = [path for path in self.view.paths(root_id) if path not in walk.files]
        for start in range(0, len(stale), self.batch_size):
            if not self._checkpoint():
                return False
            self._dispatch(root_id, k.PathsObservedAbsent(tuple(stale[start : start + self.batch_size]), as_of))
        directories = tuple(path for path in self.view.directory_paths(root_id) if path not in walk.directories)
        if directories:
            if not self._checkpoint():
                return False
            self._dispatch(root_id, k.DirectoriesObservedAbsent(directories, as_of))
        return not self._stop.is_set()

    def _scan(self, root_id: str) -> None:
        as_of = self._open(root_id, k.PassStarted())
        try:
            walk = self._observe_walk(root_id, "", as_of)
            if walk is None:
                return
            if walk.errors:
                self._dispatch(root_id, k.PassIncomplete(as_of, walk.diagnostics(root_id), self._now()))
                return
            if not self._remove_unseen(root_id, walk, as_of):
                return
            self._dispatch(root_id, k.PassCompleted(as_of, self._now()))
        except OSError, MediaAccessError:
            logger.exception("Index reconciliation for %s failed", root_id)
            diagnostic = MediaIndexDiagnostic(root_id, ".", "reconciliation_failed", "Index reconciliation failed; it will retry.")
            self._dispatch(root_id, k.PassFailed(diagnostic))
        finally:
            self._dispatch(root_id, k.ForgetProtections())
            # Light passes of this root wait one interval after any full pass of it.
            self._next_light[root_id] = time.monotonic() + self.configuration.light_pass_interval_seconds
            if self._stop.is_set():
                cancelled = MediaIndexDiagnostic(root_id, ".", "cancelled", "Reconciliation was cancelled.")
                self._dispatch(root_id, k.PassCancelled(cancelled, self._now()))

    # Light passes.
    def _light(self, root_id: str) -> None:
        """Check every known directory's time, list the changed ones and walk subdirectories they reveal."""
        as_of = self._open(root_id, k.LightPassStarted())
        try:
            for directory in self.view.directory_paths(root_id):
                if not self._checkpoint():
                    return
                known = self.view.directory(root_id, directory)
                if known is None:  # Forgotten earlier in this pass, with its parent's listing.
                    continue
                observed = self.service.observe_directory(root_id, directory)
                match observed:
                    case MediaIndexDiagnostic():
                        self._dispatch(root_id, k.DirectoryUnobservable(observed, as_of))
                        continue
                    case DirectoryMetadata(modified_at_ns=modified_at_ns):
                        if modified_at_ns == known.modified_at_ns:
                            continue
                listing = self.service.list_directory(root_id, directory)
                match listing:
                    case MediaIndexDiagnostic():
                        self._dispatch(root_id, k.DirectoryUnobservable(listing, as_of))
                        continue
                    case DirectoryListing() | ExcludedDirectory():
                        events = self._dispatch(root_id, k.DirectoryListed(listing, as_of))
                for event in events:
                    match event:
                        case k.UnknownDirectoriesFound(paths):
                            for path in paths:
                                if not self._walk_subtree(root_id, path, as_of):
                                    return
                        case _:
                            pass
            self._dispatch(root_id, k.LightPassEnded(as_of, self._now()))
        except OSError, MediaAccessError:
            logger.exception("Light pass for %s failed", root_id)
            diagnostic = MediaIndexDiagnostic(root_id, ".", "light_pass_failed", "Light pass failed; it will retry.")
            self._dispatch(root_id, k.DirectoryUnobservable(diagnostic, as_of))
            self._dispatch(root_id, k.LightPassEnded(as_of, self._now()))
        finally:
            self._dispatch(root_id, k.ForgetProtections())
            self._next_light[root_id] = time.monotonic() + self.configuration.light_pass_interval_seconds

    def _walk_subtree(self, root_id: str, path: str, as_of: int) -> bool:
        walk = self._observe_walk(root_id, path, as_of)
        if walk is None:
            return False
        message = k.SubtreeWalked(path, frozenset(walk.files), frozenset(walk.directories), walk.diagnostics(root_id), as_of)
        self._dispatch(root_id, message)
        return True

    # Scheduling.
    def _due(self) -> _Work | None:
        """Work to do now: a full cycle first, then requested full passes, then due light passes."""
        now = time.monotonic()
        with self._queue_lock:
            if now >= self._next_full:
                # Rescheduled by _run when the cycle ends, so the interval is idle time between cycles.
                self._next_full = float("inf")
                self._requested.clear()
                return FullCycle(list(self.root_ids))
            if self._requested:
                roots = [root_id for root_id in self.root_ids if root_id in self._requested]
                self._requested.clear()
                return RequestedPasses(roots)
        light = [root_id for root_id in self.root_ids if now >= self._next_light[root_id]]
        return LightPasses(light) if light else None

    def _wait(self) -> _Work | None:
        while not self._stop.is_set():
            self._wake.clear()
            if not self._checkpoint():
                break
            work = self._due()
            if work is not None:
                return work
            deadline = min(self._next_full, *self._next_light.values())
            self._wake.wait(min(max(deadline - time.monotonic(), 0), threading.TIMEOUT_MAX))
        return None

    def _perform(self, work: _Work) -> None:
        match work:
            case FullCycle(roots) | RequestedPasses(roots):
                for root_id in roots:
                    if not self._checkpoint():
                        return
                    self._scan(root_id)
            case LightPasses(roots):
                for root_id in roots:
                    if not self._checkpoint():
                        return
                    if self.view.light_pass_allowed(root_id):
                        self._light(root_id)
                    else:
                        self._next_light[root_id] = time.monotonic() + self.configuration.light_pass_interval_seconds

    def _run(self) -> None:
        try:
            with self._queue_lock:
                self._accepting = not self._stop.is_set()
            self._started.set()
            while not self._stop.is_set():
                work = self._wait()
                if work is None:
                    continue
                try:
                    self._perform(work)
                finally:
                    match work:
                        case FullCycle():
                            with self._queue_lock:
                                self._next_full = time.monotonic() + self.configuration.reconcile_interval_seconds
                        case RequestedPasses() | LightPasses():
                            pass
        except Exception as error:
            logger.exception("Media index worker failed")
            if not self._started.is_set():
                self._startup_error = error
            for root_id in self.root_ids:
                diagnostic = MediaIndexDiagnostic(root_id, ".", "worker_failed", "Index worker failed; see stderr for operational details.")
                self._dispatch(root_id, k.WorkerFailed(diagnostic))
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
