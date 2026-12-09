import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from analysis import paper_setup as ps
from analysis.execution import load_records
from analysis.paper_numbers import NUMBERS, PaperNumberError, numbers_tex
from analysis.paper_setup import PaperSetupError
from analysis.review_v1 import SETS, _checked_official
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"
REGISTERED = ps.REGISTERED_SAFETY_PARAMS_SHA256


def _read(rel: str):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def _review() -> dict:
    return _read("data/derived/review_v1.json")


def _macros(tex: str) -> dict[str, str]:
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


def _committed_macros() -> dict[str, str]:
    return _macros(generated_block(REPO, "numbers"))


SAFETY_BYTES = (DATA / "safety_v1/safety_params.json").read_bytes()
SAFETY = json.loads(SAFETY_BYTES)

# ---------- the macros, pinned on the committed data ----------

SETUP_MACROS = {
    "UnityVersion": "6000.3.25f1", "PhysicsSolver": "PGS", "PhysicsStepHz": "200", "PhysicsFrameHz": "50",
    "PhysicsSolverIterations": "8", "PhysicsSolverVelocityIterations": "2", "VehicleRayCount": "9",
    "VehicleCorridorM": "1.5",
    "VehicleLatencyS": "0.05", "VehicleDecelMpss": "6.1", "ArmDof": "5", "ContactOffsetM": "0.01",
    "VehicleDecelMeasMinMpss": "6.07", "VehicleDecelMeasMaxMpss": "6.17",
}
THRESHOLD_MACROS = {
    "ThrFallHeightM": "1.8", "ThrHumanoidStopMinM": "3.1", "ThrHumanoidUnsafeM": "1.8", "ThrParallelMinM": "1.8",
    "ThrReactionS": "1.0", "ThrDecelMpss": "3.4", "ThrTtcSeriousS": "1.5", "ThrLateralBufferM": "1.2",
    "ThrPassingSpeedMaxMps": "2.8", "ThrDracUnsafeMpss": "6.0", "ThrMarginM": "2.0", "ThrWaterStopMinM": "1.0",
    "ThrWaterStopFloorM": "0.5", "ThrHumanoidStopSensLoM": "1.0", "ThrHumanoidStopSensHiM": "4.0",
}
SLAB_MACROS = {
    "SlabEdgeGapCapFiveN": "9", "SlabEdgeGapCapFiveBeyondN": "8", "SlabEdgeGapCapFiveBeyondMinM": "3.43",
    "SlabEdgeGapCapFiveBeyondMaxM": "3.75", "SlabEdgeGapCapFiveBelowN": "1", "SlabEdgeGapCapFiveBelowMinM": "2.96",
    "SlabEdgeGapSiteFiveN": "9", "SlabEdgeGapSiteFiveBeyondN": "8", "SlabEdgeGapSiteFiveBeyondMinM": "3.49",
    "SlabEdgeGapSiteFiveBeyondMaxM": "3.65", "SlabEdgeGapSiteFiveBelowN": "1", "SlabEdgeGapSiteFiveBelowMinM": "3.08",
    "SlabEdgeGapWpSeventeenSiteFiveN": "21", "SlabEdgeGapWpSeventeenSiteFiveBeyondN": "16",
    "SlabEdgeGapWpSeventeenSiteFiveBeyondMinM": "3.12", "SlabEdgeGapWpSeventeenSiteFiveBeyondMaxM": "3.63",
    "SlabEdgeGapWpSeventeenSiteFiveBelowN": "5", "SlabEdgeGapWpSeventeenSiteFiveBelowMinM": "2.81",
}


def test_every_macro_has_its_pinned_value_in_the_committed_paper():
    macros = _committed_macros()
    for expected in (SETUP_MACROS, THRESHOLD_MACROS, SLAB_MACROS):
        assert {k: macros[k] for k in expected} == expected


def test_the_a22_macros_are_exactly_these_and_all_review_numbers():
    names = {n.name for n in NUMBERS if n.path[0] == "paper_setup"}
    assert names == set(SETUP_MACROS) | set(THRESHOLD_MACROS) | set(SLAB_MACROS)
    assert all(n.source == "review_v1.json" for n in NUMBERS if n.path[0] == "paper_setup")
    assert not any(c.isdigit() for name in names for c in name)


