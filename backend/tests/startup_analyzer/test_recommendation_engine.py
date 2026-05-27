"""
Unit tests for RecommendationEngine, risk scoring, and category assignment.

All tests are pure-Python — no OS calls, no filesystem, no registry.
"""
from __future__ import annotations

import pytest

from app.startup_analyzer.recommendation_engine import (
    RecommendationEngine,
    _categorise,
    _path_entropy,
    _risk_score,
)
from app.startup_analyzer.models import (
    ImpactLevel,
    StartupCategory,
    StartupLocation,
)
from tests.startup_analyzer.conftest import make_entry


# ---------------------------------------------------------------------------
# _path_entropy
# ---------------------------------------------------------------------------
class TestPathEntropy:
    def test_empty_string_returns_zero(self):
        assert _path_entropy("") == 0.0

    def test_single_char_returns_zero(self):
        assert _path_entropy("a") == 0.0

    def test_random_name_high_entropy(self):
        # Random-looking: all unique chars → maximum entropy
        assert _path_entropy("xzjqkvmnpb") > 3.0

    def test_repeated_chars_low_entropy(self):
        assert _path_entropy("aaaaaaaaaa") == 0.0

    def test_normal_app_name_moderate_entropy(self):
        # "slack" — predictable name, low entropy
        assert _path_entropy("slack") < 3.0

    def test_entropy_threshold_for_flag(self):
        # The engine flags at > 3.8
        high = "xzjq1kvmnpb9rtyuwoe"   # 19 unique chars
        low  = "slackslackslack"
        assert _path_entropy(high) > 3.8
        assert _path_entropy(low) < 3.8


# ---------------------------------------------------------------------------
# _risk_score — individual factors
# ---------------------------------------------------------------------------
class TestRiskScore:
    def test_system_critical_always_zero(self):
        e = make_entry(is_system_critical=True, file_exists=False, publisher=None)
        score, flags = _risk_score(e)
        assert score == 0.0
        assert flags == []

    def test_file_not_found_adds_50(self):
        e = make_entry(file_exists=False, executable_path=r"C:\Program Files\app\app.exe", publisher="Corp")
        score, flags = _risk_score(e)
        assert score >= 0.50
        assert any("not found" in f for f in flags)

    def test_temp_directory_adds_40(self):
        e = make_entry(
            executable_path=r"C:\Users\user\AppData\Local\Temp\updater.exe",
            publisher=None,
        )
        score, flags = _risk_score(e)
        assert score >= 0.40
        assert any("temporary" in f for f in flags)

    def test_double_extension_adds_35(self):
        e = make_entry(
            executable_path=r"C:\Users\user\Downloads\invoice.pdf.exe",
            publisher=None,
        )
        score, flags = _risk_score(e)
        assert score >= 0.35
        assert any("double" in f for f in flags)

    def test_unusual_extension_adds_25(self):
        e = make_entry(
            executable_path=r"C:\Startup\payload.js",
            publisher=None,
        )
        score, flags = _risk_score(e)
        assert score >= 0.25
        assert any("unusual" in f for f in flags)

    def test_outside_standard_dirs_adds_20(self):
        e = make_entry(
            executable_path=r"C:\CustomApp\myapp.exe",
            publisher=None,
            file_exists=True,
        )
        score, flags = _risk_score(e)
        assert score >= 0.20
        assert any("outside standard" in f for f in flags)

    def test_high_entropy_filename_adds_20(self):
        e = make_entry(
            executable_path=r"C:\Program Files\xzjq1kvmnpb9rty.exe",
            publisher="Corp",
            file_exists=True,
        )
        score, flags = _risk_score(e)
        assert any("entropy" in f for f in flags)

    def test_unknown_publisher_adds_10(self):
        e = make_entry(
            executable_path=r"C:\Program Files\App\app.exe",
            publisher=None,
            file_exists=True,
        )
        score, flags = _risk_score(e)
        assert any("publisher" in f for f in flags)

    def test_runonce_adds_05(self):
        e = make_entry(
            executable_path=r"C:\Program Files\App\app.exe",
            location=StartupLocation.HKCU_RUN_ONCE,
            publisher="Corp",
            file_exists=True,
        )
        score, flags = _risk_score(e)
        assert any("RunOnce" in f for f in flags)

    def test_score_clamped_to_1(self):
        # File not found (0.50) + temp (0.40) + double ext (0.35) + unusual ext (0.25) = 1.50
        e = make_entry(
            executable_path=r"C:\Users\user\AppData\Local\Temp\invoice.pdf.js",
            file_exists=False,
            publisher=None,
        )
        score, _ = _risk_score(e)
        assert score == 1.0

    def test_score_rounded_to_3dp(self):
        e = make_entry(
            executable_path=r"C:\Program Files\App\app.exe",
            publisher=None,
            file_exists=True,
        )
        score, _ = _risk_score(e)
        assert score == round(score, 3)

    def test_clean_app_low_risk(self):
        e = make_entry(
            executable_path=r"C:\Program Files\Slack\slack.exe",
            publisher="Slack Technologies",
            file_exists=True,
        )
        score, flags = _risk_score(e)
        assert score < 0.40
        assert not any("not found" in f for f in flags)
        assert not any("temporary" in f for f in flags)

    # -- Windows paths with forward slashes (normalisation check)
    def test_temp_path_with_forward_slashes(self):
        e = make_entry(
            executable_path="C:/Users/user/AppData/Local/Temp/update.exe",
            publisher=None,
        )
        _, flags = _risk_score(e)
        assert any("temporary" in f for f in flags)

    # -- Standard-location edge cases
    def test_program_files_x86_is_standard(self):
        e = make_entry(
            executable_path=r"C:\Program Files (x86)\App\app.exe",
            publisher=None,
            file_exists=True,
        )
        _, flags = _risk_score(e)
        assert not any("outside standard" in f for f in flags)

    def test_programdata_is_standard(self):
        e = make_entry(
            executable_path=r"C:\ProgramData\App\app.exe",
            publisher=None,
            file_exists=True,
        )
        _, flags = _risk_score(e)
        assert not any("outside standard" in f for f in flags)

    # -- tmp variant
    def test_tmp_directory_flagged(self):
        # C:\tmp\updater.exe — \tmp\ appears as a directory separator in path_lower
        e = make_entry(
            executable_path=r"C:\tmp\updater.exe",
            publisher=None,
        )
        _, flags = _risk_score(e)
        assert any("temporary" in f for f in flags)

    def test_temp_root_directory_flagged(self):
        e = make_entry(
            executable_path=r"C:\temp\malware.exe",
            publisher=None,
        )
        _, flags = _risk_score(e)
        assert any("temporary" in f for f in flags)


