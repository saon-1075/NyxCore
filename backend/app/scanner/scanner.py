"""
File Scanner Module - SmartClean MCP
=====================================

Recursively walks a directory tree and produces structured metadata for
every accessible regular file.

Design goals
------------
* Safety first: never raises on permission / OS errors mid-walk;
  inaccessible entries are reported via ``on_error`` (defaults to logger)
  and skipped.
* Memory efficient: walks via a generator, so a million-file scan does
  not load a million records into memory at once.
* Iterative: uses an explicit stack instead of recursion, so deep trees
  (e.g. ``node_modules``) cannot blow Python's recursion limit.
* Symlink-safe: does not follow symlinks by default (avoids cycles and
  scanning outside the requested root).
* Cancellable: ``iter_files(cancel=...)`` accepts a ``threading.Event`` so
  long scans can be stopped promptly from the UI thread.
* Observable: per-scan counters live on ``FileScanner.last_stats`` and the
  caller can register ``on_error`` for real visibility into skipped paths.
* Extensible: ``FileMetadata`` is a frozen dataclass; new fields (hash,
  mime type, classification) can be added later without breaking callers.

This module performs read-only operations only. Quarantine, deletion,
and remediation belong in separate modules.

Implementation note
-------------------
The public API speaks :mod:`pathlib`, but the inner loop uses
:func:`os.scandir`. ``DirEntry`` lets us read type info without an extra
syscall per file - measurably 5-10x faster on cold caches than
``Path.iterdir()`` + ``Path.stat()``.
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Optional, Union

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]
RootSpec = Union[PathLike, Iterable[PathLike]]

#: Error sink. Called with (operation, path, exception). Default logs at WARNING.
ErrorHandler = Callable[[str, Path, BaseException], None]


def _default_error_handler(op: str, path: Path, exc: BaseException) -> None:
    logger.warning("scanner: %s failed on %s: %s", op, path, exc)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FileMetadata:
    """
    Immutable snapshot of a single file's metadata.

    Frozen because once the scanner emits a record, callers should treat it
    as read-only. New fields can be appended later (e.g. ``sha256``,
    ``mime_type``, ``risk_score``) without breaking existing consumers.

    Attributes
    ----------
    path:
        Absolute path as a string (JSON-friendly).
    size_bytes:
        ``stat.st_size`` - logical size. Sparse files report their full
        logical extent here; on-disk usage may be smaller.
    last_modified:
        ISO-8601 UTC timestamp of the file's mtime.
    extension:
        Lowercased suffix including the leading dot (e.g. ``".pdf"``).
        Empty string if the file has no extension. Cheap to compute and
        the basis for the future classification stage.
    """

    path: str
    size_bytes: int
    last_modified: str
    extension: str = ""

    def to_dict(self) -> dict:
        """Return a plain dict - handy for JSON serialization / API layers."""
        return asdict(self)


@dataclass
class ScanStats:
    """
    Mutable counters tracked over the lifetime of a single scan.

    Exposed via :attr:`FileScanner.last_stats` after a scan completes (or is
    cancelled). Reading mid-scan is safe but the values are obviously not
    final.
    """

    files_yielded: int = 0
    dirs_visited: int = 0
    dirs_skipped_protected: int = 0
    bytes_seen: int = 0
    errors: int = 0
    cancelled: bool = False
    started_at: datetime = field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    finished_at: Optional[datetime] = None

    @property
    def duration_seconds(self) -> float:
        end = self.finished_at or datetime.now(tz=timezone.utc)
        return (end - self.started_at).total_seconds()


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------
class FileScanner:
    """
    Recursively scan a directory (or set of directories) and yield
    :class:`FileMetadata` records.

    Parameters
    ----------
    root:
        Directory to scan. May be a single path or an iterable of paths;
        when multiple roots are passed they share one cycle-detection set,
        so the same inode reached from two roots is yielded once.
    follow_symlinks:
        If False (default), symlinks are skipped. This prevents infinite
        loops and accidental scanning outside ``root``.
    skip_hidden:
        If True, dotfiles / dot-directories are skipped (POSIX-style;
        Windows hidden-attribute detection is out of scope).
    max_depth:
        Maximum directory depth from each root, inclusive. ``None`` means
        unlimited. ``max_depth=0`` lists files in the root itself but does
        not descend into subdirectories.
    protected_paths:
        Absolute paths the walker must not enter. Resolved once at
        construction so later lexical comparisons are correct even if the
        caller passed paths with ``~`` or symlinks. See
        :func:`safety.default_protected_paths`.
    on_error:
        Callable invoked on every recoverable error (permission denied,
        bad stat, etc.). Default sinks to the standard logger; the
        desktop agent can swap in a callback that surfaces errors in the UI.

    Raises
    ------
    FileNotFoundError
        If a *single* root is passed and it does not exist. When multiple
        roots are passed, missing roots are reported via ``on_error`` and
        scanning continues with the survivors; only an entirely empty set
        of openable roots raises (lazily, when iteration starts).
    NotADirectoryError
        Same policy as above for non-directory roots.
    """

    def __init__(
        self,
        root: RootSpec,
        follow_symlinks: bool = False,
        skip_hidden: bool = False,
        max_depth: Optional[int] = None,
        protected_paths: Optional[Iterable[PathLike]] = None,
        on_error: Optional[ErrorHandler] = None,
    ) -> None:
        self._roots: list[Path] = self._normalise_roots(root)
        self.follow_symlinks = follow_symlinks
        self.skip_hidden = skip_hidden
        self.max_depth = max_depth
        self.on_error: ErrorHandler = on_error or _default_error_handler

        # Resolve protected paths once so later lexical comparisons are
        # correct regardless of how the caller spelled them.
        self._protected: tuple[Path, ...] = self._resolve_protected(
            protected_paths or ()
        )

        # Validate single-root case eagerly to preserve back-compat with
        # callers that catch FileNotFoundError / NotADirectoryError in
        # the constructor. Multi-root case validates lazily during iteration.
        if len(self._roots) == 1:
            r = self._roots[0].expanduser()
            if not r.exists():
                raise FileNotFoundError(f"Scan root does not exist: {r}")
            if not r.is_dir():
                raise NotADirectoryError(f"Scan root is not a directory: {r}")

        self.last_stats: Optional[ScanStats] = None

    # -- public API --------------------------------------------------------
    @property
    def root(self) -> Path:
        """The first scan root (back-compat shim for the single-root API)."""
        return self._roots[0].expanduser().resolve()

    def iter_files(
        self,
        cancel: Optional[threading.Event] = None,
    ) -> Iterator[FileMetadata]:
        """
        Yield :class:`FileMetadata` for every accessible regular file.

        Parameters
        ----------
        cancel:
            Optional :class:`threading.Event`. When set, iteration stops
            at the next safe point (between entries / between directories).
        """
        stats = ScanStats()
        self.last_stats = stats
        visited: set[tuple[int, int]] = set()
        opened_any = False

        try:
            for raw_root in self._roots:
                if cancel is not None and cancel.is_set():
                    stats.cancelled = True
                    break
                resolved = self._open_root(raw_root, stats)
                if resolved is None:
                    continue
                opened_any = True
                yield from self._walk_iterative(resolved, visited, stats, cancel)
                if stats.cancelled:
                    break
        finally:
            stats.finished_at = datetime.now(tz=timezone.utc)

        if not opened_any and len(self._roots) > 1:
            raise FileNotFoundError(
                f"none of the {len(self._roots)} provided roots could be opened"
            )

    def scan(self) -> List[FileMetadata]:
        """Materialize the entire walk into a list. Use for small trees only."""
        return list(self.iter_files())

    # -- internals ---------------------------------------------------------
    @staticmethod
    def _normalise_roots(root: RootSpec) -> list[Path]:
        if isinstance(root, (str, Path)):
            return [Path(root)]
        return [Path(r) for r in root]

    def _resolve_protected(self, paths: Iterable[PathLike]) -> tuple[Path, ...]:
        resolved: list[Path] = []
        for p in paths:
            try:
                resolved.append(Path(p).expanduser().resolve(strict=True))
            except OSError as exc:
                # Missing protected path is fine - just skip it.
                logger.debug("protected path %s skipped: %s", p, exc)
        return tuple(resolved)

    def _open_root(self, raw: Path, stats: ScanStats) -> Optional[Path]:
        try:
            expanded = raw.expanduser()
            resolved = expanded.resolve(strict=True)
        except OSError as exc:
            stats.errors += 1
            self.on_error("open root", raw, exc)
            return None

        # Resolving a symlinked root would silently dereference it, which
        # contradicts the follow_symlinks=False contract.
        if not self.follow_symlinks and expanded.is_symlink():
            stats.errors += 1
            self.on_error(
                "open root",
                raw,
                ValueError("root is a symlink and follow_symlinks=False"),
            )
            return None

        if not resolved.is_dir():
            stats.errors += 1
            self.on_error(
                "open root", resolved, NotADirectoryError(str(resolved))
            )
            return None

        return resolved

    def _walk_iterative(
        self,
        root: Path,
        visited: set[tuple[int, int]],
        stats: ScanStats,
        cancel: Optional[threading.Event],
    ) -> Iterator[FileMetadata]:
        """
        Iterative depth-first walk using an explicit stack.

        Avoids Python's recursion limit on deep trees. We pop directories,
        process their entries, and push subdirectories in reversed lexical
        order so popping yields stable depth-first order.
        """
        stack: list[tuple[Path, int]] = [(root, 0)]

        while stack:
            if cancel is not None and cancel.is_set():
                stats.cancelled = True
                return

            directory, depth = stack.pop()

            if self._is_protected(directory):
                stats.dirs_skipped_protected += 1
                continue

            # Cycle/loop guard via (st_dev, st_ino).
            try:
                st = directory.stat()
            except OSError as exc:
                stats.errors += 1
                self.on_error("stat dir", directory, exc)
                continue

            key = (st.st_dev, st.st_ino)
            if key in visited:
                continue
            visited.add(key)
            stats.dirs_visited += 1

            descend = self.max_depth is None or depth < self.max_depth
            yield from self._iter_directory(
                directory, depth, stats, cancel,
                descend=descend, push_stack=stack,
            )

    def _iter_directory(
        self,
        directory: Path,
        depth: int,
        stats: ScanStats,
        cancel: Optional[threading.Event],
        *,
        descend: bool,
        push_stack: list[tuple[Path, int]],
    ) -> Iterator[FileMetadata]:
        """
        Iterate one directory's entries.

        Yields :class:`FileMetadata` for regular files; appends subdirectory
        frames onto ``push_stack`` in reversed lexical order.
        """
        try:
            scandir_cm = os.scandir(directory)
        except OSError as exc:
            stats.errors += 1
            self.on_error("list dir", directory, exc)
            return

        subdirs: list[tuple[Path, int]] = []
        try:
            with scandir_cm as iterator:
                for entry in iterator:
                    if cancel is not None and cancel.is_set():
                        stats.cancelled = True
                        return
                    record = self._classify_entry(
                        entry, depth, stats, subdirs, descend=descend,
                    )
                    if record is not None:
                        stats.files_yielded += 1
                        stats.bytes_seen += record.size_bytes
                        yield record
        except OSError as exc:
            # Defensive: a mid-iteration failure (e.g. dir vanishing) should
            # not kill the entire walk.
            stats.errors += 1
            self.on_error("iter dir", directory, exc)

        if descend and subdirs:
            subdirs.sort(key=lambda t: t[0].name, reverse=True)
            push_stack.extend(subdirs)

    def _classify_entry(
        self,
        entry: "os.DirEntry[str]",
        depth: int,
        stats: ScanStats,
        subdirs: list[tuple[Path, int]],
        *,
        descend: bool,
    ) -> Optional[FileMetadata]:
        """
        Decide what to do with one DirEntry.

        Returns a :class:`FileMetadata` if the entry is a regular file we
        want to yield; otherwise returns None and (for directories) appends
        a new stack frame to ``subdirs``.
        """
        name = entry.name
        if self.skip_hidden and name.startswith("."):
            return None

        path: Optional[Path] = None  # construct lazily

        try:
            is_symlink = entry.is_symlink()
        except OSError as exc:
            stats.errors += 1
            self.on_error("symlink check", Path(entry.path), exc)
            return None

        if is_symlink and not self.follow_symlinks:
            return None

        try:
            is_dir = entry.is_dir(follow_symlinks=self.follow_symlinks)
        except OSError as exc:
            stats.errors += 1
            self.on_error("type check", Path(entry.path), exc)
            return None

        if is_dir:
            if descend:
                if path is None:
                    path = Path(entry.path)
                subdirs.append((path, depth + 1))
            return None

        try:
            is_file = entry.is_file(follow_symlinks=self.follow_symlinks)
        except OSError:
            is_file = False
        if not is_file:
            return None  # sockets, fifos, devices

        try:
            stat_result = entry.stat(follow_symlinks=self.follow_symlinks)
        except OSError as exc:
            stats.errors += 1
            self.on_error("stat file", Path(entry.path), exc)
            return None

        try:
            modified_iso = datetime.fromtimestamp(
                stat_result.st_mtime, tz=timezone.utc
            ).isoformat()
        except (OverflowError, OSError, ValueError):
            # Some filesystems report bogus mtimes; epoch is a safe fallback.
            modified_iso = datetime.fromtimestamp(0, tz=timezone.utc).isoformat()

        if path is None:
            path = Path(entry.path)

        return FileMetadata(
            path=str(path),
            size_bytes=stat_result.st_size,
            last_modified=modified_iso,
            extension=path.suffix.lower(),
        )

    def _is_protected(self, path: Path) -> bool:
        for p in self._protected:
            if path == p or path.is_relative_to(p):
                return True
        return False


# ---------------------------------------------------------------------------
# Functional shortcuts
# ---------------------------------------------------------------------------
def scan_directory(root: PathLike, **kwargs) -> List[FileMetadata]:
    """One-shot helper: ``scan_directory("/some/path")`` -> list of records."""
    return FileScanner(root, **kwargs).scan()


def scan_directories(roots: Iterable[PathLike], **kwargs) -> List[FileMetadata]:
    """
    One-shot helper for multiple roots with a shared cycle-detection set.

    Useful for the future scan-session endpoint which receives a list of
    root paths from the cloud backend.
    """
    return FileScanner(list(roots), **kwargs).scan()
