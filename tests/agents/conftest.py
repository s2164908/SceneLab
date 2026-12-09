"""Shared fixtures for agent/gateway tests (mock provider only; no network, no credentials)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from scenelab.contracts.agents import AgentRole, InvocationContext, VerifiedFrame
from scenelab.contracts.common import sha256_hex
from scenelab.models.registry import ModelsLock, load_models_lock

NOW = datetime(2026, 10, 4, 12, 0, 0, tzinfo=UTC)


@pytest.fixture(scope="session")
def real_lock() -> ModelsLock:
    return load_models_lock()


@pytest.fixture(scope="session")
def mock_lock(real_lock: ModelsLock) -> ModelsLock:
    """The production lock with every role pointed at the offline mock model."""
    data = real_lock.model_dump(mode="json")
    for cfg in data["roles"].values():
        cfg.update(
            model_id="mock-model-v1", effort=None, temperature=None, max_input_tokens=150_000
        )
    data["price_source"]["verified_by_operator"] = False  # mock provider needs no verification
    return ModelsLock.model_validate(data)


def make_context(
    role: AgentRole,
    key: str | None = None,
    *,
    run_id=None,
    deadline_s: int = 3600,
    tokens: int | None = None,
) -> InvocationContext:
    from scenelab.contracts.agents import MAX_OUTPUT_TOKENS

    return InvocationContext(
        run_id=run_id or uuid4(),
        agent_role=role,
        idempotency_key=key or f"key-{uuid4().hex[:8]}",
        input_hashes={"evidence": sha256_hex("e")},
        policy_version="policy_v1",
        max_output_tokens=tokens or MAX_OUTPUT_TOKENS[role],
        deadline_at=NOW + timedelta(seconds=deadline_s),
    )


def png_bytes(width: int = 1280, height: int = 720, color=(40, 40, 40)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def make_frame(frame_id: str = "chase@t0", **kw) -> VerifiedFrame:
    data = png_bytes(**kw)
    camera, _, t = frame_id.partition("@t")
    return VerifiedFrame(frame_id, camera, float(t), data, sha256_hex(data))


def critique_json(candidate_id, manifest_sha="a" * 64, **over) -> str:
    body = {
        "candidate_id": str(candidate_id),
        "evidence_manifest_sha256": manifest_sha,
        "scores": {"prompt_adherence": 4, "expected_view_robot_visibility": 4},
        "evidence_sufficiency": "high",
        "decision": "pass",
    }
    body.update(over)
    return json.dumps(body)
