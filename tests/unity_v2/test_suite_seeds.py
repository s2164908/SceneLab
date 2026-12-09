"""S3-B33: the suite's ``--seeds`` and ``--playmode-filter`` options, with the Unity launches replaced by fakes.

Build and EditMode run once; then one PlayMode launch per seed, each with ``in/episode.json`` carrying that seed and the spec's hash, each launch's evidence moved to ``<out>/seed_<n>/`` and cleared from the workspace
so that the next launch starts from nothing; the filter reaches the PlayMode launches as ``-testFilter``. Nothing here starts an editor.
"""

from __future__ import annotations

import hashlib
import json
import math
import runpy
import subprocess
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
SUITE = REPO / "scripts" / "unity_v2_suite.py"
FILTER = "SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies"
PASSED_XML = (
    '<test-run result="Passed" total="1" passed="1" failed="0" skipped="0">'
    '<test-case fullname="SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies" result="Passed"/>'
    "</test-run>"
)


def _template(tmp_path: Path) -> tuple[Path, Path]:
    template = tmp_path / "template"
    (template / "Assets").mkdir(parents=True)
    (template / "Assets" / "a.txt").write_text("a", encoding="utf-8")
    (template / "ProjectSettings").mkdir()
    (template / "ProjectSettings" / "p.asset").write_text("p", encoding="utf-8")
    (template / "Packages").mkdir()
    lock_file = template / "Packages" / "packages-lock.json"
    lock_file.write_text("{}", encoding="utf-8")
    lock = json.loads((REPO / "config" / "runtime.lock.json").read_text(encoding="utf-8"))
    lock["packages_lock_sha256"] = hashlib.sha256(lock_file.read_bytes()).hexdigest()
    lock_path = tmp_path / "runtime.lock.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    return template, lock_path


LOADED = "Unloading 54 Unused Serialized files (Serialized files now loaded: 0)\n[Project] Loading completed in 13.0 seconds\n"
HUNG = (
    "Unloading 54 Unused Serialized files (Serialized files now loaded: 0)\n"
    "      Application is shutting down...\n"
    "IPCStream (Upm-1): IPC stream failed to read (Not connected)\n"
)


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *extra: str,
    stalls: tuple[str, ...] = (),
    hung: tuple[str, ...] = (),
    no_log: tuple[str, ...] = (),
    watchdog: dict[str, float] | None = None,
) -> tuple[int, Path, list[dict[str, Any]]]:
    """The suite with fake launches; a launch named in ``stalls`` (its stage, or ``seed_<n>``) runs past its timeout,
    which ``run_owned_process`` reports as ``TimeoutExpired`` once it has stopped the process tree.  Each launch writes
    its log: loaded (the editor's load marker) unless it is named in ``hung`` (it stops at the start-up step, as the
    23 Oct hangs did) or in ``no_log`` (nothing written).  ``watchdog`` replaces the load watchdog's bounds; a launch
    whose ``cancel_check`` fires is stopped as ``run_owned_process`` stops it."""
    module = runpy.run_path(str(SUITE))
    main = module["main"]
    suite_globals = main.__globals__
    if watchdog is not None:
        monkeypatch.setitem(suite_globals, "LOAD_WATCHDOG_S", watchdog)
    template, lock_path = _template(tmp_path)
    launches: list[dict[str, Any]] = []

    class Verified:
        valid = True
        runtime_lock_sha256 = "f" * 64
        checks: list[Any] = []

    def fake_run_stage(
        lock: Any,
        workspace: Any,
        stage: str,
        args: list[str],
        timeout_s: float = 0.0,
        cancel_check: Any = None,
    ) -> Any:
        from scenelab.contracts.errors import ErrorCode, SceneLabError

        episode = json.loads(workspace.episode_path.read_text(encoding="utf-8"))
        label = f"seed_{episode.get('seed')}" if episode.get("seed") is not None else stage
        log = Path(args[args.index("-logFile") + 1])
        if stage not in no_log and label not in no_log:
            log.write_text(HUNG if stage in hung or label in hung else LOADED, encoding="utf-8")
        launches.append(
            {
                "stage": stage,
                "args": args,
                "episode": episode,
                "spec_sha256": hashlib.sha256(workspace.spec_path.read_bytes()).hexdigest(),
                "stale": sorted(p.name for p in workspace.out.iterdir()),
                "timeout_s": timeout_s,
            }
        )
        if cancel_check is not None and cancel_check():
            raise SceneLabError("process cancellation requested", code=ErrorCode.CANCELLED)
        if stage in stalls or label in stalls:
            raise subprocess.TimeoutExpired(["Unity"], timeout_s)
        if stage == "build":
            (workspace.out / "build_receipt.json").write_text(
                json.dumps({"success": True}), encoding="utf-8"
            )
        elif stage == "editmode":
            (workspace.out / "editmode.xml").write_text(PASSED_XML, encoding="utf-8")
        else:
            (workspace.out / "playmode.xml").write_text(PASSED_XML, encoding="utf-8")
            (workspace.out / "playmode.log").write_text(
                f"log of seed {episode.get('seed')}", encoding="utf-8"
            )
            (workspace.out / "unity_gates.json").write_text(
                json.dumps({"seed": episode.get("seed")}), encoding="utf-8"
            )
            (workspace.out / "injection.json").write_text(
                json.dumps({"seed": episode.get("seed")}), encoding="utf-8"
            )
            feet = workspace.out / "validation_feet"
            feet.mkdir()
            (feet / "hum_0.csv").write_text(f"feet of seed {episode.get('seed')}", encoding="utf-8")
            first = workspace.out / "first_in_session"
            first.mkdir()
            (first / "episode_receipt.json").write_text(
                json.dumps({"problems": [], "seed": episode.get("seed")}), encoding="utf-8"
            )
            episode_dir = workspace.out / "episode"
            episode_dir.mkdir()
            (episode_dir / "episode_receipt.json").write_text(
                json.dumps({"problems": [], "seed": episode.get("seed")}), encoding="utf-8"
            )

        class Result:
            exit_code = 0

        return Result()

    monkeypatch.setitem(suite_globals, "verify_runtime", lambda lock: Verified())
    monkeypatch.setitem(suite_globals, "var_dir", lambda: tmp_path / "var")
    monkeypatch.setattr(suite_globals["unity_cli"], "run_stage", fake_run_stage)
    spec = REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"
    catalogue = REPO / "fixtures" / "v2" / "catalogues" / "apartment_dev.json"
    out = tmp_path / "out"
    code = main(
        [
            "--spec",
            str(spec),
            "--catalogue",
            str(catalogue),
            "--out",
            str(out),
            "--template",
            str(template),
            "--runtime-lock",
            str(lock_path),
            *extra,
        ]
    )
    return code, out, launches


