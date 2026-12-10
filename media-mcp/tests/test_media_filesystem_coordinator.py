import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from media_server.errors import MediaAccessError
from media_server.filesystem import MediaFileService
from media_server.media_filesystem_coordinator import MediaFilesystemCoordinator, MediaIndexMutationError
from media_server.media_index import FileMetadata, MediaIndexConfiguration, MediaIndexDiagnostic
from media_server.media_root import MediaRoot


def wait_for(predicate, timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for index worker")
        threading.Event().wait(0.002)


def make_coordinator(tmp_path: Path, interval: float = 60, batch: int = 1) -> MediaFilesystemCoordinator:
    root = tmp_path / "media"
    root.mkdir(exist_ok=True)
    catalog = tmp_path / "catalog"
    catalog.mkdir(exist_ok=True)
    service = MediaFileService(MediaRoot(root), catalog)
    return MediaFilesystemCoordinator(service, MediaIndexConfiguration(interval), batch)


def paths(coordinator: MediaFilesystemCoordinator) -> list[str]:
    return coordinator.view.paths()


def state(coordinator: MediaFilesystemCoordinator) -> dict[str, str]:
    return coordinator.view.status()["state"]


def ready(coordinator: MediaFilesystemCoordinator) -> bool:
    return state(coordinator)["name"] == "ready"


def reconcile(coordinator: MediaFilesystemCoordinator) -> None:
    old = coordinator.view.status()["revision"], state(coordinator)
    coordinator.request_reconciliation()
    wait_for(lambda: ready(coordinator) and (coordinator.view.status()["revision"], state(coordinator)) != old)


def test_automatic_incremental_discovery_and_periodic_cycles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path, interval=0.01)
    first_published, release = threading.Event(), threading.Event()
    original = coordinator.service.walk_index
    (tmp_path / "media" / "first").write_bytes(b"x")

    def walk(start: str = ""):
        yield from original(start)
        first_published.set()
        assert release.wait(5)

    monkeypatch.setattr(coordinator.service, "walk_index", walk)
    coordinator.start()
    try:
        assert first_published.wait(5)
        assert paths(coordinator) == ["first"]
        assert state(coordinator) == {"name": "scanning"}
        release.set()
        wait_for(lambda: ready(coordinator))
        (tmp_path / "media" / "second").write_bytes(b"x")
        wait_for(lambda: paths(coordinator) == ["first", "second"])
    finally:
        release.set()
        coordinator.stop()
    assert not coordinator.running
    assert sorted(path.name for path in tmp_path.iterdir()) == ["catalog", "media"]


def test_pass_after_success_is_reconciling_and_stays_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path, interval=3600)
    (tmp_path / "media" / "first").write_bytes(b"x")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        first = state(coordinator)["verified_at"]
        walking, release = threading.Event(), threading.Event()
        original = coordinator.service.walk_index

        def blocked(start: str = ""):
            yield from original(start)
            walking.set()
            assert release.wait(5)

        monkeypatch.setattr(coordinator.service, "walk_index", blocked)
        coordinator.request_reconciliation()
        assert walking.wait(5)
        assert state(coordinator) == {"name": "reconciling", "verified_at": first, "lists_checked_at": first}
        assert coordinator.view.stats()["state"]["name"] == "reconciling"
        release.set()
        wait_for(lambda: ready(coordinator) and state(coordinator)["verified_at"] != first)
    finally:
        release.set()
        coordinator.stop()


def test_interval_runs_after_a_cycle_that_outlasts_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    interval = 0.5
    coordinator = make_coordinator(tmp_path, interval=interval)
    started, release = threading.Event(), threading.Event()
    walks: list[float] = []
    original = coordinator.service.walk_index

    def slow_first(start: str = ""):
        walks.append(time.monotonic())
        yield from original(start)
        if not started.is_set():
            started.set()
            assert release.wait(5)

    monkeypatch.setattr(coordinator.service, "walk_index", slow_first)
    coordinator.start()
    try:
        assert started.wait(5)
        threading.Event().wait(2 * interval)
        released = time.monotonic()
        release.set()
        wait_for(lambda: len(walks) >= 2)
        assert walks[1] - released >= 0.8 * interval
    finally:
        release.set()
        coordinator.stop()


