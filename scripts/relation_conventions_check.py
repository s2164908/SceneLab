"""The relation convention table's checks (ADOPTED as derived, DEC-58, operator bundle item 19; ``contracts.v2.relation_conventions``).

Offline: no model, no Unity, no compile. It writes ``artifacts/relation-conventions-r1/report.json`` and prints a
summary.

1. **Derivation:** re-derives every bound from the catalogues, the registry's NavMesh parameters and the leakage
   constants, and compares the result with the table's constants.
2. **Leakage:** checks every bound against lane C's constants list (``scripts/check_track_g_constants.py``), unit for
   unit, within 10 %.
3. **Feasibility:** checks the NavMesh clearance against each bound (the closest a robot can stand to an obstacle, and
   whether a robot can pass between two related objects) and the close-pass window.
4. **Reference scenes:** checks each clean reference scene's own GoalSpec relations, measured statically from the spec
   and the catalogue. It also checks the arrangements in the hand-built references that a wording describes, against
   the table.
5. **Recovery:** the share of RA's 46 template records' relations the table recovers: the record's wording is in the
   table and gives the record's kind. RA's numbers are compared afterwards, as a check only.
6. **Inventory:** every table wording, and every wording the table refuses, counted in RA's 46 prompts and the 16
   prevalence prompts.

    uv run --frozen python scripts/relation_conventions_check.py
"""

from __future__ import annotations

import json
import math
import re
import runpy
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2, heading
from scenelab.contracts.v2.motifs import expand_motif
from scenelab.contracts.v2.relation_conventions import (
    CLOSE_PASS_M,
    CONVENTIONS,
    FAMILIES,
    NOT_RELATIONS,
    STATUS,
    VEHICLES,
    WORDINGS,
    Constant,
    bound_for,
    classify,
    derive,
    hits,
)
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.registry import DYNAMIC
from scenelab.verify_v2.relations import footprint_distance

REPO = Path(__file__).resolve().parents[1]
RECORDS = REPO / "docs" / "stage3" / "tasks" / "track_g_template_records.json"
PREVALENCE = REPO / "docs" / "stage3" / "tasks_rb" / "prevalence_prompts.json"
OUT = REPO / "artifacts" / "relation-conventions-r1" / "report.json"
SCENES = [
    ("catalogue/apartment_v1/reference/scene.json", "catalogue/apartment_v1/reference/goal.json"),
    ("catalogue/street_yard_v1/reference/scene.json", "catalogue/street_yard_v1/reference/goal.json"),
    *(
        (f"fixtures/v2/apartment_v1/variants/{v}/scene.json", f"fixtures/v2/apartment_v1/variants/{v}/goal.json")
        for v in ("cart_parks", "chair_route", "humanoid", "ramp15", "ramp20", "store_route", "store_route_nothr")
    ),
    ("fixtures/v2/scenes/apartment_canonical.json", "fixtures/v2/goals/apartment_canonical.json"),
    ("fixtures/v2/scenes/street_yard_canonical.json", "fixtures/v2/goals/street_yard_canonical.json"),
]  # fmt: skip
# The dev fixtures use the dev catalogues; every other scene its family's catalogue.
DEV_CATALOGUES = {
    "apartment_v1": "fixtures/v2/catalogues/apartment_dev.json",
    "street_yard_v1": "fixtures/v2/catalogues/street_yard_dev.json",
}
# Arrangements in the hand-built references that a wording describes (lane A's reading of the layouts; the
# references were not built against these relations).
ARRANGEMENTS = {
    "catalogue/apartment_v1/reference/scene.json": [
        ("coffee_table_01", "sofa_01", None, "coffee table in front of the sofa"),
        ("armchair_01", "coffee_table_01", None, "armchair beside the coffee table"),
        ("kitchen_chairs/0", "kitchen_table_01", None, "chairs around the kitchen table"),
        ("kitchen_chairs/1", "kitchen_table_01", None, "chairs around the kitchen table"),
        ("floor_lamp_01", "living_shelves/0", None, "floor lamp beside the shelves"),
        ("kitchen_units/1", "kitchen_units/2", None, "cabinet next to the sink"),
        ("kitchen_units/2", "kitchen_units/3", None, "sink next to the stove"),
        ("tv_01", "tv_cabinet_01", None, "television on its cabinet"),
        ("mug_01", "kitchen_table_01", None, "mug on the table"),
        ("armchair_01", "tv_01", None, "armchair facing the television"),
        ("sofa_01", "coffee_table_01", None, "sofa facing the coffee table"),
        ("sofa_01", "tv_01", None, "sofa facing the television"),
    ],
    "catalogue/street_yard_v1/reference/scene.json": [
        ("crates/0", "crates/1", None, "two crates side by side"),
        ("bollards/2", "house_west", None, "bollard beside the house"),
        ("car_suv", "house_east", None, "SUV parked next to the house"),
        ("cones/0", "cones/1", None, "cones in a row"),
        ("bollards/0", "bollards/1", None, "bollards in a row"),
    ],
}


