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
from media_server.knowledge import KnowledgeBase, commands
from media_server.media_filesystem_coordinator import MediaFilesystemCoordinator, MediaIndexMutationError
from media_server.media_index import FileMetadata, MediaIndexConfiguration, MediaIndexDiagnostic
from media_server.media_root import MediaRoot
from tests.media_fixtures import requires_exiftool, write_png


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def index_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MediaFileService:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    service = MediaFileService(MediaRoot(root), catalog)
    service.index_configuration = MediaIndexConfiguration()
    monkeypatch.setattr(server, "media_service", service)
    monkeypatch.setattr(server, "media_index", None)
    monkeypatch.setattr(server, "rename_candidates", None)
    monkeypatch.setattr(server, "capture_dates", None)
    return service


async def wait_for(predicate) -> None:
    deadline = time.monotonic() + 5
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail("Timed out waiting for media index")
        await asyncio.sleep(0.002)


def text(result) -> str:
    assert len(result.content) == 1
    return result.content[0].text


def test_move_tool_takes_a_folder_and_no_file_name() -> None:
    [move] = [tool for tool in server.mcp._tool_manager.list_tools() if tool.name == "move_media_file"]

    assert set(move.parameters["properties"]) == {"source_path", "destination_folder"}
    assert set(move.parameters["required"]) == {"source_path", "destination_folder"}


