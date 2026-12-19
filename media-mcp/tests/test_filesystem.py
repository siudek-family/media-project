import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from media_server import filesystem, paths
from media_server.errors import InvalidMediaPath, MediaAccessError, MediaConfigurationError
from media_server.filesystem import MediaFileService
from media_server.media_index import DirectoryListing, DirectoryMetadata, ExcludedDirectory, FileMetadata, MediaIndexDiagnostic
from media_server.media_root import MediaRoot


@pytest.fixture
def service(tmp_path: Path) -> MediaFileService:
    media_root = tmp_path / "media"
    media_root.mkdir()
    catalog_root = tmp_path / "catalog"
    return MediaFileService(MediaRoot(media_root), catalog_root)


def test_missing_root_fails_closed(tmp_path: Path) -> None:
    service = MediaFileService(MediaRoot(tmp_path / "missing"), tmp_path / "catalog")
    with pytest.raises(MediaConfigurationError, match="Configured media root is unavailable"):
        service.get_file_info("photo.jpg")


def test_read_file_metadata(service: MediaFileService, tmp_path: Path) -> None:
    media_file = tmp_path / "media" / "photo.jpg"
    media_file.write_bytes(b"image-data")

    info = service.get_file_info("photo.jpg")

    assert info["filename"] == "photo.jpg"
    assert info["relative_path"] == "photo.jpg"
    assert info["size_bytes"] == len(b"image-data")
    assert "modified_at" in info


def test_checksum_is_sha256(service: MediaFileService, tmp_path: Path) -> None:
    (tmp_path / "media" / "photo.jpg").write_bytes(b"image-data")
    expected = hashlib.sha256(b"image-data").hexdigest()

    assert service.compute_checksum("photo.jpg") == expected


@pytest.mark.parametrize(
    "path", ["../outside.txt", "nested/../../outside.txt", r"C:\Windows\win.ini", r"\\server\share\file", "/etc/passwd"]
)
def test_rejects_absolute_and_traversal_paths(service: MediaFileService, path: str) -> None:
    with pytest.raises(InvalidMediaPath):
        service.get_file_info(path)


def test_inventory_writes_separate_records_and_skips_no_media(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "photo.jpg").write_bytes(b"photo")
    excluded = media_root / "excluded"
    excluded.mkdir()
    (excluded / "no_media.json").write_text("{}", encoding="utf-8")
    (excluded / "secret.jpg").write_bytes(b"secret")

    result = service.create_inventory()
    record_path = tmp_path / "catalog" / "photo.jpg.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))

    assert result == {"created": 1, "skipped_existing": 0}
    assert record["relative_path"] == "photo.jpg"
    assert record["checksum"] == hashlib.sha256(b"photo").hexdigest()
    assert not (tmp_path / "catalog" / "excluded").exists()
    assert (media_root / "photo.jpg").read_bytes() == b"photo"


def test_inventory_records_sit_directly_below_the_catalog(service: MediaFileService, tmp_path: Path) -> None:
    month = tmp_path / "media" / "2020" / "05"
    month.mkdir(parents=True)
    (month / "a.jpg").write_bytes(b"a")

    assert service.create_inventory() == {"created": 1, "skipped_existing": 0}
    assert sorted(path.relative_to(tmp_path / "catalog").as_posix() for path in (tmp_path / "catalog").rglob("*.json")) == [
        "2020/05/a.jpg.json"
    ]


def test_inventory_does_not_overwrite_existing_record(service: MediaFileService, tmp_path: Path) -> None:
    source = tmp_path / "media" / "photo.jpg"
    source.write_bytes(b"first")
    record = tmp_path / "catalog" / "photo.jpg.json"
    record.parent.mkdir(parents=True)
    record.write_text("keep", encoding="utf-8")

    assert service.create_inventory() == {"created": 0, "skipped_existing": 1}
    assert record.read_text(encoding="utf-8") == "keep"


