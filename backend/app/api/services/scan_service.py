"""Scan-job orchestration service."""
from __future__ import annotations

import asyncio
import heapq
import itertools
import json
import logging
import threading
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

import asyncpg

from app.api.config import (
    ALLOWED_SCAN_ROOTS,
    FORCE_PROTECTED_PATHS,
    MAX_FINDINGS_PER_RESPONSE,
    MAX_JOBS_RETAINED,
    SHUTDOWN_TIMEOUT_SECONDS,
)
from app.api.errors import BadRequest, NotFound
from app.api.schemas.scans import (
    ClassificationView,
    FileFinding,
    ReasonView,
    ScanCreateRequest,
    ScanJobResponse,
    ScanStatus,
    ScanSummary,
)
from app.classifier import Classification, Classifier
from app.scanner import FileMetadata, FileScanner, default_protected_paths
from app.scanner.safety import is_always_locked

logger = logging.getLogger(__name__)


@dataclass
class _ScanJob:
    id: str
    request: ScanCreateRequest
    status: ScanStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    summary: Optional[ScanSummary] = None
    top_findings: list[FileFinding] = field(default_factory=list)
    findings_truncated: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event)
    # Live counters â€” written by the worker thread, read by the API thread.
    files_scanned: int = 0
    bytes_scanned: int = 0
    current_path: str = ""


