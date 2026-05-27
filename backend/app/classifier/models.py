"""
Classifier data models.

Frozen dataclasses + str-Enums so everything serialises cleanly to JSON
for the cloud upload pipeline. Adding new fields here is the right way to
extend classifier output (e.g. ``mime_type``, ``recommended_action``).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Category(str, Enum):
    """Mutually-exclusive primary classification."""

    TEMP = "temp"
    SYSTEM = "system"
    USER = "user"
    SUSPICIOUS = "suspicious"
    UNKNOWN = "unknown"


class RiskLevel(str, Enum):
    """Coarse risk band derived from the numeric risk score."""

    LOW = "low"            # 0..24
    MEDIUM = "medium"      # 25..49
    HIGH = "high"          # 50..74
    CRITICAL = "critical"  # 75..100

    @classmethod
    def from_score(cls, score: int) -> "RiskLevel":
        if score < 25:
            return cls.LOW
        if score < 50:
            return cls.MEDIUM
        if score < 75:
            return cls.HIGH
        return cls.CRITICAL


@dataclass(frozen=True)
class Reason:
    """A single rule's contribution to a Classification.

    Multiple Reasons aggregate into a Classification's risk score and
    drive its category. ``weight`` may be negative — a rule that
    *reduces* suspicion (e.g. "this is in your Documents folder") is
    just as legitimate as one that increases it.
    """

    rule_id: str
    weight: int
    message: str
    category_hint: Optional[Category] = None

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "weight": self.weight,
            "message": self.message,
            "category_hint": self.category_hint.value if self.category_hint else None,
        }


@dataclass(frozen=True)
class Classification:
    """The classifier's verdict on one file."""

    category: Category
    risk_score: int                  # clamped 0..100
    reasons: tuple[Reason, ...]
    storage_factor: float            # 0.0..1.0; cleanup-priority weight

    @property
    def risk_level(self) -> RiskLevel:
        return RiskLevel.from_score(self.risk_score)

    def explain(self) -> str:
        """Human-readable explanation. Used by the CLI and ad-hoc debugging."""
        header = (
            f"category={self.category.value}  "
            f"risk={self.risk_score}/100 ({self.risk_level.value})  "
            f"storage={self.storage_factor:.2f}"
        )
        if not self.reasons:
            return header + "\n  (no rules fired)"
        lines = [header]
        for r in self.reasons:
            sign = "+" if r.weight >= 0 else ""
            lines.append(f"  {sign}{r.weight:>3}  {r.rule_id}: {r.message}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "category": self.category.value,
            "risk_score": self.risk_score,
            "risk_level": self.risk_level.value,
            "storage_factor": round(self.storage_factor, 4),
            "reasons": [r.to_dict() for r in self.reasons],
        }
