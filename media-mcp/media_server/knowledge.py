"""What the server knows about the files and directories of each root, and the rules for changing that knowledge.

`RootKnowledge` is the aggregate of one root: it performs no I/O, reads no clock and starts no threads. It receives
messages (facts observed by the reconciler and commands) and answers with the knowledge events they cause; `_decide()`
chooses the events from the current state and `_evolve()`, the only code that changes state, applies them.
`KnowledgeBase` holds the knowledge of every root behind one lock and serves queries to any thread.
"""

from __future__ import annotations

import bisect
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

from media_server.errors import MediaConfigurationError
from media_server.media_index import (
    DirectoryListing,
    DirectoryMetadata,
    ExcludedDirectory,
    FileMetadata,
    MediaIndexDiagnostic,
    MediaIndexState,
    summarize_extensions,
)
from media_server.media_kinds import extension_of

ERROR_LIMIT = 101


# Root state: one class per state, each carrying only what is valid in it. Times are UTC ISO 8601 strings:
# `verified_at` is when the full pass that verifies the root ended, `lists_checked_at` when a full or light pass last
# confirmed the directory listings.
@dataclass(frozen=True)
class Scanning:
    """A full pass is running and no earlier full pass verified the root."""


@dataclass(frozen=True)
class Reconciling:
    """A full pass is rechecking a root whose previous full pass succeeded; the root stays verified."""

    verified_at: str
    lists_checked_at: str


@dataclass(frozen=True)
class Ready:
    """The latest full pass succeeded."""

    verified_at: str
    lists_checked_at: str


@dataclass(frozen=True)
class Degraded:
    """The latest full pass was incomplete or cancelled; known records are kept."""

    lists_checked_at: str
    errors: tuple[MediaIndexDiagnostic, ...]


@dataclass(frozen=True)
class Error:
    """A mutation's index update, a full pass or the worker failed."""

    errors: tuple[MediaIndexDiagnostic, ...]


type RootState = Scanning | Reconciling | Ready | Degraded | Error


@dataclass(frozen=True)
class DirectoryKnowledge:
    """A known directory: its modification time when it was last listed, and whether a marker excludes it."""

    modified_at_ns: int
    excluded: bool


# Facts reported by the reconciler; `as_of` is the token answered when the pass that produced them opened.
@dataclass(frozen=True)
class PassStarted:
    """A full pass begins."""


@dataclass(frozen=True)
class FilesObserved:
    records: tuple[FileMetadata, ...]
    as_of: int


@dataclass(frozen=True)
class DirectoriesObserved:
    directories: tuple[DirectoryMetadata, ...]
    as_of: int


@dataclass(frozen=True)
class PathsObservedAbsent:
    """Known files a complete full pass did not see."""

    paths: tuple[str, ...]
    as_of: int


@dataclass(frozen=True)
class DirectoriesObservedAbsent:
    """Known directories a complete full pass did not see."""

    paths: tuple[str, ...]
    as_of: int


@dataclass(frozen=True)
class PassCompleted:
    as_of: int
    timestamp: str


@dataclass(frozen=True)
class PassIncomplete:
    as_of: int
    diagnostics: tuple[MediaIndexDiagnostic, ...]
    timestamp: str


@dataclass(frozen=True)
class PassCancelled:
    diagnostic: MediaIndexDiagnostic
    timestamp: str


@dataclass(frozen=True)
class PassFailed:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class WorkerFailed:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class LightPassStarted:
    """A light pass begins."""


@dataclass(frozen=True)
class DirectoryListed:
    """A light pass listed a known directory whose time changed."""

    listing: DirectoryListing | ExcludedDirectory
    as_of: int


@dataclass(frozen=True)
class DirectoryUnobservable:
    """A light pass could not check or list a known directory."""

    diagnostic: MediaIndexDiagnostic
    as_of: int


@dataclass(frozen=True)
class SubtreeWalked:
    """A light pass walked a newly found directory; what it saw was already reported as observations."""

    path: str
    seen_files: frozenset[str]
    seen_directories: frozenset[str]
    diagnostics: tuple[MediaIndexDiagnostic, ...]
    as_of: int


@dataclass(frozen=True)
class LightPassEnded:
    as_of: int
    timestamp: str


# Commands.
@dataclass(frozen=True)
class AcknowledgeMutation:
    """A rename or move succeeded on the filesystem; `record` is the observed destination, absent when it is not eligible."""

    source: str
    destination: str
    record: FileMetadata | None


