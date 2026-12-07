"""MCP tools for a locally configured media collection."""

import asyncio
import functools
import inspect
import json
import os
import sys
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Any, AsyncIterator, Callable, Literal, NamedTuple, TypeVar

import anyio
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from media_server.config import load_media_service
from media_server.errors import MediaAccessError, MediaConfigurationError
from media_server.exiftool import ExiftoolClient
from media_server.filesystem import MediaFileService
from media_server.index_coordinator import IndexCoordinator
from media_server.rename_candidates import CandidateWorker, CaptureDateReader

media_service: MediaFileService | None = None
media_index: IndexCoordinator | None = None
rename_candidates: CandidateWorker | None = None


@asynccontextmanager
async def index_lifespan(_server: MCPServer) -> AsyncIterator[None]:
    """Run the media index and the rename-candidate worker for the server's lifetime.

    The SDK enters this once per process, shared by all sessions.
    """
    global media_index, rename_candidates
    service = _get_media_service()
    if service.index_configuration is None:
        raise MediaConfigurationError("Media index configuration is not loaded.")
    coordinator = IndexCoordinator(service, service.index_configuration)
    exiftool = ExiftoolClient()
    # Subscribed to the view before indexing starts, so the first verified pass triggers the first computation.
    candidates = CandidateWorker(coordinator.view, CaptureDateReader(service, exiftool, service.timezone))
    try:
        # Shielded so that cancellation (shutdown, Ctrl+C) cannot abandon a half-started or half-stopped worker
        # or leave its change-notification observer running.
        with anyio.CancelScope(shield=True):
            candidates.start()
            await asyncio.to_thread(coordinator.start)
        media_index, rename_candidates = coordinator, candidates
        yield
    finally:
        with anyio.CancelScope(shield=True):
            await asyncio.to_thread(coordinator.stop)
            await asyncio.to_thread(candidates.stop)
            await asyncio.to_thread(exiftool.close)
        if media_index is coordinator:
            media_index = None
        if rename_candidates is candidates:
            rename_candidates = None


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
            try:
                return await fn(*args, **kwargs)
            except MediaAccessError as error:
                raise ToolError(str(error)) from error

        mcp.add_tool(async_wrapper)
    else:

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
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


def _get_media_index() -> IndexCoordinator:
    if media_index is None:
        raise MediaConfigurationError("Media index is not running.")
    return media_index


@_tool
def list_configured_roots() -> str:
    """List configured media-root identifiers without revealing host paths."""
    return json.dumps(_get_media_service().configured_roots())


@_tool
def get_file_info(root_id: str, relative_path: str) -> str:
    """Read basic metadata for one regular media file."""
    return json.dumps(_get_media_service().get_file_info(root_id, relative_path), ensure_ascii=False)


@_tool
def compute_checksum(root_id: str, relative_path: str) -> str:
    """Calculate the SHA-256 checksum of one media file."""
    return _get_media_service().compute_checksum(root_id, relative_path)


@_tool
def create_inventory(root_id: str) -> str:
    """Create missing per-file JSON inventory records in the catalog."""
    return json.dumps(_get_media_service().create_inventory(root_id))


def _mutate_media_file(operation: Literal["rename", "move"], root_id: str, source_path: str, destination_path: str) -> str:
    service, coordinator = _get_media_service(), _get_media_index()
    source = service._parse_relative_path(source_path).as_posix()
    if operation == "rename":
        destination = service.rename_media_file(root_id, source_path, destination_path)
    else:
        destination = service.move_media_file(root_id, source_path, destination_path)
    coordinator.acknowledge_mutation(root_id, source, destination)
    return destination


@_tool
def rename_media_file(root_id: str, source_path: str, destination_path: str) -> str:
    """Rename one regular file within its existing directory."""
    return _mutate_media_file("rename", root_id, source_path, destination_path)


@_tool
def move_media_file(root_id: str, source_path: str, destination_path: str) -> str:
    """Move one regular file to another existing directory in the same root."""
    return _mutate_media_file("move", root_id, source_path, destination_path)


@_tool
def get_media_index_status(root_id: str) -> str:
    """Read in-memory index activity, count, revision, freshness, and root-relative errors."""
    return json.dumps(_get_media_index().view.status(root_id), ensure_ascii=False)


@_tool
def get_media_stats(root_id: str) -> str:
    """Summarize one root from the in-memory index: file and byte totals, media totals, per-kind and per-extension counts,
    with the index freshness fields; numbers are partial until verified is true."""
    return json.dumps(_get_media_index().view.stats(root_id), ensure_ascii=False)


@_tool
def get_rename_candidates(root_id: str) -> str:
    """Propose date-based names (yyyyMMdd-HHmmss.<original name>) for up to 10 files directly in yyyy/MM folders, from
    embedded capture dates read with exiftool, and list up to 10 files whose capture month contradicts their folder.

    Read-only: nothing is renamed; use rename_media_file to apply a proposal. Lists are current only when
    `current` is true; they are computed after the root's first successful index pass.
    """
    if rename_candidates is None:
        raise MediaConfigurationError("Rename candidates are not running.")
    return json.dumps(rename_candidates.candidates(root_id), ensure_ascii=False)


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
    # An index worker that cannot start fails the lifespan: the worker logs the details to stderr and the process
    # exits non-zero (stdio re-raises; uvicorn reports "Application startup failed" and exits with code 3).
    if http is None:
        mcp.run()
    else:
        mcp.run(transport="streamable-http", host=http.host, port=http.port, transport_security=http.transport_security)
