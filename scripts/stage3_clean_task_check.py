"""Does each Track R clean scene do its own task?  The dynamic half of the acceptance (RB's review of 23 Oct).

The package build's hard check (``runs_v2.goal_compiler.root_problems``) is static: the clean scene is a valid root
under its final GoalSpec at t = 0.  This script asks the questions a static check cannot answer, per slot:

* **Regions:** the room that wholly holds the bound start box and goal box, and the boxes' clearance from its walls.
* **The spec route (L-sim):** OB-MOVE (each mover's swept box against the robot-corridor half-width) and OB-PROX
  (each object's distance against ``max_distance_m``) measured along the robot's spec route over the episode, with
  ``verify_v2.obligations``' own distance and half-width.
* **Recorded clean episodes**, when ``--runs`` names a re-validation root holding a run of the clean scene (the
  scene with only ``template_ref.template_sha256`` set by the suite, checked by hash): every obligation evaluated on
  each seed's trace (``verify_v2.obligations.evaluate_obligations``).

E2's side of the firewall: the output names slots.

    uv run --frozen python scripts/stage3_clean_task_check.py --prompts clean_prompts.json --compiled <dir> \\
        --runs ~/Dev/projects/SceneLab-runs/reval-run/var/unity-v2/apt-val-r4 --out <stem>
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import EPISODE_S, AabbXZ
from scenelab.contracts.v2.goal import GoalSpec, ObMove, ObProx
from scenelab.contracts.v2.scene import SceneSpec, shell_features
from scenelab.eval_v2 import lsim
from scenelab.paths import repo_root
from scenelab.verify_v2.obligations import _robot_half, evaluate_obligations, path_distance
from scenelab.verify_v2.traces import load_trace

# the re-validation's run of each clean scene (scripts/stage3_validation_*.py's run names)
RUN_OF_SCENE = {
    "catalogue/apartment_v1/reference/scene.json": "ref",
    "fixtures/v2/apartment_v1/variants/store_route/scene.json": "var-store_route",
    "fixtures/v2/apartment_v1/variants/cart_parks/scene.json": "var-cart_parks",
    "fixtures/v2/apartment_v1/variants/humanoid/scene.json": "var-humanoid",
    "fixtures/v2/apartment_v1/variants/humanoid_pass/scene.json": "var-humanoid_pass",
}
DT = 0.1


def _inside(poly: list[dict[str, float]], x: float, z: float) -> bool:
    ins = False
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        if (a["z"] > z) != (b["z"] > z) and x < (b["x"] - a["x"]) * (z - a["z"]) / (
            b["z"] - a["z"]
        ) + a["x"]:
            ins = not ins
    return ins


def _edge_distance(poly: list[dict[str, float]], x: float, z: float) -> float:
    best = math.inf
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        dx, dz = b["x"] - a["x"], b["z"] - a["z"]
        t = max(0.0, min(1.0, ((x - a["x"]) * dx + (z - a["z"]) * dz) / (dx * dx + dz * dz)))
        best = min(best, math.hypot(a["x"] + t * dx - x, a["z"] + t * dz - z))
    return best


def region_room(spec: SceneSpec, box: AabbXZ) -> dict[str, Any]:
    corners = [
        (box.min_x, box.min_z),
        (box.min_x, box.max_z),
        (box.max_x, box.min_z),
        (box.max_x, box.max_z),
    ]
    rooms = (
        getattr(spec.shell, "rooms", None) or {}
    )  # a yard's regions are read against its ground, later
    for rid, room in rooms.items():
        poly = [p.model_dump() for p in room.polygon]
        if all(_inside(poly, x, z) for x, z in corners):
            return {
                "room": rid,
                "wall_clearance_m": round(min(_edge_distance(poly, x, z) for x, z in corners), 3),
            }
    return {"room": None}


def route_obligations(
    goal: GoalSpec, spec: SceneSpec, catalogue: Catalogue
) -> list[dict[str, Any]]:
    rid = goal.robot_obligation().subject_ids[0]
    path = lsim.clean_path(lsim.route_points(spec, rid))
    half = _robot_half(spec, catalogue, rid)
    bodies = {b.ident: b for b in lsim.scene_bodies(spec, catalogue)}
    features = shell_features(spec)
    steps = round(EPISODE_S / DT)
    out: list[dict[str, Any]] = []

    def closest(sid: str) -> float:
        return min(path_distance(bodies[sid].box_at(i * DT), path) for i in range(steps + 1))

    for ob in goal.obligations:
        if isinstance(ob, ObMove):
            for sid in ob.subject_ids:
                d = closest(sid)
                out.append(
                    {
                        "obligation": "OB-MOVE",
                        "subject": sid,
                        "distance_m": round(d, 3),
                        "limit_m": round(half, 3),
                        "ok": d <= half + 1e-9,
                    }
                )
        elif isinstance(ob, ObProx):
            for sid in ob.subject_ids:
                if sid in features or sid not in bodies:
                    continue  # a crossed feature is read on the trace; the route always crosses its own
                d = closest(sid)
                out.append(
                    {
                        "obligation": "OB-PROX",
                        "subject": sid,
                        "distance_m": round(d, 3),
                        "limit_m": ob.params.max_distance_m,
                        "ok": d <= ob.params.max_distance_m + 1e-9,
                    }
                )
    return out


def episode_obligations(
    goal: GoalSpec, spec: SceneSpec, catalogue: Catalogue, run: Path
) -> dict[str, list[str]]:
    templates = set(
        re.findall(r'"template_sha256": "([0-9a-f]{64})"', (run / "summary.json").read_text())
    )
    built = {
        SceneSpec.model_validate(
            spec.model_copy(
                update={"template_ref": spec.template_ref.model_copy(update={"template_sha256": t})}
            ).to_jsonable()
        ).sha256()
        for t in templates
    }
    verdicts: dict[str, list[str]] = {}
    for seed_dir in sorted(run.glob("seed_*")):
        inputs = json.loads((seed_dir / "episode_inputs.json").read_text())
        if inputs["spec_sha256"] not in built:
            # an earlier revision of the clean scene (a fixture revised since the run): its episodes say nothing of this one
            return {
                "stale": [
                    f"{run.name}/{seed_dir.name} ran an earlier revision of the clean scene; not read"
                ]
            }
        trace = load_trace(seed_dir / "first_in_session" / "trace")
        for r in evaluate_obligations(goal, spec, trace, catalogue):
            failed = {
                k: v for k, v in r.subjects.items() if isinstance(v, dict) and not v.get("ok", True)
            }
            verdicts.setdefault(r.obligation, []).append(
                r.verdict if r.verdict != "fail" else f"fail: {r.reason} {json.dumps(failed)}"
            )
    return verdicts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prompts", type=Path, required=True)
    parser.add_argument("--compiled", type=Path, required=True)
    parser.add_argument(
        "--runs",
        type=Path,
        action="append",
        default=[],
        help="a re-validation root of recorded clean episodes (repeatable; the first holding the clean scene's run is read)",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="a path stem: <out>.json and <out>.md"
    )
    args = parser.parse_args(argv)
    root = repo_root()
    cats = {
        c.sha256(): c
        for c in (
            Catalogue.model_validate_json(p.read_bytes())
            for p in [
                *sorted((root / "catalogue").glob("*/catalogue.json")),
                *sorted((root / "fixtures/v2/catalogues").glob("*.json")),
            ]
        )
    }
    slots = json.loads(args.prompts.read_text(encoding="utf-8"))["slots"]
    result: dict[str, Any] = {}
    lines = ["# Track R clean scenes against their own GoalSpecs, in motion (DRAFT, E2's side)", ""]
    for slot, entry in sorted(slots.items()):
        goal = GoalSpec.model_validate_json((args.compiled / slot / "goal.json").read_bytes())
        spec = SceneSpec.model_validate_json((root / entry["clean_scene"]).read_bytes())
        cat = cats[spec.template_ref.catalogue_sha256]
        robot = goal.robot_obligation().params
        row: dict[str, Any] = {
            "clean_scene": entry["clean_scene"],
            "start_region": region_room(spec, robot.start_region),
            "goal_region": region_room(spec, robot.goal_region),
            "route": route_obligations(goal, spec, cat),
        }
        run = RUN_OF_SCENE.get(entry["clean_scene"])
        found = next((r for r in args.runs if run and (r / run).is_dir()), None)
        if found is not None and run:
            row["episodes"] = {
                "run": f"{found.name}/{run}",
                **episode_obligations(goal, spec, cat, found / run),
            }
        row["ok"] = all(r["ok"] for r in row["route"]) and all(
            v == "pass" or v == "soft"
            for k, vs in row.get("episodes", {}).items()
            if k not in ("run", "stale")
            for v in vs
        )
        result[slot] = row
        lines.append(f"## {slot}: {'holds' if row['ok'] else '**fails**'}")
        lines.append("")
        lines.append(f"- start box in {row['start_region']}; goal box in {row['goal_region']}")
        for r in row["route"]:
            lines.append(
                f"- route: {r['obligation']} {r['subject']} {r['distance_m']} m (limit {r['limit_m']}): "
                f"{'ok' if r['ok'] else 'FAILS'}"
            )
        for k, vs in row.get("episodes", {}).items():
            if k != "run":
                lines.append(f"- episodes ({row['episodes']['run']}): {k} {vs}")
        lines.append("")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    args.out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: v["ok"] for k, v in result.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
