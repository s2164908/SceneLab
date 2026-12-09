import json
from dataclasses import replace

import pytest

from analysis import pilot
from analysis.pilot import (
    RERUN_CASES,
    RERUN_CONDITIONS,
    Slot,
    _icer_cell,
    count_accepted,
    design_summary,
    ab_failed_runs,
    gate_summary,
    icer,
    load_slots,
    PilotDesignError,
    ci_level,
    matched_retry,
    mcnemar_by_block,
    phase_of,
    phase_1_only_prompts,
    pilot_summary,
    rerun_summary,
    rerun_table_tex,
    summarise,
    table_a_tex,
    table_b_tex,
)
from pathlib import Path

SLOTS_CSV = Path(__file__).resolve().parent.parent / "data" / "pilot_v1" / "slots.csv"


@pytest.fixture(scope="module")
def slots():
    return load_slots(SLOTS_CSV)


def test_phase_boundary(slots):
    assert phase_of(10) == 1 and phase_of(11) == 2
    assert len({s.block for s in slots if phase_of(s.block) == 1}) == 11
    assert len({s.block for s in slots if phase_of(s.block) == 2}) == 19


def test_table_a_values(slots):
    a1 = summarise(slots, "A", 1)
    assert (a1.n, a1.k) == (11, 6)
    assert a1.usd == pytest.approx(0.664128, abs=1e-6)
    assert a1.apd == pytest.approx(9.0344, abs=1e-3)
    assert a1.cpa == pytest.approx(0.110688, abs=1e-5)
    assert a1.ci == pytest.approx((0.2801, 0.7873), abs=1e-4)
    assert summarise(slots, "A", 2).cpa is None


def test_totals_match_report(slots):
    for c, k in zip("ABCDEF", (6, 5, 14, 23, 23, 16)):
        assert summarise(slots, c, None).k == k


def test_icer_and_dominated(slots):
    s = lambda c, p: summarise(slots, c, p)
    assert icer(s("D", 1), s("A", 1)) == pytest.approx(0.565941, abs=1e-5)
    assert icer(s("E", 1), s("A", 1)) == pytest.approx(0.767803, abs=1e-5)
    assert icer(s("D", 2), s("A", 2)) == pytest.approx(0.338571, abs=1e-5)
    assert icer(s("E", 2), s("A", 2)) == pytest.approx(0.321060, abs=1e-5)
    assert icer(s("F", 1), s("E", 1)) == "dominated"
    assert icer(s("F", 2), s("E", 2)) == "dominated"


def test_matched_retry(slots):
    m, v = matched_retry(slots, "D", 1)
    assert m == pytest.approx(4.409, abs=0.01)
    assert v == pytest.approx(0.812, abs=1e-3)
    assert matched_retry(slots, "D", 2)[1] == 0.0


def test_zero_and_dominated_render(slots):
    tex = table_a_tex(slots) + table_b_tex(slots)
    assert "inf" not in tex.lower() and "nan" not in tex.lower()
    assert "---" in tex and "dominated" in tex


def test_icer_cheaper_not_better(slots):
    base = summarise(slots, "D", 1)
    treat = summarise(slots, "A", 1)
    assert icer(treat, base) == "cheaper_not_better"


def test_tables_have_labels_and_all_conditions(slots):
    a, b = table_a_tex(slots), table_b_tex(slots)
    assert r"\label{tab:pilot-a}" in a and r"\label{tab:pilot-b}" in b
    for c in "ABCDEF":
        assert f"\n{c} &" in a
    assert "cheaper, not better" not in b  # not triggered by the pilot data


def test_cheaper_not_better_renders():
    assert _icer_cell("cheaper_not_better") == "cheaper, not better"
    assert _icer_cell("dominated") == "dominated"
    assert _icer_cell(0.5659) == r"\$0.57"


def test_table_b_caption_notes(slots):
    b = table_b_tex(slots)
    assert "\\caption{Pilot incremental cost-effectiveness by phase. Phases as in Table~\\ref{tab:pilot-a}. ICER:" in b
    # the phase definition and confound sentence now live only in Table A's caption
    assert "cannot be separated" not in b and "blocks 0--" not in b
    assert "critic" not in b and "prompt set" not in b
    assert "``dominated'' means no more acceptances at no lower cost" in b
    assert "the baseline is always A, also in the F vs.\\ E row" in b
    assert "shown as $v$ ($m\\times$)" in b
    assert "retry baseline is 0 in phase 2 because A had no acceptances there" in b
    assert "phase 1 because" not in b


