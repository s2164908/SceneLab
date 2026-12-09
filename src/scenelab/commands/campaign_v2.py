"""``scenelab campaign-v2``: the stage 3 campaign harness (``runs_v2.campaign``; 06 §2, §7, §8.4).

    scenelab campaign-v2 order    --task-set T --seed 20261004 [--super-blocks N] --write ORDER
    scenelab campaign-v2 schedule --config C --out RAW          # write RAW/schedule.json, run nothing
    scenelab campaign-v2 run      --config C --out RAW --max-runs 1   # the daemon's chunk: one slot
    scenelab campaign-v2 status   --config C --out RAW          # outcome-free (06 §7)
    scenelab campaign-v2 timing   --config BURN_IN --out BURN_IN_RAW --campaign-config C   # burn-in's caps and disk
    scenelab campaign-v2 deviation  --config C --out RAW --file DEV-001.json [--dry-run]   # file a typed deviation
    scenelab campaign-v2 deviations --config C --out RAW          # the deviation log and each study's version

Exit codes: 0 the schedule is complete, 1 slots remain (the daemon runs the next chunk), 2 an invalid configuration
(the daemon pauses the campaign), 3 ATTENTION (stop and decide; the daemon pauses and raises ATTENTION).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "action",
        choices=("order", "schedule", "run", "status", "timing", "deviation", "deviations"),
    )
    parser.add_argument(
        "--config", type=Path, default=None, help="the campaign config (CampaignConfig JSON)"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="the campaign's raw directory (its ledger)"
    )
    parser.add_argument("--max-runs", type=int, default=1, help="run: slot attempts in this chunk")
    parser.add_argument("--task-set", type=Path, default=None, help="order: the task set")
    parser.add_argument("--seed", type=int, default=20261004, help="order: 06 §7's seed")
    parser.add_argument(
        "--super-blocks", type=int, default=None, help="order: Track G super-blocks kept"
    )
    parser.add_argument(
        "--burn-in",
        action="store_true",
        help="order: burn-in's order (06 §8.4): every dev prompt once, Track R in A, B x 3 and MA-verdict",
    )
    parser.add_argument(
        "--study2",
        action="store_true",
        help="order: Study 2's blocks (Prereg-2): rounds of replicates, N alternating, organisations in a seeded order",
    )
    parser.add_argument(
        "--after",
        type=Path,
        default=None,
        help="order --study2: an order file (Study 1's) whose blocks come first, unchanged",
    )
    parser.add_argument(
        "--write", type=Path, default=None, help="order: where to write the order file"
    )
    parser.add_argument(
        "--file", type=Path, default=None, help="deviation: the Deviation JSON to file (06 §8.4)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="deviation: check it and show the result, file nothing",
    )
    parser.add_argument(
        "--campaign-config",
        type=Path,
        default=None,
        help="timing: the campaign the disk projection is for",
    )


def _path(repo: Path, value: str) -> Path:
    """A config path: absolute, or relative to the repository."""
    path = Path(value)
    return path if path.is_absolute() else repo / path


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False
    ).stdout.strip()


def _load(config_path: Path) -> tuple[Any, Any, Any, Any, Path]:
    from scenelab.contracts.common import loads_strict
    from scenelab.contracts.v2.campaign import CampaignConfig, CampaignOrder, TaskSet
    from scenelab.paths import repo_root
    from scenelab.runs_v2.campaign import build_schedule

    repo = repo_root()
    config = CampaignConfig.model_validate(loads_strict(config_path.read_bytes()))
    task_set = TaskSet.model_validate(loads_strict(_path(repo, config.task_set).read_bytes()))
    order = CampaignOrder.model_validate(loads_strict(_path(repo, config.order).read_bytes()))
    return config, task_set, order, build_schedule(config, order, task_set), repo


def _frozen(config: Any, repo: Path) -> dict[str, str]:
    frozen = {
        "task_set_sha256": _sha256_file(_path(repo, config.task_set)),
        "order_sha256": _sha256_file(_path(repo, config.order)),
        "models_v2_lock_sha256": _sha256_file(repo / "config" / "models.v2.lock.json"),
    }
    if (
        config.mode == "campaign"
    ):  # burn-in may fix the harness (06 §8.4): its commit is per attempt, not frozen
        frozen["build_commit"] = _git(repo, "rev-parse", "HEAD")
        lock = repo / "config" / "runtime.v2.lock.json"
        frozen["runtime_v2_lock_sha256"] = _sha256_file(lock) if lock.is_file() else "missing"
    return frozen


def _checks(config: Any, repo: Path, raw: Path) -> list[Any]:
    from decimal import Decimal

    from scenelab.models.monthly_budget import MonthlySpendGuard
    from scenelab.runs_v2.campaign import budget_check, disk_check
    from scenelab.runs_v2.caps import USD_CAP

    checks = [
        disk_check(raw),
        budget_check(
            lambda: float(Decimal(MonthlySpendGuard.from_env().summary()["remaining_usd"])),
            float(USD_CAP),
        ),
    ]
    if config.mode == "campaign":
        checks += [_build_check(config, repo), _lock_check(repo)]
    return checks


def _build_check(config: Any, repo: Path) -> Any:
    def check() -> str | None:
        tag = _git(repo, "describe", "--exact-match", "--tags", "HEAD")
        if tag != config.build_tag:
            return (
                f"HEAD is not the campaign's build tag {config.build_tag} (found {tag or 'no tag'})"
            )
        if _git(repo, "status", "--porcelain", "--untracked-files=no"):
            return "the checkout has uncommitted changes"
        return None

    return check


def _lock_check(repo: Path) -> Any:
    def check() -> str | None:
        from scenelab.workers import shader_cache
        from scenelab.workers.runtime import load_runtime_lock
        from scenelab.workers.runtime_v2 import (
            build_runtime_v2_lock,
            load_runtime_v2_lock,
            verify_runtime_v2,
        )

        path = repo / "config" / "runtime.v2.lock.json"
        if not path.is_file():
            return (
                "no config/runtime.v2.lock.json: the campaign runs against the lock written at G3"
            )
        committed = load_runtime_v2_lock(path)
        now = build_runtime_v2_lock(
            load_runtime_lock(repo / "config" / "runtime.lock.json"),
            repo,
            shader_cache.store_root(),
        ).model_dump(mode="json")
        then = committed.model_dump(mode="json")
        differs = sorted(k for k in now if k != "gate" and now[k] != then.get(k))
        if differs:
            return f"the stage 3 runtime lock no longer matches the worker, template or store: {differs}"
        verification = verify_runtime_v2(committed, repo)
        if not verification.valid:
            return f"the worker does not verify against the stage 3 runtime lock: {[c.name for c in verification.checks if not c.passed]}"
        return None

    return check


def _deviation(args: argparse.Namespace, config: Any, slots: Any, repo: Path, raw: Path) -> int:
    """File a deviation (``deviation``) or list them (``deviations``), reading the ledger as it stands: a changed
    input makes ``run`` stop (ATTENTION) until a deviation names it."""
    from pydantic import ValidationError

    from scenelab.contracts.common import loads_strict
    from scenelab.contracts.v2.deviation import Deviation
    from scenelab.runs_v2 import campaign as harness

    path = raw / "ledger.jsonl"
    if not path.is_file():
        emit(
            {"error": f"no ledger at {path}: a deviation is filed into a running campaign's ledger"}
        )
        return EXIT_INVALID
    ledger = harness.CampaignLedger.read(path)
    if args.action == "deviations":
        emit(
            {
                "deviations": [
                    d.model_dump(mode="json", by_alias=True) for d in ledger.deviations()
                ],
                "study_versions": {s: ledger.study_version(s) for s in ("S1", "S2", "S3b")},
            }
        )
        return EXIT_OK
    if args.file is None:
        emit({"error": "deviation needs --file"})
        return EXIT_INVALID
    try:
        deviation = Deviation.model_validate(loads_strict(args.file.read_bytes()))
        with contextlib.nullcontext() if args.dry_run else harness.campaign_owner(raw):
            # filed under the owner lock: never into a ledger a running chunk is writing
            result = harness.file_deviation(
                harness.CampaignLedger.read(path) if not args.dry_run else ledger,
                harness.ledger_header(config, _frozen(config, repo), slots),
                deviation,
                mode=config.mode,
                slots=slots,
                root=repo,
                dry_run=args.dry_run,
            )
    except harness.CampaignBusy as exc:
        emit({"error": f"deviation refused: {exc}"})
        return EXIT_INVALID
    except (OSError, ValueError, ValidationError) as exc:
        emit({"error": f"deviation refused: {exc}"})
        return EXIT_INVALID
    emit(result)
    return EXIT_OK


def _study2_order(args: argparse.Namespace, task_set: Any, harness: Any) -> int:
    from scenelab.contracts.v2.campaign import CampaignOrder

    if args.burn_in or args.super_blocks is not None:
        emit({"error": "order --study2 takes neither --burn-in nor --super-blocks"})
        return EXIT_INVALID
    try:
        blocks = harness.build_study2_order(task_set.tasks, seed=args.seed)
        before: list[Any] = []
        if args.after is not None:
            base = CampaignOrder.model_validate_json(args.after.read_bytes())
            if base.seed != args.seed:
                raise ValueError(f"{args.after} has seed {base.seed}, not {args.seed}")
            if any(b.study == "S2" for b in base.blocks):
                raise ValueError(f"{args.after} already holds Study 2 blocks")
            before = list(base.blocks)
    except (OSError, ValueError) as exc:
        emit({"error": f"order refused: {exc}"})
        return EXIT_INVALID
    order = CampaignOrder(seed=args.seed, blocks=[*before, *blocks])
    args.write.write_text(
        json.dumps(order.model_dump(mode="json"), indent=1) + "\n", encoding="utf-8"
    )
    emit(
        {
            "order": str(args.write),
            "blocks": len(order.blocks),
            "study2_blocks": len(blocks),
            "study2_runs": sum(len(b.cells) for b in blocks),
            "sha256": order.sha256(),
        }
    )
    return EXIT_OK


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.v2.campaign import TaskSet
    from scenelab.paths import var_dir
    from scenelab.runs_v2 import campaign as harness
    from scenelab.runs_v2.campaign_runners import worker_runners

    if args.action == "order":
        if args.task_set is None or args.write is None:
            emit({"error": "order needs --task-set and --write"})
            return EXIT_INVALID
        task_set = TaskSet.model_validate_json(args.task_set.read_bytes())
        if args.study2:
            return _study2_order(args, task_set, harness)
        try:
            order = harness.build_order(
                task_set.tasks,
                seed=args.seed,
                track_g_super_blocks=args.super_blocks,
                burn_in=args.burn_in,
            )
        except ValueError as exc:
            emit({"error": f"order refused: {exc}"})
            return EXIT_INVALID
        args.write.write_text(
            json.dumps(order.model_dump(mode="json"), indent=1) + "\n", encoding="utf-8"
        )
        emit({"order": str(args.write), "blocks": len(order.blocks), "sha256": order.sha256()})
        return EXIT_OK
    if args.config is None or args.out is None:
        emit({"error": f"{args.action} needs --config and --out"})
        return EXIT_INVALID
    try:
        config, task_set, _, slots, repo = _load(args.config)
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid campaign: {exc}"})
        return EXIT_INVALID
    raw = args.out.resolve()
    if args.action == "schedule":
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "schedule.json").write_text(
            json.dumps([s.model_dump(mode="json") for s in slots], indent=1) + "\n",
            encoding="utf-8",
        )
        emit(
            {
                "scheduled": len(slots),
                "schedule_sha256": harness.schedule_sha256(slots),
                "projected_jobs": harness.projected_jobs(slots),
            }
        )
        return EXIT_OK
    if args.action in ("deviation", "deviations"):
        return _deviation(args, config, slots, repo, raw)
    runners = worker_runners(config, task_set, repo, raw)
    if args.action == "run":
        missing = sorted(
            {f"{s.kind}:{s.arm or s.cell or ''}" for s in slots if runners.for_slot(s) is None}
        )
        if missing:  # refused before the ledger is touched
            emit(
                {"error": f"no runner yet for {missing} (runs_v2/campaign_runners.py's TODO list)"}
            )
            return EXIT_INVALID
    header = harness.ledger_header(config, _frozen(config, repo), slots)
    if args.action == "run":
        try:
            # X4 under the v2 harness: one process owns the ledger and the run directories while it runs
            with harness.campaign_owner(raw):
                try:
                    ledger = harness.CampaignLedger.open(raw / "ledger.jsonl", header)
                except harness.LedgerMismatch as exc:
                    emit({"attention": str(exc)})
                    return harness.EXIT_ATTENTION
                summary, code = harness.run_campaign(
                    config,
                    slots,
                    ledger,
                    runners,
                    raw,
                    max_runs=args.max_runs,
                    checks=_checks(config, repo, raw),
                    today=date.today(),
                    workspaces=var_dir() / "ws",  # where the suite prepares the jobs' workspaces
                )
        except harness.CampaignBusy as exc:  # refused before anything is touched
            emit({"error": str(exc)})
            return EXIT_INVALID
        emit(summary)
        return code
    try:
        ledger = harness.CampaignLedger.open(raw / "ledger.jsonl", header)
    except harness.LedgerMismatch as exc:
        emit({"attention": str(exc)})
        return harness.EXIT_ATTENTION
    if args.action == "status":
        emit(harness.status(slots, ledger, paired=harness.is_paired(task_set.tasks)))
        return EXIT_OK
    if args.campaign_config is None:  # timing
        emit({"error": "timing needs --campaign-config (the campaign the disk projection is for)"})
        return EXIT_INVALID
    _, _, _, campaign_slots, _ = _load(args.campaign_config)
    free = shutil.disk_usage(raw).free
    emit(harness.timing_report(ledger, campaign_slots, free))
    return EXIT_OK


register(
    Command(
        "campaign-v2",
        "The stage 3 campaign harness: order, schedule, run (one slot per daemon chunk), status, burn-in timing.",
        _configure,
        _run,
    )
)
