"""Tests for the quarantine service.

Run from inside ``backend/``::

    python -m pytest tests/test_quarantine.py -q
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.quarantine import (
    AlreadyQuarantined,
    ChecksumMismatch,
    ItemNotFound,
    ProtectedPath,
    PurgeConfirmationRequired,
    QuarantineError,
    QuarantineService,
    QuarantineStatus,
    TargetExists,
)


@pytest.fixture
def vault(tmp_path: Path) -> QuarantineService:
    return QuarantineService(tmp_path / "vault")


@pytest.fixture
def victim(tmp_path: Path) -> Path:
    p = tmp_path / "junk.txt"
    p.write_bytes(b"hello quarantine")
    return p


# ---------------------------------------------------------------------------
# Quarantine path
# ---------------------------------------------------------------------------
def test_quarantine_moves_file_to_vault(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim, reason="manual")
    assert item.status == QuarantineStatus.HELD
    assert not victim.exists()
    blob = vault.blobs_dir / item.vault_path
    assert blob.read_bytes() == b"hello quarantine"


def test_quarantine_records_full_metadata(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim, reason="suspicious")
    assert item.original_path == str(victim.resolve())
    assert item.reason == "suspicious"
    assert item.original_size_bytes == 16
    assert len(item.sha256) == 64
    # Manifest persisted across reads.
    again = vault.get(item.id)
    assert again == item


def test_quarantine_dataclass_to_dict_is_json_friendly(
    vault: QuarantineService, victim: Path
) -> None:
    import json

    item = vault.quarantine(victim)
    d = item.to_dict()
    json.dumps(d)
    assert d["status"] == "held"


# ---------------------------------------------------------------------------
# Safety
# ---------------------------------------------------------------------------
def test_double_quarantine_raises(
    vault: QuarantineService, victim: Path
) -> None:
    vault.quarantine(victim)
    # User re-creates the file at the same path (e.g., re-downloaded).
    victim.write_bytes(b"different content")
    with pytest.raises(AlreadyQuarantined):
        vault.quarantine(victim)


def test_quarantine_protected_path_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Force the protected-paths list to include tmp_path so we can
    verify the safety guard fires."""
    from app.quarantine import safety

    monkeypatch.setattr(
        safety, "default_protected_paths", lambda: (tmp_path,)
    )
    vault = QuarantineService(tmp_path / "vault")
    target = tmp_path / "fake_system_file.txt"
    target.write_text("oops")
    with pytest.raises(ProtectedPath):
        vault.quarantine(target)
    # Source must still exist after refusal.
    assert target.exists()


def test_quarantine_symlink_refused(
    vault: QuarantineService, tmp_path: Path
) -> None:
    real = tmp_path / "real.txt"
    real.write_text("hi")
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(real)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported on this platform")
    with pytest.raises(QuarantineError):
        vault.quarantine(link)


def test_quarantine_directory_refused(
    vault: QuarantineService, tmp_path: Path
) -> None:
    d = tmp_path / "adir"
    d.mkdir()
    with pytest.raises(QuarantineError):
        vault.quarantine(d)


def test_quarantine_missing_path_raises(
    vault: QuarantineService, tmp_path: Path
) -> None:
    with pytest.raises(QuarantineError):
        vault.quarantine(tmp_path / "nope.txt")


# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------
def test_restore_returns_file_to_original_path(
    vault: QuarantineService, victim: Path
) -> None:
    original_content = victim.read_bytes()
    item = vault.quarantine(victim)
    assert not victim.exists()

    restored = vault.restore(item.id)
    assert restored == victim.resolve()
    assert victim.read_bytes() == original_content

    after = vault.get(item.id)
    assert after.status == QuarantineStatus.RESTORED
    assert after.restored_to == str(victim.resolve())
    # Vault blob removed after restore.
    assert not (vault.blobs_dir / item.vault_path).exists()


def test_restore_to_alternate_target(
    vault: QuarantineService, victim: Path, tmp_path: Path
) -> None:
    item = vault.quarantine(victim)
    target = tmp_path / "elsewhere" / "renamed.txt"
    restored = vault.restore(item.id, target=target)
    assert restored == target
    assert target.read_bytes() == b"hello quarantine"


def test_restore_target_exists_raises(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    victim.write_text("squatter")  # something now occupies the original path
    with pytest.raises(TargetExists):
        vault.restore(item.id)


def test_restore_unknown_id_raises(vault: QuarantineService) -> None:
    with pytest.raises(ItemNotFound):
        vault.restore("nonexistent")


def test_restore_already_restored_raises(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    vault.restore(item.id)
    with pytest.raises(QuarantineError):
        vault.restore(item.id)


def test_corrupted_vault_blob_detected(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    blob = vault.blobs_dir / item.vault_path
    blob.write_bytes(b"tampered")
    with pytest.raises(ChecksumMismatch):
        vault.restore(item.id)


# ---------------------------------------------------------------------------
# Purge
# ---------------------------------------------------------------------------
def test_purge_requires_correct_token(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    with pytest.raises(PurgeConfirmationRequired):
        vault.purge(item.id, confirm_token="wrong")
    assert (vault.blobs_dir / item.vault_path).exists()


def test_purge_with_correct_token_removes_blob(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    vault.purge(item.id, confirm_token=item.id, reason="test cleanup")

    blob = vault.blobs_dir / item.vault_path
    assert not blob.exists()
    after = vault.get(item.id)
    assert after.status == QuarantineStatus.PURGED
    assert after.purge_reason == "test cleanup"


def test_purge_is_idempotent(
    vault: QuarantineService, victim: Path
) -> None:
    item = vault.quarantine(victim)
    vault.purge(item.id, confirm_token=item.id)
    vault.purge(item.id, confirm_token=item.id)  # second call is a no-op
    assert vault.get(item.id).status == QuarantineStatus.PURGED


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------
def test_list_filters_by_status(
    vault: QuarantineService, tmp_path: Path
) -> None:
    a = tmp_path / "a.txt"
    a.write_text("a")
    b = tmp_path / "b.txt"
    b.write_text("b")
    item_a = vault.quarantine(a)
    vault.quarantine(b)
    vault.purge(item_a.id, confirm_token=item_a.id)

    held = vault.list(status=QuarantineStatus.HELD)
    purged = vault.list(status=QuarantineStatus.PURGED)
    assert len(held) == 1
    assert len(purged) == 1
    # Default (no filter) returns both.
    assert len(vault.list()) == 2


# ---------------------------------------------------------------------------
# Persistence across service instances
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Refactor coverage: pagination, vault-path portability, mtime restore
# ---------------------------------------------------------------------------
def test_list_pagination(vault: QuarantineService, tmp_path: Path) -> None:
    for i in range(5):
        p = tmp_path / f"f{i}.txt"
        p.write_text(str(i))
        vault.quarantine(p)
    page1 = vault.list(limit=2, offset=0)
    page2 = vault.list(limit=2, offset=2)
    assert len(page1) == 2
    assert len(page2) == 2
    assert {i.id for i in page1}.isdisjoint({i.id for i in page2})
