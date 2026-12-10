"""Light passes on a real tree: directory times decide what is listed, and listings and subtree walks update the index.

Most tests drive the coordinator's passes synchronously on the test thread, so they need no waiting. Directory times are set
with os.utime after each change, so a change is seen even on filesystems whose clock is coarser than the test.
"""

import itertools
import os
import threading
import time
from pathlib import Path

import pytest

from media_server.filesystem import MediaFileService
from media_server.media_filesystem_coordinator import FullCycle, LightPass, MediaFilesystemCoordinator, MutationCommand, RequestedPass
from media_server.media_index import MediaIndexConfiguration, MediaIndexDiagnostic
from media_server.media_root import MediaRoot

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


def make(tmp_path: Path, root: Path, full: float = 3600, light: float = 3600) -> MediaFilesystemCoordinator:
    catalog = tmp_path / "catalog"
    catalog.mkdir(exist_ok=True)
    service = MediaFileService(MediaRoot(root), catalog)
    return MediaFilesystemCoordinator(service, MediaIndexConfiguration(full, light), batch_size=2)


@pytest.fixture
def scanned(tmp_path: Path, root: Path) -> MediaFilesystemCoordinator:
    """A coordinator whose first full pass ran on the test thread; its worker thread is not started."""
    coordinator = make(tmp_path, root)
    coordinator._scan()
    assert coordinator.view.status()["state"]["name"] == "ready"
    return coordinator


def paths(coordinator: MediaFilesystemCoordinator) -> list[str]:
    return coordinator.view.paths()


def directories(coordinator: MediaFilesystemCoordinator) -> list[str]:
    return coordinator.view.directory_paths()


