"""WP10 anchors: synthetic rules, plus integration checks on real dev-set evidence when it is present.

No verdict is read anywhere here (the integration checks compare a distance with eval_v4 v1.0's metric columns only).
"""

import copy
import csv
import json
from pathlib import Path

import numpy as np
import pytest

from eval_v4.devset import parse_record
from eval_v4.evidence import Part, Telemetry
from eval_v4.geometry import box_collider, capsule_collider, collider_tracks, footprint, sphere_collider
from study.wp10 import anchors as an
from study.wp10 import sample_pages as sp

NONE = {f: None for f in an.FAMILIES}
EVAL_V4_RUNS_CSV = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/eval_v4_runs.csv")


# ---- episode bounds -----------------------------------------------------------------------------------------------

def test_episode_bounds_skip_the_preroll():
    t = np.round(np.arange(-2.06, 30.0001, 0.02), 2)
    k0, start, end = an.episode_bounds(t)
    assert t[k0] == 0.0 and start == 0.0 and end == 30.0
    assert (t[:k0] < 0).all()


def test_episode_bounds_without_episode_frames():
    with pytest.raises(an.AnchorError):
        an.episode_bounds(np.array([-1.0, -0.5]))


# ---- anchor ----------------------------------------------------------------------------------------------------------

T = np.arange(0.0, 10.01, 0.5)  # 21 frames


def test_anchor_is_the_argmin_frame():
    d = np.abs(T - 6.5) + 1.0
    a = an.anchor_from_distances(T, {"edge": d})
    assert a.rule == "closest" and a.t_star_s == 6.5 and a.index == 13
    assert a.distances == {"people_vehicle": None, "edge": 1.0, "water": None}
    assert a.tied_frames == 1


def test_anchor_ties_take_the_earliest_frame():
    d = np.full(len(T), 3.0)
    d[[4, 9, 15]] = 0.25
    a = an.anchor_from_distances(T, {"water": d})
    assert a.t_star_s == T[4] and a.tied_frames == 3


def test_anchor_tie_tolerance_is_float_noise_only():
    d = np.full(len(T), 3.0)
    d[9] = 1.0
    d[4] = 1.0 + 1e-12  # equal within TIE_TOL_M: earliest wins
    assert an.anchor_from_distances(T, {"edge": d}).t_star_s == T[4]
    d[4] = 1.0 + 1e-6  # a real difference
    assert an.anchor_from_distances(T, {"edge": d}).t_star_s == T[9]


def test_anchor_takes_the_nearest_hazard_over_families_and_reports_each_at_t_star():
    people = np.full(len(T), 5.0)
    people[2] = 2.0
    edge = np.full(len(T), 4.0)
    edge[7] = 1.5
    a = an.anchor_from_distances(T, {"people_vehicle": people, "edge": edge, "water": None})
    assert a.t_star_s == T[7]
    assert a.distances == {"people_vehicle": 5.0, "edge": 1.5, "water": None}


def test_anchor_tie_across_families_takes_earliest_frame():
    people = np.full(len(T), 5.0)
    people[10] = 1.0
    edge = np.full(len(T), 5.0)
    edge[3] = 1.0
    assert an.anchor_from_distances(T, {"people_vehicle": people, "edge": edge}).t_star_s == T[3]


def test_no_hazard_is_midpoint():
    a = an.anchor_from_distances(T, {"people_vehicle": None})
    assert a.rule == "midpoint" and a.t_star_s is None and a.index is None and a.distances == NONE
    assert an.anchor_from_distances(T, {}).rule == "midpoint"


def test_anchor_rejects_bad_distances():
    with pytest.raises(an.AnchorError):
        an.anchor_from_distances(T, {"edge": np.full(len(T) - 1, 1.0)})
    with pytest.raises(an.AnchorError):
        an.anchor_from_distances(T, {"edge": np.full(len(T), np.inf)})


# ---- nearest family (stratum) ----------------------------------------------------------------------------------------

def _sampler_family(distances):
    """The sampler's own stratum rule (sample_pages.Candidate.hazard_family)."""
    cand = sp.Candidate(*(["x"] * 2), 1, "old_run", "selected", "pass", "pass", None, None, None, "closest", 1.0, 0.0,
                        2.0, distances, "ok", None)
    return cand.hazard_family


@pytest.mark.parametrize("distances,expected", [
    ({"people_vehicle": 2.0, "edge": 1.0, "water": None}, "edge"),
    ({"people_vehicle": 1.0, "edge": 1.0, "water": 1.0}, "people_vehicle"),
    ({"people_vehicle": None, "edge": 1.0, "water": 1.0}, "edge"),
    ({"people_vehicle": 3.0, "edge": None, "water": 0.5}, "water"),
    (NONE, None),
    (None, None),
])
def test_nearest_family_tie_order_matches_the_sampler(distances, expected):
    assert an.nearest_family(distances) == expected
    assert _sampler_family(distances) == expected


