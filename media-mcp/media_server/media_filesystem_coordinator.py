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

from media_server import telemetry
from media_server.errors import MediaAccessError
from media_server.knowledge import KnowledgeBase, commands, events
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
    """The filesystem side of the index: walks, single paths and single directories of the media root. Satisfied by MediaFileService."""

    def walk_index(self, start: str = "") -> Generator[FileMetadata | DirectoryMetadata | MediaIndexDiagnostic | None, None, None]: ...

    def index_file_info(self, relative_path: str) -> FileMetadata | None: ...

    def observe_directory(self, relative: str) -> DirectoryMetadata | MediaIndexDiagnostic: ...

    def list_directory(self, relative: str) -> DirectoryListing | ExcludedDirectory | MediaIndexDiagnostic: ...


class MediaIndexMutationError(MediaAccessError):
    """The filesystem changed but the index acknowledgment failed."""


class MediaIndexStartupError(Exception):
    """The index worker could not start."""


@dataclass
class MutationCommand:
    source: str
    destination: str
    result: Future[None] = field(default_factory=Future)


@dataclass(frozen=True)
class FullCycle:
    """The periodic full pass of the root."""


@dataclass(frozen=True)
class RequestedPass:
    """A full pass requested without waiting for the interval, for example after a failed mutation."""


@dataclass(frozen=True)
class LightPass:
    """A due light pass of the root."""


type _Work = FullCycle | RequestedPass | LightPass


@dataclass
class _Walk:
    """What one walk saw: files and directories, and its diagnostics (at most 100 kept)."""

    files: set[str] = field(default_factory=set)
    directories: set[str] = field(default_factory=set)
    errors: list[MediaIndexDiagnostic] = field(default_factory=list)
    error_count: int = 0

    def diagnostics(self) -> tuple[MediaIndexDiagnostic, ...]:
        if self.error_count > len(self.errors):
            more = MediaIndexDiagnostic(".", "more_errors", f"{self.error_count - len(self.errors)} additional observations failed.")
            return (*self.errors, more)
        return tuple(self.errors)