def test_each_seed_gets_a_fresh_playmode_launch_with_its_own_inputs_and_evidence_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(
        tmp_path, monkeypatch, "--seeds", "11,22,33", "--playmode-filter", FILTER
    )
    capsys.readouterr()
    assert [launch["stage"] for launch in launches] == [
        "build",
        "editmode",
        "playmode",
        "playmode",
        "playmode",
    ]
    play = launches[2:]
    assert [launch["episode"]["seed"] for launch in play] == [11, 22, 33]
    assert all(
        launch["episode"]["seed_set"] == "replay" and len(launch["episode"]["spec_sha256"]) == 64
        for launch in play
    )
    assert all("-testFilter" in launch["args"] and FILTER in launch["args"] for launch in play)
    # nothing of an earlier seed is left in the workspace when the next launch starts
    for launch in play:
        assert not {
            "unity_gates.json",
            "first_in_session",
            "episode",
            "playmode.xml",
            "injection.json",
            "validation_feet",
        } & set(launch["stale"])
    for seed in (11, 22, 33):
        seed_dir = out / f"seed_{seed}"
        assert json.loads((seed_dir / "unity_gates.json").read_text(encoding="utf-8")) == {
            "seed": seed
        }
        assert (seed_dir / "first_in_session" / "episode_receipt.json").is_file()
        assert (seed_dir / "validation_feet" / "hum_0.csv").read_text(
            encoding="utf-8"
        ) == f"feet of seed {seed}"
        assert json.loads((seed_dir / "injection.json").read_text(encoding="utf-8")) == {
            "seed": seed
        }
        assert (seed_dir / "playmode.log").read_text(encoding="utf-8") == f"log of seed {seed}"
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert set(summary["playmode_seeds"]) == {"11", "22", "33"}
    assert all(item["suite"]["passed"] for item in summary["playmode_seeds"].values())
    assert summary["playmode"]["seeds"] == [11, 22, 33] and summary["playmode"]["passed"] is True
    assert summary["seeds_shared_s"] >= 0  # every seed's job shares the staging, build and EditMode
    assert [s["stage"] for s in summary["stages"]][-3:] == [
        "playmode_seed_11",
        "playmode_seed_22",
        "playmode_seed_33",
    ]