def test_server_registers_expected_tools() -> None:
    tool_names = {tool.name for tool in server.mcp._tool_manager.list_tools()}

    assert tool_names == {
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


def test_no_tool_takes_a_root_identifier() -> None:
    for tool in server.mcp._tool_manager.list_tools():
        assert "root_id" not in tool.parameters.get("properties", {}), tool.name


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

        def walk(start: str = ""):
            paused.set()
            assert release.wait(5)
            yield from original_walk(start)

        monkeypatch.setattr(index_service, "walk_index", walk)
    lifespan = server.index_lifespan(server.mcp)
    await lifespan.__aenter__()
    coordinator = server._get_media_index()
    pending_command = None
    shutdown = None
    try:
        if phase == "waiting":
            await wait_for(lambda: coordinator.view.status()["state"]["name"] == "ready")
        else:
            assert await asyncio.to_thread(paused.wait, 5)
            assert coordinator.view.status()["state"] == {"name": "scanning"}
            pending_command = asyncio.create_task(asyncio.to_thread(coordinator.acknowledge_mutation, "source", "dest"))
            await wait_for(lambda: bool(coordinator._commands))
        shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
        await wait_for(coordinator._stop.is_set)
        release.set()
        await asyncio.wait_for(shutdown, 5)
        if pending_command is not None:
            with pytest.raises(MediaIndexMutationError, match="worker stopped"):
                await pending_command
        assert not coordinator.running
        assert server.media_index is None
        if phase != "waiting":
            # The cancelled first pass leaves the root degraded, never verified.
            assert "verified_at" not in coordinator.view.status()["state"]
        with pytest.raises(MediaIndexMutationError, match="unavailable"):
            coordinator.acknowledge_mutation("source", "dest")
        assert not any(thread.name == "media-index" for thread in threading.enumerate())
        assert sorted(path.name for path in tmp_path.iterdir()) == ["catalog", "media"]
    finally:
        release.set()
        if shutdown is None:
            await lifespan.__aexit__(None, None, None)
        elif not shutdown.done():
            await shutdown


@pytest.mark.anyio
async def test_move_tool_changes_only_the_month(index_service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    for folder in ("2001/02/Sylwester", "2001/01/Sylwester", "2001/01/Ferie", "import"):
        (root / folder).mkdir(parents=True)
    (root / "2001/02/Sylwester/a.jpg").write_bytes(b"x")

    async with server.index_lifespan(server.mcp):
        for folder in ("2001/01", "2001/01/Ferie", "2001", "import", ".", ""):
            with pytest.raises(ToolError, match="may only be moved to a folder yyyy/MM/Sylwester"):
                await server.mcp.call_tool("move_media_file", {"source_path": "2001/02/Sylwester/a.jpg", "destination_folder": folder})
        assert (root / "2001/02/Sylwester/a.jpg").exists()
        arguments = {"source_path": "2001/02/Sylwester/a.jpg", "destination_folder": "2001/01/Sylwester/"}
        assert text(await server.mcp.call_tool("move_media_file", arguments)) == "2001/01/Sylwester/a.jpg"


@pytest.mark.anyio
async def test_mutation_acknowledgment_does_not_block_status(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "media" / "source").write_bytes(b"x")
    paused, release = threading.Event(), threading.Event()
    original_walk = index_service.walk_index

    def walk(start: str = ""):
        paused.set()
        assert release.wait(5)
        yield from original_walk(start)

    monkeypatch.setattr(index_service, "walk_index", walk)

    async with server.index_lifespan(server.mcp):
        coordinator = server._get_media_index()
        mutation = None
        try:
            assert await asyncio.to_thread(paused.wait, 5)
            rename = {"source_path": "source", "destination_path": "destination"}
            mutation = asyncio.create_task(server.mcp.call_tool("rename_media_file", rename))
            await wait_for(lambda: bool(coordinator._commands))
            response = await asyncio.wait_for(server.mcp.call_tool("get_media_index_status", {}), 1)
            assert response
            assert not mutation.done()
            release.set()
            assert text(await asyncio.wait_for(mutation, 5)) == "destination"
            assert coordinator.view.paths() == ["destination"]
            with pytest.raises(ToolError, match="traversal"):
                await server.mcp.call_tool("rename_media_file", {**rename, "source_path": "../outside"})
            (tmp_path / "media" / "2001/02").mkdir(parents=True)
            (tmp_path / "media" / "2001/02" / "destination").write_bytes(b"keep")
            move = {"source_path": "destination", "destination_folder": "2001/02"}
            with pytest.raises(ToolError, match="already has a file or folder with that name"):
                await server.mcp.call_tool("move_media_file", move)
            (tmp_path / "media" / "2001/02" / "destination").unlink()
            with pytest.raises(ToolError, match="destination_folder"):
                await server.mcp.call_tool("move_media_file", {"source_path": "destination", "destination_path": "2001/02/moved"})
            assert (tmp_path / "media" / "destination").read_bytes() == b"x"
            assert text(await server.mcp.call_tool("move_media_file", move)) == "2001/02/destination"
            assert coordinator.view.paths() == ["2001/02/destination"]
        finally:
            release.set()
            if mutation is not None and not mutation.done():
                await mutation


def test_index_queries_are_memory_only_and_expose_freshness(monkeypatch: pytest.MonkeyPatch) -> None:
    view = KnowledgeBase()
    records = (FileMetadata("z.mov", "z.mov", 1, "now"), FileMetadata("a.jpg", "nested/a.jpg", 2, "now"), FileMetadata("b", "b", 3, "now"))
    view.handle(commands.ReportFilesObserved(records, 0))
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=view))
    monkeypatch.setattr(Path, "stat", lambda *args, **kwargs: pytest.fail("Query must not read filesystem"))
    stats = json.loads(server.get_media_stats())
    assert stats["total"] == {"files": 3, "bytes": 6}
    assert stats["media"] == {"files": 2, "bytes": 3}
    assert set(stats["by_kind"]) == {"image", "video", "audio", "other"}
    assert [item["extension"] for item in stats["by_extension"]] == ["", ".jpg", ".mov"]
    assert stats["other_extensions"] == {"extensions": 0, "files": 0, "bytes": 0}
    assert stats["record_count"] == 3
    assert stats["revision"] == json.loads(server.get_media_index_status())["revision"]
    assert stats["state"] == {"name": "scanning"}
    # Status reports completeness and freshness only; no notification state.
    status_keys = {"record_count", "revision", "state", "errors"}
    assert set(json.loads(server.get_media_index_status())) == status_keys
    assert set(stats) == status_keys | {"total", "media", "by_kind", "by_extension", "other_extensions"}
    view.handle(commands.ReportPassCompleted(0, "historical"))
    ready = {"name": "ready", "verified_at": "historical", "lists_checked_at": "historical"}
    assert json.loads(server.get_media_index_status())["state"] == ready
    error = MediaIndexDiagnostic("nested/a", "failure", "Relative diagnostic.")
    # A scanning root carries no errors: only a degraded or failed pass reports them.
    for state, message in (
        ({"name": "degraded", "lists_checked_at": "later"}, commands.ReportPassIncomplete(0, (error,), "later")),
        ({"name": "scanning"}, commands.ReportPassStarted()),
        ({"name": "error"}, commands.ReportPassFailed(error)),
    ):
        view.handle(message)
        for tool in (server.get_media_index_status, server.get_media_stats):
            status = json.loads(tool())
            assert status["state"] == state
            if state["name"] != "scanning":
                assert status["errors"][0]["relative_path"] == "nested/a"


