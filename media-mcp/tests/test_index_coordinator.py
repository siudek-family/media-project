import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from media_server.index import IndexConfiguration
from media_server.filesystem import MediaFileService
from media_server.media_roots import MediaRoots
from media_server.index import FileMetadata, IndexDiagnostic, IndexStorage
from media_server.index_coordinator import IndexCoordinator, IndexMutationError


def wait_for(predicate, timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for index worker")
        threading.Event().wait(0.002)


def make_coordinator(tmp_path: Path, roots: dict[str, Path] | None = None, interval: float = 60, batch: int = 1) -> IndexCoordinator:
    if roots is None:
        root = tmp_path / "media"
        root.mkdir(exist_ok=True)
        roots = {"family": root}
    catalog = tmp_path / "catalog"
    catalog.mkdir(exist_ok=True)
    service = MediaFileService(MediaRoots(roots), catalog)
    return IndexCoordinator(service, IndexConfiguration(tmp_path / "state" / "db", interval), batch)


def paths(coordinator: IndexCoordinator, root: str = "family") -> list[str]:
    return [item["relative_path"] for item in coordinator.view.page(root)["records"]]


def ready(coordinator: IndexCoordinator, root: str = "family") -> bool:
    return coordinator.view.status(root)["state"] == "ready"


def reconcile(coordinator: IndexCoordinator, root: str = "family") -> None:
    old = coordinator.view.status(root)["last_successful_reconciliation_at"]
    coordinator.request_reconciliation()
    wait_for(lambda: ready(coordinator, root) and coordinator.view.status(root)["last_successful_reconciliation_at"] != old)


def test_automatic_incremental_discovery_and_periodic_cycles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path, interval=0.01)
    first_published, release = threading.Event(), threading.Event()
    original = coordinator.service.walk_index
    (tmp_path / "media" / "first").write_bytes(b"x")
    def walk(root_id: str):
        yield from original(root_id)
        first_published.set()
        assert release.wait(5)
    monkeypatch.setattr(coordinator.service, "walk_index", walk)
    coordinator.start()
    try:
        assert first_published.wait(5)
        assert paths(coordinator) == ["first"]
        assert coordinator.view.status("family")["state"] == "scanning"
        release.set()
        wait_for(lambda: ready(coordinator))
        (tmp_path / "media" / "second").write_bytes(b"x")
        wait_for(lambda: paths(coordinator) == ["first", "second"])
    finally:
        release.set()
        coordinator.stop()
    assert not coordinator.running
    store = IndexStorage(coordinator.configuration.database_path, {"family": tmp_path / "media"})
    assert len(store.load_batch("family", "", 100)) == 2
    store.close()


@pytest.mark.parametrize("interval", [60, 1e100])
def test_external_changes_and_markers_converge(tmp_path: Path, interval: float) -> None:
    coordinator = make_coordinator(tmp_path, interval=interval)
    root = tmp_path / "media"
    (root / "a").write_bytes(b"x")
    (root / "deleted").write_bytes(b"x")
    (root / "album").mkdir()
    (root / "album" / "file").write_bytes(b"x")
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        (root / "a").write_bytes(b"modified")
        (root / "deleted").unlink()
        (root / "album").rename(root / "renamed")
        (root / "created").write_bytes(b"x")
        reconcile(coordinator)
        assert paths(coordinator) == ["a", "created", "renamed/file"]
        assert coordinator.view.page("family")["records"][0]["size_bytes"] == 8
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
        def failed(root_id: str):
            if root_id == "one":
                yield FileMetadata("observed", "observed", 1, "now")
                yield IndexDiagnostic("one", "missing", "incomplete", "Simulated inaccessible directory.")
            else:
                yield from original(root_id)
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


def test_acknowledged_rename_and_moves_change_eligibility_durably(tmp_path: Path) -> None:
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
    store = IndexStorage(coordinator.configuration.database_path, {"family": root})
    assert [item.relative_path for item in store.load_batch("family", "", 100)] == ["restored"]
    store.close()


def pending(coordinator: IndexCoordinator) -> bool:
    with coordinator._queue_lock:
        return bool(coordinator._commands)


