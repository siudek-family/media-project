"""Commands a root's knowledge receives, including reports of filesystem observations."""

from __future__ import annotations

from dataclasses import dataclass

from media_server.media_index import DirectoryListing, DirectoryMetadata, ExcludedDirectory, FileMetadata, MediaIndexDiagnostic


# Reports carry `as_of` where the pass's opening token is available and relevant to the command.
@dataclass(frozen=True)
class ReportPassStarted:
    """A full pass begins."""


@dataclass(frozen=True)
class ReportFilesObserved:
    records: tuple[FileMetadata, ...]
    as_of: int


@dataclass(frozen=True)
class ReportDirectoriesObserved:
    directories: tuple[DirectoryMetadata, ...]
    as_of: int


@dataclass(frozen=True)
class ReportPathsObservedAbsent:
    """Known files a complete full pass did not see."""

    paths: tuple[str, ...]
    as_of: int


@dataclass(frozen=True)
class ReportDirectoriesObservedAbsent:
    """Known directories a complete full pass did not see."""

    paths: tuple[str, ...]
    as_of: int


@dataclass(frozen=True)
class ReportPassCompleted:
    as_of: int
    timestamp: str


@dataclass(frozen=True)
class ReportPassIncomplete:
    as_of: int
    diagnostics: tuple[MediaIndexDiagnostic, ...]
    timestamp: str


@dataclass(frozen=True)
class ReportPassCancelled:
    diagnostic: MediaIndexDiagnostic
    timestamp: str


@dataclass(frozen=True)
class ReportPassFailed:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class ReportWorkerFailed:
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class ReportLightPassStarted:
    """A light pass begins."""


@dataclass(frozen=True)
class ReportDirectoryListed:
    """A light pass listed a known directory whose time changed."""

    listing: DirectoryListing | ExcludedDirectory
    as_of: int


@dataclass(frozen=True)
class ReportDirectoryUnobservable:
    """A light pass could not check or list a known directory."""

    diagnostic: MediaIndexDiagnostic
    as_of: int


@dataclass(frozen=True)
class ReportSubtreeWalked:
    """A light pass walked a newly found directory; what it saw was already reported as observations."""

    path: str
    seen_files: frozenset[str]
    seen_directories: frozenset[str]
    diagnostics: tuple[MediaIndexDiagnostic, ...]
    as_of: int


@dataclass(frozen=True)
class ReportLightPassEnded:
    as_of: int
    timestamp: str


@dataclass(frozen=True)
class AcknowledgeMutation:
    """A rename or move succeeded on the filesystem; `record` is the observed destination, absent when it is not eligible."""

    source: str
    destination: str
    record: FileMetadata | None


@dataclass(frozen=True)
class ReportMutationNotIndexed:
    """A rename or move succeeded on the filesystem, but its destination could not be observed."""

    source: str
    destination: str
    diagnostic: MediaIndexDiagnostic


@dataclass(frozen=True)
class ForgetProtections:
    """The root's pass has ended, however it ended: no older observation is in flight any more."""


type KnowledgeCommand = (
    ReportPassStarted
    | ReportFilesObserved
    | ReportDirectoriesObserved
    | ReportPathsObservedAbsent
    | ReportDirectoriesObservedAbsent
    | ReportPassCompleted
    | ReportPassIncomplete
    | ReportPassCancelled
    | ReportPassFailed
    | ReportWorkerFailed
    | ReportLightPassStarted
    | ReportDirectoryListed
    | ReportDirectoryUnobservable
    | ReportSubtreeWalked
    | ReportLightPassEnded
    | AcknowledgeMutation
    | ReportMutationNotIndexed
    | ForgetProtections
)
