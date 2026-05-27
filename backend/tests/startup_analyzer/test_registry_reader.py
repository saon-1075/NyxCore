"""
Unit tests for registry_reader.

Key constraints:
  - iter_registry_entries() must NEVER call any registry-write API
  - On non-Windows platforms it must return an empty iterator silently
  - Access-denied keys must be skipped gracefully (not crash)
  - The module must open keys with KEY_READ only
"""
from __future__ import annotations

import sys
from unittest.mock import MagicMock, call, patch

import pytest

from app.startup_analyzer.registry_reader import (
    iter_registry_entries,
    _read_key,
)


# ---------------------------------------------------------------------------
# Cross-platform guard
# ---------------------------------------------------------------------------
class TestNonWindowsPlatform:
    def test_returns_empty_on_non_windows(self):
        with patch("app.startup_analyzer.registry_reader._HAS_WINREG", False):
            result = list(iter_registry_entries())
        assert result == []

    def test_read_key_returns_empty_on_non_windows(self):
        with patch("app.startup_analyzer.registry_reader._HAS_WINREG", False):
            result = list(_read_key(None, "FAKE\\KEY", "FAKE"))
        assert result == []


# ---------------------------------------------------------------------------
# _read_key — behaviour with mocked winreg
# ---------------------------------------------------------------------------
class TestReadKey:
    def _make_winreg_mock(self, values: list[tuple[str, str]]):
        """Return a patched winreg module yielding (name, data, REG_SZ) for each value."""
        mock_winreg = MagicMock()

        # OpenKey returns a fake handle
        fake_handle = MagicMock()
        mock_winreg.OpenKey.return_value = fake_handle

        # EnumValue returns values then raises OSError to signal end
        side_effects = [
            (name, data, 1)   # 1 = REG_SZ
            for name, data in values
        ] + [OSError("no more values")]
        mock_winreg.EnumValue.side_effect = side_effects

        return mock_winreg

    def test_yields_name_data_label(self):
        values = [("Slack", r'"C:\Program Files\Slack\slack.exe"')]
        mock_winreg = self._make_winreg_mock(values)

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU\\Run"))

        assert len(result) == 1
        name, data, label = result[0]
        assert name == "Slack"
        assert "slack.exe" in data
        assert label == "HKCU\\Run"

    def test_key_always_closed(self):
        values = [("App", r"C:\app.exe")]
        mock_winreg = self._make_winreg_mock(values)

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            list(_read_key(mock_winreg.HKEY_CURRENT_USER, "FAKE", "FAKE"))

        mock_winreg.CloseKey.assert_called_once()

    def test_key_closed_even_on_mid_enumeration_error(self):
        mock_winreg = self._make_winreg_mock([])
        # Simulate first EnumValue raising an unexpected error
        mock_winreg.EnumValue.side_effect = OSError("end")

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            list(_read_key(mock_winreg.HKEY_CURRENT_USER, "FAKE", "FAKE"))

        mock_winreg.CloseKey.assert_called_once()

    def test_missing_key_returns_empty(self):
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.side_effect = FileNotFoundError("key not found")

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_CURRENT_USER, "MISSING\\KEY", "HKCU\\Run"))

        assert result == []
        mock_winreg.CloseKey.assert_not_called()  # Key was never opened

    def test_permission_error_returns_empty(self):
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.side_effect = PermissionError("access denied")

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_LOCAL_MACHINE, "PROTECTED\\KEY", "HKLM\\Run"))

        assert result == []

    def test_oserror_on_open_returns_empty(self):
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.side_effect = OSError("generic OS error")

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_LOCAL_MACHINE, "BAD\\KEY", "HKLM\\Run"))

        assert result == []

    def test_empty_data_value_skipped(self):
        """Values with empty string data must be filtered out."""
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.return_value = MagicMock()
        mock_winreg.EnumValue.side_effect = [
            ("EmptyApp", "   ", 1),     # whitespace-only → skipped
            ("RealApp",  r"C:\app.exe", 1),
            OSError("done"),
        ]

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_CURRENT_USER, "RUN", "HKCU\\Run"))

        names = [r[0] for r in result]
        assert "EmptyApp" not in names
        assert "RealApp" in names

    def test_non_string_data_skipped(self):
        """Non-REG_SZ values (e.g. DWORD) must be skipped."""
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.return_value = MagicMock()
        mock_winreg.EnumValue.side_effect = [
            ("DwordValue", 42, 4),   # REG_DWORD — not a string
            ("StrValue",   r"C:\app.exe", 1),
            OSError("done"),
        ]

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
        ):
            result = list(_read_key(mock_winreg.HKEY_CURRENT_USER, "RUN", "HKCU\\Run"))

        names = [r[0] for r in result]
        assert "DwordValue" not in names
        assert "StrValue" in names


