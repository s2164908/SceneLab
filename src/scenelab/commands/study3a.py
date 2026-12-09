"""``scenelab study3a``: Study 3a's run tool (``runs_v2.study3a_run``; 06 §11).

    scenelab study3a schedule --config C                                   # the proposal order, run nothing
    uv run --frozen --env-file .env scenelab study3a run --config C --out RAW --budget-usd 5 [--max-proposals N]
    scenelab study3a status   --config C --out RAW                         # outcome-free (06 §7)

A ``study`` config is refused (exit 2, nothing touched) without ``prereg2_sha256``, off its build tag, with a dirty
tree or a stale Study 3a lock.  Exit codes: 0 complete (the blinded package is written), 1 proposals remain, 2
refused, 3 ATTENTION (the frozen inputs changed, the budget binds, or the provider stopped the run).
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("action", choices=("schedule", "run", "status"))
    parser.add_argument(
        "--config", type=Path, required=True, help="the run config (Study3aConfig JSON)"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="the run's raw directory (its ledger)"
    )
    parser.add_argument(
        "--budget-usd", default=None, help="run: this run's US$ cap (raise it under DEC-45)"
    )
    parser.add_argument(
        "--max-proposals", type=int, default=None, help="run: proposals asked in this chunk"
    )


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False
    ).stdout.strip()


def _build_refusals(config: Any, repo: Path) -> list[str]:
    tag = _git(repo, "describe", "--exact-match", "--tags", "HEAD")
    if tag != config.build_tag:
        return [f"HEAD is not the run's build tag {config.build_tag} (found {tag or 'no tag'})"]
    if _git(repo, "status", "--porcelain", "--untracked-files=no"):
        return ["the checkout has uncommitted changes"]
    return []


def _frozen(config: Any, repo: Path) -> dict[str, Any]:
    from scenelab.models.stage3_lock import load_stage3_lock

    lock = load_stage3_lock()
    frozen = {
        "model_id": lock.roles["asset_scout"].model_id,
        "models_v2_lock_sha256": hashlib.sha256(
            (repo / "config" / "models.v2.lock.json").read_bytes()
        ).hexdigest(),
    }
    if config.mode == "study":
        frozen["build_commit"] = _git(repo, "rev-parse", "HEAD")
    return frozen


def live_arms(raw: Path) -> Any:
    """The three arms on the lock's ``asset_scout`` and ``asset_surveyor`` roles, behind the monthly spend guard,
    every call in ``raw/calls.jsonl`` and its I/O in ``raw/io.jsonl`` (``scripts/study3_dev_run.py``'s wiring)."""
    from scenelab.models.monthly_budget import MonthlySpendGuard
    from scenelab.models.stage3_lock import load_stage3_lock
    from scenelab.runs_v2.provider import jsonl_io_sink, jsonl_sink, locked_model_call
    from scenelab.runs_v2.scout_tools import SourceTools, httpx_fetcher
    from scenelab.runs_v2.study3a import Study3aArms
    from scenelab.runs_v2.turns import ProviderTurnModel

    lock = load_stage3_lock()
    scout_role, survey_role = lock.roles["asset_scout"], lock.roles["asset_surveyor"]
    model = lock.model(scout_role.model_id)
    guard = MonthlySpendGuard.from_env()
    sink, io_sink = jsonl_sink(raw / "calls.jsonl"), jsonl_io_sink(raw / "io.jsonl")
    return Study3aArms(
        call=locked_model_call(scout_role.model_id, sink=sink, guard=guard, io_sink=io_sink),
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


def _run(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from scenelab.contracts.common import loads_strict
    from scenelab.paths import repo_root
    from scenelab.runs_v2 import study3a_run as s3a

    repo = repo_root()
    try:
        config = s3a.Study3aConfig.model_validate(loads_strict(args.config.read_bytes()))
        needs = s3a.load_needs(repo, config)
    except (OSError, ValueError, ValidationError) as exc:
        emit({"error": f"refused: {exc}"})
        return EXIT_INVALID
    plan = s3a.schedule(needs, config.arms, config.order_seed)
    if args.action == "schedule":
        emit(
            {
                "proposals": len(plan),
                "order": [s3a.key_of(*p) for p in plan],
                "header": s3a.header_of(repo, config, plan, _frozen(config, repo)),
            }
        )
        return EXIT_OK
    if args.out is None:
        emit({"error": f"{args.action} needs --out"})
        return EXIT_INVALID
    raw = args.out.resolve()
    if args.action == "status":
        emit(s3a.status_of(raw, plan))
        return EXIT_OK
    try:
        budget = Decimal(str(args.budget_usd)) if args.budget_usd is not None else None
    except InvalidOperation:
        budget = None
    if budget is None or budget <= 0:
        emit({"error": "run needs --budget-usd, a positive US$ cap"})
        return EXIT_INVALID
    if config.mode == "study":
        refusals = s3a.lock_refusals(repo) + _build_refusals(config, repo)
        if refusals:  # refused before the raw directory is touched
            emit({"error": "refused", "refusals": refusals})
            return EXIT_INVALID
    header = s3a.header_of(repo, config, plan, _frozen(config, repo))
    try:
        summary, code = s3a.run_chunk(
            config,
            needs,
            raw,
            header,
            lambda: live_arms(raw),
            budget_usd=budget,
            max_proposals=args.max_proposals,
        )
    except s3a.RunBusy as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    emit(summary)
    return code


register(
    Command(
        "study3a",
        "Study 3a's run tool: every need in every arm, a resumable ledger, the blinded checking package.",
        _configure,
        _run,
    )
)