# ---------------------------------------------------------------------------
# _categorise
# ---------------------------------------------------------------------------
class TestCategorise:
    def test_system_critical_overrides_all(self):
        e = make_entry(is_system_critical=True, risk_score=0.9, impact_level=ImpactLevel.HIGH)
        assert _categorise(e) == StartupCategory.SYSTEM_CRITICAL

    def test_high_risk_is_suspicious(self):
        e = make_entry(risk_score=0.60, impact_level=ImpactLevel.LOW)
        assert _categorise(e) == StartupCategory.SUSPICIOUS

    def test_high_impact_is_heavy(self):
        e = make_entry(risk_score=0.10, impact_level=ImpactLevel.HIGH)
        assert _categorise(e) == StartupCategory.HEAVY_STARTUP

    def test_slack_exe_is_productivity(self):
        e = make_entry(
            name="Slack",
            executable_path=r"C:\Program Files\Slack\slack.exe",
            risk_score=0.10,
            impact_level=ImpactLevel.LOW,
        )
        assert _categorise(e) == StartupCategory.PRODUCTIVITY

    def test_dropbox_is_background_utility(self):
        e = make_entry(
            name="Dropbox",
            executable_path=r"C:\Program Files\Dropbox\Client\Dropbox.exe",
            risk_score=0.10,
            impact_level=ImpactLevel.LOW,
        )
        assert _categorise(e) == StartupCategory.BACKGROUND_UTILITY

    def test_low_impact_unknown_app_is_optional(self):
        e = make_entry(
            name="TinyHelper",
            executable_path=r"C:\Program Files\Helper\helper.exe",
            risk_score=0.05,
            impact_level=ImpactLevel.MINIMAL,
        )
        assert _categorise(e) == StartupCategory.OPTIONAL

    def test_suspicious_threshold_boundary(self):
        # Just below threshold → not suspicious
        e = make_entry(risk_score=0.549, impact_level=ImpactLevel.LOW)
        assert _categorise(e) != StartupCategory.SUSPICIOUS
        # At threshold → suspicious
        e2 = make_entry(risk_score=0.55, impact_level=ImpactLevel.LOW)
        assert _categorise(e2) == StartupCategory.SUSPICIOUS


