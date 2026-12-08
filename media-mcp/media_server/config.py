"""Load and validate the local JSON configuration for the media server."""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from media_server.errors import MediaConfigurationError
from media_server.filesystem import MediaFileService
from media_server.libraries import Libraries
from media_server.media_index import MediaIndexConfiguration
from media_server.normalization import LocalTimeCamera

CONFIG_PATH: Path = Path(__file__).with_name("config.json")
DEFAULT_TIMEZONE = "Europe/Warsaw"
# Accepted keys of the optional "index" object and their defaults, in seconds.
INDEX_INTERVALS = {"reconcile_interval_seconds": 600.0, "light_pass_interval_seconds": 30.0}

type JsonValue = dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None


@dataclass(frozen=True)
class MediaConfiguration:
    """Typed media paths, independent of filesystem availability."""

    libraries: Libraries
    inventory_dir: Path
    index: MediaIndexConfiguration
    timezone: ZoneInfo = ZoneInfo(DEFAULT_TIMEZONE)
    local_time_cameras: frozenset[LocalTimeCamera] = frozenset()


def _parse_libraries(raw: JsonValue) -> Libraries:
    """Map the 'media_roots' JSON value to the domain type without touching the disk."""
    if not isinstance(raw, dict):
        raise MediaConfigurationError("'media_roots' must be a JSON object.")
    if not raw:
        raise MediaConfigurationError("No media roots are configured.")

    libraries: dict[str, Path] = {}
    for root_id, root_path in raw.items():
        if not root_id or not isinstance(root_path, str):
            raise MediaConfigurationError("Each media root must have a non-empty string identifier and a string path.")
        libraries[root_id] = Path(root_path)
    return Libraries(libraries)


def parse_media_configuration(data: object) -> MediaConfiguration:
    """Validate the configuration structure and map its paths."""
    if (
        not isinstance(data, dict)
        or not {"media_roots", "catalog_root"} <= set(data)
        or set(data) - {"media_roots", "catalog_root", "index", "timezone", "quicktime_local_time"}
    ):
        raise MediaConfigurationError(
            "Configuration must contain exactly 'media_roots' and 'catalog_root', "
            "with optional 'index', 'timezone' and 'quicktime_local_time'."
        )

    libraries = _parse_libraries(data["media_roots"])

    inventory_path = data["catalog_root"]
    if not isinstance(inventory_path, str):
        raise MediaConfigurationError("'catalog_root' must be a string path.")

    raw_index = data.get("index", {})
    if not isinstance(raw_index, dict) or set(raw_index) - set(INDEX_INTERVALS):
        raise MediaConfigurationError("'index' must be an object with only 'reconcile_interval_seconds' and 'light_pass_interval_seconds'.")
    intervals = {key: _parse_interval(key, raw_index.get(key, default)) for key, default in INDEX_INTERVALS.items()}
    zone = _parse_timezone(data.get("timezone", DEFAULT_TIMEZONE))
    cameras = _parse_local_time_cameras(data.get("quicktime_local_time", []))
    return MediaConfiguration(libraries, Path(inventory_path), MediaIndexConfiguration(**intervals), zone, cameras)


def _parse_interval(key: str, raw: JsonValue) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not 0 < raw < math.inf:
        raise MediaConfigurationError(f"'index.{key}' must be a positive finite number.")
    try:
        return float(raw)
    except OverflowError as error:
        raise MediaConfigurationError(f"'index.{key}' must be a positive finite number.") from error


def _parse_timezone(raw: JsonValue) -> ZoneInfo:
    """Map the optional 'timezone' IANA name used to express UTC capture times as local time."""
    if not isinstance(raw, str) or not raw:
        raise MediaConfigurationError("'timezone' must be a non-empty IANA time zone name such as 'Europe/Warsaw'.")
    try:
        return ZoneInfo(raw)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise MediaConfigurationError(f"'timezone' names an unknown time zone: {raw!r}.") from error


def _parse_local_time_cameras(raw: JsonValue) -> frozenset[LocalTimeCamera]:
    """Map the optional 'quicktime_local_time' list of cameras whose QuickTime dates hold local wall-clock time."""
    message = "'quicktime_local_time' must be a list of objects with exactly a non-empty string 'make' and 'model'."
    if not isinstance(raw, list):
        raise MediaConfigurationError(message)
    cameras: set[LocalTimeCamera] = set()
    for entry in raw:
        if not isinstance(entry, dict) or set(entry) != {"make", "model"}:
            raise MediaConfigurationError(message)
        make, model = entry["make"], entry["model"]
        if not isinstance(make, str) or not isinstance(model, str) or not make.strip() or not model.strip():
            raise MediaConfigurationError(message)
        cameras.add(LocalTimeCamera(make, model))
    return frozenset(cameras)


def load_media_configuration(config_path: Path = CONFIG_PATH) -> MediaConfiguration:
    """Read the shared typed configuration."""
    try:
        with config_path.open(encoding="utf-8") as config_file:
            data: object = json.load(config_file)
    except OSError as error:
        raise MediaConfigurationError(f"Cannot read media server configuration at {config_path}: {error}") from error
    except json.JSONDecodeError as error:
        raise MediaConfigurationError(f"Invalid JSON in media server configuration at {config_path}: {error}") from error

    return parse_media_configuration(data)


def load_media_service(config_path: Path = CONFIG_PATH) -> MediaFileService:
    """Load configuration and fail if any configured directory is unavailable."""
    config = load_media_configuration(config_path)
    service = MediaFileService(config.libraries, config.inventory_dir)
    service.validate_configuration()
    service.index_configuration = config.index
    service.timezone = config.timezone
    service.local_time_cameras = config.local_time_cameras
    return service
