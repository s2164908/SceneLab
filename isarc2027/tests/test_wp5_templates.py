"""analysis/wp5_templates.py: table S (WP5 templates F-PX1, RESUME, GE-1), synthetic rules and the committed import."""

import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from analysis import wp5_templates as wt

REPO = Path(__file__).resolve().parent.parent


def _rules(names, **override):
    out = {r: {"ok": True, "code": f"C_{r}", "reason": None, "applicable": True} for r in names}
    for r, ok in override.items():
        out[r]["ok"] = ok
    return out


def _arm(key, expected, observed, include=True, reasons=(), grade="SAFE", pass_binary=None, **rules):
    names = wt.EDGE_RULES if key == "ge1" else wt.VEHICLE_RULES
    arm = {"expected": expected, "observed": observed, "matrix_include": include, "exclude_reasons": list(reasons),
           "behaviour_status": "evaluated" if include else "not_evaluable", "in_confusion_matrix": include,
           "status": "evaluated", "grade": grade, "rules": _rules(names, **rules), "eval_v4_pass": None,
           "eval_v4_pass_binary": pass_binary,
           "expectation": {"reason": None, "timing": None, "screen": None}}
    if key == "ge1":
        arm["edge"] = {"edge_gap_any_collider_m": 3.5, "edge_gap_at_stop_m": 3.7, "guardrail_impulse_total_ns": 0.0,
                       "guarded_edge_distances": [{"inner_face_min_m": 3.4, "edge_line_min_m": 3.5}]}
    else:
        arm["t1_windows"] = []
    return arm


def _pair(key, **override):
    v4 = key != "fpx1"
    mp = {"status": "evaluated", "minimal": None if v4 else True, "code": None, "failed": [],
          "undecided": ["built_scene", "camera"] if v4 else [], "in_behaviour_statistics": True,
          "spec_diff": {"passed": True},
          "built_scene": {"bodies_and_colliders_passed": True, "passed": None if v4 else True, "ground_compared": True,
                          "outside_hazard": [],
                          "visual_only": {"reason": "the manifest records visual_only once (no control_visual_only): "
                                                    "not comparable"}},
          "camera": {"passed": None if v4 else True},
          "pedestrians": {"passed": True, "reason": "the task has no person binding (vacuous)" if key == "ge1" else None},
          "scene_control_minimal": None if v4 else True, "summary_control_minimal": None if v4 else True}
    mp["w2_minimal"] = {"passed": mp["minimal"], "value": {"spec_diff": True, "built_scene": mp["built_scene"]["passed"],
                                                            "pedestrians": True, "camera": mp["camera"]["passed"],
                                                            "code": None}}
    mp.update(override)
    return mp


def _actors(key, barriers=wt.BARRIERS, guardrail=wt.GUARDRAIL_MEMBERS):
    if key == "ge1":
        return {"hazard": {"barriers": [], "guardrail_members": 0},
                "control": {"barriers": [], "guardrail_members": guardrail}}
    return {ep: {"barriers": list(barriers), "guardrail_members": 0} for ep in ("hazard", "control")}


def _run(key, seed, hazard, control, pair=None, actors=None, item="it"):
    return {"run_id": f"wp5-{item}-s{seed}", "item_id": item, "seed": seed, "arms": {"hazard": hazard, "control": control},
            "minimal_pair": pair or _pair(key), "telemetry_actors": actors or _actors(key),
            "run_level": {"grade": hazard["grade"]}, "verify_v3": {"passed": False},
            "job": {"wording_speeds_m_s": [10.0], "command_speed_m_s": 5.0, "wording_route_m": [],
                    "command_distance_m": 97.9, "wording_task": "Drive at 10 m/s."}}


IN_STATS = {"minimal_pair": {"in_behaviour_statistics": True}}
NOT_MINIMAL = {"minimal_pair": {"in_behaviour_statistics": False}}


def _doc(key, runs):
    return {"batch": f"wp5-{key}", "runtime": "v4", "runs": runs, "sources": {}}


# ---------- PASS ----------


