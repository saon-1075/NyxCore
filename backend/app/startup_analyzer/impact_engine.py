"""
Startup impact scoring engine.

Scoring philosophy
------------------
Impact reflects how much a startup entry contributes to slower boot time.
It is *not* a risk/safety signal â€” that lives in the RecommendationEngine.

Score components (all clamped 0.0â€“1.0 before combining):
  file_size_score   â€” larger binaries generally take longer to load
  behavior_score    â€” known-heavy apps, HKLM scope, scheduled tasks, duplicates

Final score = min(1.0, file_size_score + behavior_score)

System-critical entries are capped at 0.35: they have real impact but
disabling them would break the OS, so surfacing them as "high impact" to
the user is misleading.
"""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

from app.startup_analyzer.models import ImpactLevel, StartupEntry, StartupLocation

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Known-pattern tables
# ---------------------------------------------------------------------------

# exe-name fragment â†’ (base_behavior_score, human_note)
_KNOWN_HEAVY: dict[str, tuple[float, str]] = {
    "teams":           (0.35, "Microsoft Teams â€” significant startup overhead"),
    "slack":           (0.30, "Slack â€” high startup overhead"),
    "zoom":            (0.25, "Zoom â€” moderate startup overhead"),
    "discord":         (0.20, "Discord â€” moderate startup overhead"),
    "onedrive":        (0.25, "OneDrive sync â€” high I/O at boot"),
    "dropbox":         (0.25, "Dropbox sync â€” high I/O at boot"),
    "googledrivesync": (0.25, "Google Drive sync â€” high I/O at boot"),
    "googledrive":     (0.25, "Google Drive â€” moderate startup overhead"),
    "docker":          (0.40, "Docker Desktop â€” very high startup overhead"),
    "vmware":          (0.30, "VMware â€” high startup overhead"),
    "virtualbox":      (0.25, "VirtualBox â€” high startup overhead"),
    "steam":           (0.25, "Steam â€” high startup overhead"),
    "epicgameslauncher":(0.25, "Epic Games â€” high startup overhead"),
    "spotify":         (0.18, "Spotify â€” moderate startup overhead"),
    "itunes":          (0.20, "iTunes â€” moderate startup overhead"),
    "adobearm":        (0.25, "Adobe Acrobat updater"),
    "adobeupdater":    (0.25, "Adobe updater service"),
    "creative cloud":  (0.25, "Adobe Creative Cloud â€” high startup overhead"),
    "jusched":         (0.18, "Java updater"),
    "hkcmd":           (0.12, "Intel graphics hotkey daemon"),
    "igfxtray":        (0.10, "Intel graphics tray"),
    "nvtray":          (0.10, "NVIDIA system tray"),
    "msedge":          (0.20, "Microsoft Edge pre-launch"),
    "chrome":          (0.18, "Google Chrome background service"),
    "cortana":         (0.12, "Cortana assistant"),
}

# Exe names / path fragments considered system-critical â€” never recommend disabling
_SYSTEM_CRITICAL_NAMES: frozenset[str] = frozenset({
    "ctfmon", "explorer", "winlogon", "lsass", "services",
    "securityhealthsystray", "securityhealthservice",
    "windowsdefendersystray", "windowsdefender",
    "smartscreen", "antimalware", "msseces",
    "msiexec", "svchost", "taskmgr", "dwm",
    "runtimebroker", "spoolsv", "werfault",
    "nvvsvc", "nvxdsync",          # NVIDIA kernel services
    "audiodg", "conhost",
})

_SYSTEM_CRITICAL_PATH_FRAGMENTS: frozenset[str] = frozenset({
    r"c:\windows\system32",
    r"c:\windows\syswow64",
    r"c:\windows\winsxs",
    r"c:\program files\windows defender",
    r"c:\programdata\microsoft\windows defender",
})


# ---------------------------------------------------------------------------
# File-size scoring table
# ---------------------------------------------------------------------------
_SIZE_THRESHOLDS: list[tuple[int, float]] = [
    # (bytes,   score)
    (512 * 1024,         0.05),   # <512 KB
    (5  * 1024 * 1024,   0.15),   # 512 KBâ€“5 MB
    (20 * 1024 * 1024,   0.28),   # 5â€“20 MB
    (80 * 1024 * 1024,   0.42),   # 20â€“80 MB
    (250 * 1024 * 1024,  0.58),   # 80â€“250 MB
    (int(1e18),          0.72),   # >250 MB
]


