"""POST /quarantine, GET /quarantine, restore, purge."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.deps import get_quarantine_service
from app.api.ratelimit import limiter
from app.api.errors import BadRequest, NotFound
from app.api.schemas.common import ErrorResponse
from app.api.schemas.quarantine import (
    QuarantineCreateRequest,
    QuarantineItemResponse,
    QuarantineListResponse,
    QuarantinePurgeRequest,
    QuarantineRestoreRequest,
)
from app.quarantine import (
    AlreadyQuarantined,
    ChecksumMismatch,
    ItemNotFound,
    ProtectedPath,
    PurgeConfirmationRequired,
    QuarantineError,
    QuarantineItem,
    QuarantineService,
    QuarantineStatus,
    TargetExists,
)

router = APIRouter(prefix="/quarantine", tags=["quarantine"])


def _to_response(item: QuarantineItem) -> QuarantineItemResponse:
    return QuarantineItemResponse(
        id=item.id,
        original_path=item.original_path,
        original_size_bytes=item.original_size_bytes,
        original_mtime=item.original_mtime,
        sha256=item.sha256,
        vault_path=item.vault_path,
        quarantined_at=item.quarantined_at,
        reason=item.reason,
        risk_score=item.risk_score,
        category=item.category,
        status=item.status.value,
        restored_at=item.restored_at,
        restored_to=item.restored_to,
        purged_at=item.purged_at,
        purge_reason=item.purge_reason,
    )


@router.post(
    "",
    response_model=QuarantineItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quarantine a file",
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse, "description": "Path is protected"},
        409: {"model": ErrorResponse, "description": "Already quarantined"},
    },
)
@limiter.limit("60/minute")
async def create_quarantine(
    request: Request,
    body: QuarantineCreateRequest,
    service: QuarantineService = Depends(get_quarantine_service),
) -> QuarantineItemResponse:
    try:
        item = service.quarantine(Path(body.path), reason=body.reason)
    except ProtectedPath as exc:
        raise BadRequest(str(exc)) from exc  # 400 (we don't expose 403 separately)
    except AlreadyQuarantined as exc:
        # Use the conflict status via HTTPException-style raise.
        from fastapi import HTTPException
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except QuarantineError as exc:
        raise BadRequest(str(exc)) from exc
    return _to_response(item)


@router.get(
    "",
    response_model=QuarantineListResponse,
    summary="List quarantine items (newest first)",
)
async def list_quarantine(
    status_filter: Optional[QuarantineStatus] = Query(
        None,
        alias="status",
        description="Filter by lifecycle status",
    ),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: QuarantineService = Depends(get_quarantine_service),
) -> QuarantineListResponse:
    items = service.list(status=status_filter, limit=limit, offset=offset)
    return QuarantineListResponse(
        items=[_to_response(i) for i in items],
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{item_id}",
    response_model=QuarantineItemResponse,
    responses={404: {"model": ErrorResponse}},
)
async def get_quarantine(
    item_id: str,
    service: QuarantineService = Depends(get_quarantine_service),
) -> QuarantineItemResponse:
    try:
        return _to_response(service.get(item_id))
    except ItemNotFound as exc:
        raise NotFound(str(exc)) from exc


@router.post(
    "/{item_id}/restore",
    response_model=QuarantineItemResponse,
    summary="Restore a held quarantine item back to disk",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Target already exists"},
        500: {"model": ErrorResponse, "description": "Vault corruption"},
    },
)
@limiter.limit("60/minute")
async def restore_quarantine(
    request: Request,
    item_id: str,
    body: QuarantineRestoreRequest,
    service: QuarantineService = Depends(get_quarantine_service),
) -> QuarantineItemResponse:
    try:
        target = Path(body.target) if body.target else None
        service.restore(item_id, target=target)
    except ItemNotFound as exc:
        raise NotFound(str(exc)) from exc
    except TargetExists as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ChecksumMismatch as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except QuarantineError as exc:
        raise BadRequest(str(exc)) from exc
    return _to_response(service.get(item_id))


@router.post(
    "/{item_id}/purge",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete a quarantined file (requires confirm_token)",
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
async def purge_quarantine(
    item_id: str,
    body: QuarantinePurgeRequest,
    service: QuarantineService = Depends(get_quarantine_service),
) -> Response:
    try:
        service.purge(
            item_id,
            confirm_token=body.confirm_token,
            reason=body.reason,
        )
    except PurgeConfirmationRequired as exc:
        raise BadRequest(str(exc)) from exc
    except ItemNotFound as exc:
        raise NotFound(str(exc)) from exc
    except QuarantineError as exc:
        raise BadRequest(str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