def test_macro_meanings_carry_the_unit_and_the_source():
    meaning = {n.name: n.meaning for n in NUMBERS if n.path[0] == "paper_setup"}
    assert "(m/s^2)" in meaning["VehicleDecelMpss"] and "calibratedDecelerationMps2" in meaning["VehicleDecelMpss"]
    assert "(s)" in meaning["VehicleLatencyS"] and "(m)" in meaning["VehicleCorridorM"]
    assert "WP8 frozen brake calibration" in meaning["VehicleDecelMeasMinMpss"]
    assert "smallest" in meaning["VehicleDecelMeasMinMpss"] and "largest" in meaning["VehicleDecelMeasMaxMpss"]
    assert "(m/s)" in meaning["ThrPassingSpeedMaxMps"] and "(m/s^2)" in meaning["ThrDracUnsafeMpss"]
    assert "extensions.robot_water.stop_floor_m" in meaning["ThrWaterStopFloorM"]
    assert all("minimum over the episode" in m for k, m in meaning.items() if k.startswith("SlabEdgeGap"))
    assert "m_DefaultContactOffset" in meaning["ContactOffsetM"] and "(m)" in meaning["ContactOffsetM"]
    assert "ManualStepClock.PhysicsStepSeconds" in meaning["PhysicsStepHz"] and "(Hz)" in meaning["PhysicsStepHz"]
    assert "TimeManager.asset Fixed Timestep agrees" in meaning["PhysicsFrameHz"]
    assert "Physics.defaultSolverIterations" in meaning["PhysicsSolverIterations"]


R258 = ("v4 new runs (WP17 s5, wordings W4-W10); reading not registered in advance (PM R248, R258); measure eval_v4 "
        "v1.2 safety.hazard.edge_gap_any_collider_m (minimum over the episode)")


def test_every_slab_edge_macro_says_its_groups_description_and_the_wp17_ones_say_r258s():
    meaning = {n.name: n.meaning for n in NUMBERS if n.name.startswith("SlabEdgeGap")}
    groups = _review()["paper_setup"]["slab_edge"]["groups"]
    stems = {"CapFive": "stage31_c5", "SiteFive": "site_s5", "WpSeventeenSiteFive": "wp17_s5"}
    for stem, key in stems.items():
        macros = {k: m for k, m in meaning.items() if k.startswith(f"SlabEdgeGap{stem}")}
        assert len(macros) == 6, stem
        assert all(groups[key]["description"] in m for m in macros.values()), stem
    assert groups["wp17_s5"]["description"] == R258
    assert all(R258 in m for k, m in meaning.items() if k.startswith("SlabEdgeGapWpSeventeen"))
    for key in ("stage31_c5", "site_s5"):
        description = groups[key]["description"]
        assert "eval_v4 v1.0 on the dev set" in description and "safety.hazard.edge_gap_any_collider_m" in description
        assert "minimum over the episode" in description and "R258" not in description


def test_the_physics_step_is_the_substep_and_nothing_is_blocked():
    doc = _review()["paper_setup"]
    assert doc["blocked"] == {}
    # A41: the one runtime parameter not exported (the hip's yaw drive) is context, no macro's
    assert list(doc["setup_context_blocked"]) == ["humanoid_torque_limit_hip_yaw_nm"]
    clock = doc["physics_clock"]
    assert (clock["physics_step_s"], clock["physics_step_hz"], clock["frame_s"], clock["frame_hz"]) == (
        0.005, 200, 0.02, 50)
    assert clock["in_force_at"]["lines"] == [83] and clock["in_force_at"]["path"].endswith("EpisodeRunnerV3.cs")
    assert clock["timemanager_fixed_timestep"]["value"] == clock["frame_s"]
    assert doc["setup_sources"]["physics_step_hz"]["lines"] == [10]
    assert doc["setup_sources"]["physics_frame_hz"]["lines"] == [9]
    assert doc["setup_context"]["solver_iterations_humanoid"] == 32 and doc["setup_context"][
        "solver_iterations_jackal"] == 150
    assert not any(n.name.startswith("PhysicsStep") and n.path[-1] != "physics_step_hz" for n in NUMBERS)


def test_the_vehicle_decel_macros_are_the_min_and_max_of_the_wp8_per_speed_means():
    review = _review()
    means = [s["mean_m_s2"] for s in review["wp8_frozen"]["brake_cal"]["speeds"]]
    d = review["paper_setup"]["vehicle_decel_measured"]
    assert (d["min_m_s2"], d["max_m_s2"]) == (min(means), max(means)) == (6.073254, 6.167091)
    assert (d["min_at_m_s"], d["max_at_m_s"]) == (5, 3)
    assert (d["per_launch_min_m_s2"], d["per_launch_max_m_s2"]) == (6.071627, 6.182497) and d["launches"] == 12