def load_constants() -> list[Constant]:
    module = runpy.run_path(
        str(REPO / "scripts" / "check_track_g_constants.py"), run_name="constants"
    )
    return [Constant(c.name, float(c.value), c.unit) for c in module["constants"]()]


def catalogue(family: str) -> Catalogue:
    return Catalogue.model_validate_json(
        (REPO / "catalogue" / family / "catalogue.json").read_text("utf-8")
    )


def bodies(spec: SceneSpec, cat: Catalogue) -> dict[str, tuple[str, Obb2, float, float]]:
    """id -> (asset, footprint, bottom, height) from the spec and the catalogue (static objects, motif members)."""
    out: dict[str, tuple[str, Obb2, float, float]] = {}
    for oid, o in spec.objects.items():
        a, s, p = cat.assets[o.asset_id], o.transform.uniform_scale, o.transform.position
        box = Obb2(p.x, p.z, a.size_m.x * s / 2, a.size_m.z * s / 2, o.transform.yaw_deg)
        out[oid] = (o.asset_id, box, p.y, a.size_m.y * s)
    for mid, call in spec.motifs.items():
        for m in expand_motif(mid, call, spec, cat):
            a = cat.assets[m.asset_id]
            out[m.id] = (
                m.asset_id,
                Obb2(m.x, m.z, a.size_m.x / 2, a.size_m.z / 2, m.yaw_deg),
                m.y,
                a.size_m.y,
            )
    return out


def is_tabletop_pair(cat: Catalogue, a: str | None, b: str | None) -> bool:
    """One of the two is a tabletop prop (nav role ``ignored``) with a smaller footprint than the other."""
    if a not in cat.assets or b not in cat.assets:
        return False

    def size(x: str) -> float:
        return max(cat.assets[x].size_m.x, cat.assets[x].size_m.z)

    return any(
        cat.assets[p].default_nav.role == "ignored" and size(p) < size(q)
        for p, q in ((a, b), (b, a))
    )


def measure(
    kind: str, a: tuple[str, Obb2, float, float], b: tuple[str, Obb2, float, float]
) -> float:
    """What H.goal_relations measures, statically: near the footprint gap, facing the angle, on the support gap
    (a's bottom against b's top; the centre-inside test is reported apart)."""
    if kind == "near":
        return footprint_distance(a[1], b[1])
    if kind == "facing":
        fx, fz = heading(a[1].yaw_deg)
        dx, dz = b[1].cx - a[1].cx, b[1].cz - a[1].cz
        n = math.hypot(dx, dz)
        return math.degrees(math.acos(max(-1.0, min(1.0, (fx * dx + fz * dz) / n)))) if n else 0.0
    return abs(a[2] - (b[2] + b[3]))


