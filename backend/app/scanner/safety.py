"""
Protected-Paths Module - SmartClean MCP
========================================

OS-aware lists of critical system directories the scanner should not enter.

This is *defense in depth*. The scanner is read-only by itself, so visiting
a system path is not unsafe in the strict sense - but skipping them keeps
scans fast, the result set focused on user data, and the codebase honest
about its scope. The same lists will later be enforced by the quarantine
module, where they really do matter.

Callers can pass an empty sequence to ``FileScanner(protected_paths=...)``
to opt out, or extend the defaults with their own paths.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# Files that are always locked by the kernel on Windows — stat succeeds but
# open() will raise PermissionError. We surface them in results (they occupy
# real disk space) but suppress the noisy access-denied log line.
_WINDOWS_LOCKED_NAMES: frozenset[str] = frozenset({
    "pagefile.sys",
    "hiberfil.sys",
    "swapfile.sys",
    "DumpStack.log.tmp",
})


def is_always_locked(path: Path) -> bool:
    """True for files the OS kernel holds open exclusively on Windows."""
    return sys.platform == "win32" and path.name.lower() in _WINDOWS_LOCKED_NAMES


def default_protected_paths() -> tuple[Path, ...]:
    """
    Return absolute paths the scanner should not enter on the current OS.

    Paths that don't exist on this host are dropped. All paths are resolved,
    so downstream lexical comparisons don't trip on symlinks or relative
    components.
    """
    raw = _raw_paths_for_platform()
    resolved: list[Path] = []
    for p in raw:
        try:
            resolved.append(p.resolve(strict=True))
        except (FileNotFoundError, OSError) as exc:
            # Missing system path is fine on this host - just skip it.
            logger.debug("protected path %s not present: %s", p, exc)
    return tuple(resolved)


def _raw_paths_for_platform() -> tuple[Path, ...]:
    if sys.platform == "darwin":
        return tuple(
            Path(p) for p in (
                "/System",
                "/Library",
                "/private",
                "/usr",
                "/bin",
                "/sbin",
                "/dev",
            )
        )
    if sys.platform.startswith("linux"):
        return tuple(
            Path(p) for p in (
                "/proc",
                "/sys",
                "/dev",
                "/boot",
                "/etc",
                "/usr",
                "/var",
                "/lib",
                "/lib64",
                "/sbin",
                "/bin",
            )
        )
    if sys.platform == "win32":
        windir      = os.environ.get("WINDIR", os.environ.get("windir", r"C:\Windows"))
        sysdrive    = os.environ.get("SystemDrive", "C:")

        # Only the OS core and truly locked / meaningless system artefacts are
        # excluded. Program Files, ProgramData, and AppData are user-visible
        # storage and must be scanned to surface installed-app bloat.
        paths = [
            windir,                                     # OS binaries — skip entirely
            rf"{sysdrive}\System Volume Information",   # VSS shadow copies — SYSTEM-only
            rf"{sysdrive}\$Recycle.Bin",                # Recycle Bin internals
            rf"{sysdrive}\Recovery",                    # OEM recovery partition
            rf"{sysdrive}\Boot",                        # Bootloader files
            rf"{sysdrive}\PerfLogs",                    # Performance counter logs (no value)
        ]
        return tuple(Path(p) for p in paths)
    return ()
