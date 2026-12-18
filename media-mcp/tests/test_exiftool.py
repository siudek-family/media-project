import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from media_server.errors import InvalidMediaPath
from media_server.exiftool import ExiftoolClient, ExiftoolFailed, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.media_index import FileMetadata
from media_server.media_root import MediaRoot
from media_server.normalization import CaptureDate, LocalTimeCamera, candidate, capture_date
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
    camera = write_mp4(
        tmp_path / "DSCN1853.MOV", datetime(2006, 12, 31, 23, 52, 57), None, UserData_Make="NIKON DIGITAL CAMERA", UserData_Model="S3"
    )
    missing = tmp_path / "missing.jpg"
    tags = client.read_tags([png, mp4, mov, camera, missing])
    assert tags[png] == {"ExifIFD:DateTimeOriginal": "2020:05:12 14:30:15", "PNG:CreationTime": "2019:01:01 00:00:00"}
    assert tags[mp4] == {
        "QuickTime:CreateDate": "2020:05:12 12:30:15",
        "Track1:MediaCreateDate": "2020:05:12 12:30:16",
        "QuickTime:Duration": "1",
    }
    assert tags[mov]["Keys:CreationDate"] == "2020:05:12 14:30:15+02:00"
    assert tags[camera]["UserData:Make"] == "NIKON DIGITAL CAMERA" and tags[camera]["UserData:Model"] == "S3"
    assert missing not in tags


@requires_exiftool
def test_android_video_read_by_exiftool_gets_the_start_time_from_its_name(client: ExiftoolClient, tmp_path: Path) -> None:
    # The fixture video lasts one second, so the recording that ended at 14:30:15 local time started at 14:30:14.
    mp4 = write_mp4(tmp_path / "VID_20200512_143014.mp4", datetime(2020, 5, 12, 12, 30, 15), None)
    tags = client.read_tags([mp4])[mp4]
    assert capture_date(tags, WARSAW, name=mp4.name) == CaptureDate(
        datetime(2020, 5, 12, 14, 30, 14), "QuickTime:CreateDate - QuickTime:Duration"
    )


@requires_exiftool
def test_added_xmp_date_wins_and_keeps_the_video_date(client: ExiftoolClient, tmp_path: Path) -> None:
    recorded = datetime(2022, 7, 31, 22, 17, 58)
    mp4 = write_mp4(tmp_path / "clip.mp4", recorded, recorded, **{"XMP-photoshop_DateCreated": "2022-07-31T22:17:28+02:00"})
    tags = client.read_tags([mp4])[mp4]
    assert tags["QuickTime:CreateDate"] == tags["Track1:MediaCreateDate"] == "2022:07:31 22:17:58"
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2022, 7, 31, 22, 17, 28), "XMP-photoshop:DateCreated")


@requires_exiftool
def test_userdata_date_of_a_converted_video_is_read(client: ExiftoolClient, tmp_path: Path) -> None:
    converted = datetime(2020, 11, 9, 11, 0, 28)
    mp4 = write_mp4(tmp_path / "clip.mp4", converted, converted, UserData_DateTimeOriginal="2019:08:10 17:51:36+03:00")
    tags = client.read_tags([mp4])[mp4]
    assert tags["UserData:DateTimeOriginal"] == "2019:08:10 17:51:36+03:00"
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2019, 8, 10, 17, 51, 36), "UserData:DateTimeOriginal")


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
    return MediaFileService(MediaRoot(tmp_path / "media"), tmp_path / "catalog")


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
    assert dates.lookup(batch, records) == expected
    assert dates.lookup(batch, records) == expected
    assert len(reader.calls) == 1
    changed = {**records, "2020/05/a.png": FileMetadata("a.png", "2020/05/a.png", 1, "later")}
    dates.lookup(batch, changed)
    assert [[path.name for path in call] for call in reader.calls[1:]] == [["a.png"]]
    dates.purge({"2020/05/b.png"})
    assert not dates.cached("2020/05/a.png") and dates.cached("2020/05/b.png")


@requires_exiftool
def test_listed_camera_quicktime_date_is_kept_and_others_converted(
    service: MediaFileService, client: ExiftoolClient, tmp_path: Path
) -> None:
    root = tmp_path / "media"
    (root / "2006" / "12").mkdir(parents=True)
    raw = datetime(2006, 12, 31, 23, 52, 57)
    write_mp4(root / "2006/12/DSCN1853.MOV", raw, None, UserData_Make="NIKON DIGITAL CAMERA", UserData_Model="S3")
    write_mp4(root / "2006/12/DSCN0001.MOV", raw, None, UserData_Make="NIKON DIGITAL CAMERA", UserData_Model="S10")
    dates = CaptureDateReader(service, client, WARSAW, frozenset({LocalTimeCamera("NIKON DIGITAL CAMERA", "S3")}))
    batch = [candidate("2006/12/DSCN1853.MOV"), candidate("2006/12/DSCN0001.MOV")]
    records = {item.relative_path: _record(root, item.relative_path) for item in batch}
    result = dates.lookup(batch, records)
    assert result["2006/12/DSCN1853.MOV"] == CaptureDate(raw, "QuickTime:CreateDate")
    assert result["2006/12/DSCN0001.MOV"] == CaptureDate(datetime(2007, 1, 1, 0, 52, 57), "QuickTime:CreateDate")
    fresh = CaptureDateReader(service, client, WARSAW, frozenset({LocalTimeCamera("NIKON DIGITAL CAMERA", "S3")}))
    assert fresh.capture_date_of("2006/12/DSCN1853.MOV") == CaptureDate(raw, "QuickTime:CreateDate")


@requires_exiftool
def test_numeric_looking_model_keeps_its_digits(client: ExiftoolClient, tmp_path: Path) -> None:
    mov = write_mp4(tmp_path / "clip.mov", datetime(2006, 12, 31, 23, 52, 57), None, UserData_Make="Acme", UserData_Model="1.50")
    tags = client.read_tags([mov])[mov]
    assert tags["UserData:Model"] == "1.50"
    assert capture_date(tags, WARSAW, frozenset({LocalTimeCamera("Acme", "1.50")})).time == datetime(2006, 12, 31, 23, 52, 57)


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
    result = dates.lookup(batch, records)
    assert result["2020/05/link.jpg"] is None and result["2020/05/real.jpg"] is not None
    assert [[path.name for path in call] for call in reader.calls] == [["real.jpg"]]


@pytest.mark.parametrize("name", ["new\nline.jpg", "carriage\rreturn.jpg"])
def test_line_breaks_in_names_are_refused(service: MediaFileService, tmp_path: Path, name: str) -> None:
    (tmp_path / "media" / name).write_bytes(b"x")
    with pytest.raises(InvalidMediaPath):
        service.metadata_read_path(name)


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
    assert dates.lookup([item], records) == {item.relative_path: None}
    assert not dates.cached(item.relative_path)
