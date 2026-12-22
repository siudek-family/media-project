"""MCP tools for a locally configured media collection."""

import asyncio
import functools
import inspect
import json
import os
import sys
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Any, AsyncIterator, Callable, NamedTuple, TypeVar

import anyio
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from media_server import telemetry
from media_server.config import load_media_service
from media_server.errors import MediaAccessError, MediaConfigurationError, NamingRuleViolation
from media_server.exiftool import ExiftoolClient, ExiftoolFailed, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.media_filesystem_coordinator import MediaFilesystemCoordinator
from media_server.normalization import CaptureDate, check_move_folder, required_name
from media_server.rename_candidates import CandidateWorker, CaptureDateReader

media_service: MediaFileService | None = None
media_index: MediaFilesystemCoordinator | None = None
rename_candidates: CandidateWorker | None = None
capture_dates: CaptureDateReader | None = None


@asynccontextmanager
async def index_lifespan(_server: MCPServer) -> AsyncIterator[None]:
    """Run the media index and the rename-candidate worker for the server's lifetime.

    The SDK enters this once per process, shared by all sessions.
    """
    global media_index, rename_candidates, capture_dates
    service = _get_media_service()
    if service.index_configuration is None:
        raise MediaConfigurationError("Media index configuration is not loaded.")
    coordinator = MediaFilesystemCoordinator(service, service.index_configuration)
    exiftool = ExiftoolClient()
    # Subscribed to the knowledge before indexing starts, so the first files it finds trigger the first computation.
    reader = CaptureDateReader(service, exiftool, service.timezone, service.local_time_cameras)
    candidates = CandidateWorker(coordinator.view, reader)
    try:
        # Shielded so that cancellation (shutdown, Ctrl+C) cannot abandon a half-started or half-stopped worker.
        with anyio.CancelScope(shield=True):
            candidates.start()
            await asyncio.to_thread(coordinator.start)
        media_index, rename_candidates, capture_dates = coordinator, candidates, reader
        yield
    finally:
        with anyio.CancelScope(shield=True):
            await asyncio.to_thread(coordinator.stop)
            await asyncio.to_thread(candidates.stop)
            await asyncio.to_thread(exiftool.close)
            # Here rather than at exit: uvicorn re-raises SIGTERM once the lifespan has ended, which kills the process.
            await asyncio.to_thread(telemetry.stop_telemetry)
        if media_index is coordinator:
            media_index = None
        if rename_candidates is candidates:
            rename_candidates = None
        if capture_dates is reader:
            capture_dates = None


mcp = MCPServer("media-files", version=version("media-mcp"), lifespan=index_lifespan)

_Tool = TypeVar("_Tool", bound=Callable[..., Any])


def _tool(fn: _Tool) -> _Tool:
    """Register fn as an MCP tool; anticipated media errors reach the client as readable tool errors.

    The SDK hides the message of every exception other than ToolError, but these messages (for example
    "Filesystem operation succeeded but indexing failed... Do not blindly retry") are meant for the client.
    The undecorated function is returned so it can still be called directly.
    """
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            with telemetry.tool_call(fn.__name__):
                try:
                    return await fn(*args, **kwargs)
                except MediaAccessError as error:
                    raise ToolError(str(error)) from error

        mcp.add_tool(async_wrapper)
    else:

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with telemetry.tool_call(fn.__name__):
                try:
                    return fn(*args, **kwargs)
                except MediaAccessError as error:
                    raise ToolError(str(error)) from error

        mcp.add_tool(wrapper)
    return fn


def _get_media_service() -> MediaFileService:
    if media_service is None:
        raise MediaConfigurationError("Media server configuration is not loaded.")
    return media_service


def _get_media_index() -> MediaFilesystemCoordinator:
    if media_index is None:
        raise MediaConfigurationError("Media index is not running.")
    return media_index


def _index_totals() -> tuple[int, int] | None:
    """Files and bytes in the index for the telemetry gauges."""
    return None if media_index is None else media_index.view.totals()


telemetry.observe_index(_index_totals)


