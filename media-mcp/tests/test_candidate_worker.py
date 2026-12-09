import threading
import time
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from media_server.errors import MediaConfigurationError
from media_server.exiftool import ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.knowledge import FilesObserved, KnowledgeBase, PassCompleted, PathsObservedAbsent
from media_server.libraries import Libraries
from media_server.media_index import FileMetadata
from media_server.normalization import candidate
from media_server.rename_candidates import CandidateWorker, CaptureDateReader


class FakeReader:
    """Returns a DateTimeOriginal per file name from a mutable table; records every read."""

    def __init__(self) -> None:
        self.dates: dict[str, str] = {}
        self.reads: list[str] = []
        self.unavailable = False
        self.gate: threading.Event | None = None
        self.hold: tuple[str, threading.Event] | None = None

    def read_tags(self, paths):
        if self.gate is not None and self.reads:
            self.gate.wait()
        if self.hold is not None and self.hold[0] in {path.name for path in paths}:
            self.hold[1].wait()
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
    view = KnowledgeBase(["family"])
    reader = FakeReader()
    worker = CandidateWorker(view, CaptureDateReader(service, reader, ZoneInfo("Europe/Warsaw")), 0.05, 0.2)
    worker.start()
    yield root, view, reader, worker
    # Release a walk a failed test left waiting, so stop() can join the thread.
    for event in (reader.gate, reader.hold[1] if reader.hold else None):
        if event is not None:
            event.set()
    worker.stop()


def _add(root: Path, view: KnowledgeBase, relative: str) -> None:
    (root / relative).write_bytes(b"x")
    view.handle("family", FilesObserved((FileMetadata(Path(relative).name, relative, 1, "t"),), 0))


def _verify(view: KnowledgeBase) -> None:
    view.handle("family", PassCompleted(0, "2026-12-06T00:00:00+00:00"))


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
    view.handle("family", PathsObservedAbsent(("2020/05/a.jpg",), 0))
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