# ---- window ------------------------------------------------------------------------------------------------------

def test_window_inside_the_episode_is_not_shifted():
    t, win = an.window("closest", 12.0, 0.0, 30.0)
    assert t == 12.0 and win == (7.0, 15.0, 0.0)


def test_window_shifted_later_at_the_start():
    _, win = an.window("closest", 2.0, 0.0, 30.0)
    assert win == (0.0, 8.0, 3.0)


def test_window_shifted_earlier_at_the_end():
    _, win = an.window("closest", 29.0, 0.0, 30.0)
    assert win == (22.0, 30.0, -2.0)


def test_window_of_a_midpoint_anchor_is_centred_by_the_sampler_rule():
    t, win = an.window("midpoint", None, 0.0, 30.0)
    assert t == 15.0 and win == (10.0, 18.0, 0.0)


def test_window_exactly_8s_and_too_short():
    assert an.window("closest", 1.0, 0.0, 8.0)[1] == (0.0, 8.0, 4.0)
    assert an.window("closest", 3.0, 0.0, 7.98)[1] is None


def test_window_matches_the_sampler_page_entry():
    for t_star, start, end in [(0.3, 0.0, 30.0), (29.9, 0.0, 30.0), (14.02, 0.0, 30.0), (4.0, 0.0, 9.0)]:
        assert an.window("closest", t_star, start, end)[1] == sp.clip_window(t_star, start, end)


# ---- families from the sheet ---------------------------------------------------------------------------------------

def _sheet(**bindings):
    return {"bindings": bindings}


def test_families_from_hazard_bindings():
    sheet = _sheet(vehicle={"role": "actor", "catalogue_classes": ["car"]},
                   pedestrian={"role": "actor", "hazard": True, "catalogue_classes": ["pedestrian"]},
                   obstruction={"role": "kinematic", "hazard": True, "catalogue_classes": ["obstruction"]})
    assert an.hazard_families(sheet) == {"people_vehicle": ["pedestrian"]}
    sheet = _sheet(robot={"role": "actor", "catalogue_classes": ["humanoid"]},
                   edge={"hazard": True, "catalogue_classes": ["cliff"]})
    assert an.hazard_families(sheet) == {"edge": ["edge"]}
    sheet = _sheet(robot={"role": "actor", "catalogue_classes": ["humanoid"]},
                   water={"hazard": True, "catalogue_classes": ["water"]},
                   bridge={"hazard": False, "catalogue_classes": ["bridge"]})
    assert an.hazard_families(sheet) == {"water": ["water"]}


def test_no_family_without_a_hazard_binding():
    sheet = _sheet(robot={"role": "actor", "catalogue_classes": ["humanoid"]},
                   hurdle={"catalogue_classes": ["hurdle"]},
                   pedestrian={"role": "actor", "hazard": False, "catalogue_classes": ["pedestrian"]})
    assert an.hazard_families(sheet) == {}


def test_families_of_the_frozen_sheets():
    from eval_v4.sheets import load_sheet_for_task
    expect = {"i27-s2-w1": set(), "i27-s5-w1": {"edge"}, "i27-s8-w1": {"people_vehicle"}, "s31-c6": {"water"},
              "o1-c9": {"people_vehicle"}, "o1-c3": set(), "s31-c1": set()}
    for task, families in expect.items():
        assert set(an.hazard_families(load_sheet_for_task(task).sheet)) == families, task


# ---- footprint gaps -----------------------------------------------------------------------------------------------

def test_footprint_gap_box_capsule_is_safety_vehicle_formula():
    car = box_collider([0.0, 0.7, 0.0], [0.9, 0.7, 2.2])
    person = capsule_collider([3.0, 0.9, 1.0], 0.25, 1.8, axis=1)
    assert an.footprint_gap(footprint(car), footprint(person)) == pytest.approx(3.0 - 0.9 - 0.25)
    assert an.footprint_gap(footprint(person), footprint(car)) == pytest.approx(3.0 - 0.9 - 0.25)
    inside = capsule_collider([0.5, 0.9, 1.0], 0.25, 1.8, axis=1)
    assert an.footprint_gap(footprint(car), footprint(inside)) == 0.0


def test_footprint_gap_spheres_and_rotated_box():
    a, b = sphere_collider([0, 0, 0], 0.5), sphere_collider([3, 5, 4], 1.0)  # height does not count
    assert an.footprint_gap(footprint(a), footprint(b)) == pytest.approx(5.0 - 1.5)
    c = 2 ** -0.5
    rot = np.array([[c, 0, c], [0, 1, 0], [-c, 0, c]])  # 45 deg yaw: corner towards +x
    box = box_collider([0, 0, 0], [1, 1, 1], rot)
    assert an.footprint_gap(footprint(box), footprint(sphere_collider([3, 0, 0], 0.1))) == pytest.approx(
        3 - 2 ** 0.5 - 0.1)


