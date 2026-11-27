import asyncio
import json
import sqlite3
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from media_server import server
from media_server.config import IndexConfiguration
from media_server.filesystem import InvalidMediaPath, MediaConfigurationError, MediaFileService
from media_server.index import FileMetadata, IndexDelta, IndexDiagnostic, IndexStorage, IndexStorageError, IndexView
from media_server.index_coordinator import IndexCoordinator, IndexMutationError


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def index_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MediaFileService:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    service = MediaFileService({"family": root}, catalog)
    service.index_configuration = IndexConfiguration(tmp_path / "state" / "db")
    monkeypatch.setattr(server, "media_service", service)
    monkeypatch.setattr(server, "media_index", None)
    return service


async def wait_for(predicate) -> None:
    deadline = time.monotonic() + 5
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail("Timed out waiting for media index")
        await asyncio.sleep(0.002)


def test_server_registers_expected_tools() -> None:
    tool_names = {tool.name for tool in server.mcp._tool_manager.list_tools()}

    assert tool_names == {
        "list_configured_roots",
        "list_media_files",
        "get_file_info",
        "compute_checksum",
        "create_inventory",
        "rename_media_file",
        "move_media_file",
        "get_media_index_status",
        "list_indexed_media_files",
    }


def test_root_listing_does_not_disclose_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        server,
        "media_service",
        SimpleNamespace(configured_roots=lambda: [{"root_id": "family"}]),
    )

    assert json.loads(server.list_configured_roots()) == [
        {"root_id": "family"}
    ]


def test_main_reports_configuration_failure_without_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_to_load() -> None:
        raise MediaConfigurationError(
            "Configured catalog directory is unavailable: "
            "No such file or directory: '/media/catalog'"
        )

    monkeypatch.setattr(server, "load_media_service", fail_to_load)
    monkeypatch.setattr(
        server.mcp, "run", lambda: pytest.fail("Server should not start.")
    )

    with pytest.raises(SystemExit) as exc_info:
        server.main()

    captured = capsys.readouterr()
    assert exc_info.value.code == 1
    assert captured.out == ""
    assert captured.err == (
        "Media MCP server failed to start: "
        "Configured catalog directory is unavailable: "
        "No such file or directory: '/media/catalog'\n"
    )
    assert "Traceback" not in captured.err


@pytest.mark.anyio
@pytest.mark.parametrize("phase", ["loading", "scanning", "waiting"])
async def test_lifespan_stops_worker_and_rejects_pending_commands(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str,
) -> None:
    root = tmp_path / "media"
    (root / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    if phase == "loading":
        store = IndexStorage(index_service.index_configuration.database_path, index_service.index_root_bindings())
        record = index_service.index_file_info("family", "source")
        store.apply("family", (record,))
        store.close()
        original_load = IndexStorage.load_batch
        def load(self, *args):
            batch = original_load(self, *args)
            paused.set()
            assert release.wait(5)
            return batch
        monkeypatch.setattr(IndexStorage, "load_batch", load)
    elif phase == "scanning":
        original_walk = index_service.walk_index
        def walk(root_id: str):
            paused.set()
            assert release.wait(5)
            yield from original_walk(root_id)
        monkeypatch.setattr(index_service, "walk_index", walk)
    lifespan = server.index_lifespan(server.mcp)
    await lifespan.__aenter__()
    coordinator = server._get_media_index()
    pending_command = None
    shutdown = None
    try:
        if phase == "waiting":
            await wait_for(lambda: coordinator.view.status("family")["state"] == "ready")
        else:
            assert await asyncio.to_thread(paused.wait, 5)
            assert coordinator.view.status("family")["verified"] is False
            pending_command = asyncio.create_task(asyncio.to_thread(coordinator.acknowledge_mutation, "family", "source", "dest"))
            await wait_for(lambda: bool(coordinator._commands))
        shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
        await wait_for(coordinator._stop.is_set)
        release.set()
        await asyncio.wait_for(shutdown, 5)
        if pending_command is not None:
            with pytest.raises(IndexMutationError, match="worker stopped"):
                await pending_command
        assert not coordinator.running
        assert server.media_index is None
        if phase != "waiting":
            assert coordinator.view.status("family")["verified"] is False
            assert coordinator.view.status("family")["last_successful_reconciliation_at"] is None
        with pytest.raises(IndexMutationError, match="unavailable"):
            coordinator.acknowledge_mutation("family", "source", "dest")
        reopened = IndexStorage(index_service.index_configuration.database_path, index_service.index_root_bindings())
        reopened.close()
    finally:
        release.set()
        if shutdown is None:
            await lifespan.__aexit__(None, None, None)
        elif not shutdown.done():
            await shutdown


@pytest.mark.anyio
async def test_lifespan_reports_database_open_failure(index_service: MediaFileService, tmp_path: Path) -> None:
    database = index_service.index_configuration.database_path
    database.parent.mkdir()
    database.write_bytes(b"corrupt")
    with pytest.raises(IndexStorageError):
        async with server.index_lifespan(server.mcp):
            pytest.fail("Corrupt index must not start")
    assert server.media_index is None
    assert database.read_bytes() == b"corrupt"


@pytest.mark.anyio
async def test_mutation_acknowledgment_does_not_block_status(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "media" / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    original_walk = index_service.walk_index
    def walk(root_id: str):
        paused.set()
        assert release.wait(5)
        yield from original_walk(root_id)
    monkeypatch.setattr(index_service, "walk_index", walk)
    async with server.index_lifespan(server.mcp):
        coordinator = server._get_media_index()
        mutation = None
        try:
            assert await asyncio.to_thread(paused.wait, 5)
            mutation = asyncio.create_task(server.rename_media_file("family", "source", "destination"))
            await wait_for(lambda: bool(coordinator._commands))
            response = await asyncio.wait_for(server.mcp.call_tool("get_media_index_status", {"root_id": "family"}), 1)
            assert response
            assert not mutation.done()
            release.set()
            assert await asyncio.wait_for(mutation, 5) == "destination"
            assert json.loads(server.list_indexed_media_files("family"))["records"][0]["relative_path"] == "destination"
            with pytest.raises(InvalidMediaPath, match="traversal"):
                await server.rename_media_file("family", "../outside", "bad")
            (tmp_path / "media" / "album").mkdir()
            (tmp_path / "media" / "album" / "existing").write_bytes(b"keep")
            with pytest.raises(InvalidMediaPath, match="no overwrite"):
                await server.move_media_file("family", "destination", "album/existing")
            assert await server.move_media_file("family", "destination", "album/moved") == "album/moved"
        finally:
            release.set()
            if mutation is not None and not mutation.done():
                await mutation


def test_index_queries_are_coherent_recursive_and_memory_only(monkeypatch: pytest.MonkeyPatch) -> None:
    view = IndexView(["family"])
    view.publish("family", IndexDelta((
        FileMetadata("z", "z", 1, "now"), FileMetadata("a", "nested/a", 2, "now"), FileMetadata("b", "b", 3, "now"),
    )))
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=view))
    monkeypatch.setattr(Path, "stat", lambda *args, **kwargs: pytest.fail("Query must not read filesystem"))
    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: pytest.fail("Query must not open database"))
    page = json.loads(server.list_indexed_media_files("family", 1, 1))
    assert [item["relative_path"] for item in page["records"]] == ["nested/a"]
    assert page["total_count"] == page["record_count"] == 3
    assert page["revision"] == json.loads(server.get_media_index_status("family"))["revision"]
    assert page["state"] == "loading" and page["verified"] is False
    assert json.loads(server.list_indexed_media_files("family", 9))["records"] == []
    view.activity("family", "ready", verified=True, timestamp="historical")
    assert json.loads(server.get_media_index_status("family"))["verified"] is True
    for state in ("scanning", "degraded", "error"):
        error = IndexDiagnostic("family", "nested/a", "failure", "Relative diagnostic.")
        view.activity("family", state, errors=(error,))
        status = json.loads(server.get_media_index_status("family"))
        assert status["state"] == state
        assert status["verified"] is False
        assert status["last_successful_reconciliation_at"] == "historical"
        assert status["errors"][0]["relative_path"] == "nested/a"


