"""Temporary-root stdio integration test and its controlled child-server harness."""

import asyncio
import json
import sys
import threading
import time
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from media_server.config import load_media_service
from tests.media_fixtures import requires_exiftool, write_mp4, write_png


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def run_child(config_path: Path, control: Path) -> None:
    from media_server import server
    from media_server.rename_candidates import CandidateWorker

    # Every full pass marks candidates for recomputation; a short debounce lets them settle between the tests' short passes.
    original_init = CandidateWorker.__init__

    def fast_debounce(self, view, dates, *args) -> None:
        original_init(self, view, dates, 0.05, 0.2)

    CandidateWorker.__init__ = fast_debounce  # type: ignore[method-assign]

    service = load_media_service(config_path)
    original_walk = service.walk_index

    def controlled_walk(start: str = ""):
        if not start:  # Pause full passes only.
            (control / "paused").write_text("scanning")
            while not (control / "release").exists():
                if server.media_index is not None and server.media_index._stop.is_set():
                    return
                time.sleep(0.005)
        hold = control / "hold"
        for observation in original_walk(start):
            if hold.exists() and observation is not None and observation.relative_path == hold.read_text():
                # A slow walk: it finds nothing more for now, but keeps reaching its checkpoints.
                while hold.exists():
                    time.sleep(0.001)
                    yield None
            yield observation

    service.walk_index = controlled_walk
    server.media_service = service
    server.mcp.run()
    assert server.media_index is None and server.rename_candidates is None
    assert not any(thread.name in ("media-index", "rename-candidates") for thread in threading.enumerate())
    (control / "stopped").write_text("worker joined")


async def call_json(session: ClientSession, name: str, **arguments) -> dict:
    result = await session.call_tool(name, arguments)
    assert not result.is_error
    assert len(result.content) == 1 and isinstance(result.content[0], TextContent)
    return json.loads(result.content[0].text)


async def wait_path(path: Path) -> None:
    deadline = time.monotonic() + 5
    while not path.exists():
        assert time.monotonic() < deadline, f"Missing child-server control signal: {path.name}"
        await asyncio.sleep(0.005)


async def wait_status(session: ClientSession, predicate) -> dict:
    deadline = time.monotonic() + 5
    while True:
        status = await call_json(session, "get_media_index_status")
        if predicate(status):
            return status
        assert time.monotonic() < deadline, status
        await asyncio.sleep(0.005)


async def extension_counts(session: ClientSession) -> dict[str, tuple[int, int]]:
    stats = await call_json(session, "get_media_stats")
    return {item["extension"]: (item["files"], item["bytes"]) for item in stats["by_extension"]}


@pytest.mark.anyio
async def test_stdio_discovery_reconciliation_restart_and_cleanup(tmp_path: Path) -> None:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    (root / "a.jpg").write_bytes(b"x")
    (root / "nested").mkdir()
    (root / "nested" / "b.mp4").write_bytes(b"x")
    config_path = tmp_path / "config.json"
    # A short interval: after the initial pass, external changes arrive with the next periodic pass.
    config_path.write_text(
        json.dumps({"media_root": str(root), "catalog_root": str(catalog), "index": {"reconcile_interval_seconds": 0.2}})
    )
    for restart in (False, True):
        control = tmp_path / ("restart" if restart else "initial")
        control.mkdir()
        parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        with (control / "stderr").open("w+") as error_log:
            async with stdio_client(parameters, errlog=error_log) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=5) as session:
                    await session.initialize()
                    await wait_path(control / "paused")
                    status = await asyncio.wait_for(call_json(session, "get_media_index_status"), 1)
                    # Every process starts empty and unverified: nothing is restored from a previous run.
                    assert status["state"] == {"name": "scanning"}
                    started = await call_json(session, "get_media_stats")
                    assert started["record_count"] == started["total"]["files"] == 0
                    (control / "release").write_text("continue")
                    status = await wait_status(session, lambda status: status["state"]["name"] == "ready")
                    assert set(status["state"]) == {"name", "verified_at", "lists_checked_at"}
                    stats = await call_json(session, "get_media_stats")
                    assert await extension_counts(session) == (
                        {".jpg": (1, 1), ".mp3": (1, 1), ".mp4": (1, 7)} if restart else {".jpg": (1, 1), ".mp4": (1, 1)}
                    )
                    assert stats["media"] == ({"files": 3, "bytes": 9} if restart else {"files": 2, "bytes": 2})
                    assert stats["revision"] > started["revision"]
                    assert stats["errors"] == []
                    if restart:
                        assert (await call_json(session, "get_file_info", relative_path="c.mp3"))["size_bytes"] == 1
                    else:
                        (root / "late.jpg").write_bytes(b"x")
                        deadline = time.monotonic() + 5
                        while await extension_counts(session) != {".jpg": (2, 2), ".mp4": (1, 1)}:
                            assert time.monotonic() < deadline
                            await asyncio.sleep(0.01)
                        later = await call_json(session, "get_media_index_status")
                        assert later["state"]["lists_checked_at"] != status["state"]["lists_checked_at"]
                    tools = await session.list_tools()
                    assert len(tools.tools) == 8
            assert (control / "stopped").read_text() == "worker joined"
            error_log.seek(0)
            assert "Traceback" not in error_log.read()
        assert sorted(path.name for path in tmp_path.iterdir() if path.name not in ("initial", "restart")) == [
            "catalog",
            "config.json",
            "media",
        ]
        if not restart:
            (root / "a.jpg").unlink()
            (root / "nested" / "b.mp4").write_bytes(b"changed")
            (root / "c.mp3").write_bytes(b"x")


