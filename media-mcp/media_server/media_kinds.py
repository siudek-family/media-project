"""Fixed, case-insensitive classification of indexed files into media kinds by filename extension."""

from pathlib import PurePosixPath
from typing import Literal

MediaKind = Literal["image", "video", "audio", "other"]

MEDIA_KINDS: tuple[MediaKind, ...] = ("image", "video", "audio", "other")

_EXTENSIONS: dict[MediaKind, frozenset[str]] = {
    "image": frozenset(
        {
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".bmp",
            ".tif",
            ".tiff",
            ".webp",
            ".heic",
            ".heif",
            ".avif",
            ".dng",
            ".cr2",
            ".cr3",
            ".nef",
            ".arw",
            ".orf",
            ".rw2",
            ".raf",
            ".srw",
            ".pef",
        }
    ),
    "video": frozenset({".mp4", ".m4v", ".mov", ".avi", ".mkv", ".wmv", ".mpg", ".mpeg", ".mts", ".m2ts", ".3gp", ".webm", ".flv", ".vob"}),
    "audio": frozenset({".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma", ".aiff", ".aif", ".amr"}),
}

_KIND_BY_EXTENSION: dict[str, MediaKind] = {extension: kind for kind, extensions in _EXTENSIONS.items() for extension in extensions}


def extension_of(filename: str) -> str:
    """Lowercased last suffix including the dot; '' for names without one, such as 'README' or '.DS_Store'."""
    return PurePosixPath(filename).suffix.lower()


def kind_of(extension: str) -> MediaKind:
    """Media kind of a lowercased extension as returned by extension_of; unknown and empty extensions are 'other'."""
    return _KIND_BY_EXTENSION.get(extension, "other")
