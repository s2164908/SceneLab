"""06 §6.3's threshold sensitivity over a campaign's stored evidence (``eval_v2.threshold_sensitivity``): no Unity.

For every Study 1 run record under ``--records`` (a campaign's ``runs/``), the selected candidate's DVC replays are
re-verified from their job directories (``candidates/<id>/replays/``) with the registry's thresholds overridden per
variant, after a self-check that re-verifying without an override reproduces every stored replay report.  The goal is
the candidate's ``goal.json``; the catalogue comes from the frozen task set.  Each derived arm's stored replays
(``derived_<arm>.json`` in the derived slot's own run directory) pass the same self-check from that directory's
job (``candidates/<id>/replays_<arm>/``).  Its output holds per-run outcomes, so
it runs only after the ledger freeze (06 §7); ``analyze_stage3(threshold_sensitivity=...)`` reads it.

    uv run --frozen python scripts/stage3_threshold_sensitivity.py --records RAW/runs \\
        --task-set fixtures/v2/tasks/campaign.json --after-freeze --out reports/threshold_sensitivity.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.campaign import TaskSet
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2.threshold_sensitivity import run_variants
from scenelab.paths import repo_root
from scenelab.runs_v2.derived import DERIVED_PREFIX, DerivedRecordV2
from scenelab.runs_v2.record import RunRecordV2, load_record
from scenelab.runs_v2.unity_exec import UnityV2Executor


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--records", type=Path, required=True, help="a campaign's runs/ directory")
    parser.add_argument(
        "--task-set", type=Path, required=True, help="the frozen task set (catalogues)"
    )
    parser.add_argument("--after-freeze", action="store_true", help="the ledger is frozen (06 §7)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.after_freeze:
        parser.error("per-run outcomes stay blind until the ledger freeze (06 §7)")
    tasks = {t.task_id: t for t in TaskSet.model_validate_json(args.task_set.read_bytes()).tasks}
    paths = {}
    records = []
    for path in sorted(args.records.rglob("run_record.json")):
        record = load_record(path)
        paths[record.run_id] = path
        records.append(record)
    root = repo_root()

    by_id = {r.run_id: r for r in records}

    def executor(candidates: Path, task_id: str, cid: object) -> UnityV2Executor:
        goal = GoalSpec.model_validate_json((candidates / str(cid) / "goal.json").read_bytes())
        catalogue_path = root / tasks[task_id].catalogue
        return UnityV2Executor(
            goal,
            Catalogue.model_validate_json(catalogue_path.read_bytes()),
            catalogue_path,
            candidates,
        )

    def reverify(
        record: RunRecordV2, overrides: Mapping[str, float] | None
    ) -> dict[int, GateReport]:
        sel = next(c for c in record.candidates if c.candidate_id == record.selected_id)
        stored = {int(s): r for s, r in record.replays.items() if int(s) in (11, 22, 33)}
        spec = SceneSpec.model_validate(record.specs[sel.spec_sha256])
        candidates = paths[record.run_id].parent / "candidates"
        return executor(candidates, record.task_id, sel.candidate_id).reverify_replays(
            spec, sel.candidate_id, stored, thresholds=overrides
        )

    derived_dirs: dict[
        tuple[str, str], Path
    ] = {}  # (parent run, arm) -> the derived slot's run directory
    derived: list[DerivedRecordV2] = []
    for path in sorted(args.records.rglob(f"{DERIVED_PREFIX}*.json")):
        d = DerivedRecordV2.model_validate(loads_strict(path.read_bytes()))
        derived_dirs[(str(d.parent_run_id), d.arm)] = path.parent
        derived.append(d)

    def reverify_derived(d: DerivedRecordV2) -> dict[int, GateReport]:
        parent = by_id[d.parent_run_id]
        assert d.candidate_id is not None and d.spec_sha256 is not None
        stored = {int(s): r for s, r in d.replays.items()}
        spec = SceneSpec.model_validate(parent.specs[d.spec_sha256])
        candidates = derived_dirs[(str(d.parent_run_id), d.arm)] / "candidates"
        return executor(candidates, d.task_id, d.candidate_id).reverify_replays(
            spec, d.candidate_id, stored, job_name=f"replays_{d.arm}"
        )

    stray = sorted(str(d.parent_run_id) for d in derived if d.parent_run_id not in by_id)
    if stray:
        parser.error(f"derived records whose parent run is not under --records: {stray}")
    result = run_variants(records, reverify, derived, reverify_derived)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"runs": len(result["runs"]), "self_check": result["self_check"], "out": str(args.out)}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
