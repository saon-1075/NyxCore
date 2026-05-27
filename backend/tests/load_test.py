"""
Load test for SmartClean backend.

Hammers read-only + lightweight endpoints concurrently to check for:
- Memory leaks / crashes under concurrent requests
- Correct responses under load
- Rate limiting behaviour on scan endpoint

Usage:
    python -m pytest tests/load_test.py -v -s
    or run directly:
    python tests/load_test.py
"""
from __future__ import annotations

import asyncio
import statistics
import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

# ---------------------------------------------------------------------------
# Start a live test server in-process
# ---------------------------------------------------------------------------
import uvicorn
import threading

from app.api.server import create_app
from app.api.deps import get_scan_service, get_startup_analyzer, get_alert_store
from app.api.schemas.scans import ScanJobResponse, ScanOptions
from datetime import datetime, timezone

NOW = datetime.now(timezone.utc)

PORT = 18765
BASE_URL = f"http://127.0.0.1:{PORT}"


def _make_mock_scan_service():
    svc = MagicMock()
    svc.list_all = AsyncMock(return_value=[])
    svc.submit = AsyncMock(return_value=ScanJobResponse(
        id="test-id", status="pending", root="C:\\Temp",
        options=ScanOptions(), created_at=NOW,
    ))
    svc.get = AsyncMock(return_value=ScanJobResponse(
        id="test-id", status="completed", root="C:\\Temp",
        options=ScanOptions(), created_at=NOW,
    ))
    return svc


def _make_mock_analyzer():
    analyzer = MagicMock()
    analyzer.analyze = AsyncMock(return_value=[])
    analyzer.get_results.return_value = []
    analyzer.get_heavy.return_value = []
    analyzer.get_suspicious.return_value = []
    analyzer.summary.return_value = {
        "total_entries": 0, "heavy_count": 0, "suspicious_count": 0,
        "system_critical": 0, "optional_count": 0, "analyzed_at": None,
    }
    return analyzer


@pytest.fixture(scope="module")
def live_server():
    with patch("app.api.lifespan.DATABASE_URL", None):
        app = create_app()
    app.dependency_overrides[get_scan_service] = _make_mock_scan_service
    app.dependency_overrides[get_startup_analyzer] = _make_mock_analyzer

    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    # Wait for server to be ready
    for _ in range(30):
        try:
            httpx.get(f"{BASE_URL}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.1)
    yield BASE_URL
    server.should_exit = True


# ---------------------------------------------------------------------------
# Load test helpers
# ---------------------------------------------------------------------------
async def _fire_requests(client: httpx.AsyncClient, method: str, url: str,
                          count: int, json=None) -> list[int]:
    tasks = [
        client.request(method, url, json=json)
        for _ in range(count)
    ]
    responses = await asyncio.gather(*tasks, return_exceptions=True)
    return [r.status_code if isinstance(r, httpx.Response) else 0 for r in responses]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestLoadReadEndpoints:
    @pytest.mark.asyncio
    async def test_health_50_concurrent(self, live_server):
        async with httpx.AsyncClient(base_url=live_server) as client:
            codes = await _fire_requests(client, "GET", "/health", 50)
        assert all(c == 200 for c in codes), f"Non-200 responses: {[c for c in codes if c != 200]}"

    @pytest.mark.asyncio
    async def test_scan_list_50_concurrent(self, live_server):
        async with httpx.AsyncClient(base_url=live_server) as client:
            codes = await _fire_requests(client, "GET", "/scan", 50)
        assert all(c == 200 for c in codes), f"Non-200 responses: {[c for c in codes if c != 200]}"

    @pytest.mark.asyncio
    async def test_quarantine_list_50_concurrent(self, live_server):
        async with httpx.AsyncClient(base_url=live_server) as client:
            codes = await _fire_requests(client, "GET", "/quarantine", 50)
        assert all(c == 200 for c in codes)

    @pytest.mark.asyncio
    async def test_startup_heavy_50_concurrent(self, live_server):
        async with httpx.AsyncClient(base_url=live_server) as client:
            codes = await _fire_requests(client, "GET", "/startup/heavy", 50)
        assert all(c == 200 for c in codes)


class TestLoadMutationEndpoints:
    @pytest.mark.asyncio
    async def test_scan_submit_rate_limited(self, live_server):
        """POST /scan is limited to 30/minute — 35 rapid requests should yield 429s."""
        async with httpx.AsyncClient(base_url=live_server) as client:
            codes = await _fire_requests(
                client, "POST", "/scan",
                count=35, json={"root": "C:\\Temp"},
            )
        assert 429 in codes, "Rate limit should have triggered with 35 rapid POSTs"
        ok_count = codes.count(202)
        limited_count = codes.count(429)
        print(f"\n  POST /scan: {ok_count}x 202, {limited_count}x 429 (expected <=30 ok)")
        assert ok_count <= 30


class TestResponseTimes:
    @pytest.mark.asyncio
    async def test_health_p99_under_100ms(self, live_server):
        """Health endpoint should respond in <100ms p99 under load."""
        async with httpx.AsyncClient(base_url=live_server) as client:
            times = []
            for _ in range(100):
                t0 = time.perf_counter()
                await client.get("/health")
                times.append((time.perf_counter() - t0) * 1000)

        p50 = statistics.median(times)
        p99 = sorted(times)[98]
        print(f"\n  GET /health — p50: {p50:.1f}ms, p99: {p99:.1f}ms")
        assert p99 < 100, f"p99 response time {p99:.1f}ms exceeds 100ms"

    @pytest.mark.asyncio
    async def test_scan_list_p99_under_200ms(self, live_server):
        """Scan list (in-memory) should respond in <200ms p99."""
        async with httpx.AsyncClient(base_url=live_server) as client:
            times = []
            for _ in range(50):
                t0 = time.perf_counter()
                await client.get("/scan")
                times.append((time.perf_counter() - t0) * 1000)

        p99 = sorted(times)[48]
        print(f"\n  GET /scan — p99: {p99:.1f}ms")
        assert p99 < 200, f"p99 {p99:.1f}ms exceeds 200ms"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