@dataclass(frozen=True)
class MutationNotIndexed:
    """A rename or move succeeded on the filesystem, but its destination could not be observed."""

    source: str
    destination: str
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class ForgetProtections:
    """The root's pass has ended, however it ended: no older observation is in flight any more."""


type KnowledgeMessage = (
    PassStarted
    | FilesObserved
    | DirectoriesObserved
    | PathsObservedAbsent
    | DirectoriesObservedAbsent
    | PassCompleted
    | PassIncomplete
    | PassCancelled
    | PassFailed
    | WorkerFailed
    | LightPassStarted
    | DirectoryListed
    | DirectoryUnobservable
    | SubtreeWalked
    | LightPassEnded
    | AcknowledgeMutation
    | MutationNotIndexed
    | ForgetProtections
)


# Knowledge events.
@dataclass(frozen=True)
class FilesLearned:
    records: tuple[FileMetadata, ...]


@dataclass(frozen=True)
class FilesUpdated:
    records: tuple[FileMetadata, ...]


@dataclass(frozen=True)
class FilesForgotten:
    paths: tuple[str, ...]


@dataclass(frozen=True)
class RevisionAdvanced:
    pass


@dataclass(frozen=True)
class DirectoriesRecorded:
    directories: tuple[DirectoryMetadata, ...]


@dataclass(frozen=True)
class DirectoriesForgotten:
    paths: tuple[str, ...]


@dataclass(frozen=True)
class UnknownDirectoriesFound:
    """Subdirectories a light pass listing found that the root does not know yet; the reconciler walks them."""

    paths: tuple[str, ...]


@dataclass(frozen=True)
class PassOpened:
    """A full pass began; observations it reports carry `as_of`."""

    as_of: int
    state: RootState


@dataclass(frozen=True)
class LightPassOpened:
    """A light pass began; observations it reports carry `as_of`."""

    as_of: int


@dataclass(frozen=True)
class StateChanged:
    state: RootState


@dataclass(frozen=True)
class FullPassEnded:
    """A full pass ended with an outcome: light passes may run and light-pass diagnostics are cleared."""


@dataclass(frozen=True)
class PassSucceeded:
    timestamp: str


@dataclass(frozen=True)
class ErrorsAbsorbed:
    """An error state stays and keeps the errors of a pass that did not succeed, up to ERROR_LIMIT."""

    errors: tuple[MediaIndexDiagnostic, ...]


@dataclass(frozen=True)
class LightDiagnosticsNoted:
    diagnostics: tuple[MediaIndexDiagnostic, ...]


@dataclass(frozen=True)
class LightPassClosed:
    """The light pass's diagnostics replace the previous ones and the listing time advances."""

    timestamp: str


@dataclass(frozen=True)
class PathsProtected:
    """Older observations must not override these paths; each protection takes the next epoch."""

    paths: tuple[str, ...]


@dataclass(frozen=True)
class MutationFailureMarked:
    pass


@dataclass(frozen=True)
class ProtectionsForgotten:
    pass


@dataclass(frozen=True)
class ReconciliationNeeded:
    pass


type KnowledgeEvent = (
    FilesLearned
    | FilesUpdated
    | FilesForgotten
    | RevisionAdvanced
    | DirectoriesRecorded
    | DirectoriesForgotten
    | UnknownDirectoriesFound
    | PassOpened
    | LightPassOpened
    | StateChanged
    | FullPassEnded
    | PassSucceeded
    | ErrorsAbsorbed
    | LightDiagnosticsNoted
    | LightPassClosed
    | PathsProtected
    | MutationFailureMarked
    | ProtectionsForgotten
    | ReconciliationNeeded
)


def notifies_listeners(event: KnowledgeEvent) -> bool:
    """Listeners hear about content changes and full pass outcomes, not about pass starts, light pass bookkeeping or
    an error absorbing a pass."""
    match event:
        case FilesLearned() | FilesUpdated() | FilesForgotten() | RevisionAdvanced() | StateChanged() | PassSucceeded():
            return True
        case (
            DirectoriesRecorded()
            | DirectoriesForgotten()
            | UnknownDirectoriesFound()
            | PassOpened()
            | LightPassOpened()
            | FullPassEnded()
            | ErrorsAbsorbed()
            | LightDiagnosticsNoted()
            | LightPassClosed()
            | PathsProtected()
            | MutationFailureMarked()
            | ProtectionsForgotten()
            | ReconciliationNeeded()
        ):
            return False