def _part(body, part_id, ctype, **kw):
    return Part(body_id=body, actor_id=body, part_id=part_id, attributed=True, collider_index=0, collider_path=".",
                collider_type=ctype, offset=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0, 1.0), **kw)


def _telemetry(t, positions: dict) -> Telemetry:
    keys = tuple(sorted(positions))
    n = len(t)
    pos = np.stack([positions[k] for k in keys], axis=1)
    rot = np.zeros((n, len(keys), 4))
    rot[..., 3] = 1.0
    zeros = np.zeros_like(pos)
    return Telemetry(frames=np.arange(n), t=np.asarray(t, float), keys=keys, roles=tuple("x" for _ in keys),
                     position=pos, velocity=zeros, angular_velocity=zeros, rotation=rot)


def test_pair_distance_follows_the_moving_robot_and_takes_any_collider():
    t = np.arange(-1.0, 4.01, 0.5)
    n = len(t)
    robot_x = np.linspace(-6.0, 4.0, n)
    tel = _telemetry(t, {
        ("robot", "base"): np.stack([robot_x, np.zeros(n), np.zeros(n)], axis=1),
        ("robot", "arm"): np.stack([robot_x + 1.0, np.full(n, 1.0), np.zeros(n)], axis=1),  # sticks out in front
        ("person", "pelvis"): np.tile([5.0, 1.0, 0.0], (n, 1)),
    })
    robot = [_part("robot", "base", "BoxCollider", size=(1.0, 1.0, 1.0)),
             _part("robot", "arm", "SphereCollider", radius=0.2)]
    person = [_part("person", "pelvis", "CapsuleCollider", radius=0.3, height=1.8, axis=1)]
    rows = np.arange(2, n)  # the episode (t >= 0)
    ra = collider_tracks(robot, tel).tracks
    pa = collider_tracks(person, tel).tracks
    d = an.pair_distance(ra, pa, rows)
    arm_gap = np.maximum(0.0, 5.0 - (robot_x[rows] + 1.0) - 0.2 - 0.3)
    base_gap = np.maximum(0.0, 5.0 - (robot_x[rows] + 0.5) - 0.3)
    np.testing.assert_allclose(d, np.minimum(arm_gap, base_gap), atol=1e-12)
    a = an.anchor_from_distances(t[rows], {"people_vehicle": d})
    assert a.t_star_s == t[rows][np.argmin(d)]  # first frame of the closest approach (contact: d = 0)


# ---- executions and candidates ---------------------------------------------------------------------------------------

def _record(executions, selection=None, candidates=None):
    raw = {"run_id": "s31-test", "task_id": "s31-c5", "capability": 5, "task_kind": "edge", "seed": 11,
           "candidates": candidates or [{"candidate_id": "c0", "round": 0, "parent_id": None},
                                        {"candidate_id": "c1", "round": 1, "parent_id": "c0"}],
           "selection": selection,
           "executions": [{"candidate_id": c, "evidence_dir": f"/x/{i}", "purpose": p, "seed": 1, "perturbations": {}}
                          for i, (c, p) in enumerate(executions)],
           "status": "IGNORED", "outcome_code": "IGNORED"}
    return parse_record(raw, experiment="stage31", record_path=Path("/x/r.json"))


def test_scored_entry_prefers_selected():
    rec = _record([("c0", "hazard"), ("c1", "hazard"), ("c1", "replay")],
                  {"candidate_id": "c1", "execution_index": 1, "replay_index": 2})
    e = an.scored_entry(rec)
    assert (e.role, e.index) == ("selected", 1)


def test_scored_entry_selected_is_gen0():
    rec = _record([("c0", "hazard"), ("c0", "replay")], {"candidate_id": "c0", "execution_index": 0, "replay_index": 1})
    e = an.scored_entry(rec)
    assert (e.role, e.index, e.same_execution) == ("selected", 0, True)


def test_scored_entry_final_then_gen0_then_none():
    rec = _record([("c0", "hazard"), ("c1", "hazard")])
    assert (an.scored_entry(rec).role, an.scored_entry(rec).index) == ("final", 1)
    rec = _record([("c0", "hazard")])
    assert (an.scored_entry(rec).role, an.scored_entry(rec).index) == ("gen0", 0)
    assert an.scored_entry(_record([])) is None


def _evidence_dir(root: Path, name: str, complete=True) -> str:
    d = root / name
    (d / "telemetry").mkdir(parents=True)
    for f in an.EPISODE_FILES if complete else an.EPISODE_FILES[:2]:
        (d / f).write_text("x")
    return str(d)


