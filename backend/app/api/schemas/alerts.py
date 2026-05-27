"""Pydantic schemas for the /alerts endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DiskAlertResponse(BaseModel):
    id: str
    path: str
    threshold_pct: float
    usage_pct: float
    total_bytes: int
    free_bytes: int
    triggered_at: datetime
    dismissed: bool
    dismissed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AlertListResponse(BaseModel):
    alerts: list[DiskAlertResponse]
    count: int
    active_count: int


class DismissAllResponse(BaseModel):
    dismissed: int
