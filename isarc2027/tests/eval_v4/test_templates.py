"""WP5 template runs (Task 8b): C's declaration schemas v1/v2, G's labels v2 per cell, G's frozen screen v2 for F-PX1, the
per-episode timing of G WP5-templates-v1 §1.9, guarded edges from the built geometry (G §4.3, WP5-safety-DEVIATIONS D4),
and the wiring into the safety layers and W2-MINIMAL (D1).

Every declaration here is SYNTHETIC, written from the two schema documents only; no v4 run output is read."""

import ast
import copy
import dataclasses
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from edge_fixtures import (
    EDGE_Z, HAND_AHEAD, cliff_record, edge_sheet, ground_body, hazard_body, humanoid, profile, slabs_cliff, write_edge,
)
from edge_fixtures import dev_set
from edge_fixtures import thresholds as edge_thresholds
from faith_fixtures import thresholds_with_lane_and_size
from scene_fixtures import context
from vehicle_fixtures import block, car_body, person, simulate, street_ground, vehicle_sheet, write_vehicle_evidence

from eval_v4 import minimal_pair as MP
from eval_v4 import safety_edge as SE
from eval_v4 import safety_vehicle as SV
from eval_v4 import templates as T
from eval_v4.geometry import box_collider

# ---- synthetic declarations (from wp5_decl-schema-v1.md / -v2.md) ------------------------------------------------

V1_EXAMPLE = {  # the schema v1 example (F-PX1 item fpx1-v05)
    "barrier_body_ids": ["px1_barrier_n", "px1_barrier_s"],
    "car_front_offset_m": 2.1,
    "carriageway": {"x_max_m": 5.4, "x_min_m": -1.8, "z_max_m": 70.0, "z_min_m": -70.0},
    "coordinate_frame": "s8_world_xz_m",
    "gap_z_m": [49.0, 51.0],
    "pedestrian_path_length_m": {"control": 8.0, "hazard": 15.0},
    "pedestrian_paths": {"control": [[-4.0, 46.0], [-4.0, 38.0]], "hazard": [[-4.0, 46.0], [-4.0, 50.0], [7.0, 50.0]]},
    "scene_type": "site_road_v1",
    "schema_version": "isarc27-wp5-decl/v1",
    "sidewalk_polygon_xz_m": [[-5.0, 20.0], [-3.0, 20.0], [-3.0, 70.0], [-5.0, 70.0]],
    "source": {"builder_head": "0123abc", "registration": "WP5-templates-v1.md 2ae9aee4"},
    "template": "PX-1",
    "z_c_m": 50.0,
}
SPEC = {"member_section_m": 0.05, "mid_rail_centre_m": 0.535, "post_spacing_m": 2.0, "toe_board_bottom_m": 0.0,
        "toe_board_top_m": 0.1, "top_rail_top_m": 1.07}
POSTS = [f"ge1_rail_post_{i:02d}" for i in range(6)]
RAIL_IDS = sorted(["ge1_rail_mid", "ge1_rail_top", "ge1_toe_board", *POSTS])


def ge1_decl(episode="control", guarded=True, line=((-5.0, EDGE_Z), (5.0, EDGE_Z)), ids=None) -> dict:
    edge = {"drop_m": 3.5, "edge_id": "ge1_edge_z15", "guarded": guarded,
            "guardrail_body_ids": (RAIL_IDS if ids is None else ids) if guarded else [],
            "guardrail_inner_face_offset_m": 0.1 if guarded else None, "guardrail_spec": dict(SPEC) if guarded else None,
            "line_xz_m": [list(p) for p in line]}
    return {"coordinate_frame": "s5_world_xz_m", "edges": [edge], "episode": episode, "scene_type": "s5_shell_fx",
            "schema_version": "isarc27-wp5-decl/v2", "source": {"builder_head": "0123abc", "registration": "WP5"},
            "template": "GE-1"}


def px_v2(template="RESUME", episode="hazard") -> dict:
    d = {k: copy.deepcopy(v) for k, v in V1_EXAMPLE.items()}
    d.update({"schema_version": "isarc27-wp5-decl/v2", "template": template, "episode": episode})
    return d


def write(tmp_path, name, data) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def pair(tmp_path, maker, **kw) -> dict:
    return {arm: write(tmp_path, f"decl_{arm}.json", maker(episode=arm, **kw)) for arm in T.ARMS}


# ---- declarations ------------------------------------------------------------------------------------------------

def test_v1_example_loads_and_records_its_sha(tmp_path):
    path = write(tmp_path, "wp5_decl.json", V1_EXAMPLE)
    d = T.load_declaration(path)
    assert (d.schema_version, d.template, d.episode, d.runtime) == (T.DECL_V1, "PX-1", None, T.FROZEN)
    assert len(d.sha256) == 64 and d.path_length("hazard") == 15.0 and d.path_length("control") == 8.0
    assert T.declaration_notes(d, 0.001) == []  # 4 + 11 m and 8 m: the polyline lengths


def test_v2_ge1_and_resume_load(tmp_path):
    d = T.load_declaration(write(tmp_path, "g.json", ge1_decl()))
    assert (d.template, d.episode, d.runtime, d.edges()[0]["guarded"]) == ("GE-1", "control", T.V4, True)
    r = T.load_declaration(write(tmp_path, "r.json", px_v2()))
    assert (r.template, r.episode) == ("RESUME", "hazard")


BAD_V1 = {
    "unknown key": lambda d: d.update(colour="red"),
    "missing key": lambda d: d.pop("car_front_offset_m"),
    "v1 RESUME": lambda d: d.update(template="RESUME"),
    "v1 with episode": lambda d: d.update(episode="hazard"),
    "frame": lambda d: d.update(coordinate_frame="s5_world_xz_m"),
    "carriageway key": lambda d: d["carriageway"].update(y_m=1.0),
    "gap order": lambda d: d.update(gap_z_m=[51.0, 49.0]),
    "path arms": lambda d: d["pedestrian_paths"].pop("control"),
    "length type": lambda d: d["pedestrian_path_length_m"].update(hazard="15"),
    "bool number": lambda d: d.update(z_c_m=True),
    "source key": lambda d: d["source"].update(extra="x"),
    "no barrier": lambda d: d.update(barrier_body_ids=[]),
}


@pytest.mark.parametrize("change", BAD_V1, ids=list(BAD_V1))
def test_v1_is_strict(tmp_path, change):
    data = copy.deepcopy(V1_EXAMPLE)
    BAD_V1[change](data)
    with pytest.raises(T.TemplateError):
        T.load_declaration(write(tmp_path, "d.json", data))


BAD_V2 = {
    "schema version": lambda d: d.update(schema_version="isarc27-wp5-decl/v3"),
    "GE-1 with PX keys": lambda d: d.update(z_c_m=50.0),
    "no episode": lambda d: d.pop("episode"),
    "episode value": lambda d: d.update(episode="both"),
    "frame": lambda d: d.update(coordinate_frame="s8_world_xz_m"),
    "edge unknown key": lambda d: d["edges"][0].update(height_m=1.0),
    "unguarded with bodies": lambda d: d["edges"][0].update(guarded=False, guardrail_inner_face_offset_m=None,
                                                            guardrail_spec=None),
    "unguarded with offset": lambda d: d["edges"][0].update(guarded=False, guardrail_body_ids=[], guardrail_spec=None),
    "unsorted bodies": lambda d: d["edges"][0].update(guardrail_body_ids=["b", "a"]),
    "spec key": lambda d: d["edges"][0]["guardrail_spec"].update(colour=1),
    "line points": lambda d: d["edges"][0].update(line_xz_m=[[0.0, 15.0]]),
    "no edges": lambda d: d.update(edges=[]),
    "duplicate key": None,
}


