"""The configured media libraries and the rules for resolving each one."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from media_server.errors import MediaConfigurationError
from media_server.paths import reject_link_components


class Libraries:
    """Own the configured root identifiers and resolve them safely."""

    __slots__ = ("_libraries",)

    def __init__(self, libraries: Mapping[str, Path]) -> None:
        self._libraries: Mapping[str, Path] = MappingProxyType(
            {root_id: Path(root_path) for root_id, root_path in libraries.items()}
        )

    def __setattr__(self, name: str, value: object) -> None:
        if hasattr(self, "_libraries"):
            raise AttributeError("Libraries is immutable.")
        object.__setattr__(self, name, value)

    def __repr__(self) -> str:
        return f"Libraries(ids={self.ids()!r})"

    def ids(self) -> list[str]:
        """Return configured root identifiers in sorted order."""
        return sorted(self._libraries)

    def paths(self) -> list[Path]:
        """Return configured, unresolved root paths."""
        return list(self._libraries.values())

    def resolve(self, root_id: str) -> Path:
        """Resolve and validate one configured media root."""
        if not self._libraries:
            raise MediaConfigurationError(
                "No media roots are configured. Add an absolute path to "
                "MEDIA_ROOTS in media_server/config.py."
            )
        if root_id not in self._libraries:
            raise MediaConfigurationError(f"Unknown media root: {root_id}")

        root = self._libraries[root_id]
        if not root.is_absolute():
            raise MediaConfigurationError(
                f"Configured media root '{root_id}' must be an absolute path."
            )
        reject_link_components(root)
        try:
            resolved_root = root.resolve(strict=True)
        except OSError as error:
            raise MediaConfigurationError(
                f"Configured media root '{root_id}' is unavailable: {error}"
            ) from error
        if not resolved_root.is_dir():
            raise MediaConfigurationError(
                f"Configured media root '{root_id}' is not a directory."
            )
        return resolved_root

    def validate(self) -> None:
        """Resolve every configured root, failing on the first invalid one."""
        for root_id in self._libraries:
            self.resolve(root_id)

    def bindings(self) -> dict[str, Path]:
        """Return validated root bindings, never a public tool result."""
        return {root_id: self.resolve(root_id) for root_id in self._libraries}
