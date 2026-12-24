"""A persistent exiftool process (`-stay_open`) that reads the capture date tags of batches of files."""

from __future__ import annotations

import itertools
import json
import logging
import queue
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path

from media_server import telemetry
from media_server.errors import MediaAccessError

logger = logging.getLogger(__name__)

# The tags read for rename candidates, in the spec's priority order; exiftool reports them under -G1 keys (design D3).
DATE_TAGS = (
    "-EXIF:DateTimeOriginal",
    "-Keys:CreationDate",
    "-EXIF:CreateDate",
    "-XMP:DateCreated",
    "-UserData:DateTimeOriginal",
    "-QuickTime:CreateDate",
    "-QuickTime:MediaCreateDate",
    "-H264:DateTimeOriginal",
    "-PNG:CreationTime",
    "-Nikon:DateTimeOriginal",
    "-RIFF:DateTimeOriginal",
    "-RIFF:DateCreated",
    "-RIFF:TimeCreated",
)
# Camera make and model, from whichever group reports them, to recognize cameras that store local time in QuickTime dates.
CAMERA_TAGS = ("-Make", "-Model")
# The video length in seconds (# for the number), to find the start of recordings whose QuickTime date is their end.
DURATION_TAGS = ("-QuickTime:Duration#",)
# -q drops informational lines, -fast skips JPEG trailers, QuickTimeUTC=0 leaves UTC conversion to the server, and
# StructFormat=JSONQ quotes numeric-looking values so that a model such as 1.50 is not reported as the number 1.5.
COMMON_ARGS = (
    "-q",
    "-j",
    "-G1",
    "-fast",
    "-api",
    "QuickTimeUTC=0",
    "-api",
    "StructFormat=JSONQ",
    "-charset",
    "filename=utf8",
    *DATE_TAGS,
    *CAMERA_TAGS,
    *DURATION_TAGS,
)


class ExiftoolUnavailable(MediaAccessError):
    """exiftool cannot be started or does not answer at startup."""


class ExiftoolFailed(MediaAccessError):
    """A running exiftool timed out or exited; the next request starts a new process."""


class ExiftoolClient:
    """Thread-safe client of one long-lived exiftool process, started on first use."""

    def __init__(self, executable: str = "exiftool", timeout: float = 60.0) -> None:
        self.executable = executable
        self.timeout = timeout
        self._process: subprocess.Popen[bytes] | None = None
        self._lines: queue.Queue[bytes | None] = queue.Queue()
        self._lock = threading.Lock()
        self._sequence = itertools.count(1)

    def _start(self) -> subprocess.Popen[bytes]:
        try:
            process = subprocess.Popen(
                [self.executable, "-stay_open", "True", "-@", "-", "-common_args", *COMMON_ARGS],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            raise ExiftoolUnavailable(f"exiftool cannot be started: {error.strerror or error}") from error
        lines: queue.Queue[bytes | None] = queue.Queue()
        threading.Thread(target=self._pump, args=(process, lines), name="exiftool-reader", daemon=True).start()
        self._process, self._lines = process, lines
        try:
            self._execute([])
        except ExiftoolFailed as error:
            raise ExiftoolUnavailable("exiftool did not answer at startup.") from error
        return process

    @staticmethod
    def _pump(process: subprocess.Popen[bytes], lines: queue.Queue[bytes | None]) -> None:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                lines.put(line)
        except OSError, ValueError:
            pass  # the pipe was closed after the process was killed
        lines.put(None)

    def _execute(self, paths: Sequence[str]) -> bytes:
        """Send one request and return its output up to the matching ready marker."""
        process = self._process
        assert process is not None and process.stdin is not None
        number = next(self._sequence)
        request = "".join(f"{path}\n" for path in paths) + f"-execute{number}\n"
        marker = f"{{ready{number}}}".encode()
        output: list[bytes] = []
        try:
            process.stdin.write(request.encode("utf-8"))
            process.stdin.flush()
            while True:
                line = self._lines.get(timeout=self.timeout)
                if line is None:
                    raise ExiftoolFailed("exiftool exited unexpectedly.")
                if line.rstrip(b"\r\n") == marker:
                    return b"".join(output)
                output.append(line)
        except queue.Empty as error:
            self._kill()
            raise ExiftoolFailed(f"exiftool did not answer within {self.timeout:g} s.") from error
        except (OSError, ExiftoolFailed) as error:
            self._kill()
            raise ExiftoolFailed("exiftool exited unexpectedly.") from error

    def read_tags(self, paths: Sequence[Path]) -> dict[Path, dict[str, object]]:
        """Date tags per readable file; files exiftool could not read are missing from the result."""
        if not paths:
            return {}
        with telemetry.exiftool_read(len(paths)) as span:
            tags = self._read_tags(paths)
            span.set_attribute("media.exiftool.files_read", len(tags))
            return tags

    def _read_tags(self, paths: Sequence[Path]) -> dict[Path, dict[str, object]]:
        with self._lock:
            if self._process is None or self._process.poll() is not None:
                self._start()
            output = self._execute([str(path) for path in paths])
        try:
            entries = json.loads(output) if output.strip() else []
        except ValueError as error:
            raise ExiftoolFailed("exiftool returned malformed output.") from error
        requested = {str(path): path for path in paths}
        return {
            requested[entry["SourceFile"]]: {key: value for key, value in entry.items() if key != "SourceFile"}
            for entry in entries
            if isinstance(entry, dict) and entry.get("SourceFile") in requested
        }

    def _kill(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            process.kill()
            process.wait()
        for pipe in (process.stdin, process.stdout):
            try:
                if pipe is not None:
                    pipe.close()
            except OSError:
                pass

    def close(self) -> None:
        """Ask exiftool to exit, killing it if it does not."""
        with self._lock:
            process, self._process = self._process, None
            if process is None:
                return
            try:
                assert process.stdin is not None
                process.stdin.write(b"-stay_open\nFalse\n")
                process.stdin.close()
                process.wait(timeout=5)
            except OSError, subprocess.TimeoutExpired:
                process.kill()
                process.wait()
