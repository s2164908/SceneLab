import copy
import hashlib
import json
from pathlib import Path

import pytest

from analysis.examples import (
    EXAMPLES_SEED,
    R2_RUNS,
    REPLACEMENTS,
    ExamplesError,
    build_examples,
    examples_json,
    examples_md,
    examples_summary,
    load_blocks,
    is_renderable,
    shown_execution,
    sort_value,
)
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent


# ---------- synthetic populations ----------


def _execution(purpose="hazard", error=None, control=None):
    return {"purpose": purpose, "verification": {"error": error, "control_outcome_code": control}}


def _record(run_id, cap, status="passed", index=0, n_hazard=1, outcome="PLACED", errors=None, control=None,
            kind="C", seed=11, task_id=None):
    executions = [_execution("hazard", (errors or [None] * n_hazard)[i], control) for i in range(n_hazard)]
    if status == "passed":
        executions.append(_execution("replay"))
    return {
        "run_id": run_id,
        "capability": cap,
        "status": status,
        "outcome_code": outcome,
        "task_kind": kind,
        "task_id": task_id or f"s31-c{cap}",
        "seed": seed,
        "executions": executions,
        "selection": {"execution_index": index} if status == "passed" else None,
    }


def _entry(record, cell=None, matrix="stage31"):
    key = cell or (
        f"{record['task_id']}/{record['seed']}"
        if matrix == "site"
        else f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}"
    )
    return {
        "run_id": record["run_id"],
        "cell": key,
        "record_path": f"data/{matrix}/records/{record['run_id']}.json",
        "record_sha256": "0" * 64,
        "record": record,
    }


def _block(n, d_accepted=True):
    return {
        "block": n, "unit_id": f"pilot-block-{n:02d}", "case_id": "h", "seed": 11, "a_run_id": f"a{n}",
        "d_run_id": f"d{n}", "a_accepted": True, "d_accepted": d_accepted, "d_status": "ACCEPTED",
    }


def _world():
    """Stage 3.1: cap 1..9 with 3 seeds each, passing except cap 3; site s2/s5/s8 with 3 seeds each."""
    stage31, site = [], []
    for cap in range(1, 10):
        for seed in (11, 22, 33):
            stage31.append(_entry(_record(
                f"r{cap}-{seed}", cap, "failed" if cap == 3 else "passed", n_hazard=2 if cap == 3 else 1,
                outcome="BUDGET_EXHAUSTED" if cap == 3 else "PLACED", seed=seed,
            )))
    for cap in (2, 5, 8):
        for seed in (11, 22, 33):
            site.append(_entry(_record(f"s{cap}-{seed}", cap, seed=seed, task_id=f"i27-s{cap}-w1"), matrix="site"))
    blocks = [_block(n, d_accepted=n % 3 != 0) for n in range(6)]
    return stage31, site, blocks


R2_TEST = (("c08/C/11", "car_off_lane"), ("i27-s5-w1/22", "template_8cm_platforms"))


def _build(world=None, replacements=(), r2=R2_TEST):
    stage31, site, blocks = world or _world()
    return build_examples(stage31, site, blocks, replacements, r2)


def _by(doc):
    return {(s["category"], s["stratum"]): s for c in doc["categories"] for s in c["strata"]}


# ---------- the rule ----------


def test_sort_value_known_input():
    assert EXAMPLES_SEED == "isarc27-examples-v1"
    expected = hashlib.sha256(b"isarc27-examples-v1:run-a").hexdigest()
    assert sort_value("run-a") == expected
    assert len(expected) == 64


def test_lowest_sort_value_wins():
    stage31, site, blocks = _world()
    pick = _by(_build((stage31, site, blocks)))[("S1", "pass")]["pick"]
    ids = [e["run_id"] for e in stage31 if e["record"]["capability"] == 1]
    assert pick["run_id"] == min(ids, key=sort_value)
    assert pick["sort_value"] == sort_value(pick["run_id"])
    assert pick["cell"] == next(e["cell"] for e in stage31 if e["run_id"] == pick["run_id"])
    p1 = _by(_build((stage31, site, blocks)))[("P1", "d_accepted")]["pick"]
    accepted = [b["unit_id"] for b in blocks if b["d_accepted"]]
    assert p1["unit_id"] == min(accepted, key=sort_value)