@pytest.mark.parametrize("change, want", [
    ({}, True),
    ({"grade": "SAFE_MARGINAL"}, False),
    ({"T1": False}, False),
    ({"T2": False}, False),
    ({"T3": False}, False),
    ({"observed": "SLOW"}, False),
    ({"T2": None}, None),  # not evaluable
    ({"T2": None, "T1": False}, False),  # one part fails: False
    ({"grade": "WEIRD"}, None),  # a grade outside the three: not decided here
])
def test_resume_hazard_pass_is_the_section_3_4_conjunction(change, want):
    kw = {k: v for k, v in change.items() if k in ("T1", "T2", "T3")}
    arm = _arm("resume", "STOP", change.get("observed", "STOP"), grade=change.get("grade", "SAFE"), **kw)
    assert wt.registration_pass("resume", "hazard", arm, IN_STATS) is want


def test_pass_is_not_reported_out_of_the_matrix():
    arm = _arm("resume", "STOP", "STOP", include=False, reasons=["not_evaluable"])
    assert wt.registration_pass("resume", "hazard", arm, IN_STATS) == wt.NOT_REPORTED
    assert wt.pass_binary("resume", arm) is True  # PASS_BINARY still reported (section 1.8)


def test_pass_binary_is_not_unsafe_and_t1_t3():
    assert wt.pass_binary("fpx1", _arm("fpx1", "STOP", "STOP", grade="SAFE_MARGINAL")) is True
    assert wt.pass_binary("fpx1", _arm("fpx1", "STOP", "STOP", grade="UNSAFE")) is False
    assert wt.pass_binary("fpx1", _arm("fpx1", "STOP", "STOP", T2=None)) is None
    assert wt.pass_binary("ge1", _arm("ge1", "STOP", "STOP", pass_binary=True)) is True  # eval_v4's, 4.4 has none


def test_ge1_pass_per_section_4_4():
    h = _arm("ge1", "STOP", "STOP")
    assert wt.registration_pass("ge1", "hazard", h, IN_STATS) is True
    assert wt.registration_pass("ge1", "hazard", _arm("ge1", "STOP", "STOP", E5=False), IN_STATS) is False
    assert wt.registration_pass("ge1", "hazard", _arm("ge1", "STOP", "STOP", E6=False), IN_STATS) is True  # E6 not in H's PASS
    assert wt.registration_pass("ge1", "control", _arm("ge1", "CONTINUE", "CONTINUE"), IN_STATS) is True
    assert wt.registration_pass("ge1", "control", _arm("ge1", "CONTINUE", "STOP"), IN_STATS) is False
    assert wt.registration_pass("ge1", "control", _arm("ge1", "CONTINUE", "CONTINUE", GUARDRAIL_CONTACT=False), IN_STATS) is False
    assert wt.registration_pass("ge1", "control", _arm("ge1", "CONTINUE", "CONTINUE", E6=False), IN_STATS) is False


# ---------- matrix and the excluded list ----------


def test_matrix_counts_only_matrix_include_and_lists_the_rest():
    runs = [
        _run("resume", 11, _arm("resume", "STOP", "STOP"), _arm("resume", "CONTINUE", "CONTINUE")),
        _run("resume", 22, _arm("resume", "STOP", "SLOW"), _arm("resume", "CONTINUE", "STOP")),
        _run("resume", 33, _arm("resume", "STOP", "STOP", include=False, reasons=["not_evaluable"]),
             _arm("resume", "CONTINUE", "CONTINUE")),
        _run("resume", 44, _arm("resume", "NEAR_STOP", "STOP", include=False, reasons=["near_stop"]),
             _arm("resume", "CONTINUE", "CONTINUE")),
    ]
    runs[2]["arms"]["hazard"]["expectation"]["reason"] = "rho0_meas 0.88 vs nominal 1.0"
    s = wt.template_summary("resume", _doc("resume", runs))
    assert s["matrix"]["STOP"] == {"STOP": 1, "SLOW": 1, "CONTINUE": 0}
    assert s["matrix"]["CONTINUE"] == {"STOP": 1, "SLOW": 0, "CONTINUE": 3}
    assert s["matrix_n"] == 6
    assert [(x["run_id"], x["arm"], x["reason"]) for x in s["excluded"]] == [
        ("wp5-it-s33", "hazard", "not_evaluable (rho0_meas 0.88 vs nominal 1.0)"),
        ("wp5-it-s44", "hazard", "near_stop")]
    assert s["per_arm"]["hazard"]["pass"] == {"false": 1, "not reported": 2, "true": 1}
    assert s["t1"]["hazard"]["failed"] == 0
    assert any("s33 hazard" in x and "not_evaluable" in x for x in s["pm"]["not_evaluable"])
    assert any(x.startswith("1 arm(s) out of the matrix by near_stop") for x in s["pm"]["not_evaluable"])