def state_name(state: RootState) -> MediaIndexState:
    match state:
        case Scanning():
            return "scanning"
        case Reconciling():
            return "reconciling"
        case Ready():
            return "ready"
        case Degraded():
            return "degraded"
        case Error():
            return "error"


def state_json(state: RootState) -> dict[str, str]:
    """The state as `{"name": ..., ...fields}`; fields not valid in a state are absent, never null."""
    match state:
        case Scanning() | Error():
            return {"name": state_name(state)}
        case Reconciling(verified_at, lists_checked_at) | Ready(verified_at, lists_checked_at):
            return {"name": state_name(state), "verified_at": verified_at, "lists_checked_at": lists_checked_at}
        case Degraded(lists_checked_at):
            return {"name": state_name(state), "lists_checked_at": lists_checked_at}


def _errors(state: RootState) -> tuple[MediaIndexDiagnostic, ...]:
    match state:
        case Scanning() | Reconciling() | Ready():
            return ()
        case Degraded(_, errors) | Error(errors):
            return errors


def _prefix_bounds(keys: list[str], prefix: str) -> tuple[int, int]:
    """Index range of keys strictly below the relative directory prefix ('' means the whole root)."""
    if not prefix:
        return 0, len(keys)
    # '0' immediately follows '/' in code-point order, so this range holds exactly the "prefix/..." keys.
    return bisect.bisect_left(keys, prefix + "/"), bisect.bisect_left(keys, prefix + "0")


def _parent(path: str) -> str:
    return path.rpartition("/")[0]


def _within(path: str, directory: str) -> bool:
    """Whether a path is a directory itself or below it ('' is the root)."""
    return not directory or path == directory or path.startswith(directory + "/")


@dataclass
class _ExtensionTotals:
    files: int = 0
    bytes: int = 0


