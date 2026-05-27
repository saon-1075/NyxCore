"""
Rule-based classification rules.

Each rule is a small class with a single :meth:`evaluate` method that
returns a :class:`Reason` if the rule fires, otherwise ``None``. The
classifier runs every rule against a :class:`RuleContext` (built once per
file by the engine) and aggregates the resulting weights into a risk
score.

Adding a rule
-------------
1. Subclass :class:`Rule`, set ``rule_id``, implement ``evaluate``.
2. Append an instance to :data:`DEFAULT_RULES` (or pass a custom list to
   ``Classifier(rules=[...])``).

Rules should be:
* **Stateless** â€” no per-call mutation. Trivially thread-safe.
* **Cheap** â€” they run once per file in tight loops; consume the
  pre-parsed values on :class:`RuleContext` instead of re-parsing.
* **Defensive** â€” never raise. The engine catches exceptions, but a rule
  that misbehaves silently disables itself, which is harder to debug.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.scanner import FileMetadata

from .catalogs import (
    BUILD_ARTIFACT_EXTENSIONS,
    CODE_EXTENSIONS,
    DANGEROUS_EXECUTABLE_EXTENSIONS,
    DISTINCTIVE_SYSTEM_DIR_NAMES,
    DOCUMENT_EXTENSIONS,
    EXECUTABLE_EXTENSIONS,
    KNOWN_EXTENSIONS,
    MASQUERADE_EXTENSIONS,
    MEDIA_EXTENSIONS,
    SYSTEM_EXTENSIONS,
    SYSTEM_PATH_PREFIXES,
    TEMP_DIR_NAMES,
    TEMP_EXTENSIONS,
    UNSAFE_EXECUTABLE_PATH_HINTS,
    USER_CONTENT_PATH_HINTS,
)
from .models import Category, Reason


# ---------------------------------------------------------------------------
# Path helpers â€” cross-platform-safe.
#
# We deliberately do *not* use ``pathlib.PurePath`` here. PurePath is
# platform-specific (PosixPath vs WindowsPath chosen at import time), so a
# Windows path classified on a Linux test runner becomes a single
# unsplit component. Splitting on both separators ourselves makes
# classification platform-independent â€” important because the cloud
# backend may receive paths from heterogeneous agents.
# ---------------------------------------------------------------------------

_PATH_SEP_RE = re.compile(r"[/\\]+")


def _split_path(path_str: str) -> tuple[str, ...]:
    """Split a path on both ``/`` and ``\\``, dropping empty parts."""
    return tuple(p for p in _PATH_SEP_RE.split(path_str) if p)


def _normalise_path(path_str: str) -> str:
    """Lowercase + ``/`` separators. Used for prefix matching."""
    return path_str.lower().replace("\\", "/")


def _parse_iso(ts: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Rule context â€” pre-parsed values shared across all rules for one file
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class RuleContext:
    """Pre-computed values rules consume instead of re-parsing per call.

    Built once per file by the engine. Frozen so rules can't accidentally
    mutate state shared across the rule chain.
    """

    file: FileMetadata
    parts_lower: tuple[str, ...]
    name_lower: str
    normalised: str
    modified_at: Optional[datetime]
    now: datetime

    @classmethod
    def from_file(
        cls, file: FileMetadata, *, now: Optional[datetime] = None
    ) -> "RuleContext":
        parts = _split_path(file.path)
        return cls(
            file=file,
            parts_lower=tuple(p.lower() for p in parts),
            name_lower=parts[-1].lower() if parts else "",
            normalised=_normalise_path(file.path),
            modified_at=_parse_iso(file.last_modified),
            now=now if now is not None else datetime.now(tz=timezone.utc),
        )


# ---------------------------------------------------------------------------
# Base class â€” enforces rule_id at class-definition time
# ---------------------------------------------------------------------------
class Rule(ABC):
    """A single classification rule."""

    rule_id: str = ""

    def __init__(self) -> None:
        # Enforce ``rule_id`` at instantiation time so we never silently
        # produce empty-string rule_ids at runtime. ABC + __init_subclass__
        # had bad interaction in some Python versions; the runtime check is
        # equally effective and far simpler.
        if not getattr(type(self), "rule_id", ""):
            raise TypeError(
                f"{type(self).__name__} must set a non-empty class attribute 'rule_id'"
            )

    @abstractmethod
    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        """Return a :class:`Reason` if the rule fires, else ``None``."""


# ---------------------------------------------------------------------------
# Temp / cache rules (positive contribution to TEMP)
# ---------------------------------------------------------------------------
class TempDirectoryRule(Rule):
    rule_id = "temp_directory"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        for part in ctx.parts_lower:
            if part in TEMP_DIR_NAMES:
                return Reason(
                    self.rule_id,
                    weight=5,
                    message=f"file lives under temp/cache directory '{part}'",
                    category_hint=Category.TEMP,
                )
        return None


class TempExtensionRule(Rule):
    rule_id = "temp_extension"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext in TEMP_EXTENSIONS:
            return Reason(
                self.rule_id,
                weight=5,
                message=f"extension '{ext}' is typically temp/cache",
                category_hint=Category.TEMP,
            )
        return None


class BuildArtifactRule(Rule):
    rule_id = "build_artifact"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext in BUILD_ARTIFACT_EXTENSIONS:
            return Reason(
                self.rule_id,
                weight=3,
                message=f"compiled artefact '{ext}' (regeneratable)",
                category_hint=Category.TEMP,
            )
        return None


# ---------------------------------------------------------------------------
# System rules â€” strict matching only.
#
# We match in two ways:
#   1. Distinctive component names (system32, syswow64, frameworks, ...).
#      These are rarely used outside system contexts, so a single hit is
#      strong evidence.
#   2. Absolute path prefixes (``c:/windows/``, ``/system/``, ``/etc/``,
#      ``/proc/``, ...). Matched against the lowercased, slash-normalised
#      full path. Generic words that appear elsewhere ("library", "var")
#      stop being a problem because they only fire when they form the
#      actual root of the file's location.
# ---------------------------------------------------------------------------
class SystemDirectoryRule(Rule):
    rule_id = "system_directory"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        # 1) Distinctive component check (fast).
        for part in ctx.parts_lower:
            if part in DISTINCTIVE_SYSTEM_DIR_NAMES:
                return Reason(
                    self.rule_id,
                    weight=-10,
                    message=f"located under system component '{part}'",
                    category_hint=Category.SYSTEM,
                )
        # 2) Absolute-prefix check.
        for prefix in SYSTEM_PATH_PREFIXES:
            if ctx.normalised.startswith(prefix):
                return Reason(
                    self.rule_id,
                    weight=-10,
                    message=f"located under system path prefix '{prefix}'",
                    category_hint=Category.SYSTEM,
                )
        return None


class SystemExtensionRule(Rule):
    rule_id = "system_extension"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext in SYSTEM_EXTENSIONS:
            return Reason(
                self.rule_id,
                weight=0,
                message=f"system-library extension '{ext}'",
                category_hint=Category.SYSTEM,
            )
        return None


# ---------------------------------------------------------------------------
# User-content rules (negative weight)
# ---------------------------------------------------------------------------
class UserContentExtensionRule(Rule):
    rule_id = "user_content_extension"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext in DOCUMENT_EXTENSIONS:
            kind = "document"
        elif ext in MEDIA_EXTENSIONS:
            kind = "media"
        elif ext in CODE_EXTENSIONS:
            kind = "source code"
        else:
            return None
        return Reason(
            self.rule_id,
            weight=-5,
            message=f"{kind} extension '{ext}'",
            category_hint=Category.USER,
        )


class UserContentDirectoryRule(Rule):
    rule_id = "user_content_directory"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        for part in ctx.parts_lower:
            if part in USER_CONTENT_PATH_HINTS:
                return Reason(
                    self.rule_id,
                    weight=-5,
                    message=f"located in user-content directory '{part}'",
                    category_hint=Category.USER,
                )
        return None


# ---------------------------------------------------------------------------
# Suspicious rules (positive weight)
# ---------------------------------------------------------------------------
class ExecutableInUnsafePathRule(Rule):
    """Executables in Downloads/Desktop/Temp are a classic concern."""

    rule_id = "executable_in_unsafe_path"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext not in EXECUTABLE_EXTENSIONS:
            return None
        for part in ctx.parts_lower:
            if part in UNSAFE_EXECUTABLE_PATH_HINTS:
                weight = 35 if ext in DANGEROUS_EXECUTABLE_EXTENSIONS else 20
                return Reason(
                    self.rule_id,
                    weight=weight,
                    message=f"executable '{ext}' in '{part}' (unvetted)",
                    category_hint=Category.SUSPICIOUS,
                )
        return None


class DoubleExtensionRule(Rule):
    """invoice.pdf.exe â€” looks like a doc, runs as an .exe. Phishing classic.

    Masquerade set covers documents, media, *and* code (e.g. ``.html.scr``)
    so common phishing variants don't slip through.
    """

    rule_id = "double_extension"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext not in DANGEROUS_EXECUTABLE_EXTENSIONS:
            return None
        name = ctx.name_lower
        stem, dot, _ = name.rpartition(".")
        if not dot or "." not in stem:
            return None
        masquerade_ext = "." + stem.rsplit(".", 1)[-1]
        if masquerade_ext in MASQUERADE_EXTENSIONS:
            return Reason(
                self.rule_id,
                weight=50,
                message=(
                    f"double extension: looks like {masquerade_ext} "
                    f"but is actually {ext}"
                ),
                category_hint=Category.SUSPICIOUS,
            )
        return None


class HiddenExecutableRule(Rule):
    """Dotfile with executable extension â€” almost never legitimate."""

    rule_id = "hidden_executable"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext not in EXECUTABLE_EXTENSIONS:
            return None
        if ctx.name_lower.startswith("."):
            return Reason(
                self.rule_id,
                weight=40,
                message=f"hidden file with executable extension '{ext}'",
                category_hint=Category.SUSPICIOUS,
            )
        return None


class LargeRecentExecutableRule(Rule):
    """Big, recently-modified executables outside system paths warrant a look."""

    rule_id = "large_recent_executable"
    THRESHOLD_BYTES = 50 * 1024 * 1024  # 50 MB
    WINDOW = timedelta(days=7)

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if ext not in DANGEROUS_EXECUTABLE_EXTENSIONS:
            return None
        if ctx.file.size_bytes < self.THRESHOLD_BYTES:
            return None
        if ctx.modified_at is None:
            return None
        age = ctx.now - ctx.modified_at
        if age <= self.WINDOW:
            return Reason(
                self.rule_id,
                weight=15,
                message=(
                    f"large ({ctx.file.size_bytes / 1e6:.0f} MB) executable, "
                    f"modified {age.days}d ago"
                ),
                category_hint=Category.SUSPICIOUS,
            )
        return None


class UnknownExtensionRule(Rule):
    """Light nudge: extensions outside every catalogue get a small bump."""

    rule_id = "unknown_extension"

    def evaluate(self, ctx: RuleContext) -> Optional[Reason]:
        ext = ctx.file.extension
        if not ext or ext in KNOWN_EXTENSIONS:
            return None
        return Reason(
            self.rule_id,
            weight=3,
            message=f"unknown extension '{ext}'",
        )


# ---------------------------------------------------------------------------
# Default rule set
# ---------------------------------------------------------------------------
DEFAULT_RULES: tuple[Rule, ...] = (
    TempDirectoryRule(),
    TempExtensionRule(),
    BuildArtifactRule(),
    SystemDirectoryRule(),
    SystemExtensionRule(),
    UserContentExtensionRule(),
    UserContentDirectoryRule(),
    ExecutableInUnsafePathRule(),
    DoubleExtensionRule(),
    HiddenExecutableRule(),
    LargeRecentExecutableRule(),
    UnknownExtensionRule(),
)