def listed(coordinator: MediaFilesystemCoordinator, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the directories the next light passes list."""
    calls: list[str] = []
    original = coordinator.service.list_directory

    def spy(relative: str):
        calls.append(relative)
        return original(relative)

    monkeypatch.setattr(coordinator.service, "list_directory", spy)
    return calls


def test_full_pass_knows_every_directory(scanned: MediaFilesystemCoordinator) -> None:
    assert directories(scanned) == ["", "a", "a/b", "c"]


def test_unchanged_tree_lists_nothing(scanned: MediaFilesystemCoordinator, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = listed(scanned, monkeypatch)
    before = scanned.view.status()
    scanned._light()
    assert calls == []
    after = scanned.view.status()
    assert after["revision"] == before["revision"] and after["errors"] == []
    assert after["state"]["verified_at"] == before["state"]["verified_at"]
    assert after["state"]["lists_checked_at"] > before["state"]["lists_checked_at"]
    assert after["state"]["lists_checked_at"].endswith("+00:00")


def test_added_and_deleted_files(scanned: MediaFilesystemCoordinator, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = listed(scanned, monkeypatch)
    write(root / "a" / "new.jpg")
    (root / "c" / "three.jpg").unlink()
    touch(root / "a", root / "c")
    scanned._light()
    assert calls == ["a", "c"]
    assert paths(scanned) == ["a/b/deep.jpg", "a/new.jpg", "a/one.jpg", "a/two.jpg", "top.jpg"]


def test_renamed_and_moved_files(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    (root / "a" / "one.jpg").rename(root / "a" / "renamed.jpg")
    (root / "a" / "two.jpg").rename(root / "c" / "two.jpg")
    touch(root / "a", root / "c")
    scanned._light()
    assert paths(scanned) == ["a/b/deep.jpg", "a/renamed.jpg", "c/three.jpg", "c/two.jpg", "top.jpg"]


def test_new_directory_with_files_is_walked(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    write(root / "c" / "new" / "inner" / "x.jpg")
    write(root / "c" / "new" / "y.jpg")
    touch(root / "c")
    scanned._light()
    assert paths(scanned) == ["a/b/deep.jpg", "a/one.jpg", "a/two.jpg", "c/new/inner/x.jpg", "c/new/y.jpg", "c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "a/b", "c", "c/new", "c/new/inner"]


def test_deleted_directory_is_forgotten_with_its_subtree(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    for name in ("a/b/deep.jpg", "a/one.jpg", "a/two.jpg"):
        (root / name).unlink()
    (root / "a" / "b").rmdir()
    (root / "a").rmdir()
    touch(root)
    scanned._light()
    assert paths(scanned) == ["c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "c"]


def test_renamed_directory_moves_its_subtree(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    (root / "a").rename(root / "z")
    touch(root)
    scanned._light()
    assert paths(scanned) == ["c/three.jpg", "top.jpg", "z/b/deep.jpg", "z/one.jpg", "z/two.jpg"]
    assert directories(scanned) == ["", "c", "z", "z/b"]


def test_added_and_removed_marker(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    write(root / "a" / "no_media.json", b"{}")
    touch(root / "a")
    scanned._light()
    assert paths(scanned) == ["c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "c"]
    (root / "a" / "no_media.json").unlink()
    touch(root / "a")
    scanned._light()
    assert paths(scanned) == ["a/b/deep.jpg", "a/one.jpg", "a/two.jpg", "c/three.jpg", "top.jpg"]
    assert directories(scanned) == ["", "a", "a/b", "c"]


def test_in_place_modification_waits_for_the_next_full_pass(scanned: MediaFilesystemCoordinator, root: Path) -> None:
    (root / "top.jpg").write_bytes(b"longer content")
    scanned._light()
    record = scanned.view.record("top.jpg")
    assert record is not None and record.size_bytes == 1
    scanned._scan()
    record = scanned.view.record("top.jpg")
    assert record is not None and record.size_bytes == len(b"longer content")


def test_mcp_rename_during_a_light_pass_is_not_undone(
    scanned: MediaFilesystemCoordinator, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = scanned.service.list_directory

    def stale(relative: str):
        listing = original(relative)
        if relative == "a":
            # The listing was taken before the rename; the worker handles the rename before it reports the listing.
            scanned.service.rename_media_file("a/one.jpg", "a/renamed.jpg")
            scanned._commands.append(MutationCommand("a/one.jpg", "a/renamed.jpg"))
            assert scanned._checkpoint()
        return listing

    monkeypatch.setattr(scanned.service, "list_directory", stale)
    write(root / "a" / "new.jpg")
    touch(root / "a")
    scanned._light()
    assert paths(scanned) == ["a/b/deep.jpg", "a/new.jpg", "a/renamed.jpg", "a/two.jpg", "c/three.jpg", "top.jpg"]


def test_unobservable_directory_is_reported_and_requests_a_full_pass(
    scanned: MediaFilesystemCoordinator, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = MediaIndexDiagnostic("a", "unobservable", "Simulated.")
    original = scanned.service.observe_directory
    monkeypatch.setattr(scanned.service, "observe_directory", lambda relative: failure if relative == "a" else original(relative))
    scanned._light()
    status = scanned.view.status()
    assert status["state"]["name"] == "ready" and [error["code"] for error in status["errors"]] == ["unobservable"]
    assert scanned._requested
    assert len(paths(scanned)) == 5
    monkeypatch.setattr(scanned.service, "observe_directory", original)
    scanned._light()
    assert scanned.view.status()["errors"] == []


# Scheduling.


def test_light_passes_wait_for_the_first_full_pass(tmp_path: Path, root: Path) -> None:
    coordinator = make(tmp_path, root, full=3600, light=0.01)
    assert coordinator._next_light == float("inf")
    work = coordinator._due()
    assert work == FullCycle()
    coordinator._perform(work)
    # A full pass postpones the root's light pass by one interval, measured from its end.
    assert coordinator._next_light <= time.monotonic() + 0.01
    assert coordinator._next_light > time.monotonic() - 1
    coordinator._next_full = time.monotonic() + 3600
    time.sleep(0.02)
    assert coordinator._due() == LightPass()


def test_requested_full_passes_come_before_light_passes(scanned: MediaFilesystemCoordinator) -> None:
    scanned._next_full = time.monotonic() + 3600
    scanned._next_light = 0
    scanned.request_reconciliation()
    assert scanned._due() == RequestedPass()
    assert scanned._due() == LightPass()


def test_light_pass_is_measured_from_the_end_of_the_previous_one(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scanned = make(tmp_path, root, light=50)
    scanned._scan()
    original = scanned.service.observe_directory

    def slow(relative: str):
        time.sleep(0.01)
        return original(relative)

    monkeypatch.setattr(scanned.service, "observe_directory", slow)
    scanned._perform(LightPass())
    assert scanned._next_light == pytest.approx(time.monotonic() + 50, abs=0.01)


@pytest.mark.parametrize("state", ["error", "scanning"])
def test_light_pass_is_skipped_unless_ready_or_degraded(
    tmp_path: Path, root: Path, scanned: MediaFilesystemCoordinator, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    coordinator = scanned
    if state == "error":
        coordinator._commands.append(MutationCommand("missing.jpg", "../outside.jpg"))
        assert coordinator._checkpoint()
    else:
        coordinator = make(tmp_path, root)
    assert coordinator.view.status()["state"]["name"] == state
    calls: list[str] = []
    monkeypatch.setattr(coordinator, "_light", calls.append)
    coordinator._perform(LightPass())
    assert calls == []
    assert coordinator._next_light > time.monotonic() + 3000


def test_worker_finds_an_external_file_by_a_light_pass(tmp_path: Path, root: Path) -> None:
    coordinator = make(tmp_path, root, full=3600, light=0.05)
    scans: list[None] = []
    original = coordinator._scan

    def counted() -> None:
        scans.append(None)
        original()

    coordinator._scan = counted  # type: ignore[method-assign]
    coordinator.start()
    try:
        deadline = time.monotonic() + 5
        while coordinator.view.status()["state"]["name"] != "ready":
            assert time.monotonic() < deadline
            threading.Event().wait(0.005)
        write(root / "c" / "late.jpg")
        touch(root / "c")
        while "c/late.jpg" not in paths(coordinator):
            assert time.monotonic() < deadline
            threading.Event().wait(0.005)
        assert scans == [None]
    finally:
        coordinator.stop()
