"""Construct the live Stage 3.1 pipeline from the frozen model lock.

All model calls pass through one order: provider -> hard per-evaluation cap -> append-only resume
cache. The monthly guard remains the outer process-wide limit. Unity execution passes through a
caller-supplied verifier; no command accepts Unity's own verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from scenelab.paths import repo_root
from scenelab.runs_v2.provider import (
    ProviderModelCall,
    adapter_for,
    jsonl_io_sink,
    jsonl_sink,
)
from scenelab.stage31.compile import GoalCompiler
from scenelab.stage31.contracts import goal_model, scene_model
from scenelab.stage31.execute import EvidenceVerifier, UnityV3Executor
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.loop import EvaluationRunner
from scenelab.stage31.model_io import CachedModelCall, ProviderOutcomeCall
from scenelab.stage31.model_lock import (
    HardCapModelCall,
    check_model_lock,
    load_model_lock,
)
from scenelab.stage31.plan import SceneEvolver, ScenePlanner
from scenelab.stage31.pool_guard import PooledSpendGuard
from scenelab.stage31.runtime_lock_v3 import LOCK_PATH as RUNTIME_V3_LOCK_PATH


@dataclass(frozen=True)
class PipelineBundle:
    runner: EvaluationRunner
    provider: ProviderModelCall
    hard_cap: HardCapModelCall
    cache: CachedModelCall


def _reply_schema(model: Any, *, system_fields: tuple[str, ...]) -> dict[str, Any]:
    schema = model.model_json_schema()
    properties = schema.get("properties", {})
    for field in system_fields:
        properties.pop(field, None)
    schema["required"] = [
        field for field in schema.get("required", []) if field not in system_fields
    ]
    return schema


def scene_template_catalogue(task: Any, goal: Any) -> dict[str, Any]:
    """The planner's catalogue block: a valid template SceneSpecV3 for the goal's capability.

    The planner returns a complete SceneSpecV3 (plan section 9 budgets about 20k output tokens for
    it).  Handing it the capability's template, built by code, is what makes that possible; with an
    empty catalogue the live model had nothing to adapt and answered with a refusal (live smoke
    r1).  The template is the same for every task of a capability, and its ids follow the goal.
    """
    from scenelab.stage31.scene_factory import build_scene

    capability = int(goal["capability"])
    # DEC-68: a Jackal's carried payload is a goal value; the template carries it, and the chassis
    # body's mass already includes it, so the model never has to add masses.
    carried = sum(
        float(actor.get("carried_payload_kg") or 0.0)
        for actor in goal.get("actors") or ()
        if isinstance(actor, dict) and actor.get("actor_type") == "jackal_arm_v1"
    )
    template = build_scene(
        capability,
        task_id=str(goal["goal_id"]),
        carried_payload_kg=carried if capability in {2, 7} else 0.0,
    )
    template.pop("goal_sha256", None)
    return {
        "template_scene": template,
        "instructions": (
            "template_scene is a valid SceneSpecV3 for this capability. Return a complete "
            "SceneSpecV3: copy it and change only what the GoalSpecV3 or a planner-owned choice "
            "requires. Do not write goal_sha256."
        ),
    }


def build_pipeline(
    *,
    run_dir: Path,
    verifier: EvidenceVerifier,
    configuration_id: str,
    budget_usd: float,
    policy: InfraPolicy,
    memory_block: str = "",
    capture: bool = False,
    monthly_guard: PooledSpendGuard | None = None,
    lock_path: Path | None = None,
    profile: str = "episode",
    seed_failing_candidate: bool = False,
    library_cache: Literal["off", "auto", "locked"] = "off",
    demo_media_dir: Path | None = None,
    physics_lock: bool = False,
) -> PipelineBundle:
    problems = check_model_lock(lock_path)
    if problems:
        raise ValueError("; ".join(problems))
    lock = load_model_lock(lock_path)
    if profile not in {"episode", "full"}:
        raise ValueError("profile must be episode or full")
    configuration = lock.require_operator_verified(configuration_id)
    if lock.fallback_allowed:
        raise ValueError("Stage 3.1 forbids model fallback")

    run_dir.mkdir(parents=True, exist_ok=True)
    provider = ProviderModelCall(
        adapter_for(configuration.model),
        configuration.model,
        sink=jsonl_sink(run_dir / "calls.jsonl"),
        guard=monthly_guard or PooledSpendGuard.from_env(),
        io_sink=jsonl_io_sink(run_dir / "io.jsonl"),
        record_trailing_text=True,
    )
    hard_cap = HardCapModelCall(
        ProviderOutcomeCall(provider),
        configuration,
        state_path=run_dir / "cap-state.json",
        cap_usd=budget_usd,
    )
    cache = CachedModelCall(hard_cap, run_dir / "model-io-cache.jsonl")

    compiler = GoalCompiler(
        call=cache,
        reply_schema=_reply_schema(
            goal_model(), system_fields=("goal_id", "prompt_sha256", "source_wordings")
        ),
        effort=configuration.roles["compiler"].effort,
        max_output_tokens=configuration.roles["compiler"].max_output_tokens,
    )
    planner = ScenePlanner(
        call=cache,
        catalogue=scene_template_catalogue,
        reply_schema=_reply_schema(scene_model(), system_fields=()),
        effort=configuration.roles["planner"].effort,
        max_output_tokens=configuration.roles["planner"].max_output_tokens,
    )
    evolver = SceneEvolver(
        call=cache,
        reply_schema=_reply_schema(scene_model(), system_fields=()),
        effort=configuration.roles["evolution"].effort,
        max_output_tokens=configuration.roles["evolution"].max_output_tokens,
    )
    if physics_lock:
        # WP7 (ISARC 2027 rerun): evolution may not change physics parameters; opt-in, off for every other run
        from scenelab.isarc27_v4.physics_lock import PhysicsLockedEvolver

        evolver = PhysicsLockedEvolver(
            inner=evolver,
            log_path=run_dir / "physics_lock.jsonl",
            # <runs>/<run_id>/evidence/pipeline, where the benchmark and site matrices put the run
            run_label=run_dir.parent.parent.name or run_dir.name,
        )
    runtime_lock = repo_root() / RUNTIME_V3_LOCK_PATH
    watchdog = policy.watchdog
    executor = UnityV3Executor(
        verifier=verifier,
        capture=capture,
        runtime_v3_lock=runtime_lock if runtime_lock.is_file() else None,
        # DEC-104 (amended 30 Oct): counted and demo runs keep the shader cache off, as every counted run so far;
        # the V3 runtime lock still pins one at RC0 but these runs neither seed from it nor publish to the store
        shader_cache="off",
        load_watchdog_s=watchdog.effective_load_s,
        job_timeout_s=watchdog.effective_job_timeout_s,
        suite_timeout_s=watchdog.effective_suite_timeout_s,
        playmode_filter=EPISODE_PLAYMODE_FILTER if profile == "episode" else None,
        skip_editmode=profile == "episode",
        library_cache=library_cache,
        demo_media_dir=demo_media_dir,
    )
    runner = EvaluationRunner(
        compiler=compiler,
        planner=planner,
        evolver=evolver,
        executor=executor,
        policy=policy,
        model_calls=cache,
        memory_block=memory_block,
        seed_failing_candidate=seed_failing_candidate,
    )
    return PipelineBundle(
        runner=runner,
        provider=provider,
        hard_cap=hard_cap,
        cache=cache,
    )


EPISODE_PLAYMODE_FILTER = ";".join(
    f"SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.{name}"
    for name in (
        "BuiltScene_RunsTheDocumentedEpisode",
        "BuiltScene_RebuildsMaterialPairStateAfterLoad",
    )
)
__all__ = [
    "EPISODE_PLAYMODE_FILTER",
    "PipelineBundle",
    "build_pipeline",
    "scene_template_catalogue",
]
