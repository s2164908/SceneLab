"""Per-run AC, neglect, CM1/CM2 and OC2 from run records (offline: scripted roles, fake executor)."""

from __future__ import annotations

import uuid
from typing import Any

from scenelab.eval_v2.run_metrics import (
    attribution,
    coupling_summary,
    couplings,
    neglected,
    oc2,
    patches,
    run_metrics,
)
from scenelab.runs_v2.record import RunRecordV2, record_of
from tests.runs_v2.test_record import edit, ma_record
from tests.runs_v2.test_study2 import NUDGE_MUG, Q2Model
from tests.runs_v2.test_study2 import run as run_study2


def test_the_carving_repair_is_correctly_attributed() -> None:
    rec = ma_record()
    ac = attribution(rec)
    # f1 (hint /objects/cart_01/nav/role) on each extended root: its first child carves the cart.
    assert ac.judged >= 2 and ac.correct == ac.judged and ac.share == 1.0
    assert ac.no_hint >= 1  # f2 cites nothing and has no hint
    assert neglected(rec) == []


def test_patch_facts_come_from_the_stored_specs() -> None:
    rec = ma_record()
    ps = patches(rec)
    assert ps and len(ps) == sum(1 for c in rec.candidates if c.parent_id is not None)
    carve = [p for p in ps if "/objects/cart_01/nav/role" in p.touched]
    assert carve and all(e.value == "NAV_ROLE_CHANGED" for p in carve for e in p.events)
    assert all(
        p.parent_gates["H.dyn_stuck"] is False and p.child_gates["H.dyn_stuck"] is True
        for p in carve
    )


def test_coupling_counts_global_domains_but_not_in_domain_repairs() -> None:
    rec = ma_record()
    cs = couplings(rec)
    assert cs and all(c.cm1 for c in cs)  # navigation and lighting are global domains
    assert not any(c.cm2 for c in cs)  # the stuck robot flips inside the navigation domain
    assert coupling_summary(rec) == {
        "cm1": 1.0,
        "cm2": 0.0,
        "n_cm1": len(patches(rec)),
        "n_cm2": len(cs),
    }


def _edit_child_gate(rec: RunRecordV2, gate: str, passed: bool) -> RunRecordV2:
    doc: dict[str, Any] = rec.model_dump(mode="json")
    for c in doc["candidates"]:
        if c["parent_id"] and c["report"]:
            for g in c["report"]["results"]:
                if g["gate"] == gate:
                    g["passed"] = passed
    return RunRecordV2.model_validate(doc)


def test_oc2_counts_a_failure_outside_the_patch_domains() -> None:
    rec = ma_record()
    assert oc2(rec).misses == 0 and oc2(rec).children > 0
    # OB-ROBOT (robot, motion) failing after a navigation or lighting change is an invalidation miss.
    broken = _edit_child_gate(rec, "OB-ROBOT", False)
    o = oc2(broken)
    # Only children of the (unedited) roots: a grandchild's parent already failed OB-ROBOT.
    kinds = {c.candidate_id: c.kind for c in broken.candidates}
    of_roots = [p for p in patches(broken) if p.events and kinds[p.parent_id] == "root"]
    assert 0 < o.misses == len(of_roots) < o.children
    assert all(g == "OB-ROBOT" for _, g in o.missed_gates) and o.notified is None
    assert coupling_summary(broken)["cm2"] == len(of_roots) / o.children


def test_a_build_failure_is_not_an_invalidation_miss() -> None:
    rec = ma_record()
    doc: dict[str, Any] = rec.model_dump(mode="json")
    for c in doc["candidates"]:
        if c["report"]:
            c["report"]["results"].append(
                {
                    "gate": "H.compiles",
                    "kind": "static",
                    "hard": True,
                    "passed": c["parent_id"] is None,
                }
            )
    assert oc2(RunRecordV2.model_validate(doc)).misses == 0


def test_neglect_is_a_blocking_finding_no_later_patch_targeted() -> None:
    rec = ma_record()
    doc: dict[str, Any] = rec.model_dump(mode="json")
    first = next(f for f in doc["findings"] if f["severity"] == "blocking")
    first["pointer_hints"] = ["/lighting/sun"]
    first["gate"] = (
        "H.never_passes"  # a failure that stays a failure: no candidate passes this gate
    )
    assert neglected(RunRecordV2.model_validate(doc)) == [first["finding_id"]]


def test_a_resolved_finding_is_not_neglected() -> None:
    """23 Oct: a blocking finding whose gate passes on a later candidate of its lineage is resolved, not a
    visible failure left untargeted, even when no patch touched its hint (the stuck root here is fixed by
    the cart's carving, which the finding's lighting hint does not name)."""
    from scenelab.eval_v2.run_metrics import neglect
    from scenelab.runs_v2.record import resolved_by_candidate

    rec = ma_record()
    doc: dict[str, Any] = rec.model_dump(mode="json")
    first = next(f for f in doc["findings"] if f["severity"] == "blocking")
    first["pointer_hints"] = ["/lighting/sun"]
    edited = RunRecordV2.model_validate(doc)
    assert any(first["finding_id"] in ids for ids in resolved_by_candidate(edited).values())
    found, eligible = neglect(edited)
    assert first["finding_id"] not in found
    _, eligible_before = neglect(RunRecordV2.model_validate({**doc, "findings": []}))
    assert eligible_before == 0 and eligible < len(doc["findings"])


