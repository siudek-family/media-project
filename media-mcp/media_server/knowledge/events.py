"""Knowledge events: what a command caused, applied to a root's knowledge and heard by listeners."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from media_server.knowledge.commands import KnowledgeCommand, ReportFilesObserved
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


type Effect = Literal["content", "pass_end", "state", "none"]


def effect(event: KnowledgeEvent) -> Effect:
    """What an event means to listeners. They do not hear about pass starts, light pass bookkeeping or, after discovery,
    an error absorbing a pass."""
    match event:
        case FilesLearned() | FilesUpdated() | FilesForgotten() | RevisionAdvanced():
            return "content"
        case FullPassEnded():
            return "pass_end"
        case StateChanged() | PassSucceeded():
            return "state"
        case (
            DirectoriesRecorded()
            | DirectoriesForgotten()
            | UnknownDirectoriesFound()
            | PassOpened()
            | LightPassOpened()
            | ErrorsAbsorbed()
            | LightDiagnosticsNoted()
            | LightPassClosed()
            | PathsProtected()
            | MutationFailureMarked()
            | ProtectionsForgotten()
            | ReconciliationNeeded()
        ):
            return "none"


# What listeners of the knowledge are told: one member per command that concerns them. Discovery is the first full pass in
# this process, until it ends with any outcome.
@dataclass(frozen=True)
class FilesDiscovered:
    """Discovery observed new or changed files."""


@dataclass(frozen=True)
class DiscoveryEnded:
    """The first full pass ended, with any outcome."""


@dataclass(frozen=True)
class ContentChanged:
    """Records changed in any other way: by a mutation, a light pass, a later full pass, or a removal."""


@dataclass(frozen=True)
class StatusChanged:
    """The state changed but no record did, for example when a later full pass ended."""


type IndexChange = FilesDiscovered | DiscoveryEnded | ContentChanged | StatusChanged


def index_change(command: KnowledgeCommand, outcomes: Sequence[KnowledgeEvent], discovering: bool) -> IndexChange | None:
    """What a command means to listeners, or None when it does not concern them; `discovering` as it was before the command."""
    effects = {effect(event) for event in outcomes}
    if discovering and "pass_end" in effects:
        return DiscoveryEnded()
    if "content" in effects:
        return FilesDiscovered() if discovering and isinstance(command, ReportFilesObserved) else ContentChanged()
    return StatusChanged() if "state" in effects else None
