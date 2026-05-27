"""Schemas for the /scan endpoints."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class ScanStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------
class ScanOptions(BaseModel):
    """Tunable knobs for a scan request â€” all optional with safe defaults."""

    classify: bool = Field(True, description="Run the classifier on every file")
    skip_hidden: bool = Field(False, description="Skip dotfiles / dot-dirs")
    max_depth: Optional[int] = Field(
        None, ge=0, description="Cap recursion depth; null = unlimited"
    )
    use_default_protected_paths: bool = Field(
        True,
        description="Apply the OS-aware system-path denylist from app.scanner.safety",
    )
    extra_protected_paths: list[str] = Field(
        default_factory=list,
        description="Additional absolute paths the scanner must not enter",
    )


class ScanCreateRequest(BaseModel):
    root: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Absolute path to scan",
    )
    options: ScanOptions = Field(default_factory=ScanOptions)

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
class ReasonView(BaseModel):
    rule_id: str
    weight: int
    message: str
    category_hint: Optional[str] = None


class ClassificationView(BaseModel):
    category: str
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: str
    storage_factor: float = Field(..., ge=0.0, le=1.0)
    reasons: list[ReasonView] = Field(default_factory=list)


class FileFinding(BaseModel):
    path: str
    size_bytes: int
    extension: str
    last_modified: str
    classification: Optional[ClassificationView] = None


class ScanSummary(BaseModel):
    files_yielded: int
    bytes_seen: int
    dirs_visited: int
    dirs_skipped_protected: int
    errors: int
    duration_seconds: float
    by_category: dict[str, int] = Field(default_factory=dict)
    by_risk_level: dict[str, int] = Field(default_factory=dict)


class ScanJobResponse(BaseModel):
    id: str
    status: ScanStatus
    root: str
    options: ScanOptions
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    # Live progress counters â€” updated in-place while the scan is running.
    files_scanned: int = 0
    bytes_scanned: int = 0
    current_path: str = ""
    summary: Optional[ScanSummary] = None
    top_findings: list[FileFinding] = Field(default_factory=list)
    findings_truncated: bool = Field(
        False,
        description=(
            "True if the full result set was larger than the response cap. "
            "A future paginated endpoint will serve the rest."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "5b1c8a3e-2b9f-4f0c-9a3a-7b6f6f6f6f6f",
                "status": "completed",
                "root": "D:\\Work\\disk cleaner",
                "options": {
                    "classify": True,
                    "skip_hidden": False,
                    "max_depth": None,
                    "use_default_protected_paths": True,
                    "extra_protected_paths": [],
                },
                "created_at": "2026-04-29T10:15:00+00:00",
                "started_at": "2026-04-29T10:15:00+00:00",
                "completed_at": "2026-04-29T10:15:01+00:00",
                "summary": {
                    "files_yielded": 17,
                    "bytes_seen": 67128,
                    "dirs_visited": 11,
                    "dirs_skipped_protected": 0,
                    "errors": 0,
                    "duration_seconds": 0.04,
                    "by_category": {"user": 7, "temp": 5, "unknown": 5},
                    "by_risk_level": {"low": 17},
                },
                "top_findings": [],
                "findings_truncated": False,
            }
        }
    }
