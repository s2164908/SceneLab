"""A1 (rewrite v5): RQ1's detection layers of WP1 batch 1 (analysis/rq1_detection.py), its macros and table_rq1.

The PM-checked numbers come out of the committed review_v1.json; the identities raise when broken; the table renders its
rows in order, every cell is the value of a macro, and the table text uses the paper's words only."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis.paper_numbers import NUMBERS, RQ1_NUMBERS, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.rq1_detection import JUDGES, detection_layers, table_rq1_tex
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
J = ("VThree", "Augmented", "EvalVFour")  # macro tags of JUDGES, in order
M = {"VThree": "MatchedNoParse", "Augmented": "MatchedNoParse", "EvalVFour": "Matched"}


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def layers(review):
    return detection_layers(review["wp1_batch1"])


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, NUMBERS_FROM_REVIEW)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


NUMBERS_FROM_REVIEW = tuple(n for n in NUMBERS if n.source == "review_v1.json")


def _kn(cell):
    return f"{cell['k']}/{cell['n']}"


def test_the_committed_json_holds_what_the_function_computes(review, layers):
    assert review["rq1_detection"] == json.loads(json.dumps(layers))


def test_the_pm_checked_numbers(layers):
    rows = layers["rows"]
    f = rows["F"]
    assert [_kn(f["judges"][j]["matched"]) for j in JUDGES] == ["44/52", "48/52", "50/52"]
    assert [round(b, 2) for b in f["judges"]["verify_v3"]["matched"]["wilson95"]] == [0.72, 0.92]
    assert (f["blocked"], f["blocked_matched"], f["executed"]) == (34, 34, 18)
    assert [f["judges"][j]["failed"] for j in JUDGES] == [18, 18, 18]
    assert [_kn(f["judges"][j]["matched_executed"]) for j in JUDGES] == ["10/18", "14/18", "16/18"]
    by_class = {c: _kn(rows[c]["judges"]["verify_v3"]["matched"]) for c in ("F1", "F2", "F7", "F8", "F9", "X")}
    assert by_class == {"F1": "12/12", "F2": "26/28", "F7": "4/4", "F8": "2/4", "F9": "0/4", "X": "4/12"}
    assert rows["X"]["judges"]["verify_v3"]["missed"] == 2 and rows["X"]["n"] == 12
    assert [_kn(rows["equivalent"]["judges"][j]["false_alarm"]) for j in JUDGES] == ["0/24"] * 3
    assert [_kn(rows["parents"]["judges"][j]["false_alarm"]) for j in JUDGES] == ["0/6", "4/6", "4/6"]
    assert rows["parents"]["seeds"] == [11]
    # A11 (second cold review N8): the known-fault parents, one run each with seed 11 (WP3 D9), the checker failed 0
    known = rows["parents_known_error"]
    assert [_kn(known["judges"][j]["false_alarm"]) for j in JUDGES] == ["0/2", "2/2", "2/2"]
    assert known["seeds"] == [11] and (known["blocked"], known["executed"]) == (0, 2) and known["known_fault"]
    ops = layers["operators"]
    assert ops["scored_f"] == 15 and len(ops["scored_f_ids"]) == 15
    assert ops["all_matched"] == {"verify_v3": 11, "augmented": 13, "eval_v4": 14}
    assert layers["reconciliation"] == {
        "combos": 116, "not_applicable": 18, "blocked": 38, "executed": 60, "mutants_in_sample": 98, "defect": 64,
        "equivalent_clean": 24, "equivalent_known_error": 10}


def test_the_rows_are_the_scored_classes_then_f_x_equivalents_parents(layers):
    assert layers["row_order"] == ["F1", "F2", "F7", "F8", "F9", "F", "X", "equivalent", "parents",
                                   "parents_known_error"]


@pytest.mark.parametrize(("key", "delta", "message"), [
    ("combos", 1, "combinations = not applicable \\+ blocked \\+ executed: 117 != 116"),
    ("not_applicable_combos", 1, "combinations = not applicable \\+ blocked \\+ executed: 116 != 117"),
    ("mutants_in_sample", 1, "mutants in the sample = defect \\+ equivalent on clean bases"),
    ("equivalents_known_error_bases", -1, "mutants in the sample = defect \\+ equivalent on clean bases"),
    ("w_in_sample", 1, "mutants in the sample = defect"),
])
def test_a_broken_identity_raises(review, key, delta, message):
    wp1 = copy.deepcopy(review["wp1_batch1"])
    wp1["counts"][key] += delta
    with pytest.raises(ReviewError, match=f"rq1 reconciliation: {message}"):
        detection_layers(wp1)


def test_rows_that_do_not_add_up_raise(review):
    wp1 = copy.deepcopy(review["wp1_batch1"])
    wp1["by_failure_class"]["F2"]["mutant"]["a"] -= 1  # n != a + b + c
    with pytest.raises(ReviewError, match="rq1 F2: n 28 != blocked 19"):
        detection_layers(wp1)
    wp1 = copy.deepcopy(review["wp1_batch1"])
    wp1["eval_v4"]["by_failure_class"]["F1"]["mutant"]["n"] = 13  # the judges disagree on the pipeline's cell
    with pytest.raises(ReviewError, match="rq1 F1"):
        detection_layers(wp1)
    wp1 = copy.deepcopy(review["wp1_batch1"])
    wp1["counts"]["blocked"] -= 1
    wp1["counts"]["combos"] -= 1
    wp1["counts"]["mutants_in_sample"] -= 1
    wp1["counts"]["w_in_sample"] -= 1
    with pytest.raises(ReviewError, match="rq1 reconciliation: defect mutants = F rows \\+ X row: 63 != 64"):
        detection_layers(wp1)


def test_a_malformed_section_raises_a_review_error(review):
    wp1 = copy.deepcopy(review["wp1_batch1"])
    del wp1["counts"]["c_clean"]
    with pytest.raises(ReviewError, match="rq1: malformed wp1_batch1"):
        detection_layers(wp1)


# ---------- macros ----------

# each table row as the macros give it: label, n, blocked, executed, failed, the checker's k/n [lo, hi] (A8 round 2,
# PM ruling R414: the table shows the checker only; the other judges' macros stay for the text)
def _cell(macros, stem):
    return f"{macros[stem + 'K']}/{macros[stem + 'N']} [{macros[stem + 'KLo']}, {macros[stem + 'KHi']}]"


def _expected_rows(macros):
    rows = []
    for label, tag in (("F1", "FOne"), ("F2", "FTwo"), ("F7", "FSeven"), ("F8", "FEight"), ("F9", "FNine")):
        rows.append([label, macros[f"WpOneLayer{tag}Mutants"], macros[f"WpOneLayer{tag}Blocked"],
                     macros[f"WpOneLayer{tag}Executed"], macros[f"WpOneVThreeFailed{tag}"],
                     _cell(macros, f"WpOneVThreeMatchedNoParse{tag}")])
    for label, tag in (("All scored F classes (F1, F2, F7--F9)", "F"), ("X (other site rules)", "X")):
        rows.append([label, macros[f"WpOneVThreeMatchedNoParse{tag}N"], macros[f"WpOneLayer{tag}Blocked"],
                     macros[f"WpOneLayer{tag}Executed"], macros[f"WpOneVThreeFailed{tag}"],
                     _cell(macros, f"WpOneVThreeMatchedNoParse{tag}")])
    # below: the checker's failures with no seeded fault; raw = parent-relative for the checker (checked by the table)
    assert macros["WpOneVThreeFalseAlarmRawK"] == macros["WpOneVThreeFalseAlarmK"]
    rows.append(["Equivalent mutants", macros["WpOneVThreeFalseAlarmN"], macros["WpOneLayerEquivBlocked"],
                 macros["WpOneLayerEquivExecuted"], macros["WpOneVThreeFalseAlarmRawK"],
                 _cell(macros, "WpOneVThreeFalseAlarm")])
    rows.append(["Parents", macros["WpOneVThreeParentsFailN"], macros["WpOneLayerParentsBlocked"],
                 macros["WpOneLayerParentsExecuted"], macros["WpOneVThreeParentsFailK"],
                 _cell(macros, "WpOneVThreeParentsFail")])
    rows.append(["Known-fault parents", macros["WpOneVThreeParentsKnownErrorFailN"],
                 macros["WpOneLayerParentsKnownErrorBlocked"], macros["WpOneLayerParentsKnownErrorExecuted"],
                 macros["WpOneVThreeParentsKnownErrorFailK"], _cell(macros, "WpOneVThreeParentsKnownErrorFail")])
    return rows


def _table_rows(table):
    rows = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.removesuffix("\\\\").split(" & ")]
        if len(cells) == 6 and re.fullmatch(r"\d+", cells[1]):
            rows.append([cells[0].removeprefix("\\raggedright "), *cells[1:]])
    return rows


# the table body as committed: every cell pinned literally (and, by the test after it, tied to its macro)
TABLE_BODY = (
    "F1 & 12 & 12 & 0 & 0 & 12/12 [0.76, 1.00] \\\\",
    "F2 & 28 & 20 & 8 & 8 & 26/28 [0.77, 0.98] \\\\",
    "F7 & 4 & 2 & 2 & 2 & 4/4 [0.51, 1.00] \\\\",
    "F8 & 4 & 0 & 4 & 4 & 2/4 [0.15, 0.85] \\\\",
    "F9 & 4 & 0 & 4 & 4 & 0/4 [0.00, 0.49] \\\\",
    "\\raggedright All scored F classes (F1, F2, F7--F9) & 52 & 34 & 18 & 18 & 44/52 [0.72, 0.92] \\\\",
    "\\raggedright X (other site rules) & 12 & 4 & 8 & 6 & 4/12 [0.14, 0.61] \\\\",
    "\\raggedright Equivalent mutants & 24 & 0 & 24 & 0 & 0/24 [0.00, 0.14] \\\\",
    "\\raggedright Parents & 6 & 0 & 6 & 0 & 0/6 [0.00, 0.39] \\\\",
    "\\raggedright Known-fault parents & 2 & 0 & 2 & 0 & 0/2 [0.00, 0.66] \\\\",
)


def test_the_table_body_literally(review):
    lines = table_rq1_tex(review["rq1_detection"]).splitlines()
    body = [line for line in lines if " & " in line and re.match(r"[A-Z]|\\raggedright", line)
            and not line.startswith("Class &")]
    assert tuple(body) == TABLE_BODY
    stack = "\\begin{{tabular}}[b]{{@{{}}c@{{}}}}{}\\end{{tabular}}".format
    # A12 (the paper lane's choice): "Failed (checker)" -- the subject named, no other judge
    assert (f"Class & $n$ & {stack('Blocked\\\\pre-engine')} & Executed & {stack('Failed\\\\(checker)')} & "
            f"{stack('Matched detection,\\\\$k/n$ [95\\% CI]')} \\\\") in lines
    # the lower band's head is true for both of its rows (the checker's raw failures; R414), one line ruled under
    # the columns it spans (A9)
    i = lines.index(" & \\multicolumn{5}{r}{Failed with no seeded fault, $k/n$ [95\\% CI]} \\\\")
    assert lines[i + 1] == "\\cmidrule(l){2-6}"
    for word in ("Augmented", "Second implementation", "three judges", "False alarms", "F1--F13"):
        assert word not in "\n".join(lines), word


def test_every_table_cell_is_the_value_of_a_macro(layers, macros):
    table = table_rq1_tex(json.loads(json.dumps(layers)))
    assert _table_rows(table) == _expected_rows(macros)


# A8 round 2 (R414): the note keeps what is needed to read the table; the reconciliation, the equivalent mutants run by
# run and the rejection reasons moved to the text (their macros stay)
NOTE = (
    "Outcome: strict majority of 5 runs, one per seed (1 errored launch not counted). Matched: blocked for the seeded "
    "fault's reason, or failed by a check of that fault that the same-seed parent passed. No scored defect mutant: "
    "F3--F6, F10--F13. Equivalent mutants change only lighting and shadow fields that the runtime does not read, so "
    "the scene is built from the same values as the parent's. Parents: unmutated, no known fault (known-fault parents: "
    "an unseeded fault, the template's table height), one run each, seed 11. Wilson 95\\% intervals; unit: mutant or "
    "parent."
)


def test_the_table_spreads_its_width_and_sets_the_note_below_it(review):
    """A8 round 3 (the paper lane's choice): one column, the labels wrapped in a ragged column."""
    table = table_rq1_tex(review["rq1_detection"])
    assert "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}p{2.2cm}rrrrc@{}}" in table
    assert "\\multicolumn{6}" not in table  # a full-width note row would stretch the last column only
    assert table.startswith("\\begin{table}[t]\n\\centering\n\\linespread{1}\\selectfont\n\\scriptsize\n")
    assert ("\\caption{Seeded faults by failure class: the layer that caught them and the checker's matched "
            "detections; below, its failures on scenes with no seeded fault.}") in table
    note = table.split("\\end{tabular*}")[1]
    assert note == f"\n\\par\\smallskip\n{{\\scriptsize\\raggedright {NOTE}\\par}}\n\\end{{table}}\n"


def test_the_note_keeps_what_is_needed_to_read_the_table(review):
    """R414 keeps the outcome rule, matched detection, the classes without a row, the equivalent mutants and parents,
    and the intervals; the reconciliation (116, 98), the equivalent runs one by one and the rejection reasons moved to
    the text."""
    for text in ("strict majority", "one per seed", "errored launch not counted",
                 "Matched: blocked for the seeded fault's reason, or failed by a check of that fault",
                 "No scored defect mutant: F3--F6, F10--F13", "Wilson", "fields that the runtime does not read",
                 "the scene is built from the same values as the parent's", "unit: mutant or parent.",
                 "one run each, seed 11", "Parents: unmutated, no known fault",
                 "known-fault parents: an unseeded fault, the template's table height"):  # A12 (paper lane)
        assert text in NOTE, text
    for dropped in ("116", "98", "of 119", "goal obligation", "column order", "Judges in", "type", "range", "i27-",
                    "s31-", "appearance", "(all judges)", "rendering"):
        assert dropped not in NOTE, dropped


def test_the_note_counts_errored_launches_in_the_plural(review):
    layers = copy.deepcopy(review["rq1_detection"])
    for count, text in ((0, "0 errored launches"), (1, "1 errored launch not"), (2, "2 errored launches")):
        layers["excluded_launches"] = count
        assert text in table_rq1_tex(layers)


def test_the_f_label_names_the_scored_classes(review):
    from analysis.rq1_detection import _ranges

    assert _ranges(["F1", "F2", "F7", "F8", "F9"]) == "F1, F2, F7--F9"
    assert _ranges(["F3", "F4", "F5", "F6", "F10", "F11", "F12", "F13"]) == "F3--F6, F10--F13"
    assert _ranges(["F1", "F3"]) == "F1, F3"


# ---------- the block ----------

def test_the_committed_block_is_the_generator_s(review):
    assert generated_block(REPO, "table_rq1") == table_rq1_tex(review["rq1_detection"])


def test_the_block_is_a_float_with_its_label_and_plain_words(review):
    table = table_rq1_tex(review["rq1_detection"])
    assert table.startswith("\\begin{table}[t]") and table.endswith("\\end{table}\n") and "table*" not in table
    assert table.count("\\label{tab:rq1}") == 1 and "\\caption{" in table and "\\toprule" in table
    for word in ("v3", "v4", "eval_v4", "verify_v3", "contract", "WP", "Lane", "frozen", "independent", "Independent",
                 "SceneLab", "/mnt", "Verifier"):
        assert word not in table, word
    for word in ("checker", "pre-engine", "Equivalent mutants", "parent", "Matched detection", "Matched: blocked",
                 "Failed with no seeded fault"):
        assert word in table, word
    # R414: the checker only; A12: "(checker)" once, in the failed column's head (the paper lane asks for it)
    assert table.count("(checker)") == 1 and "Failed\\\\(checker)" in table
    for word in ("Augmented", "Second implementation", "three judges", "(augmented)", "(second"):
        assert word not in table, word
    assert table.isascii()


def test_the_block_is_in_main_tex_once():
    # Where the block sits is the paper lane's choice (it moves whole blocks into the body); only its presence is
    # ours. Its content equals the generator's output: tests/test_make_all.py checks every block.
    text = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
    assert text.count("% >>> generated by analysis/make_all.py: table_rq1 -- do not edit\n") == 1
    assert text.count("% <<< generated: table_rq1\n") == 1


def test_the_note_s_claims_are_checked(review):
    layers = copy.deepcopy(review["rq1_detection"])
    layers["rows"]["equivalent"]["judges"]["verify_v3"]["failed"] = 1
    with pytest.raises(ReviewError, match="the head says failed"):
        table_rq1_tex(layers)
    layers = copy.deepcopy(review["rq1_detection"])
    layers["rows"]["F2"]["blocked_matched"] = 19
    with pytest.raises(ReviewError, match="every blocked mutant is matched"):
        table_rq1_tex(layers)
    layers = copy.deepcopy(review["rq1_detection"])
    layers["equivalent_runs"]["judges"]["eval_v4"]["majority"] = 1
    with pytest.raises(ReviewError, match="never reach a majority"):  # stated in the text now (R414)
        table_rq1_tex(layers)
    layers = copy.deepcopy(review["rq1_detection"])
    layers["equivalent_runs"]["judges"]["augmented"]["parents"].append("s31-c6")
    with pytest.raises(ReviewError, match="two parents"):
        table_rq1_tex(layers)
    layers = copy.deepcopy(review["rq1_detection"])
    layers["pre_engine"]["F"]["capability"] -= 1
    with pytest.raises(ReviewError, match="do not add up"):
        table_rq1_tex(layers)


# ---------- R406 (A4) ----------

def test_r406_pre_engine_reasons_are_the_independent_recount(layers):
    """Item 1: of the 34 blocked F mutants, 16 goal obligations, 12 capability, 6 built hazard unlike the goal; no type
    or range rejection (those fell on not-applicable operators only); the 4 blocked X mutants: 0, 2, 2."""
    pre = layers["pre_engine"]
    assert pre["F"] == {"n": 34, "goal_obligation": 16, "capability": 12, "hazard_mismatch": 6}
    assert pre["X"] == {"n": 4, "goal_obligation": 0, "capability": 2, "hazard_mismatch": 2}
    assert pre["exceptions"] == {"goal_obligation": "GoalObligationError", "capability": "CapabilityRejection",
                                 "hazard_mismatch": "SpecInvalidError"}


def test_r406_a_type_or_range_rejection_in_the_sample_raises(review):
    wp1 = copy.deepcopy(review["wp1_batch1"])
    blocked = next(m for m in wp1["mutants"] if m["outcome"] == "a" and not m["x_class"])
    blocked["rejection"] = "ValueError"
    with pytest.raises(ReviewError, match="another kind"):
        detection_layers(wp1)


def test_r406_equivalent_mutants_run_by_run(layers, review):
    """Item 3: over the 119 counted runs, checker 0, augmented 7, second implementation 7, on 6 mutants with 1-2 runs
    each, all on two parents, none a majority."""
    eq = layers["equivalent_runs"]
    assert eq["n"] == 119
    assert {j: eq["judges"][j]["k"] for j in JUDGES} == {"verify_v3": 0, "augmented": 7, "eval_v4": 7}
    for j in ("augmented", "eval_v4"):
        assert (eq["judges"][j]["mutants"], eq["judges"][j]["max_per_mutant"]) == (6, 2)
        assert eq["judges"][j]["parents"] == ["i27-s5-w1", "s31-c5"] and eq["judges"][j]["majority"] == 0
    # the same counts as the mutant records' own false-alarm runs
    wp1 = review["wp1_batch1"]
    for j, ms in (("verify_v3", wp1["mutants"]), ("augmented", wp1["augmented"]["mutants"]),
                  ("eval_v4", wp1["eval_v4"]["mutants"])):
        assert eq["judges"][j]["k"] == sum(m["false_alarm"] for m in ms if m["truth"] == "C"
                                           and not m["known_error_base"])


def test_the_other_judges_macros_do_not_point_at_the_table():
    """A8 round 3: Table 3 shows the checker only; the augmented checker's and the second implementation's detection
    macros say so instead of pointing at table tab:rq1 (descriptions only, values unchanged)."""
    rq1 = [n for n in NUMBERS if n.path[:1] == ("rq1_detection",)]
    other = [n for n in rq1 if n.name.startswith(("WpOneAugmented", "WpOneEvalVFour"))]
    assert len(other) == 84
    assert all("not in table tab:rq1, which shows the checker only" in n.meaning for n in other)
    assert not [n.name for n in rq1 if n not in other and "not in table tab:rq1" in n.meaning]

