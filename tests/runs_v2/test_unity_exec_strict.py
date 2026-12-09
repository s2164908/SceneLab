"""The campaign's (strict) executor: a suite call that is not the candidate's outcome raises instead of becoming an
unbuilt report; a job stopped at its job timeout is the candidate's outcome unless infrastructure is evident in the
same job; the suite call's own deadline; the daemon-held worker lock; the locked shader cache's suite flags. No
Unity."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.ops.worker_lock import WorkerLockNotHeld, held_worker_lock, worker_lock
from scenelab.runs_v2 import unity_exec
from scenelab.runs_v2.campaign import Attention, InfraFailure
from scenelab.runs_v2.unity_exec import (
    EPISODE_DIR,
    SUITE_GRACE_S,
    SuiteOverran,
    UnityV2Executor,
    check_suite_run,
    is_job_timeout,
)
from tests.runs_v2.test_unity_exec import CAT, CAT_PATH, GOAL, SPEC, no_lock, recorded_suite


def _strict(
    tmp_path: Path, suite: Any, display: tuple[bool, str] = (True, ""), replay: Any = None
) -> UnityV2Executor:
    ticks = iter([100.0, 217.5])
    return UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_suite=suite,
        run_replay_suite=replay or (lambda *a: 0),
        lock=no_lock([]),
        clock=lambda: next(ticks),
        strict=True,
        display_probe=lambda: display,
    )


def _suite_writing(
    summary: dict[str, Any] | None, rc: int, receipt: bool = False, episode: bool = False
) -> Any:
    def suite(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
        out.mkdir(parents=True)
        if summary is not None:
            (out / "summary.json").write_text(json.dumps(summary))
        if receipt:
            (out / "build_receipt.json").write_text(
                json.dumps({"success": summary.get("build_success") if summary else False})
            )
        if episode:
            (out / EPISODE_DIR).mkdir()
            (out / EPISODE_DIR / "episode_receipt.json").write_text("{}")
        return rc

    return suite


def _stages(*pairs: tuple[str, int]) -> list[dict[str, Any]]:
    return [{"stage": s, "exit_code": c, "seconds": 1.0} for s, c in pairs]


@pytest.mark.parametrize(
    ("summary", "rc", "receipt", "episode", "raises", "reason"),
    [
        (
            {"passed": False, "attention": "the pinned shader cache is damaged"},
            3,
            False,
            False,
            Attention,
            "pinned shader cache",
        ),
        (
            None,
            1,
            False,
            False,
            InfraFailure,
            "unity_crash",
        ),  # a crash or a launch past the suite's timeout
        ({"error": "staging failed"}, 2, False, False, InfraFailure, "harness_defect"),
        (
            {"build_success": False, "stages": _stages(("build", 139))},
            1,
            False,
            False,
            InfraFailure,
            "unity_crash",
        ),
        (
            {"build_success": True, "stages": _stages(("build", 0), ("editmode", 134))},
            1,
            True,
            False,
            InfraFailure,
            "unity_crash",
        ),
        (
            {
                "build_success": True,
                "stages": _stages(("build", 0), ("editmode", 0), ("playmode", 139)),
            },
            1,
            True,
            False,
            InfraFailure,
            "unity_crash",
        ),
    ],
)
def test_a_suite_call_that_is_no_outcome_raises(
    tmp_path: Path,
    summary: Any,
    rc: int,
    receipt: bool,
    episode: bool,
    raises: type[Exception],
    reason: str,
) -> None:
    execute = _strict(tmp_path, _suite_writing(summary, rc, receipt, episode))
    with pytest.raises(raises) as caught:
        execute(SPEC, uuid4())
    assert reason in (
        caught.value.reason if isinstance(caught.value, InfraFailure) else str(caught.value)
    )


def test_a_build_the_builder_reported_failed_is_still_the_candidates_outcome(
    tmp_path: Path,
) -> None:
    summary = {"build_success": False, "passed": False, "stages": _stages(("build", 1))}
    report = _strict(tmp_path, _suite_writing(summary, 1, receipt=True))(SPEC, uuid4())
    assert (
        not report.built
    )  # an unbuilt report: the spec broke the build, which is the run's outcome


def test_failing_tests_with_an_episode_are_an_outcome_too(tmp_path: Path) -> None:
    check_suite_run(
        1,
        {"build_success": True, "stages": _stages(("build", 0), ("editmode", 2), ("playmode", 2))},
        _job(tmp_path, receipt=True, episode=True),
    )  # no raise: tests failed (Unity's exit 2), and the episode ran


def _job(tmp_path: Path, *, receipt: bool, episode: bool, seeds: tuple[int, ...] = ()) -> Path:
    job = tmp_path / "job"
    job.mkdir()
    if receipt:
        (job / "build_receipt.json").write_text("{}")
    for d in [job, *(job / f"seed_{s}" for s in seeds)] if episode else []:
        (d / EPISODE_DIR).mkdir(parents=True)
        (d / EPISODE_DIR / "episode_receipt.json").write_text("{}")
    return job


def test_a_replay_seed_that_crashed_without_its_episode_is_infrastructure(tmp_path: Path) -> None:
    job = _job(tmp_path, receipt=True, episode=False)
    (job / "seed_11" / EPISODE_DIR).mkdir(parents=True)
    (job / "seed_11" / EPISODE_DIR / "episode_receipt.json").write_text("{}")
    summary = {
        "build_success": True,
        "stages": _stages(
            ("build", 0), ("editmode", 0), ("playmode_seed_11", 0), ("playmode_seed_22", 134)
        ),
    }
    with pytest.raises(InfraFailure, match="playmode_seed_22"):
        check_suite_run(1, summary, job)


def test_the_dev_executor_keeps_its_reading(tmp_path: Path) -> None:
    lenient = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "c",
        run_suite=_suite_writing(None, 1),
        lock=no_lock([]),
        clock=iter([0.0, 1.0]).__next__,
    )
    assert not lenient(SPEC, uuid4()).built  # dev runs: any failure is an unbuilt report, as before

    def recorded_with_receipt(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
        rc = recorded_suite(spec, catalogue, goal, out)
        # the real suite copies the builder's receipt beside its summary
        (out / "build_receipt.json").write_text(json.dumps({"success": True}))
        return rc

    # a good job reads the same in both
    assert _strict(tmp_path, recorded_with_receipt)(SPEC, uuid4()).built


@pytest.mark.skipif(sys.platform == "win32", reason="the worker lock is flock (Linux)")
def test_the_held_lock_needs_the_holders_token_and_a_held_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(LOCK_HELD_ENV, raising=False)
    with (
        pytest.raises(WorkerLockNotHeld, match="refusing to run without the worker lock"),
        held_worker_lock("s3-camp", "job", root=tmp_path),
    ):
        pass
    monkeypatch.setenv(LOCK_HELD_ENV, "daemon:4242")
    with (
        pytest.raises(WorkerLockNotHeld, match="nobody holds"),
        held_worker_lock("s3-camp", "job", root=tmp_path),
    ):
        pass
    with (
        worker_lock("s3-ops", "daemon-soak", root=tmp_path),  # the daemon's chunk
        held_worker_lock("s3-camp", "job", root=tmp_path) as hold,
    ):
        assert hold.waited_s == 0.0


def test_locked_suite_runners_pass_the_locked_cache_the_lock_and_the_job_timeout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[tuple[str, ...], float | None]] = []

    def suite(*args: Any, deadline_s: float | None = None) -> int:
        calls.append((tuple(str(a) for a in args), deadline_s))
        return 0

    monkeypatch.setattr(unity_exec, "_suite", suite)
    run, replay = unity_exec.locked_suite_runners(
        tmp_path / "runtime.v2.lock.json", job_timeout_s=230.0
    )
    run(Path("s"), Path("c"), Path("g"), Path("o"))
    replay(Path("s"), Path("c"), Path("g"), Path("o"), [11, 22, 33], False)
    for call, _ in calls:
        assert call[call.index("--shader-cache") + 1] == "locked"
        assert call[call.index("--runtime-v2-lock") + 1].endswith("runtime.v2.lock.json")
        assert call[call.index("--job-timeout-s") + 1] == "230.0"
    assert "--playmode" in calls[0][0] and "11,22,33" in calls[1][0]
    # the call's deadline: its jobs' timeouts (one per replay seed) and the suite's grace
    assert [d for _, d in calls] == [230.0 + SUITE_GRACE_S, 3 * 230.0 + SUITE_GRACE_S]
    calls.clear()
    run, _ = unity_exec.locked_suite_runners(tmp_path / "runtime.v2.lock.json")  # burn-in measures
    run(Path("s"), Path("c"), Path("g"), Path("o"))
    assert "--job-timeout-s" not in calls[0][0] and calls[0][1] is None


# --- the job timeout ----------------------------------------------------------------------------------------
def _timed_out(*stages: tuple[str, int | None]) -> dict[str, Any]:
    return {
        "build_success": True,
        "job_timeout_s": 230.0,
        "job_timeouts": [s for s, c in stages if c is None],
        "stages": [
            {
                "stage": s,
                "exit_code": c,
                "seconds": 1.0,
                **({"job_timeout": True} if c is None else {}),
            }
            for s, c in stages
        ],
    }


def test_a_job_over_its_timeout_is_an_unbuilt_job_timeout_report(tmp_path: Path) -> None:
    summary = _timed_out(("build", 0), ("editmode", 0), ("playmode", None))
    report = _strict(tmp_path, _suite_writing(summary, 1, receipt=True))(SPEC, uuid4())
    # the candidate's outcome: one execution, its worker-seconds counted, no gate
    assert not report.built and is_job_timeout(report) and report.worker_seconds == 117.5
    assert "playmode" in report.compile_errors[0] and "230.0 s" in report.compile_errors[0]


def test_a_build_stopped_at_the_timeout_is_no_crash(tmp_path: Path) -> None:
    summary = _timed_out(("build", None)) | {"build_success": False}
    report = _strict(tmp_path, _suite_writing(summary, 1))(SPEC, uuid4())  # no build receipt
    assert is_job_timeout(report)


def test_a_crash_before_the_timeout_is_infrastructure(tmp_path: Path) -> None:
    summary = _timed_out(("build", 0), ("editmode", 134), ("playmode", None))
    with pytest.raises(InfraFailure) as caught:
        _strict(tmp_path, _suite_writing(summary, 1, receipt=True))(SPEC, uuid4())
    assert caught.value.reason == "unity_crash" and "EditMode" in caught.value.detail


def test_a_display_gone_at_the_timeout_is_infrastructure(tmp_path: Path) -> None:
    summary = _timed_out(("build", 0), ("editmode", 0), ("playmode", None))
    execute = _strict(
        tmp_path,
        _suite_writing(summary, 1, receipt=True),
        display=(False, "unable to open display :2"),
    )
    with pytest.raises(InfraFailure) as caught:
        execute(SPEC, uuid4())
    assert caught.value.reason == "display_unavailable" and ":2" in caught.value.detail


def test_a_replay_seed_stopped_at_the_timeout_is_that_seeds_outcome(tmp_path: Path) -> None:
    summary = _timed_out(
        ("build", 0), ("editmode", 0), ("playmode_seed_11", 0), ("playmode_seed_22", None)
    )

    def replay(spec: Path, cat: Path, goal: Path, out: Path, seeds: Any, dm1a: bool) -> int:
        return _suite_writing(summary, 1, receipt=True)(spec, cat, goal, out)

    execute = _strict(tmp_path, None, replay=replay)
    episodes = execute.replay(SPEC, uuid4(), [11, 22])
    assert is_job_timeout(episodes[22].report)
    (call,) = (
        execute.replay_calls
    )  # the call's whole worker time; no seeds_shared_s in this summary
    assert call.worker_s == 117.5 and call.shared_s is None and call.seeds == (11, 22)
    assert not episodes[11].report.built and not is_job_timeout(episodes[11].report)


@pytest.mark.parametrize(
    ("stopped", "reason"), [("editor_hangs", "unity_crash"), ("suite_timeouts", "suite_timeout")]
)
def test_a_launch_stopped_before_load_or_at_the_backstop_is_infrastructure(
    tmp_path: Path, stopped: str, reason: str
) -> None:
    summary = _timed_out(("build", 0), ("editmode", 0), ("playmode", None))
    summary |= {"job_timeouts": [], stopped: ["playmode"]}
    summary["stages"][-1] = {
        "stage": "playmode",
        "exit_code": None,
        "seconds": 90.0,
        "stopped": stopped,
    }
    with pytest.raises(InfraFailure) as caught:
        _strict(tmp_path, _suite_writing(summary, 1, receipt=True))(SPEC, uuid4())
    assert caught.value.reason == reason
    if stopped == "editor_hangs":
        assert caught.value.detail.startswith(unity_exec.EDITOR_HANG)


def test_a_suite_call_past_its_deadline_is_suite_timeout(tmp_path: Path) -> None:
    def overran(*_: Any) -> int:
        raise SuiteOverran("the suite call passed its 530 s deadline and was stopped")

    with pytest.raises(InfraFailure) as caught:
        _strict(tmp_path, overran)(SPEC, uuid4())
    assert caught.value.reason == "suite_timeout"
    lenient = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "c",
        run_suite=overran,
        lock=no_lock([]),
        clock=iter([0.0, 1.0]).__next__,
    )
    assert not lenient(SPEC, uuid4()).built  # a dev run: an unbuilt report, as before


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")
def test_the_suite_deadline_stops_the_whole_process_group(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pids = tmp_path / "pids"
    real = subprocess.Popen

    def popen(
        cmd: Any, **kwargs: Any
    ) -> Any:  # the suite replaced by a parent and a child that both hang
        return real(["sh", "-c", f"sleep 60 & echo $$ $! > {pids}; wait"], **kwargs)

    monkeypatch.setattr(unity_exec.subprocess, "Popen", popen)
    started = time.monotonic()
    with pytest.raises(SuiteOverran, match="1 s deadline"):
        unity_exec._suite(Path("s"), Path("c"), Path("g"), tmp_path / "o", deadline_s=1.0)
    assert time.monotonic() - started < 20
    for pid in pids.read_text().split():
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid), 0)