@pytest.mark.anyio
async def test_a_stray_root_identifier_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    view = KnowledgeBase()
    view.handle(commands.ReportFilesObserved((FileMetadata("a.jpg", "a.jpg", 2, "now"),), 0))
    monkeypatch.setattr(server, "media_index", SimpleNamespace(view=view))
    for name in ("get_media_index_status", "get_media_stats"):
        response = json.loads(text(await server.mcp.call_tool(name, {"root_id": "unknown"})))
        assert response["record_count"] == 1 and "root_id" not in response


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
    coordinators: list[MediaFilesystemCoordinator] = []
    original_start = MediaFilesystemCoordinator.start

    def start(self: MediaFilesystemCoordinator) -> None:
        coordinators.append(self)
        started.set()
        assert release.wait(5)
        original_start(self)

    monkeypatch.setattr(MediaFilesystemCoordinator, "start", start)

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
                status=fail("Filesystem operation succeeded but indexing failed. Do not blindly retry.", MediaIndexMutationError),
                stats=fail("/secret/host/path", RuntimeError),
            )
        ),
    )

    with pytest.raises(ToolError, match="Do not blindly retry"):
        await server.mcp.call_tool("get_media_index_status", {})
    with pytest.raises(ToolError) as hidden:
        await server.mcp.call_tool("get_media_stats", {})
    assert "/secret/host/path" not in str(hidden.value)
    with pytest.raises(MediaIndexMutationError):
        server.get_media_index_status()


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
    write_png(month / "20200502-000000.to do.PNG", EXIF_DateTimeOriginal="2020:05:02 00:00:00")
    clients: list[exiftool.ExiftoolClient] = []
    original_init = exiftool.ExiftoolClient.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        clients.append(self)

    monkeypatch.setattr(exiftool.ExiftoolClient, "__init__", init)
    async with server.index_lifespan(server.mcp):
        await wait_for(lambda: json.loads(server.get_rename_candidates())["current"])
        response = json.loads(server.get_rename_candidates())
        assert [(item["relative_path"], item["proposed_name"]) for item in response["rename_candidates"]] == [
            ("2020/05/IMG_1.PNG", "20200512-143015.IMG_1.png")
        ]
        assert [(item["relative_path"], item["expected_folder"]) for item in response["misplaced"]] == [("2020/05/IMG_2.png", "2019/03")]
        assert response["format_fixes"] == [
            {"relative_path": "2020/05/20200502-000000.to do.PNG", "proposed_name": "20200502-000000.to_do.png"}
        ]
        assert response["format_fixes_total"] == 1 and response["format_fixes_truncated"] is False
        assert str(tmp_path) not in json.dumps(response)
        assert sorted(path.name for path in month.iterdir()) == [
            "20200501-000000.done.png",
            "20200502-000000.to do.PNG",
            "IMG_1.PNG",
            "IMG_2.png",
        ]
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
        await wait_for(lambda: json.loads(server.get_rename_candidates())["state"] == "unavailable")
        response = json.loads(server.get_rename_candidates())
        assert response["current"] is False and response["rename_candidates"] == [] and response["misplaced"] == []
        assert "exiftool" in response["error"] and str(tmp_path) not in response["error"]
        assert json.loads(server.get_media_stats())["total"]["files"] == 1
        assert json.loads(server.get_file_info("2020/05/IMG_1.jpg"))["size_bytes"] == 1