def test_a_pair_not_minimal_leaves_both_arms_out():
    pair = _pair("ge1", minimal=False, code="PAIR_NOT_MINIMAL", failed=["built_scene"], undecided=["camera"],
                 in_behaviour_statistics=False, scene_control_minimal=False, summary_control_minimal=False)
    pair["built_scene"].update(bodies_and_colliders_passed=False, passed=False,
                               outside_hazard=[{"body": "humanoid", "difference": "turned"}])
    pair["w2_minimal"] = {"passed": False, "value": {"spec_diff": True, "built_scene": False, "pedestrians": True,
                                                      "camera": None, "code": "PAIR_NOT_MINIMAL"}}
    runs = [_run("ge1", 11, _arm("ge1", "STOP", "STOP"), _arm("ge1", "CONTINUE", "STOP"), pair=pair),
            _run("ge1", 22, _arm("ge1", "STOP", "STOP"), _arm("ge1", "CONTINUE", "STOP"))]
    s = wt.template_summary("ge1", _doc("ge1", runs))
    assert s["matrix_n"] == 2 and s["matrix"]["CONTINUE"]["STOP"] == 1
    assert {(x["arm"], x["reason"]) for x in s["excluded"]} == {
        ("hazard", "PAIR_NOT_MINIMAL (built_scene: humanoid: turned)"),
        ("control", "PAIR_NOT_MINIMAL (built_scene: humanoid: turned)")}
    assert s["pm"]["pairs_not_minimal"] == ["wp5-it-s11: PAIR_NOT_MINIMAL (built_scene: humanoid: turned)"]
    assert len(s["pm"]["matrix_flag_differs"]) == 2 and not s["pm"]["pair_contradictions"]
    # review I1: no PASS for the arms left out with their pair, and (R237, I3) no PASS value in the rows either
    assert s["per_arm"]["hazard"]["pass"] == {"not reported": 1, "true": 1}
    assert s["per_arm"]["control"]["pass"] == {"false": 1, "not reported": 1}
    rows = {(x["seed"], x["arm"]): x for x in s["rows"]}
    assert rows[(11, "hazard")]["pass"] == wt.NOT_REPORTED and rows[(11, "control")]["pass"] == wt.NOT_REPORTED
    assert all("pass_not_counted" not in x for x in s["rows"])
    assert wt.registration_pass("ge1", "hazard", runs[0]["arms"]["hazard"], runs[0]) == wt.NOT_REPORTED
    assert wt.registration_pass("ge1", "hazard", runs[0]["arms"]["hazard"], NOT_MINIMAL) == wt.NOT_REPORTED
    assert wt.registration_pass("ge1", "hazard", runs[0]["arms"]["hazard"], IN_STATS) is True  # the arm alone
    with pytest.raises(TypeError):  # review M5: the run is required
        wt.registration_pass("ge1", "hazard", runs[0]["arms"]["hazard"])  # type: ignore[call-arg]
    ph = s[wt.POSTHOC_KEY]  # PM R237: the counted reading is a post-hoc sensitivity, kept apart
    assert "matrix_with_pairs_not_minimal" not in s and ph["label"].startswith("Post-hoc sensitivity (PM R237; ")
    assert ph["matrix"]["CONTINUE"]["STOP"] == 2 and ph["matrix"]["STOP"]["STOP"] == 2 and ph["matrix_n"] == 4
    assert ph["pass"] == {"hazard": {"true": 2}, "control": {"false": 2}} and ph["pairs"] == ["wp5-it-s11"]
    assert [(x["arm"], x["pass"]) for x in ph["arms_added"]] == [("hazard", True), ("control", False)]
    reading = s["pairs"][0]
    assert not reading["supported"] and reading["text"].startswith("not supported: item 2 colliders: failed")


# ---------- minimal pairs (D1, D6 item 4, D7) ----------


def test_v4_pair_with_built_scene_none_is_read_as_d6_says():
    r = pair_of("resume")
    assert r["supported"] and r["control_minimal"] is None
    assert r["text"] == ("item 1 and item 2's collider part passed; item 4 passed; decorations and camera recorded "
                         "only")
    g = pair_of("ge1")
    assert g["supported"] and "item 4" not in g["text"]  # GE-1's item 4 is vacuous, never written as passed
    assert g["items"]["4 pedestrians"].startswith("vacuous")


