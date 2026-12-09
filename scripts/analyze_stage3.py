"""Run ``analyze_stage3()`` over a campaign's final run records and write the analysis (S3-B20).

Per-cell outcomes stay hidden until the W13 ledger freeze (06 §7), so this refuses to run without
``--after-freeze``.  The Track R lintability classes come from the task set's fixture manifest.  C1's and
C2's statuses and both family-2 flags are OP's and have no defaults; PC-R is computed, on Track R repair
when the control bands (05 §9.3, frozen in Prereg-1) are given.  DVC-all needs rater session 1's demoted
gate ids.  Study versions (06 §8.4): each run's version comes from the ``slot.json`` beside its record and
the deviations from ``--ledger``; version 1 is the primary analysis, later versions get their own tables,
and versions pool only for a pair Prereg-1 names (``--pooled-versions``).

    uv run --frozen python scripts/analyze_stage3.py --records RUNS_DIR \\
        --manifest fixtures/v2/defects/manifest.json --c1-status confirmatory \\
        --c2-status confirmatory --manipulation-check passed \\
        --family2-on-c2-alone yes --family2-on-c1-alone yes --design-size S-full \\
        [--control-bands bands.json] [--demoted-gates H.dyn_x,H.dyn_y] --after-freeze \\
        --out reports/analysis.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.eval_v2.analyze import analyze_stage3, load_records, write_analysis
from scenelab.eval_v2.design import DESIGN_SIZES
from scenelab.eval_v2.versions import load_study_versions
from scenelab.runs_v2.campaign import CampaignLedger
from scenelab.runs_v2.derived import load_derived


def _pair(text: str) -> tuple[int, int]:
    first, second = text.split("+")
    return int(first), int(second)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--records", type=Path, required=True, help="directory of run records")
    parser.add_argument(
        "--manifest", type=Path, required=True, help="fixture manifest (lint class)"
    )
    parser.add_argument("--c1-status", choices=("confirmatory", "estimation"), required=True)
    parser.add_argument(
        "--c2-status",
        choices=("confirmatory", "estimation"),
        required=True,
        help="estimation under a shortfall (07 section 9.2: fewer than 40 complete Study 1 blocks)",
    )
    parser.add_argument("--manipulation-check", choices=("passed", "failed"), required=True)
    parser.add_argument(
        "--family2-on-c2-alone",
        choices=("yes", "no"),
        required=True,
        help="after a C1 demotion, does family 2 open on C2's confirmation alone (06 section 5.4, Prereg-1)",
    )
    parser.add_argument(
        "--family2-on-c1-alone",
        choices=("yes", "no"),
        required=True,
        help="after a C2 demotion, does family 2 open on C1's confirmation alone",
    )
    parser.add_argument(
        "--control-bands", type=Path, help="per-task Track R control bands (JSON, 05 section 9.3)"
    )
    parser.add_argument(
        "--demoted-gates", help="comma-separated gate ids demoted by rater session 1 (DVC-all)"
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        help="the campaign's ledger.jsonl: its typed deviations (06 section 8.4)",
    )
    parser.add_argument(
        "--pooled-versions",
        action="append",
        default=[],
        metavar="A+B",
        help="a version pair Prereg-1 names as a pooled sensitivity (repeatable; none by default)",
    )
    parser.add_argument(
        "--burnin-memo",
        type=Path,
        help="prereg1_burnin.py status output: its projected power is printed beside a null at S-lean, "
        "S-min or S-min/FB5 (06 section 5.3)",
    )
    parser.add_argument(
        "--design-size",
        choices=DESIGN_SIZES,
        required=True,
        help="the signed design size (OD-14): which Track G cells carry DVC-heldout (06 section 2.3)",
    )
    parser.add_argument("--after-freeze", action="store_true", help="the W13 ledger is frozen")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.after_freeze:
        parser.error("per-cell outcomes stay blind until the W13 ledger freeze (06 §7)")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    lint = {k: v["lint_class"] for k, v in manifest["fixtures"].items()}
    analysis = analyze_stage3(
        load_records(args.records),
        design_size=args.design_size,
        derived=load_derived(args.records),  # derived_<arm>.json beside the run records (MA-1shot)
        lint_class=lint,
        c1_status=args.c1_status,
        c2_status=args.c2_status,
        manipulation_check_passed=args.manipulation_check == "passed",
        open_family2_on_c2_alone=args.family2_on_c2_alone == "yes",
        open_family2_on_c1_alone=args.family2_on_c1_alone == "yes",
        control_bands=json.loads(args.control_bands.read_text(encoding="utf-8"))
        if args.control_bands
        else None,
        demoted_gates=[g for g in args.demoted_gates.split(",") if g]
        if args.demoted_gates is not None
        else None,
        power_table=json.loads(args.burnin_memo.read_text(encoding="utf-8"))["status"]["power"]
        if args.burnin_memo
        else None,
        study_versions=load_study_versions(args.records),
        deviations=CampaignLedger.read(args.ledger).deviations() if args.ledger else (),
        pooled_versions=[_pair(p) for p in args.pooled_versions],
    )
    write_analysis(args.out, analysis)
    print(json.dumps({"records": analysis["records"], "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
