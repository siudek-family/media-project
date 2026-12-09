"""`KnowledgeBase` holds the knowledge of every root behind one lock and serves queries to any thread."""

from __future__ import annotations

import threading
from collections.abc import Callable

from media_server.errors import MediaConfigurationError
from media_server.knowledge.events import KnowledgeEvent, notifies_listeners
from media_server.knowledge.messages import KnowledgeMessage
from media_server.knowledge.root import DirectoryKnowledge, RootKnowledge, prefix_bounds
from media_server.knowledge.states import RootState
from media_server.media_index import FileMetadata, summarize_extensions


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
            start, end = prefix_bounds(self._root(root_id).keys, prefix)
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
