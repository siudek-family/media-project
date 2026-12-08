"""What the server knows about the files of each root, and the rules for changing that knowledge.

`RootKnowledge` is the aggregate of one root: it performs no I/O, reads no clock and starts no threads. It receives
messages (facts observed by the reconciler and commands) and answers with the knowledge events they cause; `handle()`
decides the events from the current state and `_evolve()`, the only code that changes state, applies them.
`KnowledgeBase` holds the knowledge of every root behind one lock and serves queries to any thread.
"""

from __future__ import annotations

import bisect
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

from media_server.errors import MediaConfigurationError
from media_server.media_index import FileMetadata, MediaIndexDiagnostic, MediaIndexState, summarize_extensions
from media_server.media_kinds import extension_of

ERROR_LIMIT = 101


# Lifecycle: one class per state, each carrying only what is valid in it.
@dataclass(frozen=True)
class Scanning:
    """A full observation is running and no earlier pass verified the root."""


@dataclass(frozen=True)
class Reconciling:
    """A full observation is rechecking a root whose previous pass succeeded; the root stays verified."""


@dataclass(frozen=True)
class Ready:
    """The latest full observation succeeded."""


@dataclass(frozen=True)
class Degraded:
    """The latest observation was incomplete; known records are kept."""

    errors: tuple[MediaIndexDiagnostic, ...]


@dataclass(frozen=True)
class Failed:
    """A mutation's index update, a reconciliation or the worker failed."""

    errors: tuple[MediaIndexDiagnostic, ...]


type Lifecycle = Scanning | Reconciling | Ready | Degraded | Failed


# Facts reported by the reconciler; `as_of` is the token returned for the pass that produced them.
@dataclass(frozen=True)
class PassStarted:
    pass


@dataclass(frozen=True)
class FilesObserved:
    records: tuple[FileMetadata, ...]
    as_of: int


@dataclass(frozen=True)
class PathsObservedAbsent:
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


@dataclass(frozen=True)
class PassCancelled:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class PassFailed:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class WorkerFailed:
    diagnostic: MediaIndexDiagnostic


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
    | PathsObservedAbsent
    | PassCompleted
    | PassIncomplete
    | PassCancelled
    | PassFailed
    | WorkerFailed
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
class PassOpened:
    """A pass began; observations it reports carry `as_of`."""

    as_of: int
    lifecycle: Lifecycle


@dataclass(frozen=True)
class StateChanged:
    lifecycle: Lifecycle


@dataclass(frozen=True)
class PassSucceeded:
    timestamp: str


@dataclass(frozen=True)
class ErrorsAbsorbed:
    """An error state stays and keeps the errors of a pass that did not succeed, up to ERROR_LIMIT."""

    errors: tuple[MediaIndexDiagnostic, ...]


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
    | PassOpened
    | StateChanged
    | PassSucceeded
    | ErrorsAbsorbed
    | PathsProtected
    | MutationFailureMarked
    | ProtectionsForgotten
    | ReconciliationNeeded
)


def notifies_listeners(event: KnowledgeEvent) -> bool:
    """Listeners hear about content and lifecycle changes, but not about a pass start or an error absorbing a pass."""
    match event:
        case FilesLearned() | FilesUpdated() | FilesForgotten() | RevisionAdvanced() | StateChanged() | PassSucceeded():
            return True
        case PassOpened() | ErrorsAbsorbed() | PathsProtected() | MutationFailureMarked() | ProtectionsForgotten() | ReconciliationNeeded():
            return False


def state_name(lifecycle: Lifecycle) -> MediaIndexState:
    match lifecycle:
        case Scanning():
            return "scanning"
        case Reconciling():
            return "reconciling"
        case Ready():
            return "ready"
        case Degraded():
            return "degraded"
        case Failed():
            return "error"


def _errors(lifecycle: Lifecycle) -> tuple[MediaIndexDiagnostic, ...]:
    match lifecycle:
        case Scanning() | Reconciling() | Ready():
            return ()
        case Degraded(errors) | Failed(errors):
            return errors


def _verified(lifecycle: Lifecycle) -> bool:
    match lifecycle:
        case Reconciling() | Ready():
            return True
        case Scanning() | Degraded() | Failed():
            return False


