"""Application configuration â€” read once at import."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

APP_TITLE = "SmartClean MCP API"
APP_VERSION = "0.1.0"


def _split_env(name: str, default: str = "") -> tuple[str, ...]:
    raw = os.environ.get(name, default)
    return tuple(p.strip() for p in raw.split(os.pathsep) if p.strip())


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://localhost:3000",
)
ALLOWED_ORIGINS: tuple[str, ...] = (
    _split_env("SMARTCLEAN_ALLOWED_ORIGINS") or DEFAULT_ALLOWED_ORIGINS
)

# If set (path-separator joined), every requested scan root must resolve
# under one of these prefixes. Empty = unrestricted (development mode).
ALLOWED_SCAN_ROOTS: tuple[Path, ...] = tuple(
    Path(p).expanduser().resolve()
    for p in _split_env("SMARTCLEAN_ALLOWED_SCAN_ROOTS")
)

# When True, the server forces the OS protected-paths denylist regardless
# of the request. Default True for safety.
FORCE_PROTECTED_PATHS: bool = _bool_env("SMARTCLEAN_FORCE_PROTECTED_PATHS", True)

MAX_FINDINGS_PER_RESPONSE: int = int(os.environ.get("SMARTCLEAN_MAX_FINDINGS", "200"))
MAX_DUPLICATE_GROUPS: int = int(os.environ.get("SMARTCLEAN_MAX_DUPLICATE_GROUPS", "1000"))
MAX_JOBS_RETAINED: int = int(os.environ.get("SMARTCLEAN_MAX_JOBS", "200"))
SHUTDOWN_TIMEOUT_SECONDS: float = float(
    os.environ.get("SMARTCLEAN_SHUTDOWN_TIMEOUT", "5.0")
)

VAULT_DIR: Path = Path(os.environ.get("SMARTCLEAN_VAULT_DIR", "~/.smartclean/vault")).expanduser()

# PostgreSQL connection string (required for Supabase integration).
# Set SMARTCLEAN_DATABASE_URL in your environment or .env file.
# Example: postgresql://postgres:PASSWORD@db.HOST.supabase.co:5432/postgres
DATABASE_URL: str | None = os.environ.get("SMARTCLEAN_DATABASE_URL")

# Anthropic API key — required for the AI chat feature.
# Set ANTHROPIC_API_KEY in your .env file.
ANTHROPIC_API_KEY: str | None = os.environ.get("ANTHROPIC_API_KEY")
