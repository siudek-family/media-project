import threading
from pathlib import Path

import pytest
from watchdog.events import (
    DirAttribEvent,
    DirCreatedEvent,
    DirDeletedEvent,
    DirModifiedEvent,
    DirMovedEvent,
    EventsLostEvent,
    FileAttribEvent,
    FileClosedEvent,
    FileClosedNoWriteEvent,
    FileCreatedEvent,
    FileDeletedEvent,
    FileModifiedEvent,
    FileMovedEvent,
    FileOpenedEvent,
)

from media_server.watcher import ChangeHint, MediaWatcher, RootEventHandler


class RecordingSink:
    def __init__(self) -> None:
        self.hints: list[ChangeHint] = []
        self.lost: list[tuple[str, bool]] = []
        self.changed = threading.Event()

    def hint(self, hint: ChangeHint) -> None:
        self.hints.append(hint)
        self.changed.set()

    def notifications_lost(self, root_id: str, *, subscription_ended: bool) -> None:
        self.lost.append((root_id, subscription_ended))
        self.changed.set()


ROOT = Path("/media/family")


def dispatch(*events) -> RecordingSink:
    sink = RecordingSink()
    handler = RootEventHandler("family", ROOT, sink)
    for event in events:
        handler.dispatch(event)
    return sink


@pytest.mark.parametrize(
    "event, expected",
    [
        (FileCreatedEvent("/media/family/a.jpg"), [ChangeHint("family", "a.jpg", False)]),
        (FileModifiedEvent("/media/family/album/a.jpg"), [ChangeHint("family", "album/a.jpg", False)]),
        (FileClosedEvent("/media/family/a.jpg"), [ChangeHint("family", "a.jpg", False)]),
        (FileAttribEvent("/media/family/a.jpg"), [ChangeHint("family", "a.jpg", False)]),
        (FileDeletedEvent("/media/family/a.jpg"), [ChangeHint("family", "a.jpg", False)]),
        (DirCreatedEvent("/media/family/album"), [ChangeHint("family", "album", True)]),
        (DirDeletedEvent("/media/family/album"), [ChangeHint("family", "album", True)]),
        (
            FileMovedEvent("/media/family/a", "/media/family/album/b"),
            [ChangeHint("family", "a", False), ChangeHint("family", "album/b", False)],
        ),
        (DirMovedEvent("/media/family/old", "/media/family/new"), [ChangeHint("family", "old", True), ChangeHint("family", "new", True)]),
        (FileMovedEvent("/media/family/a", ""), [ChangeHint("family", "a", False)]),
        (FileMovedEvent("/media/family/a", "/elsewhere/a"), [ChangeHint("family", "a", False)]),
        (FileMovedEvent("/elsewhere/a", "/media/family/a"), [ChangeHint("family", "a", False)]),
    ],
)
def test_events_become_root_relative_hints(event, expected: list[ChangeHint]) -> None:
    sink = dispatch(event)
    assert sink.hints == expected
    assert sink.lost == []


@pytest.mark.parametrize(
    "event",
    [
        DirModifiedEvent("/media/family/album"),
        DirAttribEvent("/media/family/album"),
        DirModifiedEvent("/media/family"),
        FileOpenedEvent("/media/family/a"),
        FileClosedNoWriteEvent("/media/family/a"),
        FileCreatedEvent("/media/family-other/a"),
        FileCreatedEvent("/media/fam"),
        FileCreatedEvent("/elsewhere/a"),
    ],
)
def test_uninformative_and_outside_events_are_dropped(event) -> None:
    sink = dispatch(event)
    assert sink.hints == []
    assert sink.lost == []


def test_overflow_and_root_removal_report_lost_notifications() -> None:
    sink = dispatch(
        EventsLostEvent("/media/family", is_directory=True),
        DirDeletedEvent("/media/family"),
        DirMovedEvent("/media/family", "/media/renamed"),
    )
    assert sink.hints == []
    assert sink.lost == [("family", False), ("family", True), ("family", True)]


def test_watcher_delivers_real_events_and_stops(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    sink = RecordingSink()
    watcher = MediaWatcher(sink)
    watcher.watch("family", root.resolve())
    try:
        (root / "new").write_bytes(b"x")
        deadline = threading.Event()
        for _ in range(500):
            if ChangeHint("family", "new", False) in sink.hints:
                break
            deadline.wait(0.01)
        assert ChangeHint("family", "new", False) in sink.hints
        watcher.watch("family", root.resolve())
    finally:
        watcher.stop()
        watcher.stop()
    assert not any(thread.name == "media-index-watcher" for thread in threading.enumerate())
    with pytest.raises(RuntimeError, match="stopped"):
        watcher.watch("family", root)


def test_watch_failure_is_raised_per_root(tmp_path: Path) -> None:
    present = tmp_path / "present"
    present.mkdir()
    watcher = MediaWatcher(RecordingSink())
    try:
        with pytest.raises(OSError):
            watcher.watch("missing", tmp_path / "missing")
        watcher.watch("present", present)
    finally:
        watcher.stop()