def _prefix_bounds(keys: list[str], prefix: str) -> tuple[int, int]:
    """Index range of keys strictly below the relative directory prefix ('' means the whole root)."""
    if not prefix:
        return 0, len(keys)
    # '0' immediately follows '/' in code-point order, so this range holds exactly the "prefix/..." keys.
    return bisect.bisect_left(keys, prefix + "/"), bisect.bisect_left(keys, prefix + "0")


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
    lifecycle: Lifecycle = field(default_factory=Scanning)
    last_success: str | None = None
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
                return [PassOpened(self.epoch, self._lifecycle_at_pass_start())]
            case FilesObserved(records, as_of):
                return self._content(tuple(record for record in records if not self._protected(record.relative_path, as_of)), ())
            case PathsObservedAbsent(paths, as_of):
                if self._failed_after(as_of):
                    return []
                return self._content((), tuple(path for path in paths if not self._protected(path, as_of)))
            case PassCompleted(as_of, timestamp):
                return [] if self._failed_after(as_of) else [PassSucceeded(timestamp)]
            case PassIncomplete(as_of, diagnostics):
                return [] if self._failed_after(as_of) else [self._pass_not_succeeded(diagnostics)]
            case PassCancelled(diagnostic):
                return [self._pass_not_succeeded((diagnostic,))]
            case PassFailed(diagnostic) | WorkerFailed(diagnostic):
                return [StateChanged(Failed((diagnostic,)))]
            case AcknowledgeMutation(source, destination, record):
                return [PathsProtected((source, destination)), *self._content(() if record is None else (record,), (source,))]
            case MutationNotIndexed(source, destination, diagnostic):
                return [
                    PathsProtected((source, destination)),
                    MutationFailureMarked(),
                    StateChanged(Failed((diagnostic,))),
                    ReconciliationNeeded(),
                ]
            case ForgetProtections():
                return [ProtectionsForgotten()] if self.protections else []

    def _lifecycle_at_pass_start(self) -> Lifecycle:
        match self.lifecycle:
            case Failed():
                return self.lifecycle
            case Ready():
                return Reconciling()
            case Scanning() | Reconciling() | Degraded():
                return Scanning()

    def _pass_not_succeeded(self, diagnostics: tuple[MediaIndexDiagnostic, ...]) -> KnowledgeEvent:
        match self.lifecycle:
            case Failed():
                return ErrorsAbsorbed(diagnostics)
            case Scanning() | Reconciling() | Ready() | Degraded():
                return StateChanged(Degraded(diagnostics))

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
            case PassOpened(_, lifecycle) | StateChanged(lifecycle):
                self.lifecycle = lifecycle
            case PassSucceeded(timestamp):
                self.lifecycle = Ready()
                self.last_success = timestamp
                self.mutation_failure = 0
            case ErrorsAbsorbed(errors):
                self.lifecycle = Failed((*_errors(self.lifecycle), *errors)[:ERROR_LIMIT])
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

    def _account(self, record: FileMetadata, sign: Literal[1, -1]) -> None:
        """Add (sign 1) or subtract (sign -1) one record's contribution to its extension totals."""
        extension = extension_of(record.filename)
        totals = self.extensions.setdefault(extension, _ExtensionTotals())
        totals.files += sign
        totals.bytes += sign * record.size_bytes
        if totals.files == 0:
            del self.extensions[extension]

    # Queries; results are copies or immutable values.
    def paths(self, prefix: str = "") -> list[str]:
        start, end = _prefix_bounds(self.keys, prefix)
        return self.keys[start:end]

    def status(self) -> dict[str, object]:
        return {
            "root_id": self.root_id,
            "record_count": len(self.records),
            "revision": self.revision,
            "state": state_name(self.lifecycle),
            "verified": _verified(self.lifecycle),
            "last_successful_reconciliation_at": self.last_success,
            "errors": [asdict(error) for error in _errors(self.lifecycle)],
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
        """Call listener(root_id), outside the lock, after a root's records or lifecycle change."""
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
        """Snapshot of known relative paths, optionally only those below a directory prefix."""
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
