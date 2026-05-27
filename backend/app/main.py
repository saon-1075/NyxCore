"""
Smoke-test CLI for the local scanner + classifier.

Usage
-----
From inside ``backend/``::

    python -m app.main "D:\\Work\\disk cleaner"
    python -m app.main "D:\\Work\\disk cleaner" --classify
    python -m app.main "D:\\Work\\disk cleaner" --classify --limit 5 --json
    python -m app.main "D:\\Work\\disk cleaner" -v

Flags
-----
--classify       Run the classifier on every file; show category + risk
                 in the per-record output and a category breakdown in
                 the summary.
--limit N        Print only the first N records (full scan still runs so
                 aggregate stats are accurate).
--min-risk N     With --classify, only print records with risk_score >= N.
--json           Output JSON Lines (one record per line) instead of the
                 human-readable view. Easy to pipe into ``jq`` or a file.
--no-protected   Disable the OS-aware protected-paths denylist. Off by
                 default; flip on only for explicit system scans.
--max-depth N    Cap recursion depth.
--skip-hidden    Skip dotfiles / dot-directories.
-v / --verbose   Enable INFO-level logging (use ``-vv`` for DEBUG).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
from collections import Counter
from typing import Optional

from app.classifier import Category, Classification, Classifier
from app.scanner import FileMetadata, FileScanner, default_protected_paths


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="app.main",
        description="SmartClean MCP - local scanner + classifier (smoke test CLI)",
    )
    p.add_argument("root", help="directory to scan")
    p.add_argument(
        "--classify", action="store_true",
        help="run the classifier and include category/risk in output",
    )
    p.add_argument(
        "--min-risk", type=int, default=0,
        help="with --classify, only print records with risk_score >= N",
    )
    p.add_argument(
        "--limit", type=int, default=None,
        help="print only the first N records (scan continues for stats)",
    )
    p.add_argument(
        "--json", action="store_true",
        help="output JSON Lines instead of the human-readable view",
    )
    p.add_argument(
        "--max-depth", type=int, default=None,
        help="cap recursion depth (None = unlimited)",
    )
    p.add_argument(
        "--skip-hidden", action="store_true",
        help="skip dotfiles and dot-directories",
    )
    p.add_argument(
        "--no-protected", action="store_true",
        help="disable the OS-aware protected-paths denylist",
    )
    p.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="-v for INFO, -vv for DEBUG",
    )
    return p


def configure_logging(verbosity: int) -> None:
    level = logging.WARNING
    if verbosity == 1:
        level = logging.INFO
    elif verbosity >= 2:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(levelname)s %(name)s: %(message)s",
    )


def run(args: argparse.Namespace) -> int:
    protected = () if args.no_protected else default_protected_paths()

    try:
        scanner = FileScanner(
            args.root,
            skip_hidden=args.skip_hidden,
            max_depth=args.max_depth,
            protected_paths=protected,
        )
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    classifier = Classifier() if args.classify else None
    cancel = threading.Event()
    printed = 0
    by_extension: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    risk_buckets: Counter[str] = Counter()
    suspicious_examples: list[tuple[FileMetadata, Classification]] = []

    try:
        for record in scanner.iter_files(cancel=cancel):
            by_extension[record.extension or "(none)"] += 1

            classification: Optional[Classification] = None
            if classifier is not None:
                classification = classifier.classify(record)
                by_category[classification.category.value] += 1
                risk_buckets[classification.risk_level.value] += 1
                if classification.category == Category.SUSPICIOUS and len(
                    suspicious_examples
                ) < 20:
                    suspicious_examples.append((record, classification))

                if classification.risk_score < args.min_risk:
                    continue

            if args.limit is None or printed < args.limit:
                _print_record(record, classification, json_mode=args.json)
                printed += 1
    except KeyboardInterrupt:
        cancel.set()
        print("\ncancelled.", file=sys.stderr)

    _print_summary(
        scanner, by_extension, by_category, risk_buckets,
        suspicious_examples, json_mode=args.json,
    )
    return 0


def _print_record(
    record: FileMetadata,
    classification: Optional[Classification],
    *,
    json_mode: bool,
) -> None:
    if json_mode:
        payload = record.to_dict()
        if classification is not None:
            payload["classification"] = classification.to_dict()
        print(json.dumps(payload, separators=(",", ":")))
        return

    if classification is None:
        print(
            f"{record.size_bytes:>12} B  "
            f"{record.extension or '-':<8}  "
            f"{record.last_modified}  "
            f"{record.path}"
        )
    else:
        print(
            f"{record.size_bytes:>12} B  "
            f"{record.extension or '-':<8}  "
            f"{classification.category.value:<11}  "
            f"risk={classification.risk_score:>3}  "
            f"{record.path}"
        )


def _print_summary(
    scanner: FileScanner,
    by_extension: Counter,
    by_category: Counter,
    risk_buckets: Counter,
    suspicious_examples: list,
    *,
    json_mode: bool,
) -> None:
    stats = scanner.last_stats
    if stats is None:
        return

    if json_mode:
        payload = {
            "files_yielded": stats.files_yielded,
            "dirs_visited": stats.dirs_visited,
            "dirs_skipped_protected": stats.dirs_skipped_protected,
            "bytes_seen": stats.bytes_seen,
            "errors": stats.errors,
            "cancelled": stats.cancelled,
            "duration_seconds": round(stats.duration_seconds, 3),
            "top_extensions": by_extension.most_common(10),
            "by_category": dict(by_category),
            "risk_buckets": dict(risk_buckets),
        }
        print(json.dumps(payload), file=sys.stderr)
        return

    print(file=sys.stderr)
    print(
        f"scanned: {stats.files_yielded:,} files, "
        f"{stats.bytes_seen / 1_000_000:,.1f} MB, "
        f"{stats.dirs_visited:,} dirs, "
        f"{stats.dirs_skipped_protected} protected skipped, "
        f"{stats.errors} errors, "
        f"{stats.duration_seconds:.2f}s"
        + (" [cancelled]" if stats.cancelled else ""),
        file=sys.stderr,
    )

    if by_category:
        print("by category:", file=sys.stderr)
        for cat in ("suspicious", "temp", "system", "user", "unknown"):
            n = by_category.get(cat, 0)
            print(f"  {cat:<11} {n:,}", file=sys.stderr)
        print("by risk level:", file=sys.stderr)
        for level in ("critical", "high", "medium", "low"):
            n = risk_buckets.get(level, 0)
            print(f"  {level:<8} {n:,}", file=sys.stderr)
        if suspicious_examples:
            print("\nsuspicious files (top 20):", file=sys.stderr)
            for record, classification in suspicious_examples:
                print(
                    f"  risk={classification.risk_score:>3}  "
                    f"{record.path}",
                    file=sys.stderr,
                )
                for r in classification.reasons:
                    sign = "+" if r.weight >= 0 else ""
                    print(
                        f"      {sign}{r.weight:>3}  {r.rule_id}: {r.message}",
                        file=sys.stderr,
                    )

    if by_extension:
        print("\ntop extensions:", file=sys.stderr)
        for ext, n in by_extension.most_common(10):
            print(f"  {ext:<12} {n:,}", file=sys.stderr)


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.verbose)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
