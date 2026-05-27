"""
Integration tests covering all 7 API routers.

Uses FastAPI TestClient with mocked service dependencies â€” no filesystem,
no database, no subprocess access required.

Run from inside backend/:
    python -m pytest tests/api/test_all_routers.py -v
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.server import create_app
from app.api.deps import (
    get_scan_service,
    get_quarantine_service,
    get_duplicate_service,
    get_scheduler_service,
    get_startup_analyzer,
    get_alert_store,
)
from app.api.schemas.scans import ScanJobResponse, ScanOptions
from app.api.schemas.duplicates import DuplicateScanJobResponse

NOW = datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Shared helpers â€” return real Pydantic objects so response validation passes
# ---------------------------------------------------------------------------
def _scan_response(**kwargs) -> ScanJobResponse:
    defaults = dict(
        id=str(uuid.uuid4()),
        status="pending",
        root="C:\\Temp",
        options=ScanOptions(),
        created_at=NOW,
    )
    defaults.update(kwargs)
    return ScanJobResponse(**defaults)


def _dup_response(**kwargs) -> DuplicateScanJobResponse:
    defaults = dict(
        id=str(uuid.uuid4()),
        status="completed",
        root="C:\\Temp",
        min_size_bytes=1,
        skip_hidden=False,
        created_at=NOW,
    )
    defaults.update(kwargs)
    return DuplicateScanJobResponse(**defaults)


def _scheduled_job_obj(job_id: str | None = None):
    job = MagicMock()
    job.id = job_id or str(uuid.uuid4())
    job.name = "Test job"
    job.task_type = "scan"
    job.schedule_type = "interval"
    job.schedule_config = {"minutes": 60}
    job.task_config = {"root": "C:\\Temp"}
    job.status = "active"
    job.created_at = NOW
    job.next_run = None
    job.last_run = None
    return job


def _alert_obj(alert_id: str | None = None):
    from app.alerts.models import DiskAlert
    return DiskAlert(
        id=alert_id or str(uuid.uuid4()),
        path="C:\\",
        threshold_pct=80.0,
        usage_pct=85.0,
        total_bytes=500_000_000_000,
        free_bytes=75_000_000_000,
        triggered_at=NOW,
        dismissed=False,
        dismissed_at=None,
    )


# ---------------------------------------------------------------------------
# â”€â”€ Health â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestHealth:
    @pytest.fixture
    def client(self):
        app = create_app()
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_health_ok(self, client):
        r = client.get("/health")
        assert r.status_code == 200

    def test_health_has_status(self, client):
        data = client.get("/health").json()
        assert "status" in data

    def test_health_returns_json(self, client):
        r = client.get("/health")
        assert r.headers["content-type"].startswith("application/json")


# ---------------------------------------------------------------------------
# â”€â”€ Scans â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestScans:
    @pytest.fixture
    def mock_scan_service(self):
        svc = MagicMock()
        svc.list_all = AsyncMock(return_value=[])
        svc.submit = AsyncMock(return_value=_scan_response())
        svc.get = AsyncMock(return_value=_scan_response())
        svc.cancel = AsyncMock()
        return svc

    @pytest.fixture
    def client(self, mock_scan_service):
        app = create_app()
        app.dependency_overrides[get_scan_service] = lambda: mock_scan_service
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_list_scans_empty(self, client, mock_scan_service):
        r = client.get("/scan")
        assert r.status_code == 200
        assert r.json() == []

    def test_create_scan_returns_202(self, client):
        r = client.post("/scan", json={"root": "C:\\Temp"})
        assert r.status_code == 202

    def test_create_scan_calls_service(self, client, mock_scan_service):
        client.post("/scan", json={"root": "C:\\Temp"})
        mock_scan_service.submit.assert_called_once()

    def test_create_scan_missing_root_returns_422(self, client):
        r = client.post("/scan", json={})
        assert r.status_code == 422

    def test_get_scan_calls_service(self, client, mock_scan_service):
        scan_id = str(uuid.uuid4())
        client.get(f"/scan/{scan_id}")
        mock_scan_service.get.assert_called_once_with(scan_id)

    def test_create_scan_returns_id(self, client):
        r = client.post("/scan", json={"root": "C:\\Temp"})
        assert "id" in r.json()


# ---------------------------------------------------------------------------
# â”€â”€ Quarantine â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestQuarantine:
    @pytest.fixture
    def mock_quarantine_service(self, tmp_path):
        from app.quarantine import QuarantineService
        return QuarantineService(tmp_path / "vault")

    @pytest.fixture
    def client(self, mock_quarantine_service):
        app = create_app()
        app.dependency_overrides[get_quarantine_service] = lambda: mock_quarantine_service
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_list_quarantine_empty(self, client):
        r = client.get("/quarantine")
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert data["items"] == []

    def test_list_quarantine_pagination(self, client):
        r = client.get("/quarantine?limit=10&offset=0")
        assert r.status_code == 200
        data = r.json()
        assert data["limit"] == 10
        assert data["offset"] == 0

    def test_quarantine_missing_file_returns_400(self, client):
        r = client.post("/quarantine", json={"path": "C:\\nonexistent\\does_not_exist.txt"})
        assert r.status_code == 400

    def test_restore_unknown_id_returns_404(self, client):
        r = client.post("/quarantine/nonexistent-id/restore", json={})
        assert r.status_code == 404

    def test_get_unknown_item_returns_404(self, client):
        r = client.get("/quarantine/nonexistent-id")
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# â”€â”€ Duplicates â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestDuplicates:
    @pytest.fixture
    def mock_dup_service(self):
        svc = MagicMock()
        svc.submit = AsyncMock(return_value=_dup_response())
        svc.get = AsyncMock(return_value=_dup_response())
        return svc

    @pytest.fixture
    def client(self, mock_dup_service):
        app = create_app()
        app.dependency_overrides[get_duplicate_service] = lambda: mock_dup_service
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_create_duplicate_scan_returns_202(self, client):
        r = client.post("/duplicates/scan", json={"root": "C:\\Temp"})
        assert r.status_code == 202

    def test_create_duplicate_scan_missing_root_returns_422(self, client):
        r = client.post("/duplicates/scan", json={})
        assert r.status_code == 422

    def test_create_duplicate_scan_calls_service(self, client, mock_dup_service):
        client.post("/duplicates/scan", json={"root": "C:\\Temp"})
        mock_dup_service.submit.assert_called_once()

    def test_create_duplicate_scan_returns_id(self, client):
        r = client.post("/duplicates/scan", json={"root": "C:\\Temp"})
        assert "id" in r.json()


# ---------------------------------------------------------------------------
# â”€â”€ Scheduler â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestScheduler:
    @pytest.fixture
    def mock_scheduler(self):
        job = _scheduled_job_obj()
        svc = MagicMock()
        svc.create_job = AsyncMock(return_value=job)
        svc.list_jobs = AsyncMock(return_value=[job])
        svc.get_job = AsyncMock(return_value=job)
        svc.trigger_now = AsyncMock()
        svc.pause_job = AsyncMock(return_value=job)
        svc.resume_job = AsyncMock(return_value=job)
        svc.delete_job = AsyncMock()
        svc.list_history = AsyncMock(return_value=[])
        return svc

    @pytest.fixture
    def client(self, mock_scheduler):
        app = create_app()
        app.dependency_overrides[get_scheduler_service] = lambda: mock_scheduler
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_list_jobs(self, client):
        r = client.get("/scheduler/jobs")
        assert r.status_code == 200
        data = r.json()
        assert "jobs" in data
        assert len(data["jobs"]) == 1

    def test_create_job_returns_201(self, client):
        r = client.post("/scheduler/create", json={
            "name": "Test",
            "task_type": "scan",
            "schedule_type": "interval",
            "schedule_config": {"minutes": 60},
            "task_config": {"root": "C:\\Temp"},
        })
        assert r.status_code == 201

    def test_create_job_missing_name_returns_422(self, client):
        r = client.post("/scheduler/create", json={
            "task_type": "scan",
            "schedule_type": "interval",
            "schedule_config": {"minutes": 60},
            "task_config": {"root": "C:\\Temp"},
        })
        assert r.status_code == 422

    def test_trigger_job_returns_202(self, client, mock_scheduler):
        job_id = str(uuid.uuid4())
        r = client.post(f"/scheduler/jobs/{job_id}/run")
        assert r.status_code == 202

    def test_pause_job(self, client, mock_scheduler):
        job_id = str(uuid.uuid4())
        r = client.patch(f"/scheduler/jobs/{job_id}/pause", json={"paused": True})
        assert r.status_code == 200

    def test_delete_job_returns_204(self, client, mock_scheduler):
        job_id = str(uuid.uuid4())
        r = client.delete(f"/scheduler/jobs/{job_id}")
        assert r.status_code == 204

    def test_scheduler_503_without_db(self):
        with patch("app.api.lifespan.DATABASE_URL", None):
            app = create_app()
            with TestClient(app, raise_server_exceptions=False) as c:
                r = c.get("/scheduler/jobs")
        assert r.status_code == 503


# ---------------------------------------------------------------------------
# â”€â”€ Startup â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestStartup:
    @pytest.fixture
    def mock_analyzer(self):
        analyzer = MagicMock()
        analyzer.analyze = AsyncMock(return_value=[])
        analyzer.get_results.return_value = []
        analyzer.get_heavy.return_value = []
        analyzer.get_suspicious.return_value = []
        analyzer.summary.return_value = {
            "total_entries": 0,
            "heavy_count": 0,
            "suspicious_count": 0,
            "system_critical": 0,
            "optional_count": 0,
            "analyzed_at": None,
        }
        return analyzer

    @pytest.fixture
    def client(self, mock_analyzer):
        app = create_app()
        app.dependency_overrides[get_startup_analyzer] = lambda: mock_analyzer
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_analyze_returns_200(self, client):
        r = client.get("/startup/analyze")
        assert r.status_code == 200

    def test_analyze_response_shape(self, client):
        data = client.get("/startup/analyze").json()
        assert "entries" in data
        assert "summary" in data

    def test_results_returns_200(self, client):
        r = client.get("/startup/results")
        assert r.status_code == 200

    def test_heavy_returns_200(self, client):
        r = client.get("/startup/heavy")
        assert r.status_code == 200

    def test_suspicious_returns_200(self, client):
        r = client.get("/startup/suspicious")
        assert r.status_code == 200

    def test_heavy_response_has_count(self, client):
        data = client.get("/startup/heavy").json()
        assert "count" in data
        assert "entries" in data


# ---------------------------------------------------------------------------
# â”€â”€ Alerts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestAlerts:
    @pytest.fixture
    def alert(self):
        return _alert_obj()

    @pytest.fixture
    def mock_alert_store(self, alert):
        store = MagicMock()
        store.list_active = AsyncMock(return_value=[alert])
        store.list_all = AsyncMock(return_value=[alert])
        store.dismiss = AsyncMock(return_value=alert)
        store.dismiss_all = AsyncMock(return_value=1)
        return store

    @pytest.fixture
    def client(self, mock_alert_store):
        app = create_app()
        app.dependency_overrides[get_alert_store] = lambda: mock_alert_store
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    def test_list_alerts_active_only(self, client, mock_alert_store):
        r = client.get("/alerts")
        assert r.status_code == 200
        mock_alert_store.list_active.assert_called_once()

    def test_list_alerts_include_dismissed(self, client, mock_alert_store):
        r = client.get("/alerts?include_dismissed=true")
        assert r.status_code == 200
        mock_alert_store.list_all.assert_called_once()

    def test_list_alerts_response_shape(self, client):
        r = client.get("/alerts")
        data = r.json()
        assert "alerts" in data
        assert "count" in data
        assert "active_count" in data

    def test_dismiss_alert(self, client, mock_alert_store, alert):
        r = client.patch(f"/alerts/{alert.id}/dismiss")
        assert r.status_code == 200
        mock_alert_store.dismiss.assert_called_once_with(alert.id)

    def test_dismiss_all_alerts(self, client, mock_alert_store):
        r = client.post("/alerts/dismiss-all")
        assert r.status_code == 200
        assert r.json()["dismissed"] == 1

    def test_alerts_503_without_db(self):
        with patch("app.api.lifespan.DATABASE_URL", None):
            app = create_app()
            with TestClient(app, raise_server_exceptions=False) as c:
                r = c.get("/alerts")
        assert r.status_code == 503


# ---------------------------------------------------------------------------
# â”€â”€ Rate limiting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# ---------------------------------------------------------------------------
class TestRateLimiting:
    @pytest.fixture
    def mock_scan_service(self):
        svc = MagicMock()
        svc.submit = AsyncMock(return_value=_scan_response())
        return svc

    @pytest.fixture
    def client(self, mock_scan_service):
        app = create_app()
        app.dependency_overrides[get_scan_service] = lambda: mock_scan_service
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c

    def test_scan_rate_limit_triggers(self, client):
        responses = [
            client.post("/scan", json={"root": "C:\\Temp"})
            for _ in range(31)
        ]
        assert any(r.status_code == 429 for r in responses), \
            "Expected 429 after exceeding 30/minute limit"

    def test_rate_limit_response_is_json(self, client):
        for _ in range(31):
            r = client.post("/scan", json={"root": "C:\\Temp"})
            if r.status_code == 429:
                assert r.headers["content-type"].startswith("application/json")
                return
        pytest.fail("Rate limit was never triggered")
