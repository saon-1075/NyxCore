"""
Unit tests for StartupAnalyzer orchestrator.

Covers: concurrency lock, caching, filtering, summary, and pipeline ordering.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.startup_analyzer.analyzer import StartupAnalyzer
from app.startup_analyzer.models import (
    ImpactLevel,
    StartupCategory,
    StartupLocation,
)
from tests.startup_analyzer.conftest import make_entry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_analyzer_with_entries(entries):
    """Return a StartupAnalyzer whose _run_sync returns the given entries."""
    analyzer = StartupAnalyzer()
    analyzer._run_sync = MagicMock(return_value=entries)
    return analyzer


# ---------------------------------------------------------------------------
# analyze()
# ---------------------------------------------------------------------------
class TestAnalyze:
    @pytest.mark.asyncio
    async def test_analyze_returns_entries(self):
        entries = [make_entry(name="Slack")]
        analyzer = _make_analyzer_with_entries(entries)
        result = await analyzer.analyze()
        assert result == entries

    @pytest.mark.asyncio
    async def test_analyze_populates_cache(self):
        entries = [make_entry(name="Slack")]
        analyzer = _make_analyzer_with_entries(entries)
        await analyzer.analyze()
        assert analyzer.get_results() == entries

    @pytest.mark.asyncio
    async def test_analyze_sets_analyzed_at(self):
        before = datetime.now(timezone.utc)
        analyzer = _make_analyzer_with_entries([])
        await analyzer.analyze()
        after = datetime.now(timezone.utc)
        assert analyzer.analyzed_at is not None
        assert before <= analyzer.analyzed_at <= after

    @pytest.mark.asyncio
    async def test_concurrent_analyze_serialized_by_lock(self):
        """The asyncio.Lock serializes concurrent analyze() calls — only one
        OS scan runs at a time. Both results will be valid (non-empty) lists
        and the cache reflects the last completed scan."""
        scan_count = 0

        def counting_run_sync():
            nonlocal scan_count
            scan_count += 1
            return [make_entry(name=f"App{scan_count}")]

        analyzer = StartupAnalyzer()
        analyzer._run_sync = counting_run_sync

        results = await asyncio.gather(
            analyzer.analyze(),
            analyzer.analyze(),
        )

        # Both results must be valid lists (lock serializes, not coalesces)
        assert isinstance(results[0], list)
        assert isinstance(results[1], list)
        # Exactly 2 scans must have run (serialized, not skipped)
        assert scan_count == 2
        # Cache must hold the result of the second scan
        assert analyzer.get_results()[0].name == "App2"

    @pytest.mark.asyncio
    async def test_analyze_always_rescans(self):
        """Calling analyze() twice must run _run_sync twice."""
        analyzer = StartupAnalyzer()
        call_log = []

        def fake_run():
            call_log.append(1)
            return []

        analyzer._run_sync = fake_run
        await analyzer.analyze()
        await analyzer.analyze()
        assert len(call_log) == 2


# ---------------------------------------------------------------------------
# get_results()
# ---------------------------------------------------------------------------
class TestGetResults:
    def test_returns_empty_before_analyze(self):
        analyzer = StartupAnalyzer()
        assert analyzer.get_results() == []

    def test_returns_cached_after_analyze(self):
        entries = [make_entry(name="App")]
        analyzer = _make_analyzer_with_entries(entries)
        asyncio.get_event_loop().run_until_complete(analyzer.analyze())
        assert analyzer.get_results() == entries

    def test_analyzed_at_none_before_run(self):
        analyzer = StartupAnalyzer()
        assert analyzer.analyzed_at is None


# ---------------------------------------------------------------------------
# get_heavy()
# ---------------------------------------------------------------------------
class TestGetHeavy:
    def _populated_analyzer(self):
        entries = [
            make_entry(name="Heavy",  impact_score=0.80),
            make_entry(name="Medium", impact_score=0.55),
            make_entry(name="Light",  impact_score=0.30),
        ]
        analyzer = _make_analyzer_with_entries(entries)
        asyncio.get_event_loop().run_until_complete(analyzer.analyze())
        return analyzer

    def test_default_threshold_055(self):
        analyzer = self._populated_analyzer()
        heavy = analyzer.get_heavy()
        names = {e.name for e in heavy}
        assert "Heavy" in names
        assert "Medium" in names
        assert "Light" not in names

    def test_custom_threshold(self):
        analyzer = self._populated_analyzer()
        heavy = analyzer.get_heavy(threshold=0.79)
        assert len(heavy) == 1
        assert heavy[0].name == "Heavy"

    def test_threshold_0_returns_all(self):
        analyzer = self._populated_analyzer()
        assert len(analyzer.get_heavy(threshold=0.0)) == 3

    def test_threshold_1_returns_empty(self):
        analyzer = self._populated_analyzer()
        # No entry has score >= 1.0
        assert analyzer.get_heavy(threshold=1.0) == []

    def test_empty_cache_returns_empty(self):
        analyzer = StartupAnalyzer()
        assert analyzer.get_heavy() == []


# ---------------------------------------------------------------------------
# get_suspicious()
# ---------------------------------------------------------------------------
class TestGetSuspicious:
    def _populated_analyzer(self):
        entries = [
            make_entry(name="HighRisk",  risk_score=0.80),
            make_entry(name="MedRisk",   risk_score=0.40),
            make_entry(name="CleanApp",  risk_score=0.10),
        ]
        analyzer = _make_analyzer_with_entries(entries)
        asyncio.get_event_loop().run_until_complete(analyzer.analyze())
        return analyzer

    def test_default_threshold_040(self):
        analyzer = self._populated_analyzer()
        sus = analyzer.get_suspicious()
        names = {e.name for e in sus}
        assert "HighRisk" in names
        assert "MedRisk" in names
        assert "CleanApp" not in names

    def test_custom_threshold(self):
        analyzer = self._populated_analyzer()
        sus = analyzer.get_suspicious(threshold=0.75)
        assert len(sus) == 1
        assert sus[0].name == "HighRisk"

    def test_empty_cache_returns_empty(self):
        analyzer = StartupAnalyzer()
        assert analyzer.get_suspicious() == []


# ---------------------------------------------------------------------------
# summary()
# ---------------------------------------------------------------------------
class TestSummary:
    def test_summary_before_analyze(self):
        analyzer = StartupAnalyzer()
        s = analyzer.summary()
        assert s["total_entries"] == 0
        assert s["analyzed_at"] is None

    def test_summary_counts_correctly(self):
        entries = [
            make_entry(name="Heavy",    impact_score=0.70, risk_score=0.10,
                       category=StartupCategory.HEAVY_STARTUP),
            make_entry(name="Risky",    impact_score=0.20, risk_score=0.50,
                       category=StartupCategory.SUSPICIOUS),
            make_entry(name="Critical", impact_score=0.10, risk_score=0.00,
                       is_system_critical=True, category=StartupCategory.SYSTEM_CRITICAL),
            make_entry(name="Optional", impact_score=0.05, risk_score=0.05,
                       category=StartupCategory.OPTIONAL),
            make_entry(name="BGUtil",   impact_score=0.10, risk_score=0.05,
                       category=StartupCategory.BACKGROUND_UTILITY),
        ]
        analyzer = _make_analyzer_with_entries(entries)
        asyncio.get_event_loop().run_until_complete(analyzer.analyze())
        s = analyzer.summary()

        assert s["total_entries"] == 5
        assert s["heavy_count"] == 1          # impact >= 0.55
        assert s["suspicious_count"] == 1     # risk >= 0.40
        assert s["system_critical"] == 1
        assert s["optional_count"] == 2       # OPTIONAL + BACKGROUND_UTILITY
        assert s["analyzed_at"] is not None

    def test_summary_analyzed_at_is_iso_string(self):
        analyzer = _make_analyzer_with_entries([])
        asyncio.get_event_loop().run_until_complete(analyzer.analyze())
        s = analyzer.summary()
        # Should parse cleanly as an ISO datetime
        dt = datetime.fromisoformat(s["analyzed_at"])
        assert dt.tzinfo is not None


# ---------------------------------------------------------------------------
# _run_sync — pipeline ordering
# ---------------------------------------------------------------------------
class TestRunSync:
    def test_sort_suspicious_first(self):
        """After _run_sync, entries are sorted: highest risk first, then highest impact."""
        from app.startup_analyzer.impact_engine import ImpactEngine
        from app.startup_analyzer.recommendation_engine import RecommendationEngine
        from app.startup_analyzer.startup_scanner import StartupScanner
        from unittest.mock import patch, MagicMock

        entries = [
            make_entry(name="Clean",   impact_score=0.80, risk_score=0.05),
            make_entry(name="Risky",   impact_score=0.10, risk_score=0.90),
            make_entry(name="Neutral", impact_score=0.30, risk_score=0.30),
        ]

        analyzer = StartupAnalyzer()
        analyzer._scanner = MagicMock()
        analyzer._scanner.scan.return_value = entries
        analyzer._impact = MagicMock()
        analyzer._impact.score.side_effect = lambda e: e
        analyzer._recommender = MagicMock()
        analyzer._recommender.recommend.side_effect = lambda e: e

        result = analyzer._run_sync()
        # Risky should be first (highest risk_score)
        assert result[0].name == "Risky"
        # Clean last (risk 0.05 — lowest)
        assert result[-1].name == "Clean"

    def test_pipeline_calls_all_stages(self):
        entries = [make_entry()]
        analyzer = StartupAnalyzer()
        analyzer._scanner = MagicMock()
        analyzer._scanner.scan.return_value = entries
        analyzer._impact = MagicMock()
        analyzer._impact.score.side_effect = lambda e: e
        analyzer._recommender = MagicMock()
        analyzer._recommender.recommend.side_effect = lambda e: e

        analyzer._run_sync()

        analyzer._scanner.scan.assert_called_once()
        analyzer._impact.score.assert_called_once_with(entries[0])
        analyzer._recommender.recommend.assert_called_once_with(entries[0])
