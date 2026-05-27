"""Domain models for the scheduler subsystem."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class TaskType(str, Enum):
    SCAN = "scan"
    DUPLICATE_SCAN = "duplicate_scan"
    THRESHOLD_CHECK = "threshold_check"


class ScheduleType(str, Enum):
    INTERVAL = "interval"   # every N hours / minutes / seconds
    CRON = "cron"           # arbitrary 5-field cron expression
    DAILY = "daily"         # every day at HH:MM
    WEEKLY = "weekly"       # once a week on DOW at HH:MM


class JobStatus(str, Enum):
    ACTIVE = "active"       # scheduled and will fire
    PAUSED = "paused"       # registered but won't fire until resumed
    DISABLED = "disabled"   # removed from scheduler, kept in history


class RunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"     # overlap guard fired â€” previous run still active


@dataclass
class ScheduledJob:
    id: str
    name: str
    task_type: TaskType
    schedule_type: ScheduleType
    schedule_config: dict[str, Any]
    task_config: dict[str, Any]
    status: JobStatus
    created_at: datetime
    next_run: Optional[datetime]   # populated from APScheduler, not stored in DB
    last_run: Optional[datetime]   # updated after each run


@dataclass
class RunRecord:
    id: str
    job_id: str
    triggered_by: str              # "scheduler" | "manual"
    started_at: datetime
    finished_at: Optional[datetime]
    status: RunStatus
    error: Optional[str]