@pytest.mark.parametrize("interval", [60, 1e100])
def test_external_changes_and_markers_converge_by_reconciliation(tmp_path: Path, interval: float) -> None:
    coordinator = make_coordinator(tmp_path, interval=interval)
    root = tmp_path / "media"
    (root / "a").write_bytes(b"x")
    (root / "deleted").write_bytes(b"x")
    (root / "album").mkdir()
    (root / "album" / "file").write_bytes(b"x")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        assert coordinator.view.status()["errors"] == []
        (root / "a").write_bytes(b"modified")
        (root / "deleted").unlink()
        (root / "album").rename(root / "renamed")
        (root / "created").write_bytes(b"x")
        reconcile(coordinator)
        assert paths(coordinator) == ["a", "created", "renamed/file"]
        assert getattr(coordinator.view.record("a"), "size_bytes", None) == 8
        (root / "a").rename(root / "renamed" / "moved")
        (root / "created").rename(root / "new_name")
        reconcile(coordinator)
        assert paths(coordinator) == ["new_name", "renamed/file", "renamed/moved"]
        (root / "renamed" / "no_media.json").write_text("{}")
        reconcile(coordinator)
        assert paths(coordinator) == ["new_name"]
        (root / "renamed" / "no_media.json").unlink()
        reconcile(coordinator)
        assert paths(coordinator) == ["new_name", "renamed/file", "renamed/moved"]
    finally:
        coordinator.stop()


def test_incomplete_root_retains_records_until_a_complete_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    (root / "keep").write_bytes(b"x")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        (root / "keep").unlink()
        original = coordinator.service.walk_index

        def failed(start: str = ""):
            yield FileMetadata("observed", "observed", 1, "now")
            yield MediaIndexDiagnostic("missing", "incomplete", "Simulated inaccessible directory.")

        monkeypatch.setattr(coordinator.service, "walk_index", failed)
        coordinator.request_reconciliation()
        wait_for(lambda: state(coordinator)["name"] == "degraded")
        assert paths(coordinator) == ["keep", "observed"]
        assert "verified_at" not in state(coordinator)
        monkeypatch.setattr(coordinator.service, "walk_index", original)
        root.rmdir()
        degraded = state(coordinator)
        coordinator.request_reconciliation()
        wait_for(lambda: state(coordinator)["name"] == "degraded" and state(coordinator) != degraded)
        assert paths(coordinator) == ["keep", "observed"]
        assert coordinator.view.status()["errors"][0]["code"] == "unavailable"
        root.mkdir()
        reconcile(coordinator)
        assert paths(coordinator) == []
    finally:
        coordinator.stop()


def test_acknowledged_rename_and_moves_change_eligibility(tmp_path: Path) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    (root / "source").write_bytes(b"x")
    (root / "excluded").mkdir()
    (root / "excluded" / "no_media.json").write_text("{}")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        destination = coordinator.service.rename_media_file("source", "renamed")
        coordinator.acknowledge_mutation("source", destination)
        assert paths(coordinator) == ["renamed"]
        destination = coordinator.service.move_media_file("renamed", "excluded")
        coordinator.acknowledge_mutation("renamed", destination)
        assert paths(coordinator) == []
        destination = coordinator.service.move_media_file("excluded/renamed", ".")
        coordinator.acknowledge_mutation("excluded/renamed", destination)
        assert paths(coordinator) == ["renamed"]
    finally:
        coordinator.stop()


def pending(coordinator: MediaFilesystemCoordinator) -> bool:
    with coordinator._queue_lock:
        return bool(coordinator._commands)


