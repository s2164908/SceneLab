"""The clearance numbers behind DM3's blocked(0) on the apartment validation runs (S3-B33).

E1's gate ``H.dyn_blocked_at_start`` (the manager's fix of 20 Oct, PR #85) fails a run when the navigation path at t = 0 comes closer to an object's footprint than the NavMesh keeps from what it baked (the agent radius less the voxel
size: 0.335 m for the Jackal), skipping the objects the agent passes under or over; its result carries a pass or fail, not the distance. This script computes, for the first episode (seed 11) of every judged run, the closest
object to the t = 0 path under the gate's own rule and its distance, so that the table can say how far a control is from the threshold and how far D5's chair is. It uses the verifier's own parameters and geometry
(``scenelab.verify_v2.verifier._agent`` and ``segment_obb_distance``), so it cannot drift from the gate; the run selection is the table's.

    uv run --frozen python scripts/stage3_apartment_clearance.py --root var/unity-v2/val-s1 --root ... --out artifacts/apartment-validation-r1/blocked_clearance.json
"""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.geometry import segment_obb_distance
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.verify_v2 import verifier
from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.traces import load_trace


def blocked_gate_def() -> Any:
    """The registry's H.dyn_blocked_at_start (its parameters are the clearance rule's)."""
    for gate in gates_for("room/jackal"):
        if gate.gate == "H.dyn_blocked_at_start":
            return gate
    raise LookupError("H.dyn_blocked_at_start is not in the registry")


def nearest_to_the_path(gate: Any, spec: SceneSpec, trace: Any) -> dict[str, Any]:
    """Per robot: the closest object that the gate would count (not passed under or over) to the t = 0 path, its distance, the clearance the gate asks for and whether it is flagged."""
    out: dict[str, Any] = {}
    climb = gate.params.get("climb_m", 0.0)
    for rid in sorted(spec.robots):
        nav = trace.robot_at(rid, 0.0)
        if nav is None or nav.path_status != "complete":
            out[rid] = {"path_at_t0": None if nav is None else nav.path_status}
            continue
        clearance, agent_height = verifier._agent(gate, spec, rid)
        path = [(nav.position.x, nav.position.z), *((c.x, c.z) for c in nav.corners)]
        nearest: tuple[float, str] | None = None
        for a, b in pairwise(path):
            for s in (o for o in trace.objects if abs(o.t) < 1e-9):
                low, high = s.center.y - s.half_extents.y, s.center.y + s.half_extents.y
                if low >= agent_height or (climb > 0 and high <= climb):
                    continue
                distance = segment_obb_distance(a, b, s.footprint())
                if nearest is None or (distance, s.id) < nearest:
                    nearest = (distance, s.id)
        out[rid] = {
            "nearest_object": None if nearest is None else nearest[1],
            "distance_to_the_path_m": None if nearest is None else round(nearest[0], 4),
            "clearance_asked_m": round(clearance, 4),
            "flagged": nearest is not None and nearest[0] < max(clearance, 1e-6),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    root = repo_root()
    here = Path(__file__).resolve().parent
    plan = runpy.run_path(str(here / "stage3_apartment_validation.py"))["plan"](root)
    chosen = runpy.run_path(str(here / "stage3_apartment_evidence.py"))["selected_run_dirs"](
        root, args.root, plan
    )
    gate = blocked_gate_def()
    rows: dict[str, Any] = {}
    for item in plan:
        run_dir = chosen.get(item["run_id"])
        if run_dir is None:
            continue
        trace_dir = run_dir / "seed_11" / "first_in_session" / "trace"
        if not trace_dir.is_dir():
            continue
        spec = SceneSpec.model_validate(loads_strict((root / item["spec"]).read_bytes()))
        rows[item["run_id"]] = nearest_to_the_path(gate, spec, load_trace(trace_dir))
    args.out.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "rule": "DM3 blocked(0), E1's H.dyn_blocked_at_start since PR #85: the t = 0 path comes closer than (agent radius - voxel size) to an object's footprint (rounded corners), objects the agent passes under or over skipped",
                "parameters": dict(gate.params),
                "first_episode_of_seed": 11,
                "runs": rows,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({"out": str(args.out), "runs": len(rows)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