def _rerun_slot(case_id, seed, condition, accepted):
    return Slot(
        block=0, case_id=case_id, seed=seed, condition=condition,
        accepted=accepted, usd=0.1, worker_s=1.0,
    )


def test_rerun_table_compares_same_prompts(slots):
    assert RERUN_CASES == ("heldout-01", "heldout-02", "heldout-03")
    assert RERUN_CONDITIONS == ("A", "D")
    pilot_side = [s for s in slots if phase_of(s.block) == 1]
    assert count_accepted(pilot_side, "A", RERUN_CASES) == (6, 9)
    assert count_accepted(pilot_side, "D", RERUN_CASES) == (8, 9)

    rerun = (
        [_rerun_slot("heldout-01", seed, "A", seed != 33) for seed in (11, 22, 33)]
        + [_rerun_slot("heldout-01", seed, "D", True) for seed in (11, 22, 33)]
        # heldout-04 is not a re-run prompt and must be ignored, whatever its block.
        + [_rerun_slot("heldout-04", 11, "A", True), _rerun_slot("heldout-04", 11, "D", False)]
    )
    assert count_accepted(rerun, "A", RERUN_CASES) == (2, 3)
    assert count_accepted(rerun, "D", RERUN_CASES) == (3, 3)
    tex = rerun_table_tex(rerun, slots)
    assert r"\label{tab:pilot-rerun}" in tex
    rows = {line.split(" & ")[0]: line for line in tex.splitlines() if line[:2] in ("A ", "D ")}
    assert rows["A"].startswith("A & 6/9 (") and " & 2/3 (" in rows["A"]
    assert rows["D"].startswith("D & 8/9 (") and " & 3/3 (" in rows["D"]
    assert "inf" not in tex.lower() and "nan" not in tex.lower()


def test_rerun_table_ignores_pilot_phase_2(slots):
    # Phase-2 pilot slots on prompts 01-03 (if any) must not leak into the left side.
    late = replace(_rerun_slot("heldout-01", 11, "A", True), block=20)
    assert phase_of(late.block) == 2
    tex = rerun_table_tex([], list(slots) + [late])
    assert "A & 6/9 (" in tex and "D & 8/9 (" in tex


def test_rerun_table_empty_rerun_renders_dashes(slots):
    tex = rerun_table_tex([], slots)
    assert "inf" not in tex.lower() and "nan" not in tex.lower()
    rows = [line for line in tex.splitlines() if line[:2] in ("A ", "D ")]
    assert len(rows) == 2
    assert all(row.rstrip(" \\").endswith("---") for row in rows)
    assert rerun_table_tex([], [])  # both sides empty: still no division by zero


RERUN_CSV = SLOTS_CSV.parent.parent / "pilot_rerun" / "runs.csv"


def test_rerun_summary_real_values(slots):
    doc = rerun_summary(load_slots(RERUN_CSV), slots)
    assert doc["cases"] == list(RERUN_CASES)
    got = {
        c: {side: (v[side]["k"], v[side]["n"]) for side in ("rerun", "phase_1", "phase_2")}
        for c, v in doc["conditions"].items()
    }
    assert got == {
        "A": {"rerun": (3, 9), "phase_1": (6, 9), "phase_2": (0, 19)},
        "D": {"rerun": (6, 9), "phase_1": (8, 9), "phase_2": (13, 19)},
    }
    a, d = doc["conditions"]["A"], doc["conditions"]["D"]
    assert a["rerun"]["ci"] == [0.120584, 0.645798] and d["rerun"]["ci"] == [0.354202, 0.879416]
    assert a["fisher_p"] == pytest.approx(0.346935, abs=1e-6)  # E: 0.35
    assert d["fisher_p"] == pytest.approx(0.576471, abs=1e-6)  # E: 0.58
    assert set(a) == {"rerun", "phase_1", "phase_2", "fisher_p"}  # no 3/9 vs 0/19 test (user, 22:41)
    # Every failed A re-run had a first candidate that passed H: A failed at V only.
    assert (a["rerun"]["failed"], a["rerun"]["failed_first_pass"]) == (6, 6)
    assert (d["rerun"]["failed"], d["rerun"]["failed_first_pass"]) == (3, 3)
    # Phase 2 is the pilot's own phase-2 cell of pilot.json.
    summary = pilot_summary(slots)["conditions"]
    assert [(summary[c]["2"]["k"], summary[c]["2"]["n"]) for c in "AD"] == [(0, 19), (13, 19)]


