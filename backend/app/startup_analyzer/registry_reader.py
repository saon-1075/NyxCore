"""
Read-only Windows registry access for startup keys.

Safety guarantees
-----------------
* Opens every key with ``KEY_READ`` only â€” write access is never requested.
* Never calls ``RegSetValue``, ``RegDeleteValue``, or any mutating API.
* Gracefully returns an empty list on non-Windows platforms or when a key
  does not exist / access is denied.
"""
from __future__ import annotations

import logging
import sys
from typing import Generator

logger = logging.getLogger(__name__)

# Registry constants are declared here so the rest of the module compiles on
# non-Windows platforms (Linux CI, macOS dev machines, etc.).
if sys.platform == "win32":
    import winreg
    _HKCU = winreg.HKEY_CURRENT_USER
    _HKLM = winreg.HKEY_LOCAL_MACHINE
    _READ  = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
    _HAS_WINREG = True
else:
    _HAS_WINREG = False


# ---------------------------------------------------------------------------
# Key map: (hive, subkey_path) â†’ human-readable location label
# ---------------------------------------------------------------------------
_STARTUP_KEYS: list[tuple[object, str, str]] = [
    # (hive, subkey, location-label)
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run",      "HKCU\\Run"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\RunOnce",  "HKCU\\RunOnce"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",      "HKLM\\Run"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",  "HKLM\\RunOnce"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run",  "HKLM\\Run (WOW64)"),
]

def _hive(label: str):  # type: ignore[return]
    """Return the winreg hive constant for a label string."""
    return _HKCU if label == "HKCU" else _HKLM


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def iter_registry_entries() -> Generator[tuple[str, str, str], None, None]:
    """Yield ``(name, command, location_label)`` for every startup registry value.

    Non-Windows platforms, permission errors, and missing keys all produce
    an empty sequence rather than exceptions â€” the caller never has to guard.
    """
    if not _HAS_WINREG:
        logger.debug("registry_reader: non-Windows platform, skipping registry scan")
        return

    for hive_label, subkey, location_label in _STARTUP_KEYS:
        yield from _read_key(_hive(hive_label), subkey, location_label)


def _read_key(
    hive: object,
    subkey: str,
    location_label: str,
) -> Generator[tuple[str, str, str], None, None]:
    """Open *subkey* under *hive* read-only and yield (name, data, location_label)."""
    if not _HAS_WINREG:
        return

    try:
        key_handle = winreg.OpenKey(hive, subkey, 0, _READ)  # type: ignore[name-defined]
    except FileNotFoundError:
        logger.debug("registry key not found: %s", subkey)
        return
    except PermissionError:
        logger.warning("access denied reading registry key: %s", subkey)
        return
    except OSError as exc:
        logger.warning("could not open registry key %s: %s", subkey, exc)
        return

    try:
        index = 0
        while True:
            try:
                name, data, _ = winreg.EnumValue(key_handle, index)  # type: ignore[name-defined]
                if isinstance(data, str) and data.strip():
                    yield name, data.strip(), location_label
                index += 1
            except OSError:
                # EnumValue raises OSError when index exceeds the value count.
                break
    finally:
        winreg.CloseKey(key_handle)  # type: ignore[name-defined]