def test_catalog_cannot_overlap_media_root(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    service = MediaFileService(MediaRoot(media_root), media_root / "catalog")

    with pytest.raises(MediaConfigurationError, match="separate"):
        service.create_inventory()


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
        service.get_file_info("linked.txt")


def test_rename_stays_in_same_directory(service: MediaFileService, tmp_path: Path) -> None:
    source = tmp_path / "media" / "before.jpg"
    source.write_bytes(b"photo")

    assert service.rename_media_file("before.jpg", "after.jpg") == ("after.jpg")
    assert not source.exists()
    assert (tmp_path / "media" / "after.jpg").read_bytes() == b"photo"


def tree(root: Path) -> dict[str, bytes | None]:
    """Every entry below root with its content; None for a folder."""
    return {path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None for path in root.rglob("*")}


@pytest.mark.parametrize(
    ("source", "folder", "destination"),
    [
        ("2006/12/20070101-005257.DSCN1853.mov", "2007/01", "2007/01/20070101-005257.DSCN1853.mov"),
        ("2006/12/Obraz 036.jpg", "2006/10", "2006/10/Obraz 036.jpg"),
        ("dokumenty/skan 01.PDF", "archiwum/", "archiwum/skan 01.PDF"),
        ("album/photo.jpg", ".", "photo.jpg"),
        ("photo.jpg", "album", "album/photo.jpg"),
    ],
)
def test_move_keeps_the_file_name(service: MediaFileService, tmp_path: Path, source: str, folder: str, destination: str) -> None:
    media_root = tmp_path / "media"
    (media_root / source).parent.mkdir(parents=True, exist_ok=True)
    (media_root / folder).mkdir(parents=True, exist_ok=True)
    (media_root / source).write_bytes(b"photo")

    assert service.move_media_file(source, folder) == destination
    assert {path: content for path, content in tree(media_root).items() if content is not None} == {destination: b"photo"}


@pytest.mark.parametrize(
    ("source", "folder", "message"),
    [
        ("2006/12/a.mov", "2007/01", "must already exist"),
        ("2006/12/a.mov", "2007/01/a.mov", "must already exist"),
        ("2006/12/a.mov", "2007/b.mov", "must already exist"),
        ("2006/12/a.mov", "2006/12", "already in the destination folder"),
        ("2006/12/a.mov", "", "destination folder is required"),
        ("2006/12/a.mov", "/etc", "Absolute"),
        ("2006/12/a.mov", "../other", "traversal"),
        ("2006/12/a.mov", "linked", "Links"),
        ("2006/12", "2007", "not a regular file"),
        ("2006/12/missing.mov", "2007", "not a regular file"),
        ("link.mov", "2007", "Links"),
    ],
)
def test_move_refusals_change_nothing(service: MediaFileService, tmp_path: Path, source: str, folder: str, message: str) -> None:
    media_root = tmp_path / "media"
    (media_root / "2006/12").mkdir(parents=True)
    (media_root / "2007").mkdir()
    (media_root / "2006/12/a.mov").write_bytes(b"source")
    (media_root / "2007/b.mov").write_bytes(b"other")
    (media_root / "linked").symlink_to(media_root / "2007", target_is_directory=True)
    (media_root / "link.mov").symlink_to(media_root / "2006/12/a.mov")
    before = tree(media_root)

    with pytest.raises(InvalidMediaPath, match=message):
        service.move_media_file(source, folder)

    assert tree(media_root) == before


def test_move_refuses_a_source_name_in_another_case(service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A case-insensitive filesystem opens both spellings but lists one; a second hard link hidden from the listing stands in for it.
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "archiwum").mkdir()
    (media_root / "album/photo.jpg").write_bytes(b"photo")
    os.link(media_root / "album/photo.jpg", media_root / "album/Photo.JPG")
    original = service.folder_entry_names
    monkeypatch.setattr(service, "folder_entry_names", lambda folder: original(folder) - {"Photo.JPG"})

    with pytest.raises(InvalidMediaPath, match="spelled exactly"):
        service.move_media_file("album/Photo.JPG", "archiwum")

    assert os.listdir(media_root / "archiwum") == []
    assert (media_root / "album/photo.jpg").read_bytes() == b"photo"


def test_move_does_not_overwrite_an_entry_that_appears_after_the_checks(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "photo.jpg").write_bytes(b"source")
    original = filesystem.reject_link_components

    def reject(path: Path) -> None:
        # The last check before the file is placed; another program creates the entry right after it.
        original(path)
        if path == media_root / "album/photo.jpg" and checked.append(path) is None and len(checked) == 2:
            path.write_bytes(b"late")

    checked: list[Path] = []
    monkeypatch.setattr(filesystem, "reject_link_components", reject)

    with pytest.raises(FileExistsError):
        service.move_media_file("photo.jpg", "album")

    assert len(checked) == 2
    assert tree(media_root) == {"album": None, "photo.jpg": b"source", "album/photo.jpg": b"late"}


def test_rename_rejects_different_directory(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "photo.jpg").write_bytes(b"photo")

    with pytest.raises(InvalidMediaPath, match="use move"):
        service.rename_media_file("photo.jpg", "album/photo.jpg")


def test_move_rejects_overwrite(service: MediaFileService, tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    (media_root / "album").mkdir()
    (media_root / "photo.jpg").write_bytes(b"source")
    (media_root / "album" / "photo.jpg").write_bytes(b"target")

    with pytest.raises(InvalidMediaPath, match="no overwrite"):
        service.move_media_file("photo.jpg", "album")

    assert (media_root / "photo.jpg").read_bytes() == b"source"
    assert (media_root / "album" / "photo.jpg").read_bytes() == b"target"


def test_rename_rejects_same_source_and_destination(service: MediaFileService, tmp_path: Path) -> None:
    (tmp_path / "media" / "photo.jpg").write_bytes(b"photo")

    with pytest.raises(InvalidMediaPath, match="must be different"):
        service.rename_media_file("photo.jpg", "photo.jpg")


def test_case_only_rename_of_the_same_file_succeeds(service: MediaFileService, tmp_path: Path) -> None:
    # A hard link under the lower-case name stands in for a case-insensitive filesystem: both names are one file.
    folder = tmp_path / "media"
    (folder / "IMG.JPG").write_bytes(b"photo")
    os.link(folder / "IMG.JPG", folder / "IMG.jpg")

    assert service.rename_media_file("IMG.JPG", "IMG.jpg") == "IMG.jpg"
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
        service.rename_media_file("IMG.JPG", "IMG.jpg")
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
        service.create_inventory()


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
    observations = list(service.walk_index())
    assert {item.relative_path for item in observations if isinstance(item, FileMetadata)} == {"extensionless", "anything.arbitrary"}
    assert not any(isinstance(item, MediaIndexDiagnostic) for item in observations)
    assert service.index_file_info("excluded/nested/secret") is None
    assert not (tmp_path / "catalog").exists()


@pytest.mark.parametrize("descending", [False, True])
def test_walk_visits_folders_in_path_order(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, descending: bool
) -> None:
    root = tmp_path / "media"
    expected = ["2006/11/x", "2006/12/event/x", "2007/01/x", "2017/09/x", "a b/x", "a/x"]
    for relative in expected:
        (root / relative).parent.mkdir(parents=True)
        (root / relative).write_bytes(b"x")
    original_scandir = filesystem.os.scandir

    @contextmanager
    def scandir(path: Path):
        with original_scandir(path) as entries:
            yield iter(sorted(entries, key=lambda entry: entry.name, reverse=descending))

    monkeypatch.setattr(filesystem.os, "scandir", scandir)
    walked = [item.relative_path for item in service.walk_index() if isinstance(item, FileMetadata)]
    # The order of the index's file paths, where "a b/" sorts before "a/".
    assert walked == expected == sorted(expected)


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
    observations = list(service.walk_index())
    assert "good" in {item.relative_path for item in observations if isinstance(item, FileMetadata)}
    errors = [item for item in observations if isinstance(item, MediaIndexDiagnostic)]
    assert errors
    assert all(str(tmp_path) not in item.message for item in errors)


def _walk(service: MediaFileService, start: str) -> tuple[list[str], list[MediaIndexDiagnostic]]:
    observations = list(service.walk_index(start))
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


# Directory observations for light passes.


def _tree(root: Path) -> None:
    (root / "album" / "nested").mkdir(parents=True)
    (root / "album" / "a.jpg").write_bytes(b"x")
    (root / "album" / "nested" / "b.jpg").write_bytes(b"x")
    (root / "excluded" / "hidden").mkdir(parents=True)
    (root / "excluded" / "no_media.json").write_text("{}")
    (root / "excluded" / "hidden" / "c.jpg").write_bytes(b"x")
    (root / "top.jpg").write_bytes(b"x")


def test_walk_reports_every_directory_with_its_time(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    _tree(root)
    observations = list(service.walk_index())
    directories = {item.relative_path: item for item in observations if isinstance(item, DirectoryMetadata)}
    assert sorted(directories) == ["", "album", "album/nested", "excluded"]
    for relative, item in directories.items():
        assert item.modified_at_ns == (root / relative).lstat().st_mtime_ns
        assert item.excluded == (relative == "excluded")
    files = sorted(item.relative_path for item in observations if isinstance(item, FileMetadata))
    assert files == ["album/a.jpg", "album/nested/b.jpg", "top.jpg"]
    assert not any(isinstance(item, MediaIndexDiagnostic) for item in observations)
    subtree = [item.relative_path for item in service.walk_index("album") if isinstance(item, DirectoryMetadata)]
    assert sorted(subtree) == ["album", "album/nested"]


@pytest.mark.parametrize("kind", ["missing", "link", "file", "traversal"])
def test_observe_directory_rejects_what_is_not_a_known_directory(service: MediaFileService, tmp_path: Path, kind: str) -> None:
    root = tmp_path / "media"
    (root / "file").write_bytes(b"x")
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    path = {"missing": "gone", "link": "link", "file": "file", "traversal": "../media"}[kind]
    result = service.observe_directory(path)
    assert isinstance(result, MediaIndexDiagnostic)
    assert result.relative_path == path and str(tmp_path) not in result.message


def test_observe_directory_reads_one_time(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    _tree(root)
    os.utime(root / "album", ns=(1, 123456789))
    assert service.observe_directory("album") == DirectoryMetadata("album", 123456789, False)
    assert service.observe_directory("") == DirectoryMetadata("", root.lstat().st_mtime_ns, False)


def test_list_directory_returns_direct_entries(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    _tree(root)
    listing = service.list_directory("album")
    assert isinstance(listing, DirectoryListing)
    assert listing.modified_at_ns == (root / "album").lstat().st_mtime_ns
    assert [item.relative_path for item in listing.files] == ["album/a.jpg"]
    assert listing.subdirectories == ("album/nested",)
    assert listing.diagnostics == ()
    top = service.list_directory("")
    assert isinstance(top, DirectoryListing) and sorted(top.subdirectories) == ["album", "excluded"]


def test_list_directory_reports_markers_including_ancestors(service: MediaFileService, tmp_path: Path) -> None:
    root = tmp_path / "media"
    _tree(root)
    assert service.list_directory("excluded") == ExcludedDirectory("excluded", (root / "excluded").lstat().st_mtime_ns)
    hidden = service.list_directory("excluded/hidden")
    assert isinstance(hidden, ExcludedDirectory) and hidden.relative_path == "excluded/hidden"


def test_list_directory_is_incomplete_when_an_entry_fails(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    _tree(root)
    (root / "album" / "unsafe").symlink_to(tmp_path, target_is_directory=True)
    original = service._lstat_entry

    def lstat_entry(entry):
        if entry.name == "a.jpg":
            raise FileNotFoundError("simulated")
        return original(entry)

    monkeypatch.setattr(service, "_lstat_entry", lstat_entry)
    listing = service.list_directory("album")
    assert isinstance(listing, DirectoryListing)
    assert listing.files == ()
    assert sorted(item.relative_path for item in listing.diagnostics) == ["album/a.jpg", "album/unsafe"]


@pytest.mark.parametrize("kind", ["missing", "link", "traversal"])
def test_list_directory_rejects_unsafe_or_missing_paths(service: MediaFileService, tmp_path: Path, kind: str) -> None:
    root = tmp_path / "media"
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    path = {"missing": "gone", "link": "link", "traversal": "../media"}[kind]
    result = service.list_directory(path)
    assert isinstance(result, MediaIndexDiagnostic) and str(tmp_path) not in result.message


@pytest.mark.skipif(os.name == "nt", reason="Windows renames in one step")
def test_rename_keeps_only_the_old_name_when_it_cannot_be_removed(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media_root = tmp_path / "media"
    (media_root / "photo.jpg").write_bytes(b"photo")
    original = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self.name == "photo.jpg":
            raise PermissionError(13, "Permission denied")
        original(self, missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)

    with pytest.raises(MediaAccessError, match="try again"):
        service.rename_media_file("photo.jpg", "20061020-201154.photo.jpg")

    assert tree(media_root) == {"photo.jpg": b"photo"}
    assert os.stat(media_root / "photo.jpg").st_nlink == 1


@pytest.mark.skipif(os.name == "nt", reason="Windows renames in one step")
def test_rename_names_the_file_to_fix_when_the_new_name_cannot_be_undone(
    service: MediaFileService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media_root = tmp_path / "media"
    (media_root / "photo.jpg").write_bytes(b"photo")

    def unlink(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "unlink", unlink)

    with pytest.raises(MediaAccessError, match="remove photo.jpg by hand"):
        service.rename_media_file("photo.jpg", "20061020-201154.photo.jpg")

    assert tree(media_root) == {"photo.jpg": b"photo", "20061020-201154.photo.jpg": b"photo"}