@pytest.mark.parametrize(("offset", "limit"), [(-1, 100), (0, 0), (0, 1001), (True, 100), (0, False), (0.5, 100), (0, "10")])
def test_index_queries_reject_invalid_numeric_inputs(monkeypatch: pytest.MonkeyPatch, offset, limit) -> None:
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=IndexView(["family"])))
    with pytest.raises(MediaConfigurationError):
        server.list_indexed_media_files("family", offset, limit)


def test_index_queries_reject_unknown_roots(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=IndexView(["family"])))
    for tool in [server.get_media_index_status, server.list_indexed_media_files]:
        with pytest.raises(MediaConfigurationError, match="Unknown media root"):
            tool("unknown")


@pytest.mark.anyio
@pytest.mark.parametrize("argument", [{"offset": True}, {"limit": 1.5}, {"offset": "1"}, {"limit": 1001}])
async def test_wire_pagination_rejects_coercible_invalid_values(monkeypatch: pytest.MonkeyPatch, argument: dict) -> None:
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=IndexView(["family"])))
    with pytest.raises(Exception, match="validation error"):
        await server.mcp.call_tool("list_indexed_media_files", {"root_id": "family", **argument})


def test_main_serves_streamable_http_with_configured_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setenv("MEDIA_MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MEDIA_MCP_HOST", "0.0.0.0")
    monkeypatch.setenv("MEDIA_MCP_PORT", "8123")
    monkeypatch.setenv("MEDIA_MCP_ALLOWED_HOSTS", "media-mcp:*, other:8123")
    monkeypatch.setattr(server, "load_media_service", lambda: SimpleNamespace())
    monkeypatch.setattr(server.mcp, "settings", server.mcp.settings.model_copy())
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: calls.append(kwargs))

    server.main()

    assert calls == [{"transport": "streamable-http"}]
    assert (server.mcp.settings.host, server.mcp.settings.port) == ("0.0.0.0", 8123)
    security = server.mcp.settings.transport_security
    assert security is not None and security.enable_dns_rebinding_protection
    assert security.allowed_hosts[:2] == ["media-mcp:*", "other:8123"]


@pytest.mark.parametrize(("variable", "value"), [("MEDIA_MCP_TRANSPORT", "sse"), ("MEDIA_MCP_PORT", "abc")])
def test_main_rejects_invalid_transport_settings(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], variable: str, value: str
) -> None:
    monkeypatch.setenv("MEDIA_MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv(variable, value)
    monkeypatch.setattr(server, "load_media_service", lambda: pytest.fail("Configuration should not load."))
    monkeypatch.setattr(server.mcp, "settings", server.mcp.settings.model_copy())
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: pytest.fail("Server should not start."))

    with pytest.raises(SystemExit) as exc_info:
        server.main()

    assert exc_info.value.code == 1
    assert capsys.readouterr().err.startswith("Media MCP server failed to start: ")
