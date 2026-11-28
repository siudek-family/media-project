"""Worker-owned durable metadata and coherent, memory-only index snapshots."""

from __future__ import annotations

import bisect
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.paths import reject_link_components


class IndexStorageError(Exception):
    """Persistent state cannot be safely opened or maintained."""


@dataclass(frozen=True)
class IndexConfiguration:
    database_path: Path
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


@dataclass(frozen=True)
class IndexDelta:
    records: tuple[FileMetadata, ...] = ()
    removed: tuple[str, ...] = ()
    revision: int = 0


class IndexStorage:
    """All connections and transactions belong to the creating worker thread."""

    def __init__(self, database: Path, roots: dict[str, Path], timeout: float = 0.25) -> None:
        self._owner: sqlite3.Connection | None = None
        self._connection: sqlite3.Connection | None = None
        try:
            for suffix in ["", ".owner", ".owner-journal", "-journal", "-wal", "-shm"]:
                reject_link_components(Path(str(database) + suffix))
            database.parent.mkdir(parents=True, exist_ok=True)
            reject_link_components(database)
            # This independent SQLite transaction stays locked across main-database commits.
            self._owner = sqlite3.connect(str(database) + ".owner", timeout=timeout)
            self._owner.execute("BEGIN EXCLUSIVE")
            self._connection = sqlite3.connect(database, timeout=timeout)
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._initialize()
            self._bind_roots(roots)
        except (sqlite3.Error, OSError, InvalidMediaPath, IndexStorageError) as error:
            self.close()
            raise IndexStorageError(f"Cannot open media index: {error}") from error

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise IndexStorageError("Media index storage is closed.")
        return self._connection

    def _initialize(self) -> None:
        connection = self.connection
        if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise IndexStorageError("Media index is corrupt; operator recovery is required.")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise IndexStorageError(f"Unsupported media index schema version: {version}")
        if version == 0:
            if connection.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone():
                raise IndexStorageError("Unrecognized media index schema; refusing to reset it.")
            with connection:
                connection.execute("BEGIN")
                connection.execute(
                    "CREATE TABLE roots (root_id TEXT PRIMARY KEY, directory TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,"
                    " generation INTEGER NOT NULL DEFAULT 0, last_success TEXT)"
                )
                connection.execute(
                    "CREATE TABLE records (root_id TEXT NOT NULL REFERENCES roots(root_id) ON DELETE CASCADE,"
                    " relative_path TEXT NOT NULL, filename TEXT NOT NULL, size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),"
                    " modified_at TEXT NOT NULL, generation INTEGER NOT NULL, PRIMARY KEY(root_id, relative_path))"
                )
                connection.execute("PRAGMA user_version = 1")
        connection.execute("SELECT root_id, directory, revision, generation, last_success FROM roots LIMIT 0")
        connection.execute("SELECT root_id, relative_path, filename, size_bytes, modified_at, generation FROM records LIMIT 0")

    def _bind_roots(self, roots: dict[str, Path]) -> None:
        with self.connection:
            for root_id, directory in self.connection.execute("SELECT root_id, directory FROM roots").fetchall():
                if root_id not in roots or directory != str(roots[root_id]):
                    self.connection.execute("DELETE FROM roots WHERE root_id = ?", (root_id,))
            for root_id, directory in roots.items():
                self.connection.execute("INSERT OR IGNORE INTO roots(root_id, directory) VALUES (?, ?)", (root_id, str(directory)))

    def root_state(self, root_id: str) -> tuple[int, str | None]:
        revision, timestamp = self.connection.execute("SELECT revision, last_success FROM roots WHERE root_id = ?", (root_id,)).fetchone()
        return revision, timestamp

    def load_batch(self, root_id: str, after: str, limit: int) -> tuple[FileMetadata, ...]:
        rows = self.connection.execute(
            "SELECT filename, relative_path, size_bytes, modified_at FROM records"
            " WHERE root_id = ? AND relative_path > ? ORDER BY relative_path LIMIT ?", (root_id, after, limit),
        ).fetchall()
        records = tuple(FileMetadata(*row) for row in rows)
        for record in records:
            if (
                not isinstance(record.filename, str) or not isinstance(record.relative_path, str)
                or not isinstance(record.size_bytes, int) or record.size_bytes < 0 or not isinstance(record.modified_at, str)
                or record.relative_path in ("", ".") or Path(record.relative_path).is_absolute() or ".." in Path(record.relative_path).parts
                or record.filename != Path(record.relative_path).name
            ):
                raise IndexStorageError("Invalid persisted file metadata; operator recovery is required.")
        return records

    def begin_pass(self, root_id: str) -> int:
        with self.connection:
            self.connection.execute("UPDATE roots SET generation = generation + 1 WHERE root_id = ?", (root_id,))
        return self.connection.execute("SELECT generation FROM roots WHERE root_id = ?", (root_id,)).fetchone()[0]

    def apply(self, root_id: str, records: tuple[FileMetadata, ...] = (), removed: tuple[str, ...] = (),
              generation: int = 0, minimum_revision: int = 0) -> IndexDelta:
        changed: list[FileMetadata] = []
        deleted: list[str] = []
        with self.connection:
            for path in removed:
                cursor = self.connection.execute("DELETE FROM records WHERE root_id = ? AND relative_path = ?", (root_id, path))
                if cursor.rowcount:
                    deleted.append(path)
            for record in records:
                old = self.connection.execute(
                    "SELECT filename, relative_path, size_bytes, modified_at FROM records WHERE root_id = ? AND relative_path = ?",
                    (root_id, record.relative_path),
                ).fetchone()
                if old != (record.filename, record.relative_path, record.size_bytes, record.modified_at):
                    changed.append(record)
                self.connection.execute(
                    "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(root_id, relative_path) DO UPDATE SET"
                    " filename=excluded.filename, size_bytes=excluded.size_bytes,"
                    " modified_at=excluded.modified_at, generation=excluded.generation",
                    (root_id, record.relative_path, record.filename, record.size_bytes, record.modified_at, generation),
                )
            if changed or deleted:
                self.connection.execute(
                    "UPDATE roots SET revision = MAX(revision + 1, ?) WHERE root_id = ?", (minimum_revision, root_id),
                )
            revision = self.root_state(root_id)[0]
        return IndexDelta(tuple(changed), tuple(deleted), revision)

    def unseen_batch(self, root_id: str, generation: int, after: str, limit: int) -> tuple[str, ...]:
        return tuple(row[0] for row in self.connection.execute(
            "SELECT relative_path FROM records WHERE root_id = ? AND generation != ? AND relative_path > ?"
            " ORDER BY relative_path LIMIT ?", (root_id, generation, after, limit),
        ).fetchall())

    def finish_pass(self, root_id: str, timestamp: str) -> None:
        with self.connection:
            self.connection.execute("UPDATE roots SET last_success = ? WHERE root_id = ?", (timestamp, root_id))

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._owner is not None:
            self._owner.close()
            self._owner = None


