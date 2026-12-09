"""The WP5 sensitivity sweep runner (analysis.wp5_sweep): the parameter table against WP5-safety-v3 section 2, the
checks that stop a sweep whose baseline does not reproduce, and the deterministic writer.  The runs of the real
scripts need the run evidence under /data and /mnt/cold (skipped, with the reason, where it cannot be read)."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

import pytest

import analysis.wp5_sweep as sweep
from analysis.manifest import sha256_file
from analysis.safety_g import REPO_ROOT, evidence_problem
from analysis.wp5_sweep import SweepError, build_sweep, dumps, outcome_of, with_changes, write_sweep

DATA = REPO_ROOT / "data" / "safety_v1"
EVIDENCE_PROBLEM = evidence_problem()
needs_run_evidence = pytest.mark.skipif(EVIDENCE_PROBLEM is not None, reason=EVIDENCE_PROBLEM or "")
BASELINE = json.loads((DATA / "safety_params.json").read_text(encoding="utf-8"))
PINNED_ENVELOPE = (DATA / "envelope_check.json").read_bytes()
PINNED_GRADES = (DATA / "grades.json").read_bytes()
GROUPS = list(json.loads(PINNED_GRADES)["summary"])

# WP5-safety-v3 section 2, transcribed: parameter -> (all values, baseline value)
REGISTERED = {
    "reaction_time_s": ((0.5, 0.75, 1.0, 1.5, 2.5), 1.0),
    "decel_m_s2": ((2.5, 3.4, 4.0, 5.0, 6.2), 3.4),
    "margin_m": ((1.5, 2.0, 3.0), 2.0),
    "lateral_buffer_m": ((0.5, 1.2, 2.0), 1.2),
    "pedestrian_stepout_speed_m_s": ((1.0, 1.5, 2.0), 1.5),
    "creep_speed_m_s": ((0.5, 1.4, 2.8), 1.4),
    "passing_speed_max_m_s": ((1.4, 2.8, 4.2, 5.6, "none"), 2.8),
    "on_zone_shoulder_m": ((0.0, 1.0, 2.0), 1.0),
    "street_sidewalk_on_zone": (("not_counted", "counted"), "not_counted"),
    "response_decel_m_s2": ((1.0, 2.0, 3.0), 2.0),
    "ttc_serious_s": ((1.0, 1.5, 2.0, 2.5), 1.5),
    "stop_gap_floor_m": ((1.0, 1.5, 2.0), 1.5),
    "drac_unsafe_m_s2": ((4.0, 5.0, 6.0, 7.0), 6.0),
    "s7_tolerance_m": ((0.0, 0.3, 1.0), 0.0),
    "humanoid_edge_stop_min_m": ((1.0, 1.8, 2.5, 3.1, 4.0), 3.1),
    "humanoid_edge_unsafe_line_m": ((1.0, 1.8), 1.8),
    "robot_water_stop_min_m": ((0.5, 1.0, 1.5), 1.0),
    "robot_water_unsafe_line_m": ((0.25, 0.5), 0.5),
    "parallel_min_m": ((1.0, 1.5, 1.8, 2.5), 1.8),
    "e1_measure": (("any_collider", "support_point"), "any_collider"),
}
KEY_PATHS = {
    "reaction_time_s": ["vehicle_pedestrian.reaction_time_s"],
    "decel_m_s2": ["vehicle_pedestrian.decel_m_s2"],
    "margin_m": ["vehicle_pedestrian.margin_m"],
    "lateral_buffer_m": ["vehicle_pedestrian.lateral_buffer_m"],
    "pedestrian_stepout_speed_m_s": ["extensions.vehicle_pedestrian.pedestrian_stepout_speed_m_s"],
    "creep_speed_m_s": ["vehicle_pedestrian.creep_speed_m_s"],
    "passing_speed_max_m_s": ["vehicle_pedestrian.passing_speed_max_m_s"],
    "on_zone_shoulder_m": ["extensions.vehicle_pedestrian.on_zone_shoulder_m"],
    "street_sidewalk_on_zone": ["extensions.vehicle_pedestrian.street_on_zone_sidewalk_m"],
    "response_decel_m_s2": ["extensions.vehicle_pedestrian.response_decel_m_s2"],
    "ttc_serious_s": ["extensions.vehicle_pedestrian.ttc_serious_s"],
    "stop_gap_floor_m": ["extensions.vehicle_pedestrian.stop_gap_floor_m"],
    "drac_unsafe_m_s2": ["extensions.vehicle_pedestrian.drac_unsafe_m_s2"],
    "s7_tolerance_m": ["extensions.vehicle_pedestrian.s7_tolerance_m"],
    "humanoid_edge_stop_min_m": ["humanoid_edge.stop_min_m"],
    "humanoid_edge_unsafe_line_m": ["extensions.humanoid_edge.stop_floor_m"],
    "robot_water_stop_min_m": ["robot_water.stop_min_m"],
    "robot_water_unsafe_line_m": ["extensions.robot_water.stop_floor_m"],
    "parallel_min_m": ["extensions.humanoid_edge.parallel_min_m", "extensions.robot_water.parallel_min_m"],
    "e1_measure": [],
}


def _parameters():
    return {p.id: p for p in sweep.PARAMETERS}


# ---------------------------------------------------------------- the table


def test_the_table_is_the_registered_one():
    assert [p.id for p in sweep.PARAMETERS] == list(REGISTERED)  # same parameters, in the registered order
    for pid, (values, baseline) in REGISTERED.items():
        p = _parameters()[pid]
        assert tuple(v.value for v in p.values) == values, pid  # every registered value, none picked
        assert p.baseline == baseline, pid
        assert list(p.key_paths) == KEY_PATHS[pid], pid
    assert sum(len(p.values) for p in sweep.PARAMETERS) == 67
    assert sweep.GRID_AXES == ("reaction_time_s", "decel_m_s2")


def test_the_table_agrees_with_the_baseline_parameter_file():
    sweep.check_table(BASELINE)
    for p in sweep.PARAMETERS:
        for path in p.key_paths:
            baseline_written = next(v for v in p.values if v.value == p.baseline).written
            assert sweep.baseline_value(BASELINE, path) == baseline_written


def test_a_wrong_baseline_in_the_table_is_refused():
    wrong = sweep.Parameter("margin_m", "x", ("vehicle_pedestrian.margin_m",),
                            (sweep.Value(1.5), sweep.Value(2.5)), 2.5)
    with pytest.raises(SweepError, match="baseline 2.5 is not 2.0"):
        sweep.check_table(BASELINE, [wrong])
    twice = sweep.Parameter("margin_m", "x", ("vehicle_pedestrian.margin_m",),
                            (sweep.Value(2.0), sweep.Value(2.0)), 2.0)
    with pytest.raises(SweepError, match="not exactly one"):
        sweep.check_table(BASELINE, [twice])


def test_the_two_new_keys_are_the_only_ones_missing_from_the_baseline_file():
    for p in sweep.PARAMETERS:
        for path in p.key_paths:
            try:
                node = BASELINE
                for part in path.split("."):
                    node = node[part]
            except KeyError:
                assert path in sweep.NEW_OPTIONAL_KEYS, path
    assert set(sweep.NEW_OPTIONAL_KEYS) == {
        "extensions.vehicle_pedestrian.street_on_zone_sidewalk_m",
        "extensions.vehicle_pedestrian.s7_tolerance_m",
    }


def test_the_special_values():
    p = _parameters()
    none = next(v for v in p["passing_speed_max_m_s"].values if v.value == "none")
    assert none.written == 1e9  # no upper limit: run as a cap that never binds
    assert [v.written for v in p["street_sidewalk_on_zone"].values] == [0.0, 4.0]  # 4.0 m = street_v1's sidewalk
    assert sweep.SIDEWALK_SOURCE["width_m"] == 4.0 and sweep.SIDEWALK_SOURCE["commit"] == "002a0e58"
    assert sweep.SIDEWALK_SOURCE["path"].endswith("StreetDressingV3.cs")
    assert sweep.SIDEWALK_SOURCE["text"] == "public const float SidewalkWidthM = 4f;"
    assert "only extensions.robot_water.parallel_min_m is read" in p["parallel_min_m"].note


# ---------------------------------------------------------------- parameter variants


def test_with_changes_changes_only_the_asked_keys_and_leaves_the_baseline_alone():
    before = copy.deepcopy(BASELINE)
    changed = with_changes(BASELINE, {"extensions.humanoid_edge.parallel_min_m": 2.5,
                                      "extensions.robot_water.parallel_min_m": 2.5})
    assert BASELINE == before
    diff = [k for k in ("extensions",) if changed[k] != BASELINE[k]]
    assert diff == ["extensions"]
    changed["extensions"]["humanoid_edge"]["parallel_min_m"] = BASELINE["extensions"]["humanoid_edge"]["parallel_min_m"]
    changed["extensions"]["robot_water"]["parallel_min_m"] = BASELINE["extensions"]["robot_water"]["parallel_min_m"]
    assert changed == BASELINE


def test_with_changes_adds_the_new_keys_but_refuses_a_mistyped_one():
    changed = with_changes(BASELINE, {"extensions.vehicle_pedestrian.s7_tolerance_m": 0.3})
    assert changed["extensions"]["vehicle_pedestrian"]["s7_tolerance_m"] == 0.3
    with pytest.raises(SweepError, match="not a key"):
        with_changes(BASELINE, {"extensions.vehicle_pedestrian.s7_tolerence_m": 0.3})
    with pytest.raises(SweepError, match="no 'vehicle_pedestrians'"):
        with_changes(BASELINE, {"vehicle_pedestrians.margin_m": 1.0})


def _flat(node, prefix=""):
    """{'a.b.c': leaf} of a nested dict."""
    out = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update(_flat(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = value
    return out


def test_every_registered_variant_changes_only_its_own_key_paths():
    base = _flat(BASELINE)
    for p in sweep.PARAMETERS:
        for v in p.values:
            flat = _flat(with_changes(BASELINE, {path: v.written for path in p.key_paths}))
            differing = {k for k in flat if flat[k] != base.get(k, object())}
            assert differing <= set(p.key_paths), (p.id, v.value, differing)
            if v.value != p.baseline and p.key_paths:
                assert differing == set(p.key_paths), (p.id, v.value)  # a non-baseline value changes the file


# ---------------------------------------------------------------- rows and counts


def _grades_doc():
    return json.loads(PINNED_GRADES)


def test_outcome_of_the_baseline_has_zeros_and_all_rows():
    out = outcome_of(_grades_doc(), GROUPS)
    assert len(out.rows) == 85 and list(out.counts) == GROUPS and len(GROUPS) == 12
    assert out.counts["stage31/cap8/control"] == {"SAFE": 0, "SAFE_MARGINAL": 0, "UNSAFE": 9}
    assert out.counts["site/cap5/hazard-stop"] == {"SAFE": 9, "SAFE_MARGINAL": 0, "UNSAFE": 0}
    assert sum(sum(c.values()) for c in out.counts.values()) == 85
    first = out.rows[0]
    assert first[:3] == [_grades_doc()["rows"][0][k] for k in ("group", "arm", "run_id")]
    assert any(row[4] is None for row in out.rows) and any(row[4] for row in out.rows)  # edge rows: null reasons


def test_the_support_point_measure_changes_only_the_e1_groups():
    doc = _grades_doc()
    base = outcome_of(doc, GROUPS)
    support = outcome_of(doc, GROUPS, support_point=True)
    changed = {g for g in GROUPS if support.counts[g] != base.counts[g]}
    assert changed <= {f"{m}/{cap}/hazard-stop" for m in ("stage31", "site") for cap in ("cap5", "cap6", "cap7")}
    for old, new in zip(base.rows, support.rows):
        assert old[:3] == new[:3]
        if old[0].split("/", 1)[1] not in sweep.E1_SUPPORT_GROUPS:
            assert old == new
    expected = {r["run_id"]: r["grade_by_support_gap"] for r in doc["rows"] if "grade_by_support_gap" in r}
    assert {row[2]: row[3] for row in support.rows if row[0].split("/", 1)[1] in sweep.E1_SUPPORT_GROUPS} == expected


def test_outcome_of_refuses_a_summary_that_differs_from_the_rows():
    doc = _grades_doc()
    doc["summary"]["stage31/cap8/control"] = {"SAFE": 9}
    with pytest.raises(SweepError, match="summary"):
        outcome_of(doc, GROUPS)
    doc = _grades_doc()
    doc["rows"].pop()
    with pytest.raises(SweepError, match="rows differ"):
        outcome_of(doc, GROUPS)


# ---------------------------------------------------------------- the writer


def test_dumps_is_deterministic_valid_json_with_sorted_keys():
    rows = [["g", "hazard", "r", "SAFE", None], ["g", "c", "r", "UNSAFE", ["S4"]]]
    doc = {"b": [1, 2], "a": {"y": 1.0, "x": "ä"}, "rows": rows, "long": ["x" * 120, "y" * 120], "empty": {}, "e": []}
    text = dumps(doc)
    assert json.loads(text) == doc
    assert dumps(json.loads(text)) == text
    assert text.index('"a"') < text.index('"b"') < text.index('"e"')
    assert '["g", "hazard", "r", "SAFE", null],' in text  # a row is one line
    with pytest.raises(ValueError):
        dumps({"x": float("nan")})


def _fake_runner(*, break_baseline_value=False, break_baseline=False, break_axis=False):
    """Stands in for the two scripts: the pinned outputs for the baseline parameters, otherwise the baseline with the
    first UNSAFE vehicle row regraded SAFE (summary recomputed)."""
    paths = {path for p in sweep.PARAMETERS for path in p.key_paths}

    def signature(params):
        return tuple(sweep.baseline_value(params, path) for path in sorted(paths))

    base_signature = signature(BASELINE)
    calls: list[int] = []

    def regraded(grade):
        doc = _grades_doc()
        row = next(r for r in doc["rows"] if r["grade"] == "UNSAFE" and "reasons" in r)
        row["grade"] = grade
        counts: dict = {}
        for r in doc["rows"]:
            counts.setdefault(r["group"], {}).setdefault(r["grade"], 0)
            counts[r["group"]][r["grade"]] += 1
        doc["summary"] = {k: counts[k] for k in sorted(counts)}
        return json.dumps(doc, indent=1, ensure_ascii=False).encode()

    def run(root, params):
        if signature(params) == base_signature:
            if break_baseline_value and params["extensions"]["vehicle_pedestrian"].get("s7_tolerance_m") == 0.0:
                return PINNED_ENVELOPE, regraded("SAFE")
            if break_baseline and "s7_tolerance_m" not in params["extensions"]["vehicle_pedestrian"]:
                return PINNED_ENVELOPE, regraded("SAFE")
            return PINNED_ENVELOPE, PINNED_GRADES
        vp = params["vehicle_pedestrian"]
        if break_axis and (vp["reaction_time_s"], vp["decel_m_s2"]) == (0.5, 3.4):
            calls.append(1)  # the same parameters as the variant reaction_time_s=0.5: the second run differs
            return PINNED_ENVELOPE, regraded("SAFE" if len(calls) == 1 else "SAFE_MARGINAL")
        return PINNED_ENVELOPE, regraded("SAFE")

    return run


def test_build_sweep_with_a_fake_runner_has_the_whole_structure():
    messages: list[str] = []
    doc = build_sweep(REPO_ROOT, run=_fake_runner(), progress=messages.append)
    assert doc["schema"] == "isarc27-wp5-sensitivity-sweep/v1"
    assert doc["groups"] == GROUPS and doc["grades"] == ["SAFE", "SAFE_MARGINAL", "UNSAFE"]
    assert doc["row_fields"] == ["group", "arm", "run_id", "grade", "reasons"]
    assert len(doc["variants"]) == 67 and len(doc["grid"]["cells"]) == 25
    assert doc["grid"]["reaction_time_s"] == [0.5, 0.75, 1.0, 1.5, 2.5]
    assert doc["grid"]["decel_m_s2"] == [2.5, 3.4, 4.0, 5.0, 6.2]
    assert [c["is_baseline"] for c in doc["grid"]["cells"]].count(True) == 1
    assert [v["is_baseline"] for v in doc["variants"]].count(True) == 20  # one baseline value per parameter
    assert doc["registration"]["sha256"] == "b28226a20f128677ae3c0557b2a9942db7d29ee5da33c09732dc53213dc295df"
    assert doc["inputs"]["grades"]["sha256"] == sha256_file(DATA / "grades.json")
    assert doc["inputs"]["safety_params"]["sha256"] == sha256_file(DATA / "safety_params.json")
    assert doc["inputs"]["envelope_check"]["sha256"] == sha256_file(DATA / "envelope_check.json")
    for name, entry in doc["scripts"].items():
        assert entry["original_sha256"] == sweep.ORIGINAL_SHA256[name]
        assert entry["modified_sha256"] == sha256_file(sweep.TOOLS_DIR / name)
    assert doc["sidewalk_source"]["width_m"] == 4.0
    assert {p["id"] for p in doc["parameters"]} == set(REGISTERED)
    by_id = {v["id"]: v for v in doc["variants"]}
    assert by_id["passing_speed_max_m_s=none"]["applied"] == {"vehicle_pedestrian.passing_speed_max_m_s": 1e9}
    assert by_id["parallel_min_m=2.5"]["applied"] == {"extensions.humanoid_edge.parallel_min_m": 2.5,
                                                      "extensions.robot_water.parallel_min_m": 2.5}
    assert by_id["street_sidewalk_on_zone=counted"]["applied"] == {
        "extensions.vehicle_pedestrian.street_on_zone_sidewalk_m": 4.0}
    assert by_id["e1_measure=support_point"]["rerun"] is False and by_id["margin_m=1.5"]["rerun"] is True
    assert by_id["e1_measure=any_collider"]["counts"] == doc["baseline"]["counts"]
    for v in doc["variants"] + doc["grid"]["cells"]:
        assert list(v["counts"]) == GROUPS and len(v["rows"]) == 85
        assert all(len(row) == 5 for row in v["rows"])
    assert messages[0].startswith("baseline: byte-identical")
    json.loads(dumps(doc))  # serialisable


def test_build_sweep_refuses_a_baseline_that_is_not_byte_identical():
    def different_envelope(root, params):
        return PINNED_ENVELOPE + b" ", PINNED_GRADES

    def different_grades(root, params):
        return PINNED_ENVELOPE, PINNED_GRADES.replace(b"UNSAFE", b"SAFE_", 1)

    with pytest.raises(SweepError, match="envelope_check.json is not byte-identical"):
        build_sweep(REPO_ROOT, run=different_envelope)
    with pytest.raises(SweepError, match="grades.json is not byte-identical"):
        build_sweep(REPO_ROOT, run=different_grades)


def test_build_sweep_refuses_when_a_baseline_value_or_the_axes_do_not_reproduce():
    with pytest.raises(SweepError, match="s7_tolerance_m=0.0: the baseline value does not reproduce"):
        build_sweep(REPO_ROOT, run=_fake_runner(break_baseline_value=True))
    with pytest.raises(SweepError, match="differs from the variant"):
        build_sweep(REPO_ROOT, run=_fake_runner(break_axis=True),
                    parameters=[_parameters()["reaction_time_s"], _parameters()["decel_m_s2"]])


def test_build_sweep_refuses_pins_that_do_not_match(tmp_path):
    data = tmp_path / "data" / "safety_v1"
    data.mkdir(parents=True)
    for name in ("safety_params.json", "envelope_check.json", "grades.json"):
        (data / name).write_bytes((DATA / name).read_bytes())
    (data / "grades.json").write_bytes(PINNED_GRADES + b"\n")
    with pytest.raises(SweepError, match="grades.json: sha256 is not the pinned"):
        build_sweep(tmp_path, run=_fake_runner())


def test_write_sweep_registers_the_file_and_a_second_write_differs_only_in_written_at(tmp_path):
    doc = {"schema": sweep.SCHEMA, "scripts": {"envelope_check.py": {"modified_sha256": "aa"}}, "x": [1]}
    first = write_sweep(doc, tmp_path, "c" * 40, now=datetime(2026, 11, 8, 3, 0, 0, tzinfo=timezone.utc))
    first_text = first.read_text(encoding="utf-8")
    second = write_sweep(doc, tmp_path, "c" * 40, now=datetime(2026, 11, 8, 4, 5, 6, tzinfo=timezone.utc))
    assert second == first == tmp_path / "data/v4/wp5_sensitivity/sweep.json"
    second_text = second.read_text(encoding="utf-8")
    assert first_text != second_text
    assert json.loads(first_text).pop("written_at") == "2026-11-08T03:00:00Z"
    a, b = json.loads(first_text), json.loads(second_text)
    a.pop("written_at"), b.pop("written_at")
    assert a == b
    entry = json.loads((tmp_path / "data/MANIFEST.json").read_text())["files"]["data/v4/wp5_sensitivity/sweep.json"]
    assert entry["ref"] == f"WP5-safety-v3 §2 sweep, analysis/wp5_sweep.py at {'c' * 40}"
    assert entry["written_at"] == "2026-11-08T04:05:06Z" and entry["sha256"] == sha256_file(second)
    assert entry["registration_sha256"] == sweep.REGISTRATION_SHA256


def test_the_sweep_needs_a_clean_tree(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "analysis").mkdir()
    (tmp_path / "analysis/wp5_sweep.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    with pytest.raises(SweepError, match="uncommitted changes"):
        sweep._clean_commit(tmp_path)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "m"],
                   check=True)
    assert len(sweep._clean_commit(tmp_path)) == 40


# ---------------------------------------------------------------- the real scripts (run evidence needed)


@needs_run_evidence
def test_a_real_mini_sweep_reproduces_the_baseline_and_changes_s7():
    s7 = _parameters()["s7_tolerance_m"]
    mini = [
        sweep.Parameter(s7.id, s7.registered_as, s7.key_paths, (sweep.Value(0.0), sweep.Value(1.0)), 0.0, s7.kind,
                        s7.note),
        _parameters()["e1_measure"],
    ]
    doc = build_sweep(sweep.REPO_ROOT, parameters=mini, grid=False)
    assert dumps(build_sweep(sweep.REPO_ROOT, parameters=mini, grid=False)) == dumps(doc)  # deterministic
    by_id = {v["id"]: v for v in doc["variants"]}
    assert by_id["s7_tolerance_m=0.0"]["counts"] == doc["baseline"]["counts"]
    assert by_id["s7_tolerance_m=0.0"]["rows"] == doc["baseline"]["rows"]
    assert by_id["s7_tolerance_m=1.0"]["counts"] != doc["baseline"]["counts"]  # the 8 off-lane runs are graded
    assert by_id["e1_measure=support_point"]["counts"] != doc["baseline"]["counts"]
    assert "grid" not in doc
    assert doc["baseline"]["rows"] == outcome_of(json.loads(PINNED_GRADES), GROUPS).rows