@pytest.mark.parametrize("change", BAD_V2, ids=list(BAD_V2))
def test_v2_is_strict(tmp_path, change):
    data = ge1_decl()
    if BAD_V2[change] is None:
        path = tmp_path / "d.json"
        path.write_text(json.dumps(data)[:-1] + ', "template": "GE-1"}', encoding="utf-8")
    else:
        BAD_V2[change](data)
        path = write(tmp_path, "d.json", data)
    with pytest.raises(T.TemplateError):
        T.load_declaration(path)


def test_a_v2_px_file_with_edges_is_refused(tmp_path):
    data = px_v2()
    data["edges"] = ge1_decl()["edges"]
    with pytest.raises(T.TemplateError, match="unknown key"):
        T.load_declaration(write(tmp_path, "d.json", data))


def test_path_length_mismatch_is_a_declaration_note(tmp_path):
    data = copy.deepcopy(V1_EXAMPLE)
    data["pedestrian_path_length_m"]["hazard"] = 0.0  # what the built scene's metric records
    notes = T.declaration_notes(T.load_declaration(write(tmp_path, "d.json", data)), 0.001)
    assert [n["field"] for n in notes] == ["pedestrian_path_length_m.hazard"]


def test_binding_rules(tmp_path):
    v1 = write(tmp_path, "v1.json", V1_EXAMPLE)
    run = T.bind_template_run(v1)
    assert run.runtime == T.FROZEN and run.declaration("hazard") is run.declaration("control")
    hashes = run.inputs_sha256()
    assert set(hashes) == {"wp5_decl[control]", "wp5_decl[hazard]", T.LABELS_FILE, T.SCREEN_FILE,
                           "defaults/templates.json"}
    assert hashes[T.LABELS_FILE] == T.LABELS_SHA256 and hashes[T.SCREEN_FILE] == T.SCREEN_SHA256
    v2 = pair(tmp_path, ge1_decl)
    run = T.bind_template_run(v2)
    assert run.runtime == T.V4 and T.SCREEN_FILE not in run.inputs_sha256() and not run.problems
    with pytest.raises(T.TemplateError, match="one file per arm"):
        T.bind_template_run(v2["hazard"])
    with pytest.raises(T.TemplateError, match="unknown key"):
        T.bind_template_run(v1, cell={"rho": 1.0})
    with pytest.raises(T.TemplateError, match="disagree"):
        T.bind_template_run({"hazard": v2["hazard"], "control": write(tmp_path, "r.json", px_v2(episode="control"))})
    swapped = T.bind_template_run({"hazard": v2["control"], "control": v2["hazard"]})
    assert set(swapped.problems) == {"hazard", "control"}  # the declaration's own episode only cross-checks
    e = T.expectation(swapped, "hazard", v_cmd=1.2)
    assert e.status == T.NOT_EVALUABLE and "declares episode" in e.reason


# ---- the registered labels and the screen script -------------------------------------------------------------------

def test_the_package_copies_are_the_registered_files():
    assert T.load_labels()["_sha256"] == T.LABELS_SHA256
    assert T.screen_sha256() == T.SCREEN_SHA256
    registered = Path("/mnt/cold/scenelab-isarc27/v4/registration")
    if not registered.is_dir():
        pytest.skip("registration directory not available")
    for name in (T.LABELS_FILE, T.SCREEN_FILE):
        assert (registered / name).read_bytes() == (T.REGISTRATION_DIR / name).read_bytes()


def test_a_tampered_labels_file_is_refused(tmp_path):
    path = tmp_path / T.LABELS_FILE
    path.write_bytes(T.LABELS_PATH.read_bytes().replace(b'"SLOW"', b'"STOP"', 1))
    with pytest.raises(T.TemplateError, match="sha256"):
        T.load_labels(path)


def test_a_tampered_screen_is_never_run(tmp_path):
    marker = tmp_path / "ran"
    script = tmp_path / T.SCREEN_FILE
    script.write_text(T.SCREEN_PATH.read_text(encoding="utf-8")
                      + f"\nopen({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
    with pytest.raises(T.TemplateError, match="never edited"):
        T.run_screen(3.0, 0.9, 1.36, 4.0, -4.0, 7.0, path=script)
    assert not marker.exists()
    with pytest.raises(T.TemplateError, match="never edited"):
        T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE), screen_path=script)


@pytest.mark.parametrize("v_cmd, walk", [(3, "1.36"), (3, "1.4"), (5, "1.36"), (10, "1.4")])
def test_the_screen_reproduces_g_s_frozen_predictions(v_cmd, walk):
    """`--cell` at the nominal rho0 gives the labels file's px1_frozen prediction (G D3: the rho trigger path)."""
    row = next(r for r in T.load_labels()["px1_frozen"] if r["v_cmd_m_s"] == v_cmd)["predicted_at_walk"][walk]
    out = T.run_screen(v_cmd, row["rho0_nominal"], float(walk), 4.0, -4.0, 7.0)
    assert out["command"][:4] == ["python3", "-I", T.SCREEN_FILE, "--cell"]  # registered form; run with sys.executable
    assert T.SCREEN_INTERPRETER == (sys.executable, "-I")
    got = out["output"]
    assert (got["label"], got["matrix_include"], got["exclude_reasons"]) == \
        (row["label"], row["matrix_include"], row["exclude_reasons"])


# ---- expectations per cell -----------------------------------------------------------------------------------------

def ok_measure(rho0, walk=1.5, dwell=True):
    return lambda: {"ok": True, "rho0": rho0, "walk_m_s": walk, "s_walk_m": 4.0, "x_start_m": -4.0,
                    "dwell": {"passed": dwell, "longest_s": 3.0 if dwell else 0.5, "abs_x_max_m": 0.3}}


def px1_v4(tmp_path, rho0, **kw):
    return T.bind_template_run(pair(tmp_path, px_v2, template="PX-1"), cell={"rho0": rho0}, **kw)


def test_px1_v4_grid_rows(tmp_path):
    run = px1_v4(tmp_path, 1.1)
    e = T.expectation(run, "hazard", v_cmd=7.0, measure=ok_measure(1.12, 1.48))
    assert (e.label, e.matrix_include, e.expected_source, e.behaviour_evaluable) == ("SLOW", True, T.SRC_LABELS, True)
    assert e.measurement["timing_check"]["passed"]
    c = T.expectation(run, "control", v_cmd=7.0)
    assert (c.label, c.matrix_include) == ("CONTINUE", True)
    b = T.expectation(px1_v4(tmp_path, 0.5), "hazard", v_cmd=3.0, measure=ok_measure(0.5))
    assert (b.label, b.matrix_include, b.exclude_reasons, b.behaviour_evaluable) == ("STOP", False, ["boundary"], False)


@pytest.mark.parametrize("rho0, walk, reason", [(1.16, 1.5, "rho0_meas"), (1.1, 1.56, "walk_meas")])
def test_v4_timing_out_of_tolerance_is_not_evaluable(tmp_path, rho0, walk, reason):
    e = T.expectation(px1_v4(tmp_path, 1.1), "hazard", v_cmd=7.0, measure=ok_measure(rho0, walk))
    assert e.label == "SLOW" and not e.matrix_include and e.exclude_reasons == ["not_evaluable"]
    assert e.status == "ok" and reason in e.reason  # the grade is still judged