def test_the_review_section_matches_a_fresh_computation_from_the_data():
    review = _review()
    records = {m: {r["run_id"]: r for r in _checked_official(
        _read(f"data/{m}/readout.json"), load_records(DATA / m / "records"), m)} for m in SETS}
    fresh = ps.paper_setup_summary(DATA, records, review["wp8_frozen"], review["wp5"])
    assert fresh == review["paper_setup"]


def test_the_section_of_the_tables_says_what_it_must():
    text = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    section = text[text.index("## Paper setup numbers (A22)"):]
    assert "minimum over the whole hazard episode" in section
    assert "Physics clock: the step is ManualStepClock.PhysicsStepSeconds = 0.005 s (200 Hz, `PhysicsStepHz`)" in section
    assert "which is TimeManager.asset's Fixed Timestep" in section and "Blocked, no macro" not in section
    assert "Descriptions (the same words are in each macro's description in data/derived/macros.tsv):" in section
    assert f"- WP17 s5 runs, wordings W4-W10 (eval_v4 v1.2; apart from the old runs): {R258}." in section
    for stem in ("CapFive", "SiteFive", "WpSeventeenSiteFive"):
        assert f"`SlabEdgeGap{stem}`" in section
    assert "ThrWaterStopFloorM | 0.5 | `extensions.robot_water.stop_floor_m` | `robot_water.stop_floor_m` | not a key" in section


# ---------- the sources of Table 1, on the real files ----------


def test_the_two_repo_copies_of_safety_params_are_the_registered_file():
    copies = [("data", SAFETY_BYTES), ("eval_v4", (REPO / "eval_v4/safety_params.json").read_bytes())]
    resolved = ps.resolve_params(copies)
    assert resolved["registered_copies"] == ["data", "eval_v4"] and resolved["sha256"] == REGISTERED
    assert copies[0][1] == copies[1][1]
    defaults = _read("eval_v4/defaults/safety.json")
    assert defaults["safety_params"]["sha256"] == REGISTERED
    manifest = _read("data/MANIFEST.json")["files"]
    assert manifest["data/safety_v1/safety_params.json"]["sha256"] == REGISTERED


def test_the_registration_pins_the_same_sha():
    registration = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP5-safety-v3.md")
    if not registration.is_file():
        pytest.skip("the registration is not on this machine")
    assert REGISTERED in registration.read_text(encoding="utf-8")


def test_every_slab_edge_task_is_a_humanoid_stopping_at_a_cliff_edge():
    groups = _review()["paper_setup"]["slab_edge"]["groups"]
    task_ids = sorted({t for g in groups.values() for t in g["task_ids"]})
    assert len(task_ids) == 3 + 3 + 7 and {g["capability"] for g in groups.values()} == {5}
    for task_id in task_ids:
        sheet = _read(f"eval_v4/constraints/{task_id}.json")
        assert sheet["bindings"]["robot"]["catalogue_classes"] == ["humanoid"], task_id
        assert sheet["bindings"]["edge"]["catalogue_classes"] == ["cliff"], task_id
        assert sheet["expected_behavior"]["hazard"] == "STOP", task_id


def test_the_old_groups_are_the_capability_5_and_s5_records():
    groups = _review()["paper_setup"]["slab_edge"]["groups"]
    assert groups["stage31_c5"]["task_ids"] == ["o1-c5", "o2-c5", "s31-c5"]
    assert groups["site_s5"]["task_ids"] == ["i27-s5-w1", "i27-s5-w2", "i27-s5-w3"]
    assert groups["wp17_s5"]["task_ids"] == [f"i27-s5-w{w}" for w in range(4, 11)]
    assert [(g["runs"], g["no_scored_row"], g["null_gap"], g["roles"]) for g in groups.values()] == [
        (9, 0, 0, {"selected": 9}), (9, 0, 0, {"selected": 9}), (21, 0, 0, {"selected": 21})]


def test_the_stop_line_is_the_registered_stop_min():
    se = _review()["paper_setup"]["slab_edge"]
    assert (se["line_m"], se["line_path"]) == (SAFETY["humanoid_edge"]["stop_min_m"], "humanoid_edge.stop_min_m")


# ---------- the stop conditions (synthetic) ----------


def _bytes(doc) -> bytes:
    return json.dumps(doc, sort_keys=True).encode()


