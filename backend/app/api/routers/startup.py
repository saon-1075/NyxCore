"""
/startup router — Startup Impact Analyzer endpoints.

Endpoints
---------
GET /startup/analyze      Trigger a fresh scan and return full results.
GET /startup/results      Return cached results (fast, no I/O).
GET /startup/heavy        Return only high-impact entries.
GET /startup/suspicious   Return only suspicious/risky entries.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_startup_analyzer
from app.api.schemas.startup import (
    StartupAnalysisResponse,
    StartupEntryResponse,
    StartupFilteredResponse,
    StartupSummaryResponse,
)
from app.startup_analyzer import StartupAnalyzer

router = APIRouter(prefix="/startup", tags=["startup"])


def _to_response(entries) -> list[StartupEntryResponse]:
    return [StartupEntryResponse.model_validate(e) for e in entries]


@router.get("/analyze", response_model=StartupAnalysisResponse)
async def analyze_startup(
    analyzer: StartupAnalyzer = Depends(get_startup_analyzer),
) -> StartupAnalysisResponse:
    """Trigger a full startup scan.  Takes 3–15 s on first call (scheduled tasks)."""
    entries = await analyzer.analyze()
    return StartupAnalysisResponse(
        summary=StartupSummaryResponse(**analyzer.summary()),
        entries=_to_response(entries),
    )


@router.get("/results", response_model=StartupAnalysisResponse)
def get_results(
    analyzer: StartupAnalyzer = Depends(get_startup_analyzer),
) -> StartupAnalysisResponse:
    """Return the most recent cached analysis without re-scanning."""
    return StartupAnalysisResponse(
        summary=StartupSummaryResponse(**analyzer.summary()),
        entries=_to_response(analyzer.get_results()),
    )


@router.get("/heavy", response_model=StartupFilteredResponse)
def get_heavy(
    threshold: float = Query(default=0.55, ge=0.0, le=1.0,
                             description="Minimum impact_score (0.0–1.0)"),
    analyzer: StartupAnalyzer = Depends(get_startup_analyzer),
) -> StartupFilteredResponse:
    """Return entries with impact_score ≥ threshold (default 0.55)."""
    entries = analyzer.get_heavy(threshold)
    return StartupFilteredResponse(count=len(entries), entries=_to_response(entries))


@router.get("/suspicious", response_model=StartupFilteredResponse)
def get_suspicious(
    threshold: float = Query(default=0.40, ge=0.0, le=1.0,
                             description="Minimum risk_score (0.0–1.0)"),
    analyzer: StartupAnalyzer = Depends(get_startup_analyzer),
) -> StartupFilteredResponse:
    """Return entries with risk_score ≥ threshold (default 0.40)."""
    entries = analyzer.get_suspicious(threshold)
    return StartupFilteredResponse(count=len(entries), entries=_to_response(entries))