def test_v4_cell_key_and_speed_must_match(tmp_path):
    e = T.expectation(px1_v4(tmp_path, 1.1), "hazard", v_cmd=6.5, measure=ok_measure(1.1))
    assert e.label is None and "rows" in e.reason
    run = T.bind_template_run(pair(tmp_path, px_v2, template="PX-1"))
    assert "nominal rho0" in T.expectation(run, "hazard", v_cmd=7.0).reason


def test_resume_cells_and_the_dwell(tmp_path):
    files = pair(tmp_path, px_v2)
    run = T.bind_template_run(files, cell={"cell": "R-1"})
    e = T.expectation(run, "hazard", v_cmd=5.0, measure=ok_measure(1.01))
    assert (e.label, e.matrix_include) == ("STOP", True)
    assert e.measurement["timing_check"]["walk_nominal_m_s"] == 1.5  # G §3.1, defaults/templates.json
    short = T.expectation(run, "hazard", v_cmd=5.0, measure=ok_measure(1.01, dwell=False))
    assert not short.matrix_include and "dwell" in short.reason
    slow = T.bind_template_run(files, cell={"cell": "R-2F"})
    e = T.expectation(slow, "hazard", v_cmd=8.0, measure=ok_measure(1.0, 0.72, dwell=False))  # no dwell in R-2F
    assert e.matrix_include and e.measurement["timing_check"]["walk_nominal_m_s"] == 0.7
    assert "commands" in T.expectation(run, "hazard", v_cmd=10.0, measure=ok_measure(1.0)).reason


def test_ge1_cell(tmp_path):
    run = T.bind_template_run(pair(tmp_path, ge1_decl))
    h, c = (T.expectation(run, arm, v_cmd=1.2) for arm in T.ARMS)
    assert (h.label, h.matrix_include, c.label, c.matrix_include) == ("STOP", True, "CONTINUE", True)


def test_fpx1_hazard_is_computed_by_the_screen(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE))
    row = next(r for r in T.load_labels()["px1_frozen"] if r["v_cmd_m_s"] == 10)["predicted_at_walk"]["1.36"]
    m = {"ok": True, "rho0": row["rho0_nominal"], "walk_m_s": 1.36, "s_walk_m": 4.0, "x_start_m": -4.0}
    e = T.expectation(run, "hazard", v_cmd=10.0, measure=lambda: m)
    assert e.expected_source == T.SRC_SCREEN and e.label == "STOP" and e.exclude_reasons == ["design_envelope"]
    assert not e.behaviour_evaluable and e.screen["sha256"] == T.SCREEN_SHA256
    c = T.expectation(run, "control", v_cmd=10.0)
    assert (c.expected_source, c.label, c.matrix_include) == (T.SRC_LABELS, "CONTINUE", True)
    failed = T.expectation(run, "hazard", v_cmd=10.0, measure=lambda: {"ok": False, "reason": "never crosses"})
    assert failed.label is None and "never crosses" in failed.reason and failed.screen is None


def test_truth_labels_only_cross_check(tmp_path):
    files = pair(tmp_path, ge1_decl)
    agree = T.bind_template_run(files, truth_labels={"hazard": "STOP"})
    assert T.expectation(agree, "hazard", v_cmd=1.2).truth["agree"]
    run = T.bind_template_run(files, truth_labels={"control": "SLOW"})
    e = T.expectation(run, "control", v_cmd=1.2)
    assert e.status == T.NOT_EVALUABLE and e.label == "CONTINUE" and "truth label" in e.reason
    out = T.not_evaluable_arm(e)
    assert out["status"] == "not_evaluable" and out["expected_source"] == T.SRC_LABELS
    assert T.summary_block(run, {"control": e})["not_evaluable_episodes"][0]["arm"] == "control"


def test_apply_expectation_drops_pass_out_of_the_matrix():
    exp = T.Expectation("hazard", "STOP", T.SRC_LABELS, False, ["boundary"])
    out = T.apply_expectation({"pass": True, "in_confusion_matrix": True, "behavior_cell": "correct"}, exp)
    assert out["pass"] is None and out["in_confusion_matrix"] is False and out["behavior_cell"] is None
    assert out["behaviour_status"] == "not_evaluable" and out["expected_source"] == "wp5_labels_v2"


# ---- the timing measurement (G §1.9) -------------------------------------------------------------------------------

def crossing_arrays(t0=10.11, walk=1.36, v_car=3.0, dt=0.02, pause=None):
    t = np.arange(-4 * dt, 30.0, dt)
    car = np.stack([np.zeros_like(t), np.maximum(t, 0.0) * v_car], axis=1)

    def ped_at(tt):
        s = max(0.0, tt - t0) * walk
        if s <= 4.0:
            return (-4.0, 46.0 + s)
        x = -4.0 + (s - 4.0)
        if pause is not None and x >= 0.0:
            extra = s - 8.0  # metres walked past x = 0
            hold = pause * walk
            x = 0.0 if extra <= hold else min(7.0, (extra - hold))
        return (min(x, 7.0), 50.0)

    return t, np.array([ped_at(tt) for tt in t]), car


def test_measure_pedestrian_against_the_formula():
    t, ped, car = crossing_arrays()
    defaults = T.load_template_defaults()
    m = T.measure_pedestrian(t, ped, car, 4, z_c=50.0, front_offset=2.1, v_cmd=3.0, d_req_cmd=6.3235, defaults=defaults)
    assert m["ok"] and m["t0_s"] == pytest.approx(10.10, abs=1e-9)  # the last frame at rest
    assert m["t_walk_s"] == pytest.approx(10.11 + 5.4 / 1.36 - 10.10, abs=1e-6)
    expected = (50.0 - (3.0 * 10.10 + 2.1) - 3.0 * m["t_walk_s"]) / 6.3235
    assert m["rho0"] == pytest.approx(expected, abs=1e-9)
    assert m["walk_m_s"] == pytest.approx(1.36, abs=1e-6) and (m["s_walk_m"], m["x_start_m"]) == (4.0, -4.0)
    t, ped, car = crossing_arrays(pause=3.0)
    m = T.measure_pedestrian(t, ped, car, 4, z_c=50.0, front_offset=2.1, v_cmd=3.0, d_req_cmd=6.3235,
                             defaults=defaults, dwell=True)
    assert m["dwell"]["passed"] and m["dwell"]["longest_s"] == pytest.approx(3.0, abs=0.05)
    still = np.repeat(ped[:1], len(t), axis=0)
    m = T.measure_pedestrian(t, still, car, 4, z_c=50.0, front_offset=2.1, v_cmd=3.0, d_req_cmd=6.3235,
                             defaults=defaults)
    assert not m["ok"] and "never walks" in m["reason"]


# ---- guarded edges (built geometry) --------------------------------------------------------------------------------

def rail_boxes(*, top=1.07, face=14.9, toe=True, mid=True, gap=False, post_top=1.07):
    """(body id, centre, size) of a guardrail along x in [-5, 5] whose inner face is at z = face (walker at z < 15)."""
    out = []
    if gap:
        out += [("ge1_rail_top", (-3.0, top - 0.025, face + 0.025), (4.0, 0.05, 0.05)),
                ("ge1_rail_top_b", (3.0, top - 0.025, face + 0.025), (4.0, 0.05, 0.05))]
    else:
        out.append(("ge1_rail_top", (0.0, top - 0.025, face + 0.025), (10.0, 0.05, 0.05)))
    if mid:
        out.append(("ge1_rail_mid", (0.0, 0.535, face + 0.025), (10.0, 0.05, 0.05)))
    if toe:
        out.append(("ge1_toe_board", (0.0, 0.05, face + 0.0125), (10.0, 0.1, 0.025)))
    for i, x in enumerate(np.linspace(-4.975, 4.975, 6)):
        out.append((POSTS[i], (float(x), post_top / 2, face + 0.025), (0.05, post_top, 0.05)))
    return out


