"""The state of a root's knowledge: one class per state, each carrying only what is valid in it."""

from __future__ import annotations

from dataclasses import dataclass

from media_server.media_index import MediaIndexDiagnostic, MediaIndexState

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


def state_errors(state: RootState) -> tuple[MediaIndexDiagnostic, ...]:
    match state:
        case Scanning() | Reconciling() | Ready():
            return ()
        case Degraded(_, errors) | Error(errors):
            return errors
