"""Memory-only media index: coherent per-root snapshots served to MCP tools."""

from __future__ import annotations

import bisect
import threading
from dataclasses import asdict, dataclass, field
from typing import Literal

from media_server.errors import MediaConfigurationError


@dataclass(frozen=True)
class IndexConfiguration:
    reconcile_interval_seconds: float = 60


@dataclass(frozen=True)
class FileMetadata:
    filename: str
    relative_path: str
    size_bytes: int
    modified_at: str


@dataclass(frozen=True)
class IndexDiagnostic:
    root_id: str
    relative_path: str
    code: str
    message: str


IndexState = Literal["scanning", "ready", "degraded", "error"]


@dataclass
class RootView:
    records: dict[str, FileMetadata] = field(default_factory=dict)
    keys: list[str] = field(default_factory=list)
    revision: int = 0
    state: IndexState = "scanning"
    verified: bool = False
    last_success: str | None = None
    errors: tuple[IndexDiagnostic, ...] = ()
    notifications: bool = False
    notification_error: IndexDiagnostic | None = None


def _prefix_bounds(keys: list[str], prefix: str) -> tuple[int, int]:
    """Index range of keys strictly below the relative directory prefix ('' means the whole root)."""
    if not prefix:
        return 0, len(keys)
    # '0' immediately follows '/' in code-point order, so this range holds exactly the "prefix/..." keys.
    return bisect.bisect_left(keys, prefix + "/"), bisect.bisect_left(keys, prefix + "0")


class IndexView:
    """Written by the index worker only; read concurrently by MCP tools under a short lock."""

    def __init__(self, root_ids: list[str]) -> None:
        self._roots = {root_id: RootView() for root_id in root_ids}
        self._lock = threading.Lock()

    def _root(self, root_id: str) -> RootView:
        if root_id not in self._roots:
            raise MediaConfigurationError(f"Unknown media root: {root_id}")
        return self._roots[root_id]

    def publish(self, root_id: str, records: tuple[FileMetadata, ...] = (), removed: tuple[str, ...] = ()) -> None:
        with self._lock:
            root = self._root(root_id)
            changed = False
            for path in removed:
                if path in root.records:
                    del root.records[path]
                    root.keys.pop(bisect.bisect_left(root.keys, path))
                    changed = True
            for record in records:
                path = record.relative_path
                if root.records.get(path) != record:
                    if path not in root.records:
                        bisect.insort(root.keys, path)
                    root.records[path] = record
                    changed = True
            if changed:
                root.revision += 1

    def paths(self, root_id: str, prefix: str = "") -> list[str]:
        """Snapshot of indexed relative paths, optionally only those below a directory prefix."""
        with self._lock:
            keys = self._root(root_id).keys
            start, end = _prefix_bounds(keys, prefix)
            return keys[start:end]

    def has_descendants(self, root_id: str, prefix: str) -> bool:
        with self._lock:
            start, end = _prefix_bounds(self._root(root_id).keys, prefix)
            return start < end

    def activity(self, root_id: str, state: IndexState, verified: bool = False,
                 errors: tuple[IndexDiagnostic, ...] = (), timestamp: str | None = None) -> None:
        with self._lock:
            root = self._root(root_id)
            if root.state == "error" and state in ("scanning", "degraded"):
                root.verified = False
                root.errors = (root.errors + errors)[:101]
                return
            root.state, root.verified, root.errors = state, verified, errors
            if timestamp is not None:
                root.last_success = timestamp

    def notifications(self, root_id: str, active: bool, error: IndexDiagnostic | None = None) -> None:
        with self._lock:
            root = self._root(root_id)
            root.notifications, root.notification_error = active, error

    def notifications_active(self, root_id: str) -> bool:
        with self._lock:
            return self._root(root_id).notifications

    @staticmethod
    def _status(root_id: str, root: RootView) -> dict[str, object]:
        errors = root.errors if root.notification_error is None else (*root.errors, root.notification_error)
        return {
            "root_id": root_id, "record_count": len(root.records), "revision": root.revision, "state": root.state,
            "verified": root.verified, "live_notifications": root.notifications,
            "last_successful_reconciliation_at": root.last_success,
            "errors": [asdict(error) for error in errors],
        }

    def status(self, root_id: str) -> dict[str, object]:
        with self._lock:
            return self._status(root_id, self._root(root_id))

    def page(self, root_id: str, offset: int = 0, limit: int = 100) -> dict[str, object]:
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise MediaConfigurationError("Index offset must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise MediaConfigurationError("Index limit must be an integer from 1 through 1000.")
        with self._lock:
            root = self._root(root_id)
            return {
                **self._status(root_id, root), "offset": offset, "limit": limit, "total_count": len(root.records),
                "records": [asdict(root.records[path]) for path in root.keys[offset:offset + limit]],
            }