def test_rerun_summary_refuses_runs_outside_the_design(slots):
    rerun = [_rerun_slot("heldout-01", 11, "A", True), _rerun_slot("heldout-04", 11, "A", True)]
    with pytest.raises(PilotDesignError, match="outside the re-run conditions and prompts.*heldout-04"):
        rerun_summary(rerun, slots)
    with pytest.raises(PilotDesignError, match="'B'"):
        rerun_summary([_rerun_slot("heldout-01", 11, "B", True)], slots)


def test_rerun_failed_first_pass_counts_only_recorded_passes(slots):
    rerun = [
        Slot(0, "heldout-01", 11, "A", False, 0.0, 0.0, first_pass=True),
        Slot(0, "heldout-01", 22, "A", False, 0.0, 0.0, first_pass=False),
        Slot(0, "heldout-01", 33, "A", False, 0.0, 0.0),
        Slot(0, "heldout-02", 11, "A", True, 0.0, 0.0, first_pass=True),
    ]
    a = rerun_summary(rerun, slots)["conditions"]["A"]["rerun"]
    assert (a["k"], a["n"], a["failed"], a["failed_first_pass"]) == (1, 4, 3, 1)


def test_load_slots_reads_first_pass(tmp_path):
    path = tmp_path / "runs.csv"
    path.write_text(
        "block,case_id,seed,condition,accepted,inference_usd,worker_seconds,first_pass\n"
        "0,heldout-01,11,A,False,0.1,1.0,True\n0,heldout-01,22,A,False,0.1,1.0,False\n"
        "0,heldout-01,33,A,False,0.1,1.0,\n",
        encoding="utf-8",
    )
    assert [s.first_pass for s in load_slots(path)] == [True, False, None]


def test_rerun_summary_empty_rerun(slots):
    a = rerun_summary([], slots)["conditions"]["A"]
    assert a["rerun"] == {"k": 0, "n": 0, "ci": [None, None], "failed": 0, "failed_first_pass": 0}
    assert a["fisher_p"] == 1.0


def test_pilot_tables_are_single_column(slots):
    for tex in (table_a_tex(slots), table_b_tex(slots)):
        assert tex.startswith("\\begin{table}[t]")
        assert "table*" not in tex


def test_table_a_caption_three_way_confound_and_compact_cells(slots):
    a = table_a_tex(slots)
    assert "generation model" in a and "critic" in a and "prompt set" in a
    assert "cannot be separated" in a
    assert "model version and a prompt set" not in a
    assert "6/11 [28,79]" in a  # CI as percent
    assert "0/19 [0,17]" in a
    assert "footnotesize" in a


def test_table_b_cells_show_both_numbers(slots):
    b = table_b_tex(slots)
    assert "0.81 (4.4$\\times$)" in b
    assert "0.00 (4.5$\\times$)" in b


def test_phase_1_only_prompts_and_straddling(slots):
    assert phase_1_only_prompts(slots) == ["heldout-01", "heldout-02", "heldout-03"]
    summary = pilot_summary(slots)
    assert summary["n_prompts_straddling"] == 1  # heldout-04
    assert summary["phase_1_only"] == {"A": {"k": 6, "n": 9}, "D": {"k": 8, "n": 9}}


def test_pilot_summary_refuses_phase_1_only_prompts_other_than_rerun_cases(slots):
    # Without heldout-03 the phase-1-only prompts are 01 and 02, so the re-run design no longer holds.
    fewer = [s for s in slots if s.case_id != "heldout-03"]
    with pytest.raises(PilotDesignError, match="RERUN_CASES"):
        pilot_summary(fewer)


def test_ci_level_is_derived_from_wilson_default_z(monkeypatch):
    assert ci_level() == 0.95

    def wider(successes: int, n: int, z: float = 2.5758293035489004) -> tuple[float, float]:
        return (0.0, 1.0)

    monkeypatch.setattr(pilot, "wilson_interval", wider)
    assert ci_level() == 0.99