def test_replacement_skips_to_next_and_is_reported():
    world = _world()
    plain = _by(_build(world))[("S1", "pass")]
    ids = sorted((e["run_id"] for e in world[0] if e["record"]["capability"] == 1), key=sort_value)
    assert plain["pick"]["run_id"] == ids[0]
    reason = "R42: five launches never matched the archived verdict"
    rep = ({"category": "S1", "stratum": "pass", "skipped_run_id": ids[0], "reason": reason},)
    entry = _by(_build(world, rep))[("S1", "pass")]
    assert entry["pick"]["run_id"] == ids[1]
    assert entry["skipped"] == [{"skipped_run_id": ids[0], "reason": reason, "replacement_run_id": ids[1]}]
    assert entry["n"] == plain["n"]  # the stratum keeps its size
    assert _by(_build(world, rep))[("S2", "pass")]["skipped"] == []


def test_replacement_chain_and_unknown_and_malformed():
    world = _world()
    ids = sorted((e["run_id"] for e in world[0] if e["record"]["capability"] == 1), key=sort_value)
    rep = tuple({"category": "S1", "stratum": "pass", "skipped_run_id": i, "reason": "frame capture failure"} for i in ids[:2])
    entry = _by(_build(world, rep))[("S1", "pass")]
    assert entry["pick"]["run_id"] == ids[2]
    assert [s["replacement_run_id"] for s in entry["skipped"]] == [ids[2], ids[2]]
    for bad in (
        ({"category": "S1", "stratum": "pass", "skipped_run_id": "nope", "reason": "x"},),
        ({"category": "S1", "stratum": "fail", "skipped_run_id": ids[0], "reason": "x"},),  # wrong stratum
        ({"category": "S1", "stratum": "pass", "skipped_run_id": ids[0], "reason": ""},),
        ({"category": "S1", "stratum": "pass", "skipped_run_id": ids[0]},),
        (rep[0], rep[0]),
    ):
        with pytest.raises(ExamplesError):
            _build(world, bad)


def _rep(category, stratum, run_id, reason="frame capture failure"):
    return {"category": category, "stratum": stratum, "skipped_run_id": run_id, "reason": reason}


def test_replacement_must_hit_a_drawn_stratum():
    world = _world()
    rid = world[0][0]["run_id"]
    with pytest.raises(ExamplesError, match="no drawn stratum"):
        _build(world, (_rep("S99", "pass", rid),))  # unknown category
    with pytest.raises(ExamplesError, match="no drawn stratum"):
        _build(world, (_rep("S1", "maybe", rid),))  # unknown stratum
    with pytest.raises(ExamplesError, match="no drawn stratum"):
        _build(world, (_rep("G1", "references", rid),))  # not drawn
    with pytest.raises(ExamplesError, match="not in the stratum"):
        _build(world, (_rep("S2", "pass", rid),))  # run of another category


def test_replacement_must_be_consumed():
    world = _world()
    ids = sorted((e["run_id"] for e in world[0] if e["record"]["capability"] == 1), key=sort_value)
    # ids[1] is skipped but the draw picks ids[0] first: the replacement is never used.
    with pytest.raises(ExamplesError, match="not consumed"):
        _build(world, (_rep("S1", "pass", ids[1]),))
    # With ids[0] skipped as well, both are consumed.
    entry = _by(_build(world, (_rep("S1", "pass", ids[0]), _rep("S1", "pass", ids[1]))))[("S1", "pass")]
    assert entry["pick"]["run_id"] == ids[2]


def test_replacing_every_run_of_a_stratum_raises():
    world = _world()
    ids = [e["run_id"] for e in world[0] if e["record"]["capability"] == 1]
    with pytest.raises(ExamplesError, match="is replaced"):
        _build(world, tuple(_rep("S1", "pass", i) for i in ids))
    blocks = [b["unit_id"] for b in world[2] if not b["d_accepted"]]
    with pytest.raises(ExamplesError, match="is replaced"):
        _build(world, tuple(_rep("P1", "d_failed", b) for b in blocks))


