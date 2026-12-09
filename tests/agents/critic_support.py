"""Shared offline builders for the T09/T11 critic tests (no Unity, no live model)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scenelab.contracts.agents import (
    AgentRole,
    InvocationContext,
    VerifiedFrame,
)
from scenelab.contracts.evidence import (
    ExecutionJob,
    JobKind,
    JobStatus,
)
from scenelab.contracts.goals import GoalSpec, compile_goal_contract
from scenelab.contracts.scene import ScenePatch, SceneSpec, apply_scene_patch, validate_scene
from scenelab.evidence.verify import evaluate_hard_gates
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.workers.runtime import RuntimeLock
from tests.evidence.support import (
    reference_job as support_reference_job,
)
from tests.evidence.support import (
    spec_and_episode,
)

REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)


def goal() -> GoalSpec:
    prompt = json.loads((REPO / "fixtures" / "goals" / "pipe20.json").read_text(encoding="utf-8"))[
        "prompt"
    ]
    return compile_goal_contract(prompt, "pipe20")


def context(role: AgentRole, key: str = "critic") -> InvocationContext:
    return InvocationContext(
        run_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        agent_role=role,
        idempotency_key=key,
        policy_version="policy_v1",
        max_output_tokens=2048,
        deadline_at=NOW + timedelta(minutes=5),
    )


def defect_spec(defect_id: str) -> SceneSpec:
    payload = json.loads(
        (REPO / "fixtures" / "defects" / f"{defect_id}.json").read_text(encoding="utf-8")
    )
    base = validate_scene(
        json.loads(
            (
                REPO / "fixtures" / "scenes" / f"{payload.get('base_fixture', 'pipe20')}.json"
            ).read_text(encoding="utf-8")
        )
    )
    patches = [ScenePatch.model_validate(patch) for patch in payload["patches"]]
    return apply_scene_patch(base, patches)


def clean_spec() -> SceneSpec:
    return spec_and_episode()[0]


def _lock() -> RuntimeLock:
    return RuntimeLock(
        editor_version="6000.3.999f1",
        editor_path=Path("C:/test/Unity.exe"),
        editor_sha256="a" * 64,
        host_os="Windows",
        gpu_name="TEST GPU",
        gpu_driver_version="1.2.3",
        urp_version="99.8.7",
        test_framework_version="99.8.6",
        packages_lock_sha256="b" * 64,
        template_path=Path("C:/test/template"),
        template_sha256="c" * 64,
        render_mode="gpu",
        licence_mode="personal",
        concurrent_worker_allowance=1,
    )


def manifest_for(
    tmp_path: Path,
    spec: SceneSpec,
    *,
    seed: int = 11,
):  # type: ignore[no-untyped-def]
    """Build a spec-aware simulated bundle plus its store/reader and hard-gate report."""
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.workers.simulated import run_simulated

    episode = make_episode_inputs(spec, EPISODE_V1, seed)
    job = support_reference_job(spec, seed=seed)
    store = InMemoryArtifactStore()
    out = tmp_path / f"sim-{uuid.uuid4().hex[:8]}"
    manifest = run_simulated(
        job,
        spec,
        episode,
        out,
        store=store,
        template_sha256="c" * 64,
        runtime_lock_sha256=_lock().sha256(),
    )
    reader = StoreReader(store)
    gates = evaluate_hard_gates(manifest, reader)
    return manifest, gates, reader, store


def frames_from(manifest: Any, store: Any) -> list[VerifiedFrame]:
    """The nine canonical PNG frames, hash-verified exactly like the production path."""
    from scenelab.contracts.common import sha256_hex

    reader = StoreReader(store)
    frames: list[VerifiedFrame] = []
    for frame in manifest.frames:
        ref = manifest.artifact(frame.rgb_artifact_id)
        assert ref is not None
        payload = reader.read(ref)
        frames.append(
            VerifiedFrame(
                frame_id=frame.frame_id,
                camera_id=frame.camera_id,
                sim_time_s=frame.sim_time_s,
                rgb_png=payload,
                rgb_sha256=sha256_hex(payload),
            )
        )
    return frames


_ = (ExecutionJob, JobKind, JobStatus)
