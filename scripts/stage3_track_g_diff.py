"""Diff Track G GoalSpec drafts compiled from the prompt text alone against RA's template records (05 §8.2; S3-B39).

The second read of the v2 goal compiler's quality (the first: ``stage3_goal_diff.py validate``).  RA writes each
Track G prompt from a template and records every element it put in, anchored to a phrase of the prompt
(``docs/stage3/tasks/track_g_template_records.json``); the compiler never sees those records.  Without a scene the
compiler chooses its own ids, so the diff matches by content:

* **objects** by catalogue asset (a compiled object whose ``asset_ids`` hold the record's asset; one to one, the
  single-asset matches first);
* **relations**, **movers** (OB-MOVE subjects) and **close passes** (OB-PROX subjects at a distance above 0) through
  that object match;
* **features** (a ramp or curb: an OB-PROX subject at distance 0) by kind, the word in the compiled id;
* **lights** (OB-LIGHT subjects): the sun by its id, the other lights by id, then by count;
* the **shadow** (OB-SHADOW on the robot) and the **robot** (prefab, payload, test profile).

Each record element the compiled GoalSpec lacks is **missing**, each compiled element no record element matches is
**extra**; a matched element whose parameters differ (a relation's bound, the shadow's camera, OB-PROX's
``min_count``) is listed beside them, as is the sun's pose against the record's (azimuth and elevation, degrees).
Rooms, zones, views and the dynamic requirements are not in the records, so they are not compared.

    uv run --frozen python scripts/stage3_track_g_diff.py --records track_g_template_records.json \\
        --compiled var/goal-compile/track-g-r1 --out docs/stage3/<draft>/diff
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from scenelab.contracts.v2 import relation_conventions as rc
from scenelab.contracts.v2.common import SUN
from scenelab.contracts.v2.goal import GoalSpec, ObLight, ObMove, ObProx, ObShadow

CATEGORIES = (
    "objects",
    "relations",
    "movers",
    "close_pass",
    "features",
    "lights",
    "shadow",
    "robot",
)
SYMMETRIC = frozenset({"near"})
FEATURE_WORDS = {"threshold": ("thr",)}  # the apartment's thresholds are thr_<room>


def _object_match(record: dict[str, Any], goal: GoalSpec) -> dict[str, str]:
    """RA's object id -> the compiled object id, one to one by catalogue asset."""
    compiled = [
        (h.id, list(h.asset_ids)) for h in goal.hard_constraints if h.collection == "objects"
    ]
    taken: set[str] = set()
    out: dict[str, str] = {}
    # a door leaf, gate or building the compiler required as an opening or with any asset is matched by name below
    compiled += [
        (h.id, list(h.asset_ids))
        for h in goal.hard_constraints
        if h.collection in ("openings", "zones") and h.id not in {c for c, _ in compiled}
    ]
    for single in (True, False):
        for obj in record["objects"]:
            if obj["id"] in out:
                continue
            for cid, assets in compiled:
                if cid in taken or obj["asset"] not in assets:
                    continue
                if single and len(assets) != 1:
                    continue
                out[obj["id"]] = cid
                taken.add(cid)
                break
    # then by name: an unmatched record object and an unmatched compiled id that share a word of the record's id or
    # anchor (``study_door_01`` / "study door" and ``study_door``), the compiled id's words all in it
    for obj in record["objects"]:
        if obj["id"] in out:
            continue
        words = set(_tokens(obj["id"])) | set(_tokens(obj.get("anchor", "")))
        for cid, assets in compiled:
            if cid in taken or (assets and obj["asset"] not in assets):
                continue
            ctoks = set(_tokens(cid))
            if ctoks and ctoks <= words:
                out[obj["id"]] = cid
                taken.add(cid)
                break
    return out


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z]+", text.lower()) if t and not t.isdigit() and len(t) > 1]


def _robot_id(goal: GoalSpec) -> str:
    return goal.robot_obligation().subject_ids[0]


