import hashlib
import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from media_server import filesystem, paths
from media_server.errors import InvalidMediaPath, MediaConfigurationError
from media_server.filesystem import MediaFileService
from media_server.libraries import Libraries
from media_server.media_index import FileMetadata, MediaIndexDiagnostic


@pytest.fixture
def service(tmp_path: Path) -> MediaFileService:
    media_root = tmp_path / "media"
    media_root.mkdir()
    catalog_root = tmp_path / "catalog"
    return MediaFileService(Libraries({"family": media_root}), catalog_root)


def test_no_roots_fails_closed(tmp_path: Path) -> None:
    service = MediaFileService(Libraries({}), tmp_path / "catalog")
    with pytest.raises(MediaConfigurationError, match="No media roots"):
        service.get_file_info("family", "photo.jpg")


def test_read_file_metadata(service: MediaFileService, tmp_path: Path) -> None:
    media_file = tmp_path / "media" / "photo.jpg"
    media_file.write_bytes(b"image-data")

    info = service.get_file_info("family", "photo.jpg")

    assert info["filename"] == "photo.jpg"
    assert info["relative_path"] == "photo.jpg"
    assert info["size_bytes"] == len(b"image-data")
    assert "modified_at" in info


def test_checksum_is_sha256(service: MediaFileService, tmp_path: Path) -> None:
    (tmp_path / "media" / "photo.jpg").write_bytes(b"image-data")
    expected = hashlib.sha256(b"image-data").hexdigest()

    assert service.compute_checksum("family", "photo.jpg") == expected


@pytest.mark.parametrize(
    "path", ["../outside.txt", "nested/../../outside.txt", r"C:\Windows\win.ini", r"\\server\share\file", "/etc/passwd"]
)
def test_rejects_absolute_and_traversal_paths(service: MediaFileService, path: str) -> None:
    with pytest.raises(InvalidMediaPath):
        service.get_file_info("family", path)


def test_inventory_writes_separate_records_and_skips_no_media(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "photo.jpg").write_bytes(b"photo")
    excluded = media_root / "excluded"
    excluded.mkdir()
    (excluded / "no_media.json").write_text("{}", encoding="utf-8")
    (excluded / "secret.jpg").write_bytes(b"secret")

    result = service.create_inventory("family")
    record_path = tmp_path / "catalog" / "family" / "photo.jpg.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))

    assert result == {"created": 1, "skipped_existing": 0}
    assert record["relative_path"] == "photo.jpg"
    assert record["checksum"] == hashlib.sha256(b"photo").hexdigest()
    assert not (tmp_path / "catalog" / "family" / "excluded").exists()
    assert (media_root / "photo.jpg").read_bytes() == b"photo"


def test_inventory_does_not_overwrite_existing_record(service: MediaFileService, tmp_path: Path) -> None:
    source = tmp_path / "media" / "photo.jpg"
    source.write_bytes(b"first")
    record = tmp_path / "catalog" / "family" / "photo.jpg.json"
    record.parent.mkdir(parents=True)
    record.write_text("keep", encoding="utf-8")

    assert service.create_inventory("family") == {"created": 0, "skipped_existing": 1}
    assert record.read_text(encoding="utf-8") == "keep"


def test_catalog_cannot_overlap_media_root(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    service = MediaFileService(Libraries({"family": media_root}), media_root / "catalog")

    with pytest.raises(MediaConfigurationError, match="separate"):
        service.create_inventory("family")


def test_reparse_points_are_rejected_on_windows_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "lstat", lambda self: SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400))
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    monkeypatch.setattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400, raising=False)

    assert paths.is_link_or_reparse_point(Path("junction"))


