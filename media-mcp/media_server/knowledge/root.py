"""`RootKnowledge`, the aggregate of one root: it performs no I/O, reads no clock and starts no threads. It receives
messages and answers with the knowledge events they cause; `_decide()` chooses the events from the current state and
`_evolve()`, the only code that changes state, applies them."""

from __future__ import annotations

import bisect
from dataclasses import asdict, dataclass, field
from typing import Literal

from media_server.knowledge.events import (
    DirectoriesForgotten,
    DirectoriesRecorded,
    ErrorsAbsorbed,
    FilesForgotten,
    FilesLearned,
    FilesUpdated,
    FullPassEnded,
    KnowledgeEvent,
    LightDiagnosticsNoted,
    LightPassClosed,
    LightPassOpened,
    MutationFailureMarked,
    PassOpened,
    PassSucceeded,
    PathsProtected,
    ProtectionsForgotten,
    ReconciliationNeeded,
    RevisionAdvanced,
    StateChanged,
    UnknownDirectoriesFound,
)
from media_server.knowledge.messages import (
    AcknowledgeMutation,
    DirectoriesObserved,
    DirectoriesObservedAbsent,
    DirectoryListed,
    DirectoryUnobservable,
    FilesObserved,
    ForgetProtections,
    KnowledgeMessage,
    LightPassEnded,
    LightPassStarted,
    MutationNotIndexed,
    PassCancelled,
    PassCompleted,
    PassFailed,
    PassIncomplete,
    PassStarted,
    PathsObservedAbsent,
    SubtreeWalked,
    WorkerFailed,
)
from media_server.knowledge.states import ERROR_LIMIT, Degraded, Error, Ready, Reconciling, RootState, Scanning, state_errors, state_json
from media_server.media_index import DirectoryListing, DirectoryMetadata, ExcludedDirectory, FileMetadata, MediaIndexDiagnostic
from media_server.media_kinds import extension_of


@dataclass(frozen=True)
class DirectoryKnowledge:
    """A known directory: its modification time when it was last listed, and whether a marker excludes it."""

    modified_at_ns: int
    excluded: bool


def prefix_bounds(keys: list[str], prefix: str) -> tuple[int, int]:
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
        start, end = prefix_bounds(self.keys, directory)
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
                self.state = Error((*state_errors(self.state), *errors)[:ERROR_LIMIT])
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
            "errors": [asdict(error) for error in (*state_errors(self.state), *self.light_errors)],
        }

    def extension_totals(self) -> list[tuple[str, int, int]]:
        return [(extension, totals.files, totals.bytes) for extension, totals in self.extensions.items()]
