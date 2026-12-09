"""One Study 2 dev dry run of an organisation (SC, Fn, Hi, Hi-obj, Hy, Hy-inv) on the real Unity worker
(S3-B22 "a dry run per organisation").

Wires ``runs_v2.study2.Study2Roles`` (the organisation's construction roles, prompts from
``prompts/v2/study2/``) and the shared verifier (MA's functional critic and ranker, the vision critic off,
03 §4.4) to the run scheduler, the Unity executor and evidence of ``runs_v2.unity_exec`` and the locked
model (Claude Haiku 5.5 since DEC-43, behind the monthly spend guard, every call logged).  The seed is the
instance's root seed, the same in every organisation.  It writes the run record with the construction
steps (OC2's input) and a summary.

    uv run --frozen --env-file .env python scripts/study2_dev_run.py --org Hy \\
        --seed fixtures/v2/scenes/apartment_canonical.json \\
        --goal fixtures/v2/goals/apartment_canonical.json \\
        --catalogue fixtures/v2/catalogues/apartment_dev.json \\
        --task-id dev-q2-apartment --out var/study2-dev/hy-r1

A dev run is development evidence, not campaign data: development fixtures only, no preregistered
analysis.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import HELDOUT_SEEDS
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2 import study2 as study2_mod
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.provider import (
    ProviderAborted,
    jsonl_io_sink,
    jsonl_sink,
    locked_model_call,
)
from scenelab.runs_v2.record import recompute, record_of, replay_summary, write_record
from scenelab.runs_v2.scheduler import RunScheduler
from scenelab.runs_v2.study2 import CELL_OF_ORG, ORGS, ROOTS_PER_RUN, Study2Roles
from scenelab.runs_v2.unity_exec import RunEvidence, UnityV2Executor, replay_selected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--org", choices=ORGS, required=True)
    parser.add_argument("--seed", type=Path, required=True, help="the instance's root seed")
    parser.add_argument("--goal", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--task-prompt", default=None)
    parser.add_argument("--out", type=Path, required=True, help="a new directory under var/")
    parser.add_argument("--max-rounds", type=int, default=16)
    parser.add_argument(
        "--replays",
        action="store_true",
        help="replay the selected candidate on seeds 11, 22, 33, 44, 55 and 66, each with its EpisodeInputsV2 (05 section 13), "
        "and write a final record (no model calls)",
    )
    parser.add_argument(
        "--replay-seeds",
        type=lambda v: tuple(int(x) for x in v.split(",")),
        default=None,
        help="with --replays, the replay set instead of Track G's six (an organisation that does not carry DVC-heldout: 11,22,33)",
    )
    parser.add_argument(
        "--construction-output-tokens",
        type=int,
        default=None,
        help="dev only: the per-run construction output budget instead of study2.py's (D1's check of 640k at N = 30)",
    )
    args = parser.parse_args(argv)
    if args.construction_output_tokens is not None:
        # dev only: Study2Roles._can_call reads the module's budget at each call
        study2_mod.CONSTRUCTION_OUTPUT_TOKENS = args.construction_output_tokens  # type: ignore[misc]
    if args.task_id.startswith("validation-") or "heldout" in args.task_id:
        parser.error("dev runs use development fixtures only")
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)

    goal = GoalSpec.model_validate_json(args.goal.read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    seed = SceneSpec.model_validate_json(args.seed.read_bytes())
    prompt = args.task_prompt or (
        f"Task {args.task_id}: build a scene that satisfies the GoalSpec "
        f"(profile {goal.test_profile}); every hard gate and obligation must pass on replay."
    )
    cell = CELL_OF_ORG[args.org]
    budget = Budget(caps_for(cell))
    calls_log = args.out / "calls.jsonl"
    model = locked_model_call(
        sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    candidates_dir = args.out / "candidates"
    verifier = MARoles(
        call=model,
        task_prompt=prompt,
        goal=goal,
        catalogue=catalogue,
        cell=cell,
        budget=budget,
        evidence=RunEvidence(candidates_dir),
        vision=False,  # 03 §4.4: Study 2 verifies without the vision critic
    )
    roles = Study2Roles(
        org=args.org,
        call=model,
        task_prompt=prompt,
        goal=goal,
        catalogue=catalogue,
        seed=seed,
        budget=budget,
        verifier=verifier,
    )
    execute = UnityV2Executor(goal, catalogue, args.catalogue.resolve(), candidates_dir)
    scheduler = RunScheduler(
        cell=cell,
        roles=roles,
        execute=execute,
        budget=budget,
        catalogue=catalogue,
        goal=goal,
        roots=ROOTS_PER_RUN,
    )
    run_id = uuid.uuid4()
    started = datetime.now(UTC)
    aborted = None
    try:
        result = scheduler.run(max_rounds=args.max_rounds)
    except ProviderAborted as exc:
        aborted, result = str(exc), None
    calls = (
        [json.loads(line) for line in calls_log.read_text().splitlines()]
        if calls_log.exists()
        else []
    )
    construction = [asdict(s) for s in roles.steps]
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "run_id": str(run_id),
        "org": args.org,
        "cell": cell,
        "task_id": args.task_id,
        "model_id": model.model.model_id,
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "aborted": aborted,
        "model_calls": len(calls),
        "usd": str(budget.usd),
        "executions": budget.executions,
        "construction_calls": dict(roles.unit_calls),
        "construction_tokens": {"input": roles.input_tokens, "output": roles.output_tokens},
        "construction_budget": {
            "input": study2_mod.CONSTRUCTION_INPUT_TOKENS,
            "output": study2_mod.CONSTRUCTION_OUTPUT_TOKENS,
        },
        "seed_objects": len(seed.objects),
        "construction_outcomes": dict(Counter(f"{s.stage}:{s.outcome}" for s in roles.steps)),
        "prompt_hashes": dict(roles.prompt_hashes),
        "role_failures": list(roles.failures),
        "note": "a dev run: development fixtures, not campaign data",
    }
    if result is not None:
        record = record_of(
            result,
            run_id=run_id,
            track="G",
            task_id=args.task_id,
            findings=[f for fs in verifier.findings.values() for f in fs],
            calls=calls,
            construction=construction,
        )
        seeds = args.replay_seeds
        if args.replays:
            record = replay_selected(record, execute, seeds=seeds)
            summary["replays"] = replay_summary(record)
        write_record(args.out / "run_record.json", record)
        summary["recompute_problems"] = recompute(
            record,
            final=args.replays,
            heldout=seeds is None or bool(set(seeds) & set(HELDOUT_SEEDS)),
        )
        summary |= {
            "stop": result.stop_reason,
            "binding_cap": result.binding_cap,
            "selected": str(result.selected.candidate_id) if result.selected else None,
            "selected_hard_failures": (
                sorted(r.gate for r in result.selected.report.hard_failures())
                if result.selected and result.selected.report
                else None
            ),
            "candidates": [
                {
                    "id": str(c.candidate_id),
                    "kind": c.kind,
                    "round": c.round,
                    "executed": c.executed,
                    "hard_failures": sorted(r.gate for r in c.report.hard_failures())
                    if c.report
                    else None,
                }
                for c in result.candidates
            ],
            "rejections": len(result.rejections),
        }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: summary.get(k) for k in ("org", "stop", "usd", "executions", "aborted")}))
    return 0 if aborted is None else 1


if __name__ == "__main__":
    sys.exit(main())
