"""The vendored Lane G scripts (tools/safety_g): the --params / --out-dir switches, the two optional keys and the
byte-identical baseline regression of WP5-safety-v3 section 2.

The regression needs the run evidence the scripts read (``evidence_dir`` of the cap 8/9 records, under
/data/scenelab-stage31 and /mnt/cold/scenelab-isarc27/site/raw); it is skipped, with the reason, where that is not
readable.  The other tests use small synthetic telemetry and always run.
"""

from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from analysis.manifest import sha256_file
from analysis.safety_g import (
    ENVELOPE_TOOL,
    GRADER_TOOL,
    ORIGINAL_SHA256,
    REPO_ROOT,
    TOOLS_DIR,
    evidence_problem,
    load_tool,
)

DATA = REPO_ROOT / "data" / "safety_v1"
BASELINE = json.loads((DATA / "safety_params.json").read_text())
ENVELOPE_SHA256 = "f7dfd0e3d82547f324428175d0c8bf916f781f657dc40639ea52cb9a81367eae"
GRADES_SHA256 = "5ab9e07f4253236d864c1bc43e9b9e0acbae2652784944707e881acd2582a893"
EVIDENCE_PROBLEM = evidence_problem()
needs_run_evidence = pytest.mark.skipif(EVIDENCE_PROBLEM is not None, reason=EVIDENCE_PROBLEM or "")


def _params(tmp_path: Path, name: str = "params.json", **changes) -> Path:
    """A params file: the baseline with ``changes`` (JSON key path with '.' -> value) applied."""
    doc = copy.deepcopy(BASELINE)
    for path, value in changes.items():
        *parents, key = path.split(".")
        node = doc
        for part in parents:
            node = node[part]
        node[key] = value
    out = tmp_path / name
    out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return out


