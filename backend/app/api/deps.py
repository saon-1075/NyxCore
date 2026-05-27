"""
Dependency providers for FastAPI routes.

Services live on ``app.state`` so they're constructed once at startup
(see ``lifespan.py``) and reused for every request. Routes pull them out
via ``Depends(get_scan_service)`` â€” that's the seam where a future test
can swap in a fake without monkeypatching.
"""
from __future__ import annotations

from fastapi import HTTPException, Request

from app.alerts import AlertStore
from app.api.services.duplicate_service import DuplicateService
from app.api.services.scan_service import ScanService
from app.quarantine import QuarantineService
from app.scheduler import SchedulerService
from app.startup_analyzer import StartupAnalyzer


def get_scan_service(request: Request) -> ScanService:
    return request.app.state.scan_service

def get_quarantine_service(request: Request) -> QuarantineService:
    return request.app.state.quarantine_service

def get_duplicate_service(request: Request) -> DuplicateService:
    return request.app.state.duplicate_service

def get_scheduler_service(request: Request) -> SchedulerService:
    svc = request.app.state.scheduler_service
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Scheduler requires SMARTCLEAN_DATABASE_URL â€” Postgres not configured",
        )
    return svc

def get_startup_analyzer(request: Request) -> StartupAnalyzer:
    return request.app.state.startup_analyzer

def get_alert_store(request: Request) -> AlertStore:
    store = request.app.state.alert_store
    if store is None:
        raise HTTPException(
            status_code=503,
            detail="Alerts require SMARTCLEAN_DATABASE_URL â€” Postgres not configured",
        )
    return store
