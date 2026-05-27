"""
API-level tests for the /startup router.

Uses FastAPI TestClient with a fully mocked StartupAnalyzer injected via
dependency override — no registry access, no filesystem, no subprocess.

Run from inside backend/:
    python -m pytest tests/api/test_startup_api.py -v
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.startup_analyzer.models import (
    ImpactLevel,
    StartupCategory,
    StartupLocation,
)
from tests.startup_analyzer.conftest import make_entry


# ---------------------------------------------------------------------------
# App fixture
# ---------------------------------------------------------------------------
@pytest.fixture
def mock_analyzer():
    """A fully mocked StartupAnalyzer with controllable returns."""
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
def client(mock_analyzer):
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from app.api.routers.startup import router
    from app.api.deps import get_startup_analyzer

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_startup_analyzer] = lambda: mock_analyzer

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------------------
# Helper: build a scored entry for API shape testing
# ---------------------------------------------------------------------------
def _scored_entry(**kwargs):
    e = make_entry(
        impact_score=0.65,
        impact_level=ImpactLevel.HIGH,
        risk_score=0.10,
        category=StartupCategory.HEAVY_STARTUP,
        **kwargs,
    )
    e.recommendation = "High startup impact — consider disabling"
    e.recommendation_reason = "Adds 65% overhead at boot."
    return e


# ---------------------------------------------------------------------------
# GET /startup/analyze
# ---------------------------------------------------------------------------
class TestAnalyzeEndpoint:
    def test_200_on_success(self, client, mock_analyzer):
        response = client.get("/startup/analyze")
        assert response.status_code == 200

    def test_calls_analyzer_analyze(self, client, mock_analyzer):
        client.get("/startup/analyze")
        mock_analyzer.analyze.assert_awaited_once()

    def test_response_shape(self, client, mock_analyzer):
        response = client.get("/startup/analyze")
        data = response.json()
        assert "summary" in data
        assert "entries" in data
        assert isinstance(data["entries"], list)

    def test_summary_fields_present(self, client, mock_analyzer):
        response = client.get("/startup/analyze")
        summary = response.json()["summary"]
        for field in ("total_entries", "heavy_count", "suspicious_count",
                      "system_critical", "optional_count", "analyzed_at"):
            assert field in summary, f"Missing summary field: {field}"

    def test_entry_fields_present(self, client, mock_analyzer):
        entry = _scored_entry()
        mock_analyzer.analyze = AsyncMock(return_value=[entry])
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        response = client.get("/startup/analyze")
        assert response.status_code == 200
        item = response.json()["entries"][0]
        for field in (
            "entry_id", "name", "executable_path", "raw_command", "arguments",
            "location", "is_enabled", "publisher", "file_size_bytes", "file_exists",
            "impact_score", "impact_level", "risk_score", "risk_flags",
            "is_system_critical", "category", "recommendation", "recommendation_reason",
        ):
            assert field in item, f"Missing entry field: {field}"

    def test_empty_entries_list(self, client, mock_analyzer):
        mock_analyzer.analyze = AsyncMock(return_value=[])
        response = client.get("/startup/analyze")
        assert response.json()["entries"] == []
        assert response.json()["summary"]["total_entries"] == 0

    def test_multiple_entries_returned(self, client, mock_analyzer):
        entries = [_scored_entry(name=f"App{i}") for i in range(5)]
        mock_analyzer.analyze = AsyncMock(return_value=entries)
        mock_analyzer.summary.return_value = {
            "total_entries": 5, "heavy_count": 5, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        response = client.get("/startup/analyze")
        assert len(response.json()["entries"]) == 5

    def test_content_type_is_json(self, client):
        response = client.get("/startup/analyze")
        assert "application/json" in response.headers["content-type"]


# ---------------------------------------------------------------------------
# GET /startup/results
# ---------------------------------------------------------------------------
class TestResultsEndpoint:
    def test_200_on_success(self, client):
        response = client.get("/startup/results")
        assert response.status_code == 200

    def test_does_not_trigger_analyze(self, client, mock_analyzer):
        client.get("/startup/results")
        mock_analyzer.analyze.assert_not_awaited()

    def test_returns_cached_entries(self, client, mock_analyzer):
        entry = _scored_entry(name="CachedApp")
        mock_analyzer.get_results.return_value = [entry]
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        response = client.get("/startup/results")
        names = [e["name"] for e in response.json()["entries"]]
        assert "CachedApp" in names

    def test_empty_before_analyze(self, client, mock_analyzer):
        mock_analyzer.get_results.return_value = []
        response = client.get("/startup/results")
        assert response.json()["entries"] == []


# ---------------------------------------------------------------------------
# GET /startup/heavy
# ---------------------------------------------------------------------------
class TestHeavyEndpoint:
    def test_200_on_success(self, client):
        response = client.get("/startup/heavy")
        assert response.status_code == 200

    def test_response_shape(self, client):
        response = client.get("/startup/heavy")
        data = response.json()
        assert "count" in data
        assert "entries" in data

    def test_count_matches_entries_length(self, client, mock_analyzer):
        entries = [_scored_entry(name=f"Heavy{i}") for i in range(3)]
        mock_analyzer.get_heavy.return_value = entries
        response = client.get("/startup/heavy")
        data = response.json()
        assert data["count"] == 3
        assert len(data["entries"]) == 3

    def test_default_threshold_passed_to_analyzer(self, client, mock_analyzer):
        client.get("/startup/heavy")
        mock_analyzer.get_heavy.assert_called_once_with(0.55)

    def test_custom_threshold_query_param(self, client, mock_analyzer):
        client.get("/startup/heavy?threshold=0.75")
        mock_analyzer.get_heavy.assert_called_once_with(0.75)

    def test_invalid_threshold_non_numeric(self, client):
        response = client.get("/startup/heavy?threshold=abc")
        assert response.status_code == 422

    def test_empty_result_when_nothing_heavy(self, client, mock_analyzer):
        mock_analyzer.get_heavy.return_value = []
        response = client.get("/startup/heavy")
        data = response.json()
        assert data["count"] == 0
        assert data["entries"] == []

    def test_threshold_zero_passed_to_analyzer(self, client, mock_analyzer):
        mock_analyzer.get_heavy.return_value = []
        client.get("/startup/heavy?threshold=0.0")
        mock_analyzer.get_heavy.assert_called_once_with(0.0)


# ---------------------------------------------------------------------------
# GET /startup/suspicious
# ---------------------------------------------------------------------------
class TestSuspiciousEndpoint:
    def test_200_on_success(self, client):
        response = client.get("/startup/suspicious")
        assert response.status_code == 200

    def test_response_shape(self, client):
        data = client.get("/startup/suspicious").json()
        assert "count" in data
        assert "entries" in data

    def test_count_matches_entries_length(self, client, mock_analyzer):
        entries = [
            make_entry(name="Malware1", risk_score=0.90),
            make_entry(name="Malware2", risk_score=0.75),
        ]
        for e in entries:
            e.recommendation = "Investigate"
            e.recommendation_reason = "Suspicious"
        mock_analyzer.get_suspicious.return_value = entries
        data = client.get("/startup/suspicious").json()
        assert data["count"] == 2
        assert len(data["entries"]) == 2

    def test_default_threshold_passed_to_analyzer(self, client, mock_analyzer):
        client.get("/startup/suspicious")
        mock_analyzer.get_suspicious.assert_called_once_with(0.40)

    def test_custom_threshold_query_param(self, client, mock_analyzer):
        client.get("/startup/suspicious?threshold=0.60")
        mock_analyzer.get_suspicious.assert_called_once_with(0.60)

    def test_invalid_threshold_string(self, client):
        response = client.get("/startup/suspicious?threshold=high")
        assert response.status_code == 422

    def test_empty_when_nothing_suspicious(self, client, mock_analyzer):
        mock_analyzer.get_suspicious.return_value = []
        data = client.get("/startup/suspicious").json()
        assert data["count"] == 0

    def test_risk_flags_included_in_response(self, client, mock_analyzer):
        e = make_entry(
            name="SuspApp",
            risk_score=0.75,
            risk_flags=["executable not found on disk", "executable in temporary directory"],
        )
        e.recommendation = "Investigate before taking action"
        e.recommendation_reason = "Suspicious characteristics detected."
        e.category = StartupCategory.SUSPICIOUS
        mock_analyzer.get_suspicious.return_value = [e]
        data = client.get("/startup/suspicious").json()
        item = data["entries"][0]
        assert "executable not found on disk" in item["risk_flags"]


# ---------------------------------------------------------------------------
# Error handling and edge cases
# ---------------------------------------------------------------------------
class TestApiErrorHandling:
    def test_analyze_exception_returns_500(self, client, mock_analyzer):
        mock_analyzer.analyze = AsyncMock(side_effect=RuntimeError("scan exploded"))
        response = client.get("/startup/analyze")
        assert response.status_code == 500

    def test_results_exception_returns_500(self, client, mock_analyzer):
        mock_analyzer.get_results.side_effect = RuntimeError("cache error")
        response = client.get("/startup/results")
        assert response.status_code == 500

    def test_threshold_negative_rejected(self, client):
        response = client.get("/startup/heavy?threshold=-0.1")
        assert response.status_code == 422

    def test_threshold_greater_than_1_rejected(self, client):
        response = client.get("/startup/heavy?threshold=1.1")
        assert response.status_code == 422

    def test_threshold_exactly_0_accepted(self, client, mock_analyzer):
        mock_analyzer.get_heavy.return_value = []
        response = client.get("/startup/heavy?threshold=0.0")
        assert response.status_code == 200

    def test_threshold_exactly_1_accepted(self, client, mock_analyzer):
        mock_analyzer.get_heavy.return_value = []
        response = client.get("/startup/heavy?threshold=1.0")
        assert response.status_code == 200

    def test_unknown_route_returns_404(self, client):
        response = client.get("/startup/nonexistent")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Response field type validation
# ---------------------------------------------------------------------------
class TestResponseFieldTypes:
    def test_impact_score_is_float(self, client, mock_analyzer):
        entry = _scored_entry()
        mock_analyzer.analyze = AsyncMock(return_value=[entry])
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        item = client.get("/startup/analyze").json()["entries"][0]
        assert isinstance(item["impact_score"], float)
        assert 0.0 <= item["impact_score"] <= 1.0

    def test_risk_score_is_float(self, client, mock_analyzer):
        entry = _scored_entry()
        mock_analyzer.analyze = AsyncMock(return_value=[entry])
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        item = client.get("/startup/analyze").json()["entries"][0]
        assert isinstance(item["risk_score"], float)
        assert 0.0 <= item["risk_score"] <= 1.0

    def test_is_system_critical_is_bool(self, client, mock_analyzer):
        entry = _scored_entry()
        mock_analyzer.analyze = AsyncMock(return_value=[entry])
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        item = client.get("/startup/analyze").json()["entries"][0]
        assert isinstance(item["is_system_critical"], bool)

    def test_risk_flags_is_list(self, client, mock_analyzer):
        entry = _scored_entry()
        mock_analyzer.analyze = AsyncMock(return_value=[entry])
        mock_analyzer.summary.return_value = {
            "total_entries": 1, "heavy_count": 1, "suspicious_count": 0,
            "system_critical": 0, "optional_count": 0, "analyzed_at": None,
        }
        item = client.get("/startup/analyze").json()["entries"][0]
        assert isinstance(item["risk_flags"], list)
