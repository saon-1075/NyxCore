"""Disk usage threshold checker — read-only, no writes."""
from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timezone

from app.alerts.models import DiskAlert


def check_disk_thresholds(paths: list[str], threshold_pct: float) -> list[DiskAlert]:
    """Return a DiskAlert for each path whose usage_pct >= threshold_pct."""
    alerts: list[DiskAlert] = []
    for path in paths:
        try:
            usage = shutil.disk_usage(path)
            used_pct = (usage.used / usage.total) * 100.0
            if used_pct >= threshold_pct:
                alerts.append(DiskAlert(
                    id=str(uuid.uuid4()),
                    path=path,
                    threshold_pct=threshold_pct,
                    usage_pct=round(used_pct, 1),
                    total_bytes=usage.total,
                    free_bytes=usage.free,
                    triggered_at=datetime.now(tz=timezone.utc),
                    dismissed=False,
                    dismissed_at=None,
                ))
        except OSError:
            pass  # path unavailable or not a mountpoint — silently skip
    return alerts
