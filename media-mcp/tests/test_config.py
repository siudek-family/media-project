import json
from pathlib import Path

import pytest

from media_server.config import load_media_service, parse_media_configuration
from media_server.errors import MediaConfigurationError
from media_server.media_root import MediaRoot
from media_server.normalization import LocalTimeCamera


def _write_config(config_path: Path, media_root: Path, catalog_root: Path) -> None:
    config_path.write_text(json.dumps({"media_root": str(media_root), "catalog_root": str(catalog_root)}), encoding="utf-8")


def test_loads_valid_config_with_existing_directories(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    catalog_root = tmp_path / "catalog"
    catalog_root.mkdir()
    (media_root / "photo.jpg").write_bytes(b"photo")
    config_path = tmp_path / "config.json"
    _write_config(config_path, media_root, catalog_root)

    service = load_media_service(config_path)

    assert service.get_file_info("photo.jpg")["size_bytes"] == 5


def test_parses_paths_without_requiring_existing_directories(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    catalog_root = tmp_path / "catalog"

    config = parse_media_configuration({"media_root": str(media_root), "catalog_root": str(catalog_root)})

    assert config.media_root == MediaRoot(media_root)
    assert config.inventory_dir == catalog_root


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "must contain exactly"),
        ({"media_root": "/media"}, "must contain exactly"),
        ({"media_root": "/media", "catalog_root": "/catalog", "extra": True}, "must contain exactly"),
        ({"media_roots": {"family": "/media"}, "catalog_root": "/catalog"}, "'media_roots' was replaced by 'media_root'"),
        ({"media_roots": {"family": "/media"}, "media_root": "/media", "catalog_root": "/catalog"}, "replaced by 'media_root'"),
        ({"media_root": {"family": "/media"}, "catalog_root": "/catalog"}, "'media_root' must be a non-empty string path"),
        ({"media_root": ["/media"], "catalog_root": "/catalog"}, "'media_root' must be a non-empty string path"),
        ({"media_root": 42, "catalog_root": "/catalog"}, "'media_root' must be a non-empty string path"),
        ({"media_root": "", "catalog_root": "/catalog"}, "'media_root' must be a non-empty string path"),
        ({"media_root": "/media", "catalog_root": None}, "'catalog_root' must be a string path"),
    ],
)
def test_rejects_invalid_configuration_structure(data: object, message: str) -> None:
    with pytest.raises(MediaConfigurationError, match=message):
        parse_media_configuration(data)


def test_loader_rejects_former_media_roots(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    catalog_root = tmp_path / "catalog"
    catalog_root.mkdir()
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"media_roots": {"family": str(media_root)}, "catalog_root": str(catalog_root)}), encoding="utf-8")

    with pytest.raises(MediaConfigurationError, match="replaced by 'media_root'"):
        load_media_service(config_path)


@pytest.mark.parametrize("missing_directory", ["media", "catalog"])
def test_fails_fast_when_configured_directory_is_missing(tmp_path: Path, missing_directory: str) -> None:
    media_root = tmp_path / "media"
    catalog_root = tmp_path / "catalog"
    media_root.mkdir()
    catalog_root.mkdir()
    if missing_directory == "media":
        media_root.rmdir()
    else:
        catalog_root.rmdir()
    config_path = tmp_path / "config.json"
    _write_config(config_path, media_root, catalog_root)

    with pytest.raises(MediaConfigurationError, match="unavailable"):
        load_media_service(config_path)


def test_index_defaults_and_overrides(tmp_path: Path) -> None:
    data = {"media_root": str(tmp_path / "media"), "catalog_root": str(tmp_path / "catalog")}
    index = parse_media_configuration(data).index
    assert (index.reconcile_interval_seconds, index.light_pass_interval_seconds) == (600, 30)
    for settings in [{}, {"reconcile_interval_seconds": 0.25}, {"light_pass_interval_seconds": 5}]:
        index = parse_media_configuration({**data, "index": settings}).index
        assert index.reconcile_interval_seconds == settings.get("reconcile_interval_seconds", 600)
        assert index.light_pass_interval_seconds == settings.get("light_pass_interval_seconds", 30)