async def wait_candidates(session: ClientSession, predicate, current: bool = True) -> dict:
    deadline = time.monotonic() + 10
    while True:
        response = await call_json(session, "get_rename_candidates")
        if response["current"] is current and predicate(response):
            return response
        assert time.monotonic() < deadline, response
        await asyncio.sleep(0.02)


@pytest.mark.anyio
@requires_exiftool
async def test_stdio_rename_candidates_follow_reconciliation_and_renames(tmp_path: Path) -> None:
    from datetime import datetime

    root, catalog, control = tmp_path / "media", tmp_path / "catalog", tmp_path / "control"
    month = root / "2020" / "05"
    for directory in (month, catalog, control):
        directory.mkdir(parents=True)
    write_png(month / "IMG_1.PNG", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    write_png(month / "IMG_9.png", EXIF_DateTimeOriginal="2019:03:02 10:00:00")
    write_png(root / "IMG_0.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    (control / "release").write_text("continue")
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {"media_root": str(root), "catalog_root": str(catalog), "index": {"reconcile_interval_seconds": 1}, "timezone": "Europe/Warsaw"}
        )
    )
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    with (control / "stderr").open("w+") as error_log:
        async with stdio_client(parameters, errlog=error_log) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=5) as session:
                await session.initialize()
                first = await wait_candidates(session, lambda response: True)
                assert [(item["relative_path"], item["proposed_name"]) for item in first["rename_candidates"]] == [
                    ("2020/05/IMG_1.PNG", "20200512-143015.IMG_1.png")
                ]
                misplaced = [(item["relative_path"], item["expected_folder"]) for item in first["misplaced"]]
                assert misplaced == [("2020/05/IMG_9.png", "2019/03")]
                # A video added outside MCP arrives with the next periodic pass; its UTC time is converted to Warsaw time.
                write_mp4(month / "clip.MP4", datetime(2020, 5, 12, 12, 0, 0), None)
                added = await wait_candidates(session, lambda response: len(response["rename_candidates"]) == 2)
                assert added["rename_candidates"][1]["proposed_name"] == "20200512-140000.clip.mp4"
                assert added["rename_candidates"][1]["source_tag"] == "QuickTime:CreateDate"
                result = await session.call_tool(
                    "rename_media_file", {"source_path": "2020/05/IMG_1.PNG", "destination_path": "2020/05/20200512-143015.IMG_1.png"}
                )
                assert not result.is_error
                after = await wait_candidates(session, lambda response: len(response["rename_candidates"]) == 1)
                assert [item["relative_path"] for item in after["rename_candidates"]] == ["2020/05/clip.MP4"]
                assert str(tmp_path) not in json.dumps(after)
        assert (control / "stopped").read_text() == "worker joined"
        error_log.seek(0)
        assert "Traceback" not in error_log.read()


