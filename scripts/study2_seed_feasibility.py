"""Study 2's root seeds on the real Unity worker (DEC-53's draft; the manager's go-ahead of 25 Oct): is each seed
feasible at t = 0?

Each seed is executed once, as a candidate under its compiled GoalSpec, through ``runs_v2.unity_exec.UnityV2Executor``
(the build, the named EditMode tests, one PlayMode episode at the nominal seed; the fair worker lock, with its QUEUE,
START and END lines).  The question is the seed's t = 0 state, chiefly whether the Jackal has a NavMesh path at the start
(``H.dyn_blocked_at_start``) and whether the build and the static gates pass.  The seed is not meant to satisfy its
prompt (no lights, nothing arranged, nothing moving), so the obligations and relations are expected to fail; they are
listed, not judged.

    uv run --frozen python scripts/study2_seed_feasibility.py --out ~/Dev/projects/SceneLab-runs/lane-e/s2-feas-r1

It writes ``feasibility.json``: per seed, whether it built, the blocked-at-start verdict, every gate's verdict, and the
worker-seconds.  No model call.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts import study2_task_set as ts  # noqa: E402

from scenelab.contracts.v2.catalogue import Catalogue  # noqa: E402
from scenelab.contracts.v2.goal import GoalSpec  # noqa: E402
from scenelab.contracts.v2.scene import SceneSpec  # noqa: E402

AT_START: Final = "H.dyn_blocked_at_start"


def row(tid: str, report: Any) -> dict[str, Any]:
    gates = {r.gate: r for r in report.results}
    start = gates.get(AT_START)
    return {
        "task_id": tid,
        "spec_sha256": report.spec_sha256,
        "built": report.built,
        "compile_errors": report.compile_errors,
        "blocked_at_start_passed": None if start is None else start.passed,
        "static_hard_failures": sorted(
            r.gate for r in report.results if r.hard and r.passed is False and r.kind == "static"
        ),
        "hard_failures": sorted(r.gate for r in report.hard_failures()),
        "gates": [
            {"gate": r.gate, "kind": r.kind, "hard": r.hard, "passed": r.passed, "value": r.value}
            for r in report.results
        ],
        "worker_seconds": report.worker_seconds,
    }


def main(argv: list[str] | None = None) -> int:
    from scenelab.runs_v2.unity_exec import UnityV2Executor

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--lane", default="s3-lanee")
    parser.add_argument("--only", nargs="*", default=None, help="these task ids only")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)
    catalogue = Catalogue.model_validate_json(ts.CATALOGUE.read_bytes())
    rows = []
    for goal_path in sorted(ts.GOALS.glob("*.json")):
        tid = goal_path.stem
        if args.only and tid not in args.only:
            continue
        goal = GoalSpec.model_validate_json(goal_path.read_bytes())
        spec = SceneSpec.model_validate_json((ts.SEEDS / f"{tid}.json").read_bytes())
        executor = UnityV2Executor(goal, catalogue, ts.CATALOGUE, args.out / tid, lane=args.lane)
        report = executor(spec, uuid.uuid5(uuid.NAMESPACE_URL, f"study2-seed/{tid}"))
        rows.append(row(tid, report))
        print(json.dumps({k: v for k, v in rows[-1].items() if k != "gates"}), flush=True)
    (args.out / "feasibility.json").write_text(
        json.dumps({"seeds": rows}, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0 if all(r["built"] and r["blocked_at_start_passed"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