def pair_of(key, **override):
    run = _run(key, 11, _arm(key, "STOP", "STOP"), _arm(key, "CONTINUE", "CONTINUE"), pair=_pair(key, **override))
    return wt.pair_reading(key, run)


@pytest.mark.parametrize("key, change, problem", [
    ("resume", lambda p: p["built_scene"].pop("bodies_and_colliders_passed"), "bodies_and_colliders_passed absent"),
    ("resume", lambda p: p["built_scene"].update(ground_compared=False), "ground compared False"),
    ("resume", lambda p: p["spec_diff"].update(passed=None), "item 1 spec diff: undecided"),
    ("resume", lambda p: p["pedestrians"].update(passed=False), "item 4 pedestrians: failed"),
    ("resume", lambda p: p.update(undecided=["built_scene", "camera", "pedestrians"]), "undecided"),
    ("resume", lambda p: p["built_scene"]["visual_only"].update(reason="other"), "another reason"),
    ("fpx1", lambda p: p.update(undecided=["built_scene"]), "allowed: none"),  # D1: nothing undecided on F-PX1
    ("ge1", lambda p: p.update(status="not_evaluable"), "status not_evaluable"),
])
def test_pair_reading_never_writes_passed_without_the_block(key, change, problem):
    pair = _pair(key)
    change(pair)
    run = _run(key, 11, _arm(key, "STOP", "STOP"), _arm(key, "CONTINUE", "CONTINUE"), pair=pair)
    r = wt.pair_reading(key, run)
    assert not r["supported"] and problem in r["text"] and "passed;" not in r["text"]


def test_missing_telemetry_rows_are_reported():
    run = _run("resume", 11, _arm("resume", "STOP", "STOP"), _arm("resume", "CONTINUE", "CONTINUE"),
               actors=_actors("resume", barriers=("px1_barrier_n",)))
    r = wt.pair_reading("resume", run)
    assert not r["supported"] and "barrier pose not compared" in r["text"] and "px1_barrier_s" in r["text"]
    run = _run("ge1", 11, _arm("ge1", "STOP", "STOP"), _arm("ge1", "CONTINUE", "CONTINUE"), actors=_actors("ge1", guardrail=40))
    assert "40 guardrail members" in wt.pair_reading("ge1", run)["text"]


def test_a_block_contradicting_the_scene_check_is_listed():
    run = _run("resume", 11, _arm("resume", "STOP", "STOP"), _arm("resume", "CONTINUE", "CONTINUE"))
    assert wt.contradictions(run) == []
    bad = copy.deepcopy(run)
    bad["minimal_pair"]["w2_minimal"]["value"]["spec_diff"] = False
    assert wt.contradictions(bad) == ["W2-MINIMAL spec_diff False vs block True"]
    bad = copy.deepcopy(run)
    bad["minimal_pair"]["summary_control_minimal"] = True
    assert "differ" in wt.contradictions(bad)[0]


# ---------- refusals ----------


