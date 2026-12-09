"""Offline calibration of the required-view rule on existing label masks (lane B, 23 Oct 2026; operator bundle item 5).

Reads every capture that has label masks under the given roots, pairs it with its GoalSpec, and measures each
canonical frame the way ``verify_v2.capture_frames`` does: the aimed-at region's pixels and what the mask shows there,
the robot's pixels in the frame, and the EXR's median luminance over the region's floor pixels. No Unity, no model
calls; the bundles are only read.

Where the GoalSpec comes from:

* a validation run (``var/unity-v2/<round>/<run_id>/seed_<n>/first_in_session/capture``): the run's ``goal`` in
  ``scripts/stage3_apartment_validation.py``'s ``plan()`` for its family, read from the run worktree given by
  ``--fixtures`` (the commit the run was made at, or a later one with the same goals);
* a campaign candidate (``.../candidates/<id>/{job,replays/seed_<n>}/first_in_session/capture``): the candidate's own
  ``goal.json``.

    uv run --frozen python scripts/required_view_calibration.py --fixtures ~/Dev/projects/SceneLab-runs/reval-run \\
        --out artifacts/required-view-calibration-r1 ROOT [ROOT ...]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.verify_v2.capture_frames import (
    SEEN_LABELS,
    _polygon_mask,
    _project,
    aimed_region,
    canonical_frames,
    index_problems,
    load_index,
    luminance,
    read_exr,
    read_mask,
    required_views_verdict,
)

ROUNDS = {
    "apt-val-r3": ("apartment_v1", "r3"),
    "apt-val-r4": ("apartment_v1", "r4"),
    "yard-val-r2": ("street_yard_v1", "r2"),
    "yard-val-r3": ("street_yard_v1", "r3"),
    "yard-val-r4": ("street_yard_v1", "r4"),
    # after DEC-49/50, DEC-54 and DEC-57 (lane B's confirmation batches)
    "apt-val-dec49": ("apartment_v1", "dec49"),
    "yard-val-dec49": ("street_yard_v1", "dec49"),
    "apt-val-dec54": ("apartment_v1", "dec54"),
    "apt-val-dec57": ("apartment_v1", "dec57"),
    "yard-val-dec57": ("street_yard_v1", "dec57"),
}


def _validation_module(fixtures: Path) -> Any:
    spec = importlib.util.spec_from_file_location(
        "stage3_apartment_validation", fixtures / "scripts" / "stage3_apartment_validation.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validation_plans(fixtures: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """family -> run_id -> the plan entry (spec, goal, role, task, defect)."""
    module = _validation_module(fixtures)
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for family in ("apartment_v1", "street_yard_v1"):
        module.use_family(family)
        out[family] = {e["run_id"]: e for e in module.plan(fixtures)}
    return out


def captures(roots: list[Path]) -> Iterator[Path]:
    for root in roots:
        for frames in sorted(root.rglob("capture/frames.json")):
            yield frames.parent


def identify(
    capture: Path, plans: dict[str, dict[str, dict[str, Any]]], fixtures: Path
) -> dict[str, Any] | None:
    """Where the capture comes from and its GoalSpec path, or None if it cannot be paired."""
    parts = capture.parts
    if "unity-v2" in parts:
        i = parts.index("unity-v2")
        if i + 3 < len(parts) and parts[i + 1] in ROUNDS and parts[i + 3].startswith("seed_"):
            family, rnd = ROUNDS[parts[i + 1]]
            run_id = parts[i + 2]
            entry = plans[family].get(run_id)
            if entry is None:
                return None
            return {
                "source": "validation",
                "family": family,
                "round": rnd,
                "run_id": run_id,
                "role": entry["role"],
                "task_id": entry.get("task_id"),
                "defect_id": entry.get("defect_id"),
                "seed": int(parts[i + 3].removeprefix("seed_")),
                "goal_path": str(fixtures / entry["goal"]),
            }
    for up in capture.parents:
        if (up / "goal.json").is_file() and up.parent.name == "candidates":
            rel = capture.relative_to(up)
            seed = next((p for p in rel.parts if p.startswith("seed_")), None)
            return {
                "source": "candidate",
                "family": None,
                "round": up.parents[1].name,
                "run_id": up.name,
                "role": "candidate_replay" if seed else "candidate_job",
                "task_id": None,
                "defect_id": None,
                "seed": int(seed.removeprefix("seed_")) if seed else None,
                "goal_path": str(up / "goal.json"),
            }
    return None


def measure(capture: Path, goal: GoalSpec) -> list[dict[str, Any]]:
    """Every canonical frame (required view or not): the aimed-at region's measures, the robot, the exposure."""
    index = load_index(capture)
    if index_problems(index):
        return []
    out: list[dict[str, Any]] = []
    for f in canonical_frames(capture, index):
        if f.mask is None or not f.mask.is_file():
            continue
        mask = read_mask(f.mask)
        robot = mask == MASK_LABELS["robot"]
        border = np.zeros_like(robot)
        border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
        row: dict[str, Any] = {
            "camera": f.camera,
            "t": f.t,
            "required": f.camera in goal.required_views,
            "robot_px": int(robot.sum()),
            "robot_touches_border": bool((robot & border).any()),
            "mover_px": int((mask == MASK_LABELS["mover"]).sum()),
            "other_px": int((mask == MASK_LABELS["other"]).sum()),
            "exposure_ev": f.exposure_ev,
        }
        region = aimed_region(f, goal)
        if region is not None:
            name, corners = region
            inside = _polygon_mask(_project(corners, f), f.width, f.height)
            n = int(inside.sum())
            row["region"] = name
            row["region_px"] = n
            if n:
                for key, labels in (
                    ("seen_share", SEEN_LABELS),
                    ("wall_share", ("wall",)),
                    ("object_share", ("object",)),
                    ("none_share", ("none",)),
                ):
                    hit = np.isin(mask, [MASK_LABELS[k] for k in labels]) & inside
                    row[key] = round(int(hit.sum()) / n, 6)
                row["robot_in_region_px"] = int((robot & inside).sum())
                floor = (mask == MASK_LABELS["floor"]) & inside
                surface = np.isin(mask, [MASK_LABELS["floor"], MASK_LABELS["feature"]]) & inside
                if f.exr is not None and f.exr.is_file() and surface.any():
                    lum = luminance(read_exr(f.exr))
                    if floor.any():
                        row["floor_median_luminance"] = round(float(np.median(lum[floor])), 6)
                    row["surface_median_luminance"] = round(float(np.median(lum[surface])), 6)
        out.append(row)
    return out


