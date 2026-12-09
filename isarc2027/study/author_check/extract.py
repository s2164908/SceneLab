"""The spec facts the author-check pages draw, read once from the sampled runs' directories (read-only).

``census.json`` has the values the rules read (vehicle start x / z / yaw, table and deck top heights, hazards, robot
keys) but not the footprints a top-down sketch needs.  This module reads, for the sampled runs only, the spec exactly
as ``analysis.census`` chose it (RULES.md section 1: the last planner reply when it is one JSON object, else
``evidence/execution-0/job.json`` through ``eval_v4.evidence.read_job``) and keeps what the pages show: every spec
body's footprint, start position, yaw, top / bottom height and first collider; the hazards; the actors; the
``base_scene.robots`` keys and prefabs; ``base_scene.family``.  It also keeps what the run's first execution built
(``built``: from ``evidence/execution-0/build_manifest.json``, the body ids and the vehicles' collider sizes; why
nothing was built when nothing was), because two spec fields the pages used to show are not read when the scene is
built (RULES.md amendment A6): ``base_scene.robots`` (the reference scene every spec carries) and a car's
``colliders[0].size_m`` (the car is built with a fixed collider).  The files opened per run are
``evidence/pipeline/io.jsonl``, ``evidence/execution-0/build_manifest.json`` and ``build_receipt.json`` when present,
and, when the census spec source is ``job_json``, ``evidence/execution-0/job.json``;
the run directory is found from the batch, segment and run id as ``analysis/export_census.py`` finds it (no tree is
walked).  Every value the census also has is checked against the census row, so the pages and the rules see the
same spec.

The output, ``study/author_check/scene_facts.json``, is keyed by ``<batch>/<run_id>`` and stays in the repository;
it is not part of the pack.  It holds no machine path.

    uv run python -m study.author_check.extract [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from analysis import census as C
from analysis.export_census import ROOTS_DEFAULT, check_clean
from eval_v4.evidence import read_job
from eval_v4.scene_facts import spec_facts
from eval_v4.scene_physics import robot_ids
from study.author_check import sample as S

OUTPUT: Final = "study/author_check/scene_facts.json"
SCHEMA: Final = "isarc27-author-check-scene-facts/v1"


class ExtractError(RuntimeError):
    pass


def run_directory(row: Mapping, roots: Mapping[str, Path] = ROOTS_DEFAULT) -> Path:
    """The run directory of a census row, as ``analysis.export_census`` builds it."""
    batch, seg, run_id = row["batch"], row["segment"], row["run_id"]
    if batch == "original":
        return roots["original_stage31" if seg == "stage31" else "original_site"] / run_id
    if batch == "wp17_s58":
        return roots["wp17_s58"] / "raw/runs" / run_id
    if batch in ("wp7_locked", "wp6", "wp17_s2"):
        return roots[batch] / seg / "raw/runs" / run_id
    raise ExtractError(f"unknown batch {batch!r}")


def _num(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value) else None


def _first_collider(body: Mapping) -> dict | None:
    for collider in body.get("colliders") or ():
        if isinstance(collider, Mapping) and not collider.get("is_trigger"):
            size = collider.get("size_m")
            return {"kind": collider.get("kind"),
                    "size_m": [_num(v) for v in size] if isinstance(size, list) else None}
    return None


def _xz(pos) -> list | None:
    if not isinstance(pos, Mapping):
        return None
    x, z = _num(pos.get("x")), _num(pos.get("z"))
    return None if x is None or z is None else [x, z]


def spec_of(row: Mapping, directory: Path):
    """(Spec, Facts) of a run, chosen as ``analysis.census.classify_run`` chooses it."""
    io_path = directory / "evidence/pipeline/io.jsonl"
    io_lines = C.parse_jsonl(io_path.read_text(encoding="utf-8")) if io_path.is_file() else []
    entry = C.planner_entry(io_lines)
    record = {"task_id": row["task_id"], "capability": row["capability"], "seed": row["seed"]}
    job = None
    if entry is None or C.single_object(entry.get("output")) is None:
        job, _ = read_job(directory / "evidence/execution-0")
    spec = C.choose_spec(record, entry, job)
    if spec.source != row["spec_source"]:
        raise ExtractError(f"{row['batch']}/{row['run_id']}: spec source {spec.source}, census {row['spec_source']}")
    return spec, spec_facts(spec.job)


def built_of(directory: Path, vehicle_ids) -> dict:
    """What execution 0 built, from its ``build_manifest.json`` (RULES.md amendment A6).

    ``reason`` is None when bodies were built, else ``no_execution`` (no ``evidence/execution-0``),
    ``no_build_manifest`` or ``no_bodies`` (the manifest lists none; ``error`` then has the build receipt's error).
    ``vehicle_colliders`` maps each built car actor to its collider size [x, y, z] in metres, to 3 decimals."""
    execution = directory / "evidence/execution-0"
    out = {"reason": None, "error": None, "body_ids": [], "vehicle_colliders": {}}
    if not execution.is_dir():
        return {**out, "reason": "no_execution"}
    manifest_path = execution / "build_manifest.json"
    if not manifest_path.is_file():
        return {**out, "reason": "no_build_manifest"}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    bodies = [b for b in manifest.get("bodies") or () if isinstance(b, Mapping) and isinstance(b.get("id"), str)]
    if not bodies:
        receipt_path = execution / "build_receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
        error = receipt.get("error") if isinstance(receipt, Mapping) else None
        return {**out, "reason": "no_bodies", "error": error if isinstance(error, str) else None}
    out["body_ids"] = sorted({b["id"] for b in bodies})
    for b in bodies:
        size = b.get("collider_size_m")
        if b["id"] in vehicle_ids and isinstance(size, list) and all(_num(v) is not None for v in size):
            out["vehicle_colliders"][b["id"]] = [round(float(v), 3) for v in size]
    return out


def facts_of(row: Mapping, spec, facts, built: Mapping | None = None) -> dict:
    scene = spec.scene
    raw_bodies = {b["body_id"]: b for b in scene.get("bodies") or ()
                  if isinstance(b, Mapping) and isinstance(b.get("body_id"), str)}
    bodies = []
    for b in facts.bodies:
        bodies.append({"id": b.id, "cls": b.cls, "start_xz": list(b.start_xz) if b.start_xz else None,
                       "yaw_deg": b.yaw_deg, "top_y": b.top_y, "bottom_y": b.bottom_y,
                       "footprint": [list(p) for p in b.footprint],
                       "collider": _first_collider(raw_bodies.get(b.id, {}))})
    vehicles = [{"actor_id": v["actor_id"], "x": v["x"], "z": v.get("z"), "yaw_deg": v.get("yaw_deg"),
                 "body": v["body"]} for v in C.vehicle_values(scene, facts)]
    table, _ = C.top_height(facts, C.TABLE_ID)
    deck, _, deck_info = C.deck_top_height(facts)
    base = scene.get("base_scene") if isinstance(scene.get("base_scene"), Mapping) else {}
    robots = []
    for key, robot in sorted((base.get("robots") or {}).items()) if isinstance(base.get("robots"), Mapping) else ():
        robot = robot if isinstance(robot, Mapping) else {}
        spawn = robot.get("spawn") if isinstance(robot.get("spawn"), Mapping) else {}
        pos = spawn.get("position") if isinstance(spawn.get("position"), Mapping) else {}
        robots.append({"key": key, "prefab_id": robot.get("prefab_id"), "driver": robot.get("driver"),
                       "spawn_xz": ([pos.get("x"), pos.get("z")]
                                    if all(isinstance(pos.get(k), (int, float)) for k in ("x", "z")) else None),
                       "spawn_yaw_deg": spawn.get("yaw_deg") if isinstance(spawn.get("yaw_deg"), (int, float)) else None})
    actors = [{"actor_id": a, "actor_kind": k} for a, k in sorted(C.actor_kinds(scene).items())]
    hazards = C.hazards(facts)
    out = {"family_base_scene": facts.family, "bodies": bodies, "vehicles": vehicles,
           "table": {"body_id": C.TABLE_ID, "top_m": table},
           "deck": {"body_id": deck_info["body_id"], "top_m": deck},
           "robots": robots, "robot_body_ids": sorted(robot_ids(scene) & set(raw_bodies)),
           "actors": actors, "hazards": hazards}
    if built is not None:
        out["built"] = dict(built)
    check_against_census(row, out)
    return out


def check_against_census(row: Mapping, out: Mapping) -> None:
    """The values the census has must be the ones read here."""
    name = f"{row['batch']}/{row['run_id']}"
    problems = []
    if json.loads(json.dumps(out["hazards"])) != row["hazards"]:
        problems.append("hazards")
    if sorted(r["key"] for r in out["robots"]) != row["robots"]:
        problems.append("robots")
    if row["rule4"]["status"] in ("hit", "not_hit"):
        census = [(v["actor_id"], v["x"], v.get("z"), v.get("yaw_deg")) for v in row["rule4"]["vehicles"]]
        mine = [(v["actor_id"], v["x"], v["z"], v["yaw_deg"]) for v in out["vehicles"]]
        if census != mine:
            problems.append(f"vehicles {census} != {mine}")
    if row["rule5"]["status"] in ("hit", "not_hit"):
        b = row["rule5"]["bodies"]
        if b["table"]["top_m"] != out["table"]["top_m"]:
            problems.append("table top")
        if (b["counter"]["body_id"], b["counter"]["top_m"]) != (out["deck"]["body_id"], out["deck"]["top_m"]):
            problems.append("deck top")
    if problems:
        raise ExtractError(f"{name}: differs from census.json: {problems}")


def build(root: Path = S.REPO_ROOT, roots: Mapping[str, Path] = ROOTS_DEFAULT) -> dict:
    rows = S.load_rows(root)
    pages = S.draw(rows)
    runs = {}
    for page in sorted(pages, key=lambda p: p.key):
        row = page.row
        directory = run_directory(row, roots)
        spec, facts = spec_of(row, directory)
        built = built_of(directory, set(C.vehicle_ids(spec.scene)))
        runs[f"{row['batch']}/{row['run_id']}"] = facts_of(row, spec, facts, built)
    return {"schema": SCHEMA,
            "description": "spec facts of the author-check sample (RULES.md section 5), read by "
                           "study/author_check/extract.py from the sampled runs' specs as the census chose them; "
                           "keyed by <batch>/<run_id>; repository only, not part of the pack",
            "seed": S.SEED, "runs": runs}


def dumps(doc: object) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=S.REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        raw = dumps(build(args.root))
    except (ExtractError, OSError, ValueError, KeyError) as error:
        print(f"extract: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    if check_clean(raw):
        print("extract: machine paths in the output", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    if args.check:
        if not out.is_file() or out.read_bytes() != raw:
            print("extract: --check: the recomputed scene facts differ from the committed file", file=sys.stderr)
            return 1
        print("extract: --check: 0 differences")
        return 0
    out.write_bytes(raw)
    print(f"extract: {len(json.loads(raw)['runs'])} runs -> {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
