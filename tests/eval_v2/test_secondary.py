"""Study 1's secondary estimates (``eval_v2.secondary``; 06 §4.3, §5.5): estimates with intervals, never p-values."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.errors import PatchRejection, V2ErrorCode
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import G, R
from tests.eval_v2.test_sensitivities import analysis
from tests.eval_v2.test_threshold_sensitivity import _run, campaign


def _swap(runs: list[RunRecordV2], new: RunRecordV2) -> list[RunRecordV2]:
    return [new if (r.cell, r.task_id) == (new.cell, new.task_id) else r for r in runs]


def test_h_w_is_s_struct_minus_s_star_where_s_star_ran() -> None:
    runs = _swap(campaign(), _run("S*-struct", G[0], True))  # S*-struct passes one block S* fails
    h_w = analysis(runs)["secondary"]["h_w"]
    assert h_w["pooled"]["n"] == len(G) + len(R) and h_w["pooled"]["discordant"]["a_only"] == 1
    assert h_w["pooled"]["delta"] == pytest.approx(1 / (len(G) + len(R)))
    assert h_w["by_track"]["G"]["n"] == len(G) and h_w["by_track"]["R"]["delta"] == 0.0
    ci = h_w["pooled"]["ci95"]
    assert "p_value" not in h_w["pooled"] and ci[0] < 0 < ci[1]


def test_denied_repeats_count_repeat_rejections_per_run() -> None:
    repeat = PatchRejection(code=V2ErrorCode.REPEAT, step="7", message="repeat", field_errors=[])
    other = PatchRejection(code=V2ErrorCode.SPEC_INVALID, step="3", message="bad", field_errors=[])
    # the scripted base run has rejections of its own: start every run from none
    runs = [r.model_copy(update={"rejections": []}) for r in campaign()]
    first = next(r for r in runs if r.cell == "S*" and r.task_id == G[0])
    runs = _swap(runs, first.model_copy(update={"rejections": [repeat, repeat, other]}))
    out = analysis(runs)["secondary"]["denied_repeats"]
    s_star = out["S*"]
    assert s_star["runs"] == len(G) + len(R)
    assert s_star["mean_per_run"] == pytest.approx(2 / (len(G) + len(R)))
    assert (s_star["runs_with_one"]["k"], s_star["runs_with_one"]["n"]) == (1, len(G) + len(R))
    assert out["MA"]["runs_with_one"]["k"] == 0


def _t_first(rec: RunRecordV2, seed: str, t: float) -> RunRecordV2:
    doc: dict[str, Any] = rec.model_dump(mode="json")
    for g in doc["replays"][seed]["results"]:
        if g["gate"] == "H.dyn_stuck":
            g["t_first_s"] = t
    return RunRecordV2.model_validate(doc)


def test_t_first_on_the_selected_replays_and_on_the_round_0_roots() -> None:
    runs = campaign()
    static = [r for r in runs if r.cell == "MA-static" and r.track == "G"]
    runs = _swap(runs, _t_first(static[0], "22", 4.0))
    runs = _swap(runs, _t_first(static[1], "22", 8.0))
    out = analysis(runs)["secondary"]["t_first"]
    sel = out["MA-static"]["selected_on_replay"]
    # every MA-static run fails stuck on seed 22; two of them carry a time
    assert sel["with_a_dynamic_failure"]["k"] == 2 and sel["t_first_median_s"] == pytest.approx(6.0)
    # MA's three roots get stuck at 6.2 s in-loop; the synthetic Track R records reuse those roots (a real
    # Track R run's round-0 root is the shared one, which ``round0_roots`` leaves out)
    roots = out["MA"]["round0_roots_in_loop"]
    assert roots["t_first_median_s"] == pytest.approx(6.2)
    assert roots["with_a_dynamic_failure"]["n"] == 3 * (len(G) + len(R))
    assert out["MA"]["selected_on_replay"]["with_a_dynamic_failure"]["k"] == 0


def test_idr_reads_the_protected_ids_from_the_record() -> None:
    runs = campaign()
    old = next(r for r in runs if r.cell == "MA" and r.task_id == G[0])
    runs = _swap(runs, old.model_copy(update={"protected_ids": None}))  # a record written before
    out = analysis(runs)["secondary"]["idr"]
    ma_g = out["MA"]["G"]
    assert ma_g["runs"] == len(G) and ma_g["undefined"] == 1
    # the carving changes one of the 23 protected fields
    assert ma_g["idr_median"] == pytest.approx(1 / 23)
    assert "R" in out["MA"] and out["MA"]["R"]["runs"] == len(R)


def test_h_s_reads_ma_and_bx3_at_matched_executions_and_bxk_by_chains() -> None:
    import uuid

    from scenelab.eval_v2.confirmatory import BlockOutcomes
    from scenelab.eval_v2.secondary import h_s
    from scenelab.runs_v2.record import record_of
    from tests.runs_v2.test_baselines import _b3, _root
    from tests.runs_v2.test_ma_roles import ScriptedModel
    from tests.runs_v2.test_record import edit, ma_record

    runner, _ = _b3(ScriptedModel())
    b3 = record_of(runner.run(seeded_root=_root()), run_id=uuid.uuid4(), track="R", task_id="r-1")
    ma = edit(
        ma_record("R"), task_id="r-1"
    )  # roots fail a visible gate (executions 0-2), children pass
    outcomes = BlockOutcomes(dvc={"MA": {"r-1": 1}, "B3": {"r-1": 0}}, track={"r-1": "R"})
    out = h_s([ma, b3], outcomes)
    assert out["final_ma_minus_b3"]["delta"] == 1.0 and out["final_ma_minus_b3"]["n"] == 1
    first, fourth, last = out["anytime"][0], out["anytime"][3], out["anytime"][7]
    assert (first["MA"]["k"], first["B3"]["k"]) == (0, 1) and first["ma_minus_b3"]["delta"] == -1.0
    assert fourth["MA"]["k"] == 1  # MA's first visible-valid child is its fourth execution
    assert last["MA"]["coverage"] == 0 and last["B3"]["coverage"] == 1  # MA executed 7, Bx3 8
    assert [row["in_loop_visible_valid"]["k"] for row in out["b_k"]] == [1, 1, 1]
    assert out["b_k"][0]["derived_dvc"]["n"] == 0 and out["b_k"][1]["derived_dvc"] is None
    assert "Track R repair" in out["outcome"]


def _predicting_ma_record() -> RunRecordV2:
    """An MA run whose evolution drafts predict ``H.dyn_stuck`` (the scripted model's replies, with the field added)."""
    import json
    import uuid
    from itertools import count

    from scenelab.runs_v2.caps import Budget, caps_for
    from scenelab.runs_v2.ma_roles import MARoles
    from scenelab.runs_v2.record import record_of
    from scenelab.runs_v2.scheduler import RunScheduler
    from tests.runs_v2.support import fake_report
    from tests.runs_v2.test_ma_roles import CAT, GOAL, ScriptedModel
    from tests.runs_v2.test_single_agent import FakeEvidence

    class Predicting(ScriptedModel):
        def __call__(self, call: Any) -> Any:
            text, cost = super().__call__(call)
            if call.role == "evolution":
                text = json.dumps(json.loads(text) | {"predicted_gate": "H.dyn_stuck"})
            return text, cost

    ticks = count()
    budget = Budget(caps_for("MA"), clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=Predicting(),
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="MA",
        budget=budget,
        evidence=FakeEvidence(),
    )
    result = RunScheduler(
        cell="MA",
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    ).run()
    return record_of(result, run_id=uuid.uuid4(), track="G", task_id="g-1")


def test_conformance_compares_declared_with_computed_events_and_the_predicted_gate() -> None:
    from scenelab.eval_v2.secondary import conformance
    from scenelab.runs_v2.record import recompute

    rec = _predicting_ma_record()
    children = [c for c in rec.candidates if c.parent_id is not None]
    assert children and all(
        c.declared_events and c.predicted_gate == "H.dyn_stuck" for c in children
    )
    assert recompute(rec) == []
    clean = conformance([rec])["MA"]
    assert clean["events"]["k"] == 0 and clean["events"]["n"] == len(children)
    assert clean["predicted_gate"]["k"] == 0  # every child passes the stuck gate it predicted
    doc: dict[str, Any] = rec.model_dump(mode="json")
    kids = [c for c in doc["candidates"] if c["parent_id"] is not None]
    kids[0]["declared_events"] = [
        "LIGHT_CHANGED"
    ]  # it changed the cart's nav role: undeclared and overdeclared
    kids[1]["predicted_gate"] = "H.no_such_gate"  # a gate the report lacks counts as missed
    kids[2]["predicted_gate"] = "vision"  # names no gate: counted apart
    forged = conformance([RunRecordV2.model_validate(doc)])["MA"]
    assert (
        forged["events"]["k"],
        forged["events"]["undeclared"],
        forged["events"]["overdeclared"],
    ) == (1, 1, 1)
    assert (forged["predicted_gate"]["k"], forged["predicted_gate"]["n"]) == (1, len(children) - 1)
    assert forged["predicted_gate"]["vision_predictions"] == 1
    from tests.runs_v2.test_record import edit, ma_record

    silent = conformance([ma_record("G")])["MA"]  # scripted roles that record no prediction
    # the MA family states predictions, so none recorded is "not run" with its reason, not "n/a"
    assert "no child records a predicted gate" in silent["predicted_gate"]["not_run"]
    assert silent["events"]["n"] > 0
    assert "n/a" in conformance([edit(ma_record("G"), cell="S*")])["S*"]["predicted_gate"]


def _edit_gate(rec: RunRecordV2, index: int, gate: str, **update: Any) -> RunRecordV2:
    """``rec`` with the ``index``-th candidate's ``gate`` result updated."""
    doc: dict[str, Any] = rec.model_dump(mode="json")
    for g in doc["candidates"][index]["report"]["results"]:
        if g["gate"] == gate:
            g.update(update)
    return RunRecordV2.model_validate(doc)


def _masking(rec: RunRecordV2, candidate_index: int, turn: int) -> RunRecordV2:
    event = {
        "turn": turn,
        "entry_index": 0,
        "kind": "tool_result",
        "candidate_id": str(rec.candidates[candidate_index].candidate_id),
        "tokens_before": 210_000,
        "tokens_after": 150_000,
        "bytes_before": 1,
        "bytes_after": 1,
        "reason": "tokens",
    }
    return RunRecordV2.model_validate(rec.model_dump(mode="json") | {"masking_events": [event]})


def test_h_r_counts_regressions_per_step_by_depth_and_by_masking() -> None:
    from scenelab.eval_v2.secondary import h_r
    from tests.runs_v2.test_record import ma_record

    # ma_record: three roots (depth 0), two debug children (depth 1), two refine grandchildren (depth 2), index 5 is
    # the refine child of index 3
    rec = _edit_gate(ma_record("G"), 5, "H.static_penetration", passed=False)
    ma = h_r([rec])["MA"]
    assert (ma["1"]["steps"], ma["1"]["regressions"]) == (2, 0)
    assert (ma["2"]["steps"], ma["2"]["regressions"], ma["2"]["per_step"]) == (2, 1, 0.5)
    assert (
        ma["all"]["steps_with_one"]["k"] == 1 and ma["all/unmasked"]["steps"] == 4
    )  # MA has no masking
    struct = rec.model_copy(update={"cell": "S*-struct"})
    assert set(h_r([struct])["S*-struct"]) >= {
        "all/unknown"
    }  # no masking log: unknown, not unmasked
    # the parent's evidence (index 3) masked before the child (index 5) was proposed
    masked = _masking(struct.model_copy(update={"masking_events": None}), 3, 1)
    rows = h_r([masked])["S*-struct"]
    assert rows["all/masked"]["steps"] == 1 and rows["all/masked"]["regressions"] == 1
    assert rows["all/unmasked"]["steps"] == 3
    late = _masking(struct, 3, 10_000)  # masked only after the child's calls: not before the step
    assert "all/masked" not in h_r([late])["S*-struct"]


SMOKE3_S_STAR = Path(__file__).parent / "data" / "smoke3_s_star_run_record.json"


def test_a_smoke_3_s_star_record_is_split_by_masking_and_placed_on_the_token_axis() -> None:
    """Smoke 3's S* record (23 Oct, burn-in smoke on main 7eefb32: two roots, then two refines of the second root,
    nothing masked), its four executions stamped as the fixed single-agent executor stamps them (calls 3, 8, 20 and
    24 submitted them, read from the run's io log).  As smoke 3 wrote it, without the stamps, H-R could not say
    whether a step followed masking and C2's token axis could not place it."""
    from scenelab.eval_v2.analyze import _token_ready
    from scenelab.eval_v2.secondary import h_r
    from scenelab.runs_v2.record import recompute

    rec = RunRecordV2.model_validate_json(SMOKE3_S_STAR.read_bytes())
    assert rec.cell == "S*" and rec.masking_events == [] and recompute(rec, final=True) == []
    assert [c.calls_before for c in sorted(rec.candidates, key=lambda c: c.exec_index or 0)] == [
        3,
        8,
        20,
        24,
    ]
    assert _token_ready(rec)
    rows = h_r([rec])["S*"]
    assert (
        rows["all/unmasked"]["steps"] == 2 and "all/unknown" not in rows
    )  # the two refines, nothing masked
    # the second root's evidence (its parent, index 1) masked at call 10: before the refine at call 20
    masked = h_r([_masking(rec, 1, 10)])["S*"]
    assert masked["all/masked"]["steps"] == 2 and "all/unmasked" not in masked
    late = h_r([_masking(rec, 1, 22)])["S*"]  # after the first refine's call, before the second's
    assert (late["all/unmasked"]["steps"], late["all/masked"]["steps"]) == (1, 1)
    # as smoke 3 wrote it
    doc = rec.model_dump(mode="json")
    for c in doc["candidates"]:
        c["calls_before"] = None
    unstamped = RunRecordV2.model_validate(doc)
    assert not _token_ready(unstamped)
    assert h_r([unstamped])["S*"]["all/unknown"]["steps"] == 2


def test_h_n_is_gate_based_with_the_segment_prefix_rule() -> None:
    from scenelab.eval_v2.secondary import gate_neglect, h_n
    from tests.runs_v2.test_record import ma_record

    rec = ma_record("G")
    root2 = str(rec.candidates[2].candidate_id)
    # roots 0 and 1 are resolved (a descendant passes the stuck gate); root 2 has none; round 2 is the last cycle
    base = gate_neglect(rec)
    assert base["eligible"] == [f"{root2}/H.dyn_stuck"] and base["neglected"] == []

    def neglected(hints: list[str]) -> bool:
        return bool(
            gate_neglect(_edit_gate(rec, 2, "H.dyn_stuck", pointer_hints=hints))["neglected"]
        )

    # a later patch changed /objects/cart_01/nav/role (the debug children) and /lighting/exposure/fixed_ev
    assert not neglected(["/objects/cart_01/nav"])  # the changed pointer lies under the hint
    assert not neglected(
        ["/objects/cart_01/nav/role/kind"]
    )  # the hint lies under the changed pointer
    assert neglected(["/objects/cart_0"])  # not a segment prefix: no target
    assert neglected(["/lighting/sun"])  # nothing touched it
    out = h_n([_edit_gate(rec, 2, "H.dyn_stuck", pointer_hints=["/lighting/sun"])])["MA"]
    assert (out["failures"]["k"], out["failures"]["n"], out["runs_with_one"]["k"]) == (1, 1, 1)
    assert "ledger_based" in out
    # MA-static does not see the dynamic gate fail: not a visible failure for it
    static = rec.model_copy(update={"cell": "MA-static"})
    assert gate_neglect(static)["eligible"] == []
    # S* has no rounds: its cycle is an execution, so the round-1 children (executions 3 and 4) are before the last
    s_star = gate_neglect(rec.model_copy(update={"cell": "S*"}))
    assert f"{root2}/H.dyn_stuck" in s_star["eligible"]
    masked = h_n([_masking(rec.model_copy(update={"cell": "S*-struct"}), 2, 1)])["S*-struct"]
    assert masked["by_masking"]["masked"]["n"] == 1 and "ledger_based" not in masked
