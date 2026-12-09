"""The TP1 hooks (S3-B03): the phase recorder, ``-timestamps`` and per-launch timing.

Production jobs set none of them, so the first tests pin that the launch arguments and the executor's
behaviour are unchanged by default; the rest pin what a probe reads when it does set them.
"""

from __future__ import annotations

import os
import subprocess
import uuid
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.workers import unity_cli, unity_executor
from scenelab.workers.phases import PROBE_PREFIX, PhaseRecorder, phase_of, tree_size
from scenelab.workers.runtime import RuntimeLock
from scenelab.workers.unity_executor import UnityExecutionError, UnityExecutor
from tests.agents.critic_support import clean_spec
from tests.workers.test_runner import _invocations, _prepare


def test_the_recorder_keeps_phases_in_order_and_closes_one_that_raises() -> None:
    recorder = PhaseRecorder()
    with recorder.phase("a"):
        pass
    with pytest.raises(RuntimeError), recorder.phase("b"):
        raise RuntimeError("boom")
    with recorder.phase(f"{PROBE_PREFIX}bytes"):
        pass

    assert [phase.name for phase in recorder.phases] == ["a", "b", "probe:bytes"]
    offsets = [phase.offset_s for phase in recorder.phases]
    assert offsets == sorted(offsets)
    assert all(phase.seconds >= 0 for phase in recorder.phases)
    assert recorder.total_seconds() == pytest.approx(sum(p.seconds for p in recorder.phases))
    assert recorder.probe_seconds() == pytest.approx(recorder.seconds_of("probe:bytes"))
    assert recorder.phases[0].as_dict()["name"] == "a"
    assert (
        datetime.fromisoformat(str(recorder.phases[0].as_dict()["started_at"])).tzinfo is not None
    )


def test_a_missing_recorder_is_a_no_op() -> None:
    with phase_of(None, "anything"):
        pass


def test_tree_size_counts_regular_files_and_ignores_links(tmp_path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "one.bin").write_bytes(b"x" * 10)
    (tmp_path / "two.bin").write_bytes(b"y" * 5)
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "big.bin").write_bytes(b"z" * 1000)
    os.symlink(outside, tmp_path / "link")
    assert tree_size(tmp_path) == (15, 2)
    assert tree_size(tmp_path / "missing") == (0, 0)


def test_launches_carry_timestamps_only_when_asked(pinned_fixture, tmp_path) -> None:
    data, _, calls = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    plain_ws = _prepare(lock, tmp_path / "plain")
    assert unity_cli.run_build_tests(lock, plain_ws, timeout_s=120).ok
    plain = _invocations(calls)
    assert len(plain) == 3
    assert all("-timestamps" not in args for args in plain)

    calls.write_text("", encoding="utf-8")
    timed_ws = _prepare(lock, tmp_path / "timed")
    recorder = PhaseRecorder()
    result = unity_cli.run_build_tests(
        lock, timed_ws, timeout_s=120, timestamps=True, phases=recorder
    )
    assert result.ok
    timed = _invocations(calls)
    assert [args[0] for args in timed] == ["-timestamps"] * 3

    def normal(args: list[str], root: str) -> list[str]:
        return [part.replace(root, "<ws>") for part in args]

    # The flag is the only difference: the same arguments once the workspace path is factored out.
    assert [normal(args[1:], str(timed_ws.root)) for args in timed] == [
        normal(args, str(plain_ws.root)) for args in plain
    ]


def test_a_probe_gets_one_phase_and_one_launch_note_per_stage(pinned_fixture, tmp_path) -> None:
    data, _, _ = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    recorder = PhaseRecorder()
    result = unity_cli.run_build_tests(
        lock, _prepare(lock, tmp_path), timeout_s=120, phases=recorder
    )

    assert [phase.name for phase in recorder.phases] == [
        "launch:build",
        "launch:editmode",
        "launch:playmode",
    ]
    launches = recorder.notes["launches"]
    assert [launch["stage"] for launch in launches] == ["build", "editmode", "playmode"]
    for launch, stage in zip(launches, result.stages, strict=True):
        assert launch["exit_code"] == 0
        assert launch["log"] == f"{stage.stage}.process.log"
        assert launch["seconds"] > 0
        assert datetime.fromisoformat(launch["started_at"]).tzinfo is not None
        assert stage.seconds > 0 and stage.started_at is not None


def test_a_failed_stage_still_leaves_its_note_and_stops_the_suite(
    pinned_fixture, tmp_path, monkeypatch
) -> None:
    data, _, _ = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    seen: list[str] = []

    def fake_run(command, *, timeout, stdout):
        seen.append(command[-1])
        return 3 if len(seen) == 2 else 0

    monkeypatch.setattr(unity_cli, "run_owned_process", fake_run)
    recorder = PhaseRecorder()
    result = unity_cli.run_build_tests(lock, _prepare(lock, tmp_path), phases=recorder)

    assert not result.ok
    assert [stage.stage for stage in result.stages] == ["build", "editmode"]
    assert [launch["exit_code"] for launch in recorder.notes["launches"]] == [0, 3]


def _bare_executor(tmp_path, workspace) -> UnityExecutor:
    executor = object.__new__(
        UnityExecutor
    )  # no editor needed: the launcher is replaced by the test
    executor.lock = SimpleNamespace(template_path=tmp_path)  # type: ignore[assignment]
    executor.var_root = tmp_path
    executor.keep_workspace = False
    executor.timeout_s = 1.0
    return executor


def test_the_executor_names_each_step_even_when_a_launch_times_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    workspace = SimpleNamespace(root=tmp_path / "ws", out=tmp_path / "ws" / "out")
    workspace.root.mkdir()
    executor = _bare_executor(tmp_path, workspace)
    assert executor.timestamps is False and executor.phases is None  # class defaults: off
    monkeypatch.setattr(unity_executor, "resolve_template", lambda lock: lock.template_path)
    monkeypatch.setattr(unity_executor, "template_sha256", lambda path: "t" * 64)
    monkeypatch.setattr(unity_executor.unity_cli, "prepare_workspace", lambda *a, **k: workspace)
    received: dict[str, Any] = {}

    def hangs(*args: Any, **kwargs: Any) -> Any:
        received.update(kwargs)
        raise subprocess.TimeoutExpired(cmd=["Unity"], timeout=1.0)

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
    episode = make_episode_inputs(spec, EPISODE_V1, 11)

    with pytest.raises(UnityExecutionError):  # the default path passes neither hook on
        executor.execute(
            job, spec, episode, tmp_path / "out0", store=InMemoryArtifactStore(), worker_id="w"
        )
    assert "timestamps" not in received and "phases" not in received

    workspace.root.mkdir()
    executor.timestamps = True
    executor.phases = recorder = PhaseRecorder()
    with pytest.raises(UnityExecutionError):
        executor.execute(
            job, spec, episode, tmp_path / "out1", store=InMemoryArtifactStore(), worker_id="w"
        )
    assert received["timestamps"] is True and received["phases"] is recorder
    assert [phase.name for phase in recorder.phases] == [
        "template_resolve",
        "template_hash_before",
        "workspace_prepare",
        "workspace_cleanup",
    ]
    assert not workspace.root.exists()
