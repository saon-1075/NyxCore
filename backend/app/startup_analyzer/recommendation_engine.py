"""
Recommendation and risk-scoring engine.

Risk vs Impact
--------------
* Impact (ImpactEngine) = how much this entry slows boot time.
* Risk  (this module)   = how suspicious/unsafe the entry looks.

A legitimate cloud-sync app can be *high impact* but *zero risk*.
An unknown executable in %TEMP% can be *low impact* but *high risk*.
Both dimensions are surfaced separately to the user.

Risk scoring factors
--------------------
  file_not_found       â†’ +0.50  (command points nowhere)
  temp_directory       â†’ +0.40  (classic malware staging area)
  appdata_random_path  â†’ +0.20  (non-publisher AppData sub-path)
  double_extension     â†’ +0.35  (e.g. invoice.pdf.exe)
  unusual_extension    â†’ +0.25  (non-.exe in registry)
  high_path_entropy    â†’ +0.20  (random-looking filename)
  no_publisher         â†’ +0.10  (could not infer any known vendor)
  runonce_location     â†’ +0.05  (slightly unusual persistence mechanism)

All scores are clamped to [0.0, 1.0].
System-critical entries get risk_score = 0.0 regardless.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from app.startup_analyzer.models import (
    ImpactLevel,
    StartupCategory,
    StartupEntry,
    StartupLocation,
)


# ---------------------------------------------------------------------------
# Category assignment rules
# ---------------------------------------------------------------------------
_SYSTEM_CRITICAL_STEMS: frozenset[str] = frozenset({
    "ctfmon", "explorer", "winlogon", "lsass", "services",
    "securityhealthsystray", "windowsdefendersystray",
    "smartscreen", "antimalware", "msseces", "nvvsvc",
    "runtimebroker", "spoolsv", "dwm", "audiodg",
})

_PRODUCTIVITY_STEMS: frozenset[str] = frozenset({
    "teams", "slack", "zoom", "skype", "outlook",
    "discord", "telegram", "signal", "webex",
    "onedrivecef", "onedrive",
})

_BACKGROUND_UTILITY_STEMS: frozenset[str] = frozenset({
    "dropbox", "googledrivesync", "googledrive", "backupandsync",
    "steam", "epicgameslauncher", "goggalaxy",
    "adobearm", "adobeupdater", "creative cloud",
    "nvtray", "igfxtray", "igfxpers", "hkcmd",
    "jusched", "ccleaner", "malwarebytes",
})


def _categorise(entry: StartupEntry) -> StartupCategory:
    if entry.is_system_critical:
        return StartupCategory.SYSTEM_CRITICAL

    if entry.risk_score >= 0.55:
        return StartupCategory.SUSPICIOUS

    if entry.impact_level == ImpactLevel.HIGH:
        return StartupCategory.HEAVY_STARTUP

    stem = Path(entry.executable_path).stem.lower()
    name_lower = entry.name.lower()

    if stem in _PRODUCTIVITY_STEMS or any(k in name_lower for k in _PRODUCTIVITY_STEMS):
        return StartupCategory.PRODUCTIVITY

    if stem in _BACKGROUND_UTILITY_STEMS or any(k in name_lower for k in _BACKGROUND_UTILITY_STEMS):
        return StartupCategory.BACKGROUND_UTILITY

    if entry.impact_level in {ImpactLevel.MINIMAL, ImpactLevel.LOW}:
        return StartupCategory.OPTIONAL

    return StartupCategory.UNKNOWN


# ---------------------------------------------------------------------------
# Recommendation text
# ---------------------------------------------------------------------------
def _recommend(entry: StartupEntry) -> tuple[str, str]:
    """Return (short_recommendation, reason) based on category + scores."""
    cat = entry.category

    if cat == StartupCategory.SYSTEM_CRITICAL:
        return (
            "System-critical â€” do not disable",
            "This entry is required for Windows to function correctly.",
        )
    if cat == StartupCategory.SUSPICIOUS:
        return (
            "Investigate before taking action",
            (
                "This entry has suspicious characteristics: "
                + "; ".join(entry.risk_flags)
                + "."
            ),
        )
    if cat == StartupCategory.HEAVY_STARTUP:
        return (
            "High startup impact â€” consider disabling",
            (
                f"This application adds significant overhead at boot "
                f"(impact score {entry.impact_score:.0%}). "
                "You can launch it manually when needed."
            ),
        )
    if cat == StartupCategory.PRODUCTIVITY:
        if entry.impact_level in {ImpactLevel.HIGH, ImpactLevel.MEDIUM}:
            return (
                "Moderate impact â€” disable if rarely needed at login",
                "Communication/productivity apps can be started on demand.",
            )
        return (
            "Low impact â€” safe to keep",
            "This productivity app starts quickly and can stay enabled.",
        )
    if cat == StartupCategory.BACKGROUND_UTILITY:
        return (
            "Optional â€” safe to disable",
            "Background utilities are rarely needed immediately at login.",
        )
    if cat == StartupCategory.OPTIONAL:
        return (
            "Rarely needed at boot â€” safe to disable",
            "This entry has low startup impact but can be removed without affecting functionality.",
        )
    return (
        "Unknown â€” review manually",
        "Could not determine purpose. Verify the executable before making changes.",
    )


# ---------------------------------------------------------------------------
# Risk scoring
# ---------------------------------------------------------------------------
_STANDARD_LOCATIONS: frozenset[str] = frozenset({
    r"c:\windows",
    r"c:\program files",
    r"c:\program files (x86)",
    r"c:\programdata",
})

_TEMP_FRAGMENTS: frozenset[str] = frozenset({
    "\\temp\\", "\\tmp\\", "\\appdata\\local\\temp",
})


def _path_entropy(name: str) -> float:
    """Shannon entropy of the filename stem â€” high entropy â†’ random name."""
    if not name:
        return 0.0
    counts = Counter(name.lower())
    total  = len(name)
    return -sum((c / total) * math.log2(c / total) for c in counts.values())


def _risk_score(entry: StartupEntry) -> tuple[float, list[str]]:
    if entry.is_system_critical:
        return 0.0, []

    score: float = 0.0
    flags: list[str] = []

    if not entry.file_exists:
        score += 0.50
        flags.append("executable not found on disk")

    path_lower = entry.executable_path.lower().replace("/", "\\")

    # Temp directory
    if any(frag in path_lower for frag in _TEMP_FRAGMENTS):
        score += 0.40
        flags.append("executable in temporary directory")

    # Double extension (e.g. invoice.pdf.exe)
    stem = Path(entry.executable_path).stem
    if re.search(r'\.(pdf|doc|xls|jpg|png|zip|rar)\s*$', stem, re.IGNORECASE):
        score += 0.35
        flags.append("double file extension")

    # Non-.exe extension registered in Run key
    suffix = Path(entry.executable_path).suffix.lower()
    if suffix not in {"", ".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".msi"}:
        score += 0.25
        flags.append(f"unusual executable extension: {suffix}")

    # Not in a standard location
    in_standard = any(path_lower.startswith(loc) for loc in _STANDARD_LOCATIONS)
    if not in_standard and entry.file_exists:
        score += 0.20
        flags.append("executable outside standard directories")

    # High-entropy filename â†’ likely randomly generated
    if _path_entropy(Path(entry.executable_path).stem) > 3.8:
        score += 0.20
        flags.append("high-entropy filename (possible obfuscation)")

    # No publisher inferred
    if entry.publisher is None:
        score += 0.10
        flags.append("publisher unknown")

    # RunOnce is a mild signal (some malware uses it to re-register after deletion)
    if entry.location in {StartupLocation.HKCU_RUN_ONCE, StartupLocation.HKLM_RUN_ONCE}:
        score += 0.05
        flags.append("registered as RunOnce entry")

    return min(1.0, round(score, 3)), flags


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class RecommendationEngine:
    """Mutates a StartupEntry in-place with risk scores, category, and recommendation."""

    def recommend(self, entry: StartupEntry) -> StartupEntry:
        score, flags = _risk_score(entry)
        entry.risk_score = score
        entry.risk_flags = flags
        entry.category   = _categorise(entry)
        entry.recommendation, entry.recommendation_reason = _recommend(entry)
        return entry