def diff_one(record: dict[str, Any], goal: GoalSpec) -> dict[str, Any]:
    missing: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    extra: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    params: list[str] = []
    counts: Counter[str] = Counter()
    ccounts: Counter[str] = Counter()
    omap = _object_match(record, goal)
    inv = {v: k for k, v in omap.items()}
    rid_rec, rid = record["robot_id"], _robot_id(goal)

    # a record feature (a ramp or curb) maps to the compiled feature of its kind; the robot to the compiled robot
    compiled_features = [h.id for h in goal.hard_constraints if h.collection == "features"]
    fmap: dict[str, str] = {}
    for f in record["features"]:
        words = (f["kind"], *FEATURE_WORDS.get(f["kind"], ()))
        hit = next(
            (c for c in compiled_features if c not in fmap.values() and any(w in c for w in words)),
            None,
        )
        if hit is not None:
            fmap[f["id"]] = hit

    def m(x: str | None) -> str | None:
        if x is None:
            return None
        if x == rid_rec:
            return rid
        return omap.get(x) or fmap.get(x) or f"?{x}"

    # objects
    compiled_objects = [h.id for h in goal.hard_constraints if h.collection == "objects"]
    counts["objects"] = len(record["objects"])
    ccounts["objects"] = len(compiled_objects)
    missing["objects"] = [
        f"{o['id']} ({o['asset']})" for o in record["objects"] if o["id"] not in omap
    ]
    extra["objects"] = [
        f"{c} ({','.join(next(h.asset_ids for h in goal.hard_constraints if h.id == c)) or 'any'})"
        for c in compiled_objects
        if c not in inv
    ]

    # relations
    def rkey(kind: str, a: str | None, b: str | None, c: str | None) -> tuple[str, ...]:
        if kind in SYMMETRIC:
            return (kind, *sorted([a or "", b or ""]))
        return (kind, a or "", b or "", c or "")

    crel = {rkey(r.kind, r.a, r.b, r.c): r for r in goal.relations}
    # a record relation whose wording the relation convention table never compiles (a row, a pair, opposite, a
    # wall ...) is the table's choice, not the compiler's miss: listed apart, not counted
    excluded = [r for r in record["relations"] if rc.classify(r.get("anchor", "")) is None]
    kept = [r for r in record["relations"] if r not in excluded]
    counts["relations"], ccounts["relations"] = len(kept), len(goal.relations)
    seen: set[tuple[str, ...]] = set()
    for r in kept:
        key = rkey(r["kind"], m(r["a"]), m(r["b"]), m(r.get("c")))
        if key in crel:
            seen.add(key)
            got = crel[key].params.model_dump(exclude_none=True)
            want = {k: v for k, v in r["params"].items() if v is not None}
            if got != want:
                params.append(
                    f"relation {r['kind']} {r['a']} {r['b']}: record {want}, compiled {got}"
                )
        else:
            missing["relations"].append(f"{r['kind']} {r['a']} {r['b']} ({r['anchor']!r})")
    for key, r in crel.items():
        if key not in seen:
            extra["relations"].append(f"{r.kind} {r.a} {r.b}")
    # movers
    moved = {s for o in goal.obligations if isinstance(o, ObMove) for s in o.subject_ids}
    counts["movers"], ccounts["movers"] = len(record["movers"]), len(moved)
    rec_movers = {m(x["id"]) for x in record["movers"]}
    missing["movers"] = [x["id"] for x in record["movers"] if m(x["id"]) not in moved]
    extra["movers"] = sorted(moved - rec_movers)
    # close passes and features
    prox = [o for o in goal.obligations if isinstance(o, ObProx)]
    passes = {s for o in prox if o.params.max_distance_m > 0 for s in o.subject_ids}
    crossed = {s for o in prox if o.params.max_distance_m == 0 for s in o.subject_ids}
    rp = record.get("route_proximity") or {}
    rec_pass = list(rp.get("subjects", []))
    counts["close_pass"], ccounts["close_pass"] = len(rec_pass), len(passes)
    missing["close_pass"] = [s for s in rec_pass if m(s) not in passes]
    extra["close_pass"] = sorted(passes - {m(s) for s in rec_pass})
    if rec_pass:
        holding = [
            o
            for o in prox
            if o.params.max_distance_m > 0 and {m(s) for s in rec_pass} & set(o.subject_ids)
        ]
        mins = sorted({o.params.min_count for o in holding})
        if holding and mins != [rp.get("min_count")]:
            params.append(f"close pass min_count: record {rp.get('min_count')}, compiled {mins}")
    counts["features"], ccounts["features"] = len(record["features"]), len(crossed)
    left = set(crossed)
    for f in record["features"]:
        words = (f["kind"], *FEATURE_WORDS.get(f["kind"], ()))
        hit = next((c for c in sorted(left) if any(w in c for w in words)), None)
        if hit is None and left and len(left) >= len(record["features"]):
            hit = sorted(left)[0]
        if hit is None:
            missing["features"].append(f"{f['id']} ({f['kind']})")
        else:
            left.discard(hit)
    extra["features"] = sorted(left)
    # lights
    lit = [s for o in goal.obligations if isinstance(o, ObLight) for s in o.subject_ids]
    counts["lights"], ccounts["lights"] = len(record["lights"]), len(lit)
    left_lights = [s for s in lit]
    unmatched = []
    for light in record["lights"]:
        if light["id"] in left_lights:
            left_lights.remove(light["id"])
        else:
            unmatched.append(light)
    for light in unmatched:
        other = next((s for s in left_lights if s != SUN), None) if light["id"] != SUN else None
        if other is None:
            missing["lights"].append(f"{light['id']} ({light['type']})")
        else:
            left_lights.remove(other)
    extra["lights"] = left_lights
    sun_rec = next((x for x in record["lights"] if x["id"] == SUN), None)
    sun_goal = next(
        (o.params.sun for o in goal.obligations if isinstance(o, ObLight) and o.params.sun), None
    )
    sun_pose = None
    if sun_rec and sun_goal:
        daz = abs((sun_goal.azimuth_deg - sun_rec["azimuth_deg"] + 180) % 360 - 180)
        sun_pose = {
            "record": [sun_rec["azimuth_deg"], sun_rec["elevation_deg"]],
            "compiled": [sun_goal.azimuth_deg, sun_goal.elevation_deg],
            "azimuth_diff_deg": round(daz, 1),
            "elevation_diff_deg": round(abs(sun_goal.elevation_deg - sun_rec["elevation_deg"]), 1),
        }
    # shadow
    shadows = [o for o in goal.obligations if isinstance(o, ObShadow)]
    rec_shadow = record.get("shadow")
    counts["shadow"], ccounts["shadow"] = int(bool(rec_shadow)), len(shadows)
    if rec_shadow and not shadows:
        missing["shadow"].append(f"OB-SHADOW {rec_shadow['subject']} in {rec_shadow['camera']}")
    elif shadows and not rec_shadow:
        extra["shadow"] = [
            f"OB-SHADOW {','.join(o.subject_ids)} in {o.params.camera}" for o in shadows
        ]
    elif rec_shadow and shadows:
        cams = sorted({o.params.camera for o in shadows})
        if cams != [rec_shadow["camera"]]:
            params.append(f"shadow camera: record {rec_shadow['camera']}, compiled {cams}")
        if not any(rid in o.subject_ids for o in shadows):
            params.append("shadow: the robot is not an OB-SHADOW subject")
        if len(shadows) > 1:
            extra["shadow"] = [f"{len(shadows) - 1} more OB-SHADOW"]
    # robot
    robot = goal.robot_obligation().params
    counts["robot"] = ccounts["robot"] = 3
    robot_fields: tuple[tuple[str, Any, Any], ...] = (
        ("prefab", record["robot_prefab"], robot.prefab_id),
        ("payload_required", record["motion_task"]["payload_required"], robot.payload_required),
        ("test_profile", record["test_profile"], goal.test_profile),
    )
    for name, want_v, got_v in robot_fields:
        if want_v != got_v:
            missing["robot"].append(f"{name}: record {want_v}, compiled {got_v}")
    return {
        "family": record["family"],
        "set": record["set"],
        "record_elements": dict(counts),
        "compiled_elements": dict(ccounts),
        "missing": {k: v for k, v in missing.items() if v},
        "extra": {k: v for k, v in extra.items() if v},
        "param_differences": params,
        "sun_pose": sun_pose,
        "object_match": omap,
        "relations_excluded_by_table": [
            f"{r['kind']} {r['a']} {r['b']} ({r.get('anchor')!r})" for r in excluded
        ],
    }