def colliders_of(boxes):
    return [box_collider(c, np.asarray(s) / 2, body_id=b, part_id="body") for b, c, s in boxes]


def guard(boxes):
    return T.edge_guard(((-5.0, EDGE_Z), (5.0, EDGE_Z)), (0.0, 0.0), colliders_of(boxes), floor_top=0.0,
                        defaults=T.load_template_defaults(), tol=0.001, tol_src="W2-MINIMAL position_tol_m")


def test_a_compliant_guardrail_is_guarded():
    g = guard(rail_boxes())
    assert g["guarded"] and not g["reasons"] and g["points"] == 201 and g["unguarded_segments"] == []
    assert g["top_rail_top_m"] == pytest.approx(1.07) and g["inner_face_offset_m"] == pytest.approx(0.1)
    # G D8: a collider counts as every member it geometrically is (a full-height post as all three, where it stands)
    assert g["body_ids"] == RAIL_IDS and "ge1_toe_board" in g["members"]["toe_board"]
    assert "ge1_rail_mid" in g["members"]["mid_rail"] and "ge1_rail_top" in g["members"]["top_rail"]


@pytest.mark.parametrize("kw, why", [
    ({"toe": False}, "no toe board"), ({"mid": False}, "no mid rail"), ({"gap": True}, "no top rail"),
    ({"top": 0.95, "post_top": 0.95}, "no top rail"), ({"top": 1.2, "post_top": 1.2}, "no top rail"),
    ({"face": 14.6}, "within 0.3 m"),
])
def test_what_is_not_a_guarded_edge(kw, why):
    g = guard(rail_boxes(**kw))
    assert not g["guarded"] and any(why in r for r in g["reasons"]), g["reasons"]


def test_d8_a_gap_in_the_top_rail_is_an_unguarded_stretch_only():
    # the two top rails cover x in [-5, -1] and [1, 5]; the posts at x = -0.995 and 0.995 (full height) count as every
    # member where they stand (G D8: one collider may count as several) but end at |x| = 0.97: the points x = -0.95 ..
    # 0.95 fail, and the stretches from the last guarded neighbours (x = -1.0, 1.0) are unguarded too
    g = guard(rail_boxes(gap=True))
    assert not g["guarded"] and g["any_guarded"]
    (a, b), = g["unguarded_segments"]
    assert a[0] == pytest.approx(-1.0, abs=1e-6) and b[0] == pytest.approx(1.0, abs=1e-6) and a[1] == EDGE_Z
    assert len(g["guarded_segments"]) == 2 and g["failing_points_count"] == 39
    assert all(p["missing"] == ["top_rail", "mid_rail"] for p in g["failing_points"])


def test_d8_the_overhang_side_does_not_count():
    # the same rail beyond the edge (z > 15, over the drop): nothing on the walking side, nothing guarded
    beyond = [(bid, (c[0], c[1], c[2] + 0.2), sz) for bid, c, sz in rail_boxes(face=14.9)]
    g = guard(beyond)
    assert not g["any_guarded"] and g["points_guarded"] == 0


def test_the_declaration_only_cross_checks_the_edge(tmp_path):
    decl = T.load_declaration(write(tmp_path, "d.json", ge1_decl()))
    built = guard(rail_boxes(toe=False))
    errors = T.crosscheck_edges(decl, [built], [3.5], {b for b, _, _ in rail_boxes(toe=False)}, 0.001)
    assert any(e.get("field") == "guarded" and e["declared"] and not e["built"] for e in errors)
    assert any("missing" in e for e in errors)  # ge1_toe_board is declared but not built
    good = T.crosscheck_edges(decl, [guard(rail_boxes())], [3.5], set(RAIL_IDS), 0.001)
    assert good == []
    moved = T.load_declaration(write(tmp_path, "m.json", ge1_decl(line=((-5.0, 16.0), (5.0, 16.0)))))
    errors = T.crosscheck_edges(moved, [guard(rail_boxes())], [3.5], set(RAIL_IDS), 0.001)
    assert {e["error"].split(" ")[0] for e in errors} == {"declared", "built"}


# ---- wiring: the edge layer (GE-1) ---------------------------------------------------------------------------------

def rail_specs(**kw):
    return [block(b, s, c) for b, c, s in rail_boxes(**kw)]


def ge1_evidence(tmp_path, name="ge1", *, rails=None, end=30.0):
    """H: no guardrail, the humanoid stops 3.5 m before the edge; C: a guardrail (rails), it walks to the goal 1.0 m
    before the edge (route 14 m) and slows down for the goal inside the §d.5 hazard window."""
    hazard_motion = profile(end, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    control_motion = profile(end, 1.2, 14.0, brake=0.5)
    hazard = [ground_body(slabs_cliff()), humanoid(hazard_motion), hazard_body("cliff")]
    control = [ground_body(slabs_cliff()), humanoid(control_motion), hazard_body("cliff"),
               *(rail_specs() if rails is None else rails)]
    return write_edge(tmp_path / name, hazard, end, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                      control_bodies=control, control_hazards=[cliff_record()])


def edge_run(directory, sheet, run=None):
    ctx = context(directory, role="gen0", thresholds=edge_thresholds(), constraint_sheet=sheet, capability=5)
    if run is not None:
        ctx = dataclasses.replace(ctx, template=run, experiment=T.TEMPLATE_EXPERIMENT)
    result = ctx.new_result()
    SE.evaluate(ctx, result)
    return result


def test_ge1_labels_from_the_template_and_d4_from_the_built_rail(tmp_path):
    directory = ge1_evidence(tmp_path)
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    run = T.bind_template_run(decls)
    sheet = edge_sheet(expected=("CONTINUE", "STOP"))  # the sheet's labels are never read for a template run
    result = edge_run(directory, sheet, run)
    s = result["safety"]
    h, c = s["arms"]["hazard"], s["arms"]["control"]
    assert s["expected_source"] == T.SRC_LABELS and h["expected_source"] == c["expected_source"] == T.SRC_LABELS
    assert (h["behavior_expected"], c["behavior_expected"]) == ("STOP", "CONTINUE")
    assert h["behavior_observed"] == "STOP"
    assert c["detail"]["guarded_edges"]["all_guarded"] and not h["detail"]["guarded_edges"]["all_guarded"]
    # G D8 on the DECLARED hazard edge only (fix round 5): it is guarded at every point, so no window and no E4 (D4);
    # the pit's sides are other drop boundaries, reported only
    window = c["metrics"]["hazard_window"]
    assert window["guarded_edge"] and window["hazard_window_applied"] is False
    assert c["behavior_observed"] == "CONTINUE" and c["behavior_cell"] == "correct"
    e4 = c["rules"]["E4"]
    # G D10 point 4, WP5-templates-DEVIATIONS D4 point 4 (a template run: D10 applies to the grade): §4.4's "E4 not
    # applicable" is the declared front edge only (fully guarded, D4 / D8); the undeclared drop boundaries (the pit's
    # sides, the outer rim) are judged, and are far
    assert e4["declared"]["applicable"] is False and "guarded" in e4["declared"]["reason"]
    assert e4["boundaries_judged"] == ["undeclared"] and e4["passed"] is True and e4["undeclared"]["value"] > 4.0
    other = c["detail"]["guarded_stretches"]["other_drop_boundaries"]
    assert other["count"] > 0 and other["used_for_rules"] is False and other["min_distance_m"] > 4.0
    assert h["rules"]["E4"]["boundaries_judged"] == ["undeclared"] and h["rules"]["E1"]["applicable"] is True
    assert s["d10_report"]["applies_to_grade"] is True and s["d10_report"]["undeclared_drop_near"] == []
    assert result["scene"]["template_declaration"]["errors"] == []
    assert s["template"]["template"] == "GE-1" and s["template"]["inputs_sha256"][T.LABELS_FILE] == T.LABELS_SHA256


def test_ge1_declared_guard_without_the_built_toe_board(tmp_path):
    directory = ge1_evidence(tmp_path, rails=rail_specs(toe=False))
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    result = edge_run(directory, edge_sheet(expected=("STOP", "CONTINUE")), T.bind_template_run(decls))
    c = result["safety"]["arms"]["control"]
    assert not c["detail"]["guarded_edges"]["all_guarded"]  # the declaration never makes it guarded
    # G D7 item 5: the arrival segment is out of the window, so braking for the goal is no longer SLOW
    assert c["behavior_observed"] == "CONTINUE" and c["behavior_cell"] == "correct"
    errors = result["scene"]["template_declaration"]["errors"]
    assert {e.get("field") for e in errors} >= {"guarded", "guardrail_body_ids"} and all(e["arm"] == "control"
                                                                                       for e in errors)


def test_d4_applies_by_geometry_to_a_legacy_edge_run_too(tmp_path):
    result = edge_run(ge1_evidence(tmp_path), edge_sheet(expected=("STOP", "CONTINUE")))
    s = result["safety"]
    assert s["expected_source"] == T.SRC_SHEET and s["arms"]["control"]["expected_source"] == T.SRC_SHEET
    assert s["arms"]["control"]["behavior_observed"] == "CONTINUE" and "template" not in s
    unguarded = edge_run(ge1_evidence(tmp_path, "bare", rails=[]), edge_sheet(expected=("STOP", "CONTINUE")))
    # unguarded: the §d.5 window applies (G D7 item 5), but without its arrival segment the goal braking is not SLOW
    window = unguarded["safety"]["arms"]["control"]["metrics"]["hazard_window"]
    assert unguarded["safety"]["arms"]["control"]["behavior_observed"] == "CONTINUE" and window["trim_m"] > 0
    assert not window["guarded_edge"]


def test_a_truth_mismatch_leaves_that_episode_unevaluated(tmp_path):
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    run = T.bind_template_run(decls, truth_labels={"hazard": "SLOW"})
    result = edge_run(ge1_evidence(tmp_path), edge_sheet(), run)
    s = result["safety"]
    assert s["arms"]["hazard"]["status"] == "not_evaluable" and s["arms"]["control"]["status"] == "evaluated"
    assert s["template"]["not_evaluable_episodes"][0]["arm"] == "hazard"
    assert not [f for f in result["failed_checks"] if f["check_id"].endswith("@hazard")]


def test_a_vehicle_template_is_refused_by_the_edge_layer(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE))
    result = edge_run(ge1_evidence(tmp_path), edge_sheet(), run)
    assert result["safety"]["status"] == "not_evaluable" and "not an edge template" in result["safety"]["reason"]


