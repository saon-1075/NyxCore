"""
/scheduler â€” schedule management endpoints.

POST   /scheduler/create              create a new scheduled job
GET    /scheduler/jobs                list all jobs
GET    /scheduler/jobs/{job_id}       get a single job (with recent history)
POST   /scheduler/jobs/{job_id}/run   trigger immediately
PATCH  /scheduler/jobs/{job_id}/pause pause (body: {"paused": true}) or resume
DELETE /scheduler/jobs/{job_id}       permanently remove a job and its history
GET    /scheduler/jobs/{job_id}/history  full run history (paginated)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_scheduler_service
from app.api.schemas.common import ErrorResponse
from app.api.schemas.scheduler import (
    PauseRequest,
    RunHistoryResponse,
    ScheduledJobCreateRequest,
    ScheduledJobListResponse,
    ScheduledJobResponse,
    TriggerResponse,
)
from app.scheduler.models import RunRecord, ScheduledJob
from app.scheduler.scheduler_service import SchedulerService

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _job_to_response(
    job: ScheduledJob,
    recent_runs: list[RunRecord] | None = None,
) -> ScheduledJobResponse:
    return ScheduledJobResponse(
        id=job.id,
        name=job.name,
        task_type=job.task_type,
        schedule_type=job.schedule_type,
        schedule_config=job.schedule_config,
        task_config=job.task_config,
        status=job.status,
        created_at=job.created_at,
        next_run=job.next_run,
        last_run=job.last_run,
        recent_runs=[_run_to_response(r) for r in (recent_runs or [])],
    )


def _run_to_response(run: RunRecord) -> RunHistoryResponse:
    return RunHistoryResponse(
        id=run.id,
        job_id=run.job_id,
        triggered_by=run.triggered_by,
        started_at=run.started_at,
        finished_at=run.finished_at,
        status=run.status,
        error=run.error,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.post(
    "/create",
    response_model=ScheduledJobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new scheduled job",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid schedule or task config"},
        422: {"model": ErrorResponse, "description": "Request validation error"},
    },
)
async def create_schedule(
    request: ScheduledJobCreateRequest,
    service: SchedulerService = Depends(get_scheduler_service),
) -> ScheduledJobResponse:
    """
    Create a new recurring job.  The job starts firing immediately according
    to its schedule.  Use ``PATCH /scheduler/jobs/{id}/pause`` to hold it.

    **Schedule types and required schedule_config fields:**

    | type       | required fields               | example                         |
    |------------|-------------------------------|---------------------------------|
    | `interval` | `hours` OR `minutes`          | `{"hours": 6}`                  |
    | `daily`    | `hour`                        | `{"hour": 2, "minute": 30}`     |
    | `weekly`   | `day_of_week`, `hour`         | `{"day_of_week": "mon", "hour": 3}` |
    | `cron`     | `expression` (5-field cron)   | `{"expression": "0 2 * * 1-5"}` |
    """
    job = await service.create_job(
        name=request.name,
        task_type=request.task_type,
        schedule_type=request.schedule_type,
        schedule_config=request.schedule_config.to_dict(),
        task_config=request.task_config.to_dict(),
    )
    return _job_to_response(job)


@router.get(
    "/jobs",
    response_model=ScheduledJobListResponse,
    summary="List all scheduled jobs",
)
async def list_jobs(
    service: SchedulerService = Depends(get_scheduler_service),
) -> ScheduledJobListResponse:
    jobs = await service.list_jobs()
    return ScheduledJobListResponse(
        jobs=[_job_to_response(j) for j in jobs],
        total=len(jobs),
    )


@router.get(
    "/jobs/{job_id}",
    response_model=ScheduledJobResponse,
    summary="Get a scheduled job by id",
    responses={404: {"model": ErrorResponse}},
)
async def get_job(
    job_id: str,
    service: SchedulerService = Depends(get_scheduler_service),
) -> ScheduledJobResponse:
    job = await service.get_job(job_id)
    recent = await service.list_history(job_id, limit=5)
    return _job_to_response(job, recent_runs=recent)


@router.post(
    "/jobs/{job_id}/run",
    response_model=TriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Manually trigger a scheduled job",
    responses={
        400: {"model": ErrorResponse, "description": "Job is disabled"},
        404: {"model": ErrorResponse},
    },
)
async def trigger_job(
    job_id: str,
    service: SchedulerService = Depends(get_scheduler_service),
) -> TriggerResponse:
    """
    Fire the job immediately, bypassing its schedule.  Returns 202 â€” the task
    runs asynchronously.  Check ``GET /scheduler/jobs/{id}/history`` for the
    outcome.
    """
    await service.trigger_now(job_id)
    return TriggerResponse(message="job triggered", job_id=job_id)


@router.patch(
    "/jobs/{job_id}/pause",
    response_model=ScheduledJobResponse,
    summary="Pause or resume a scheduled job",
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Already in requested state"},
    },
)
async def pause_or_resume(
    job_id: str,
    body: PauseRequest,
    service: SchedulerService = Depends(get_scheduler_service),
) -> ScheduledJobResponse:
    """
    Send ``{"paused": true}`` to pause, ``{"paused": false}`` to resume.
    Returns 409 if the job is already in the requested state.
    """
    if body.paused:
        job = await service.pause_job(job_id)
    else:
        job = await service.resume_job(job_id)
    return _job_to_response(job)


@router.delete(
    "/jobs/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a scheduled job",
    responses={404: {"model": ErrorResponse}},
)
async def delete_job(
    job_id: str,
    service: SchedulerService = Depends(get_scheduler_service),
) -> None:
    """
    Permanently remove the job and all its run history.
    The job stops firing immediately.
    """
    await service.delete_job(job_id)


@router.get(
    "/jobs/{job_id}/history",
    response_model=list[RunHistoryResponse],
    summary="Get run history for a job",
    responses={404: {"model": ErrorResponse}},
)
async def get_history(
    job_id: str,
    limit: int = Query(20, ge=1, le=200, description="Max runs to return"),
    service: SchedulerService = Depends(get_scheduler_service),
) -> list[RunHistoryResponse]:
    runs = await service.list_history(job_id, limit=limit)
    return [_run_to_response(r) for r in runs]
