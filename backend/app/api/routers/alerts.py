"""
/alerts router — Disk threshold alert endpoints.

Endpoints
---------
GET  /alerts                  List active (or all) alerts.
PATCH /alerts/{id}/dismiss    Dismiss a single alert.
POST  /alerts/dismiss-all     Dismiss every active alert.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.alerts import AlertStore
from app.alerts.models import DiskAlert
from app.api.deps import get_alert_store
from app.api.schemas.alerts import (
    AlertListResponse,
    DiskAlertResponse,
    DismissAllResponse,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _to_response(alert: DiskAlert) -> DiskAlertResponse:
    return DiskAlertResponse.model_validate(alert, from_attributes=True)


@router.get("", response_model=AlertListResponse)
async def list_alerts(
    include_dismissed: bool = Query(
        False, description="Set true to include already-dismissed alerts"
    ),
    store: AlertStore = Depends(get_alert_store),
) -> AlertListResponse:
    if include_dismissed:
        alerts = await store.list_all()
    else:
        alerts = await store.list_active()

    active_count = sum(1 for a in alerts if not a.dismissed)
    return AlertListResponse(
        alerts=[_to_response(a) for a in alerts],
        count=len(alerts),
        active_count=active_count,
    )


@router.patch("/{alert_id}/dismiss", response_model=DiskAlertResponse)
async def dismiss_alert(
    alert_id: str,
    store: AlertStore = Depends(get_alert_store),
) -> DiskAlertResponse:
    updated = await store.dismiss(alert_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"alert {alert_id!r} not found")
    return _to_response(updated)


@router.post("/dismiss-all", response_model=DismissAllResponse)
async def dismiss_all_alerts(
    store: AlertStore = Depends(get_alert_store),
) -> DismissAllResponse:
    n = await store.dismiss_all()
    return DismissAllResponse(dismissed=n)
