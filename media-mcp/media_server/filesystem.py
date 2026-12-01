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

from media_server.errors import InvalidMediaPath, MediaAccessError, MediaConfigurationError
from media_server.index import FileMetadata, IndexConfiguration, IndexDiagnostic
from media_server.paths import is_link_or_reparse_point, is_within, reject_link_components
from media_server.libraries import Libraries


class MediaFileService:
    """Expose filesystem operations limited to explicit media roots."""

    def __init__(self, libraries: Libraries, inventory_dir: Path) -> None:
        self.index_configuration: IndexConfiguration | None = None
        self._libraries = libraries
        self._inventory_dir = Path(inventory_dir)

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
            raise MediaConfigurationError(
                f"Configured catalog directory is unavailable: {error}"
            ) from error
        if not inventory_dir.is_dir():
            raise MediaConfigurationError(
                "Configured catalog path is not a directory."
            )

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

    def _resolve_media_path(
        self,
        root_id: str,
        relative_path: str,
        *,
        allow_root: bool = False,
    ) -> tuple[Path, Path]:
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
            raise MediaConfigurationError(
                "CATALOG_ROOT must be an absolute path."
            )
        reject_link_components(self._inventory_dir)
        inventory_dir = self._inventory_dir.resolve(strict=False)
        for library_root in self._libraries.bindings().values():
            if is_within(inventory_dir, library_root) or is_within(
                library_root, inventory_dir
            ):
                raise MediaConfigurationError(
                    "CATALOG_ROOT must be separate from all media roots."
                )
        return inventory_dir

    @staticmethod
    def _file_record(path: Path, relative_path: Path) -> dict[str, Any]:
        """Return basic metadata for one regular file."""
        file_stat = path.stat(follow_symlinks=False)
        attributes = getattr(file_stat, "st_file_attributes", 0)
        if not stat.S_ISREG(file_stat.st_mode) or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            raise InvalidMediaPath("The requested path is not a regular file.")
        return {
            "filename": path.name,
            "relative_path": relative_path.as_posix(),
            "size_bytes": file_stat.st_size,
            "modified_at": datetime.fromtimestamp(
                file_stat.st_mtime, tz=timezone.utc
            ).isoformat(),
        }

    def list_media_files(
        self, root_id: str, directory: str = "."
    ) -> list[dict[str, Any]]:
        """List regular files in one directory, without following links."""
        root, folder = self._resolve_media_path(
            root_id, directory, allow_root=True
        )
        if not folder.is_dir():
            raise InvalidMediaPath("The requested path is not a directory.")

        records: list[dict[str, Any]] = []
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda item: item.name.casefold()):
                entry_path = Path(entry.path)
                if is_link_or_reparse_point(entry_path):
                    raise InvalidMediaPath(
                        f"Links and reparse points are not allowed: {entry.name}"
                    )
                if entry.is_file(follow_symlinks=False):
                    relative_path = entry_path.relative_to(root)
                    records.append(self._file_record(entry_path, relative_path))
        return records

    def get_file_info(self, root_id: str, relative_path: str) -> dict[str, Any]:
        """Read metadata for a single regular file."""
        root, file_path = self._resolve_media_path(root_id, relative_path)
        if not file_path.is_file():
            raise InvalidMediaPath("The requested path is not a regular file.")
        return self._file_record(file_path, file_path.relative_to(root))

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
                    raise InvalidMediaPath(
                        f"Links and reparse points are not allowed: {entry_path}"
                    )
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

    def resolve_index_root(self, root_id: str) -> Path:
        """Return a validated root directory for internal watching, never a public tool result."""
        return self._libraries.resolve(root_id)

    def walk_index(self, root_id: str, start: str = "") -> Generator[FileMetadata | IndexDiagnostic | None, None, None]:
        """Yield metadata, incomplete observations, and cooperative directory boundaries.

        A non-empty start limits the walk to that relative directory's subtree. A start that is missing, not a
        directory, or inside an excluded subtree yields no records and no diagnostics: nothing below it is eligible.
        """
        try:
            root = self._libraries.resolve(root_id)
        except (OSError, MediaAccessError) as error:
            logging.getLogger(__name__).warning("Index root %s unavailable: %s", root_id, error)
            yield IndexDiagnostic(root_id, ".", "unavailable", "Media root is unavailable or unsafe.")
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
            except (FileNotFoundError, NotADirectoryError):
                return
            except (OSError, MediaAccessError) as error:
                logging.getLogger(__name__).warning("Index directory %s/%s failed: %s", root_id, start, error)
                yield IndexDiagnostic(root_id, start, "incomplete", "Directory observation failed or the path is unsafe.")
                return
        pending = [top]
        while pending:
            directory = pending.pop()
            relative = directory.relative_to(root).as_posix()
            try:
                self._resolve_media_path(root_id, relative, allow_root=True)
                if self._has_no_media_marker(directory):
                    yield None
                    continue
                with os.scandir(directory) as entries:
                    for entry in entries:
                        path = Path(entry.path)
                        relative_path = path.relative_to(root).as_posix()
                        try:
                            reject_link_components(path)
                            entry_stat = path.lstat()
                            if stat.S_ISDIR(entry_stat.st_mode):
                                pending.append(path)
                                yield None
                            elif stat.S_ISREG(entry_stat.st_mode):
                                yield self.index_file_info(root_id, relative_path)
                            else:
                                yield None
                        except (OSError, MediaAccessError) as error:
                            logging.getLogger(__name__).warning("Index observation %s/%s failed: %s", root_id, relative_path, error)
                            yield IndexDiagnostic(root_id, relative_path, "incomplete", "File observation failed or the path is unsafe.")
                yield None
            except (OSError, MediaAccessError) as error:
                logging.getLogger(__name__).warning("Index directory %s/%s failed: %s", root_id, relative, error)
                yield IndexDiagnostic(root_id, relative, "incomplete", "Directory observation failed or the path is unsafe.")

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
            record_path = library_inventory / relative_path.parent / (
                relative_path.name + ".json"
            )
            reject_link_components(record_path)
            record_path.parent.mkdir(parents=True, exist_ok=True)
            reject_link_components(record_path)

            if record_path.exists():
                if not record_path.is_file():
                    raise InvalidMediaPath(
                        f"Catalog destination is not a regular file: {record_path}"
                    )
                skipped += 1
                continue

            record = self._file_record(file_path, relative_path)
            record["checksum"] = self.compute_checksum(
                root_id, relative_path.as_posix()
            )
            with record_path.open("x", encoding="utf-8") as catalog_file:
                json.dump(record, catalog_file, ensure_ascii=False, indent=2)
                catalog_file.write("\n")
            created += 1

        return {"created": created, "skipped_existing": skipped}

    def _move_file(
        self, root_id: str, source_path: str, destination_path: str
    ) -> Path:
        """Move a regular file to a non-existing path in the same media root."""
        root, source = self._resolve_media_path(root_id, source_path)
        destination_root, destination = self._resolve_media_path(
            root_id, destination_path
        )
        if root != destination_root:
            raise InvalidMediaPath("Source and destination roots must match.")
        if source == destination:
            raise InvalidMediaPath("Source and destination must be different.")
        if not source.is_file():
            raise InvalidMediaPath("The source path is not a regular file.")
        if not destination.parent.is_dir():
            raise InvalidMediaPath("The destination directory must already exist.")
        if destination.exists():
            raise InvalidMediaPath("The destination already exists; no overwrite.")

        reject_link_components(source)
        reject_link_components(destination)
        if os.name == "nt":
            os.rename(source, destination)
        else:
            os.link(source, destination, follow_symlinks=False)
            source.unlink()
        return destination

    def rename_media_file(
        self, root_id: str, source_path: str, destination_path: str
    ) -> str:
        """Rename a regular file without changing its parent directory."""
        _, source = self._resolve_media_path(root_id, source_path)
        _, destination = self._resolve_media_path(root_id, destination_path)
        if source.parent != destination.parent:
            raise InvalidMediaPath(
                "Rename must stay in the source file's directory; use move instead."
            )
        self._move_file(root_id, source_path, destination_path)
        return destination.relative_to(self._libraries.resolve(root_id)).as_posix()

    def move_media_file(
        self, root_id: str, source_path: str, destination_path: str
    ) -> str:
        """Move a regular file within the same configured media root."""
        _, source = self._resolve_media_path(root_id, source_path)
        _, destination = self._resolve_media_path(root_id, destination_path)
        if source.parent == destination.parent:
            raise InvalidMediaPath(
                "Move requires a different directory; use rename instead."
            )
        self._move_file(root_id, source_path, destination_path)
        return destination.relative_to(self._libraries.resolve(root_id)).as_posix()