def test_without_seeds_the_suite_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(tmp_path, monkeypatch, "--playmode")
    capsys.readouterr()
    assert [launch["stage"] for launch in launches] == ["build", "editmode", "playmode"]
    assert launches[2]["episode"] == {}  # the stage 2 launches pass an empty object
    assert "-testFilter" not in launches[2]["args"]
    assert not list(out.glob("seed_*"))
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert "playmode_seeds" not in summary and "playmode" in summary


def test_episode_inputs_v2_writes_the_whole_episode_inputs_of_each_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """S3-B35: with ``--episode-inputs v2`` each launch's in/episode.json is make_episode_inputs_v2's bytes for the staged spec (its hash is
    the hash of in/spec.json's bytes, which the episode checks), seed 66 swaps the controller, and a copy is kept per seed."""
    from scenelab.contracts.v2.episode import EpisodeInputsV2

    _, out, launches = _run(
        tmp_path,
        monkeypatch,
        "--seeds",
        "44,55,66",
        "--playmode-filter",
        FILTER,
        "--episode-inputs",
        "v2",
        "--dm1a-promoted",
    )
    capsys.readouterr()
    play = [EpisodeInputsV2.model_validate(launch["episode"]) for launch in launches[2:]]
    assert [e.seed for e in play] == [44, 55, 66]
    assert {e.seed_set for e in play} == {"heldout"}
    assert [e.controller for e in play] == ["reference", "reference", "swapped"]
    assert [e.heldout_camera for e in play] == [False, False, True]
    assert [e.spec_sha256 for e in play] == [launch["spec_sha256"] for launch in launches[2:]]
    for e in play:
        kept = (out / f"seed_{e.seed}" / "episode_inputs.json").read_bytes()
        assert kept == e.canonical_json()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["episode_inputs"] == {"form": "v2", "dm1a_promoted": True}


def test_episode_inputs_v2_refuses_a_seed_outside_the_protocol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, _, launches = _run(tmp_path, monkeypatch, "--seeds", "12", "--episode-inputs", "v2")
    assert code == 2 and launches == []
    assert "no seed set" in capsys.readouterr().out


# --- a campaign's job timeout (--job-timeout-s) ------------------------------------------------------------
def test_a_launch_past_the_job_timeout_ends_the_job_as_its_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, out, launches = _run(
        tmp_path, monkeypatch, "--playmode", "--job-timeout-s", "200", stalls=("editmode",)
    )
    capsys.readouterr()
    # each launch's timeout is what is left of the job's 200 s, below the 900 s per-launch backstop
    assert [launch["stage"] for launch in launches] == ["build", "editmode"]
    assert all(150 < launch["timeout_s"] <= 200 for launch in launches)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["job_timeout_s"] == 200 and summary["job_timeouts"] == ["editmode"]
    assert summary["stages"][-1] == {
        "stage": "editmode",
        "exit_code": None,
        "seconds": summary["stages"][-1]["seconds"],
        "stopped": "job_timeout",
        "job_timeout": True,
    }
    assert (
        code == 1 and summary["passed"] is False
    )  # the summary is written: an outcome, not a crash


def test_each_replay_seed_is_a_job_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(
        tmp_path,
        monkeypatch,
        "--seeds",
        "11,22,33",
        "--job-timeout-s",
        "200",
        stalls=("seed_22",),
    )
    capsys.readouterr()
    play = launches[2:]
    # seed 33 still launches with its own budget: the shared part before the seeds plus its own PlayMode
    assert [launch["episode"]["seed"] for launch in play] == [11, 22, 33]
    assert play[2]["timeout_s"] > 150
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["job_timeouts"] == ["playmode_seed_22"]
    assert summary["playmode_seeds"]["22"]["job_timeout"] is True
    assert "job_timeout" not in summary["playmode_seeds"]["33"]
    assert (out / "seed_22").is_dir()  # what the stopped launch left is kept


def test_a_job_with_no_time_left_launches_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(tmp_path, monkeypatch, "--playmode", "--job-timeout-s", "1e-9")
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert launches == [] and summary["job_timeouts"] == ["build"]
    assert summary["build_success"] is False