@pytest.mark.anyio
@requires_exiftool
async def test_stdio_proposals_are_listed_and_applied_during_the_first_pass(tmp_path: Path) -> None:
    root, catalog, control = tmp_path / "media", tmp_path / "catalog", tmp_path / "control"
    for directory in (root / "2019/01", root / "2020/05", root / "2021/01", catalog, control):
        directory.mkdir(parents=True)
    write_png(root / "2020/05/IMG_1.png", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    write_png(root / "2020/05/IMG_2.png", EXIF_DateTimeOriginal="2019:01:02 10:00:00")
    write_png(root / "2021/01/IMG_3.png", EXIF_DateTimeOriginal="2021:01:03 10:00:00")
    (control / "release").write_text("continue")
    (control / "hold").write_text("2021/01")
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"media_root": str(root), "catalog_root": str(catalog)}))
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
        cwd=str(Path(__file__).resolve().parents[1]),
    )

    def listed(response: dict) -> list[str]:
        return [item["relative_path"] for item in response["rename_candidates"]]

    with (control / "stderr").open("w+") as error_log:
        async with stdio_client(parameters, errlog=error_log) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=5) as session:
                await session.initialize()
                early = await wait_candidates(session, lambda response: listed(response) and response["misplaced"], current=False)
                assert listed(early) == ["2020/05/IMG_1.png"] and early["state"] == "computing" and not early["verified"]
                proposal = early["rename_candidates"][0]["proposed_name"]
                result = await session.call_tool(
                    "rename_media_file", {"source_path": "2020/05/IMG_1.png", "destination_path": f"2020/05/{proposal}"}
                )
                assert not result.is_error
                folder = early["misplaced"][0]["expected_folder"]
                result = await session.call_tool("move_media_file", {"source_path": "2020/05/IMG_2.png", "destination_folder": folder})
                assert not result.is_error
                moved = await wait_candidates(session, lambda response: listed(response) == ["2019/01/IMG_2.png"], current=False)
                assert moved["misplaced"] == []
                assert (await call_json(session, "get_media_index_status"))["state"] == {"name": "scanning"}
                (control / "hold").unlink()
                final = await wait_candidates(session, lambda response: True)
                assert listed(final) == ["2019/01/IMG_2.png", "2021/01/IMG_3.png"] and final["state"] == "ready"
        assert (control / "stopped").read_text() == "worker joined"
        error_log.seek(0)
        assert "Traceback" not in error_log.read()


@pytest.mark.anyio
@requires_exiftool
async def test_stdio_listed_camera_video_keeps_local_time(tmp_path: Path) -> None:
    from datetime import datetime

    root, catalog, control = tmp_path / "media", tmp_path / "catalog", tmp_path / "control"
    month = root / "2006" / "12"
    for directory in (month, catalog, control):
        directory.mkdir(parents=True)
    # The camera stores local time in QuickTime dates: 23:52:57 on New Year's Eve, not 00:52:57 on 1 January.
    write_mp4(month / "DSCN1853.MOV", datetime(2006, 12, 31, 23, 52, 57), None, UserData_Make="NIKON DIGITAL CAMERA", UserData_Model="S3")
    (control / "release").write_text("continue")
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "media_root": str(root),
                "catalog_root": str(catalog),
                "index": {"reconcile_interval_seconds": 1},
                "quicktime_local_time": [{"make": "Nikon Digital Camera", "model": "S3"}],
            }
        )
    )
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    with (control / "stderr").open("w+") as error_log:
        async with stdio_client(parameters, errlog=error_log) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=5) as session:
                await session.initialize()
                lists = await wait_candidates(session, lambda response: True)
                assert lists["misplaced"] == []
                assert [(item["relative_path"], item["proposed_name"], item["capture_time"]) for item in lists["rename_candidates"]] == [
                    ("2006/12/DSCN1853.MOV", "20061231-235257.DSCN1853.mov", "2006-12-31T23:52:57")
                ]
                result = await session.call_tool(
                    "rename_media_file", {"source_path": "2006/12/DSCN1853.MOV", "destination_path": "2006/12/20061231-235257.DSCN1853.mov"}
                )
                assert not result.is_error
                assert (month / "20061231-235257.DSCN1853.mov").is_file()
        error_log.seek(0)
        assert "Traceback" not in error_log.read()


if __name__ == "__main__":
    assert len(sys.argv) == 4 and sys.argv[1] == "--serve"
    run_child(Path(sys.argv[2]), Path(sys.argv[3]))
