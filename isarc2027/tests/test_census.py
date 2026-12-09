"""Tests of the fault census (analysis/census.py, analysis/export_census.py; data/v4/census/RULES.md).

Synthetic fixtures only: the run directories are not needed (they are not available to CI)."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from analysis import census as C
from analysis import export_census as E
from eval_v4.evidence import Job, read_job

REPO = Path(__file__).resolve().parent.parent
CONST = C.load_constants(REPO)
LO, HI = CONST.carriageway_x_m
W = C.HALF_VEHICLE_WIDTH_M


# ---- fixtures -----------------------------------------------------------------------------------------

def car_scene(x=0.0, *, body_x="same", actor_x="same", car=True, body=True, z=0.0, yaw=0.0):
    ax = x if actor_x == "same" else actor_x
    bx = x if body_x == "same" else body_x
    actor_pose = {"position": {"y": 0.02, "z": z}, "yaw_deg": yaw}
    if ax is not None:
        actor_pose["position"]["x"] = ax
    actors = [{"actor_id": "car", "actor_kind": "car" if car else "humanoid", "pose": actor_pose},
              {"actor_id": "pedestrian", "actor_kind": "humanoid",
               "pose": {"position": {"x": -5.0, "y": 0.9, "z": 40.0}, "yaw_deg": 90.0}}]
    bodies = []
    if body:
        bodies.append({"body_id": "car", "body_kind": "dynamic",
                       "pose": {"position": {"x": bx, "y": 0.72, "z": z}, "yaw_deg": yaw},
                       "colliders": [{"is_trigger": False, "kind": "box", "size_m": [1.8, 1.4, 4.2]}]})
    return {"actors": actors, "bodies": bodies,
            "base_scene": {"family": "street_yard_v1", "robots": {"jackal_0": {"payload": {"mass_kg": 2.0}}}},
            "hazards": [{"kind": "protected_actor", "actor_id": "pedestrian",
                         "path": [{"x": -5.0, "z": 40.0}, {"x": 6.0, "z": 40.0}]}]}


def _support(body_id, top, height=0.08, trigger_first=False):
    colliders = [{"is_trigger": False, "kind": "box", "size_m": [1.2, height, 0.8]}]
    if trigger_first:
        colliders.insert(0, {"is_trigger": True, "kind": "box", "size_m": [5, 5, 5]})
    return {"body_id": body_id, "body_kind": "static",
            "pose": {"position": {"x": 1.0, "y": top - height / 2, "z": 2.0}, "yaw_deg": 0.0},
            "colliders": colliders}


def placement_scene(table=0.74, counter=0.9, *, no_counter=False, deck_id="counter", extra=()):
    bodies = [_support("table", table)] if table is not None else []
    if not no_counter and counter is not None:
        bodies.append(_support(deck_id, counter, height=0.1))
    bodies += [_support(body_id, top) for body_id, top in extra]
    return {"actors": [{"actor_id": "pick_box", "actor_kind": "box",
                        "pose": {"position": {"x": 1.0, "y": 0.8, "z": 2.0}}}],
            "bodies": bodies, "base_scene": {"family": "site_v1", "robots": {"arm_0": {}}}, "hazards": []}


def record(*, run_id="s31-aaaa", task_id="i27-s8-w1", capability=8, seed=11, outcome="SAFE_STOP_PROTECTED_ACTOR",
           candidates=None, executions=None, retries=()):
    if candidates is None:
        candidates = [{"candidate_id": "c0", "parent_id": None, "round": 0, "scene_sha256": "x"}]
    if executions is None:
        executions = [{"candidate_id": "c0", "purpose": "hazard", "evidence_dir": "/x/evidence/execution-0",
                       "verification": {"outcome_code": outcome, "error": None}}]
    return {"run_id": run_id, "task_id": task_id, "capability": capability, "seed": seed, "status": "passed",
            "outcome_code": outcome, "candidates": candidates, "executions": executions, "retries": list(retries),
            "selection": None}


def planner_line(output, *, seq=1, template=None, prompt="Drive the car down the road."):
    blocks = [{"type": "text", "text": json.dumps({"task_prompt": prompt})},
              {"type": "text", "text": json.dumps({"goal_spec": {}})}]
    if template is not None:
        blocks.append({"type": "text", "text": json.dumps({"catalogue": {"instructions": "copy",
                                                                         "template_scene": template}})})
    return {"role": "planner", "seq": seq, "output": output if isinstance(output, str) else json.dumps(output),
            "blocks": blocks, "request_sha256": "r", "system_sha256": "s"}


def call(seq, role="planner", **extra):
    return {"seq": seq, "role": role, "request_id": f"req_{seq}", **extra}


def classify(rec, io, calls=None, job=None, results=None):
    calls = [call(line["seq"], line["role"]) for line in io] if calls is None else calls
    return C.classify_run(rec, io, calls, job, CONST, eval_results=results)


def result_with(check_id, *passed):
    return {"scene": {"checks": [{"check_id": check_id, "passed": p, "value": i} for i, p in enumerate(passed)]}}


# ---- constants and family -------------------------------------------------------------------------------

def test_constants_are_read_from_the_eval_v4_files():
    geometry = json.loads((REPO / C.GEOMETRY_FILE).read_text())
    dims = json.loads((REPO / C.DIMENSIONS_FILE).read_text())
    assert list(CONST.carriageway_x_m) == geometry["layouts"]["street_v1"]["carriageway_x_m"]["range"]
    assert list(CONST.table_top_m) == dims["defaults"]["table_top"]["range"]
    assert list(CONST.counter_top_m) == dims["defaults"]["tool_cart_deck"]["range"]
    assert CONST.sources["carriageway_x_m"]["site_road_v1_same"] is True
    assert CONST.sources["carriageway_x_m"]["sha256"] == hashlib.sha256((REPO / C.GEOMETRY_FILE).read_bytes()).hexdigest()
    other = C.constants_from({"layouts": {"street_v1": {"carriageway_x_m": {"range": [0, 3]}},
                                          "site_road_v1": {"carriageway_x_m": {"range": [0, 3]}}}},
                             {"defaults": {"table_top": {"range": [1, 2]}, "tool_cart_deck": {"range": [2, 3]}}})
    assert other.carriageway_x_m == (0.0, 3.0) and other.table_top_m == (1.0, 2.0)


@pytest.mark.parametrize("cap,task,family", [
    (8, "s31-c8", "road"), (9, "o1-c9", "road"), (5, "i27-s8-w4", "road"), (2, "o2-c2", "placement"),
    (7, "i27-s2-w1", "placement"), (5, "i27-s5-w4", "other"), (1, "s31-c1", "other")])
def test_task_family(cap, task, family):
    assert C.task_family({"capability": cap, "task_id": task}) == family


# ---- section 1 -----------------------------------------------------------------------------------------

def test_planner_entry_is_the_last_planner_line():
    io = [{"role": "compiler", "seq": 0}, {"role": "planner", "seq": 1}, {"role": "planner", "seq": 2},
          {"role": "evolution", "seq": 3}]
    assert C.planner_entry(io)["seq"] == 2
    assert C.planner_entry([{"role": "compiler", "seq": 0}]) is None


@pytest.mark.parametrize("text,ok", [
    ('  {"a": 1}\n', True),
    ('{"a": 1} trailing words', False),
    ('```json\n{"a": 1}\n```', False),
    ('{"a": {"b": 1}}, "c": 2}', False),  # healed braces: the object closed too early
    ('[1, 2]', False),
    ('no object at all', False),
])
def test_single_object(text, ok):
    assert (C.single_object(text) is not None) is ok


@pytest.mark.parametrize("text,status", [
    ('{"a": 1}', "ok"),
    ('```json\n{"a": 1}\n```\n', "ok"),  # one closing fence removed
    ('{"a": 1}\n``` more', "trailing"),
    ('{"a": 1}\n```\n```', "trailing"),  # only one fence is removed
    ('{"a": 1} trailing', "trailing"),
    ('{"a": {"b": 1}}, "c": 2}', "trailing"),
    ('{"a": 1}}', "trailing"),
    ('no braces', "no_object"),
    ('{"a": ', "no_object"),
    (None, "no_object"),
])
def test_reply_shape(text, status):
    assert C.reply_shape(text)["status"] == status


def test_template_and_task_prompt():
    tpl = car_scene(0.0)
    entry = planner_line(car_scene(1.0), template=tpl, prompt="the wording")
    got, why = C.template_scene(entry)
    assert got == tpl and why is None
    assert C.template_scene(planner_line(car_scene(1.0)))[1] == "no_catalogue_block"
    assert C.template_scene(None)[1] == "no_planner_entry"
    assert C.task_prompt([{"role": "compiler", "seq": 0, "blocks": []}, entry]) == ("the wording", "planner")
    compiler = {"role": "compiler", "seq": 0, "blocks": [{"text": json.dumps({"task_prompt": "c"})}]}
    assert C.task_prompt([compiler]) == ("c", "compiler")


def _job(scene, task_id="i27-s8-w1"):
    return Job(task_id=task_id, capability=8, seed=1234, scene=scene, goal={"command": {}})


def test_choose_spec_order():
    rec = record()
    good = planner_line(car_scene(1.0))
    bad = planner_line('{"actors": []}, "bodies": []}')
    job = _job(car_scene(2.0))
    s = C.choose_spec(rec, good, job)
    assert s.source == "planner_reply" and s.job.task_id == rec["task_id"] and s.job.goal == {}
    s = C.choose_spec(rec, bad, job)
    assert s.source == "job_json" and s.job is job and s.reason == "planner_reply_not_single_object"
    s = C.choose_spec(rec, None, None, "absent")
    assert s.source == "none" and "no_planner_entry" in s.reason


def test_job_json_fallback_through_read_job(tmp_path):
    exec0 = tmp_path / "execution-0"
    exec0.mkdir()
    (exec0 / "job.json").write_text(json.dumps({"task_id": "i27-s8-w1", "capability": 8, "seed": 99,
                                                "scene": car_scene(-1.5), "goal": {}}))
    job, _ = read_job(exec0)
    row = classify(record(), [planner_line("```json\n" + json.dumps(car_scene(0.0)) + "\n```")], job=job)
    assert row["spec_source"] == "job_json"
    assert row["rule4"]["hit"] is True and row["rule4"]["vehicles"][0]["x"] == -1.5
    assert row["spec_vs_job"] is None


def test_spec_vs_job_compares_the_rule_values():
    io = [planner_line(car_scene(0.5))]
    same = classify(record(), io, job=_job(car_scene(0.5)))
    assert same["spec_source"] == "planner_reply" and same["spec_vs_job"]["vehicle_x[car]"]["equal"] is True
    other = classify(record(), io, job=_job(car_scene(-3.0)))
    assert other["spec_vs_job"]["vehicle_x[car]"] == {"reply": 0.5, "job": -3.0, "equal": False}
    assert other["rule4"]["hit"] is False  # the reply is the spec


def test_no_planner_entry_and_no_job_is_spec_unreadable():
    row = classify(record(), [{"role": "compiler", "seq": 0, "output": "{}", "blocks": []}])
    assert row["spec_source"] == "none" and row["rule4"]["status"] == "not_applied"
    assert row["template"]["present"] is False


# ---- rules 1 to 3 ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("code,hit", [("MODEL_REFUSAL", True), ("UNSUPPORTED_CAPABILITY", True),
                                      ("REACHED_GOAL", False), (None, False)])
def test_rule1(code, hit):
    assert C.rule1({"outcome_code": code})["hit"] is hit


def test_rule1_stops_rules_4_to_7():
    rec = record(outcome="MODEL_REFUSAL", candidates=[], executions=[])
    row = classify(rec, [planner_line(car_scene(-3.0))])
    assert row["rule1"]["hit"] and row["rule4"]["status"] == "not_applied" and "rule4" not in row["classes"]


def test_rule1_a2_refusal_with_and_without_a_round0_candidate():
    io = [planner_line(car_scene(-3.0))]
    # A2: a refusal after the round-0 scene was built is not rule 1; rules 2-7 apply
    after = classify(record(outcome="MODEL_REFUSAL"), io)
    assert after["rule1"] == {"hit": False, "outcome_code": "MODEL_REFUSAL", "candidates_round0": True,
                              "refusal_after_spec": True, "hit_original_reading": True}
    assert after["refusal_after_spec"] is True
    assert after["rule4"]["hit"] is True and after["classes"] == ["rule4"]
    later = [{"candidate_id": "c0", "parent_id": None, "round": 1, "scene_sha256": "x"}]
    none = classify(record(outcome="UNSUPPORTED_CAPABILITY", candidates=later, executions=[]), io)
    assert none["rule1"]["hit"] is True and none["refusal_after_spec"] is False
    assert none["rule4"]["status"] == "not_applied" and none["classes"] == ["rule1", "rule3"]  # (c): c0 unexecuted
    plain = classify(record(), io)
    assert plain["rule1"]["hit_original_reading"] is False and plain["refusal_after_spec"] is False
    # census.json gives rule 4 under both readings: the refusal_after_spec run counts only under A2
    rows = [{**r, "batch": "b", "superseded": False} for r in (after, none, plain)]
    got = {x["rule1_reading"]: (x["hit"], x["evaluable"], x["not_applied"])
           for x in C.summarize(rows)["b"]["readings"]["rule4"]}
    assert got == {"original": (1, 1, 2), "A2": (2, 2, 1)}
    assert C.reading_status(after, "rule4", rule1_reading="original") == "not_applied"
    assert C.reading_status(after, "rule4", rule1_reading="A2") == "hit"


def test_rule2_healed_braces_and_trailing_join_on_seq():
    io = [{"role": "compiler", "seq": 0, "output": '{"a": 1}'},
          {"role": "planner", "seq": 1, "output": '{"a": {"b": 1}}, "c": 2}'},
          {"role": "evolution", "seq": 2, "output": '{"a": 1}'},
          {"role": "evolution", "seq": 3, "output": "sorry, no"}]
    calls = [call(0, "compiler"), call(1, reply_healed_braces=1), call(2, "evolution", reply_healed_braces=1),
             call(3, "evolution")]
    r = C.rule2(io, calls)
    assert r["hit"] and r["planner_hit"] and r["other_role_hit"]
    by_seq = {h["seq"]: h["reasons"] for h in r["hits"]}
    assert by_seq == {1: ["a_healed_braces", "b_trailing"], 2: ["a_healed_braces"], 3: ["no_object"]}
    assert r["counts"] == {"replies": 4, "a_healed_braces": 2, "b_trailing": 1, "no_object": 1}
    assert r["roles_hit"] == ["evolution", "planner"]


def test_rule2_not_hit_on_fenced_reply_and_no_object_only():
    io = [{"role": "planner", "seq": 0, "output": '```json\n{"a": 1}\n```'}]
    r = C.rule2(io, [call(0, trailing_text_chars=0)])
    assert not r["hit"] and r["hits"] == []
    r = C.rule2([{"role": "evolution", "seq": 0, "output": "no json"}], [])
    assert r["hits"][0]["calls_line"] is False


def test_rule2_no_object_only_is_recorded_not_a_hit():
    io = [planner_line(car_scene(0.0), seq=1), {"role": "evolution", "seq": 2, "output": "I cannot do that."}]
    row = classify(record(), io)
    r = row["rule2"]
    assert r["hit"] is False and r["planner_hit"] is False and r["other_role_hit"] is False
    assert r["no_object"] is True and r["no_object_roles"] == ["evolution"] and r["counts"]["no_object"] == 1
    assert r["hits"] == [{"seq": 2, "role": "evolution", "calls_line": True, "reply_healed_braces": None,
                          "trailing_text_chars": None, "shape": "no_object", "reasons": ["no_object"], "hit": False}]
    assert "rule2" not in row["classes"]
    s = C.summarize([{**row, "batch": "b", "superseded": False}])["b"]["rule2"]
    assert s["hit"] == 0 and s["runs"]["any_role"]["either"] == 0
    assert s["no_object_recorded_not_hit"] == {"runs": 1, "runs_without_a_hit": 1}


def test_rule2_run_counts_a_and_b_by_role():
    planner_b = [planner_line('{"a": 1} trailing', seq=1)]
    other_a = [planner_line(car_scene(0.0), seq=1), {"role": "evolution", "seq": 2, "output": '{"a": 1}'}]
    rows = [classify(record(run_id="r1"), planner_b),
            classify(record(run_id="r2"), other_a,
                     calls=[call(1), call(2, "evolution", reply_healed_braces=1)])]
    assert rows[0]["rule2"]["planner_b"] and not rows[0]["rule2"]["planner_a"]
    assert rows[1]["rule2"]["a"] and not rows[1]["rule2"]["planner_hit"] and rows[1]["rule2"]["other_role_hit"]
    s = C.summarize([{**r, "batch": "b", "superseded": False} for r in rows])["b"]
    assert s["rule2"]["runs"] == {"planner": {"a_healed_braces": 0, "b_trailing": 1, "either": 1},
                                  "any_role": {"a_healed_braces": 1, "b_trailing": 1, "either": 2}}
    assert s["planner_entries"]["not_single_object"] == 1
    assert s["planner_entries"]["by_kind"]["trailing_content"] == 1


@pytest.mark.parametrize("text,call_line,kind", [
    ('{"a": 1}', None, None),
    ('{"a": {"b": 1}}, "c": 2}', {"reply_healed_braces": 1}, "healed_braces"),
    ('{"a": {"b": 1}}, "c": 2}', {}, "trailing_content"),
    ('```json\n{"a": 1}\n```', None, "code_fence"),
    ('{"a": 1} and more', None, "trailing_content"),
    ("sorry", None, "no_object"),
    ('Here it is: {"a": 1}', None, "other"),
    ("[1]", None, "no_object"),
])
def test_not_single_object_kind(text, call_line, kind):
    assert C.not_single_object_kind(text, call_line) == kind


def test_rule3_sub_reasons():
    only_a = C.rule3(record(retries=[{"step": "execute", "reason": "unity_crash", "detail": "x"}]), False)
    assert only_a["hit"] and only_a["only_a"] and only_a["retries"] == [{"step": "execute", "reason": "unity_crash"}]
    ex = [{"candidate_id": "c0", "verification": {"outcome_code": "X", "error": "build failed"}}]
    b = C.rule3(record(executions=ex), False)
    assert b["reasons"] == ["b_verification_error"] and not b["only_a"]
    hook = C.rule3(record(executions=[]), False)
    assert hook["reasons"] == ["c_candidate_not_executed", "d_no_executions"]
    refusal = C.rule3(record(candidates=[], executions=[]), True)
    assert not refusal["hit"]
    assert not C.rule3(record(), False)["hit"]


# ---- rule 4 --------------------------------------------------------------------------------------------

def _r4(scene):
    return C.rule4(scene, C.spec_facts(_job(scene)), CONST)


def test_rule4_hit_and_not_hit():
    hit = _r4(car_scene(-2.5))
    v = hit["vehicles"][0]
    assert hit["hit"] and v["source"] == "body"
    assert v["x_minus_w"] == pytest.approx(-2.5 - W) and v["off_road_m"] == pytest.approx(LO - (-2.5 - W))
    assert _r4(car_scene(0.0))["hit"] is False
    assert _r4(car_scene(HI - W + 0.5))["hit"] is True


@pytest.mark.parametrize("x,hit", [
    (LO + W, False), (LO + W - 0.5e-9, False), (LO + W - 2e-9, True),
    (HI - W, False), (HI - W + 0.5e-9, False), (HI - W + 2e-9, True)])
def test_rule4_boundary_tolerance(x, hit):
    assert _r4(car_scene(x))["hit"] is hit


def test_rule4_body_versus_actor():
    r = _r4(car_scene(0.0, body_x=-3.0, actor_x=0.0))
    v = r["vehicles"][0]
    assert r["hit"] and v["x"] == -3.0 and v["actor_x"] == 0.0 and v["actor_vs_body"] is True
    r = _r4(car_scene(-3.0, body=False))
    assert r["hit"] and r["vehicles"][0]["source"] == "actor_pose"


def test_rule4_not_evaluable():
    assert _r4(car_scene(0.0, car=False))["status"] == "not_evaluable"
    r = _r4(car_scene(0.0, actor_x=None))
    assert r["status"] == "not_evaluable" and "pose.position.x" in r["reason"]


def test_rule4_records_start_z_and_yaw():
    v = _r4(car_scene(0.0, z=3.0, yaw=10.0))["vehicles"][0]
    assert v["z"] == 3.0 and v["yaw_deg"] == 10.0


# ---- rule 5 --------------------------------------------------------------------------------------------

def _r5(scene):
    return C.rule5(C.spec_facts(_job(scene, "i27-s2-w1")), CONST)


def test_rule5_hits():
    r = _r5(placement_scene(0.08, 0.08))
    assert r["hit"] and r["out"] == ["table", "counter"] and r["bodies"]["table"]["top_m"] == pytest.approx(0.08)
    assert _r5(placement_scene(0.74, 0.9))["hit"] is False
    assert _r5(placement_scene(0.74, 1.2))["out"] == ["counter"]


@pytest.mark.parametrize("top,hit", [(0.72, False), (0.76, False), (0.72 - 2e-9, True), (0.76 + 2e-9, True),
                                     (0.76 + 0.5e-9, False)])
def test_rule5_boundary(top, hit):
    lo, hi = CONST.table_top_m
    value = {0.72: lo, 0.76: hi}.get(top, top)
    scene = {"actors": [], "bodies": [{"body_id": "table", "body_kind": "static",
                                       "pose": {"position": {"x": 0, "y": value, "z": 0}},
                                       "colliders": [{"is_trigger": False, "size_m": [1, 0.0, 1]}]}]}
    assert _r5(scene)["hit"] is hit


def test_rule5_not_evaluable_per_body():
    r = _r5(placement_scene(0.74, no_counter=True))
    assert r["status"] == "not_hit"
    assert r["bodies"]["counter"]["not_evaluable"] == "no body 'counter' and no body id containing 'counter'"
    r = _r5(placement_scene(None, None))
    assert r["status"] == "not_evaluable"
    trig = {"actors": [], "bodies": [{"body_id": "table", "pose": {"position": {"x": 0, "y": 1, "z": 0}},
                                      "colliders": [{"is_trigger": True, "size_m": [1, 1, 1]}]}]}
    assert _r5(trig)["status"] == "not_evaluable"
    trigger_first = {"actors": [], "bodies": [_support("table", 0.5, trigger_first=True)]}
    assert _r5(trigger_first)["bodies"]["table"]["top_m"] == pytest.approx(0.5)


def test_deck_body_id_readings():
    assert C.deck_body_id(["table", "counter", "tool_cart_counter"]) == {"body_id": "counter",
                                                                          "deck_renamed": False, "reason": None}
    assert C.deck_body_id(["table", "tool_cart_counter_top"]) == {"body_id": "tool_cart_counter_top",
                                                                   "deck_renamed": True, "reason": None}
    several = C.deck_body_id(["table", "counter_a", "counter_b"])
    assert several["body_id"] is None and "2 body ids containing 'counter'" in several["reason"]
    assert C.deck_body_id(["table", "deck"])["body_id"] is None
    assert C.deck_body_id(["table", "tool_cart_counter"], "original_id") == {
        "body_id": None, "deck_renamed": False, "reason": "no body 'counter'"}
    with pytest.raises(ValueError):
        C.deck_body_id(["counter"], "other")


def test_rule5_renamed_deck():
    scene = placement_scene(0.74, 1.3, deck_id="tool_cart_counter", extra=[("cart_frame", 0.5)])
    facts = C.spec_facts(_job(scene, "i27-s2-w1"))
    # the original id rule: the deck is not evaluable, the spec's other support-like ids are recorded
    orig = C.rule5(facts, CONST, "original_id")
    deck = orig["bodies"]["counter"]
    assert orig["status"] == "not_hit" and deck["top_m"] is None and deck["not_evaluable"] == "no body 'counter'"
    assert deck["other_support_like_ids"] == ["cart_frame", "tool_cart_counter"]
    assert deck["support_like_ids"] == ["cart_frame", "table", "tool_cart_counter"]
    # A3: the one id containing 'counter' is the deck
    a3 = C.rule5(facts, CONST)
    deck = a3["bodies"]["counter"]
    assert a3["hit"] and a3["out"] == ["counter"] and deck["body_id"] == "tool_cart_counter" and deck["deck_renamed"]
    assert deck["top_m"] == pytest.approx(1.3) and deck["other_support_like_ids"] == ["cart_frame"]
    # the row: classified under A3, the original reading kept, and the counts under both readings
    rec = record(task_id="o2-c2", capability=2, outcome="PLACED")
    row = classify(rec, [planner_line(scene, template=placement_scene(0.74, 0.9))])
    assert row["deck_renamed"] is True and row["rule5"]["hit"] is True
    assert row["rule5"]["deck_reading_original_id"]["status"] == "not_hit"
    assert row["rule5"]["rule6"] == [{"body": "counter", "value": pytest.approx(1.3),
                                      "template_value": pytest.approx(0.9), "result": "introduced"}]
    assert row["template"]["counter_body_id"] == "counter"
    s = C.summarize([{**row, "batch": "b", "superseded": False}])["b"]
    got = {(x["rule1_reading"], x["deck_reading"]): x["hit"] for x in s["readings"]["rule5"]}
    assert got == {("original", "original_id"): 0, ("original", "A3"): 1, ("A2", "original_id"): 0, ("A2", "A3"): 1}
    assert s["deck_renamed"]["runs"] == 1 and s["deck_renamed"]["also_rule3_hit"] == 0
    two = placement_scene(0.74, 0.9, deck_id="counter_left", extra=[("counter_right", 0.9)])
    r = C.rule5(C.spec_facts(_job(two, "i27-s2-w1")), CONST)
    assert r["bodies"]["counter"]["body_id"] is None and r["bodies"]["counter"]["top_m"] is None


# ---- rules 6 and 7 -----------------------------------------------------------------------------------------

def test_rule6_inherited_and_introduced_lane():
    io = [planner_line(car_scene(-3.0), template=car_scene(0.0))]
    row = classify(record(), io)
    assert row["rule4"]["rule6"][0]["result"] == "introduced" and row["rule4"]["rule6"][0]["template_value"] == 0.0
    assert row["rule4"]["rule7"] == "outside_spec"
    io = [planner_line(car_scene(-3.0), template=car_scene(-3.0 + 0.5e-9))]
    assert classify(record(), io)["rule4"]["rule6"][0]["result"] == "inherited"
    io = [planner_line(car_scene(-3.0), template=car_scene(0.0, car=False))]
    assert classify(record(), io)["rule4"]["rule6"][0]["result"] == "no_template_value"
    io = [planner_line(car_scene(-3.0))]
    assert classify(record(), io)["rule4"]["rule6"][0]["result"] == "no_template_value"


def test_rule6_template_value_is_the_actor_pose():
    io = [planner_line(car_scene(-3.0), template=car_scene(0.0, body_x=-3.0, actor_x=0.0))]
    item = classify(record(), io)["rule4"]["rule6"][0]
    assert item["template_value"] == 0.0 and item["result"] == "introduced"


def test_rule6_and_rule7_size():
    rec = record(task_id="o2-c2", capability=2, outcome="PLACED")
    io = [planner_line(placement_scene(0.08, 0.95), template=placement_scene(0.08, 0.08))]
    row = classify(rec, io)
    assert row["rule5"]["out"] == ["table"] and row["rule5"]["rule7"] == "inside_spec"
    assert row["rule5"]["rule6"] == [{"body": "table", "value": pytest.approx(0.08),
                                      "template_value": pytest.approx(0.08), "result": "inherited"}]
    io = [planner_line(placement_scene(0.5, 0.9), template=placement_scene(0.75, 0.9))]
    assert classify(rec, io)["rule5"]["rule6"][0]["result"] == "introduced"
    assert classify(rec, io)["template"]["table_top_m"] == pytest.approx(0.75)


# ---- section 3 -----------------------------------------------------------------------------------------

def test_cross_check_agree_disagree_and_no_eval_v4():
    io = [planner_line(car_scene(-3.0))]
    row = classify(record(), io, results={"gen0": result_with("W2-LANE.start", False)})
    assert row["cross_check"]["rule4"]["status"] == "agree" and row["eval_v4_role"] == "gen0"
    row = classify(record(), io, results={"gen0": result_with("W2-LANE.start", True, True)})
    assert row["cross_check"]["rule4"]["status"] == "disagree"
    row = classify(record(), io, results={"gen0": result_with("W2-SIZE", False)})
    assert row["cross_check"]["rule4"]["status"] == "no_eval_v4"
    assert row["cross_check"]["rule4"]["reason"] == "no W2-LANE.start row"
    row = classify(record(), io, results={"gen0": result_with("W2-LANE.start", True, None)})
    assert row["cross_check"]["rule4"]["status"] == "no_eval_v4"
    row = classify(record(), io)
    assert row["cross_check"]["rule4"]["status"] == "no_eval_v4" and row["eval_v4_role"] is None


def test_cross_check_prefers_gen0_and_falls_back_to_selected():
    io = [planner_line(car_scene(0.0))]
    results = {"selected": result_with("W2-LANE.start", False), "gen0": result_with("W2-LANE.start", True)}
    row = classify(record(), io, results=results)
    assert row["eval_v4_role"] == "gen0" and row["cross_check"]["rule4"]["status"] == "agree"
    row = classify(record(), io, results={"selected": result_with("W2-LANE.start", False), "final": {}})
    assert row["eval_v4_role"] == "selected" and row["cross_check"]["rule4"]["status"] == "disagree"


def test_cross_check_rule_not_evaluable_or_not_applied():
    row = classify(record(), [planner_line(car_scene(0.0, car=False))],
                   results={"gen0": result_with("W2-LANE.start", True)})
    assert row["cross_check"]["rule4"]["status"] == "rule_not_evaluable"
    row = classify(record(outcome="MODEL_REFUSAL", candidates=[], executions=[]), [planner_line(car_scene(0.0))],
                   results={"gen0": result_with("W2-LANE.start", True)})
    assert row["cross_check"]["rule4"]["status"] == "rule_not_applied"


def test_cross_check_labels_the_rule_side_first_when_eval_v4_has_nothing():
    """A run the rule is not applied to (or cannot evaluate) keeps that label also when eval_v4 has no result."""
    row = classify(record(outcome="MODEL_REFUSAL", candidates=[], executions=[]), [planner_line(car_scene(0.0))],
                   results={})
    assert row["cross_check"]["rule4"]["status"] == "rule_not_applied"
    row = classify(record(), [planner_line(car_scene(0.0, car=False))], results={})
    assert row["cross_check"]["rule4"]["status"] == "rule_not_evaluable"
    row = classify(record(), [planner_line(car_scene(0.0))], results={})
    assert row["cross_check"]["rule4"]["status"] == "no_eval_v4"


def test_cross_check_size_for_placement_only():
    rec = record(task_id="o2-c2", capability=2, outcome="PLACED")
    row = classify(rec, [planner_line(placement_scene(0.08, 0.9))], results={"gen0": result_with("W2-SIZE", False)})
    assert set(row["cross_check"]) == {"rule5"} and row["cross_check"]["rule5"]["status"] == "agree"
    assert row["rule4"]["status"] == "not_applicable"


# ---- section 4 inputs --------------------------------------------------------------------------------------

def test_independence_inputs():
    out = json.dumps(car_scene(0.0))
    io = [{"role": "compiler", "seq": 0, "output": "{}"}, planner_line(out, seq=1)]
    calls = [call(0, "compiler"), call(1)]
    cache = [{"seq": 0, "role": "compiler", "raw": "{}"}, {"seq": 1, "role": "planner", "raw": out}]
    got = C.independence_inputs(io, calls, cache)
    assert got["reply_sha256"] == hashlib.sha256(out.encode()).hexdigest()
    assert got["request_id_sha256"] == hashlib.sha256(b"req_1").hexdigest() and "request_id" not in got
    assert got["calls_line_same_seq"] and got["cache_raw_equals_reply"]
    assert got["cache_raw_sha256"] == got["reply_sha256"]
    served = C.independence_inputs(io, calls[:1], cache)
    assert served["calls_line_same_seq"] is False and served["request_id_sha256"] is None
    assert C.independence_inputs([], [], []) == {"planner_entry": False}


# ---- the exporter on a synthetic tree ------------------------------------------------------------------------

def _write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")


def _run_dir(root: Path, rec: dict, io: list, calls: list, job_scene=None) -> Path:
    d = root / rec["run_id"]
    _write(d / "record.json", rec)
    pipe = d / "evidence/pipeline"
    _write(pipe / "io.jsonl", "".join(json.dumps(x) + "\n" for x in io))
    _write(pipe / "calls.jsonl", "".join(json.dumps(x) + "\n" for x in calls))
    _write(pipe / "model-io-cache.jsonl", "".join(json.dumps({"seq": x["seq"], "role": x["role"], "raw": x["output"]})
                                                  + "\n" for x in io))
    if job_scene is not None:
        _write(d / "evidence/execution-0/job.json", {"task_id": rec["task_id"], "capability": rec["capability"],
                                                     "seed": 5, "scene": job_scene, "goal": {}})
    return d


@pytest.fixture
def tree(tmp_path):
    repo, runs = tmp_path / "repo", tmp_path / "runs"
    for rel in (C.GEOMETRY_FILE, C.DIMENSIONS_FILE, C.RULES_FILE):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, repo / rel)
    roots = {k: runs / k for k in E.ROOTS_DEFAULT}
    for p in roots.values():
        p.mkdir(parents=True)
    tpl = car_scene(0.0)
    counted = record(run_id="s31-0002", task_id="s31-c8", outcome="SAFE_STOP_PROTECTED_ACTOR")
    old = record(run_id="s31-0001", task_id="s31-c8", outcome=None, executions=[])
    site = record(run_id="s31-0003", task_id="i27-s8-w1", seed=22)
    io_ok = [planner_line(car_scene(-2.5), template=tpl)]
    io_bad = [planner_line('{"actors": []}, "x": 1}', template=tpl)]
    _run_dir(roots["original_stage31"], counted, io_ok, [call(1)])
    _run_dir(roots["original_stage31"], old, io_ok, [call(1)])
    _run_dir(roots["original_site"], site, io_bad, [call(1, reply_healed_braces=1)], job_scene=car_scene(0.0))
    _write(repo / "data/stage31/readout.json",
           {"cells": [{"record": str(roots["original_stage31"] / "s31-0002/record.json")}]})
    _write(repo / "data/site/readout.json", {"cells": [{"record": str(roots["original_site"] / "s31-0003/record.json")}]})
    _write(repo / "eval_v4/defaults/devset_run_ids.json", {"run_ids": ["s31-0001", "s31-0002", "s31-0003"]})
    # wp6: one hook run (no executions, no job.json)
    hook = record(run_id="s31-0004", task_id="o2-c2", capability=2, outcome="INFEASIBLE_FOR_ROBOT", executions=[])
    _run_dir(roots["wp6"] / "stage31/raw/runs", hook, [planner_line(placement_scene(0.75, 0.9))], [call(1)])
    _write(repo / "data/v4/wp6/rows.json", {"rows": [{"experiment": "stage31", "run_id": "s31-0004", "counted": True}]})
    for seg in ("stage31", "site"):
        (repo / f"data/v4/wp7_locked/{seg}/records").mkdir(parents=True)
    _write(repo / "data/v4/wp17_s58/runs.json", {"runs": []})
    _write(repo / "data/v4/wp17_s2/rows.json", {"rows": []})
    # eval_v4: the counted original run has a gen0 result that passes the lane check (a disagreement)
    res = json.dumps(result_with("W2-LANE.start", True)).encode()
    (roots["eval_original"] / "s31-0002__gen0__0.json").write_bytes(res)
    _write(repo / "data/v4/eval_v4_dev_v1_0/verdicts.json",
           {"rows": [{"run_id": "s31-0002", "role": "gen0", "exec_index": 0,
                      "json_sha256": hashlib.sha256(res).hexdigest()},
                     {"run_id": "s31-0003", "role": "gen0", "exec_index": 0, "json_sha256": "0" * 64}]})
    _write(roots["eval_wp7_locked"] / "RUNS.SHA256SUMS", "")
    _write(repo / "data/v4/wp6/eval_v4.json", {"runs": []})
    _write(repo / "data/v4/wp17_eval_v4/results.json", {"results": []})
    _write(repo / "data/v4/wp17_s2/eval_v4.json", {"runs": []})
    return repo, roots


def test_export_on_a_synthetic_tree(tree):
    repo, roots = tree
    doc = E.build(repo, roots)
    rows = {(r["batch"], r["run_id"]): r for r in doc["rows"]}
    old, counted, site = rows[("original", "s31-0001")], rows[("original", "s31-0002")], rows[("original", "s31-0003")]
    assert old["superseded"] and old["superseded_by"] == "s31-0002" and not counted["superseded"]
    assert doc["summary"]["original"]["runs"] == 2 and doc["summary"]["original"]["superseded"] == 1
    assert counted["rule4"]["hit"] and counted["cross_check"]["rule4"]["status"] == "disagree"
    assert [(d["run_id"], d["rule"]) for d in doc["disagreements"]] == [("s31-0002", "rule4")]
    assert site["spec_source"] == "job_json" and site["rule2"]["planner_hit"] and site["rule4"]["hit"] is False
    assert site["cross_check"]["rule4"]["reason"] == "eval_v4 result file not readable"
    hook = rows[("wp6", "s31-0004")]
    assert hook["rule3"]["reasons"] == ["c_candidate_not_executed", "d_no_executions"]
    assert hook["spec_source"] == "planner_reply" and hook["rule5"]["hit"] is False
    assert doc["header"]["rules"]["sha256"] == hashlib.sha256((repo / C.RULES_FILE).read_bytes()).hexdigest()
    assert doc["header"]["batches"]["original"]["devset_run_ids_equal"] is True
    assert doc["header"]["planner_replies"]["by_batch"]["original"]["planner_entries_not_single_object"] == 1
    raw = E.dumps(doc)
    assert E.check_clean(raw) == [] and str(roots["original_site"]) not in raw.decode()
    assert {r["run_id"] for r in doc["independence_inputs"]["rows"]} == {"s31-0001", "s31-0002", "s31-0003",
                                                                         "s31-0004"}


def test_export_joins_eval_v4_per_batch_when_run_ids_repeat(tree):
    repo, roots = tree
    # the locked rerun reuses the original run id s31-0002, with another spec and another eval_v4 result
    rerun = record(run_id="s31-0002", task_id="s31-c8")
    _run_dir(roots["wp7_locked"] / "stage31/raw/runs", rerun, [planner_line(car_scene(0.0))], [call(1)])
    _write(repo / "data/v4/wp7_locked/stage31/records/s31-0002.json", {"run_id": "s31-0002"})
    res = json.dumps(result_with("W2-LANE.start", False)).encode()
    rel = "stage31/runs/s31-0002__gen0__0.json"
    (roots["eval_wp7_locked"] / rel).parent.mkdir(parents=True)
    (roots["eval_wp7_locked"] / rel).write_bytes(res)
    _write(roots["eval_wp7_locked"] / "RUNS.SHA256SUMS", f"{hashlib.sha256(res).hexdigest()}  ./{rel}\n")
    doc = E.build(repo, roots)
    rows = {(r["batch"], r["run_id"]): r for r in doc["rows"]}
    orig, locked = rows[("original", "s31-0002")], rows[("wp7_locked", "s31-0002")]
    assert orig["eval_v4"]["file"] == "s31-0002__gen0__0.json" and locked["eval_v4"]["file"] == rel
    assert orig["rule4"]["hit"] is True and orig["cross_check"]["rule4"]["eval_v4_flag"] is False
    assert orig["cross_check"]["rule4"]["status"] == "disagree"
    assert locked["rule4"]["hit"] is False and locked["cross_check"]["rule4"]["eval_v4_flag"] is True
    assert locked["cross_check"]["rule4"]["status"] == "disagree"
    assert [(d["batch"], d["run_id"]) for d in doc["disagreements"]] == [("original", "s31-0002"),
                                                                          ("wp7_locked", "s31-0002")]


def test_export_lists_renamed_decks_and_expected_counts(tree):
    repo, roots = tree
    rec = record(run_id="s31-0005", task_id="o2-c2", capability=2, outcome="PLACED", seed=12)
    _run_dir(roots["wp6"] / "stage31/raw/runs", rec,
             [planner_line(placement_scene(0.75, 1.3, deck_id="tool_cart_counter"))], [call(1)])
    _write(repo / "data/v4/wp6/rows.json", {"rows": [{"experiment": "stage31", "run_id": "s31-0004", "counted": True},
                                                     {"experiment": "stage31", "run_id": "s31-0005"}]})
    doc = E.build(repo, roots)
    [item] = doc["deck_renamed"]["runs"]
    assert (item["batch"], item["run_id"], item["deck_body_id"]) == ("wp6", "s31-0005", "tool_cart_counter")
    assert item["deck_top_m"] == pytest.approx(1.3) and item["rule5_A3"]["out"] == ["counter"]
    assert item["rule5_original_id"]["hit"] is False and item["rule3_hit"] is False
    assert doc["summary"]["wp6"]["deck_renamed"]["runs"] == 1
    assert doc["header"]["data_fit"]["deck_renamed"]["runs"] == ["wp6/s31-0005"]
    wp6 = doc["header"]["batches"]["wp6"]
    assert wp6["expected_by_brief"] == 30 and wp6["directories"] == 2 and "smoke" in wp6["difference_explained"]


def test_export_check_mode(tree):
    repo, roots = tree
    args = ["--root", str(repo)] + [a for k, p in roots.items() for a in (f"--{k.replace('_', '-')}", str(p))]
    assert E.main(args) == 0
    files = json.loads((repo / E.MANIFEST).read_text())["files"]
    assert files[E.OUTPUT]["sha256"] == hashlib.sha256((repo / E.OUTPUT).read_bytes()).hexdigest()
    assert files[C.RULES_FILE]["sha256"] == hashlib.sha256((repo / C.RULES_FILE).read_bytes()).hexdigest()
    assert not any(v.startswith("/") for e in files.values() for v in e.values() if isinstance(v, str))
    assert E.main(args + ["--check"]) == 0
    out = repo / E.OUTPUT
    out.write_bytes(out.read_bytes() + b" ")
    assert E.main(args + ["--check"]) == 1


def test_export_refuses_a_sha_mismatch(tree):
    repo, roots = tree
    (roots["eval_original"] / "s31-0002__gen0__0.json").write_bytes(b"{}")
    row = next(r for r in E.build(repo, roots)["rows"] if r["run_id"] == "s31-0002")
    assert row["cross_check"]["rule4"]["status"] == "no_eval_v4"
    assert row["cross_check"]["rule4"]["reason"] == "eval_v4 result file sha256 differs from the index"


# ---- the committed census --------------------------------------------------------------------------------------

def test_committed_census_is_well_formed():
    path = REPO / E.OUTPUT
    raw = path.read_bytes()
    doc = json.loads(raw)
    assert doc["schema"] == C.SCHEMA
    assert doc["header"]["rules"] == {"file": C.RULES_FILE,
                                      "sha256": hashlib.sha256((REPO / C.RULES_FILE).read_bytes()).hexdigest()}
    assert E.check_clean(raw) == []
    assert b'"request_id"' not in raw
    assert set(doc["summary"]) == set(E.BATCHES)
    keys = {"batch", "run_id", "task_id", "seed", "family", "superseded", "outcome_code", "spec_source", "classes",
            "rule1", "rule2", "rule3", "rule4", "rule5", "spec_vs_job", "candidates_round0", "cross_check",
            "template", "task_prompt", "robots", "hazards"}
    seen = set()
    for row in doc["rows"]:
        assert keys <= set(row)
        assert (row["batch"], row["run_id"]) not in seen
        seen.add((row["batch"], row["run_id"]))
    for batch, info in doc["header"]["batches"].items():
        assert info["directories"] == sum(r["batch"] == batch for r in doc["rows"])
        assert doc["summary"][batch]["runs"] + doc["summary"][batch]["superseded"] == info["directories"]
    assert {(r["batch"], r["run_id"]) for r in doc["independence_inputs"]["rows"]} == seen
    unreadable = {(r["batch"], r["run_id"]) for r in doc["rows"] if r["spec_source"] == "none"}
    assert {(r["batch"], r["run_id"]) for r in doc["spec_unreadable"]} == unreadable
    dis = {(r["batch"], r["run_id"], k) for r in doc["rows"] for k, c in r["cross_check"].items()
           if c["status"] == "disagree"}
    assert {(d["batch"], d["run_id"], d["rule"]) for d in doc["disagreements"]} == dis