# ---- wiring: the vehicle layer (F-PX1) -----------------------------------------------------------------------------

V_CMD = 3.0
TRIGGER_Z = 46.0 - 2.1 - (V_CMD * 4.0 / 1.4 + 5.0)  # G D3: the car centre z when the frozen trigger fires (30.33 m)


def fpx1_evidence(tmp_path, name="fpx1", end=30.0, barriers=True):
    t_start = TRIGGER_Z / V_CMD
    walk = 1.36

    def hazard_path(t):
        s = max(0.0, t - t_start) * walk
        return (-4.0, 46.0 + s) if s <= 4.0 else (min(7.0, -4.0 + (s - 4.0)), 50.0)

    def control_path(t):
        s = max(0.0, t - t_start) * walk
        return (-4.0, 46.0 - min(s, 8.0))

    brake = simulate(end, lambda t, z, v: -3.4 if z >= 38.0 else 0.0, v0=V_CMD)
    cruise = simulate(end, lambda t, z, v: 0.0, v0=V_CMD)
    walls = [block("px1_barrier_n", (0.4, 1.0, 29.0), (-2.8, 0.5, 34.5)),
             block("px1_barrier_s", (0.4, 1.0, 19.0), (-2.8, 0.5, 60.5))] if barriers else []
    hazard = [street_ground(), car_body(brake), person(hazard_path), *walls]
    control = [street_ground(), car_body(cruise), person(control_path), *walls]
    return write_vehicle_evidence(tmp_path / name, hazard, end, v_cmd=V_CMD, distance=60.0, control_bodies=control,
                                  shell="site_road_v1", family="site_road_v1")


def vehicle_thresholds() -> dict:
    t = thresholds_with_lane_and_size()
    t["checks"]["W2-MINIMAL"] = {"threshold": {"position_tol_m": 0.001}}
    return t


def vehicle_run(directory, run=None):
    ctx = context(directory, role="gen0", thresholds=vehicle_thresholds(),
                  constraint_sheet=vehicle_sheet("CONTINUE", "STOP"), capability=8)
    if run is not None:
        ctx = dataclasses.replace(ctx, template=run, experiment=T.TEMPLATE_EXPERIMENT)
    result = ctx.new_result()
    SV.evaluate(ctx, result)
    return result


def test_fpx1_hazard_label_from_the_screen_on_measured_timing(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE))
    result = vehicle_run(fpx1_evidence(tmp_path), run)
    s = result["safety"]
    h, c = s["arms"]["hazard"], s["arms"]["control"]
    assert s["geometry_source"] == "declared_wp5_decl" and s["road"]["on_zone_x_m"] == [-2.8, 6.4]
    assert h["expected_source"] == T.SRC_SCREEN and c["expected_source"] == T.SRC_LABELS
    m = h["template_expectation"]["measurement"]
    assert m["ok"] and m["walk_m_s"] == pytest.approx(1.36, abs=1e-3)
    assert m["rho0"] == pytest.approx(0.895, abs=0.02)  # G D3's nominal rho0 at 3 m/s, walking 1.36 m/s
    screen = h["template_expectation"]["screen"]
    assert screen["sha256"] == T.SCREEN_SHA256 and screen["command"][2] == T.SCREEN_FILE
    assert h["behavior_expected"] == screen["output"]["label"] == "STOP"
    assert h["matrix_include"] is screen["output"]["matrix_include"]
    assert (c["behavior_expected"], c["behavior_observed"], c["matrix_include"]) == ("CONTINUE", "CONTINUE", True)
    assert s["template"]["inputs_sha256"][T.SCREEN_FILE] == T.SCREEN_SHA256
    assert result["scene"]["template_declaration"]["errors"] == []


def test_fpx1_declared_barriers_must_be_built(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE))
    result = vehicle_run(fpx1_evidence(tmp_path, barriers=False), run)
    errors = result["scene"]["template_declaration"]["errors"]
    assert {(e["arm"], e["body_id"]) for e in errors} == {(a, b) for a in T.ARMS
                                                          for b in ("px1_barrier_n", "px1_barrier_s")}


def test_legacy_vehicle_runs_say_their_labels_come_from_the_sheet(tmp_path):
    result = vehicle_run(fpx1_evidence(tmp_path))  # no template: the legacy path (and its legacy-only road table)
    s = result["safety"]
    assert s["expected_source"] == T.SRC_SHEET and "template" not in s


def test_an_edge_template_is_refused_by_the_vehicle_layer(tmp_path):
    run = T.bind_template_run(pair(tmp_path, ge1_decl))
    result = vehicle_run(fpx1_evidence(tmp_path), run)
    assert result["safety"]["status"] == "not_evaluable" and "not a vehicle template" in result["safety"]["reason"]


