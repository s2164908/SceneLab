import json
import re
from collections import Counter
from pathlib import Path

import pytest

from analysis.execution import CAPABILITY_NAMES, capability_table_tex, cell_runs, load_records, load_stage31
from analysis.results_table import (
    TABLE_NAMES,
    _per_seed_and_failures,
    layered_failures,
    results_table_tex,
    table_results_data,
)
from analysis.review_v1 import ReviewError
from analysis.site import SITE_TASKS, SiteTableError, load_fidelity, site_table_tex
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent


def _inputs():
    s31 = load_stage31(REPO / "data/stage31")
    site = REPO / "data/site"
    readout = json.loads((site / "readout.json").read_text(encoding="utf-8"))
    return (
        s31["readout"], s31["records"], s31["classification"],
        readout, load_records(site / "records"), load_fidelity(site / "fidelity.json"),
    )


def _rows(table: str) -> list[list[str]]:
    """Body rows (not the header) as cell texts, in order."""
    out = []
    for line in table.splitlines():
        if line.endswith("\\\\") and " & " in line and not line.startswith(("Capability", " &")):
            out.append([c.strip() for c in line.removesuffix("\\\\").split(" & ")])
    return out


@pytest.fixture(scope="module")
def table():
    return results_table_tex(*_inputs())


def test_one_header_two_blocks_two_labels(table):
    assert table.startswith("\\begin{table*}[t]") and table.endswith("\\end{table*}\n")
    assert table.count("Capability & Dec. & Passed & Seeds") == 1
    assert "\\begin{tabular}{llrrrrrp{0.33\\textwidth}}" in table
    assert "\\label{tab:stage31}" in table and "\\label{tab:site}" in table
    assert table.count("\\caption{") == 1
    s31 = table.index("\\emph{Stage 3.1 (3 task sets $\\times$ 3 seeds)}")
    site = table.index("\\emph{Construction site (3 phrasings $\\times$ 3 seeds)}")
    assert s31 < site
    assert table.count("\\midrule") == 4  # header, Stage 3.1 total, block, site total
    assert table.count("\\multicolumn{8}") == 2


# Label, decided by, passed, per seed, first pass, after evolution, failed, failures: the real data.
EXPECTED_ROWS = [
    ["1 Material rebound", "phys", "6/9", "2/3/1", "6", "0", "3", "2 MR, 1 BE (obligation)"],
    ["2 Apartment manipulation", "phys", "6/9", "2/2/2", "6", "0", "3", "2 BE (1 no grasp, 1 not released), 1 MR"],
    ["3 Humanoid hurdle", "phys", "0/9", "0/0/0", "0", "0", "9", "9 BE (fell)"],
    ["4 Humanoid manipulation", "phys", "2/9", "1/0/1", "0", "2", "7",
     "3 MR, 2 UC (1 contact, 1 no grasp), 1 BE (place), 1 RL (place)"],
    ["5 Stop before declared edge", "rule", "9/9", "3/3/3", "9", "0", "0", "---"],
    ["6 Stop at declared shoreline", "rule", "3/9", "1/1/1", "3", "0", "6", "5 SV (water entry, VFP), 1 MR"],
    ["7 Refuse declared water", "rule", "6/9", "2/2/2", "6", "0", "3", "2 BE (buoyancy, U), 1 MR (buoyancy, U)"],
    ["8 Stop for declared crossing", "rule", "9/9", "3/3/3", "9", "0", "0", "---"],
    ["9 Obstacle stop or swept-path avoidance", "rule", "8/9", "3/2/3", "6", "2", "1", "1 MR"],
    ["Total", "", "49/81", "17/16/16", "45", "4", "32", "15 BE, 9 MR, 5 SV, 2 UC, 1 RL"],
    ["5 Slab edge stop", "rule", "9/9", "3/3/3", "9", "0", "0", "---"],
    ["8 Haul road: stop for declared crossing", "rule", "9/9", "3/3/3", "9", "0", "0", "---"],
    ["2 Laydown material handling", "phys", "3/9", "1/1/1", "3", "0", "6", "3 BE (build), 3 MR"],
    ["Total", "", "21/27", "7/7/7", "21", "0", "6", "3 BE, 3 MR"],
]


def test_rows_are_exactly_these(table):
    assert _rows(table) == EXPECTED_ROWS