@_tool
def get_file_info(relative_path: str) -> str:
    """Read basic metadata for one regular media file."""
    telemetry.note_paths(path=relative_path)
    return json.dumps(_get_media_service().get_file_info(relative_path), ensure_ascii=False)


@_tool
def compute_checksum(relative_path: str) -> str:
    """Calculate the SHA-256 checksum of one media file."""
    telemetry.note_paths(path=relative_path)
    return _get_media_service().compute_checksum(relative_path)


@_tool
def create_inventory() -> str:
    """Create missing per-file JSON inventory records in the catalog."""
    return json.dumps(_get_media_service().create_inventory())


def _capture_date(relative_path: str) -> CaptureDate | None:
    """The capture date of one file for the rename check, from the shared cache or one exiftool read (design D5)."""
    if capture_dates is None:
        raise NamingRuleViolation("Metadata reading is unavailable: the capture date reader is not running.")
    try:
        return capture_dates.capture_date_of(relative_path)
    except ExiftoolUnavailable as error:
        raise NamingRuleViolation(f"Metadata reading is unavailable: {error}") from error
    except ExiftoolFailed as error:
        raise NamingRuleViolation(f"Reading the capture date of {relative_path} failed: {error}") from error


def _check_rename(source: str, destination: str) -> None:
    """Refuse a rename that breaks the dated library's naming rule (design D4); other renames pass unchanged."""
    service = _get_media_service()
    folder = source.rsplit("/", 1)[0] if "/" in source else ""
    rule = required_name(source, lambda: _capture_date(source), lambda: service.folder_entry_names(folder), service.timezone)
    if rule is None:
        return
    destination_folder, _, destination_name = destination.rpartition("/")
    if destination_folder != folder or not rule.accepts(destination_name):
        expected_path = f"{folder}/{rule.expected}" if folder else rule.expected
        raise NamingRuleViolation(f"In the dated library {source} may only be renamed to its normalized name: {expected_path}")


def _acknowledge_mutation(coordinator: MediaFilesystemCoordinator, source: str, destination: str) -> str:
    """Wait until the index holds a finished rename or move, then return the file's new path."""
    with telemetry.span("index.acknowledge_mutation"):
        coordinator.acknowledge_mutation(source, destination)
    return destination


@_tool
def rename_media_file(source_path: str, destination_path: str) -> str:
    """Rename one regular file within its existing directory.

    In yyyy/MM folders and event folders one level below them, only the file's normalized name (as get_rename_candidates
    proposes it) is accepted, checked against the capture date; files directly in a yyyy folder or nested deeper cannot
    be renamed yet. Elsewhere any name is accepted. Never overwrites.
    """
    telemetry.note_paths(source_path=source_path, destination_path=destination_path)
    service, coordinator = _get_media_service(), _get_media_index()
    source = service._parse_relative_path(source_path).as_posix()
    _check_rename(source, service._parse_relative_path(destination_path).as_posix())
    return _acknowledge_mutation(coordinator, source, service.rename_media_file(source_path, destination_path))


@_tool
def move_media_file(source_path: str, destination_folder: str) -> str:
    """Move one regular file to the same place in another month, keeping its name.

    destination_folder is an existing folder, without a file name. Only the yyyy/MM part may change: 2001/02/a.jpg can go
    to any yyyy/MM, and 2001/02/Sylwester/a.jpg only to yyyy/MM/Sylwester. A file outside yyyy/MM folders can only go
    directly into a yyyy/MM folder. A missing folder is not created. Refused when the folder already has an entry with the
    file's name; never overwrites. Use rename_media_file to change a name. Returns the file's new path.
    """
    telemetry.note_paths(source_path=source_path, destination_folder=destination_folder)
    service, coordinator = _get_media_service(), _get_media_index()
    source = service._parse_relative_path(source_path).as_posix()
    check_move_folder(source, service._parse_relative_path(destination_folder).as_posix())
    return _acknowledge_mutation(coordinator, source, service.move_media_file(source_path, destination_folder))


@_tool
def get_media_index_status() -> str:
    """Read in-memory index activity, count, revision, freshness, and root-relative errors."""
    return json.dumps(_get_media_index().view.status(), ensure_ascii=False)


