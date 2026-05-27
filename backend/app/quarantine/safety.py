"""Protected-path guard for quarantine operations.

Reuses the OS-aware denylist from :mod:`app.scanner.safety` so the same
critical-path list governs both the scanner (don't recurse) and the
quarantine service (don't move files out of). Plus per-instance extra
paths so the API can lock down further at runtime.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from app.scanner.safety import default_protected_paths


def is_protected(path: Path, *, extra: Iterable[Path] = ()) -> bool:
    """Return True if ``path`` is at or under any protected directory.

    Compares against the union of the OS default denylist and any
    instance-specific ``extra`` paths. Falls back to False on path
    resolution errors so that *the caller* surfaces them as the
    appropriate read/permission error rather than as a "protected" hit.
    """
    try:
        resolved = path.expanduser().resolve(strict=False)
    except OSError:
        return False

    candidates = list(default_protected_paths())
    candidates.extend(extra)
    for p in candidates:
        try:
            if resolved == p or resolved.is_relative_to(p):
                return True
        except (ValueError, AttributeError):
            continue
    return False