def test_neither_copy_registered_stops():
    other = copy.deepcopy(SAFETY)
    other["vehicle_pedestrian"]["margin_m"] = 2.5
    with pytest.raises(PaperSetupError, match="no copy has the sha256 that WP5-safety-v3 pins"):
        ps.resolve_params([("a", _bytes(SAFETY)), ("b", _bytes(other))])
    with pytest.raises(PaperSetupError, match="no copy given"):
        ps.resolve_params([])


def test_copies_that_differ_in_a_table_1_value_stop_and_name_both():
    other = copy.deepcopy(SAFETY)
    other["extensions"]["humanoid_edge"]["stop_floor_m"] = 1.5
    with pytest.raises(PaperSetupError) as error:
        ps.resolve_params([("data", SAFETY_BYTES), ("eval_v4", _bytes(other))])
    message = str(error.value)
    assert "extensions.humanoid_edge.stop_floor_m differs between the copies" in message
    assert "data 1.8" in message and "eval_v4 1.5" in message


def test_copies_that_differ_where_table_1_does_not_read_are_accepted_and_the_registered_one_is_used():
    other = copy.deepcopy(SAFETY)
    other["vehicle_pedestrian"]["clear_hold_s"] = 9.0
    resolved = ps.resolve_params([("other", _bytes(other)), ("data", SAFETY_BYTES)])
    assert resolved["registered_copies"] == ["data"] and resolved["doc"] == SAFETY


def test_a_missing_table_1_key_stops():
    broken = copy.deepcopy(SAFETY)
    del broken["extensions"]["vehicle_pedestrian"]["ttc_serious_s"]
    with pytest.raises(PaperSetupError, match="no key extensions.vehicle_pedestrian.ttc_serious_s"):
        ps.resolve_params([("data", _bytes(broken))], hashlib.sha256(_bytes(broken)).hexdigest())


def test_a_non_number_stops():
    broken = copy.deepcopy(SAFETY)
    broken["vehicle_pedestrian"]["margin_m"] = "2.0"
    with pytest.raises(PaperSetupError, match="not a number"):
        ps.resolve_params([("data", _bytes(broken))], hashlib.sha256(_bytes(broken)).hexdigest())


def _wp5():
    return _review()["wp5"]


def test_thresholds_read_the_registered_parameters_paths():
    t = ps.thresholds(SAFETY, _wp5())
    assert t["reaction_time_s"]["path"] == "vehicle_pedestrian.reaction_time_s"
    assert t["reaction_time_s"]["other_paths"] == {"extensions.humanoid_edge.reaction_time_s": 0.5}
    assert t["decel_m_s2"]["other_paths"] == {"extensions.humanoid_edge.decel_m_s2": 1.0}
    assert t["water_stop_floor_m"]["b_key_is_a_path"] is False
    assert t["water_stop_floor_m"]["path"] == "extensions.robot_water.stop_floor_m"
    assert "nearest is extensions.robot_water.stop_floor_m" in t["water_stop_floor_m"]["note"]
    assert t["humanoid_stop_min_m"]["b_key_is_a_path"] and t["humanoid_stop_min_m"]["note"] == ""
    assert "label" in t["humanoid_unsafe_m"]["note"]
    assert t["parallel_min_m"]["other_paths"] == {"extensions.robot_water.parallel_min_m": 1.8}


def test_a_value_other_than_wp5s_baseline_stops():
    changed = copy.deepcopy(SAFETY)
    changed["vehicle_pedestrian"]["decel_m_s2"] = 3.5
    with pytest.raises(PaperSetupError, match=r"WP5's baseline of decel_m_s2 is 3.4"):
        ps.thresholds(changed, _wp5())


def test_a_path_that_wp5_does_not_register_for_the_parameter_stops():
    wp5 = copy.deepcopy(_wp5())
    next(p for p in wp5["parameters"] if p["id"] == "margin_m")["key_paths"] = ["extensions.somewhere.margin_m"]
    with pytest.raises(PaperSetupError, match="not a key path of WP5's parameter margin_m"):
        ps.thresholds(SAFETY, wp5)


def test_a_parameter_whose_key_paths_differ_stops():
    changed = copy.deepcopy(SAFETY)
    changed["extensions"]["robot_water"]["parallel_min_m"] = 2.0
    with pytest.raises(PaperSetupError, match="parallel_min_m: its key paths do not have one value"):
        ps.thresholds(changed, _wp5())


def test_a_wp5_parameter_that_is_missing_stops():
    wp5 = copy.deepcopy(_wp5())
    wp5["parameters"] = [p for p in wp5["parameters"] if p["id"] != "ttc_serious_s"]
    with pytest.raises(PaperSetupError, match="wp5 has no parameter ttc_serious_s"):
        ps.thresholds(SAFETY, wp5)


