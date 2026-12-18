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

from media_server import telemetry
from media_server.errors import MediaAccessError
from media_server.exiftool import ExiftoolFailed, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.knowledge import KnowledgeBase, events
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
        # Keyed by relative path.
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.Lock()

    def lookup(self, batch: Sequence[Candidate], records: Mapping[str, FileMetadata]) -> dict[str, CaptureDate | None]:
        """Capture dates per relative path; unsafe, unreadable or failed files map to None and are not cached."""
        result: dict[str, CaptureDate | None] = {}
        to_read: dict[Path, tuple[str, FileMetadata]] = {}
        for item in batch:
            record = records.get(item.relative_path)
            result[item.relative_path] = None
            if record is None:
                continue
            with self._lock:
                cached = self._cache.get(item.relative_path)
            if cached is not None and cached[:2] == (record.size_bytes, record.modified_at):
                result[item.relative_path] = cached[2]
                continue
            try:
                to_read[self.service.metadata_read_path(item.relative_path)] = (item.relative_path, record)
            except (OSError, MediaAccessError) as error:
                logger.info("Skipping metadata of %s: %s", item.relative_path, error)
        if not to_read:
            return result
        try:
            tags = self.reader.read_tags(list(to_read))
        except ExiftoolFailed as error:
            logger.warning("Metadata read for %d files failed: %s", len(to_read), error)
            return result
        with self._lock:
            for path, (relative_path, record) in to_read.items():
                date = capture_date(tags[path], self.zone, self.local_cameras, path.name) if path in tags else None
                result[relative_path] = date
                if path in tags:
                    self._cache[relative_path] = (record.size_bytes, record.modified_at, date)
        return result

    def capture_date_of(self, relative_path: str) -> CaptureDate | None:
        """The capture date of one live file for the rename check (design D5): from the cache when size and modification
        time are unchanged, otherwise read now. Raises the path, exiftool unavailable or exiftool failed errors."""
        record = FileMetadata(**self.service.get_file_info(relative_path))
        with self._lock:
            cached = self._cache.get(record.relative_path)
        if cached is not None and cached[:2] == (record.size_bytes, record.modified_at):
            return cached[2]
        path = self.service.metadata_read_path(record.relative_path)
        tags = self.reader.read_tags([path])
        if path not in tags:
            return None
        date = capture_date(tags[path], self.zone, self.local_cameras, path.name)
        with self._lock:
            self._cache[record.relative_path] = (record.size_bytes, record.modified_at, date)
        return date

    def purge(self, indexed: Collection[str]) -> None:
        """Drop cached entries whose paths are no longer indexed."""
        with self._lock:
            for key in [key for key in self._cache if key not in indexed]:
                del self._cache[key]

    def cached(self, relative_path: str) -> bool:
        with self._lock:
            return relative_path in self._cache


CandidateState = Literal["pending", "computing", "ready", "unavailable"]


class _Stopped(Exception):
    """Raised from a lookup when the worker is stopping, to abandon a long walk."""


class _Abandoned(Exception):
    """Raised from a lookup when a change superseded the walk; a new walk starts after the changes settle."""


@dataclass(frozen=True)
class _Quiet:
    """No index change waits for a recomputation."""


@dataclass(frozen=True)
class _Scheduled:
    """Changes wait for a recomputation that a running one need not make way for: the monotonic times of the first and the
    latest since the last one started."""

    first: float
    last: float


@dataclass(frozen=True)
class _Superseded:
    """Changes wait that make a running computation pointless: the monotonic times of the first and the latest of them."""

    first: float
    last: float


type _Debounce = _Quiet | _Scheduled | _Superseded


@dataclass
class RootCandidates:
    state: CandidateState = "pending"
    computed_revision: int | None = None
    lists: CandidateLists | None = None
    error: str | None = None