def _design_sources():
    root = SLOTS_CSV.parent
    return tuple(
        json.loads((root / name).read_text(encoding="utf-8"))
        for name in ("pilot_config.json", "design.json", "mechanisms.json", "v_calibration.json")
    )


def test_design_summary_mechanisms_and_raters():
    design = design_summary(*_design_sources())
    assert design["initial_candidates"] == {"A": 1, "B": 1, "C": 1, "D": 3, "E": 3, "F": 3}
    assert design["vision_trajectories"] == {"A": 0, "B": 0, "C": 1, "D": 1, "E": 1, "F": 3}
    assert design["v_calibration_raters"] == 2


def test_design_summary_refuses_mechanisms_for_other_conditions():
    config, design, mechanisms, raters = _design_sources()
    del mechanisms["mechanisms"]["F"]
    with pytest.raises(PilotDesignError, match="conditions"):
        design_summary(config, design, mechanisms, raters)


def test_design_summary_refuses_mislabelled_mechanism():
    config, design, mechanisms, raters = _design_sources()
    mechanisms["mechanisms"]["D"]["condition"] = "E"
    with pytest.raises(PilotDesignError, match="D"):
        design_summary(config, design, mechanisms, raters)


def test_design_summary_refuses_rater_count_mismatch():
    config, design, mechanisms, raters = _design_sources()
    raters["v_calibration_raters"] = 3
    with pytest.raises(PilotDesignError, match="rating_files"):
        design_summary(config, design, mechanisms, raters)


# PM reference (b:c per phase 1 / phase 2 / pooled; b = only the first-named condition accepted).
MCNEMAR_EXPECTED = {
    ("D", "A"): {"1": (5, 1), "2": (13, 0), "all": (18, 1)},
    ("E", "A"): {"1": (5, 2), "2": (14, 0), "all": (19, 2)},
    ("F", "E"): {"1": (2, 3), "2": (2, 8), "all": (4, 11)},
}


@pytest.mark.parametrize(("pair", "phases"), MCNEMAR_EXPECTED.items())
def test_mcnemar_by_block_matches_pm_reference(slots, pair, phases):
    blocks = {"1": 11, "2": 19, "all": 30}
    for label, (b, c) in phases.items():
        result = mcnemar_by_block(slots, *pair, None if label == "all" else int(label))
        assert (result["b"], result["c"], result["n_blocks"]) == (b, c, blocks[label])


def test_mcnemar_p_values(slots):
    assert mcnemar_by_block(slots, "D", "A", 1)["p"] == 0.21875
    assert mcnemar_by_block(slots, "D", "A", 2)["p"] == 0.000244140625
    assert mcnemar_by_block(slots, "F", "E", 1)["p"] == 1.0


def test_mcnemar_refuses_block_missing_a_condition(slots):
    dropped = [s for s in slots if not (s.block == 3 and s.condition == "A")]
    with pytest.raises(PilotDesignError, match="block 3"):
        mcnemar_by_block(dropped, "D", "A", 1)


def test_mcnemar_refuses_block_with_two_slots_of_a_condition(slots):
    extra = next(s for s in slots if s.block == 12 and s.condition == "E")
    with pytest.raises(PilotDesignError, match="block 12"):
        mcnemar_by_block([*slots, extra], "F", "E", 2)


def test_pilot_summary_has_mcnemar_per_comparison_and_phase(slots):
    comparisons = pilot_summary(slots)["comparisons"]
    for (treat, base), phases in MCNEMAR_EXPECTED.items():
        for label, (b, c) in phases.items():
            entry = comparisons[f"{treat}_vs_{base}"][label]["mcnemar"]
            assert set(entry) == {"b", "c", "n_blocks", "p"}
            assert (entry["b"], entry["c"]) == (b, c)
    # p is stored unrounded, so the pvalue formatter rounds it only once
    assert comparisons["D_vs_A"]["2"]["mcnemar"]["p"] == 0.000244140625
    assert comparisons["F_vs_E"]["all"]["mcnemar"]["p"] == 3882 / 32768


def _report():
    return json.loads((SLOTS_CSV.parent / "report.json").read_text(encoding="utf-8"))


