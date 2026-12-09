#!/usr/bin/env python3
"""Offline dry check of the WP7 physics lock (WP7-v1 section 5.5): how many v1 evolution steps would it put back.

    .venv/bin/python scripts/v4_physics_lock_dryrun.py DATA/stage31/records DATA/site/records [--out FILE]

Each argument is a ``records`` directory of a v1 lane; the lane's ``readout.json`` (``../readout.json``) lists the
counted cells and the record each one reads.  For every record the parent/child pairs come from ``candidates``
(``parent_id``); a candidate's scene is the ``scene`` of its first hazard execution's ``job.json``
(``evidence_dir``).  ``lock_physics`` is applied to each pair.  A step is "reverted" when the lock changed its
child; a run is counted when it has at least one reverted step.  Nothing is launched, no model is called and
nothing under the data directories is written.

Prints one ``isarc27-v4-physics-lock-dryrun/v1`` JSON document: counts per lane and in total, a breakdown by
field family (a step can fall in several families) and one row per run with a reverted step.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.isarc27_v4.physics_lock import LOCKED_FIELDS, LOGGED_ONLY_ACTIONS, lock_physics
from scenelab.isarc27_v4.provenance import provenance

SCHEMA_VERSION = "isarc27-v4-physics-lock-dryrun/v1"
FAMILIES = (
    "stabiliser",
    "detection",
    "buoyancy",
    "material_pairs",
    "stepping",
    "payload",
    "materials",
    "part_materials",
    "part_collisions_other",
    "body_mass",
)


def family(path: str) -> str:
    parts = path.strip("/").split("/")
    head = parts[0]
    if head == "part_collisions":
        return "detection" if parts[-1] == "detection" else "part_collisions_other"
    if head == "bodies":
        return "body_mass"
    if head == "base_scene":
        return "payload"
    return head


def _load(path: Path) -> Any:
    return loads_strict(path.read_bytes())


def _record_files(records_dir: Path) -> list[tuple[str, Path]]:
    """(cell key, record file) for every cell of the lane's readout, in readout order."""
    readout = _load(records_dir.parent / "readout.json")
    rows = []
    for cell in readout["cells"]:
        run_id = Path(cell["record"]).parent.name
        rows.append((cell["key"], records_dir / f"{run_id}.json"))
    return rows


def _scenes(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    scenes: dict[str, dict[str, Any]] = {}
    for execution in record["executions"]:
        if execution.get("purpose") != "hazard" or execution["candidate_id"] in scenes:
            continue
        job = Path(execution["evidence_dir"]) / "job.json"
        if job.is_file():
            scenes[execution["candidate_id"]] = _load(job)["scene"]
    return scenes


def lane_report(records_dir: Path) -> dict[str, Any]:
    steps = runs = unexecuted = 0
    families: dict[str, set[tuple[str, int]]] = defaultdict(set)
    reverted_runs: list[dict[str, Any]] = []
    action_counts: dict[str, int] = defaultdict(int)
    cells = _record_files(records_dir)
    for key, record_file in cells:
        record = _load(record_file)
        scenes = _scenes(record)
        reverted_rounds: list[int] = []
        for candidate in record["candidates"]:
            parent_id = candidate.get("parent_id")
            if parent_id is None:
                continue
            if parent_id not in scenes or candidate["candidate_id"] not in scenes:
                unexecuted += 1  # the child was written but never run, so its scene is not on disk
                continue
            steps += 1
            result = lock_physics(scenes[parent_id], scenes[candidate["candidate_id"]])
            for deviation in result.deviations:
                action_counts[deviation["action"]] += 1
            changed = [d for d in result.deviations if d["action"] not in LOGGED_ONLY_ACTIONS]
            if changed:
                reverted_rounds.append(candidate["round"])
                for deviation in changed:
                    families[family(deviation["path"])].add((key, candidate["round"]))
        if reverted_rounds:
            runs += 1
            reverted_runs.append(
                {"cell": key, "run_id": record["run_id"], "rounds": reverted_rounds}
            )
    reverted_steps = sum(len(row["rounds"]) for row in reverted_runs)
    return {
        "records_dir": str(records_dir),
        "cells": len(cells),
        "evolution_steps": steps,
        "children_never_executed": unexecuted,
        "reverted_steps": reverted_steps,
        "reverted_runs": runs,
        "by_family": {
            name: {
                "steps": len(families[name]),
                "runs": len({cell for cell, _ in families[name]}),
            }
            for name in FAMILIES
            if families.get(name)
        },
        "actions": dict(sorted(action_counts.items())),
        "runs": reverted_runs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("records", type=Path, nargs="+", help="a lane's records directory")
    parser.add_argument(
        "--out", type=Path, default=None, help="also write the document here (new file)"
    )
    args = parser.parse_args(argv)
    lanes = [lane_report(path.resolve()) for path in args.records]
    document = {
        "schema_version": SCHEMA_VERSION,
        "provenance": provenance(__file__),
        "locked_fields": list(LOCKED_FIELDS),
        "lanes": lanes,
        "total": {
            "reverted_steps": sum(lane["reverted_steps"] for lane in lanes),
            "reverted_runs": sum(lane["reverted_runs"] for lane in lanes),
        },
    }
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if args.out is not None:
        with args.out.open("x", encoding="utf-8") as handle:
            handle.write(text)
    sys.stdout.write(text)
    summary = ", ".join(
        f"{Path(lane['records_dir']).parent.name} {lane['reverted_steps']} steps / "
        f"{lane['reverted_runs']} runs of {lane['evolution_steps']}"
        for lane in lanes
    )
    print(
        f"physics lock would revert {document['total']['reverted_steps']} steps in "
        f"{document['total']['reverted_runs']} runs ({summary})",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
