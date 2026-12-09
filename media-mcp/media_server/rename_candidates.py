"""Rename candidate lists kept beside the index: capture date reads with safety checks and a cache (design D5, D6),
and the worker that recomputes the lists after index changes (design D1, D8)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from media_server.errors import MediaAccessError
from media_server.exiftool import ExiftoolFailed, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.knowledge import KnowledgeBase
from media_server.media_index import FileMetadata
from media_server.normalization import (
    Candidate,
    CandidateLists,
    CaptureDate,
    FolderNames,
    LocalTimeCamera,
    Misplaced,
    build_lists,
    capture_date,
    find_format_fixes,
)

logger = logging.getLogger(__name__)


class TagReader(Protocol):
    def read_tags(self, paths: Sequence[Path]) -> dict[Path, dict[str, object]]: ...


type CacheKey = tuple[str, str]
type CacheEntry = tuple[int, str, CaptureDate | None]


class CaptureDateReader:
    """Looks up capture dates for candidates, reading only files whose size or mtime changed since the last read."""

    def __init__(
        self, service: MediaFileService, reader: TagReader, zone: ZoneInfo, local_cameras: frozenset[LocalTimeCamera] = frozenset()
    ) -> None:
        self.service = service
        self.reader = reader
        self.zone = zone
        self.local_cameras = local_cameras
        self._cache: dict[CacheKey, CacheEntry] = {}
        self._lock = threading.Lock()

    def lookup(self, root_id: str, batch: Sequence[Candidate], records: Mapping[str, FileMetadata]) -> dict[str, CaptureDate | None]:
        """Capture dates per relative path; unsafe, unreadable or failed files map to None and are not cached."""
        result: dict[str, CaptureDate | None] = {}
        to_read: dict[Path, tuple[str, FileMetadata]] = {}
        for item in batch:
            record = records.get(item.relative_path)
            result[item.relative_path] = None
            if record is None:
                continue
            with self._lock:
                cached = self._cache.get((root_id, item.relative_path))
            if cached is not None and cached[:2] == (record.size_bytes, record.modified_at):
                result[item.relative_path] = cached[2]
                continue
            try:
                to_read[self.service.metadata_read_path(root_id, item.relative_path)] = (item.relative_path, record)
            except (OSError, MediaAccessError) as error:
                logger.info("Skipping metadata of %s/%s: %s", root_id, item.relative_path, error)
        if not to_read:
            return result
        try:
            tags = self.reader.read_tags(list(to_read))
        except ExiftoolFailed as error:
            logger.warning("Metadata read for %d files in %s failed: %s", len(to_read), root_id, error)
            return result
        with self._lock:
            for path, (relative_path, record) in to_read.items():
                date = capture_date(tags[path], self.zone, self.local_cameras) if path in tags else None
                result[relative_path] = date
                if path in tags:
                    self._cache[(root_id, relative_path)] = (record.size_bytes, record.modified_at, date)
        return result

    def capture_date_of(self, root_id: str, relative_path: str) -> CaptureDate | None:
        """The capture date of one live file for the rename check (design D5): from the cache when size and modification
        time are unchanged, otherwise read now. Raises the path, exiftool unavailable or exiftool failed errors."""
        record = FileMetadata(**self.service.get_file_info(root_id, relative_path))
        with self._lock:
            cached = self._cache.get((root_id, record.relative_path))
        if cached is not None and cached[:2] == (record.size_bytes, record.modified_at):
            return cached[2]
        path = self.service.metadata_read_path(root_id, record.relative_path)
        tags = self.reader.read_tags([path])
        if path not in tags:
            return None
        date = capture_date(tags[path], self.zone, self.local_cameras)
        with self._lock:
            self._cache[(root_id, record.relative_path)] = (record.size_bytes, record.modified_at, date)
        return date

    def purge(self, root_id: str, indexed: Collection[str]) -> None:
        """Drop cached entries of a root whose paths are no longer indexed."""
        with self._lock:
            for key in [key for key in self._cache if key[0] == root_id and key[1] not in indexed]:
                del self._cache[key]

    def cached(self, root_id: str, relative_path: str) -> bool:
        with self._lock:
            return (root_id, relative_path) in self._cache


CandidateState = Literal["pending", "computing", "ready", "unavailable"]


class _Stopped(Exception):
    """Raised from a lookup when the worker is stopping, to abandon a long walk."""


class _Superseded(Exception):
    """Raised from a lookup when the root's index changed during the walk; a new walk starts after the changes settle."""


@dataclass
class RootCandidates:
    state: CandidateState = "pending"
    computed_revision: int | None = None
    lists: CandidateLists | None = None
    error: str | None = None


