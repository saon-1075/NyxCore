"""Quarantine service: vault-backed file isolation with restore + purge."""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Optional, Union

from app.classifier import Classification

from .errors import (
    AlreadyQuarantined,
    ChecksumMismatch,
    ItemNotFound,
    ProtectedPath,
    PurgeConfirmationRequired,
    QuarantineError,
    TargetExists,
)
from .models import QuarantineItem, QuarantineStatus
from .safety import is_protected

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS quarantine_items (
    id TEXT PRIMARY KEY,
    original_path TEXT NOT NULL,
    original_size_bytes INTEGER NOT NULL,
    original_mtime TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    vault_path TEXT NOT NULL,
    quarantined_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    risk_score INTEGER,
    category TEXT,
    status TEXT NOT NULL DEFAULT 'held',
    restored_at TEXT,
    restored_to TEXT,
    purged_at TEXT,
    purge_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_quarantine_status ON quarantine_items(status);
CREATE INDEX IF NOT EXISTS idx_quarantine_sha256 ON quarantine_items(sha256);
CREATE UNIQUE INDEX IF NOT EXISTS idx_quarantine_active_path
    ON quarantine_items(original_path) WHERE status = 'held';
"""


class QuarantineService:
    """File quarantine with SQLite manifest.

    Lifecycle of a quarantine action:

    1. Validate: source exists, is a regular file, not a symlink, not under
       a protected path, and not already actively quarantined.
    2. Hash the source (streaming SHA-256).
    3. Copy source -> vault blob; verify hash.
    4. INSERT manifest row in a transaction.
    5. Delete the source.

    If anything before step 4 fails, the partial vault blob is removed.
    A failure at step 5 leaves the manifest correct and logs a warning;
    the caller can retry the source delete manually.
    """

    def __init__(
        self,
        vault_dir: PathLike,
        *,
        extra_protected_paths: Iterable[Path] = (),
    ) -> None:
        self.vault_dir = Path(vault_dir).expanduser().resolve()
        self.blobs_dir = self.vault_dir / "blobs"
        self.db_path = self.vault_dir / "manifest.db"
        self._extra_protected: tuple[Path, ...] = tuple(extra_protected_paths)
        self._init_storage()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def quarantine(
        self,
        path: PathLike,
        *,
        reason: str = "manual",
        classification: Optional[Classification] = None,
    ) -> QuarantineItem:
        source = Path(path).expanduser()
        if source.is_symlink():
            raise QuarantineError(f"refusing to quarantine a symlink: {source}")
        try:
            source = source.resolve(strict=True)
        except OSError as exc:
            raise QuarantineError(f"cannot access source: {exc}") from exc
        if not source.is_file():
            raise QuarantineError(f"not a regular file: {source}")
        if is_protected(source, extra=self._extra_protected):
            raise ProtectedPath(
                f"refusing to quarantine protected path: {source}"
            )

        # Active-duplicate check (cheap pre-flight; the unique partial index
        # is the authoritative guarantee).
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM quarantine_items "
                "WHERE original_path = ? AND status = 'held'",
                (str(source),),
            ).fetchone()
        if row is not None:
            raise AlreadyQuarantined(
                f"already quarantined as {row['id']}: {source}"
            )

        item_id = str(uuid.uuid4())
        now = datetime.now(tz=timezone.utc)
        # Always store POSIX-form so a manifest written on one OS round-trips
        # cleanly on another. ``_vault_blob_path`` reverses this on read.
        rel_blob = f"{now:%Y}/{now:%m}/{item_id}"
        vault_target = self._vault_blob_path(rel_blob)
        vault_target.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Single-pass hash-and-copy: open the source ONCE so we can't be
            # raced between hashing and copying. On POSIX we add O_NOFOLLOW
            # so a symlink created at the leaf between resolve() and now is
            # rejected rather than silently followed.
            source_hash = _hash_and_copy(source, vault_target)
            # Re-read the vault blob to catch storage-level corruption that
            # the in-memory hash wouldn't detect.
            if _sha256_stream(vault_target) != source_hash:
                raise ChecksumMismatch(f"hash mismatch after copy for {source}")
        except Exception:
            vault_target.unlink(missing_ok=True)
            raise

        stat = source.stat()
        item = QuarantineItem(
            id=item_id,
            original_path=str(source),
            original_size_bytes=stat.st_size,
            original_mtime=datetime.fromtimestamp(
                stat.st_mtime, tz=timezone.utc
            ).isoformat(),
            sha256=source_hash,
            vault_path=str(rel_blob),
            quarantined_at=now.isoformat(),
            reason=reason,
            risk_score=classification.risk_score if classification else None,
            category=classification.category.value if classification else None,
            status=QuarantineStatus.HELD,
        )

        try:
            with self._connect() as conn:
                self._insert(conn, item)
        except sqlite3.IntegrityError as exc:
            # Lost a race against a concurrent quarantine of the same path.
            vault_target.unlink(missing_ok=True)
            raise AlreadyQuarantined(str(exc)) from exc
        except Exception:
            vault_target.unlink(missing_ok=True)
            raise

        # Manifest committed â€” now remove the original. A failure here is
        # logged but not fatal: the file is safely in the vault either way.
        try:
            source.unlink()
        except OSError as exc:
            logger.warning(
                "vaulted but could not delete original %s: %s", source, exc
            )

        logger.info("quarantined %s -> %s (%s)", source, item_id, reason)
        return item

    def list(
        self,
        *,
        status: Optional[QuarantineStatus] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[QuarantineItem]:
        """Return manifest rows, newest first. Paginated to keep response
        sizes bounded â€” a vault with 100k entries should never return them
        all at once."""
        if limit < 1:
            raise ValueError("limit must be >= 1")
        if offset < 0:
            raise ValueError("offset must be >= 0")
        with self._connect() as conn:
            if status is None:
                rows = conn.execute(
                    "SELECT * FROM quarantine_items "
                    "ORDER BY quarantined_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM quarantine_items WHERE status = ? "
                    "ORDER BY quarantined_at DESC LIMIT ? OFFSET ?",
                    (status.value, limit, offset),
                ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def get(self, item_id: str) -> QuarantineItem:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM quarantine_items WHERE id = ?", (item_id,)
            ).fetchone()
        if row is None:
            raise ItemNotFound(f"quarantine item {item_id} not found")
        return self._row_to_item(row)

    def restore(
        self, item_id: str, *, target: Optional[PathLike] = None
    ) -> Path:
        item = self.get(item_id)
        if item.status != QuarantineStatus.HELD:
            raise QuarantineError(
                f"cannot restore item in state {item.status.value}"
            )

        target_path = (
            Path(target).expanduser() if target else Path(item.original_path)
        )
        if target_path.exists():
            raise TargetExists(f"restore target already exists: {target_path}")

        vault_blob = self._vault_blob_path(item.vault_path)
        if not vault_blob.exists():
            raise QuarantineError(f"vault blob missing for {item_id}")
        if _sha256_stream(vault_blob) != item.sha256:
            raise ChecksumMismatch(
                f"vault blob corrupted (hash mismatch): {item_id}"
            )

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(vault_blob), str(target_path))
        except OSError as exc:
            target_path.unlink(missing_ok=True)
            raise QuarantineError(f"cannot write restore target: {exc}") from exc

        if _sha256_stream(target_path) != item.sha256:
            target_path.unlink(missing_ok=True)
            raise ChecksumMismatch(
                f"hash mismatch after restore: {item_id}"
            )

        # Reapply the original mtime â€” copy2 from the vault blob preserves
        # the *vault*'s mtime, which is when we wrote the blob, not the
        # original mtime. Manifest is the source of truth.
        try:
            original_dt = datetime.fromisoformat(item.original_mtime)
            os.utime(
                target_path,
                (original_dt.timestamp(), original_dt.timestamp()),
            )
        except (ValueError, OSError) as exc:
            logger.warning("could not restore mtime on %s: %s", target_path, exc)

        now = datetime.now(tz=timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE quarantine_items "
                "SET status='restored', restored_at=?, restored_to=? "
                "WHERE id=?",
                (now, str(target_path), item_id),
            )
        vault_blob.unlink(missing_ok=True)
        logger.info("restored %s -> %s", item_id, target_path)
        return target_path

    def purge(
        self,
        item_id: str,
        *,
        confirm_token: str,
        reason: str = "user_purge",
    ) -> None:
        """Permanently delete the vault blob.

        ``confirm_token`` must equal ``item_id`` â€” a deliberate friction
        so a misclick can't destroy data. The manifest row is kept with
        ``status='purged'`` for audit history.
        """
        if confirm_token != item_id:
            raise PurgeConfirmationRequired(
                "confirm_token must equal item_id"
            )
        item = self.get(item_id)
        if item.status == QuarantineStatus.PURGED:
            return  # idempotent

        vault_blob = self._vault_blob_path(item.vault_path)
        vault_blob.unlink(missing_ok=True)

        now = datetime.now(tz=timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE quarantine_items "
                "SET status='purged', purged_at=?, purge_reason=? "
                "WHERE id=?",
                (now, reason, item_id),
            )
        logger.info("purged %s (reason=%s)", item_id, reason)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _init_storage(self) -> None:
        self.vault_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.blobs_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _insert(
        self, conn: sqlite3.Connection, item: QuarantineItem
    ) -> None:
        conn.execute(
            """INSERT INTO quarantine_items
            (id, original_path, original_size_bytes, original_mtime, sha256,
             vault_path, quarantined_at, reason, risk_score, category, status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item.id, item.original_path, item.original_size_bytes,
                item.original_mtime, item.sha256, item.vault_path,
                item.quarantined_at, item.reason, item.risk_score,
                item.category, item.status.value,
            ),
        )

    def _vault_blob_path(self, vault_path: str) -> Path:
        """Convert a stored (POSIX-form) vault_path back to a host Path.

        We always *store* with forward slashes; reading needs to tolerate
        either form so older manifests written with the host separator
        still resolve correctly.
        """
        normalised = vault_path.replace("\\", "/").lstrip("/")
        if not normalised:
            raise QuarantineError("empty vault_path")
        return self.blobs_dir.joinpath(*normalised.split("/"))

    def _row_to_item(self, row: sqlite3.Row) -> QuarantineItem:
        return QuarantineItem(
            id=row["id"],
            original_path=row["original_path"],
            original_size_bytes=row["original_size_bytes"],
            original_mtime=row["original_mtime"],
            sha256=row["sha256"],
            vault_path=row["vault_path"],
            quarantined_at=row["quarantined_at"],
            reason=row["reason"],
            risk_score=row["risk_score"],
            category=row["category"],
            status=QuarantineStatus(row["status"]),
            restored_at=row["restored_at"],
            restored_to=row["restored_to"],
            purged_at=row["purged_at"],
            purge_reason=row["purge_reason"],
        )


def _sha256_stream(path: Path, chunk: int = 64 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _hash_and_copy(source: Path, dest: Path, chunk: int = 64 * 1024) -> str:
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    h = hashlib.sha256()
    src_fd = os.open(str(source), flags)
    with os.fdopen(src_fd, "rb", closefd=True) as src_f, open(dest, "wb") as dst_f:
        while True:
            block = src_f.read(chunk)
            if not block:
                break
            h.update(block)
            dst_f.write(block)
    return h.hexdigest()
