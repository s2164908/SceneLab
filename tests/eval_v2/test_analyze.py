"""S3-B20: ``analyze_stage3()`` over run records (06 §5, §13)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from scenelab.eval_v2.analyze import _holm_adjusted, analyze_stage3, block_outcomes
from scenelab.runs_v2.record import RunRecordV2, with_replays
from tests.runs_v2.test_record import committed_v2_record_paths, edit, ma_record, replay

G = [f"apt-g-{i}" for i in range(6)]
R = [f"apt-r-{i}" for i in range(4)]
BASE_G = with_replays(
    ma_record("G"), {s: replay(ma_record("G"), s) for s in (11, 22, 33, 44, 55, 66)}
)
BASE_R = with_replays(ma_record("R"), {s: replay(ma_record("R"), s) for s in (11, 22, 33)})


def _run(cell: str, block: str, ok: bool) -> RunRecordV2:
    base = BASE_G if block in G else BASE_R
    update: dict[str, Any] = {
        "run_id": str(uuid.uuid4()),
        "cell": cell,
        "task_id": block,
        "dvc": {"valid": ok, "per_seed": {"11": ok, "22": ok, "33": ok}},
    }
    if block in G:
        update["dvc_heldout"] = {"valid": ok, "per_seed": {"44": ok, "55": ok, "66": ok}}
    return edit(base, **update)


def campaign(winner_ok: bool = True) -> list[RunRecordV2]:
    """MA repairs every block; MA-static, S*-struct, MA-verdict and S* none."""
    runs = [_run("MA", b, winner_ok) for b in G + R]
    runs += [_run("MA-static", b, False) for b in G]
    runs += [_run(c, b, False) for c in ("S*-struct", "S*") for b in G + R]
    runs += [_run("MA-verdict", b, False) for b in R]
    return runs


def c1(runs: list[RunRecordV2]) -> list[Any]:
    """The C1-exec-matched record of every Track G block with MA and MA-static (here they executed alike, so MA
    is not truncated and keeps its own DVC replays)."""
    from scenelab.runs_v2.derived import C1_EXEC_MATCHED, derived_record

    statics = {r.task_id: r for r in runs if r.cell == "MA-static"}
    return [
        derived_record(r, C1_EXEC_MATCHED, {}, matched=statics[r.task_id])
        for r in runs
        if r.cell == "MA" and r.task_id in statics
    ]


LINT = {b: "EMERGENT" for b in R}
GATES: dict[str, Any] = {
    "c2_status": "confirmatory",
    "open_family2_on_c2_alone": True,
    "open_family2_on_c1_alone": True,
}  # the statuses and family-2 flags have no defaults
NO_CHECK = {
    "check": lambda r: [],
    "design_size": "S-full",
}  # synthetic records: cells edited after the run


def test_a_campaign_that_favours_ma_confirms_both_and_opens_family2() -> None:
    runs = campaign()
    out = analyze_stage3(
        runs,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        **GATES,
        derived=c1(runs),
        **NO_CHECK,
    )
    conf = out["confirmatory"]
    assert conf["rejected"] == {"C1": True, "C2": True} and conf["family2_opened"]
    assert conf["c1"]["n"] == 6 and conf["c2"]["n"] == 10
    assert conf["c2"]["holm_p"] == pytest.approx(2 * 2 * 0.5**10)
    rows = {r["cell"]: r for r in out["table1"]}
    assert next(iter(rows)) == "MA" and rows["MA"]["dvc"]["k"] == 10
    assert rows["MA"]["delta_vs_ma"] is None and rows["MA"]["dvc_heldout"] == {"k": 6, "n": 6}
    assert rows["MA-static"]["delta_vs_ma"]["ma_minus_cell"] == 1.0
    assert rows["S*"]["holm_p"] is not None and rows["MA-verdict"]["dvc"]["n"] == 4
    assert out["blocks"] == {"G": 6, "R": 4} and len(out["run_metrics"]) == len(campaign())
    assert "MA (execution-matched)" not in rows  # a sensitivity, not a Table 1 row


def test_missing_and_doubled_runs_are_refused() -> None:
    runs = campaign()
    short = [r for r in runs if not (r.cell == "S*-struct" and r.task_id == R[0])]
    with pytest.raises(ValueError, match="no DVC for blocks"):
        analyze_stage3(
            short,
            lint_class=LINT,
            c1_status="confirmatory",
            manipulation_check_passed=True,
            **GATES,
            **NO_CHECK,
        )
    with pytest.raises(ValueError, match="two runs on block"):
        block_outcomes([*runs, _run("MA", G[0], True)], LINT)


def test_a_record_that_fails_recompute_stops_the_analysis() -> None:
    forged = edit(BASE_R, dvc={"valid": False, "per_seed": {"11": False, "22": True, "33": True}})
    with pytest.raises(ValueError, match="fail recompute-equality"):
        analyze_stage3(
            [forged],
            design_size="S-full",
            lint_class={forged.task_id: "EMERGENT"},
            c1_status="estimation",
            manipulation_check_passed=True,
            **GATES,
        )


def test_holm_adjusted_p_values() -> None:
    assert _holm_adjusted({"a": 0.01, "b": 0.04}) == {"a": 0.02, "b": 0.04}
    assert _holm_adjusted({"a": 0.03, "b": 0.02}) == {"b": 0.04, "a": 0.04}


# --- design size, first-pass, the static-dynamic gap and the column groups (23 Oct) ------------------------------
def test_the_dvc_heldout_cells_follow_06s_size_table() -> None:
    """06 §2.3: 4 DVC-heldout cells at S-plus and S-full, 3 (MA, MA-static, S*-struct) below; Track R
    cells and Study 2's organisations never carry it."""
    from scenelab.eval_v2.design import DESIGN_SIZES, carries_heldout, heldout_cells

    counts = {s: len(heldout_cells(s)) for s in DESIGN_SIZES}
    assert counts == {
        "S-plus": 4,
        "S-full": 4,
        "S-mid": 3,
        "S-lean": 3,
        "S-min": 3,
        "S-min/FB5": 3,
    }
    for size in DESIGN_SIZES:
        assert {"MA", "MA-static", "S*-struct"} <= heldout_cells(size)
        assert carries_heldout(size, "S*", "G") is (size in ("S-plus", "S-full"))
        assert not carries_heldout(size, "MA", "R") and not carries_heldout(size, "Q2-SC", "G")
    with pytest.raises(ValueError, match="unknown design size"):
        heldout_cells("S-huge")


