"""Quarantine-specific exception types."""


class QuarantineError(Exception):
    """Base for all quarantine errors."""


class ItemNotFound(QuarantineError):
    """Lookup by id returned no row."""


class AlreadyQuarantined(QuarantineError):
    """The original path already has an active (held) quarantine entry."""


class ProtectedPath(QuarantineError):
    """The path is under a protected (system) directory and cannot be moved."""


class ChecksumMismatch(QuarantineError):
    """Hash verification failed at copy or restore time."""


class TargetExists(QuarantineError):
    """Restore target path already exists; restore would overwrite."""


class PurgeConfirmationRequired(QuarantineError):
    """purge() called without the matching confirm_token."""
