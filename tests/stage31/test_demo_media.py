"""DEC-114: the demo's frames become one playable file per episode (no new system packages: Pillow GIF)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from scenelab.stage31.core import Candidate, Task, Verification
from scenelab.stage31.demo_media import (
    DEFAULT_FRAME_REQUEST,
    MANIFEST_NAME,
    build_episode_media,
    demo_frames_request,
)
from scenelab.stage31.execute import DEMO_CAPTURE_TIMEOUT_FACTOR, UnityV3Executor


def _episode(root: Path, name: str, *, frames: int = 5, declared: int | None = None) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    for index in range(frames):
        Image.new("RGB", (64, 36), (index * 40 % 256, 80, 200)).save(
            directory / f"frame_{index:06d}.png"
        )
    (directory / "frames.json").write_text(
        json.dumps(
            {
                "fps": 25,
                "count": frames if declared is None else declared,
                "width": 64,
                "height": 36,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return directory


def test_each_episode_of_frames_becomes_an_animated_gif_at_the_recorded_rate(
    tmp_path: Path,
) -> None:
    _episode(tmp_path, "hazard", frames=5)
    _episode(tmp_path, "control", frames=3)
    manifest = build_episode_media(tmp_path)
    assert manifest["problems"] == []
    assert [item["episode"] for item in manifest["episodes"]] == ["control", "hazard"]
    with Image.open(tmp_path / "hazard.gif") as gif:
        assert gif.n_frames == 5
        assert gif.info["duration"] == 40  # 25 fps
    with Image.open(tmp_path / "control.gif") as gif:
        assert gif.n_frames == 3
    hazard = next(item for item in manifest["episodes"] if item["episode"] == "hazard")
    assert hazard["frames"] == 5 and hazard["fps"] == 25 and hazard["file"] == "hazard.gif"
    assert len(hazard["sha256"]) == 64
    assert json.loads((tmp_path / MANIFEST_NAME).read_text(encoding="utf-8")) == manifest


def test_an_episode_with_missing_frames_is_reported_not_played(tmp_path: Path) -> None:
    _episode(tmp_path, "hazard", frames=4, declared=5)
    manifest = build_episode_media(tmp_path)
    assert manifest["episodes"] == []
    assert any(
        "hazard" in problem and "4" in problem and "5" in problem
        for problem in manifest["problems"]
    )
    assert not (tmp_path / "hazard.gif").exists()


def test_a_run_that_wrote_no_frames_says_so(tmp_path: Path) -> None:
    manifest = build_episode_media(tmp_path)
    assert manifest["episodes"] == []
    assert manifest["problems"] == ["no episode frames under the media directory"]


def test_the_gif_is_rebuilt_deterministically(tmp_path: Path) -> None:
    _episode(tmp_path, "hazard")
    first = build_episode_media(tmp_path)
    second = build_episode_media(tmp_path)
    assert first == second


def test_the_frame_request_names_the_directory_and_the_agreed_rate(tmp_path: Path) -> None:
    request = demo_frames_request(tmp_path / "x")
    assert request == {"dir": str(tmp_path / "x"), **DEFAULT_FRAME_REQUEST}
    assert DEFAULT_FRAME_REQUEST == {"fps": 25, "width": 960, "height": 540, "max_frames": 1500}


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
    return Verification(predicates={"ok": True}, compile_fidelity=True, outcome_code="REACHED_GOAL")


def _run(tmp_path: Path, *, capture: bool, media: Path | None, write_frames: bool = False) -> dict:
    out = tmp_path / "out"

    def runner(command, **kwargs):
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps({"seed": 11, "exit_code": 0}) + "\n")
        job = json.loads((out / "job.json").read_text())
        if write_frames and "demo_frames" in job:
            _episode(Path(job["demo_frames"]["dir"]), "hazard", frames=3)
        return subprocess.CompletedProcess(command, 0, "", "")

    executor = UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
        capture=capture,
        demo_media_dir=media,
    )
    executor.execute(
        task=_task(),
        candidate=Candidate("candidate-0123456789abcdef", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(out),
    )
    return json.loads((out / "job.json").read_text())


def test_the_job_asks_for_frames_only_for_a_capturing_demo_executor(tmp_path: Path) -> None:
    media = tmp_path / "media"
    job = _run(tmp_path / "a", capture=True, media=media)
    request = job["demo_frames"]
    assert request["dir"].startswith(str(media / "c1-c"))
    assert {key: request[key] for key in DEFAULT_FRAME_REQUEST} == DEFAULT_FRAME_REQUEST
    # a counted run (no capture), or a capturing executor without a media directory, never carries the key
    assert "demo_frames" not in _run(tmp_path / "b", capture=False, media=None)
    assert "demo_frames" not in _run(tmp_path / "c", capture=True, media=None)


def test_after_the_job_the_executor_builds_the_playable_files(tmp_path: Path) -> None:
    media = tmp_path / "media"
    job = _run(tmp_path, capture=True, media=media, write_frames=True)
    directory = Path(job["demo_frames"]["dir"])
    assert (directory / "hazard.gif").is_file()
    assert json.loads((directory / MANIFEST_NAME).read_text())["problems"] == []


def test_a_run_whose_unity_wrote_no_frames_still_succeeds_and_records_why(tmp_path: Path) -> None:
    media = tmp_path / "media"
    job = _run(tmp_path, capture=True, media=media, write_frames=False)
    manifest = json.loads((Path(job["demo_frames"]["dir"]) / MANIFEST_NAME).read_text())
    assert manifest["episodes"] == [] and manifest["problems"]


def test_a_media_directory_without_capture_is_refused() -> None:
    with pytest.raises(ValueError, match="capture"):
        UnityV3Executor(
            verifier=_verifier, capture=False, demo_media_dir=Path("/x"), lock_mode="none"
        )


def test_the_demo_media_directory_defaults_to_data_and_can_be_switched_off(tmp_path: Path) -> None:
    from scenelab.stage31.demo_media import DEFAULT_MEDIA_ROOT, demo_media_directory

    out = tmp_path / "stage31-demo-r1"
    assert demo_media_directory(out, None, disabled=False) == DEFAULT_MEDIA_ROOT / "stage31-demo-r1"
    assert str(DEFAULT_MEDIA_ROOT).startswith("/data/")
    assert demo_media_directory(out, tmp_path / "m", disabled=False) == tmp_path / "m"
    assert demo_media_directory(out, None, disabled=True) is None


def test_the_demo_parser_takes_media_options_and_no_other_action_does() -> None:
    import argparse

    from scenelab.commands import stage31

    parser = argparse.ArgumentParser()
    stage31._configure(parser)
    args = parser.parse_args(
        [
            "demo",
            "--tasks",
            "t.json",
            "--out",
            "o",
            "--budget-usd",
            "0.5",
            "--media-dir",
            "/m",
            "--no-media",
        ]
    )
    assert str(args.media_dir) == "/m" and args.no_media is True
    with pytest.raises(SystemExit):
        parser.parse_args(
            [
                "benchmark",
                "--tasks",
                "t.json",
                "--out",
                "o",
                "--budget-usd",
                "0.5",
                "--media-dir",
                "/m",
            ]
        )


@pytest.mark.parametrize(
    "bad",
    [
        {"dir": "relative", "fps": 25, "width": 960, "height": 540},
        {
            "dir": "/data/x",
            "fps": 30,
            "width": 960,
            "height": 540,
        },  # the sim frame is 20 ms: fps must divide 50
        {"dir": "/data/x", "fps": 25, "width": 4000, "height": 540},
        {"dir": "/data/x", "fps": 25, "width": 960, "height": 541},
    ],
)
def test_a_demo_frames_request_the_harness_cannot_honour_is_refused(bad) -> None:
    from scenelab.stage31.execute import demo_frames_block

    with pytest.raises(ValueError):
        demo_frames_block(bad)


@pytest.mark.parametrize("capability", range(1, 10))
def test_all_nine_capability_episodes_get_frames_in_a_demo_and_never_in_a_counted_run(
    tmp_path: Path, capability: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-114 (manager's watch item): the capability episodes run as hazard / control / replay, not 'demo'."""
    import scenelab.stage31.execute as execute_module

    # the control and forced-entry derivations need a real scene; this test is about the frames key only
    monkeypatch.setattr(execute_module, "derive_control_scene", lambda scene, capability: {})
    monkeypatch.setattr(execute_module, "derive_forced_entry_scene", lambda scene: {})
    task = Task(
        task_id=f"s31-c{capability}",
        capability=capability,
        task_kind="C",
        prompt="p",
        truth={"capability": capability},
        expected_outcome="REACHED_GOAL",
    )
    for purpose in ("hazard", "control", "replay"):
        for counted in (False, True):
            out = tmp_path / f"{purpose}-{counted}"

            def runner(command, _out=out, **kwargs):
                _out.mkdir(parents=True, exist_ok=True)
                (_out / "summary.json").write_text(json.dumps({"seed": 11, "exit_code": 0}) + "\n")
                job = json.loads((_out / "job.json").read_text())
                if "demo_frames" in job:
                    _episode(Path(job["demo_frames"]["dir"]), "hazard", frames=2)
                return subprocess.CompletedProcess(command, 0, "", "")

            executor = UnityV3Executor(
                verifier=_verifier,
                project=tmp_path / "UnityProjectV3",
                suite_script=tmp_path / "suite.py",
                lock_mode="none",
                runner=runner,
                capture=not counted,
                demo_media_dir=None if counted else tmp_path / "media",
            )
            executor.execute(
                task=task,
                candidate=Candidate("candidate-0123456789abcdef", {"capability": capability}),
                seed=11,
                purpose=purpose,  # type: ignore[arg-type]
                evidence_dir=str(out),
            )
            job = json.loads((out / "job.json").read_text())
            if counted:
                assert "demo_frames" not in job
            else:
                frames = Path(job["demo_frames"]["dir"])
                assert (
                    frames / "hazard.gif"
                ).is_file()  # frames produced and turned into a playable file
                assert f"s31-c{capability}" in str(frames) and purpose in frames.name


