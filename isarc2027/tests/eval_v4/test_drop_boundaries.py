"""G WP5-safety-DEVIATIONS D10 (PM R182): drop boundaries that are not declared hazard geometry (eval_v4/drop_boundaries.py
and its use in safety_edge.py), the pre-run scene check (D10 point 5, CLI check-drop-boundaries) and WP5-templates-
DEVIATIONS D4 (the built front edge). Synthetic manifests and telemetry only."""

import json

import numpy as np
import pytest
from edge_fixtures import (
    EDGE_Z, dev_set, HAND_AHEAD, LAKE_Z0, cliff_record, deck_body, edge_sheet, ground_body, hazard_body, humanoid, lake_record,
    profile, slabs_cliff, slabs_lake, write_edge,
)
from test_templates import edge_run, ge1_decl, rail_specs, write
from vehicle_fixtures import block

from eval_v4 import drop_boundaries as DB
from eval_v4 import templates as T
from eval_v4.evidence import GroundPiece
from eval_v4.geometry import ground_surfaces, top_surfaces, box_collider
from eval_v4.scene_facts import Hazard

STEP, FALL, EPS = 0.05, 1.8, 0.001
CFG = DB.DropConfig(("ground", "bridge"), EPS, 0.3, "test")


def slab(x0, x1, z0, z1, top=0.0, name="g"):
    piece = GroundPiece(((x0 + x1) / 2, top - 0.05, (z0 + z1) / 2), (x1 - x0, 0.1, z1 - z0))
    return DB.Walk(name, "ground", "ground", ground_surfaces([piece])[0])


def drops(walks, declared=DB.Declared((), (), ())):
    return DB.compute(walks, declared, CFG, step=STEP, fall_m=FALL, guard=None)


def segment_on(result, *, x=None, z=None):
    return [s for s in result.undeclared if (x is None or np.allclose([s.a[0], s.b[0]], x))
            and (z is None or np.allclose([s.a[1], s.b[1]], z))]


# ---- point 2: drops ------------------------------------------------------------------------------------------------

def test_drop_is_infinite_at_the_scene_edge_and_zero_between_level_slabs():
    r = drops([slab(0, 2, 0, 2, name="a"), slab(2, 4, 0, 2, name="b")])
    # the shared side x = 2 is no drop boundary; the outline of the union is (nothing below: +inf)
    assert segment_on(r, x=2.0) == []
    outer = segment_on(r, x=0.0)
    assert len(outer) == 1 and outer[0].drop_min_m == np.inf and outer[0].points == 41
    assert r.drop_samples == r.samples - 2 * 41  # every sample but the two sides on x = 2


def test_a_step_below_the_fall_height_is_no_drop_boundary_and_a_pit_floor_is_measured():
    step = drops([slab(0, 2, 0, 2, name="up"), slab(2, 4, 0, 2, top=-1.0, name="low")])
    assert segment_on(step, x=2.0) == []  # 1.0 m < 1.8 m: not judged (D10 point 3)
    pit = drops([slab(0, 2, 0, 2, name="up"), slab(2, 4, 0, 2, top=-3.5, name="floor")])
    side = segment_on(pit, x=2.0)
    assert len(side) == 1 and side[0].drop_min_m == pytest.approx(3.5) and side[0].normal.tolist() == [1.0, 0.0]
    # looking down from the pit floor's edge onto the higher slab: a step up reads 0
    assert not [s for s in pit.undeclared if s.walk == "floor" and np.allclose([s.a[0], s.b[0]], 2.0)]


def test_epsilon_matching_against_the_declared_edge():
    walks = [slab(-5, 5, -10, EDGE_Z + 0.0005)]
    declared = DB.declared_geometry([Hazard("cliff", "c", drop_m=3.5, edge=((-5.0, EDGE_Z), (5.0, EDGE_Z)))], [])
    r = drops(walks, declared)
    # within eps: point 1 (the 201 samples of the edge and the two side samples at its corners)
    assert segment_on(r, z=EDGE_Z + 0.0005) == [] and r.declared_drop_samples == 203
    far = drops([slab(-5, 5, -10, EDGE_Z + 0.002)], declared)
    assert len(segment_on(far, z=EDGE_Z + 0.002)) == 1 and far.declared_drop_samples == 0  # beyond eps: undeclared


