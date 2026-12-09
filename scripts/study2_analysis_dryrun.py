"""A dry run of Study 2's per-run analysis on the committed Study 2 dev run records (dev data, never reported).

The dev runs (``artifacts/study2-dry-runs-r1/``, ``artifacts/study2-n30-dev-r1/``) ran no DVC replays, so
``analyze_study2()`` refuses them as not final; this runs what it computes per run on every record instead:
recompute-equality (``recompute``, not final), OC1 by D4's rule with the catalogue (no stored traces: the
committed candidates keep their spec and gate report only), ``run_metrics`` (OC2, AC, CM1, CM2) and OC4's MAST
proxies.  The output is deterministic; ``--check`` compares it with a committed report byte for byte.

    uv run --frozen python scripts/study2_analysis_dryrun.py --out artifacts/study2-analysis-dryrun-r1/report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.eval_v2 import oc4
from scenelab.eval_v2.oc1 import oc1_run
from scenelab.eval_v2.run_metrics import run_metrics
from scenelab.eval_v2.study2 import organisation
from scenelab.runs_v2.record import RunRecordV2, recompute

REPO = Path(__file__).resolve().parents[1]
RECORDS = (
    "artifacts/study2-dry-runs-r1/*/run_record.json",
    "artifacts/study2-n30-dev-r1/*/run_record.json",
)
CATALOGUE = "catalogue/apartment_v1/catalogue.json"


def report(root: Path = REPO) -> dict[str, Any]:
    catalogue = Catalogue.model_validate_json((root / CATALOGUE).read_bytes())
    runs: dict[str, Any] = {}
    for pattern in RECORDS:
        for path in sorted(root.glob(pattern)):
            r = RunRecordV2.model_validate_json(path.read_bytes())
            o = oc1_run(r, organisation(r.cell), catalogue)
            runs[str(path.parent.relative_to(root))] = {
                "cell": r.cell,
                "task_id": r.task_id,
                "final": r.dvc is not None,
                "recompute_problems": recompute(r),
                "oc1": {
                    k: o[k]
                    for k in (
                        "executed",
                        "static",
                        "dynamic",
                        "unattributed",
                        "unpromoted_shadow_failures",
                    )
                }
                | {"conflicts": len(o["conflicts"])},
                "oc2": run_metrics(r)["oc2"],
                "oc4_proxies": oc4.proxies(r),
            }
    return {
        "label": "dev data, never reported; dev runs have no DVC replays, so analyze_study2() refuses them",
        "catalogue": CATALOGUE,
        "records": len(runs),
        "recompute_equal": sum(not v["recompute_problems"] for v in runs.values()),
        "runs": runs,
    }


def render(value: dict[str, Any]) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--check", action="store_true", help="compare with --out instead of writing it"
    )
    args = parser.parse_args(argv)
    text = render(report())
    if args.check:
        same = args.out.is_file() and args.out.read_text(encoding="utf-8") == text
        print("identical" if same else f"{args.out} differs from a fresh run")
        return 0 if same else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
