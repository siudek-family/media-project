import asyncio
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from media_server import exiftool, server
from media_server.errors import MediaConfigurationError
from media_server.filesystem import MediaFileService
from media_server.index import FileMetadata, IndexConfiguration, IndexDiagnostic, IndexView
from media_server.index_coordinator import IndexCoordinator, IndexMutationError
from media_server.libraries import Libraries
from media_server.watcher import MediaWatcher
from tests.media_fixtures import requires_exiftool, write_png


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def index_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MediaFileService:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    service = MediaFileService(Libraries({"family": root}), catalog)
    service.index_configuration = IndexConfiguration()
    monkeypatch.setattr(server, "media_service", service)
    monkeypatch.setattr(server, "media_index", None)
    monkeypatch.setattr(server, "rename_candidates", None)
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
        "get_file_info",
        "compute_checksum",
        "create_inventory",
        "rename_media_file",
        "move_media_file",
        "get_media_index_status",
        "get_media_stats",
        "get_rename_candidates",
    }
    assert not tool_names & {"list_media_files", "list_indexed_media_files"}


def test_root_listing_does_not_disclose_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "media_service", SimpleNamespace(configured_roots=lambda: [{"root_id": "family"}]))

    assert json.loads(server.list_configured_roots()) == [{"root_id": "family"}]


def test_main_reports_configuration_failure_without_traceback(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def fail_to_load() -> None:
        raise MediaConfigurationError("Configured catalog directory is unavailable: No such file or directory: '/media/catalog'")

    monkeypatch.setattr(server, "load_media_service", fail_to_load)
    monkeypatch.setattr(server.mcp, "run", lambda: pytest.fail("Server should not start."))

    with pytest.raises(SystemExit) as exc_info:
        server.main()

    captured = capsys.readouterr()
    assert exc_info.value.code == 1
    assert captured.out == ""
    assert captured.err == (
        "Media MCP server failed to start: Configured catalog directory is unavailable: No such file or directory: '/media/catalog'\n"
    )
    assert "Traceback" not in captured.err


@pytest.mark.anyio
@pytest.mark.parametrize("phase", ["scanning", "waiting"])
async def test_lifespan_stops_worker_and_rejects_pending_commands(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    root = tmp_path / "media"
    (root / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    if phase == "scanning":
        original_walk = index_service.walk_index

        def walk(root_id: str, start: str = ""):
            paused.set()
            assert release.wait(5)
            yield from original_walk(root_id, start)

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
        assert not any(thread.name == "media-index-watcher" for thread in threading.enumerate())
        assert sorted(path.name for path in tmp_path.iterdir()) == ["catalog", "media"]
    finally:
        release.set()
        if shutdown is None:
            await lifespan.__aexit__(None, None, None)
        elif not shutdown.done():
            await shutdown


@pytest.mark.anyio
async def test_lifespan_starts_when_notifications_are_unavailable(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "media" / "file").write_bytes(b"x")

    def unavailable(self, root_id: str, root: Path) -> None:
        raise OSError(f"simulated watch limit for {root}")

    monkeypatch.setattr(MediaWatcher, "watch", unavailable)
    async with server.index_lifespan(server.mcp):
        await wait_for(lambda: json.loads(server.get_media_index_status("family"))["state"] == "ready")
        status = json.loads(server.get_media_index_status("family"))
        assert status["live_notifications"] is False
        assert status["verified"] is True
        assert [error["code"] for error in status["errors"]] == ["notifications_unavailable"]
        assert str(tmp_path) not in json.dumps(status)
        stats = json.loads(server.get_media_stats("family"))
        assert stats["total"] == {"files": 1, "bytes": 1}
        assert str(tmp_path) not in json.dumps(stats)
    assert server.media_index is None


@pytest.mark.anyio
async def test_mutation_acknowledgment_does_not_block_status(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "media" / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    original_walk = index_service.walk_index

    def walk(root_id: str, start: str = ""):
        paused.set()
        assert release.wait(5)
        yield from original_walk(root_id, start)

    monkeypatch.setattr(index_service, "walk_index", walk)

    def text(result) -> str:
        assert len(result.content) == 1
        return result.content[0].text

    async with server.index_lifespan(server.mcp):
        coordinator = server._get_media_index()
        mutation = None
        try:
            assert await asyncio.to_thread(paused.wait, 5)
            rename = {"root_id": "family", "source_path": "source", "destination_path": "destination"}
            mutation = asyncio.create_task(server.mcp.call_tool("rename_media_file", rename))
            await wait_for(lambda: bool(coordinator._commands))
            response = await asyncio.wait_for(server.mcp.call_tool("get_media_index_status", {"root_id": "family"}), 1)
            assert response
            assert not mutation.done()
            release.set()
            assert text(await asyncio.wait_for(mutation, 5)) == "destination"
            assert coordinator.view.paths("family") == ["destination"]
            with pytest.raises(ToolError, match="traversal"):
                await server.mcp.call_tool("rename_media_file", {**rename, "source_path": "../outside"})
            (tmp_path / "media" / "album").mkdir()
            (tmp_path / "media" / "album" / "existing").write_bytes(b"keep")
            move = {"root_id": "family", "source_path": "destination"}
            with pytest.raises(ToolError, match="no overwrite"):
                await server.mcp.call_tool("move_media_file", {**move, "destination_path": "album/existing"})
            assert text(await server.mcp.call_tool("move_media_file", {**move, "destination_path": "album/moved"})) == "album/moved"
        finally:
            release.set()
            if mutation is not None and not mutation.done():
                await mutation


def test_index_queries_are_memory_only_and_expose_freshness(monkeypatch: pytest.MonkeyPatch) -> None:
    view = IndexView(["family"])
    view.publish(
        "family",
        (FileMetadata("z.mov", "z.mov", 1, "now"), FileMetadata("a.jpg", "nested/a.jpg", 2, "now"), FileMetadata("b", "b", 3, "now")),
    )
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=view))
    monkeypatch.setattr(Path, "stat", lambda *args, **kwargs: pytest.fail("Query must not read filesystem"))
    stats = json.loads(server.get_media_stats("family"))
    assert stats["total"] == {"files": 3, "bytes": 6}
    assert stats["media"] == {"files": 2, "bytes": 3}
    assert set(stats["by_kind"]) == {"image", "video", "audio", "other"}
    assert [item["extension"] for item in stats["by_extension"]] == ["", ".jpg", ".mov"]
    assert stats["other_extensions"] == {"extensions": 0, "files": 0, "bytes": 0}
    assert stats["record_count"] == 3
    assert stats["revision"] == json.loads(server.get_media_index_status("family"))["revision"]
    assert stats["state"] == "scanning" and stats["verified"] is False
    view.activity("family", "ready", verified=True, timestamp="historical")
    assert json.loads(server.get_media_index_status("family"))["verified"] is True
    for state in ("scanning", "degraded", "error"):
        error = IndexDiagnostic("family", "nested/a", "failure", "Relative diagnostic.")
        view.activity("family", state, errors=(error,))
        for tool in (server.get_media_index_status, server.get_media_stats):
            status = json.loads(tool("family"))
            assert status["state"] == state
            assert status["verified"] is False
            assert status["last_successful_reconciliation_at"] == "historical"
            assert status["errors"][0]["relative_path"] == "nested/a"


def test_index_queries_reject_unknown_roots(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=IndexView(["family"])))
    for tool in [server.get_media_index_status, server.get_media_stats]:
        with pytest.raises(MediaConfigurationError, match="Unknown media root"):
            tool("unknown")


@pytest.mark.anyio
async def test_unknown_root_reaches_the_client_as_a_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=IndexView(["family"])))
    with pytest.raises(ToolError, match="Unknown media root: unknown"):
        await server.mcp.call_tool("get_media_stats", {"root_id": "unknown"})