@dataclass
class RootKnowledge:
    """The aggregate of one root. Not thread-safe: `KnowledgeBase` serializes access."""

    root_id: str
    records: dict[str, FileMetadata] = field(default_factory=dict)
    keys: list[str] = field(default_factory=list)
    revision: int = 0
    extensions: dict[str, _ExtensionTotals] = field(default_factory=dict)
    directories: dict[str, DirectoryKnowledge] = field(default_factory=dict)
    state: RootState = field(default_factory=Scanning)
    full_pass_ended: bool = False
    # Diagnostics of the latest ended light pass, and of the light pass in progress.
    light_errors: tuple[MediaIndexDiagnostic, ...] = ()
    pending_light_errors: tuple[MediaIndexDiagnostic, ...] = ()
    # Epochs count this root's protections; a pass's token is the epoch at its start.
    epoch: int = 0
    protections: dict[str, int] = field(default_factory=dict)
    # Epoch of the latest mutation whose destination could not be indexed; 0 when none since the last successful pass.
    mutation_failure: int = 0

    def handle(self, message: KnowledgeMessage) -> list[KnowledgeEvent]:
        events = self._decide(message)
        for event in events:
            self._evolve(event)
        return events

    # Deciding.
    def _decide(self, message: KnowledgeMessage) -> list[KnowledgeEvent]:
        match message:
            case PassStarted():
                return [PassOpened(self.epoch, self._state_at_pass_start())]
            case FilesObserved(records, as_of):
                return self._content(self._unprotected_records(records, as_of), ())
            case DirectoriesObserved(directories, _):
                return [DirectoriesRecorded(directories)] if directories else []
            case PathsObservedAbsent(paths, as_of):
                if self._failed_after(as_of):
                    return []
                return self._content((), tuple(path for path in paths if not self._protected(path, as_of)))
            case DirectoriesObservedAbsent(paths, as_of):
                known = tuple(path for path in paths if path in self.directories)
                return [] if self._failed_after(as_of) or not known else [DirectoriesForgotten(known)]
            case PassCompleted(as_of, timestamp):
                return [] if self._failed_after(as_of) else [FullPassEnded(), PassSucceeded(timestamp)]
            case PassIncomplete(as_of, diagnostics, timestamp):
                return [] if self._failed_after(as_of) else [FullPassEnded(), self._pass_not_succeeded(diagnostics, timestamp)]
            case PassCancelled(diagnostic, timestamp):
                return [FullPassEnded(), self._pass_not_succeeded((diagnostic,), timestamp)]
            case PassFailed(diagnostic):
                return [FullPassEnded(), StateChanged(Error((diagnostic,)))]
            case WorkerFailed(diagnostic):
                return [StateChanged(Error((diagnostic,)))]
            case LightPassStarted():
                return [LightPassOpened(self.epoch)]
            case DirectoryListed(listing, as_of):
                return self._listed(listing, as_of)
            case DirectoryUnobservable(diagnostic, _):
                return self._light_failure((diagnostic,))
            case SubtreeWalked(path, seen_files, seen_directories, diagnostics, as_of):
                if diagnostics:
                    return self._light_failure(diagnostics)
                return self._forget_unseen_below(path, seen_files, seen_directories, as_of)
            case LightPassEnded(_, timestamp):
                return [LightPassClosed(timestamp)]
            case AcknowledgeMutation(source, destination, record):
                return [PathsProtected((source, destination)), *self._content(() if record is None else (record,), (source,))]
            case MutationNotIndexed(source, destination, diagnostic):
                return [
                    PathsProtected((source, destination)),
                    MutationFailureMarked(),
                    StateChanged(Error((diagnostic,))),
                    ReconciliationNeeded(),
                ]
            case ForgetProtections():
                return [ProtectionsForgotten()] if self.protections else []

    def _state_at_pass_start(self) -> RootState:
        match self.state:
            case Error():
                return self.state
            case Ready(verified_at, lists_checked_at):
                return Reconciling(verified_at, lists_checked_at)
            case Scanning() | Reconciling() | Degraded():
                return Scanning()

    def _pass_not_succeeded(self, diagnostics: tuple[MediaIndexDiagnostic, ...], timestamp: str) -> KnowledgeEvent:
        match self.state:
            case Error():
                return ErrorsAbsorbed(diagnostics)
            case Scanning() | Reconciling() | Ready() | Degraded():
                return StateChanged(Degraded(timestamp, diagnostics))

    def _light_failure(self, diagnostics: tuple[MediaIndexDiagnostic, ...]) -> list[KnowledgeEvent]:
        """Reported, never a proof of deletion; a verified root asks for a full pass, a degraded one waits for its interval."""
        events: list[KnowledgeEvent] = [LightDiagnosticsNoted(diagnostics)]
        match self.state:
            case Ready():
                events.append(ReconciliationNeeded())
            case Scanning() | Reconciling() | Degraded() | Error():
                pass
        return events

    def _listed(self, listing: DirectoryListing | ExcludedDirectory, as_of: int) -> list[KnowledgeEvent]:
        match listing:
            case ExcludedDirectory(path, modified_at_ns):
                # A marker excludes the whole subtree: forget it and remember the directory as excluded.
                hidden = tuple(key for key in self._file_paths_below(path) if not self._protected(key, as_of))
                directories = tuple(key for key in self.directories if key != path and _within(key, path))
                return [
                    *self._content((), hidden),
                    *([DirectoriesForgotten(directories)] if directories else []),
                    DirectoriesRecorded((DirectoryMetadata(path, modified_at_ns, True),)),
                ]
            case DirectoryListing(path, modified_at_ns, files, subdirectories, diagnostics):
                records = self._unprotected_records(files, as_of)
                unknown = tuple(child for child in subdirectories if child not in self.directories)
                found: list[KnowledgeEvent] = [UnknownDirectoriesFound(unknown)] if unknown else []
                if diagnostics:
                    # Incomplete: keep what was seen, prove nothing absent, and list the directory again next time.
                    return [*self._content(records, ()), *found, *self._light_failure(diagnostics)]
                listed_files = {record.relative_path for record in files}
                missing_files = tuple(
                    key
                    for key in self._file_paths_below(path)
                    if _parent(key) == path and key not in listed_files and not self._protected(key, as_of)
                )
                listed_directories = set(subdirectories)
                missing_directories = [key for key in self.directories if _parent(key) == path and key and key not in listed_directories]
                removed = list(missing_files)
                forgotten_directories: list[str] = []
                for missing in missing_directories:
                    removed.extend(key for key in self._file_paths_below(missing) if not self._protected(key, as_of))
                    forgotten_directories.extend(key for key in self.directories if _within(key, missing))
                return [
                    *self._content(records, tuple(removed)),
                    *([DirectoriesForgotten(tuple(forgotten_directories))] if forgotten_directories else []),
                    DirectoriesRecorded((DirectoryMetadata(path, modified_at_ns, False),)),
                    *found,
                ]

    def _forget_unseen_below(
        self, path: str, seen_files: frozenset[str], seen_directories: frozenset[str], as_of: int
    ) -> list[KnowledgeEvent]:
        removed = tuple(key for key in self._file_paths_below(path) if key not in seen_files and not self._protected(key, as_of))
        directories = tuple(key for key in self.directories if _within(key, path) and key not in seen_directories)
        return [*self._content((), removed), *([DirectoriesForgotten(directories)] if directories else [])]

    def _file_paths_below(self, directory: str) -> list[str]:
        start, end = _prefix_bounds(self.keys, directory)
        return self.keys[start:end]

    def _unprotected_records(self, records: tuple[FileMetadata, ...], as_of: int) -> tuple[FileMetadata, ...]:
        return tuple(record for record in records if not self._protected(record.relative_path, as_of))

    def _protected(self, path: str, as_of: int) -> bool:
        return self.protections.get(path, 0) > as_of

    def _failed_after(self, as_of: int) -> bool:
        return self.mutation_failure > as_of

    def _content(self, records: tuple[FileMetadata, ...], removed: tuple[str, ...]) -> list[KnowledgeEvent]:
        """Removals first, then records in order, as one revision; records equal to what is known change nothing."""
        known: dict[str, FileMetadata | None] = {}

        def current(path: str) -> FileMetadata | None:
            return known[path] if path in known else self.records.get(path)

        forgotten: list[str] = []
        for path in removed:
            if current(path) is not None:
                forgotten.append(path)
                known[path] = None
        learned: list[FileMetadata] = []
        updated: list[FileMetadata] = []
        for record in records:
            old = current(record.relative_path)
            if old == record:
                continue
            (learned if old is None else updated).append(record)
            known[record.relative_path] = record
        events: list[KnowledgeEvent] = []
        if forgotten:
            events.append(FilesForgotten(tuple(forgotten)))
        if learned:
            events.append(FilesLearned(tuple(learned)))
        if updated:
            events.append(FilesUpdated(tuple(updated)))
        if events:
            events.append(RevisionAdvanced())
        return events

    # Evolving: the only code that changes state.
    def _evolve(self, event: KnowledgeEvent) -> None:
        match event:
            case FilesLearned(records):
                for record in records:
                    bisect.insort(self.keys, record.relative_path)
                    self.records[record.relative_path] = record
                    self._account(record, 1)
            case FilesUpdated(records):
                for record in records:
                    self._account(self.records[record.relative_path], -1)
                    self.records[record.relative_path] = record
                    self._account(record, 1)
            case FilesForgotten(paths):
                for path in paths:
                    self._account(self.records.pop(path), -1)
                    self.keys.pop(bisect.bisect_left(self.keys, path))
            case RevisionAdvanced():
                self.revision += 1
            case DirectoriesRecorded(directories):
                for directory in directories:
                    self.directories[directory.relative_path] = DirectoryKnowledge(directory.modified_at_ns, directory.excluded)
            case DirectoriesForgotten(paths):
                for path in paths:
                    self.directories.pop(path, None)
            case UnknownDirectoriesFound():
                pass
            case PassOpened(_, state) | StateChanged(state):
                self.state = state
            case LightPassOpened():
                self.pending_light_errors = ()
            case FullPassEnded():
                self.full_pass_ended = True
                self.light_errors = ()
            case PassSucceeded(timestamp):
                self.state = Ready(timestamp, timestamp)
                self.mutation_failure = 0
            case ErrorsAbsorbed(errors):
                self.state = Error((*_errors(self.state), *errors)[:ERROR_LIMIT])
            case LightDiagnosticsNoted(diagnostics):
                self.pending_light_errors = (*self.pending_light_errors, *diagnostics)[:ERROR_LIMIT]
            case LightPassClosed(timestamp):
                self.light_errors, self.pending_light_errors = self.pending_light_errors, ()
                self.state = self._listings_checked(timestamp)
            case PathsProtected(paths):
                for path in paths:
                    self.epoch += 1
                    self.protections[path] = self.epoch
            case MutationFailureMarked():
                self.mutation_failure = self.epoch
            case ProtectionsForgotten():
                self.protections.clear()
            case ReconciliationNeeded():
                pass

    def _listings_checked(self, timestamp: str) -> RootState:
        match self.state:
            case Ready(verified_at, _):
                return Ready(verified_at, timestamp)
            case Degraded(_, errors):
                return Degraded(timestamp, errors)
            case Scanning() | Reconciling() | Error():
                return self.state

    def _account(self, record: FileMetadata, sign: Literal[1, -1]) -> None:
        """Add (sign 1) or subtract (sign -1) one record's contribution to its extension totals."""
        extension = extension_of(record.filename)
        totals = self.extensions.setdefault(extension, _ExtensionTotals())
        totals.files += sign
        totals.bytes += sign * record.size_bytes
        if totals.files == 0:
            del self.extensions[extension]

    # Queries; results are copies or immutable values.
    def light_pass_allowed(self) -> bool:
        """Light passes run after the first full pass ended, and only while the root is ready or degraded."""
        match self.state:
            case Ready() | Degraded():
                return self.full_pass_ended
            case Scanning() | Reconciling() | Error():
                return False

    def paths(self, prefix: str = "") -> list[str]:
        return self._file_paths_below(prefix)

    def status(self) -> dict[str, object]:
        return {
            "root_id": self.root_id,
            "record_count": len(self.records),
            "revision": self.revision,
            "state": state_json(self.state),
            "errors": [asdict(error) for error in (*_errors(self.state), *self.light_errors)],
        }

    def extension_totals(self) -> list[tuple[str, int, int]]:
        return [(extension, totals.files, totals.bytes) for extension, totals in self.extensions.items()]