@_tool
def get_media_stats() -> str:
    """Summarize the media root from the in-memory index: file and byte totals, media totals, per-kind and per-extension counts,
    with the index freshness fields; numbers are partial until the state is ready or reconciling."""
    return json.dumps(_get_media_index().view.stats(), ensure_ascii=False)


@_tool
def get_rename_candidates() -> str:
    """Propose normalized date-based names (yyyyMMdd-HHmmss.<stem with spaces as _>.<lower-case ext>, where a day and full time
    at the start of the stem that only repeat that date are left out: 20061020_DSCN1111.MOV becomes
    20061020-201154.DSCN1111.mov, 20061020 IMG_0101.JPG 20061020-201154.IMG_0101.jpg (a space separates like _), and
    20061020_201154.jpg just 20061020-201154.jpg; the day may also be written ddMMyyyy, and a
    counter in parentheses or after a dot that follows it is kept alone: 20061020(002).jpg becomes 20061020-201154.002.jpg (and
    20061020_201154(0).jpg 20061020-201154.0.jpg) and
    20061020.2.jpg 20061020-201154.2.jpg; a day and time written yyyy-MM-dd HH.mm.ss count as yyyyMMdd_HHmmss:
    2006-10-20 20.11.54.jpg becomes 20061020-201154.jpg, and so do IMG_ or VID_yyyyMMdd_HHmmss, data-yyyy-M-d-H-mm-ss and
    yyyy-MM-dd-HHmmss and yyyy-MM-dd HH-mm-ss:
    IMG_20061020_201154.jpg becomes 20061020-201154.jpg; yyyyMMdd_HHmmssfff_iOS is a UTC time converted to the configured time
    zone first, or else to any offset of whole quarter hours from UTC-12:00 to UTC+14:00 that matches; yyyyMMdd_HHmmssfff, as
    the Pixel camera names photos, is a UTC time converted to the configured zone only, and a mode after it such as .NIGHT
    is kept without the dot: 20061020_181154123.NIGHT.jpg becomes 20061020-201154.NIGHT.jpg; WP_yyyyMMdd_nnn keeps
    only the counter: WP_20061020_001.jpg becomes 20061020-201154.001.jpg;
    WP_yyyyMMdd_HH_mm_ss_SmartShoot up to a minute later keeps only SmartShoot;
    yyyyMMdd_HH_mm_ss_Selfie (or _Pro, _Smart, _Rich, also after WP_) up to two minutes later keeps only the mode,
    and a bare yyyyMMdd_HH_mm_ss in that window is left out;
    yyyyMMdd HH.mm.ss counts as yyyyMMdd_HHmmss; a stem of only yyyyMMdd_HHmmss more than 3 s later, as a phone gallery
    saves a photo again, is left out too, with the next free -N next to the original, and so is one with _01 to _09 after it
    up to 2 min later: 20200905_100800_01.jpg captured at 10:07:34 becomes 20200905-100734.jpg;
    Screenshot_yyyyMMdd-HHmmss_app (or _ before the time, with or without the app) up to 15 s before the capture time keeps
    only Screenshot and the app: Screenshot_20221019-090628_Maps.jpg becomes 20221019-090639.Screenshot_Maps.jpg;
    dji_mimo_yyyyMMdd_HHmmss_rest up to 10 s before the capture time or 3 s after it keeps only rest:
    dji_mimo_20250531_190116_0_1748714238879_photo.jpg becomes 20250531-190116.0_1748714238879_photo.jpg, and so does
    DJI_yyyyMMddHHmmss_rest: DJI_20260301143238_0001_D.MP4 becomes 20260301-143239.0001_D.mp4;
    a copy marker such as " 1" or " (2)" at the end is left out with such a date: 20141026_006 1.jpg becomes
    20141026-094654-1.006.jpg, and a matching
    yyyyMMdd_HHmmss (also after IMG_ or VID_) with " 1", " (2)", "_1" or "~2" after it (no leading zero) is left out whole:
    20061020_201154_1.jpg becomes 20061020-201154-1.jpg next to the original, and so does IMG_20061020_201154_1.jpg;
    IMGyyyyMMddHHmmss or VIDyyyyMMddHHmmss with such a marker keeps its stem without the marker: IMG20250329210112 1.jpg
    becomes 20250329-210112-1.IMG20250329210112.jpg next to the original;
    nnn_d-d.M.yyyy_title keeps only the counter
    nnn when the capture day is in the range: 001_15-17.08.2014_Kazimierz.jpg becomes 20140815-133949.001.jpg; a day, a hyphen
    and a counter that ends the stem, three digits or a number no greater than the day, keep only the counter:
    20061020-001.jpg becomes 20061020-201154.001.jpg; BURSTyyyyMMddHHmmssfff keeps only BURST when it matches; a full time up to
    3 s later or 10 s earlier still counts as the same) for up to 100
    files in yyyy/MM folders or event folders one level below, from embedded capture dates read with exiftool (an Android video
    named yyyyMMdd_HHmmss, VID_yyyyMMdd_HHmmss or yyyyMMddHHmmss at the start of recording keeps that time when the QuickTime
    end time minus the length confirms it within 6 s, or the UTC start or end minus the length does at another whole quarter-hour offset
    from UTC-12:00 to UTC+14:00 as on a trip, and an .m4a voice recording named yyyy-MM-dd-HHmmss or yyyy-MM-dd HH-mm-ss
    keeps that time when the end time minus the length confirms it within 6 s or the QuickTime time is up to a minute before
    it or 3 s after it);
    list up to 100
    files whose date is not allowed in their folder; and list
    up to 100 already prefixed files that are not yet normalized (format_fixes, with format_fixes_total counting all of them).

    Read-only: nothing is renamed; use rename_media_file to apply a proposal or format fix. Lists are current only when
    `current` is true. While the index state is scanning they cover the files found so far and keep growing; their
    entries can already be applied.
    """
    if rename_candidates is None:
        raise MediaConfigurationError("Rename candidates are not running.")
    return json.dumps(rename_candidates.candidates(), ensure_ascii=False)


