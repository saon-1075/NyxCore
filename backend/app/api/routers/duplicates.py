"""POST /duplicates/scan, GET /duplicates/results/{scan_id}"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import get_duplicate_service
from app.api.ratelimit import limiter
from app.api.schemas.common import ErrorResponse
from app.api.schemas.duplicates import DuplicateScanJobResponse, DuplicateScanRequest
from app.api.services.duplicate_service import DuplicateService

router = APIRouter(prefix="/duplicates", tags=["duplicates"])


@router.post(
    "/scan",
    response_model=DuplicateScanJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a duplicate-file scan",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid or inaccessible root path"},
        422: {"model": ErrorResponse, "description": "Request validation error"},
    },
)
@limiter.limit("20/minute")
async def create_duplicate_scan(
    request: Request,
    body: DuplicateScanRequest,
    service: DuplicateService = Depends(get_duplicate_service),
) -> DuplicateScanJobResponse:
    """
    Start a duplicate-file scan in the background.

    Returns **202 Accepted** with the new job's ``id`` and
    ``status="pending"``.  Poll ``GET /duplicates/results/{scan_id}``
    until ``status`` is ``completed`` (or ``failed``/``cancelled``).

    Duplicate groups are ordered highest-wasted-bytes first so the most
    impactful results appear at the top of the response.
    """
    return await service.submit(body)


@router.get(
    "/results/{scan_id}",
    response_model=DuplicateScanJobResponse,
    summary="Fetch duplicate scan results by id",
    responses={404: {"model": ErrorResponse, "description": "Scan job not found"}},
)
async def get_duplicate_scan(
    scan_id: str,
    service: DuplicateService = Depends(get_duplicate_service),
) -> DuplicateScanJobResponse:
    """
    Fetch status and results for a duplicate scan job.

    ``groups`` is populated once ``status="completed"`` (or ``"cancelled"``
    for partial results).  While ``status="running"`` the list is empty.
    """
    return await service.get(scan_id)
