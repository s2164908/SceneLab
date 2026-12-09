"""DEC-82 class D: the job generator's geometry and ordering, and the reader's accuracy and detection criteria."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


jobs = _load("stage31_class_d_jobs")
read = _load("stage31_class_d_read")
THETA = jobs.DEFAULT_THETA


def test_box_mass_and_speed_respect_the_limits_and_give_the_requested_impulse() -> None:
    for impulse in (0.005, 0.0196, 0.39, 1.3, 4.8, 14.4, 30.0, 48.0):
        mass, speed, nominal = jobs.box_mass_speed(impulse)
        assert jobs.MASS_MIN_KG <= mass <= jobs.MASS_MAX_KG
        assert speed <= jobs.SPEED_MAX_M_S + 1e-9
        assert nominal == pytest.approx(min(impulse, jobs.J_CAP_NS))


@pytest.mark.parametrize("family", ["jackal", "humanoid"])
def test_every_launch_builds_with_boxes_moving_toward_their_part_from_a_clear_start(
    family: str,
) -> None:
    for launch in range(len(jobs.LAUNCHES[family])):
        job, plan = jobs.build_class_d_job(family, 3, launch, THETA)
        assert job["purpose"] == "calibration"
        scene = job["scene"]
        ids = {b["body_id"]: b for b in scene["bodies"]}
        assert not any(p in ids for p in jobs.PLATES)
        assert len(job["calibration_projectiles"]) == len(plan["boxes"]) >= 1
        for box, entry in zip(plan["boxes"], job["calibration_projectiles"], strict=True):
            body = ids[box["body_id"]]
            assert body["body_kind"] == "dynamic"
            assert entry["body_id"] == box["body_id"]
            assert body["mass_kg"] == pytest.approx(box["mass_kg"])
            speed = math.hypot(entry["velocity_m_s"][0], entry["velocity_m_s"][2])
            assert speed == pytest.approx(box["speed_m_s"])
            assert entry["velocity_m_s"][1] == 0.0
            # the box starts on the opposite side of the actor from where it is going
            start = body["pose"]["position"]
            target = jobs.actor_world(scene, family, 3, jobs.TARGETS[family][box["target"]].local)
            toward = (target[0] - start["x"]) * entry["velocity_m_s"][0] + (
                target[2] - start["z"]
            ) * entry["velocity_m_s"][2]
            assert toward > 0
            # clear of the ground (the contact offset is 0.01 m) and of the actor's own volume at the start
            half_height = body["colliders"][0]["size_m"][1] / 2
            assert start["y"] - half_height > 0.012
            assert box["gap_m"] >= jobs.MIN_GAP_M - 1e-9
            distance = math.hypot(target[0] - start["x"], target[2] - start["z"])
            assert distance > 0.35


def test_head_boxes_come_along_z_through_the_gap_between_the_shoulders() -> None:
    """Class D r1: ±x head boxes met the upper arms first (0 of 50 reached the head); the head must be struck from ±z."""
    heads = [t for t in jobs.TARGETS["humanoid"].values() if t.cls == "humanoid.head"]
    assert {t.direction for t in heads} == {(0, 1), (0, -1)}
    for target in heads:
        assert target.box[2] <= 0.18  # the head link is 0.18 m wide; the arms hang at |x| 0.21
        assert target.surface_m == pytest.approx(0.09)  # half the head link's depth


def test_a_class_filter_keeps_only_the_boxes_of_the_named_classes() -> None:
    kept = 0
    for launch in range(len(jobs.LAUNCHES["humanoid"])):
        _, plan = jobs.build_class_d_job("humanoid", 2, launch, THETA, classes={"humanoid.head"})
        assert {b["class"] for b in plan["boxes"]} == {"humanoid.head"}
        kept += len(plan["boxes"])
    assert kept == 5  # one box per level 0.3, 1, 2, 3, 10
    _, full = jobs.build_class_d_job("humanoid", 2, 0, THETA)
    assert len(full["boxes"]) == 6


def test_hits_are_ordered_so_a_large_hit_does_not_move_the_actor_before_a_small_one() -> None:
    # wheels of the first Jackal launch arrive in increasing level order; feet arrive after the head and pelvis
    _, plan = jobs.build_class_d_job("jackal", 1, 0, THETA)
    wheels = [b for b in plan["boxes"] if b["class"] == "jackal.wheel"]
    assert [b["planned_arrival_s"] for b in wheels] == sorted(
        b["planned_arrival_s"] for b in wheels
    )
    for launch in range(3):
        _, plan = jobs.build_class_d_job("humanoid", 1, launch, THETA)
        light = [b["planned_arrival_s"] for b in plan["boxes"] if b["class"] != "humanoid.foot"]
        feet = [b["planned_arrival_s"] for b in plan["boxes"] if b["class"] == "humanoid.foot"]
        assert min(feet) > max(light)


def test_the_start_jitter_port_matches_the_perturbation_receipts_of_calibration_r1() -> None:
    # humanoid seeds 1 and 2: lateral and along from episode_receipt.json of artifacts/stage31-contact-calib-r1
    lateral, along, _ = jobs._splitmix_draws3(1, "humanoid")
    assert lateral * 0.05 == pytest.approx(-0.021933837, abs=1e-8)
    assert along * 0.05 == pytest.approx(-0.039951179, abs=1e-8)


def _bundle(
    tmp_path: Path,
    box: dict,
    *,
    total: float,
    peak: float,
    final: tuple[float, float],
    hit: bool = True,
) -> Path:
    bundle = tmp_path / "jackal-s1-l0"
    (bundle / "telemetry").mkdir(parents=True)
    (bundle / "plan.json").write_text(json.dumps({"boxes": [box]}))
    rows = []
    if hit:
        rows.append(
            {
                "type": "contact",
                "event": "end",
                "actor_a": box["body_id"],
                "part_a": "projectile",
                "actor_b": "jackal",
                "part_b": box["part"],
                "impulse_total_ns": total,
                "impulse_peak_ns": peak,
            }
        )
        # the same pair from the other side must not be counted
        rows.append(
            {
                **rows[0],
                "actor_a": "jackal",
                "part_a": box["part"],
                "actor_b": box["body_id"],
                "part_b": "projectile",
            }
        )
    (bundle / "contacts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (bundle / "telemetry" / "actors.csv").write_text(
        "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"
        f"1,0.02,{box['body_id']},projectile,dynamic_prop,0,0,0,{box['direction'][0] * box['speed_m_s']},0,{box['direction'][2] * box['speed_m_s']},0,0,0,active\n"
        f"2,5.0,{box['body_id']},projectile,dynamic_prop,0,0,0,{final[0]},0,{final[1]},0,0,0,active\n"
    )
    return tmp_path


def _box(k: float, theta: float = 1.3) -> dict:
    return {
        "body_id": f"cd_wheel_lf_k{k:g}",
        "class": "jackal.wheel",
        "part": "wheel_lf",
        "k": k,
        "theta_ns": theta,
        "impulse_nominal_ns": k * theta,
        "mass_kg": 2.0,
        "speed_m_s": 0.5 * k * theta,
        "direction": [1.0, 0.0, 0.0],
    }


def test_the_reader_takes_the_true_impulse_from_the_box_momentum_and_counts_one_side() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        box = _box(2.0)  # speed 1.3 m/s, m 2 kg: J nominal 2.6 when it stops
        bundle = _bundle(Path(raw), box, total=2.6, peak=1.6, final=(0.0, 0.0)) / "jackal-s1-l0"
        row = read.read_box(bundle, box)
    assert row["hit"] is True
    assert row["j_true_ns"] == pytest.approx(2.0 * 1.3)
    assert row["logged_total_target_ns"] == pytest.approx(
        2.6
    )  # not 5.2: the other side is not summed
    assert row["ratio"] == pytest.approx(1.0)
    assert row["detected"] is True  # 1.6 > theta 1.3


def test_a_box_that_never_touched_its_part_is_a_miss_and_not_a_detection() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        box = _box(1.0)
        bundle = (
            _bundle(Path(raw), box, total=0.0, peak=0.0, final=(0.65, 0.0), hit=False)
            / "jackal-s1-l0"
        )
        row = read.read_box(bundle, box)
    assert row["hit"] is False and row["ratio"] is None and row["detected"] is False


def _rows(k: float, detected: list[bool], ratio: float = 1.0) -> list[dict]:
    return [
        {
            "class": "jackal.wheel",
            "k": k,
            "theta_ns": 1.3,
            "hit": True,
            "detected": d,
            "ratio": ratio,
            "j_true_ns": k * 1.3,
            "peak_target_ns": 1.0,
            "logged_total_target_ns": 2.0,
        }
        for d in detected
    ]


def test_the_class_passes_when_k_star_is_at_most_three_and_the_ratio_is_in_range() -> None:
    rows = (
        _rows(0.3, [False] * 10)
        + _rows(1.0, [True] * 5 + [False] * 5)
        + _rows(2.0, [True] * 9 + [False])
        + _rows(3.0, [True] * 10)
    )
    result = read.summarise(rows)["jackal.wheel"]
    assert result["k_star"] == 2.0 and result["pass"] is True


def test_a_class_with_k_star_above_three_or_a_bad_ratio_or_false_alarms_fails() -> None:
    blind = (
        _rows(0.3, [False] * 10) + _rows(3.0, [True] * 8 + [False] * 2) + _rows(10.0, [True] * 10)
    )
    assert read.summarise(blind)["jackal.wheel"]["k_star"] == 10.0
    assert read.summarise(blind)["jackal.wheel"]["pass"] is False
    off = _rows(0.3, [False] * 10) + _rows(3.0, [True] * 10, ratio=1.6)
    assert read.summarise(off)["jackal.wheel"]["ratio_ok"] is False
    alarms = _rows(0.3, [True] * 3 + [False] * 7) + _rows(3.0, [True] * 10)
    assert read.summarise(alarms)["jackal.wheel"]["false_alarm_ok"] is False


def test_the_reader_takes_the_thresholds_from_a_calibration_report_and_rejudges_the_peaks(
    tmp_path: Path,
) -> None:
    report = {
        "family_fallback_theta_ns": 0.02,
        "classes": {
            "jackal/wheel->ground": {"theta_P_ns": 0.5},
            "humanoid/foot->ground": {"theta_P_ns": 4.8},
        },
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    thetas = read.thetas_from_report(path)
    assert thetas["jackal.wheel"] == 0.5 and thetas["humanoid.foot"] == 4.8
    assert (
        thetas["jackal.pad"] == 0.02 and thetas["humanoid.head"] == 0.02
    )  # no entry: the family fallback
    rows = [{"class": "jackal.wheel", "peak_target_ns": 0.682, "theta_ns": 1.3, "detected": False}]
    read.apply_thetas(rows, thetas)
    assert (
        rows[0]["theta_ns"] == 0.5
        and rows[0]["planned_theta_ns"] == 1.3
        and rows[0]["detected"] is True
    )