class HttpOptions(NamedTuple):
    host: str
    port: int
    transport_security: TransportSecuritySettings


def _http_options() -> HttpOptions:
    """Listen on MEDIA_MCP_HOST:MEDIA_MCP_PORT and accept only Host headers from MEDIA_MCP_ALLOWED_HOSTS."""
    host = os.environ.get("MEDIA_MCP_HOST", "127.0.0.1")
    port_text = os.environ.get("MEDIA_MCP_PORT", "8000")
    if not (port_text.isascii() and port_text.isdigit()) or not 0 < int(port_text) < 65536:
        raise MediaConfigurationError(f"MEDIA_MCP_PORT must be a TCP port number, got {port_text!r}.")
    allowed_hosts = [item.strip() for item in os.environ.get("MEDIA_MCP_ALLOWED_HOSTS", "").split(",") if item.strip()]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=[*allowed_hosts, "127.0.0.1:*", "localhost:*", "[::1]:*"], allowed_origins=[]
    )
    return HttpOptions(host, int(port_text), security)


def main() -> None:
    """Start the MCP server over stdio, or over streamable HTTP when MEDIA_MCP_TRANSPORT=streamable-http."""
    global media_service
    transport = os.environ.get("MEDIA_MCP_TRANSPORT", "stdio")
    try:
        http = _http_options() if transport == "streamable-http" else None
        if http is None and transport != "stdio":
            raise MediaConfigurationError(f"MEDIA_MCP_TRANSPORT must be 'stdio' or 'streamable-http', got {transport!r}.")
        media_service = load_media_service()
    except MediaConfigurationError as error:
        print(f"Media MCP server failed to start: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    telemetry.start_telemetry()
    # An index worker that cannot start fails the lifespan: the worker logs the details to stderr and the process
    # exits non-zero (stdio re-raises; uvicorn reports "Application startup failed" and exits with code 3).
    if http is None:
        mcp.run()
    else:
        mcp.run(transport="streamable-http", host=http.host, port=http.port, transport_security=http.transport_security)
