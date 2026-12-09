from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from media_server.config import parse_media_configuration
from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.media_root import MediaRoot


def test_resolves_an_existing_directory(tmp_path: Path) -> None:
    assert MediaRoot(tmp_path).resolve() == tmp_path.resolve()


def test_relative_path_is_rejected() -> None:
    with pytest.raises(MediaConfigurationError, match="must be an absolute path"):
        MediaRoot(Path("media")).resolve()


def test_missing_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaConfigurationError, match="Configured media root is unavailable"):
        MediaRoot(tmp_path / "missing").resolve()


def test_file_is_not_a_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")

    with pytest.raises(MediaConfigurationError, match="is not a directory"):
        MediaRoot(file_path).resolve()


def test_linked_root_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)

    with pytest.raises(InvalidMediaPath, match="Links and reparse points"):
        MediaRoot(link).resolve()


def test_is_immutable(tmp_path: Path) -> None:
    root = MediaRoot(tmp_path)

    with pytest.raises(FrozenInstanceError):
        root.path = Path("/other")  # type: ignore[misc]


def test_repr_does_not_disclose_the_host_path() -> None:
    root = MediaRoot(Path("/mnt/media/secret"))
    assert "secret" not in repr(root)
    assert "secret" not in repr(parse_media_configuration({"media_root": "/mnt/media/secret", "catalog_root": "/catalog"}))