def test_the_design_size_is_required_and_decides_which_final_records_need_dvc_heldout() -> None:
    from scenelab.eval_v2.analyze import final_check
    from tests.runs_v2.test_record import _with_log, replayed

    with pytest.raises(TypeError, match="design_size"):
        analyze_stage3(  # type: ignore[call-arg]
            [BASE_R],
            lint_class={BASE_R.task_id: "EMERGENT"},
            c1_status="estimation",
            manipulation_check_passed=True,
            **GATES,
        )
    with pytest.raises(ValueError, match="unknown design size"):
        final_check("S-huge")
    rec = ma_record("G")
    dvc_only = replayed(rec, (11, 22, 33))
    star = edit(
        _with_log(
            with_replays(  # S* replays the DVC seeds only where it does not carry DVC-heldout
                rec,
                {int(s): r for s, r in dvc_only.replays.items()},
                inputs={int(s): i for s, i in dvc_only.replay_inputs.items()},
                receipts={int(s): r for s, r in dvc_only.replay_receipts.items()},
                seeds=(11, 22, 33),
            )
        ),
        cell="S*",
    )
    assert star.dvc_heldout is None
    missing = "a final Track G record has no DVC-heldout"
    # (relabelled S*, the record's selection no longer recomputes; only the DVC-heldout rule is read here)
    assert missing not in final_check("S-mid")(star)  # S* does not carry DVC-heldout at S-mid
    assert missing in final_check("S-full")(star)
    ma = _with_log(replayed(rec, (11, 22, 33, 44, 55, 66)))
    assert all(final_check(size)(ma) == [] for size in ("S-full", "S-mid", "S-min"))


