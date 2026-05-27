"""
Domain models for the Startup Impact Analyzer.

All objects are intentionally read-only dataclasses â€” the analyzer never
mutates startup entries, it only observes and scores them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StartupLocation(str, Enum):
    HKCU_RUN       = "HKCU\\Run"
    HKCU_RUN_ONCE  = "HKCU\\RunOnce"
    HKLM_RUN       = "HKLM\\Run"
    HKLM_RUN_ONCE  = "HKLM\\RunOnce"
    HKLM_RUN_WOW64 = "HKLM\\Run (WOW64)"
    STARTUP_FOLDER_USER    = "Startup Folder (User)"
    STARTUP_FOLDER_ALL     = "Startup Folder (All Users)"
    SCHEDULED_TASK = "Scheduled Task"
    UNKNOWN        = "Unknown"


class StartupCategory(str, Enum):
    SYSTEM_CRITICAL    = "System Critical"
    PRODUCTIVITY       = "Productivity"
    BACKGROUND_UTILITY = "Background Utility"
    SUSPICIOUS         = "Suspicious"
    HEAVY_STARTUP      = "Heavy Startup"
    OPTIONAL           = "Optional"
    UNKNOWN            = "Unknown"


class ImpactLevel(str, Enum):
    HIGH    = "high"
    MEDIUM  = "medium"
    LOW     = "low"
    MINIMAL = "minimal"


@dataclass
class StartupEntry:
    """A single startup item collected from any source."""

    # Identity
    entry_id: str          # sha1 of (location.value + name) â€” stable across runs
    name: str              # display name (registry value name or filename)
    raw_command: str       # unmodified value from the source

    # Parsed executable
    executable_path: str   # resolved path after env-var expansion + quote stripping
    arguments: str         # everything after the executable path

    # Source metadata
    location: StartupLocation
    is_enabled: bool

    # File introspection (populated by ImpactEngine)
    publisher: str | None  = None
    file_size_bytes: int | None = None
    file_exists: bool = True

    # Scoring (populated by ImpactEngine + RecommendationEngine)
    impact_score: float    = 0.0   # 0.0â€“1.0
    impact_level: ImpactLevel      = ImpactLevel.MINIMAL
    risk_score: float      = 0.0   # 0.0â€“1.0
    risk_flags: list[str]  = field(default_factory=list)
    is_system_critical: bool = False

    # Classification + recommendation (populated by RecommendationEngine)
    category: StartupCategory = StartupCategory.UNKNOWN
    recommendation: str       = ""
    recommendation_reason: str = ""