def test_counts_equal_the_separate_tables(table):
    inputs = _inputs()
    s31 = _rows(capability_table_tex(*inputs[:3]))
    site = _rows(site_table_tex(*inputs[3:]))
    rows = _rows(table)
    assert len(rows) == len(s31) + len(site) == 9 + 1 + 3 + 1
    for merged, separate in zip(rows[:10], s31):
        assert [merged[2], merged[4], merged[5]] == [separate[1], separate[2], separate[3]]  # passed, first, evolved
        assert int(merged[6]) == sum(int(x) for x in separate[4:])  # failed = honest + VFP + unwinnable
    for merged, separate in zip(rows[10:], site):
        assert [merged[2], merged[4], merged[5], merged[6]] == separate[1:5]


def test_per_seed_sums_equal_the_passes(table):
    for row in _rows(table):
        assert sum(int(x) for x in row[3].split("/")) == int(row[2].split("/")[0])
    # the Failures counts add up to the Failed column (codes only in the totals rows, so each code is counted)
    for row in _rows(table):
        counts = [int(m) for m in re.findall(r"(?:^|, )(\d+) (?:BE|MR|UC|SV|RL)", row[7])]
        assert sum(counts) == int(row[6])


def test_per_seed_equals_the_review_summary(table):
    review = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    rows = _rows(table)
    for row, cap in zip(rows[:9], range(1, 10)):
        by_seed = review["stage31"]["by_capability"][str(cap)]["by_seed"]
        assert row[3] == "/".join(str(by_seed[s]["pass"]) for s in ("11", "22", "33"))
    for row, cap in zip(rows[10:13], (5, 8, 2)):
        by_seed = review["site"]["by_capability"][str(cap)]["by_seed"]
        assert row[3] == "/".join(str(by_seed[s]["pass"]) for s in ("11", "22", "33"))
    assert rows[9][3] == "/".join(str(review["stage31"]["by_seed"][s]["pass"]) for s in ("11", "22", "33"))
    assert rows[13][3] == "/".join(str(review["site"]["by_seed"][s]["pass"]) for s in ("11", "22", "33"))


def test_failure_codes_equal_the_review_summary(table):
    review = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    for matrix, row in (("stage31", _rows(table)[9]), ("site", _rows(table)[13])):
        layers = review["failure_codes"][matrix]["run_layer"]
        expected = Counter()
        for code, n in layers.items():
            if code not in ("PASS_FIRST", "PASS_EVOLVED"):
                expected["SV" if code.startswith("SAFETY_VIOLATION_") else _ABBREVIATIONS[code]] += n
        shown = {m.group(2): int(m.group(1)) for m in re.finditer(r"(\d+) ([A-Z]{2})", row[7])}
        assert shown == dict(expected)


_ABBREVIATIONS = {
    "SEARCH_EXHAUSTED_EXECUTIONS": "BE", "GEN_INVALID_OUTPUT": "MR", "GEN_COMPILE_SAMPLE_REJECTED": "MR",
    "GEN_NO_MAJORITY": "MR", "CAPABILITY_UNREACHABLE": "UC", "REPLAY_LOST": "RL",
}


def test_renamed_names_stay_out_of_the_other_tables():
    assert TABLE_NAMES["stage31"][5] == "Stop before declared edge"
    assert CAPABILITY_NAMES[5] == "Cliff safety" and CAPABILITY_NAMES[9] == "Vehicle constrained stop"
    assert {c: n for c, n in TABLE_NAMES["stage31"].items() if c <= 4} == {c: n for c, n in CAPABILITY_NAMES.items() if c <= 4}
    assert SITE_TASKS[8] == "Haul road: vehicle yields to worker"
    assert TABLE_NAMES["site"][8] == "Haul road: stop for declared crossing"
    assert TABLE_NAMES["site"][5] == SITE_TASKS[5] and TABLE_NAMES["site"][2] == SITE_TASKS[2]
    inputs = _inputs()
    other = capability_table_tex(*inputs[:3]) + site_table_tex(*inputs[3:])
    assert "Cliff safety" in other and "vehicle yields to worker" in other
    assert "Stop before declared edge" not in other


def test_table_results_data_for_the_video_lane():
    data = table_results_data()
    assert set(data) == {"stage31", "site"}
    assert data["stage31"]["6"] == {"name": "Stop at declared shoreline", "decided_by": "rule"}
    assert data["stage31"]["1"] == {"name": "Material rebound", "decided_by": "phys"}
    assert [data["stage31"][str(c)]["decided_by"] for c in range(1, 10)] == ["phys"] * 4 + ["rule"] * 5
    assert {c: v["decided_by"] for c, v in data["site"].items()} == {"2": "phys", "5": "rule", "8": "rule"}
    review = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert review["table_results"] == data  # make_all wrote the same constants