def _size_score(size_bytes: int | None, exists: bool) -> float:
    if not exists or size_bytes is None:
        return 0.15   # uncertainty â€” we can't measure, assume moderate
    for threshold, score in _SIZE_THRESHOLDS:
        if size_bytes < threshold:
            return score
    return 0.72


def _exe_stem(path: str) -> str:
    return Path(path).stem.lower()


def _is_system_critical(exe_path: str) -> bool:
    stem = _exe_stem(exe_path)
    if stem in _SYSTEM_CRITICAL_NAMES:
        return True
    path_lower = exe_path.lower().replace("/", "\\")
    return any(frag in path_lower for frag in _SYSTEM_CRITICAL_PATH_FRAGMENTS)


def _behavior_score(entry: StartupEntry) -> float:
    score = 0.0
    stem = _exe_stem(entry.executable_path)

    # Known heavy app
    for pattern, (boost, _) in _KNOWN_HEAVY.items():
        if pattern in stem or pattern in entry.name.lower():
            score += boost
            break

    # HKLM scope means it affects all users (heavier system-wide impact)
    if entry.location in {StartupLocation.HKLM_RUN, StartupLocation.HKLM_RUN_WOW64}:
        score += 0.05

    # Scheduled tasks at logon add latency via Task Scheduler initialisation
    if entry.location == StartupLocation.SCHEDULED_TASK:
        score += 0.08

    # RunOnce entries run only once â€” minimal ongoing impact
    if entry.location in {StartupLocation.HKCU_RUN_ONCE, StartupLocation.HKLM_RUN_ONCE}:
        score -= 0.05

    return max(0.0, score)


def _impact_level(score: float) -> ImpactLevel:
    if score >= 0.65:
        return ImpactLevel.HIGH
    if score >= 0.40:
        return ImpactLevel.MEDIUM
    if score >= 0.18:
        return ImpactLevel.LOW
    return ImpactLevel.MINIMAL


# ---------------------------------------------------------------------------
# Publisher inference (path-based, no external dependencies)
# ---------------------------------------------------------------------------
_PUBLISHER_PATTERNS: list[tuple[str, str]] = [
    (r"\\microsoft\\",      "Microsoft Corporation"),
    (r"\\windows\\",        "Microsoft Corporation"),
    (r"\\google\\",         "Google LLC"),
    (r"\\mozilla\\",        "Mozilla Foundation"),
    (r"\\apple\\",          "Apple Inc."),
    (r"\\adobe\\",          "Adobe Inc."),
    (r"\\dropbox\\",        "Dropbox, Inc."),
    (r"\\slack\\",          "Slack Technologies"),
    (r"\\zoom\\",           "Zoom Video Communications"),
    (r"\\discord\\",        "Discord Inc."),
    (r"\\spotify\\",        "Spotify AB"),
    (r"\\steam\\",          "Valve Corporation"),
    (r"\\docker\\",         "Docker, Inc."),
    (r"\\nvidia\\",         "NVIDIA Corporation"),
    (r"\\intel\\",          "Intel Corporation"),
    (r"\\amd\\",            "Advanced Micro Devices"),
]


def _infer_publisher(exe_path: str) -> str | None:
    low = exe_path.lower().replace("/", "\\")
    for pattern, publisher in _PUBLISHER_PATTERNS:
        if re.search(pattern, low):
            return publisher
    return None


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class ImpactEngine:
    """Mutates a StartupEntry in-place with file introspection + impact scores."""

    def score(self, entry: StartupEntry) -> StartupEntry:
        """Populate file metadata and impact fields.  Returns the same object."""
        self._introspect_file(entry)
        self._score_impact(entry)
        return entry

    def _introspect_file(self, entry: StartupEntry) -> None:
        if not entry.executable_path:
            entry.file_exists = False
            return
        p = Path(entry.executable_path)
        try:
            stat = p.stat()
            entry.file_exists = True
            entry.file_size_bytes = stat.st_size
        except (OSError, ValueError):
            entry.file_exists = False
            entry.file_size_bytes = None

        entry.publisher = _infer_publisher(entry.executable_path)
        entry.is_system_critical = _is_system_critical(entry.executable_path)

    def _score_impact(self, entry: StartupEntry) -> None:
        fs   = _size_score(entry.file_size_bytes, entry.file_exists)
        behv = _behavior_score(entry)
        raw  = min(1.0, fs + behv)

        # System-critical items are capped so they don't appear as "fix me"
        if entry.is_system_critical:
            raw = min(0.35, raw)

        entry.impact_score = round(raw, 3)
        entry.impact_level = _impact_level(entry.impact_score)
