"""A Unity stage that outlives its timeout is a typed infrastructure failure, not a raw exception.

The first calibration capture ran while the test suite loaded the host; a cold import then exceeded the
stage timeout and ``subprocess.TimeoutExpired`` ended the whole batch.  The port now raises a typed
``UNITY_TIMEOUT`` (the contained launcher has already stopped the editor), the pipeline records the job
as ``TIMED_OUT`` and, with no evidence about the scene, asks no model to repair it.
"""

from __future__ import annotations

import subprocess
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.workers import unity_executor
from scenelab.workers.unity_executor import UnityExecutionError, UnityExecutor
from tests.agents.critic_support import clean_spec


def test_a_stage_timeout_becomes_a_typed_unity_timeout_and_the_workspace_is_removed(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    executor = object.__new__(UnityExecutor)  # no editor needed: the launcher is replaced below
    executor.lock = SimpleNamespace(template_path=tmp_path)  # type: ignore[assignment]
    executor.var_root = tmp_path
    executor.keep_workspace = False
    executor.timeout_s = 1.0
    workspace = SimpleNamespace(root=tmp_path / "ws", out=tmp_path / "ws" / "out")
    workspace.root.mkdir()
    monkeypatch.setattr(unity_executor, "resolve_template", lambda lock: lock.template_path)
    monkeypatch.setattr(unity_executor, "template_sha256", lambda path: "t" * 64)
    monkeypatch.setattr(unity_executor.unity_cli, "prepare_workspace", lambda *a, **k: workspace)

    def hangs(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd=["Unity.exe"], timeout=1.0)

    monkeypatch.setattr(unity_executor.unity_cli, "run_build_tests", hangs)
    spec = clean_spec()
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        candidate_id=uuid.uuid4(),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.RUNNING,
    )
    with pytest.raises(UnityExecutionError) as caught:
        executor.execute(
            job,
            spec,
            make_episode_inputs(spec, EPISODE_V1, 11),
            tmp_path / "out",
            store=InMemoryArtifactStore(),
            worker_id="w",
        )
    assert caught.value.code == ErrorCode.UNITY_TIMEOUT
    assert "timeout" in caught.value.message
    assert not workspace.root.exists()