def test_a_launch_past_the_backstop_is_a_suite_timeout_with_its_summary_and_no_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """The backstop (no job timeout: a dev run or burn-in) no longer crashes the suite: the launch is recorded as a
    suite timeout, the logs reach the evidence, and the workspace is removed (smoke 2 left two behind)."""
    code, out, _ = _run(tmp_path, monkeypatch, "--playmode", stalls=("playmode",))
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert code == 1 and summary["suite_timeouts"] == ["playmode"] and summary["job_timeouts"] == []
    assert summary["stages"][-1]["stopped"] == "suite_timeout"
    assert (out / "playmode.log").is_file() and not Path(summary["workspace"]).exists()


def test_a_stopped_launch_that_never_loaded_the_project_is_an_editor_hang(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, _ = _run(
        tmp_path,
        monkeypatch,
        "--playmode",
        "--job-timeout-s",
        "200",
        stalls=("playmode",),
        hung=("playmode",),
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["editor_hangs"] == ["playmode"] and summary["job_timeouts"] == []
    assert "Loading completed" not in (out / "playmode.log").read_text(encoding="utf-8")


def test_an_unreadable_log_leaves_a_job_timeout_the_candidates_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, _ = _run(
        tmp_path,
        monkeypatch,
        "--playmode",
        "--job-timeout-s",
        "200",
        stalls=("playmode",),
        no_log=("playmode",),
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["job_timeouts"] == ["playmode"] and summary["editor_hangs"] == []


def test_the_load_watchdog_stops_a_launch_that_has_not_loaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    # bounds of 0 s: the watchdog reads the log at once; a loaded EditMode launch runs on, a hung PlayMode one stops
    _, out, launches = _run(
        tmp_path,
        monkeypatch,
        "--playmode",
        hung=("playmode",),
        watchdog={"editmode": 0.0, "playmode": 0.0},
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert [launch["stage"] for launch in launches] == ["build", "editmode", "playmode"]
    assert summary["editor_hangs"] == ["playmode"] and summary["stages"][1]["exit_code"] == 0


def test_the_build_watchdog_stops_a_build_stalled_at_its_start_up_unload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """The manager's option A (23 Oct): past its bound, a build whose log still ends on its start-up unload is an
    editor hang; one whose log has moved past that line runs on (a bound of 0 s reads the log at once)."""
    _, out, launches = _run(
        tmp_path, monkeypatch, "--playmode", hung=("build",), watchdog={"build": 0.0}
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert [launch["stage"] for launch in launches] == ["build"]
    assert summary["editor_hangs"] == ["build"] and summary["suite_timeouts"] == []
    _, out, launches = _run(
        tmp_path / "healthy", monkeypatch, "--playmode", watchdog={"build": 0.0}
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert [launch["stage"] for launch in launches] == ["build", "editmode", "playmode"]
    assert summary["editor_hangs"] == [] and summary["build_success"] is True


def test_the_build_bound_is_its_recorded_derivation_and_in_the_policy_hash() -> None:
    from scenelab.contracts.v2.campaign import (
        LOAD_WATCHDOG_DERIVATION,
        LOAD_WATCHDOG_S,
        infra_policy,
    )

    build = LOAD_WATCHDOG_DERIVATION["build"]
    assert LOAD_WATCHDOG_S["build"] == math.ceil(float(build["p99_9_s"]) * 1.5) == 123  # type: ignore[arg-type]
    for stage in ("editmode", "playmode"):
        derived = float(LOAD_WATCHDOG_DERIVATION[stage]["p99_9_s"]) * 1.5  # type: ignore[arg-type]
        assert abs(LOAD_WATCHDOG_S[stage] - derived) <= 1.0
    assert infra_policy()["load_watchdog_derivation"] == LOAD_WATCHDOG_DERIVATION


def test_a_replay_seed_that_hangs_ends_the_call_as_infrastructure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(
        tmp_path,
        monkeypatch,
        "--seeds",
        "11,22,33",
        "--job-timeout-s",
        "200",
        stalls=("seed_22",),
        hung=("seed_22",),
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["editor_hangs"] == ["playmode_seed_22"]
    assert [launch["episode"].get("seed") for launch in launches[2:]] == [
        11,
        22,
    ]  # seed 33 is not launched


def test_a_build_hang_is_read_from_its_start_up_signature(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, _ = _run(
        tmp_path,
        monkeypatch,
        "--playmode",
        "--job-timeout-s",
        "200",
        stalls=("build",),
        hung=("build",),
    )
    capsys.readouterr()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["editor_hangs"] == ["build"]
    module = runpy.run_path(str(SUITE))
    log = tmp_path / "build.log"
    log.write_text(HUNG.replace("      Application", "Start importing Assets/x\n      Application"))
    assert module["hung_before_load"](log, "build") is False  # the build had begun its work
