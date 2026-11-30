import json
from pathlib import Path

import pytest

from media_server.config import load_media_service, parse_media_configuration
from media_server.errors import MediaConfigurationError


def _write_config(
    config_path: Path, media_root: Path, catalog_root: Path
) -> None:
    config_path.write_text(
        json.dumps(
            {
                "media_roots": {"family": str(media_root)},
                "catalog_root": str(catalog_root),
            }
        ),
        encoding="utf-8",
    )


def test_loads_valid_config_with_existing_directories(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    catalog_root = tmp_path / "catalog"
    catalog_root.mkdir()
    config_path = tmp_path / "config.json"
    _write_config(config_path, media_root, catalog_root)

    service = load_media_service(config_path)

    assert service.configured_roots() == [{"root_id": "family"}]


def test_parses_paths_without_requiring_existing_directories(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    catalog_root = tmp_path / "catalog"

    config = parse_media_configuration(
        {
            "media_roots": {"family": str(media_root)},
            "catalog_root": str(catalog_root),
        }
    )

    assert config.media_roots.paths() == [media_root]
    assert config.media_roots.ids() == ["family"]
    assert config.catalog_root == catalog_root


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "must contain exactly"),
        ({"media_roots": {"family": "/media"}}, "must contain exactly"),
        (
            {"media_roots": {}, "catalog_root": "/catalog", "extra": True},
            "must contain exactly",
        ),
        ({"media_roots": [], "catalog_root": "/catalog"}, "must be a JSON object"),
        ({"media_roots": {}, "catalog_root": "/catalog"}, "No media roots"),
        (
            {"media_roots": {"": "/media"}, "catalog_root": "/catalog"},
            "non-empty string identifier",
        ),
        (
            {"media_roots": {"family": 42}, "catalog_root": "/catalog"},
            "string path",
        ),
        (
            {"media_roots": {"family": "/media"}, "catalog_root": None},
            "'catalog_root' must be a string path",
        ),
    ],
)
def test_rejects_invalid_configuration_structure(data: object, message: str) -> None:
    with pytest.raises(MediaConfigurationError, match=message):
        parse_media_configuration(data)


def test_loader_rejects_empty_media_roots(tmp_path: Path) -> None:
    catalog_root = tmp_path / "catalog"
    catalog_root.mkdir()
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps({"media_roots": {}, "catalog_root": str(catalog_root)}),
        encoding="utf-8",
    )

    with pytest.raises(MediaConfigurationError, match="No media roots"):
        load_media_service(config_path)


@pytest.mark.parametrize("missing_directory", ["media", "catalog"])
def test_fails_fast_when_configured_directory_is_missing(
    tmp_path: Path, missing_directory: str
) -> None:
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
    data = {"media_roots": {"family": str(tmp_path / "media")}, "catalog_root": str(tmp_path / "catalog")}
    config_path = tmp_path / "config.json"
    assert parse_media_configuration(data, config_path).index.database_path == tmp_path / ".media-index" / "index.sqlite3"
    assert parse_media_configuration(data, config_path).index.reconcile_interval_seconds == 60
    for settings in [{}, {"database_path": str(tmp_path / "state" / "custom.db"), "reconcile_interval_seconds": 0.25}]:
        config = parse_media_configuration({**data, "index": settings}, config_path)
        assert config.index.reconcile_interval_seconds == settings.get("reconcile_interval_seconds", 60)
        assert config.index.database_path == Path(settings.get("database_path", str(tmp_path / ".media-index" / "index.sqlite3")))


@pytest.mark.parametrize("settings", [
    None, [], {"extra": 1}, {"database_path": "relative.db"}, {"database_path": 42},
    *[{"reconcile_interval_seconds": value} for value in [True, False, None, "60", 0, -1, float("inf"), float("nan"), 10**1000]],
])
def test_rejects_invalid_index_settings(settings: object) -> None:
    with pytest.raises(MediaConfigurationError, match="index"):
        parse_media_configuration({"media_roots": {"family": "/media"}, "catalog_root": "/catalog", "index": settings})


@pytest.mark.parametrize("destination", ["media/state.db", "catalog/state.db", "state.db", "directory", "blocked/state.db", "link/db"])
def test_rejects_unsafe_index_location(tmp_path: Path, destination: str) -> None:
    media, catalog = tmp_path / "media", tmp_path / "catalog"
    media.mkdir()
    catalog.mkdir()
    (tmp_path / "directory").mkdir()
    (tmp_path / "blocked").write_text("not a directory")
    (tmp_path / "link").symlink_to(tmp_path / "directory", target_is_directory=True)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "media_roots": {"family": str(media)}, "catalog_root": str(catalog),
        "index": {"database_path": str(tmp_path / destination)},
    }))
    with pytest.raises(MediaConfigurationError):
        load_media_service(config_path)
    assert not (media / "state.db").exists()
    assert not (catalog / "state.db").exists()


def test_rejects_linked_database(tmp_path: Path) -> None:
    media, catalog, state = tmp_path / "media", tmp_path / "catalog", tmp_path / "state"
    for directory in [media, catalog, state]:
        directory.mkdir()
    (state / "db").symlink_to(tmp_path / "missing")
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "media_roots": {"family": str(media)}, "catalog_root": str(catalog), "index": {"database_path": str(state / "db")},
    }))
    with pytest.raises(MediaConfigurationError, match="Links"):
        load_media_service(config_path)
