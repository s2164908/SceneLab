"""Shared builders for the T07 planning tests: scripted model outputs written by hand.

The goal phrases below are deliberately *not* read from ``fixtures/goals/pipe20.json``: the tests
exercise the compiler against an independently written "perfect model" answer for the benchmark
prompt.  Everything here is a fixed fake; none of it is live-provider evidence.
"""

from __future__ import annotations

import copy
import json
import logging
from collections.abc import Callable
from typing import Any

from scenelab.contracts.agents import MAX_OUTPUT_TOKENS, AgentRole, ModelPort
from scenelab.contracts.common import loads_strict
from scenelab.contracts.goals import (
    HARD_GATES,
    RANK_WEIGHTS,
    GoalSpec,
    HardGateMetric,
    SoftMetric,
    fixture_prompt,
)
from scenelab.paths import fixtures_dir

BENCHMARK_PROMPT = fixture_prompt("pipe20")

# Which part of the benchmark prompt motivates each global hard gate.
GATE_PHRASES: dict[HardGateMetric, str] = {
    HardGateMetric.COMPILE_OK: "the scene must be executable and testable in Unity",
    HardGateMetric.MISSING_SCRIPT_COUNT: "the scene must be executable and testable in Unity",
    HardGateMetric.REQUIRED_OBJECTS_PRESENT: "Provide three views",
    HardGateMetric.EDITMODE_TESTS_PASSED: "the scene must be executable and testable in Unity",
    HardGateMetric.PLAYMODE_TESTS_PASSED: "the scene must be executable and testable in Unity",
    HardGateMetric.PIPE_LENGTH_M: "20 metres long",
    HardGateMetric.ROBOT_MAX_Z_M: "out of the far opening",
    HardGateMetric.GOAL_REACHED_TIME_S: "within 30 seconds",
    HardGateMetric.WALL_CONTACT_COUNT: "without touching the pipe walls",
    HardGateMetric.MAX_WALL_PENETRATION_M: "without touching the pipe walls",
    HardGateMetric.MIN_ENVELOPE_CLEARANCE_M: "at least 5 cm of clearance",
    HardGateMetric.UNHANDLED_EXCEPTION_COUNT: "the scene must be executable and testable in Unity",
    HardGateMetric.FIXED_TIMESTEP_S: "the scene must be executable and testable in Unity",
    HardGateMetric.EVIDENCE_COMPLETE: "Provide three views",
}

PREFERENCE_PHRASES: dict[SoftMetric, tuple[str, str]] = {
    SoftMetric.PROMPT_ADHERENCE: ("Build a Unity URP scene", "The scene matches the request."),
    SoftMetric.LIGHTING_CONTRAST: (
        "clearly brighter than the pipe interior",
        "The far opening is clearly brighter than the pipe interior.",
    ),
    SoftMetric.EXPECTED_VIEW_ROBOT_VISIBILITY: (
        "a chase camera following the robot",
        "The robot is visible in the views where it is expected.",
    ),
    SoftMetric.COMPOSITION: ("Provide three views", "The three views are well composed."),
    SoftMetric.MATERIAL_PLAUSIBILITY: ("dark metallic pipe", "The pipe reads as dark metal."),
}


def span_of(prompt: str, phrase: str) -> dict[str, int]:
    at = prompt.index(phrase)
    return {"start": at, "end": at + len(phrase)}


def good_constraint(prompt: str, metric: HardGateMetric) -> dict[str, Any]:
    """What a faithful model emits: the global gate copied exactly, plus the motivating span."""
    gate = HARD_GATES[metric]
    return {
        "constraint_id": f"hc_{metric.value}",
        "metric": metric.value,
        "operator": gate.operator,
        "target": gate.target,
        "tolerance": gate.tolerance,
        "unit": gate.unit,
        "source_span": span_of(prompt, GATE_PHRASES[metric]),
    }


def good_preferences(prompt: str) -> list[dict[str, Any]]:
    return [
        {
            "preference_id": f"sp_{metric.value}",
            "description": description,
            "metric": metric.value,
            "target": 1.0,
            "weight": RANK_WEIGHTS[metric],
            "source_span": span_of(prompt, phrase),
        }
        for metric, (phrase, description) in PREFERENCE_PHRASES.items()
    ]


