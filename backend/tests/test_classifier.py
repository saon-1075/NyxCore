"""
Smoke tests for the classifier.

Run from inside ``backend/``::

    python -m pytest tests/test_classifier.py -q
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.classifier import (
    Category,
    Classification,
    Classifier,
    DEFAULT_RULES,
    Reason,
    RiskLevel,
    Rule,
    RuleContext,
    storage_factor,
)
from app.scanner import FileMetadata


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _file(
    path: str,
    *,
    size: int = 1024,
    ext: str = "",
    mtime: datetime | None = None,
) -> FileMetadata:
    if mtime is None:
        mtime = datetime.now(tz=timezone.utc)
    return FileMetadata(
        path=path,
        size_bytes=size,
        last_modified=mtime.isoformat(),
        extension=ext,
    )


# ---------------------------------------------------------------------------
# Category resolution — covers each category and key precedence rules
# ---------------------------------------------------------------------------
def test_user_document_in_documents_classified_as_user() -> None:
    f = _file(r"C:\Users\Saon\Documents\report.pdf", ext=".pdf")
    c = Classifier().classify(f)
    assert c.category == Category.USER
    assert c.risk_score == 0


def test_temp_file_in_temp_dir_classified_as_temp() -> None:
    f = _file(r"C:\Users\Saon\AppData\Local\Temp\foo.tmp", ext=".tmp")
    c = Classifier().classify(f)
    assert c.category == Category.TEMP


def test_pyc_in_pycache_classified_as_temp() -> None:
    f = _file(r"D:\Work\repo\app\__pycache__\foo.cpython-313.pyc", ext=".pyc")
    c = Classifier().classify(f)
    assert c.category == Category.TEMP


def test_dll_in_windows_classified_as_system() -> None:
    f = _file(r"C:\Windows\System32\kernel32.dll", ext=".dll")
    c = Classifier().classify(f)
    assert c.category == Category.SYSTEM


def test_dll_in_windows_via_posix_separators_also_works() -> None:
    # Path parsing must be cross-platform: Windows-style or POSIX-style
    # paths must classify the same way regardless of the host OS.
    f = _file("C:/Windows/System32/kernel32.dll", ext=".dll")
    c = Classifier().classify(f)
    assert c.category == Category.SYSTEM


def test_so_in_proc_classified_as_system() -> None:
    f = _file("/proc/self/maps", ext="")
    c = Classifier().classify(f)
    assert c.category == Category.SYSTEM


def test_exe_in_downloads_classified_as_suspicious() -> None:
    f = _file(r"C:\Users\Saon\Downloads\setup.exe", ext=".exe", size=10_000_000)
    c = Classifier().classify(f)
    assert c.category == Category.SUSPICIOUS
    assert c.risk_score >= 25
    assert any(r.rule_id == "executable_in_unsafe_path" for r in c.reasons)


def test_double_extension_pdf_exe_is_critical() -> None:
    f = _file(r"C:\Users\Saon\Downloads\invoice.pdf.exe", ext=".exe")
    c = Classifier().classify(f)
    assert c.category == Category.SUSPICIOUS
    assert c.risk_level == RiskLevel.CRITICAL
    assert any(r.rule_id == "double_extension" for r in c.reasons)


def test_double_extension_html_scr_now_caught() -> None:
    """Code-extension masquerades (e.g. .html.scr) must trigger the rule."""
    f = _file(r"C:\Users\Saon\Downloads\guide.html.scr", ext=".scr")
    c = Classifier().classify(f)
    assert any(r.rule_id == "double_extension" for r in c.reasons)


def test_hidden_executable_flagged() -> None:
    f = _file("/home/user/.payload.exe", ext=".exe")
    c = Classifier().classify(f)
    assert c.category == Category.SUSPICIOUS
    assert any(r.rule_id == "hidden_executable" for r in c.reasons)


def test_no_rules_fire_returns_unknown() -> None:
    f = _file("/some/random/place/strangefile", ext="")
    c = Classifier().classify(f)
    assert c.category == Category.UNKNOWN
    assert c.reasons == ()


# ---------------------------------------------------------------------------
# False-positive resistance — the v1 design's biggest correctness gap
# ---------------------------------------------------------------------------
def test_user_album_named_library_is_not_misclassified_as_system() -> None:
    """The previous design matched 'library' anywhere in the path and
    silently relabelled user content as SYSTEM. Verify that's fixed."""
    f = _file("/home/user/Music/library/track.mp3", ext=".mp3")
    c = Classifier().classify(f)
    assert c.category == Category.USER
    assert not any(r.rule_id == "system_directory" for r in c.reasons)


def test_user_project_folder_named_system_is_not_misclassified() -> None:
    f = _file(r"D:\Work\my-system\notes.md", ext=".md")
    c = Classifier().classify(f)
    assert c.category == Category.USER
    assert not any(r.rule_id == "system_directory" for r in c.reasons)