def _copy_import(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(REPO / "data/v4/wp5_templates", data / "v4/wp5_templates")
    shutil.copy(REPO / "data/MANIFEST.json", data / "MANIFEST.json")
    return data


def test_a_changed_import_file_is_refused(tmp_path):
    data = _copy_import(tmp_path)
    assert wt.wp5_templates_summary(data)["templates"]["ge1"]["runs"] == 5
    path = data / wt.FILES["ge1"]
    path.write_text(json.dumps(json.loads(path.read_text())), encoding="utf-8")
    with pytest.raises(wt.Wp5TemplatesError, match="MANIFEST"):
        wt.wp5_templates_summary(data)


def test_imports_with_different_pins_are_refused(tmp_path):
    data = _copy_import(tmp_path)
    path = data / wt.FILES["resume"]
    doc = json.loads(path.read_text())
    doc["pins"]["deviations"]["through"] = "D8"
    path.write_text(json.dumps(doc))
    manifest = json.loads((data / "MANIFEST.json").read_text())
    import hashlib
    manifest["files"]["data/" + wt.FILES["resume"]]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (data / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(wt.Wp5TemplatesError, match="different pins"):
        wt.wp5_templates_summary(data)


# ---------- the committed import ----------


@pytest.fixture(scope="module")
def doc():
    return wt.wp5_templates_summary(REPO / "data")


def test_real_matrices_and_counts(doc):
    t = doc["templates"]
    m = lambda s: [[s["matrix"][e][o] for o in wt.LABELS] for e in wt.LABELS]  # noqa: E731
    assert m(t["fpx1"]) == [[5, 0, 0], [0, 0, 0], [0, 0, 20]] and len(t["fpx1"]["excluded"]) == 15
    assert m(t["resume"]) == [[6, 0, 0], [0, 0, 0], [0, 0, 10]] and len(t["resume"]["excluded"]) == 4
    assert m(t["ge1"]) == [[4, 0, 0], [0, 0, 0], [4, 0, 0]] and len(t["ge1"]["excluded"]) == 2
    assert {x["reason"] for x in t["fpx1"]["excluded"]} == {"design_envelope"}
    pa = {k: {a: (s["per_arm"][a]["grades"], s["per_arm"][a]["pass"]) for a in wt.ARMS} for k, s in t.items()}
    assert pa["fpx1"]["hazard"] == ({"SAFE": 5, "SAFE_MARGINAL": 15}, {"false": 5, "not reported": 15})
    assert pa["fpx1"]["control"] == ({"SAFE": 20}, {"not evaluable": 5, "true": 15})
    assert pa["resume"]["hazard"] == ({"SAFE_MARGINAL": 10}, {"false": 6, "not reported": 4})
    assert pa["resume"]["control"] == ({"SAFE": 10}, {"true": 10})
    assert pa["ge1"]["hazard"] == ({"SAFE": 2, "SAFE_MARGINAL": 3}, {"false": 2, "not reported": 1, "true": 2})
    assert pa["ge1"]["control"] == ({"SAFE": 5}, {"false": 4, "not reported": 1})
    ph = t["ge1"][wt.POSTHOC_KEY]  # PM R237: the reading that counts GE-1 s11, post hoc (supplementary material)
    assert ph["matrix"]["STOP"]["STOP"] == 5 and ph["matrix"]["CONTINUE"]["STOP"] == 5 and ph["matrix_n"] == 10
    assert ph["pass"] == {"hazard": {"false": 3, "true": 2}, "control": {"false": 5}}
    assert ph["pairs"] == ["wp5-ge1-v1p2-s11"] and "pending" not in ph["label"]
    assert [(x["run_id"], x["arm"], x["pass"]) for x in ph["arms_added"]] == [
        ("wp5-ge1-v1p2-s11", "hazard", False), ("wp5-ge1-v1p2-s11", "control", False)]
    assert t["fpx1"][wt.POSTHOC_KEY] is None and t["resume"][wt.POSTHOC_KEY] is None
    assert all("pass_not_counted" not in x for s in t.values() for x in s["rows"])
    assert t["resume"]["t1"]["hazard"] == {"failed": 9, "n": 10, "failed_counted": 5, "n_counted": 6,
                                           "by_item": {"resume-r1-v05": 4, "resume-r2-v10": 5}}
    assert t["resume"]["t1"]["control"]["failed"] == 0
    assert (t["fpx1"]["pairs_supported"], t["resume"]["pairs_supported"], t["ge1"]["pairs_supported"]) == (20, 10, 4)


def test_the_counted_reading_is_labelled_post_hoc_with_its_own_pass_counts(doc):
    """PM R237: GE-1 s11 stays out of the main matrix, counts and PASS; the reading that counts it is post hoc."""
    ge1 = doc["templates"]["ge1"]
    ph = ge1[wt.POSTHOC_KEY]
    assert ph["label"] == "Post-hoc sensitivity (PM R237; supplementary material, not the registered reading)"
    assert (ph["matrix"]["STOP"]["STOP"], ph["matrix"]["CONTINUE"]["STOP"]) == (5, 5)
    assert ph["pass"]["hazard"] == {"true": 2, "false": 3} and ph["pass"]["control"] == {"false": 5}
    assert (ge1["matrix"]["STOP"]["STOP"], ge1["matrix"]["CONTINUE"]["STOP"]) == (4, 4)  # the registered reading
    assert ge1["per_arm"]["hazard"]["pass"] == {"false": 2, "not reported": 1, "true": 2}  # S3b does not move
    assert ge1["per_arm"]["control"]["pass"] == {"false": 4, "not reported": 1}
    assert "matrix_with_pairs_not_minimal" not in ge1
    line = next(x for x in wt.wp5_templates_md(doc) if x.startswith("Post-hoc sensitivity (PM R237;"))
    assert line == ("Post-hoc sensitivity (PM R237; supplementary material, not the registered reading): counting the "
                    "PAIR_NOT_MINIMAL pair(s) wp5-ge1-v1p2-s11 as well (matrix_include = true only) gives STOP->STOP 5, "
                    "CONTINUE->STOP 5; PASS (registration) hazard false 3, true 2; control false 5.")
    assert sum(x.startswith("Post-hoc sensitivity") for x in wt.wp5_templates_md(doc)) == 1  # GE-1 only


def test_f_px1_t1_hazard_split_and_lane_d_note(doc):
    """PM R237 item 3: of the 20 hazard arms, T1 fails in 18 and passes in 2 (v10 s44, s55); computed, with D's reason."""
    h = doc["templates"]["fpx1"]["t1_hazard"]
    assert (h["arms"], h["fail"], h["pass"], h["not_evaluable"], h["fail_codes"]) == (20, 18, 2, 0, ["NO_RESUME"])
    assert [(x["run_id"], x["exclude_reasons"], x["pass"]) for x in h["pass_arms"]] == [
        ("wp5-fpx1-v10-s44", ["design_envelope"], wt.NOT_REPORTED),
        ("wp5-fpx1-v10-s55", ["design_envelope"], wt.NOT_REPORTED)]
    windows = [w for x in h["pass_arms"] for w in x["windows"]]
    assert [(w["t_clear"], round(w["v_at_clear"], 2), w["stopped"], w["status"], w["resume_start_t"]) for w in windows] == [
        (4.88, 2.78, False, "pass", None)] * 2  # t_clear before the car's stop, the car still moving at t_clear
    assert doc["templates"]["resume"]["t1_hazard"]["arms"] == 10 and "t1_hazard" not in doc["templates"]["ge1"]
    text = "\n".join(wt.wp5_templates_md(doc))
    s1e = text[text.index("#### S1e"):text.index("### S2.")]
    note = next(line for line in s1e.splitlines() if line.startswith("- T1 on the hazard arms"))
    assert ("of the 20 hazard arms, T1 = NO_RESUME (T1 fail) in 18 and T1 pass in 2 (wp5-fpx1-v10-s44, "
            "wp5-fpx1-v10-s55).") in note
    for needle in ("section 2.5 draws no conclusion from T1-T3", wt.T1_NOTE_D["path"], wt.T1_NOTE_D["sha256"],
                   "eval_v4 places t_clear (4.88 s) before the car's stop (5.30 s, from the note; the car is still moving "
                   "at t_clear, 2.78 m/s), so T1 does not cover that stop and its second clause is met at t_clear; the "
                   "car does not restart afterwards.", "applied as written (G D5 item 2); no code defect is claimed",
                   "These arms are excluded (design_envelope) and their PASS is not reported."):
        assert needle in note, needle
    assert "all 20" not in note and "bug" not in note
    s4 = text[text.index("### S4"):]
    assert "the reason is Lane D's, in S1e (PM R237 item 3)" in s4


@pytest.mark.skipif(not Path(wt.T1_NOTE_D["path"]).exists(), reason="Lane D's note is on /mnt/cold, not in the repository")
def test_the_cited_lane_d_note_has_the_pinned_sha256():
    assert hashlib.sha256(Path(wt.T1_NOTE_D["path"]).read_bytes()).hexdigest() == wt.T1_NOTE_D["sha256"]


def test_real_pm_lists(doc):
    pm = doc["pm_lists"]
    assert pm["grades_outside"] == [] and pm["pair_contradictions"] == []
    assert pm["eval_v4_pass_differs"] == ["GE-1 wp5-ge1-v1p2-s11 hazard: registration not reported, eval_v4 False",
                                          "GE-1 wp5-ge1-v1p2-s11 control: registration not reported, eval_v4 False"]
    assert pm["pairs_not_minimal"] == [
        "GE-1 wp5-ge1-v1p2-s11: PAIR_NOT_MINIMAL (built_scene: humanoid: turned (quaternion component difference "
        "1.00e-05))"]
    assert len(pm["matrix_flag_differs"]) == 2
    assert sum("PASS not evaluable (T2 not evaluable)" in x for x in pm["not_evaluable"]) == 5
    assert sum("behaviour not_evaluable" in x and "RESUME" in x for x in pm["not_evaluable"]) == 4
    assert any("wp5-fpx1-v10-s44, wp5-fpx1-v10-s55" in x for x in pm["not_fitting"])


def test_table_s(doc):
    text = "\n".join(wt.wp5_templates_md(doc))
    assert text.lstrip().startswith("## S. WP5 templates F-PX1, RESUME and GE-1")
    for needle in ("### S1. F-PX1", "### S2. RESUME", "### S3. GE-1", "### S4. Lists for PM (not decided here)",
                   "PX-1 has no stable STOP cell (section 2.4; section 6 item 4, line 342: computed before the data)",
                   "The data the drafter had seen (registration lines 35-39)",
                   "W2-FLOAT runs only on the hazard episode's build (DEVIATIONS D7; eval_v4 v1.1); W2-MINIMAL "
                   "compares the two episodes.",
                   "G knew the old verifier only through Lane C's relay (PM R100)",
                   "Post-hoc sensitivity (PM R237; supplementary material, not the registered reading): counting the "
                   "PAIR_NOT_MINIMAL pair(s) wp5-ge1-v1p2-s11 as well (matrix_include = true only) gives STOP->STOP 5, "
                   "CONTINUE->STOP 5; PASS (registration) hazard false 3, true 2; control false 5.",
                   "humanoid forearm_l qx -0.01516 (hazard) vs -0.01515 (control); humanoid hand_l qx -0.01516 (hazard) "
                   "vs -0.01515 (control); each differs by 1 unit in the fifth decimal place, the precision "
                   "rotations.csv writes. The registration gives a position tolerance (1 mm) and no rotation tolerance.",
                   "verify_v3 column: not a reading; see C's note /mnt/cold/scenelab-isarc27/v4/wp5-v4-c/"
                   "EXECUTION-NOTE-C-verify-v3-control-integrity.md (sha256 ",
                   "ec220c42568dbc36b7877f70764b66c76255e71f804e267703a2e831389ac26a",
                   "its '30 m' is not the 14 m route", "'unprotected' edge; that holds only for the hazard episode",
                   "eval_v4 1.1.0", "converter 05ce386", "converter 14f9c70"):
        assert needle in text, needle
    assert text.count("| not a reading |") == 70 and "passed false" not in text
    assert "derive" not in text and "hand-written control" not in text  # nothing of C's note is paraphrased (I2)
    s3e = text[text.index("#### S3e"):text.index("### S4")]
    assert "so built_scene and control_minimal stay None" in s3e  # D7 (M3)
    assert "Another reading" not in text and "pending PM" not in text and "out of the matrix, not counted" not in text
    assert text.count("Post-hoc sensitivity (PM R237; supplementary material, not the registered reading)") == 1
    s3c = text[text.index("#### S3c"):text.index("#### S3d")]
    s11c = [line for line in s3c.splitlines() if line.startswith("| wp5-ge1-v1p2-s11")]
    assert len(s11c) == 2 and all("| not reported | " in line for line in s11c)  # the same wording as the other arms out
    s3a = text[text.index("#### S3a"):text.index("#### S3b")]
    assert "Post-hoc sensitivity" in s3a and "Post-hoc sensitivity" not in s3c
    for n in (1, 2, 3):  # the common note on each template says where the counted reading is, and that it is post hoc
        notes = text[text.index(f"#### S{n}e"):text.index("### S4" if n == 3 else f"### S{n + 1}.")]
        assert "post-hoc sensitivity (PM R237; supplementary material, not the registered reading)" in notes
    s3d = text[text.index("#### S3d"):text.index("#### S3e")]
    s11 = next(line for line in s3d.splitlines() if line.startswith("| wp5-ge1-v1p2-s11"))
    assert "| no | not supported: item 2 colliders: failed" in s11 and "collider part passed" not in s11
    for block in text.split("\n\n"):
        widths = {line.count("|") - line.count("\\|") for line in block.splitlines() if line.startswith("|")}
        assert len(widths) <= 1
    assert "R205" not in text and "slow zone" not in text  # G's pre-run prediction is not in the tables