def good_goal_draft(prompt: str = BENCHMARK_PROMPT, *, uncertainties: list[dict] | None = None):
    """A complete, correct GoalDraft for ``prompt`` (every hard gate, five preferences)."""
    return {
        "hard_constraints": [good_constraint(prompt, m) for m in HardGateMetric],
        "soft_preferences": good_preferences(prompt),
        "uncertainties": list(uncertainties or []),
    }


def ros_question(prompt: str, phrase: str = "ROS 2") -> dict[str, Any]:
    return {
        "question_id": "q_ros_integration",
        "text": "ROS integration is requested but is outside the supported scope; deferred.",
        "kind": "deferred_scope",
        "source_span": span_of(prompt, phrase),
    }


def reference_scene_raw() -> dict[str, Any]:
    """The canonical reference scene as raw JSON (what a perfect planner would emit)."""
    return loads_strict((fixtures_dir() / "scenes" / "pipe20.json").read_text(encoding="utf-8"))


def scene_with(**edits: Any) -> dict[str, Any]:
    """The reference scene with dotted-path edits, for example ``scene_with(**{"pipe.inner_radius_m": 9})``."""
    raw = copy.deepcopy(reference_scene_raw())
    for dotted, value in edits.items():
        node: Any = raw
        *parents, last = dotted.split(".")
        for part in parents:
            node = node[int(part)] if isinstance(node, list) else node[part]
        if isinstance(node, list):
            node[int(last)] = value
        else:
            node[last] = value
    return raw


def reference_goal(prompt: str = BENCHMARK_PROMPT) -> GoalSpec:
    from scenelab.contracts.goals import compile_goal_contract

    return compile_goal_contract(prompt, "pipe20")


# --- the DEC-3 live calibration harness (exercised offline against the mock provider) ----------------
def gateway_attempts(records: list[logging.LogRecord]) -> list[int]:
    """The ``attempts`` the gateway logged for each settled call (1 means no schema repair)."""
    out: list[int] = []
    for record in records:
        message = record.getMessage()
        if record.name == "scenelab.models.gateway" and message.startswith("model_call "):
            out.append(int(json.loads(message[len("model_call ") :])["attempts"]))
    return out


def run_calibration(
    gateway: ModelPort,
    *,
    calls_per_role: int,
    make_context: Callable[..., Any],
    prompt: str = BENCHMARK_PROMPT,
) -> list[dict[str, Any]]:
    """Run the real goal-compiler and planner prompts ``calls_per_role`` times each.

    Returns one observation per call (tokens, latency, cost, cap).  The caller decides which
    gateway to pass: a live one for the DEC-3 calibration, a mock one for the offline self-test.
    """
    from scenelab.agents.goal_compiler import GoalCompiler
    from scenelab.agents.planner import ScenePlanner

    observations: list[dict[str, Any]] = []
    compiler, planner = GoalCompiler(gateway), ScenePlanner(gateway)
    for i in range(calls_per_role):
        compiled = compiler.compile_with_provenance(
            prompt, make_context(AgentRole.GOAL_COMPILER, f"calibrate-goal-{i}")
        )
        proposed = planner.propose_with_provenance(
            compiled.goal, [], make_context(AgentRole.PLANNER, f"calibrate-plan-{i}")
        )
        for role, provenance in (
            (AgentRole.GOAL_COMPILER, compiled.provenance),
            (AgentRole.PLANNER, proposed.provenance),
        ):
            call = provenance.model
            assert call is not None, "a calibration call must come from the model, not a fallback"
            observations.append(
                {
                    "role": role.value,
                    "iteration": i,
                    "model_id": call.model_id,
                    "output_tokens": call.output_tokens,
                    "input_tokens": call.input_tokens,
                    "latency_ms": call.latency_ms,
                    "actual_cost_usd": call.actual_cost_usd,
                    "locked_output_cap": MAX_OUTPUT_TOKENS[role],
                    "prompt_template_sha256": provenance.prompt_template_sha256,
                }
            )
    return observations
