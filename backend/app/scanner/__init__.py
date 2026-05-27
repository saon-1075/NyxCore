"""Scanner subpackage: local filesystem scanning utilities."""

from app.scanner.safety import default_protected_paths
from app.scanner.scanner import (
    ErrorHandler,
    FileMetadata,
    FileScanner,
    ScanStats,
    scan_directories,
    scan_directory,
)

__all__ = [
    "FileMetadata",
    "FileScanner",
    "ScanStats",
    "ErrorHandler",
    "scan_directory",
    "scan_directories",
    "default_protected_paths",
]
