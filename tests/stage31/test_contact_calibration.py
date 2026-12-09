"""DEC-82 calibration reader: classes, noise ceilings, thresholds, exclusions."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_contact_calibration.py"
spec = importlib.util.spec_from_file_location("stage31_contact_calibration", SCRIPT)
assert spec and spec.loader
calibration = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = calibration
spec.loader.exec_module(calibration)


def _row(a: tuple[str, str], b: tuple[str, str], t: float, peak: float, separation: float) -> dict:
    return {
        "type": "contact",
        "event": "end",
        "t": t,
        "actor_a": a[0],
        "part_a": a[1],
        "actor_b": b[0],
        "part_b": b[1],
        "point": [0, 0, 0],
        "normal": [0, 0, 1],
        "impulse": 0.0,
        "relative_speed": 0.0,
        "separation_m": separation,
        "impulse_peak_ns": peak,
        "impulse_total_ns": peak * 2,
        "life_steps": 100,
        "life_s": 0.5,
        "first_impulse_t": t - 0.5,
    }


def _bundle(tmp: Path, rows: list[dict]) -> Path:
    (tmp / "job.json").write_text(
        json.dumps(
            {
                "scene": {
                    "actors": [
                        {"actor_id": "jackal", "actor_kind": "jackal"},
                        {"actor_id": "h", "actor_kind": "humanoid"},
                    ]
                }
            }
        )
    )
    (tmp / "build_manifest.json").write_text(
        json.dumps(
            {"bodies": [{"id": "box", "role": "object"}, {"id": "shelf", "role": "support"}]}
        )
    )
    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}
    (tmp / "contacts.jsonl").write_text("\n".join(json.dumps(r) for r in [header, *rows]) + "\n")
    return tmp


def test_threshold_is_twice_the_noise_rounded_up_with_a_floor() -> None:
    assert calibration.ceil_2sf(0.0196) == pytest.approx(0.02)
    assert calibration.ceil_2sf(3.658) == pytest.approx(3.7)
    assert calibration.ceil_2sf(0.0) == 0.0


def test_classes_split_resting_near_miss_and_touch(tmp_path: Path) -> None:
    rows = [
        _row(("jackal", "wheel_rf"), ("ground", "pad"), 5.0, 1.8, 0.0),
        _row(("jackal", "chassis"), ("box", "body"), 6.0, 0.004, 0.003),
        _row(("h", "head"), ("shelf", "plate"), 7.0, 0.9, 0.0),
    ]
    report = calibration.analyse([_bundle(tmp_path, rows)])
    wheel = report["classes"]["jackal/wheel->ground"]
    assert wheel["N_P_ns"] == pytest.approx(1.8) and wheel["theta_P_ns"] == pytest.approx(3.6)
    near = report["classes"]["jackal/chassis->object"]
    assert near["rows_B"] == 1 and near["theta_P_ns"] == pytest.approx(0.0196, abs=1e-3)
    assert near["set_by_noise"] is False
    pinned = report["classes"]["humanoid/head->static"]
    assert pinned["touch_rows_excluded"] == 1 and pinned["N_P_ns"] is None
    assert pinned["touch_peak_max_ns"] == pytest.approx(0.9)


def test_a_sub_tenth_millimetre_gap_is_a_touch_not_noise(tmp_path: Path) -> None:
    """Calib r1: a pelvis on a shelf read 1e-6 m and 2.9 N s per step; that is a contact."""
    rows = [
        _row(("h", "pelvis"), ("shelf", "top"), 7.0, 2.9, 1e-6),
        _row(("h", "pelvis"), ("shelf", "edge"), 8.0, 0.004, 0.0013),
    ]
    report = calibration.analyse([_bundle(tmp_path, rows)])
    pelvis = report["classes"]["humanoid/pelvis->static"]
    assert pelvis["touch_rows_excluded"] == 1 and pelvis["touch_peak_max_ns"] == pytest.approx(2.9)
    assert pelvis["rows_B"] == 1 and pelvis["N_P_ns"] == pytest.approx(0.004)
    assert pelvis["theta_P_ns"] == 0.01962


def test_the_floor_is_emitted_unrounded_when_it_governs(tmp_path: Path) -> None:
    """DEC-82: max(2 N_P rounded up, floor); N_P = 0 gives the floor itself, 0.01962, not 0.02.

    At 0.02 a motionless 0.4 kg box resting on a part (0.01962 per step, strict >) escaped by 2 %.
    """
    rows = [
        _row(("h", "head"), ("shelf", "plate"), 7.0, 0.0, 0.002),
        _row(("h", "pelvis"), ("shelf", "top"), 8.0, 0.004, 0.002),
        _row(("jackal", "chassis"), ("shelf", "top"), 9.0, 0.0099, 0.002),
        _row(("jackal", "wheel_rf"), ("ground", "pad"), 10.0, 1.8, 0.0),
    ]
    classes = calibration.analyse([_bundle(tmp_path, rows)])["classes"]
    assert classes["humanoid/head->static"]["theta_P_ns"] == 0.01962
    assert classes["humanoid/pelvis->static"]["theta_P_ns"] == 0.01962
    # 2 * 0.0099 = 0.0198 rounds up to 0.02, which is above the floor: the rounded noise value governs
    assert classes["jackal/chassis->static"]["theta_P_ns"] == pytest.approx(0.02)
    assert classes["jackal/wheel->ground"]["theta_P_ns"] == pytest.approx(3.6)


def test_an_unreadable_stream_is_reported_not_fatal(tmp_path: Path) -> None:
    rows = [
        _row(("jackal", "wheel_rf"), ("ground", "pad"), 9.0, 1.0, 0.0),
        _row(("jackal", "wheel_rf"), ("ground", "pad"), 2.0, 1.0, 0.0),
    ]
    bundle = _bundle(tmp_path, rows)
    # rows written out of order only matter for non-closing events
    lines = bundle.joinpath("contacts.jsonl").read_text().splitlines()
    broken = json.loads(lines[1]) | {"event": "begin"}
    broken_late = json.loads(lines[2]) | {"event": "begin"}
    bundle.joinpath("contacts.jsonl").write_text(
        "\n".join([lines[0], json.dumps(broken), json.dumps(broken_late)]) + "\n"
    )
    report = calibration.analyse([bundle])
    assert report["unreadable_bundles"] and not report["classes"]


def test_the_lock_table_lists_measured_classes_and_flags_thin_noise_set_ones() -> None:
    report = {
        "floor_ns": 0.01962,
        "detection": "not measured: no class D bundles",
        "classes": {
            "jackal/wheel->ground": {
                "theta_P_ns": 1.3,
                "rows_A": 80,
                "rows_B": 0,
                "set_by_noise": True,
            },
            "humanoid/foot->ground": {
                "theta_P_ns": 4.7,
                "rows_A": 12,
                "rows_B": 0,
                "set_by_noise": True,
            },
            "humanoid/head->static": {
                "theta_P_ns": 0.02,
                "rows_A": 0,
                "rows_B": 5,
                "set_by_noise": False,
            },
            "humanoid/hand->object": {
                "theta_P_ns": None,
                "rows_A": 0,
                "rows_B": 0,
                "set_by_noise": False,
            },
        },
    }
    table = calibration.lock_table(report)
    assert table["unintended_contact_class_theta_ns"] == {
        "humanoid/foot->ground": 4.7,
        "humanoid/head->static": 0.02,
        "jackal/wheel->ground": 1.3,
    }
    assert table["problems"] == ["humanoid/foot->ground: set by noise with 12 rows, needs 20"]