class ScanService:
    """Owns scan-job lifecycle. All tunables are constructor args so tests
    can swap them in without monkeypatching the config module."""

    def __init__(
        self,
        *,
        max_findings: int = MAX_FINDINGS_PER_RESPONSE,
        max_jobs_retained: int = MAX_JOBS_RETAINED,
        shutdown_timeout: float = SHUTDOWN_TIMEOUT_SECONDS,
        allowed_roots: Iterable[Path] = ALLOWED_SCAN_ROOTS,
        force_protected_paths: bool = FORCE_PROTECTED_PATHS,
        db_pool: Optional[asyncpg.Pool] = None,
    ) -> None:
        self._max_findings = max_findings
        self._max_jobs = max_jobs_retained
        self._shutdown_timeout = shutdown_timeout
        self._allowed_roots: tuple[Path, ...] = tuple(allowed_roots)
        self._force_protected = force_protected_paths
        self._pool = db_pool
        self._jobs: dict[str, _ScanJob] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()

    # -- public API ---------------------------------------------------------
    async def submit(self, request: ScanCreateRequest) -> ScanJobResponse:
        resolved_root = self._validate_root(request.root)
        # Re-emit the request with the resolved root so the response shows
        # the canonical path the scan actually used.
        request = request.model_copy(update={"root": str(resolved_root)})

        try:
            self._build_scanner(request)
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise BadRequest(str(exc)) from exc

        job_id = str(uuid.uuid4())
        job = _ScanJob(
            id=job_id,
            request=request,
            status=ScanStatus.PENDING,
            created_at=datetime.now(tz=timezone.utc),
        )
        async with self._lock:
            self._jobs[job_id] = job
            self._gc_jobs_locked()

        task = asyncio.create_task(self._run_scan(job))
        self._tasks[job_id] = task
        task.add_done_callback(lambda _t, jid=job_id: self._tasks.pop(jid, None))

        logger.info("scan %s submitted root=%s", job_id, request.root)
        return self._to_response(job)

    async def get(self, job_id: str) -> ScanJobResponse:
        async with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise NotFound(f"scan {job_id} not found")
        return self._to_response(job)

    async def list_all(self) -> list[ScanJobResponse]:
        async with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return [self._to_response(j) for j in jobs]

    async def cancel(self, job_id: str) -> ScanJobResponse:
        async with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise NotFound(f"scan {job_id} not found")
        if job.status not in (ScanStatus.PENDING, ScanStatus.RUNNING):
            from app.api.errors import BadRequest
            raise BadRequest(f"scan is already {job.status.value}")
        job.cancel_event.set()
        return self._to_response(job)

    async def load_history(self) -> None:
        """Populate the in-memory cache with recent completed scans from Postgres."""
        if self._pool is None:
            return
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT * FROM scan_jobs
                    WHERE status IN ('completed', 'failed', 'cancelled')
                    ORDER BY created_at DESC
                    LIMIT $1
                    """,
                    self._max_jobs,
                )
            async with self._lock:
                for row in rows:
                    if row["id"] in self._jobs:
                        continue  # already have it in memory
                    self._jobs[row["id"]] = _job_from_row(row)
        except Exception:
            logger.exception("scan_service: failed to load history from Postgres")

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
                    self._shutdown_timeout, len(self._tasks),
                )
        logger.info("scan service shut down")

    # -- root validation ----------------------------------------------------
    def _validate_root(self, root: str) -> Path:
        try:
            resolved = Path(root).expanduser().resolve(strict=False)
        except (OSError, ValueError) as exc:
            raise BadRequest(f"invalid root path: {exc}") from exc

        if not self._allowed_roots:
            return resolved  # dev mode, unrestricted

        for allowed in self._allowed_roots:
            try:
                resolved.relative_to(allowed)
                return resolved
            except ValueError:
                continue
        raise BadRequest(
            f"root '{root}' is outside the allowed scan paths"
        )

    # -- worker -------------------------------------------------------------
    async def _run_scan(self, job: _ScanJob) -> None:
        job.status = ScanStatus.RUNNING
        job.started_at = datetime.now(tz=timezone.utc)
        try:
            await asyncio.to_thread(self._scan_blocking, job)
            if job.cancel_event.is_set():
                job.status = ScanStatus.CANCELLED
            else:
                job.status = ScanStatus.COMPLETED
        except Exception as exc:
            # Sanitised: log the full message, expose only the type name.
            logger.exception("scan %s failed", job.id)
            job.status = ScanStatus.FAILED
            job.error = type(exc).__name__
        finally:
            job.completed_at = datetime.now(tz=timezone.utc)
            logger.info(
                "scan %s finished status=%s files=%d",
                job.id,
                job.status.value,
                job.summary.files_yielded if job.summary else 0,
            )
            if self._pool is not None:
                asyncio.create_task(self._persist_completed(job))

    def _scan_blocking(self, job: _ScanJob) -> None:
        scanner = self._build_scanner(job.request)
        classifier = Classifier() if job.request.options.classify else None

        by_category: Counter[str] = Counter()
        by_risk_level: Counter[str] = Counter()

        # Bounded min-heap of (rank, tiebreaker, finding). We only ever hold
        # MAX_FINDINGS items in memory regardless of how big the scan is.
        # Tiebreaker is a monotonic counter so heapq never compares findings.
        heap: list[tuple[float, int, FileFinding]] = []
        seq = itertools.count()
        total = 0

        for record in scanner.iter_files(cancel=job.cancel_event):
            total += 1
            job.files_scanned = total
            job.bytes_scanned += record.size_bytes
            job.current_path = record.path
            classification = (
                classifier.classify(record) if classifier is not None else None
            )
            if classification is not None:
                by_category[classification.category.value] += 1
                by_risk_level[classification.risk_level.value] += 1
                rank = (
                    classification.risk_score * classification.storage_factor
                )
            else:
                rank = 0.0

            # Defer Pydantic construction until we're sure we'll keep it.
            if len(heap) < self._max_findings:
                heapq.heappush(
                    heap, (rank, next(seq), self._to_finding(record, classification))
                )
            elif rank > heap[0][0]:
                heapq.heappushpop(
                    heap, (rank, next(seq), self._to_finding(record, classification))
                )

        # Highest rank first for the response.
        ordered = sorted(heap, key=lambda t: t[0], reverse=True)
        job.top_findings = [f for _, _, f in ordered]
        job.findings_truncated = total > self._max_findings

        stats = scanner.last_stats
        if stats is not None:
            job.summary = ScanSummary(
                files_yielded=stats.files_yielded,
                bytes_seen=stats.bytes_seen,
                dirs_visited=stats.dirs_visited,
                dirs_skipped_protected=stats.dirs_skipped_protected,
                errors=stats.errors,
                duration_seconds=round(stats.duration_seconds, 3),
                by_category=dict(by_category),
                by_risk_level=dict(by_risk_level),
            )

    # -- helpers ------------------------------------------------------------
    def _build_scanner(self, request: ScanCreateRequest) -> FileScanner:
        opts = request.options
        protected: list[Path] = []
        # The server *always* applies the OS denylist when force is on,
        # regardless of what the request asked for.
        if self._force_protected or opts.use_default_protected_paths:
            protected.extend(default_protected_paths())
        protected.extend(Path(p) for p in opts.extra_protected_paths)

        def _on_error(op: str, path: Path, exc: BaseException) -> None:
            # Suppress expected PermissionError on kernel-locked Windows files
            # (pagefile.sys, hiberfil.sys, etc.) â€” they're not actionable.
            if is_always_locked(path) and isinstance(exc, PermissionError):
                logger.debug("skipping locked system file %s", path)
            else:
                logger.warning("scanner: %s failed on %s: %s", op, path, exc)

        return FileScanner(
            request.root,
            skip_hidden=opts.skip_hidden,
            max_depth=opts.max_depth,
            protected_paths=protected,
            on_error=_on_error,
        )

    def _to_finding(
        self, record: FileMetadata, classification: Optional[Classification]
    ) -> FileFinding:
        view: Optional[ClassificationView] = None
        if classification is not None:
            view = ClassificationView(
                category=classification.category.value,
                risk_score=classification.risk_score,
                risk_level=classification.risk_level.value,
                storage_factor=classification.storage_factor,
                reasons=[
                    ReasonView(
                        rule_id=r.rule_id,
                        weight=r.weight,
                        message=r.message,
                        category_hint=(
                            r.category_hint.value if r.category_hint else None
                        ),
                    )
                    for r in classification.reasons
                ],
            )
        return FileFinding(
            path=record.path,
            size_bytes=record.size_bytes,
            extension=record.extension,
            last_modified=record.last_modified,
            classification=view,
        )

    def _to_response(self, job: _ScanJob) -> ScanJobResponse:
        return ScanJobResponse(
            id=job.id,
            status=job.status,
            root=job.request.root,
            options=job.request.options,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            error=job.error,
            files_scanned=job.files_scanned,
            bytes_scanned=job.bytes_scanned,
            current_path=job.current_path,
            summary=job.summary,
            top_findings=job.top_findings,
            findings_truncated=job.findings_truncated,
        )

    async def _persist_completed(self, job: _ScanJob) -> None:
        """Write a finished scan to Postgres (fire-and-forget from _run_scan)."""
        try:
            summary_json = job.summary.model_dump() if job.summary else None
            findings_json = [f.model_dump() for f in job.top_findings]
            options_json = job.request.options.model_dump()
            async with self._pool.acquire() as conn:  # type: ignore[union-attr]
                await conn.execute(
                    """
                    INSERT INTO scan_jobs
                      (id, root, status, created_at, started_at, completed_at,
                       error, options, summary, top_findings, findings_truncated)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                    ON CONFLICT (id) DO UPDATE SET
                      status = EXCLUDED.status,
                      started_at = EXCLUDED.started_at,
                      completed_at = EXCLUDED.completed_at,
                      error = EXCLUDED.error,
                      summary = EXCLUDED.summary,
                      top_findings = EXCLUDED.top_findings,
                      findings_truncated = EXCLUDED.findings_truncated
                    """,
                    job.id,
                    job.request.root,
                    job.status.value,
                    job.created_at,
                    job.started_at,
                    job.completed_at,
                    job.error,
                    json.dumps(options_json),
                    json.dumps(summary_json) if summary_json else None,
                    json.dumps(findings_json),
                    job.findings_truncated,
                )
        except Exception:
            logger.exception("scan_service: failed to persist scan %s", job.id)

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

def _job_from_row(row: asyncpg.Record) -> _ScanJob:
    """Reconstruct a completed _ScanJob from a Postgres row (for history load)."""
    from app.api.schemas.scans import ScanOptions

    options_data = json.loads(row["options"]) if row["options"] else {}
    summary_data = json.loads(row["summary"]) if row["summary"] else None
    findings_data = json.loads(row["top_findings"]) if row["top_findings"] else []

    summary = ScanSummary(**summary_data) if summary_data else None
    top_findings = [FileFinding(**f) for f in findings_data]

    request = ScanCreateRequest(
        root=row["root"],
        options=ScanOptions(**options_data),
    )
    job = _ScanJob(
        id=row["id"],
        request=request,
        status=ScanStatus(row["status"]),
        created_at=row["created_at"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        error=row["error"],
        summary=summary,
        top_findings=top_findings,
        findings_truncated=row["findings_truncated"] or False,
    )
    return job
