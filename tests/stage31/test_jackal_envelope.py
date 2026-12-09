"""S-JACKAL: the stop rows are recomputed from the telemetry, a failed stop makes the set unusable, and the
measured entry is what the verifier loads (docs/stage31/jackal_envelope_prereg.md)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from scenelab.paths import repo_root

_spec = importlib.util.spec_from_file_location(
    "stage31_jackal_envelope", repo_root() / "scripts" / "stage31_jackal_envelope.py"
)
assert _spec is not None and _spec.loader is not None
jackal = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = jackal
_spec.loader.exec_module(jackal)

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"


def _launch(
    directory: Path, *, decel: float = 2.0, latency: float = 0.02, **stop_extra: object
) -> None:
    """One launch: the ten pre-registered stops, each a ramp to 0 at ``decel`` after ``latency``."""
    directory.mkdir(parents=True)
    stops, t = [], 0.0
    lines = [HEADER]
    frame = 0
    for speed in jackal.SPEEDS:
        command = t + 1.0
        stop_time = latency + (speed - 0.1) / decel  # the 0.1 m/s mark
        while t < command + latency + speed / decel + 0.5:
            t = round(t + 0.02, 2)
            frame += 1
            v = (
                speed
                if t <= command + latency
                else max(0.0, speed - decel * (t - command - latency))
            )
            lines.append(f"{frame},{t},jackal,jackal_chassis,robot,0,0,0,0,0,{v},0,0,0,active\n")
        stops.append(
            {
                "commanded_speed_m_s": speed,
                "command_t_s": command,
                "trigger_speed_m_s": speed,
                "latency_s": latency + 0.03 * speed / decel,
                "stop_time_s": stop_time,
                "rest_time_s": speed / decel + latency,
                "stop_distance_m": speed**2 / (2 * decel),
                "max_tilt_deg": 0.1,
                "max_lateral_m": 0.001,
                "timed_out": False,
                **stop_extra,
            }
        )
    (directory / "telemetry").mkdir()
    (directory / "telemetry" / "actors.csv").write_text("".join(lines), encoding="utf-8")
    metrics = {
        "calibration_stops": stops,
        "calibration_stops_done": True,
        "calibration_stops_planned": len(stops),
        "jackal_entered_water": False,
    }
    (directory / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    (directory / "contacts.jsonl").write_text("", encoding="utf-8")


def test_the_pre_registered_schedule_is_two_passes_over_five_speeds() -> None:
    assert sorted(set(jackal.SPEEDS)) == [0.4, 0.6, 0.8, 1.0, 1.2]
    assert all(jackal.SPEEDS.count(speed) == 2 for speed in set(jackal.SPEEDS))
    assert list(jackal.SEEDS) == list(range(1201, 1209))
    job = jackal.build_job(1201)
    assert job["purpose"] == "calibration"
    assert job["calibration_stops"]["speeds_m_s"] == list(jackal.SPEEDS)
    assert "control_scene" not in job and "forced_entry_scene" not in job


def test_the_derived_entry_is_the_shared_rule_on_the_rows(tmp_path: Path) -> None:
    for seed in jackal.SEEDS:
        _launch(tmp_path / f"jackal-stop-s{seed}")
    assert jackal.derive(tmp_path) == 0
    entry = json.loads((tmp_path / "envelope_entry.json").read_text())
    assert entry["actor_type"] == "jackal_arm_v1" and entry["pending"] is False
    assert entry["runs"] == 80
    assert entry["domain"]["speed_min_m_s"] == 0.4 and entry["domain"]["speed_max_m_s"] == 1.2
    assert entry["a_cal_m_s2"] == pytest.approx(2.0, abs=0.05)


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ({"timed_out": True}, "no stop within the timeout"),
        ({"max_tilt_deg": 12.0}, "tilt"),
        ({"max_lateral_m": 0.3}, "lateral"),
    ],
)
def test_a_failed_stop_makes_the_set_unusable(
    tmp_path: Path, extra: dict, reason: str, capsys
) -> None:
    for seed in jackal.SEEDS:
        _launch(tmp_path / f"jackal-stop-s{seed}", **(extra if seed == 1205 else {}))
    assert jackal.derive(tmp_path) == 1
    assert reason in capsys.readouterr().out
    assert not (tmp_path / "envelope_entry.json").exists()


def test_rows_that_disagree_with_the_telemetry_make_the_set_unusable(
    tmp_path: Path, capsys
) -> None:
    for seed in jackal.SEEDS:
        _launch(
            tmp_path / f"jackal-stop-s{seed}", **({"stop_time_s": 0.05} if seed == 1203 else {})
        )
    assert jackal.derive(tmp_path) == 1
    assert "telemetry stop time" in capsys.readouterr().out


def test_a_missing_launch_makes_the_set_unusable(tmp_path: Path, capsys) -> None:
    for seed in list(jackal.SEEDS)[:-1]:
        _launch(tmp_path / f"jackal-stop-s{seed}")
    assert jackal.derive(tmp_path) == 1
    assert "7 launches, 8 pre-registered" in capsys.readouterr().out


def test_a_body_contact_other_than_wheels_on_ground_fails_the_launch(tmp_path: Path) -> None:
    _launch(tmp_path / "jackal-stop-s1201")
    bundle = tmp_path / "jackal-stop-s1201"
    contact = {
        "type": "contact",
        "event": "begin",
        "t": 3.0,
        "actor_a": "jackal_arm_v1",
        "part_a": "left_pad",
        "actor_b": "ground",
        "part_b": "pad",
    }
    (bundle / "contacts.jsonl").write_text(json.dumps(contact) + "\n")
    found = jackal.launch_failures(bundle, json.loads((bundle / "metrics.json").read_text()))
    assert found and "contact" in found[0]
