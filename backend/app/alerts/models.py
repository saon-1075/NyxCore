"""Domain models for disk threshold alerts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class DiskAlert:
    id: str
    path: str
    threshold_pct: float
    usage_pct: float
    total_bytes: int
    free_bytes: int
    triggered_at: datetime
    dismissed: bool
    dismissed_at: Optional[datetime]