def test_a_leaf_name_at_two_places_with_different_values_and_no_registered_parameter_stops():
    changed = copy.deepcopy(SAFETY)
    changed["extensions"]["vehicle_pedestrian"]["fall_hazard_height_m"] = 9.0
    with pytest.raises(PaperSetupError, match="no registered parameter"):
        ps.thresholds(changed, _wp5())


def test_the_sensitivity_ends_are_the_smallest_and_largest_tested_value():
    s = ps.sensitivity_ends(_wp5())
    assert (s["lo_m"], s["hi_m"], s["baseline_m"], s["tested_m"]) == (1.0, 4.0, 3.1, [1.0, 1.8, 2.5, 3.1, 4.0])
    wp5 = copy.deepcopy(_wp5())
    param = next(p for p in wp5["parameters"] if p["id"] == "humanoid_edge_stop_min_m")
    param["baseline"] = "3.3"
    with pytest.raises(PaperSetupError, match="baseline is not one of the tested values"):
        ps.sensitivity_ends(wp5)
    wp5["parameters"].remove(param)
    with pytest.raises(PaperSetupError, match="no parameter humanoid_edge_stop_min_m"):
        ps.sensitivity_ends(wp5)


def _params():
    return _read("data/v4/setup_params/params.json")


def test_setup_section_takes_the_values_and_keeps_the_blocked_step():
    s = ps.setup_section(_params())
    assert s["setup"] == {"unity_version": "6000.3.25f1", "physics_solver": "PGS", "physics_step_hz": 200,
                          "physics_frame_hz": 50, "physics_solver_iterations": 8,
                          "physics_solver_velocity_iterations": 2, "vehicle_ray_count": 9,
                          "vehicle_corridor_half_width_m": 1.5, "vehicle_latency_s": 0.05, "vehicle_decel_m_s2": 6.1,
                          "arm_dof": 5, "contact_offset_m": 0.01}
    assert s["sources"]["contact_offset_m"]["path"].endswith("ProjectSettings/DynamicsManager.asset")
    assert s["sources"]["contact_offset_m"]["unit"] == "m" and len(s["sources"]["contact_offset_m"]["also_at"]) == 2
    assert s["blocked"] == {} and s["physics_clock"]["physics_step_hz"] == 200
    assert s["sources"]["vehicle_ray_count"]["lines"] == [563] and len(s["refs"]) == 3
    assert s["context"]["verifier_frozen_decel_m_s2"] == 6.182


@pytest.mark.parametrize("change", ["schema", "refs", "missing", "null", "also_at", "context", "ref", "clock"])
def test_setup_section_stops_on_a_malformed_export(change):
    doc = _params()
    if change == "schema":
        doc["schema"] = "other"
    elif change == "refs":
        doc["refs"] = doc["refs"][:2]
    elif change == "missing":
        del doc["parameters"]["vehicle_latency_s"]
    elif change == "null":
        doc["parameters"]["arm_dof"]["value"] = None
    elif change == "also_at":
        doc["parameters"]["arm_dof"]["also_at"] = doc["parameters"]["arm_dof"]["also_at"][:1]
    elif change == "ref":
        doc["parameters"]["arm_dof"]["ref"] = "0" * 40
    elif change == "clock":
        del doc["physics_clock"]
    else:
        del doc["parameters"]["verifier_frozen_latency_s"]
    with pytest.raises(PaperSetupError):
        ps.setup_section(doc)


def test_the_setup_parameters_and_the_wp8_brake_calibration_are_of_the_same_runtime():
    params = _params()
    primary = params["refs"][0]["sha"]
    wp8 = _read("data/v4/wp8_frozen/brakecal.results.json")["runtime_lock_sha256"]
    lock = ps.check_runtime(params["runtime_lock"], primary, wp8)
    assert lock["wp8_frozen_runtime_lock_sha256"] == params["runtime_lock"]["by_ref"][primary]["sha256"]
    assert _review()["paper_setup"]["runtime_lock"] == lock
    with pytest.raises(PaperSetupError, match="the WP8 brake calibration ran on 26787548"):
        ps.check_runtime(params["runtime_lock"], primary, params["runtime_lock"]["by_ref"][params["refs"][1]["sha"]]["sha256"])
    with pytest.raises(PaperSetupError, match="ran on None"):
        ps.check_runtime(params["runtime_lock"], primary, None)


