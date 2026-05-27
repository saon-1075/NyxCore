"""
Unit tests for ImpactEngine and its helpers.

These tests are pure-Python and OS-independent — file stat calls are
patched so no real filesystem access happens.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.startup_analyzer.impact_engine import (
    ImpactEngine,
    _behavior_score,
    _exe_stem,
    _impact_level,
    _infer_publisher,
    _is_system_critical,
    _size_score,
)
from app.startup_analyzer.models import ImpactLevel, StartupLocation
from tests.startup_analyzer.conftest import make_entry


# ---------------------------------------------------------------------------
# _size_score
# ---------------------------------------------------------------------------
class TestSizeScore:
    def test_missing_file_returns_uncertainty_penalty(self):
        assert _size_score(None, False) == 0.15

    def test_small_file_low_score(self):
        assert _size_score(100 * 1024, True) == 0.05  # 100 KB < 512 KB

    def test_medium_file(self):
        assert _size_score(2 * 1024 * 1024, True) == 0.15  # 2 MB

    def test_large_file(self):
        assert _size_score(50 * 1024 * 1024, True) == 0.42  # 50 MB

    def test_huge_file(self):
        assert _size_score(300 * 1024 * 1024, True) == 0.72  # 300 MB > 250 MB

    def test_zero_bytes_exists(self):
        assert _size_score(0, True) == 0.05  # under 512 KB bucket

    def test_exists_false_ignores_size(self):
        # Even if size is provided, non-existing file → uncertainty
        assert _size_score(1_000_000, False) == 0.15

    def test_boundary_exactly_512kb(self):
        # 512 * 1024 is NOT less than 512 * 1024, so moves to next bucket
        assert _size_score(512 * 1024, True) == 0.15


# ---------------------------------------------------------------------------
# _is_system_critical
# ---------------------------------------------------------------------------
class TestIsSystemCritical:
    def test_ctfmon_is_critical(self):
        assert _is_system_critical(r"C:\Windows\System32\ctfmon.exe") is True

    def test_explorer_is_critical(self):
        assert _is_system_critical(r"C:\Windows\explorer.exe") is True

    def test_winlogon_is_critical(self):
        assert _is_system_critical(r"C:\Windows\System32\winlogon.exe") is True

    def test_windows_defender_path_is_critical(self):
        assert _is_system_critical(
            r"C:\Program Files\Windows Defender\MSASCuiL.exe"
        ) is True

    def test_security_health_systray_is_critical(self):
        assert _is_system_critical(
            r"C:\Windows\System32\SecurityHealthSysTray.exe"
        ) is True

    def test_regular_app_not_critical(self):
        assert _is_system_critical(r"C:\Program Files\Slack\slack.exe") is False

    def test_teams_not_critical(self):
        assert _is_system_critical(
            r"C:\Users\user\AppData\Local\Microsoft\Teams\Update.exe"
        ) is False

    def test_path_with_forward_slashes(self):
        # Forward slashes should be normalised to backslashes before matching
        assert _is_system_critical("C:/Windows/System32/ctfmon.exe") is True

    def test_case_insensitive(self):
        assert _is_system_critical(r"C:\WINDOWS\SYSTEM32\CTFMON.EXE") is True

    def test_empty_path_not_critical(self):
        assert _is_system_critical("") is False


# ---------------------------------------------------------------------------
# _behavior_score
# ---------------------------------------------------------------------------
class TestBehaviorScore:
    def test_known_heavy_docker_boosted(self):
        e = make_entry(
            name="Docker Desktop",
            executable_path=r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
            location=StartupLocation.HKCU_RUN,
        )
        score = _behavior_score(e)
        assert score >= 0.40  # docker base is 0.40

    def test_known_heavy_teams(self):
        e = make_entry(name="teams", executable_path=r"C:\Program Files\Microsoft\Teams\teams.exe")
        score = _behavior_score(e)
        assert score >= 0.35  # teams base is 0.35

    def test_hklm_scope_adds_bonus(self):
        e_hkcu = make_entry(name="SomeApp", executable_path=r"C:\App\app.exe", location=StartupLocation.HKCU_RUN)
        e_hklm = make_entry(name="SomeApp", executable_path=r"C:\App\app.exe", location=StartupLocation.HKLM_RUN)
        assert _behavior_score(e_hklm) > _behavior_score(e_hkcu)

    def test_scheduled_task_adds_bonus(self):
        e_reg = make_entry(name="App", executable_path=r"C:\App\app.exe", location=StartupLocation.HKCU_RUN)
        e_task = make_entry(name="App", executable_path=r"C:\App\app.exe", location=StartupLocation.SCHEDULED_TASK)
        assert _behavior_score(e_task) > _behavior_score(e_reg)

    def test_runonce_reduces_score(self):
        # Use teams (base 0.35) so HKCU_RUN gives 0.35 and HKCU_RUN_ONCE gives 0.30
        e_run = make_entry(name="teams", executable_path=r"C:\Program Files\Microsoft\Teams\teams.exe",
                           location=StartupLocation.HKCU_RUN)
        e_runonce = make_entry(name="teams", executable_path=r"C:\Program Files\Microsoft\Teams\teams.exe",
                               location=StartupLocation.HKCU_RUN_ONCE)
        assert _behavior_score(e_runonce) < _behavior_score(e_run)

    def test_unknown_app_zero_base_score(self):
        e = make_entry(name="obscureapp", executable_path=r"C:\App\obscureapp.exe", location=StartupLocation.HKCU_RUN)
        assert _behavior_score(e) == 0.0

    def test_score_never_negative(self):
        # RunOnce penalty on unknown app: base 0.0 - 0.05 = -0.05, clamped to 0.0
        e = make_entry(name="x", executable_path=r"C:\x.exe", location=StartupLocation.HKCU_RUN_ONCE)
        assert _behavior_score(e) >= 0.0


# ---------------------------------------------------------------------------
# _impact_level
# ---------------------------------------------------------------------------
class TestImpactLevel:
    def test_high_threshold(self):
        assert _impact_level(0.65) == ImpactLevel.HIGH
        assert _impact_level(1.0) == ImpactLevel.HIGH

    def test_medium_threshold(self):
        assert _impact_level(0.40) == ImpactLevel.MEDIUM
        assert _impact_level(0.64) == ImpactLevel.MEDIUM

    def test_low_threshold(self):
        assert _impact_level(0.18) == ImpactLevel.LOW
        assert _impact_level(0.39) == ImpactLevel.LOW

    def test_minimal_threshold(self):
        assert _impact_level(0.0) == ImpactLevel.MINIMAL
        assert _impact_level(0.17) == ImpactLevel.MINIMAL


# ---------------------------------------------------------------------------
# _infer_publisher
# ---------------------------------------------------------------------------
class TestInferPublisher:
    def test_microsoft_path(self):
        assert _infer_publisher(r"C:\Program Files\Microsoft\Teams\teams.exe") == "Microsoft Corporation"

    def test_windows_path(self):
        assert _infer_publisher(r"C:\Windows\System32\ctfmon.exe") == "Microsoft Corporation"

    def test_google_path(self):
        assert _infer_publisher(r"C:\Program Files\Google\Chrome\chrome.exe") == "Google LLC"

    def test_docker_path(self):
        assert _infer_publisher(r"C:\Program Files\Docker\Docker\docker.exe") == "Docker, Inc."

    def test_unknown_publisher(self):
        assert _infer_publisher(r"C:\CustomApp\app.exe") is None

    def test_forward_slash_normalised(self):
        assert _infer_publisher("C:/Program Files/Microsoft/app.exe") == "Microsoft Corporation"

    def test_case_insensitive(self):
        assert _infer_publisher(r"C:\PROGRAM FILES\SLACK\SLACK.EXE") == "Slack Technologies"


# ---------------------------------------------------------------------------
# ImpactEngine.score — integration
# ---------------------------------------------------------------------------
class TestImpactEngineScore:
    def _make_engine(self):
        return ImpactEngine()

    def test_system_critical_capped_at_035(self):
        engine = self._make_engine()
        e = make_entry(
            name="ctfmon",
            executable_path=r"C:\Windows\System32\ctfmon.exe",
            is_system_critical=False,  # engine will set this
        )
        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=500 * 1024 * 1024)
            result = engine.score(e)
        assert result.impact_score <= 0.35
        assert result.is_system_critical is True

    def test_docker_high_impact(self):
        engine = self._make_engine()
        e = make_entry(
            name="Docker Desktop",
            executable_path=r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
            is_system_critical=False,
        )
        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=300 * 1024 * 1024)
            result = engine.score(e)
        assert result.impact_score >= 0.65  # should be HIGH
        assert result.impact_level == ImpactLevel.HIGH

    def test_missing_file_handled_gracefully(self):
        engine = self._make_engine()
        e = make_entry(
            name="ghost",
            executable_path=r"C:\ghost\ghost.exe",
            file_exists=True,  # will be overwritten by engine
        )
        with patch("app.startup_analyzer.impact_engine.Path.stat", side_effect=OSError("not found")):
            result = engine.score(e)
        assert result.file_exists is False
        assert result.file_size_bytes is None

    def test_empty_executable_path(self):
        engine = self._make_engine()
        e = make_entry(name="empty", executable_path="")
        result = engine.score(e)
        assert result.file_exists is False

    def test_score_clamped_to_one(self):
        engine = self._make_engine()
        # Huge file + docker = would exceed 1.0 without clamping
        e = make_entry(
            name="docker",
            executable_path=r"C:\Program Files\Docker\docker.exe",
            is_system_critical=False,
        )
        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=1_000 * 1024 * 1024)
            result = engine.score(e)
        assert result.impact_score <= 1.0

    def test_publisher_inferred_from_path(self):
        engine = self._make_engine()
        e = make_entry(
            name="slack",
            executable_path=r"C:\Program Files\Slack\slack.exe",
        )
        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=50_000)
            result = engine.score(e)
        assert result.publisher == "Slack Technologies"

    def test_score_is_rounded_to_3dp(self):
        engine = self._make_engine()
        e = make_entry(name="app", executable_path=r"C:\App\app.exe")
        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=1_000)
            result = engine.score(e)
        # Score must have at most 3 decimal places
        assert result.impact_score == round(result.impact_score, 3)
