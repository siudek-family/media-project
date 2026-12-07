"""Native filesystem change notifications, translated into root-relative re-observation hints.

Events are only hints: the index worker re-observes the live filesystem for every hinted path, so event order,
coalescing and races with MCP mutations cannot corrupt the index. No filesystem or index work happens on the
watchdog threads.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Callable, Protocol

from watchdog.events import (
    EVENT_TYPE_ATTRIB,
    EVENT_TYPE_CLOSED_NO_WRITE,
    EVENT_TYPE_DELETED,
    EVENT_TYPE_EVENTS_LOST,
    EVENT_TYPE_MODIFIED,
    EVENT_TYPE_MOVED,
    EVENT_TYPE_OPENED,
    FileSystemEvent,
    FileSystemEventHandler,
)
from watchdog.observers import Observer
from watchdog.observers.api import BaseObserver, ObservedWatch

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChangeHint:
    """A root-relative POSIX path whose live state must be re-observed."""

    root_id: str
    relative_path: str
    directory: bool


class ChangeSink(Protocol):
    def hint(self, hint: ChangeHint) -> None:
        """Called on a watchdog thread; must only enqueue."""

    def notifications_lost(self, root_id: str, *, subscription_ended: bool) -> None:
        """Events were dropped (overflow) or the subscription ended (watched root removed); must only enqueue."""


class RootEventHandler(FileSystemEventHandler):
    """Translate one root's watchdog events into hints, dropping anything outside the root."""

    # Directory "modified"/"attrib" events fire for every child change and carry no information about which
    # descendant changed; the child's own event is the useful hint. Open/close-without-write change nothing.
    _IGNORED_DIRECTORY_EVENTS = frozenset({EVENT_TYPE_MODIFIED, EVENT_TYPE_ATTRIB})
    _IGNORED_EVENTS = frozenset({EVENT_TYPE_OPENED, EVENT_TYPE_CLOSED_NO_WRITE})

    def __init__(self, root_id: str, root: Path, sink: ChangeSink) -> None:
        self.root_id = root_id
        self.root = os.fsdecode(root)
        self.sink = sink

    def _relative(self, path: bytes | str) -> str | None:
        decoded = os.fsdecode(path)
        if decoded == self.root:
            return ""
        if not decoded.startswith(self.root + os.sep):
            return None
        return PurePath(decoded[len(self.root) + 1 :]).as_posix()

    def dispatch(self, event: FileSystemEvent) -> None:
        if event.event_type == EVENT_TYPE_EVENTS_LOST:
            self.sink.notifications_lost(self.root_id, subscription_ended=False)
            return
        if event.event_type in self._IGNORED_EVENTS:
            return
        if event.is_directory and event.event_type in self._IGNORED_DIRECTORY_EVENTS:
            return
        paths = [event.src_path]
        if event.event_type == EVENT_TYPE_MOVED and event.dest_path:
            paths.append(event.dest_path)
        for path in paths:
            relative = self._relative(path)
            if relative is None:
                continue
            if relative == "":
                if event.event_type in (EVENT_TYPE_DELETED, EVENT_TYPE_MOVED):
                    self.sink.notifications_lost(self.root_id, subscription_ended=True)
                continue
            self.sink.hint(ChangeHint(self.root_id, relative, event.is_directory))


class MediaWatcher:
    """One observer thread for all roots; each root is watched (and may fail) independently."""

    def __init__(self, sink: ChangeSink, observer_factory: Callable[[], BaseObserver] = Observer) -> None:
        self._sink = sink
        self._observer_factory = observer_factory
        self._observer: BaseObserver | None = None
        self._watches: dict[str, ObservedWatch] = {}
        self._lock = threading.Lock()
        self._stopped = False

    def watch(self, root_id: str, root: Path) -> None:
        """(Re)subscribe a root recursively, never following links; raises OSError if that is impossible."""
        with self._lock:
            if self._stopped:
                raise RuntimeError("Media watcher is stopped.")
            if self._observer is None:
                observer = self._observer_factory()
                observer.name = "media-index-watcher"
                observer.start()
                self._observer = observer
            previous = self._watches.pop(root_id, None)
            if previous is not None:
                try:
                    self._observer.unschedule(previous)
                except KeyError:
                    pass
            self._watches[root_id] = self._observer.schedule(
                RootEventHandler(root_id, root, self._sink), str(root), recursive=True, follow_symlink=False
            )

    def stop(self) -> None:
        """Stop and join the observer; idempotent and safe from any thread."""
        with self._lock:
            self._stopped = True
            observer, self._observer = self._observer, None
            self._watches.clear()
        if observer is not None:
            observer.stop()
            if observer is not threading.current_thread():
                observer.join()
