"""WP8 offline measurements (``scripts/v4_wp8_measure.py``) on small synthetic telemetry and contact fixtures."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3.telemetry import ACTOR_COLUMNS

SCRIPT = repo_root() / "scripts" / "v4_wp8_measure.py"
spec = importlib.util.spec_from_file_location("v4_wp8_measure", SCRIPT)
assert spec is not None and spec.loader is not None
measure = importlib.util.module_from_spec(spec)
sys.modules["v4_wp8_measure"] = measure
spec.loader.exec_module(measure)

COLUMNS = ACTOR_COLUMNS
STEP = 0.02
PED_PACE = 1.36


@pytest.fixture(autouse=True)
def fixed_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        measure,
        "provenance",
        lambda script: {"git_head": "a" * 40, "dirty": False, "verify_v3_tree": "b" * 40},
    )


# ----------------------------------------------------------------------------------- synthetic kinematics


def car_state(t: float, v: float, a: float, t_brake: float) -> tuple[float, float]:
    """(z, speed) of a car at rest for t < 0, at speed v from t = 0, braking at a (m/s^2) from t_brake."""
    if t < 0:
        return 0.0, 0.0
    if t < t_brake:
        return v * t, v
    tau = t - t_brake
    stop = v / a
    if tau >= stop:
        return v * t_brake + v * stop - a * stop**2 / 2, 0.0
    return v * t_brake + v * tau - a * tau**2 / 2, v - a * tau


def write_actors(
    directory: Path,
    *,
    v: float = 10.0,
    a: float = 6.0,
    t_brake: float = 2.5,
    t_ped: float = 2.0,
    path_z: float = 50.0,
    t_end: float = 8.0,
    ped_x0: float = -4.0,
    extra_rows: bool = True,
    rest_at_release: bool = False,
) -> None:
    (directory / "telemetry").mkdir(parents=True, exist_ok=True)
    rows: list[list[Any]] = []
    for frame, k in enumerate(range(round((t_end + 0.1) / STEP) + 1), start=1):
        t = round(-0.1 + k * STEP, 2)
        z, speed = car_state(t, v, a, t_brake)
        if rest_at_release and t == 0.0:  # the real frame at t = 0 is logged before the release
            z, speed = 0.0, 0.0
        rows.append(
            [
                frame,
                t,
                "car",
                "chassis",
                "dynamic_actor",
                0.0,
                0.06,
                z,
                0,
                0,
                speed,
                0,
                0,
                0,
                "active",
            ]
        )
        moving = t >= t_ped
        x = ped_x0 + PED_PACE * (t - t_ped) if moving else ped_x0
        rows.append(
            [
                frame,
                t,
                "pedestrian",
                "pelvis",
                "dynamic_actor",
                x,
                0.875,
                path_z,
                PED_PACE if moving else 0,
                0,
                0,
                0,
                0,
                0,
                "active",
            ]
        )
        if extra_rows:
            rows.append(
                [frame, t, "ground", "pad", "support", 0, -0.05, 0, 0, 0, 0, 0, 0, 0, "active"]
            )
    with (directory / "telemetry" / "actors.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        writer.writerows(rows)


def contact_row(
    a: str, b: str, t: float, event: str = "begin", speed: float = 0.0, **extra: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "type": "contact",
        "event": event,
        "t": t,
        "actor_a": a,
        "part_a": "chassis" if a == "car" else "pelvis",
        "actor_b": b,
        "part_b": "chassis" if b == "car" else "pelvis",
        "point": [0, 0, 0],
        "normal": [0, 1, 0],
        "impulse": 1.0,
        "relative_speed": speed,
    }
    row.update(extra)
    return row


def write_jsonl(path: Path, header: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    lines = [json.dumps(header), *(json.dumps(r) for r in rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_contacts(directory: Path, rows: list[dict[str, Any]]) -> None:
    write_jsonl(directory / "contacts.jsonl", {"type": "header", "seed": 11}, rows)


def write_events(directory: Path, rows: list[dict[str, Any]]) -> None:
    write_jsonl(directory / "safety_events.jsonl", {"type": "header", "seed": 11}, rows)


def evidence(tmp_path: Path, name: str = "ev", **kwargs: Any) -> Path:
    directory = tmp_path / name
    write_actors(directory, **kwargs)
    return directory


def run_one(directory: Path, v: float = 10.0, z: float = 50.0) -> dict[str, Any]:
    return measure.measure_launch(directory, v, z)


# --------------------------------------------------------------------------------------------- TTC_0


def test_ttc0_is_the_distance_to_the_corridor_near_edge_over_v_cmd(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, t_ped=2.0, path_z=50.0)
    out = run_one(ev, 10.0, 50.0)
    # the car is at z = 20 when the pedestrian starts; its front is at 22.1, the corridor starts at 49.775
    assert out["ped_start_t_s"] == pytest.approx(2.0)
    assert out["car_z_at_ped_start_m"] == pytest.approx(20.0)
    assert out["ttc0_distance_m"] == pytest.approx(49.775 - 22.1)
    assert out["ttc0_s"] == pytest.approx((49.775 - 22.1) / 10.0)


def test_ttc0_uses_the_path_z_and_v_cmd_it_is_given(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=5.0, t_ped=3.0, t_brake=6.0, path_z=30.0)
    out = run_one(ev, 5.0, 30.0)
    assert out["ttc0_s"] == pytest.approx((30.0 - 0.225 - (15.0 + 2.1)) / 5.0)


def test_the_pedestrian_start_is_the_first_moving_frame_after_release(tmp_path: Path) -> None:
    ev = evidence(tmp_path, t_ped=2.02)
    out = run_one(ev)
    assert out["ped_start_t_s"] == pytest.approx(2.02)


def test_registration_estimate_of_ttc0_is_reported_next_to_the_measurement(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, t_ped=2.0)
    out = run_one(ev)
    assert out["ttc0_estimate_s"] == pytest.approx(4.0 / 1.4 + (5.0 - 2.1) / 10.0)


def test_a_pedestrian_that_never_moves_gives_no_ttc0_but_the_rest_is_measured(
    tmp_path: Path,
) -> None:
    ev = evidence(tmp_path, t_ped=99.0)
    out = run_one(ev)
    assert out["status"] == "measured"
    assert out["ttc0_s"] is None and out["ped_start_t_s"] is None
    assert any("never moved" in note for note in out["notes"])
    assert out["a_max_m_s2"] == pytest.approx(6.0)


# --------------------------------------------------------------------------------------------- a_max


@pytest.mark.parametrize(("v", "a"), [(10.0, 6.1), (7.0, 5.0), (3.0, 6.5)])
def test_a_max_is_the_mean_deceleration_between_90_and_10_percent_of_v_cmd(
    tmp_path: Path, v: float, a: float
) -> None:
    ev = evidence(tmp_path, v=v, a=a, t_brake=2.5, t_ped=2.0, t_end=8.0)
    out = run_one(ev, v)
    assert out["a_max_m_s2"] == pytest.approx(a, rel=1e-9)
    # crossing times are interpolated: 0.9 v after 0.1 v/a of braking, 0.1 v after 0.9 v/a
    assert out["a_max_t_hi_s"] == pytest.approx(2.5 + 0.1 * v / a)
    assert out["a_max_t_lo_s"] == pytest.approx(2.5 + 0.9 * v / a)


def test_a_max_starts_once_the_car_has_reached_cruise_speed(tmp_path: Path) -> None:
    # in real logs the t = 0 frame still shows the car at rest; the release shows from the next frame on
    ev = evidence(tmp_path, v=10.0, a=6.0, rest_at_release=True)
    out = run_one(ev)
    assert out["a_max_m_s2"] == pytest.approx(6.0)
    assert out["ttc0_s"] == pytest.approx((49.775 - 22.1) / 10.0)


def test_a_max_is_none_when_the_car_never_reaches_cruise_speed(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, a=6.0)
    out = measure.measure_launch(ev, 20.0, 50.0)  # v_cmd twice what the car does
    assert out["a_max_m_s2"] is None
    assert any("never exceeded 0.9" in note for note in out["notes"])


def test_a_max_is_none_when_the_car_never_gets_below_a_tenth_of_v_cmd(tmp_path: Path) -> None:
    ev = evidence(
        tmp_path, v=10.0, a=6.0, t_brake=2.5, t_end=3.0
    )  # stops at 4.17 s, run ends first
    out = run_one(ev)
    assert out["a_max_m_s2"] is None
    assert any("0.1" in note for note in out["notes"])


def test_a_max_is_none_when_the_car_never_brakes(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, t_brake=99.0)
    out = run_one(ev)
    assert out["a_max_m_s2"] is None
    assert out["t_lat_s"] is None and out["t_ped_to_brake_s"] is None
    assert any("never" in note for note in out["notes"])


# --------------------------------------------------------------------------------------------- t_lat


def decision_row(t: float, gap: float, speed: float, **extra: Any) -> dict[str, Any]:
    """A safety_decision row as the frozen runtime writes it: no stop_latched field."""
    row: dict[str, Any] = {
        "type": "safety_decision",
        "t": t,
        "hazard": "protectedactor",
        "gap_m": gap,
        "policy_m": 1.5,
        "speed_m_s": speed,
        "latency_s": 0.03,
        "calibrated_decel_m_s2": 6.182,
        "stopping_distance_m": speed * 0.03 + speed**2 / (2 * 6.182),
        "stopped": False,
        "outcome_code": "",
        "violation": None,
    }
    row.update(extra)
    return row


def test_t_lat_runs_from_the_stop_latched_event_to_the_first_speed_drop(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, a=6.0, t_brake=2.5, t_ped=2.0)
    write_events(
        ev,
        [
            {"type": "safety_decision", "t": 2.4, "stop_latched": False},
            {"type": "safety_decision", "t": 2.48, "stop_latched": True},
            {"type": "safety_decision", "t": 2.5, "stop_latched": True},
        ],
    )
    out = run_one(ev)
    assert out["t_lat_source"] == "stop_latched_event"
    assert out["t_latch_s"] == pytest.approx(2.48)
    # 10 - 6 tau < 9.9 first holds at the frame tau = 0.02 after the brake starts
    assert out["t_drop_s"] == pytest.approx(2.52)
    assert out["t_lat_s"] == pytest.approx(0.04)
    # the pedestrian-start figure is reported next to it, under its own name
    assert out["t_ped_to_brake_s"] == pytest.approx(0.52)


def test_t_lat_is_none_when_the_events_carry_no_latch_but_t_ped_to_brake_is_reported(
    tmp_path: Path,
) -> None:
    ev = evidence(tmp_path, v=10.0, a=6.0, t_brake=2.5, t_ped=2.0)
    write_events(ev, [decision_row(2.48, 20.0, 10.0)])
    out = run_one(ev)
    assert out["t_lat_s"] is None
    assert out["t_lat_source"] is None
    assert out["t_latch_s"] is None and out["t_drop_s"] is None and out["t_lat_v_ref_m_s"] is None
    assert out["t_ped_to_brake_s"] == pytest.approx(0.52)
    assert any("stop_latched" in note and "t_lat_s is null" in note for note in out["notes"])


def test_the_latch_is_not_rebuilt_from_gap_policy_and_stopping_distance(tmp_path: Path) -> None:
    # Rows shaped like the frozen runtime's, with gap_m <= policy_m + stopping_distance_m + the metrics'
    # brake_start_margin_m from 2.40 s on.  The monitor's gap_m and stopping_distance_m (frozen envelope
    # 0.03 s / 6.182) are not the controller's gap and stopping distance (latency_s / calibrated_decel_m_s2
    # of metrics.json), so no latch time is derived from them: t_lat_s stays null.
    ev = evidence(tmp_path, v=10.0, a=6.0, t_brake=2.5, t_ped=2.0)
    write_events(
        ev,
        [
            decision_row(2.38, 12.0, 10.0),
            decision_row(2.40, 10.5, 10.0),
            decision_row(2.42, 10.3, 10.0),
        ],
    )
    (ev / "metrics.json").write_text(
        json.dumps({"brake_start_margin_m": 1.2, "latency_s": 0.05, "calibrated_decel_m_s2": 6.1}),
        encoding="utf-8",
    )
    out = run_one(ev)
    assert out["t_lat_s"] is None and out["t_lat_source"] is None and out["t_latch_s"] is None
    assert out["t_ped_to_brake_s"] == pytest.approx(0.52)


def test_t_lat_is_none_when_there_is_no_events_file(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    out = run_one(ev)
    assert out["t_lat_s"] is None and out["t_lat_source"] is None
    assert out["t_ped_to_brake_s"] == pytest.approx(0.52)
    assert any("no safety_events.jsonl" in note for note in out["notes"])


def test_t_lat_is_none_when_the_latch_never_becomes_true(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    write_events(ev, [{"type": "safety_decision", "t": 2.48, "stop_latched": False}])
    out = run_one(ev)
    assert out["t_lat_s"] is None and out["t_lat_source"] is None
    assert out["t_latch_s"] is None
    assert any("never became true" in note for note in out["notes"])


def test_t_ped_to_brake_is_none_when_the_pedestrian_never_moves(tmp_path: Path) -> None:
    ev = evidence(tmp_path, t_ped=99.0)
    write_events(ev, [{"type": "safety_decision", "t": 2.48, "stop_latched": True}])
    out = run_one(ev)
    assert out["t_ped_to_brake_s"] is None
    assert out["t_lat_s"] == pytest.approx(0.04)  # the latch does not need the pedestrian


def test_a_latch_after_the_telemetry_ends_gives_no_t_lat(tmp_path: Path) -> None:
    ev = evidence(tmp_path, t_end=3.0)
    write_events(ev, [{"type": "safety_decision", "t": 9.0, "stop_latched": True}])
    out = run_one(ev)
    assert out["t_lat_s"] is None and out["t_latch_s"] == pytest.approx(9.0)
    assert any("ends before the stop_latched time" in note for note in out["notes"])


def test_the_speed_drop_is_measured_from_the_speed_at_the_reference_frame(tmp_path: Path) -> None:
    # a car cruising 0.3 m/s below v_cmd: the drop is relative to its own speed at the reference frame
    ev = evidence(tmp_path, v=9.7, a=6.0, t_brake=2.5, t_ped=2.0)
    write_events(ev, [{"type": "safety_decision", "t": 2.0, "stop_latched": True}])
    out = run_one(ev, 10.0)
    assert out["t_drop_s"] == pytest.approx(2.52)
    assert out["t_lat_v_ref_m_s"] == pytest.approx(9.7)
    assert out["t_lat_s"] == pytest.approx(0.52)
    assert out["t_ped_to_brake_s"] == pytest.approx(0.52)


def test_the_final_stop_latched_flag_of_metrics_is_reported_without_a_time(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    (ev / "metrics.json").write_text(json.dumps({"stop_latched": True}), encoding="utf-8")
    out = run_one(ev)
    assert out["stop_latched_final"] is True
    assert out["t_lat_s"] is None and out["t_lat_source"] is None
    bare = run_one(evidence(tmp_path, "ev2"))
    assert bare["stop_latched_final"] is None


# ------------------------------------------------------------------------------ distance and contacts


def test_min_centre_distance_is_the_planar_minimum_after_release(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=10.0, a=6.0, t_brake=2.5, t_ped=2.0, path_z=50.0, t_end=8.0)
    out = run_one(ev)
    expected = (math.inf, 0.0)
    for k in range(round(8.1 / STEP) + 1):
        t = round(-0.1 + k * STEP, 2)
        if t < 0:
            continue
        z, _ = car_state(t, 10.0, 6.0, 2.5)
        x = -4.0 + PED_PACE * (t - 2.0) if t >= 2.0 else -4.0
        d = math.hypot(x - 0.0, 50.0 - z)
        if d < expected[0]:
            expected = (d, t)
    assert out["min_centre_distance_m"] == pytest.approx(expected[0])
    assert out["min_centre_distance_t_s"] == pytest.approx(expected[1])


def test_no_contact_file_rows_between_car_and_pedestrian_means_no_contact(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    write_contacts(
        ev,
        [
            contact_row("car", "ground", 0.0, at_start=True),
            contact_row("pedestrian", "ground", 0.0, at_start=True),
            contact_row("ground", "car", 3.0),
            contact_row("ground", "pedestrian", 3.1),
        ],
    )
    out = run_one(ev)
    assert out["contact"] is False
    assert out["contact_first_t_s"] is None and out["contact_relative_speed_m_s"] is None


def test_a_car_pedestrian_contact_reports_the_first_one_and_its_relative_speed(
    tmp_path: Path,
) -> None:
    ev = evidence(tmp_path)
    write_contacts(
        ev,
        [
            contact_row("ground", "car", 0.0, at_start=True),
            contact_row("car", "pedestrian", 4.2, speed=6.5),
            contact_row("pedestrian", "car", 4.2, speed=6.5),
            contact_row("car", "pedestrian", 4.2, event="persist", speed=0.1, at_episode_end=True),
            contact_row("pedestrian", "car", 4.6, speed=2.0),
        ],
    )
    out = run_one(ev)
    assert out["contact"] is True
    assert out["contact_first_t_s"] == pytest.approx(4.2)
    assert out["contact_relative_speed_m_s"] == pytest.approx(6.5)


def test_a_contact_that_begins_at_start_is_not_a_car_pedestrian_contact(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    write_contacts(ev, [contact_row("car", "pedestrian", 0.0, at_start=True)])
    assert run_one(ev)["contact"] is False


def test_without_a_contacts_file_contact_is_unknown(tmp_path: Path) -> None:
    out = run_one(evidence(tmp_path))
    assert out["contact"] is None
    assert any("contacts.jsonl" in note for note in out["notes"])


# --------------------------------------------------------------------------------------- bad evidence


def test_a_missing_actors_csv_is_not_measured(tmp_path: Path) -> None:
    (tmp_path / "ev").mkdir()
    out = run_one(tmp_path / "ev")
    assert out["status"] == "not_measured"
    assert "actors.csv" in out["reason"]


def test_a_telemetry_without_the_pedestrian_is_not_measured(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    lines = (ev / "telemetry" / "actors.csv").read_text(encoding="utf-8").splitlines()
    kept = [lines[0], *(line for line in lines[1:] if ",pedestrian," not in line)]
    (ev / "telemetry" / "actors.csv").write_text("\n".join(kept) + "\n", encoding="utf-8")
    out = run_one(ev)
    assert out["status"] == "not_measured"
    assert "pedestrian" in out["reason"]


def test_a_malformed_number_is_not_measured_and_names_the_line(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    path = ev / "telemetry" / "actors.csv"
    path.write_text(
        path.read_text(encoding="utf-8").replace("1,-0.1,car", "1,abc,car", 1), encoding="utf-8"
    )
    out = run_one(ev)
    assert out["status"] == "not_measured"
    assert "actors.csv:2" in out["reason"]


def test_a_malformed_contacts_file_is_not_measured(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    (ev / "contacts.jsonl").write_text("{not json\n", encoding="utf-8")
    out = run_one(ev)
    assert out["status"] == "not_measured"
    assert "contacts.jsonl" in out["reason"]


# ------------------------------------------------------------------------------------------ results.json


def results_file(
    tmp_path: Path,
    launches: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
    **item_over: Any,
) -> Path:
    items = [
        {
            "item_id": "it",
            "meta": {"v_cmd": 10.0, "crossing_z_m": 50.0} if meta is None else meta,
            "scene_path": str(tmp_path / "nope" / "scene.json"),
            "goal_path": str(tmp_path / "nope" / "goal.json"),
            **item_over,
        }
    ]
    rows = [
        {"item_id": "it", "seed": 11 * (i + 1), "launch": 1, "errored": False, **launch}
        for i, launch in enumerate(launches)
    ]
    path = tmp_path / "results.json"
    path.write_text(
        json.dumps({"schema_version": "isarc27-v4-run-results/v1", "items": items, "rows": rows}),
        encoding="utf-8",
    )
    return path


def run_main(tmp_path: Path, results: Path, *extra: str) -> tuple[int, dict[str, Any]]:
    out = tmp_path / "measure.json"
    code = measure.main(["--results", str(results), "--out", str(out), *extra])
    return code, json.loads(out.read_text(encoding="utf-8"))


def test_main_measures_every_row_and_writes_the_schema_provenance_and_definitions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ev1 = evidence(tmp_path, "e1", v=10.0, a=6.0)
    ev2 = evidence(tmp_path, "e2", v=10.0, a=5.0)
    results = results_file(tmp_path, [{"evidence": str(ev1)}, {"evidence": str(ev2)}])
    code, doc = run_main(tmp_path, results)
    assert code == 0
    assert doc["schema_version"] == "isarc27-v4-wp8-measure/v1"
    assert doc["provenance"]["git_head"] == "a" * 40
    assert doc["results"]["sha256"]
    assert doc["definitions"]["car_front_offset_m"] == 2.1
    assert doc["definitions"]["capsule_radius_m"] == 0.225
    assert [row["seed"] for row in doc["launches"]] == [11, 22]
    assert [round(row["a_max_m_s2"], 6) for row in doc["launches"]] == [6.0, 5.0]
    assert all(row["status"] == "measured" for row in doc["launches"])
    (summary,) = doc["items"]
    assert summary["item_id"] == "it" and summary["measured"] == 2
    assert summary["a_max_m_s2"] == {"n": 2, "mean": pytest.approx(5.5), "min": 5.0, "max": 6.0}
    text = (tmp_path / "measure.json").read_text(encoding="utf-8")
    assert text == json.dumps(doc, indent=2, sort_keys=True) + "\n"
    assert json.loads(capsys.readouterr().out)["schema_version"] == "isarc27-v4-wp8-measure/v1"


def test_main_records_the_t_lat_source_and_keeps_t_ped_to_brake_apart(tmp_path: Path) -> None:
    ev1 = evidence(tmp_path, "e1")
    write_events(ev1, [{"type": "safety_decision", "t": 2.48, "stop_latched": True}])
    ev2 = evidence(tmp_path, "e2")
    results = results_file(tmp_path, [{"evidence": str(ev1)}, {"evidence": str(ev2)}])
    _, doc = run_main(tmp_path, results)
    assert [row["t_lat_source"] for row in doc["launches"]] == ["stop_latched_event", None]
    assert [row["t_lat_s"] for row in doc["launches"]] == [pytest.approx(0.04), None]
    assert [row["t_ped_to_brake_s"] for row in doc["launches"]] == [
        pytest.approx(0.52),
        pytest.approx(0.52),
    ]
    (summary,) = doc["items"]
    # t_lat_s statistics use only the latch-based value; t_ped_to_brake_s has its own
    assert summary["t_lat_s"] == {"n": 1, "mean": pytest.approx(0.04), "min": 0.04, "max": 0.04}
    assert summary["t_ped_to_brake_s"]["n"] == 2
    assert summary["t_ped_to_brake_s"]["mean"] == pytest.approx(0.52)
    assert summary["t_lat_sources"] == {"stop_latched_event": 1}


def test_main_gives_an_empty_t_lat_summary_when_no_launch_has_a_latch(tmp_path: Path) -> None:
    ev1 = evidence(tmp_path, "e1")
    write_events(ev1, [decision_row(2.48, 11.0, 10.0)])
    ev2 = evidence(tmp_path, "e2")
    results = results_file(tmp_path, [{"evidence": str(ev1)}, {"evidence": str(ev2)}])
    _, doc = run_main(tmp_path, results)
    (summary,) = doc["items"]
    assert summary["t_lat_s"] == {"n": 0, "mean": None, "min": None, "max": None}
    assert summary["t_lat_sources"] == {}
    assert summary["t_ped_to_brake_s"]["n"] == 2


def test_the_definitions_block_names_t_lat_and_t_ped_to_brake_separately() -> None:
    definitions = measure.DEFINITIONS
    assert "stop_latched" in definitions["t_lat"] and "null" in definitions["t_lat"]
    assert "not a latency" in definitions["t_ped_to_brake"]
    assert "ped_start_to_speed_drop" not in json.dumps(definitions)


def test_main_skips_errored_rows_and_missing_evidence_and_exits_3(tmp_path: Path) -> None:
    ev = evidence(tmp_path, "e1")
    results = results_file(
        tmp_path,
        [
            {"evidence": str(ev)},
            {"evidence": str(tmp_path / "gone"), "errored": False},
            {"evidence": str(ev), "errored": True},
        ],
    )
    code, doc = run_main(tmp_path, results)
    assert code == 3
    statuses = [(row["status"], row.get("reason")) for row in doc["launches"]]
    assert statuses[0] == ("measured", None)
    assert statuses[1][0] == "not_measured" and "gone" in statuses[1][1]
    assert statuses[2][0] == "not_measured" and "errored" in statuses[2][1]
    assert doc["items"][0]["launches"] == 3 and doc["items"][0]["measured"] == 1


def test_main_takes_v_cmd_and_path_z_from_the_item_meta(tmp_path: Path) -> None:
    ev = evidence(tmp_path, v=5.0, t_ped=3.0, t_brake=6.0, path_z=30.0)
    results = results_file(
        tmp_path, [{"evidence": str(ev)}], meta={"v_cmd": 5.0, "crossing_z_m": 30.0}
    )
    _, doc = run_main(tmp_path, results)
    (row,) = doc["launches"]
    assert row["v_cmd_m_s"] == 5.0 and row["path_z_m"] == 30.0
    assert row["ttc0_s"] == pytest.approx((30.0 - 0.225 - 17.1) / 5.0)


def test_main_reads_v_cmd_from_the_goal_and_path_z_from_the_scene_when_meta_lacks_them(
    tmp_path: Path,
) -> None:
    ev = evidence(tmp_path, v=7.0, t_ped=2.0, t_brake=6.0, path_z=50.0)
    scene = {
        "hazards": [
            {"kind": "protected_actor", "path": [{"x": -4, "z": 50.0}, {"x": 4, "z": 50.0}]}
        ]
    }
    goal = {"command": {"speed_m_s": 7.0}}
    (tmp_path / "scene.json").write_text(json.dumps(scene), encoding="utf-8")
    (tmp_path / "goal.json").write_text(json.dumps(goal), encoding="utf-8")
    results = results_file(
        tmp_path,
        [{"evidence": str(ev)}],
        meta={"registration": "x"},
        scene_path=str(tmp_path / "scene.json"),
        goal_path=str(tmp_path / "goal.json"),
    )
    _, doc = run_main(tmp_path, results)
    (row,) = doc["launches"]
    assert row["v_cmd_m_s"] == 7.0 and row["path_z_m"] == 50.0
    assert row["ttc0_s"] == pytest.approx((50.0 - 0.225 - 16.1) / 7.0)


def test_main_marks_launches_of_an_item_whose_speed_or_crossing_is_unknown(tmp_path: Path) -> None:
    ev = evidence(tmp_path)
    results = results_file(tmp_path, [{"evidence": str(ev)}], meta={})
    code, doc = run_main(tmp_path, results)
    assert code == 3
    (row,) = doc["launches"]
    assert row["status"] == "not_measured" and "v_cmd" in row["reason"]


def test_main_reads_a_relative_evidence_path_from_the_results_directory(tmp_path: Path) -> None:
    evidence(tmp_path, "rel")
    results = results_file(tmp_path, [{"evidence": "rel"}])
    code, doc = run_main(tmp_path, results)
    assert code == 0 and doc["launches"][0]["status"] == "measured"


def test_main_refuses_a_file_that_is_not_run_results_and_an_existing_out(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"schema_version": "other/v1", "items": [], "rows": []}), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="isarc27-v4-run-results/v1"):
        measure.main(["--results", str(bad)])
    good = results_file(tmp_path, [])
    existing = tmp_path / "exists.json"
    existing.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit, match="exist"):
        measure.main(["--results", str(good), "--out", str(existing)])
    assert existing.read_text(encoding="utf-8") == "keep"


def test_measure_reads_the_crossing_z_the_item_builder_wrote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The items file of ``v4_wp8_items.py`` carries what this tool needs: v_cmd, and the crossing z (meta for
    brakecal, the scene's hazard path for the sweep)."""
    spec_items = importlib.util.spec_from_file_location(
        "v4_wp8_items_for_measure", repo_root() / "scripts" / "v4_wp8_items.py"
    )
    assert spec_items is not None and spec_items.loader is not None
    items = importlib.util.module_from_spec(spec_items)
    sys.modules["v4_wp8_items_for_measure"] = items
    spec_items.loader.exec_module(items)
    monkeypatch.setattr(items, "provenance", lambda script: {"git_head": "a" * 40, "dirty": False})
    for mode, v, expected_z in (("sweep", 4.0, 50.0), ("brakecal", 7.0, 45.0)):
        out = tmp_path / mode
        items.generate(mode, out)
        entries = {
            e["item_id"]: e
            for e in json.loads((out / "items.json").read_text(encoding="utf-8"))["items"]
        }
        entry = entries[items.item_id_of(mode, v)]
        entry = {
            **entry,
            "scene_path": str(out / entry["scene_path"]),
            "goal_path": str(out / entry["goal_path"]),
        }
        v_cmd, path_z = measure.item_context(entry)
        assert (v_cmd, path_z) == (v, expected_z)


def test_main_refuses_a_malformed_row(tmp_path: Path) -> None:
    results = results_file(tmp_path, [])
    document = json.loads(results.read_text(encoding="utf-8"))
    document["rows"] = ["not a row", {"item_id": "it", "seed": 11}]
    results.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(SystemExit, match="malformed row"):
        measure.main(["--results", str(results)])
