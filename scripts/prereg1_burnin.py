"""Burn-in to Prereg-1 (07 §5.3; S3-B20): the design size (KD10) and C1's status (06 §5.2), from a burn-in campaign.

``size`` is outcome-blind: it reads the burn-in ledger, the runs' call logs and the worker's usage log, never a run
record, and prints the job time, u, C and the size rule with every rung's demand.  ``status`` reads the burn-in runs'
records and prints s, g, r, p01, Delta1, the manipulation check, the status rule and the projected power; ``--family``
gives the provisional estimate (Fri 4 Dec, apartment burn-in), ``--hardening`` a hardening pass's planner-only builds.

    uv run --frozen python scripts/prereg1_burnin.py size --burnin RAW \\
        --worker-log ~/.local/state/scenelab/worker-usage.log [--exclude START/END ...] [--maintenance W10=4] \\
        [--scenario on-time|slip|second-slip] --out reports/prereg1_size.json
    uv run --frozen python scripts/prereg1_burnin.py status --burnin RAW [--family apartment_v1] \\
        [--hardening DIR] --out reports/prereg1_status.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from scenelab.eval_v2.analyze import load_records
from scenelab.eval_v2.burnin import size_from_burnin, status_from_burnin
from scenelab.eval_v2.ladder import SCENARIOS, WINDOW


def _span(text: str) -> tuple[datetime, datetime]:
    start, _, end = text.partition("/")
    return datetime.fromisoformat(start), datetime.fromisoformat(end)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    size = sub.add_parser("size", help="the design size from timing and capacity (outcome-blind)")
    size.add_argument(
        "--burnin", type=Path, required=True, help="the burn-in campaign's raw directory"
    )
    size.add_argument("--worker-log", type=Path, required=True)
    size.add_argument(
        "--window",
        type=_span,
        default=WINDOW,
        help="START/END of the saturated window (default 07 §5.3's Fri 4 Dec 18:00 to Mon 7 Dec 08:00)",
    )
    size.add_argument(
        "--exclude",
        type=_span,
        action="append",
        default=[],
        help="START/END the queue was empty through the operators' fault (repeatable)",
    )
    size.add_argument(
        "--maintenance",
        action="append",
        default=[],
        help="WEEK=HOURS of dated maintenance (repeatable)",
    )
    size.add_argument("--scenario", choices=sorted(SCENARIOS), default="on-time")
    size.add_argument("--out", type=Path, required=True)
    status = sub.add_parser(
        "status", help="C1's status and the projected power (reads burn-in outcomes)"
    )
    status.add_argument("--burnin", type=Path, required=True)
    status.add_argument("--family", default=None, help="one family only (the provisional estimate)")
    status.add_argument(
        "--hardening",
        type=Path,
        default=None,
        help="the hardening pass's planner-only build records",
    )
    status.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "size":
        maintenance = {
            week: float(hours)
            for week, _, hours in (item.partition("=") for item in args.maintenance)
        }
        result = size_from_burnin(
            args.burnin,
            args.worker_log.read_text(encoding="utf-8").splitlines(),
            window=args.window,
            excluded=args.exclude,
            scenario=args.scenario,
            maintenance_h=maintenance,
        )
        summary = {
            "job_p50_s": result["job_time"]["p50_s"],
            "u": result["duty_factor"]["u"],
            "C": result["capacity"]["C"],
            "size": result["size_rule"]["size"],
            "no_fit": result["size_rule"]["no_fit"],
        }
    else:
        hardening = load_records(args.hardening) if args.hardening else []
        result = status_from_burnin(args.burnin, family=args.family, hardening=hardening)
        summary = {
            "s": result["s"]["rate"],
            "g": result["g"]["rate"],
            "r": result["r"]["rate"],
            "delta1": result["status"]["delta1"],
            "manipulation_check": result["status"]["manipulation_check"]["passed"],
            "c1_confirmatory": result["status"]["c1_confirmatory"],
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
