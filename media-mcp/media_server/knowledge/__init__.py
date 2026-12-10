"""The media root's knowledge and the rules for changing it.

`RootKnowledge` (`root`) performs no I/O, reads no clock and starts no threads. It decides which `events` follow from
`commands` and changes its state only by applying those events. `KnowledgeBase` (`base`) serializes writes and serves
read-only queries to any thread.
"""

from media_server.knowledge import commands, events
from media_server.knowledge.base import KnowledgeBase
from media_server.knowledge.root import DirectoryKnowledge, RootKnowledge, prefix_bounds
from media_server.knowledge.states import (
    ERROR_LIMIT,
    Degraded,
    Error,
    Ready,
    Reconciling,
    RootState,
    Scanning,
    state_errors,
    state_json,
    state_name,
)

__all__ = [
    "Degraded",
    "DirectoryKnowledge",
    "ERROR_LIMIT",
    "Error",
    "KnowledgeBase",
    "Ready",
    "Reconciling",
    "RootKnowledge",
    "RootState",
    "Scanning",
    "commands",
    "events",
    "prefix_bounds",
    "state_errors",
    "state_json",
    "state_name",
]