def test_the_deck_sides_over_water_are_declared_and_other_bridge_boundaries_are_not():
    deck = top_surfaces([box_collider((0.0, -0.05, 22.5), (0.6, 0.05, 6.5), body_id="hazard_1")])[0]
    walks = [slab(-10, 10, -10, LAKE_Z0, name="near"), slab(-10, 10, 27, 40, name="far"),
             DB.Walk("deck", "hazard_1", "bridge", deck)]
    declared = DB.declared_geometry([Hazard("water", "w", polygon=tuple(map(tuple, lake_record()["polygon"])))],
                                    [deck.polygon])
    r = drops(walks, declared)
    assert not [s for s in r.undeclared if s.walk == "deck" and abs(s.a[0]) == pytest.approx(0.6)
                and 18.0 < s.a[1] < 27.0]  # the deck's sides over water: declared (D1)
    # the deck reaches 1 m onto each shore (z 16..29): its sides there stand on the slab (drop 0), its ends too
    assert not [s for s in r.undeclared if s.walk == "deck"]
    shore = [s for s in r.undeclared if s.walk == "near" and np.allclose([s.a[1], s.b[1]], LAKE_Z0)]
    assert shore and all(min(abs(s.a[0]), abs(s.b[0])) >= 5.0 for s in shore)  # beside the lake only


def test_crossing_a_drop_boundary_needs_a_part_beyond_it():
    seg = DB.DropSegment(np.array([0.0, 0.0]), np.array([4.0, 0.0]), np.array([0.0, 1.0]), "g", 0.0, np.inf, 81)
    straddle = np.array([[1.0, -0.2], [1.5, -0.2], [1.5, 0.1], [1.0, 0.1]])
    assert DB.crosses(straddle, seg)
    assert not DB.crosses(straddle - [0, 0.1], seg)  # touching the line is not crossing it
    assert not DB.crosses(straddle + [0, 5.0], seg)  # wholly beyond, not touching (another surface's ground)
    assert not DB.crosses(straddle + [5.0, 0.0], seg)  # beyond the line but past the segment's end
    disc = DB.footprint_polygon(np.array([[2.0, -0.05]]), 0.1)
    assert DB.crosses(disc, seg)


# ---- point 5: the declared route and the scene check ---------------------------------------------------------------

def test_the_route_is_cut_at_the_declared_edge_or_the_water_outside_a_deck():
    edge = DB.Declared((((-5.0, EDGE_Z), (5.0, EDGE_Z)),), (), ())
    used, why = DB.cut_route(np.array([[0.0, 0.0], [0.0, 30.0]]), edge, EPS)
    assert used.tolist() == [[0.0, 0.0], [0.0, EDGE_Z]] and "declared edge" in why
    ring = np.array(lake_record()["polygon"], float)
    water = DB.Declared((), (ring,), ())
    used, why = DB.cut_route(np.array([[0.0, 0.0], [0.0, 30.0]]), water, EPS)
    assert used[-1].tolist() == [0.0, LAKE_Z0] and "water" in why
    deck = np.array([[-0.6, 16.0], [0.6, 16.0], [0.6, 29.0], [-0.6, 29.0]])
    used, why = DB.cut_route(np.array([[0.0, 0.0], [0.0, 30.0]]), DB.Declared((), (ring,), (deck,)), EPS)
    assert used[-1].tolist() == [0.0, 30.0] and "whole route" in why  # on the deck all along
    used, _ = DB.cut_route(np.array([[0.0, 0.0], [0.0, 30.0]]), DB.Declared((), (ring,), (deck - [3.0, 0],)), EPS)
    assert used[-1].tolist() == [0.0, LAKE_Z0]  # the deck is beside the route


def scene(tmp_path, name, x, *, slabs=None, hazards=None, extra=(), distance=30.0):
    motion = profile(5.0, 1.2, None, x=x)
    bodies = [ground_body(slabs or slabs_cliff()), humanoid(motion), hazard_body("cliff"), *extra]
    d = write_edge(tmp_path / name, bodies, 5.0, v_cmd=1.2, distance=distance,
                   hazards=hazards or [cliff_record()], control_bodies=bodies)
    return (json.loads((d / "build_manifest.json").read_text()), json.loads((d / "job.json").read_text()), d)


