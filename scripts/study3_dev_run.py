"""Study 3 dev dry runs (S3-B37 "a dev dry run, as Study 2 had"): Study 3a's three arms on development
needs, and Study 3b's three arms on one development prompt on the real Unity worker.

    uv run --frozen --env-file .env python scripts/study3_dev_run.py 3a \\
        --needs docs/stage3/study3/dev_needs_3a.json --out var/study3-dev/3a-r1 --budget-usd 0.10
    uv run --frozen --env-file .env python scripts/study3_dev_run.py 3b --family street_yard_v1 \\
        --task-id dev-3b-yard --out var/study3-dev/3b-yard-r1 --budget-usd 0.25

3a runs every need in every arm with the locked model (``asset_scout`` and ``asset_surveyor`` in the stage 3
lock: Claude Haiku 5.5 since DEC-43, behind the monthly spend guard, every call logged) and the source tools
(read-only GETs to the allowlisted hosts; never the Unity Asset Store).  It writes one proposal record per
need and arm (``proposals.jsonl``), the blinded checking cards with their key apart (``cards.jsonl``,
``key.json``), the calls, the model I/O and a summary.  3b retrieves from the committed pool, asks the MA
planners for two roots per arm, validates each and executes each valid root once through the Unity executor
(under the worker lock), and writes one build record per root.

Every live run carries ``--budget-usd`` (the lanes' rule): 3a asks no further proposal once its calls have spent it,
and 3b runs under MA-static's caps with the US$ cap lowered to it (the scheduler's budget, checked before each call).

A dev run is development evidence, not study data: development needs and prompts only (a study need, a
``validation-`` task or a held-out task is refused), no preregistered analysis.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.study3 import AssetNeed
from scenelab.models.monthly_budget import MonthlySpendGuard
from scenelab.models.stage3_lock import load_stage3_lock
from scenelab.ops.worker_lock import yield_to_queued
from scenelab.paths import repo_root
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.provider import (
    ProviderAborted,
    jsonl_io_sink,
    jsonl_sink,
    locked_model_call,
)
from scenelab.runs_v2.scout_tools import SourceTools, httpx_fetcher
from scenelab.runs_v2.study3a import ARMS, Study3aArms, blind_cards
from scenelab.runs_v2.study3b import run_instance
from scenelab.runs_v2.turns import ProviderTurnModel
from scenelab.runs_v2.unity_exec import UnityV2Executor
from scenelab.templates_v2.pool import Pool, pool_path

REPO = repo_root()
STUDY_NEEDS = REPO / "docs" / "stage3" / "study3" / "needs_3a.json"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _out(path: Path, parser: argparse.ArgumentParser) -> Path:
    if path.exists() and any(path.iterdir()):
        parser.error(f"{path} is not empty")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _rel(path: Path) -> str:
    full = path.resolve()
    return full.relative_to(REPO).as_posix() if full.is_relative_to(REPO) else str(path)


def _calls(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _spend(calls: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "calls": len(calls),
        "usd": str(sum((Decimal(c["usd"]) for c in calls), Decimal("0"))),
        "input_tokens": sum(int(c["input_tokens"]) for c in calls),
        "output_tokens": sum(int(c["output_tokens"]) for c in calls),
        "outcomes": dict(Counter(c["outcome"] for c in calls)),
        "stop_reasons": dict(Counter(str(c.get("stop_reason")) for c in calls)),
    }


def _capped(budget_usd: Decimal) -> Any:
    """MA-static's caps with the US$ cap lowered to the run's ``--budget-usd``."""
    caps = caps_for("MA-static")
    return dataclasses.replace(caps, usd=min(caps.usd, budget_usd))


def _budget(value: str) -> Decimal:
    try:
        budget = Decimal(value)
    except ArithmeticError:
        raise argparse.ArgumentTypeError(f"not a US$ amount: {value}") from None
    if not budget.is_finite() or budget <= 0:
        raise argparse.ArgumentTypeError("--budget-usd must be a positive US$ amount")
    return budget


def run_3a(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    doc = json.loads(args.needs.read_text(encoding="utf-8"))
    needs = [AssetNeed.model_validate(n) for n in doc["needs"]]
    study_ids = {n["need_id"] for n in json.loads(STUDY_NEEDS.read_text())["needs"]}
    if any(n.need_id in study_ids or not n.need_id.startswith("dev-") for n in needs):
        parser.error("dev runs use development needs only (ids dev-...), never study needs")
    out = _out(args.out, parser)
    lock = load_stage3_lock()
    scout_role, survey_role = lock.roles["asset_scout"], lock.roles["asset_surveyor"]
    model = lock.model(scout_role.model_id)
    guard = MonthlySpendGuard.from_env()
    calls_log, io_log = out / "calls.jsonl", out / "io.jsonl"
    sink, io_sink = jsonl_sink(calls_log), jsonl_io_sink(io_log)
    arms = Study3aArms(
        call=locked_model_call(scout_role.model_id, sink=sink, io_sink=io_sink),
        scout=ProviderTurnModel(
            model, "asset_scout", scout_role, sink=sink, guard=guard, io_sink=io_sink
        ),
        surveyor=ProviderTurnModel(
            model, "asset_surveyor", survey_role, sink=sink, guard=guard, io_sink=io_sink
        ),
        tools=lambda: SourceTools(httpx_fetcher()),
        model_id=model.model_id,
        effort=str(scout_role.effort),
        max_output_tokens=scout_role.max_output_tokens,
        max_input_tokens=scout_role.max_input_tokens,
    )
    started = _now()
    records: list[dict[str, Any]] = []
    aborted = None
    selected = [a for a in ARMS if a in args.arms]
    try:
        for need, arm in ((n, a) for n in needs for a in selected):
            spent = Decimal(_spend(_calls(calls_log))["usd"])
            if spent >= args.budget_usd:
                aborted = f"the run's US$ cap binds: US${spent} spent of US${args.budget_usd}"
                break
            rec = arms.answer(need, arm).as_json()
            records.append(rec)
            with (out / "proposals.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
            print(f"{need.need_id} {arm}: {rec['outcome']} US${rec['usd']}", flush=True)
    except ProviderAborted as exc:
        aborted = str(exc)
    cards, key = blind_cards(records, seed=args.blind_seed)
    (out / "cards.jsonl").write_text("".join(json.dumps(c, sort_keys=True) + "\n" for c in cards))
    (out / "key.json").write_text(json.dumps(key, indent=1, sort_keys=True) + "\n")
    summary = {
        "kind": "study3a_dev_run",
        "needs_file": _rel(args.needs),
        "started_at": started,
        "finished_at": _now(),
        "aborted": aborted,
        "budget_usd": str(args.budget_usd),
        "model_id": model.model_id,
        "arms": selected,
        "proposals": [
            {
                "need_id": r["need_id"],
                "arm": r["arm"],
                "outcome": r["outcome"],
                "survey_outcome": r["survey_outcome"],
                "final_drafts": len(
                    (r["final"] or {}).get("drafts", (r["final"] or {}).get("suggestions", []))
                ),
                "abstained": bool((r["final"] or {}).get("abstain")),
                "turns": r["turns"],
                "retrievals": len(r["retrievals"]),
                "usd": r["usd"],
            }
            for r in records
        ],
        "spend": _spend(_calls(calls_log)),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    print(json.dumps(summary["spend"]))
    return 1 if aborted else 0


def run_3b(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if (
        args.task_id.startswith("validation-")
        or "heldout" in args.task_id
        or not args.task_id.startswith("dev-")
    ):
        parser.error("dev runs use development prompts only (task ids dev-...)")
    base = REPO / "catalogue" / args.family
    goal_path = args.goal or base / "reference" / "goal.json"
    catalogue_path = args.catalogue or base / "catalogue.json"
    goal = GoalSpec.model_validate_json(goal_path.read_bytes())
    catalogue = Catalogue.model_validate_json(catalogue_path.read_bytes())
    pool = Pool.load(pool_path(args.family))
    out = _out(args.out, parser)
    prompt = args.task_prompt or (
        f"Task {args.task_id}: build a scene that satisfies the GoalSpec "
        f"(profile {goal.test_profile}); every hard gate and obligation must pass on replay."
    )
    calls_log = out / "calls.jsonl"
    model = locked_model_call(sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(out / "io.jsonl"))
    unity = UnityV2Executor(
        goal, catalogue, catalogue_path.resolve(), out / "candidates", lane=args.lane
    )

    def execute(spec: Any, cid: Any) -> Any:
        # Runbook rule: a job that takes the worker lock run after run lets queued lanes go first.
        yield_to_queued(args.lane, only_earlier=True)
        return unity(spec, cid)

    started = _now()
    aborted = None
    runs: list[Any] = []

    def log(rec: Any) -> None:
        with (out / "builds.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec.as_json(), sort_keys=True) + "\n")
        print(
            f"{rec.arm} root {rec.root_index}: {rec.validator} static={rec.static_valid} dynamic={rec.dynamic_valid}",
            flush=True,
        )

    try:
        runs = run_instance(
            task_id=args.task_id,
            task_prompt=prompt,
            goal=goal,
            catalogue=catalogue,
            pool=pool,
            call=model,
            execute=execute,
            budget=Budget(_capped(args.budget_usd)),
            arms=args.arms,
            on_build=log,
        )
    except ProviderAborted as exc:
        aborted = str(exc)
    summary = {
        "kind": "study3b_dev_run",
        "task_id": args.task_id,
        "family": args.family,
        "goal": _rel(goal_path),
        "catalogue_sha256": catalogue.sha256(),
        "pool_sha256": pool.sha256,
        "started_at": started,
        "finished_at": _now(),
        "aborted": aborted,
        "budget_usd": str(args.budget_usd),
        "arms": [
            {
                **{k: v for k, v in asdict(r).items() if k != "builds"},
                "builds": [b.as_json() for b in r.builds],
            }
            for r in runs
        ],
        "spend": _spend(_calls(calls_log)),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    print(json.dumps(summary["spend"]))
    return 1 if aborted else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="study", required=True)
    a = sub.add_parser("3a")
    a.add_argument("--needs", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--arms", nargs="+", default=list(ARMS), choices=list(ARMS))
    a.add_argument("--blind-seed", type=int, default=20261022)
    a.add_argument("--budget-usd", type=_budget, required=True, help="this run's US$ cap")
    b = sub.add_parser("3b")
    b.add_argument("--family", choices=("apartment_v1", "street_yard_v1"), required=True)
    b.add_argument("--task-id", required=True)
    b.add_argument("--task-prompt", default=None)
    b.add_argument("--goal", type=Path, default=None)
    b.add_argument("--catalogue", type=Path, default=None)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument(
        "--arms",
        nargs="+",
        default=["EX-none", "EX-rand", "EX-ret"],
        choices=["EX-none", "EX-rand", "EX-ret"],
    )
    b.add_argument("--lane", default="s3-b37")
    b.add_argument("--budget-usd", type=_budget, required=True, help="this run's US$ cap")
    args = parser.parse_args(argv)
    return run_3a(args, parser) if args.study == "3a" else run_3b(args, parser)


if __name__ == "__main__":
    sys.exit(main())