IndexState = Literal["loading", "scanning", "ready", "degraded", "error"]


@dataclass
class RootView:
    records: dict[str, FileMetadata] = field(default_factory=dict)
    keys: list[str] = field(default_factory=list)
    revision: int = 0
    state: IndexState = "loading"
    verified: bool = False
    last_success: str | None = None
    errors: tuple[IndexDiagnostic, ...] = ()


class IndexView:
    def __init__(self, root_ids: list[str]) -> None:
        self._roots = {root_id: RootView() for root_id in root_ids}
        self._lock = threading.Lock()

    def _root(self, root_id: str) -> RootView:
        if root_id not in self._roots:
            raise MediaConfigurationError(f"Unknown media root: {root_id}")
        return self._roots[root_id]

    def restore_status(self, root_id: str, revision: int, timestamp: str | None) -> None:
        with self._lock:
            root = self._root(root_id)
            root.revision = revision
            root.last_success = timestamp

    def publish(self, root_id: str, delta: IndexDelta) -> None:
        with self._lock:
            root = self._root(root_id)
            changed = False
            for path in delta.removed:
                if path in root.records:
                    del root.records[path]
                    root.keys.pop(bisect.bisect_left(root.keys, path))
                    changed = True
            for record in delta.records:
                path = record.relative_path
                if root.records.get(path) != record:
                    if path not in root.records:
                        bisect.insort(root.keys, path)
                    root.records[path] = record
                    changed = True
            if changed:
                root.revision = max(root.revision + 1, delta.revision)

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

    @staticmethod
    def _status(root_id: str, root: RootView) -> dict[str, object]:
        return {
            "root_id": root_id, "record_count": len(root.records), "revision": root.revision, "state": root.state,
            "verified": root.verified, "last_successful_reconciliation_at": root.last_success,
            "errors": [asdict(error) for error in root.errors],
        }

    def status(self, root_id: str) -> dict[str, object]:
        with self._lock:
            return self._status(root_id, self._root(root_id))

    def next_revision(self, root_id: str) -> int:
        with self._lock:
            return self._root(root_id).revision + 1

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
