"""Exceptions shared by all media server modules."""


class MediaAccessError(Exception):
    """Base error for rejected or failed media operations."""


class InvalidMediaPath(MediaAccessError):
    """Raised when a path is outside the configured filesystem boundary."""


class MediaConfigurationError(MediaAccessError):
    """Raised when a media root has not been configured correctly."""


class NamingRuleViolation(InvalidMediaPath):
    """Raised when a rename in the dated library does not apply the file's normalized name."""


class MoveRuleViolation(InvalidMediaPath):
    """Raised when a move would change more than the file's yyyy/MM folder."""