@pytest.mark.parametrize("phase", ["observation", "pruning"])
@pytest.mark.parametrize("operation", ["rename", "move"])
def test_mutation_cannot_be_undone_by_older_batches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, operation: str) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    destination = "album/source" if operation == "move" else "destination"
    if operation == "move":
        (root / "album").mkdir()
    (root / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    pool = ThreadPoolExecutor(max_workers=1)
    if phase == "observation":
        original_walk = coordinator.service.walk_index

        def walk(start: str = ""):
            stale = coordinator.service.index_file_info("source")
            paused.set()
            assert release.wait(5)
            yield stale
            yield from original_walk(start)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
    else:
        (root / destination).write_bytes(b"old")
    coordinator.start()
    try:
        if phase == "pruning":
            wait_for(lambda: ready(coordinator))
            (root / destination).unlink()
            original_paths = coordinator.view.paths

            def snapshot(prefix: str = ""):
                result = original_paths(prefix)
                if destination in result and not paused.is_set():
                    paused.set()
                    assert release.wait(5)
                return result

            monkeypatch.setattr(coordinator.view, "paths", snapshot)
            coordinator.request_reconciliation()
        assert paused.wait(5)
        if operation == "move":
            assert coordinator.service.move_media_file("source", "album") == destination
        else:
            coordinator.service.rename_media_file("source", destination)
        acknowledgement = pool.submit(coordinator.acknowledge_mutation, "source", destination)
        wait_for(lambda: pending(coordinator))
        release.set()
        acknowledgement.result(timeout=5)
        wait_for(lambda: ready(coordinator))
        assert paths(coordinator) == [destination]
    finally:
        release.set()
        coordinator.stop()
        pool.shutdown()


def test_successful_pass_removes_unseen_paths_except_newer_mutations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    for name in ("gone", "source", "stays"):
        (root / name).write_bytes(b"x")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        assert paths(coordinator) == ["gone", "source", "stays"]
        (root / "gone").unlink()
        paused, release = threading.Event(), threading.Event()
        original_walk = coordinator.service.walk_index

        def walk(start: str = ""):
            yield from original_walk(start)
            paused.set()
            assert release.wait(5)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        coordinator.request_reconciliation()
        assert paused.wait(5)
        # The pass has observed "source" but not "moved"; the acknowledged mutation is newer and must survive pruning.
        coordinator.service.rename_media_file("source", "moved")
        with ThreadPoolExecutor(max_workers=1) as pool:
            acknowledgement = pool.submit(coordinator.acknowledge_mutation, "source", "moved")
            wait_for(lambda: pending(coordinator))
            release.set()
            acknowledgement.result(timeout=5)
        wait_for(lambda: ready(coordinator))
        assert paths(coordinator) == ["moved", "stays"]
    finally:
        coordinator.stop()


@pytest.mark.parametrize("failure", [OSError("simulated metadata failure"), MediaAccessError("simulated access failure")])
def test_partial_success_keeps_filesystem_outcome_and_recovers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    (root / "source").write_bytes(b"x")
    recovery, release = threading.Event(), threading.Event()
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        original_walk = coordinator.service.walk_index

        def walk(start: str = ""):
            recovery.set()
            assert release.wait(5)
            yield from original_walk(start)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        original_info = coordinator.service.index_file_info

        def info(*args):
            raise failure

        monkeypatch.setattr(coordinator.service, "index_file_info", info)
        coordinator.service.rename_media_file("source", "destination")
        with pytest.raises(MediaIndexMutationError, match="Filesystem operation succeeded but indexing failed"):
            coordinator.acknowledge_mutation("source", "destination")
        assert recovery.wait(5)
        assert paths(coordinator) == ["source"]
        assert not (root / "source").exists()
        assert (root / "destination").read_bytes() == b"x"
        assert state(coordinator) == {"name": "error"}
        monkeypatch.setattr(coordinator.service, "index_file_info", original_info)
        release.set()
        wait_for(lambda: ready(coordinator) and paths(coordinator) == ["destination"])
    finally:
        release.set()
        coordinator.stop()


def test_shutdown_stops_worker(tmp_path: Path) -> None:
    coordinator = make_coordinator(tmp_path)
    coordinator.start()
    wait_for(lambda: ready(coordinator))
    coordinator.stop()
    assert not coordinator.running
    assert not any(thread.name == "media-index" for thread in threading.enumerate())
    with pytest.raises(MediaIndexMutationError, match="unavailable"):
        coordinator.acknowledge_mutation("source", "destination")
    assert not coordinator._commands
