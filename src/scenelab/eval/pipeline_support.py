"""Shared offline wiring for the evaluation harnesses: simulated executor, policy, goal stub."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scenelab.agents.goal_compiler import CompiledGoal, reference_goal
from scenelab.agents.planner import ProposedScene, load_reference_scene
from scenelab.agents.provenance import AgentProvenance
from scenelab.contracts.agents import AgentRole
from scenelab.contracts.scene import ScenePatch, apply_scene_patch
from scenelab.orchestration.pipeline import RunPipeline, simulated_executor
from scenelab.policy import Policy, load_policy
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader

REPO = Path(__file__).resolve().parents[3]


def simulation_policy() -> Policy:
    """The evaluation policy: simulated evidence is allowed *explicitly* for offline harnesses."""
    policy = load_policy()
    return policy.model_copy(
        update={"security": policy.security.model_copy(update={"allow_simulated_evidence": True})}
    )


class ReferenceGoalStub:
    """Deterministic goal source for offline harnesses (T07's live compiler is tested separately)."""

    def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> CompiledGoal:
        return reference_goal(
            prompt,
            fixture_id,
            reason="offline evaluation harness reference goal",
            idempotency_key=context.idempotency_key,
        )


def reference_goal_stub() -> ReferenceGoalStub:
    return ReferenceGoalStub()


class OfflinePlanner:
    """Deterministic initial candidates for offline runs: lighting variants of the reference scene.

    There is no model behind it, so every proposal is recorded as a fallback with its reason; it
    exists to exercise ranking and branching offline, never to stand in for the live planner.
    """

    # entry_proxy_intensity of variant 1..3 (the reference scene is variant 1)
    INTENSITIES = (800.0, 1000.0, 1200.0)

    def propose_or_reference(
        self,
        goal: Any,
        evidence: list[str],
        context: Any,
        *,
        fixture_id: str,
        variant: tuple[int, int] | None = None,
    ) -> ProposedScene:
        del evidence
        scene = load_reference_scene(fixture_id)
        adjustments: list[str] = []
        index = 0 if variant is None else min(variant[0], len(self.INTENSITIES)) - 1
        if index > 0 and fixture_id == "pipe20":
            scene = apply_scene_patch(
                scene,
                [
                    ScenePatch(
                        op="replace",
                        json_pointer="/lighting/entry_proxy_intensity",
                        value=self.INTENSITIES[index],
                    )
                ],
            )
            adjustments.append(f"lighting variant {index + 1}")
        provenance = AgentProvenance(
            role=AgentRole.PLANNER,
            idempotency_key=context.idempotency_key,
            output_sha256=scene.sha256(),
            fallback=True,
            fallback_reason="offline harness: a deterministic variant of the reference scene",
            reference_fixture=fixture_id,
            system_adjustments=adjustments,
            warnings=["the offline planner does not interpret the goal"],
        )
        return ProposedScene(scene, provenance)


def scene_fixture_prompt() -> str:
    payload = json.loads((REPO / "fixtures" / "goals" / "pipe20.json").read_text(encoding="utf-8"))
    return str(payload["prompt"])


def build_pipeline(
    engine: Any,
    model: Any,
    *,
    policy: Policy | None = None,
    store: Any = None,
    workspace_root: Path | None = None,
    repository: Any = None,
    goal_compiler: Any = None,
    initial_specs: Any = None,
    executor: Any = None,
    **kwargs: Any,
) -> RunPipeline:
    """A RunPipeline wired to the simulated executor and the evaluation policy.

    The visual gate follows the policy: a policy that refuses simulated evidence (every real run)
    is judged by the frozen V, a simulation policy by the interim rule (``visual_gate_hashes``),
    unless the caller passes the hashes itself.
    """
    from scenelab.agents.visual_gate import visual_gate_hashes

    resolved = policy or simulation_policy()
    store = store if store is not None else InMemoryArtifactStore()
    if "rubric_sha256" not in kwargs and "calibration_sha256" not in kwargs:
        rubric, calibration = visual_gate_hashes(resolved)
        kwargs = {**kwargs, "rubric_sha256": rubric, "calibration_sha256": calibration}
    return RunPipeline(
        engine,
        model=model,
        executor=executor or simulated_executor,
        policy=resolved,
        repository=repository,
        store=store,
        reader=StoreReader(store),
        goal_compiler=goal_compiler or ReferenceGoalStub(),
        initial_specs=initial_specs,
        workspace_root=workspace_root,
        **kwargs,
    )
