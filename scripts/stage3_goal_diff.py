"""Diff compiled GoalSpec v2 drafts (``scripts/stage3_compile_goals.py``): against hand-written GoalSpecs, and against
a Track R slot's defect (E2's diff, 05 §8.4).

``validate``: each compiled GoalSpec beside the hand-written one its prompt was written for, section by section (the
first read of the compiler's quality).  ``e2``: for each Track R slot, (1) whether the clean scene is a valid root
under the compiled GoalSpec (the shared validator with its pre-check, and the static OB-ROBOT and OB-LIGHT checks of
``verify_v2.obligations``), since a Track R task's clean control must satisfy its GoalSpec; and (2) every GoalSpec
element that touches the slot's defect, with whether it **pins** the control value (the control satisfies it and the
defect would not), which forces the task's lintability label to be re-derived before Prereg-1.  E2's side of the
firewall: its output never goes to RB.

    uv run --frozen python scripts/stage3_goal_diff.py validate --compiled var/goal-compile/v1 --pairs pairs.json --out diff
    uv run --frozen python scripts/stage3_goal_diff.py e2 --compiled var/goal-compile/r1 --slots defect_list.json --out e2
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec, ObLight
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.goal_compiler import root_problems


def _key_of_obligation(ob: dict[str, Any]) -> str:
    return f"{ob['id']}:{','.join(sorted(ob['subject_ids']))}"


def section_diff(compiled: dict[str, Any], reference: dict[str, Any]) -> dict[str, Any]:
    """What differs, section by section (ids and kinds; obligation parameters beside each other)."""
    out: dict[str, Any] = {}

    def ids(goal: dict[str, Any], key: str, fn: Any) -> set[str]:
        return {fn(x) for x in goal.get(key, [])}

    for key, fn in (
        ("hard_constraints", lambda h: f"{h['collection']}:{h['id']}"),
        ("relations", lambda r: f"{r['kind']}:{r['a']}:{r['b']}"),
        (
            "dynamic_requirements",
            lambda d: (
                f"{d['kind']}:{d.get('robot_id') or ','.join(d.get('light_ids') or d.get('subject_ids') or [])}"
            ),
        ),
    ):
        a, b = ids(compiled, key, fn), ids(reference, key, fn)
        if a != b:
            out[key] = {"only_compiled": sorted(a - b), "only_hand_written": sorted(b - a)}
    for key in ("protected_ids", "required_views"):
        a, b = set(compiled.get(key, [])), set(reference.get(key, []))
        if a != b:
            out[key] = {"only_compiled": sorted(a - b), "only_hand_written": sorted(b - a)}
    if compiled.get("protected_feature_ranges") != reference.get("protected_feature_ranges"):
        out["protected_feature_ranges"] = {
            "compiled": compiled.get("protected_feature_ranges"),
            "hand_written": reference.get("protected_feature_ranges"),
        }
    if compiled["test_profile"] != reference["test_profile"]:
        out["test_profile"] = {
            "compiled": compiled["test_profile"],
            "hand_written": reference["test_profile"],
        }
    oa = {_key_of_obligation(o): o for o in compiled["obligations"]}
    ob = {_key_of_obligation(o): o for o in reference["obligations"]}
    obs: dict[str, Any] = {}
    for k in sorted(set(oa) | set(ob)):
        if k not in oa or k not in ob or oa[k]["params"] != ob[k]["params"]:
            obs[k] = {
                "compiled": oa.get(k, {}).get("params"),
                "hand_written": ob.get(k, {}).get("params"),
            }
    if obs:
        out["obligations"] = obs
    return out


clean_scene_check = root_problems  # the acceptance check, shared with the package builder


def _entity_of(pointer: str) -> str | None:
    parts = pointer.split("/")
    for coll in ("objects", "robots", "openings", "features"):
        if coll in parts:
            i = parts.index(coll)
            if i + 1 < len(parts):
                return parts[i + 1]
    return None


def defect_touches(goal: GoalSpec, slot: dict[str, Any]) -> list[dict[str, Any]]:
    """Every GoalSpec element that touches the slot's defect, and whether it pins the control value."""
    pointer = slot["pointer"]
    entity = _entity_of(pointer)
    out: list[dict[str, Any]] = []
    if entity is not None and entity in goal.protected_ids:
        pins = pointer.endswith("/nav/role") and slot.get("defect_value") == "ignored"
        out.append(
            {
                "element": f"protected_ids: {entity}",
                "effect": "motion kind and physics role locked, navigation role may not become ignored",
                "pins_control": pins,
            }
        )
    if entity is not None and entity in goal.protected_feature_ranges:
        rng = goal.protected_feature_ranges[entity]
        ctl, dfc = slot.get("control_value"), slot.get("defect_value")
        holds = isinstance(ctl, (int, float)) and rng.min <= ctl <= rng.max
        breaks = isinstance(dfc, (int, float)) and not (rng.min <= dfc <= rng.max)
        out.append(
            {
                "element": f"protected_feature_ranges: {entity} [{rng.min}, {rng.max}]",
                "effect": "the feature's height or slope must stay in the range",
                "pins_control": bool(holds and breaks),
            }
        )
    for rel in goal.relations:
        if entity is not None and entity in (rel.a, rel.b, rel.c):
            out.append(
                {
                    "element": f"relation {rel.kind} {rel.a} {rel.b}",
                    "effect": json.dumps(rel.params.model_dump(exclude_none=True)),
                    "pins_control": None,  # judged by hand: a relation can bound a clearance or a pose
                }
            )
    if pointer.startswith("/lighting/sun"):
        for req in goal.dynamic_requirements:
            if req.kind == "light_fixed" and "sun" in req.light_ids:
                out.append(
                    {
                        "element": "dynamic_requirements: light_fixed sun",
                        "effect": "the sun must not move during the episode; attaching it to a moving body breaks this",
                        "pins_control": True,
                    }
                )
        for ob in goal.obligations:
            if isinstance(ob, ObLight) and "sun" in ob.subject_ids:
                out.append(
                    {
                        "element": "OB-LIGHT sun",
                        "effect": "the sun's pose at t = 0 is the GoalSpec's (attach_to is not part of it)",
                        "pins_control": False,
                    }
                )
    if "/max_speed_m_s" in pointer:
        for req in goal.dynamic_requirements:
            if req.kind == "arrival":
                out.append(
                    {
                        "element": f"dynamic_requirements: arrival within {req.within_s} s",
                        "effect": "bounds the trip's duration, not its speed from above",
                        "pins_control": False,
                    }
                )
    return out


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    v = sub.add_parser("validate")
    v.add_argument("--compiled", type=Path, required=True)
    v.add_argument("--pairs", type=Path, required=True, help="{label: hand-written goal.json path}")
    v.add_argument("--out", type=Path, required=True, help="a path stem: <out>.json and <out>.md")
    e = sub.add_parser("e2")
    e.add_argument("--compiled", type=Path, required=True)
    e.add_argument("--slots", type=Path, required=True, help="the E2 defect list")
    e.add_argument(
        "--scenes",
        type=Path,
        required=True,
        help="the clean prompts file (each slot's clean scene)",
    )
    e.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    root = repo_root()
    lines: list[str] = []
    result: dict[str, Any] = {}
    if args.mode == "validate":
        for label, hand in sorted(_load(args.pairs).items()):
            compiled_path = args.compiled / label / "goal.json"
            if not compiled_path.is_file():
                result[label] = {"error": "no compiled GoalSpec"}
                continue
            result[label] = section_diff(_load(compiled_path), _load(root / hand))
            lines.append(f"## {label} (against `{hand}`)\n")
            if not result[label]:
                lines.append("No difference.\n")
            for section, d in result[label].items():
                lines.append(f"- **{section}**: `{json.dumps(d, sort_keys=True)}`")
            lines.append("")
    else:
        slots = _load(args.slots)["slots"]
        scenes = _load(args.scenes)["slots"]
        for label, slot in sorted(slots.items()):
            compiled_path = args.compiled / label / "goal.json"
            if not compiled_path.is_file():
                result[label] = {"error": "no compiled GoalSpec"}
                continue
            goal = GoalSpec.model_validate(_load(compiled_path))
            scene_path = root / scenes[label]["clean_scene"]
            scene = SceneSpec.model_validate(_load(scene_path))
            cat_sha = scene.template_ref.catalogue_sha256
            catalogue = next(
                c
                for c in (
                    Catalogue.model_validate_json((root / p).read_bytes())
                    for p in (
                        "catalogue/apartment_v1/catalogue.json",
                        "fixtures/v2/catalogues/apartment_dev.json",
                    )
                )
                if c.sha256() == cat_sha
            )
            touches = defect_touches(goal, slot)
            result[label] = {
                "defect": slot["defect"],
                "clean_scene_problems": clean_scene_check(goal, scene, catalogue),
                "touches": touches,
                "pins_control": any(t["pins_control"] for t in touches),
                "needs_hand_judgment": [t["element"] for t in touches if t["pins_control"] is None],
            }
            r = result[label]
            lines.append(f"## {label}: {slot['defect']} ({slot['pointer']})\n")
            lines.append(
                "- clean scene under the GoalSpec: "
                + (
                    "valid"
                    if not r["clean_scene_problems"]
                    else f"**not valid**: {r['clean_scene_problems']}"
                )
            )
            lines.append(f"- pins the control value: **{'yes' if r['pins_control'] else 'no'}**")
            for t in touches:
                lines.append(f"  - {t['element']}: {t['effect']} (pins: {t['pins_control']})")
            lines.append("")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    args.out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {k: (v if isinstance(v, dict) and "error" in v else len(v)) for k, v in result.items()}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
