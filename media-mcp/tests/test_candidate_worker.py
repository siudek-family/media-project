import threading
import time
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from media_server.exiftool import ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.knowledge import KnowledgeBase, commands, events
from media_server.media_index import FileMetadata, MediaIndexDiagnostic
from media_server.media_root import MediaRoot
from media_server.normalization import candidate
from media_server.rename_candidates import CandidateWorker, CaptureDateReader, _Quiet, _Scheduled, _Superseded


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
    service = MediaFileService(MediaRoot(root), tmp_path / "catalog")
    view = KnowledgeBase()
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
    view.handle(commands.ReportFilesObserved((FileMetadata(Path(relative).name, relative, 1, "t"),), 0))


def _verify(view: KnowledgeBase) -> None:
    view.handle(commands.ReportPassCompleted(0, "2026-12-06T00:00:00+00:00"))


def test_complete_lists_after_discovery(setup) -> None:
    root, view, reader, worker = setup
    assert worker.candidates()["state"] == "pending"
    reader.dates = {"IMG_1.JPG": "2020:05:12 14:30:15", "IMG_2.jpg": "2019:03:02 10:00:00"}
    _add(root, view, "2020/05/IMG_1.JPG")
    _add(root, view, "2020/05/IMG_2.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["current"])
    response = worker.candidates()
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
    _until(lambda: worker.candidates()["current"])
    _add(root, view, "2020/05/b.jpg")
    assert not worker.candidates()["current"]
    _until(lambda: worker.candidates()["current"])
    assert [item["relative_path"] for item in worker.candidates()["rename_candidates"]] == ["2020/05/a.jpg", "2020/05/b.jpg"]
    assert reader.reads == ["a.jpg", "b.jpg"]
    view.handle(commands.ReportPathsObservedAbsent(("2020/05/a.jpg",), 0))
    _until(lambda: worker.candidates()["current"])
    assert [item["relative_path"] for item in worker.candidates()["rename_candidates"]] == ["2020/05/b.jpg"]


def test_list_beyond_a_hundred_files_is_truncated(setup) -> None:
    root, view, reader, worker = setup
    for index in range(110):
        reader.dates[f"IMG_{index:03d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:03d}.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["current"])
    response = worker.candidates()
    assert len(response["rename_candidates"]) == 100 and response["rename_candidates_truncated"]
    assert response["misplaced"] == [] and not response["misplaced_truncated"]


def test_first_computation_publishes_partial_results(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    for index in range(45):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    # The walk waits in its second batch, so only the 40 files of the first one are listed.
    _until(lambda: len(_listed(worker)) == 40)
    partial = worker.candidates()
    assert partial["state"] == "computing" and not partial["current"] and not partial["rename_candidates_truncated"]
    reader.gate.set()
    _until(lambda: worker.candidates()["current"])
    assert worker.candidates()["state"] == "ready" and len(_listed(worker)) == 45


def test_missing_exiftool_reports_unavailable(setup) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _add(root, view, "2020/05/a.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["state"] == "unavailable")
    response = worker.candidates()
    assert not response["current"] and response["rename_candidates"] == []
    assert "unavailable" in response["error"] and str(root) not in response["error"]


def test_format_fixes_survive_missing_exiftool(setup) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _add(root, view, "2020/05/20200501-080000.a b.JPG")
    _add(root, view, "2020/05/c.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["state"] == "unavailable")
    response = worker.candidates()
    assert response["format_fixes"] == [{"relative_path": "2020/05/20200501-080000.a b.JPG", "proposed_name": "20200501-080000.a_b.jpg"}]
    assert response["format_fixes_total"] == 1 and not response["format_fixes_truncated"]


def _rename(root: Path, view: KnowledgeBase, relative: str, name: str) -> str:
    """Rename a file on disk and in the knowledge base, as the rename tool does; returns the new relative path."""
    destination = str(Path(relative).with_name(name))
    (root / relative).rename(root / destination)
    view.handle(commands.ReportPathsObservedAbsent((relative,), 0))
    view.handle(commands.ReportFilesObserved((FileMetadata(name, destination, 1, "t"),), 0))
    return destination


def _listed(worker: CandidateWorker) -> list[str]:
    return [item["relative_path"] for item in worker.candidates()["rename_candidates"]]


def test_partial_entry_of_a_renamed_file_is_not_returned(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    for index in range(45):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: len(_listed(worker)) == 40)
    _rename(root, view, "2020/05/IMG_00.jpg", "20200501-080000.IMG_00.jpg")
    response = worker.candidates()
    assert "2020/05/IMG_00.jpg" not in _listed(worker) and len(response["rename_candidates"]) == 39
    assert not response["current"] and not response["rename_candidates_truncated"]
    reader.gate.set()
    _until(lambda: worker.candidates()["current"])


def test_complete_entry_of_a_removed_file_is_not_returned(setup) -> None:
    root, view, reader, worker = setup
    reader.dates = {"a.jpg": "2020:05:01 08:00:00", "b.jpg": "2020:05:02 08:00:00", "c.jpg": "2019:01:01 08:00:00"}
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        _add(root, view, f"2020/05/{name}")
    _add(root, view, "2020/05/20200501-080000.x y.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["current"])
    reader.gate = threading.Event()
    reader.dates["d.jpg"] = "2020:05:03 08:00:00"
    _add(root, view, "2020/05/d.jpg")
    view.handle(commands.ReportPathsObservedAbsent(("2020/05/a.jpg", "2020/05/c.jpg", "2020/05/20200501-080000.x y.jpg"), 0))
    response = worker.candidates()
    assert _listed(worker) == ["2020/05/b.jpg"] and response["misplaced"] == [] and response["format_fixes"] == []
    assert response["format_fixes_total"] == 1 and not response["current"]
    reader.gate.set()
    _until(lambda: worker.candidates()["current"])
    assert _listed(worker) == ["2020/05/b.jpg", "2020/05/d.jpg"] and worker.candidates()["format_fixes_total"] == 0


def test_renames_during_the_first_computation_restart_it(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    held = threading.Event()
    reader.hold = ("IMG_080.jpg", held)
    for index in range(175):
        reader.dates[f"IMG_{index:03d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:03d}.jpg")
    _verify(view)
    # The first batch (IMG_000..039) is read; the walk then waits in the second batch (IMG_040..079).
    _until(lambda: len(_listed(worker)) == 40)
    for index in range(40):
        _rename(root, view, f"2020/05/IMG_{index:03d}.jpg", f"20200501-080000.IMG_{index:03d}.jpg")
    before = len(reader.reads)
    reader.gate.set()
    # The original walk would now wait on IMG_080 with its old list; the restarted walk lists the next files from cached dates.
    _until(lambda: _listed(worker) == [f"2020/05/IMG_{index:03d}.jpg" for index in range(40, 80)])
    assert worker.candidates()["state"] == "computing"
    held.set()
    _until(lambda: worker.candidates()["current"])
    assert worker.candidates()["state"] == "ready"
    assert _listed(worker) == [f"2020/05/IMG_{index:03d}.jpg" for index in range(40, 140)]
    # No file read before the restart is read again after it.
    assert reader.reads[before:] == [f"IMG_{index:03d}.jpg" for index in range(40, 175)]
    assert len(reader.reads) == len(set(reader.reads)) == 175


def test_format_fixes_are_returned_during_the_first_walk(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    _add(root, view, "2020/05/20200501-080000.a b.jpg")
    for index in range(45):
        reader.dates[f"IMG_{index:02d}.jpg"] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/IMG_{index:02d}.jpg")
    _verify(view)
    _until(lambda: len(_listed(worker)) == 40)
    partial = worker.candidates()
    assert partial["state"] == "computing" and partial["format_fixes_total"] == 1
    reader.gate.set()
    _until(lambda: worker.candidates()["current"])
    assert worker.candidates()["format_fixes_total"] == 1


def test_event_folder_misplaced_entry_has_allowed_months(setup) -> None:
    root, view, reader, worker = setup
    (root / "2020" / "05" / "event").mkdir()
    reader.dates = {"x.jpg": "2020:07:01 08:00:00"}
    _add(root, view, "2020/05/event/x.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["current"])
    assert worker.candidates()["misplaced"] == [
        {
            "relative_path": "2020/05/event/x.jpg",
            "capture_time": "2020-07-01T08:00:00",
            "source_tag": "ExifIFD:DateTimeOriginal",
            "allowed_months": ("2020/04", "2020/05", "2020/06"),
        }
    ]


def test_response_names_no_root(setup) -> None:
    *_, worker = setup
    assert "root_id" not in worker.candidates()


def test_stop_ends_the_thread(setup) -> None:
    *_, worker = setup
    worker.stop()
    assert not worker._thread.is_alive()


# Lists during discovery, before the first full pass has ended


def _month(root: Path, view: KnowledgeBase, reader: FakeReader, first: int, last: int) -> list[str]:
    """Discover 2020/05/IMG_<first>..<last - 1>.jpg, each with a capture date in May 2020; returns their names."""
    names = [f"IMG_{index:03d}.jpg" for index in range(first, last)]
    for name in names:
        reader.dates[name] = "2020:05:01 08:00:00"
        _add(root, view, f"2020/05/{name}")
    return names


def test_proposals_and_misplaced_files_appear_during_discovery(setup) -> None:
    root, view, reader, worker = setup
    _month(root, view, reader, 0, 110)
    reader.dates["late.jpg"] = "2019:01:01 08:00:00"
    _add(root, view, "2020/05/late.jpg")
    # The misplaced file lies beyond the 100 listed proposals and the first batch of reads.
    _until(lambda: worker.candidates()["misplaced"] != [])
    response = worker.candidates()
    assert _listed(worker) == [f"2020/05/IMG_{index:03d}.jpg" for index in range(100)] and response["rename_candidates_truncated"]
    assert [item["relative_path"] for item in response["misplaced"]] == ["2020/05/late.jpg"]
    time.sleep(0.3)  # Well past the end of the computation: finishing does not make it complete.
    response = worker.candidates()
    assert response["state"] == "computing" and response["computed_revision"] is None
    assert not response["current"] and not response["verified"]
    assert len(reader.reads) == 111


def test_discovery_does_not_abandon_a_running_computation(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    first = _month(root, view, reader, 0, 90)
    _until(lambda: len(_listed(worker)) == 40)
    snapshot = list(reader.reads)
    # Found while the computation waits in its second batch; a restarted walk would read it next.
    reader.dates["A.jpg"] = "2020:05:01 08:00:00"
    _add(root, view, "2020/05/A.jpg")
    time.sleep(0.3)
    reader.gate.set()
    _until(lambda: "2020/05/A.jpg" in _listed(worker))
    # The walk went on to the end of its files; only then did the next one read the new file.
    assert snapshot == first[:40] and reader.reads == [*first, "A.jpg"]
    assert worker.candidates()["state"] == "computing"


def test_partial_results_continue_after_a_provisional_computation(setup) -> None:
    root, view, reader, worker = setup
    _month(root, view, reader, 0, 5)
    _until(lambda: len(_listed(worker)) == 5)
    held = threading.Event()
    reader.hold = ("IMG_050.jpg", held)
    _month(root, view, reader, 5, 60)
    # The next computation waits in its second batch, but what it found in the first one is already listed.
    _until(lambda: len(_listed(worker)) == 40)
    assert "IMG_050.jpg" not in reader.reads
    held.set()
    _verify(view)
    _until(lambda: worker.candidates()["current"])


def test_end_of_discovery_abandons_a_provisional_computation(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    first = _month(root, view, reader, 0, 125)
    _until(lambda: len(_listed(worker)) == 40)
    held = threading.Event()
    reader.hold = ("IMG_080.jpg", held)
    _add(root, view, "2020/05/20200501-080000.a b.jpg")
    _verify(view)
    reader.gate.set()
    # The format fix was found after the running computation started, which would otherwise wait on IMG_080 without it.
    _until(lambda: worker.candidates()["format_fixes_total"] == 1)
    held.set()
    _until(lambda: worker.candidates()["current"])
    assert worker.candidates()["state"] == "ready" and reader.reads == first


def test_rename_during_discovery_restarts_the_computation(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    held = threading.Event()
    reader.hold = ("IMG_080.jpg", held)
    names = _month(root, view, reader, 0, 125)
    _until(lambda: len(_listed(worker)) == 40)
    for name in names[:40]:
        (root / "2020/05" / name).rename(root / f"2020/05/20200501-080000.{name}")
        record = FileMetadata(f"20200501-080000.{name}", f"2020/05/20200501-080000.{name}", 1, "t")
        view.handle(commands.AcknowledgeMutation(f"2020/05/{name}", record.relative_path, record))
    assert _listed(worker) == []
    reader.gate.set()
    _until(lambda: _listed(worker) == [f"2020/05/{name}" for name in names[40:80]])
    assert worker.candidates()["state"] == "computing"
    held.set()
    _until(lambda: len(reader.reads) == 125)
    assert reader.reads == names


def test_provisional_computation_keeps_dates_of_files_not_yet_discovered(setup) -> None:
    root, view, reader, worker = setup
    reader.dates["early.jpg"] = "2020:05:01 08:00:00"
    (root / "2020/05/early.jpg").write_bytes(b"x")
    assert worker.dates.capture_date_of("2020/05/early.jpg") is not None  # As rename_media_file reads it.
    _month(root, view, reader, 0, 5)
    _until(lambda: len(_listed(worker)) == 5)
    time.sleep(0.2)
    assert worker.dates.cached("2020/05/early.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["current"])
    assert not worker.dates.cached("2020/05/early.jpg")


def test_missing_exiftool_is_reported_and_retried_during_discovery(setup) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _month(root, view, reader, 0, 1)
    _until(lambda: worker.candidates()["state"] == "unavailable")
    reader.unavailable = False
    _month(root, view, reader, 1, 2)
    _until(lambda: len(_listed(worker)) == 2)
    assert worker.candidates()["state"] == "computing" and worker.candidates()["error"] is None


def test_failed_index_worker_ends_provisional_lists(setup) -> None:
    root, view, reader, worker = setup
    _month(root, view, reader, 0, 3)
    _until(lambda: len(_listed(worker)) == 3)
    view.handle(commands.ReportWorkerFailed(MediaIndexDiagnostic(".", "worker_failed", "Simulated.")))
    # Nothing would ever complete the lists, so they must not claim to be still computing; nor are they current.
    _until(lambda: worker.candidates()["state"] == "ready")
    response = worker.candidates()
    assert len(_listed(worker)) == 3 and not response["verified"] and not response["current"]


def test_response_pairs_the_state_with_its_error(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    root, view, reader, worker = setup
    reader.unavailable = True
    _add(root, view, "2020/05/20200501-080000.a b.jpg")
    _month(root, view, reader, 0, 1)
    _until(lambda: worker.candidates()["state"] == "unavailable")
    indexed = worker._indexed

    def restarted_meanwhile(relative_path: str) -> bool:
        worker._result.state, worker._result.error = "computing", None  # As the worker does when the next computation starts.
        return indexed(relative_path)

    monkeypatch.setattr(worker, "_indexed", restarted_meanwhile)
    response = worker.candidates()
    assert response["state"] == "unavailable" and response["error"] is not None


# What abandons a computation after discovery


def test_later_full_pass_without_changes_lets_a_computation_finish(setup) -> None:
    root, view, reader, worker = setup
    reader.gate = threading.Event()
    names = [f"IMG_{index:03d}.jpg" for index in range(90)]
    _month(root, view, reader, 0, 90)
    _verify(view)
    _until(lambda: len(_listed(worker)) == 40)
    walks: list[int] = []
    snapshot_paths = view.snapshot_paths
    view.snapshot_paths = lambda: (walks.append(len(reader.reads)), snapshot_paths())[1]
    view.handle(commands.ReportPassStarted())
    _verify(view)
    reader.gate.set()
    _until(lambda: walks != [])
    # The next computation started only after the running one had read every file.
    assert walks[0] == 90 and reader.reads == names
    _until(lambda: worker.candidates()["current"])


def test_scheduling_changes_neither_supersede_nor_delay_a_restart(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [100.0]
    monkeypatch.setattr("media_server.rename_candidates.time.monotonic", lambda: clock[0])
    worker = CandidateWorker(KnowledgeBase(), None, 2.0, 10.0)  # type: ignore[arg-type]

    def at(now: float, change: events.IndexChange) -> object:
        clock[0] = now
        worker.notify(change)
        return worker._debounce

    assert at(100, events.FilesDiscovered()) == _Scheduled(100, 100)
    assert at(101, events.StatusChanged()) == _Scheduled(100, 101)
    # A rename long after the first discovery waits for further renames, not for the cap of the discovery batches.
    assert at(109, events.ContentChanged()) == _Superseded(109, 109)
    assert at(110, events.FilesDiscovered()) == _Superseded(109, 109)
    assert at(110, events.ContentChanged()) == _Superseded(109, 110)
    assert worker._due() == 2.0
    clock[0] = 112
    assert worker._due() is None and worker._debounce == _Quiet()
    assert at(120, events.DiscoveryEnded()) == _Superseded(120, 120)


# Single-file capture date lookup for the rename check


def _reader(tmp_path: Path) -> tuple[Path, MediaFileService, FakeReader, CaptureDateReader]:
    root = tmp_path / "media"
    (root / "2020" / "05").mkdir(parents=True)
    service = MediaFileService(MediaRoot(root), tmp_path / "catalog")
    fake = FakeReader()
    return root, service, fake, CaptureDateReader(service, fake, ZoneInfo("Europe/Warsaw"))


def test_capture_date_of_reads_once_and_fills_the_cache(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    assert reader.capture_date_of("2020/05/a.jpg").time.isoformat() == "2020-05-01T08:00:00"
    assert reader.capture_date_of("2020/05/a.jpg").source_tag == "ExifIFD:DateTimeOriginal"
    assert fake.reads == ["a.jpg"] and reader.cached("2020/05/a.jpg")


def test_capture_date_of_uses_an_entry_cached_by_the_list_walk(tmp_path: Path) -> None:
    root, service, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    indexed = service.index_file_info("2020/05/a.jpg")
    assert indexed is not None
    reader.lookup([candidate("2020/05/a.jpg")], {"2020/05/a.jpg": indexed})
    fake.unavailable = True
    assert reader.capture_date_of("2020/05/a.jpg") is not None
    assert fake.reads == ["a.jpg"]


def test_capture_date_of_rereads_a_changed_file(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    fake.dates = {"a.jpg": "2020:05:01 08:00:00"}
    reader.capture_date_of("2020/05/a.jpg")
    (root / "2020/05/a.jpg").write_bytes(b"xy")
    fake.dates = {"a.jpg": "2020:05:02 08:00:00"}
    assert reader.capture_date_of("2020/05/a.jpg").time.day == 2
    assert fake.reads == ["a.jpg", "a.jpg"]


def test_capture_date_of_without_usable_date_or_exiftool(tmp_path: Path) -> None:
    root, _, fake, reader = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    assert reader.capture_date_of("2020/05/a.jpg") is None
    (root / "2020/05/b.jpg").write_bytes(b"x")
    fake.unavailable = True
    with pytest.raises(ExiftoolUnavailable):
        reader.capture_date_of("2020/05/b.jpg")


def test_live_and_index_records_format_modified_at_identically(tmp_path: Path) -> None:
    root, service, _, _ = _reader(tmp_path)
    (root / "2020/05/a.jpg").write_bytes(b"x")
    walked = [item for item in service.walk_index() if isinstance(item, FileMetadata)]
    live = FileMetadata(**service.get_file_info("2020/05/a.jpg"))
    assert walked == [live] == [service.index_file_info("2020/05/a.jpg")]


def test_failing_format_fix_pass_reports_unavailable_and_keeps_the_worker(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    from media_server import rename_candidates

    root, view, reader, worker = setup
    monkeypatch.setattr(rename_candidates, "find_format_fixes", lambda *args, **kwargs: 1 / 0)
    _add(root, view, "2020/05/a.jpg")
    _verify(view)
    _until(lambda: worker.candidates()["state"] == "unavailable")
    assert worker._thread.is_alive() and "failed" in worker.candidates()["error"]
