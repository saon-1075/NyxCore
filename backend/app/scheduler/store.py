"""
Async PostgreSQL store for scheduled jobs and run history.

All public methods are async and acquire connections from the shared
asyncpg pool.  Call patterns in the service layer change from
``await asyncio.to_thread(store.method, ...)`` to ``await store.method(...)``.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

import asyncpg

from app.scheduler.models import (
    JobStatus,
    RunRecord,
    RunStatus,
    ScheduledJob,
    ScheduleType,
    TaskType,
)

logger = logging.getLogger(__name__)


class JobStore:
    """PostgreSQL persistence for scheduled jobs and run history."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # -- scheduled_jobs CRUD ------------------------------------------------
    async def insert_job(self, job: ScheduledJob) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO scheduled_jobs
                  (id, name, task_type, schedule_type, schedule_config,
                   task_config, status, created_at, last_run)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """,
                job.id,
                job.name,
                job.task_type.value,
                job.schedule_type.value,
                json.dumps(job.schedule_config),
                json.dumps(job.task_config),
                job.status.value,
                job.created_at,
                job.last_run,
            )

    async def get_job(self, job_id: str) -> Optional[ScheduledJob]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM scheduled_jobs WHERE id = $1", job_id
            )
        return _row_to_job(row) if row else None

    async def list_jobs(self) -> list[ScheduledJob]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM scheduled_jobs ORDER BY created_at DESC"
            )
        return [_row_to_job(r) for r in rows]

    async def update_status(self, job_id: str, status: JobStatus) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE scheduled_jobs SET status = $1 WHERE id = $2",
                status.value,
                job_id,
            )

    async def update_last_run(self, job_id: str, ts: datetime) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE scheduled_jobs SET last_run = $1 WHERE id = $2",
                ts,
                job_id,
            )

    async def delete_job(self, job_id: str) -> bool:
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM scheduled_jobs WHERE id = $1", job_id
            )
        return result == "DELETE 1"

    # -- run_history CRUD ---------------------------------------------------
    async def insert_run(self, run: RunRecord) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO run_history
                  (id, job_id, triggered_by, started_at, finished_at, status, error)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                run.id,
                run.job_id,
                run.triggered_by,
                run.started_at,
                run.finished_at,
                run.status.value,
                run.error,
            )

    async def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        error: Optional[str],
        finished_at: datetime,
    ) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE run_history
                SET finished_at = $1, status = $2, error = $3
                WHERE id = $4
                """,
                finished_at,
                status.value,
                error,
                run_id,
            )

    async def list_runs(self, job_id: str, limit: int = 20) -> list[RunRecord]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM run_history
                WHERE job_id = $1
                ORDER BY started_at DESC
                LIMIT $2
                """,
                job_id,
                limit,
            )
        return [_row_to_run(r) for r in rows]

    async def recover_stale_runs(self) -> int:
        """Mark RUNNING rows from a previous process as FAILED on startup."""
        now = datetime.now(tz=timezone.utc)
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                """
                UPDATE run_history
                SET status = 'failed',
                    error   = 'process_crash',
                    finished_at = $1
                WHERE status = 'running'
                """,
                now,
            )
        n = int(result.split()[-1])  # "UPDATE N"
        if n:
            logger.warning("startup: recovered %d stale run(s)", n)
        return n


# ---------------------------------------------------------------------------
# Row â†’ domain model helpers
# ---------------------------------------------------------------------------
def _row_to_job(row: asyncpg.Record) -> ScheduledJob:
    return ScheduledJob(
        id=row["id"],
        name=row["name"],
        task_type=TaskType(row["task_type"]),
        schedule_type=ScheduleType(row["schedule_type"]),
        schedule_config=json.loads(row["schedule_config"]),
        task_config=json.loads(row["task_config"]),
        status=JobStatus(row["status"]),
        created_at=row["created_at"],
        next_run=None,  # populated from APScheduler live state
        last_run=row["last_run"],
    )


def _row_to_run(row: asyncpg.Record) -> RunRecord:
    return RunRecord(
        id=row["id"],
        job_id=row["job_id"],
        triggered_by=row["triggered_by"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        status=RunStatus(row["status"]),
        error=row["error"],
    )
