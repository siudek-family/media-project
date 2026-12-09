"""Messages a root's knowledge receives: facts observed by the reconciler and commands."""

from __future__ import annotations

from dataclasses import dataclass

from media_server.media_index import DirectoryListing, DirectoryMetadata, ExcludedDirectory, FileMetadata, MediaIndexDiagnostic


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
