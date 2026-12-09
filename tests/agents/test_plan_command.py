"""``scenelab plan --live``: the goal compiler and the planner are two calls, each with its own key."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab import cli
from scenelab.agents.planner import load_reference_scene
from scenelab.models.adapters import MockAdapter, ProviderRequest, ProviderResult
from scenelab.models.gateway import ModelGateway
from tests.agents.planning_support import good_goal_draft


def test_the_planner_is_not_answered_with_the_goal_compilers_reply(
    mock_lock: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both calls share one run id; with one idempotency key the planner replayed the goal
    compiler's stored GoalSpec, failed SceneSpec validation and fell back to the reference scene."""
    scene = load_reference_scene("pipe20").model_dump(mode="json")

    def answer(request: ProviderRequest) -> ProviderResult:
        body = scene if "propose_scene" in request.user_text else good_goal_draft()
        return MockAdapter.ok(json.dumps(body))

    adapter = MockAdapter().default(answer)

    def gateway(lock: Any, ledger: Any, **kw: Any) -> ModelGateway:
        return ModelGateway(mock_lock, ledger, {"mock": adapter})

    monkeypatch.setattr("scenelab.models.gateway.build_gateway", gateway)
    out = tmp_path / "scene.json"
    cli.main(["plan", "--live", "--out", str(out)])
    payload = json.loads(out.read_text())
    assert payload["fallback"] is False, payload["scene_provenance"]["fallback_reason"]
    assert len(adapter.requests) == 2
    keys = {
        payload["goal_provenance"]["idempotency_key"],
        payload["scene_provenance"]["idempotency_key"],
    }
    assert len(keys) == 2