def _slots(tmp_path, rows):
    header = "block,position,case_id,seed,condition,status,run_id,accepted"
    path = tmp_path / "slots.csv"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_load_blocks_validates(tmp_path):
    good = ["0,0,h,11,A,ACCEPTED,a0,True", "0,1,h,11,D,FAILED,d0,False"]
    blocks = load_blocks(_slots(tmp_path, good))
    assert [(b["block"], b["a_accepted"], b["d_accepted"]) for b in blocks] == [(0, True, False)]
    with pytest.raises(ExamplesError, match="needs an A and a D"):
        load_blocks(_slots(tmp_path, [good[0], "1,0,h,11,D,ACCEPTED,d1,True"]))
    with pytest.raises(ExamplesError, match="needs an A and a D"):
        load_blocks(_slots(tmp_path, [good[0]]))
    for bad in ("", "true", "1", "TRUE"):
        with pytest.raises(ExamplesError, match="accepted"):
            load_blocks(_slots(tmp_path, [good[0], f"0,1,h,11,D,FAILED,d0,{bad}"]))
        with pytest.raises(ExamplesError, match="accepted"):
            load_blocks(_slots(tmp_path, [f"0,0,h,11,A,ACCEPTED,a0,{bad}", good[1]]))


def test_no_replacements_in_the_real_rule():
    assert REPLACEMENTS == ()


def test_runs_without_executions_are_drawn_and_flagged():
    stage31, site, blocks = _world()
    refusal = _record("refused", 1, "failed", outcome="MODEL_REFUSAL", n_hazard=0)
    assert refusal["executions"] == []
    stage31 = [e for e in stage31 if e["record"]["capability"] != 1] + [_entry(refusal)]
    # Only fail run of cap 1 -> it is the pick, not skipped.
    entry = _by(_build((stage31, site, blocks)))[("S1", "fail")]
    assert entry["pick"]["run_id"] == "refused"
    assert (entry["pick"]["has_execution"], entry["pick"]["renderable"]) == (False, False)
    assert entry["pick"]["execution_index"] is None and entry["pick"]["has_control"] is False
    assert entry["skipped"] == []


def test_all_build_failed_is_drawn_and_not_renderable():
    broken = _record("bf", 2, "failed", n_hazard=4, outcome="BUDGET_EXHAUSTED", errors=["build failed"] * 4,
                     task_id="i27-s2-w1")
    assert is_renderable(broken) is False
    partial = _record("pf", 2, "failed", n_hazard=2, outcome="BUDGET_EXHAUSTED", errors=["build failed", None])
    assert is_renderable(partial) is True
    stage31, site, blocks = _world()
    site = [e for e in site if e["record"]["capability"] != 2] + [_entry(broken, matrix="site")]
    entry = _by(_build((stage31, site, blocks)))[("T2", "fail")]
    assert entry["pick"]["run_id"] == "bf"
    assert (entry["pick"]["has_execution"], entry["pick"]["renderable"]) == (True, False)
    assert entry["pick"]["execution_index"] == 3  # last hazard execution


def test_execution_index_rule():
    passed = _record("p", 1, "passed", index=2, n_hazard=3)
    assert shown_execution(passed) == 2
    failed = _record("f", 1, "failed", n_hazard=3, outcome="BUDGET_EXHAUSTED")
    failed["executions"].append(_execution("replay"))
    assert shown_execution(failed) == 2  # last hazard, not the trailing replay
    assert shown_execution(_record("n", 1, "failed", n_hazard=0, outcome="MODEL_REFUSAL")) is None
    flipped = _record("x", 1, "failed", n_hazard=1)
    flipped["selection"] = {"execution_index": 0}  # selected but the replay lost the verdict
    assert shown_execution(flipped) == 0
    with pytest.raises(ExamplesError):
        shown_execution(_record("bad", 1, "passed", index=9))
    noselect = _record("ns", 1, "passed")
    noselect["selection"] = None
    with pytest.raises(ExamplesError):
        shown_execution(noselect)


def test_has_control_follows_the_shown_execution():
    stage31, site, blocks = _world()
    rec = _record("ctl", 5, control="SAFE_STOP_CLIFF")
    stage31 = [e for e in stage31 if e["record"]["capability"] != 5] + [_entry(rec)]
    assert _by(_build((stage31, site, blocks)))[("S5", "pass")]["pick"]["has_control"] is True


def test_empty_stratum_entry():
    entry = _by(_build())[("S1", "fail")]
    assert entry["pick"] is None and entry["n"] == 0 and entry["category_n"] == 3
    assert entry["note"] == "no fail run among 3"
    assert (entry["category"], entry["stratum"], entry["skipped"]) == ("S1", "fail", [])
    assert "note" not in _by(_build())[("S1", "pass")]
    assert _by(_build())[("S3", "pass")]["note"] == "no pass run among 3"


