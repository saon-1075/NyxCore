"""POST /scan, GET /scan/{id} â€” scan-job lifecycle endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import get_scan_service
from app.api.ratelimit import limiter
from app.api.schemas.common import ErrorResponse
from app.api.schemas.scans import ScanCreateRequest, ScanJobResponse
from app.api.services.scan_service import ScanService

router = APIRouter(prefix="/scan", tags=["scans"])


@router.get(
    "",
    response_model=list[ScanJobResponse],
    summary="List all scan jobs (newest first)",
)
async def list_scans(
    service: ScanService = Depends(get_scan_service),
) -> list[ScanJobResponse]:
    return await service.list_all()


@router.post(
    "",
    response_model=ScanJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a new scan job",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid root path"},
        422: {"model": ErrorResponse, "description": "Request validation error"},
    },
)
@limiter.limit("30/minute")
async def create_scan(
    request: Request,
    body: ScanCreateRequest,
    service: ScanService = Depends(get_scan_service),
) -> ScanJobResponse:
    """
    Kick off a scan in the background. Returns 202 Accepted with the new
    job's id and ``status="pending"``. Poll GET /scan/{id} for progress.
    """
    return await service.submit(body)


@router.get(
    "/{scan_id}",
    response_model=ScanJobResponse,
    summary="Fetch a scan job by id",
    responses={404: {"model": ErrorResponse}},
)
async def get_scan(
    scan_id: str,
    service: ScanService = Depends(get_scan_service),
) -> ScanJobResponse:
    return await service.get(scan_id)


@router.post(
    "/{scan_id}/cancel",
    response_model=ScanJobResponse,
    summary="Request cancellation of a running scan",
    responses={404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def cancel_scan(
    scan_id: str,
    service: ScanService = Depends(get_scan_service),
) -> ScanJobResponse:
    return await service.cancel(scan_id)
