"""One stage 3 dev run of a cell (MA, MA-static, MA-verdict, S*, S*-struct, and the Track R baselines A and Bx3) on the
real Unity worker (S3-B14 to S3-B16 "dev runs").

Wires what the cells were verified with offline to the real pieces: the locked model (Claude Haiku
5.5 since DEC-43, behind the monthly spend guard, every call logged), MA's roles
(``runs_v2.ma_roles``), the deterministic scheduler, the Unity executor and evidence of
``runs_v2.unity_exec`` and the stage 3 run record.  Track R starts from a seeded root (executed
first, shared and uncounted, as 06 says); Track G asks the planners for the roots.  MA's vision critic runs
(03 §6): the v2 episode has captured the canonical frames since S3-B30, and the campaign runs it on, burn-in included
(the manager's call of 23 Oct; DEC-44's visual gate v2 is the calibrated Haiku critic).  Until then the dev runs
had it off, ``vision=False`` because no frame existed; ``--no-vision`` keeps that reading (to compare with those
runs) and the summary says which.

S* runs its free tool-using loop (``runs_v2.single_agent``); S*-struct runs under the same scheduler as
MA with its roles played in one context (``runs_v2.struct_roles``).  Both use the prompt built from MA's
frozen role prompts (``prompts/v2/single_agent.md``), the stage 3 lock's context policy and a pinned
prefix of the same facts MA's roles get (the task, the GoalSpec, the catalogue view, the caps, the
pointer allowlist and SceneSpec v2's schema).  On Track G, S* proposes roots through ``validate_patch``'s
root form and S*-struct is asked for the three strategy roots.  Every cell writes a run record (the
single-context cells store their accepted ``submit_final`` and S*'s declared best, so the selection
recomputes) and its recompute result goes into the summary.  With ``--replays`` the selected candidate is
then replayed on the track's replay seeds, each with its seed's EpisodeInputsV2 (05 §13; one build, one
PlayMode launch per seed, no model call), and the record is checked as final.

A and Bx3 (``--cell A``, ``--cell B3``; Track R only) run ``runs_v2.baselines``'s chains from the seeded root: Bx3 three
chains of MA's functional critic and evolution (one context set per chain, vision off, no frame), A its evolution-only
debugging chain on the failed gates' names.  The record keeps each candidate's chain, each chain's representative and
spend.  With ``--seeded-root-store DIR`` every Track R cell takes the task's seeded root from the store, executed there
once per task and template (``runs_v2.track_r``; 03 §9.1); without it the root is executed for this run, as before.

    uv run --frozen --env-file .env python scripts/stage3_dev_run.py --cell MA --track R \\
        --seeded fixtures/v2/defects/dev-d15-apartment/seeded_root.json \\
        --goal fixtures/v2/goals/apartment_canonical.json \\
        --catalogue fixtures/v2/catalogues/apartment_dev.json \\
        --task-id dev-d15-apartment --out var/stage3-dev/ma-d15-r1

A dev run is development evidence, not campaign data: it uses development fixtures only (never a
``validation-`` or held-out one) and it is not part of any preregistered analysis.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import HELDOUT_SEEDS
from scenelab.contracts.v2.errors import PatchRejection
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.provider import (
    ProviderAborted,
    jsonl_io_sink,
    jsonl_sink,
    locked_model_call,
)
from scenelab.runs_v2.record import (
    RunRecordV2,
    recompute,
    record_of,
    replay_summary,
    write_record,
)
from scenelab.runs_v2.scheduler import Candidate, RunResult, RunScheduler
from scenelab.runs_v2.single_agent_facts import pinned_facts
from scenelab.runs_v2.unity_exec import RunEvidence, UnityV2Executor, replay_selected

MA_CELLS = ("MA", "MA-static", "MA-verdict")
CHAIN_CELLS = ("A", "B3")
SA_CELLS = ("S*", "S*-struct")
SA_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "v2" / "single_agent.md"


def rejection_codes(rejections: Iterable[PatchRejection]) -> dict[str, int]:
    """Why proposals were refused: counts by code and the first field error's code."""
    return dict(
        sorted(
            Counter(
                str(r.code) + (f":{r.field_errors[0].code}" if r.field_errors else "")
                for r in rejections
            ).items()
        )
    )


