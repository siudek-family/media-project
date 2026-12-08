import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from media_server.errors import InvalidMediaPath
from media_server.exiftool import ExiftoolClient, ExiftoolFailed, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.libraries import Libraries
from media_server.media_index import FileMetadata
from media_server.normalization import CaptureDate, candidate
from media_server.rename_candidates import CaptureDateReader
from tests.media_fixtures import requires_exiftool, write_mp4, write_png

WARSAW = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def client():
    client = ExiftoolClient(timeout=30)
    yield client
    client.close()


@requires_exiftool
def test_client_reads_date_tags_under_g1_keys(client: ExiftoolClient, tmp_path: Path) -> None:
    png = write_png(tmp_path / "photo.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15", PNG_CreationTime="2019:01:01 00:00:00")
    mp4 = write_mp4(tmp_path / "clip.mp4", datetime(2020, 5, 12, 12, 30, 15), datetime(2020, 5, 12, 12, 30, 16))
    mov = write_mp4(tmp_path / "phone.mov", None, None, Keys_CreationDate="2020:05:12 14:30:15+02:00")
    missing = tmp_path / "missing.jpg"
    tags = client.read_tags([png, mp4, mov, missing])
    assert tags[png] == {"ExifIFD:DateTimeOriginal": "2020:05:12 14:30:15", "PNG:CreationTime": "2019:01:01 00:00:00"}
    assert tags[mp4] == {"QuickTime:CreateDate": "2020:05:12 12:30:15", "Track1:MediaCreateDate": "2020:05:12 12:30:16"}
    assert tags[mov]["Keys:CreationDate"] == "2020:05:12 14:30:15+02:00"
    assert missing not in tags


@requires_exiftool
def test_client_keeps_one_process_and_handles_unicode_names(client: ExiftoolClient, tmp_path: Path) -> None:
    png = write_png(tmp_path / "Zażółć gęślą.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    assert client.read_tags([png])[png] == {"ExifIFD:DateTimeOriginal": "2020:05:12 14:30:15"}
    process = client._process
    assert client.read_tags([png]) and client._process is process
    assert client.read_tags([]) == {}


def test_missing_binary_is_unavailable(tmp_path: Path) -> None:
    client = ExiftoolClient(executable=str(tmp_path / "no-exiftool"))
    with pytest.raises(ExiftoolUnavailable):
        client.read_tags([tmp_path / "a.jpg"])


def test_silent_process_times_out_and_is_restarted(tmp_path: Path) -> None:
    script = tmp_path / "fake-exiftool"
    script.write_text("#!/bin/sh\nexec sleep 30\n")
    script.chmod(0o755)
    client = ExiftoolClient(executable=str(script), timeout=0.2)
    with pytest.raises(ExiftoolUnavailable):
        client.read_tags([tmp_path / "a.jpg"])
    assert client._process is None


@requires_exiftool
def test_crash_mid_request_fails_the_batch_and_next_request_restarts(client: ExiftoolClient, tmp_path: Path) -> None:
    png = write_png(tmp_path / "photo.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    client.read_tags([png])
    assert client._process is not None
    client._process.kill()
    client._process.wait()
    with pytest.raises(ExiftoolFailed):
        client._execute([str(png)])
    assert client.read_tags([png])[png]


# Capture date reader: safety and cache


@pytest.fixture
def service(tmp_path: Path) -> MediaFileService:
    (tmp_path / "media").mkdir()
    return MediaFileService(Libraries({"family": tmp_path / "media"}), tmp_path / "catalog")


class CountingReader:
    def __init__(self, client: ExiftoolClient | None = None) -> None:
        self.client = client
        self.calls: list[list[Path]] = []

    def read_tags(self, paths):
        self.calls.append(list(paths))
        if self.client is None:
            return {path: {"ExifIFD:DateTimeOriginal": "2020:05:12 14:30:15"} for path in paths}
        return self.client.read_tags(paths)


def _record(root: Path, relative: str) -> FileMetadata:
    file_stat = (root / relative).stat()
    return FileMetadata(Path(relative).name, relative, file_stat.st_size, str(file_stat.st_mtime))


@requires_exiftool
def test_unchanged_file_is_not_read_twice(service: MediaFileService, client: ExiftoolClient, tmp_path: Path) -> None:
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    write_png(root / "2020/05/a.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    write_png(root / "2020/05/b.png")
    reader = CountingReader(client)
    dates = CaptureDateReader(service, reader, WARSAW)
    batch = [candidate("2020/05/a.png"), candidate("2020/05/b.png")]
    records = {item.relative_path: _record(root, item.relative_path) for item in batch}
    expected = {"2020/05/a.png": CaptureDate(datetime(2020, 5, 12, 14, 30, 15), "ExifIFD:DateTimeOriginal"), "2020/05/b.png": None}
    assert dates.lookup("family", batch, records) == expected
    assert dates.lookup("family", batch, records) == expected
    assert len(reader.calls) == 1
    changed = {**records, "2020/05/a.png": FileMetadata("a.png", "2020/05/a.png", 1, "later")}
    dates.lookup("family", batch, changed)
    assert [[path.name for path in call] for call in reader.calls[1:]] == [["a.png"]]
    dates.purge("family", {"2020/05/b.png"})
    assert not dates.cached("family", "2020/05/a.png") and dates.cached("family", "2020/05/b.png")


def test_link_candidate_is_not_read(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    (tmp_path / "outside.jpg").write_bytes(b"x")
    os.symlink(tmp_path / "outside.jpg", root / "2020/05/link.jpg")
    (root / "2020/05/real.jpg").write_bytes(b"x")
    reader = CountingReader()
    dates = CaptureDateReader(service, reader, WARSAW)
    batch = [candidate("2020/05/link.jpg"), candidate("2020/05/real.jpg")]
    records = {item.relative_path: FileMetadata(item.name, item.relative_path, 1, "t") for item in batch}
    result = dates.lookup("family", batch, records)
    assert result["2020/05/link.jpg"] is None and result["2020/05/real.jpg"] is not None
    assert [[path.name for path in call] for call in reader.calls] == [["real.jpg"]]


@pytest.mark.parametrize("name", ["new\nline.jpg", "carriage\rreturn.jpg"])
def test_line_breaks_in_names_are_refused(service: MediaFileService, tmp_path: Path, name: str) -> None:
    (tmp_path / "media" / name).write_bytes(b"x")
    with pytest.raises(InvalidMediaPath):
        service.metadata_read_path("family", name)


def test_failed_batch_is_not_cached(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    (root / "2020/05/a.jpg").write_bytes(b"x")

    class FailingReader:
        def read_tags(self, paths):
            raise ExiftoolFailed("simulated")

    dates = CaptureDateReader(service, FailingReader(), WARSAW)
    item = candidate("2020/05/a.jpg")
    records = {item.relative_path: FileMetadata("a.jpg", item.relative_path, 1, "t")}
    assert dates.lookup("family", [item], records) == {item.relative_path: None}
    assert not dates.cached("family", item.relative_path)