def references(constants: list[Constant]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for scene_path, goal_path in SCENES:
        spec = SceneSpec.model_validate_json((REPO / scene_path).read_text("utf-8"))
        cat = (
            Catalogue.model_validate_json((REPO / DEV_CATALOGUES[spec.family]).read_text("utf-8"))
            if scene_path.startswith("fixtures/v2/scenes/")
            else catalogue(spec.family)
        )
        bx = bodies(spec, cat)
        goal = json.loads((REPO / goal_path).read_text("utf-8"))
        own = []
        for rel in goal.get("relations", []):
            value = measure(rel["kind"], bx[rel["a"]], bx[rel["b"]])
            limit = 0.01 if rel["kind"] == "on" else (rel.get("params") or {}).get("max_distance_m")
            table = {
                cls: CONVENTIONS[cls].bound[spec.family]  # type: ignore[index]
                for cls in ("adjacent", "near")
                if rel["kind"] == "near"
            }
            own.append(
                {
                    "relation": f"{rel['kind']}({rel['a']}, {rel['b']})",
                    "measured": round(value, 3),
                    "goal_limit": limit,
                    "passes_goal": limit is None or value <= limit + 1e-9,
                    "table": {
                        k: {"bound": v, "passes": value <= v + 1e-9} for k, v in table.items()
                    },
                }
            )
        arranged = []
        for a, b, _, wording in ARRANGEMENTS.get(scene_path, []):
            both_vehicles = bx[a][0] in VEHICLES and bx[b][0] in VEHICLES
            tabletop = is_tabletop_pair(cat, bx[a][0], bx[b][0])
            cls = classify(wording, both_vehicles=both_vehicles, tabletop_prop=tabletop)
            if cls is None:
                arranged.append(
                    {"wording": wording, "class": None, "reading": "no relation by the table"}
                )
                continue
            kind, bound = bound_for(cls, spec.family)
            value = measure(kind, bx[a], bx[b])
            limit = 0.01 if kind == "on" else bound
            arranged.append(
                {
                    "wording": wording,
                    "class": cls,
                    "kind": kind,
                    "measured": round(value, 3),
                    "bound": limit,
                    "passes": limit is None or value <= limit + 1e-9,
                }
            )
        out[scene_path] = {"own_relations": own, "arrangements": arranged}
    return out


def recovery(records: list[dict[str, Any]]) -> dict[str, Any]:
    cats = {f: catalogue(f) for f in FAMILIES}
    rows, by_kind = [], defaultdict(Counter)
    for r in records:
        assets = {o["id"]: o["asset"] for o in r.get("objects", [])}
        cat = cats[r["family"]]
        for rel in r.get("relations", []):
            a_asset, b_asset = assets.get(rel["a"]), assets.get(rel["b"])
            both_vehicles = a_asset in VEHICLES and b_asset in VEHICLES
            tabletop = is_tabletop_pair(cat, a_asset, b_asset)
            cls = classify(rel["anchor"], both_vehicles=both_vehicles, tabletop_prop=tabletop)
            if cls is None:
                blocked = [
                    p
                    for p in NOT_RELATIONS
                    if re.search(rf"\b{re.escape(p)}\b", rel["anchor"].lower())
                ]
                status = (
                    "refused: " + NOT_RELATIONS[max(blocked, key=len)]
                    if blocked
                    else "no table wording"
                )
                kind, bound = None, None
            else:
                kind, bound = bound_for(cls, r["family"])
                status = (
                    "recovered"
                    if kind == rel["kind"]
                    else f"kind differs ({kind} for {rel['kind']})"
                )
            ra = (rel.get("params") or {}).get("max_distance_m") or (rel.get("params") or {}).get(
                "max_angle_deg"
            )
            by_kind[rel["kind"]][status.split(":")[0].split(" (")[0]] += 1
            rows.append(
                {
                    "record": r["id"],
                    "family": r["family"],
                    "anchor": rel["anchor"],
                    "ra_kind": rel["kind"],
                    "class": cls,
                    "kind": kind,
                    "bound": bound,
                    "ra_bound": ra,
                    "status": status,
                }
            )
    total = len(rows)
    recovered = sum(1 for x in rows if x["status"] == "recovered")
    ra_vs = defaultdict(Counter)
    for x in rows:
        if x["status"] == "recovered" and x["bound"] is not None:
            ra_vs[f"{x['class']} {x['family']} (table {x['bound']})"][x["ra_bound"]] += 1
    return {
        "relations": total,
        "recovered": recovered,
        "share": round(recovered / total, 4) if total else None,
        "by_kind": {k: dict(v) for k, v in by_kind.items()},
        "ra_numbers_against_the_table": {k: dict(v) for k, v in sorted(ra_vs.items())},
        "rows": rows,
    }


def inventory(records: list[dict[str, Any]], prevalence: list[dict[str, Any]]) -> dict[str, Any]:
    phrases = {
        **{p: "table: " + c for p, c in WORDINGS.items()},
        **{p: "refused" for p in NOT_RELATIONS},
    }
    counts: dict[str, Counter[str]] = {"ra_46": Counter(), "prevalence_16": Counter()}
    for source, texts in (
        ("ra_46", [r["prompt"] for r in records]),
        ("prevalence_16", [p["prompt"] for p in prevalence]),
    ):
        for text in texts:
            low = text.lower()
            for p in phrases:
                n = len(re.findall(rf"\b{re.escape(p)}\b", low))
                if n:
                    counts[source][p] += n
    return {
        "note": "raw text counts (a wording may also describe the route, a goal or a wall: the compiler reads it in "
        "context; 'on' and 'with' count every use)",
        "phrases": {
            p: {"class": phrases[p], **{s: counts[s][p] for s in counts}} for p in sorted(phrases)
        },
    }


def main() -> int:
    constants = load_constants()
    nav = next(g for g in DYNAMIC if g.gate == "H.dyn_blocked_at_start").params
    cats_json = {
        f: json.loads((REPO / "catalogue" / f / "catalogue.json").read_text("utf-8"))
        for f in FAMILIES
    }
    robot_fp = {
        "jackal": (0.2078, 0.4569 / 2),
        "humanoid": (0.25, 0.3 / 2),
    }
    cat = catalogue("apartment_v1")
    for name, prefab in (("jackal", "jackal_ab_v1"), ("humanoid", "humanoid_kin_v1")):
        info = cat.robot_prefabs[prefab]
        robot_fp[name] = (info.half_width_m, info.length_m / 2)
    derived = derive(cats_json, nav, robot_fp, constants)
    table = {cls: dict(c.bound) if c.bound else None for cls, c in CONVENTIONS.items()}
    matches = all(table[cls] == derived["bounds"][cls] for cls in derived["bounds"]) and (
        derived["close_pass"] == CLOSE_PASS_M
    )
    leakage: list[dict[str, Any]] = []
    constants = list(
        {(c.name, c.value, c.unit): c for c in constants}.values()
    )  # one row per family
    for cls, conv in CONVENTIONS.items():
        for where, value in (conv.bound or {}).items():
            for c in hits(value, conv.unit, constants):
                leakage.append(
                    {
                        "class": cls,
                        "where": where,
                        "bound": value,
                        "constant": c.name,
                        "value": c.value,
                        "defect_value": c.is_defect_value,
                    }
                )
    for robot, value in CLOSE_PASS_M.items():
        for c in hits(value, "m", constants):
            leakage.append(
                {"class": "close_pass", "where": robot, "bound": value, "constant": c.name}
            )
    clearance = derived["clearance"]
    feasibility = {
        "robot_floor_m": round(max(clearance[r] - min(robot_fp[r]) for r in robot_fp), 4),
        "below_robot_floor": [
            f"{cls} {fam} {v}"
            for cls in ("adjacent", "near", "vehicles_side", "vehicles_nose_to_tail")
            for fam, v in (CONVENTIONS[cls].bound or {}).items()
            if v < derived["raw"][fam]["robot_adjacent"][0]
        ],
        "passage_m": {r: round(2 * clearance[r], 4) for r in clearance},
        "pairs_a_robot_could_pass_between": [
            f"{cls} {fam} {v}"
            for cls in ("adjacent", "near")
            for fam, v in (CONVENTIONS[cls].bound or {}).items()
            if v >= min(2 * c for c in clearance.values())
        ],
        "close_pass_window_m": {r: [clearance[r], CLOSE_PASS_M[r]] for r in clearance},
    }
    records = json.loads(RECORDS.read_text("utf-8"))["records"]
    prevalence = json.loads(PREVALENCE.read_text("utf-8"))["prompts"]
    report = {
        "status": STATUS,
        "derivation": {
            "raw": derived["raw"],
            "bounds": derived["bounds"],
            "table_matches": matches,
        },
        "close_pass_m": CLOSE_PASS_M,
        "leakage_hits": leakage,
        "feasibility": feasibility,
        "references": references(constants),
        "recovery": recovery(records),
        "inventory": inventory(records, prevalence),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    rec = report["recovery"]
    print(
        json.dumps(
            {
                "table_matches_derivation": matches,
                "recovered": f"{rec['recovered']}/{rec['relations']} ({rec['share']})",
                "by_kind": rec["by_kind"],
                "leakage_hits": len(leakage),
                "defect_value_hits": sum(1 for x in leakage if x.get("defect_value")),
                "out": str(OUT.relative_to(REPO)),
            }
        )
    )
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
