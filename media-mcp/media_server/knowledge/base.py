"""`KnowledgeBase` holds the knowledge of the media root behind one lock and serves queries to any thread."""

from __future__ import annotations

import threading
from collections.abc import Callable

from media_server.knowledge import commands, events
from media_server.knowledge.root import DirectoryKnowledge, RootKnowledge, prefix_bounds
from media_server.knowledge.states import RootState
from media_server.media_index import FileMetadata, summarize_extensions


class KnowledgeBase:
    """The knowledge of the media root. Changed only by the coordinator thread through `handle`; queried from any thread."""

    def __init__(self) -> None:
        self._root = RootKnowledge()
        self._lock = threading.Lock()
        self._listeners: list[Callable[[events.IndexChange], None]] = []

    def subscribe(self, listener: Callable[[events.IndexChange], None]) -> None:
        """Tell listener, outside the lock, what happened after the root's records change or a full pass ends."""
        self._listeners.append(listener)

    def handle(self, command: commands.KnowledgeCommand) -> list[events.KnowledgeEvent]:
        with self._lock:
            discovering = not self._root.full_pass_ended
            outcomes = self._root.handle(command)
        change = events.index_change(command, outcomes, discovering)
        if change is not None:
            for listener in self._listeners:
                listener(change)
        return outcomes

    def paths(self, prefix: str = "") -> list[str]:
        """Snapshot of known relative file paths, optionally only those below a directory prefix."""
        with self._lock:
            return self._root.paths(prefix)

    def snapshot_paths(self) -> tuple[int, list[str]]:
        """The revision and the sorted known paths, taken together."""
        with self._lock:
            return self._root.revision, list(self._root.keys)

    def record(self, path: str) -> FileMetadata | None:
        """Known record at a relative path, or None; internal accessor, not exposed as a tool."""
        with self._lock:
            return self._root.records.get(path)

    def has_descendants(self, prefix: str) -> bool:
        with self._lock:
            start, end = prefix_bounds(self._root.keys, prefix)
            return start < end

    def directory_paths(self) -> list[str]:
        """Known directories, sorted so that every parent comes before its children."""
        with self._lock:
            return sorted(self._root.directories)

    def directory(self, path: str) -> DirectoryKnowledge | None:
        """What is known about a directory, or None when it is not known."""
        with self._lock:
            return self._root.directories.get(path)

    def full_pass_ended(self) -> bool:
        """Whether a full pass of the root has ended with an outcome in this process."""
        with self._lock:
            return self._root.full_pass_ended

    def light_pass_allowed(self) -> bool:
        with self._lock:
            return self._root.light_pass_allowed()

    def state(self) -> RootState:
        with self._lock:
            return self._root.state

    def status(self) -> dict[str, object]:
        with self._lock:
            return self._root.status()

    def totals(self) -> tuple[int, int]:
        """Number and total size in bytes of the indexed files."""
        with self._lock:
            extensions = self._root.extension_totals()
        return sum(files for _, files, _ in extensions), sum(size for _, _, size in extensions)

    def stats(self) -> dict[str, object]:
        """Status fields plus collection statistics; the lock is held only to copy per-extension totals."""
        with self._lock:
            status = self._root.status()
            extensions = self._root.extension_totals()
        return {**status, **summarize_extensions(extensions)}
