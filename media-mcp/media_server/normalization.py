"""Rename candidates: path zones, capture date choice from exiftool tags, normalized names and bounded lists.

Pure functions only: no filesystem access and no exiftool process. The caller supplies sorted index paths and a lookup
that returns capture dates for a batch of candidates; `required_name` gets the live data it needs through callbacks.
"""

from __future__ import annotations

import bisect
import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import PurePosixPath
from typing import Literal
from zoneinfo import ZoneInfo

from media_server.errors import MoveRuleViolation, NamingRuleViolation

LIST_LIMIT = 100
# The time zone of capture dates when the configuration names none; leading dates written in UTC are converted to it.
DEFAULT_TIMEZONE = "Europe/Warsaw"
DEFAULT_ZONE = ZoneInfo(DEFAULT_TIMEZONE)
LOOKUP_BATCH = 40

# Dated zones (design D1): directly in a root-level yyyy/MM folder, or in an event folder at any depth below it.
_DATED_PATH = re.compile(r"(\d{4})/(0[1-9]|1[0-2])/((?:[^/]+/)+)?([^/]+)")
# Reserved zone: directly in a root-level year folder. No naming rule yet.
_RESERVED_PATH = re.compile(r"\d{4}/[^/]+")
# A root-level yyyy/MM folder and the folders below it, if any.
_MONTH_FOLDER = re.compile(r"\d{4}/(?:0[1-9]|1[0-2])(?:/(.+))?", re.DOTALL)
_DATE_PREFIX = re.compile(r"(\d{8})-(\d{6})(?:-\d+)?\.")
_DATE_VALUE = re.compile(r"(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?")
_WHITESPACE = re.compile(r"\s+")
_DATE_SEPARATORS = "_-"
# Day, separators, the digits right after them and the rest of a stem.
_LEADING_DAY = re.compile(r"([0-9]{8})([_-]*)([0-9]*)(.*)", re.DOTALL)
# A counter in parentheses right after a leading day or its full time, and the rest of the stem.
_COUNTER = re.compile(r"\(([0-9]+)\)(.*)", re.DOTALL)
# A counter after a dot right after a leading day, ending the stem.
_DOT_COUNTER = re.compile(r"\.([0-9]+)")
# Offsets in seconds from the capture time at which a day and full time in a stem still repeat it: a time in a name is
# up to three seconds later than the capture time, and phones wrote one up to ten seconds earlier, as the Mi Note 10 Pro
# names a photo when the shutter is pressed and writes its EXIF time when the photo is saved.
_TIME_TOLERANCE = tuple(range(-10, 4))
# Leading dates and times in other forms, each with year, month, day, hour, minute, second and the rest of the stem: as
# Dropbox Camera Upload (yyyy-MM-dd HH.mm.ss), Android cameras (IMG_ or VID_yyyyMMdd_HHmmss), phone recorders
# (data-yyyy-M-d-H-mm-ss, fields without leading zeros), some photo exports (yyyyMMdd HH.mm.ss), voice recorder exports
# (yyyy-MM-dd-HHmmss or yyyy-MM-dd HH-mm-ss) and some phone video apps (yyyyMMddHHmmss, no digit after it) write them.
_OTHER_DATE_FORMS = tuple(
    re.compile(pattern, re.DOTALL)
    for pattern in (
        r"([0-9]{4})-([0-9]{2})-([0-9]{2})[\s_]+([0-9]{2})\.([0-9]{2})\.([0-9]{2})(?![0-9])(.*)",
        r"(?:IMG|VID)_([0-9]{4})([0-9]{2})([0-9]{2})_([0-9]{2})([0-9]{2})([0-9]{2})(?![0-9])(.*)",
        r"data-([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})-([0-9]{1,2})-([0-9]{1,2})-([0-9]{1,2})(?![0-9])(.*)",
        r"([0-9]{4})([0-9]{2})([0-9]{2})[\s_]+([0-9]{2})\.([0-9]{2})\.([0-9]{2})(?![0-9])(.*)",
        r"([0-9]{4})-([0-9]{2})-([0-9]{2})-([0-9]{2})([0-9]{2})([0-9]{2})(?![0-9])(.*)",
        r"([0-9]{4})-([0-9]{2})-([0-9]{2})\s+([0-9]{2})-([0-9]{2})-([0-9]{2})(?![0-9])(.*)",
        r"([0-9]{4})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})(?![0-9])(.*)",
    )
)
# A leading UTC date and time with milliseconds as OneDrive names iPhone camera uploads (yyyyMMdd_HHmmssfff_iOS), and the
# rest of the stem.
# A leading day and a three-digit counter as Windows Phone cameras name photos (WP_yyyyMMdd_nnn), and the rest of the stem.
_WINDOWS_PHONE_DAY = re.compile(r"WP_([0-9]{8}_[0-9]{3}(?![0-9]).*)", re.DOTALL)
# A leading day and time as Windows Phone Smart Shoot saves its combined photos (WP_yyyyMMdd_HH_mm_ss_SmartShoot), and the
# rest of the stem from SmartShoot on.
_SMART_SHOOT = re.compile(r"WP_([0-9]{8}_[0-9]{2}_[0-9]{2}_[0-9]{2})_(SmartShoot.*)", re.DOTALL)
# Seconds a Smart Shoot name time may be before and after the capture time: the photo is saved after the burst is
# combined, up to a minute later.
_SMART_SHOOT_TOLERANCE = (-1, 60)
# A leading day and time as the Lumia Camera app names photos taken in a mode (yyyyMMdd_HH_mm_ss_Selfie, _Pro, _Smart or _Rich),
# also after the WP_ prefix of the phone's own copy, and the rest of the stem from the mode on.
_CAMERA_MODE = re.compile(r"(?:WP_)?([0-9]{8}_[0-9]{2}_[0-9]{2}_[0-9]{2})_((?:Selfie|Pro|Smart|Rich)(?![A-Za-z]).*)", re.DOTALL)
# Seconds a camera mode name time may be before and after the capture time: the app saves the photo after processing it,
# up to two minutes later, and the Pro mode sometimes names it up to four seconds before the capture time.
_CAMERA_MODE_TOLERANCE = (-4, 120)
# A stem of only the day and time as the Lumia Camera app names a photo without a camera mode (yyyyMMdd_HH_mm_ss); it
# is judged with the camera mode window.
_CAMERA_TIME = re.compile(r"[0-9]{8}_[0-9]{2}_[0-9]{2}_[0-9]{2}")
# Such a stem with a copy marker after it, which is kept whole like other copies whose stem would be empty.
_CAMERA_TIME_COPY = re.compile(r"[0-9]{8}_[0-9]{2}_[0-9]{2}_[0-9]{2}(?:\s+[0-9]+|\s*\([0-9]+\))")
# A copy marker that ends a stem: whitespace and digits, as file managers add to a second copy (20141026_006 1), or
# whitespace and digits in parentheses, as Windows does (20160308_001 (2)).
_COPY_MARKER = re.compile(r"(.*\S)\s+(?:[0-9]+|\([0-9]+\))", re.DOTALL)
# `IMGyyyyMMddHHmmss` or `VIDyyyyMMddHHmmss` (an Android camera that writes no `_`) with a copy marker after it, as file managers
# add to a second copy (IMG20250329210112 1).
_COMPACT_CAMERA_COPY = re.compile(r"((?:IMG|VID)([0-9]{8})([0-9]{6}))(?:\s+[1-9][0-9]?|\s*\([1-9][0-9]?\))")
# A stem of only a day and full time with a copy marker after it: a number of one or two digits without a leading zero
# after whitespace (20210818_145545 1), the same in parentheses, or after `_`, as Samsung phones name a second photo
# taken in the same second (20211010_154130_1), or after `~`, as the Google Photos editor names an edited copy
# (20200122_171706~2). The time may have the Android prefix IMG_ or VID_ before it (IMG_20230608_121610_1). A counter with a
# leading zero (20061020_201154 001) is not a marker.
_FULL_TIME_COPY = re.compile(r"((?:IMG_|VID_)?[0-9]{8}_[0-9]{6})(?:\s+(?:[1-9][0-9]?|\([1-9][0-9]?\))|[_~][1-9][0-9]?)")
# Time zone offsets a leading UTC name time may also be judged in when the configured zone does not match: whole quarter
# hours from UTC-12:00 to UTC+14:00.
_ZONE_STEP = timedelta(minutes=15)
_EARLIEST_OFFSET = timedelta(hours=-12)
_LATEST_OFFSET = timedelta(hours=14)
_UTC_DATE_FORM = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})_([0-9]{2})([0-9]{2})([0-9]{2})[0-9]{3}_iOS(.*)", re.DOTALL)
# A leading UTC date and time with milliseconds as the Pixel camera names photos (yyyyMMdd_HHmmssfff, optionally .NIGHT
# or another mode after a dot), no digit after it, and the rest of the stem.
_PIXEL_UTC_FORM = re.compile(r"([0-9]{8}_[0-9]{6})[0-9]{3}(?![0-9])(.*)", re.DOTALL)
# A counter, a day or a range of days in one month written d[-d].M.yyyy, and a title, as album exports name photos
# (001_15-17.08.2014_Kazimierz).
# A leading yyyyMMdd_HHmmss, also after VID_ or without the `_`, that Android phones give a video at the start of recording.
_RECORDING_START = re.compile(r"(?:VID_)?([0-9]{8})_?([0-9]{6})(?![0-9])")
# How far the start in the name may be from the QuickTime end time minus the video length, in seconds: phones of 2022
# and 2023 name a video up to five seconds before the start that the end and the length give.
_RECORDING_START_TOLERANCE = 6
_DURATION_KEY = "QuickTime:Duration"
_UTC = ZoneInfo("UTC")
# A leading yyyy-MM-dd-HHmmss, or yyyy-MM-dd HH-mm-ss with whitespace after the day, that voice recorder exports give an
# .m4a recording at its local start.
_RECORDER_START = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})(?:-([0-9]{6})|\s+([0-9]{2})-([0-9]{2})-([0-9]{2}))(?![0-9])")
_RECORDER_SUFFIX = ".m4a"
# Seconds QuickTime CreateDate of such a recording may be before and after the start in its name when it is not the end:
# the recorder writes a time up to about a minute before the start.
_RECORDER_NEAR_START = (-60, 3)
# A stem of only yyyyMMdd_HHmmss, as phone galleries name a photo they save again after the capture.
_SAVE_TIME = re.compile(r"[0-9]{8}_[0-9]{6}")
# The same followed by `_` and a two-digit counter with a leading zero, as the Mi Note 10 Pro gallery names a photo it saves
# again (20200905_100800_01), and the most seconds such a time is later than the capture time.
_SAVE_TIME_COUNTER = re.compile(r"([0-9]{8}_[0-9]{6})_0[1-9]")
_SAVE_TIME_COUNTER_LATEST = 120
# A screenshot named by the day and full time it was taken, `-` or `_` between, and optionally `_` and the app, as Android
# phones name them (Screenshot_20221017-213359_Maps, Screenshot_20230526_103437). The EXIF time is written when the image
# is saved, up to fifteen seconds after the time in the name.
_SCREENSHOT = re.compile(r"Screenshot_([0-9]{8})[-_]([0-9]{6})((?:_.*)?)", re.DOTALL)
_SCREENSHOT_WINDOW = range(-15, 4)
# A stem that the DJI Mimo app names by the day and time it saved the file, then a counter, the app's timestamp and the kind
# (dji_mimo_20250531_190116_0_1748714238879_photo), split around the day and time.
_DJI_MIMO = re.compile(r"dji_mimo_([0-9]{8})_([0-9]{6})_(.+)", re.DOTALL)
# A stem that a DJI drone camera names by the day and time it started recording, then a counter and the stream
# (DJI_20260301143238_0001_D), split around the day and time.
_DJI_CAMERA = re.compile(r"DJI_([0-9]{8})([0-9]{6})_(.+)", re.DOTALL)

