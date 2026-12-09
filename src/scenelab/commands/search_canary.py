"""``scenelab search-canary``: one bounded retrieval, optionally with a budgeted model query.

Without ``--live`` the query is the question text (no model, no database, no spend). With ``--live``
the locked search role writes the query, as it does in ``scenelab run --search``; its call goes
through the live gateway on the PostgreSQL invocation ledger and reserves against a never-driven
ledger run whose budget is ``--budget-usd``, so a canary's spend is capped and recorded in
``agent_invocations`` like every other live command's.
"""

from __future__ import annotations

import argparse
import json
import math
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import BUDGET_CEILING_USD, database_url, open_spend_run


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--question", required=True)
    parser.add_argument("--out", type=Path, default=Path("artifacts/search-canary"))
    parser.add_argument("--timeout-s", type=float, default=60.0)
    parser.add_argument(
        "--live",
        action="store_true",
        help="let the locked search role write the query (spends; needs DATABASE_URL)",
    )
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=0.50,
        help="inference cap of the --live ledger run (default US$0.50)",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="the ledger that records --live spend (default: DATABASE_URL)",
    )


def _spend(engine: Any, run_id: uuid.UUID) -> dict[str, object]:
    """What the ledger run recorded: settled spend and one entry per invocation."""
    from scenelab.models.ledger_postgres import PostgresInvocationLedger

    ledger = PostgresInvocationLedger(engine)
    spent, _ = ledger.usage(run_id)
    return {
        "inference_usd": float(spent),
        "invocations": [
            {
                "invocation_id": str(record.invocation_id),
                "role": record.role.value,
                "model_id": record.model_id,
                "status": record.status.value,
                "reserved_usd": float(record.reserved_usd),
                "actual_usd": float(record.actual_usd or 0),
                "input_tokens": record.input_tokens,
                "output_tokens": record.output_tokens,
                "prompt_hash": record.prompt_hash,
            }
            for record in ledger.records(run_id)
        ],
    }


def _check(args: argparse.Namespace, policy: Any) -> str | None:
    """The first problem with the flags, or None; nothing is created or sent before it passes."""
    if not args.question.strip():
        return "--question must not be empty"
    if not math.isfinite(args.timeout_s) or args.timeout_s <= 0:
        return "--timeout-s must be finite and positive"
    if args.timeout_s > policy.budget_ceiling.wall_time_s:
        return "--timeout-s exceeds the operator policy wall-time ceiling"
    if args.live:
        ceiling = min(BUDGET_CEILING_USD, policy.budget_ceiling.inference_usd)
        if not 0 < args.budget_usd <= ceiling:
            return f"--budget-usd must be in (0, {ceiling:g}], the operator policy ceiling"
        if not database_url(args):
            return "DATABASE_URL is required for --live (or pass --database-url)"
    return None


def _finish(
    args: argparse.Namespace,
    payload: dict[str, object],
    spend: tuple[Any, uuid.UUID] | None,
    summary: dict[str, object] | None = None,
) -> None:
    if spend is not None:
        engine, run_id = spend
        payload["ledger_run_id"] = str(run_id)
        payload.update(_spend(engine, run_id))
    (args.out / "search-canary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    emit(payload if summary is None else summary)


def _run(args: argparse.Namespace) -> int:
    from scenelab.agents.search import HttpSearchFetcher, SearchAgent
    from scenelab.contracts.goals import Question
    from scenelab.models.redact import redact
    from scenelab.policy import load_policy

    try:
        policy = load_policy()
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid operator policy: {exc}"})
        return EXIT_INVALID
    problem = _check(args, policy)
    if problem is not None:
        emit({"error": problem})
        return EXIT_INVALID
    question = Question(question_id="q_canary", text=args.question[:500])
    args.out.mkdir(parents=True, exist_ok=True)
    payload: dict[str, object] = {
        "schema_version": "1.0",
        "question": question.text,
        "mode": "live" if args.live else "deterministic",
        "retrieved_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    if not args.live:
        agent = SearchAgent(None, HttpSearchFetcher())
        return _search(args, payload, None, agent, question, uuid.uuid4(), policy.policy_version)
    payload["budget_usd"] = args.budget_usd
    try:
        model, run_id, engine = open_spend_run(
            str(database_url(args)),
            budget_usd=args.budget_usd,
            policy=policy,
            condition="E",
            purpose="search-canary",
        )
    except Exception as exc:
        payload.update(status="unavailable", error=redact(f"live gateway unavailable: {exc}"))
        _finish(args, payload, None)
        return EXIT_FAILURE
    try:
        payload["models_lock_sha256"] = model.lock.table_sha256
        agent = SearchAgent(model, HttpSearchFetcher())
        return _search(
            args, payload, (engine, run_id), agent, question, run_id, policy.policy_version
        )
    finally:
        engine.dispose()


def _search(
    args: argparse.Namespace,
    payload: dict[str, object],
    spend: tuple[Any, uuid.UUID] | None,
    agent: Any,
    question: Any,
    run_id: uuid.UUID,
    policy_version: str,
) -> int:
    from scenelab.agents.search import SearchUnavailableError
    from scenelab.contracts.agents import AgentRole, InvocationContext
    from scenelab.contracts.errors import BudgetExhaustedError

    context = InvocationContext(
        run_id=run_id,
        agent_role=AgentRole.SEARCH,
        idempotency_key="search-canary",
        policy_version=policy_version,
        max_output_tokens=1024,
        deadline_at=datetime.now(UTC) + timedelta(seconds=args.timeout_s),
    )
    payload["allowlist"] = agent.allowed_domains
    payload["search"] = agent.frozen_inputs()
    try:
        results = agent.resolve(question, context)
    except SearchUnavailableError as exc:
        payload["status"] = "unavailable"
        payload["error"] = exc.message
        if exc.diagnostics:
            # The query sent and each transport's answer (status or exception class), so a
            # throttled endpoint can be told from a rejected query.
            payload["detail"] = exc.diagnostics
        _finish(args, payload, spend)
        return EXIT_FAILURE
    except BudgetExhaustedError as exc:
        # The ledger run's cap refused the call that writes the query: a budget outcome, with the
        # cap that refused it, never an unavailable search.
        payload.update(status="budget_stopped", error_code=str(exc.code), error=exc.message)
        payload["budget_detail"] = {"cap": exc.cap} | {
            name: value
            for name, value in (("observed", exc.observed), ("limit", exc.limit))
            if isinstance(value, int | float)
        }
        _finish(args, payload, spend)
        return EXIT_FAILURE
    payload["status"] = "passed"
    payload["results"] = [result.model_dump(mode="json") for result in results]
    payload["stale_cache_used"] = agent.last_cache_stale
    if agent.last_detail:
        # The query sent and which transport answered, as a failure records them: a passing canary
        # then shows the query the search role wrote and whether SearXNG (DEC-18) found the sources.
        payload["detail"] = agent.last_detail
    summary: dict[str, object] = {
        "status": "passed",
        "mode": payload["mode"],
        "out": str(args.out / "search-canary.json"),
        "results": [
            {"url": result.url, "publisher": result.publisher, "citation_id": result.citation_id}
            for result in results
        ],
    }
    _finish(args, payload, spend, summary)
    return EXIT_OK


register(
    Command(
        "search-canary",
        "Retrieve at most three cited primary sources for one question (T12).",
        _configure,
        _run,
    )
)
