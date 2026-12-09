from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3.determinism import (
    derive_tau,
    evidence_hashes,
    floor_for,
    launch_scalars,
)

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"


def _launch(root: Path, name: str, final_z: float) -> Path:
    directory = root / name
    (directory / "telemetry").mkdir(parents=True)
    (directory / "telemetry" / "actors.csv").write_text(
        HEADER
        + "1,0.02,car,chassis,dynamic_actor,0,0,0,0,0,1,0,0,0,active\n"
        + f"2,0.04,car,chassis,dynamic_actor,0,0,{final_z},0,0,2,0,0,0,active\n",
        encoding="utf-8",
    )
    (directory / "contacts.jsonl").write_text(
        json.dumps({"type": "header"})
        + "\n"
        + json.dumps({"type": "contact", "event": "begin", "t": 0.5, "impulse": 2.0})
        + "\n",
        encoding="utf-8",
    )
    return directory


def test_identical_launches_have_identical_hashes_and_zero_spread(tmp_path: Path) -> None:
    launches = [_launch(tmp_path, f"l{i}", 1.0) for i in range(5)]
    assert len({tuple(sorted(evidence_hashes(p).items())) for p in launches}) == 1
    scalars = [launch_scalars(p) for p in launches]
    tau = derive_tau(scalars, floors={name: floor_for(name) for name in scalars[0]})
    assert tau["car.chassis.final_z_m"] == pytest.approx(1e-3)
    assert tau["contacts.first_begin_s"] == pytest.approx(2e-2)


def test_tau_is_twice_the_spread_when_it_exceeds_the_floor(tmp_path: Path) -> None:
    scalars = [launch_scalars(_launch(tmp_path, f"l{i}", 1.0 + 0.01 * i)) for i in range(5)]
    tau = derive_tau(scalars, floors={name: floor_for(name) for name in scalars[0]})
    assert tau["car.chassis.final_z_m"] == pytest.approx(0.08)
    assert tau["car.chassis.path_length_m"] == pytest.approx(0.08)


def test_floor_by_unit_suffix() -> None:
    assert floor_for("a.max_speed_m_s") == 1e-3
    assert floor_for("a.final_x_m") == 1e-3
    assert floor_for("contacts.impulse_sum_ns") == 1e-3
    assert floor_for("something_unitless") == 1e-3


def test_seeds_with_byte_identical_telemetry_are_one_trial(tmp_path: Path) -> None:
    from scenelab.verify_v3.determinism import seeds_are_distinct_trials

    same = {seed: _launch(tmp_path, f"s{seed}", 1.0) for seed in (11, 22, 33)}
    ok, identical = seeds_are_distinct_trials(same)
    assert not ok and identical == ["11=22", "22=33"]
    varied = {seed: _launch(tmp_path, f"v{seed}", 1.0 + seed / 1000) for seed in (11, 22, 33)}
    assert seeds_are_distinct_trials(varied) == (True, [])


def test_tau_launches_must_repeat_one_perturbation_draw(tmp_path: Path) -> None:
    from scenelab.verify_v3.determinism import tau_launches_share_one_draw

    def launch(name: str, delay: int) -> Path:
        directory = tmp_path / name
        directory.mkdir()
        (directory / "episode_receipt.json").write_text(
            json.dumps({"perturbation": {"seed": 11, "start_delay_frames": delay}})
        )
        return directory

    same = [launch(f"a{i}", 2) for i in range(5)]
    assert tau_launches_share_one_draw(same) == (True, "one draw")
    mixed = [*same[:4], launch("b", 3)]
    ok, reason = tau_launches_share_one_draw(mixed)
    assert not ok and "2 different" in reason


def test_tau_draw_ignores_the_read_back_position(tmp_path: Path) -> None:
    from scenelab.verify_v3.determinism import tau_launches_share_one_draw

    def launch(name: str, x: float, along: float) -> Path:
        directory = tmp_path / name
        directory.mkdir()
        entity = {"along_m": along, "lateral_m": 0.01, "yaw_deg": 0.5, "position": [x, 0.9, 0.0]}
        (directory / "episode_receipt.json").write_text(
            json.dumps({"perturbation": {"entities": {"humanoid": entity}}})
        )
        return directory

    settled = [launch("a", -0.0279, 0.02), launch("b", -0.0293, 0.02)]
    assert tau_launches_share_one_draw(settled) == (True, "one draw")
    redrawn = [launch("c", -0.0279, 0.02), launch("d", -0.0279, 0.03)]
    assert not tau_launches_share_one_draw(redrawn)[0]
