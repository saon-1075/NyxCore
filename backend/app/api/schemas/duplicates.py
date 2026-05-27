"""Pydantic schemas for the /duplicates endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.api.schemas.scans import ScanStatus


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------
class DuplicateScanRequest(BaseModel):
    root: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Absolute path to scan for duplicates",
    )
    min_size_bytes: int = Field(
        1,
        ge=0,
        description=(
            "Minimum file size to consider. Default 1 excludes empty files, "
            "which are trivially equal but not meaningful waste."
        ),
    )
    skip_hidden: bool = Field(False, description="Skip dotfiles and dot-directories")
    use_default_protected_paths: bool = Field(
        True,
        description="Apply the OS-aware system-path denylist from app.scanner.safety",
    )
    extra_protected_paths: list[str] = Field(
        default_factory=list,
        description="Additional absolute paths the scanner must not enter",
    )

    @field_validator("root")
    @classmethod
    def _root_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("root must not be blank")
        return v


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------
class DuplicateGroupResponse(BaseModel):
    sha256: str = Field(..., description="SHA-256 hex digest shared by all paths")
    size_bytes: int = Field(..., description="File size in bytes")
    count: int = Field(..., description="Number of identical copies found")
    wasted_bytes: int = Field(
        ..., description="Bytes recoverable by keeping one copy: size * (count - 1)"
    )
    paths: list[str] = Field(..., description="Absolute paths of all identical copies")


class DuplicateScanSummary(BaseModel):
    total_files_scanned: int
    duplicate_groups: int = Field(..., description="Number of distinct content groups")
    duplicate_files: int = Field(
        ...,
        description=(
            "Total number of redundant copies "
            "(sum of count-1 across all groups)"
        ),
    )
    total_wasted_bytes: int = Field(
        ..., description="Total bytes recoverable if one copy per group is kept"
    )
    duration_seconds: float


class DuplicateScanJobResponse(BaseModel):
    id: str
    status: ScanStatus
    root: str
    min_size_bytes: int
    skip_hidden: bool
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    summary: Optional[DuplicateScanSummary] = None
    groups: list[DuplicateGroupResponse] = Field(default_factory=list)
    groups_truncated: bool = Field(
        False,
        description=(
            "True when the total number of groups exceeded the response cap. "
            "Groups are returned highest-wasted-bytes first so the most "
            "impactful duplicates always appear."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                "status": "completed",
                "root": "C:\\Users\\user\\Documents",
                "min_size_bytes": 1,
                "skip_hidden": False,
                "created_at": "2026-05-01T10:00:00+00:00",
                "started_at": "2026-05-01T10:00:00+00:00",
                "completed_at": "2026-05-01T10:00:02+00:00",
                "summary": {
                    "total_files_scanned": 1000,
                    "duplicate_groups": 3,
                    "duplicate_files": 5,
                    "total_wasted_bytes": 2097152,
                    "duration_seconds": 1.874,
                },
                "groups": [
                    {
                        "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                        "size_bytes": 1048576,
                        "count": 3,
                        "wasted_bytes": 2097152,
                        "paths": [
                            "C:\\Users\\user\\Documents\\report.pdf",
                            "C:\\Users\\user\\Desktop\\report.pdf",
                            "C:\\Users\\user\\Downloads\\report.pdf",
                        ],
                    }
                ],
                "groups_truncated": False,
            }
        }
    }