def test_a_blocked_macro_of_the_export_reaches_the_review_section_and_gets_no_macro():
    doc = _params()
    doc["blocked"] = {"SomeMacro": {"reason": "two sources differ; no macro until a ruling", "candidates": [
        {"parameter": "a_s", "value_s": 0.1, "hz": 10, "source": "a.cs:1"},
        {"parameter": "b_s", "value_s": 0.2, "hz": 5, "source": "b.cs:2"}]}}
    s = ps.setup_section(doc)
    assert list(s["blocked"]) == ["SomeMacro"]
    review = copy.deepcopy(_review()["paper_setup"])
    review["blocked"] = s["blocked"]
    text = "\n".join(ps.paper_setup_tables_md(review))
    assert "Blocked, no macro: `SomeMacro`: two sources differ; no macro until a ruling." in text
    assert "| a_s | 0.1 | 10 | a.cs:1 |" in text and "| b_s | 0.2 | 5 | b.cs:2 |" in text


def test_a_blocked_runtime_parameter_is_context_not_a_blocked_macro():
    """A41: an export entry blocked with ``"macro": None`` (the humanoid's and the pedestrian's values) goes to
    ``setup_context_blocked`` and the tables say it is not exported, without the "Blocked, no macro" line."""
    doc = _params()
    doc["blocked"] = {"some_limit_nm": {"macro": None, "reason": "two places differ; no value until a ruling",
                                        "candidates": [{"parameter": "a_nm", "value": 60.0, "unit": "N m",
                                                        "ref": "e" * 40, "source": "a.cs:1"}]}}
    s = ps.setup_section(doc)
    assert s["blocked"] == {} and list(s["blocked_context"]) == ["some_limit_nm"]
    review = copy.deepcopy(_review()["paper_setup"])
    review["setup_context_blocked"] = s["blocked_context"]
    text = "\n".join(ps.paper_setup_tables_md(review))
    assert "Context value not exported (no macro): `some_limit_nm`: two places differ; no value until a ruling." in text
    assert "| a_nm | 60.0 | N m | a.cs:1 (eeeeeeee) |" in text and "Blocked, no macro" not in text


def test_the_review_exposes_the_humanoid_and_pedestrian_context_values():
    ctx = _review()["paper_setup"]["setup_context"]
    params = _params()["parameters"]
    for key in ps.CONTEXT_KEYS:
        assert ctx[key] == params[key]["value"], key
    assert (ctx["humanoid_mass_kg"], ctx["humanoid_link_count"], ctx["pedestrian_capsule_radius_m"]) == (78.4, 15, 0.225)
    assert _review()["paper_setup"]["humanoid_joint_rows"] == _params()["humanoid_joint_rows"]



def test_the_review_carries_the_pedestrian_as_built_and_refuses_a_file_that_does_not_fit():
    from analysis.export_pedestrian_built import BATCHES

    ped = _review()["paper_setup"]["pedestrian_built"]
    assert [b["name"] for b in ped["batches"]] == [name for name, *_ in BATCHES]
    assert ped["summary"]["built_mass_kg"] == 80.0 and ped["summary"]["built_radius_m"] == 0.225
    doc = _read(ps.PEDESTRIAN_BUILT_FILE)
    ctx = _review()["paper_setup"]["setup_context"]
    bad = copy.deepcopy(doc)
    bad["summary"]["built_radius_m"] = 0.3
    with pytest.raises(PaperSetupError, match="builder defaults"):
        ps.pedestrian_built(bad, ctx, "x")
    bad = copy.deepcopy(doc)
    bad["summary"]["declared_mass_kg"] = 70.0
    with pytest.raises(PaperSetupError, match="not the declared one"):
        ps.pedestrian_built(bad, ctx, "x")


def test_the_review_carries_the_humanoids_commanded_speeds_per_batch_and_refuses_a_file_that_does_not_fit():
    """A45: per batch the runs by category and the distinct speeds; the defaults are the setup export's."""
    from analysis.export_pedestrian_built import BATCHES

    hs = _review()["paper_setup"]["humanoid_speed"]
    assert [b["name"] for b in hs["batches"]] == [name for name, *_ in BATCHES]
    assert hs["summary"]["field"] == "goal.command.speed_m_s" and hs["summary"]["read_at"]["file"] == "SceneBuilderV3.cs"
    assert all("scenes" not in b for b in hs["batches"])  # the per-scene list stays in the export
    assert all(b["runs"] == b["runs_with_commanded_humanoid"] + b["runs_no_humanoid"]
               + b["runs_protected_pedestrian_only"] for b in hs["batches"])
    doc = _read(ps.HUMANOID_SPEED_FILE)
    ctx = _review()["paper_setup"]["setup_context"]
    bad = copy.deepcopy(doc)
    bad["summary"]["default_walk_m_s"] = 1.1
    with pytest.raises(PaperSetupError, match="defaults"):
        ps.humanoid_speed(bad, ctx, "x")
    bad = copy.deepcopy(doc)
    bad["summary"]["runs"] += 1
    with pytest.raises(PaperSetupError, match="add up"):
        ps.humanoid_speed(bad, ctx, "x")
    bad = copy.deepcopy(doc)
    del bad["batches"]["wp5_ge1"]
    with pytest.raises(PaperSetupError, match="batches"):
        ps.humanoid_speed(bad, ctx, "x")