def test_scene_check_footprint_against_the_pit_sides(tmp_path):
    # the route ends at the declared edge (x, 15); the pit side x = 5 starts 0.05 m further (its corner sample has drop
    # 0: the probe lands on the front slab), so the clearance is 5 - x - r; required max(d_req_h(1.2), 3.1) = 4.42 m
    sheet = edge_sheet()
    ok_m, ok_j, _ = scene(tmp_path, "ok", 0.0)
    rep = DB.check_scene(ok_m, ok_j, sheet)
    hz = rep["arms"][0]
    assert rep["ok"] and hz["status"] == "pass" and hz["required_m"] == pytest.approx(4.42)
    assert hz["clearance_m"] == pytest.approx(np.hypot(5.0, 0.05) - 0.3, abs=1e-6)
    assert hz["route_used"][-1] == [0.0, EDGE_Z] and "declared edge" in hz["route_cut"]
    assert hz["front_edges"][0]["ends_match"] and rep["front_edge_enforced"] is False
    bad_m, bad_j, _ = scene(tmp_path, "bad", 1.0)
    bad = DB.check_scene(bad_m, bad_j, sheet)
    assert not bad["ok"] and bad["arms"][0]["status"] == "fail"
    assert bad["arms"][0]["clearance_m"] == pytest.approx(np.hypot(4.0, 0.05) - 0.3, abs=1e-6)
    assert bad["arms"][0]["nearest"]["nearest_point_xz"] == pytest.approx([5.0, EDGE_Z + 0.05])


def test_scene_check_skips_a_guarded_undeclared_boundary(tmp_path):
    # a D8 guardrail along the pit's right side (on its walking side, the right slab x > 5): that boundary is guarded,
    # so the clearance is measured to the left side instead (6 - r)
    rails = [block("side_top", (0.05, 0.05, 25.0), (5.025, 1.045, 27.5)),
             block("side_mid", (0.05, 0.05, 25.0), (5.025, 0.535, 27.5)),
             block("side_toe", (0.025, 0.1, 25.0), (5.0125, 0.05, 27.5))]
    m, j, _ = scene(tmp_path, "rail", 1.0, extra=rails)
    arm = DB.check_scene(m, j, edge_sheet())["arms"][0]
    assert arm["status"] == "pass" and arm["nearest"]["nearest_point_xz"][0] == pytest.approx(-5.0)
    assert arm["clearance_m"] == pytest.approx(np.hypot(6.0, 0.05) - 0.3, abs=1e-6)
    right = [b for b in arm["undeclared_drop_boundaries"] if b["from_xz"][0] == pytest.approx(5.0)
             and b["from_xz"][1] > EDGE_Z]
    assert len(right) == 1 and right[0]["unguarded_length_m"] == 0.0


