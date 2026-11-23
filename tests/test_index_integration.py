"""Temporary-root stdio integration test and its controlled child-server harness."""

import asyncio
import json
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from media_server.config import load_media_service
from media_server.index import IndexStorage


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def run_child(config_path: Path, control: Path) -> None:
    from media_server import server

    service = load_media_service(config_path)
    original_walk = service.walk_index
    def controlled_walk(root_id: str):
        (control / "paused").write_text("scanning")
        while not (control / "release").exists():
            if server.media_index is not None and server.media_index._stop.is_set():
                return
            time.sleep(0.005)
        yield from original_walk(root_id)
    service.walk_index = controlled_walk
    server.media_service = service
    server.mcp.run()
    assert server.media_index is None
    assert not any(thread.name == "media-index" for thread in threading.enumerate())
    (control / "stopped").write_text("worker joined and storage closed")


async def call_json(session: ClientSession, name: str, **arguments) -> dict:
    result = await session.call_tool(name, arguments)
    assert not result.isError
    assert len(result.content) == 1 and isinstance(result.content[0], TextContent)
    return json.loads(result.content[0].text)


async def wait_path(path: Path) -> None:
    deadline = time.monotonic() + 5
    while not path.exists():
        assert time.monotonic() < deadline, f"Missing child-server control signal: {path.name}"
        await asyncio.sleep(0.005)


@pytest.mark.anyio
async def test_stdio_discovery_restart_recovery_and_cleanup(tmp_path: Path) -> None:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    (root / "a").write_bytes(b"x")
    (root / "nested").mkdir()
    (root / "nested" / "b").write_bytes(b"x")
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"media_roots": {"family": str(root)}, "catalog_root": str(catalog)}))
    database = tmp_path / ".media-index" / "index.sqlite3"
    historical = None
    for restart in (False, True):
        control = tmp_path / ("restart" if restart else "initial")
        control.mkdir()
        parameters = StdioServerParameters(
            command=sys.executable, args=[str(Path(__file__).resolve()), "--serve", str(config_path), str(control)],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        with (control / "stderr").open("w+") as error_log:
            async with stdio_client(parameters, errlog=error_log) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=5)) as session:
                    await session.initialize()
                    await wait_path(control / "paused")
                    status = await asyncio.wait_for(call_json(session, "get_media_index_status", root_id="family"), 1)
                    assert status["state"] == "scanning"
                    assert status["verified"] is False
                    assert status["last_successful_reconciliation_at"] == historical
                    restored = await call_json(session, "list_indexed_media_files", root_id="family")
                    assert restored["record_count"] == restored["total_count"] == (2 if restart else 0)
                    if restart:
                        assert [record["relative_path"] for record in restored["records"]] == ["a", "nested/b"]
                        assert restored["records"][1]["size_bytes"] == 1
                    (control / "release").write_text("continue")
                    deadline = time.monotonic() + 5
                    while True:
                        status = await call_json(session, "get_media_index_status", root_id="family")
                        if status["state"] == "ready":
                            break
                        assert time.monotonic() < deadline
                        await asyncio.sleep(0.005)
                    assert status["verified"] is True
                    historical = status["last_successful_reconciliation_at"]
                    page = await call_json(session, "list_indexed_media_files", root_id="family")
                    assert [record["relative_path"] for record in page["records"]] == (["c", "nested/b"] if restart else ["a", "nested/b"])
                    if restart:
                        assert page["records"][1]["size_bytes"] == 7
                        assert page["revision"] > restored["revision"]
                    assert page["errors"] == []
                    tools = await session.list_tools()
                    assert len(tools.tools) == 9
            assert (control / "stopped").read_text() == "worker joined and storage closed"
            error_log.seek(0)
            assert "Traceback" not in error_log.read()
        store = IndexStorage(database, {"family": root})
        assert len(store.load_batch("family", "", 100)) == 2
        store.close()
        if not restart:
            (root / "a").unlink()
            (root / "nested" / "b").write_bytes(b"changed")
            (root / "c").write_bytes(b"x")


if __name__ == "__main__":
    assert len(sys.argv) == 4 and sys.argv[1] == "--serve"
    run_child(Path(sys.argv[2]), Path(sys.argv[3]))