def test_gate_summary_v_verdicts_and_failures_by_gate(slots):
    gates = gate_summary(_report(), slots)
    assert sorted(gates) == list("ABCDEF")
    assert gates["A"] == {
        "v_verdicts": {"pass": 26, "fail": 4, "abstain": 59},
        "failures_by_gate": {"H": 0, "V": 24},
    }
    assert gates["B"] == {
        "v_verdicts": {"pass": 28, "fail": 6, "abstain": 56},
        "failures_by_gate": {"H": 0, "V": 25},
    }
    assert ab_failed_runs(gates) == 49
    # C-F have child candidates, which initial_hard_pass does not cover: no H count for them.
    assert gates["F"] == {"v_verdicts": {"pass": 58, "fail": 3, "abstain": 3}}


def _condition(report, name):
    return next(c for c in report["conditions"] if c["condition"] == name)


def test_gate_summary_missing_verdict_means_zero(slots):
    report = _report()
    del _condition(report, "A")["interaction"]["visual_gate_verdicts"]["fail"]
    gates = gate_summary(report, slots)
    assert gates["A"]["v_verdicts"]["fail"] == 0
    assert gates["A"]["failures_by_gate"] == {"H": 0, "V": 24}  # runs, not V judgements


def test_gate_summary_refuses_unknown_verdict(slots):
    report = _report()
    _condition(report, "C")["interaction"]["visual_gate_verdicts"]["maybe"] = 1
    with pytest.raises(PilotDesignError, match="maybe"):
        gate_summary(report, slots)


def test_gate_summary_refuses_child_candidates_for_a_and_b(slots):
    report = _report()
    _condition(report, "B")["interaction"]["candidates"] = 31
    with pytest.raises(PilotDesignError, match="B"):
        gate_summary(report, slots)


def test_gate_summary_refuses_a_candidate_failing_the_hard_gate(slots):
    report = _report()
    _condition(report, "A")["initial_hard_pass"] = 29
    with pytest.raises(PilotDesignError, match="initial_hard_pass"):
        gate_summary(report, slots)


@pytest.mark.parametrize("status", ["STOPPED_BUDGET", "ERROR", "NEEDS_OPERATOR"])
def test_gate_summary_refuses_runs_ending_other_than_accepted_or_failed(slots, status):
    report = _report()
    statuses = _condition(report, "B")["statuses"]
    statuses["FAILED"] -= 1
    statuses[status] = 1
    with pytest.raises(PilotDesignError, match=status):
        gate_summary(report, slots)


def test_gate_summary_refuses_status_counts_disagreeing_with_accepted(slots):
    report = _report()
    statuses = _condition(report, "A")["statuses"]
    statuses["ACCEPTED"] -= 1
    statuses["FAILED"] += 1
    with pytest.raises(PilotDesignError, match="ACCEPTED"):
        gate_summary(report, slots)


def test_ab_failed_runs_refuses_hard_gate_failures():
    gates = {c: {"failures_by_gate": {"H": 0, "V": 3}} for c in "AB"}
    assert ab_failed_runs(gates) == 6
    gates["B"]["failures_by_gate"]["H"] = 1
    with pytest.raises(PilotDesignError, match="B"):
        ab_failed_runs(gates)


def test_gate_summary_refuses_report_of_another_pilot(slots):
    report = _report()
    _condition(report, "D")["accepted"] = 22
    with pytest.raises(PilotDesignError, match="D"):
        gate_summary(report, slots)
    report = _report()
    report["conditions"] = report["conditions"][:5]
    with pytest.raises(PilotDesignError, match="conditions"):
        gate_summary(report, slots)


def test_runs_per_condition_and_child_candidates(slots):
    assert pilot.pilot_summary(slots)["runs_per_condition"] == 30
    assert pilot.child_candidates(_report()) == {"A": 0, "B": 0, "C": 24, "D": 214, "E": 205, "F": 180}


def test_unequal_runs_per_condition_raise(slots):
    dropped = next(s for s in slots if s.condition == "A" and pilot.phase_of(s.block) == 2)
    with pytest.raises(pilot.PilotDesignError, match="different run counts"):
        pilot.pilot_summary([s for s in slots if s is not dropped])


def test_child_candidates_must_match_the_candidate_counts():
    report = _report()
    next(c for c in report["conditions"] if c["condition"] == "B")["interaction"]["children"] = 1
    with pytest.raises(pilot.PilotDesignError, match="condition B: children 1"):
        pilot.child_candidates(report)
