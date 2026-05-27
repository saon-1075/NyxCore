"""Duplicate-scan job orchestration service."""
from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from app.api.config import (
    ALLOWED_SCAN_ROOTS,
    FORCE_PROTECTED_PATHS,
    MAX_DUPLICATE_GROUPS,
    MAX_JOBS_RETAINED,
    SHUTDOWN_TIMEOUT_SECONDS,
)
from app.api.errors import BadRequest, NotFound
from app.api.schemas.duplicates import (
    DuplicateGroupResponse,
    DuplicateScanJobResponse,
    DuplicateScanRequest,
    DuplicateScanSummary,
)
from app.api.schemas.scans import ScanStatus
from app.duplicates.detector import DuplicateGroup, find_duplicates
from app.scanner import FileScanner, default_protected_paths

logger = logging.getLogger(__name__)


@dataclass
class _DuplicateScanJob:
    id: str
    request: DuplicateScanRequest
    status: ScanStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    groups: list[DuplicateGroup] = field(default_factory=list)
    groups_truncated: bool = False
    total_files_scanned: int = 0
    cancel_event: threading.Event = field(default_factory=threading.Event)


class DuplicateService:
    """Owns duplicate-scan job lifecycle. All tunables are constructor args
    so tests can inject them without touching the config module."""

    def __init__(
        self,
        *,
        max_groups: int = MAX_DUPLICATE_GROUPS,
        max_jobs_retained: int = MAX_JOBS_RETAINED,
        shutdown_timeout: float = SHUTDOWN_TIMEOUT_SECONDS,
        allowed_roots: Iterable[Path] = ALLOWED_SCAN_ROOTS,
        force_protected_paths: bool = FORCE_PROTECTED_PATHS,
    ) -> None:
        self._max_groups = max_groups
        self._max_jobs = max_jobs_retained
        self._shutdown_timeout = shutdown_timeout
        self._allowed_roots: tuple[Path, ...] = tuple(allowed_roots)
        self._force_protected = force_protected_paths
        self._jobs: dict[str, _DuplicateScanJob] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()

    # -- public API ---------------------------------------------------------
    async def submit(self, request: DuplicateScanRequest) -> DuplicateScanJobResponse:
        resolved_root = self._validate_root(request.root)
        request = request.model_copy(update={"root": str(resolved_root)})

        try:
            self._build_scanner(request)
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise BadRequest(str(exc)) from exc

        job_id = str(uuid.uuid4())
        job = _DuplicateScanJob(
            id=job_id,
            request=request,
            status=ScanStatus.PENDING,
            created_at=datetime.now(tz=timezone.utc),
        )
        async with self._lock:
            self._jobs[job_id] = job
            self._gc_jobs_locked()

        task = asyncio.create_task(self._run_job(job))
        self._tasks[job_id] = task
        task.add_done_callback(lambda _t, jid=job_id: self._tasks.pop(jid, None))

        logger.info("duplicate scan %s submitted root=%s", job_id, request.root)
        return self._to_response(job)

    async def get(self, job_id: str) -> DuplicateScanJobResponse:
        async with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise NotFound(f"duplicate scan {job_id} not found")
        return self._to_response(job)

    async def shutdown(self) -> None:
        for job in self._jobs.values():
            job.cancel_event.set()
        tasks = list(self._tasks.values())
        if tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*tasks, return_exceptions=True),
                    timeout=self._shutdown_timeout,
                )
            except asyncio.TimeoutError:
                logger.warning(
                    "shutdown timed out after %.1fs; %d task(s) still running",
                    self._shutdown_timeout,
                    len(self._tasks),
                )
        logger.info("duplicate service shut down")

    # -- worker -------------------------------------------------------------
    async def _run_job(self, job: _DuplicateScanJob) -> None:
        job.status = ScanStatus.RUNNING
        job.started_at = datetime.now(tz=timezone.utc)
        try:
            await asyncio.to_thread(self._detect_blocking, job)
            if job.cancel_event.is_set():
                job.status = ScanStatus.CANCELLED
            else:
                job.status = ScanStatus.COMPLETED
        except Exception as exc:
            # Log full traceback internally; expose only the type name to callers.
            logger.exception("duplicate scan %s failed", job.id)
            job.status = ScanStatus.FAILED
            job.error = type(exc).__name__
        finally:
            job.completed_at = datetime.now(tz=timezone.utc)
            logger.info(
                "duplicate scan %s finished status=%s groups=%d files=%d",
                job.id,
                job.status.value,
                len(job.groups),
                job.total_files_scanned,
            )

    def _detect_blocking(self, job: _DuplicateScanJob) -> None:
        scanner = self._build_scanner(job.request)
        groups = find_duplicates(
            scanner,
            min_size_bytes=job.request.min_size_bytes,
            cancel=job.cancel_event,
        )
        if scanner.last_stats is not None:
            job.total_files_scanned = scanner.last_stats.files_yielded
        job.groups_truncated = len(groups) > self._max_groups
        job.groups = groups[: self._max_groups]

    # -- helpers ------------------------------------------------------------
    def _validate_root(self, root: str) -> Path:
        try:
            resolved = Path(root).expanduser().resolve(strict=False)
        except (OSError, ValueError) as exc:
            raise BadRequest(f"invalid root path: {exc}") from exc

        if not self._allowed_roots:
            return resolved  # dev mode â€” unrestricted

        for allowed in self._allowed_roots:
            try:
                resolved.relative_to(allowed)
                return resolved
            except ValueError:
                continue
        raise BadRequest(f"root '{root}' is outside the allowed scan paths")

    def _build_scanner(self, request: DuplicateScanRequest) -> FileScanner:
        protected: list[Path] = []
        if self._force_protected or request.use_default_protected_paths:
            protected.extend(default_protected_paths())
        protected.extend(Path(p) for p in request.extra_protected_paths)
        return FileScanner(
            request.root,
            skip_hidden=request.skip_hidden,
            protected_paths=protected,
        )

    def _to_response(self, job: _DuplicateScanJob) -> DuplicateScanJobResponse:
        summary: Optional[DuplicateScanSummary] = None
        if job.status in (ScanStatus.COMPLETED, ScanStatus.CANCELLED):
            total_wasted = sum(g.wasted_bytes for g in job.groups)
            duplicate_files = sum(len(g.paths) - 1 for g in job.groups)
            duration = (
                round((job.completed_at - job.started_at).total_seconds(), 3)
                if job.started_at and job.completed_at
                else 0.0
            )
            summary = DuplicateScanSummary(
                total_files_scanned=job.total_files_scanned,
                duplicate_groups=len(job.groups),
                duplicate_files=duplicate_files,
                total_wasted_bytes=total_wasted,
                duration_seconds=duration,
            )

        groups = [
            DuplicateGroupResponse(
                sha256=g.sha256,
                size_bytes=g.size_bytes,
                count=len(g.paths),
                wasted_bytes=g.wasted_bytes,
                paths=g.paths,
            )
            for g in job.groups
        ]

        return DuplicateScanJobResponse(
            id=job.id,
            status=job.status,
            root=job.request.root,
            min_size_bytes=job.request.min_size_bytes,
            skip_hidden=job.request.skip_hidden,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            error=job.error,
            summary=summary,
            groups=groups,
            groups_truncated=job.groups_truncated,
        )

    def _gc_jobs_locked(self) -> None:
        """Evict oldest finished jobs to enforce the retention cap.

        Caller must hold ``self._lock``. Running jobs are never evicted.
        """
        if len(self._jobs) <= self._max_jobs:
            return
        finished = [
            (j.completed_at or j.created_at, jid)
            for jid, j in self._jobs.items()
            if j.status in (
                ScanStatus.COMPLETED, ScanStatus.FAILED, ScanStatus.CANCELLED
            )
        ]
        finished.sort()  # oldest first
        over = len(self._jobs) - self._max_jobs
        for _, jid in finished[:over]:
            self._jobs.pop(jid, None)
