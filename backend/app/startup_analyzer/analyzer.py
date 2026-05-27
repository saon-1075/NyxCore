"""
StartupAnalyzer â€” main orchestrator.

Thread-safety
-------------
``analyze()`` is async and delegates the synchronous scan to a thread pool via
``asyncio.to_thread``.  Results are cached in memory; a fresh analysis can be
triggered at any time by calling ``analyze()`` again.
"""
from __future__ import annotations

import asyncio
import logging
from asyncio import Lock
from datetime import datetime, timezone

from app.startup_analyzer.impact_engine import ImpactEngine
from app.startup_analyzer.models import StartupCategory, StartupEntry
from app.startup_analyzer.recommendation_engine import RecommendationEngine
from app.startup_analyzer.startup_scanner import StartupScanner

logger = logging.getLogger(__name__)


class StartupAnalyzer:
    """Orchestrates scan â†’ impact scoring â†’ recommendation â†’ cache."""

    def __init__(self) -> None:
        self._scanner     = StartupScanner()
        self._impact      = ImpactEngine()
        self._recommender = RecommendationEngine()

        self._cache: list[StartupEntry] | None = None
        self._analyzed_at: datetime | None = None
        self._lock = Lock()  # prevents concurrent scans from stomping each other

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    async def analyze(self) -> list[StartupEntry]:
        """Run a full analysis and refresh the cache.  Always re-scans.

        Concurrent callers block on the lock and share the result of the
        in-flight scan â€” only one OS-level scan runs at a time.
        """
        async with self._lock:
            logger.info("startup_analyzer: starting analysis")
            entries = await asyncio.to_thread(self._run_sync)
            self._cache = entries
            self._analyzed_at = datetime.now(timezone.utc)
            logger.info("startup_analyzer: analysis complete â€” %d entries", len(entries))
            return entries

    @property
    def analyzed_at(self) -> datetime | None:
        return self._analyzed_at

    def get_results(self) -> list[StartupEntry]:
        """Return cached results (empty list if ``analyze()`` has never been called)."""
        return self._cache or []

    def get_heavy(self, threshold: float = 0.55) -> list[StartupEntry]:
        return [e for e in self.get_results() if e.impact_score >= threshold]

    def get_suspicious(self, threshold: float = 0.40) -> list[StartupEntry]:
        return [e for e in self.get_results() if e.risk_score >= threshold]

    def summary(self) -> dict:
        results = self.get_results()
        return {
            "total_entries":     len(results),
            "heavy_count":       sum(1 for e in results if e.impact_score >= 0.55),
            "suspicious_count":  sum(1 for e in results if e.risk_score  >= 0.40),
            "system_critical":   sum(1 for e in results if e.is_system_critical),
            "optional_count":    sum(1 for e in results
                                     if e.category in {
                                         StartupCategory.OPTIONAL,
                                         StartupCategory.BACKGROUND_UTILITY,
                                     }),
            "analyzed_at":       self._analyzed_at.isoformat() if self._analyzed_at else None,
        }

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _run_sync(self) -> list[StartupEntry]:
        raw = self._scanner.scan()
        scored = [self._impact.score(e) for e in raw]
        final  = [self._recommender.recommend(e) for e in scored]
        # Sort: suspicious first, then by impact descending
        final.sort(key=lambda e: (-e.risk_score, -e.impact_score))
        return final
