"""Tiny real media files for tests that run exiftool: a 1x1 PNG and a header-only MP4, with tags written by exiftool."""

import calendar
import shutil
import struct
import subprocess
import zlib
from datetime import datetime
from pathlib import Path

import pytest

EXIFTOOL = shutil.which("exiftool")
requires_exiftool = pytest.mark.skipif(EXIFTOOL is None, reason="exiftool is not installed")


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def write_png(path: Path, **tags: str) -> Path:
    """A 1x1 grey PNG; tags such as `EXIF_DateTimeOriginal="2020:05:12 14:30:15"` are written with exiftool."""
    header = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + header + _chunk(b"IDAT", zlib.compress(b"\x00\x80")) + _chunk(b"IEND", b""))
    return write_tags(path, **tags)


def _box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def write_mp4(path: Path, create_utc: datetime | None, media_utc: datetime | None, **tags: str) -> Path:
    """A header-only MP4 whose movie and media headers hold the given UTC times (None writes zero)."""

    def quicktime(moment: datetime | None) -> int:
        return 0 if moment is None else calendar.timegm(moment.timetuple()) + 2082844800

    created, media = quicktime(create_utc), quicktime(media_utc)
    matrix = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    mvhd = _box(
        b"mvhd",
        struct.pack(">IIIII", 0, created, created, 1000, 1000)
        + struct.pack(">IH", 0x10000, 0x100)
        + b"\0" * 10
        + matrix
        + b"\0" * 24
        + struct.pack(">I", 2),
    )
    tkhd = _box(b"tkhd", struct.pack(">IIIIII", 3, created, created, 1, 0, 1000) + b"\0" * 16 + matrix + b"\0" * 8)
    mdhd = _box(b"mdhd", struct.pack(">IIIII", 0, media, media, 1000, 1000) + struct.pack(">HH", 0x55C4, 0))
    hdlr = _box(b"hdlr", b"\0" * 8 + b"vide" + b"\0" * 13)
    moov = _box(b"moov", mvhd + _box(b"trak", tkhd + _box(b"mdia", mdhd + hdlr)))
    path.write_bytes(_box(b"ftyp", b"isom\0\0\x02\0isomiso2mp41") + moov)
    return write_tags(path, **tags)


def write_tags(path: Path, **tags: str) -> Path:
    """Write tags given as GROUP_Tag=value (e.g. Keys_CreationDate) in place."""
    if tags:
        assert EXIFTOOL is not None
        arguments = [f"-{key.replace('_', ':', 1)}={value}" for key, value in tags.items()]
        subprocess.run([EXIFTOOL, "-q", "-q", "-overwrite_original", *arguments, str(path)], check=True)
    return path
