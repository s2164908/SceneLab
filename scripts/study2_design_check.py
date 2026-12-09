"""The numbers behind ``docs/stage3/study2_design_proposals.md`` (D4 and D1), from the Study 2 dev runs
(``artifacts/study2-dry-runs-r1/``; development data, never reported).

* ``oc1_dev_runs``: every executed candidate's gate results, with the failing results the proposed OC1 rule would read.
  On the dev runs there are none, so OC1 is 0 in every run.
* ``oc1_examples``: the proposed rule's attribution of example failures on each organisation's own selected spec (its
  zones and owners as built), through ``blame.route`` and the organisation's ``RoleWriteMap``. The failures are
  constructed, because the dev runs have none. The ownership they are attributed through is the runs' own.
* ``budget``: each run's construction output per unit (a root or a child), and a full run's projection (2 roots and 6
  children, 03 §4.5).

PROPOSED: the OC1 rule here is D4's proposal, not frozen; nothing in the analysis imports this script.

    uv run --frozen python scripts/study2_design_check.py --out artifacts/study2-design-r1/report.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.blame import route
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2.study2 import (
    CONSTRUCTION_INPUT_TOKENS,
    CONSTRUCTION_OUTPUT_TOKENS,
    ROOTS_PER_RUN,
    WRITE_MAP_OF,
)

RUNS: Final = Path("artifacts/study2-dry-runs-r1")
ORG_OF_CELL: Final[dict[str, str]] = {f"Q2-{o}": o for o in WRITE_MAP_OF}
# The latest run of each organisation at DEC-45's budget (sc-r5: the same as sc-r3 with the capture).
EXAMPLE_RUNS: Final = {
    "SC": "sc-r5",
    "Fn": "fn-r4",
    "Hi": "hi-r3",
    "Hi-obj": "hi-obj-r3",
    "Hy": "hy-r3",
    "Hy-inv": "hy-inv-r3",
}
CHILDREN_PER_RUN: Final = 6  # proposed (03 §4.5), with ROOTS_PER_RUN

# --- D4: the proposed OC1 rule -------------------------------------------------------------------
# M1 (a) to (d) as the verifier's gates; the kind is the registry's.  A failure counts when it is hard
# (DM1a and DM1b only once promoted) and its parties have two or more owners.
OC1_GATES: Final[dict[str, str]] = {
    "H.static_penetration": "static",  # (a)
    "H.dyn_robot_penetration": "dynamic",  # (b) DM2a
    "H.dyn_limb_penetration": "dynamic",  # (b) DM2b, humanoid only (not in Study 2)
    "H.dyn_prop_displacement": "dynamic",  # (b') a prop pushed by the robot or a mover
    "H.dyn_blocked_at_start": "dynamic",  # (c)
    "H.dyn_stuck": "dynamic",  # (c)
    "H.dyn_shadow_presence": "dynamic",  # (d) DM1a, once promoted
    "H.dyn_shadow_ghost": "dynamic",  # (d) DM1b, once promoted
}

# (id, gate, parties as (entity, aspect), where each party comes from)
EXAMPLES: Final[list[tuple[str, str, list[tuple[str, str]], str]]] = [
    ("E1", "H.dyn_robot_penetration", [("jackal_0", "body"), ("cart_01", "body")],
     "recorded: telemetry worst_pair_id 'jackal_0|cart_01'"),
    ("E2", "H.dyn_robot_penetration", [("jackal_0", "body"), ("chair_01", "body")],
     "recorded: worst_pair_id"),
    ("E3", "H.static_penetration", [("chair_01", "body"), ("table_01", "body")],
     "recomputed: precheck.deepest_overlap on the stored spec"),
    ("E4", "H.static_penetration", [("shelf_01", "body"), ("cart_01", "body")],
     "recomputed: deepest_overlap"),
    ("E5", "H.static_penetration", [("table_01", "body"), ("kitchen_units/0", "body")],
     "recomputed: deepest_overlap (a motif member)"),
    ("E6", "H.static_penetration", [("jackal_0", "body"), ("shelf_01", "body")],
     "recomputed: deepest_overlap at the effective spawn"),
    ("E7", "H.dyn_prop_displacement", [("chair_01", "body"), ("cart_01", "body")],
     "prop recorded; pusher recomputed from the trace at t_first"),
    ("E8", "H.dyn_blocked_at_start", [("jackal_0", "body"), ("door_01", "body")],
     "recorded: subject_ids [robot, nearest object]"),
    ("E9", "H.dyn_blocked_at_start", [("jackal_0", "body"), ("door_store", "body")],
     "recorded: path incomplete, the narrow opening's hint"),
    ("E10", "H.dyn_stuck", [("jackal_0", "body"), ("cart_01", "body")],
     "robot recorded; blocker recomputed from the trace at t_first"),
    ("E11", "H.dyn_stuck", [("jackal_0", "body"), ("thr_kitchen", "body")],
     "robot recorded; the feature under the robot at t_first"),
    ("E12", "H.dyn_shadow_presence", [("cart_01", "shadow"), ("sun", "body")],
     "recorded: DM1a's failing caster; the light is the sun"),
    ("E13", "H.dyn_shadow_presence", [("jackal_0", "shadow"), ("sun", "body")],
     "recorded: DM1a's failing caster"),
    ("E14", "H.dyn_shadow_ghost", [("shelf_01", "shadow"), ("sun", "body")],
     "recomputed: the ghost pixels' occluder from the sun-projected footprints"),
]  # fmt: skip


def party_pointer(spec: dict[str, Any], entity: str, aspect: str, kind: str) -> str | None:
    """The pointer whose owner owns this party: a body's pose (an object's motion when it moves and the
    failure is dynamic), a caster's shadow flags, a light, a shell part.  None: no role writes it."""
    objects = spec.get("objects") or {}
    if entity in objects:
        if aspect == "shadow":
            return f"/objects/{entity}/render/cast_shadows"
        moves = (objects[entity].get("motion") or {}).get("kind", "none") != "none"
        return f"/objects/{entity}/{'motion' if kind == 'dynamic' and moves else 'transform'}"
    if "/" in entity and entity.split("/", 1)[0] in (spec.get("motifs") or {}):
        return f"/motifs/{entity.split('/', 1)[0]}/params"
    if entity in (spec.get("robots") or {}):
        return f"/robots/{entity}/{'render' if aspect == 'shadow' else 'waypoints'}"
    if entity == "sun":
        return "/lighting/sun"
    if entity in ((spec.get("lighting") or {}).get("lights") or {}):
        return f"/lighting/lights/{entity}"
    shell = spec.get("shell") or {}
    for part in ("features", "openings", "rooms"):
        if entity in (shell.get(part) or {}):
            return f"/shell/{part}/{entity}"
    return None


