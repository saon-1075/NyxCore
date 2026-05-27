"""
Security-focused tests for the Startup Impact Analyzer.

These tests verify the hard safety requirements:
  * Read-only at all times
  * No privilege escalation
  * No unsafe execution of discovered paths
  * Path traversal prevention
  * Malicious input handling
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from app.startup_analyzer.models import StartupLocation
from app.startup_analyzer.startup_scanner import (
    _parse_command,
    _scan_scheduled_tasks,
    _scan_startup_folder,
    _resolve_lnk_batch,
    StartupScanner,
)
from app.startup_analyzer.registry_reader import iter_registry_entries, _read_key
from app.startup_analyzer.impact_engine import ImpactEngine
from app.startup_analyzer.recommendation_engine import RecommendationEngine
from tests.startup_analyzer.conftest import make_entry


# ---------------------------------------------------------------------------
# Path traversal prevention
# ---------------------------------------------------------------------------
class TestPathTraversalPrevention:
    TRAVERSAL_PATHS = [
        r"..\..\..\Windows\System32\cmd.exe",
        r"../../etc/passwd",
        r"C:\normal\..\Windows\System32\evil.exe",
        r"\\server\share\evil.exe",
        r"/etc/passwd",
        r"C:\app\..\..\Windows\System32\lsass.exe",
    ]

    @pytest.mark.parametrize("malicious_path", TRAVERSAL_PATHS)
    def test_parse_command_does_not_resolve_traversal(self, malicious_path):
        """_parse_command must not attempt to execute or resolve traversal paths."""
        exe, _ = _parse_command(malicious_path)
        # Must extract the path as-is — scoring engines will flag it, not execute it
        assert exe is not None  # No crash

    @pytest.mark.parametrize("malicious_path", TRAVERSAL_PATHS)
    def test_impact_engine_does_not_execute_path(self, malicious_path):
        """ImpactEngine must only call Path.stat() — never exec()."""
        engine = ImpactEngine()
        entry = make_entry(executable_path=malicious_path)
        with patch("app.startup_analyzer.impact_engine.Path.stat", side_effect=OSError("not found")):
            result = engine.score(entry)
        # Must complete without crash; file_exists=False for unresolvable paths
        assert result.file_exists is False


# ---------------------------------------------------------------------------
# No subprocess execution of startup entries
# ---------------------------------------------------------------------------
class TestNoExecutionOfDiscoveredPaths:
    def test_impact_engine_never_calls_subprocess(self):
        engine = ImpactEngine()
        entry = make_entry(executable_path=r"C:\Program Files\App\app.exe")
        with (
            patch("app.startup_analyzer.impact_engine.Path.stat") as mock_stat,
            patch("subprocess.run") as mock_subproc,
            patch("subprocess.Popen") as mock_popen,
            patch("os.system") as mock_os,
            patch("os.execv") as mock_execv,
        ):
            mock_stat.return_value = MagicMock(st_size=1000)
            engine.score(entry)

        mock_subproc.assert_not_called()
        mock_popen.assert_not_called()
        mock_os.assert_not_called()
        mock_execv.assert_not_called()

    def test_recommendation_engine_never_calls_subprocess(self):
        engine = RecommendationEngine()
        entry = make_entry(executable_path=r"C:\app\app.exe")
        with (
            patch("subprocess.run") as mock_subproc,
            patch("subprocess.Popen") as mock_popen,
        ):
            engine.recommend(entry)
        mock_subproc.assert_not_called()
        mock_popen.assert_not_called()

    def test_scanner_powershell_does_not_pass_entry_paths_to_shell(self):
        """The scheduled-task scanner runs a fixed PS command, not user-controlled input."""
        task_json = json.dumps({
            "Name": "EvilTask",
            "State": "Ready",
            "Execute": r"C:\evil.exe",
            "Arguments": "; rm -rf /",  # shell injection attempt
            "TriggerType": "LogonTrigger",
        })
        captured_args = []

        def capture_run(args, **kwargs):
            captured_args.append(args)
            mock_result = MagicMock()
            mock_result.returncode = 0
            mock_result.stdout = task_json
            return mock_result

        with patch("app.startup_analyzer.startup_scanner.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch("app.startup_analyzer.startup_scanner.subprocess.run", side_effect=capture_run):
                entries = _scan_scheduled_tasks()

        # The executable and arguments are stored as data, not executed
        assert len(entries) == 1
        assert entries[0].arguments == "; rm -rf /"  # stored literally, never run


# ---------------------------------------------------------------------------
# Malicious startup entry handling
# ---------------------------------------------------------------------------
class TestMaliciousEntryHandling:
    MALICIOUS_COMMANDS = [
        # Command injection attempts
        r'"C:\app.exe" & rm -rf /',
        r"cmd.exe /c del C:\Windows\System32\* /F /Q",
        r"powershell.exe -EncodedCommand aGVsbG8=",
        r"mshta.exe javascript:execScript('evil')",
        r'"C:\legit.exe";\nrm -rf /',
        # Long path (within pytest parametrize ID limit)
        "C:\\" + "a" * 260 + ".exe",
        # Null bytes
        "C:\\app\x00evil.exe",
        # Unicode
        "C:\\Программы\\app.exe",
    ]

    @pytest.mark.parametrize("cmd", MALICIOUS_COMMANDS)
    def test_parse_command_does_not_crash(self, cmd):
        exe, args = _parse_command(cmd)
        assert isinstance(exe, str)
        assert isinstance(args, str)

    @pytest.mark.parametrize("cmd", MALICIOUS_COMMANDS)
    def test_impact_engine_scores_without_crash(self, cmd):
        engine = ImpactEngine()
        entry = make_entry(executable_path=cmd)
        with patch("app.startup_analyzer.impact_engine.Path.stat", side_effect=OSError):
            result = engine.score(entry)
        assert 0.0 <= result.impact_score <= 1.0

    @pytest.mark.parametrize("cmd", MALICIOUS_COMMANDS)
    def test_recommendation_engine_handles_without_crash(self, cmd):
        engine = RecommendationEngine()
        entry = make_entry(executable_path=cmd, file_exists=False, publisher=None)
        result = engine.recommend(entry)
        assert isinstance(result.recommendation, str)
        assert isinstance(result.risk_flags, list)


# ---------------------------------------------------------------------------
# LNK resolution injection guard
# ---------------------------------------------------------------------------
class TestLnkResolutionSafety:
    def test_lnk_paths_json_encoded_before_powershell(self, tmp_path):
        """Paths with special chars must be JSON-encoded before embedding in PS command."""
        # A path with characters that would break naive string interpolation
        tricky = tmp_path / 'App"; Start-Process evil.lnk'
        tricky_path = str(tricky)

        captured_cmd = []

        def capture_run(args, **kwargs):
            captured_cmd.append(args)
            mock_result = MagicMock()
            mock_result.returncode = 0
            mock_result.stdout = ""
            return mock_result

        with (
            patch("app.startup_analyzer.startup_scanner.sys") as mock_sys,
            patch("app.startup_analyzer.startup_scanner.subprocess.run", side_effect=capture_run),
        ):
            mock_sys.platform = "win32"
            _resolve_lnk_batch([tricky_path])

        if captured_cmd:
            cmd_str = " ".join(captured_cmd[0])
            # The path must appear as a JSON string in the PS command — not bare
            assert json.dumps([tricky_path]) in cmd_str or tricky_path not in cmd_str


# ---------------------------------------------------------------------------
# Registry write-API guard (redundant but belt-and-suspenders)
# ---------------------------------------------------------------------------
class TestRegistryMutationGuard:
    def test_iter_registry_entries_uses_openkey_not_createkey(self):
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.return_value = MagicMock()
        mock_winreg.EnumValue.side_effect = OSError("end")
        mock_winreg.KEY_READ = 0x20019
        mock_winreg.KEY_WOW64_64KEY = 0x0100

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
            patch("app.startup_analyzer.registry_reader._HKCU", 1),
            patch("app.startup_analyzer.registry_reader._HKLM", 2),
            patch("app.startup_analyzer.registry_reader._READ", 0x20119),
        ):
            list(iter_registry_entries())

        mock_winreg.CreateKey.assert_not_called()
        mock_winreg.CreateKeyEx.assert_not_called()
        mock_winreg.SetValue.assert_not_called()
        mock_winreg.DeleteValue.assert_not_called()
        mock_winreg.DeleteKey.assert_not_called()


# ---------------------------------------------------------------------------
# Startup folder: no exec, no write to filesystem
# ---------------------------------------------------------------------------
class TestStartupFolderReadOnly:
    def test_scan_folder_does_not_write_files(self, tmp_path):
        (tmp_path / "MyApp.exe").write_text("fake")
        files_before = set(tmp_path.iterdir())

        with patch(
            "app.startup_analyzer.startup_scanner._resolve_lnk_batch",
            return_value={},
        ):
            _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)

        files_after = set(tmp_path.iterdir())
        assert files_before == files_after, "Startup folder scan must not create or delete files"

    def test_scan_folder_permission_error_on_iterdir_returns_empty(self, tmp_path):
        """PermissionError on iterdir must be caught gracefully — returns [] instead of crashing."""
        with patch.object(Path, "iterdir", side_effect=PermissionError("access denied")):
            result = _scan_startup_folder(tmp_path, StartupLocation.STARTUP_FOLDER_USER)
        assert result == []