def _command_of(tmp_path: Path, **executor_kwargs) -> list[str]:
    seen: list[list[str]] = []

    def runner(command, **kwargs):
        seen.append(list(command))
        out = tmp_path / "out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps({"seed": 11, "exit_code": 0}) + "\n")
        return subprocess.CompletedProcess(command, 0, "", "")

    UnityV3Executor(
        verifier=_verifier,
        project=tmp_path / "UnityProjectV3",
        suite_script=tmp_path / "suite.py",
        lock_mode="none",
        runner=runner,
        load_watchdog_s=190.0,
        job_timeout_s=230.0,
        suite_timeout_s=600.0,
        **executor_kwargs,
    ).execute(
        task=_task(),
        candidate=Candidate("candidate-0123456789abcdef", {"capability": 1}),
        seed=11,
        purpose="hazard",
        evidence_dir=str(tmp_path / "out"),
    )
    return seen[0]


def test_a_capturing_demo_gets_longer_job_and_suite_timeouts_but_not_a_longer_load_watchdog(
    tmp_path: Path,
) -> None:
    """The first real capture run was killed by the policy's job timeout (230.7 s, derived from uncaptured runs)
    with a truncated humanoid_steps.jsonl: rendering 25 frames per simulated second makes an episode slower."""
    plain = _command_of(tmp_path / "plain")
    captured = _command_of(tmp_path / "cap", capture=True, demo_media_dir=tmp_path / "media")

    def value(command: list[str], flag: str) -> float:
        return float(command[command.index(flag) + 1])

    assert value(plain, "--job-timeout-s") == 230.0 and value(plain, "--timeout-s") == 600.0
    assert value(captured, "--job-timeout-s") == 230.0 * DEMO_CAPTURE_TIMEOUT_FACTOR
    assert value(captured, "--timeout-s") == 600.0 * DEMO_CAPTURE_TIMEOUT_FACTOR
    assert value(captured, "--load-watchdog-s") == value(plain, "--load-watchdog-s") == 190.0