def test_hy_splits_oc2_by_notification() -> None:
    roles, result, _ = run_study2("Hy", Q2Model({("zone_owner_2", "draft"): [NUDGE_MUG]}))
    rec = record_of(
        result,
        run_id=uuid.uuid4(),
        track="G",
        task_id="q2",
        construction=[s.as_json() for s in roles.steps],
    )
    o = oc2(rec)
    assert o.notified is not None and o.not_notified is not None
    assert o.notified[0] + o.not_notified[0] == o.children
    row = run_metrics(rec)
    assert row["cell"] == "Q2-Hy" and row["oc2"]["children"] == o.children


def test_hy_inv_has_no_notified_split() -> None:
    roles, result, _ = run_study2("Hy-inv", Q2Model())
    rec = record_of(
        result,
        run_id=uuid.uuid4(),
        track="G",
        task_id="q2",
        construction=[s.as_json() for s in roles.steps],
    )
    assert oc2(rec).notified is None


# --- review hardening ---------------------------------------------------------------------------
def _drop_child_report(rec: RunRecordV2, which: int) -> RunRecordV2:
    """The record with the which-th child's execution removed, as for a child that failed to build."""
    doc: dict[str, Any] = rec.model_dump(mode="json")
    children = [c for c in doc["candidates"] if c["parent_id"] is not None and c["report"]]
    c = children[which]
    c.update(report=None, eligible=False, q_det=None, exec_index=None)
    return RunRecordV2.model_validate(doc)


def test_cm1_counts_every_accepted_patch_but_cm2_only_those_with_verdicts() -> None:
    rec = ma_record()
    base = coupling_summary(rec)
    unbuilt = _drop_child_report(rec, 0)
    s = coupling_summary(unbuilt)
    assert s["n_cm1"] == base["n_cm1"]  # CM1 is event-based: the unbuilt child still counts
    assert s["n_cm2"] is not None and base["n_cm2"] is not None and s["n_cm2"] < base["n_cm2"]
    o = oc2(unbuilt)
    assert o.unjudged >= 1  # the dropped child is visible, not silently absent
    assert run_metrics(unbuilt)["oc2"]["unjudged"] == o.unjudged


def test_a_repeated_obligation_is_judged_in_its_family() -> None:
    """The verifier names a repeated obligation OB-ROBOT_1: its flips are judged like OB-ROBOT's."""
    rec = ma_record()
    doc: dict[str, Any] = rec.model_dump(mode="json")
    for c in doc["candidates"]:
        if c["report"]:
            for g in list(c["report"]["results"]):
                if g["gate"] == "OB-ROBOT":
                    twin = dict(g, gate="OB-ROBOT_1")
                    if c["parent_id"]:
                        twin["passed"] = False
                    c["report"]["results"].append(twin)
    o = oc2(RunRecordV2.model_validate(doc))
    assert o.misses > 0
    assert {g for _, g in o.missed_gates} == {"OB-ROBOT_1"}


def test_the_row_carries_the_denominators_a_rate_needs() -> None:
    row = run_metrics(ma_record())
    assert set(row["ac"]) == {"share", "judged", "correct", "no_hint", "not_extended"}
    assert "neglect_eligible" in row and set(row["coupling"]) == {"cm1", "cm2", "n_cm1", "n_cm2"}


def test_hy_without_its_construction_steps_has_no_notified_split() -> None:
    _, result, _ = run_study2("Hy", Q2Model())
    rec = record_of(result, run_id=uuid.uuid4(), track="G", task_id="q2")  # no construction given
    o = oc2(rec)
    assert o.notified is None and o.not_notified is None


def test_hy_counts_a_child_ambiguous_when_a_notifying_and_a_silent_unit_produced_its_spec() -> None:
    """P2-N8: the notified split maps units to candidates by spec hash; a hash that both a notifying and a
    silent unit produced cannot be placed, so its child leaves the split and is counted ambiguous.  The
    scripted run's own split decides which kind of unit is added (under the D7 rules every child unit here
    notifies the robot owner): one of the opposite kind, producing an eligible child's spec."""
    roles, result, _ = run_study2("Hy", Q2Model({("zone_owner_2", "draft"): [NUDGE_MUG]}))
    steps = [s.as_json() for s in roles.steps]
    rec = record_of(result, run_id=uuid.uuid4(), track="G", task_id="q2", construction=steps)
    before = oc2(rec)
    assert before.notified is not None and before.not_notified is not None
    assert before.children >= 1 and before.ambiguous == 0
    notifying = {s["unit"] for s in steps if s["stage"] == "notify" and s["outcome"] != "no_budget"}
    notified_specs = {
        s["spec_sha256"] for s in steps if s["stage"] == "result" and s["unit"] in notifying
    }
    eligible = {
        str(p.candidate_id) for p in patches(rec) if p.events and p.parent_gates and p.child_gates
    }
    child = next(c for c in rec.candidates if str(c.candidate_id) in eligible)
    shared = str(child.spec_sha256)
    result_step = {"unit": "child-other-0", "stage": "result", "role": "router", "outcome": "proposed",
                   "spec_sha256": shared}  # fmt: skip
    if shared in notified_specs:  # the child's unit notified: add a silent unit with the same spec
        extra = [result_step]
    else:  # the child's unit was silent: add a notifying one
        notify = {
            "unit": "child-other-0",
            "stage": "notify",
            "role": "lighting_service",
            "outcome": "ack",
        }
        extra = [notify, result_step]
    edited = edit(rec, construction=[*steps, *extra])
    after = oc2(edited)
    same_spec = sum(
        1
        for c in rec.candidates
        if str(c.candidate_id) in eligible and str(c.spec_sha256) == shared
    )
    assert after.ambiguous == same_spec >= 1 and after.children == before.children
    assert after.notified is not None and after.not_notified is not None
    assert after.notified[0] + after.not_notified[0] + after.ambiguous == after.children
    assert run_metrics(edited)["oc2"]["ambiguous"] == same_spec
