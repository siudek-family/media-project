"""The configured set of media roots and the rules for each root."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from media_server.errors import MediaConfigurationError
from media_server.paths import reject_link_components


class MediaRoots:
    """Own the configured root identifiers and resolve them safely."""

    __slots__ = ("_roots",)

    def __init__(self, roots: Mapping[str, Path]) -> None:
        self._roots: Mapping[str, Path] = MappingProxyType(
            {root_id: Path(root_path) for root_id, root_path in roots.items()}
        )

    def __setattr__(self, name: str, value: object) -> None:
        if hasattr(self, "_roots"):
            raise AttributeError("MediaRoots is immutable.")
        object.__setattr__(self, name, value)

    def __repr__(self) -> str:
        return f"MediaRoots(ids={self.ids()!r})"

    @classmethod
    def parse(cls, raw: object) -> MediaRoots:
        """Validate the configuration value's shape without touching the disk."""
        if not isinstance(raw, dict):
            raise MediaConfigurationError("'media_roots' must be a JSON object.")
        if not raw:
            raise MediaConfigurationError("No media roots are configured.")

        roots: dict[str, Path] = {}
        for root_id, root_path in raw.items():
            if (
                not isinstance(root_id, str)
                or not root_id
                or not isinstance(root_path, str)
            ):
                raise MediaConfigurationError(
                    "Each media root must have a non-empty string identifier "
                    "and a string path."
                )
            roots[root_id] = Path(root_path)
        return cls(roots)

    def ids(self) -> list[str]:
        """Return configured root identifiers in sorted order."""
        return sorted(self._roots)

    def paths(self) -> list[Path]:
        """Return configured, unresolved root paths."""
        return list(self._roots.values())

    def resolve(self, root_id: str) -> Path:
        """Resolve and validate one configured media root."""
        if not self._roots:
            raise MediaConfigurationError(
                "No media roots are configured. Add an absolute path to "
                "MEDIA_ROOTS in media_server/config.py."
            )
        if root_id not in self._roots:
            raise MediaConfigurationError(f"Unknown media root: {root_id}")

        root = self._roots[root_id]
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
        for root_id in self._roots:
            self.resolve(root_id)

    def bindings(self) -> dict[str, Path]:
        """Return validated root bindings, never a public tool result."""
        return {root_id: self.resolve(root_id) for root_id in self._roots}
