"""Confined filesystem operations for configured media roots."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import stat
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Generator, Iterator
from zoneinfo import ZoneInfo

from media_server.errors import InvalidMediaPath, MediaAccessError, MediaConfigurationError
from media_server.libraries import Libraries
from media_server.media_index import (
    DirectoryListing,
    DirectoryMetadata,
    ExcludedDirectory,
    FileMetadata,
    MediaIndexConfiguration,
    MediaIndexDiagnostic,
)
from media_server.normalization import LocalTimeCamera
from media_server.paths import is_link_or_reparse_point, is_link_or_reparse_stat, is_within, reject_link_components

logger = logging.getLogger(__name__)


def _is_case_only_rename(source: Path, destination: Path) -> bool:
    """Same folder, names equal ignoring case, and the destination is the source itself (a case-insensitive filesystem)."""
    return (
        source.parent == destination.parent
        and source.name != destination.name
        and source.name.casefold() == destination.name.casefold()
        and destination.exists()
        and os.path.samefile(source, destination)
    )


def _rename_case(source: Path, destination: Path) -> None:
    """Change only the case of a name (design D7). A rename between two names of one file may be a no-op on Linux, so
    when the directory does not show the new name alone afterwards, the file goes through a temporary name."""
    os.rename(source, destination)
    names = set(os.listdir(source.parent))
    if destination.name in names:
        if source.name in names:
            # Two directory entries of one file (hard links on a case-sensitive filesystem): drop the old name.
            source.unlink()
        return
    temporary = source.with_name(f".{source.name}.{os.getpid()}.case-rename")
    if temporary.exists():
        raise InvalidMediaPath("A temporary name for the case change is in use; try again.")
    os.rename(source, temporary)
    try:
        os.rename(temporary, destination)
    except OSError as error:
        try:
            os.rename(temporary, source)
        except OSError as rollback:
            logger.error("Case change of %s failed and its rollback failed; the file is at %s", source.name, temporary.name)
            raise MediaAccessError(
                f"Changing the case of {source.name} failed and the file could not be restored; it is now named {temporary.name} "
                "in the same folder."
            ) from rollback
        raise error


class MediaFileService:
    """Expose filesystem operations limited to explicit media roots."""

    def __init__(self, libraries: Libraries, inventory_dir: Path) -> None:
        self.index_configuration: MediaIndexConfiguration | None = None
        self.timezone: ZoneInfo = ZoneInfo("Europe/Warsaw")
        self.local_time_cameras: frozenset[LocalTimeCamera] = frozenset()
        self._libraries = libraries
        self._inventory_dir = Path(inventory_dir)
        # Roots validated by the latest walk or listing; observe_directory reads times below them without re-validating.
        self._validated_roots: dict[str, Path] = {}

    def configured_roots(self) -> list[dict[str, str]]:
        """Return configured root identifiers without revealing host paths."""
        return [{"root_id": root_id} for root_id in self._libraries.ids()]

    def index_root_bindings(self) -> dict[str, Path]:
        """Return validated internal root bindings, never a public tool result."""
        return self._libraries.bindings()

    def validate_configuration(self) -> None:
        """Validate all configured roots and the existing separate catalog."""
        self._libraries.validate()

        inventory_dir = self._get_inventory_dir()
        try:
            inventory_dir = inventory_dir.resolve(strict=True)
        except OSError as error:
            raise MediaConfigurationError(f"Configured catalog directory is unavailable: {error}") from error
        if not inventory_dir.is_dir():
            raise MediaConfigurationError("Configured catalog path is not a directory.")

    @staticmethod
    def _parse_relative_path(relative_path: str) -> Path:
        """Reject absolute, parent-traversal, and drive-qualified paths."""
        if not isinstance(relative_path, str) or "\0" in relative_path:
            raise InvalidMediaPath("A valid relative path is required.")
        windows_path = PureWindowsPath(relative_path)
        path = Path(relative_path)
        if path.is_absolute() or windows_path.is_absolute() or windows_path.drive:
            raise InvalidMediaPath("Absolute paths are not allowed.")
        if ".." in path.parts or ".." in windows_path.parts:
            raise InvalidMediaPath("Parent-directory traversal is not allowed.")
        return path

    def _resolve_media_path(self, root_id: str, relative_path: str, *, allow_root: bool = False) -> tuple[Path, Path]:
        """Resolve a relative path while enforcing its media-root boundary."""
        root = self._libraries.resolve(root_id)
        path = self._parse_relative_path(relative_path)
        if not allow_root and (str(path) in ("", ".") or not path.parts):
            raise InvalidMediaPath("A file path is required.")

        candidate = root / path
        reject_link_components(candidate)
        resolved_candidate = candidate.resolve(strict=False)
        if not is_within(resolved_candidate, root):
            raise InvalidMediaPath("The requested path is outside its media root.")
        return root, resolved_candidate

    def _get_inventory_dir(self) -> Path:
        """Validate the separate catalog destination and its separation."""
        if not self._inventory_dir.is_absolute():
            raise MediaConfigurationError("CATALOG_ROOT must be an absolute path.")
        reject_link_components(self._inventory_dir)
        inventory_dir = self._inventory_dir.resolve(strict=False)
        for library_root in self._libraries.bindings().values():
            if is_within(inventory_dir, library_root) or is_within(library_root, inventory_dir):
                raise MediaConfigurationError("CATALOG_ROOT must be separate from all media roots.")
        return inventory_dir

    @staticmethod
    def _file_record(path: Path, relative_path: Path) -> dict[str, Any]:
        """Return basic metadata for one regular file."""
        file_stat = path.stat(follow_symlinks=False)
        attributes = getattr(file_stat, "st_file_attributes", 0)
        if not stat.S_ISREG(file_stat.st_mode) or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            raise InvalidMediaPath("The requested path is not a regular file.")
        return MediaFileService._metadata(path.name, relative_path.as_posix(), file_stat)

    @staticmethod
    def _metadata(filename: str, relative_path: str, file_stat: os.stat_result) -> dict[str, Any]:
        """Build the public metadata fields of one regular file from its stat result."""
        return {
            "filename": filename,
            "relative_path": relative_path,
            "size_bytes": file_stat.st_size,
            "modified_at": datetime.fromtimestamp(file_stat.st_mtime, tz=timezone.utc).isoformat(),
        }

    def get_file_info(self, root_id: str, relative_path: str) -> dict[str, Any]:
        """Read metadata for a single regular file."""
        root, file_path = self._resolve_media_path(root_id, relative_path)
        if not file_path.is_file():
            raise InvalidMediaPath("The requested path is not a regular file.")
        return self._file_record(file_path, file_path.relative_to(root))

    def metadata_read_path(self, root_id: str, relative_path: str) -> Path:
        """Absolute path of a regular file inside its root for an external metadata reader; never returned to clients.

        Applies the same confinement and link checks as get_file_info, so a candidate swapped for a link is refused.
        """
        if "\n" in relative_path or "\r" in relative_path:
            raise InvalidMediaPath("Line breaks in file names are not supported by the metadata reader.")
        _, file_path = self._resolve_media_path(root_id, relative_path)
        try:
            file_stat = file_path.lstat()
        except OSError as error:
            raise InvalidMediaPath("The requested path is not a regular file.") from error
        if not stat.S_ISREG(file_stat.st_mode) or is_link_or_reparse_stat(file_stat):
            raise InvalidMediaPath("The requested path is not a regular file.")
        try:
            str(file_path).encode("utf-8")
        except UnicodeEncodeError as error:
            raise InvalidMediaPath("The file name is not valid UTF-8.") from error
        return file_path

    def folder_entry_names(self, root_id: str, relative_dir: str) -> set[str]:
        """Names of all entries directly in one directory of a root, without stat calls (design D6)."""
        _, directory = self._resolve_media_path(root_id, relative_dir, allow_root=True)
        if not directory.is_dir():
            raise InvalidMediaPath("The requested path is not a directory.")
        with os.scandir(directory) as entries:
            return {entry.name for entry in entries}

    def compute_checksum(self, root_id: str, relative_path: str) -> str:
        """Calculate a file's SHA-256 checksum in bounded memory."""
        _, file_path = self._resolve_media_path(root_id, relative_path)
        if not file_path.is_file():
            raise InvalidMediaPath("The requested path is not a regular file.")

        digest = hashlib.sha256()
        with file_path.open("rb") as media_file:
            for chunk in iter(lambda: media_file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _walk_files(self, root: Path) -> Iterator[Path]:
        """Walk regular files, skipping directories marked as non-media."""

        def walk(directory: Path) -> Iterator[Path]:
            with os.scandir(directory) as entries:
                sorted_entries = sorted(entries, key=lambda item: item.name.casefold())
            if self._has_no_media_marker(directory):
                return

            for entry in sorted_entries:
                entry_path = Path(entry.path)
                if is_link_or_reparse_point(entry_path):
                    raise InvalidMediaPath(f"Links and reparse points are not allowed: {entry_path}")
                if entry.is_dir(follow_symlinks=False):
                    yield from walk(entry_path)
                elif entry.is_file(follow_symlinks=False):
                    yield entry_path

        yield from walk(root)

    @staticmethod
    def _has_no_media_marker(directory: Path) -> bool:
        marker = directory / "no_media.json"
        try:
            marker_stat = marker.lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISREG(marker_stat.st_mode) and not is_link_or_reparse_point(marker)

    def index_file_info(self, root_id: str, relative_path: str) -> FileMetadata | None:
        """Read live metadata only when every ancestor is eligible."""
        root, path = self._resolve_media_path(root_id, relative_path)
        directory = path.parent
        while True:
            if self._has_no_media_marker(directory):
                return None
            if directory == root:
                break
            directory = directory.parent
        return FileMetadata(**self._file_record(path, path.relative_to(root)))

    def walk_index(
        self, root_id: str, start: str = ""
    ) -> Generator[FileMetadata | DirectoryMetadata | MediaIndexDiagnostic | None, None, None]:
        """Yield metadata, incomplete observations, and cooperative directory boundaries.

        Every directory listed, or found excluded by a marker, is reported once as DirectoryMetadata (the root as ""), with the
        modification time read before it was listed.

        A non-empty start limits the walk to that relative directory's subtree. A start that is missing, not a
        directory, or inside an excluded subtree yields no records and no diagnostics: nothing below it is eligible.
        """
        try:
            root = self._libraries.resolve(root_id)
        except (OSError, MediaAccessError) as error:
            logging.getLogger(__name__).warning("Index root %s unavailable: %s", root_id, error)
            yield MediaIndexDiagnostic(root_id, ".", "unavailable", "Media root is unavailable or unsafe.")
            return
        top = root
        if start:
            try:
                _, top = self._resolve_media_path(root_id, start, allow_root=True)
                directory = top.parent
                while is_within(directory, root):
                    if self._has_no_media_marker(directory):
                        return
                    if directory == root:
                        break
                    directory = directory.parent
                if not stat.S_ISDIR(top.lstat().st_mode):
                    return
            except FileNotFoundError, NotADirectoryError:
                return
            except (OSError, MediaAccessError) as error:
                logging.getLogger(__name__).warning("Index directory %s/%s failed: %s", root_id, start, error)
                yield MediaIndexDiagnostic(root_id, start, "incomplete", "Directory observation failed or the path is unsafe.")
                return
        # Every directory on the stack was observed as a real directory (not a link or reparse point) inside the root,
        # either above or as an entry of its parent, so entries need one lstat each instead of re-validating every
        # ancestor. On slow mounts (WSL drvfs/9p) each avoided call is a network round trip.
        self._validated_roots[root_id] = root
        pending = [(top, "" if top == root else top.relative_to(root).as_posix())]
        while pending:
            directory, relative = pending.pop()
            listing = self._list(root_id, directory, relative)
            match listing:
                case None:
                    yield None
                case MediaIndexDiagnostic():
                    yield listing
                case ExcludedDirectory(path, modified_at_ns):
                    yield DirectoryMetadata(path, modified_at_ns, True)
                case DirectoryListing(path, modified_at_ns, files, subdirectories, diagnostics):
                    yield DirectoryMetadata(path, modified_at_ns, False)
                    yield from files
                    yield from diagnostics
                    for subdirectory in subdirectories:
                        pending.append((directory / subdirectory.rsplit("/", 1)[-1], subdirectory))
                        yield None
                    yield None

    def _list(self, root_id: str, directory: Path, relative: str) -> DirectoryListing | ExcludedDirectory | MediaIndexDiagnostic | None:
        """List one directory whose ancestors are known to be real, eligible directories inside the root.

        The directory's time is read before it is listed, so a change landing during the listing is either seen or leaves a
        different time for the next light pass. None means an excluded directory whose time cannot be read.
        """
        prefix = f"{relative}/" if relative else ""
        try:
            # Guard against the directory being swapped for a link after its parent listed it.
            directory_stat = directory.lstat()
            if is_link_or_reparse_stat(directory_stat) or not stat.S_ISDIR(directory_stat.st_mode):
                raise InvalidMediaPath("Links and reparse points are not allowed.")
            with os.scandir(directory) as iterator:
                entries = list(iterator)
        except (OSError, MediaAccessError) as error:
            if isinstance(error, OSError) and self._has_no_media_marker(directory):
                # Unlistable but excluded: nothing below is eligible, so there is nothing incomplete to report.
                try:
                    return ExcludedDirectory(relative, directory.lstat().st_mtime_ns)
                except OSError:
                    return None
            logging.getLogger(__name__).warning("Index directory %s/%s failed: %s", root_id, relative or ".", error)
            return MediaIndexDiagnostic(root_id, relative or ".", "incomplete", "Directory observation failed or the path is unsafe.")
        observed: list[tuple[os.DirEntry[str], os.stat_result | BaseException]] = []
        for entry in entries:
            try:
                entry_stat: os.stat_result | BaseException = self._lstat_entry(entry)
            except OSError as error:
                entry_stat = error
            if (
                entry.name == "no_media.json"
                and isinstance(entry_stat, os.stat_result)
                and stat.S_ISREG(entry_stat.st_mode)
                and not is_link_or_reparse_stat(entry_stat)
            ):
                return ExcludedDirectory(relative, directory_stat.st_mtime_ns)
            observed.append((entry, entry_stat))
        files: list[FileMetadata] = []
        subdirectories: list[str] = []
        diagnostics: list[MediaIndexDiagnostic] = []
        for entry, entry_stat in observed:
            relative_path = prefix + entry.name
            if isinstance(entry_stat, BaseException) or is_link_or_reparse_stat(entry_stat):
                reason = entry_stat if isinstance(entry_stat, BaseException) else "link or reparse point"
                logging.getLogger(__name__).warning("Index observation %s/%s failed: %s", root_id, relative_path, reason)
                diagnostics.append(
                    MediaIndexDiagnostic(root_id, relative_path, "incomplete", "File observation failed or the path is unsafe.")
                )
            elif stat.S_ISDIR(entry_stat.st_mode):
                subdirectories.append(relative_path)
            elif stat.S_ISREG(entry_stat.st_mode):
                files.append(FileMetadata(**self._metadata(entry.name, relative_path, entry_stat)))
        return DirectoryListing(relative, directory_stat.st_mtime_ns, tuple(files), tuple(subdirectories), tuple(diagnostics))

    def observe_directory(self, root_id: str, relative: str) -> DirectoryMetadata | MediaIndexDiagnostic:
        """One lstat of a known directory: its current time, or a diagnostic for a missing path, a link or a non-directory.

        The root is the one the latest walk or listing validated, and the path is not re-validated component by component:
        this only reads a time. Listing a changed directory goes through list_directory, which validates the whole path.
        """
        try:
            root = self._validated_roots.get(root_id) or self._libraries.resolve(root_id)
            self._validated_roots[root_id] = root
            directory_stat = (root / self._parse_relative_path(relative)).lstat()
            if is_link_or_reparse_stat(directory_stat) or not stat.S_ISDIR(directory_stat.st_mode):
                raise InvalidMediaPath("Links and reparse points are not allowed.")
        except (OSError, MediaAccessError) as error:
            logging.getLogger(__name__).info("Index directory check %s/%s failed: %s", root_id, relative or ".", error)
            return MediaIndexDiagnostic(root_id, relative or ".", "unobservable", "Directory could not be checked or the path is unsafe.")
        return DirectoryMetadata(relative, directory_stat.st_mtime_ns, False)

    def list_directory(self, root_id: str, relative: str) -> DirectoryListing | ExcludedDirectory | MediaIndexDiagnostic:
        """List one directory's direct entries with the confinement, link and marker rules of walk_index."""
        try:
            root, directory = self._resolve_media_path(root_id, relative, allow_root=True)
            self._validated_roots[root_id] = root
            ancestor = directory.parent
            while directory != root and is_within(ancestor, root):
                if self._has_no_media_marker(ancestor):
                    return ExcludedDirectory(relative, directory.lstat().st_mtime_ns)
                if ancestor == root:
                    break
                ancestor = ancestor.parent
        except (OSError, MediaAccessError) as error:
            logging.getLogger(__name__).warning("Index directory %s/%s failed: %s", root_id, relative or ".", error)
            return MediaIndexDiagnostic(root_id, relative or ".", "incomplete", "Directory observation failed or the path is unsafe.")
        listing = self._list(root_id, directory, relative)
        if listing is None:
            return MediaIndexDiagnostic(root_id, relative or ".", "incomplete", "Directory observation failed or the path is unsafe.")
        return listing

    @staticmethod
    def _lstat_entry(entry: os.DirEntry[str]) -> os.stat_result:
        """Read one listed entry's metadata without following links (cached by scandir where the OS allows)."""
        return entry.stat(follow_symlinks=False)

    def create_inventory(self, root_id: str) -> dict[str, int]:
        """Create missing per-file JSON records in the separate catalog."""
        root = self._libraries.resolve(root_id)
        inventory_dir = self._get_inventory_dir()
        library_inventory = inventory_dir / root_id
        reject_link_components(library_inventory)
        library_inventory.mkdir(parents=True, exist_ok=True)
        reject_link_components(library_inventory)

        created = 0
        skipped = 0
        for file_path in self._walk_files(root):
            relative_path = file_path.relative_to(root)
            record_path = library_inventory / relative_path.parent / (relative_path.name + ".json")
            reject_link_components(record_path)
            record_path.parent.mkdir(parents=True, exist_ok=True)
            reject_link_components(record_path)

            if record_path.exists():
                if not record_path.is_file():
                    raise InvalidMediaPath(f"Catalog destination is not a regular file: {record_path}")
                skipped += 1
                continue

            record = self._file_record(file_path, relative_path)
            record["checksum"] = self.compute_checksum(root_id, relative_path.as_posix())
            with record_path.open("x", encoding="utf-8") as catalog_file:
                json.dump(record, catalog_file, ensure_ascii=False, indent=2)
                catalog_file.write("\n")
            created += 1

        return {"created": created, "skipped_existing": skipped}

    def _move_file(self, root_id: str, source_path: str, destination_path: str) -> Path:
        """Move a regular file to a non-existing path in the same media root."""
        root, source = self._resolve_media_path(root_id, source_path)
        destination_root, destination = self._resolve_media_path(root_id, destination_path)
        if root != destination_root:
            raise InvalidMediaPath("Source and destination roots must match.")
        if source == destination:
            raise InvalidMediaPath("Source and destination must be different.")
        if not source.is_file():
            raise InvalidMediaPath("The source path is not a regular file.")
        if not destination.parent.is_dir():
            raise InvalidMediaPath("The destination directory must already exist.")
        case_only = _is_case_only_rename(source, destination)
        if destination.exists() and not case_only:
            raise InvalidMediaPath("The destination already exists; no overwrite.")

        reject_link_components(source)
        reject_link_components(destination)
        if case_only:
            _rename_case(source, destination)
        elif os.name == "nt":
            os.rename(source, destination)
        else:
            os.link(source, destination, follow_symlinks=False)
            source.unlink()
        return destination

    def rename_media_file(self, root_id: str, source_path: str, destination_path: str) -> str:
        """Rename a regular file without changing its parent directory."""
        _, source = self._resolve_media_path(root_id, source_path)
        _, destination = self._resolve_media_path(root_id, destination_path)
        if source.parent != destination.parent:
            raise InvalidMediaPath("Rename must stay in the source file's directory; use move instead.")
        self._move_file(root_id, source_path, destination_path)
        return destination.relative_to(self._libraries.resolve(root_id)).as_posix()

    def move_media_file(self, root_id: str, source_path: str, destination_path: str) -> str:
        """Move a regular file within the same configured media root."""
        _, source = self._resolve_media_path(root_id, source_path)
        _, destination = self._resolve_media_path(root_id, destination_path)
        if source.parent == destination.parent:
            raise InvalidMediaPath("Move requires a different directory; use rename instead.")
        self._move_file(root_id, source_path, destination_path)
        return destination.relative_to(self._libraries.resolve(root_id)).as_posix()
