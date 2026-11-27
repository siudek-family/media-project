"""MCP tools for a locally configured media collection."""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Annotated, AsyncIterator, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from media_server.config import load_media_service
from media_server.filesystem import MediaConfigurationError, MediaFileService
from media_server.index_coordinator import IndexCoordinator

media_service: MediaFileService | None = None
media_index: IndexCoordinator | None = None


@asynccontextmanager
async def index_lifespan(_server: FastMCP) -> AsyncIterator[None]:
    global media_index
    service = _get_media_service()
    if service.index_configuration is None:
        raise MediaConfigurationError("Media index configuration is not loaded.")
    coordinator = IndexCoordinator(service, service.index_configuration)
    try:
        await asyncio.to_thread(coordinator.start)
        media_index = coordinator
        yield
    finally:
        await asyncio.to_thread(coordinator.stop)
        if media_index is coordinator:
            media_index = None


mcp = FastMCP("media-files", lifespan=index_lifespan)


def _get_media_service() -> MediaFileService:
    if media_service is None:
        raise MediaConfigurationError("Media server configuration is not loaded.")
    return media_service


def _get_media_index() -> IndexCoordinator:
    if media_index is None:
        raise MediaConfigurationError("Media index is not running.")
    return media_index


@mcp.tool()
def list_configured_roots() -> str:
    """List configured media-root identifiers without revealing host paths."""
    return json.dumps(_get_media_service().configured_roots())


@mcp.tool()
def list_media_files(root_id: str, directory: str = ".") -> str:
    """List regular files and basic metadata in a configured directory."""
    return json.dumps(
        _get_media_service().list_media_files(root_id, directory),
        ensure_ascii=False,
    )


@mcp.tool()
def get_file_info(root_id: str, relative_path: str) -> str:
    """Read basic metadata for one regular media file."""
    return json.dumps(
        _get_media_service().get_file_info(root_id, relative_path),
        ensure_ascii=False,
    )


@mcp.tool()
def compute_checksum(root_id: str, relative_path: str) -> str:
    """Calculate the SHA-256 checksum of one media file."""
    return _get_media_service().compute_checksum(root_id, relative_path)


@mcp.tool()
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


@mcp.tool()
async def rename_media_file(root_id: str, source_path: str, destination_path: str) -> str:
    """Rename one regular file within its existing directory."""
    return await asyncio.to_thread(_mutate_media_file, "rename", root_id, source_path, destination_path)


@mcp.tool()
async def move_media_file(root_id: str, source_path: str, destination_path: str) -> str:
    """Move one regular file to another existing directory in the same root."""
    return await asyncio.to_thread(_mutate_media_file, "move", root_id, source_path, destination_path)


@mcp.tool()
def get_media_index_status(root_id: str) -> str:
    """Read in-memory index activity, count, revision, freshness, and root-relative errors."""
    return json.dumps(_get_media_index().view.status(root_id), ensure_ascii=False)


@mcp.tool()
def list_indexed_media_files(root_id: str, offset: Annotated[int, Field(strict=True, ge=0)] = 0,
                             limit: Annotated[int, Field(strict=True, ge=1, le=1000)] = 100) -> str:
    """Read a bounded recursive memory-only page; restart pagination if its revision changes."""
    return json.dumps(_get_media_index().view.page(root_id, offset, limit), ensure_ascii=False)


def _configure_http_transport() -> None:
    """Listen on MEDIA_MCP_HOST:MEDIA_MCP_PORT and accept only Host headers from MEDIA_MCP_ALLOWED_HOSTS."""
    host = os.environ.get("MEDIA_MCP_HOST", "127.0.0.1")
    port_text = os.environ.get("MEDIA_MCP_PORT", "8000")
    if not port_text.isdigit() or not 0 < int(port_text) < 65536:
        raise MediaConfigurationError(f"MEDIA_MCP_PORT must be a TCP port number, got {port_text!r}.")
    allowed_hosts = [item.strip() for item in os.environ.get("MEDIA_MCP_ALLOWED_HOSTS", "").split(",") if item.strip()]
    mcp.settings.host = host
    mcp.settings.port = int(port_text)
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[*allowed_hosts, "127.0.0.1:*", "localhost:*", "[::1]:*"],
        allowed_origins=[],
    )


def main() -> None:
    """Start the MCP server over stdio, or over streamable HTTP when MEDIA_MCP_TRANSPORT=streamable-http."""
    global media_service
    transport = os.environ.get("MEDIA_MCP_TRANSPORT", "stdio")
    try:
        if transport == "streamable-http":
            _configure_http_transport()
        elif transport != "stdio":
            raise MediaConfigurationError(f"MEDIA_MCP_TRANSPORT must be 'stdio' or 'streamable-http', got {transport!r}.")
        media_service = load_media_service()
    except MediaConfigurationError as error:
        print(f"Media MCP server failed to start: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    if transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport="streamable-http")
