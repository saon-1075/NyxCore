"""Pydantic schemas for the /scheduler endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.scheduler.models import JobStatus, RunStatus, ScheduleType, TaskType


# ---------------------------------------------------------------------------
# Nested config models
# ---------------------------------------------------------------------------
class ScheduleConfig(BaseModel):
    """Flexible config block â€” required fields depend on schedule_type.

    Validated in the service layer (which has access to schedule_type).
    Using a single model avoids a discriminated-union chain while still
    giving structured field names and basic bounds checking.
    """

    # interval
    hours: Optional[int] = Field(None, ge=0, description="Hours between runs")
    minutes: Optional[int] = Field(None, ge=0, description="Minutes between runs")
    seconds: Optional[int] = Field(None, ge=0, description="Seconds between runs (testing)")
    # cron
    expression: Optional[str] = Field(None, description="5-field cron expression, e.g. '0 2 * * *'")
    # daily / weekly
    hour: Optional[int] = Field(None, ge=0, le=23, description="Hour of day (0-23)")
    minute: Optional[int] = Field(None, ge=0, le=59, description="Minute of hour (0-59)")
    # weekly
    day_of_week: Optional[str] = Field(
        None,
        description="Day abbreviation: mon/tue/wed/thu/fri/sat/sun",
        pattern=r"^(mon|tue|wed|thu|fri|sat|sun)$",
    )

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.model_dump().items() if v is not None}


class TaskConfig(BaseModel):
    """Unified task parameters for all task types.

    All scan-related fields are optional; the task_runner picks only the
    fields relevant to the chosen task_type.
    """

    root: Optional[str] = Field(None, max_length=4096, description="Absolute path to scan (scan / duplicate_scan)")

    # common to scan task types
    skip_hidden: bool = Field(False, description="Skip dotfiles / dot-dirs")
    use_default_protected_paths: bool = Field(True, description="Apply OS denylist")
    extra_protected_paths: list[str] = Field(default_factory=list)

    # scan-specific
    classify: bool = Field(True, description="Run classifier (scan only)")
    max_depth: Optional[int] = Field(None, ge=0, description="Max recursion depth (scan only)")

    # duplicate_scan-specific
    min_size_bytes: int = Field(1, ge=0, description="Min file size (duplicate_scan only)")

    # threshold_check-specific
    paths: list[str] = Field(
        default_factory=list,
        description="Filesystem paths to monitor (threshold_check only)",
    )
    threshold_pct: float = Field(
        80.0, ge=1.0, le=99.9,
        description="Alert when usage % reaches this value (threshold_check only)",
    )

    @field_validator("root")
    @classmethod
    def _root_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("root must not be blank")
        return v

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------
class ScheduledJobCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="Human-readable label")
    task_type: TaskType
    schedule_type: ScheduleType
    schedule_config: ScheduleConfig
    task_config: TaskConfig

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Nightly home scan",
                    "task_type": "scan",
                    "schedule_type": "daily",
                    "schedule_config": {"hour": 2, "minute": 0},
                    "task_config": {"root": "C:\\Users\\user"},
                },
                {
                    "name": "Weekly duplicate check",
                    "task_type": "duplicate_scan",
                    "schedule_type": "weekly",
                    "schedule_config": {"day_of_week": "sun", "hour": 3},
                    "task_config": {"root": "C:\\Users\\user\\Documents"},
                },
                {
                    "name": "Every 6 hours scan",
                    "task_type": "scan",
                    "schedule_type": "interval",
                    "schedule_config": {"hours": 6},
                    "task_config": {"root": "C:\\Temp"},
                },
            ]
        }
    }


class PauseRequest(BaseModel):
    """Body for PATCH /scheduler/jobs/{job_id}/pause."""
    paused: bool = Field(..., description="True to pause; False to resume")


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------
class RunHistoryResponse(BaseModel):
    id: str
    job_id: str
    triggered_by: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    status: RunStatus
    error: Optional[str] = None


class ScheduledJobResponse(BaseModel):
    id: str
    name: str
    task_type: TaskType
    schedule_type: ScheduleType
    schedule_config: dict[str, Any]
    task_config: dict[str, Any]
    status: JobStatus
    created_at: datetime
    next_run: Optional[datetime] = None
    last_run: Optional[datetime] = None
    recent_runs: list[RunHistoryResponse] = Field(default_factory=list)


class ScheduledJobListResponse(BaseModel):
    jobs: list[ScheduledJobResponse]
    total: int


class TriggerResponse(BaseModel):
    message: str
    job_id: str