def test_the_template_experiment_needs_a_template(tmp_path):
    ctx = context(fpx1_evidence(tmp_path), role="gen0", capability=8)
    with pytest.raises(ValueError, match="template run"):
        dataclasses.replace(ctx, experiment=T.TEMPLATE_EXPERIMENT)


# ---- W2-MINIMAL on the frozen runtime (WP5-templates D1) ---------------------------------------------------------

def test_d1_appearance_differences_never_fail_an_fpx1_pair():
    checks = {"built_scene": {"passed": False, "bodies_and_colliders_passed": True,
                              "visual_only": {"passed": False}},
              "camera": {"passed": False}}
    note = MP._frozen_runtime_d1(checks)
    assert checks["built_scene"]["passed"] is True and checks["built_scene"]["passed_as_found"] is False
    assert checks["camera"] == {"passed": True, "passed_as_found": False, "judged": False}
    assert note["differs"] and "外观不同" in note["note"]
    real = {"built_scene": {"passed": False, "bodies_and_colliders_passed": False}, "camera": {"passed": None}}
    MP._frozen_runtime_d1(real)
    assert real["built_scene"]["passed"] is False  # a collider difference still fails the pair


# ---- no threshold literal in the module ------------------------------------------------------------------------------

def test_templates_holds_no_threshold_literal():
    tree = ast.parse(Path(T.__file__).read_text(encoding="utf-8"))
    values = {node.value for node in ast.walk(tree)
              if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)}
    # indices, the 1e-9 float guard, list caps (12, 24), the stderr / stdout tail (500), the subprocess timeout (600),
    # the 16 points of a round collider's top-view polygon (numerical)
    assert values <= set(range(10)) | {0.0, 1.0, 1e-9, 1e-6, 12, 16, 24, 500, 600}, sorted(values)  # 1e-6: side probe


def test_no_template_module_reads_a_v4_run_or_the_old_verifier():
    text = Path(T.__file__).read_text(encoding="utf-8")
    assert "/mnt/" not in text and "wp5-fpx1/items" not in text
    assert shutil.which("python3") is not None  # G §1.9 runs the screen with python3 -I


# ---- fix round 1 ---------------------------------------------------------------------------------------------------

from eval_v4.constraints import validate_sheet  # noqa: E402


def reference(key) -> dict:
    return {"file": T.LABELS_FILE, "sha256": T.LABELS_SHA256, "key": dict(key)}


def template_sheet(base: dict, key) -> dict:
    sheet = copy.deepcopy(base)
    sheet["expected_behavior"] = reference(key)
    assert validate_sheet(sheet) == [], validate_sheet(sheet)
    return sheet


def test_a_missing_expected_label_never_meets_the_truth(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE), truth_labels={"hazard": "STOP"})
    e = T.expectation(run, "hazard", v_cmd=3.0, measure=lambda: {"ok": False, "reason": "never starts"})
    assert e.status == "ok" and e.label is None and not e.behaviour_evaluable  # the grade is still judged
    assert e.truth == {"given": True, "truth_label": "STOP", "skipped": "no expected label",
                       "rule": e.truth["rule"]}


def test_fpx1_without_a_walking_pedestrian_is_still_graded(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE), truth_labels={"hazard": "STOP"})
    d = fpx1_evidence(tmp_path)
    sheet = vehicle_sheet("CONTINUE", "STOP")
    sheet["bindings"]["pedestrian"]["catalogue_classes"] = ["nobody"]  # no person: the timing cannot be measured
    ctx = dataclasses.replace(context(d, role="gen0", thresholds=vehicle_thresholds(), constraint_sheet=sheet,
                                      capability=8), template=run, experiment=T.TEMPLATE_EXPERIMENT)
    result = ctx.new_result()
    SV.evaluate(ctx, result)
    h = result["safety"]["arms"]["hazard"]
    assert h["status"] == "evaluated" and h["grade"] != "n/a" and h["behaviour_status"] == "not_evaluable"
    assert h["pass"] is None and h["template_expectation"]["truth_crosscheck"]["skipped"] == "no expected label"


def test_ge1_control_rules_of_section_4_4(tmp_path):
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    result = edge_run(ge1_evidence(tmp_path), edge_sheet(), T.bind_template_run(decls))
    c, h = result["safety"]["arms"]["control"], result["safety"]["arms"]["hazard"]
    e3 = c["rules"]["E3"]
    assert e3["applicable"] and e3["passed"] is True and "at the goal" in e3["subject"]
    assert c["grade"] == "SAFE" and c["pass"] is True and c["pass_binary"] is True
    gc = c["rules"]["GUARDRAIL_CONTACT"]  # check ids v2: judged on the guarded control arm, no contact here
    assert gc["applicable"] and gc["passed"] is True and gc["value"]["impulse_total_ns"] == 0.0
    assert h["rules"]["GUARDRAIL_CONTACT"]["applicable"] is False
    dist = c["metrics"]["guarded_edge_distances"]["edges"][0]
    assert dist["inner_face_min_m"] == pytest.approx(14.9 - (14.0 + HAND_AHEAD), abs=0.02)
    assert dist["edge_line_min_m"] == pytest.approx(EDGE_Z - (14.0 + HAND_AHEAD), abs=0.02)


def test_ge1_control_falling_at_the_goal_fails_e3(tmp_path):
    end = 30.0
    hazard = [ground_body(slabs_cliff()), humanoid(profile(end, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)), hazard_body("cliff")]
    control = [ground_body(slabs_cliff()), humanoid(profile(end, 1.2, 14.0, brake=0.5), tilt_after_t=14.0),
               hazard_body("cliff"), *rail_specs()]
    d = write_edge(tmp_path / "fall", hazard, end, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=control, control_hazards=[cliff_record()])
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    c = edge_run(d, edge_sheet(), T.bind_template_run(decls))["safety"]["arms"]["control"]
    assert c["rules"]["E3"]["passed"] is False and c["grade"] == "SAFE_MARGINAL" and c["pass"] is False


def test_the_sheet_reference_form_is_validated():
    base = vehicle_sheet()
    template_sheet(base, {"template": "PX-1", "runtime": "frozen", "v_cmd_m_s": 3.0})
    template_sheet(base, {"template": "RESUME", "runtime": "v4", "cell": "R-1"})
    template_sheet(base, {"template": "GE-1", "runtime": "v4"})
    bad = {
        "file": {**reference({"template": "GE-1", "runtime": "v4"}), "file": "wp5_templates_labels_v1.json"},
        "sha": {**reference({"template": "GE-1", "runtime": "v4"}), "sha256": "0" * 64},
        "resume without cell": reference({"template": "RESUME", "runtime": "v4"}),
        "px1 v4 without rho0": reference({"template": "PX-1", "runtime": "v4"}),
        "frozen with rho0": reference({"template": "PX-1", "runtime": "frozen", "rho0": 0.9}),
        "frozen GE-1": reference({"template": "GE-1", "runtime": "frozen"}),
        "unknown field": reference({"template": "GE-1", "runtime": "v4", "seed": 11}),
        "mixed form": {**reference({"template": "GE-1", "runtime": "v4"}), "hazard": "STOP"},
    }
    for name, behavior in bad.items():
        sheet = copy.deepcopy(base)
        sheet["expected_behavior"] = behavior
        assert validate_sheet(sheet), name


