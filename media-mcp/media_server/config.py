"""Load and validate the local JSON configuration for the media server."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.filesystem import MediaFileService
from media_server.index import IndexConfiguration
from media_server.paths import is_within, reject_link_components
from media_server.media_roots import MediaRoots

CONFIG_PATH: Path = Path(__file__).with_name("config.json")

type JsonValue = (
    dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None
)


@dataclass(frozen=True)
class MediaConfiguration:
    """Typed media paths, independent of filesystem availability."""

    media_roots: MediaRoots
    catalog_root: Path
    index: IndexConfiguration


def _parse_media_roots(raw: JsonValue) -> MediaRoots:
    """Map the 'media_roots' JSON value to the domain type without touching the disk."""
    if not isinstance(raw, dict):
        raise MediaConfigurationError("'media_roots' must be a JSON object.")
    if not raw:
        raise MediaConfigurationError("No media roots are configured.")

    roots: dict[str, Path] = {}
    for root_id, root_path in raw.items():
        if not root_id or not isinstance(root_path, str):
            raise MediaConfigurationError(
                "Each media root must have a non-empty string identifier "
                "and a string path."
            )
        roots[root_id] = Path(root_path)
    return MediaRoots(roots)


def parse_media_configuration(data: object, config_path: Path = CONFIG_PATH) -> MediaConfiguration:
    """Validate the configuration structure and map its paths."""
    if not isinstance(data, dict) or not {"media_roots", "catalog_root"} <= set(data) or set(data) - {
        "media_roots", "catalog_root", "index"
    }:
        raise MediaConfigurationError(
            "Configuration must contain exactly 'media_roots' and 'catalog_root', with optional 'index'."
        )

    media_roots = _parse_media_roots(data["media_roots"])

    catalog_path = data["catalog_root"]
    if not isinstance(catalog_path, str):
        raise MediaConfigurationError("'catalog_root' must be a string path.")

    raw_index = data.get("index", {})
    if not isinstance(raw_index, dict) or set(raw_index) - {"database_path", "reconcile_interval_seconds"}:
        raise MediaConfigurationError("'index' must be an object with only 'database_path' and 'reconcile_interval_seconds'.")
    database_path = config_path.absolute().parent / ".media-index" / "index.sqlite3"
    if "database_path" in raw_index:
        raw_path = raw_index["database_path"]
        if not isinstance(raw_path, str) or not Path(raw_path).is_absolute():
            raise MediaConfigurationError("'index.database_path' must be an absolute string path.")
        database_path = Path(raw_path)
    interval = raw_index.get("reconcile_interval_seconds", 60)
    if isinstance(interval, bool) or not isinstance(interval, (int, float)) or not 0 < interval < math.inf:
        raise MediaConfigurationError("'index.reconcile_interval_seconds' must be a positive finite number.")
    try:
        seconds = float(interval)
    except OverflowError as error:
        raise MediaConfigurationError("'index.reconcile_interval_seconds' must be a positive finite number.") from error
    return MediaConfiguration(media_roots, Path(catalog_path), IndexConfiguration(database_path, seconds))


def load_media_configuration(config_path: Path = CONFIG_PATH) -> MediaConfiguration:
    """Read the shared typed configuration."""
    try:
        with config_path.open(encoding="utf-8") as config_file:
            data: object = json.load(config_file)
    except OSError as error:
        raise MediaConfigurationError(
            f"Cannot read media server configuration at {config_path}: {error}"
        ) from error
    except json.JSONDecodeError as error:
        raise MediaConfigurationError(
            f"Invalid JSON in media server configuration at {config_path}: {error}"
        ) from error

    return parse_media_configuration(data, config_path)


def validate_index_location(config: MediaConfiguration) -> None:
    """Validate dedicated state without creating any configured directories."""
    database = config.index.database_path
    try:
        reject_link_components(database)
        resolved = database.resolve(strict=False)
        for directory in [*config.media_roots.paths(), config.catalog_root]:
            directory = directory.resolve(strict=False)
            if is_within(resolved.parent, directory) or is_within(directory, resolved.parent):
                raise MediaConfigurationError("Index state directory must be separate from media roots and catalog.")
        for candidate in [database, *[Path(str(database) + suffix) for suffix in [".owner", ".owner-journal", "-journal", "-wal", "-shm"]]]:
            reject_link_components(candidate)
            if candidate.exists() and not candidate.is_file():
                raise MediaConfigurationError("Index database and sidecar destinations must be regular files.")
        for parent in database.parents:
            if parent.exists() and not parent.is_dir():
                raise MediaConfigurationError("Index state parent must be a directory.")
    except (OSError, InvalidMediaPath) as error:
        raise MediaConfigurationError(f"Cannot validate index state location: {error}") from error


def load_media_service(config_path: Path = CONFIG_PATH) -> MediaFileService:
    """Load configuration and fail if any configured directory is unavailable."""
    config = load_media_configuration(config_path)
    service = MediaFileService(config.media_roots, config.catalog_root)
    service.validate_configuration()
    validate_index_location(config)
    service.index_configuration = config.index
    return service