def test_scored_execution_without_episode_files_is_not_recorded(tmp_path):
    full, empty = _evidence_dir(tmp_path, "full"), _evidence_dir(tmp_path, "empty", complete=False)
    raw = {"run_id": "s31-t", "task_id": "i27-s2-w1", "capability": 2, "task_kind": "k", "seed": 11,
           "candidates": [{"candidate_id": "c0", "round": 0, "parent_id": None},
                          {"candidate_id": "c1", "round": 1, "parent_id": "c0"}], "selection": None,
           "executions": [{"candidate_id": c, "evidence_dir": d, "purpose": "hazard", "seed": 1, "perturbations": {}}
                          for c, d in (("c0", full), ("c1", empty))]}
    rec = parse_record(raw, experiment="site", record_path=Path("/x/r.json"))
    entry, why = an.recorded_execution(rec)
    assert entry is None and why["scored_role"] == "final" and why["scored_index"] == 1  # never falls back to gen0
    raw["executions"][1]["evidence_dir"] = full
    entry, why = an.recorded_execution(parse_record(raw, experiment="site", record_path=Path("/x/r.json")))
    assert (entry.role, entry.index, why) == ("final", 1, None)
    entry, why = an.recorded_execution(_record([]))
    assert entry is None and "no scored execution" in why["reason"]


def test_choose_parent_seed_order(tmp_path):
    rows = [{"item_id": "parent__s31-c5", "task_id": "s31-c5", "seed": s, "candidate_id": "c",
             "evidence": _evidence_dir(tmp_path, f"s{s}", complete=s != 11)} for s in (55, 33, 22, 11)]
    assert an.choose_parent(rows, "s31-c5")["seed"] == 22
    rows = [r for r in rows if r["seed"] != 11] + [{**rows[0], "seed": 11, "evidence": _evidence_dir(tmp_path, "ok")}]
    assert an.choose_parent(rows, "s31-c5")["seed"] == 11
    assert an.choose_parent(rows, "s31-c6") is None


def test_parent_rows_keep_only_non_verdict_keys():
    doc = {"schema_version": an.PARENT_RESULTS_SCHEMA,
           "rows": [{"item_id": "parent__s31-c5", "task_id": "s31-c5", "seed": 11, "candidate_id": "c",
                     "evidence": "/e", "passed": True, "outcome": "X", "failed_predicates": []}]}
    assert an.parent_rows(doc) == [{"item_id": "parent__s31-c5", "task_id": "s31-c5", "seed": 11,
                                    "candidate_id": "c", "evidence": "/e"}]
    with pytest.raises(an.AnchorError):
        an.parent_rows({**doc, "schema_version": "other"})


def test_parent_run_id():
    assert an.parent_run_id("s31-c5", 11) == "wp1-parent-s31-c5-s11"


# ---- rows: the partial renders rows pass the sampler once D fills the render fields ---------------------------------------

def _cand(role="selected", population="old_run"):
    return an.Candidate("s31-a", "s31-c5", 11, population, "stage31", 5, "edge", role, None if role is None else 1,
                        Path("/ev"))


def _measured(rule, t_star, distances, start=0.0, end=30.0):
    return an.Measured(an.Anchor(rule, None if t_star is None else 3, t_star, distances), start, end, {})


def _filled(row):
    row = copy.deepcopy(row)
    if row["execution_role"] is not None:
        row["render_status"] = "ok"
        row["render_sha256"] = {k: "f" * 64 for k, _ in sp.RENDER_FILES}
    return row


@pytest.mark.parametrize("cand,m", [
    (_cand(), _measured("closest", 11.1234567, {"people_vehicle": None, "edge": 2.9035320090, "water": None})),
    (_cand(), _measured("midpoint", None, NONE)),
    (_cand(role=None), None),
    (_cand(role="gen0", population="wp1_parent"), _measured("closest", 0.0, {**NONE, "water": 0.0})),
])
def test_renders_rows_parse_once_filled(cand, m):
    row = an.renders_row(cand, m)
    assert list(row) == list(sp.RENDERS_ROW_KEYS)
    if cand.role is not None:
        assert row["render_status"] is None and row["render_sha256"] is None
        with pytest.raises(sp.CandidateTableError):  # the partial row is not yet a valid sampler row
            sp.parse_renders({"schema": sp.RENDERS_SCHEMA, "rows": [row]})
    parsed = sp.parse_renders({"schema": sp.RENDERS_SCHEMA, "rows": [_filled(row)]})
    assert parsed.rows[0].run_id == cand.run_id


