"""
APScheduler job callables.

APScheduler's AsyncIOScheduler calls ``run_task(job_id)`` at the scheduled
time. Service references are injected once at startup via ``configure()``.

Overlap prevention
------------------
``_running_jobs`` is an asyncio-safe set (accessed only from the event loop).
If a job fires while the previous run of the same job is still in progress,
the new invocation records a SKIPPED run and returns immediately without
touching the services. This is a belt-and-suspenders guard on top of
APScheduler's ``max_instances=1`` setting.

Run lifecycle
-------------
Each call to ``run_task`` creates a RunRecord before dispatching to the
underlying service, then polls for completion so the final run status
(COMPLETED / FAILED) accurately reflects the scan outcome, not just whether
the job was submitted.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from app.scheduler.models import JobStatus, RunStatus, TaskType

if TYPE_CHECKING:
    from app.alerts.store import AlertStore
    from app.api.services.duplicate_service import DuplicateService
    from app.api.services.scan_service import ScanService
    from app.scheduler.job_manager import JobManager

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level service registry â€” populated once at startup by SchedulerService
# ---------------------------------------------------------------------------
_scan_service: Optional["ScanService"] = None
_duplicate_service: Optional["DuplicateService"] = None
_job_manager: Optional["JobManager"] = None
_alert_store: Optional["AlertStore"] = None

# Set of job IDs currently executing â€” checked before each run.
# Accessed only from the event loop so no lock needed.
_running_jobs: set[str] = set()

_POLL_INTERVAL_SECONDS = 3


def configure(
    scan_service: "ScanService",
    duplicate_service: "DuplicateService",
    job_manager: "JobManager",
    alert_store: Optional["AlertStore"] = None,
) -> None:
    """Inject service dependencies. Called once from SchedulerService.start()."""
    global _scan_service, _duplicate_service, _job_manager, _alert_store
    _scan_service = scan_service
    _duplicate_service = duplicate_service
    _job_manager = job_manager
    _alert_store = alert_store


# ---------------------------------------------------------------------------
# Main entry-point called by APScheduler
# ---------------------------------------------------------------------------
async def run_task(job_id: str, triggered_by: str = "scheduler") -> None:
    """Execute one scheduled job run.

    Safe to call directly (for manual triggers) or via APScheduler.
    APScheduler is configured with ``max_instances=1``; this function adds
    an in-process overlap guard on top.
    """
    assert _job_manager is not None, "task_runner.configure() not called"
    assert _scan_service is not None
    assert _duplicate_service is not None

    # --- overlap guard ---------------------------------------------------
    if job_id in _running_jobs:
        logger.info("job %s already running â€” recording skipped run", job_id)
        await _record_skipped(job_id, triggered_by)
        return

    # --- validate job is active -----------------------------------------
    job = await _job_manager.get_job(job_id)
    if job.status != JobStatus.ACTIVE:
        logger.info("job %s status=%s â€” skipping", job_id, job.status.value)
        return

    # --- start run record -----------------------------------------------
    run = await _job_manager.start_run(job_id, triggered_by)
    _running_jobs.add(job_id)
    logger.info("run %s started job=%s by=%s", run.id, job_id, triggered_by)

    error: Optional[str] = None
    run_status = RunStatus.COMPLETED

    try:
        if job.task_type == TaskType.SCAN:
            await _run_scan(job.task_config)
        elif job.task_type == TaskType.DUPLICATE_SCAN:
            await _run_duplicate_scan(job.task_config)
        elif job.task_type == TaskType.THRESHOLD_CHECK:
            await _run_threshold_check(job.task_config)
        else:
            raise ValueError(f"unknown task_type: {job.task_type}")
    except Exception as exc:
        logger.exception("run %s failed job=%s", run.id, job_id)
        run_status = RunStatus.FAILED
        error = f"{type(exc).__name__}: {exc}"
    finally:
        _running_jobs.discard(job_id)
        await _job_manager.finish_run(run, run_status, error)
        logger.info(
            "run %s finished job=%s status=%s", run.id, job_id, run_status.value
        )


# ---------------------------------------------------------------------------
# Per-task dispatch helpers
# ---------------------------------------------------------------------------
async def _run_scan(task_config: dict) -> None:
    from app.api.schemas.scans import ScanCreateRequest, ScanOptions
    from app.api.schemas.scans import ScanStatus

    # Build options from whatever scan-related keys are in task_config
    option_keys = {
        "classify", "skip_hidden", "max_depth",
        "use_default_protected_paths", "extra_protected_paths",
    }
    options_data = {k: v for k, v in task_config.items() if k in option_keys}
    request = ScanCreateRequest(
        root=task_config["root"],
        options=ScanOptions(**options_data),
    )

    job_response = await _scan_service.submit(request)  # type: ignore[union-attr]
    scan_id = job_response.id

    # Poll until the background scan finishes so run history reflects outcome
    while True:
        current = await _scan_service.get(scan_id)  # type: ignore[union-attr]
        if current.status not in (ScanStatus.PENDING, ScanStatus.RUNNING):
            break
        await asyncio.sleep(_POLL_INTERVAL_SECONDS)

    if current.status == ScanStatus.FAILED:
        raise RuntimeError(f"scan {scan_id} failed: {current.error}")


async def _run_duplicate_scan(task_config: dict) -> None:
    from app.api.schemas.duplicates import DuplicateScanRequest
    from app.api.schemas.scans import ScanStatus

    request = DuplicateScanRequest(
        root=task_config["root"],
        min_size_bytes=task_config.get("min_size_bytes", 1),
        skip_hidden=task_config.get("skip_hidden", False),
        use_default_protected_paths=task_config.get(
            "use_default_protected_paths", True
        ),
        extra_protected_paths=task_config.get("extra_protected_paths", []),
    )

    job_response = await _duplicate_service.submit(request)  # type: ignore[union-attr]
    dup_id = job_response.id

    while True:
        current = await _duplicate_service.get(dup_id)  # type: ignore[union-attr]
        if current.status not in (ScanStatus.PENDING, ScanStatus.RUNNING):
            break
        await asyncio.sleep(_POLL_INTERVAL_SECONDS)

    if current.status == ScanStatus.FAILED:
        raise RuntimeError(f"duplicate scan {dup_id} failed: {current.error}")


async def _run_threshold_check(task_config: dict) -> None:
    from app.alerts.checker import check_disk_thresholds

    paths: list[str] = task_config.get("paths") or []
    threshold_pct: float = float(task_config.get("threshold_pct", 80.0))
    alerts = check_disk_thresholds(paths, threshold_pct)
    if _alert_store is not None:
        for alert in alerts:
            await _alert_store.insert(alert)
    logger.info(
        "threshold_check: checked %d path(s), %d alert(s) triggered",
        len(paths), len(alerts),
    )


async def _record_skipped(job_id: str, triggered_by: str) -> None:
    """Insert a SKIPPED run record â€” start + immediately finish."""
    run = await _job_manager.start_run(job_id, triggered_by)  # type: ignore[union-attr]
    await _job_manager.finish_run(run, RunStatus.SKIPPED, "previous run still in progress")  # type: ignore[union-attr]
