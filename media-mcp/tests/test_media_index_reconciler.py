import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from media_server.errors import MediaAccessError
from media_server.filesystem import MediaFileService
from media_server.libraries import Libraries
from media_server.media_index import FileMetadata, MediaIndexConfiguration, MediaIndexDiagnostic
from media_server.media_index_reconciler import MediaIndexMutationError, MediaIndexReconciler


def wait_for(predicate, timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for index worker")
        threading.Event().wait(0.002)


def make_coordinator(tmp_path: Path, roots: dict[str, Path] | None = None, interval: float = 60, batch: int = 1) -> MediaIndexReconciler:
    if roots is None:
        root = tmp_path / "media"
        root.mkdir(exist_ok=True)
        roots = {"family": root}
    catalog = tmp_path / "catalog"
    catalog.mkdir(exist_ok=True)
    service = MediaFileService(Libraries(roots), catalog)
    return MediaIndexReconciler(service, MediaIndexConfiguration(interval), batch)


def paths(coordinator: MediaIndexReconciler, root: str = "family") -> list[str]:
    return coordinator.view.paths(root)


def ready(coordinator: MediaIndexReconciler, root: str = "family") -> bool:
    return coordinator.view.status(root)["state"] == "ready"


def reconcile(coordinator: MediaIndexReconciler, root: str = "family") -> None:
    old = coordinator.view.status(root)["last_successful_reconciliation_at"]
    coordinator.request_reconciliation()
    wait_for(lambda: ready(coordinator, root) and coordinator.view.status(root)["last_successful_reconciliation_at"] != old)


def test_automatic_incremental_discovery_and_periodic_cycles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path, interval=0.01)
    first_published, release = threading.Event(), threading.Event()
    original = coordinator.service.walk_index
    (tmp_path / "media" / "first").write_bytes(b"x")

    def walk(root_id: str, start: str = ""):
        yield from original(root_id, start)
        first_published.set()
        assert release.wait(5)

    monkeypatch.setattr(coordinator.service, "walk_index", walk)
    coordinator.start()
    try:
        assert first_published.wait(5)
        assert paths(coordinator) == ["first"]
        status = coordinator.view.status("family")
        assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("scanning", False, None)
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
        first = coordinator.view.status("family")["last_successful_reconciliation_at"]
        walking, release = threading.Event(), threading.Event()
        original = coordinator.service.walk_index

        def blocked(root_id: str, start: str = ""):
            yield from original(root_id, start)
            walking.set()
            assert release.wait(5)

        monkeypatch.setattr(coordinator.service, "walk_index", blocked)
        coordinator.request_reconciliation("family")
        assert walking.wait(5)
        status = coordinator.view.status("family")
        assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("reconciling", True, first)
        assert coordinator.view.stats("family")["verified"] is True
        release.set()
        wait_for(lambda: ready(coordinator) and coordinator.view.status("family")["last_successful_reconciliation_at"] != first)
        assert coordinator.view.status("family")["verified"] is True
    finally:
        release.set()
        coordinator.stop()


def test_interval_runs_after_a_cycle_that_outlasts_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    interval = 0.5
    coordinator = make_coordinator(tmp_path, interval=interval)
    started, release = threading.Event(), threading.Event()
    walks: list[float] = []
    original = coordinator.service.walk_index

    def slow_first(root_id: str, start: str = ""):
        walks.append(time.monotonic())
        yield from original(root_id, start)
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
        assert coordinator.view.status("family")["errors"] == []
        (root / "a").write_bytes(b"modified")
        (root / "deleted").unlink()
        (root / "album").rename(root / "renamed")
        (root / "created").write_bytes(b"x")
        reconcile(coordinator)
        assert paths(coordinator) == ["a", "created", "renamed/file"]
        assert getattr(coordinator.view.record("family", "a"), "size_bytes", None) == 8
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


def test_incomplete_root_retains_records_and_other_roots_continue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    (one / "keep").write_bytes(b"x")
    coordinator = make_coordinator(tmp_path, {"one": one, "two": two})
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator, "one") and ready(coordinator, "two"))
        historical = coordinator.view.status("one")["last_successful_reconciliation_at"]
        (one / "keep").unlink()
        original = coordinator.service.walk_index

        def failed(root_id: str, start: str = ""):
            if root_id == "one":
                yield FileMetadata("observed", "observed", 1, "now")
                yield MediaIndexDiagnostic("one", "missing", "incomplete", "Simulated inaccessible directory.")
            else:
                yield from original(root_id, start)

        monkeypatch.setattr(coordinator.service, "walk_index", failed)
        (two / "new").write_bytes(b"x")
        reconcile(coordinator, "two")
        assert paths(coordinator, "one") == ["keep", "observed"]
        status = coordinator.view.status("one")
        assert status["state"] == "degraded"
        assert status["verified"] is False
        assert status["last_successful_reconciliation_at"] == historical
        assert paths(coordinator, "two") == ["new"]
        monkeypatch.setattr(coordinator.service, "walk_index", original)
        one.rmdir()
        reconcile(coordinator, "two")
        assert paths(coordinator, "one") == ["keep", "observed"]
        assert coordinator.view.status("one")["state"] == "degraded"
        one.mkdir()
        reconcile(coordinator, "one")
        assert paths(coordinator, "one") == []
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
        destination = coordinator.service.rename_media_file("family", "source", "renamed")
        coordinator.acknowledge_mutation("family", "source", destination)
        assert paths(coordinator) == ["renamed"]
        destination = coordinator.service.move_media_file("family", "renamed", "excluded/file")
        coordinator.acknowledge_mutation("family", "renamed", destination)
        assert paths(coordinator) == []
        destination = coordinator.service.move_media_file("family", "excluded/file", "restored")
        coordinator.acknowledge_mutation("family", "excluded/file", destination)
        assert paths(coordinator) == ["restored"]
    finally:
        coordinator.stop()


