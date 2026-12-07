"""Path safety guards shared by filesystem, configuration, and index code."""

import os
import stat
from pathlib import Path

from media_server.errors import InvalidMediaPath


def is_link_or_reparse_point(path: Path) -> bool:
    """Identify symbolic links and Windows reparse points."""
    try:
        file_stat = path.lstat()
    except FileNotFoundError:
        return False
    return is_link_or_reparse_stat(file_stat)


def is_link_or_reparse_stat(file_stat: os.stat_result) -> bool:
    """Identify symbolic links and Windows reparse points from an lstat result."""
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    attributes = getattr(file_stat, "st_file_attributes", 0)
    return stat.S_ISLNK(file_stat.st_mode) or bool(attributes & reparse_flag)


def reject_link_components(path: Path) -> None:
    """Reject a path if any existing component is a link or reparse point."""
    absolute_path = Path(os.path.abspath(path))
    current = Path(absolute_path.anchor)
    for component in absolute_path.parts[1:]:
        current = current / component
        if is_link_or_reparse_point(current):
            raise InvalidMediaPath(f"Links and reparse points are not allowed: {current}")


def is_within(path: Path, root: Path) -> bool:
    """Return whether path is equal to or below root."""
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
