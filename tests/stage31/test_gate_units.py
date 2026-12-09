"""The gate-week systemd units: one resumable unit per phase, never auto-started."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "install_stage31_units.py"
spec = importlib.util.spec_from_file_location("install_stage31_units", SCRIPT)
assert spec and spec.loader
units = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = units
spec.loader.exec_module(units)


def _render(phase) -> str:  # type: ignore[no-untyped-def]
    return units.render(
        phase,
        checkout=Path("/work/run"),
        uv="/bin/uv",
        env_file=Path("/home/x/.env"),
        runs=Path("/data/runs"),
        sealed=Path("/data/sealed"),
    )


def test_there_is_one_unit_per_phase() -> None:
    assert [p.action for p in units.PHASES] == [
        "calibrate",
        "reference",
        "recount",
        "night",
        "rehearse",
        "benchmark",
        "mev",
    ]
    assert len({p.unit for p in units.PHASES}) == len(units.PHASES)


@pytest.mark.parametrize("phase", units.PHASES, ids=lambda p: p.action)
def test_each_unit_is_resumable_and_waits_for_a_person_on_attention(phase) -> None:  # type: ignore[no-untyped-def]
    text = _render(phase)
    assert "Restart=on-abnormal" in text
    assert "Restart=always" not in text and "Restart=on-failure" not in text
    assert "NoNewPrivileges=yes" in text
    assert "sudo" not in text
    # a stable per-phase output directory is what makes a restart a resume
    if phase.script:
        assert f"--out /data/runs/{phase.action}" in text
        assert "--resume" in text and "--production-verifier" in text
    elif phase.sequence:
        # the night unit runs the reference steps (eight caps, then cap 3 alone: DEC-114) and the calibration
        # into their own directories
        for out in ("reference", "reference-cap3", "calibrate"):
            assert f"--out /data/runs/{out}" in text
    else:
        assert f"--out /data/runs/{phase.action}" in text
        assert f"--budget-usd {phase.budget_usd:g}" in text
    if phase.script:
        assert "--env-file" not in text  # no model call: nothing to read from the env file
    else:
        assert "--env-file /home/x/.env" in text
    assert "WorkingDirectory=/work/run" in text


def test_sealed_sets_are_named_not_read() -> None:
    by_action = {p.action: _render(p) for p in units.PHASES}
    assert "--tasks /data/sealed/O1.json --tasks /data/sealed/O2.json" in by_action["benchmark"]
    assert "--tasks /data/sealed/R1.json --tasks /data/sealed/R2.json" in by_action["rehearse"]
    assert "sealed" not in by_action["calibrate"] and "sealed" not in by_action["mev"]


def test_budgets_match_the_per_run_caps_and_calibrate_takes_no_config() -> None:
    by_action = {p.action: _render(p) for p in units.PHASES}
    assert "--config opus-reference-v1" in by_action["reference"]
    assert "--budget-usd 5" in by_action["reference"]
    assert "--config" not in by_action["calibrate"]
    for action in ("rehearse", "benchmark", "mev"):
        assert "--config haiku-benchmark-v1" in by_action[action]
        assert re.search(r"--budget-usd 2(\s|$)", by_action[action])


def test_install_never_enables_or_replaces(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert units.main(["--install", "--dest", str(tmp_path), "--uv", "/bin/uv"]) == 0
    assert len(list(tmp_path.glob("*.service"))) == 7
    assert "not enabled or started" in capsys.readouterr().out
    (tmp_path / "scenelab-s31-mev.service").write_text("edited by hand")
    assert units.main(["--install", "--dest", str(tmp_path), "--uv", "/bin/uv"]) == 1
    assert (tmp_path / "scenelab-s31-mev.service").read_text() == "edited by hand"


def test_a_replay_must_reuse_the_selected_executions_perturbation(tmp_path) -> None:
    import json

    from scenelab.commands.verify_stage31 import _audit_perturbations
    from scenelab.stage31.perturbation_profile import profile_sha256

    sha = profile_sha256()

    def write(name: str, seed: int, delay: int) -> str:
        directory = tmp_path / name
        directory.mkdir()
        (directory / "episode_receipt.json").write_text(
            json.dumps(
                {
                    "perturbation_profile_sha256": sha,
                    "perturbation": {
                        "schema_version": "stage31-perturbation/v2",
                        "seed": seed,
                        "capability": 1,
                        "profile_sha256": sha,
                        "start_delay_frames": delay,
                        "entities": {"ball": {"group": "actor", "lateral_m": 0.001 * seed}},
                    },
                }
            )
        )
        return str(directory)

    def record(replay_seed: int, replay_delay: int) -> dict:
        return {
            "task_id": "s31-c1",
            "selection": {"execution_index": 0, "replay_index": 1},
            "executions": [
                {"evidence_dir": write(f"hz{replay_seed}", 7, 1)},
                {"evidence_dir": write(f"rp{replay_seed}", replay_seed, replay_delay)},
            ],
        }

    ok, detail = _audit_perturbations([record(7, 1)], sha)
    assert ok, detail
    ok, detail = _audit_perturbations([record(9, 2)], sha)
    assert not ok and any("replay_draw_differs_from_selected" in p for p in detail["problems"])


def test_the_night_unit_is_the_references_then_the_calibration_and_the_calibration_ledger_is_shared() -> (
    None
):
    by_action = {p.action: p for p in units.PHASES}
    night = _render(by_action["night"])
    assert by_action["night"].sequence == ("night-reference", "night-reference-cap3", "calibrate")
    assert night.count("scripts/stage31_run_steps.py") == 1
    steps = {p.step: p for p in units.NIGHT_STEPS}
    reference = units.phase_command(
        steps["night-reference"],
        uv="/bin/uv",
        env_file=Path("/home/x/.env"),
        runs=Path("/data/runs"),
        sealed=Path("/data/sealed"),
    )
    calibrate = units.phase_command(
        by_action["calibrate"],
        uv="/bin/uv",
        env_file=Path("/home/x/.env"),
        runs=Path("/data/runs"),
        sealed=Path("/data/sealed"),
    )
    # the calibration command is byte-identical to its own unit's, so they resume each other's ledger
    assert reference in night and calibrate in night
    assert night.index(reference) < night.index(calibrate)
    assert "sealed" not in night


def test_the_recount_unit_covers_the_nine_canonical_tasks_on_three_seeds_and_resumes() -> None:
    by_action = {p.action: p for p in units.PHASES}
    text = _render(by_action["recount"])
    for number in range(1, 10):
        assert f"--task-id s31-c{number} " in text
    assert text.count("--seed ") == 3 and "--seed 11 --seed 22 --seed 33" in text
    assert "--resume" in text and "--production-verifier" in text
    assert "--envelope" not in text  # the committed envelopes, as a counted evaluation
    assert "Restart=on-abnormal" in text