@pytest.mark.parametrize("phase", ["loading", "observation", "pruning"])
@pytest.mark.parametrize("operation", ["rename", "move"])
def test_mutation_cannot_be_undone_by_older_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, operation: str,
) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    destination = "album/destination" if operation == "move" else "destination"
    if operation == "move":
        (root / "album").mkdir()
    (root / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    pool = ThreadPoolExecutor(max_workers=1)
    if phase == "loading":
        store = IndexStorage(coordinator.configuration.database_path, {"family": root})
        record = coordinator.service.index_file_info("family", "source")
        assert record is not None
        store.apply("family", (record,))
        store.close()
        original_load = IndexStorage.load_batch
        def load(self, root_id: str, after: str, limit: int):
            result = original_load(self, root_id, after, limit)
            if result and not paused.is_set():
                paused.set()
                assert release.wait(5)
            return result
        monkeypatch.setattr(IndexStorage, "load_batch", load)
    elif phase == "observation":
        original_walk = coordinator.service.walk_index
        def walk(root_id: str):
            stale = coordinator.service.index_file_info(root_id, "source")
            paused.set()
            assert release.wait(5)
            yield stale
            yield from original_walk(root_id)
        monkeypatch.setattr(coordinator.service, "walk_index", walk)
    else:
        (root / destination).write_bytes(b"old")
    coordinator.start()
    try:
        if phase == "pruning":
            wait_for(lambda: ready(coordinator))
            (root / destination).unlink()
            original_unseen = IndexStorage.unseen_batch
            def unseen(self, root_id: str, generation: int, after: str, limit: int):
                result = original_unseen(self, root_id, generation, after, limit)
                if destination in result and not paused.is_set():
                    paused.set()
                    assert release.wait(5)
                return result
            monkeypatch.setattr(IndexStorage, "unseen_batch", unseen)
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
    store = IndexStorage(coordinator.configuration.database_path, {"family": root})
    assert [item.relative_path for item in store.load_batch("family", "", 100)] == [destination]
    store.close()


@pytest.mark.parametrize("failure", ["metadata", "commit"])
def test_partial_success_keeps_filesystem_outcome_and_recovers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    (root / "source").write_bytes(b"x")
    recovery, release = threading.Event(), threading.Event()
    coordinator.start()
    try:
        wait_for(lambda: ready(coordinator))
        original_walk = coordinator.service.walk_index
        def walk(root_id: str):
            recovery.set()
            assert release.wait(5)
            yield from original_walk(root_id)
        monkeypatch.setattr(coordinator.service, "walk_index", walk)
        original_info = coordinator.service.index_file_info
        original_apply = IndexStorage.apply
        if failure == "metadata":
            def info(*args):
                raise OSError("simulated metadata failure")
            monkeypatch.setattr(coordinator.service, "index_file_info", info)
        else:
            def apply(*args, **kwargs):
                raise sqlite3.OperationalError("simulated commit failure")
            monkeypatch.setattr(IndexStorage, "apply", apply)
        coordinator.service.rename_media_file("family", "source", "destination")
        with pytest.raises(IndexMutationError, match="Filesystem operation succeeded but indexing failed"):
            coordinator.acknowledge_mutation("family", "source", "destination")
        assert recovery.wait(5)
        assert paths(coordinator) == ["source"]
        assert not (root / "source").exists()
        assert (root / "destination").read_bytes() == b"x"
        assert coordinator.view.status("family")["state"] == "error"
        assert coordinator.view.status("family")["verified"] is False
        monkeypatch.setattr(coordinator.service, "index_file_info", original_info)
        monkeypatch.setattr(IndexStorage, "apply", original_apply)
        release.set()
        wait_for(lambda: ready(coordinator))
        assert paths(coordinator) == ["destination"]
    finally:
        release.set()
        coordinator.stop()


def test_failed_loading_retains_partial_memory_and_retries_without_reset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = make_coordinator(tmp_path)
    root = tmp_path / "media"
    for name in ("a", "b"):
        (root / name).write_bytes(b"x")
    store = IndexStorage(coordinator.configuration.database_path, {"family": root})
    records = tuple(coordinator.service.index_file_info("family", name) for name in ("a", "b"))
    store.apply("family", records)
    store.finish_pass("family", "historical")
    store.close()
    original_load = IndexStorage.load_batch
    failed = False
    def load(self, root_id: str, after: str, limit: int):
        nonlocal failed
        if after == "a" and not failed:
            failed = True
            raise sqlite3.OperationalError("simulated interrupted loading")
        return original_load(self, root_id, after, limit)
    monkeypatch.setattr(IndexStorage, "load_batch", load)
    coordinator.start()
    try:
        wait_for(lambda: coordinator.view.status("family")["state"] == "error")
        status = coordinator.view.status("family")
        assert paths(coordinator) == ["a"]
        assert status["record_count"] == 1
        assert status["verified"] is False
        assert status["last_successful_reconciliation_at"] == "historical"
        assert status["errors"][0]["code"] == "load_failed"
        coordinator.request_reconciliation()
        wait_for(lambda: ready(coordinator))
        assert paths(coordinator) == ["a", "b"]
    finally:
        coordinator.stop()