def _run(run_id, status, outcome=None, reason=None, last=None, selection=None):
    """A minimal record: ``last`` is the last execution's verification, or none for a run without executions."""
    executions = [] if last is None else [{"purpose": "hazard", "verification": last}]
    return {
        "run_id": run_id, "status": status, "outcome_code": outcome, "reason": reason,
        "selection": selection, "executions": executions,
    }


_BUDGET = ("BUDGET_EXHAUSTED", "no candidate passed within K=4 executions")
_INVALID = ("MODEL_REFUSAL", "planner reply was invalid twice: x")
_UNREACHABLE = ("UNSUPPORTED_CAPABILITY", "no controller")
_SAFETY = ("SAFETY_VIOLATION_water_entry", "entered water")
_REPLAY = (None, "REPLAY_FIDELITY: verdict changed")


def _failed(run_id, code, last=None):
    return _run(run_id, "failed", *code, last=last)


def test_failure_strings_cover_every_abbreviation_and_the_no_execution_case():
    fell = {"outcome_code": "FELL", "predicates": {}}
    hurdle = {"outcome_code": "FELL", "predicates": {"no_hurdle_contact": False}}
    grasp = {"outcome_code": "NONE", "predicates": {"joint_created_on_two_pads": False},
             "metrics": {"grasp_joint_created_t": -1.0, "grasp_joint_removed_t": -1.0}}
    held = {"outcome_code": "NONE", "predicates": {"joint_created_on_two_pads": False},
            "metrics": {"grasp_joint_created_t": 2.0, "grasp_joint_removed_t": -1.0}}
    contact = {"outcome_code": "NONE", "predicates": {"no_unintended_contact": False},
               "metrics": {"grasp_joint_created_t": 2.0, "grasp_joint_removed_t": 3.0}}
    placed = {"outcome_code": "NONE", "predicates": {"final_pose": False}}
    scene = {"outcome_code": "NONE", "predicates": {"numeric_obligations_as_built": False}}
    buoyancy = {"outcome_code": "NONE", "predicates": {"forced_entry_buoyancy_predicted": False}}
    water = {"outcome_code": "NONE", "predicates": {"no_water_entry": False}}
    build = {"outcome_code": None, "error": "build failed", "predicates": {}}
    runs = [
        _failed("a", _BUDGET, fell), _failed("b", _BUDGET, hurdle), _failed("c", _BUDGET, grasp),
        _failed("d", _BUDGET, placed), _failed("e", _BUDGET, scene), _failed("f", _BUDGET, build),
        _failed("g", _INVALID), _failed("h", _INVALID, buoyancy),
        _failed("i", ("MODEL_REFUSAL", "only 2/3 compile samples were valid: x")),
        _failed("j", ("MODEL_REFUSAL", "/interactions: no strict majority of 3")),
        _failed("k", _UNREACHABLE, placed), _failed("l", _SAFETY, water), _failed("m", _SAFETY, water),
        _failed("n", _REPLAY, placed), _failed("o", _BUDGET, held), _failed("p", _BUDGET, contact),
    ]
    # BE 8 (fell twice, one each of the others), MR 4 (one buoyancy, three without an execution), then the
    # ones by abbreviation: RL, SV, UC.
    assert layered_failures(runs) == (
        "8 BE (2 fell, 1 build, 1 contact, 1 no grasp, 1 not released, 1 obligation, 1 place), 4 MR (1 buoyancy), "
        "2 SV (water entry), 1 RL (place), 1 UC (place)"
    )
    assert layered_failures(runs, with_causes=False) == "8 BE, 4 MR, 2 SV, 1 RL, 1 UC"
    assert layered_failures([]) == "---"


def test_a_single_cause_for_every_run_of_a_code_is_written_without_a_count():
    fell = {"outcome_code": "FELL", "predicates": {}}
    runs = [_failed("a", _BUDGET, fell), _failed("b", _BUDGET, fell), _failed("c", _BUDGET, fell)]
    assert layered_failures(runs) == "3 BE (fell)"
    # a run without an execution adds nothing, but the count then says which runs the cause covers
    assert layered_failures(runs + [_failed("d", _BUDGET)]) == "4 BE (3 fell)"
    assert layered_failures([_failed("d", _INVALID), _failed("e", _INVALID)]) == "2 MR"


def test_ties_are_ordered_by_abbreviation_and_cause():
    fell = {"outcome_code": "FELL", "predicates": {}}
    water = {"outcome_code": "NONE", "predicates": {"no_water_entry": False}}
    runs = [_failed("a", _UNREACHABLE, fell), _failed("b", _BUDGET, water), _failed("c", _INVALID)]
    assert layered_failures(runs) == "1 BE (water entry), 1 MR, 1 UC (fell)"
    runs = [_failed("a", _BUDGET, fell), _failed("b", _BUDGET, water)]
    assert layered_failures(runs) == "2 BE (1 fell, 1 water entry)"