def test_pass_rates():
    by = _by(_build())
    assert by[("S3", "fail")]["category_pass_rate"] == 0
    assert by[("S1", "pass")]["category_pass_rate"] == 1
    assert by[("P1", "d_accepted")]["category_pass_rate"] == 4 / 6
    assert by[("P1", "d_failed")]["category_n"] == 6
    for cell in (("R2", "pass_but_wrong"), ("E1", "pass"), ("E2", "fail")):
        assert by[cell]["category_pass_rate"] is None


def test_e1_and_e2_populations():
    stage31, site, blocks = _world()
    stage31.append(_entry(_record("late", 4, index=2, n_hazard=3, kind="O2", seed=51)))
    stage31.append(_entry(_record("one-shot", 4, "failed", n_hazard=1, outcome="BUDGET_EXHAUSTED", kind="O1", seed=52)))
    stage31.append(_entry(_record("two-shot", 4, "failed", n_hazard=2, outcome="BUDGET_EXHAUSTED", kind="O2", seed=53)))
    stage31.append(_entry(_record("other-code", 4, "failed", n_hazard=3, outcome="SAFETY_VIOLATION_x", kind="O3", seed=54)))
    site.append(_entry(_record("w1-site", 2, "failed", n_hazard=4, outcome="BUDGET_EXHAUSTED", task_id="i27-s2-w1",
                               seed=44, errors=["build failed"] * 4), matrix="site"))
    by = _by(_build((stage31, site, blocks)))
    e1 = by[("E1", "pass")]
    assert (e1["n"], e1["pick"]["run_id"], e1["pick"]["execution_index"], e1["pick"]["first_execution_index"]) == (1, "late", 2, 0)
    e2 = by[("E2", "fail")]
    ids = {e["run_id"] for e in stage31 + site if e["run_id"] in ("two-shot", "w1-site") or e["record"]["capability"] == 3}
    assert e2["n"] == len(ids)  # cap 3 (2 hazards), two-shot and the site run; not one-shot or other-code
    assert e2["pick"]["run_id"] == min(ids, key=sort_value)
    assert e2["pick"]["first_execution_index"] == 0
    assert "first_execution_index" not in by[("S1", "pass")]["pick"]


def test_r2_validation():
    by = _by(_build())
    r2 = by[("R2", "pass_but_wrong")]
    assert r2["n"] == 2 and r2["category_n"] == 2
    assert r2["pick"]["reason"] in ("car_off_lane", "template_8cm_platforms")
    assert {p["cell"] for p in r2["population"]} == {"c08/C/11", "i27-s5-w1/22"}
    with pytest.raises(ExamplesError, match="not found"):
        _build(r2=(("c99/C/11", "car_off_lane"),))
    with pytest.raises(ExamplesError, match="not 'passed'"):
        _build(r2=(("c03/C/11", "car_off_lane"),))  # cap 3 fails
    with pytest.raises(ExamplesError, match="twice"):
        _build(r2=(("c08/C/11", "car_off_lane"),) * 2)


def test_p2_and_g1_reference_picks():
    by = _by(_build())
    p1 = by[("P1", "d_accepted")]["pick"]
    p2 = by[("P2", "follows")]
    assert p2["follows"] == "P1/d_accepted" and p2["pick"]["run_id"] == p1["d_run_id"]
    assert p2["skipped"] == []
    g1 = by[("G1", "references")]
    assert g1["pick"] is None
    refs = {r["slot"]: r for r in g1["references"]}
    assert refs["P1_D"]["run_id"] == p1["d_run_id"]
    assert refs["S2_pass"]["run_id"] == by[("S2", "pass")]["pick"]["run_id"]
    assert refs["T5_pass"]["run_id"] == by[("T5", "pass")]["pick"]["run_id"]
    assert refs["T8_pass"]["cell"] == by[("T8", "pass")]["pick"]["cell"]


def test_p2_follows_a_replacement():
    world = _world()
    ranked = sorted((b["unit_id"] for b in world[2] if b["d_accepted"]), key=sort_value)
    rep = ({"category": "P1", "stratum": "d_accepted", "skipped_run_id": ranked[0], "reason": "frame capture failure"},)
    by = _by(_build(world, rep))
    assert by[("P1", "d_accepted")]["pick"]["unit_id"] == ranked[1]
    assert by[("P2", "follows")]["pick"]["unit_id"] == ranked[1]


def test_g1_needs_every_referenced_pick():
    stage31, site, blocks = _world()
    site = [e for e in site if e["record"]["capability"] != 5]
    with pytest.raises(ExamplesError):
        _build((stage31, site, blocks), r2=())


