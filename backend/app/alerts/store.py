"""
Async PostgreSQL store for disk threshold alerts.

All public methods are async and acquire connections from the shared
asyncpg pool.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

import asyncpg

from app.alerts.models import DiskAlert

logger = logging.getLogger(__name__)


class AlertStore:
    """PostgreSQL persistence for DiskAlert records."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, alert: DiskAlert) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO disk_alerts
                  (id, path, threshold_pct, usage_pct, total_bytes, free_bytes,
                   triggered_at, dismissed, dismissed_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                ON CONFLICT (id) DO NOTHING
                """,
                alert.id,
                alert.path,
                alert.threshold_pct,
                alert.usage_pct,
                alert.total_bytes,
                alert.free_bytes,
                alert.triggered_at,
                alert.dismissed,
                alert.dismissed_at,
            )

    async def list_active(self) -> list[DiskAlert]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM disk_alerts WHERE dismissed = FALSE ORDER BY triggered_at DESC"
            )
        return [_row_to_alert(r) for r in rows]

    async def list_all(self, limit: int = 100) -> list[DiskAlert]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM disk_alerts ORDER BY triggered_at DESC LIMIT $1",
                limit,
            )
        return [_row_to_alert(r) for r in rows]

    async def dismiss(self, alert_id: str) -> Optional[DiskAlert]:
        now = datetime.now(tz=timezone.utc)
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE disk_alerts SET dismissed = TRUE, dismissed_at = $1 WHERE id = $2",
                now,
                alert_id,
            )
            row = await conn.fetchrow(
                "SELECT * FROM disk_alerts WHERE id = $1", alert_id
            )
        return _row_to_alert(row) if row else None

    async def dismiss_all(self) -> int:
        now = datetime.now(tz=timezone.utc)
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                "UPDATE disk_alerts SET dismissed = TRUE, dismissed_at = $1 WHERE dismissed = FALSE",
                now,
            )
        return int(result.split()[-1])  # "UPDATE N"


# ---------------------------------------------------------------------------
# Row â†’ domain model helper
# ---------------------------------------------------------------------------
def _row_to_alert(row: asyncpg.Record) -> DiskAlert:
    return DiskAlert(
        id=row["id"],
        path=row["path"],
        threshold_pct=row["threshold_pct"],
        usage_pct=row["usage_pct"],
        total_bytes=row["total_bytes"],
        free_bytes=row["free_bytes"],
        triggered_at=row["triggered_at"],
        dismissed=row["dismissed"],
        dismissed_at=row["dismissed_at"],
    )
