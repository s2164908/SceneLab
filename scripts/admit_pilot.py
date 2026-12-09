"""Fix the held-out pilot's admission before any held-out outcome exists (WS8, S3-B42 (c); plan S7 O7.2).

    uv run --frozen python scripts/admit_pilot.py --ledger artifacts/engineering-v1-df-r2/ledger.jsonl \
        [--ledger ...] --booking artifacts/pilot-v1/booking.json --out artifacts/pilot-v1/admission.json

The preregistered rule (``estimate_pilot_capacity``, named in ``benchmarks/heldout_v1.lock.json``)
takes the p90 worker time over every run of the given engineering ledgers, failures included, adds the
20% contingency and admits the full 180-run schedule, the frozen 90-run fallback or nothing against the
worker hours the booking offers (its intervals less its exclusions). The script refuses unless the
DEC-24 opt-in gate passes, and refuses any ledger that is not an engineering ledger. The record it
writes is what ``scenelab benchmark --pilot-admission`` executes. It never overwrites a record.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.eval.heldout import PilotGateError, admission_record, check_pilot_gate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ledger", type=Path, action="append", default=[], required=True)
    parser.add_argument("--booking", type=Path, required=True, help="the booked worker hours")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(json.dumps({"error": f"{args.out} exists: an admission is fixed once"}))
        return 2
    try:
        gate = check_pilot_gate()
        booking = json.loads(args.booking.read_text(encoding="utf-8"))
        record = admission_record(gate, args.ledger, booking)
    except (PilotGateError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "written": str(args.out),
                "decision": record["decision"],
                "available_worker_hours": record["available_worker_hours"],
                "demand_worker_hours": record["admission"]["demand_worker_hours"],
            }
        )
    )
    return 0 if record["decision"] != "not_admitted" else 1


if __name__ == "__main__":
    sys.exit(main())