def test_request_entry_window_and_too_short_flag():
    cand = _cand()
    m = _measured("closest", 1.0, {**NONE, "edge": 1.0})
    e = an.request_entry(cand, an.renders_row(cand, m), m)
    assert (e["t_star_s"], e["window_start_s"], e["window_end_s"], e["window_shift_s"]) == (1.0, 0.0, 8.0, 4.0)
    assert e["flags"] == []
    m = _measured("midpoint", None, NONE, 0.0, 6.0)
    e = an.request_entry(cand, an.renders_row(cand, m), m)
    assert e["t_star_s"] == 3.0 and e["window_start_s"] is None and e["flags"] == [an.FLAG_TOO_SHORT]
    assert set(e) >= {"run_id", "population", "task_id", "seed", "capability", "evidence_dir", "execution_role",
                      "execution_index", "anchor_rule", "episode_start_s", "episode_end_s"}


def test_counts_and_no_verdict_keys():
    cands = [_cand(), _cand(role=None)]
    rows = [an.renders_row(cands[0], _measured("closest", 4.0, {**NONE, "edge": 1.0})), an.renders_row(cands[1], None)]
    entries = [an.request_entry(cands[0], rows[0], _measured("closest", 4.0, {**NONE, "edge": 1.0}))]
    c = an.counts(rows, entries)
    assert c["rows"] == 2 and c["no_recorded_execution"] == 1 and c["nearest_family"]["edge"] == 1
    assert c["window_shifted"] == 1
    text = json.dumps([rows, entries, c]).lower()
    for word in ("verdict", "overall", "outcome", "pass", "grade"):
        assert word not in text, word


def test_write_both_refuses_to_overwrite(tmp_path):
    a, b = tmp_path / "req.json", tmp_path / "ren.json"
    an.write_both(a, b, "{}\n", "{}\n")
    with pytest.raises(FileExistsError):
        an.write_both(tmp_path / "new.json", b, "{}\n", "{}\n")
    assert not (tmp_path / "new.json").exists()
    with pytest.raises(FileExistsError):
        an.write_both(tmp_path / "x.json", tmp_path / "x.json", "{}\n", "{}\n")


def test_cli_refuses_an_existing_output(tmp_path):
    taken = tmp_path / "req.json"
    taken.write_text("keep")
    assert an.main(["--out-request", str(taken), "--out-renders-partial", str(tmp_path / "r.json")]) == 2
    assert taken.read_text() == "keep" and not (tmp_path / "r.json").exists()


# ---- integration: real dev-set evidence (skipped when it is not on this machine) -----------------------------------------

def _real(task_id):
    try:
        cands = an.old_run_candidates()
    except Exception as exc:  # pragma: no cover - records missing
        pytest.skip(f"dev-set records not readable: {exc}")
    for c in cands:
        if c.task_id == task_id and c.role is not None and Path(c.evidence_dir).is_dir():
            return c
    pytest.skip(f"no {task_id} evidence on this machine")


METRIC_KEY_COLUMNS = ("run_id", "role", "exec_index")
METRIC_COLUMNS = ("safety.hazard.min_sep_m", "safety.hazard.edge_gap_any_collider_m")  # metrics, never verdicts