INVALID_INTERVALS = [True, False, None, "60", 0, -1, float("inf"), float("nan"), 10**1000]


@pytest.mark.parametrize(
    "settings",
    [
        None,
        [],
        {"extra": 1},
        {"database_path": "/var/lib/index.sqlite3"},
        *[{"reconcile_interval_seconds": value} for value in INVALID_INTERVALS],
        *[{"light_pass_interval_seconds": value} for value in INVALID_INTERVALS],
    ],
)
def test_rejects_invalid_index_settings(settings: object) -> None:
    with pytest.raises(MediaConfigurationError, match="index"):
        parse_media_configuration({"media_root": "/media", "catalog_root": "/catalog", "index": settings})


def test_unknown_index_key_error_names_both_accepted_keys() -> None:
    with pytest.raises(MediaConfigurationError, match="'reconcile_interval_seconds' and 'light_pass_interval_seconds'"):
        parse_media_configuration({"media_root": "/media", "catalog_root": "/catalog", "index": {"database_path": "x"}})


def test_loading_creates_no_index_state(tmp_path: Path) -> None:
    media, catalog = tmp_path / "media", tmp_path / "catalog"
    media.mkdir()
    catalog.mkdir()
    config_path = tmp_path / "config.json"
    _write_config(config_path, media, catalog)
    load_media_service(config_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["catalog", "config.json", "media"]


def test_timezone_defaults_to_warsaw_and_accepts_iana_names() -> None:
    data = {"media_root": "/media", "catalog_root": "/catalog"}
    assert parse_media_configuration(data).timezone.key == "Europe/Warsaw"
    assert parse_media_configuration({**data, "timezone": "America/New_York"}).timezone.key == "America/New_York"


@pytest.mark.parametrize("value", ["Mars/Olympus", "../etc/passwd", "", 1, None, True, ["Europe/Warsaw"]])
def test_rejects_invalid_timezone(value: object) -> None:
    with pytest.raises(MediaConfigurationError, match="timezone"):
        parse_media_configuration({"media_root": "/media", "catalog_root": "/catalog", "timezone": value})


def test_local_time_cameras_default_to_empty_and_are_normalized() -> None:
    data = {"media_root": "/media", "catalog_root": "/catalog"}
    assert parse_media_configuration(data).local_time_cameras == frozenset()
    cameras = [{"make": " NIKON ", "model": "COOLPIX S3"}, {"make": "Canon", "model": "PowerShot A95"}]
    config = parse_media_configuration({**data, "quicktime_local_time": cameras})
    assert config.local_time_cameras == {LocalTimeCamera("nikon", "coolpix s3"), LocalTimeCamera("canon", "powershot a95")}


@pytest.mark.parametrize(
    "value",
    [
        {"make": "NIKON", "model": "COOLPIX S3"},
        "NIKON",
        None,
        ["NIKON COOLPIX S3"],
        [{"make": "NIKON"}],
        [{"model": "COOLPIX S3"}],
        [{"make": "NIKON", "model": "COOLPIX S3", "note": "x"}],
        [{"make": "", "model": "COOLPIX S3"}],
        [{"make": "NIKON", "model": "  "}],
        [{"make": "NIKON", "model": 3}],
    ],
)
def test_rejects_invalid_local_time_cameras(value: object) -> None:
    with pytest.raises(MediaConfigurationError, match="quicktime_local_time"):
        parse_media_configuration({"media_root": "/media", "catalog_root": "/catalog", "quicktime_local_time": value})


def test_loader_carries_local_time_cameras_to_the_service(tmp_path: Path) -> None:
    media, catalog = tmp_path / "media", tmp_path / "catalog"
    media.mkdir()
    catalog.mkdir()
    config_path = tmp_path / "config.json"
    data = {"media_root": str(media), "catalog_root": str(catalog), "quicktime_local_time": [{"make": "NIKON", "model": "COOLPIX S3"}]}
    config_path.write_text(json.dumps(data), encoding="utf-8")
    assert load_media_service(config_path).local_time_cameras == {LocalTimeCamera("nikon", "coolpix s3")}