def test_first_pass_counts_runs_with_a_valid_round_0_root_and_reports_the_roots() -> None:
    """06 §4.3: round-0 roots on their seed-0 in-loop episode; run-level k/n, root counts beside it;
    Track R is n/a (its round-0 root is the shared seeded defect)."""
    from scenelab.eval_v2.analyze import FIRST_PASS_TRACK_R, first_pass, table1
    from scenelab.eval_v2.confirmatory import evaluate

    rec = ma_record("G")
    roots = [c for c in rec.candidates if c.kind == "root" and c.round == 0]
    valid = sum(c.report.dvc_valid() for c in roots if c.report is not None)
    assert first_pass(rec) == (valid, len(roots)) and len(roots) >= 1
    doc = rec.model_dump(mode="json")
    root = next(c for c in doc["candidates"] if c["kind"] == "root")
    for g in root["report"]["results"]:
        g["passed"] = True  # one valid root makes the run first-pass valid
    good = RunRecordV2.model_validate(doc)
    assert first_pass(good)[0] == valid + (0 if roots[0].report.dvc_valid() else 1)  # type: ignore[union-attr]
    runs = campaign()
    outcomes = block_outcomes(runs, LINT)
    result = evaluate(
        outcomes,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        pcr_positive=None,
        **GATES,
    )
    rows = {r["cell"]: r for r in table1(runs, outcomes, result, "S-full")}
    ma = rows["MA"]["first_pass"]
    assert ma["n"] == len(G) and ma["roots"]["executed"] == len(G) * len(roots)
    assert rows["MA-verdict"]["first_pass"] == {"n/a": FIRST_PASS_TRACK_R}  # a Track R cell
    assert rows["MA"]["groups"]["apartment_v1/R"]["first_pass"] == {"n/a": FIRST_PASS_TRACK_R}


def test_the_static_dynamic_gap_flags_selected_candidates_static_valid_but_dynamically_failing() -> (
    None
):
    """06 §4.3, judged on the DVC replays: every hard static and t = 0 obligation gate passes on all three,
    a hard dynamic gate or obligation fails on at least one (St3_INVALIDATES_St2)."""
    from scenelab.eval_v2.analyze import st3_invalidates_st2
    from tests.runs_v2.test_record import replayed

    rec = ma_record("G")
    assert st3_invalidates_st2(rec) is None  # no replays: not in the denominator
    assert st3_invalidates_st2(replayed(rec, (11, 22, 33))) is False
    flagged = replayed(rec, (11, 22, 33), stuck=(22,))
    assert st3_invalidates_st2(flagged) is True
    doc = flagged.model_dump(mode="json")
    static = next(g for g in doc["replays"]["11"]["results"] if g["kind"] == "static" and g["hard"])
    static["passed"] = False  # a static failure on any replay: not a static-valid candidate
    assert st3_invalidates_st2(RunRecordV2.model_validate(doc)) is False
    assert st3_invalidates_st2(edit(flagged, selected_id=None)) is None