class MediaFilesystemCoordinator:
    """Decides when and what to observe; the knowledge decides what an observation may change.

    The worker thread is the only writer of the knowledge; mutations reach it through one queue.
    """

    def __init__(self, service: FilesystemObserver, configuration: MediaIndexConfiguration, batch_size: int = 128) -> None:
        if batch_size < 1:
            raise ValueError("Index batch size must be positive.")
        self.service = service
        self.configuration = configuration
        self.batch_size = batch_size
        self.view = KnowledgeBase()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._started = threading.Event()
        self._queue_lock = threading.Lock()
        self._commands: deque[MutationCommand] = deque()
        self._requested = False
        self._next_full = 0.0
        # Next light pass; infinite until the first full pass ends. Only the worker thread uses it.
        self._next_light = float("inf")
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

    def request_reconciliation(self) -> None:
        with self._queue_lock:
            self._requested = True
        self._wake.set()

    def _enqueue(self, item: MutationCommand) -> bool:
        with self._queue_lock:
            if not self._accepting:
                return False
            self._commands.append(item)
        self._wake.set()
        return True

    def acknowledge_mutation(self, source: str, destination: str) -> None:
        command = MutationCommand(source, destination)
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
            record = self.service.index_file_info(command.destination)
        except OSError, MediaAccessError:
            logger.exception("Index mutation %s -> %s failed", command.source, command.destination)
            diagnostic = MediaIndexDiagnostic(
                command.destination, "mutation_failed", "Filesystem operation completed, but indexing failed."
            )
            self._dispatch(commands.ReportMutationNotIndexed(command.source, command.destination, diagnostic))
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
            self._dispatch(commands.AcknowledgeMutation(command.source, command.destination, record))
            command.result.set_result(None)

    def _dispatch(self, command: commands.KnowledgeCommand) -> list[events.KnowledgeEvent]:
        """Send a command to the knowledge and react to what it decided."""
        outcomes = self.view.handle(command)
        for event in outcomes:
            match event:
                case events.ReconciliationNeeded():
                    self.request_reconciliation()
                case (
                    events.FilesLearned()
                    | events.FilesUpdated()
                    | events.FilesForgotten()
                    | events.RevisionAdvanced()
                    | events.DirectoriesRecorded()
                    | events.DirectoriesForgotten()
                    | events.UnknownDirectoriesFound()
                    | events.PassOpened()
                    | events.LightPassOpened()
                    | events.StateChanged()
                    | events.FullPassEnded()
                    | events.PassSucceeded()
                    | events.ErrorsAbsorbed()
                    | events.LightDiagnosticsNoted()
                    | events.LightPassClosed()
                    | events.PathsProtected()
                    | events.MutationFailureMarked()
                    | events.ProtectionsForgotten()
                ):
                    pass
        return outcomes

    def _open(self, command: commands.ReportPassStarted | commands.ReportLightPassStarted) -> int:
        """Open a pass and answer the token its observations carry."""
        for event in self._dispatch(command):
            match event:
                case events.PassOpened(as_of) | events.LightPassOpened(as_of):
                    return as_of
                case _:
                    pass
        raise AssertionError("The knowledge did not open the pass.")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # Observation shared by full passes and light-pass subtree walks.
    def _observe_walk(self, start: str, as_of: int) -> _Walk | None:
        """Walk the root or a subtree and report what it saw in batches; None once stopping."""
        walk = _Walk()
        files: list[FileMetadata] = []
        directories: list[DirectoryMetadata] = []
        steps = 0
        observations = self.service.walk_index(start)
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
                    self._report(files, directories, as_of)
                    steps = 0
            if not self._checkpoint():
                return None
            self._report(files, directories, as_of)
        finally:
            observations.close()
        return walk

    def _report(self, files: list[FileMetadata], directories: list[DirectoryMetadata], as_of: int) -> None:
        if directories:
            self._dispatch(commands.ReportDirectoriesObserved(tuple(directories), as_of))
        if files:
            self._dispatch(commands.ReportFilesObserved(tuple(files), as_of))
        files.clear()
        directories.clear()

    # Full passes.
    def _remove_unseen(self, walk: _Walk, as_of: int) -> bool:
        """After a complete full pass, report the known files and directories it did not see, in batches with checkpoints."""
        stale = [path for path in self.view.paths() if path not in walk.files]
        for start in range(0, len(stale), self.batch_size):
            if not self._checkpoint():
                return False
            self._dispatch(commands.ReportPathsObservedAbsent(tuple(stale[start : start + self.batch_size]), as_of))
        directories = tuple(path for path in self.view.directory_paths() if path not in walk.directories)
        if directories:
            if not self._checkpoint():
                return False
            self._dispatch(commands.ReportDirectoriesObservedAbsent(directories, as_of))
        return not self._stop.is_set()

    def _scan(self) -> None:
        with telemetry.index_pass("full") as report:
            self._full_pass(report)

    def _full_pass(self, report: telemetry.PassReport) -> None:
        as_of = self._open(commands.ReportPassStarted())
        try:
            walk = self._observe_walk("", as_of)
            if walk is None:
                return
            report.files, report.directories, report.errors = len(walk.files), len(walk.directories), walk.error_count
            if walk.errors:
                self._dispatch(commands.ReportPassIncomplete(as_of, walk.diagnostics(), self._now()))
                report.outcome = "incomplete"
                return
            if not self._remove_unseen(walk, as_of):
                return
            self._dispatch(commands.ReportPassCompleted(as_of, self._now()))
            report.outcome = "completed"
        except OSError, MediaAccessError:
            logger.exception("Index reconciliation failed")
            report.outcome = "failed"
            diagnostic = MediaIndexDiagnostic(".", "reconciliation_failed", "Index reconciliation failed; it will retry.")
            self._dispatch(commands.ReportPassFailed(diagnostic))
        finally:
            self._dispatch(commands.ForgetProtections())
            # Light passes wait one interval after any full pass.
            self._next_light = time.monotonic() + self.configuration.light_pass_interval_seconds
            if self._stop.is_set():
                cancelled = MediaIndexDiagnostic(".", "cancelled", "Reconciliation was cancelled.")
                self._dispatch(commands.ReportPassCancelled(cancelled, self._now()))

    # Light passes.
    def _light(self) -> None:
        with telemetry.index_pass("light") as report:
            self._light_pass(report)

    def _light_pass(self, report: telemetry.PassReport) -> None:
        """Check every known directory's time, list the changed ones and walk subdirectories they reveal."""
        as_of = self._open(commands.ReportLightPassStarted())
        try:
            for directory in self.view.directory_paths():
                if not self._checkpoint():
                    return
                known = self.view.directory(directory)
                if known is None:  # Forgotten earlier in this pass, with its parent's listing.
                    continue
                report.directories += 1
                observed = self.service.observe_directory(directory)
                match observed:
                    case MediaIndexDiagnostic():
                        report.errors += 1
                        self._dispatch(commands.ReportDirectoryUnobservable(observed, as_of))
                        continue
                    case DirectoryMetadata(modified_at_ns=modified_at_ns):
                        if modified_at_ns == known.modified_at_ns:
                            continue
                listing = self.service.list_directory(directory)
                match listing:
                    case MediaIndexDiagnostic():
                        report.errors += 1
                        self._dispatch(commands.ReportDirectoryUnobservable(listing, as_of))
                        continue
                    case DirectoryListing() | ExcludedDirectory():
                        outcomes = self._dispatch(commands.ReportDirectoryListed(listing, as_of))
                if isinstance(listing, DirectoryListing):
                    report.files += len(listing.files)
                    report.errors += len(listing.diagnostics)
                for event in outcomes:
                    match event:
                        case events.UnknownDirectoriesFound(paths):
                            for path in paths:
                                if not self._walk_subtree(path, as_of, report):
                                    return
                        case _:
                            pass
            self._dispatch(commands.ReportLightPassEnded(as_of, self._now()))
            report.outcome = "incomplete" if report.errors else "completed"
        except OSError, MediaAccessError:
            logger.exception("Light pass failed")
            report.outcome = "failed"
            diagnostic = MediaIndexDiagnostic(".", "light_pass_failed", "Light pass failed; it will retry.")
            self._dispatch(commands.ReportDirectoryUnobservable(diagnostic, as_of))
            self._dispatch(commands.ReportLightPassEnded(as_of, self._now()))
        finally:
            self._dispatch(commands.ForgetProtections())
            self._next_light = time.monotonic() + self.configuration.light_pass_interval_seconds

    def _walk_subtree(self, path: str, as_of: int, report: telemetry.PassReport) -> bool:
        walk = self._observe_walk(path, as_of)
        if walk is None:
            return False
        report.files += len(walk.files)
        report.directories += len(walk.directories)
        report.errors += walk.error_count
        command = commands.ReportSubtreeWalked(path, frozenset(walk.files), frozenset(walk.directories), walk.diagnostics(), as_of)
        self._dispatch(command)
        return True

    # Scheduling.
    def _due(self) -> _Work | None:
        """Work to do now: a full cycle first, then a requested full pass, then a due light pass."""
        now = time.monotonic()
        with self._queue_lock:
            if now >= self._next_full:
                # Rescheduled by _run when the cycle ends, so the interval is idle time between cycles.
                self._next_full = float("inf")
                self._requested = False
                return FullCycle()
            if self._requested:
                self._requested = False
                return RequestedPass()
        return LightPass() if now >= self._next_light else None

    def _wait(self) -> _Work | None:
        while not self._stop.is_set():
            self._wake.clear()
            if not self._checkpoint():
                break
            work = self._due()
            if work is not None:
                return work
            deadline = min(self._next_full, self._next_light)
            self._wake.wait(min(max(deadline - time.monotonic(), 0), threading.TIMEOUT_MAX))
        return None

    def _perform(self, work: _Work) -> None:
        match work:
            case FullCycle() | RequestedPass():
                if self._checkpoint():
                    self._scan()
            case LightPass():
                if not self._checkpoint():
                    return
                if self.view.light_pass_allowed():
                    self._light()
                else:
                    self._next_light = time.monotonic() + self.configuration.light_pass_interval_seconds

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
                        case RequestedPass() | LightPass():
                            pass
        except Exception as error:
            logger.exception("Media index worker failed")
            if not self._started.is_set():
                self._startup_error = error
            diagnostic = MediaIndexDiagnostic(".", "worker_failed", "Index worker failed; see stderr for operational details.")
            self._dispatch(commands.ReportWorkerFailed(diagnostic))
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
