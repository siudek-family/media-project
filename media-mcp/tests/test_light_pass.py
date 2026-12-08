"""Light passes on a real tree: directory times decide what is listed, and listings and subtree walks update the index.

Most tests drive the reconciler's passes synchronously on the test thread, so they need no waiting. Directory times are set
with os.utime after each change, so a change is seen even on filesystems whose clock is coarser than the test.
"""

import itertools
import os
import threading
import time
from pathlib import Path

import pytest

from media_server.filesystem import MediaFileService
from media_server.libraries import Libraries
from media_server.media_index import MediaIndexConfiguration, MediaIndexDiagnostic
from media_server.media_index_reconciler import FullCycle, LightPasses, MediaIndexReconciler, MutationCommand, RequestedPasses

_times = itertools.count(1_000_000_000_000_000_000, 1_000_000_000)


def touch(*directories: Path) -> None:
    """Give each directory a new modification time, as the filesystem does when an entry is added or removed."""
    for directory in directories:
        moment = next(_times)
        os.utime(directory, ns=(moment, moment))


def write(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    media = tmp_path / "media"
    for name in ("a/one.jpg", "a/two.jpg", "a/b/deep.jpg", "c/three.jpg", "top.jpg"):
        write(media / name)
    return media


def make(tmp_path: Path, root: Path, full: float = 3600, light: float = 3600) -> MediaIndexReconciler:
    catalog = tmp_path / "catalog"
    catalog.mkdir(exist_ok=True)
    service = MediaFileService(Libraries({"family": root}), catalog)
    return MediaIndexReconciler(service, MediaIndexConfiguration(full, light), batch_size=2)


@pytest.fixture
def scanned(tmp_path: Path, root: Path) -> MediaIndexReconciler:
    """A reconciler whose first full pass ran on the test thread; its worker thread is not started."""
    coordinator = make(tmp_path, root)
    coordinator._scan("family")
    assert coordinator.view.status("family")["state"]["name"] == "ready"
    return coordinator


def paths(coordinator: MediaIndexReconciler) -> list[str]:
    return coordinator.view.paths("family")


def directories(coordinator: MediaIndexReconciler) -> list[str]:
    return coordinator.view.directory_paths("family")


def listed(coordinator: MediaIndexReconciler, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the directories the next light passes list."""
    calls: list[str] = []
    original = coordinator.service.list_directory

    def spy(root_id: str, relative: str):
        calls.append(relative)
        return original(root_id, relative)

    monkeypatch.setattr(coordinator.service, "list_directory", spy)
    return calls


def test_full_pass_knows_every_directory(scanned: MediaIndexReconciler) -> None:
    assert directories(scanned) == ["", "a", "a/b", "c"]


def test_unchanged_tree_lists_nothing(scanned: MediaIndexReconciler, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = listed(scanned, monkeypatch)
    before = scanned.view.status("family")
    scanned._light("family")
    assert calls == []
    after = scanned.view.status("family")
    assert after["revision"] == before["revision"] and after["errors"] == []
    assert after["state"]["verified_at"] == before["state"]["verified_at"]
    assert after["state"]["lists_checked_at"] > before["state"]["lists_checked_at"]
    assert after["state"]["lists_checked_at"].endswith("+00:00")


def test_added_and_deleted_files(scanned: MediaIndexReconciler, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = listed(scanned, monkeypatch)
    write(root / "a" / "new.jpg")
    (root / "c" / "three.jpg").unlink()
    touch(root / "a", root / "c")
    scanned._light("family")
    assert calls == ["a", "c"]
    assert paths(scanned) == ["a/b/deep.jpg", "a/new.jpg", "a/one.jpg", "a/two.jpg", "top.jpg"]


def test_renamed_and_moved_files(scanned: MediaIndexReconciler, root: Path) -> None:
    (root / "a" / "one.jpg").rename(root / "a" / "renamed.jpg")
    (root / "a" / "two.jpg").rename(root / "c" / "two.jpg")
    touch(root / "a", root / "c")
    scanned._light("family")
    assert paths(scanned) == ["a/b/deep.jpg", "a/renamed.jpg", "c/three.jpg", "c/two.jpg", "top.jpg"]


def test_new_directory_with_files_is_walked(scanned: MediaIndexReconciler, root: Path) -> None:
    write(root / "c" / "new" / "inner" / "x.jpg")
    write(root / "c" / "new" / "y.jpg")
    touch(root / "c")
    scanned._light("family")
    assert paths(scanned) == ["a/b/deep.jpg", "a/one.jpg", "a/two.jpg", "c/new/inner/x.jpg", "c/new/y.jpg", "c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "a/b", "c", "c/new", "c/new/inner"]


def test_deleted_directory_is_forgotten_with_its_subtree(scanned: MediaIndexReconciler, root: Path) -> None:
    for name in ("a/b/deep.jpg", "a/one.jpg", "a/two.jpg"):
        (root / name).unlink()
    (root / "a" / "b").rmdir()
    (root / "a").rmdir()
    touch(root)
    scanned._light("family")
    assert paths(scanned) == ["c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "c"]


def test_renamed_directory_moves_its_subtree(scanned: MediaIndexReconciler, root: Path) -> None:
    (root / "a").rename(root / "z")
    touch(root)
    scanned._light("family")
    assert paths(scanned) == ["c/three.jpg", "top.jpg", "z/b/deep.jpg", "z/one.jpg", "z/two.jpg"]
    assert directories(scanned) == ["", "c", "z", "z/b"]


def test_added_and_removed_marker(scanned: MediaIndexReconciler, root: Path) -> None:
    write(root / "a" / "no_media.json", b"{}")
    touch(root / "a")
    scanned._light("family")
    assert paths(scanned) == ["c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "c"]
    (root / "a" / "no_media.json").unlink()
    touch(root / "a")
    scanned._light("family")
    assert paths(scanned) == ["a/b/deep.jpg", "a/one.jpg", "a/two.jpg", "c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "a/b", "c"]


def test_in_place_modification_waits_for_the_next_full_pass(scanned: MediaIndexReconciler, root: Path) -> None:
    (root / "top.jpg").write_bytes(b"longer content")
    scanned._light("family")
    record = scanned.view.record("family", "top.jpg")
    assert record is not None and record.size_bytes == 1
    scanned._scan("family")
    record = scanned.view.record("family", "top.jpg")
    assert record is not None and record.size_bytes == len(b"longer content")


def test_mcp_rename_during_a_light_pass_is_not_undone(scanned: MediaIndexReconciler, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = scanned.service.list_directory

    def stale(root_id: str, relative: str):
        listing = original(root_id, relative)
        if relative == "a":
            # The listing was taken before the rename; the worker handles the rename before it reports the listing.
            scanned.service.rename_media_file("family", "a/one.jpg", "a/renamed.jpg")
            scanned._commands.append(MutationCommand("family", "a/one.jpg", "a/renamed.jpg"))
            assert scanned._checkpoint()
        return listing

    monkeypatch.setattr(scanned.service, "list_directory", stale)
    write(root / "a" / "new.jpg")
    touch(root / "a")
    scanned._light("family")
    assert paths(scanned) == ["a/b/deep.jpg", "a/new.jpg", "a/renamed.jpg", "a/two.jpg", "c/three.jpg", "top.jpg"]


def test_unobservable_directory_is_reported_and_requests_a_full_pass(
    scanned: MediaIndexReconciler, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = MediaIndexDiagnostic("family", "a", "unobservable", "Simulated.")
    original = scanned.service.observe_directory
    monkeypatch.setattr(
        scanned.service, "observe_directory", lambda root_id, relative: failure if relative == "a" else original(root_id, relative)
    )
    scanned._light("family")
    status = scanned.view.status("family")
    assert status["state"]["name"] == "ready" and [error["code"] for error in status["errors"]] == ["unobservable"]
    assert scanned._requested == {"family"}
    assert len(paths(scanned)) == 5
    monkeypatch.setattr(scanned.service, "observe_directory", original)
    scanned._light("family")
    assert scanned.view.status("family")["errors"] == []


# Scheduling.


def test_light_passes_wait_for_the_first_full_pass(tmp_path: Path, root: Path) -> None:
    coordinator = make(tmp_path, root, full=3600, light=0.01)
    assert coordinator._next_light == {"family": float("inf")}
    work = coordinator._due()
    assert work == FullCycle(["family"])
    coordinator._perform(work)
    # A full pass postpones the root's light pass by one interval, measured from its end.
    assert coordinator._next_light["family"] <= time.monotonic() + 0.01
    assert coordinator._next_light["family"] > time.monotonic() - 1
    coordinator._next_full = time.monotonic() + 3600
    time.sleep(0.02)
    assert coordinator._due() == LightPasses(["family"])


def test_requested_full_passes_come_before_light_passes(scanned: MediaIndexReconciler) -> None:
    scanned._next_full = time.monotonic() + 3600
    scanned._next_light["family"] = 0
    scanned.request_reconciliation("family")
    assert scanned._due() == RequestedPasses(["family"])
    assert scanned._due() == LightPasses(["family"])


def test_light_pass_is_measured_from_the_end_of_the_previous_one(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scanned = make(tmp_path, root, light=50)
    scanned._scan("family")
    original = scanned.service.observe_directory

    def slow(root_id: str, relative: str):
        time.sleep(0.01)
        return original(root_id, relative)

    monkeypatch.setattr(scanned.service, "observe_directory", slow)
    scanned._perform(LightPasses(["family"]))
    assert scanned._next_light["family"] == pytest.approx(time.monotonic() + 50, abs=0.01)


@pytest.mark.parametrize("state", ["error", "scanning"])
def test_light_pass_is_skipped_unless_ready_or_degraded(
    tmp_path: Path, root: Path, scanned: MediaIndexReconciler, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    coordinator = scanned
    if state == "error":
        coordinator._commands.append(MutationCommand("family", "missing.jpg", "../outside.jpg"))
        assert coordinator._checkpoint()
    else:
        coordinator = make(tmp_path, root)
    assert coordinator.view.status("family")["state"]["name"] == state
    calls: list[str] = []
    monkeypatch.setattr(coordinator, "_light", calls.append)
    coordinator._perform(LightPasses(["family"]))
    assert calls == []
    assert coordinator._next_light["family"] > time.monotonic() + 3000


def test_worker_finds_an_external_file_by_a_light_pass(tmp_path: Path, root: Path) -> None:
    coordinator = make(tmp_path, root, full=3600, light=0.05)
    scans = []
    original = coordinator._scan

    def counted(root_id: str) -> None:
        scans.append(root_id)
        original(root_id)

    coordinator._scan = counted  # type: ignore[method-assign]
    coordinator.start()
    try:
        deadline = time.monotonic() + 5
        while coordinator.view.status("family")["state"]["name"] != "ready":
            assert time.monotonic() < deadline
            threading.Event().wait(0.005)
        write(root / "c" / "late.jpg")
        touch(root / "c")
        while "c/late.jpg" not in paths(coordinator):
            assert time.monotonic() < deadline
            threading.Event().wait(0.005)
        assert scans == ["family"]
    finally:
        coordinator.stop()
