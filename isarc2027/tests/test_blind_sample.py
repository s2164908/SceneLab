import random
from pathlib import Path

import pytest

from study.blind.sample import (
    Quota,
    Unit,
    census,
    order_key,
    pipe_unit,
    record_unit,
    sample_units,
)
from study.sample import Bundle


def _unit(i: int, family: str = "stage31", stratum: str = "pass", capability: str = "1",
          block: str | None = None) -> Unit:
    return Unit(
        unit_id=f"{family}-{i}", family=family, stratum=stratum,
        block=block or f"{family}:t{i}:11", capability=capability, run_id=f"r{i}",
        task_id=f"t{i}", exec_index=0, replay_seed=None,
    )


def _pool() -> list[Unit]:
    units = []
    for i in range(40):
        units.append(_unit(i, stratum="pass" if i % 2 else "fail", capability=str(i % 5)))
    for i in range(40, 70):
        units.append(_unit(i, family="pipe", stratum=("pass", "fail", "abstain")[i % 3],
                           capability="pipe"))
    return units


QUOTAS = [Quota("stage31", "pass", 6), Quota("stage31", "fail", 6), Quota("pipe", "fail", 4)]


def test_result_does_not_depend_on_input_order():
    pool = _pool()
    first, _ = sample_units(pool, QUOTAS)
    shuffled = pool[:]
    random.Random(1).shuffle(shuffled)
    second, _ = sample_units(shuffled, QUOTAS)
    assert [u.unit_id for u in first] == [u.unit_id for u in second]


def test_takes_the_lowest_hash_first():
    pool = [_unit(i, capability=str(i)) for i in range(10)]
    taken, skips = sample_units(pool, [Quota("stage31", "pass", 3)])
    expected = sorted(pool, key=lambda u: order_key(20261106, u.unit_id))[:3]
    assert taken == expected
    assert skips == []


def test_capability_cap_applies_to_stage31_and_site_only():
    pool = [_unit(i, capability="5") for i in range(6)]
    pool += [_unit(i, family="pipe", capability="pipe") for i in range(6, 12)]
    with pytest.raises(ValueError, match="only 2 eligible"):
        sample_units(pool, [Quota("stage31", "pass", 3)])
    taken, _ = sample_units(pool, [Quota("pipe", "pass", 5)])
    assert len(taken) == 5


def test_one_unit_per_block_across_strata_and_skips_are_logged():
    pool = [_unit(1, stratum="fail", block="b"), _unit(2, stratum="pass", block="b"),
            _unit(3, stratum="pass", capability="2")]
    # a seed under which the blocked unit 2 is reached before unit 3, so its skip must be logged
    seed = next(k for k in range(100) if order_key(k, "stage31-2") < order_key(k, "stage31-3"))
    taken, skips = sample_units(
        pool, [Quota("stage31", "fail", 1), Quota("stage31", "pass", 1)], seed=seed)
    assert [u.unit_id for u in taken] == ["stage31-1", "stage31-3"]
    assert skips == [{"family": "stage31", "stratum": "pass", "unit_id": "stage31-2",
                      "reason": "block already taken"}]


def test_usable_rejection_takes_the_next_and_records_the_reason():
    pool = [_unit(i, capability=str(i)) for i in range(5)]
    order = sorted(pool, key=lambda u: order_key(20261106, u.unit_id))
    bad = order[0].unit_id
    taken, skips = sample_units(
        pool, [Quota("stage31", "pass", 2)],
        usable=lambda u: "replay verdict did not match" if u.unit_id == bad else None,
    )
    assert [u.unit_id for u in taken] == [order[1].unit_id, order[2].unit_id]
    assert skips == [{"family": "stage31", "stratum": "pass", "unit_id": bad,
                      "reason": "replay verdict did not match"}]


def test_duplicate_unit_ids_are_rejected():
    with pytest.raises(ValueError, match="not unique"):
        sample_units([_unit(1), _unit(1)], [Quota("stage31", "pass", 1)])


def _record(status="failed", selection=None, executions=None):
    return {"run_id": "s31-x", "task_id": "o2-c3", "capability": 3, "seed": 22,
            "status": status, "outcome_code": "BUDGET_EXHAUSTED", "selection": selection,
            "executions": executions or []}


def _execution(purpose="hazard", preds=None, outcome="FELL", violation=None, path="ev"):
    return {"purpose": purpose, "evidence_dir": path,
            "verification": {"predicates": preds if preds is not None else {"a": True, "b": False},
                             "outcome_code": outcome, "control_passed": None,
                             "safety_violation": violation, "error": None}}


def test_record_unit_shows_the_last_hazard_execution_of_a_failed_run():
    rec = _record(executions=[_execution(path="e0"), _execution(purpose="replay", path="r"),
                              _execution(path="e1")])
    seen = []
    unit = record_unit(rec, "stage31", lambda p: seen.append(p) or True)
    assert unit.exec_index == 1 and seen == ["e1"]
    assert unit.stratum == "fail" and unit.block == "stage31:o2-c3:22"
    assert unit.verdicts["verify_v3_run_status"] == "failed"


def test_record_unit_shows_the_selected_execution_and_judges_it_alone():
    rec = _record(status="failed", selection={"execution_index": 0},
                  executions=[_execution(preds={"a": True}, outcome="PLACED"),
                              _execution(path="e1")])
    unit = record_unit(rec, "stage31", lambda p: True)
    assert unit.exec_index == 0 and unit.stratum == "pass"
    assert unit.verdicts["verify_v3_execution"] == "pass"


@pytest.mark.parametrize("preds,violation", [({}, None), ({"a": True}, "water_entry")])
def test_no_predicates_or_a_safety_violation_is_a_fail(preds, violation):
    rec = _record(executions=[_execution(preds=preds, violation=violation)])
    assert record_unit(rec, "stage31", lambda p: True).stratum == "fail"


def test_runs_without_an_episode_are_not_units():
    assert record_unit(_record(executions=[]), "site", lambda p: True) is None
    assert record_unit(_record(executions=[_execution()]), "site", lambda p: False) is None
    assert record_unit(_record(status="attention", executions=[_execution()]), "stage31",
                       lambda p: True) is None


def test_pipe_unit_and_census():
    bundle = Bundle("run-a", "D", "heldout-03", 33, 22, "abstain", {("chase", 0): Path("x.png")})
    unit = pipe_unit(bundle)
    assert unit.unit_id == "run-a:22" and unit.block == "pipe:heldout-03:33"
    assert unit.stratum == "abstain" and unit.verdicts["V"] == "abstain"
    assert census([unit, _unit(1), _unit(2, stratum="fail")]) == {
        "pipe": {"abstain": 1}, "stage31": {"pass": 1, "fail": 1}}