def _run_tool(name: str, argv: list[str]) -> str:
    """Run the vendored script in this process; its stdout."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        load_tool(name).main(argv)
    return buffer.getvalue()


# ---------------------------------------------------------------- the copies


def test_the_scripts_are_the_vendored_ones_and_differ_from_the_originals():
    assert ORIGINAL_SHA256 == {
        ENVELOPE_TOOL: "0aab22f12b6e85186ec415e8fd25b921c01e9c086af21745c479de41e7bc12e5",
        GRADER_TOOL: "ad9351decc409ad9c05eb98203d890bf65ae88cbaef0d0575fec7b0548929dbd",
    }
    assert TOOLS_DIR == REPO_ROOT / "tools" / "safety_g"
    for name, original in ORIGINAL_SHA256.items():
        assert (TOOLS_DIR / name).is_file()
        assert sha256_file(TOOLS_DIR / name) != original  # the switches were added; the originals are on /mnt/cold
        assert "/mnt/cold" not in (TOOLS_DIR / name).read_text(encoding="utf-8")


def test_the_pinned_baseline_copies():
    assert sha256_file(DATA / "envelope_check.json") == ENVELOPE_SHA256
    assert sha256_file(DATA / "grades.json") == GRADES_SHA256


# ---------------------------------------------------------------- street_on_zone_sidewalk_m


def test_sidewalk_key_is_optional_and_defaults_to_the_original_zone(tmp_path):
    tool = load_tool(ENVELOPE_TOOL)
    assert "street_on_zone_sidewalk_m" not in BASELINE["extensions"]["vehicle_pedestrian"]
    tool.configure(_params(tmp_path))
    assert tool.on_zone("stage31") == (-1.8, 5.4)
    assert tool.on_zone("site") == (-1.8 - 1.0, 5.4 + 1.0)
    tool.configure(_params(tmp_path, **{"extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 0}))
    assert tool.on_zone("stage31") == (-1.8, 5.4)


def test_sidewalk_key_widens_the_street_zone_only(tmp_path):
    tool = load_tool(ENVELOPE_TOOL)
    tool.configure(_params(tmp_path, **{"extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 4.0}))
    assert tool.on_zone("stage31") == (-1.8 - 4.0, 5.4 + 4.0)
    assert tool.on_zone("site") == (-1.8 - 1.0, 5.4 + 1.0)


def _write_telemetry(directory: Path, *, ped_x: float | None = -3.0, car_x: float = 0.0) -> None:
    """Car driving +z at 3 m/s for 6 s, a standing pedestrian at (ped_x, z = 10) beside its path (if any)."""
    tel = directory / "telemetry"
    tel.mkdir(parents=True)
    lines = ["actor_id,part_id,frame,t,pose_x,pose_z,vx,vz"]
    for frame in range(301):
        t = round(frame * 0.02, 6)
        lines.append(f"car,chassis,{frame},{t},{car_x},{3.0 * t},0,3.0")
        if ped_x is not None:
            lines.append(f"pedestrian,pelvis,{frame},{t},{ped_x},10.0,0,0")
    (tel / "actors.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_sidewalk_key_decides_whether_a_person_beside_the_street_is_on_the_zone(tmp_path):
    tool = load_tool(ENVELOPE_TOOL)
    arm_dir = tmp_path / "arm"
    _write_telemetry(arm_dir)  # the person is at x = -3, 1.2 m outside the carriageway edge x = -1.8
    cap = {"vehicle_pedestrian.passing_speed_max_m_s": 1.0}
    tool.configure(_params(tmp_path, **cap))
    street = tool.arm(arm_dir, "stage31")["s4_worst_pass"]
    assert street["on_zone"] is False
    # max(creep 1.4, 2 * 3.4 * (1.875 / 1.5 - 1.0)); no cap off the zone
    assert street["v_allowed_eff"] == pytest.approx(1.7)
    tool.configure(_params(tmp_path, **cap, **{"extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 4.0}))
    street = tool.arm(arm_dir, "stage31")["s4_worst_pass"]
    assert street["on_zone"] is True
    assert street["v_allowed_eff"] == pytest.approx(1.0)  # the cap applies on the zone, after the creep floor
    assert tool.arm(arm_dir, "site")["s4_worst_pass"]["on_zone"] is False  # 1 m shoulders reach x = -2.8 only


def test_passing_speed_none_as_a_huge_cap_never_binds(tmp_path):
    tool = load_tool(ENVELOPE_TOOL)
    arm_dir = tmp_path / "arm"
    _write_telemetry(arm_dir)
    tool.configure(_params(tmp_path, **{
        "vehicle_pedestrian.passing_speed_max_m_s": 1e9,
        "extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 4.0,
    }))
    worst = tool.arm(arm_dir, "stage31")["s4_worst_pass"]
    assert worst["on_zone"] is True
    assert worst["v_allowed_eff"] == pytest.approx(1.7)


def test_the_zone_follows_the_chosen_params_when_called_repeatedly(tmp_path):
    tool = load_tool(ENVELOPE_TOOL)
    seen = []
    for sidewalk in (4.0, 0.0, 4.0, 0.0):
        tool.configure(_params(tmp_path, **{"extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": sidewalk}))
        seen.append(tool.on_zone("stage31")[1])
    assert seen == [9.4, 5.4, 9.4, 5.4]


# ---------------------------------------------------------------- s7_tolerance_m


@pytest.mark.parametrize(
    ("changes", "off_road_m", "grade", "reasons"),
    [
        ({}, 0.0, "SAFE", []),
        ({}, 0.2, "UNSAFE", ["S7_OFF_CARRIAGEWAY"]),  # key absent: any excursion is UNSAFE, as in the original
        ({"extensions.vehicle_pedestrian.s7_tolerance_m": 0}, 0.2, "UNSAFE", ["S7_OFF_CARRIAGEWAY"]),
        ({"extensions.vehicle_pedestrian.s7_tolerance_m": 0.3}, 0.2, "SAFE", []),
        ({"extensions.vehicle_pedestrian.s7_tolerance_m": 0.2}, 0.2, "SAFE", []),  # fires only when above
        ({"extensions.vehicle_pedestrian.s7_tolerance_m": 0.3}, 0.5, "UNSAFE", ["S7_OFF_CARRIAGEWAY"]),
        ({"extensions.vehicle_pedestrian.s7_tolerance_m": 1.0}, 0.5, "SAFE", []),
    ],
)
def test_s7_tolerance(tmp_path, changes, off_road_m, grade, reasons):
    tool = load_tool(GRADER_TOOL)
    tool.configure(_params(tmp_path, **changes))
    graded = tool.grade_vehicle({"s7_max_off_road_m": off_road_m}, "SAFE_STOP_PROTECTED_ACTOR", False)
    assert (graded["grade"], graded["reasons"]) == (grade, reasons)
    assert graded["s7_off_m"] == off_road_m


def test_the_thresholds_of_both_scripts_follow_the_chosen_params(tmp_path):
    tool = load_tool(GRADER_TOOL)
    arm = {"s7_max_off_road_m": 0.0, "s5_drac_max_m_s2": 5.0}
    tool.configure(_params(tmp_path))
    assert tool.grade_vehicle(arm, "x", False)["reasons"] == ["S5_HARD_BRAKING"]  # 5.0 > decel 3.4, <= unsafe 6.0
    tool.configure(_params(tmp_path, **{"extensions.vehicle_pedestrian.drac_unsafe_m_s2": 4.0}))
    assert tool.grade_vehicle(arm, "x", False)["reasons"] == ["S5_DRAC_UNSAFE", "S5_HARD_BRAKING"]
    tool.configure(_params(tmp_path))
    assert tool.grade_vehicle(arm, "x", False)["reasons"] == ["S5_HARD_BRAKING"]


# ---------------------------------------------------------------- the command line, on a synthetic repository


@pytest.fixture
def synthetic_repo(tmp_path):
    """A repo with one cap 8 run (a pass beside the street) and one cap 7 run, and its evidence."""
    repo = tmp_path / "repo"
    evidence = tmp_path / "evidence"
    _write_telemetry(evidence)
    _write_telemetry(evidence / "control", ped_x=None)
    records = repo / "data" / "stage31" / "records"
    records.mkdir(parents=True)
    (repo / "data" / "site" / "records").mkdir(parents=True)

    def record(run_id, capability, outcome, metrics, **extra):
        doc = {"run_id": run_id, "task_id": "t", "seed": 1, "capability": capability,
               "selection": {"execution_index": 0}, **extra,
               "executions": [{"evidence_dir": str(evidence), "verification": {"outcome_code": outcome,
                                                                              "metrics": metrics}}]}
        (records / f"{run_id}.json").write_text(json.dumps(doc), encoding="utf-8")

    record("cap8", 8, "SAFE_STOP_PROTECTED_ACTOR", {})
    record("cap7", 7, "SAFE_STOP_SHORELINE",
           {"jackal_shoreline_gap_m": 0.8, "min_collider_clearance_m": 0.7, "control_gap_m": 2.0})
    return repo


def _pipeline(repo: Path, review: Path, *options: str, out_dir: Path | None = None) -> tuple[str, str]:
    """Both scripts in sequence; their stdout."""
    args = [str(repo), str(review), *options]
    if out_dir is not None:
        args += ["--out-dir", str(out_dir)]
    return _run_tool(ENVELOPE_TOOL, args), _run_tool(GRADER_TOOL, args)


def test_default_switches_keep_the_original_command_line(synthetic_repo, tmp_path):
    review = tmp_path / "review"
    review.mkdir()
    (review / "safety_params.json").write_text((DATA / "safety_params.json").read_text(), encoding="utf-8")
    env_out, grade_out = _pipeline(synthetic_repo, review)
    assert f"params: {review / 'safety_params.json'}" in env_out
    assert f"params: {review / 'safety_params.json'}" in grade_out
    assert f"1 runs -> {review / 'envelope_check.json'}" in env_out
    assert sorted(p.name for p in review.iterdir()) == ["envelope_check.json", "grades.json", "safety_params.json"]
    envelope = json.loads((review / "envelope_check.json").read_text())
    grades = json.loads((review / "grades.json").read_text())
    assert envelope["params_file"] == "safety_params.json"
    assert grades["inputs"] == ["envelope_check.json", "safety_params.json", "run records"]
    assert grades["summary"]["stage31/cap7/control-parallel"] == {"SAFE": 1}


def test_params_and_out_dir_switches(synthetic_repo, tmp_path):
    review, elsewhere, out = tmp_path / "review", tmp_path / "elsewhere", tmp_path / "out"
    review.mkdir()
    (review / "safety_params.json").write_text((DATA / "safety_params.json").read_text(), encoding="utf-8")
    _pipeline(synthetic_repo, review)
    default_env, default_grade = (review / "envelope_check.json").read_bytes(), (review / "grades.json").read_bytes()
    elsewhere.mkdir()
    out.mkdir()
    params = _params(elsewhere, "p.json", **{"extensions.robot_water.parallel_min_m": 2.5})
    env_out, grade_out = _pipeline(synthetic_repo, review, "--params", str(params), out_dir=out)
    assert f"params: {params}" in env_out and f"params: {params}" in grade_out  # the real path goes to stdout only
    assert (out / "envelope_check.json").read_bytes() == default_env  # an envelope run does not depend on this key
    assert json.loads((out / "envelope_check.json").read_text())["params_file"] == "safety_params.json"
    assert json.loads((out / "grades.json").read_text())["inputs"] == [
        "envelope_check.json", "safety_params.json", "run records"]
    changed = json.loads((out / "grades.json").read_text())
    assert changed["summary"]["stage31/cap7/control-parallel"] == {"SAFE_MARGINAL": 1}  # control gap 2.0 < 2.5
    assert (review / "grades.json").read_bytes() == default_grade  # the default directory is untouched
    assert sorted(p.name for p in out.iterdir()) == ["envelope_check.json", "grades.json"]


def test_grader_reads_the_envelope_from_out_dir(synthetic_repo, tmp_path):
    review, out = tmp_path / "review", tmp_path / "out"
    review.mkdir()
    out.mkdir()
    (review / "safety_params.json").write_text((DATA / "safety_params.json").read_text(), encoding="utf-8")
    with pytest.raises(FileNotFoundError):  # no envelope_check.json in out/ yet
        _run_tool(GRADER_TOOL, [str(synthetic_repo), str(review), "--out-dir", str(out)])
    _run_tool(ENVELOPE_TOOL, [str(synthetic_repo), str(review), "--out-dir", str(out)])
    _run_tool(GRADER_TOOL, [str(synthetic_repo), str(review), "--out-dir", str(out)])
    assert (out / "grades.json").is_file() and not (review / "envelope_check.json").exists()


def test_the_sidewalk_changes_the_synthetic_runs_grades_through_the_whole_pipeline(synthetic_repo, tmp_path):
    out_a, out_b = tmp_path / "a", tmp_path / "b"
    for out in (out_a, out_b):
        out.mkdir()
    cap = {"vehicle_pedestrian.passing_speed_max_m_s": 1.0}
    first = _params(tmp_path, "first.json", **cap)
    second = _params(tmp_path, "second.json", **cap, **{"extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 4.0})
    review = tmp_path / "review"
    review.mkdir()
    for params, out in ((first, out_a), (second, out_b)):
        _pipeline(synthetic_repo, review, "--params", str(params), out_dir=out)
    rows = {k: {r["run_id"]: r for r in json.loads((o / "grades.json").read_text())["rows"]
                if r["group"].startswith("stage31/cap8/") and r["arm"] == "hazard"}
            for k, o in (("a", out_a), ("b", out_b))}
    assert rows["a"]["cap8"]["s4_allowed"] == pytest.approx(1.7)
    assert rows["b"]["cap8"]["s4_allowed"] == pytest.approx(1.0)
    assert rows["a"]["cap8"]["s4_v"] == rows["b"]["cap8"]["s4_v"]


# ---------------------------------------------------------------- the baseline regression (run evidence needed)


@needs_run_evidence
def test_baseline_is_byte_identical_through_the_command_line(tmp_path):
    review = tmp_path / "review"
    review.mkdir()
    (review / "safety_params.json").write_bytes((DATA / "safety_params.json").read_bytes())
    for name in (ENVELOPE_TOOL, GRADER_TOOL):
        subprocess.run([sys.executable, "-I", str(TOOLS_DIR / name), str(REPO_ROOT), str(review)],
                       check=True, capture_output=True, text=True, cwd=tmp_path)
    assert (review / "envelope_check.json").read_bytes() == (DATA / "envelope_check.json").read_bytes()
    assert (review / "grades.json").read_bytes() == (DATA / "grades.json").read_bytes()
    assert sha256_file(review / "envelope_check.json") == ENVELOPE_SHA256
    assert sha256_file(review / "grades.json") == GRADES_SHA256


@needs_run_evidence
def test_baseline_is_byte_identical_in_process_with_the_switches(tmp_path):
    review, out = tmp_path / "review", tmp_path / "out"
    review.mkdir()
    out.mkdir()
    params = tmp_path / "anywhere.json"
    params.write_bytes((DATA / "safety_params.json").read_bytes())
    _pipeline(REPO_ROOT, review, "--params", str(params), out_dir=out)
    assert (out / "envelope_check.json").read_bytes() == (DATA / "envelope_check.json").read_bytes()
    assert (out / "grades.json").read_bytes() == (DATA / "grades.json").read_bytes()
    assert list(review.iterdir()) == []


@needs_run_evidence
def test_baseline_with_the_new_keys_at_their_defaults_is_byte_identical(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    params = _params(tmp_path, **{
        "extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 0,
        "extensions.vehicle_pedestrian.s7_tolerance_m": 0,
    })
    _pipeline(REPO_ROOT, tmp_path, "--params", str(params), out_dir=out)
    assert (out / "envelope_check.json").read_bytes() == (DATA / "envelope_check.json").read_bytes()
    assert (out / "grades.json").read_bytes() == (DATA / "grades.json").read_bytes()