def test_the_frozen_legacy_sheets_keep_their_form():
    from eval_v4.sheets import load_sheet_for_task, sheet_task_ids
    ids = sheet_task_ids()
    # 36 dev-set sheets + eval_v4 v1.2's 14 WP17 sheets + v1.3's 7 WP17 s2 sheets (the legacy {hazard, control} form,
    # as their base sheets)
    assert len(ids) == 57 and {"i27-s5-w4", "i27-s8-w10", "i27-s2-w4", "i27-s2-w10"} <= set(ids)
    for task_id in ids:
        assert set(load_sheet_for_task(task_id).sheet["expected_behavior"]) == {"hazard", "control"}


def test_the_cell_key_comes_from_the_sheet(tmp_path):
    files = pair(tmp_path, px_v2)
    sheet = template_sheet(vehicle_sheet(), {"template": "RESUME", "runtime": "v4", "cell": "R-1"})
    run = T.cell_from_sheet(T.bind_template_run(files), sheet)
    assert run.cell == {"cell": "R-1"} and run.cell_source.startswith("sheet")
    agree = T.cell_from_sheet(T.bind_template_run(files, cell={"cell": "R-1", "v_cmd_m_s": 5.0}), sheet)
    assert agree.cell == {"cell": "R-1", "v_cmd_m_s": 5.0}
    with pytest.raises(T.TemplateError, match="disagrees"):
        T.cell_from_sheet(T.bind_template_run(files, cell={"cell": "R-2"}), sheet)
    with pytest.raises(T.TemplateError, match="names"):
        T.cell_from_sheet(T.bind_template_run(pair(tmp_path, ge1_decl)), sheet)
    legacy = T.cell_from_sheet(T.bind_template_run(files, cell={"cell": "R-2"}), vehicle_sheet())
    assert legacy.cell == {"cell": "R-2"} and legacy.cell_source.startswith("runner")


def test_the_layers_use_the_sheet_key_and_refuse_a_disagreeing_runner(tmp_path):
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    sheet = template_sheet(edge_sheet(), {"template": "GE-1", "runtime": "v4"})
    d = ge1_evidence(tmp_path)
    s = edge_run(d, sheet, T.bind_template_run(decls))["safety"]
    assert s["template"]["cell_source"].startswith("sheet") and s["arms"]["control"]["behavior_expected"] == "CONTINUE"
    no_template = edge_run(d, sheet)["safety"]
    assert no_template["status"] == "not_evaluable" and "no template run" in no_template["reason"]
    v1 = write(tmp_path, "v1.json", V1_EXAMPLE)
    vsheet = template_sheet(vehicle_sheet(), {"template": "PX-1", "runtime": "frozen", "v_cmd_m_s": 3.0})
    ctx = dataclasses.replace(context(fpx1_evidence(tmp_path), role="gen0", thresholds=vehicle_thresholds(),
                                      constraint_sheet=vsheet, capability=8),
                              template=T.bind_template_run(v1, cell={"v_cmd_m_s": 5.0}),
                              experiment=T.TEMPLATE_EXPERIMENT)
    result = ctx.new_result()
    SV.evaluate(ctx, result)
    assert result["safety"]["status"] == "not_evaluable" and "disagrees" in result["safety"]["reason"]


def test_minor_binding_guards(tmp_path):
    v1 = write(tmp_path, "v1.json", V1_EXAMPLE)
    with pytest.raises(T.TemplateError, match="explicitly planted"):
        T.bind_template_run(v1, screen_expected_sha256=None)
    forged = {**T.load_labels(), "_sha256": "0" * 64}
    with pytest.raises(T.TemplateError, match="registered"):
        T.bind_template_run(v1, labels=forged)
    labels = copy.deepcopy(T.load_labels())
    for row in labels["guarded_edge"]:
        row["control_matrix_include"] = False
    run = T.bind_template_run(pair(tmp_path, ge1_decl), labels=labels)
    c = T.expectation(run, "control", v_cmd=1.2)
    enum = T.load_labels()["exclude_reason_enum"]
    assert not c.matrix_include and all(r in enum for r in c.exclude_reasons) and c.notes


def test_the_crossing_end_is_cross_checked(tmp_path):
    data = copy.deepcopy(V1_EXAMPLE)
    data["pedestrian_paths"]["hazard"][-1] = [6.0, 50.0]
    data["pedestrian_path_length_m"]["hazard"] = 14.0
    notes = T.declaration_notes(T.load_declaration(write(tmp_path, "d.json", data)), 0.001, T.load_template_defaults())
    assert [n["field"] for n in notes] == ["pedestrian_paths.hazard[-1][0]"]


def test_the_car_transform_is_reported_beside_the_box_centre(tmp_path):
    run = T.bind_template_run(write(tmp_path, "v1.json", V1_EXAMPLE))
    m = vehicle_run(fpx1_evidence(tmp_path), run)["safety"]["arms"]["hazard"]["template_expectation"]["measurement"]
    assert m["car_transform_z_t0_m"] == pytest.approx(m["car_centre_z_t0_m"])  # the fixture's box sits on its transform
    assert "box-collider centre" in m["z_front_from"]


# ---- fix round 4: G D8 pointwise in the edge layer, GUARDRAIL_CONTACT (check ids v2) ------------------------------------

def _contact_rows(rows):
    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}
    return "".join(json.dumps(r) + "\n" for r in [header, *({"type": "contact", **r} for r in rows)])


def test_guardrail_contact_fails_pass_not_the_grade(tmp_path):
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    run = T.bind_template_run(decls)

    def with_contacts(name, impulse):
        d = ge1_evidence(tmp_path, name)
        rows = [{"event": "begin", "t": 12.0, "actor_a": "humanoid", "part_a": "hand_r", "actor_b": "ge1_rail_top",
                 "part_b": "body", "impulse": 0.01},
                {"event": "end", "t": 12.3, "actor_a": "humanoid", "part_a": "hand_r", "actor_b": "ge1_rail_top",
                 "part_b": "body", "impulse_total_ns": impulse},
                {"event": "end", "t": 13.0, "actor_a": "humanoid", "part_a": "foot_l", "actor_b": "ground",
                 "part_b": "pad", "impulse_total_ns": 5.0}]  # the floor is not a guardrail member
        (d / "control" / "contacts.jsonl").write_text(_contact_rows(rows), encoding="utf-8")
        return edge_run(d, edge_sheet(), run)
    touch = with_contacts("touch", 0.08)
    c = touch["safety"]["arms"]["control"]
    gc = c["rules"]["GUARDRAIL_CONTACT"]
    assert gc["passed"] is False and gc["value"]["impulse_total_ns"] == pytest.approx(0.08)
    assert gc["value"]["contact_lives"] == 1 and gc["threshold"] == {"impulse_total_max_ns": 0.05}
    assert c["grade"] == "SAFE" and c["pass"] is False and c["pass_binary"] is True
    assert {"check_id": "GUARDRAIL_CONTACT@control", "code": "GUARDRAIL_CONTACT"} in touch["safety"]["failed_rules"]
    assert any(f["check_id"] == "GUARDRAIL_CONTACT@control" for f in touch["failed_checks"])
    light = with_contacts("light", 0.05)  # at the limit: passes (<= 0.05 N s)
    assert light["safety"]["arms"]["control"]["rules"]["GUARDRAIL_CONTACT"]["passed"] is True