_DATED_ALBUM = re.compile(r"([0-9]+)_([0-9]{1,2})(?:-([0-9]{1,2}))?\.([0-9]{1,2})\.([0-9]{4})(?:_.*)?", re.DOTALL)
# A burst marker with the day, time and milliseconds of the burst after it, as Google Camera names burst and portrait
# photos (00000IMG_00000_BURST20190801190721924_COVER), split around the date and time.
_BURST_TIME = re.compile(r"(.*BURST)([0-9]{14})[0-9]{3}(?![0-9])(.*)", re.DOTALL)
# A counter of one to three digits after a hyphen that ends a stem right after its leading day (20200531-001).
_DAY_COUNTER = re.compile(r"[0-9]{1,3}")

Zone = Literal["month", "event", "reserved", "free"]


def _cp1252_bytes() -> dict[str, int]:
    """Character to byte for Windows-1252, with its five undefined bytes mapped from the C1 controls of equal value."""
    table: dict[str, int] = {}
    for value in range(256):
        try:
            table[bytes([value]).decode("cp1252")] = value
        except UnicodeDecodeError:
            table[chr(value)] = value
    return table


_CP1252_BYTES = _cp1252_bytes()

# Spec order: primary tags first, the rest only as fallbacks. Keys are exiftool -G1 "group:tag" names (design D3);
# the boolean marks tags stored in UTC that are converted to the configured time zone. XMP precedes the QuickTime dates so
# that a date added to a video corrects a wrong one without overwriting it; UserData DateTimeOriginal follows it, because
# converters that replace QuickTime CreateDate with the conversion date keep the recorded time there.
_TAG_PRIORITY: tuple[tuple[re.Pattern[str], bool], ...] = tuple(
    (re.compile(pattern), utc)
    for pattern, utc in (
        (r"ExifIFD:DateTimeOriginal", False),
        (r"Keys:CreationDate", False),
        (r"ExifIFD:CreateDate", False),
        (r"XMP-[\w-]+:DateCreated", False),
        (r"UserData:DateTimeOriginal", False),
        (r"QuickTime:CreateDate", True),
        (r"Track(\d+):MediaCreateDate", True),
        (r"H264:DateTimeOriginal", False),
        (r"PNG:CreationTime", False),
        (r"Nikon:DateTimeOriginal", False),
        (r"RIFF:DateTimeOriginal", False),
        (r"RIFF:DateCreated\+TimeCreated", False),
    )
)