def scheduler_summary(result: RunResult) -> dict[str, Any]:
    """What a scheduler-driven run (the MA family and S*-struct) did, for summary.json."""
    sel = result.selected
    return {
        "stop": result.stop_reason,
        "binding_cap": result.binding_cap,
        "rounds": result.rounds,
        "selection_rule": result.selection_rule,
        "selected": str(sel.candidate_id) if sel else None,
        "selected_hard_failures": (
            sorted(r.gate for r in sel.report.hard_failures()) if sel and sel.report else None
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
        "rejection_codes": rejection_codes(result.rejections),
    }


def read_calls(calls_log: Path) -> list[dict[str, Any]]:
    if not calls_log.exists():
        return []
    return [json.loads(line) for line in calls_log.read_text().splitlines()]


def seeded_root(args: argparse.Namespace, execute: UnityV2Executor) -> Candidate:
    """Track R's seeded root, shared and not counted (06): from ``--seeded-root-store`` (executed there once per task
    and template, every cell's run reusing it), else executed for this run before the loop."""
    spec = SceneSpec.model_validate_json(args.seeded.read_bytes())
    store = getattr(args, "seeded_root_store", None)
    if store is not None:
        from scenelab.paths import repo_root
        from scenelab.runs_v2.track_r import precompute_seeded_root
        from scenelab.workers.runtime import template_sha256

        cand, executed = precompute_seeded_root(
            store,
            args.task_id,
            spec,
            execute,
            template_sha256=template_sha256(repo_root() / "UnityProjectV2"),
        )
        args.seeded_root_executed_now = executed
        return cand
    cid = uuid.uuid4()
    report = execute(spec, cid)
    return Candidate(cid, spec, spec.sha256(), cid, None, "root", 0, report=report)


def run_chain(
    args: argparse.Namespace, goal: GoalSpec, catalogue: Catalogue, prompt: str, run_id: uuid.UUID
) -> dict[str, Any]:
    """A or Bx3: ``runs_v2.baselines``'s chains from the shared seeded root, each chain's roles in their own contexts."""
    from scenelab.runs_v2.baselines import BChainRoles, ChainRunner, NamesRoles

    budget = Budget(caps_for(args.cell))
    calls_log = args.out / "calls.jsonl"
    model = locked_model_call(
        sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    candidates_dir = args.out / "candidates"
    evidence = RunEvidence(candidates_dir)
    findings: list[Any] = []
    failures: list[str] = []
    made: list[MARoles] = []

    def chain(k: int) -> Any:
        if args.cell == "A":
            roles: MARoles = NamesRoles(
                call=model,
                task_prompt=prompt,
                goal=goal,
                catalogue=catalogue,
                cell="A",
                budget=budget,
                vision=False,
            )
            made.append(roles)
            return roles
        roles = MARoles(
            call=model,
            task_prompt=prompt,
            goal=goal,
            catalogue=catalogue,
            cell="B3",
            budget=budget,
            evidence=evidence,
            vision=False,  # Bx3 has no vision (01; 04): no vision critic, and its filter serves no frame
        )
        made.append(roles)
        return BChainRoles(roles)

    execute = UnityV2Executor(goal, catalogue, args.catalogue.resolve(), candidates_dir)
    runner = ChainRunner(
        cell=args.cell,
        chain_roles=chain,
        execute=execute,
        budget=budget,
        catalogue=catalogue,
        goal=goal,
    )
    seeded = seeded_root(args, execute)
    aborted = None
    try:
        result = runner.run(seeded_root=seeded)
    except ProviderAborted as exc:
        aborted, result = str(exc), None
    for roles in made:
        findings.extend(f for fs in roles.findings.values() for f in fs)
        failures.extend(roles.failures)
    out: dict[str, Any] = {
        "model_id": model.model.model_id,
        "seeded_root": str(seeded.candidate_id),
        "seeded_root_executed_now": getattr(args, "seeded_root_executed_now", True),
    }
    if result is not None:
        record = record_of(
            result,
            run_id=run_id,
            track="R",
            task_id=args.task_id,
            findings=findings,
            calls=read_calls(calls_log),
        )
        out |= scheduler_summary(result) | {"role_failures": failures}
        out["chains"] = {
            str(k): {
                **spend,
                "representative": str(result.chain_selected[k])
                if k in result.chain_selected
                else None,
                "candidates": [str(c.candidate_id) for c in result.candidates if c.chain == k],
            }
            for k, spend in result.chain_spend.items()
        }
        out |= store_record(record, execute, args)
    return out | {
        "aborted": aborted,
        "sink_failures": list(model.sink_failures),
        "model_calls": len(read_calls(calls_log)),
        "usd": str(budget.usd),
        "executions": budget.executions,
    }


def run_single(
    args: argparse.Namespace, goal: GoalSpec, catalogue: Catalogue, prompt: str, run_id: uuid.UUID
) -> dict[str, Any]:
    """S* (its free loop) or S*-struct (the scheduler, its roles played in one context)."""
    from scenelab.models.stage3_lock import load_stage3_lock
    from scenelab.runs_v2.context import ContextManager
    from scenelab.runs_v2.single_agent import TOOLS, Workspace, run_single_agent
    from scenelab.runs_v2.struct_roles import StructRoles
    from scenelab.runs_v2.turns import locked_turn_model
    from scenelab.runs_v2.visibility import visible_report

    policy = load_stage3_lock().context_policy
    assert policy is not None
    budget = Budget(caps_for(args.cell))
    ctx = ContextManager(
        system=SA_PROMPT.read_text(encoding="utf-8"),
        tools=TOOLS,
        mask_above_tokens=policy.mask_above_tokens,
        mask_above_bytes=policy.mask_above_bytes,
        hard_input_tokens=policy.hard_input_tokens,
    )
    caps = {k: v for k, v in vars(budget.caps).items() if not k.startswith("_")}
    ctx.pin(
        {
            "role": "user",
            "content": json.dumps(
                pinned_facts(prompt, goal, catalogue, caps), sort_keys=True, default=str
            ),
        }
    )
    candidates_dir = args.out / "candidates"
    evidence = RunEvidence(candidates_dir)
    execute = UnityV2Executor(goal, catalogue, args.catalogue.resolve(), candidates_dir)
    ws = Workspace(
        cell=args.cell,
        budget=budget,
        execute=execute,
        catalogue=catalogue,
        goal=goal,
        evidence=evidence,
        track=args.track,
    )
    seeded = seeded_root(args, execute) if args.track == "R" else None
    calls_log = args.out / "calls.jsonl"
    model = locked_turn_model(
        args.cell, sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    aborted = None
    out: dict[str, Any] = {}
    if args.cell == "S*-struct":
        roles = StructRoles(ws, ctx, model, vision=False)
        scheduler = RunScheduler(
            cell=args.cell,
            roles=roles,
            execute=execute,
            budget=budget,
            catalogue=catalogue,
            goal=goal,
            accepted_final=roles.accepted_final,
        )
        try:
            result = scheduler.run(seeded_root=seeded, max_rounds=args.max_rounds)
        except ProviderAborted as exc:
            aborted, result = str(exc), None
        out["halted"] = roles.halted
        if result is not None:
            out |= scheduler_summary(result)
            final = roles.accepted_final()
            record = record_of(
                result,
                run_id=run_id,
                track=args.track,
                task_id=args.task_id,
                calls=read_calls(calls_log),
                final_id=final.candidate_id if final is not None else None,
                masking_events=ctx.events,
            )
            out |= store_record(record, execute, args)
    else:
        if seeded is not None:
            seeded.shared_root = True
            seeded.view = visible_report(seeded.report, args.cell)
            ws.add_root(seeded)
        try:
            single = run_single_agent(ws, ctx, model)
        except ProviderAborted as exc:
            aborted, single = str(exc), None
        if single is not None:
            as_run = RunResult(
                cell=args.cell,
                candidates=list(ws.candidates.values()),
                rejections=list(ws.rejected),
                selected=single.selected,
                selection_rule=single.selection_rule,
                binding_cap=budget.binding,
                stop_reason=single.stop_reason,
                budget=budget,
                rounds=0,
                protected_ids=list(ws.goal.protected_ids),
            )
            record = record_of(
                as_run,
                run_id=run_id,
                track=args.track,
                task_id=args.task_id,
                calls=read_calls(calls_log),
                final_id=ws.final.candidate_id if ws.final is not None else None,
                best_so_far_id=ws.best_so_far.candidate_id if ws.best_so_far is not None else None,
                masking_events=ctx.events,
            )
            out |= store_record(record, execute, args)
            sel = single.selected
            out |= {
                "stop": single.stop_reason,
                "selection_rule": single.selection_rule,
                "selected": str(sel.candidate_id) if sel else None,
                "selected_hard_failures": sorted(r.gate for r in sel.report.hard_failures())
                if sel and sel.report
                else None,
                "rejections": ws.rejections,
                "rejection_codes": rejection_codes(ws.rejected),
                "candidates": [
                    {
                        "id": str(c.candidate_id),
                        "kind": c.kind,
                        "executed": c.executed,
                        "hard_failures": sorted(r.gate for r in c.report.hard_failures())
                        if c.report
                        else None,
                    }
                    for c in ws.candidates.values()
                ],
            }
    (args.out / "masking_events.jsonl").write_text(ctx.masking_log(), encoding="utf-8")
    return out | {
        "model_calls": len(read_calls(calls_log)),
        "usd": str(budget.usd),
        "executions": budget.executions,
        "turns": budget.turns,
        "masking_events": len(ctx.events),
        "aborted": aborted,
        "sink_failures": list(model.sink_failures),
    }


def store_record(
    record: RunRecordV2, execute: UnityV2Executor, args: argparse.Namespace
) -> dict[str, Any]:
    """With ``--replays``, the selected candidate's replays (each seed with its EpisodeInputsV2) complete
    the record first, which is then checked as final; the record is written once either way."""
    seeds = args.replay_seeds
    if args.replays:
        record = replay_selected(record, execute, seeds=seeds)
    write_record(args.out / "run_record.json", record)
    heldout = seeds is None or bool(set(seeds) & set(HELDOUT_SEEDS))
    out: dict[str, Any] = {
        "recompute_problems": recompute(record, final=args.replays, heldout=heldout)
    }
    if args.replays:
        out["replays"] = replay_summary(record)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cell", choices=MA_CELLS + SA_CELLS + CHAIN_CELLS, required=True)
    parser.add_argument("--track", choices=("G", "R"), required=True)
    parser.add_argument("--seeded", type=Path, help="Track R: the seeded root's SceneSpec v2")
    parser.add_argument("--goal", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--task-prompt", default=None, help="default: the task id and the goal")
    parser.add_argument("--out", type=Path, required=True, help="a new directory under var/")
    parser.add_argument("--max-rounds", type=int, default=16)
    parser.add_argument(
        "--replays",
        action="store_true",
        help="replay the selected candidate on the track's replay seeds (G: 11, 22, 33, 44, 55, 66; R: 11, 22, 33), each with its "
        "EpisodeInputsV2 (05 section 13), and write a final record (no model calls)",
    )
    parser.add_argument(
        "--replay-seeds",
        type=lambda v: tuple(int(x) for x in v.split(",")),
        default=None,
        help="with --replays, the replay set instead of the track's (a Track G cell that does not carry DVC-heldout: 11,22,33)",
    )
    parser.add_argument(
        "--seeded-root-store",
        type=Path,
        default=None,
        help="Track R: take the task's seeded root from this store, executing it there once per task and template "
        "(runs_v2.track_r; 03 section 9.1); without it the root is executed for this run",
    )
    parser.add_argument(
        "--no-vision",
        dest="vision",
        action="store_false",
        help="the MA family without its vision critic, as the dev runs before the capture (S3-B30) had to run",
    )
    args = parser.parse_args(argv)
    if args.track == "R" and args.seeded is None:
        parser.error("Track R needs --seeded")
    if args.cell in CHAIN_CELLS and args.track != "R":
        parser.error("A and Bx3 are Track R cells (01's cell table)")
    if args.task_id.startswith("validation-") or "heldout" in args.task_id:
        parser.error("dev runs use development fixtures only")
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)

    goal = GoalSpec.model_validate_json(args.goal.read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    prompt = args.task_prompt or (
        f"Task {args.task_id}: build a scene that satisfies the GoalSpec "
        f"(profile {goal.test_profile}); every hard gate and obligation must pass on replay."
    )
    run_id = uuid.uuid4()
    started = datetime.now(UTC)
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "run_id": str(run_id),
        "cell": args.cell,
        "track": args.track,
        "task_id": args.task_id,
        # MA's vision critic (the MA family only: A and Bx3 have none, the single agents' roles theirs)
        "vision": args.vision and args.cell not in SA_CELLS + CHAIN_CELLS,
        "started_at": started.isoformat(timespec="seconds"),
        "note": "a dev run: development fixtures, not campaign data",
    }
    if args.cell in SA_CELLS:
        summary |= run_single(args, goal, catalogue, prompt, run_id)
    elif args.cell in CHAIN_CELLS:
        summary |= run_chain(args, goal, catalogue, prompt, run_id)
    else:
        summary |= run_ma(args, goal, catalogue, prompt, run_id)
    summary["ended_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {k: summary.get(k) for k in ("stop", "selected", "usd", "executions", "aborted")}
        )
    )
    return 0 if summary["aborted"] is None else 1


def run_ma(
    args: argparse.Namespace, goal: GoalSpec, catalogue: Catalogue, prompt: str, run_id: uuid.UUID
) -> dict[str, Any]:
    budget = Budget(caps_for(args.cell))
    calls_log = args.out / "calls.jsonl"
    model = locked_model_call(
        sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    candidates_dir = args.out / "candidates"
    roles = MARoles(
        call=model,
        task_prompt=prompt,
        goal=goal,
        catalogue=catalogue,
        cell=args.cell,
        budget=budget,
        evidence=RunEvidence(candidates_dir),
        vision=args.vision,  # on since the capture serves frames (S3-B30), as in the campaign
    )
    execute = UnityV2Executor(goal, catalogue, args.catalogue.resolve(), candidates_dir)
    scheduler = RunScheduler(
        cell=args.cell, roles=roles, execute=execute, budget=budget, catalogue=catalogue, goal=goal
    )
    seeded = seeded_root(args, execute) if args.track == "R" else None
    aborted = None
    try:
        result = scheduler.run(seeded_root=seeded, max_rounds=args.max_rounds)
    except ProviderAborted as exc:
        aborted, result = str(exc), None
    out: dict[str, Any] = {"model_id": model.model.model_id}
    if result is not None:
        record = record_of(
            result,
            run_id=run_id,
            track=args.track,
            task_id=args.task_id,
            findings=[f for fs in roles.findings.values() for f in fs],
            calls=read_calls(calls_log),
        )
        out |= scheduler_summary(result) | {"role_failures": roles.failures}
        out |= store_record(record, execute, args)
    return out | {
        "aborted": aborted,
        "sink_failures": list(model.sink_failures),
        "model_calls": len(read_calls(calls_log)),
        "usd": str(budget.usd),
        "executions": budget.executions,
    }


if __name__ == "__main__":
    sys.exit(main())
