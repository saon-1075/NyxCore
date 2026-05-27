"""Classification engine."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Iterable, Iterator, Optional

from app.scanner import FileMetadata

from .models import Category, Classification, Reason
from .rules import DEFAULT_RULES, Rule, RuleContext

logger = logging.getLogger(__name__)

SUSPICIOUS_THRESHOLD = 50


class Classifier:
    def __init__(
        self,
        rules: Optional[Iterable[Rule]] = None,
        *,
        suspicious_threshold: int = SUSPICIOUS_THRESHOLD,
    ) -> None:
        self.rules: tuple[Rule, ...] = (
            tuple(rules) if rules is not None else DEFAULT_RULES
        )
        self.suspicious_threshold = suspicious_threshold

    def classify(
        self,
        file: FileMetadata,
        *,
        now: Optional[datetime] = None,
    ) -> Classification:
        ctx = RuleContext.from_file(file, now=now)
        return self._classify_ctx(ctx)

    def classify_many(
        self, files: Iterable[FileMetadata]
    ) -> Iterator[tuple[FileMetadata, Classification]]:
        now = datetime.now(tz=timezone.utc)
        for f in files:
            yield f, self.classify(f, now=now)

    def _classify_ctx(self, ctx: RuleContext) -> Classification:
        reasons: list[Reason] = []
        score = 0
        for rule in self.rules:
            try:
                reason = rule.evaluate(ctx)
            except Exception as exc:
                logger.warning(
                    "rule %s raised on %s: %s",
                    rule.rule_id, ctx.file.path, exc,
                )
                continue
            if reason is None:
                continue
            reasons.append(reason)
            score += reason.weight

        score = max(0, min(100, score))
        category = self._resolve_category(reasons, score)
        return Classification(
            category=category,
            risk_score=score,
            reasons=tuple(reasons),
            storage_factor=storage_factor(ctx.file.size_bytes),
        )

    def _resolve_category(self, reasons: list[Reason], score: int) -> Category:
        if score >= self.suspicious_threshold:
            return Category.SUSPICIOUS
        hints = {r.category_hint for r in reasons if r.category_hint is not None}
        for c in (Category.SUSPICIOUS, Category.SYSTEM, Category.TEMP, Category.USER):
            if c in hints:
                return c
        return Category.UNKNOWN


def storage_factor(size_bytes: int) -> float:
    if size_bytes <= 0:
        return 0.0
    log_size = math.log10(size_bytes)
    factor = (log_size - 3) / (10 - 3)
    return max(0.0, min(1.0, factor))


# end of module
