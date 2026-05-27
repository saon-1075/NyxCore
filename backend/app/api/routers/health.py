"""GET /health â€” liveness probe."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.config import APP_VERSION
from app.api.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version=APP_VERSION)