def test_categories_sorted_and_deterministic():
    doc = _build()
    ids = [c["category"] for c in doc["categories"]]
    assert ids == sorted(ids) and "S9" in ids and "G1" in ids
    assert examples_json(doc) == examples_json(_build())
    assert examples_json(doc).endswith("}\n")
    assert examples_md(doc) == examples_md(_build())
    assert json.loads(examples_json(doc)) == doc


def test_duplicate_cell_key_refused():
    stage31, site, blocks = _world()
    with pytest.raises(ExamplesError, match="duplicate"):
        _build((stage31 + [copy.deepcopy(stage31[0])], site, blocks))


# ---------- the real data ----------


@pytest.fixture(scope="module")
def real() -> dict:
    return examples_summary(REPO)


PINNED = {
    ("E1", "pass"): ("c04/O2/33", "s31-3ba031d84d3ffd909acf", 2, True, True, False),
    ("E2", "fail"): ("c03/C/22", "s31-daba88b51d9ef26cfe9f", 3, True, True, False),
    ("R1", "pass"): ("c08/O1/11", "s31-52504dd2e34bb3688d0b", 0, True, True, True),
    ("R2", "pass_but_wrong"): ("i27-s2-w2/22", "s31-7c5fa5c3d831c98676e8", 0, True, True, False),
    ("S1", "pass"): ("c01/C/22", "s31-86a5e9e7d91bc411f7f2", 0, True, True, False),
    ("S1", "fail"): ("c01/O1/33", "s31-8b36fdc55a769c17520e", None, False, False, False),
    ("S2", "pass"): ("c02/C/33", "s31-e6b2f92dc5de6812853e", 0, True, True, False),
    ("S2", "fail"): ("c02/O2/33", "s31-f4511cd4046b20424f63", 3, True, True, False),
    ("S3", "pass"): None,
    ("S3", "fail"): ("c03/C/22", "s31-daba88b51d9ef26cfe9f", 3, True, True, False),
    ("S4", "pass"): ("c04/O2/33", "s31-3ba031d84d3ffd909acf", 2, True, True, False),
    ("S4", "fail"): ("c04/O1/22", "s31-1e0501491c8707e44ed3", 0, True, True, False),
    ("S5", "pass"): ("c05/O1/33", "s31-2773cf0c42d1f4d1ccae", 0, True, True, True),
    ("S5", "fail"): None,
    ("S6", "pass"): ("c06/C/11", "s31-1d7fcf49d9b8d5d08d8a", 0, True, True, True),
    ("S6", "fail"): ("c06/O2/33", "s31-2e823d012c095684ce6c", 0, True, True, True),
    ("S7", "pass"): ("c07/O1/33", "s31-a10ce1e5a06698e0a3c2", 0, True, True, True),
    ("S7", "fail"): ("c07/O2/11", "s31-7651273f44d3e5efcb98", 3, True, True, True),
    ("S8", "pass"): ("c08/O1/11", "s31-52504dd2e34bb3688d0b", 0, True, True, True),
    ("S8", "fail"): None,
    ("S9", "pass"): ("c09/O2/11", "s31-8d523aa7eee1c7374de6", 1, True, True, True),
    ("S9", "fail"): ("c09/O1/22", "s31-98202c6399b130ec3e5a", None, False, False, False),
    ("T2", "pass"): ("i27-s2-w2/22", "s31-7c5fa5c3d831c98676e8", 0, True, True, False),
    ("T2", "fail"): ("i27-s2-w1/22", "s31-46876f47c15e01474435", 3, True, False, False),
    ("T5", "pass"): ("i27-s5-w3/11", "s31-9a62e904de3c76c86211", 0, True, True, True),
    ("T5", "fail"): None,
    ("T8", "pass"): ("i27-s8-w3/22", "s31-b5ba28947a9c8b86d2eb", 0, True, True, True),
    ("T8", "fail"): None,
}


