"""Exceptions shared by all media server modules."""


class MediaAccessError(Exception):
    """Base error for rejected or failed media operations."""


class InvalidMediaPath(MediaAccessError):
    """Raised when a path is outside the configured filesystem boundary."""


class MediaConfigurationError(MediaAccessError):
    """Raised when a media root has not been configured correctly."""
