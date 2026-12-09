"""S3-B27 offline checks: the C# telemetry v2 writer and trace log against E1's Python readers.

``tools/SceneSpecV2Check`` compiles ``Runtime/Episode/TelemetryTable.cs`` and ``TraceLog.cs`` (no UnityEngine
dependency), so these tests run in CI without Unity: the column list and the text columns equal
``scenelab.verify_v2.telemetry``, a table the C# writer produces loads through ``load_robot_telemetry``
and ``load_trace`` (E1's strict readers) with 100 pre-roll rows and 1,501 episode rows, and the table's own
completeness check rejects a short run. What needs the engine, a real episode, runs on the worker through
``scripts/unity_v2_suite.py --playmode`` (``EpisodeTelemetryTests``).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from scenelab.verify_v2 import telemetry as py_telemetry
from scenelab.verify_v2.telemetry import (
    COLUMNS,
    EPISODE_ROWS,
    LIMB_MARGIN_CAP_M,
    PRE_ROLL_ROWS,
    STEP_S,
    TEXT_COLUMNS,
    load_robot_telemetry,
)
from scenelab.verify_v2.traces import load_trace

REPO = Path(__file__).resolve().parents[2]
EPISODE_DIR = REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Runtime" / "Episode"

pytestmark = pytest.mark.dotnet


def test_the_csharp_columns_are_the_pythons(check: Any) -> None:
    report = json.loads(check("telemetry-columns").stdout)
    assert tuple(report["columns"]) == COLUMNS
    assert set(report["text_columns"]) == set(TEXT_COLUMNS)
    assert report["limb_margin_cap_m"] == LIMB_MARGIN_CAP_M
    assert report["step_s"] == STEP_S
    assert report["pre_roll_rows"] == PRE_ROLL_ROWS
    assert report["episode_rows"] == EPISODE_ROWS
    assert set(report["integer_columns"]) <= set(COLUMNS) - set(TEXT_COLUMNS)


def test_a_table_the_csharp_writer_produces_loads_through_e1s_readers(
    check: Any, tmp_path: Path
) -> None:
    result = check("telemetry-demo", str(tmp_path))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert {rid: t["check"] for rid, t in report["tables"].items()} == {
        "hum_0": None,
        "jackal_0": None,
    }
    tables = load_robot_telemetry(tmp_path / "telemetry", ["hum_0", "jackal_0"])
    for rid, tel in tables.items():
        assert len(tel.rows) == PRE_ROLL_ROWS + EPISODE_ROWS, rid
        assert sum(1 for r in tel.rows if r["t"] < 0) == PRE_ROLL_ROWS, rid  # type: ignore[operator]
        assert len(tel.episode()) == EPISODE_ROWS, rid
        # one row per physics step: step -100..1500, t = step * 0.02
        steps = [r["step"] for r in tel.rows]
        assert steps == [float(s) for s in range(-PRE_ROLL_ROWS, EPISODE_ROWS)], rid
        for r in tel.rows:
            assert r["t"] == pytest.approx(r["step"] * STEP_S, abs=1e-9), rid  # type: ignore[operator]
            assert r["physics_steps"] == 1.0
    # groups that do not apply are empty cells, not zeros
    hum, jackal = tables["hum_0"].rows[200], tables["jackal_0"].rows[200]
    assert hum["wheel_grounded_fl"] is None and hum["foot_l_y"] is not None
    assert jackal["foot_l_y"] is None and jackal["wheel_grounded_fl"] == 1.0
    assert jackal["limb_min_margin_m"] is None
    margins = tables["hum_0"].column("limb_min_margin_m")
    assert margins and all(m == LIMB_MARGIN_CAP_M for m in margins if m is not None)
    assert {r["path_status"] for r in tables["hum_0"].rows} == {"complete"}


def test_the_traces_the_csharp_writer_produces_load_through_e1s_reader(
    check: Any, tmp_path: Path
) -> None:
    result = check("telemetry-demo", str(tmp_path))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    trace = load_trace(tmp_path / "trace")
    assert trace.header.simulated is False and len(trace.header.spec_sha256) == 64
    # every 0.5 s from t = -2 to 30: 65 samples per object and per robot; lights every step
    assert len(trace.object_samples("table_1")) == 65
    assert len(trace.nav) == 2 * 65 and report["navtrace_lines"] == 2 * 65
    assert len(trace.lights) == PRE_ROLL_ROWS + EPISODE_ROWS
    assert report["clamped"] == 0
    first = trace.robot_at("hum_0", 0.0)
    assert first is not None and first.path_status == "complete" and len(first.corners) == 2
    times = [round(s.t, 6) for s in trace.nav if s.robot_id == "hum_0"]
    assert times[:3] == [-2.0, -1.5, -1.0] and times[-1] == 30.0


def test_an_incomplete_run_is_reported_by_the_table_itself(check: Any, tmp_path: Path) -> None:
    result = check("telemetry-demo", str(tmp_path), "1200")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["tables"]["hum_0"]["rows"] == 1200
    assert "1200 rows, expected 1601" in report["tables"]["hum_0"]["check"]


def test_determinism_hash_ignores_the_cost_column_only(check: Any, tmp_path: Path) -> None:
    first = json.loads(check("telemetry-demo", str(tmp_path / "a")).stdout)
    second = json.loads(check("telemetry-demo", str(tmp_path / "b")).stdout)
    assert first == second
    cells = (tmp_path / "a" / "telemetry" / "hum_0.csv").read_text(encoding="utf-8").splitlines()
    assert cells[0].split(",")[-1] == "metric_us"
    assert all(math.isfinite(float(line.split(",")[-1])) for line in cells[1:])


def test_determinism_hash_leaves_out_the_scene_wide_prop_column_and_keeps_the_robots(
    check: Any, tmp_path: Path
) -> None:
    """The humanoid replay diagnosis (22 Oct): prop_max_pen_m (any mover's or dynamic prop's deepest
    penetration, the same in every robot's file) carries a prop's settling, so TelemetryTable's
    determinism hash empties it as it empties metric_us; a cell of the robot's own still changes it."""
    base = json.loads(check("telemetry-demo", str(tmp_path / "a")).stdout)
    settled = json.loads(check("telemetry-demo", str(tmp_path / "b"), "1601", "2e-06").stdout)
    moved = json.loads(check("telemetry-demo", str(tmp_path / "c"), "1601", "0", "1e-06").stdout)
    csv_a = (tmp_path / "a" / "telemetry" / "hum_0.csv").read_bytes()
    assert (
        tmp_path / "b" / "telemetry" / "hum_0.csv"
    ).read_bytes() != csv_a  # the column is written
    for robot in ("hum_0", "jackal_0"):
        assert (
            settled["tables"][robot]["determinism_sha256"]
            == base["tables"][robot]["determinism_sha256"]
        )
        assert (
            moved["tables"][robot]["determinism_sha256"]
            != base["tables"][robot]["determinism_sha256"]
        )


@pytest.mark.parametrize(
    ("polyline", "position", "remaining", "next_corner"),
    [
        ("0,0;4,0;4,3", (2.0, 0.5), 5.5, 1),  # beside the first segment: the offset counts
        ("0,0;4,0;4,3", (4.0, 1.0), 2.0, 2),  # on the second segment, heading for the last corner
        ("0,0;4,0;4,3", (0.0, 0.0), 7.0, 1),  # at the start
        ("1,1", (1.0, 3.0), 2.0, 0),  # a one-point path: the distance to it
    ],
)
def test_path_progress_is_the_remaining_length_along_the_corners(
    check: Any, polyline: str, position: tuple[float, float], remaining: float, next_corner: int
) -> None:
    result = check("path-progress", polyline, str(position[0]), str(position[1]))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["remaining"] == pytest.approx(remaining)
    assert report["next_corner"] == next_corner


def test_the_runner_never_invents_a_column() -> None:
    """Every TelemetryColumns.* the runner and the robot sources set is one of E1's columns."""
    used: set[str] = set()
    for path in sorted(EPISODE_DIR.glob("*.cs")):
        text = path.read_text(encoding="utf-8")
        used.update(
            token.split(".", 1)[1].split(")")[0].split(",")[0]
            for token in text.split()
            if token.startswith("TelemetryColumns.")
        )
    constants = {
        line.split("const string ")[1].split(" =")[0]: line.split('"')[1]
        for line in (EPISODE_DIR / "TelemetryTable.cs").read_text(encoding="utf-8").splitlines()
        if "public const string " in line and '"' in line
    }
    assert set(constants.values()) == set(py_telemetry.COLUMNS)
    names_used = {n for n in used if n in constants}
    assert names_used <= set(constants)


# --- mover keyframes (S3-B29): the C# interpolation against the Python reference -------------------------------------
@pytest.mark.parametrize("family", ["apartment", "street_yard"])
def test_keyframe_interpolation_equals_the_python_reference(check: Any, family: str) -> None:
    from scenelab.contracts.v2.scene import SceneSpec
    from tests.verify_v2.trace_support import _object_pose

    path = REPO / "fixtures" / "v2" / "scenes" / f"{family}_canonical.json"
    spec = SceneSpec.model_validate_json(path.read_bytes())
    movers = {oid: o for oid, o in spec.objects.items() if o.motion.kind != "none"}
    assert movers
    for oid, obj in movers.items():
        times = [-1.0, 0.0, 0.01, 1.99, 2.0, 2.5, 3.0, 7.77, 10.0, 12.0, 14.0, 15.0, 29.98, 30.0]
        for t in times:
            reference = _object_pose(obj, None, t)
            result = check("keyframe-pose", str(path), oid, repr(t))
            assert result.returncode == 0, result.stderr
            got = json.loads(result.stdout)
            assert got["yaw_deg"] == pytest.approx(reference[3], abs=1e-9), (oid, t)
            if (
                obj.motion.kind == "scripted_path"
            ):  # a hinge's position follows from its geometry, not the keyframes
                assert (got["x"], got["y"], got["z"]) == pytest.approx(reference[:3], abs=1e-9), (
                    oid,
                    t,
                )
