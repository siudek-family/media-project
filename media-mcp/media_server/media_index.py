"""Shared types of the memory-only media index and the statistics summary served to MCP tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from media_server.media_kinds import MEDIA_KINDS, kind_of

EXTENSION_LIMIT = 50


@dataclass(frozen=True)
class MediaIndexConfiguration:
    reconcile_interval_seconds: float = 60


@dataclass(frozen=True)
class FileMetadata:
    filename: str
    relative_path: str
    size_bytes: int
    modified_at: str


@dataclass(frozen=True)
class MediaIndexDiagnostic:
    root_id: str
    relative_path: str
    code: str
    message: str


MediaIndexState = Literal["scanning", "reconciling", "ready", "degraded", "error"]


def summarize_extensions(extensions: list[tuple[str, int, int]]) -> dict[str, object]:
    """Statistics from (extension, files, bytes) totals; the per-extension list is capped at EXTENSION_LIMIT entries."""
    by_kind = {kind: {"files": 0, "bytes": 0} for kind in MEDIA_KINDS}
    for extension, files, size in extensions:
        kind = by_kind[kind_of(extension)]
        kind["files"] += files
        kind["bytes"] += size
    ordered = sorted(extensions, key=lambda item: (-item[1], item[0]))
    rest = ordered[EXTENSION_LIMIT:]
    return {
        "total": {"files": sum(item[1] for item in extensions), "bytes": sum(item[2] for item in extensions)},
        "media": {
            "files": sum(by_kind[kind]["files"] for kind in MEDIA_KINDS if kind != "other"),
            "bytes": sum(by_kind[kind]["bytes"] for kind in MEDIA_KINDS if kind != "other"),
        },
        "by_kind": by_kind,
        "by_extension": [
            {"extension": extension, "kind": kind_of(extension), "files": files, "bytes": size}
            for extension, files, size in ordered[:EXTENSION_LIMIT]
        ],
        "other_extensions": {"extensions": len(rest), "files": sum(item[1] for item in rest), "bytes": sum(item[2] for item in rest)},
    }