def test_main_serves_streamable_http_with_configured_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setenv("MEDIA_MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MEDIA_MCP_HOST", "0.0.0.0")
    monkeypatch.setenv("MEDIA_MCP_PORT", "8123")
    monkeypatch.setenv("MEDIA_MCP_ALLOWED_HOSTS", "media-mcp:*, other:8123")
    monkeypatch.setattr(server, "load_media_service", lambda: SimpleNamespace())
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: calls.append(kwargs))

    server.main()

    assert len(calls) == 1
    options = calls[0]
    assert (options["transport"], options["host"], options["port"]) == ("streamable-http", "0.0.0.0", 8123)
    security = options["transport_security"]
    assert isinstance(security, TransportSecuritySettings) and security.enable_dns_rebinding_protection
    assert security.allowed_hosts[:2] == ["media-mcp:*", "other:8123"]


@pytest.mark.parametrize(("variable", "value"), [("MEDIA_MCP_TRANSPORT", "sse"), ("MEDIA_MCP_PORT", "abc"), ("MEDIA_MCP_PORT", "8\u00b2")])
def test_main_rejects_invalid_transport_settings(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], variable: str, value: str
) -> None:
    monkeypatch.setenv("MEDIA_MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv(variable, value)
    monkeypatch.setattr(server, "load_media_service", lambda: pytest.fail("Configuration should not load."))
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: pytest.fail("Server should not start."))

    with pytest.raises(SystemExit) as exc_info:
        server.main()

    assert exc_info.value.code == 1
    assert capsys.readouterr().err.startswith("Media MCP server failed to start: ")


