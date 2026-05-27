"""Pydantic response schemas for the /startup router."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.startup_analyzer.models import ImpactLevel, StartupCategory, StartupLocation


class StartupEntryResponse(BaseModel):
    entry_id: str
    name: str
    raw_command: str
    executable_path: str
    arguments: str
    location: StartupLocation
    is_enabled: bool

    # File introspection
    publisher: Optional[str]
    file_size_bytes: Optional[int]
    file_exists: bool

    # Scores
    impact_score: float
    impact_level: ImpactLevel
    risk_score: float
    risk_flags: list[str]
    is_system_critical: bool

    # Classification
    category: StartupCategory
    recommendation: str
    recommendation_reason: str

    model_config = {"from_attributes": True}


class StartupSummaryResponse(BaseModel):
    total_entries: int
    heavy_count: int
    suspicious_count: int
    system_critical: int
    optional_count: int
    analyzed_at: Optional[str]


class StartupAnalysisResponse(BaseModel):
    summary: StartupSummaryResponse
    entries: list[StartupEntryResponse]


class StartupFilteredResponse(BaseModel):
    count: int
    entries: list[StartupEntryResponse]
