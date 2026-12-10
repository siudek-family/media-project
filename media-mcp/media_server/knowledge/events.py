"""Knowledge events: what a command caused, applied to a root's knowledge and heard by listeners."""

from __future__ import annotations

from dataclasses import dataclass

from media_server.knowledge.states import RootState
from media_server.media_index import DirectoryMetadata, FileMetadata, MediaIndexDiagnostic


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
    """Subdirectories a light pass listing found that the root does not know yet; the coordinator walks them."""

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