def test_table1_reports_the_gap_with_its_claim_rule_and_column_groups_per_family_and_track() -> (
    None
):
    from scenelab.eval_v2.analyze import GAP_CLAIM_LOWER
    from tests.runs_v2.test_record import replayed

    flagged = replayed(ma_record("G"), (11, 22, 33, 44, 55, 66), stuck=(22,))
    mine = [edit(flagged, run_id=str(uuid.uuid4()), task_id=b) for b in G]
    others = [r for r in campaign() if not (r.cell == "MA" and r.task_id in G)]

    def analysis(ma_runs: list[RunRecordV2]) -> dict[str, Any]:
        return analyze_stage3(
            ma_runs + others,
            lint_class=LINT,
            c1_status="estimation",
            manipulation_check_passed=True,
            **GATES,
            derived=c1(ma_runs + others),
            **NO_CHECK,
        )

    out = analysis(mine)
    ma = next(row for row in out["table1"] if row["cell"] == "MA")
    gap = ma["groups"]["apartment_v1/G"]["static_dynamic_gap"]
    assert (gap["k"], gap["n"]) == (len(G), len(G)) and gap["wilson95"][0] >= GAP_CLAIM_LOWER
    assert gap["claimed"] is True and gap["prevalence_arm_rate"].startswith("see MA-static's row")
    assert set(ma["groups"]) == {"apartment_v1/G", "apartment_v1/R"}
    assert ma["groups"]["apartment_v1/G"]["dvc"]["n"] == len(G)
    assert ma["groups"]["apartment_v1/R"]["dvc"]["n"] == len(R)
    static = next(row for row in out["table1"] if row["cell"] == "MA-static")
    assert static["groups"]["apartment_v1/G"]["delta_vs_ma"]["n"] == len(G)  # paired in the group
    mine_ids = {str(r.run_id) for r in mine}
    assert all(
        row["St3_INVALIDATES_St2"] is True
        for row in out["run_metrics"]
        if row["run_id"] in mine_ids
    )
    plain = replayed(ma_record("G"), (11, 22, 33, 44, 55, 66))
    unflagged = [edit(plain, run_id=str(uuid.uuid4()), task_id=b) for b in G[1:]]
    few = next(row for row in analysis(mine[:1] + unflagged)["table1"] if row["cell"] == "MA")
    one = few["groups"]["apartment_v1/G"]["static_dynamic_gap"]
    assert one["k"] == 1 and one["claimed"] is False  # 1 of 6: the Wilson lower bound is under 0.10


def test_the_derived_columns_compute_on_every_committed_run_record() -> None:
    """The dev and dry-run records (in-loop, no replays) and the first run with replays
    (stage3-replays-r1: its one executed planner root failed; its selected candidate passed every gate
    on all six replays, so the gap flag is False)."""
    from pathlib import Path

    from scenelab.eval_v2.analyze import family_of, first_pass, st3_invalidates_st2
    from scenelab.runs_v2.record import load_record

    artifacts = Path(__file__).resolve().parents[2] / "artifacts"
    paths = committed_v2_record_paths(artifacts)
    assert len(paths) >= 30
    for path in paths:
        rec = load_record(path)
        valid, executed = first_pass(rec)
        assert 0 <= valid <= executed, path
        assert family_of(rec) in ("apartment_v1", "street_yard_v1", None), path
        has_dvc_replays = rec.selected_id is not None and {"11", "22", "33"} <= set(rec.replays)
        assert (st3_invalidates_st2(rec) is None) is not has_dvc_replays, path
    real = load_record(artifacts / "stage3-replays-r1" / "run_record.json")
    assert first_pass(real) == (0, 1) and st3_invalidates_st2(real) is False
    # dev run r11 refused every root before execution: no spec, so its family comes from the task set
    from scenelab.eval_v2.analyze import block_families

    r11 = load_record(artifacts / "stage3-dev-runs-r1" / "ma-g-apartment-r11" / "run_record.json")
    assert family_of(r11) is None and block_families([r11]) == {r11.task_id: "unknown"}
    assert block_families([r11], {r11.task_id: "apartment_v1"}) == {r11.task_id: "apartment_v1"}