# Sound recorders write the day and the time of a RIFF file in two tags, which are read as one value.
_RIFF_DATE, _RIFF_TIME, _RIFF_DATE_TIME = "RIFF:DateCreated", "RIFF:TimeCreated", "RIFF:DateCreated+TimeCreated"

# An XMP DateCreated at noon, which holds only the day when a date is corrected by hand, and the tag read in its place.
_XMP_DATE_CREATED = re.compile(r"XMP-[\w-]+:DateCreated")
_NOON = time(12)
_USER_DATA_ORIGINAL = "UserData:DateTimeOriginal"


@dataclass(frozen=True)
class Location:
    """Where a root-relative path sits in the dated library (design D1)."""

    zone: Zone
    year: int = 0
    month: int = 0
    folder: str = ""
    name: str = ""

    @property
    def allowed_months(self) -> tuple[tuple[int, int], ...]:
        """(year, month) pairs a capture date may fall in: the folder's month, and in an event folder also the previous and the next one."""
        if self.zone == "month":
            return ((self.year, self.month),)
        if self.zone == "event":
            previous = (self.year - 1, 12) if self.month == 1 else (self.year, self.month - 1)
            following = (self.year + 1, 1) if self.month == 12 else (self.year, self.month + 1)
            return (previous, (self.year, self.month), following)
        return ()

    def allows(self, moment: datetime) -> bool:
        return (moment.year, moment.month) in self.allowed_months


def locate(relative_path: str) -> Location:
    """The zone of a root-relative path: month, event, reserved (no rule yet) or free (no naming rule)."""
    match = _DATED_PATH.fullmatch(relative_path)
    if match is not None:
        zone: Zone = "event" if match.group(3) is not None else "month"
        folder = relative_path.rsplit("/", 1)[0]
        return Location(zone, int(match.group(1)), int(match.group(2)), folder, match.group(4))
    if _RESERVED_PATH.fullmatch(relative_path):
        return Location("reserved")
    return Location("free")


def check_move_folder(source_path: str, destination_folder: str) -> None:
    """Refuse a move that changes more than the yyyy/MM part of a file's folder (move design D6).

    Whatever lies between yyyy/MM and the file must stay the same. A file outside yyyy/MM may only go directly into a
    month folder. Both paths are root-relative and normalized.
    """
    source = _MONTH_FOLDER.fullmatch(source_path.rpartition("/")[0])
    below_month = source.group(1) if source is not None else None
    required = "yyyy/MM" if below_month is None else f"yyyy/MM/{below_month}"
    destination = _MONTH_FOLDER.fullmatch(destination_folder)
    if destination is None or destination.group(1) != below_month:
        raise MoveRuleViolation(f"{source_path} may only be moved to a folder {required}, where yyyy/MM is a year and a month.")


@dataclass(frozen=True)
class Candidate:
    """An indexed file in a dated zone (a yyyy/MM folder or an event folder below it) whose name has no date prefix."""

    relative_path: str
    year: int
    month: int
    name: str

    @property
    def location(self) -> Location:
        return locate(self.relative_path)

    @property
    def folder(self) -> str:
        return self.relative_path.rsplit("/", 1)[0]


@dataclass(frozen=True)
class LocalTimeCamera:
    """A camera that stores local wall-clock time in QuickTime dates; make and model are kept stripped and case-folded."""

    make: str
    model: str

    def __post_init__(self) -> None:
        # Normalized on construction, so that no instance can hold a value that reported tags are never compared with.
        object.__setattr__(self, "make", self.make.strip().casefold())
        object.__setattr__(self, "model", self.model.strip().casefold())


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
    """A file whose date is not allowed in its folder: month folders name the expected folder, event folders their months."""

    relative_path: str
    capture_time: str
    expected_folder: str | None
    source_tag: str
    allowed_months: tuple[str, ...] | None = None


@dataclass(frozen=True)
class FormatFix:
    relative_path: str
    proposed_name: str


@dataclass
class CandidateLists:
    rename_candidates: list[RenameProposal] = field(default_factory=list)
    rename_candidates_truncated: bool = False
    misplaced: list[Misplaced] = field(default_factory=list)
    misplaced_truncated: bool = False
    format_fixes: list[FormatFix] = field(default_factory=list)
    format_fixes_truncated: bool = False
    format_fixes_total: int = 0

    def copy(self) -> CandidateLists:
        return replace(
            self, rename_candidates=list(self.rename_candidates), misplaced=list(self.misplaced), format_fixes=list(self.format_fixes)
        )


def split_prefix(name: str) -> tuple[bool, datetime | None, str]:
    """Whether a name has the date-prefix shape, the prefix's date (None if it is not a real date) and the rest of the name."""
    match = _DATE_PREFIX.match(name)
    if match is None:
        return False, None, name
    day, clock = match.group(1), match.group(2)
    try:
        moment = datetime(int(day[:4]), int(day[4:6]), int(day[6:]), int(clock[:2]), int(clock[2:4]), int(clock[4:]))
    except ValueError:
        moment = None
    return True, moment, name[match.end() :]


def prefix_date(name: str) -> datetime | None:
    """The date in a name's `yyyyMMdd-HHmmss[-N].` prefix, or None without a prefix or for an impossible date."""
    return split_prefix(name)[1]


def candidate(relative_path: str) -> Candidate | None:
    """The rename candidate at an indexed path, or None if its folder or name does not qualify."""
    location = locate(relative_path)
    if location.zone not in ("month", "event") or split_prefix(location.name)[0]:
        return None
    return Candidate(relative_path, location.year, location.month, location.name)


def repair_mojibake(text: str) -> str:
    """UTF-8 text that was decoded as Windows-1252, decoded correctly; any other text unchanged (design D3)."""
    try:
        raw = bytes(_CP1252_BYTES[character] for character in text)
        repaired = raw.decode("utf-8")
    except KeyError, UnicodeDecodeError:
        return text
    return repaired


def _repaired_stem(stem: str) -> str:
    """Repaired, NFC and trimmed, with the whitespace inside still in place."""
    return unicodedata.normalize("NFC", repair_mojibake(stem)).strip()


def normalized_stem(stem: str) -> str:
    """Repaired, NFC, trimmed, with every run of whitespace replaced by one underscore (design D2)."""
    return _WHITESPACE.sub("_", _repaired_stem(stem))