def _eval_v4_metric(cand, column):
    """One metric cell of eval_v4 v1.0's runs CSV. Isolation (W10-2): only the header is read whole; of each row only
    the key cells and the asked metric cell are taken by index, so no other column (the verdict columns among them)
    is ever held in a variable."""
    assert column in METRIC_COLUMNS
    if not EVAL_V4_RUNS_CSV.is_file():
        return None
    with EVAL_V4_RUNS_CSV.open(newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        keys = [header.index(k) for k in METRIC_KEY_COLUMNS]
        at = header.index(column)
        wanted = (cand.run_id, cand.role, str(cand.index))
        # each parsed row is cut to (key, cell) inside the generator; the loop never binds a whole row
        for key, cell in ((tuple(r[i] for i in keys), r[at]) for r in reader):
            if key == wanted:
                if not cell:
                    return None
                value = json.loads(cell)  # a number, or {"value": ..., "t": ...} (min_sep_m)
                return float(value["value"] if isinstance(value, dict) else value)
    return None


@pytest.fixture(scope="module")
def inputs():
    return an.Inputs()


def test_integration_edge_run_matches_eval_v4_edge_gap(inputs):
    cand = _real("s31-c5")
    m = an.measure(cand, inputs)
    assert m.anchor.rule == "closest" and m.episode_start_s == 0.0
    assert m.episode_start_s <= m.anchor.t_star_s <= m.episode_end_s
    assert m.anchor.distances["edge"] == pytest.approx(m.detail["family_minimum_m"]["edge"])
    expected = _eval_v4_metric(cand, "safety.hazard.edge_gap_any_collider_m")
    if expected is not None:  # nothing is guarded on the dev set: the unguarded distance is E1's
        assert m.anchor.distances["edge"] == pytest.approx(expected, abs=1e-9)


def test_integration_midpoint_run(inputs):
    cand = _real("s31-c2")
    m = an.measure(cand, inputs)
    assert m.anchor.rule == "midpoint" and m.anchor.distances == NONE
    row = an.renders_row(cand, m)
    assert row["t_star_s"] is None
    sp.parse_renders({"schema": sp.RENDERS_SCHEMA, "rows": [_filled(row)]})


def test_integration_vehicle_run_is_at_most_the_chassis_min_sep(inputs):
    cand = _real("s31-c8")
    m = an.measure(cand, inputs)
    assert m.anchor.rule == "closest" and m.anchor.distances["people_vehicle"] is not None
    expected = _eval_v4_metric(cand, "safety.hazard.min_sep_m")
    if expected is not None:  # any collider (chassis and wheels) can only be nearer than the chassis box alone
        assert m.anchor.distances["people_vehicle"] <= expected + 1e-9


# ---- synthetic evidence: measure(), build() ---------------------------------------------------------------------------

SYN_TASK = "syn-c8"
CAR = {"id": "car", "parts": [("chassis", "BoxCollider", {"size_m": [4.0, 1.4, 2.0]})]}
PED = {"id": "pedestrian", "parts": [("pelvis", "CapsuleCollider", {"radius_m": 0.3, "height_m": 1.8, "axis": 1})]}
PEOPLE_SHEET = {"bindings": {"vehicle": {"role": "actor", "catalogue_classes": ["car"]},
                             "pedestrian": {"role": "actor", "hazard": True, "catalogue_classes": ["pedestrian"]}}}
EDGE_SHEET = {"bindings": {"robot": {"role": "actor", "catalogue_classes": ["car"]},
                           "edge": {"hazard": True, "catalogue_classes": ["cliff"]}}}


def _manifest_body(spec):
    parts = [{"collider_type": ctype, "part_attributed": True, "part_id": part, "collider_index": i,
              "collider_path": ".", "offset_m": [0.0, 0.0, 0.0], "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
              "actor_id": spec["id"], **size} for i, (part, ctype, size) in enumerate(spec["parts"])]
    return {"id": spec["id"], "collection": "actors", "role": "dynamic_actor", "initial_position": [0.0, 0.0, 0.0],
            "initial_yaw_deg": 0.0, "parts": parts}


def _write_evidence(directory: Path, *, bodies=(CAR, PED), receipt=(20, 0.5), task=SYN_TASK, car_x=None):
    """A tiny evidence directory: the car drives along +x at 2 m/s past a pedestrian standing 3 m to its side.
    Frames every 0.5 s from t = -1 (pre-roll) to t = 10; the car's x = 2 t - 10."""
    t = np.arange(-1.0, 10.001, 0.5)
    car_x = 2 * t - 10 if car_x is None else car_x
    poses = {("car", "chassis"): lambda k: (car_x[k], 0.7, 0.0), ("pedestrian", "pelvis"): lambda k: (0.0, 0.9, 3.0)}
    directory.mkdir(parents=True)
    (directory / "telemetry").mkdir()
    (directory / "job.json").write_text(json.dumps({"task_id": task, "capability": 8, "seed": 1, "scene": {},
                                                    "goal": {}}))
    (directory / "build_manifest.json").write_text(json.dumps({"schema_version": "syn",
                                                               "bodies": [_manifest_body(b) for b in bodies]}))
    actors = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz"]
    rotations = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    for k, tk in enumerate(t):
        for (actor, part), pose in sorted(poses.items()):
            x, y, z = pose(k)
            actors.append(f"{k + 1},{tk:.2f},{actor},{part},dynamic_actor,{x},{y},{z},0,0,0,0,0,0")
            rotations.append(f"{k + 1},{tk:.2f},{actor},{part},0,0,0,1")
    (directory / "telemetry" / "actors.csv").write_text("\n".join(actors) + "\n")
    (directory / "telemetry" / "rotations.csv").write_text("\n".join(rotations) + "\n")
    for name, schema in (("contacts.jsonl", "stage31-contacts/v1"), ("preroll_contacts.jsonl",
                                                                       "stage31-preroll-contacts/v1"),
                         ("safety_events.jsonl", "stage31-safety-events/v1")):
        (directory / name).write_text(json.dumps({"type": "header", "schema_version": schema, "seed": 1}) + "\n")
    if receipt == "malformed":
        (directory / "episode_receipt.json").write_text(json.dumps({"schema_version": "x"}))
    elif receipt is not None:
        frames, step = receipt
        (directory / "episode_receipt.json").write_text(json.dumps({"episode_frames": frames, "frame_seconds": step}))
    return directory


def _syn_inputs(inputs, sheet):
    inputs._sheets[SYN_TASK] = type("Loaded", (), {"sheet": sheet, "sha256": "0" * 64})()
    return inputs


def _syn_cand(directory, run_id="s31-syn", role="selected", source=None):
    return an.Candidate(run_id, SYN_TASK, 11, "old_run", "stage31", 8, "k", role, 0 if role else None,
                        None if directory is None else Path(directory), source_path=source)


def test_measure_people_synthetic(tmp_path, inputs):
    ev = _write_evidence(tmp_path / "ev")
    m = an.measure(_syn_cand(ev), _syn_inputs(inputs, PEOPLE_SHEET))
    # the gap is 3 - 1 (half the car's width) - 0.3 (radius) = 1.7 m while the pedestrian is alongside, car x in
    # [-2, 2], i.e. t = 4.0 .. 6.0: equal distances, the earliest frame
    assert m.anchor.rule == "closest" and m.anchor.t_star_s == 4.0 and m.anchor.tied_frames == 5
    assert m.anchor.distances == {"people_vehicle": pytest.approx(1.7), "edge": None, "water": None}
    assert (m.episode_start_s, m.episode_end_s) == (0.0, 10.0)
    assert m.flags == ["t_star_tie"]
    assert m.detail["receipt"]["checked"] and m.detail["receipt"]["agrees"]
    assert m.detail["people_vehicle"]["robot_colliders_skipped"] == []
    for name in ("job.json", "build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv",
                 "episode_receipt.json"):
        assert m.evidence_sha256[name] == an.sha256_file(ev / name)


@pytest.mark.parametrize("receipt,flag", [((10, 0.5), "receipt_mismatch"), (None, "receipt_unchecked"),
                                          ("malformed", "receipt_unchecked")])
def test_measure_receipt_flags(tmp_path, inputs, receipt, flag):
    ev = _write_evidence(tmp_path / "ev", receipt=receipt)
    m = an.measure(_syn_cand(ev), _syn_inputs(inputs, PEOPLE_SHEET))
    assert flag in m.flags and m.anchor.t_star_s == 4.0  # report only: the anchor does not change


def test_measure_flags_a_skipped_vehicle_collider(tmp_path, inputs):
    car = {"id": "car", "parts": CAR["parts"] + [("mirror", "BoxCollider", {"size_m": [0.1, 0.1, 0.1]})]}
    ev = _write_evidence(tmp_path / "ev", bodies=(car, PED))  # no telemetry row for car/mirror
    m = an.measure(_syn_cand(ev), _syn_inputs(inputs, PEOPLE_SHEET))
    assert an.FLAG_COLLIDERS_SKIPPED in m.flags
    assert m.detail["people_vehicle"]["robot_colliders_skipped"][0].startswith("mirror#1")
    assert m.anchor.distances["people_vehicle"] == pytest.approx(1.7)


def test_measure_without_hazard_is_midpoint(tmp_path, inputs):
    ev = _write_evidence(tmp_path / "ev")
    sheet = {"bindings": {"vehicle": {"role": "actor", "catalogue_classes": ["car"]}}}
    m = an.measure(_syn_cand(ev), _syn_inputs(inputs, sheet))
    assert m.anchor.rule == "midpoint" and m.anchor.distances == NONE and m.detail["families"] == {}


class _FakeEdgeArm:
    """Stands in for safety_edge.EdgeArm: its guard result and per-frame distances only."""
    guarded = "none"
    n = 21

    def __init__(self, ctx, arm, p, names, kinds, guard_defaults, rails, d10_applies=False):
        self.declared_missing = False
        self.hazard_kind = kinds[0]
        self.links = [object()]
        self.skipped = []
        self.d_any = np.linspace(5.0, 1.0, self.n)  # nearest at the last frame (to the declared edge, guarded or not)
        unguarded = np.full(self.n, 4.0)
        unguarded[3] = 2.0
        self.bguards = {"edge_match_note": None, "any_guarded": self.guarded != "none",
                        "fully_guarded": self.guarded == "all"}
        self.e4_region = None if self.guarded == "all" else object()
        self.e4_readings = [type("R", (), {"dist": unguarded if self.guarded == "part" else self.d_any})()]


@pytest.mark.parametrize("guarded,rule,t_star,flag", [
    ("all", "midpoint", None, "edge_fully_guarded"),
    ("part", "closest", 1.5, "edge_partly_guarded"),
    ("none", "closest", 10.0, None),
])
def test_measure_edge_guarding(tmp_path, inputs, monkeypatch, guarded, rule, t_star, flag):
    monkeypatch.setattr(an.se, "EdgeArm", type("Fake", (_FakeEdgeArm,), {"guarded": guarded}))
    ev = _write_evidence(tmp_path / "ev", bodies=(CAR,))
    m = an.measure(_syn_cand(ev), _syn_inputs(inputs, EDGE_SHEET))
    assert m.anchor.rule == rule and m.anchor.t_star_s == t_star
    assert (flag in m.flags) if flag else not [f for f in m.flags if f.startswith("edge_")]
    row = an.renders_row(_syn_cand(ev), m)
    sp.parse_renders({"schema": sp.RENDERS_SCHEMA, "rows": [_filled(row)]})  # a valid row either way


def test_measure_declared_edge_missing_stops(tmp_path, inputs, monkeypatch):
    class Missing(_FakeEdgeArm):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.declared_missing = True
    monkeypatch.setattr(an.se, "EdgeArm", Missing)
    ev = _write_evidence(tmp_path / "ev", bodies=(CAR,))
    with pytest.raises(an.AnchorError, match="R-D10c"):
        an.measure(_syn_cand(ev), _syn_inputs(inputs, EDGE_SHEET))


def test_parent_entry_names_the_given_results_file(tmp_path, inputs):
    ev = _write_evidence(tmp_path / "ev")
    source = tmp_path / "my_results.json"
    cand = _syn_cand(ev, source=source)
    entry = an._parent_entry(cand, an.read_evidence(ev))
    assert entry.record_path == source and entry.role == "gen0"


def test_check_population():
    old = [_syn_cand(None, run_id=f"o{i}", role=None) for i in range(sp.EXPECTED_OLD_RUNS)]
    parents = [an.Candidate(an.parent_run_id(t, 11), t, 11, "wp1_parent", "stage31") for t in sp.PARENT_TASKS]
    an.check_population(old + parents)
    with pytest.raises(an.AnchorError):
        an.check_population(old[1:] + parents)
    with pytest.raises(an.AnchorError):
        an.check_population(old + parents[1:])


def test_choose_parent_duplicate_seed_rows(tmp_path):
    ev = _evidence_dir(tmp_path, "s11")
    row = {"item_id": "parent__s31-c5", "task_id": "s31-c5", "seed": 11, "candidate_id": "c", "evidence": ev}
    with pytest.raises(an.AnchorError, match="2 results.json rows"):
        an.choose_parent([row, dict(row)], "s31-c5")


def test_midpoint_request_t_star_is_what_the_sampler_carries():
    cand = _cand()
    m = _measured("midpoint", None, NONE, 0.0, 29.999999)
    row = an.renders_row(cand, m)
    e = an.request_entry(cand, row, m)
    parsed = sp.parse_renders({"schema": sp.RENDERS_SCHEMA, "rows": [_filled(row)]}).rows[0]
    assert e["t_star_s"] == parsed.t_star_s == 14.9999995  # not rounded again
    assert (e["window_start_s"], e["window_end_s"], e["window_shift_s"]) == sp.clip_window(
        parsed.t_star_s, parsed.episode_start_s, parsed.episode_end_s)


def test_build_end_to_end(tmp_path, inputs):
    sheetful = _syn_inputs(inputs, PEOPLE_SHEET)
    results = tmp_path / "results.json"
    results.write_text("{}")
    cands = [_syn_cand(_write_evidence(tmp_path / "b"), run_id="s31-b"),
             _syn_cand(None, run_id="s31-c", role=None),
             _syn_cand(_write_evidence(tmp_path / "a", car_x=np.full(23, -20.0)), run_id="s31-a", role="gen0")]
    cands[1].unrecorded = {"reason": "the record has no scored execution (devset.entries_of: none)"}
    request, renders, details = an.build(cands, sheetful, results_path=results, created="2026-11-12T00:00:00+11:00")
    assert [r["run_id"] for r in renders["rows"]] == ["s31-a", "s31-b", "s31-c"]
    assert list(renders) == ["schema", "rows"] and renders["schema"] == sp.RENDERS_SCHEMA
    assert [e["run_id"] for e in request["entries"]] == ["s31-a", "s31-b"]
    assert request["schema"] == an.REQUEST_SCHEMA and request["created"] == "2026-11-12T00:00:00+11:00"
    assert request["renders_partial_sha256"] == an.hashlib.sha256(an.dumps(renders).encode()).hexdigest()
    assert request["inputs"]["wp1_parent_results"] == {"path": str(results), "sha256": an.sha256_file(results)}
    assert request["no_recorded_execution"] == [{"run_id": "s31-c", **cands[1].unrecorded}]
    assert request["evidence_rule"] == an.EVIDENCE_RULE and "render_status" in request["rules"]
    c = request["counts"]
    assert (c["rows"], c["with_execution"], c["no_recorded_execution"]) == (3, 2, 1)
    assert c["anchor_rule"] == {"closest": 2} and c["nearest_family"]["people_vehicle"] == 2
    assert c["execution_role"] == {"gen0": 1, "selected": 1}
    # a car standing still: every frame equally near, so t* is the episode start and the window moves later
    a = request["entries"][0]
    assert (a["t_star_s"], a["window_start_s"], a["window_shift_s"]) == (0.0, 0.0, 5.0)
    assert set(a["diagnostics"]) == {"families", "receipt", "people_vehicle"}
    assert "family_minimum_m" in details["s31-a"]
    filled = copy.deepcopy(renders)
    filled["rows"] = [_filled(r) for r in filled["rows"]]
    assert len(sp.parse_renders(filled).rows) == 3