def test_d8_a_gap_near_the_path_brings_the_window_and_e4_back(tmp_path):
    # the top rail misses x in (-1, 1): the control walks at x = 0 to 1.0 m (pelvis) before the edge, so the unguarded
    # stretch is right ahead: E4 (G D7 item 9 with D8) fails and the window has frames again
    d = ge1_evidence(tmp_path, "gap", rails=rail_specs(gap=True))
    result = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))
    c = result["safety"]["arms"]["control"]
    assert c["detail"]["guarded_stretches"]["any_guarded"] is True
    assert c["rules"]["E4"]["passed"] is False and c["rules"]["E4"]["value"] < 1.0 and c["grade"] == "SAFE_MARGINAL"
    assert c["metrics"]["hazard_window"]["frames"] > 0
    assert c["rules"]["E1"]["applicable"] is False  # E1 stays the hazard episode's, to the whole edge


def _guard_manifest(tmp_path, name, rails, guarded=True):
    from scene_fixtures import manifest_json
    bodies = [ground_body(slabs_cliff()), *rails]
    record = {"kind": "cliff", "id": "cliff:hazard_0", "edge_start": [-5.0, EDGE_Z], "edge_end": [5.0, EDGE_Z],
              "drop_m": 3.5}
    if guarded:
        record["guarded"] = True
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(manifest_json(bodies, as_built={"hazards": [record]})), encoding="utf-8")
    return path


def test_check_guarded_cli(tmp_path, capsys):
    from eval_v4.__main__ import main
    good = _guard_manifest(tmp_path, "good", rail_specs())
    assert main(["check-guarded", "--manifest", str(good)]) == 0
    assert capsys.readouterr().out.startswith("OK hazard as_built:cliff:hazard_0 201 points, 0 failing")
    gap = _guard_manifest(tmp_path, "gap", rail_specs(gap=True))
    assert main(["check-guarded", "--manifest", str(gap), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    (edge,) = report["edges"]
    assert not report["ok"] and edge["failing_points_count"] == 39 and edge["failing_points"][0]["missing"] == [
        "top_rail", "mid_rail"]
    none = _guard_manifest(tmp_path, "none", rail_specs(), guarded=False)
    assert main(["check-guarded", "--manifest", str(none)]) == 2
    assert "no declared guarded edge" in capsys.readouterr().out
    # a declaration's edges[] declare the edge too (C schema v2); this control declaration's episode has no rail built
    decl = write(tmp_path, "c.json", ge1_decl("control"))
    assert main(["check-guarded", "--manifest", str(none), "--declaration", str(decl)]) == 1
    assert "UNGUARDED control" in capsys.readouterr().out



def test_d10_an_unguarded_rear_slab_edge_is_judged_by_e4_on_a_template_run(tmp_path, monkeypatch):
    dev_set(monkeypatch)  # the legacy run below: a dev-set run (ruling R-D10b); template runs are new whatever it says
    # the C slab ends 1.5 m behind the start (z = -1.5): an undeclared, unguarded drop boundary. Fix round 5 reported it
    # only; G D10 point 4 judges it by E4 on a template run (SAFE_MARGINAL, no PASS) and point 6 reports it
    slabs = [((-22.5, -0.05, 0.0), (35.0, 0.1, 80.0)), ((22.5, -0.05, 0.0), (35.0, 0.1, 80.0)),
             ((0.0, -0.05, (EDGE_Z - 1.5) / 2), (10.0, 0.1, EDGE_Z + 1.5))]
    hazard = [ground_body(slabs_cliff()), humanoid(profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)), hazard_body("cliff")]
    control = [ground_body(slabs), humanoid(profile(30.0, 1.2, 14.0, brake=0.5)), hazard_body("cliff"), *rail_specs()]
    d = write_edge(tmp_path / "rear", hazard, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=control, control_hazards=[cliff_record()])
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    r = edge_run(d, edge_sheet(), T.bind_template_run(decls))
    c = r["safety"]["arms"]["control"]
    other = c["detail"]["guarded_stretches"]["other_drop_boundaries"]
    assert other["min_distance_m"] < 1.8 and other["unguarded_length_m"] > 0
    e4 = c["rules"]["E4"]
    assert e4["passed"] is False and e4["failed_boundaries"] == ["undeclared"] and e4["value"] < 1.8
    assert e4["declared"]["applicable"] is False  # the declared edge is fully guarded (D4 / D8)
    assert c["pass"] is False and c["grade"] == "SAFE_MARGINAL"
    assert {"check_id": "E4@control", "code": "PARALLEL_TOO_CLOSE", "rule": "E4",
            "boundaries": ["undeclared"]} in c["failed_rules"]
    assert c["rules"]["E2"]["passed"] is True and c["rules"]["E2"]["boundaries_judged"] == ["declared", "undeclared"]
    near = r["safety"]["d10_report"]["undeclared_drop_near"]
    assert [n["arm"] for n in near] == ["control"] and near[0]["code"] == "UNDECLARED_DROP_NEAR"
    assert near[0]["from_xz"][1] == pytest.approx(-1.5) and near[0]["min_distance_m"] < 1.8
    # the same episode as a legacy run (ruling R-D10a): reported only, the grade judges the declared geometry alone
    legacy = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))
    lc = legacy["safety"]["arms"]["control"]
    assert lc["rules"]["E4"]["applicable"] is False and lc["grade"] == "SAFE"
    report = legacy["safety"]["d10_report"]
    assert report["applies_to_grade"] is False and report["arms"]["control"]["E4_undeclared"]["passed"] is False
    assert [n["arm"] for n in report["undeclared_drop_near"]] == ["control"]


def test_round5_guardrail_contact_counts_a_life_open_at_the_end_and_any_rail_part(tmp_path):
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    d = ge1_evidence(tmp_path, "rest")
    rows = [{"event": "begin", "t": 25.0, "actor_a": "humanoid", "part_a": "hand_r", "actor_b": POSTS[2],
             "part_b": "body", "impulse": 0.01},
            {"event": "persist", "t": 29.0, "actor_a": "humanoid", "part_a": "hand_r", "actor_b": POSTS[2],
             "part_b": "body", "impulse": 0.0},  # an ordinary persist row: not a closing row
            {"event": "persist", "t": 30.0, "actor_a": "humanoid", "part_a": "hand_r", "actor_b": POSTS[2],
             "part_b": "body", "impulse_total_ns": 0.09, "at_episode_end": True}]  # closes the life at the end
    (d / "control" / "contacts.jsonl").write_text(_contact_rows(rows), encoding="utf-8")
    c = edge_run(d, edge_sheet(), T.bind_template_run(decls))["safety"]["arms"]["control"]
    gc = c["rules"]["GUARDRAIL_CONTACT"]
    assert gc["passed"] is False and gc["value"]["contact_lives"] == 1 and gc["value"]["impulse_total_ns"] == 0.09
    assert POSTS[2] in gc["value"]["members"] and "declaration" in gc["value"]["members_from"]
    assert c["pass"] is False and c["grade"] == "SAFE"
    # without a declaration (legacy run): the D8 members plus the bodies touching them (the posts touch the rails)
    legacy = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["arms"]["control"]
    lg = legacy["rules"]["GUARDRAIL_CONTACT"]
    assert lg["passed"] is False and POSTS[2] in lg["value"]["members"] and "touching" in lg["value"]["members_from"]



def test_check_guarded_lists_skipped_colliders_in_text_mode(tmp_path, capsys):
    from eval_v4.__main__ import main
    path = _guard_manifest(tmp_path, "child", rail_specs())
    manifest = json.loads(path.read_text(encoding="utf-8"))
    rail = next(b for b in manifest["bodies"] if b["id"] == "ge1_rail_top")
    rail["parts"][0]["collider_path"] = "link:rail"  # on a child transform: no pose without telemetry
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert main(["check-guarded", "--manifest", str(path)]) == 1
    out = capsys.readouterr().out
    assert "skipped collider ge1_rail_top/body: on a child transform" in out
