from pathlib import Path

import pytest

from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.libraries import Libraries


def test_ids_are_sorted(tmp_path: Path) -> None:
    libraries = Libraries({"zeta": tmp_path, "alpha": tmp_path})

    assert libraries.ids() == ["alpha", "zeta"]


def test_empty_set_fails_on_use() -> None:
    libraries = Libraries({})

    with pytest.raises(MediaConfigurationError, match="No media roots are configured"):
        libraries.resolve("family")


def test_unknown_id_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaConfigurationError, match="Unknown media root: other"):
        Libraries({"family": tmp_path}).resolve("other")


def test_relative_path_is_rejected() -> None:
    with pytest.raises(MediaConfigurationError, match="must be an absolute path"):
        Libraries({"family": Path("media")}).resolve("family")


def test_missing_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaConfigurationError, match="is unavailable"):
        Libraries({"family": tmp_path / "missing"}).resolve("family")


def test_file_is_not_a_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")

    with pytest.raises(MediaConfigurationError, match="is not a directory"):
        Libraries({"family": file_path}).resolve("family")


def test_linked_root_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)

    with pytest.raises(InvalidMediaPath, match="Links and reparse points"):
        Libraries({"family": link}).resolve("family")


def test_validate_and_bindings_resolve_every_root(tmp_path: Path) -> None:
    family = tmp_path / "family"
    family.mkdir()
    libraries = Libraries({"family": family, "missing": tmp_path / "missing"})

    assert Libraries({"family": family}).bindings() == {"family": family.resolve()}
    with pytest.raises(MediaConfigurationError, match="'missing' is unavailable"):
        libraries.validate()


def test_is_immutable(tmp_path: Path) -> None:
    libraries = Libraries({"family": tmp_path})

    with pytest.raises(AttributeError):
        libraries._libraries = {}  # type: ignore[misc]