class KnowledgeBase:
    """The knowledge of every root. Changed only by the reconciler thread through `dispatch`; queried from any thread."""

    def __init__(self, root_ids: list[str]) -> None:
        self._roots = {root_id: RootKnowledge(root_id) for root_id in root_ids}
        self._lock = threading.Lock()
        self._listeners: list[Callable[[str], None]] = []

    def subscribe(self, listener: Callable[[str], None]) -> None:
        """Call listener(root_id), outside the lock, after a root's records change or a full pass ends."""
        self._listeners.append(listener)

    def _root(self, root_id: str) -> RootKnowledge:
        if root_id not in self._roots:
            raise MediaConfigurationError(f"Unknown media root: {root_id}")
        return self._roots[root_id]

    def dispatch(self, root_id: str, message: KnowledgeMessage) -> list[KnowledgeEvent]:
        with self._lock:
            events = self._root(root_id).handle(message)
        if any(notifies_listeners(event) for event in events):
            for listener in self._listeners:
                listener(root_id)
        return events

    def paths(self, root_id: str, prefix: str = "") -> list[str]:
        """Snapshot of known relative file paths, optionally only those below a directory prefix."""
        with self._lock:
            return self._root(root_id).paths(prefix)

    def snapshot_paths(self, root_id: str) -> tuple[int, list[str]]:
        """The revision and the sorted known paths of a root, taken together."""
        with self._lock:
            root = self._root(root_id)
            return root.revision, list(root.keys)

    def record(self, root_id: str, path: str) -> FileMetadata | None:
        """Known record at a relative path, or None; internal accessor, not exposed as a tool."""
        with self._lock:
            return self._root(root_id).records.get(path)

    def has_descendants(self, root_id: str, prefix: str) -> bool:
        with self._lock:
            start, end = _prefix_bounds(self._root(root_id).keys, prefix)
            return start < end

    def directory_paths(self, root_id: str) -> list[str]:
        """Known directories, sorted so that every parent comes before its children."""
        with self._lock:
            return sorted(self._root(root_id).directories)

    def directory(self, root_id: str, path: str) -> DirectoryKnowledge | None:
        """What is known about a directory, or None when it is not known."""
        with self._lock:
            return self._root(root_id).directories.get(path)

    def full_pass_ended(self, root_id: str) -> bool:
        """Whether a full pass of the root has ended with an outcome in this process."""
        with self._lock:
            return self._root(root_id).full_pass_ended

    def light_pass_allowed(self, root_id: str) -> bool:
        with self._lock:
            return self._root(root_id).light_pass_allowed()

    def state(self, root_id: str) -> RootState:
        with self._lock:
            return self._root(root_id).state

    def status(self, root_id: str) -> dict[str, object]:
        with self._lock:
            return self._root(root_id).status()

    def stats(self, root_id: str) -> dict[str, object]:
        """Status fields plus collection statistics; the lock is held only to copy per-extension totals."""
        with self._lock:
            root = self._root(root_id)
            status = root.status()
            extensions = root.extension_totals()
        return {**status, **summarize_extensions(extensions)}