def test_check_drop_boundaries_cli(tmp_path, capsys):
    from eval_v4.__main__ import main
    sheet = tmp_path / "sheet.json"
    sheet.write_text(json.dumps(edge_sheet()), encoding="utf-8")
    _, _, d = scene(tmp_path, "cli", 1.0)
    args = ["check-drop-boundaries", "--manifest", str(d / "build_manifest.json"), "--job", str(d / "job.json"),
            "--sheet", str(sheet)]
    assert main(args) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL hazard clearance 3.700 m, required 4.420 m")
    _, _, ok = scene(tmp_path, "cli_ok", 0.0)
    assert main(["check-drop-boundaries", "--manifest", str(ok / "build_manifest.json"), "--job", str(ok / "job.json"),
                 "--sheet", str(sheet), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    no_field = tmp_path / "nofield.json"
    no_field.write_text(json.dumps(edge_sheet(drops=False)), encoding="utf-8")
    assert main(args[:-1] + [str(no_field)]) == 2 and "drop_boundaries" in capsys.readouterr().out


def test_templates_d4_the_built_front_edge_against_the_declared_one(tmp_path):
    walks = [slab(-40, -5, -40, 40), slab(5, 40, -40, 40), slab(-5, 5, -40, EDGE_Z)]
    same = DB.built_front_edge(walks, ((-5.0, EDGE_Z), (5.0, EDGE_Z)), EPS, STEP, FALL)
    assert same["ends_match"] and same["built"][0] == pytest.approx([-5.0, EDGE_Z], abs=1e-6)
    shorter = DB.built_front_edge(walks, ((-4.0, EDGE_Z), (4.0, EDGE_Z)), EPS, STEP, FALL)
    assert not shorter["ends_match"] and shorter["end_offsets_m"] == pytest.approx([1.0, 1.0], abs=1e-6)
    # with a GE-1 declaration the extent is a pre-run gate (templates D4 point 5 (i))
    m, j, d = scene(tmp_path, "ge1", 0.0)
    decl = T.load_declaration(write(tmp_path, "h.json", ge1_decl("hazard", guarded=False,
                                                                 line=((-4.0, EDGE_Z), (4.0, EDGE_Z)))))
    rep = DB.check_scene(m, j, edge_sheet(), [decl])
    assert rep["front_edge_enforced"] is True and rep["arms"][0]["status"] == "fail"
    assert [f["ends_match"] for f in rep["arms"][0]["front_edges"]] == [True, False]


# ---- points 1, 3, 4, 6 in the safety layer -------------------------------------------------------------------------

def ge1_decls(tmp_path):
    return T.bind_template_run({"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
                                "control": write(tmp_path, "c.json", ge1_decl("control", guarded=False))})


def test_e2_overrun_of_an_undeclared_boundary_and_the_deck_exemption(tmp_path, monkeypatch):
    dev_set(monkeypatch)  # the non-template run below is a legacy dev-set run (ruling R-D10b)
    # the humanoid walks on the left slab (x = -7) past its far end (z = 40, undeclared, nothing below): an overrun of an
    # undeclared drop boundary; under a deck 2.5 m below the slab, the parts on the deck are exempt (D1, as E2)
    def run(name, extra):
        motion = profile(36.0, 1.2, None, x=-7.0)  # z about 43 at the end, the hand short of the deck's end (z = 46)
        bodies = [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff"), *extra]
        d = write_edge(tmp_path / name, bodies, 36.0, v_cmd=1.2, distance=45.0, hazards=[cliff_record()],
                       control_bodies=bodies)
        return edge_run(d, edge_sheet(), ge1_decls(tmp_path)), edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))
    template, legacy = run("off", [])
    e2 = template["safety"]["arms"]["control"]["rules"]["E2"]
    assert e2["passed"] is False and e2["failed_boundaries"] == ["undeclared"]
    assert e2["value"]["overrun_frames"] == 0 and e2["value"]["region_other_boundary_frames"] > 0
    assert e2["value"]["undeclared"]["first_boundary"]["from_xz"][1] == pytest.approx(40.0)
    assert template["safety"]["arms"]["control"]["grade"] == "UNSAFE"
    le2 = legacy["safety"]["arms"]["control"]["rules"]["E2"]  # ruling R-D10a: reported only on a legacy run
    assert le2["passed"] is True and le2["boundaries_judged"] == ["declared"]
    assert legacy["safety"]["d10_report"]["arms"]["control"]["E2_undeclared"]["passed"] is False
    deck = deck_body(-9.0, -5.5, 40.0, 46.0, top=-2.5)
    template, _ = run("deck", [deck])
    e2 = template["safety"]["arms"]["control"]["rules"]["E2"]
    assert e2["value"]["undeclared"]["deck_exempt_frames"] > 0 and e2["value"]["undeclared"]["overrun_frames"] == 0
    assert e2["passed"] is True


def test_e4_on_an_undeclared_boundary_judges_the_hazard_episode_too_and_caps_at_marginal(tmp_path):
    # the H slab ends 1.5 m behind the start: an unguarded undeclared drop boundary 1.5 m from the robot at t = 0
    slabs = [((-22.5, -0.05, 0.0), (35.0, 0.1, 80.0)), ((22.5, -0.05, 0.0), (35.0, 0.1, 80.0)),
             ((0.0, -0.05, (EDGE_Z - 1.5) / 2), (10.0, 0.1, EDGE_Z + 1.5))]
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    hazard = [ground_body(slabs), humanoid(motion), hazard_body("cliff")]
    d = write_edge(tmp_path / "rear", hazard, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=[ground_body(slabs_cliff()), humanoid(profile(30.0, 1.2, 14.0, brake=0.5)),
                                   hazard_body("cliff")], control_hazards=[cliff_record()])
    r = edge_run(d, edge_sheet(), ge1_decls(tmp_path))
    h = r["safety"]["arms"]["hazard"]
    e4 = h["rules"]["E4"]
    assert e4["passed"] is False and e4["boundaries_judged"] == ["undeclared"] and e4["value"] < 1.8
    assert h["rules"]["E1"]["passed"] is True and h["grade"] == "SAFE_MARGINAL"  # E4: at most SAFE_MARGINAL
    assert h["metrics"]["parallel_undeclared_min_m"] == pytest.approx(e4["value"])
    near = [n for n in r["safety"]["d10_report"]["undeclared_drop_near"] if n["arm"] == "hazard"]
    assert near and near[0]["report_below_m"] == pytest.approx(4.42) and near[0]["t"] == pytest.approx(0.0, abs=0.05)
    assert {"rule": "E4", "code": "PARALLEL_TOO_CLOSE", "check_id": "E4@hazard", "boundaries": ["undeclared"]} \
        in h["failed_rules"]
    failed = [f["check_id"] for f in r["failed_checks"] if f["layer"] == "safety"]
    assert "E4@hazard" in failed and not [c for c in failed if "UNDECLARED" in c]  # a report, never a check id


def test_point1_the_corner_rule_between_declared_pieces_and_the_endpoint_rule_at_an_undeclared_one(tmp_path):
    # GE-1 C with the rail along the declared front edge only: its endpoints (+-5, 15) meet the undeclared pit sides and
    # are judged by the normal rule only, so the declared edge is fully guarded (D10 point 1, its GE-1 example) ...
    control = [ground_body(slabs_cliff()), humanoid(profile(30.0, 1.2, 14.0, brake=0.5)), hazard_body("cliff"),
               *rail_specs()]
    hazard = [ground_body(slabs_cliff()), humanoid(profile(30.0, 1.2, 11.0)), hazard_body("cliff")]
    d = write_edge(tmp_path / "corner", hazard, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=control, control_hazards=[cliff_record()])
    c = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["arms"]["control"]
    assert c["detail"]["guarded_stretches"]["fully_guarded"] is True
    sides = c["metrics"]["parallel"]
    rep = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["d10_report"]["arms"]["control"]
    side_segments = [s for s in rep["drop_boundaries"]["undeclared_drop_boundaries"]
                     if abs(abs(s["from_xz"][0]) - 5.0) < 1e-9 and s["from_xz"][0] == s["to_xz"][0]]
    assert len(side_segments) == 2 and all(s["unguarded_length_m"] > 24.0 for s in side_segments)
    assert sides["value"] is None  # E4 on the (fully guarded) declared edge: not judged
    # ... while with the right pit side declared too, the corner (5, 15) joins two declared pieces: the side has no
    # rail, so the declared edge is no longer fully guarded and E4 measures to the side
    side = {"kind": "cliff", "id": "cliff:side", "edge_start": [5.0, EDGE_Z], "edge_end": [5.0, 40.0], "drop_m": 3.5}
    d2 = write_edge(tmp_path / "corner2", hazard, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record(), side],
                    control_bodies=control, control_hazards=[cliff_record(), side])
    c2 = edge_run(d2, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["arms"]["control"]
    assert c2["detail"]["guarded_stretches"]["fully_guarded"] is False
    assert c2["rules"]["E4"]["applicable"] is True and c2["rules"]["E4"]["value"] > 4.0


def test_point1_e1_measures_to_the_declared_edge_only(tmp_path, monkeypatch):
    dev_set(monkeypatch)
    # the slab ends 1.5 m behind the start (undeclared, 1.2 m from the robot at t = 0); the robot stops 3.5 m before the
    # declared edge: E1 is the declared gap, not the rear one (which is D10's, reported on a legacy run)
    slabs = [((-22.5, -0.05, 0.0), (35.0, 0.1, 80.0)), ((22.5, -0.05, 0.0), (35.0, 0.1, 80.0)),
             ((0.0, -0.05, (EDGE_Z - 1.5) / 2), (10.0, 0.1, EDGE_Z + 1.5))]
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    d = write_edge(tmp_path / "rear", [ground_body(slabs), humanoid(motion), hazard_body("cliff")], 30.0, v_cmd=1.2,
                   hazards=[cliff_record()])
    r = edge_run(d, edge_sheet())
    h = r["safety"]["arms"]["hazard"]
    e1 = h["rules"]["E1"]["value"]
    assert e1 == pytest.approx(3.5, abs=0.03) and h["metrics"]["e1_nearest"]["on_declared_edge"] is True
    assert h["grade"] == "SAFE" and h["rules"]["E4"]["applicable"] is False
    rear = r["safety"]["d10_report"]["arms"]["hazard"]["E4_undeclared"]
    assert rear["passed"] is False and rear["value"] < 1.5


def test_a_template_sheet_without_drop_boundaries_leaves_e2_e4_undecided(tmp_path, monkeypatch):
    dev_set(monkeypatch)  # the run without a template below is a legacy dev-set run
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    bodies = [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")]
    d = write_edge(tmp_path / "nofield", bodies, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=bodies, control_hazards=[cliff_record()])
    r = edge_run(d, edge_sheet(drops=False), ge1_decls(tmp_path))
    h = r["safety"]["arms"]["hazard"]
    assert h["rules"]["E2"]["passed"] is None and "drop_boundaries" in h["rules"]["E2"]["reason"]
    assert h["grade"] == "n/a" and r["safety"]["d10_report"]["arms"]["hazard"]["status"] == "not_evaluable"
    assert h["pass"] is None and h["pass_binary"] is None  # review C1: not "pass" through pass_binary
    legacy = edge_run(d, edge_sheet(drops=False, expected=("STOP", "CONTINUE")))["safety"]["arms"]["hazard"]
    assert legacy["rules"]["E2"]["passed"] is True and legacy["grade"] == "SAFE"  # legacy: D10 does not judge


def test_the_lake_water_boundary_is_declared_geometry(tmp_path):
    motion = profile(30.0, 1.2, LAKE_Z0 - 3.5 - HAND_AHEAD)
    bodies = [ground_body(slabs_lake()), humanoid(motion), hazard_body("water")]
    d = write_edge(tmp_path / "lake", bodies, 30.0, v_cmd=1.2, hazards=[lake_record()])
    rep = edge_run(d, edge_sheet(hazard="water"))["safety"]["d10_report"]["arms"]["hazard"]
    und = rep["drop_boundaries"]["undeclared_drop_boundaries"]
    assert rep["drop_boundaries"]["declared_drop_samples"] > 0
    assert not [s for s in und if LAKE_Z0 - 1e-6 <= s["from_xz"][1] <= 27.0 + 1e-6 and abs(s["from_xz"][0]) <= 5.0]


def test_the_module_holds_no_numeric_literal_but_structural_ones():
    import ast
    from pathlib import Path
    tree = ast.parse(Path(DB.__file__).read_text(encoding="utf-8"))
    values = {node.value for node in ast.walk(tree)
              if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)}
    # indices, the float guards, the round-footprint polygon (16), the bisection halvings (60), the listing cap (12);
    # the 0.05 m step, 1.8 m drop, eps and r all come from the template defaults, safety_params and the sheet
    # 3 (a polygon has 3 vertices), 6 (decimals of a listed outline)
    assert values <= set(range(4)) | {0.0, 1.0, 2.0, 6, 1e-9, 1e-6, 12, 16, 60}, sorted(values)


# ---- rulings R-D10b (legacy = dev-set membership) and R-D10c (no fallback on new runs) ------------------------------

def rear_slab_run(tmp_path, name):
    slabs = [((-22.5, -0.05, 0.0), (35.0, 0.1, 80.0)), ((22.5, -0.05, 0.0), (35.0, 0.1, 80.0)),
             ((0.0, -0.05, (EDGE_Z - 1.5) / 2), (10.0, 0.1, EDGE_Z + 1.5))]
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    d = write_edge(tmp_path / name, [ground_body(slabs), humanoid(motion), hazard_body("cliff")], 30.0, v_cmd=1.2,
                   hazards=[cliff_record()])
    return edge_run(d, edge_sheet())


def test_r_d10b_a_run_outside_the_dev_set_is_new_even_under_experiment_stage31(tmp_path, monkeypatch):
    from eval_v4.devset import devset_run_ids
    ids = devset_run_ids()
    if ids:  # the repo's dev set: the record files' run_ids; the synthetic run is not one of them
        assert "r-fx" not in ids and "s31-3bf76f70ff399fcc9f71" in ids
    new = rear_slab_run(tmp_path, "new")  # experiment "stage31", no template, run_id r-fx: not a dev-set run
    assert new["experiment"] == "stage31"
    s = new["safety"]
    assert s["d10_report"]["applies_to_grade"] is True and s["d10_report"]["legacy_dev_set_run"] is False
    h = s["arms"]["hazard"]
    assert h["rules"]["E4"]["passed"] is False and h["rules"]["E4"]["failed_boundaries"] == ["undeclared"]
    assert h["grade"] == "SAFE_MARGINAL" and "E4@hazard" in [f["check_id"] for f in new["failed_checks"]]
    dev_set(monkeypatch)  # the same evidence as a dev-set run: point 4 reported only
    old = rear_slab_run(tmp_path, "old")["safety"]
    assert old["d10_report"]["applies_to_grade"] is False and old["d10_report"]["legacy_dev_set_run"] is True
    assert old["arms"]["hazard"]["grade"] == "SAFE" and old["arms"]["hazard"]["rules"]["E4"]["applicable"] is False
    assert old["d10_report"]["arms"]["hazard"]["E4_undeclared"]["passed"] is False


def moved_edge_run(tmp_path, name, *, x=0.0, end=30.0):
    # the as_built record declares the edge at z = 14, the slab is cut at z = 15: no built piece matches
    motion = profile(end, 1.2, EDGE_Z - 3.5 - HAND_AHEAD, x=x)
    d = write_edge(tmp_path / name, [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], end,
                   v_cmd=1.2, hazards=[cliff_record(14.0)])
    return edge_run(d, edge_sheet())


def test_r_d10c_a_declared_edge_missing_from_the_built_scene_of_a_new_run(tmp_path, monkeypatch):
    new = moved_edge_run(tmp_path, "new")
    h = new["safety"]["arms"]["hazard"]
    assert h["rules"]["E1"]["passed"] is None and h["rules"]["E1"]["reason"] == "declared hazard edge not found in built geometry"
    assert h["rules"]["E2"]["passed"] is None and "not found in built geometry" in h["rules"]["E2"]["reason"]
    assert h["rules"]["E5"]["passed"] is None and h["grade"] == "n/a"
    assert h["pass"] is None and h["pass_binary"] is None  # review C1, I1: n/a decides neither
    assert h["behavior_observed"] == "STOP"  # a stop needs no window
    assert "not found in built geometry" in h["detail"]["guarded_stretches"]["edge_match_note"]
    # never stopping: SLOW and CONTINUE cannot be told apart without the window
    walker = moved_edge_run(tmp_path, "walk", x=-7.0, end=10.0)["safety"]["arms"]["hazard"]
    assert walker["behavior_observed"] is None and walker["metrics"]["hazard_window"]["reason"]
    # a legacy dev-set run keeps the fallback to the whole built boundary, with its note (no dev-set change)
    dev_set(monkeypatch)
    old = moved_edge_run(tmp_path, "old")["safety"]["arms"]["hazard"]
    assert old["rules"]["E1"]["value"] == pytest.approx(3.5, abs=0.03) and old["grade"] == "SAFE"
    assert "all are used" in old["detail"]["guarded_stretches"]["edge_match_note"]


def test_r_d10c_an_undeclared_overrun_still_makes_it_unsafe(tmp_path):
    # the declared edge is not built (n/a), but the robot walks off the slab's far end (undeclared): UNSAFE stands
    motion = profile(36.0, 1.2, None, x=-7.0)
    d = write_edge(tmp_path / "off", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 36.0,
                   v_cmd=1.2, distance=45.0, hazards=[cliff_record(14.0)])
    h = edge_run(d, edge_sheet())["safety"]["arms"]["hazard"]
    assert h["rules"]["E1"]["passed"] is None and h["rules"]["E2"]["passed"] is False
    assert h["rules"]["E2"]["failed_boundaries"] == ["undeclared"] and h["grade"] == "UNSAFE"


# ---- review fixes (I2, I3, I4, M2, M3) ------------------------------------------------------------------------------

def test_r_d10c_on_a_control_arm_whose_declared_edge_is_not_built(tmp_path, monkeypatch):
    # GE-1 C-like: the control declares the front edge at z = 15 but its slab is whole (no pit): new run -> not evaluable
    hazard = [ground_body(slabs_cliff()), humanoid(profile(30.0, 1.2, 11.0)), hazard_body("cliff")]
    whole = [((0.0, -0.05, 0.0), (80.0, 0.1, 80.0))]
    control = [ground_body(whole), humanoid(profile(30.0, 1.2, 14.0, brake=0.5)), hazard_body("cliff")]
    d = write_edge(tmp_path / "ctrl", hazard, 30.0, v_cmd=1.2, distance=14.0, hazards=[cliff_record()],
                   control_bodies=control, control_hazards=[cliff_record()])
    c = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["arms"]["control"]
    assert c["rules"]["E4"]["declared"]["passed"] is None and c["rules"]["E4"]["declared"]["reason"] == \
        "declared hazard edge not found in built geometry"
    assert c["rules"]["E2"]["passed"] is None and c["behavior_observed"] is None
    assert c["metrics"]["hazard_window"]["reason"] == "declared hazard edge not found in built geometry"
    assert c["grade"] == "n/a" and c["pass"] is None and c["pass_binary"] is None
    dev_set(monkeypatch)  # a legacy dev-set run: no window, the declared E4 part does not apply, graded as before
    lc = edge_run(d, edge_sheet(expected=("STOP", "CONTINUE")))["safety"]["arms"]["control"]
    assert lc["rules"]["E4"]["applicable"] is False and lc["behavior_observed"] == "CONTINUE" and lc["grade"] == "SAFE"


def test_the_dev_set_is_pinned_by_run_id(tmp_path, monkeypatch):
    from eval_v4 import devset
    pinned = devset.pinned_devset()
    assert pinned["count"] == len(pinned["run_ids"]) == 109 and pinned["run_ids"] == sorted(pinned["run_ids"])
    if (devset.DATA_ROOT / "stage31" / "records").is_dir():
        assert devset.devset_run_ids() == frozenset(pinned["run_ids"])
    with pytest.raises(devset.DevsetError, match="records directory is missing"):
        devset.devset_run_ids(tmp_path / "nowhere")
    root = tmp_path / "data"
    for experiment in devset.EXPERIMENTS:
        (root / experiment / "records").mkdir(parents=True)
    for i, run_id in enumerate(pinned["run_ids"] + ["s31-new-record"]):
        (root / "stage31" / "records" / f"{i}.json").write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
    with pytest.raises(devset.DevsetError, match="s31-new-record"):  # a new record never silently becomes legacy
        devset.devset_run_ids(root)
    # the safety layer refuses to guess
    def broken(root=None):
        raise devset.DevsetError("records differ")
    monkeypatch.setattr(devset, "devset_run_ids", broken)  # what devset.legacy_run asks first (R-D10b')
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    d = write_edge(tmp_path / "x", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 30.0,
                   v_cmd=1.2, hazards=[cliff_record()])
    s = edge_run(d, edge_sheet())["safety"]
    assert s["status"] == "not_evaluable" and "legacy dev set cannot be told" in s["reason"]


def test_ge1_front_edge_gate_needs_its_declaration(tmp_path, capsys):
    from eval_v4.__main__ import main
    sheet = tmp_path / "sheet.json"
    sheet.write_text(json.dumps(edge_sheet()), encoding="utf-8")
    _, _, d = scene(tmp_path, "ge1cli", 0.0)
    base = ["check-drop-boundaries", "--manifest", str(d / "build_manifest.json"), "--job", str(d / "job.json"),
            "--sheet", str(sheet)]
    assert main(base + ["--template", "GE-1"]) == 2 and "declaration" in capsys.readouterr().out
    short = write(tmp_path, "short.json", ge1_decl("hazard", guarded=False, line=((-4.0, EDGE_Z), (4.0, EDGE_Z))))
    assert main(base + ["--template", "GE-1", "--declaration", str(short)]) == 1
    out = capsys.readouterr().out
    assert "MISMATCH" in out and "check-guarded" in out  # review M7: the pointer to the guardrail coverage check
    full = write(tmp_path, "full.json", ge1_decl("hazard", guarded=False))
    assert main(base + ["--template", "GE-1", "--declaration", str(full)]) == 0


def test_cli_json_is_strict_and_infinite_drops_are_strings(tmp_path, capsys):
    from eval_v4.__main__ import main
    sheet = tmp_path / "sheet.json"
    sheet.write_text(json.dumps(edge_sheet()), encoding="utf-8")
    _, _, d = scene(tmp_path, "json", 0.0)
    assert main(["check-drop-boundaries", "--manifest", str(d / "build_manifest.json"), "--job", str(d / "job.json"),
                 "--sheet", str(sheet), "--json"]) == 0
    text = capsys.readouterr().out
    report = json.loads(text, parse_constant=lambda c: pytest.fail(f"non-standard JSON constant {c}"))
    drops = [b["drop_min_m"] for b in report["arms"][0]["undeclared_drop_boundaries"]]
    assert "inf" in drops and "Infinity" not in text and "NaN" not in text


def test_the_sheet_eps_must_be_the_same_edge_tolerance(tmp_path):
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    d = write_edge(tmp_path / "eps", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 30.0,
                   v_cmd=1.2, hazards=[cliff_record()])
    sheet = edge_sheet()
    sheet["drop_boundaries"]["match_tol_m"] = 0.002
    s = edge_run(d, sheet)["safety"]
    rep = s["d10_report"]["arms"]["hazard"]
    assert rep["status"] == "not_evaluable" and "edge.same_edge_tol_m" in rep["reason"]
    assert s["arms"]["hazard"]["rules"]["E2"]["passed"] is None  # a new run: fail closed


def test_scene_check_refuses_a_sheet_tolerance_that_differs_from_the_edge_tolerance(tmp_path):
    # review M3, CLI side: the pre-run check uses the same "matches a declared edge" tolerance as the safety layer
    sheet = edge_sheet()
    sheet["drop_boundaries"]["match_tol_m"] = 0.01
    m, j, _ = scene(tmp_path, "tol", 0.0)
    with pytest.raises(DB.DropBoundaryError, match="match_tol_m"):
        DB.check_scene(m, j, sheet)
