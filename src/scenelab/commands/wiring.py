"""Shared command wiring: the database URL, a budget cap, the Unity executor, the live gateway, the
ledger run that holds a run-less command's spend and verified bundles.  The run-driving commands
(``run``, ``defect-repair``, ``benchmark``) and the live probes (``calibrate-vision``,
``search-canary``) build on these so each states its own policy once and only once.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from scenelab.contracts.runs import Condition

BUDGET_CEILING_USD = 10.0


def add_runtime_arguments(parser: argparse.ArgumentParser) -> None:
    """The flags every command that drives the pipeline accepts."""
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--executor",
        default="simulated",
        choices=["simulated", "unity"],
        help="simulated is an offline mechanism demo; unity runs the real editor",
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument(
        "--live",
        action="store_true",
        help="use the locked provider roles instead of the offline model (needs --executor unity)",
    )
    parser.add_argument("--keep-workspaces", action="store_true")
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=None,
        help="per-run inference cap (default and ceiling: config/policy.yaml)",
    )


def check_runtime_arguments(args: argparse.Namespace) -> str | None:
    """The first problem with the shared flags, or None."""
    if args.budget_usd is not None and not 0 < args.budget_usd <= BUDGET_CEILING_USD:
        return f"--budget-usd must be in (0, {BUDGET_CEILING_USD:g}]; the policy ceiling is US$10"
    if args.live and args.executor != "unity":
        return "--live requires --executor unity (simulated evidence is never accepted)"
    return None


def announce_run(run_id: UUID) -> None:
    """Print a run's id to stderr as soon as the run exists, so it can be watched (``GET
    /v1/runs/{run_id}``) or recovered while it runs; stdout keeps only the final JSON."""
    import json
    import sys

    print(json.dumps({"run_created": str(run_id)}), file=sys.stderr, flush=True)


def database_url(args: argparse.Namespace) -> str | None:
    return args.database_url or os.environ.get("DATABASE_URL")


def build_unity_executor(args: argparse.Namespace) -> Any:
    from scenelab.workers.unity_executor import UnityExecutor

    return UnityExecutor(args.runtime_lock, keep_workspace=args.keep_workspaces)


def build_live_gateway(engine: Any) -> Any:
    from scenelab.models.gateway import build_gateway
    from scenelab.models.ledger_postgres import PostgresInvocationLedger
    from scenelab.models.registry import load_models_lock

    return build_gateway(load_models_lock(), PostgresInvocationLedger(engine), live=True)


def open_spend_run(
    url: str, *, budget_usd: float, policy: Any, condition: Condition, purpose: str
) -> tuple[Any, UUID, Any]:
    """The live gateway and a never-driven ledger run whose budget row caps and records its spend.

    For a live command that drives no pipeline run (``calibrate-vision``, ``search-canary``): every
    call reserves against the run row's ``inference_usd`` under the row lock and settles into
    ``agent_invocations``, exactly as a driven run's calls do, so its spend sits in the same ledger.
    ``purpose`` prefixes the run's idempotency key. Returns ``(model, run_id, engine)``; the caller
    disposes the engine.
    """
    from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
    from scenelab.eval.pipeline_support import scene_fixture_prompt
    from scenelab.storage.database import create_database_engine
    from scenelab.storage.repository import RunRepository

    engine = create_database_engine(url)
    try:
        model = build_live_gateway(engine)
        view = RunRepository(engine, policy=policy).create_run(
            RunRequest(
                prompt=scene_fixture_prompt(),
                benchmark_fixture="pipe20",
                condition=condition,
                seed=11,
                budget=BudgetLimits(inference_usd=budget_usd),
            ),
            Caller(caller_id="operator-cli", role=CallerRole.OPERATOR),
            f"{purpose}-{uuid4().hex[:12]}",
        )
    except Exception:
        engine.dispose()
        raise
    return model, view.run_id, engine


def run_artifact_store(engine: Any, run_id: UUID, explicit: Path | None) -> Any:
    """The store that holds a run's evidence: ``--store`` when given, else the root the run recorded
    when its driver first took it (``<out>/store`` for ``run``, ``reference`` and ``defect-repair``),
    else ``var/store``.  A recorded root that is gone is not recreated: the default store is used and
    the evidence check names what is missing.
    """
    from sqlalchemy.orm import Session

    from scenelab.paths import var_dir
    from scenelab.storage.artifacts import LocalArtifactStore
    from scenelab.storage.models import RunRow

    if explicit is not None:
        return LocalArtifactStore(explicit)
    with Session(engine) as tx:
        row = tx.get(RunRow, run_id)
        recorded = row.artifact_store_root if row is not None else None
    if recorded and Path(recorded).is_absolute() and Path(recorded).is_dir():
        return LocalArtifactStore(Path(recorded))
    return LocalArtifactStore(var_dir() / "store")


def export_verified_bundle(
    engine: Any, store: Any, run_id: Any, target: Path, *, allow_simulated: bool = False
) -> dict[str, object]:
    """Export one run's reproducible bundle and re-verify it from the bytes on disk.

    A failed run still exports (a partial bundle); an export error is recorded, never raised.
    ``allow_simulated`` lets an offline run's bundle verify structurally; simulated evidence is
    still never an accepted result.
    """
    from scenelab.contracts.errors import SceneLabError
    from scenelab.orchestration.bundle import export_bundle, verify_bundle
    from scenelab.storage.artifacts import StoreReader

    try:
        bundle = export_bundle(
            engine, run_id, target, reader=StoreReader(store), include_evidence=True
        )
        verification = verify_bundle(
            target, require_evidence=False, allow_simulated=allow_simulated
        )
    except (SceneLabError, OSError) as exc:
        return {"run_id": str(run_id), "error": str(exc)[:300]}
    return {
        "run_id": str(run_id),
        "path": str(target),
        "accepted": bundle["accepted"],
        "bundle_sha256": bundle["bundle_sha256"],
        "verified": verification.ok,
        "problems": verification.problems,
    }
