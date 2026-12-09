"""Compile task prompts into GoalSpec v2 DRAFTS with the v2 goal compiler (``runs_v2.goal_compiler``; 03 §6.1; S3-B39).

The tasks file is a JSON list of ``{"label", "prompt", "family", "catalogue", "scene"}``: ``scene`` is the clean
scene's SceneSpec v2 for a Track R task (the compiler then sees its entity index, an allow-list of ids, asset ids,
prefabs and floor polygons), null for a Track G task.  The model is the locked one (Claude Haiku 5.5, DEC-43), behind
the monthly spend guard, every call logged (``calls.jsonl``, ``io.jsonl``).  Each task writes
``<out>/<label>/goal.json`` (a DRAFT for human review: RB for Track R, the operator for Track G) and
``compile_record.json`` (the raw replies, the role prompt's hash, the model, tokens and cost per attempt); a task whose
two replies were invalid writes its record and no GoalSpec, and the script exits non-zero.  A Track R task (one with a
scene) is then bound (``bind_track_r``, option (B) of 23 Oct): the light poses its OB-LIGHT fixes and OB-ROBOT's start
and goal regions come from the clean scene by a fixed rule, not from the model; ``goal.json`` is the bound GoalSpec, the
record keeps the compiled one (``goal``) and lists each bound field (``bindings``, ``bound_from: clean_reference``).
Every record lists the OB-PROX distances still the conventions' placeholder (``placeholders``: since DEC-58 only the humanoid's, which follows r_h at G1b).

    uv run --frozen --env-file .env python scripts/stage3_compile_goals.py --tasks tasks.json --out var/goal-compile/r1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.paths import repo_root
from scenelab.runs_v2.goal_compiler import (
    GoalCompileError,
    GoalCompiler,
    bind_track_r,
    placeholders,
    total_cost,
)
from scenelab.runs_v2.provider import jsonl_io_sink, jsonl_sink, locked_model_call


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tasks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)
    root = repo_root()
    tasks: list[dict[str, Any]] = json.loads(args.tasks.read_text(encoding="utf-8"))
    model = locked_model_call(
        sink=jsonl_sink(args.out / "calls.jsonl"), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    records: list[dict[str, Any]] = []
    failed: list[str] = []
    for task in tasks:
        catalogue = Catalogue.model_validate_json((root / task["catalogue"]).read_bytes())
        scene = (
            json.loads((root / task["scene"]).read_text(encoding="utf-8"))
            if task.get("scene")
            else None
        )
        compiler = GoalCompiler(model, catalogue, model_id=model.model.model_id)
        out = args.out / task["label"]
        out.mkdir(parents=True, exist_ok=True)
        try:
            result = compiler.compile(
                task["prompt"], family=task["family"], scene=scene, label=task["label"]
            )
            goal, record = result.goal, result.record
            if scene is not None:
                goal, bindings = bind_track_r(goal, scene)
                record = record | {"bindings": bindings}
            record = record | {"placeholders": placeholders(goal)}
            (out / "goal.json").write_bytes(canonical_json_bytes(goal.model_dump(mode="json")))
        except GoalCompileError as exc:
            record = compiler.failed_record(task["label"], task["prompt"], scene) | {
                "error": str(exc)
            }
            failed.append(task["label"])
        (out / "compile_record.json").write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        records.append(record)
    cost = total_cost(records)
    summary = {
        "model_id": model.model.model_id,
        "tasks": len(tasks),
        "compiled": len(tasks) - len(failed),
        "failed": failed,
        "calls": cost.calls,
        "usd": str(cost.usd),
        "input_tokens": cost.input_tokens,
        "output_tokens": cost.output_tokens,
        "sink_failures": list(model.sink_failures),
        "status": "DRAFTS for human review (03 section 6.1)",
    }
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