CLEAN = ("reference", "variant_reference", "control")


def _q(values: list[float]) -> dict[str, Any]:
    v = sorted(values)
    if not v:
        return {"n": 0}
    return {"n": len(v), "min": v[0], "median": v[len(v) // 2], "max": v[-1]}


def summarise(rows: list[dict[str, Any]], verdicts: list[dict[str, Any]]) -> dict[str, Any]:
    """Distributions per family x camera x time (validation runs, clean roles and all; candidates), the proposed
    rule's verdict per capture, and the exposure statistic's spread against CAL4's offset."""
    out: dict[str, Any] = {"distributions": {}, "rule": {}, "exposure": {}}
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        fam = r["family"] or "candidate"
        for scope in ("all", "clean") if r["source"] == "validation" else ("all",):
            if scope == "clean" and r["role"] not in CLEAN:
                continue
            groups.setdefault(f"{fam}|{scope}|{r['camera']}|t{r['t']:g}", []).append(r)
    for key, sel in sorted(groups.items()):
        out["distributions"][key] = {
            m: _q([r[m] for r in sel if r.get(m) is not None])
            for m in ("seen_share", "wall_share", "object_share", "region_px", "robot_px")
        } | {"robot_px_zero": sum(1 for r in sel if r["robot_px"] == 0)}
    by_role: dict[str, dict[str, int]] = {}
    failures = []
    for v in verdicts:
        k = f"{v['family'] or 'candidate'}|{v['role']}"
        by_role.setdefault(k, {"passed": 0, "failed": 0})[
            "passed" if v["passed"] else "failed"
        ] += 1
        if not v["passed"]:
            failures.append(
                {x: v[x] for x in ("round", "run_id", "role", "seed", "reasons", "capture")}
            )
    out["rule"] = {"by_role": by_role, "failures": failures}
    for fam in sorted({r["family"] for r in rows if r["family"]}):
        for cam in sorted({r["camera"] for r in rows if r["family"] == fam}):
            for t in (0.0, 10.0, 20.0):
                sel = [
                    r
                    for r in rows
                    if r["family"] == fam
                    and r["camera"] == cam
                    and r["t"] == t
                    and r.get("surface_median_luminance")
                ]
                ctl = [r["surface_median_luminance"] for r in sel if r["defect_id"] != "CAL4"]
                cal = [r["surface_median_luminance"] for r in sel if r["defect_id"] == "CAL4"]
                if not ctl:
                    continue
                med = sorted(ctl)[len(ctl) // 2]
                entry: dict[str, Any] = {
                    "controls_n": len(ctl),
                    "controls_median": med,
                    "controls_ev": [
                        round(float(np.log2(min(ctl) / med)), 3),
                        round(float(np.log2(max(ctl) / med)), 3),
                    ],
                }
                if cal:
                    entry["cal4_n"] = len(cal)
                    entry["cal4_ev"] = [
                        round(float(np.log2(min(cal) / med)), 3),
                        round(float(np.log2(max(cal) / med)), 3),
                    ]
                out["exposure"][f"{fam}|{cam}|t{t:g}"] = entry
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    plans = validation_plans(args.fixtures)
    rows: list[dict[str, Any]] = []
    verdicts: list[dict[str, Any]] = []
    unpaired: list[str] = []
    for capture in captures(args.roots):
        if index_problems(load_index(capture)):
            continue  # a capture before the label masks
        who = identify(capture, plans, args.fixtures)
        if who is None:
            unpaired.append(str(capture))
            continue
        goal = GoalSpec.model_validate_json(Path(who["goal_path"]).read_bytes())
        who = {**who, "goal_path": who["goal_path"].replace(str(Path.home()), "~")}
        where = str(capture).replace(str(Path.home()), "~")
        for frame in measure(capture, goal):
            rows.append({**who, "capture": where, **frame})
        verdict = required_views_verdict(capture, goal)
        verdicts.append(
            {**who, "capture": where, "passed": verdict["passed"], "reasons": verdict["reasons"]}
        )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "frames.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )
    (args.out / "unpaired.txt").write_text(
        "".join(u.replace(str(Path.home()), "~") + "\n" for u in unpaired), encoding="utf-8"
    )
    (args.out / "summary.json").write_text(
        json.dumps(summarise(rows, verdicts), indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"{len(rows)} frames from {len({r['capture'] for r in rows})} captures; {len(unpaired)} unpaired",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
