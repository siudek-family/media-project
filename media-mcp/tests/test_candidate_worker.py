import threading
import time
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from media_server.errors import MediaConfigurationError
from media_server.exiftool import ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.index import FileMetadata, IndexView
from media_server.libraries import Libraries
from media_server.rename_candidates import CandidateWorker, CaptureDateReader


class FakeReader:
    """Returns a DateTimeOriginal per file name from a mutable table; records every read."""

    def __init__(self) -> None:
        self.dates: dict[str, str] = {}
        self.reads: list[str] = []
        self.unavailable = False
        self.gate: threading.Event | None = None

    def read_tags(self, paths):
        if self.gate is not None and self.reads:
            self.gate.wait()
        if self.unavailable:
            raise ExiftoolUnavailable("exiftool cannot be started: No such file or directory")
        self.reads.extend(path.name for path in paths)
        return {path: ({"ExifIFD:DateTimeOriginal": self.dates[path.name]} if path.name in self.dates else {}) for path in paths}


def _until(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("condition not reached")
        time.sleep(0.01)


@pytest.fixture
def setup(tmp_path: Path):
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    service = MediaFileService(Libraries({"family": root}), tmp_path / "catalog")
    view = IndexView(["family"])
    reader = FakeReader()
    worker = CandidateWorker(view, CaptureDateReader(service, reader, ZoneInfo("Europe/Warsaw")), 0.05, 0.2)
    worker.start()
    yield root, view, reader, worker
    worker.stop()


def _add(root: Path, view: IndexView, relative: str) -> None:
    (root / relative).write_bytes(b"x")
    view.publish("family", (FileMetadata(Path(relative).name, relative, 1, "t"),))


def _verify(view: IndexView) -> None:
    view.activity("family", "ready", verified=True, timestamp="2026-12-06T00:00:00+00:00")


def test_lists_wait_for_first_verified_pass_then_appear(setup) -> None:
    root, view, reader, worker = setup
    reader.dates = {"IMG_1.JPG": "2020:05:12 14:30:15", "IMG_2.jpg": "2019:03:02 10:00:00"}
    _add(root, view, "2020/05/IMG_1.JPG")
    _add(root, view, "2020/05/IMG_2.jpg")
    time.sleep(0.3)
    assert reader.reads == []
    assert worker.candidates("family")["state"] == "pending"
    _verify(view)
    _until(lambda: worker.candidates("family")["current"])
    response = worker.candidates("family")
    assert response["rename_candidates"] == [
        {
            "relative_path": "2020/05/IMG_1.JPG",
            "proposed_name": "20200512-143015.IMG_1.jpg",
            "capture_time": "2020-05-12T14:30:15",
            "source_tag": "ExifIFD:DateTimeOriginal",
        }
    ]
    assert response["misplaced"] == [
        {
            "relative_path": "2020/05/IMG_2.jpg",
            "capture_time": "2019-03-02T10:00:00",
            "expected_folder": "2019/03",
            "source_tag": "ExifIFD:DateTimeOriginal",
        }
    ]
    assert response["state"] == "ready" and response["verified"] and response["error"] is None
    assert response["computed_revision"] == response["index_revision"]


def test_published_change_triggers_recompute_and_reads_only_new_files(setup) -> None:
    root, view, reader, worker = setup
    reader.dates = {"a.jpg": "2020:05:01 08:00:00", "b.jpg": "2020:05:02 08:00:00"}
    _add(root, view, "2020/05/a.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["current"])
    _add(root, view, "2020/05/b.jpg")
    assert not worker.candidates("family")["current"]
    _until(lambda: worker.candidates("family")["current"])
    assert [item["relative_path"] for item in worker.candidates("family")["rename_candidates"]] == ["2020/05/a.jpg", "2020/05/b.jpg"]
    assert reader.reads == ["a.jpg", "b.jpg"]
    view.publish("family", removed=("2020/05/a.jpg",))
    _until(lambda: worker.candidates("family")["current"])
    assert [item["relative_path"] for item in worker.candidates("family")["rename_candidates"]] == ["2020/05/b.jpg"]


def test_list_beyond_ten_files_is_truncated(setup) -> None:
    root, view, reader, worker = setup
    for index in range(15):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["current"])
    response = worker.candidates("family")
    assert len(response["rename_candidates"]) == 10 and response["rename_candidates_truncated"]
    assert response["misplaced"] == [] and not response["misplaced_truncated"]


def test_first_computation_publishes_partial_results(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    for index in range(25):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["rename_candidates_truncated"])
    partial = worker.candidates("family")
    assert partial["state"] == "computing" and not partial["current"] and len(partial["rename_candidates"]) == 10
    reader.gate.set()
    _until(lambda: worker.candidates("family")["current"])
    assert worker.candidates("family")["state"] == "ready"


def test_missing_exiftool_reports_unavailable(setup) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _add(root, view, "2020/05/a.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["state"] == "unavailable")
    response = worker.candidates("family")
    assert not response["current"] and response["rename_candidates"] == []
    assert "unavailable" in response["error"] and str(root) not in response["error"]


def test_unknown_root_is_rejected(setup) -> None:
    *_, worker = setup
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        worker.candidates("nope")


def test_stop_ends_the_thread(setup) -> None:
    *_, worker = setup
    worker.stop()
    assert not worker._thread.is_alive()