# --- the derived rows (MA-1shot from its derived records; B(k = 1) not built) -------------------------------
def test_table1_has_the_ma_1shot_row_from_derived_records_and_lists_missing_blocks() -> None:
    from tests.runs_v2.test_derived import one_shot

    runs = campaign()
    ma_g = [r for r in runs if r.cell == "MA" and r.task_id in G]
    derived = [one_shot(r, stuck=(22,) if i % 2 else ()) for i, r in enumerate(ma_g[:-1])]

    def analysis(d: list[Any]) -> dict[str, Any]:
        return analyze_stage3(
            runs,
            lint_class=LINT,
            c1_status="confirmatory",
            manipulation_check_passed=True,
            **GATES,
            derived=d + c1(runs),
            **NO_CHECK,
        )

    out = analysis(derived)
    rows = {r["cell"]: r for r in out["table1"]}
    one = rows["MA-1shot"]
    k = sum(d.dvc.valid for d in derived)
    assert one["derived"] and (one["dvc"]["k"], one["dvc"]["n"]) == (k, len(G) - 1)
    assert one["missing_blocks"] == [ma_g[-1].task_id]
    assert one["delta_vs_ma"]["n"] == len(G) - 1 and one["holm_p"] is None
    assert one["same_as_parent_selection"] == sum(d.same_as_parent_selection for d in derived)
    assert "not_run" in one["dvc_heldout"] and "n/a" in one["first_pass"]
    assert one["static_dynamic_gap"]["n"] == len(derived)
    b_k1 = rows["B(k = 1)"]  # no Bx3 run in this campaign: an empty row, nothing missing
    assert b_k1["arm"] == "B-k1" and b_k1["dvc"]["n"] == 0 and b_k1["missing_blocks"] == []
    stray = derived[0].model_copy(update={"parent_run_id": uuid.uuid4()})
    with pytest.raises(ValueError, match="no such run record"):
        analysis([stray])
    assert (
        derived[0].dvc.valid and not derived[1].dvc.valid
    )  # the first passes, the second is stuck
    forged = derived[0].model_copy(update={"dvc": derived[1].dvc})
    with pytest.raises(ValueError, match="fail recompute-equality"):
        analysis([forged])


# --- C1's execution-matched sensitivity (06 §3, §6.3; manager's design judgments of 23 Oct) -----------------------
def test_c1s_execution_matched_sensitivity_sits_beside_c1_and_needs_every_track_g_block() -> None:
    from scenelab.runs_v2.derived import C1_EXEC_MATCHED
    from tests.runs_v2.test_c1_exec_matched import c1 as cut

    runs = campaign()
    derived = c1(runs)
    # one block where MA-static stopped after the roots: MA's ledger is cut there and its best root replayed
    first = next(r for r in runs if r.cell == "MA" and r.task_id == G[0])
    truncated, static = cut(first, 3)
    runs = [static if (r.cell, r.task_id) == ("MA-static", G[0]) else r for r in runs]
    derived = [truncated if d.task_id == G[0] else d for d in derived]

    def analysis(d: list[Any]) -> dict[str, Any]:
        return analyze_stage3(
            runs,
            lint_class=LINT,
            c1_status="confirmatory",
            manipulation_check_passed=True,
            **GATES,
            derived=d,
            **NO_CHECK,
        )

    out = analysis(derived)["sensitivities"]["c1_execution_matched"]
    assert out["blocks"] == len(G) and (out["truncated"], out["not_truncated"]) == (1, len(G) - 1)
    assert out["replayed"] == 1 and out["selection_kept"] == len(G) - 1
    assert out["contrast"]["a"] == "MA (execution-matched)" and out["contrast"]["b"] == "MA-static"
    assert out["contrast"]["n"] == len(G) and out["contrast"]["holm_p"] is None
    assert "descriptive" in out["contrast"]["p_value_reading"]
    assert out["executions_mean"]["MA-static"] < out["executions_mean"]["MA"]
    with pytest.raises(ValueError, match=f"no {C1_EXEC_MATCHED} record for blocks"):
        analysis(derived[1:])
    with pytest.raises(ValueError, match="fail recompute-equality"):
        analysis(
            [
                d.model_copy(update={"matched_executions": 2}) if d is truncated else d
                for d in derived
            ]
        )
