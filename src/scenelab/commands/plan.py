"""``scenelab plan``: compile the benchmark goal and propose a typed scene (plan T07)."""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--fixture", default="pipe20")
    parser.add_argument("--out", type=Path, default=Path("artifacts/planning/scene.json"))
    parser.add_argument(
        "--live",
        action="store_true",
        help="use the locked provider instead of the reference mapping",
    )
    parser.add_argument("--budget-usd", type=float, default=0.50)


def _fixture_prompt(fixture_id: str) -> str:
    from scenelab.paths import fixtures_dir

    payload = json.loads(
        (fixtures_dir() / "goals" / f"{fixture_id}.json").read_text(encoding="utf-8")
    )
    return str(payload["prompt"])


def _run(args: argparse.Namespace) -> int:
    from scenelab.agents.goal_compiler import GoalCompiler, reference_goal
    from scenelab.agents.planner import ScenePlanner, reference_scene
    from scenelab.agents.reference import validate_fixture_id
    from scenelab.contracts.agents import MAX_OUTPUT_TOKENS, AgentRole, InvocationContext
    from scenelab.policy import load_policy

    try:
        fixture_id = validate_fixture_id(args.fixture)
        prompt = _fixture_prompt(fixture_id)
        policy = load_policy()
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        emit({"error": f"invalid fixture or policy: {exc}"})
        return EXIT_INVALID
    run_id = uuid.uuid4()
    deadline = datetime.now(UTC) + timedelta(minutes=10)
    key = f"cli-plan-{fixture_id}"
    goal_context = InvocationContext(
        run_id=run_id,
        agent_role=AgentRole.GOAL_COMPILER,
        idempotency_key=f"{key}-goal",
        policy_version=policy.policy_version,
        max_output_tokens=MAX_OUTPUT_TOKENS[AgentRole.GOAL_COMPILER],
        deadline_at=deadline,
    )
    plan_context = InvocationContext(
        run_id=run_id,
        agent_role=AgentRole.PLANNER,
        # One key per call: under one run id a shared key made the planner replay the goal
        # compiler's stored answer (and fall back on a GoalSpec that is not a SceneSpec).
        idempotency_key=f"{key}-scene",
        policy_version=policy.policy_version,
        max_output_tokens=MAX_OUTPUT_TOKENS[AgentRole.PLANNER],
        deadline_at=deadline,
    )
    if args.live:
        if args.budget_usd <= 0:
            emit({"error": "--budget-usd must be positive"})
            return EXIT_INVALID
        try:
            from scenelab.models.gateway import build_gateway
            from scenelab.models.ledger import InMemoryInvocationLedger
            from scenelab.models.registry import load_models_lock

            gateway = build_gateway(
                load_models_lock(), InMemoryInvocationLedger(str(args.budget_usd)), live=True
            )
        except Exception as exc:  # credential/price-table refusal is an execution failure
            emit({"error": f"live gateway is unavailable: {exc}"})
            return EXIT_FAILURE
        reason = "cli: live gateway call"
        compiler = GoalCompiler(gateway, policy=policy)
        planner = ScenePlanner(gateway)
        compiled = compiler.compile_or_reference(prompt, goal_context, fixture_id=fixture_id)
        proposed = planner.propose_or_reference(
            compiled.goal, [], plan_context, fixture_id=fixture_id
        )
    else:
        reason = "cli: deterministic reference mapping (no model call)"
        compiled = reference_goal(prompt, fixture_id, reason=reason, idempotency_key=key)
        proposed = reference_scene(compiled.goal, fixture_id, reason=reason, idempotency_key=key)
    payload = {
        "schema_version": "1.0",
        "fixture_id": fixture_id,
        "mode": "live" if args.live else "reference",
        "policy_version": policy.policy_version,
        "policy_sha256": policy.policy_sha256,
        "prompt_sha256": compiled.goal.prompt_sha256,
        "goal_sha256": compiled.goal.sha256(),
        "scene_sha256": proposed.scene.sha256(),
        "fallback": compiled.provenance.fallback or proposed.provenance.fallback,
        "goal_provenance": compiled.provenance.model_dump(mode="json"),
        "scene_provenance": proposed.provenance.model_dump(mode="json"),
        "goal": compiled.goal.model_dump(mode="json"),
        "scene": proposed.scene.model_dump(mode="json"),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    emit(
        {
            "out": str(args.out),
            "fixture_id": fixture_id,
            "mode": payload["mode"],
            "goal_sha256": payload["goal_sha256"],
            "scene_sha256": payload["scene_sha256"],
            "fallback": payload["fallback"],
        }
    )
    return EXIT_OK


register(
    Command(
        "plan",
        "Compile the benchmark goal and propose a validated typed scene (T07).",
        _configure,
        _run,
    )
)