def summarise(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rec: Counter[str] = Counter()
    comp: Counter[str] = Counter()
    miss: Counter[str] = Counter()
    ext: Counter[str] = Counter()
    for r in results.values():
        if "error" in r:
            continue
        rec.update(r["record_elements"])
        comp.update(r["compiled_elements"])
        miss.update({k: len(v) for k, v in r["missing"].items()})
        ext.update({k: len(v) for k, v in r["extra"].items()})
    per = {
        c: {
            "record": rec[c],
            "missing": miss[c],
            "compiled": comp[c],
            "extra": ext[c],
            "missing_rate": round(miss[c] / rec[c], 3) if rec[c] else None,
            "extra_rate": round(ext[c] / comp[c], 3) if comp[c] else None,
        }
        for c in CATEGORIES
    }
    tr, tc = sum(rec.values()), sum(comp.values())
    sun = [r["sun_pose"] for r in results.values() if r.get("sun_pose")]
    return {
        "prompts": len(results),
        "compiled": sum(1 for r in results.values() if "error" not in r),
        "record_elements": tr,
        "missing": sum(miss.values()),
        "missing_rate": round(sum(miss.values()) / tr, 3) if tr else None,
        "compiled_elements": tc,
        "extra": sum(ext.values()),
        "extra_rate": round(sum(ext.values()) / tc, 3) if tc else None,
        "prompts_with_no_missing": sum(
            1 for r in results.values() if "error" not in r and not r["missing"]
        ),
        "prompts_with_no_extra": sum(
            1 for r in results.values() if "error" not in r and not r["extra"]
        ),
        "relations_excluded_by_table": sum(
            len(r.get("relations_excluded_by_table", []))
            for r in results.values()
            if "error" not in r
        ),
        "per_category": per,
        "sun_azimuth_diff_deg_median": sorted(s["azimuth_diff_deg"] for s in sun)[len(sun) // 2]
        if sun
        else None,
        "sun_within_15_deg": sum(
            1 for s in sun if s["azimuth_diff_deg"] <= 15 and s["elevation_diff_deg"] <= 15
        ),
        "sun_compared": len(sun),
    }


def _markdown(summary: dict[str, Any], results: dict[str, dict[str, Any]]) -> str:
    lines = [
        "# Track G: compiled GoalSpecs against RA's template records (DRAFT)",
        "",
        f"{summary['compiled']} of {summary['prompts']} prompts compiled. Record elements {summary['record_elements']}, "
        f"missing {summary['missing']} (rate {summary['missing_rate']}); compiled elements {summary['compiled_elements']}, "
        f"extra {summary['extra']} (rate {summary['extra_rate']}). Prompts with nothing missing: "
        f"{summary['prompts_with_no_missing']}; with nothing extra: {summary['prompts_with_no_extra']}.",
        "",
        "| Category | Record | Missing | Missing rate | Compiled | Extra | Extra rate |",
        "|---|---|---|---|---|---|---|",
    ]
    for c, v in summary["per_category"].items():
        lines.append(
            f"| {c} | {v['record']} | {v['missing']} | {v['missing_rate']} | {v['compiled']} | {v['extra']} | {v['extra_rate']} |"
        )
    lines += [
        "",
        f"Record relations whose wording the relation convention table never compiles (rows, pairs, opposite, walls...), "
        f"not counted above: {summary['relations_excluded_by_table']}.",
        "",
        f"Sun pose: {summary['sun_compared']} compared, {summary['sun_within_15_deg']} within 15 degrees in both azimuth "
        f"and elevation, median azimuth difference {summary['sun_azimuth_diff_deg_median']} degrees.",
        "",
    ]
    for label, r in sorted(results.items()):
        lines.append(f"## {label}")
        lines.append("")
        if "error" in r:
            lines.append(f"- **not compiled**: {r['error']}")
            lines.append("")
            continue
        for key in ("missing", "extra"):
            for cat, items in r[key].items():
                lines.append(f"- **{key} {cat}**: {'; '.join(items)}")
        for p in r["param_differences"]:
            lines.append(f"- parameter: {p}")
        if r["sun_pose"]:
            s = r["sun_pose"]
            lines.append(
                f"- sun: record {s['record']}, compiled {s['compiled']} (azimuth off {s['azimuth_diff_deg']}, "
                f"elevation off {s['elevation_diff_deg']})"
            )
        if not r["missing"] and not r["extra"] and not r["param_differences"]:
            lines.append("- no difference")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--compiled", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, required=True, help="a path stem: <out>.json and <out>.md"
    )
    args = parser.parse_args(argv)
    records = json.loads(args.records.read_text(encoding="utf-8"))["records"]
    results: dict[str, dict[str, Any]] = {}
    for rec in records:
        path = args.compiled / rec["id"] / "goal.json"
        if not path.is_file():
            results[rec["id"]] = {"error": "no compiled GoalSpec"}
            continue
        results[rec["id"]] = diff_one(rec, GoalSpec.model_validate_json(path.read_bytes()))
    summary = summarise(results)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(
        json.dumps({"summary": summary, "prompts": results}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.out.with_suffix(".md").write_text(_markdown(summary, results), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_category"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