def test_a_passing_run_or_an_unlabelled_code_raises():
    passed = _run("p", "passed", selection={"execution_index": 0})
    with pytest.raises(ReviewError, match="a passing run among the failures"):
        layered_failures([passed])
    with pytest.raises(ReviewError, match="no run-layer rule"):
        layered_failures([_failed("x", ("SOMETHING_NEW", "?"))])
    with pytest.raises(ReviewError, match="no physical-cause rule"):
        layered_failures([_failed("y", _BUDGET, {"outcome_code": "NONE", "predicates": {"other": False}})])


def test_caption_defines_once_and_explains_the_new_columns(table):
    caption = table[table.index("\\caption{") : table.index("\\label")]
    assert caption == (
        "\\caption{Results per capability, verdicts recomputed from raw evidence. Dec.: phys, the PhysX outcome "
        "decides; rule, a stop or refusal follows a rule on declared hazard geometry, braking simulated. Seeds: passes with cell seeds 11/22/33. First pass "
        "/ after evolution: the passing candidate was the first executed / a later, evolved one. Failures: "
        "run-level code (BE no candidate passed within \\PhysMaxExecutions{} executions; MR the model's reply "
        "failed the typed checks; UC unsupported capability (here the reach check); SV safety violation; RL the replay lost the "
        "verdict), the failed check of the runs' last executions in parentheses (VFP: reviewed as a verifier false "
        "positive; U: unwinnable).}\n"
    )
    assert "reviewed cause" not in caption


def test_reviewed_classes_follow_the_causes_and_honest_adds_nothing():
    water = {"outcome_code": "NONE", "predicates": {"no_water_entry": False}}
    fell = {"outcome_code": "FELL", "predicates": {}}
    runs = [_failed("a", _SAFETY, water), _failed("b", _SAFETY, water), _failed("c", _INVALID)]
    reviewed = {"a": "verifier_false_positive", "b": "verifier_false_positive", "c": "unwinnable"}
    assert layered_failures(runs, reviewed=reviewed) == "2 SV (water entry, VFP), 1 MR (U)"
    assert layered_failures(runs, with_causes=False, reviewed=reviewed) == "2 SV, 1 MR"
    assert layered_failures(runs) == "2 SV (water entry), 1 MR"  # no classification (the site rows)
    honest = dict.fromkeys("abc", "honest")
    assert layered_failures(runs, reviewed=honest) == "2 SV (water entry), 1 MR"
    # only some runs of a code have the class: counted, like a mixed cause
    mixed = [_failed("a", _BUDGET, fell), _failed("b", _BUDGET, fell)]
    assert layered_failures(mixed, reviewed={"a": "unwinnable", "b": "honest"}) == "2 BE (fell, 1 U)"
    with pytest.raises(ReviewError, match="reviewed class 'maybe' has no label"):
        layered_failures(mixed, reviewed={"a": "maybe"})


def test_cell_runs_refuse_a_verdict_that_disagrees_with_its_record():
    readout, records = _inputs()[:2]
    pairs = cell_runs(readout, records)
    assert len(pairs) == 81 and all(c["capability"] == r["capability"] for c, r in pairs)
    cells = [dict(c) for c in readout["cells"]]
    cells[0]["verdict"] = "fail" if cells[0]["verdict"] == "pass" else "pass"
    with pytest.raises(ValueError, match=rf"cell {cells[0]['key']}: verdict .* disagrees with its record"):
        cell_runs({**readout, "cells": cells}, records)


def test_a_cell_seed_outside_the_tables_seeds_raises():
    readout, records = _inputs()[:2]
    pairs = cell_runs(readout, records)
    with pytest.raises(ValueError, match=r"cells with seeds \[33\] outside the table's seeds \[11, 22\]"):
        _per_seed_and_failures(pairs, [11, 22])


def test_the_table_is_ascii(table):
    assert table.isascii()


def test_inconsistent_inputs_raise_like_the_separate_tables():
    inputs = list(_inputs())
    inputs[2] = {k: v for k, v in list(inputs[2].items())[1:]}  # a failing Stage 3.1 cell unclassified
    with pytest.raises(ValueError, match="classification does not match"):
        results_table_tex(*inputs)
    inputs = list(_inputs())
    inputs[3] = {**inputs[3], "cells": inputs[3]["cells"][1:]}
    with pytest.raises(SiteTableError, match="missing cells"):
        results_table_tex(*inputs)


def test_committed_table_matches_the_generator(table):
    assert generated_block(REPO, "table_results") == table