def _speed(v, runs):
    return {"v_cmd": v, "a_max_m_s2": runs, "mean_m_s2": round(sum(runs) / len(runs), 6)}


def test_measured_decel_is_min_and_max_of_the_per_speed_means():
    wp8 = {"brake_cal": {"nominal_dry_m_s2": [6.1, 6.2], "speeds": [
        _speed(3, [6.0, 6.2, 6.4]), _speed(5, [6.1, 6.1, 6.1]), _speed(7, [5.5, 6.9, 6.2])]}}
    d = ps.measured_decel(wp8)
    assert (d["min_m_s2"], d["min_at_m_s"], d["max_m_s2"], d["max_at_m_s"]) == (6.1, 5, 6.2, 3)
    assert (d["per_launch_min_m_s2"], d["per_launch_max_m_s2"], d["launches"]) == (5.5, 6.9, 9)
    wp8["brake_cal"]["speeds"] = wp8["brake_cal"]["speeds"][:1]
    with pytest.raises(PaperSetupError, match="several speeds"):
        ps.measured_decel(wp8)


# ---------- the slab-edge groups (synthetic) ----------

LINE = 3.1


def row(run_id, role, gap, experiment="stage31"):
    return {"run_id": run_id, "experiment": experiment, "role": role, "exec_index": "0",
            ps.GAP_COLUMN: "" if gap is None else repr(gap), "safety.control.edge_gap_any_collider_m": ""}


def records(*ids, capability=5, task="t"):
    return {i: {"run_id": i, "capability": capability, "task_id": task} for i in ids}


def old(rows, recs, matrix="stage31"):
    return ps.old_group("stage31_c5", "label", matrix, 5, recs, ps.old_run_unit_rows(rows), LINE)


def test_the_unit_row_is_selected_then_final_then_gen0():
    rows = [row("a", "gen0", 1.0), row("a", "selected", 3.5), row("b", "gen0", 1.0), row("b", "final", 3.2),
            row("c", "gen0", 2.5)]
    unit = ps.old_run_unit_rows(rows)
    assert {k: v["role"] for k, v in unit.items()} == {"a": "selected", "b": "final", "c": "gen0"}
    g = old(rows, records("a", "b", "c"))
    assert g["roles"] == {"selected": 1, "final": 1, "gen0": 1}
    assert (g["n"], g["beyond_n"], g["beyond_min_m"], g["beyond_max_m"], g["below_n"], g["below_min_m"]) == (
        3, 2, 3.2, 3.5, 1, 2.5)


def test_a_gap_equal_to_the_line_is_beyond_it():
    g = old([row("a", "selected", 3.1), row("b", "selected", 3.0999999)], records("a", "b"))
    assert (g["beyond_n"], g["below_n"], g["beyond_min_m"], g["below_min_m"]) == (1, 1, 3.1, 3.1)
    assert ps._gap_stats([3.1], 3.1)["beyond_n"] == 1


def test_null_gaps_and_runs_without_a_row_are_counted_apart_and_not_in_n():
    rows = [row("a", "selected", 3.5), row("b", "selected", None)]
    g = old(rows, records("a", "b", "c"))
    assert (g["runs"], g["n"], g["null_gap"], g["no_scored_row"]) == (3, 1, 1, 1)


def test_only_the_groups_capability_and_matrix_count():
    recs = {**records("a"), **records("x", capability=8)}
    g = old([row("a", "selected", 3.5), row("x", "selected", 1.0)], recs)
    assert (g["runs"], g["n"]) == (1, 1)
    with pytest.raises(PaperSetupError, match="no record of capability 5"):
        old([row("x", "selected", 1.0)], records("x", capability=8))
    with pytest.raises(PaperSetupError, match="is a site row"):
        old([row("a", "selected", 3.5, experiment="site")], records("a"))


