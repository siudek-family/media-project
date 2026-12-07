"""Memory-only media index: coherent per-root snapshots served to MCP tools."""

from __future__ import annotations

import bisect
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

from media_server.errors import MediaConfigurationError
from media_server.media_kinds import MEDIA_KINDS, extension_of, kind_of

EXTENSION_LIMIT = 50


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


IndexState = Literal["scanning", "reconciling", "ready", "degraded", "error"]


@dataclass
class ExtensionTotals:
    files: int = 0
    bytes: int = 0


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
    extensions: dict[str, ExtensionTotals] = field(default_factory=dict)


def _prefix_bounds(keys: list[str], prefix: str) -> tuple[int, int]:
    """Index range of keys strictly below the relative directory prefix ('' means the whole root)."""
    if not prefix:
        return 0, len(keys)
    # '0' immediately follows '/' in code-point order, so this range holds exactly the "prefix/..." keys.
    return bisect.bisect_left(keys, prefix + "/"), bisect.bisect_left(keys, prefix + "0")


def _account(root: RootView, record: FileMetadata, sign: Literal[1, -1]) -> None:
    """Add (sign 1) or subtract (sign -1) one record's contribution to its extension totals."""
    extension = extension_of(record.filename)
    totals = root.extensions.setdefault(extension, ExtensionTotals())
    totals.files += sign
    totals.bytes += sign * record.size_bytes
    if totals.files == 0:
        del root.extensions[extension]


def _summarize(extensions: list[tuple[str, int, int]]) -> dict[str, object]:
    """Statistics from (extension, files, bytes) totals; the per-extension list is capped at EXTENSION_LIMIT entries."""
    by_kind = {kind: {"files": 0, "bytes": 0} for kind in MEDIA_KINDS}
    for extension, files, size in extensions:
        kind = by_kind[kind_of(extension)]
        kind["files"] += files
        kind["bytes"] += size
    ordered = sorted(extensions, key=lambda item: (-item[1], item[0]))
    rest = ordered[EXTENSION_LIMIT:]
    return {
        "total": {"files": sum(item[1] for item in extensions), "bytes": sum(item[2] for item in extensions)},
        "media": {
            "files": sum(by_kind[kind]["files"] for kind in MEDIA_KINDS if kind != "other"),
            "bytes": sum(by_kind[kind]["bytes"] for kind in MEDIA_KINDS if kind != "other"),
        },
        "by_kind": by_kind,
        "by_extension": [
            {"extension": extension, "kind": kind_of(extension), "files": files, "bytes": size}
            for extension, files, size in ordered[:EXTENSION_LIMIT]
        ],
        "other_extensions": {"extensions": len(rest), "files": sum(item[1] for item in rest), "bytes": sum(item[2] for item in rest)},
    }


class IndexView:
    """Written by the index worker only; read concurrently by MCP tools under a short lock."""

    def __init__(self, root_ids: list[str]) -> None:
        self._roots = {root_id: RootView() for root_id in root_ids}
        self._lock = threading.Lock()
        self._listeners: list[Callable[[str], None]] = []

    def subscribe(self, listener: Callable[[str], None]) -> None:
        """Call listener(root_id), outside the view lock, after a root's records or activity change."""
        self._listeners.append(listener)

    def _changed(self, root_id: str) -> None:
        for listener in self._listeners:
            listener(root_id)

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
                    _account(root, root.records.pop(path), -1)
                    root.keys.pop(bisect.bisect_left(root.keys, path))
                    changed = True
            for record in records:
                path = record.relative_path
                old = root.records.get(path)
                if old != record:
                    if old is None:
                        bisect.insort(root.keys, path)
                    else:
                        _account(root, old, -1)
                    _account(root, record, 1)
                    root.records[path] = record
                    changed = True
            if changed:
                root.revision += 1
        if changed:
            self._changed(root_id)

    def paths(self, root_id: str, prefix: str = "") -> list[str]:
        """Snapshot of indexed relative paths, optionally only those below a directory prefix."""
        with self._lock:
            keys = self._root(root_id).keys
            start, end = _prefix_bounds(keys, prefix)
            return keys[start:end]

    def snapshot_paths(self, root_id: str) -> tuple[int, list[str]]:
        """The revision and the sorted indexed paths of a root, taken together."""
        with self._lock:
            root = self._root(root_id)
            return root.revision, list(root.keys)

    def record(self, root_id: str, path: str) -> FileMetadata | None:
        """Indexed record at a relative path, or None; internal accessor, not exposed as a tool."""
        with self._lock:
            return self._root(root_id).records.get(path)

    def has_descendants(self, root_id: str, prefix: str) -> bool:
        with self._lock:
            start, end = _prefix_bounds(self._root(root_id).keys, prefix)
            return start < end

    def activity(
        self,
        root_id: str,
        state: IndexState,
        verified: bool = False,
        errors: tuple[IndexDiagnostic, ...] = (),
        timestamp: str | None = None,
    ) -> None:
        with self._lock:
            root = self._root(root_id)
            if root.state == "error" and state in ("scanning", "degraded"):
                root.verified = False
                root.errors = (root.errors + errors)[:101]
                return
            root.state, root.verified, root.errors = state, verified, errors
            if timestamp is not None:
                root.last_success = timestamp
        self._changed(root_id)

    def begin_pass(self, root_id: str) -> None:
        """Mark the start of a full pass: a verified ready root keeps its verification while it is reconciled."""
        with self._lock:
            root = self._root(root_id)
            if root.state == "error":
                root.verified = False
            elif root.state == "ready" and root.verified:
                root.state = "reconciling"
            else:
                root.state, root.verified, root.errors = "scanning", False, ()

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
            "root_id": root_id,
            "record_count": len(root.records),
            "revision": root.revision,
            "state": root.state,
            "verified": root.verified,
            "live_notifications": root.notifications,
            "last_successful_reconciliation_at": root.last_success,
            "errors": [asdict(error) for error in errors],
        }

    def status(self, root_id: str) -> dict[str, object]:
        with self._lock:
            return self._status(root_id, self._root(root_id))

    def stats(self, root_id: str) -> dict[str, object]:
        """Status fields plus collection statistics; the lock is held only to copy per-extension totals."""
        with self._lock:
            root = self._root(root_id)
            status = self._status(root_id, root)
            extensions = [(extension, totals.files, totals.bytes) for extension, totals in root.extensions.items()]
        return {**status, **_summarize(extensions)}
