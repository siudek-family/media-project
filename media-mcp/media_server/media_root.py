"""The configured media root and the rules for resolving it."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from media_server.errors import MediaConfigurationError
from media_server.paths import reject_link_components


@dataclass(frozen=True)
class MediaRoot:
    """The one configured media directory, unresolved until `resolve` validates it. Its repr omits the host path."""

    path: Path = field(repr=False)

    def resolve(self) -> Path:
        """Resolve and validate the configured media root."""
        if not self.path.is_absolute():
            raise MediaConfigurationError("Configured media root must be an absolute path.")
        reject_link_components(self.path)
        try:
            resolved_root = self.path.resolve(strict=True)
        except OSError as error:
            raise MediaConfigurationError(f"Configured media root is unavailable: {error}") from error
        if not resolved_root.is_dir():
            raise MediaConfigurationError("Configured media root is not a directory.")
        return resolved_root
