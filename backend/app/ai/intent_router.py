"""Maps parsed intent actions to NyxCore service calls."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.alerts import AlertStore
from app.api.schemas.duplicates import DuplicateScanRequest
from app.api.schemas.scans import ScanCreateRequest
from app.api.services.duplicate_service import DuplicateService
from app.api.services.scan_service import ScanService
from app.quarantine import QuarantineService
from app.scheduler import SchedulerService
from app.startup_analyzer import StartupAnalyzer


class IntentRouter:
    """Executes a validated intent against the appropriate NyxCore service."""

    def __init__(
        self,
        scan_service: ScanService,
        duplicate_service: DuplicateService,
        quarantine_service: QuarantineService,
        scheduler_service: SchedulerService | None,
        startup_analyzer: StartupAnalyzer,
        alert_store: AlertStore | None,
    ) -> None:
        self._scans = scan_service
        self._dupes = duplicate_service
        self._quarantine = quarantine_service
        self._scheduler = scheduler_service
        self._startup = startup_analyzer
        self._alerts = alert_store

    async def execute(self, action: str, params: dict[str, Any]) -> Any:
        """
        Execute the given action with the provided params.
        Returns a JSON-serialisable result (dict, list, or None).
        Raises ValueError for unknown actions or missing services.
        """
        handler = _DISPATCH.get(action)
        if handler is None:
            raise ValueError(f"Unknown action: {action!r}")
        return await handler(self, params)

    # ------------------------------------------------------------------
    # Scan handlers
    # ------------------------------------------------------------------

    async def _scan_start(self, p: dict) -> Any:
        req = ScanCreateRequest(root=p["root"])
        result = await self._scans.submit(req)
        return result.model_dump(mode="json")

    async def _scan_list(self, p: dict) -> Any:
        results = await self._scans.list_all()
        return [r.model_dump(mode="json") for r in results]

    async def _scan_get(self, p: dict) -> Any:
        result = await self._scans.get(p["scan_id"])
        return result.model_dump(mode="json")

    async def _scan_cancel(self, p: dict) -> Any:
        result = await self._scans.cancel(p["scan_id"])
        return result.model_dump(mode="json")

    # ------------------------------------------------------------------
    # Quarantine handlers
    # ------------------------------------------------------------------

    async def _quarantine_list(self, p: dict) -> Any:
        from app.quarantine.models import QuarantineStatus
        status = None
        if p.get("status"):
            try:
                status = QuarantineStatus(p["status"])
            except ValueError:
                pass
        items = self._quarantine.list(status=status, limit=100, offset=0)
        return [_qi_to_dict(i) for i in items]

    async def _quarantine_get(self, p: dict) -> Any:
        from app.quarantine import ItemNotFound
        try:
            item = self._quarantine.get(p["item_id"])
            return _qi_to_dict(item)
        except ItemNotFound as exc:
            raise ValueError(str(exc)) from exc

    async def _quarantine_file(self, p: dict) -> Any:
        from app.quarantine import ProtectedPath, AlreadyQuarantined, QuarantineError
        try:
            item = self._quarantine.quarantine(
                Path(p["path"]),
                reason=p.get("reason") or "ai_request",
            )
            return _qi_to_dict(item)
        except (ProtectedPath, AlreadyQuarantined, QuarantineError) as exc:
            raise ValueError(str(exc)) from exc

    async def _quarantine_restore(self, p: dict) -> Any:
        from app.quarantine import ItemNotFound, QuarantineError
        try:
            target = Path(p["target"]) if p.get("target") else None
            self._quarantine.restore(p["item_id"], target=target)
            item = self._quarantine.get(p["item_id"])
            return _qi_to_dict(item)
        except ItemNotFound as exc:
            raise ValueError(str(exc)) from exc
        except QuarantineError as exc:
            raise ValueError(str(exc)) from exc

    async def _quarantine_purge(self, p: dict) -> Any:
        from app.quarantine import ItemNotFound, QuarantineError
        item_id = p["item_id"]
        try:
            self._quarantine.purge(item_id, confirm_token=item_id, reason="ai_request")
            return {"purged": True, "item_id": item_id}
        except ItemNotFound as exc:
            raise ValueError(str(exc)) from exc
        except QuarantineError as exc:
            raise ValueError(str(exc)) from exc

    # ------------------------------------------------------------------
    # Duplicates handlers
    # ------------------------------------------------------------------

    async def _duplicates_scan(self, p: dict) -> Any:
        req = DuplicateScanRequest(
            root_path=p["root"],
            min_size_mb=float(p.get("min_size_mb") or 1),
        )
        result = await self._dupes.submit(req)
        return result.model_dump(mode="json")

    async def _duplicates_get(self, p: dict) -> Any:
        result = await self._dupes.get(p["scan_id"])
        return result.model_dump(mode="json")

    # ------------------------------------------------------------------
    # Startup handlers
    # ------------------------------------------------------------------

    async def _startup_analyze(self, p: dict) -> Any:
        entries = await self._startup.analyze()
        return {
            "summary": self._startup.summary(),
            "entry_count": len(entries),
            "entries": [_entry_to_dict(e) for e in entries[:20]],
        }

    async def _startup_results(self, p: dict) -> Any:
        entries = self._startup.get_results()
        return {
            "summary": self._startup.summary(),
            "entry_count": len(entries),
            "entries": [_entry_to_dict(e) for e in entries[:20]],
        }

    async def _startup_heavy(self, p: dict) -> Any:
        threshold = float(p.get("threshold") or 0.55)
        entries = self._startup.get_heavy(threshold)
        return {"count": len(entries), "entries": [_entry_to_dict(e) for e in entries]}

    async def _startup_suspicious(self, p: dict) -> Any:
        threshold = float(p.get("threshold") or 0.40)
        entries = self._startup.get_suspicious(threshold)
        return {"count": len(entries), "entries": [_entry_to_dict(e) for e in entries]}

    # ------------------------------------------------------------------
    # Alerts handlers
    # ------------------------------------------------------------------

    async def _alerts_list(self, p: dict) -> Any:
        if self._alerts is None:
            raise ValueError("Alerts require database configuration.")
        include = bool(p.get("include_dismissed", False))
        alerts = await self._alerts.list_all() if include else await self._alerts.list_active()
        return [a.__dict__ for a in alerts]

    async def _alerts_dismiss(self, p: dict) -> Any:
        if self._alerts is None:
            raise ValueError("Alerts require database configuration.")
        updated = await self._alerts.dismiss(p["alert_id"])
        if updated is None:
            raise ValueError(f"Alert {p['alert_id']!r} not found.")
        return updated.__dict__

    async def _alerts_dismiss_all(self, p: dict) -> Any:
        if self._alerts is None:
            raise ValueError("Alerts require database configuration.")
        n = await self._alerts.dismiss_all()
        return {"dismissed": n}

    # ------------------------------------------------------------------
    # Scheduler handlers
    # ------------------------------------------------------------------

    async def _scheduler_list(self, p: dict) -> Any:
        if self._scheduler is None:
            raise ValueError("Scheduler requires database configuration.")
        jobs = await self._scheduler.list_jobs()
        return [j.__dict__ for j in jobs]

    async def _scheduler_get(self, p: dict) -> Any:
        if self._scheduler is None:
            raise ValueError("Scheduler requires database configuration.")
        job = await self._scheduler.get_job(p["job_id"])
        runs = await self._scheduler.list_history(p["job_id"], limit=5)
        return {**job.__dict__, "recent_runs": [r.__dict__ for r in runs]}

    async def _scheduler_trigger(self, p: dict) -> Any:
        if self._scheduler is None:
            raise ValueError("Scheduler requires database configuration.")
        await self._scheduler.trigger_now(p["job_id"])
        return {"triggered": True, "job_id": p["job_id"]}

    async def _scheduler_create(self, p: dict) -> Any:
        if self._scheduler is None:
            raise ValueError("Scheduler requires database configuration.")
        job = await self._scheduler.create_job(
            name=p["name"],
            task_type=p["task_type"],
            schedule_type=p["schedule_type"],
            schedule_config=p["schedule_config"],
            task_config=p["task_config"],
        )
        return job.__dict__

    async def _scheduler_delete(self, p: dict) -> Any:
        if self._scheduler is None:
            raise ValueError("Scheduler requires database configuration.")
        await self._scheduler.delete_job(p["job_id"])
        return {"deleted": True, "job_id": p["job_id"]}


# ------------------------------------------------------------------
# Dispatch table
# ------------------------------------------------------------------

_DISPATCH = {
    "scan_start":           IntentRouter._scan_start,
    "scan_list":            IntentRouter._scan_list,
    "scan_get":             IntentRouter._scan_get,
    "scan_cancel":          IntentRouter._scan_cancel,
    "quarantine_list":      IntentRouter._quarantine_list,
    "quarantine_get":       IntentRouter._quarantine_get,
    "quarantine_file":      IntentRouter._quarantine_file,
    "quarantine_restore":   IntentRouter._quarantine_restore,
    "quarantine_purge":     IntentRouter._quarantine_purge,
    "duplicates_scan":      IntentRouter._duplicates_scan,
    "duplicates_get":       IntentRouter._duplicates_get,
    "startup_analyze":      IntentRouter._startup_analyze,
    "startup_results":      IntentRouter._startup_results,
    "startup_heavy":        IntentRouter._startup_heavy,
    "startup_suspicious":   IntentRouter._startup_suspicious,
    "alerts_list":          IntentRouter._alerts_list,
    "alerts_dismiss":       IntentRouter._alerts_dismiss,
    "alerts_dismiss_all":   IntentRouter._alerts_dismiss_all,
    "scheduler_list":       IntentRouter._scheduler_list,
    "scheduler_get":        IntentRouter._scheduler_get,
    "scheduler_trigger":    IntentRouter._scheduler_trigger,
    "scheduler_create":     IntentRouter._scheduler_create,
    "scheduler_delete":     IntentRouter._scheduler_delete,
}


# ------------------------------------------------------------------
# Serialisation helpers
# ------------------------------------------------------------------

def _qi_to_dict(item: Any) -> dict:
    return {
        "id": item.id,
        "original_path": item.original_path,
        "original_size_bytes": item.original_size_bytes,
        "status": item.status.value if hasattr(item.status, "value") else item.status,
        "quarantined_at": str(item.quarantined_at),
        "reason": item.reason,
        "risk_score": item.risk_score,
        "category": item.category,
    }


def _entry_to_dict(e: Any) -> dict:
    return {
        "name": getattr(e, "name", ""),
        "executable_path": getattr(e, "executable_path", ""),
        "impact_level": getattr(e, "impact_level", ""),
        "impact_score": getattr(e, "impact_score", 0),
        "risk_score": getattr(e, "risk_score", 0),
        "risk_flags": getattr(e, "risk_flags", []),
        "is_system_critical": getattr(e, "is_system_critical", False),
        "category": getattr(e, "category", ""),
        "recommendation": getattr(e, "recommendation", ""),
        "location": getattr(e, "location", ""),
    }