def test_format_fixes_survive_missing_exiftool(setup) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _add(root, view, "2020/05/20200501-080000.a b.JPG")
    _add(root, view, "2020/05/c.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["state"] == "unavailable")
    response = worker.candidates("family")
    assert response["format_fixes"] == [{"relative_path": "2020/05/20200501-080000.a b.JPG", "proposed_name": "20200501-080000.a_b.jpg"}]
    assert response["format_fixes_total"] == 1 and not response["format_fixes_truncated"]


def _rename(root: Path, view: KnowledgeBase, relative: str, name: str) -> str:
    """Rename a file on disk and in the knowledge base, as the rename tool does; returns the new relative path."""
    destination = str(Path(relative).with_name(name))
    (root / relative).rename(root / destination)
    view.handle("family", PathsObservedAbsent((relative,), 0))
    view.handle("family", FilesObserved((FileMetadata(name, destination, 1, "t"),), 0))
    return destination


def _listed(worker: CandidateWorker) -> list[str]:
    return [item["relative_path"] for item in worker.candidates("family")["rename_candidates"]]


def test_partial_entry_of_a_renamed_file_is_not_returned(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    for index in range(25):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: len(_listed(worker)) == 10)
    _rename(root, view, "2020/05/IMG_00.jpg", "20200501-080000.IMG_00.jpg")
    response = worker.candidates("family")
    assert "2020/05/IMG_00.jpg" not in _listed(worker) and len(response["rename_candidates"]) == 9
    assert not response["current"] and response["rename_candidates_truncated"]
    reader.gate.set()
    _until(lambda: worker.candidates("family")["current"])


def test_complete_entry_of_a_removed_file_is_not_returned(setup) -> None:
    root, view, reader, worker = setup
    reader.dates = {"a.jpg": "2020:05:01 08:00:00", "b.jpg": "2020:05:02 08:00:00", "c.jpg": "2019:01:01 08:00:00"}
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        _add(root, view, f"2020/05/{name}")
    _add(root, view, "2020/05/20200501-080000.x y.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["current"])
    reader.gate = threading.Event()
    reader.dates["d.jpg"] = "2020:05:03 08:00:00"
    _add(root, view, "2020/05/d.jpg")
    view.handle("family", PathsObservedAbsent(("2020/05/a.jpg", "2020/05/c.jpg", "2020/05/20200501-080000.x y.jpg"), 0))
    response = worker.candidates("family")
    assert _listed(worker) == ["2020/05/b.jpg"] and response["misplaced"] == [] and response["format_fixes"] == []
    assert response["format_fixes_total"] == 1 and not response["current"]
    reader.gate.set()
    _until(lambda: worker.candidates("family")["current"])
    assert _listed(worker) == ["2020/05/b.jpg", "2020/05/d.jpg"] and worker.candidates("family")["format_fixes_total"] == 0


def test_renames_during_the_first_computation_restart_it(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    held = threading.Event()
    reader.hold = ("IMG_40.jpg", held)
    for index in range(65):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    # The first batch (IMG_00..19) is read; the walk then waits in the second batch (IMG_20..39).
    _until(lambda: len(_listed(worker)) == 10)
    for index in range(10):
        _rename(root, view, f"2020/05/IMG_{index:02d}.jpg", f"20200501-080000.IMG_{index:02d}.jpg")
    before = len(reader.reads)
    reader.gate.set()
    # The original walk would now wait on IMG_40 with its old list; the restarted walk lists the next ten from cached dates.
    _until(lambda: _listed(worker) == [f"2020/05/IMG_{index:02d}.jpg" for index in range(10, 20)])
    assert worker.candidates("family")["state"] == "computing"
    held.set()
    _until(lambda: worker.candidates("family")["current"])
    assert worker.candidates("family")["state"] == "ready"
    assert _listed(worker) == [f"2020/05/IMG_{index:02d}.jpg" for index in range(10, 20)]
    # No file read before the restart is read again after it.
    assert reader.reads[before:] == [f"IMG_{index:02d}.jpg" for index in range(20, 65)]
    assert len(reader.reads) == len(set(reader.reads)) == 65


def test_format_fixes_are_returned_during_the_first_walk(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    _add(root, view, "2020/05/20200501-080000.a b.jpg")
    for index in range(25):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["rename_candidates_truncated"])
    partial = worker.candidates("family")
    assert partial["state"] == "computing" and partial["format_fixes_total"] == 1
    reader.gate.set()
    _until(lambda: worker.candidates("family")["current"])
    assert worker.candidates("family")["format_fixes_total"] == 1


def test_event_folder_misplaced_entry_has_allowed_months(setup) -> None:
    root, view, reader, worker = setup
    (root / "2020" / "05" / "event").mkdir()
    reader.dates = {"x.jpg": "2020:07:01 08:00:00"}
    _add(root, view, "2020/05/event/x.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["current"])
    assert worker.candidates("family")["misplaced"] == [
        {
            "relative_path": "2020/05/event/x.jpg",
            "capture_time": "2020-07-01T08:00:00",
            "source_tag": "ExifIFD:DateTimeOriginal",
            "allowed_months": ("2020/05", "2020/06"),
        }
    ]


def test_unknown_root_is_rejected(setup) -> None:
    *_, worker = setup
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        worker.candidates("nope")


def test_stop_ends_the_thread(setup) -> None:
    *_, worker = setup
    worker.stop()
    assert not worker._thread.is_alive()


# Single-file capture date lookup for the rename check


def _reader(tmp_path: Path) -> tuple[Path, MediaFileService, FakeReader, CaptureDateReader]:
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    service = MediaFileService(Libraries({"family": root}), tmp_path / "catalog")
    fake = FakeReader()
    return root, service, fake, CaptureDateReader(service, fake, ZoneInfo("Europe/Warsaw"))


def test_capture_date_of_reads_once_and_fills_the_cache(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    assert reader.capture_date_of("family", "2020/05/a.jpg").time.isoformat() == "2020-05-01T08:00:00"
    assert reader.capture_date_of("family", "2020/05/a.jpg").source_tag == "ExifIFD:DateTimeOriginal"
    assert fake.reads == ["a.jpg"] and reader.cached("family", "2020/05/a.jpg")


def test_capture_date_of_uses_an_entry_cached_by_the_list_walk(tmp_path: Path) -> None:
    root, service, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    indexed = service.index_file_info("family", "2020/05/a.jpg")
    assert indexed is not None
    reader.lookup("family", [candidate("2020/05/a.jpg")], {"2020/05/a.jpg": indexed})
    fake.unavailable = True
    assert reader.capture_date_of("family", "2020/05/a.jpg") is not None
    assert fake.reads == ["a.jpg"]


def test_capture_date_of_rereads_a_changed_file(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    reader.capture_date_of("family", "2020/05/a.jpg")
    (root / "2020/05/a.jpg").write_bytes(b"xy")
    fake.dates = {"a.jpg": "2020:05:02 08:00:00"}
    assert reader.capture_date_of("family", "2020/05/a.jpg").time.day == 2
    assert fake.reads == ["a.jpg", "a.jpg"]


def test_capture_date_of_without_usable_date_or_exiftool(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    assert reader.capture_date_of("family", "2020/05/a.jpg") is None
    (root / "2020/05/b.jpg").write_bytes(b"x")
    fake.unavailable = True
    with pytest.raises(ExiftoolUnavailable):
        reader.capture_date_of("family", "2020/05/b.jpg")


def test_live_and_index_records_format_modified_at_identically(tmp_path: Path) -> None:
    root, service, _, _ = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    walked = [item for item in service.walk_index("family") if isinstance(item, FileMetadata)]
    live = FileMetadata(**service.get_file_info("family", "2020/05/a.jpg"))
    assert walked == [live] == [service.index_file_info("family", "2020/05/a.jpg")]


def test_failing_format_fix_pass_reports_unavailable_and_keeps_the_worker(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    from media_server import rename_candidates

    root, view, reader, worker = setup
    monkeypatch.setattr(rename_candidates, "find_format_fixes", lambda *args, **kwargs: 1 / 0)
    _add(root, view, "2020/05/a.jpg")
    _verify(view)
    _until(lambda: worker.candidates("family")["state"] == "unavailable")
    assert worker._thread.is_alive() and "failed" in worker.candidates("family")["error"]