def pending(coordinator: MediaIndexReconciler) -> bool:
    with coordinator._queue_lock:
        return bool(coordinator._commands)


@pytest.mark.parametrize("phase", ["observation", "pruning"])
@pytest.mark.parametrize("operation", ["rename", "move"])
def test_mutation_cannot_be_undone_by_older_batches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, operation: str) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    destination = "album/destination" if operation == "move" else "destination"
    if operation == "move":
        (root / "album").mkdir()
    (root / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    pool = ThreadPoolExecutor(max_workers=1)
    if phase == "observation":
        original_walk = coordinator.service.walk_index

        def walk(root_id: str, start: str = ""):
            stale = coordinator.service.index_file_info(root_id, "source")
            paused.set()
            assert release.wait(5)
            yield stale
            yield from original_walk(root_id, start)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
    else:
        (root / destination).write_bytes(b"old")
    coordinator.start()
    try:
        if phase == "pruning":
            wait_for(lambda: ready(coordinator))
            (root / destination).unlink()
            original_paths = coordinator.view.paths

            def snapshot(root_id: str, prefix: str = ""):
                result = original_paths(root_id, prefix)
                if destination in result and not paused.is_set():
                    paused.set()
                    assert release.wait(5)
                return result

            monkeypatch.setattr(coordinator.view, "paths", snapshot)
            coordinator.request_reconciliation()
        assert paused.wait(5)
        mutate = coordinator.service.move_media_file if operation == "move" else coordinator.service.rename_media_file
        mutate("family", "source", destination)
        acknowledgement = pool.submit(coordinator.acknowledge_mutation, "family", "source", destination)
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

        def walk(root_id: str, start: str = ""):
            yield from original_walk(root_id, start)
            paused.set()
            assert release.wait(5)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        coordinator.request_reconciliation()
        assert paused.wait(5)
        # The pass has observed "source" but not "moved"; the acknowledged mutation is newer and must survive pruning.
        coordinator.service.rename_media_file("family", "source", "moved")
        with ThreadPoolExecutor(max_workers=1) as pool:
            acknowledgement = pool.submit(coordinator.acknowledge_mutation, "family", "source", "moved")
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

        def walk(root_id: str, start: str = ""):
            recovery.set()
            assert release.wait(5)
            yield from original_walk(root_id, start)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        original_info = coordinator.service.index_file_info

        def info(*args):
            raise failure

        monkeypatch.setattr(coordinator.service, "index_file_info", info)
        coordinator.service.rename_media_file("family", "source", "destination")
        with pytest.raises(MediaIndexMutationError, match="Filesystem operation succeeded but indexing failed"):
            coordinator.acknowledge_mutation("family", "source", "destination")
        assert recovery.wait(5)
        assert paths(coordinator) == ["source"]
        assert not (root / "source").exists()
        assert (root / "destination").read_bytes() == b"x"
        assert coordinator.view.status("family")["state"] == "error"
        assert coordinator.view.status("family")["verified"] is False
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
        coordinator.acknowledge_mutation("family", "source", "destination")
    assert not coordinator._commands


def test_mutation_on_one_root_during_another_roots_pass_is_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    (one / "source").write_bytes(b"x")
    (two / "file").write_bytes(b"x")
    coordinator = make_coordinator(tmp_path, {"one": one, "two": two})
    paused, release = threading.Event(), threading.Event()
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator, "one") and ready(coordinator, "two"))
        original_walk = coordinator.service.walk_index

        def walk(root_id: str, start: str = ""):
            if root_id == "two":
                yield from original_walk(root_id, start)
                paused.set()
                assert release.wait(5)
            else:
                yield from original_walk(root_id, start)

        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        coordinator.request_reconciliation("two")
        assert paused.wait(5)
        # Root "one" is mutated while root "two" is in its pass; the end of that pass must not touch "one".
        coordinator.service.rename_media_file("one", "source", "destination")
        with ThreadPoolExecutor(max_workers=1) as pool:
            acknowledgement = pool.submit(coordinator.acknowledge_mutation, "one", "source", "destination")
            wait_for(lambda: pending(coordinator))
            release.set()
            acknowledgement.result(timeout=5)
        wait_for(lambda: ready(coordinator, "two"))
        reconcile(coordinator, "one")
        assert paths(coordinator, "one") == ["destination"]
        assert paths(coordinator, "two") == ["file"]
    finally:
        release.set()
        coordinator.stop()
