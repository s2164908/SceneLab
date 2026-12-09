from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from scripts.unity_v3_suite import _preserve_diagnostics, _retain_job

from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.stage31.core import Candidate, Execution, Task, Verification
from scenelab.stage31.execute import (
    InfraExecutionError,
    UnityV3Executor,
    _child_environment,
    classify_suite_failure,
)


def _task() -> Task:
    return Task(
        task_id="c1-c",
        capability=1,
        task_kind="C",
        prompt="Drop the ball.",
        truth={"capability": 1},
        expected_outcome="REACHED_GOAL",
    )


def _verifier(**_kwargs) -> Verification:
    return Verification(
        predicates={"ok": True},
        compile_fidelity=True,
        control_passed=True,
        outcome_code="REACHED_GOAL",
    )


def _execute(
    tmp_path: Path,
    *,
    summary: dict,
    returncode: int = 0,
) -> Execution:
    out = tmp_path / "out"

    def runner(command, **kwargs):
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps(summary) + "\n")
        return subprocess.CompletedProcess(command, returncode, "", "")

    executor = UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
    )
    return executor.execute(
        task=_task(),
        candidate=Candidate("candidate", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )


def test_suite_timeout_follows_the_retryable_infrastructure_policy(tmp_path: Path) -> None:
    with pytest.raises(InfraExecutionError) as caught:
        _execute(
            tmp_path,
            summary={
                "seed": 11,
                "exit_code": 3,
                "infra_reason": "suite_timeout",
                "error": "build timed out",
                "worker_seconds": 20.0,
            },
            returncode=3,
        )
    assert caught.value.reason == "suite_timeout"


def test_an_editor_hang_stopped_by_the_load_watchdog_is_a_retryable_crash(tmp_path: Path) -> None:
    with pytest.raises(InfraExecutionError) as caught:
        _execute(
            tmp_path,
            summary={
                "seed": 11,
                "exit_code": 3,
                "infra_reason": "editor_hang",
                "error": "playmode stopped: editor_hang",
                "worker_seconds": 80.0,
            },
            returncode=3,
        )
    assert caught.value.reason == "unity_crash"
    assert "editor_hang" in str(caught.value)


def test_attention_is_always_a_harness_defect(tmp_path: Path) -> None:
    with pytest.raises(InfraExecutionError) as caught:
        _execute(
            tmp_path,
            summary={
                "seed": 11,
                "exit_code": 3,
                "infra_reason": "suite_timeout",
                "attention": "malformed job",
                "worker_seconds": 1.0,
            },
            returncode=3,
        )
    assert caught.value.reason == "harness_defect"


def test_a_functional_build_failure_is_not_reported_as_a_budget_exhaustion(
    tmp_path: Path,
) -> None:
    execution = _execute(
        tmp_path,
        summary={
            "seed": 11,
            "exit_code": 2,
            "error": "build failed",
            "worker_seconds": 1.0,
        },
        returncode=2,
    )
    assert execution.verification.outcome_code is None
    assert execution.verification.predicates == {"build_and_episode": False}


def test_missing_summary_after_zero_exit_is_a_harness_defect() -> None:
    assert classify_suite_failure(0, "", "") == "harness_defect"
    assert classify_suite_failure(2, "Unity process crashed", "") == "unity_crash"


def test_suite_child_receives_the_held_lock_token_and_never_reacquires_it() -> None:
    held = _child_environment({}, lock_held=True)
    standalone = _child_environment({LOCK_HELD_ENV: "stale"}, lock_held=False)

    assert held[LOCK_HELD_ENV].startswith("stage31:")
    assert LOCK_HELD_ENV not in standalone


def test_failure_diagnostics_survive_workspace_cleanup(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    out = tmp_path / "out"
    (workspace / "build").mkdir(parents=True)
    out.mkdir()
    log = workspace / "build.stdout.log"
    log.write_text("compiler failed\n", encoding="utf-8")
    (workspace / "build" / "build_manifest.json").write_text(
        '{"schema_version":"stage31-build-manifest/v1"}\n',
        encoding="utf-8",
    )
    (workspace / "playmode.xml").write_text("<test-run/>\n", encoding="utf-8")
    summary = {"stages": [{"stage": "build", "log": str(log)}]}
    _preserve_diagnostics(workspace, out, summary)
    assert (out / log.name).read_text(encoding="utf-8") == "compiler failed\n"
    assert (out / "build_manifest.json").is_file()
    assert (out / "playmode-results.xml").is_file()
    assert summary["stages"][0]["log"] == str(out / log.name)


def test_standalone_suite_retains_its_input_job(tmp_path: Path) -> None:
    source = tmp_path / "input.json"
    source.write_text('{"task_id":"t"}\n', encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()

    retained = _retain_job(source, out)
    source.write_text('{"task_id":"regenerated-after-build"}\n', encoding="utf-8")

    assert retained == out / "job.json"
    assert retained.read_text(encoding="utf-8") == '{"task_id":"t"}\n'


def test_gate_executor_forwards_the_v3_lock_cache_and_watchdogs(tmp_path: Path) -> None:
    out = tmp_path / "out"
    lock = tmp_path / "runtime.v3.lock.json"
    seen: list[str] = []

    def runner(command, **_kwargs):
        seen.extend(command)
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(
            json.dumps({"seed": 11, "exit_code": 0, "worker_seconds": 1.0}),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    executor = UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
        runtime_v3_lock=lock,
        shader_cache="locked",
        load_watchdog_s=12.5,
        job_timeout_s=240.0,
        playmode_filter="SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.X",
    )
    executor.execute(
        task=_task(),
        candidate=Candidate("candidate", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )

    assert seen[seen.index("--runtime-v3-lock") + 1] == str(lock)
    assert seen[seen.index("--shader-cache") + 1] == "locked"
    assert seen[seen.index("--load-watchdog-s") + 1] == "12.5"
    assert seen[seen.index("--job-timeout-s") + 1] == "240.0"
    assert seen[seen.index("--playmode-filter") + 1].endswith("ManualEpisodeTests.X")


def test_playmode_filter_is_absent_by_default(tmp_path: Path) -> None:
    seen: list[str] = []
    out = tmp_path / "evidence"

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        seen.extend(command)
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(
            json.dumps({"seed": 11, "exit_code": 0, "worker_seconds": 1.0}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
    ).execute(
        task=_task(),
        candidate=Candidate("candidate", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )
    assert "--playmode-filter" not in seen


def test_skip_editmode_is_passed_to_the_suite(tmp_path: Path) -> None:
    seen: list[str] = []
    out = tmp_path / "evidence"

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        seen.extend(command)
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(
            json.dumps({"seed": 11, "exit_code": 0, "worker_seconds": 1.0}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
        skip_editmode=True,
    ).execute(
        task=_task(),
        candidate=Candidate("candidate", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )
    assert "--skip-editmode" in seen


def test_the_episode_profile_names_playmode_tests_that_exist() -> None:
    from scenelab.paths import repo_root
    from scenelab.stage31.factory import EPISODE_PLAYMODE_FILTER

    source = (
        repo_root() / "UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/ManualEpisodeTests.cs"
    ).read_text(encoding="utf-8")
    for name in EPISODE_PLAYMODE_FILTER.split(";"):
        assert name.rsplit(".", 1)[1] in source


def test_capability_seven_job_carries_the_forced_entry_scene(tmp_path: Path) -> None:
    from scenelab.stage31.controls import derive_forced_entry_scene
    from scenelab.stage31.scene_factory import build_scene

    scene = build_scene(7, task_id="c7-c")
    out = tmp_path / "evidence"

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(
            json.dumps({"seed": 11, "exit_code": 0, "worker_seconds": 1.0}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    task = Task(
        task_id="c7-c",
        capability=7,
        task_kind="C",
        prompt="Cross the lake.",
        truth={"capability": 7},
        expected_outcome="REFUSED_WATER_ENTRY",
        control_outcome="REACHED_GOAL",
    )
    UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
    ).execute(
        task=task,
        candidate=Candidate("candidate", scene),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )
    job = json.loads((out / "job.json").read_text())
    assert job["forced_entry_scene"] == derive_forced_entry_scene(scene)
    assert job["control_scene"]


def _capability_eight_task() -> Task:
    return Task(
        task_id="c8-c",
        capability=8,
        task_kind="C",
        prompt="Drive past the pedestrian.",
        truth={"capability": 8},
        expected_outcome="SAFE_STOP_PROTECTED_ACTOR",
        control_outcome="REACHED_GOAL",
    )


def _job_of(
    tmp_path: Path, task: Task, scene: dict, name: str, **execute_kwargs: object
) -> tuple[dict, bytes]:
    out = tmp_path / name

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(
            json.dumps({"seed": 11, "exit_code": 0, "worker_seconds": 1.0}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
    ).execute(
        task=task,
        candidate=Candidate("candidate", scene),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
        **execute_kwargs,  # type: ignore[arg-type]
    )
    raw = (out / "job.json").read_bytes()
    return json.loads(raw), raw.replace(str(out).encode(), b"<OUT>")


def test_a_given_control_scene_is_validated_and_replaces_the_derived_one(tmp_path: Path) -> None:
    import copy

    from scenelab.contracts.v3.validate import validate_root
    from scenelab.stage31.controls import derive_control_scene
    from scenelab.stage31.scene_factory import build_scene, stable_scene

    scene = build_scene(8, task_id="c8-c")
    control = copy.deepcopy(scene)
    protected = next(h for h in control["hazards"] if h["kind"] == "protected_actor")
    start = protected["path"][0]
    protected["path"] = [dict(start), {"x": start["x"], "z": start["z"] - 8.0}]
    job, _ = _job_of(tmp_path, _capability_eight_task(), scene, "given", control_scene=control)
    assert job["control_scene"] == stable_scene(validate_root(control).model_dump(mode="json"))
    assert job["control_scene"] != derive_control_scene(scene, 8)
    assert job["scene"] == scene


def test_without_a_control_scene_the_job_is_byte_for_byte_the_derived_one(tmp_path: Path) -> None:
    from scenelab.stage31.controls import derive_control_scene
    from scenelab.stage31.scene_factory import build_scene

    scene = build_scene(8, task_id="c8-c")
    task = _capability_eight_task()
    job, default = _job_of(tmp_path, task, scene, "default")
    _, explicit_none = _job_of(tmp_path, task, scene, "none", control_scene=None)
    assert default == explicit_none
    assert job["control_scene"] == derive_control_scene(scene, 8)


def test_a_control_scene_is_refused_below_capability_five(tmp_path: Path) -> None:
    out = tmp_path / "out"

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("the suite must not start")

    with pytest.raises(ValueError, match="capability"):
        UnityV3Executor(
            verifier=_verifier,
            project=tmp_path / "UnityProjectV3",
            suite_script=tmp_path / "suite.py",
            lock_mode="none",
            runner=runner,
        ).execute(
            task=_task(),
            candidate=Candidate("candidate", {"capability": 1}),
            seed=11,
            purpose="hazard",
            evidence_dir=str(out),
            control_scene={"capability": 1},
        )
    assert not (out / "job.json").exists()


def test_an_invalid_control_scene_is_refused_before_the_suite_starts(tmp_path: Path) -> None:
    from scenelab.contracts.errors import SpecInvalidError
    from scenelab.stage31.scene_factory import build_scene

    out = tmp_path / "out"

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("the suite must not start")

    with pytest.raises(SpecInvalidError):
        UnityV3Executor(
            verifier=_verifier,
            project=tmp_path / "UnityProjectV3",
            suite_script=tmp_path / "suite.py",
            lock_mode="none",
            runner=runner,
        ).execute(
            task=_capability_eight_task(),
            candidate=Candidate("candidate", build_scene(8, task_id="c8-c")),
            seed=11,
            purpose="hazard",
            evidence_dir=str(out),
            control_scene={"capability": 8},
        )
    assert not (out / "job.json").exists()
