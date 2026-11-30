from pathlib import Path

import pytest

from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.media_roots import MediaRoots


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ([], "must be a JSON object"),
        ({}, "No media roots are configured"),
        ({"": "/media"}, "non-empty string identifier"),
        ({"family": 42}, "non-empty string identifier"),
    ],
)
def test_parse_rejects_invalid_shapes(raw: object, message: str) -> None:
    with pytest.raises(MediaConfigurationError, match=message):
        MediaRoots.parse(raw)


def test_parse_maps_paths_without_touching_disk(tmp_path: Path) -> None:
    roots = MediaRoots.parse({"family": str(tmp_path / "missing")})

    assert roots.paths() == [tmp_path / "missing"]


def test_ids_are_sorted(tmp_path: Path) -> None:
    roots = MediaRoots({"zeta": tmp_path, "alpha": tmp_path})

    assert roots.ids() == ["alpha", "zeta"]


def test_empty_set_fails_on_use() -> None:
    roots = MediaRoots({})

    with pytest.raises(MediaConfigurationError, match="No media roots are configured"):
        roots.resolve("family")


def test_unknown_id_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaConfigurationError, match="Unknown media root: other"):
        MediaRoots({"family": tmp_path}).resolve("other")


def test_relative_path_is_rejected() -> None:
    with pytest.raises(MediaConfigurationError, match="must be an absolute path"):
        MediaRoots({"family": Path("media")}).resolve("family")


def test_missing_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaConfigurationError, match="is unavailable"):
        MediaRoots({"family": tmp_path / "missing"}).resolve("family")


def test_file_is_not_a_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")

    with pytest.raises(MediaConfigurationError, match="is not a directory"):
        MediaRoots({"family": file_path}).resolve("family")


def test_linked_root_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)

    with pytest.raises(InvalidMediaPath, match="Links and reparse points"):
        MediaRoots({"family": link}).resolve("family")


def test_validate_and_bindings_resolve_every_root(tmp_path: Path) -> None:
    family = tmp_path / "family"
    family.mkdir()
    roots = MediaRoots({"family": family, "missing": tmp_path / "missing"})

    assert MediaRoots({"family": family}).bindings() == {"family": family.resolve()}
    with pytest.raises(MediaConfigurationError, match="'missing' is unavailable"):
        roots.validate()


def test_is_immutable(tmp_path: Path) -> None:
    roots = MediaRoots({"family": tmp_path})

    with pytest.raises(AttributeError):
        roots._roots = {}  # type: ignore[misc]