@pytest.mark.anyio
async def test_rename_candidates_before_start_and_with_a_stray_root_identifier(
    index_service: MediaFileService, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ToolError, match="not running"):
        await server.mcp.call_tool("get_rename_candidates", {})
    async with server.index_lifespan(server.mcp):
        stray = json.loads(text(await server.mcp.call_tool("get_rename_candidates", {"root_id": "unknown"})))
        assert stray["state"] in ("pending", "ready") and "root_id" not in stray
        pending = json.loads(server.get_rename_candidates())
        assert pending["state"] in ("pending", "ready") and set(pending) == {
            "state",
            "index_revision",
            "computed_revision",
            "current",
            "verified",
            "rename_candidates",
            "rename_candidates_truncated",
            "misplaced",
            "misplaced_truncated",
            "format_fixes",
            "format_fixes_truncated",
            "format_fixes_total",
            "error",
        }


# Naming rules enforced by rename_media_file


class FakeCaptureDates:
    """Stands in for the lifespan's CaptureDateReader: a capture date, None, or an exception per relative path."""

    def __init__(self, dates: dict[str, object]) -> None:
        self.dates = dates
        self.calls: list[str] = []

    def capture_date_of(self, relative_path: str):
        from media_server.normalization import CaptureDate

        self.calls.append(relative_path)
        value = self.dates.get(relative_path)
        if isinstance(value, Exception):
            raise value
        return None if value is None else CaptureDate(value, "ExifIFD:DateTimeOriginal")


def _files(tmp_path: Path, *paths: str) -> None:
    for relative in paths:
        target = tmp_path / "media" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")


async def _rename(source: str, destination: str) -> str:
    result = await server.mcp.call_tool("rename_media_file", {"source_path": source, "destination_path": destination})
    return result.content[0].text


@pytest.fixture
def capture_dates(monkeypatch: pytest.MonkeyPatch):
    """Install fake capture dates once the lifespan has set the real reader."""

    def install(dates: dict[str, object]) -> FakeCaptureDates:
        fake = FakeCaptureDates(dates)
        monkeypatch.setattr(server, "capture_dates", fake)
        return fake

    return install