class CandidateWorker:
    """Recomputes each root's lists on its own thread, after index changes settle, never inside index traversal.

    A root is skipped until its first full pass in this process has ended, so metadata reads never compete with
    initial discovery; the end of that pass triggers the first computation.
    """

    def __init__(
        self, view: KnowledgeBase, dates: CaptureDateReader, debounce_seconds: float = 2.0, debounce_cap_seconds: float = 10.0
    ) -> None:
        self.view = view
        self.dates = dates
        self.debounce_seconds = debounce_seconds
        self.debounce_cap_seconds = debounce_cap_seconds
        self._results: dict[str, RootCandidates] = {}
        self._dirty: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="rename-candidates", daemon=True)
        view.subscribe(self.notify)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread.ident is not None:
            self._thread.join()

    def notify(self, root_id: str) -> None:
        """Index listener: mark the root for recomputation once changes have been quiet for the debounce time."""
        now = time.monotonic()
        with self._lock:
            first = self._dirty.get(root_id, (now, now))[0]
            self._dirty[root_id] = (first, now)
        self._wake.set()

    def _due(self) -> tuple[list[str], float]:
        """Roots ready to recompute and the seconds until the next one is."""
        now = time.monotonic()
        due: list[str] = []
        wait = threading.TIMEOUT_MAX
        with self._lock:
            for root_id, (first, last) in list(self._dirty.items()):
                deadline = min(last + self.debounce_seconds, first + self.debounce_cap_seconds)
                if deadline <= now:
                    due.append(root_id)
                    del self._dirty[root_id]
                else:
                    wait = min(wait, deadline - now)
        return due, wait

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            due, wait = self._due()
            for root_id in due:
                if self._stop.is_set():
                    return
                self._compute(root_id)
            if not due:
                self._wake.wait(wait)

    def _compute(self, root_id: str) -> None:
        if not self.view.full_pass_ended(root_id):
            return
        with self._lock:
            current = self._results.setdefault(root_id, RootCandidates())
            current.state = "computing"
        revision, paths = self.view.snapshot_paths(root_id)
        fixes: CandidateLists | None = None

        def lookup(batch: list[Candidate]) -> Mapping[str, CaptureDate | None]:
            if self._stop.is_set():
                raise _Stopped
            with self._lock:
                if root_id in self._dirty:
                    raise _Superseded
            records = {
                item.relative_path: record for item in batch if (record := self.view.record(root_id, item.relative_path)) is not None
            }
            return self.dates.lookup(root_id, batch, records)

        def progress(partial: CandidateLists) -> None:
            # Until a root has complete lists, show the walk's progress; later runs keep the last complete result.
            with self._lock:
                if current.computed_revision is None and self._results.get(root_id) is current:
                    current.lists = partial

        try:
            # Path-only, so its result survives a missing exiftool (design D8); the folder names it proposed into are shared.
            folders: FolderNames = {}
            fixes = find_format_fixes(paths, folders=folders)
            lists = build_lists(paths, lookup, progress=progress, fixes=fixes, folders=folders)
        except _Stopped, _Superseded:
            # Abandoned: the published lists stay until the next computation, which a superseded root has pending.
            return
        except ExiftoolUnavailable as error:
            logger.warning("Rename candidates for %s are unavailable: %s", root_id, error)
            result = RootCandidates("unavailable", None, fixes, f"Metadata reading is unavailable: {error}")
        except Exception:
            logger.exception("Rename candidates for %s failed", root_id)
            result = RootCandidates("unavailable", None, fixes, "Computing rename candidates failed; see server logs.")
        else:
            self.dates.purge(root_id, set(paths))
            result = RootCandidates("ready", revision, lists)
        with self._lock:
            self._results[root_id] = result

    def candidates(self, root_id: str) -> dict[str, object]:
        """The tool response for one root (design D8); unknown roots raise the index's configuration error."""
        status = self.view.status(root_id)
        with self._lock:
            result = self._results.get(root_id, RootCandidates())
            lists = result.lists
            pending = root_id in self._dirty
        if lists is not None:
            lists = self._indexed_only(root_id, lists)
        computed = result.computed_revision
        state = status["state"]
        verified = isinstance(state, dict) and state["name"] in ("ready", "reconciling")
        return {
            "root_id": root_id,
            "state": result.state,
            "index_revision": status["revision"],
            "computed_revision": computed,
            "current": result.state == "ready" and verified and not pending and computed == status["revision"],
            "verified": verified,
            "rename_candidates": [asdict(item) for item in lists.rename_candidates] if lists else [],
            "rename_candidates_truncated": lists.rename_candidates_truncated if lists else False,
            "misplaced": [_misplaced_entry(item) for item in lists.misplaced] if lists else [],
            "misplaced_truncated": lists.misplaced_truncated if lists else False,
            "format_fixes": [asdict(item) for item in lists.format_fixes] if lists else [],
            "format_fixes_truncated": lists.format_fixes_truncated if lists else False,
            "format_fixes_total": lists.format_fixes_total if lists else 0,
            "error": result.error,
        }

    def _indexed_only(self, root_id: str, lists: CandidateLists) -> CandidateLists:
        """The lists without entries whose path the index no longer holds; flags and the format-fix total stay as computed."""
        indexed = lists.copy()
        indexed.rename_candidates = [item for item in lists.rename_candidates if self._indexed(root_id, item.relative_path)]
        indexed.misplaced = [item for item in lists.misplaced if self._indexed(root_id, item.relative_path)]
        indexed.format_fixes = [item for item in lists.format_fixes if self._indexed(root_id, item.relative_path)]
        return indexed

    def _indexed(self, root_id: str, relative_path: str) -> bool:
        return self.view.record(root_id, relative_path) is not None


def _misplaced_entry(item: Misplaced) -> dict[str, object]:
    """Month-folder entries carry `expected_folder`, event-folder entries `allowed_months` (design D9)."""
    return {key: value for key, value in asdict(item).items() if value is not None}