def test_rejects_symlinked_file(service: MediaFileService, tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")
    link = tmp_path / "media" / "linked.txt"
    try:
        link.symlink_to(outside)
    except OSError, NotImplementedError:
        pytest.skip("Symlink creation is not available.")

    with pytest.raises(InvalidMediaPath, match="Links"):
        service.get_file_info("family", "linked.txt")


def test_rename_stays_in_same_directory(service: MediaFileService, tmp_path: Path) -> None:
    source = tmp_path / "media" / "before.jpg"
    source.write_bytes(b"photo")

    assert service.rename_media_file("family", "before.jpg", "after.jpg") == ("after.jpg")
    assert not source.exists()
    assert (tmp_path / "media" / "after.jpg").read_bytes() == b"photo"


def test_move_stays_in_same_root_and_requires_existing_directory(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    target = media_root / "album"
    target.mkdir()
    source = media_root / "photo.jpg"
    source.write_bytes(b"photo")

    assert service.move_media_file("family", "photo.jpg", "album/photo.jpg") == ("album/photo.jpg")
    assert not source.exists()
    assert (target / "photo.jpg").read_bytes() == b"photo"


def test_rename_rejects_different_directory(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "photo.jpg").write_bytes(b"photo")

    with pytest.raises(InvalidMediaPath, match="use move"):
        service.rename_media_file("family", "photo.jpg", "album/photo.jpg")


def test_move_rejects_overwrite(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "photo.jpg").write_bytes(b"source")
    (media_root / "album" / "photo.jpg").write_bytes(b"target")

    with pytest.raises(InvalidMediaPath, match="no overwrite"):
        service.move_media_file("family", "photo.jpg", "album/photo.jpg")

    assert (media_root / "photo.jpg").read_bytes() == b"source"
    assert (media_root / "album" / "photo.jpg").read_bytes() == b"target"


def test_rename_rejects_same_source_and_destination(service: MediaFileService, tmp_path: Path) -> None:
    (tmp_path / "media" / "photo.jpg").write_bytes(b"photo")

    with pytest.raises(InvalidMediaPath, match="must be different"):
        service.rename_media_file("family", "photo.jpg", "photo.jpg")


def test_case_only_rename_of_the_same_file_succeeds(service: MediaFileService, tmp_path: Path) -> None:
    # A hard link under the lower-case name stands in for a case-insensitive filesystem: both names are one file.
    folder = tmp_path / "media"
    (folder / "IMG.JPG").write_bytes(b"photo")
    os.link(folder / "IMG.JPG", folder / "IMG.jpg")

    assert service.rename_media_file("family", "IMG.JPG", "IMG.jpg") == "IMG.jpg"
    assert sorted(os.listdir(folder)) == ["IMG.jpg"]
    assert (folder / "IMG.jpg").read_bytes() == b"photo"


def test_case_rename_goes_through_a_temporary_name_when_rename_is_a_no_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "IMG.JPG").write_bytes(b"photo")
    calls: list[tuple[str, str]] = []
    real_rename = os.rename

    def rename(source, destination) -> None:
        calls.append((Path(source).name, Path(destination).name))
        if len(calls) > 1:  # the first rename between two names of one file does nothing, as Linux may do
            real_rename(source, destination)

    monkeypatch.setattr(filesystem.os, "rename", rename)
    filesystem._rename_case(tmp_path / "IMG.JPG", tmp_path / "IMG.jpg")
    assert sorted(os.listdir(tmp_path)) == ["IMG.jpg"]
    assert calls[0] == ("IMG.JPG", "IMG.jpg") and calls[1][1].endswith(".case-rename") and calls[2][1] == "IMG.jpg"


def test_case_only_rename_still_refuses_a_different_file(service: MediaFileService, tmp_path: Path) -> None:
    folder = tmp_path / "media"
    (folder / "IMG.JPG").write_bytes(b"source")
    (folder / "IMG.jpg").write_bytes(b"other")

    with pytest.raises(InvalidMediaPath, match="no overwrite"):
        service.rename_media_file("family", "IMG.JPG", "IMG.jpg")
    assert (folder / "IMG.JPG").read_bytes() == b"source" and (folder / "IMG.jpg").read_bytes() == b"other"


def test_rejects_symlinked_directory_during_inventory(service: MediaFileService, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "photo.jpg").write_bytes(b"private")
    try:
        (tmp_path / "media" / "linked").symlink_to(outside, target_is_directory=True)
    except OSError, NotImplementedError:
        pytest.skip("Symlink creation is not available.")

    with pytest.raises(InvalidMediaPath, match="Links"):
        service.create_inventory("family")


def test_read_only_index_traversal_and_ancestor_eligibility(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    (root / "extensionless").write_bytes(b"x")
    (root / "anything.arbitrary").write_bytes(b"x")
    nested = root / "excluded" / "nested"
    nested.mkdir(parents=True)
    (nested.parent / "no_media.json").write_text("{}")
    (nested / "secret").write_bytes(b"x")
    monkeypatch.setattr(Path, "open", lambda *args, **kwargs: pytest.fail("Index must not read or write content"))
    monkeypatch.setattr(service, "compute_checksum", lambda *args: pytest.fail("Index must not compute checksums"))
    observations = list(service.walk_index("family"))
    assert {item.relative_path for item in observations if isinstance(item, FileMetadata)} == {"extensionless", "anything.arbitrary"}
    assert not any(isinstance(item, MediaIndexDiagnostic) for item in observations)
    assert service.index_file_info("family", "excluded/nested/secret") is None
    assert not (tmp_path / "catalog").exists()


@pytest.mark.parametrize("failure", ["link", "permission", "disappearance", "reparse"])
def test_index_reports_incomplete_paths_and_continues(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    root = tmp_path / "media"
    (root / "good").write_bytes(b"x")
    (root / "bad").mkdir()
    (root / "bad" / "file").write_bytes(b"x")
    if failure == "link":
        (root / "unsafe").symlink_to(tmp_path, target_is_directory=True)
    elif failure == "permission":
        original_scandir = filesystem.os.scandir

        def scandir(path: Path):
            if Path(path).name == "bad":
                raise PermissionError("simulated")
            return original_scandir(path)

        monkeypatch.setattr(filesystem.os, "scandir", scandir)
    elif failure == "disappearance":
        original_lstat = service._lstat_entry

        def lstat_entry(entry):
            if entry.name == "file":
                raise FileNotFoundError("simulated")
            return original_lstat(entry)

        monkeypatch.setattr(service, "_lstat_entry", lstat_entry)
    else:
        bad_inode = (root / "bad").lstat().st_ino
        original_check = filesystem.is_link_or_reparse_stat
        monkeypatch.setattr(filesystem, "is_link_or_reparse_stat", lambda result: result.st_ino == bad_inode or original_check(result))
    observations = list(service.walk_index("family"))
    assert "good" in {item.relative_path for item in observations if isinstance(item, FileMetadata)}
    errors = [item for item in observations if isinstance(item, MediaIndexDiagnostic)]
    assert errors
    assert all(str(tmp_path) not in item.message for item in errors)


def _walk(service: MediaFileService, start: str) -> tuple[list[str], list[MediaIndexDiagnostic]]:
    observations = list(service.walk_index("family", start))
    files = sorted(item.relative_path for item in observations if isinstance(item, FileMetadata))
    return files, [item for item in observations if isinstance(item, MediaIndexDiagnostic)]


def test_subtree_walk_enumerates_only_the_start_directory(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    (root / "album" / "nested").mkdir(parents=True)
    (root / "album" / "a").write_bytes(b"x")
    (root / "album" / "nested" / "b").write_bytes(b"x")
    (root / "album-other").mkdir()
    (root / "album-other" / "c").write_bytes(b"x")
    (root / "top").write_bytes(b"x")
    assert _walk(service, "album") == (["album/a", "album/nested/b"], [])
    assert _walk(service, "album/nested") == (["album/nested/b"], [])
    assert _walk(service, "") == (["album-other/c", "album/a", "album/nested/b", "top"], [])


@pytest.mark.parametrize("start", ["missing", "missing/deeper", "top", "top/below"])
def test_subtree_walk_of_missing_or_file_start_is_empty(service: MediaFileService, tmp_path: Path, start: str) -> None:
    (tmp_path / "media" / "top").write_bytes(b"x")
    assert _walk(service, start) == ([], [])


@pytest.mark.parametrize("marker", ["excluded/no_media.json", "excluded/inner/no_media.json", "no_media.json"])
def test_subtree_walk_below_marked_directory_is_empty(service: MediaFileService, tmp_path: Path, marker: str) -> None:
    root = tmp_path / "media"
    (root / "excluded" / "inner" / "deep").mkdir(parents=True)
    (root / "excluded" / "inner" / "deep" / "file").write_bytes(b"x")
    (root / marker).write_text("{}")
    assert _walk(service, "excluded/inner") == ([], [])


def test_subtree_walk_rejects_link_in_start_path(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_bytes(b"x")
    (root / "linked").symlink_to(outside, target_is_directory=True)
    files, errors = _walk(service, "linked")
    assert files == []
    assert [(error.relative_path, error.code) for error in errors] == [("linked", "incomplete")]
    assert all(str(tmp_path) not in error.message for error in errors)


def test_unlistable_excluded_directory_is_skipped_silently(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    (root / "excluded").mkdir()
    (root / "excluded" / "no_media.json").write_text("{}")
    (root / "good").write_bytes(b"x")
    original_scandir = filesystem.os.scandir

    def scandir(path: Path):
        if Path(path).name == "excluded":
            raise PermissionError("simulated")
        return original_scandir(path)

    monkeypatch.setattr(filesystem.os, "scandir", scandir)
    assert _walk(service, "") == (["good"], [])


def test_failed_case_rename_rollback_names_the_temporary_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from media_server.errors import MediaAccessError

    (tmp_path / "IMG.JPG").write_bytes(b"photo")
    calls: list[str] = []
    real_rename = os.rename

    def rename(source, destination) -> None:
        calls.append(Path(destination).name)
        if len(calls) == 2:
            real_rename(source, destination)  # into the temporary name
        elif len(calls) > 2:
            raise PermissionError("locked")

    monkeypatch.setattr(filesystem.os, "rename", rename)
    with pytest.raises(MediaAccessError, match=r"now named \.IMG\.JPG\.\d+\.case-rename"):
        filesystem._rename_case(tmp_path / "IMG.JPG", tmp_path / "IMG.jpg")
    assert [path.name for path in tmp_path.iterdir()][0].endswith(".case-rename")