class CandidateWorker:
    """Recomputes the root's lists on its own thread, after index changes settle, never inside index traversal.

    Computing starts as soon as discovery, the first full pass in this process, has found files. A computation that started
    before discovery ended is provisional: its lists are shown but never count as complete, and files found meanwhile do not
    abandon it but cause another one. Any other change to the records, and the end of discovery, abandons a running
    computation; dates already read are cached, so its successor catches up quickly.
    """

    def __init__(
        self, view: KnowledgeBase, dates: CaptureDateReader, debounce_seconds: float = 2.0, debounce_cap_seconds: float = 10.0
    ) -> None:
        self.view = view
        self.dates = dates
        self.debounce_seconds = debounce_seconds
        self.debounce_cap_seconds = debounce_cap_seconds
        self._result = RootCandidates()
        self._debounce: _Debounce = _Quiet()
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

    def notify(self, change: events.IndexChange) -> None:
        """Index listener: mark the lists for recomputation once changes have been quiet for the debounce time."""
        now = time.monotonic()
        with self._lock:
            match change:
                case events.FilesDiscovered() | events.StatusChanged():
                    self._debounce = self._after_scheduling(now)
                case events.ContentChanged() | events.DiscoveryEnded():
                    self._debounce = self._after_superseding(now)
        self._wake.set()

    def _after_scheduling(self, now: float) -> _Debounce:
        match self._debounce:
            case _Quiet():
                return _Scheduled(now, now)
            case _Scheduled(first, _):
                return _Scheduled(first, now)
            case _Superseded():
                # Continuous discovery must not delay the restart after a rename.
                return self._debounce

    def _after_superseding(self, now: float) -> _Debounce:
        match self._debounce:
            case _Quiet() | _Scheduled():
                # Not the time of the first scheduling change: that may be long past, and the restart would not wait for a
                # series of renames to settle.
                return _Superseded(now, now)
            case _Superseded(first, _):
                return _Superseded(first, now)

    def _due(self) -> float | None:
        """None when a recomputation is due now (and no longer pending), otherwise the seconds to wait."""
        now = time.monotonic()
        with self._lock:
            match self._debounce:
                case _Quiet():
                    return threading.TIMEOUT_MAX
                case _Scheduled(first, last) | _Superseded(first, last):
                    deadline = min(last + self.debounce_seconds, first + self.debounce_cap_seconds)
                    if deadline > now:
                        return deadline - now
                    self._debounce = _Quiet()
                    return None

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            wait = self._due()
            if wait is None:
                self._compute()
            else:
                self._wake.wait(wait)

    def _compute(self) -> None:
        with telemetry.span("rename_candidates.compute") as span:
            span.set_attribute("media.rename_candidates.outcome", self._compute_lists())

    def _compute_lists(self) -> Literal["ready", "partial", "unavailable", "abandoned"]:
        with self._lock:
            current = self._result
            current.state, current.error = "computing", None
        # Read before the paths: if discovery ends in between, the computation is taken for provisional, never for complete.
        provisional = not self.view.full_pass_ended()
        revision, paths = self.view.snapshot_paths()
        fixes: CandidateLists | None = None

        def lookup(batch: list[Candidate]) -> Mapping[str, CaptureDate | None]:
            if self._stop.is_set():
                raise _Stopped
            with self._lock:
                if isinstance(self._debounce, _Superseded):
                    raise _Abandoned
            records = {item.relative_path: record for item in batch if (record := self.view.record(item.relative_path)) is not None}
            return self.dates.lookup(batch, records)

        def progress(partial: CandidateLists) -> None:
            # Until there are complete lists, show the walk's progress; later runs keep the last complete result.
            with self._lock:
                if current.computed_revision is None and self._result is current:
                    current.lists = partial

        try:
            # Path-only, so its result survives a missing exiftool (design D8); the folder names it proposed into are shared.
            folders: FolderNames = {}
            fixes = find_format_fixes(paths, folders=folders, zone=self.dates.zone)
            lists = build_lists(paths, lookup, progress=progress, fixes=fixes, folders=folders, zone=self.dates.zone)
        except _Stopped, _Abandoned:
            # The published lists stay until the next computation, which a superseded walk has pending.
            return "abandoned"
        except ExiftoolUnavailable as error:
            logger.warning("Rename candidates are unavailable: %s", error)
            result = RootCandidates("unavailable", None, fixes, f"Metadata reading is unavailable: {error}")
        except Exception:
            logger.exception("Rename candidates failed")
            result = RootCandidates("unavailable", None, fixes, "Computing rename candidates failed; see server logs.")
        else:
            if provisional:
                # Still "computing" and without a revision, so the next computation keeps showing its progress. The cache is
                # not purged: it may hold dates of files that discovery has not reached.
                with self._lock:
                    current.lists = lists
                return "partial"
            self.dates.purge(set(paths))
            result = RootCandidates("ready", revision, lists)
            logger.info("Rename candidates computed for %d files at index revision %d", len(paths), revision)
        with self._lock:
            self._result = result
        return "ready" if result.state == "ready" else "unavailable"

    def candidates(self) -> dict[str, object]:
        """The tool response (design D8)."""
        status = self.view.status()
        with self._lock:
            result = self._result
            # Taken together: the worker changes them in place.
            result_state, computed, lists, error = result.state, result.computed_revision, result.lists, result.error
            pending = not isinstance(self._debounce, _Quiet)
        if lists is not None:
            lists = self._indexed_only(lists)
        state = status["state"]
        verified = isinstance(state, dict) and state["name"] in ("ready", "reconciling")
        return {
            "state": result_state,
            "index_revision": status["revision"],
            "computed_revision": computed,
            "current": result_state == "ready" and verified and not pending and computed == status["revision"],
            "verified": verified,
            "rename_candidates": [asdict(item) for item in lists.rename_candidates] if lists else [],
            "rename_candidates_truncated": lists.rename_candidates_truncated if lists else False,
            "misplaced": [_misplaced_entry(item) for item in lists.misplaced] if lists else [],
            "misplaced_truncated": lists.misplaced_truncated if lists else False,
            "format_fixes": [asdict(item) for item in lists.format_fixes] if lists else [],
            "format_fixes_truncated": lists.format_fixes_truncated if lists else False,
            "format_fixes_total": lists.format_fixes_total if lists else 0,
            "error": error,
        }

    def _indexed_only(self, lists: CandidateLists) -> CandidateLists:
        """The lists without entries whose path the index no longer holds; flags and the format-fix total stay as computed."""
        indexed = lists.copy()
        indexed.rename_candidates = [item for item in lists.rename_candidates if self._indexed(item.relative_path)]
        indexed.misplaced = [item for item in lists.misplaced if self._indexed(item.relative_path)]
        indexed.format_fixes = [item for item in lists.format_fixes if self._indexed(item.relative_path)]
        return indexed

    def _indexed(self, relative_path: str) -> bool:
        return self.view.record(relative_path) is not None


def _misplaced_entry(item: Misplaced) -> dict[str, object]:
    """Month-folder entries carry `expected_folder`, event-folder entries `allowed_months` (design D9)."""
    return {key: value for key, value in asdict(item).items() if value is not None}
