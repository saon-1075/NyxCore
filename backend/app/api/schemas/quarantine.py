"""Schemas for the /quarantine endpoints."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------
class QuarantineCreateRequest(BaseModel):
    path: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Absolute path of the file to quarantine",
    )
    reason: str = Field(
        "manual",
        max_length=128,
        description="Why this file is being quarantined "
        "('manual', 'suspicious', a rule_id, ...)",
    )

    @field_validator("path")
    @classmethod
    def _path_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("path must not be blank")
        return v


class QuarantineRestoreRequest(BaseModel):
    target: Optional[str] = Field(
        None,
        max_length=4096,
        description="Optional alternative restore path. "
        "If omitted, the original path is used.",
    )


class QuarantinePurgeRequest(BaseModel):
    confirm_token: str = Field(
        ...,
        description="Must equal the item id â€” deliberate friction so a "
        "misclick can't destroy vault contents.",
    )
    reason: str = Field("user_purge", max_length=128)


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------
class QuarantineItemResponse(BaseModel):
    id: str
    original_path: str
    original_size_bytes: int
    original_mtime: str
    sha256: str
    vault_path: str
    quarantined_at: str
    reason: str
    risk_score: Optional[int] = None
    category: Optional[str] = None
    status: str
    restored_at: Optional[str] = None
    restored_to: Optional[str] = None
    purged_at: Optional[str] = None
    purge_reason: Optional[str] = None


class QuarantineListResponse(BaseModel):
    items: list[QuarantineItemResponse]
    limit: int
    offset: int