@pytest.mark.anyio
async def test_session_cancelled_during_index_start_leaves_no_running_worker(
    index_service: MediaFileService, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = threading.Event(), threading.Event()
    coordinators: list[IndexCoordinator] = []
    original_start = IndexCoordinator.start

    def start(self: IndexCoordinator) -> None:
        coordinators.append(self)
        started.set()
        assert release.wait(5)
        original_start(self)

    monkeypatch.setattr(IndexCoordinator, "start", start)

    async def session() -> None:
        async with server.index_lifespan(server.mcp):
            await asyncio.sleep(10)

    async with anyio.create_task_group() as group:
        group.start_soon(session)
        assert await asyncio.to_thread(started.wait, 5)
        group.cancel_scope.cancel()
        release.set()

    assert server.media_index is None
    assert not coordinators[0].running
    async with server.index_lifespan(server.mcp):
        assert server._get_media_index().running


@pytest.mark.anyio
async def test_media_errors_reach_the_client_but_unexpected_errors_stay_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(message: str, error: type[Exception]):
        def tool(*args, **kwargs):
            raise error(message)

        return tool

    monkeypatch.setattr(
        server,
        "media_index",
        SimpleNamespace(
            view=SimpleNamespace(
                status=fail("Filesystem operation succeeded but indexing failed. Do not blindly retry.", IndexMutationError),
                stats=fail("/secret/host/path", RuntimeError),
            )
        ),
    )

    with pytest.raises(ToolError, match="Do not blindly retry"):
        await server.mcp.call_tool("get_media_index_status", {"root_id": "family"})
    with pytest.raises(ToolError) as hidden:
        await server.mcp.call_tool("get_media_stats", {"root_id": "family"})
    assert "/secret/host/path" not in str(hidden.value)
    with pytest.raises(IndexMutationError):
        server.get_media_index_status("family")


@pytest.mark.anyio
@requires_exiftool
async def test_rename_candidates_after_first_pass_and_shutdown_stops_exiftool(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    month = tmp_path / "media" / "2020" / "05"
    month.mkdir(parents=True)
    write_png(month / "IMG_1.PNG", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    write_png(month / "IMG_2.png", EXIF_DateTimeOriginal="2019:03:02 10:00:00")
    write_png(month / "20200501-000000.done.png", EXIF_DateTimeOriginal="2020:05:01 00:00:00")
    clients: list[exiftool.ExiftoolClient] = []
    original_init = exiftool.ExiftoolClient.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        clients.append(self)

    monkeypatch.setattr(exiftool.ExiftoolClient, "__init__", init)
    async with server.index_lifespan(server.mcp):
        await wait_for(lambda: json.loads(server.get_rename_candidates("family"))["current"])
        response = json.loads(server.get_rename_candidates("family"))
        assert [(item["relative_path"], item["proposed_name"]) for item in response["rename_candidates"]] == [
            ("2020/05/IMG_1.PNG", "20200512-143015.IMG_1.png")
        ]
        assert [(item["relative_path"], item["expected_folder"]) for item in response["misplaced"]] == [("2020/05/IMG_2.png", "2019/03")]
        assert str(tmp_path) not in json.dumps(response)
        assert sorted(path.name for path in month.iterdir()) == ["20200501-000000.done.png", "IMG_1.PNG", "IMG_2.png"]
        process = clients[0]._process
        worker = server.rename_candidates
        assert process is not None and process.poll() is None
    assert process.poll() is not None
    assert worker is not None and not worker._thread.is_alive()
    assert server.rename_candidates is None


@pytest.mark.anyio
async def test_rename_candidates_report_missing_exiftool_while_other_tools_work(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "media" / "2020" / "05").mkdir(parents=True)
    (tmp_path / "media" / "2020" / "05" / "IMG_1.jpg").write_bytes(b"x")
    original_init = exiftool.ExiftoolClient.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.executable = str(tmp_path / "no-exiftool")

    monkeypatch.setattr(exiftool.ExiftoolClient, "__init__", init)
    async with server.index_lifespan(server.mcp):
        await wait_for(lambda: json.loads(server.get_rename_candidates("family"))["state"] == "unavailable")
        response = json.loads(server.get_rename_candidates("family"))
        assert response["current"] is False and response["rename_candidates"] == [] and response["misplaced"] == []
        assert "exiftool" in response["error"] and str(tmp_path) not in response["error"]
        assert json.loads(server.get_media_stats("family"))["total"]["files"] == 1
        assert json.loads(server.get_file_info("family", "2020/05/IMG_1.jpg"))["size_bytes"] == 1


@pytest.mark.anyio
async def test_rename_candidates_reject_unknown_root_and_before_start(
    index_service: MediaFileService, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ToolError, match="not running"):
        await server.mcp.call_tool("get_rename_candidates", {"root_id": "family"})
    async with server.index_lifespan(server.mcp):
        with pytest.raises(ToolError, match="Unknown media root: unknown"):
            await server.mcp.call_tool("get_rename_candidates", {"root_id": "unknown"})
        pending = json.loads(server.get_rename_candidates("family"))
        assert pending["state"] in ("pending", "ready") and set(pending) == {
            "root_id",
            "state",
            "index_revision",
            "computed_revision",
            "current",
            "verified",
            "rename_candidates",
            "rename_candidates_truncated",
            "misplaced",
            "misplaced_truncated",
            "error",
        }
