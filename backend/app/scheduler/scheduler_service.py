"""
SchedulerService â€” APScheduler wrapper and high-level scheduling API.

Persistence model
-----------------
APScheduler uses the default MemoryJobStore.  Our ``JobStore`` (PostgreSQL
via asyncpg) is the source of truth.  On startup we read all non-disabled
jobs from Postgres and re-register them with APScheduler.
"""
from __future__ import annotations

import logging
from datetime import timezone
from typing import TYPE_CHECKING, Any, Optional

import asyncpg
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.api.errors import BadRequest, Conflict, NotFound
from app.scheduler import task_runner
from app.scheduler.job_manager import JobManager, _JobNotFound, _StatusConflict
from app.scheduler.models import JobStatus, ScheduledJob, ScheduleType, TaskType
from app.scheduler.store import JobStore

if TYPE_CHECKING:
    from app.alerts.store import AlertStore
    from app.api.services.duplicate_service import DuplicateService
    from app.api.services.scan_service import ScanService

logger = logging.getLogger(__name__)


class SchedulerService:
    """High-level scheduling facade used by the FastAPI router."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        scan_service: "ScanService",
        duplicate_service: "DuplicateService",
        alert_store: Optional["AlertStore"] = None,
    ) -> None:
        self._scan_service = scan_service
        self._duplicate_service = duplicate_service
        self._alert_store = alert_store
        self._store = JobStore(pool)
        self._manager = JobManager(self._store)
        self._scheduler = AsyncIOScheduler(
            job_defaults={"coalesce": True, "max_instances": 1},
            timezone="UTC",
        )

    # -- lifecycle ----------------------------------------------------------
    async def start(self) -> None:
        task_runner.configure(
            scan_service=self._scan_service,
            duplicate_service=self._duplicate_service,
            job_manager=self._manager,
            alert_store=self._alert_store,
        )

        await self._store.recover_stale_runs()

        jobs = await self._manager.list_jobs()
        restored = 0
        for job in jobs:
            if job.status == JobStatus.DISABLED:
                continue
            try:
                self._register(job)
                if job.status == JobStatus.PAUSED:
                    self._scheduler.pause_job(job.id)
                restored += 1
            except Exception:
                logger.exception("failed to restore job %s on startup", job.id)

        self._scheduler.start()
        logger.info("scheduler started â€” restored %d job(s)", restored)

    async def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        logger.info("scheduler shut down")

    # -- public async API ---------------------------------------------------
    async def create_job(
        self,
        name: str,
        task_type: TaskType,
        schedule_type: ScheduleType,
        schedule_config: dict[str, Any],
        task_config: dict[str, Any],
    ) -> ScheduledJob:
        try:
            trigger = _build_trigger(schedule_type, schedule_config)
        except (ValueError, KeyError) as exc:
            raise BadRequest(f"invalid schedule_config: {exc}") from exc

        if task_type != TaskType.THRESHOLD_CHECK:
            if not task_config.get("root", "").strip():
                raise BadRequest("task_config.root is required")

        job = await self._manager.create_job(
            name, task_type, schedule_type, schedule_config, task_config
        )
        self._scheduler.add_job(
            task_runner.run_task,
            trigger=trigger,
            id=job.id,
            kwargs={"job_id": job.id},
            replace_existing=True,
        )
        return self._attach_next_run(job)

    async def list_jobs(self) -> list[ScheduledJob]:
        jobs = await self._manager.list_jobs()
        return [self._attach_next_run(j) for j in jobs]

    async def get_job(self, job_id: str) -> ScheduledJob:
        try:
            job = await self._manager.get_job(job_id)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")
        return self._attach_next_run(job)

    async def trigger_now(self, job_id: str) -> None:
        try:
            job = await self._manager.get_job(job_id)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")

        if job.status == JobStatus.DISABLED:
            raise BadRequest(f"job {job_id} is disabled â€” re-enable before triggering")

        import asyncio
        asyncio.create_task(task_runner.run_task(job_id, triggered_by="manual"))
        logger.info("job %s manually triggered", job_id)

    async def pause_job(self, job_id: str) -> ScheduledJob:
        try:
            job = await self._manager.set_status(job_id, JobStatus.PAUSED)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")
        except _StatusConflict as exc:
            raise Conflict(str(exc))

        if self._scheduler.get_job(job_id) is not None:
            self._scheduler.pause_job(job_id)
        return self._attach_next_run(job)

    async def resume_job(self, job_id: str) -> ScheduledJob:
        try:
            job = await self._manager.set_status(job_id, JobStatus.ACTIVE)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")
        except _StatusConflict as exc:
            raise Conflict(str(exc))

        if self._scheduler.get_job(job_id) is None:
            try:
                trigger = _build_trigger(job.schedule_type, job.schedule_config)
            except (ValueError, KeyError) as exc:
                raise BadRequest(f"cannot rebuild trigger: {exc}") from exc
            self._scheduler.add_job(
                task_runner.run_task,
                trigger=trigger,
                id=job.id,
                kwargs={"job_id": job.id},
                replace_existing=True,
            )
        else:
            self._scheduler.resume_job(job_id)
        return self._attach_next_run(job)

    async def delete_job(self, job_id: str) -> None:
        try:
            await self._manager.get_job(job_id)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")

        aps_job = self._scheduler.get_job(job_id)
        if aps_job is not None:
            self._scheduler.remove_job(job_id)

        await self._manager.delete_job(job_id)
        logger.info("job %s deleted", job_id)

    async def list_history(self, job_id: str, limit: int = 20) -> list:
        try:
            return await self._manager.list_history(job_id, limit)
        except _JobNotFound:
            raise NotFound(f"job {job_id} not found")

    # -- helpers ------------------------------------------------------------
    def _register(self, job: ScheduledJob) -> None:
        trigger = _build_trigger(job.schedule_type, job.schedule_config)
        self._scheduler.add_job(
            task_runner.run_task,
            trigger=trigger,
            id=job.id,
            kwargs={"job_id": job.id},
            replace_existing=True,
        )

    def _attach_next_run(self, job: ScheduledJob) -> ScheduledJob:
        aps_job = self._scheduler.get_job(job.id)
        if aps_job is not None:
            job.next_run = aps_job.next_run_time
        return job


# ---------------------------------------------------------------------------
# Trigger factory
# ---------------------------------------------------------------------------
def _build_trigger(
    schedule_type: ScheduleType, config: dict[str, Any]
) -> IntervalTrigger | CronTrigger:
    if schedule_type == ScheduleType.INTERVAL:
        hours = int(config.get("hours", 0))
        minutes = int(config.get("minutes", 0))
        seconds = int(config.get("seconds", 0))
        if hours == 0 and minutes == 0 and seconds == 0:
            raise ValueError(
                "interval schedule_config must specify hours, minutes, or seconds > 0"
            )
        return IntervalTrigger(hours=hours, minutes=minutes, seconds=seconds)

    if schedule_type == ScheduleType.DAILY:
        hour = config.get("hour")
        if hour is None:
            raise ValueError("daily schedule_config requires 'hour' (0-23)")
        return CronTrigger(hour=int(hour), minute=int(config.get("minute", 0)))

    if schedule_type == ScheduleType.WEEKLY:
        day_of_week = config.get("day_of_week")
        hour = config.get("hour")
        if not day_of_week:
            raise ValueError("weekly schedule_config requires 'day_of_week'")
        if hour is None:
            raise ValueError("weekly schedule_config requires 'hour' (0-23)")
        return CronTrigger(
            day_of_week=str(day_of_week),
            hour=int(hour),
            minute=int(config.get("minute", 0)),
        )

    if schedule_type == ScheduleType.CRON:
        expression = config.get("expression", "").strip()
        if not expression:
            raise ValueError("cron schedule_config requires 'expression'")
        return CronTrigger.from_crontab(expression)

    raise ValueError(f"unknown schedule_type: {schedule_type!r}")