def attribute(
    org: str,
    spec: dict[str, Any],
    parties: list[tuple[str, str]],
    kind: str,
    object_owners: dict[str, str] | None,
) -> dict[str, Any]:
    write_map = WRITE_MAPS[WRITE_MAP_OF[org]]  # type: ignore[index]
    owners: dict[str, list[str]] = {}
    for entity, aspect in parties:
        pointer = party_pointer(spec, entity, aspect, kind)
        owners[f"{entity} ({aspect})"] = (
            route([pointer], write_map=write_map, spec_doc=spec, object_owners=object_owners)
            if pointer
            else []
        )
    roles = sorted({r for rs in owners.values() for r in rs})
    return {"owners": owners, "roles": roles, "cross_group": len(roles) >= 2}


def _record(run: str) -> dict[str, Any]:
    return json.loads((RUNS / run / "run_record.json").read_text(encoding="utf-8"))


def _spec(run: str, candidate_id: str) -> dict[str, Any]:
    return json.loads(
        (RUNS / run / "candidates" / candidate_id / "spec.json").read_text(encoding="utf-8")
    )


def hi_obj_owners(spec: dict[str, Any]) -> dict[str, str]:
    """``Study2Roles``' default partition: one owner per seed object, in id order (the seed's objects are
    the selected spec's here: the dev runs add or remove none)."""
    return {oid: f"object_owner_{k + 1}" for k, oid in enumerate(sorted(spec["objects"]))}


def oc1_examples() -> dict[str, Any]:
    out: dict[str, Any] = {}
    specs = {org: _spec(run, _record(run)["selected_id"]) for org, run in EXAMPLE_RUNS.items()}
    for ex_id, gate, parties, source in EXAMPLES:
        kind = OC1_GATES[gate]
        row: dict[str, Any] = {"gate": gate, "kind": kind, "parties_from": source}
        for org, spec in specs.items():
            owners = hi_obj_owners(spec) if org == "Hi-obj" else None
            row[org] = attribute(org, spec, parties, kind, owners)
        out[ex_id] = row
    zones = {
        org: {
            "zones": {z: v.get("owner_role") for z, v in (spec.get("zones") or {}).items()},
            "object_zone": {o: v.get("zone_id") for o, v in spec["objects"].items()},
            "movers": sorted(
                o for o, v in spec["objects"].items() if v["motion"]["kind"] != "none"
            ),
        }
        for org, spec in specs.items()
    }
    return {"runs": EXAMPLE_RUNS, "ownership": zones, "examples": out}