def without_matching_date(stem: str, moment: datetime, zone: ZoneInfo = DEFAULT_ZONE) -> str:
    """A repaired stem without the leading day, and the full time after it, that only repeat `moment`; possibly empty.

    `20061020_DSCN1111` becomes `DSCN1111`, and so does `20061020_201154_DSCN1111` at 20:11:54. The day may also be written
    as `ddMMyyyy` (`20102006_DSCN1111`). `_`, `-` and whitespace separate the date from the rest, so `20061020 IMG_0101`
    becomes `IMG_0101` and `20061020 201154` nothing, except that a counter in parentheses right after the day is kept
    without the day and the parentheses: `20061020(002)` becomes `002`, and so does one right after the full time:
    `20061020_201154(0)` becomes `0`. The stem is kept when its day differs, when six
    digits after the day are another time, so the difference stays visible, and when the day starts a range such as
    `20061020-21` or `20061020 - 21`. Repeated until nothing matches. A day followed by a dot and digits that end the stem
    is a counter too: `20061020.2` becomes `2`.

    A leading `yyyy-MM-dd HH.mm.ss` (a run of whitespace or `_` between the day and the time), `IMG_yyyyMMdd_HHmmss`,
    `VID_yyyyMMdd_HHmmss`, `data-yyyy-M-d-H-mm-ss` (one or two digits in each field after the year),
    `yyyy-MM-dd-HHmmss`, `yyyy-MM-dd HH-mm-ss` or `yyyyMMddHHmmss` with no digit after it is judged as if written `yyyyMMdd_HHmmss`:
    `2006-10-20 20.11.54_DSCN1111` becomes `DSCN1111`, and `IMG_20061020_201154` and `20061020201154` nothing. When nothing
    is left out, the stem is kept as it was written, not in the compact form, so `IMG_` stays with a day alone.

    A leading `yyyyMMdd_HHmmssfff_iOS` is a UTC time: it is converted to `zone` and then judged the same way, so
    `20130121_150239000_iOS` becomes nothing at 2013-01-21 16:02:39 in Europe/Warsaw. When it does not match there, it is
    judged at every other offset of whole quarter hours from UTC-12:00 to UTC+14:00, as a phone takes the zone it is in:
    `20150812_134119217_iOS` becomes nothing at 2015-08-12 16:41:19, UTC+3. A leading `WP_yyyyMMdd_nnn` is
    judged as `yyyyMMdd_nnn`, so only the counter is kept: `WP_20061020_001` becomes `001`. A leading
    `WP_yyyyMMdd_HH_mm_ss_SmartShoot` is left out down to `SmartShoot` when its time is from one second before `moment`
    to a minute after it: `WP_20061020_20_12_30_SmartShoot` becomes `SmartShoot` at 20:11:54. Likewise a leading
    `yyyyMMdd_HH_mm_ss_` before `Selfie`, `Pro`, `Smart` or `Rich`, with or without `WP_` in front, is left out when its time is from
    four seconds before `moment` to two minutes after it: `20061020_20_13_10_Selfie` and `WP_20061020_20_13_10_Selfie` become
    `Selfie` at 20:11:54. A stem of only `yyyyMMdd_HH_mm_ss`, as the Lumia Camera app names a photo without a mode, becomes
    nothing within the same window: `20061020_20_11_50` at 20:11:54. A leading `yyyyMMdd HH.mm.ss` is
    judged as `yyyyMMdd_HHmmss`: `20061020 20.11.54` becomes nothing.

    A day and full time match when they are from ten seconds before `moment` to three seconds after it, so the day may be
    the next or the previous one: `20061020_201157_001` becomes `001` at 20:11:54. A lone day must be the day of `moment`.

    A counter followed by `_`, a day or a range of days in one month written `d[-d].M.yyyy` and optionally `_` and a title
    keeps only the counter when the day of `moment` is in that range: `001_15-17.08.2014_Kazimierz` becomes `001` on
    2014-08-16.

    A leading `yyyyMMdd_HHmmssfff` with no digit after it, as the Pixel camera names photos, is a UTC time too: it is
    converted to `zone` only and left out when it then matches, also before a mode after a dot, which is kept without the
    dot: `20061020_181154123` and `20061020_181154123.NIGHT` become nothing and `NIGHT` at 2006-10-20 20:11:54 in
    Europe/Warsaw. When it does not match, the stem is judged as written.

    A `BURSTyyyyMMddHHmmssfff` anywhere in the stem keeps only `BURST` when its day and time match as above:
    `00000IMG_00000_BURST20061020201154123_COVER` becomes `00000IMG_00000_BURST_COVER`. A matching day followed by `-`
    and a counter that ends the stem keeps only the counter: three digits, or one or two no greater than the day, since a
    greater one ends a range of days: `20061020-001` and `20061020-2` become `001` and `2`, `20061020-21` is kept.
    """
    if (burst := _BURST_TIME.fullmatch(stem)) is not None:
        try:
            written = datetime.strptime(burst.group(2), "%Y%m%d%H%M%S")
        except ValueError:
            written = None
        if written is not None and (written - moment.replace(tzinfo=None)).total_seconds() in _TIME_TOLERANCE:
            stem = burst.group(1) + burst.group(3)
    if (album := _DATED_ALBUM.fullmatch(stem)) is not None:
        counter, first, last, month, year = album.group(1, 2, 3, 4, 5)
        try:
            start = date(int(year), int(month), int(first))
            end = date(int(year), int(month), int(last or first))
        except ValueError:
            return stem
        return counter if start <= moment.date() <= end else stem
    if (utc := _UTC_DATE_FORM.fullmatch(stem)) is not None:
        try:
            written = datetime.strptime("".join(utc.group(1, 2, 3, 4, 5, 6)), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return stem
        compact = f"{written.astimezone(zone):%Y%m%d_%H%M%S}" + utc.group(7)
        shortened = without_matching_date(compact, moment, zone)
        if shortened != compact:
            return shortened
        # The phone may have been in another zone: try each real offset that the capture time and the tolerance give.
        naive = written.replace(tzinfo=None)
        for offset in _TIME_TOLERANCE:
            difference = moment.replace(tzinfo=None) + timedelta(seconds=offset) - naive
            if difference and difference % _ZONE_STEP == timedelta(0) and _EARLIEST_OFFSET <= difference <= _LATEST_OFFSET:
                compact = f"{naive + difference:%Y%m%d_%H%M%S}" + utc.group(7)
                if (shortened := without_matching_date(compact, moment, zone)) != compact:
                    return shortened
        return stem
    if (pixel := _PIXEL_UTC_FORM.fullmatch(stem)) is not None:
        try:
            written = datetime.strptime(pixel.group(1), "%Y%m%d_%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            written = None
        if written is not None:
            rest = pixel.group(2)
            # A mode after a dot (.NIGHT) is separated like `_`, so it is kept without the dot.
            compact = f"{written.astimezone(zone):%Y%m%d_%H%M%S}" + ("_" + rest[1:] if rest.startswith(".") else rest)
            if (shortened := without_matching_date(compact, moment, zone)) != compact:
                return shortened
    for pattern, (earliest, latest) in ((_SMART_SHOOT, _SMART_SHOOT_TOLERANCE), (_CAMERA_MODE, _CAMERA_MODE_TOLERANCE)):
        if (saved := pattern.fullmatch(stem)) is not None:
            try:
                written = datetime.strptime(saved.group(1), "%Y%m%d_%H_%M_%S")
            except ValueError:
                return stem
            late = (written - moment.replace(tzinfo=None)).total_seconds()
            return saved.group(2) if earliest <= late <= latest else stem
    if _CAMERA_TIME_COPY.fullmatch(stem) is not None:
        return stem
    if _CAMERA_TIME.fullmatch(stem) is not None:
        try:
            written = datetime.strptime(stem, "%Y%m%d_%H_%M_%S")
        except ValueError:
            return stem
        earliest, latest = _CAMERA_MODE_TOLERANCE
        if earliest <= (written - moment.replace(tzinfo=None)).total_seconds() <= latest:
            return ""
    if (phone := _WINDOWS_PHONE_DAY.fullmatch(stem)) is not None:
        shortened = without_matching_date(phone.group(1), moment, zone)
        return stem if shortened == phone.group(1) else shortened
    for form in _OTHER_DATE_FORMS:
        if (other := form.fullmatch(stem)) is not None:
            year, *parts, rest = other.groups()
            compact = year + "".join(part.zfill(2) for part in parts[:2]) + "_" + "".join(part.zfill(2) for part in parts[2:]) + rest
            shortened = without_matching_date(compact, moment, zone)
            return stem if shortened == compact else shortened
    days = {f"{moment:%Y%m%d}", f"{moment:%d%m%Y}"}
    nearby = [moment + timedelta(seconds=offset) for offset in _TIME_TOLERANCE]
    stamps = {(f"{when:{form}}", f"{when:%H%M%S}") for when in nearby for form in ("%Y%m%d", "%d%m%Y")}
    # Whitespace separates like `_`, which it becomes in the name, so a kept stem gives no format fix later.
    compact = _WHITESPACE.sub("_", stem)
    shortened = _without_leading_days(compact, days, stamps, moment.day)
    return stem if shortened == compact else shortened


def _without_leading_days(stem: str, days: set[str], stamps: set[tuple[str, str]], day_of_month: int) -> str:
    """The stem, whitespace already `_`, without the leading days in `days` and the full times in `stamps` after them.

    `day_of_month` is the day of the name date, which tells a counter after `-` from the last day of a range."""
    while (match := _LEADING_DAY.fullmatch(stem)) is not None:
        day, (separators, digits, rest) = match.group(1), match.group(2, 3, 4)
        # A neighbouring day counts only with its full time; the six-digit branch below checks what follows the time.
        if day not in days and not (separators and (day, digits) in stamps):
            return stem
        if not separators and not digits and (counter := _COUNTER.fullmatch(rest)) is not None:
            stem = counter.group(1) + counter.group(2)
            continue
        if not separators and not digits and (counter := _DOT_COUNTER.fullmatch(rest)) is not None:
            stem = counter.group(1)
            continue
        if not separators and (digits or rest):
            return stem
        if len(digits) == 6:
            if (day, digits) not in stamps:
                return stem
            # A counter in parentheses right after the full time is kept alone, as after a lone day.
            if (counter := _COUNTER.fullmatch(rest)) is not None:
                stem = counter.group(1) + counter.group(2)
                continue
            if rest and rest[0] not in _DATE_SEPARATORS:
                return stem
            stem = rest.lstrip(_DATE_SEPARATORS)
        elif separators == "-" and not rest and day in days and _is_day_counter(digits, day_of_month):
            stem = digits
        elif "-" in separators and digits and digits not in days:
            return stem
        else:
            stem = digits + rest
    return stem


def _is_day_counter(digits: str, day_of_month: int) -> bool:
    """True when digits after a day and `-` are a counter: three digits, or a number no greater than the day, which
    cannot end a range of days in its month."""
    return _DAY_COUNTER.fullmatch(digits) is not None and (len(digits) == 3 or int(digits) <= day_of_month)


def _saved_later(stem: str, moment: datetime) -> bool:
    """True when the stem is only a day and full time, `_` or whitespace between, later than the latest that still repeats
    `moment`."""
    compact = _WHITESPACE.sub("_", stem)
    if _SAVE_TIME.fullmatch(compact) is None:
        return False
    try:
        written = datetime.strptime(compact, "%Y%m%d_%H%M%S")
    except ValueError:
        return False
    return (written - moment.replace(tzinfo=None)).total_seconds() > _TIME_TOLERANCE[-1]


def _saved_later_with_counter(stem: str, moment: datetime) -> bool:
    """True when the stem is only a day and full time followed by `_` and a counter from 01 to 09, later than the latest
    that still repeats `moment` by at most two minutes."""
    if (match := _SAVE_TIME_COUNTER.fullmatch(stem)) is None:
        return False
    try:
        written = datetime.strptime(match.group(1), "%Y%m%d_%H%M%S")
    except ValueError:
        return False
    return _TIME_TOLERANCE[-1] < (written - moment.replace(tzinfo=None)).total_seconds() <= _SAVE_TIME_COUNTER_LATEST


def _without_screenshot_time(stem: str, moment: datetime) -> str | None:
    """`Screenshot` and the rest of the stem when it is a screenshot name whose time is from fifteen seconds before
    `moment` to three seconds after it; None otherwise."""
    if (match := _SCREENSHOT.fullmatch(stem)) is None:
        return None
    try:
        written = datetime.strptime(f"{match.group(1)}_{match.group(2)}", "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    if (written - moment.replace(tzinfo=None)).total_seconds() not in _SCREENSHOT_WINDOW:
        return None
    return f"Screenshot{match.group(3)}"


def _without_dji_mimo_time(stem: str, moment: datetime) -> str | None:
    """The rest of a DJI Mimo name after `dji_mimo_` or of a DJI camera name after `DJI_`, the day and the time when they are
    from ten seconds before `moment` to three seconds after it; None otherwise."""
    if (match := _DJI_MIMO.fullmatch(stem) or _DJI_CAMERA.fullmatch(stem)) is None:
        return None
    try:
        written = datetime.strptime(f"{match.group(1)}_{match.group(2)}", "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    if (written - moment.replace(tzinfo=None)).total_seconds() not in _TIME_TOLERANCE:
        return None
    return match.group(3)


def _without_compact_camera_copy_marker(stem: str, moment: datetime) -> str | None:
    """`IMGyyyyMMddHHmmss` or `VIDyyyyMMddHHmmss` of a copy name when its time is from ten seconds before `moment` to three
    seconds after it, so that the copy gets the original's stem; None otherwise."""
    if (match := _COMPACT_CAMERA_COPY.fullmatch(stem)) is None:
        return None
    try:
        written = datetime.strptime(f"{match.group(2)}_{match.group(3)}", "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    if (written - moment.replace(tzinfo=None)).total_seconds() not in _TIME_TOLERANCE:
        return None
    return match.group(1)


def normalized_name(name: str, moment: datetime, taken: set[str], zone: ZoneInfo = DEFAULT_ZONE) -> str | None:
    """The normalized form of an original name (without a date prefix) for a date, with the lowest free -N suffix.

    A leading date in the stem that only repeats the name date is left out (`without_matching_date`). When nothing else
    remains, the name has no stem: `20261202_230315.JPG` becomes `20261202-230315.jpg`. Without an extension such a stem
    stays, since a bare prefix would not be a prefixed name. A copy marker that ends the stem (whitespace and digits, or
    whitespace and digits in parentheses) is left out together with such a date, unless nothing else would remain:
    `20141026_006 1.jpg` and `20141026_006 (2).jpg` become `20141026-094654-1.006.jpg` next to `20141026-094654.006.jpg`.
    A stem of only `yyyyMMdd_HHmmss` (or `IMG_` or `VID_` before it) that repeats `moment`, followed by whitespace, `_` or `~`
    and a number of one or two digits without a leading zero, or by such a number in parentheses, is left out whole:
    `20210818_145545 1.jpg`, `20211010_154130_1.jpg`, `20200122_171706~2.jpg` and `IMG_20230608_121610_1.jpg` become
    `20210818-145550-1.jpg`, `20211010-154132-1.jpg`, `20200122-171706-1.jpg` and `20230608-121610-1.jpg` next to the originals.
    `taken` holds case-folded names of the other files in the folder. `zone` is the time zone of `moment`, for leading
    dates written in UTC. None when the stem is empty after normalization.

    A stem of only `yyyyMMdd_HHmmss` later than the time that still repeats `moment` is the time a phone gallery saved
    the photo again: it is left out too, so `20171025_181755.jpg` captured at 18:17:10 becomes `20171025-181710-1.jpg`
    next to the original `20171025-181710.jpg`, and `20171218-152933.jpeg` when it is the only version. So is such a stem
    followed by `_` and a counter from `01` to `09` when it is at most two minutes later: `20200905_100800_01.jpg`
    captured at 10:07:34 becomes `20200905-100734.jpg`.

    A screenshot name `Screenshot_yyyyMMdd-HHmmss_app` (or with `_` before the time, and with or without the app) keeps
    only `Screenshot` and the app when its time is up to fifteen seconds before `moment` or three seconds after it:
    `Screenshot_20221019-090628_Maps.jpg` captured at 09:06:39 becomes `20221019-090639.Screenshot_Maps.jpg`.

    A DJI Mimo name `dji_mimo_yyyyMMdd_HHmmss_rest` keeps only `rest` when its day and time are from ten seconds before
    `moment` to three seconds after it: `dji_mimo_20250531_190116_0_1748714238879_photo.jpg` captured at 19:01:16 becomes
    `20250531-190116.0_1748714238879_photo.jpg`. A DJI camera name `DJI_yyyyMMddHHmmss_rest` is judged the same way:
    `DJI_20260301143238_0001_D.MP4` captured at 14:32:39 becomes `20260301-143239.0001_D.mp4`.

    A copy name `IMGyyyyMMddHHmmss N` or `VIDyyyyMMddHHmmss N` (no `_`, a number of one or two digits without a leading zero
    after whitespace or in parentheses) whose time is from ten seconds before `moment` to three seconds after it keeps the
    stem without the marker, as the original has it: `IMG20250329210112 1.jpg` captured at 21:01:12 becomes
    `20250329-210112-1.IMG20250329210112.jpg` next to `20250329-210112.IMG20250329210112.jpg`.
    """
    suffix = PurePosixPath(name).suffix
    stem = _repaired_stem(name[: len(name) - len(suffix)])
    if not stem:
        return None
    prefix = f"{moment:%Y%m%d-%H%M%S}"
    # Before whitespace becomes `_`, since the space before a copy marker sets it apart from the rest of the name.
    saved_later = _saved_later(stem, moment) or _saved_later_with_counter(stem, moment)
    remainder = "" if saved_later else without_matching_date(stem, moment, zone)
    if (screenshot := _without_screenshot_time(stem, moment)) is not None:
        remainder = screenshot
    if (dji := _without_dji_mimo_time(stem, moment)) is not None:
        remainder = dji
    if (copy := _COPY_MARKER.fullmatch(stem)) is not None:
        # A copy of a file whose leading date is left out gets the original's name, and with it the next free -N suffix.
        unmarked = without_matching_date(copy.group(1), moment, zone)
        if unmarked and unmarked != copy.group(1):
            remainder = unmarked
    if (compact := _without_compact_camera_copy_marker(stem, moment)) is not None:
        remainder = compact
    # A copy of a photo whose full time only repeats the capture time gets the capture time alone, with the next free -N.
    if (marked := _FULL_TIME_COPY.fullmatch(stem)) is not None and not without_matching_date(marked.group(1), moment, zone):
        remainder = ""
    rest = suffix.lower() if suffix and not remainder else f".{_WHITESPACE.sub('_', remainder or stem)}{suffix.lower()}"
    proposal, counter = f"{prefix}{rest}", 0
    while proposal.casefold() in taken:
        counter += 1
        proposal = f"{prefix}-{counter}{rest}"
    return proposal


def _is_marked_copy(item: Candidate | Misplaced) -> bool:
    """Whether the file name ends its stem with a copy marker (`20141026_006 1`, `(2)`, `_1` or `~2` after a full time)."""
    if isinstance(item, Misplaced):
        return False
    stem = PurePosixPath(item.name).stem
    return any(pattern.fullmatch(stem) is not None for pattern in (_COPY_MARKER, _FULL_TIME_COPY, _COMPACT_CAMERA_COPY))


def month_folder(moment: datetime) -> str:
    return f"{moment.year:04d}/{moment.month:02d}"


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


def _reported(tags: Mapping[str, object], tag: str) -> set[str]:
    """Stripped, case-folded values of one tag in every group that reports it.

    exiftool quotes every value (StructFormat=JSONQ); numbers are still accepted from versions that ignore that option.
    """
    return {
        str(value).strip().casefold()
        for key, value in tags.items()
        if key.rpartition(":")[2] == tag and isinstance(value, (str, int, float)) and not isinstance(value, bool)
    }


def is_local_time_camera(tags: Mapping[str, object], cameras: Collection[LocalTimeCamera]) -> bool:
    """Whether any reported make together with any reported model names a listed camera."""
    if not cameras:
        return False
    makes, models = _reported(tags, "Make"), _reported(tags, "Model")
    return any(camera.make in makes and camera.model in models for camera in cameras)


def _length(tags: Mapping[str, object]) -> float | None:
    """QuickTime `Duration` in seconds, or None when it is missing, not a number or not positive."""
    duration = tags.get(_DURATION_KEY)
    if not isinstance(duration, (str, int, float)) or isinstance(duration, bool):
        return None
    try:
        length = float(duration)
    except ValueError:
        return None
    return length if 0 < length < float("inf") else None


def _offset_text(offset: timedelta) -> str:
    """An offset from UTC written as UTC+hh:mm or UTC-hh:mm."""
    minutes = abs(offset) // timedelta(minutes=1)
    return f"UTC{'-' if offset < timedelta(0) else '+'}{minutes // 60:02d}:{minutes % 60:02d}"


def _start_in_other_zone(start: datetime, utc: datetime, length: float | None, zone: ZoneInfo, key: str) -> CaptureDate | None:
    """The start time in an Android video name when it is the UTC date `utc` of `key` in another time zone, else None.

    The QuickTime date minus the length, then the date itself, is taken as the start of recording: the name confirms it
    when it is within six seconds of that start at an offset of whole quarter hours from UTC-12:00 to UTC+14:00 other
    than the offset of `zone`, as a phone names the video in the zone it is in on a trip.
    """
    configured = utc.replace(tzinfo=timezone.utc).astimezone(zone).utcoffset()
    starts = [(utc, key)] if length is None else [(utc - timedelta(seconds=length), f"{key} - {_DURATION_KEY}"), (utc, key)]
    for recorded, source in starts:
        difference = start - recorded
        offset = round(difference / _ZONE_STEP) * _ZONE_STEP
        if (
            offset != configured
            and _EARLIEST_OFFSET <= offset <= _LATEST_OFFSET
            and abs((difference - offset).total_seconds()) <= _RECORDING_START_TOLERANCE
        ):
            return CaptureDate(start, f"{source} at {_offset_text(offset)}")
    return None


def _recording_start(name: str, end: datetime, utc: datetime, tags: Mapping[str, object], key: str, zone: ZoneInfo) -> CaptureDate | None:
    """The start time written in the name when the QuickTime date `end` read from `key` confirms it, else None.

    An Android video (`yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss` or `yyyyMMddHHmmss`) is confirmed when `end` minus the length
    is within six seconds of it, or else when the same date in UTC, `utc`, confirms it in another time zone. A voice recording
    `yyyy-MM-dd-HHmmss….m4a` or `yyyy-MM-dd HH-mm-ss….m4a` is confirmed when `end` minus the length is within six seconds of
    it, or when `end` is from a minute before the start to three seconds after it.
    """
    if (android := _RECORDING_START.match(name)) is not None:
        written, form = android.group(1) + android.group(2), "%Y%m%d%H%M%S"
    elif (recorder := _RECORDER_START.match(name)) is not None and name.casefold().endswith(_RECORDER_SUFFIX):
        day, compact, *split = recorder.groups()
        written, form = day + " " + (compact or "".join(split)), "%Y-%m-%d %H%M%S"
    else:
        return None
    try:
        start = datetime.strptime(written, form)
    except ValueError:
        return None
    length = _length(tags)
    if length is not None and abs((end - timedelta(seconds=length) - start).total_seconds()) <= _RECORDING_START_TOLERANCE:
        return CaptureDate(start, f"{key} - {_DURATION_KEY}")
    if android is not None:
        return _start_in_other_zone(start, utc, length, zone, key)
    earliest, latest = _RECORDER_NEAR_START
    if earliest <= (end - start).total_seconds() <= latest:
        return CaptureDate(start, f"file name near {key}")
    return None


def capture_date(
    tags: Mapping[str, object], zone: ZoneInfo, local_cameras: Collection[LocalTimeCamera] = frozenset(), name: str = ""
) -> CaptureDate | None:
    """The capture date from the first usable tag in priority order; filesystem dates are never considered.

    QuickTime dates of a listed camera are local wall-clock time and are used as written instead of converted from UTC.
    A QuickTime date converted from UTC is the end of recording on Android phones: when `name` starts with
    `yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss` or `yyyyMMddHHmmss` and that time is within six seconds of the date minus
    QuickTime `Duration`, the time in the name is the capture time, reported as taken from both tags. When it is not, the
    name time is still the capture time when it is within six seconds of the UTC date minus `Duration`, or of the UTC date
    itself, at another offset of whole quarter hours from UTC-12:00 to UTC+14:00, reported with ` at UTC+hh:mm` after the
    tags, as a phone names a video in the time zone it is in on a trip. Voice recorder exports name an `.m4a`
    recording `yyyy-MM-dd-HHmmss` or `yyyy-MM-dd HH-mm-ss` at its local start and write into QuickTime `CreateDate` either
    the end or a time up to a minute before the start: the time in the name is the capture time when the date minus
    `Duration` is within six seconds of it, or the date itself is from a minute before it to three seconds after it,
    reported as `file name near` the tag.

    An XMP `DateCreated` of exactly 12:00:00 is a day written without its time, as when a wrong video date is corrected
    by hand: UserData `DateTimeOriginal` on the same day, which iPhone videos hold, is the capture time instead.
    """
    if _RIFF_DATE in tags and _RIFF_TIME in tags:
        tags = {**tags, _RIFF_DATE_TIME: f"{tags[_RIFF_DATE]} {tags[_RIFF_TIME]}"}
    local = is_local_time_camera(tags, local_cameras)
    for pattern, utc in _TAG_PRIORITY:
        matches = [(key, pattern.fullmatch(key)) for key in tags]
        keyed = sorted(((int(m.group(1)) if m.groups() else 0, key) for key, m in matches if m is not None))
        for _, key in keyed:
            moment = _parse(tags[key], utc and not local, zone)
            if moment is None:
                continue
            if utc and not local and (recorded := _parse(tags[key], True, _UTC)) is not None:
                if (start := _recording_start(name, moment, recorded, tags, key, zone)) is not None:
                    return start
            if _XMP_DATE_CREATED.fullmatch(key) and moment.time() == _NOON and (later := _same_day_recording(tags, moment, zone)):
                return later
            return CaptureDate(moment, key)
    return None


def _same_day_recording(tags: Mapping[str, object], noon: datetime, zone: ZoneInfo) -> CaptureDate | None:
    """UserData `DateTimeOriginal` when it is on the day of an XMP `DateCreated` written as noon, which holds only the day."""
    if (moment := _parse(tags.get(_USER_DATA_ORIGINAL), False, zone)) is not None and moment.date() == noon.date():
        return CaptureDate(moment, _USER_DATA_ORIGINAL)
    return None


def _folder_names(paths: Sequence[str], folder: str) -> set[str]:
    """Case-folded names of files directly inside a folder of a sorted path list (Windows mounts ignore case)."""
    start, end = bisect.bisect_left(paths, folder + "/"), bisect.bisect_left(paths, folder + "0")
    return {path[len(folder) + 1 :].casefold() for path in paths[start:end] if "/" not in path[len(folder) + 1 :]}


def _prefixed_original(location: Location) -> tuple[datetime, str] | None:
    """Prefix date and original part of a prefixed name in a dated zone that can have a normalized name.

    None without a valid prefix date, or when only an extension-less word follows the prefix (`20200501-120000.JPG`,
    `20200512-230000.README`): such names are left as they are, since the word cannot be told apart from an extension.
    """
    prefixed, moment, rest = split_prefix(location.name)
    if not prefixed or moment is None or "." not in rest:
        return None
    return moment, rest


def format_fix(location: Location, taken: set[str], zone: ZoneInfo = DEFAULT_ZONE) -> str | None:
    """The normalized name of a prefixed file whose prefix month is allowed, when it differs from the current name.

    `taken` holds case-folded names of the other files in the folder (the file's own name excluded).
    """
    parts = _prefixed_original(location)
    if parts is None or not location.allows(parts[0]):
        return None
    name = normalized_name(parts[1], parts[0], taken, zone)
    return name if name is not None and name != location.name else None


type FolderNames = dict[str, set[str]]


def _names_of(folders: FolderNames, paths: Sequence[str], folder: str) -> set[str]:
    """Case-folded names of a folder, built once per run and then extended with the names proposed in it."""
    names = folders.get(folder)
    if names is None:
        names = folders[folder] = _folder_names(paths, folder)
    return names


def find_format_fixes(
    paths: Sequence[str], limit: int = LIST_LIMIT, folders: FolderNames | None = None, zone: ZoneInfo = DEFAULT_ZONE
) -> CandidateLists:
    """Format fixes from sorted paths alone, no metadata: the first `limit` in path order and the total count (design D8).

    Each proposed name is added to `folders`, so no two fixes in a folder get the same name; pass the same mapping to
    `build_lists` so rename proposals avoid them too.
    """
    lists = CandidateLists()
    folders = {} if folders is None else folders
    for path in paths:
        location = locate(path)
        if location.zone not in ("month", "event") or not split_prefix(location.name)[0]:
            continue
        names = _names_of(folders, paths, location.folder)
        own = location.name.casefold()
        names.discard(own)
        fixed = format_fix(location, names, zone)
        names.add(own)
        if fixed is None:
            continue
        names.add(fixed.casefold())
        lists.format_fixes_total += 1
        if len(lists.format_fixes) < limit:
            lists.format_fixes.append(FormatFix(path, fixed))
        else:
            lists.format_fixes_truncated = True
    return lists


def _misplaced(path: str, location: Location, moment: datetime, source_tag: str) -> Misplaced:
    time = moment.isoformat()
    if location.zone == "event":
        months = tuple(f"{year:04d}/{month:02d}" for year, month in location.allowed_months)
        return Misplaced(path, time, None, source_tag, months)
    return Misplaced(path, time, month_folder(moment), source_tag)


def build_lists(
    paths: Sequence[str],
    lookup: Callable[[list[Candidate]], Mapping[str, CaptureDate | None]],
    limit: int = LIST_LIMIT,
    batch_size: int = LOOKUP_BATCH,
    progress: Callable[[CandidateLists], None] | None = None,
    fixes: CandidateLists | None = None,
    folders: FolderNames | None = None,
    zone: ZoneInfo = DEFAULT_ZONE,
) -> CandidateLists:
    """Walk sorted paths, look up capture dates in batches and fill the candidate and misplaced lists to `limit`.

    Format fixes come first, from paths alone (`fixes` with the `folders` names they were computed with, or computed
    here), and are reported through `progress` before any metadata is read. A qualifying file beyond `limit` marks its
    list truncated; the walk stops after the batch in which both metadata lists became truncated. A prefixed file whose
    prefix month is not allowed is misplaced without a lookup. `progress`, if given, receives a copy of the lists after
    each batch, so callers can show partial results during a long first walk.
    """
    folders = {} if folders is None else folders
    lists = fixes.copy() if fixes is not None else find_format_fixes(paths, limit, folders, zone)
    if progress is not None:
        progress(lists.copy())
    pending: list[Candidate | Misplaced] = []

    def add_misplaced(item: Misplaced) -> None:
        if len(lists.misplaced) >= limit:
            lists.misplaced_truncated = True
        else:
            lists.misplaced.append(item)

    def settle(batch: list[Candidate | Misplaced]) -> None:
        to_look_up = [item for item in batch if isinstance(item, Candidate)]
        dates = lookup(to_look_up) if to_look_up else {}
        # A marked copy is named after the files without a marker, so the original takes the name and the copy the next free -N.
        for item in sorted(batch, key=_is_marked_copy):
            if isinstance(item, Misplaced):
                add_misplaced(item)
                continue
            date = dates.get(item.relative_path)
            if date is None:
                continue
            location = item.location
            if not location.allows(date.time):
                add_misplaced(_misplaced(item.relative_path, location, date.time, date.source_tag))
                continue
            names = _names_of(folders, paths, item.folder)
            name = normalized_name(item.name, date.time, names, zone)
            if name is None:
                continue
            if len(lists.rename_candidates) >= limit:
                lists.rename_candidates_truncated = True
                continue
            names.add(name.casefold())
            lists.rename_candidates.append(RenameProposal(item.relative_path, name, date.time.isoformat(), date.source_tag))
        if progress is not None:
            progress(lists.copy())

    looked_up = 0
    for path in paths:
        location = locate(path)
        if location.zone not in ("month", "event"):
            continue
        prefixed, moment, _ = split_prefix(location.name)
        if prefixed:
            if moment is not None and not location.allows(moment):
                pending.append(_misplaced(path, location, moment, "filename"))
            continue
        pending.append(Candidate(path, location.year, location.month, location.name))
        looked_up += 1
        if looked_up >= batch_size:
            settle(pending)
            pending, looked_up = [], 0
            if lists.rename_candidates_truncated and lists.misplaced_truncated:
                return lists
    if pending:
        settle(pending)
    return lists


@dataclass(frozen=True)
class NameRule:
    """The names `rename_media_file` accepts for one file: its normalized name, or the same date, stem and extension with
    any other `-N` suffix that is free in the folder, so proposals of one folder can be applied in any order."""

    expected: str
    prefix: str
    rest: str
    taken: frozenset[str]

    def accepts(self, name: str) -> bool:
        if name == self.expected:
            return True
        match = re.fullmatch(re.escape(self.prefix) + r"-([1-9]\d*)\." + re.escape(self.rest), name)
        return match is not None and name.casefold() not in self.taken


def required_name(
    relative_path: str, capture: Callable[[], CaptureDate | None], folder_names: Callable[[], set[str]], zone: ZoneInfo = DEFAULT_ZONE
) -> NameRule | None:
    """The names `rename_media_file` may give a file (design D4), or None where no naming rule applies.

    `capture` returns the file's capture date and is called only for a name without a date prefix; `folder_names` returns
    the live names of the file's folder; `zone` is the time zone of capture dates. Raises NamingRuleViolation when the file
    may not be renamed at all.
    """
    location = locate(relative_path)
    if location.zone == "free":
        return None
    if location.zone == "reserved":
        raise NamingRuleViolation(f"{relative_path} is directly in a year folder; no naming rule is defined there yet.")
    prefixed, moment, original = split_prefix(location.name)
    if prefixed and moment is None:
        raise NamingRuleViolation(f"{relative_path} starts with a date prefix that is not a valid date; it has no normalized name.")
    if prefixed and "." not in original:
        raise NamingRuleViolation(f"{relative_path} has no extension after its date prefix; such names are left as they are.")
    if moment is None:
        date = capture()
        if date is None:
            raise NamingRuleViolation(f"{relative_path} has no usable capture date in its metadata; it cannot get a date-based name.")
        moment = date.time
    if not location.allows(moment):
        allowed = ", ".join(f"{year:04d}/{month:02d}" for year, month in location.allowed_months)
        raise NamingRuleViolation(
            f"The date of {relative_path} ({moment.isoformat()}) is not allowed in {location.folder} (allowed: {allowed}); "
            "move the file to the right folder first."
        )
    taken = frozenset(name.casefold() for name in folder_names()) - {location.name.casefold()}
    expected = normalized_name(original, moment, set(taken), zone)
    if expected is None:
        raise NamingRuleViolation(f"The name of {relative_path} is empty after normalization; it has no normalized name.")
    if expected == location.name:
        raise NamingRuleViolation(f"{relative_path} already has its normalized name.")
    prefix = f"{moment:%Y%m%d-%H%M%S}"
    rest = expected[len(prefix) :].split(".", 1)[1]
    return NameRule(expected, prefix, rest, taken)
