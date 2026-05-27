"""
Startup entry collection from all Windows sources.

Sources scanned
---------------
1. Registry Run / RunOnce keys  (via registry_reader)
2. User startup folder          (%APPDATA%/.../Startup)
3. All-users startup folder     (%ProgramData%/.../Startup)
4. Scheduled Tasks              (PowerShell Get-ScheduledTask â€” best-effort)

Each source is isolated so a failure in one never blocks the others.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

from app.startup_analyzer.models import StartupEntry, StartupLocation
from app.startup_analyzer.registry_reader import iter_registry_entries

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Path parsing helpers
# ---------------------------------------------------------------------------
_QUOTED_RE = re.compile(r'^"([^"]+)"(.*)', re.DOTALL)
_ENV_VAR_RE = re.compile(r'%([^%]+)%')


def _expand_env(s: str) -> str:
    """Expand %VAR% placeholders using the current process environment."""
    return _ENV_VAR_RE.sub(lambda m: os.environ.get(m.group(1), m.group(0)), s)


def _parse_command(raw: str) -> tuple[str, str]:
    """Return ``(executable_path, arguments)`` from a raw startup command string.

    Handles:
    * Quoted paths:   ``"C:\\Program Files\\App\\app.exe" --flag``
    * Unquoted paths: ``C:\\Windows\\System32\\ctfmon.exe``
    * Paths with env: ``%SystemRoot%\\system32\\ctfmon.exe``
    * rundll32 etc.:  ``rundll32.exe shell32.dll,â€¦``
    """
    expanded = _expand_env(raw.strip())

    # Quoted executable
    m = _QUOTED_RE.match(expanded)
    if m:
        exe, args = m.group(1).strip(), m.group(2).strip()
        return exe, args

    # Unquoted â€” split on first space (handles simple cases well enough)
    parts = expanded.split(None, 1)
    if not parts:
        return "", ""
    exe = parts[0]
    args = parts[1] if len(parts) > 1 else ""
    return exe, args


def _entry_id(location: str, name: str) -> str:
    return hashlib.sha1(f"{location}:{name}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Startup folder scanner (resolves .lnk shortcuts via PowerShell)
# ---------------------------------------------------------------------------
_LNK_PS_CMD = (
    'param($p) try { (New-Object -COM WScript.Shell).CreateShortcut($p).TargetPath }'
    ' catch { "" }'
)

_LNK_BATCH_PS = (
    'param([string[]]$paths) '
    '$sh = New-Object -COM WScript.Shell; '
    '$paths | ForEach-Object { try { $sh.CreateShortcut($_).TargetPath } catch { "" } }'
)


def _resolve_lnk_batch(lnk_paths: list[str]) -> dict[str, str]:
    """Resolve multiple .lnk files in a single PowerShell call.  Returns pathâ†’target map."""
    if not lnk_paths or sys.platform != "win32":
        return {}
    try:
        escaped = json.dumps(lnk_paths)
        ps = (
            f"$sh=New-Object -COM WScript.Shell;"
            f"({escaped}|ConvertFrom-Json)|ForEach-Object{{try{{$sh.CreateShortcut($_).TargetPath}}catch{{''}}}}|"
            f"ForEach-Object{{$_}}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        targets = [t.strip() for t in result.stdout.strip().splitlines()]
        return dict(zip(lnk_paths, targets))
    except Exception as exc:
        logger.debug("lnk batch resolution failed: %s", exc)
        return {}


def _scan_startup_folder(folder: Path, location: StartupLocation) -> list[StartupEntry]:
    if not folder.exists():
        return []

    entries: list[StartupEntry] = []
    lnk_files: list[str] = []
    non_lnk: list[tuple[str, Path]] = []

    try:
        items = list(folder.iterdir())
    except PermissionError:
        logger.warning("startup_scanner: cannot list %s â€” permission denied", folder)
        return []
    except OSError as exc:
        logger.warning("startup_scanner: cannot list %s: %s", folder, exc)
        return []

    for item in items:
        if item.is_dir() or item.name.startswith("."):
            continue
        if item.suffix.lower() == ".lnk":
            lnk_files.append(str(item))
        elif item.suffix.lower() in {".exe", ".bat", ".cmd", ".ps1", ".vbs"}:
            non_lnk.append((item.stem, item))

    # Resolve .lnk files in batch
    resolved = _resolve_lnk_batch(lnk_files)

    for lnk_path in lnk_files:
        target = resolved.get(lnk_path, "")
        name = Path(lnk_path).stem
        if target:
            # WScript.Shell returns the full resolved path â€” no further parsing needed.
            exe, args, raw = target, "", target
        else:
            raw = lnk_path
            exe, args = _parse_command(raw)
        entries.append(StartupEntry(
            entry_id=_entry_id(location.value, name),
            name=name,
            raw_command=raw,
            executable_path=exe,
            arguments=args,
            location=location,
            is_enabled=True,
        ))

    for name, item in non_lnk:
        entries.append(StartupEntry(
            entry_id=_entry_id(location.value, name),
            name=name,
            raw_command=str(item),
            executable_path=str(item),
            arguments="",
            location=location,
            is_enabled=True,
        ))

    return entries


# ---------------------------------------------------------------------------
# Scheduled task scanner (PowerShell â€” best-effort)
# ---------------------------------------------------------------------------
_TASK_PS = (
    "$ErrorActionPreference='SilentlyContinue';"
    "Get-ScheduledTask | ForEach-Object {"
    "  $t=$_; $trig=$t.Triggers|Where-Object{"
    "    $_.CimClass.CimClassName -match 'LogonTrigger|BootTrigger'"
    "  }|Select-Object -First 1;"
    "  if($trig){"
    "    $a=$t.Actions|Select-Object -First 1;"
    "    [PSCustomObject]@{"
    "      Name=$t.TaskName;"
    "      State=$t.State.ToString();"
    "      Execute=if($a){$a.Execute}else{''};"
    "      Arguments=if($a){$a.Arguments}else{''};"
    "      TriggerType=$trig.CimClass.CimClassName"
    "    }"
    "  }"
    "}|ConvertTo-Json -Compress"
)


def _scan_scheduled_tasks() -> list[StartupEntry]:
    if sys.platform != "win32":
        return []
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _TASK_PS],
            capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []

        raw_json = result.stdout.strip()
        data = json.loads(raw_json)
        # PowerShell outputs a dict (not list) when there's only one result
        if isinstance(data, dict):
            data = [data]

        entries: list[StartupEntry] = []
        for item in data:
            name = item.get("Name", "Unknown Task")
            exe  = _expand_env(item.get("Execute", "") or "")
            args = item.get("Arguments", "") or ""
            state = str(item.get("State", "")).lower()
            enabled = state not in {"disabled", "3"}  # 3 = Disabled in the enum

            raw = f"{exe} {args}".strip()
            entries.append(StartupEntry(
                entry_id=_entry_id(StartupLocation.SCHEDULED_TASK.value, name),
                name=name,
                raw_command=raw,
                executable_path=exe,
                arguments=args,
                location=StartupLocation.SCHEDULED_TASK,
                is_enabled=enabled,
            ))
        return entries
    except json.JSONDecodeError:
        logger.debug("scheduled task JSON parse failed (likely no tasks matched)")
        return []
    except subprocess.TimeoutExpired:
        logger.warning("scheduled task scan timed out â€” skipping")
        return []
    except Exception as exc:
        logger.warning("scheduled task scan error: %s", exc)
        return []


# ---------------------------------------------------------------------------
# Main scanner
# ---------------------------------------------------------------------------
_LOCATION_MAP: dict[str, StartupLocation] = {
    "HKCU\\Run":         StartupLocation.HKCU_RUN,
    "HKCU\\RunOnce":     StartupLocation.HKCU_RUN_ONCE,
    "HKLM\\Run":         StartupLocation.HKLM_RUN,
    "HKLM\\RunOnce":     StartupLocation.HKLM_RUN_ONCE,
    "HKLM\\Run (WOW64)": StartupLocation.HKLM_RUN_WOW64,
}


class StartupScanner:
    """Aggregates startup entries from all sources into a single de-duped list."""

    def scan(self) -> list[StartupEntry]:
        entries: list[StartupEntry] = []

        # 1. Registry
        for name, command, loc_label in iter_registry_entries():
            exe, args = _parse_command(command)
            location = _LOCATION_MAP.get(loc_label, StartupLocation.UNKNOWN)
            entries.append(StartupEntry(
                entry_id=_entry_id(loc_label, name),
                name=name,
                raw_command=command,
                executable_path=exe,
                arguments=args,
                location=location,
                is_enabled=True,
            ))

        # 2. Startup folders
        user_startup = Path(os.path.expandvars(
            r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
        ))
        all_startup = Path(os.path.expandvars(
            r"%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup"
        ))
        entries.extend(_scan_startup_folder(user_startup, StartupLocation.STARTUP_FOLDER_USER))
        entries.extend(_scan_startup_folder(all_startup,  StartupLocation.STARTUP_FOLDER_ALL))

        # 3. Scheduled tasks (best-effort, non-blocking)
        entries.extend(_scan_scheduled_tasks())

        # De-duplicate: same entry_id wins for the last-seen occurrence
        seen: dict[str, StartupEntry] = {}
        for e in entries:
            seen[e.entry_id] = e

        logger.info("startup_scanner: collected %d entries", len(seen))
        return list(seen.values())
