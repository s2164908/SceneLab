"""``scenelab lgate``: run L-gate v1 (S3-B02) or, with ``--v2``, L-gate v2 (S3-B17), and write (or
check) its report under ``reports/``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--out", type=Path, default=None, help="report path (default reports/lgate_v1.json)"
    )
    parser.add_argument(
        "--v2", action="store_true", help="L-gate v2: stage 3's surfaces (reports/lgate_v2.json)"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; fail if the committed report differs from a fresh scan",
    )


def _check_or_write(args: argparse.Namespace, report: dict, path: Path, summary: dict) -> int:
    if args.check:
        committed = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        summary["report_current"] = committed == report
        emit(summary)
        return EXIT_OK if committed == report and report["verdict"] == "pass" else EXIT_FAILURE
    from scenelab.eval.lgate import write_report

    write_report(path, report)
    summary["report"] = str(path)
    emit(summary)
    return EXIT_OK if report["verdict"] == "pass" else EXIT_FAILURE


def _run_v2(args: argparse.Namespace) -> int:
    from scenelab.eval.lgate_v2 import REPORT_PATH, build_report
    from scenelab.paths import repo_root

    report = build_report()
    summary = {
        "verdict": report["verdict"],
        "surfaces": len(report["surfaces"]),
        "constants": len(report["constants"]),
        "violations": len(report["failing_hits"]),
        "exempted": len(report["exempted_hits"]),
        "listed": len(report["listed"]),
        "stale_exemptions": report["stale_exemptions"],
        "invalid_exemptions": report["invalid_exemptions"],
    }
    return _check_or_write(args, report, args.out or repo_root() / REPORT_PATH, summary)


def _run(args: argparse.Namespace) -> int:
    if args.v2:
        return _run_v2(args)
    from scenelab.eval.lgate import REPORT_PATH, build_report
    from scenelab.paths import repo_root

    report = build_report()
    path = args.out or repo_root() / REPORT_PATH
    summary = {
        "verdict": report["verdict"],
        "surfaces": report["surface_counts"],
        "hits": len(report["hits"]),
        "violations": sum(1 for h in report["hits"] if h["exemption"] is None),
        "stale_exemptions": report["stale_exemptions"],
        "invalid_exemptions": report["invalid_exemptions"],
        "prompt_hashes_equal_df_r2": report["prompt_hashes"]["all_equal"],
        "dec9_removed": report["dec9_removal"]["removed"],
    }
    return _check_or_write(args, report, path, summary)


register(
    Command(
        "lgate",
        "Run L-gate v1 (prompt-leakage constant scan, DEC-9 prompt-hash check) or v2 (--v2).",
        _configure,
        _run,
    )
)