def test_distinctive_system_component_still_caught() -> None:
    # system32 (the *distinctive* component) should still match even when
    # the path doesn't start with c:/windows/.
    f = _file(r"E:\backup\System32\kernel32.dll", ext=".dll")
    c = Classifier().classify(f)
    assert c.category == Category.SYSTEM


# ---------------------------------------------------------------------------
# Risk score mechanics
# ---------------------------------------------------------------------------
def test_risk_score_is_clamped_0_to_100() -> None:
    f = _file(r"C:\Users\Saon\Downloads\invoice.pdf.exe", ext=".exe")
    c = Classifier().classify(f)
    assert 0 <= c.risk_score <= 100


def test_negative_weights_dont_drive_score_below_zero() -> None:
    f = _file(r"C:\Users\Saon\Documents\notes.md", ext=".md")
    c = Classifier().classify(f)
    # Multiple negative-weight rules fire; verify the raw sum *would* be
    # negative without clamping (this is what we actually want to test —
    # not just "the result is 0").
    raw_sum = sum(r.weight for r in c.reasons)
    assert raw_sum < 0
    assert c.risk_score == 0


def test_storage_factor_increases_with_size() -> None:
    assert storage_factor(0) == 0.0
    assert storage_factor(1) == 0.0
    assert storage_factor(1024) <= 0.05
    assert 0.0 < storage_factor(10 * 1024 * 1024) < 1.0
    assert storage_factor(10 * 1024 * 1024 * 1024) == pytest.approx(1.0, abs=0.05)


# ---------------------------------------------------------------------------
# Time-based rule
# ---------------------------------------------------------------------------
def test_large_recent_executable_uses_provided_now() -> None:
    # Pin "now" so the test is deterministic regardless of when it runs.
    fixed_now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    fresh = fixed_now - timedelta(days=2)

    f = _file(
        r"C:\Users\Saon\Downloads\big.exe",
        ext=".exe",
        size=200 * 1024 * 1024,
        mtime=fresh,
    )
    c = Classifier().classify(f, now=fixed_now)
    assert any(r.rule_id == "large_recent_executable" for r in c.reasons)


def test_old_large_executable_does_not_trigger_recent_rule() -> None:
    fixed_now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    stale = fixed_now - timedelta(days=60)

    f = _file(
        r"C:\Users\Saon\Downloads\big.exe",
        ext=".exe",
        size=200 * 1024 * 1024,
        mtime=stale,
    )
    c = Classifier().classify(f, now=fixed_now)
    assert not any(r.rule_id == "large_recent_executable" for r in c.reasons)


# ---------------------------------------------------------------------------
# Extensibility
# ---------------------------------------------------------------------------
def test_custom_rule_can_be_injected() -> None:
    class HateRustRule(Rule):
        rule_id = "hate_rust"

        def evaluate(self, ctx: RuleContext):
            if ctx.file.extension == ".rs":
                return Reason(
                    self.rule_id, 99, "rust file detected", Category.SUSPICIOUS
                )
            return None

    classifier = Classifier(rules=[*DEFAULT_RULES, HateRustRule()])
    c = classifier.classify(_file("/repo/lib.rs", ext=".rs"))
    assert c.category == Category.SUSPICIOUS
    assert any(r.rule_id == "hate_rust" for r in c.reasons)


def test_subclass_without_rule_id_is_rejected_on_instantiation() -> None:
    """Forgetting to set rule_id should fail loudly at instantiation,
    not silently produce empty-string rule_ids at runtime."""
    class Forgot(Rule):
        def evaluate(self, ctx):
            return None

    with pytest.raises(TypeError, match="rule_id"):
        Forgot()


def test_buggy_rule_is_isolated() -> None:
    class BoomRule(Rule):
        rule_id = "boom"

        def evaluate(self, ctx: RuleContext):
            raise RuntimeError("kaboom")

    classifier = Classifier(rules=[BoomRule(), *DEFAULT_RULES])
    c = classifier.classify(_file(r"C:\Users\Saon\Documents\x.pdf", ext=".pdf"))
    assert c.category == Category.USER


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------
def test_classification_to_dict_is_json_friendly() -> None:
    import json

    f = _file(r"C:\Users\Saon\Downloads\setup.exe", ext=".exe")
    c = Classifier().classify(f)
    d = c.to_dict()
    json.dumps(d)
    assert d["category"] == "suspicious"
    assert isinstance(d["reasons"], list)


# ---------------------------------------------------------------------------
# Iteration helper
# ---------------------------------------------------------------------------
def test_classify_many_yields_pairs() -> None:
    files = [
        _file(r"C:\Users\Saon\Documents\a.pdf", ext=".pdf"),
        _file(r"C:\Users\Saon\Downloads\b.exe", ext=".exe"),
    ]
    pairs = list(Classifier().classify_many(files))
    assert len(pairs) == 2
    assert pairs[0][1].category == Category.USER
    assert pairs[1][1].category == Category.SUSPICIOUS
