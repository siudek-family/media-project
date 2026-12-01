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


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def run_child(config_path: Path, control: Path) -> None:
    from media_server import server

    service = load_media_service(config_path)
    original_walk = service.walk_index
    def controlled_walk(root_id: str, start: str = ""):
        if not start:  # Pause full passes only; notification-driven subtree walks run freely.
            (control / "paused").write_text("scanning")
            while not (control / "release").exists():
                if server.media_index is not None and server.media_index._stop.is_set():
                    return
                time.sleep(0.005)
        yield from original_walk(root_id, start)
    service.walk_index = controlled_walk
    server.media_service = service
    server.mcp.run()
    assert server.media_index is None
    assert not any(thread.name in ("media-index", "media-index-watcher") for thread in threading.enumerate())
    (control / "stopped").write_text("worker and watcher joined")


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
        status = await call_json(session, "get_media_index_status", root_id="family")
        if predicate(status):
            return status
        assert time.monotonic() < deadline, status
        await asyncio.sleep(0.005)


async def extension_counts(session: ClientSession) -> dict[str, tuple[int, int]]:
    stats = await call_json(session, "get_media_stats", root_id="family")
    return {item["extension"]: (item["files"], item["bytes"]) for item in stats["by_extension"]}


@pytest.mark.anyio
async def test_stdio_discovery_notifications_restart_and_cleanup(tmp_path: Path) -> None:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    (root / "a.jpg").write_bytes(b"x")
    (root / "nested").mkdir()
    (root / "nested" / "b.mp4").write_bytes(b"x")
    config_path = tmp_path / "config.json"
    # A one-hour interval: after the initial pass, changes can only arrive through notifications.
    config_path.write_text(json.dumps({
        "media_roots": {"family": str(root)}, "catalog_root": str(catalog), "index": {"reconcile_interval_seconds": 3600},
    }))
    for restart in (False, True):
        control = tmp_path / ("restart" if restart else "initial")
        control.mkdir()
        parameters = StdioServerParameters(
            command=sys.executable, args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        with (control / "stderr").open("w+") as error_log:
            async with stdio_client(parameters, errlog=error_log) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=5) as session:
                    await session.initialize()
                    await wait_path(control / "paused")
                    status = await asyncio.wait_for(call_json(session, "get_media_index_status", root_id="family"), 1)
                    # Every process starts empty and unverified: nothing is restored from a previous run.
                    assert status["state"] == "scanning"
                    assert status["verified"] is False
                    assert status["last_successful_reconciliation_at"] is None
                    assert status["live_notifications"] is True
                    started = await call_json(session, "get_media_stats", root_id="family")
                    assert started["record_count"] == started["total"]["files"] == 0
                    (control / "release").write_text("continue")
                    status = await wait_status(session, lambda status: status["state"] == "ready")
                    assert status["verified"] is True
                    stats = await call_json(session, "get_media_stats", root_id="family")
                    assert await extension_counts(session) == (
                        {".jpg": (1, 1), ".mp3": (1, 1), ".mp4": (1, 7)} if restart else {".jpg": (1, 1), ".mp4": (1, 1)}
                    )
                    assert stats["media"] == ({"files": 3, "bytes": 9} if restart else {"files": 2, "bytes": 2})
                    assert stats["revision"] > started["revision"]
                    assert stats["errors"] == []
                    if restart:
                        assert (await call_json(session, "get_file_info", root_id="family", relative_path="c.mp3"))["size_bytes"] == 1
                    else:
                        (root / "late.jpg").write_bytes(b"x")
                        deadline = time.monotonic() + 5
                        while await extension_counts(session) != {".jpg": (2, 2), ".mp4": (1, 1)}:
                            assert time.monotonic() < deadline
                            await asyncio.sleep(0.01)
                        assert (await call_json(session, "get_media_index_status", root_id="family"))[
                            "last_successful_reconciliation_at"] == status["last_successful_reconciliation_at"]
                    tools = await session.list_tools()
                    assert len(tools.tools) == 8
            assert (control / "stopped").read_text() == "worker and watcher joined"
            error_log.seek(0)
            assert "Traceback" not in error_log.read()
        assert sorted(path.name for path in tmp_path.iterdir() if path.name not in ("initial", "restart")) == [
            "catalog", "config.json", "media",
        ]
        if not restart:
            (root / "a.jpg").unlink()
            (root / "nested" / "b.mp4").write_bytes(b"changed")
            (root / "c.mp3").write_bytes(b"x")


if __name__ == "__main__":
    assert len(sys.argv) == 4 and sys.argv[1] == "--serve"
    run_child(Path(sys.argv[2]), Path(sys.argv[3]))