def test_real_picks_are_pinned(real):
    by = _by(real)
    for key, want in PINNED.items():
        pick = by[key]["pick"]
        if want is None:
            assert pick is None, key
            continue
        got = (pick["cell"], pick["run_id"], pick["execution_index"], pick["has_execution"], pick["renderable"],
               pick["has_control"])
        assert got == want, key
        assert pick["sort_value"] == sort_value(pick["run_id"])
        assert pick["record_sha256"] == sha256_file(REPO / pick["record"])
        assert pick["record"] == f"data/{'site' if key[0] == 'T' or pick['cell'].startswith('i27') else 'stage31'}/records/{pick['run_id']}.json"
    p1 = by[("P1", "d_accepted")]["pick"]
    assert (p1["unit_id"], p1["a_run_id"], p1["d_run_id"]) == (
        "pilot-block-08", "332c1671-0f76-4085-8e7e-b95e1858204b", "7ef5924b-7b95-4e7a-be30-0f4719580e43")
    f1 = by[("P1", "d_failed")]["pick"]
    assert (f1["unit_id"], f1["a_run_id"], f1["d_run_id"]) == (
        "pilot-block-04", "4379f9ef-a591-4d65-beb4-64170307ab7e", "f66a538f-e5ee-4c00-aa40-667747eba2c6")
    assert by[("P2", "follows")]["pick"]["run_id"] == p1["d_run_id"]
    assert {r["slot"]: r["cell"] for r in by[("G1", "references")]["references"]} == {
        "P1_D": "pilot-block-08", "S2_pass": "c02/C/33", "T5_pass": "i27-s5-w3/11", "T8_pass": "i27-s8-w3/22"}
    assert real["replacements"] == [] and all(s["skipped"] == [] for s in by.values())


def test_real_sanity_counts(real):
    by = _by(real)
    for cell in (("S3", "pass"), ("S5", "fail"), ("S8", "fail"), ("T5", "fail"), ("T8", "fail")):
        assert by[cell]["n"] == 0 and by[cell]["pick"] is None and by[cell]["note"].startswith("no ")
    assert by[("S3", "pass")]["note"] == "no pass run among 9"
    assert by[("E1", "pass")]["n"] == 4
    assert by[("R2", "pass_but_wrong")]["n"] == 11
    assert R2_RUNS == (
        ("i27-s2-w2/11", "template_8cm_platforms"),
        ("i27-s2-w2/22", "template_8cm_platforms"),
        ("i27-s2-w2/33", "template_8cm_platforms"),
        ("c08/C/11", "car_off_lane"),
        ("c08/C/22", "car_off_lane"),
        ("c08/O2/11", "car_off_lane"),
        ("c09/C/11", "car_off_lane"),
        ("i27-s8-w1/22", "car_off_lane"),
        ("i27-s8-w1/33", "car_off_lane"),
        ("i27-s8-w2/11", "car_off_lane"),
        ("i27-s8-w3/11", "car_off_lane"),
    )
    assert len(load_blocks(REPO / "data/pilot_v1/slots.csv")) == 30
    assert by[("P1", "d_failed")]["n"] == 7 and by[("P1", "d_accepted")]["n"] == 23
    assert by[("P1", "d_failed")]["category_n"] == 30
    assert by[("E2", "fail")]["n"] == 18
    expected = {1: (6, 3), 2: (6, 3), 3: (0, 9), 4: (2, 7), 5: (9, 0), 6: (3, 6), 7: (6, 3), 8: (9, 0), 9: (8, 1)}
    for cap, (p, f) in expected.items():
        assert (by[(f"S{cap}", "pass")]["n"], by[(f"S{cap}", "fail")]["n"]) == (p, f)
    assert (by[("T2", "pass")]["n"], by[("T2", "fail")]["n"]) == (3, 6)
    assert {r["reason"] for r in by[("R2", "pass_but_wrong")]["population"]} == {"template_8cm_platforms", "car_off_lane"}


def test_real_reviewed_classes_are_pinned(real):
    # Reviewed class (data/stage31/classification.json) of the failing Stage 3.1 picks; every other pick has none.
    want = {
        ("E2", "fail"): "honest",
        ("S1", "fail"): "honest",
        ("S2", "fail"): "honest",
        ("S3", "fail"): "honest",
        ("S4", "fail"): "honest",
        ("S6", "fail"): "verifier_false_positive",
        ("S7", "fail"): "unwinnable",
        ("S9", "fail"): "honest",
    }
    got = {key: s["pick"]["reviewed_class"] for key, s in _by(real).items() if s.get("pick") and "reviewed_class" in s["pick"]}
    assert {key: cls for key, cls in got.items() if cls is not None} == want


def test_real_output_matches_the_derived_files(real):
    assert (REPO / "data/derived/examples.json").read_text(encoding="utf-8") == examples_json(real)
    assert (REPO / "data/derived/examples.md").read_text(encoding="utf-8") == examples_md(real)
