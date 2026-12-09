"""Export or verify the held-out pilot's report from its raw ledger (S3-B43; Stage 2 plan O8.4).

    uv run --frozen python scripts/pilot_report.py --ledger <pilot raw>/ledger.jsonl \
        --admission artifacts/pilot-v1/admission.json --out artifacts/pilot-v1/report [--check]

The plan comes from ``benchmarks/heldout_v1.lock.json`` and the admission record; the report from the
ledger alone. ``--check`` recomputes every exported file and exits 1 on any difference.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.eval.heldout import HELDOUT_LOCK
from scenelab.eval.pilot_report import (
    PilotPlan,
    PilotReportError,
    verify_pilot_report,
    write_pilot_report,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--admission", type=Path, required=True)
    parser.add_argument("--lock", type=Path, default=HELDOUT_LOCK)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="verify, do not write")
    args = parser.parse_args(argv)
    try:
        plan = PilotPlan.from_files(args.lock, args.admission)
        if args.check:
            problems = verify_pilot_report(args.out, args.ledger, plan)
            print(json.dumps({"ok": not problems, "problems": problems}))
            return 1 if problems else 0
        report = write_pilot_report(args.ledger, plan, args.out)
    except (PilotReportError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    coverage = report["coverage"]["admitted"]
    print(
        json.dumps(
            {
                "out": str(args.out),
                "recorded_runs": coverage["recorded_runs"],
                "admitted_runs": coverage["admitted_runs"],
                "complete": coverage["complete"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
