"""
Shared fixtures for startup-analyzer tests.

All entry builders are pure Python — no registry, no filesystem, no OS calls.
"""
from __future__ import annotations

import pytest

from app.startup_analyzer.models import (
    ImpactLevel,
    StartupCategory,
    StartupEntry,
    StartupLocation,
)


# ---------------------------------------------------------------------------
# Entry factory
# ---------------------------------------------------------------------------
def make_entry(
    *,
    name: str = "TestApp",
    executable_path: str = r"C:\Program Files\TestApp\testapp.exe",
    raw_command: str | None = None,
    arguments: str = "",
    location: StartupLocation = StartupLocation.HKCU_RUN,
    is_enabled: bool = True,
    file_exists: bool = True,
    file_size_bytes: int | None = 1_000_000,
    publisher: str | None = "Test Corp",
    impact_score: float = 0.0,
    impact_level: ImpactLevel = ImpactLevel.MINIMAL,
    risk_score: float = 0.0,
    risk_flags: list[str] | None = None,
    is_system_critical: bool = False,
    category: StartupCategory = StartupCategory.UNKNOWN,
) -> StartupEntry:
    from app.startup_analyzer.startup_scanner import _entry_id
    return StartupEntry(
        entry_id=_entry_id(location.value, name),
        name=name,
        raw_command=raw_command or executable_path,
        executable_path=executable_path,
        arguments=arguments,
        location=location,
        is_enabled=is_enabled,
        file_exists=file_exists,
        file_size_bytes=file_size_bytes,
        publisher=publisher,
        impact_score=impact_score,
        impact_level=impact_level,
        risk_score=risk_score,
        risk_flags=risk_flags or [],
        is_system_critical=is_system_critical,
        category=category,
    )


# ---------------------------------------------------------------------------
# Pre-built scenario fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def clean_entry():
    """Ordinary low-risk productivity app."""
    return make_entry(
        name="Slack",
        executable_path=r"C:\Program Files\Slack\slack.exe",
        publisher="Slack Technologies",
    )


@pytest.fixture
def system_critical_entry():
    """ctfmon — Windows input method manager, must not be flagged."""
    return make_entry(
        name="ctfmon",
        executable_path=r"C:\Windows\System32\ctfmon.exe",
        location=StartupLocation.HKLM_RUN,
        publisher="Microsoft Corporation",
        is_system_critical=True,
    )


@pytest.fixture
def missing_file_entry():
    """Executable that no longer exists on disk — orphaned startup entry."""
    return make_entry(
        name="GhostApp",
        executable_path=r"C:\Users\user\AppData\Local\Temp\ghost.exe",
        file_exists=False,
        file_size_bytes=None,
        publisher=None,
    )


@pytest.fixture
def temp_dir_entry():
    """Executable inside %TEMP% — high-risk signal."""
    return make_entry(
        name="suspicious",
        executable_path=r"C:\Users\user\AppData\Local\Temp\update.exe",
        publisher=None,
    )


@pytest.fixture
def double_extension_entry():
    """invoice.pdf.exe — hallmark double-extension trick."""
    return make_entry(
        name="invoice.pdf",
        executable_path=r"C:\Users\user\Downloads\invoice.pdf.exe",
        publisher=None,
    )


@pytest.fixture
def docker_entry():
    """Docker Desktop — known heavy app."""
    return make_entry(
        name="Docker Desktop",
        executable_path=r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
        file_size_bytes=300 * 1024 * 1024,
        publisher="Docker, Inc.",
    )


@pytest.fixture
def runonce_entry():
    """RunOnce entry — mild additional risk signal."""
    return make_entry(
        name="SetupHelper",
        executable_path=r"C:\Program Files\App\setup_helper.exe",
        location=StartupLocation.HKCU_RUN_ONCE,
        publisher=None,
    )