@pytest.mark.anyio
async def test_dated_renames_accept_only_the_normalized_name(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2003/08/HPIM0225.JPG", "2006/10/Obraz 002.JPG", "2003/08/wakacje/HPIM0300.JPG", "2006/12/Obraz 036.jpg")
    async with server.index_lifespan(server.mcp):
        fake = capture_dates(
            {
                "2003/08/HPIM0225.JPG": datetime(2003, 8, 25, 15, 56, 28),
                "2006/10/Obraz 002.JPG": datetime(2006, 10, 19, 8, 22, 40),
                "2003/08/wakacje/HPIM0300.JPG": datetime(2003, 9, 2, 10, 0, 0),
                "2006/12/Obraz 036.jpg": datetime(2006, 10, 12, 9, 15, 54),
            }
        )
        with pytest.raises(ToolError, match=r"normalized name: 2003/08/20030825-155628\.HPIM0225\.jpg"):
            await _rename("2003/08/HPIM0225.JPG", "2003/08/20030825-120000.HPIM0225.jpg")
        with pytest.raises(ToolError, match="normalized name"):
            await _rename("2003/08/HPIM0225.JPG", "2003/08/plaża.jpg")
        with pytest.raises(ToolError, match="normalized name"):
            await _rename("2006/10/Obraz 002.JPG", "2006/10/20061019-082240.Obraz 002.JPG")
        with pytest.raises(ToolError, match=r"not allowed in 2006/12 \(allowed: 2006/12\); move"):
            await _rename("2006/12/Obraz 036.jpg", "2006/12/20061012-091554.Obraz_036.jpg")
        assert await _rename("2003/08/HPIM0225.JPG", "2003/08/20030825-155628.HPIM0225.jpg") == "2003/08/20030825-155628.HPIM0225.jpg"
        assert await _rename("2006/10/Obraz 002.JPG", "2006/10/20061019-082240.Obraz_002.jpg") == "2006/10/20061019-082240.Obraz_002.jpg"
        assert (
            await _rename("2003/08/wakacje/HPIM0300.JPG", "2003/08/wakacje/20030902-100000.HPIM0300.jpg")
            == "2003/08/wakacje/20030902-100000.HPIM0300.jpg"
        )
        with pytest.raises(ToolError, match="already has its normalized name"):
            await _rename("2003/08/20030825-155628.HPIM0225.jpg", "2003/08/x.jpg")
        assert server._get_media_index().view.paths()[:2] == [
            "2003/08/20030825-155628.HPIM0225.jpg",
            "2003/08/wakacje/20030902-100000.HPIM0300.jpg",
        ]
        assert "2006/12/Obraz 036.jpg" in fake.calls


@pytest.mark.anyio
async def test_format_fixes_need_no_metadata(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    _files(tmp_path, "2006/10/20061019-082240.Obraz 002.jpg", "2003/08/20030825-155628.HPIM0225.JPG", "2006/12/20070101-005257.x.mov")
    async with server.index_lifespan(server.mcp):
        fake = capture_dates({})
        assert await _rename("2006/10/20061019-082240.Obraz 002.jpg", "2006/10/20061019-082240.Obraz_002.jpg")
        assert await _rename("2003/08/20030825-155628.HPIM0225.JPG", "2003/08/20030825-155628.HPIM0225.jpg")
        with pytest.raises(ToolError, match="not allowed in 2006/12"):
            await _rename("2006/12/20070101-005257.x.mov", "2006/12/20070101-005257.x.mov2")
        assert fake.calls == []


@pytest.mark.anyio
async def test_stem_that_repeats_the_capture_date_is_left_out(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2026/12/20261202_230315.jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2026/12/20261202_230315.jpg": datetime(2026, 12, 2, 23, 3, 15)})
        with pytest.raises(ToolError, match=r"normalized name: 2026/12/20261202-230315\.jpg"):
            await _rename("2026/12/20261202_230315.jpg", "2026/12/20261202-230315.20261202_230315.jpg")
        assert await _rename("2026/12/20261202_230315.jpg", "2026/12/20261202-230315.jpg") == "2026/12/20261202-230315.jpg"


@pytest.mark.anyio
async def test_leading_day_that_matches_is_left_out(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2006/10/20061020_DSCN1111.MOV")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2006/10/20061020_DSCN1111.MOV": datetime(2006, 10, 20, 20, 11, 54)})
        destination = "2006/10/20061020-201154.DSCN1111.mov"
        assert await _rename("2006/10/20061020_DSCN1111.MOV", destination) == destination


@pytest.mark.anyio
async def test_ddmmyyyy_day_before_a_counter_is_left_out(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2008/08/04082008(002).jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2008/08/04082008(002).jpg": datetime(2008, 8, 4, 21, 9, 7)})
        destination = "2008/08/20080804-210907.002.jpg"
        assert await _rename("2008/08/04082008(002).jpg", destination) == destination


@pytest.mark.anyio
async def test_dashed_date_and_time_that_matches_is_left_out(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2010/08/2010-08-28 17.59.38.jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2010/08/2010-08-28 17.59.38.jpg": datetime(2010, 8, 28, 17, 59, 38)})
        destination = "2010/08/20100828-175938.jpg"
        assert await _rename("2010/08/2010-08-28 17.59.38.jpg", destination) == destination


@pytest.mark.anyio
async def test_rename_collision_uses_live_folder_names(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2020/05/IMG_1234.JPG")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2020/05/IMG_1234.JPG": datetime(2020, 5, 12, 14, 30, 15)})
        _files(tmp_path, "2020/05/20200512-143015.IMG_1234.jpg")  # not yet indexed
        with pytest.raises(ToolError, match=r"20200512-143015-1\.IMG_1234\.jpg"):
            await _rename("2020/05/IMG_1234.JPG", "2020/05/20200512-143015.IMG_1234.jpg")
        assert await _rename("2020/05/IMG_1234.JPG", "2020/05/20200512-143015-1.IMG_1234.jpg")


@pytest.mark.anyio
async def test_rename_refused_without_capture_date(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    _files(tmp_path, "2020/05/nodate.jpg", "2020/05/b.jpg", "2020/05/20200501-000000.c d.jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({"2020/05/b.jpg": exiftool.ExiftoolUnavailable("exiftool cannot be started: No such file or directory")})
        with pytest.raises(ToolError, match="no usable capture date"):
            await _rename("2020/05/nodate.jpg", "2020/05/20200501-000000.nodate.jpg")
        with pytest.raises(ToolError, match="Metadata reading is unavailable"):
            await _rename("2020/05/b.jpg", "2020/05/20200501-000000.b.jpg")
        assert await _rename("2020/05/20200501-000000.c d.jpg", "2020/05/20200501-000000.c_d.jpg")
        server.capture_dates = None
        with pytest.raises(ToolError, match="Metadata reading is unavailable"):
            await _rename("2020/05/b.jpg", "2020/05/20200501-000000.b.jpg")


@pytest.mark.anyio
@pytest.mark.parametrize("folder", ["2003/08/wakacje/dzien1", "2003/08/wakacje/dzien1/rano/aparat"])
async def test_deeper_folders_accept_only_the_normalized_name(
    index_service: MediaFileService, tmp_path: Path, capture_dates, folder: str
) -> None:
    from datetime import datetime

    _files(tmp_path, f"{folder}/a.jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({f"{folder}/a.jpg": datetime(2003, 9, 2, 10, 0, 0)})
        with pytest.raises(ToolError, match="normalized name"):
            await _rename(f"{folder}/a.jpg", f"{folder}/b.jpg")
        assert await _rename(f"{folder}/a.jpg", f"{folder}/20030902-100000.a.jpg") == f"{folder}/20030902-100000.a.jpg"


@pytest.mark.anyio
async def test_reserved_zone_refuses_and_other_paths_stay_free(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    _files(tmp_path, "2003/HPIM0001.JPG", "dokumenty/skan 01.PDF", "2003/13/a b.jpg")
    async with server.index_lifespan(server.mcp):
        capture_dates({})
        with pytest.raises(ToolError, match="no naming rule is defined there yet"):
            await _rename("2003/HPIM0001.JPG", "2003/x.jpg")
        assert await _rename("dokumenty/skan 01.PDF", "dokumenty/skan_01.pdf") == "dokumenty/skan_01.pdf"
        assert await _rename("2003/13/a b.jpg", "2003/13/anything.jpg") == "2003/13/anything.jpg"
        assert (tmp_path / "media" / "2003" / "HPIM0001.JPG").exists()


@pytest.mark.anyio
@requires_exiftool
async def test_applying_a_listed_proposal_reuses_the_cached_date(
    index_service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    month = tmp_path / "media" / "2020" / "05"
    month.mkdir(parents=True)
    write_png(month / "IMG 1.PNG", EXIF_DateTimeOriginal="2020:05:12 14:30:15")
    async with server.index_lifespan(server.mcp):
        await wait_for(lambda: json.loads(server.get_rename_candidates())["current"])
        proposal = json.loads(server.get_rename_candidates())["rename_candidates"][0]
        assert proposal["proposed_name"] == "20200512-143015.IMG_1.png"
        reads: list[object] = []
        reader = server.capture_dates
        original = reader.reader.read_tags
        monkeypatch.setattr(reader.reader, "read_tags", lambda paths: reads.append(paths) or original(paths))
        assert await _rename(proposal["relative_path"], "2020/05/" + proposal["proposed_name"]) == "2020/05/20200512-143015.IMG_1.png"
        assert reads == []


@pytest.mark.anyio
async def test_suffixed_proposals_can_be_applied_in_any_order(index_service: MediaFileService, tmp_path: Path, capture_dates) -> None:
    from datetime import datetime

    _files(tmp_path, "2020/05/a.jpg", "2020/05/a .jpg")
    async with server.index_lifespan(server.mcp):
        moment = datetime(2020, 5, 12, 14, 30, 15)
        capture_dates({"2020/05/a.jpg": moment, "2020/05/a .jpg": moment})
        assert await _rename("2020/05/a .jpg", "2020/05/20200512-143015-1.a.jpg") == "2020/05/20200512-143015-1.a.jpg"
        assert await _rename("2020/05/a.jpg", "2020/05/20200512-143015.a.jpg") == "2020/05/20200512-143015.a.jpg"
        _files(tmp_path, "2020/05/b.jpg")
        capture_dates({"2020/05/b.jpg": moment})
        with pytest.raises(ToolError, match="normalized name"):
            await _rename("2020/05/b.jpg", "2020/05/20200512-143015-1.a.jpg")
