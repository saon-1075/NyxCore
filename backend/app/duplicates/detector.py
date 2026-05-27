"""
Duplicate-file detection engine.

Performance strategy
--------------------
Duplicate detection is done in two phases to minimise I/O:

Phase 1 â€” Size bucketing (cheap)
    Walk the filesystem via the caller-supplied FileScanner, which handles
    protected paths, symlink safety, cancellation, and cycle detection.
    Bucket every file path by its byte size.  Single-entry buckets are
    impossible duplicates and are discarded without reading any file content.

Phase 2 â€” Content hashing (only for candidates)
    For every size bucket with â‰¥2 entries, stream-hash each file using
    SHA-256 with 64 KB chunks so arbitrarily large files never cause a
    memory spike.  Bucket the resulting digests: any digest bucket with
    â‰¥2 entries is a genuine duplicate group.

Result: the number of SHA-256 computations equals the number of files that
*share a size* with at least one other file â€” typically a small fraction of
the total on real filesystems.
"""
from __future__ import annotations

import hashlib
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.scanner import FileScanner

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 65_536  # 64 KB â€” fits in L2 cache on most CPUs


# ---------------------------------------------------------------------------
# Domain model
# ---------------------------------------------------------------------------
@dataclass
class DuplicateGroup:
    """A set of files that have identical content (same size + SHA-256)."""

    sha256: str
    size_bytes: int
    paths: list[str]

    @property
    def wasted_bytes(self) -> int:
        """Bytes recoverable by keeping one copy and removing the rest."""
        return self.size_bytes * (len(self.paths) - 1)


# ---------------------------------------------------------------------------
# Hashing utility
# ---------------------------------------------------------------------------
def hash_file(path: Path, chunk_size: int = _CHUNK_SIZE) -> Optional[str]:
    """Return the SHA-256 hex digest of *path* via chunked streaming.

    Returns ``None`` if the file cannot be read (logs at DEBUG level so
    inaccessible files are skipped silently rather than crashing the scan).
    """
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
    except OSError as exc:
        logger.debug("hash_file skipped %s: %s", path, exc)
        return None
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------
def find_duplicates(
    scanner: FileScanner,
    *,
    min_size_bytes: int = 1,
    cancel: Optional[threading.Event] = None,
) -> list[DuplicateGroup]:
    """Scan via *scanner* and return groups of files with identical content.

    Parameters
    ----------
    scanner:
        Pre-built :class:`~app.scanner.FileScanner`.  The caller constructs
        it so protected-path configuration stays in the service layer.
    min_size_bytes:
        Files smaller than this threshold are excluded.  Defaults to 1 to
        skip empty files, which are trivially "equal" but not meaningful waste.
    cancel:
        Optional :class:`threading.Event`.  When set, the function stops at
        the next safe checkpoint (between files) and returns partial results.

    Returns
    -------
    list[DuplicateGroup]
        Sorted by ``wasted_bytes`` descending (highest-impact groups first).
        Empty list if no duplicates exist or the scan was cancelled early.
    """
    # -- Phase 1: bucket by size --------------------------------------------
    size_buckets: dict[int, list[str]] = {}

    for record in scanner.iter_files(cancel=cancel):
        if record.size_bytes < min_size_bytes:
            continue
        size_buckets.setdefault(record.size_bytes, []).append(record.path)

    # -- Phase 2: hash only size-collision candidates ----------------------
    groups: list[DuplicateGroup] = []

    for size, candidates in size_buckets.items():
        if cancel is not None and cancel.is_set():
            break
        if len(candidates) < 2:
            continue  # impossible duplicate â€” no hash needed

        hash_buckets: dict[str, list[str]] = {}
        for path_str in candidates:
            if cancel is not None and cancel.is_set():
                break
            digest = hash_file(Path(path_str))
            if digest is None:
                continue  # unreadable â€” skip safely
            hash_buckets.setdefault(digest, []).append(path_str)

        for digest, dup_paths in hash_buckets.items():
            if len(dup_paths) >= 2:
                groups.append(
                    DuplicateGroup(sha256=digest, size_bytes=size, paths=dup_paths)
                )

    groups.sort(key=lambda g: g.wasted_bytes, reverse=True)
    return groups