def oc1_dev_runs() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in sorted(RUNS.glob("*/run_record.json")):
        run = path.parent.name
        rec = _record(run)
        executed = [c for c in rec["candidates"] if c.get("report")]
        built = [c for c in executed if c["report"].get("built")]
        failing: Counter[tuple[str, bool]] = Counter()
        not_evaluated: Counter[str] = Counter()
        for c in built:
            for g in c["report"]["results"]:
                if g["gate"] in OC1_GATES and g["passed"] is False:
                    failing[(g["gate"], g["hard"])] += 1
                if g["gate"] in OC1_GATES and g["passed"] is None:
                    not_evaluated[g["gate"]] += 1
        out[run] = {
            "organisation": ORG_OF_CELL[rec["cell"]],
            "executed": len(executed),
            "built": len(built),
            "oc1_failing_results": {f"{g} (hard={h})": n for (g, h), n in failing.items()},
            "not_evaluated": dict(not_evaluated),
            "oc1_static": 0.0 if built and not failing else None,
            "oc1_dynamic": 0.0 if built and not failing else None,
        }
    return out


# --- D1: construction output per unit --------------------------------------------------------------
VERIFIER_ROLES: Final = frozenset({"ranker", "functional_critic", "critic"})
CALL_STAGES: Final = frozenset(
    {"plan", "draft", "review", "merge", "revise", "request", "notify", "tie_break"}
)
NO_CALL: Final = frozenset({"no_budget", "dropped"})


def unit_outputs(rec: dict[str, Any]) -> dict[str, Any]:
    """Each construction call's output tokens summed by its step's unit.  Construction calls and the
    steps that made a call are matched in order; a run where the counts differ is reported unmatched."""
    calls = [c for c in rec["calls"] if c["role"] not in VERIFIER_ROLES]
    steps = [
        s for s in rec["construction"] if s["stage"] in CALL_STAGES and s["outcome"] not in NO_CALL
    ]
    if len(calls) != len(steps):
        return {"matched": False, "calls": len(calls), "steps": len(steps)}
    units: dict[str, int] = defaultdict(int)
    for call, step in zip(calls, steps, strict=True):
        units[str(step["unit"])] += call["output_tokens"] or 0
    return {"matched": True, "units": dict(units)}


def budget() -> dict[str, Any]:
    out: dict[str, Any] = {
        "caps": {"input": CONSTRUCTION_INPUT_TOKENS, "output": CONSTRUCTION_OUTPUT_TOKENS},
        "runs": {},
        "projection": {},
    }
    roots: dict[str, list[int]] = defaultdict(list)
    children: dict[str, list[int]] = defaultdict(list)
    for path in sorted(RUNS.glob("*-r[3-5]/run_record.json")):
        run = path.parent.name
        rec = _record(run)
        org = ORG_OF_CELL[rec["cell"]]
        calls = [c for c in rec["calls"] if c["role"] not in VERIFIER_ROLES]
        units = unit_outputs(rec)
        out["runs"][run] = {
            "organisation": org,
            "construction_in": sum(c["input_tokens"] or 0 for c in calls),
            "construction_out": sum(c["output_tokens"] or 0 for c in calls),
            "max_call_in": max((c["input_tokens"] or 0) for c in rec["calls"]),
            "usd": rec["budget"]["usd"],
            "stop_reason": rec["stop_reason"],
            **units,
        }
        for unit, tokens in (units.get("units") or {}).items():
            (roots if unit.startswith("root") else children)[org].append(tokens)
    for org in sorted(roots):
        r, c = roots[org], children.get(org) or [0]
        out["projection"][org] = {
            "roots": sorted(r),
            "children": sorted(c),
            "full_run_conservative": ROOTS_PER_RUN * max(r) + CHILDREN_PER_RUN * max(c),
            "full_run_mean": round(
                ROOTS_PER_RUN * sum(r) / len(r) + CHILDREN_PER_RUN * sum(c) / len(c)
            ),
        }
    costliest = max(p["full_run_conservative"] for p in out["projection"].values())
    step = 160_000
    out["proposed_output_budget"] = {
        "rule": "the smallest multiple of 160k at or above 1.25 x the costliest organisation's"
        " conservative full run (2 x its largest root + 6 x its largest child)",
        "costliest": costliest,
        "value": step * math.ceil(1.25 * costliest / step),
    }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    report: dict[str, Any] = {
        "status": "PROPOSED (D4, D1); development data, never reported",
        "oc1_dev_runs": oc1_dev_runs(),
        "oc1_examples": oc1_examples(),
        "budget": budget(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), **report["budget"]["proposed_output_budget"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
