"""
Job manager â€” async business-logic CRUD layer over JobStore.

SchedulerService calls these methods directly (no asyncio.to_thread needed
since the store is now backed by asyncpg).
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.scheduler.models import (
    JobStatus,
    RunRecord,
    RunStatus,
    ScheduledJob,
    ScheduleType,
    TaskType,
)
from app.scheduler.store import JobStore

logger = logging.getLogger(__name__)


class JobManager:
    """Async business logic for job and run CRUD."""

    def __init__(self, store: JobStore) -> None:
        self._store = store

    # -- job CRUD -----------------------------------------------------------
    async def create_job(
        self,
        name: str,
        task_type: TaskType,
        schedule_type: ScheduleType,
        schedule_config: dict[str, Any],
        task_config: dict[str, Any],
    ) -> ScheduledJob:
        job = ScheduledJob(
            id=str(uuid.uuid4()),
            name=name.strip(),
            task_type=task_type,
            schedule_type=schedule_type,
            schedule_config=schedule_config,
            task_config=task_config,
            status=JobStatus.ACTIVE,
            created_at=datetime.now(tz=timezone.utc),
            next_run=None,
            last_run=None,
        )
        await self._store.insert_job(job)
        logger.info("job %s created name=%r type=%s", job.id, job.name, task_type.value)
        return job

    async def get_job(self, job_id: str) -> ScheduledJob:
        job = await self._store.get_job(job_id)
        if job is None:
            raise _JobNotFound(job_id)
        return job

    async def list_jobs(self) -> list[ScheduledJob]:
        return await self._store.list_jobs()

    async def set_status(self, job_id: str, status: JobStatus) -> ScheduledJob:
        job = await self.get_job(job_id)
        if job.status == status:
            raise _StatusConflict(f"job {job_id} is already {status.value}")
        await self._store.update_status(job_id, status)
        job.status = status
        return job

    async def delete_job(self, job_id: str) -> None:
        deleted = await self._store.delete_job(job_id)
        if not deleted:
            raise _JobNotFound(job_id)
        logger.info("job %s deleted", job_id)

    # -- run history --------------------------------------------------------
    async def start_run(self, job_id: str, triggered_by: str) -> RunRecord:
        run = RunRecord(
            id=str(uuid.uuid4()),
            job_id=job_id,
            triggered_by=triggered_by,
            started_at=datetime.now(tz=timezone.utc),
            finished_at=None,
            status=RunStatus.RUNNING,
            error=None,
        )
        await self._store.insert_run(run)
        await self._store.update_last_run(job_id, run.started_at)
        return run

    async def finish_run(
        self,
        run: RunRecord,
        status: RunStatus,
        error: Optional[str] = None,
    ) -> None:
        finished_at = datetime.now(tz=timezone.utc)
        await self._store.finish_run(run.id, status, error, finished_at)
        run.finished_at = finished_at
        run.status = status
        run.error = error

    async def list_history(self, job_id: str, limit: int = 20) -> list[RunRecord]:
        await self.get_job(job_id)  # validate job exists
        return await self._store.list_runs(job_id, limit)


# ---------------------------------------------------------------------------
# Internal exceptions
# ---------------------------------------------------------------------------
class _JobNotFound(KeyError):
    def __init__(self, job_id: str) -> None:
        super().__init__(job_id)
        self.job_id = job_id


class _StatusConflict(ValueError):
    pass
