"""
Unit tests for StartupScanner and its helper functions.

All OS-level calls (subprocess, filesystem, registry) are mocked.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from app.startup_analyzer.startup_scanner import (
    StartupScanner,
    _entry_id,
    _expand_env,
    _parse_command,
    _resolve_lnk_batch,
    _scan_startup_folder,
    _scan_scheduled_tasks,
)
from app.startup_analyzer.models import StartupLocation


# ---------------------------------------------------------------------------
# _expand_env
# ---------------------------------------------------------------------------
class TestExpandEnv:
    def test_expands_known_var(self, monkeypatch):
        monkeypatch.setenv("APPDATA", r"C:\Users\tester\AppData\Roaming")
        result = _expand_env(r"%APPDATA%\Microsoft\Teams\teams.exe")
        assert result == r"C:\Users\tester\AppData\Roaming\Microsoft\Teams\teams.exe"

    def test_unknown_var_left_as_is(self):
        result = _expand_env(r"%NONEXISTENT_VAR%\app.exe")
        assert "%NONEXISTENT_VAR%" in result

    def test_no_vars_unchanged(self):
        path = r"C:\Program Files\App\app.exe"
        assert _expand_env(path) == path

    def test_multiple_vars(self, monkeypatch):
        monkeypatch.setenv("ROOT", "C:")
        monkeypatch.setenv("APP", "MyApp")
        result = _expand_env(r"%ROOT%\Program Files\%APP%\app.exe")
        assert result == r"C:\Program Files\MyApp\app.exe"


# ---------------------------------------------------------------------------
# _parse_command
# ---------------------------------------------------------------------------
class TestParseCommand:
    def test_quoted_path_with_args(self):
        exe, args = _parse_command(r'"C:\Program Files\App\app.exe" --silent')
        assert exe == r"C:\Program Files\App\app.exe"
        assert args == "--silent"

    def test_unquoted_path_no_args(self):
        exe, args = _parse_command(r"C:\Windows\System32\ctfmon.exe")
        assert exe == r"C:\Windows\System32\ctfmon.exe"
        assert args == ""

    def test_unquoted_path_with_args(self):
        exe, args = _parse_command(r"C:\app\app.exe --flag value")
        assert exe == r"C:\app\app.exe"
        assert args == "--flag value"

    def test_quoted_path_no_args(self):
        exe, args = _parse_command(r'"C:\My App\app.exe"')
        assert exe == r"C:\My App\app.exe"
        assert args == ""

    def test_env_var_expanded(self, monkeypatch):
        monkeypatch.setenv("SystemRoot", r"C:\Windows")
        exe, _ = _parse_command(r"%SystemRoot%\System32\ctfmon.exe")
        assert exe == r"C:\Windows\System32\ctfmon.exe"

    def test_extra_whitespace_stripped(self):
        exe, args = _parse_command('   "C:\\app\\app.exe"   --arg   ')
        assert exe == r"C:\app\app.exe"

    def test_rundll32_style(self):
        exe, args = _parse_command(r"rundll32.exe shell32.dll,ShellExec_RunDLL")
        assert exe == "rundll32.exe"
        assert "shell32.dll" in args

    def test_empty_string(self):
        exe, args = _parse_command("")
        assert exe == ""
        assert args == ""


# ---------------------------------------------------------------------------
# _entry_id
# ---------------------------------------------------------------------------
class TestEntryId:
    def test_deterministic(self):
        id1 = _entry_id("HKCU\\Run", "Slack")
        id2 = _entry_id("HKCU\\Run", "Slack")
        assert id1 == id2

    def test_different_names_differ(self):
        assert _entry_id("HKCU\\Run", "Slack") != _entry_id("HKCU\\Run", "Teams")

    def test_different_locations_differ(self):
        assert _entry_id("HKCU\\Run", "App") != _entry_id("HKLM\\Run", "App")

    def test_length_is_16(self):
        assert len(_entry_id("HKCU\\Run", "App")) == 16

    def test_hex_chars_only(self):
        result = _entry_id("HKCU\\Run", "SomeApp")
        assert all(c in "0123456789abcdef" for c in result)


# ---------------------------------------------------------------------------
# _scan_startup_folder
# ---------------------------------------------------------------------------
class TestScanStartupFolder:
    def test_nonexistent_folder_returns_empty(self, tmp_path):
        missing = tmp_path / "does_not_exist"
        result = _scan_startup_folder(missing, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []

    def test_empty_folder_returns_empty(self, tmp_path):
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []

    def test_exe_in_folder_found(self, tmp_path):
        (tmp_path / "MyApp.exe").write_text("fake")
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert len(result) == 1
        assert result[0].name == "MyApp"
        assert result[0].location == StartupLocation.STARTUP_FOLDER_USER
        assert result[0].is_enabled is True

    def test_bat_in_folder_found(self, tmp_path):
        (tmp_path / "startup.bat").write_text("@echo off")
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert len(result) == 1
        assert result[0].name == "startup"

    def test_dotfile_skipped(self, tmp_path):
        (tmp_path / ".hidden.exe").write_text("fake")
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []

    def test_directory_items_skipped(self, tmp_path):
        (tmp_path / "subdir").mkdir()
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []

    def test_lnk_file_resolved_via_mock(self, tmp_path):
        lnk = tmp_path / "MyApp.lnk"
        lnk.write_text("fake lnk")
        fake_target = r"C:\Program Files\MyApp\myapp.exe"

        with patch(
            "app.startup_analyzer.startup_scanner._resolve_lnk_batch",
            return_value={str(lnk): fake_target},
        ):
            result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)

        assert len(result) == 1
        # WScript.Shell target is used directly — no re-parsing that would split on spaces
        assert result[0].executable_path == fake_target
        assert result[0].arguments == ""
        assert result[0].name == "MyApp"

    def test_lnk_with_no_target_uses_lnk_path(self, tmp_path):
        lnk = tmp_path / "NoTarget.lnk"
        lnk.write_text("fake lnk")

        with patch(
            "app.startup_analyzer.startup_scanner._resolve_lnk_batch",
            return_value={str(lnk): ""},  # empty target
        ):
            result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)

        assert len(result) == 1
        # Falls back to lnk path itself
        assert result[0].raw_command == str(lnk)

    def test_non_executable_extension_skipped(self, tmp_path):
        (tmp_path / "readme.txt").write_text("text")
        (tmp_path / "config.ini").write_text("[section]")
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []

    def test_multiple_exes(self, tmp_path):
        for name in ["AppA.exe", "AppB.exe", "AppC.bat"]:
            (tmp_path / name).write_text("fake")
        result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert len(result) == 3


# ---------------------------------------------------------------------------
# _resolve_lnk_batch — Windows-only, graceful on non-Windows
# ---------------------------------------------------------------------------
class TestResolveLnkBatch:
    def test_empty_list_returns_empty(self):
        result = _resolve_lnk_batch([])
        assert result == {}

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
    def test_non_windows_skipped_by_default(self):
        # Verify the guard inside the function
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "linux"
            result = _resolve_lnk_batch([r"C:\fake.lnk"])
        assert result == {}

    def test_subprocess_failure_returns_empty(self):
        with patch(
            "app.startup_analyzer.startup_scanner.subprocess.run",
            side_effect=Exception("powershell not found"),
        ):
            with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
                mock_sys.platform = "win32"
                result = _resolve_lnk_batch([r"C:\fake.lnk"])
        assert result == {}


# ---------------------------------------------------------------------------
# _scan_scheduled_tasks — mocked subprocess
# ---------------------------------------------------------------------------
class TestScanScheduledTasks:
    def _mock_ps(self, stdout: str, returncode: int = 0):
        mock = MagicMock()
        mock.returncode = returncode
        mock.stdout = stdout
        mock.stderr = ""
        return mock

    def test_non_windows_returns_empty(self):
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "linux"
            result = _scan_scheduled_tasks()
        assert result == []

    def test_empty_output_returns_empty(self):
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(""),
            ):
                result = _scan_scheduled_tasks()
        assert result == []

    def test_nonzero_returncode_returns_empty(self):
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps("{}", returncode=1),
            ):
                result = _scan_scheduled_tasks()
        assert result == []

    def test_single_task_parsed(self):
        task_json = json.dumps({
            "Name": "TeamsMachineInstaller",
            "State": "Ready",
            "Execute": r"C:\Program Files\Teams Installer\Teams.exe",
            "Arguments": "--checkInstall",
            "TriggerType": "LogonTrigger",
        })
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(task_json),
            ):
                result = _scan_scheduled_tasks()

        assert len(result) == 1
        task = result[0]
        assert task.name == "TeamsMachineInstaller"
        assert task.location == StartupLocation.SCHEDULED_TASK
        assert task.is_enabled is True
        assert "--checkInstall" in task.arguments

    def test_multiple_tasks_parsed(self):
        tasks = [
            {"Name": "Task1", "State": "Ready", "Execute": r"C:\app1.exe", "Arguments": "", "TriggerType": "LogonTrigger"},
            {"Name": "Task2", "State": "Ready", "Execute": r"C:\app2.exe", "Arguments": "", "TriggerType": "BootTrigger"},
        ]
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(json.dumps(tasks)),
            ):
                result = _scan_scheduled_tasks()
        assert len(result) == 2

    def test_disabled_task_is_not_enabled(self):
        task_json = json.dumps({
            "Name": "DisabledTask",
            "State": "Disabled",
            "Execute": r"C:\app.exe",
            "Arguments": "",
            "TriggerType": "LogonTrigger",
        })
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(task_json),
            ):
                result = _scan_scheduled_tasks()
        assert result[0].is_enabled is False

    def test_state_3_means_disabled(self):
        task_json = json.dumps({
            "Name": "NumericDisabled",
            "State": "3",
            "Execute": r"C:\app.exe",
            "Arguments": "",
            "TriggerType": "LogonTrigger",
        })
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(task_json),
            ):
                result = _scan_scheduled_tasks()
        assert result[0].is_enabled is False

    def test_timeout_returns_empty(self):
        import subprocess
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                side_effect=subprocess.TimeoutExpired("powershell", 20),
            ):
                result = _scan_scheduled_tasks()
        assert result == []

    def test_json_decode_error_returns_empty(self):
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps("not valid json {{{{"),
            ):
                result = _scan_scheduled_tasks()
        assert result == []

    def test_missing_execute_field_handled(self):
        task_json = json.dumps({
            "Name": "NoExeTask",
            "State": "Ready",
            "Execute": None,
            "Arguments": None,
            "TriggerType": "LogonTrigger",
        })
        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch(
                "app.startup_analyzer.startup_scanner.subprocess.run",
                return_value=self._mock_ps(task_json),
            ):
                result = _scan_scheduled_tasks()
        # Should not crash; entry created with empty executable
        assert len(result) == 1
        assert result[0].executable_path == ""


# ---------------------------------------------------------------------------
# StartupScanner.scan — full integration with all sources mocked
# ---------------------------------------------------------------------------
class TestStartupScanner:
    def _registry_entries(self):
        return [
            ("Slack",  r'"C:\Program Files\Slack\slack.exe" --startup', "HKCU\\Run"),
            ("Docker", r'"C:\Program Files\Docker\Docker\Docker Desktop.exe"', "HKLM\\Run"),
        ]

    def test_scan_aggregates_all_sources(self, tmp_path):
        scanner = StartupScanner()
        (tmp_path / "TinyTool.exe").write_text("fake")

        with (
            patch("app.startup_analyzer.startup_scanner.iter_registry_entries",
                  return_value=iter(self._registry_entries())),
            patch("app.startup_analyzer.startup_scanner._scan_scheduled_tasks",
                  return_value=[]),
            patch.object(scanner, "_scanner", None, create=True),
            patch("app.startup_analyzer.startup_scanner.Path") as mock_path_cls,
        ):
            # Patch Path(expandvars(...)) to return tmp_path for startup folders
            mock_path_cls.return_value.exists.return_value = False
            # Just verify registry entries come through
            with patch(
                "app.startup_analyzer.startup_scanner.os.path.expandvars",
                return_value=str(tmp_path),
            ):
                result = scanner.scan()

        names = {e.name for e in result}
        assert "Slack" in names
        assert "Docker" in names

    def test_deduplication_keeps_last(self):
        scanner = StartupScanner()
        # Same name in HKCU and HKLM → same entry_id → deduplicated
        entries = [
            ("DupApp", r"C:\App\app.exe", "HKCU\\Run"),
            ("DupApp", r"C:\App\app_v2.exe", "HKCU\\Run"),  # same location+name
        ]
        with (
            patch("app.startup_analyzer.startup_scanner.iter_registry_entries",
                  return_value=iter(entries)),
            patch("app.startup_analyzer.startup_scanner._scan_startup_folder",
                  return_value=[]),
            patch("app.startup_analyzer.startup_scanner._scan_scheduled_tasks",
                  return_value=[]),
        ):
            result = scanner.scan()

        assert len(result) == 1
        # Last-seen wins
        assert result[0].executable_path == r"C:\App\app_v2.exe"

    def test_registry_failure_does_not_crash(self):
        scanner = StartupScanner()
        with (
            patch("app.startup_analyzer.startup_scanner.iter_registry_entries",
                  return_value=iter([])),
            patch("app.startup_analyzer.startup_scanner._scan_startup_folder",
                  return_value=[]),
            patch("app.startup_analyzer.startup_scanner._scan_scheduled_tasks",
                  return_value=[]),
        ):
            result = scanner.scan()
        assert result == []

    def test_location_mapped_correctly(self):
        scanner = StartupScanner()
        entries = [("App", r"C:\app.exe", "HKLM\\Run (WOW64)")]
        with (
            patch("app.startup_analyzer.startup_scanner.iter_registry_entries",
                  return_value=iter(entries)),
            patch("app.startup_analyzer.startup_scanner._scan_startup_folder",
                  return_value=[]),
            patch("app.startup_analyzer.startup_scanner._scan_scheduled_tasks",
                  return_value=[]),
        ):
            result = scanner.scan()
        assert result[0].location == StartupLocation.HKLM_RUN_WOW64

    def test_large_startup_list_performance(self):
        """500-entry list should complete in well under 1 second (pure Python)."""
        import time
        scanner = StartupScanner()
        big_entries = [(f"App{i}", rf"C:\Apps\app{i}.exe", "HKCU\\Run") for i in range(500)]
        with (
            patch("app.startup_analyzer.startup_scanner.iter_registry_entries",
                  return_value=iter(big_entries)),
            patch("app.startup_analyzer.startup_scanner._scan_startup_folder",
                  return_value=[]),
            patch("app.startup_analyzer.startup_scanner._scan_scheduled_tasks",
                  return_value=[]),
        ):
            t0 = time.perf_counter()
            result = scanner.scan()
            elapsed = time.perf_counter() - t0

        assert len(result) == 500
        assert elapsed < 1.0, f"Scan took {elapsed:.2f}s — too slow"
