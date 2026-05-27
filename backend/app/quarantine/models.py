"""Quarantine data models â€” frozen dataclasses + str enum for JSON friendliness."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Optional


class QuarantineStatus(str, Enum):
    HELD = "held"
    RESTORED = "restored"
    PURGED = "purged"


@dataclass(frozen=True)
class QuarantineItem:
    """One quarantined file's manifest entry.

    Frozen â€” once written to the manifest, callers shouldn't mutate.
    Mutations go through service methods that update both the row and
    (where applicable) the vault blob.
    """

    id: str
    original_path: str
    original_size_bytes: int
    original_mtime: str          # ISO 8601 UTC
    sha256: str                  # hex digest of the original content
    vault_path: str              # blob path *relative to* vault.blobs_dir
    quarantined_at: str          # ISO 8601 UTC
    reason: str                  # 'manual' | 'suspicious' | rule_id | ...
    risk_score: Optional[int] = None
    category: Optional[str] = None
    status: QuarantineStatus = QuarantineStatus.HELD
    restored_at: Optional[str] = None
    restored_to: Optional[str] = None
    purged_at: Optional[str] = None
    purge_reason: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d