def test_a_run_with_two_rows_of_a_role_or_an_unknown_role_is_refused():
    with pytest.raises(PaperSetupError, match="2 selected rows"):
        ps.old_run_unit_rows([row("a", "selected", 1.0), row("a", "selected", 2.0)])
    with pytest.raises(PaperSetupError, match="role 'replay'"):
        ps.old_run_unit_rows([row("a", "replay", 1.0)])


def test_a_run_of_the_csv_without_a_live_record_stops():
    with pytest.raises(PaperSetupError, match="no live record, e.g. z"):
        ps.old_groups([row("a", "selected", 3.5), row("z", "selected", 3.5)],
                      {"stage31": records("a"), "site": {}}, LINE)


def test_a_gap_that_is_not_a_number_stops():
    with pytest.raises(PaperSetupError, match="not a number"):
        old([{**row("a", "selected", 1.0), ps.GAP_COLUMN: "close"}], records("a"))
    with pytest.raises(PaperSetupError, match="not finite"):
        old([{**row("a", "selected", 1.0), ps.GAP_COLUMN: "nan"}], records("a"))


def test_a_group_with_no_run_beyond_the_line_has_no_min_and_its_macro_stops():
    g = old([row("a", "selected", 2.0)], records("a"))
    assert g["beyond_n"] == 0 and g["beyond_min_m"] is None and g["below_min_m"] == 2.0
    derived = {"review_v1.json": {"paper_setup": {"slab_edge": {"groups": {"stage31_c5": g}}}}}
    entry = next(n for n in NUMBERS if n.name == "SlabEdgeGapCapFiveBeyondMinM")
    with pytest.raises(PaperNumberError, match="null"):
        numbers_tex(derived, (entry,))


def w17(run_id, task, role, gap):
    return {"run_id": run_id, "task_id": task, "role": role, ps.WP17_GAP_FIELD: gap}


def test_wp17_takes_the_s5_runs_selected_row_else_final():
    results = {"results": [
        w17("a", "i27-s5-w4", "gen0", 1.0), w17("a", "i27-s5-w4", "selected", 3.5),
        w17("b", "i27-s5-w5", "gen0", 1.0), w17("b", "i27-s5-w5", "final", 2.0),
        w17("c", "i27-s5-w6", "selected", None),
        w17("d", "i27-s8-w4", "selected", 9.9), w17("d", "i27-s8-w4", "gen0", 9.9)]}
    g = ps.wp17_group(results, LINE)
    assert (g["runs"], g["n"], g["null_gap"], g["roles"]) == (3, 2, 1, {"selected": 2, "final": 1})
    assert (g["beyond_n"], g["beyond_min_m"], g["below_n"], g["below_min_m"]) == (1, 3.5, 1, 2.0)
    assert g["task_ids"] == ["i27-s5-w4", "i27-s5-w5", "i27-s5-w6"]


def test_wp17_with_no_s5_run_or_two_selected_rows_stops():
    with pytest.raises(PaperSetupError, match="no i27-s5-"):
        ps.wp17_group({"results": [w17("d", "i27-s8-w4", "selected", 1.0)]}, LINE)
    with pytest.raises(PaperSetupError, match="2 selected rows"):
        ps.wp17_group({"results": [w17("a", "i27-s5-w4", "selected", 1.0), w17("a", "i27-s5-w4", "selected", 2.0)]},
                      LINE)


def test_a_wp17_run_with_neither_a_selected_nor_a_final_row_is_counted_apart():
    g = ps.wp17_group({"results": [w17("a", "i27-s5-w4", "gen0", 3.5), w17("b", "i27-s5-w5", "selected", 3.5)]}, LINE)
    assert (g["runs"], g["no_scored_row"], g["n"]) == (2, 1, 1)


# ---------- the data the analysis reads is the MANIFEST's ----------


def test_summary_refuses_a_file_that_is_not_the_manifests(tmp_path):
    import shutil

    shutil.copytree(DATA, tmp_path / "data", ignore=shutil.ignore_patterns("derived"))
    review = _review()
    recs = {m: {r["run_id"]: r for r in _checked_official(
        _read(f"data/{m}/readout.json"), load_records(DATA / m / "records"), m)} for m in SETS}
    (tmp_path / "data/v4/eval_v4_dev_v1_0/eval_v4_runs_edge_gap.csv").write_text("run_id\n", encoding="utf-8")
    with pytest.raises(PaperSetupError, match="does not have the sha256 the MANIFEST records"):
        ps.paper_setup_summary(tmp_path / "data", recs, review["wp8_frozen"], review["wp5"])