# ---------------------------------------------------------------------------
# Security: verify NO write APIs are called
# ---------------------------------------------------------------------------
class TestRegistryReadOnlySafety:
    WRITE_APIS = [
        "RegSetValue",
        "RegSetValueEx",
        "RegDeleteValue",
        "RegDeleteKey",
        "RegCreateKey",
        "RegCreateKeyEx",
        "SetValue",
        "DeleteValue",
        "DeleteKey",
        "CreateKey",
    ]

    def test_no_write_api_called(self):
        """iter_registry_entries must NEVER invoke any registry mutation API."""
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.return_value = MagicMock()
        # iter_registry_entries opens 5 registry keys; each needs at least an
        # OSError to signal end-of-values.  Provide enough entries for all keys.
        mock_winreg.EnumValue.side_effect = [
            ("App", r"C:\app.exe", 1),
        ] + [OSError("done")] * 20   # extra OSErrors cover all 5 keys
        # KEY_READ constant (value 0x20019 on Win32, mock doesn't care about value)
        mock_winreg.KEY_READ = 0x20019
        mock_winreg.KEY_WOW64_64KEY = 0x0100

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
            patch("app.startup_analyzer.registry_reader._HKCU", mock_winreg.HKEY_CURRENT_USER),
            patch("app.startup_analyzer.registry_reader._HKLM", mock_winreg.HKEY_LOCAL_MACHINE),
            patch("app.startup_analyzer.registry_reader._READ", 0x20019 | 0x0100),
        ):
            list(iter_registry_entries())

        # Verify no write method was called on the mock
        for write_api in self.WRITE_APIS:
            method = getattr(mock_winreg, write_api, None)
            if method is not None:
                method.assert_not_called(), f"Write API {write_api} was called!"

    def test_openkey_uses_key_read_flag(self):
        """OpenKey must be called with read-only access flags."""
        mock_winreg = MagicMock()
        mock_winreg.OpenKey.return_value = MagicMock()
        mock_winreg.EnumValue.side_effect = OSError("done")
        mock_winreg.KEY_READ = 0x20019
        mock_winreg.KEY_WOW64_64KEY = 0x0100

        read_flag = 0x20019 | 0x0100

        with (
            patch("app.startup_analyzer.registry_reader._HAS_WINREG", True),
            patch("app.startup_analyzer.registry_reader.winreg", mock_winreg, create=True),
            patch("app.startup_analyzer.registry_reader._HKCU", mock_winreg.HKEY_CURRENT_USER),
            patch("app.startup_analyzer.registry_reader._HKLM", mock_winreg.HKEY_LOCAL_MACHINE),
            patch("app.startup_analyzer.registry_reader._READ", read_flag),
        ):
            list(iter_registry_entries())

        for open_call in mock_winreg.OpenKey.call_args_list:
            _, kwargs = open_call if len(open_call) == 2 else (open_call[0], {})
            args = open_call[0]
            # Third positional arg (index 2) is reserved (0), fourth is access flag
            if len(args) >= 4:
                access_flag = args[3]
                assert access_flag == read_flag, \
                    f"OpenKey called with access flag {access_flag:#x}, expected {read_flag:#x}"
