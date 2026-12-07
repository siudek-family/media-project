"""Rename candidates: path selection, capture date choice from exiftool tags, proposed names and bounded lists.

Pure functions only: no filesystem access and no exiftool process. The caller supplies sorted index paths and a
lookup that returns capture dates for a batch of candidates.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from zoneinfo import ZoneInfo

LIST_LIMIT = 10
LOOKUP_BATCH = 20

_CANDIDATE_PATH = re.compile(r"(\d{4})/(0[1-9]|1[0-2])/([^/]+)")
_NORMALIZED_NAME = re.compile(r"\d{8}-\d{6}(?:-\d+)?\.")
_DATE_VALUE = re.compile(r"(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?")

# Spec order: primary tags first, the rest only as fallbacks. Keys are exiftool -G1 "group:tag" names (design D3);
# the boolean marks tags stored in UTC that are converted to the configured time zone.
_TAG_PRIORITY: tuple[tuple[re.Pattern[str], bool], ...] = tuple(
    (re.compile(pattern), utc)
    for pattern, utc in (
        (r"ExifIFD:DateTimeOriginal", False),
        (r"Keys:CreationDate", False),
        (r"ExifIFD:CreateDate", False),
        (r"QuickTime:CreateDate", True),
        (r"Track(\d+):MediaCreateDate", True),
        (r"H264:DateTimeOriginal", False),
        (r"XMP-[\w-]+:DateCreated", False),
        (r"PNG:CreationTime", False),
    )
)


@dataclass(frozen=True)
class Candidate:
    """An indexed file directly inside a root-level yyyy/MM folder whose name is not yet normalized."""

    relative_path: str
    year: int
    month: int
    name: str

    @property
    def folder(self) -> str:
        return f"{self.year:04d}/{self.month:02d}"


@dataclass(frozen=True)
class CaptureDate:
    """Local wall-clock capture time and the exiftool key it was taken from."""

    time: datetime
    source_tag: str


@dataclass(frozen=True)
class RenameProposal:
    relative_path: str
    proposed_name: str
    capture_time: str
    source_tag: str


@dataclass(frozen=True)
class Misplaced:
    relative_path: str
    capture_time: str
    expected_folder: str
    source_tag: str


@dataclass
class CandidateLists:
    rename_candidates: list[RenameProposal] = field(default_factory=list)
    rename_candidates_truncated: bool = False
    misplaced: list[Misplaced] = field(default_factory=list)
    misplaced_truncated: bool = False

    def copy(self) -> CandidateLists:
        return replace(self, rename_candidates=list(self.rename_candidates), misplaced=list(self.misplaced))


def candidate(relative_path: str) -> Candidate | None:
    """The rename candidate at an indexed path, or None if its folder or name does not qualify."""
    match = _CANDIDATE_PATH.fullmatch(relative_path)
    if match is None or _NORMALIZED_NAME.match(match.group(3)):
        return None
    return Candidate(relative_path, int(match.group(1)), int(match.group(2)), match.group(3))


def _parse(value: object, utc: bool, zone: ZoneInfo) -> datetime | None:
    """Local wall-clock time of one tag value, or None when it is zero, partial or not a valid date and time."""
    if not isinstance(value, str):
        return None
    match = _DATE_VALUE.fullmatch(value.strip())
    if match is None:
        return None
    try:
        year, month, day, hour, minute, second = (int(part) for part in match.group(1, 2, 3, 4, 5, 6))
        moment = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None
    if not utc:
        return moment
    offset = match.group(7)
    if offset and offset != "Z":
        sign = 1 if offset[0] == "+" else -1
        moment -= sign * timedelta(hours=int(offset[1:3]), minutes=int(offset[4:6]))
    return moment.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)


def capture_date(tags: Mapping[str, object], zone: ZoneInfo) -> CaptureDate | None:
    """The capture date from the first usable tag in priority order; filesystem dates are never considered."""
    for pattern, utc in _TAG_PRIORITY:
        matches = [(key, pattern.fullmatch(key)) for key in tags]
        keyed = sorted(((int(m.group(1)) if m.groups() else 0, key) for key, m in matches if m is not None))
        for _, key in keyed:
            moment = _parse(tags[key], utc, zone)
            if moment is not None:
                return CaptureDate(moment, key)
    return None


def _name_parts(name: str, time: datetime) -> tuple[str, str]:
    """The date prefix and the original name with its final extension in lower case."""
    suffix = PurePosixPath(name).suffix
    rest = name[: len(name) - len(suffix)] + suffix.lower() if suffix else name
    return f"{time:%Y%m%d-%H%M%S}", rest


def proposed_name(name: str, time: datetime, taken: set[str]) -> str:
    """The normalized name, with the lowest free -N suffix; `taken` holds case-folded names already in use."""
    prefix, rest = _name_parts(name, time)
    proposal, counter = f"{prefix}.{rest}", 0
    while proposal.casefold() in taken:
        counter += 1
        proposal = f"{prefix}-{counter}.{rest}"
    return proposal


def _folder_names(paths: Sequence[str], folder: str) -> set[str]:
    """Case-folded names of files directly inside a folder of a sorted path list (Windows mounts ignore case)."""
    start, end = bisect.bisect_left(paths, folder + "/"), bisect.bisect_left(paths, folder + "0")
    return {path[len(folder) + 1 :].casefold() for path in paths[start:end] if "/" not in path[len(folder) + 1 :]}


def build_lists(
    paths: Sequence[str],
    lookup: Callable[[list[Candidate]], Mapping[str, CaptureDate | None]],
    limit: int = LIST_LIMIT,
    batch_size: int = LOOKUP_BATCH,
    progress: Callable[[CandidateLists], None] | None = None,
) -> CandidateLists:
    """Walk sorted paths, look up capture dates in batches and fill both lists to `limit`.

    A qualifying file beyond `limit` marks its list truncated; the walk stops after the batch in which both lists
    became truncated. `progress`, if given, receives a copy of the lists after each batch, so callers can show
    partial results during a long first walk.
    """
    lists = CandidateLists()
    taken: dict[str, set[str]] = {}
    pending: list[Candidate] = []

    def settle(batch: list[Candidate]) -> None:
        dates = lookup(batch)
        for item in batch:
            date = dates.get(item.relative_path)
            if date is None:
                continue
            time = date.time.isoformat()
            if (date.time.year, date.time.month) == (item.year, item.month):
                if len(lists.rename_candidates) >= limit:
                    lists.rename_candidates_truncated = True
                    continue
                names = taken.setdefault(item.folder, _folder_names(paths, item.folder))
                name = proposed_name(item.name, date.time, names)
                names.add(name.casefold())
                lists.rename_candidates.append(RenameProposal(item.relative_path, name, time, date.source_tag))
            else:
                if len(lists.misplaced) >= limit:
                    lists.misplaced_truncated = True
                    continue
                expected = f"{date.time.year:04d}/{date.time.month:02d}"
                lists.misplaced.append(Misplaced(item.relative_path, time, expected, date.source_tag))
        if progress is not None:
            progress(lists.copy())

    for path in paths:
        item = candidate(path)
        if item is None:
            continue
        pending.append(item)
        if len(pending) >= batch_size:
            settle(pending)
            pending = []
            if lists.rename_candidates_truncated and lists.misplaced_truncated:
                return lists
    if pending:
        settle(pending)
    return lists