# ---------------------------------------------------------------------------
# RecommendationEngine.recommend — integration
# ---------------------------------------------------------------------------
class TestRecommendationEngine:
    def _engine(self):
        return RecommendationEngine()

    def test_system_critical_recommendation(self):
        e = make_entry(is_system_critical=True)
        engine = self._engine()
        result = engine.recommend(e)
        assert "do not disable" in result.recommendation.lower()
        assert result.risk_score == 0.0
        assert result.risk_flags == []

    def test_suspicious_recommendation_includes_flags(self):
        e = make_entry(
            executable_path=r"C:\Users\user\AppData\Local\Temp\payload.exe",
            file_exists=True,
            publisher=None,
        )
        engine = self._engine()
        result = engine.recommend(e)
        assert result.risk_score >= 0.40
        assert result.category == StartupCategory.SUSPICIOUS
        assert "Investigate" in result.recommendation

    def test_heavy_app_recommendation(self):
        e = make_entry(
            name="Docker Desktop",
            executable_path=r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
            impact_level=ImpactLevel.HIGH,
            impact_score=0.80,
            publisher="Docker, Inc.",
            file_exists=True,
        )
        engine = self._engine()
        result = engine.recommend(e)
        assert result.category == StartupCategory.HEAVY_STARTUP
        assert "consider disabling" in result.recommendation.lower()

    def test_optional_recommendation(self):
        e = make_entry(
            name="TinyHelper",
            executable_path=r"C:\Program Files\Helper\helper.exe",
            impact_level=ImpactLevel.MINIMAL,
            impact_score=0.05,
            publisher="Corp",
            file_exists=True,
        )
        engine = self._engine()
        result = engine.recommend(e)
        assert result.category == StartupCategory.OPTIONAL
        assert "disable" in result.recommendation.lower()

    def test_recommend_populates_all_fields(self):
        e = make_entry(publisher=None, file_exists=True)
        engine = self._engine()
        result = engine.recommend(e)
        assert isinstance(result.risk_score, float)
        assert isinstance(result.risk_flags, list)
        assert isinstance(result.category, StartupCategory)
        assert isinstance(result.recommendation, str)
        assert isinstance(result.recommendation_reason, str)
        assert result.recommendation != ""
        assert result.recommendation_reason != ""

    def test_returns_same_object(self):
        e = make_entry()
        engine = self._engine()
        result = engine.recommend(e)
        assert result is e  # mutates and returns same instance


# ---------------------------------------------------------------------------
# False-positive guard: system apps must not be flagged as dangerous
# ---------------------------------------------------------------------------
class TestFalsePositiveGuard:
    """
    Security requirement: known Windows system apps must NEVER be flagged
    as suspicious or recommended for disabling.
    """

    SYSTEM_EXECUTABLES = [
        (r"C:\Windows\System32\ctfmon.exe",         "ctfmon"),
        (r"C:\Windows\explorer.exe",                "Explorer"),
        (r"C:\Windows\System32\SecurityHealthSysTray.exe", "SecurityHealthSysTray"),
        (r"C:\Program Files\Windows Defender\MSASCuiL.exe", "WindowsDefender"),
    ]

    @pytest.mark.parametrize("exe,name", SYSTEM_EXECUTABLES)
    def test_system_exe_not_suspicious(self, exe, name):
        from app.startup_analyzer.impact_engine import ImpactEngine
        from unittest.mock import patch, MagicMock

        engine = ImpactEngine()
        recommender = RecommendationEngine()
        e = make_entry(name=name, executable_path=exe)

        with patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat:
            mock_stat.return_value = MagicMock(st_size=200_000)
            engine.score(e)
        recommender.recommend(e)

        assert e.is_system_critical is True, f"{name} must be system_critical"
        assert e.risk_score == 0.0,          f"{name} must have 0 risk"
        assert e.category == StartupCategory.SYSTEM_CRITICAL
        assert "do not disable" in e.recommendation.lower()
        assert e.impact_score <= 0.35,       f"{name} must be capped at 0.35 impact"

    def test_antivirus_not_flagged(self):
        """Common AV startup entries should not generate suspicious flags."""
        av_entries = [
            (r"C:\Program Files\Windows Defender\MSASCuiL.exe", "WindowsDefender"),
            (r"C:\ProgramData\Microsoft\Windows Defender\Platform\4.18.0.0\MsMpEng.exe", "MsMpEng"),
        ]
        from app.startup_analyzer.impact_engine import ImpactEngine
        from unittest.mock import patch, MagicMock

        for exe, name in av_entries:
            e = make_entry(name=name, executable_path=exe)
            with patch("app.startup_analyzer.impact_engine.Path.stat") as m:
                m.return_value = MagicMock(st_size=1_000_000)
                ImpactEngine().score(e)
            RecommendationEngine().recommend(e)
            assert e.risk_score == 0.0, f"AV entry {name} got non-zero risk"
