"""A3 (rewrite v5), RQ3: rebuild stability (analysis/rebuild.py), its macros and the block table_rebuild (Table 5).

The PM-checked numbers come out of the committed review_v1.json; the denominators of the investigated scene are the
controller's; every identity the table or its note states raises when broken (synthetic rows); the table renders its
rows literally, every number cell is the value of a macro, and the block uses the paper's words only."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis.paper_numbers import NUMBERS, REBUILD_NUMBERS, numbers_tex
from analysis.rebuild import load_launches, rebuild_stability, root_cause, scenes, table_rebuild_tex
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def launches():
    return load_launches(REPO)


@pytest.fixture(scope="module")
def rebuild(review):
    return review["rebuild"]


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, tuple(n for n in NUMBERS if n.source == "review_v1.json"))
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


def _kn(node):
    return f"{node['k']}/{node['n']}"


def test_the_committed_json_holds_what_the_function_computes(review, launches, rebuild):
    assert rebuild == json.loads(json.dumps(rebuild_stability(launches, review["wp4_before"], review["wp4_after"])))


# ---------- (a) the passing scenes: the PM-checked numbers ----------

def test_the_pm_checked_before_and_after_numbers(rebuild):
    a = rebuild["scenes"]
    bef, aft = a["before"], a["after"]
    assert (bef["scenes"], bef["rebuilds_per_scene"], bef["launches"]) == (70, 10, 700)
    assert (aft["scenes"], aft["rebuilds_per_scene"], aft["launches"]) == (70, 10, 700)
    assert _kn(bef["flipped"]) == "7/70" and [round(x, 3) for x in bef["flipped"]["wilson95"]] == [0.049, 0.192]
    assert _kn(aft["flipped"]) == "0/70" and [round(x, 3) for x in aft["flipped"]["wilson95"]] == [0.0, 0.052]
    assert (_kn(bef["deterministic"]), _kn(aft["deterministic"])) == ("0/70", "65/70")
    assert (_kn(bef["stored_verdict"]), _kn(aft["stored_verdict"])) == ("688/700", "700/700")
    assert (bef["excluded_launches"], aft["excluded_launches"]) == (5, 8)
    assert a["not_deterministic_after"] == {"n": 5, "group": "car", "scene_files_identical": True,
                                            "cause": "not investigated"}
    assert a["mcnemar_exact_p"] == 0.015625


def test_part_a_raises_when_the_phases_or_the_summaries_disagree(review):
    wp4b, wp4a = review["wp4_before"], review["wp4_after"]
    cases = [
        (lambda b, a: a["after"]["overall"]["majority"].update(PASS=69, FAIL=1), "majority verdict is not PASS"),
        (lambda b, a: b["overall"].update(launches_counted=699), "before: launches_counted 699 in wp4_before"),
        (lambda b, a: a.update(rounds=9), "launches != scenes x rebuilds|rebuilds per scene differ"),
        (lambda b, a: a["deterministic"].update(after=64), "rebuild-deterministic differs"),
        (lambda b, a: a["paired"]["flip_table"].update(before_flip_after_none=6), "paired flip table"),
        (lambda b, a: a.update(attempts=707), "attempts != counted"),
        (lambda b, a: next(c for c in a["candidates"] if c["run_id"] == a["deterministic"][
            "not_deterministic_run_ids"][0]).update(group="humanoid"), "not vehicle only"),
        (lambda b, a: a["after"]["overall"].update(candidates_with_flip=1), "flips 1 != scenes with any disagreement"),
    ]
    for change, message in cases:
        b, a = copy.deepcopy(wp4b), copy.deepcopy(wp4a)
        change(b, a)
        with pytest.raises(ReviewError, match=message):
            scenes(b, a)


# ---------- (b) the investigated scene: the controller's denominators ----------

def test_the_denominators_of_the_investigated_scene(rebuild):
    b = rebuild["root_cause"]
    same, every, rer, mea = b["same_condition"], b["all_rebuilds"], b["rereads"], b["measured"]
    assert same["labels"] == ["archive", "L1", "A1", "A2", "A3", "A4", "A5", "A6"]
    assert (same["n"], same["failed"], same["trajectories"]) == (8, 1, 7)
    assert same["witnesses"] == ["D0"]
    assert (every["n"], every["passed"], every["failed"], every["trajectories"]) == (13, 9, 4, 8)
    assert b["added"] == {"frames": 2, "appearance_patch": 3}
    assert (rer["files"], rer["reads"], rer["failed"], rer["trajectories"], rer["identical"]) == (2, 6, 2, 2, True)
    assert [(f["of"], f["labels"]) for f in rer["by_file"]] == [("L1", ["L1", "L1-C1", "L1-C2", "D0"]),
                                                               ("A6", ["A6", "D6"])]
    assert mea["labels"] == ["A1", "A2", "A3", "A4", "A5", "A6", "D0", "D1", "D6"]
    assert (mea["n"], mea["orders"], mea["trajectories"], mea["one_to_one"], mea["failed"]) == (9, 7, 7, True, 2)
    assert mea["repeated_orders"] == [["A1", "D0"], ["A6", "D6"]]
    assert b["swap"] == {"label": "D1", "of": "L1", "passed": True,
                         "changed": {"joint_order": True, "trajectory": True, "step1": True}}
    assert b["scene"]["run_id"] in rebuild["scenes"]["flipped_before_run_ids"]
    assert b["loads"] == 18


def test_measured_and_inferred_are_kept_apart(rebuild):
    claims = rebuild["root_cause"]["claims"]
    assert len(claims["measured"]) == 4 and len(claims["inferred"]) == 1
    assert "static inference, not probed inside the engine" in claims["inferred"][0]
    assert not any("solver" in c or "index order" in c for c in claims["measured"])


def _rows(launches):
    return {r["label"]: r for r in copy.deepcopy(launches)["launches"]}


def _doc(launches, rows):
    return {**launches, "launches": list(rows.values())}


@pytest.mark.parametrize(("change", "message"), [
    # one joint order with two trajectories, and one trajectory with two orders
    (lambda r: r["A2"].update(joint_order=r["A1"]["joint_order"]), "one joint order with several trajectories"),
    (lambda r: r["A2"].update(trajectory=r["A3"]["trajectory"]), "one trajectory with several joint orders"),
    # a re-read of a saved file that gave another trajectory
    (lambda r: r["L1-C2"].update(trajectory="0" * 16), "reads of L1's saved scene gave different trajectories"),
    (lambda r: r["D6"].update(passed=True, outcome_code="PLACED"), "reads of A6's saved scene gave different"),
    # the diagnostic runtime would not be the same condition
    (lambda r: r["D0"].update(step1="0" * 16), "the diagnostic runtime cannot count as the same condition"),
    # the swap that changes nothing
    (lambda r: r["D1"].update(joint_order=r["D0"]["joint_order"], trajectory=r["L1"]["trajectory"],
                              step1=r["L1"]["step1"]), "the swap did not change"),
    (lambda r: r["D1"].update(step1=r["L1"]["step1"]), "D1: the swap did not change \\['step1'\\]"),
    # a build in no group
    (lambda r: r["basea"].update(runtime="appearance_patch", frames_recorded=False), "appearance-patch build without"),
])
def test_part_b_raises_when_an_identity_breaks(launches, change, message):
    rows = _rows(launches)
    change(rows)
    with pytest.raises(ReviewError, match=message):
        root_cause(_doc(launches, rows))


def test_a_scene_that_did_not_flip_before_the_fix_is_refused(review, launches):
    doc = copy.deepcopy(launches)
    doc["scene"]["run_id"] = "s31-066b0a5f7926a98dfccb"
    with pytest.raises(ReviewError, match="not one of the scenes that flipped before the fix"):
        rebuild_stability(doc, review["wp4_before"], review["wp4_after"])


def test_malformed_input_raises_a_review_error(review, launches):
    doc = copy.deepcopy(launches)
    del doc["launches"][0]["trajectory"]
    with pytest.raises(ReviewError, match="rebuild: malformed input"):
        rebuild_stability(doc, review["wp4_before"], review["wp4_after"])


# ---------- macros ----------

NONDET_MACROS = {
    "NondetLoads": "18", "NondetRebuildsSameCondition": "8", "NondetRebuildsSameConditionFail": "1",
    "NondetTrajectoriesSameCondition": "7", "NondetRebuildsAll": "13", "NondetRebuildsAllPass": "9",
    "NondetRebuildsAllFail": "4", "NondetTrajectoriesAll": "8", "NondetRebuildsFrames": "2",
    "NondetRebuildsAppearance": "3", "NondetSavedScenes": "2", "NondetRereads": "6", "NondetRereadsFail": "2",
    "NondetRereadTrajectories": "2", "NondetMeasuredLoads": "9", "NondetMeasuredFail": "2",
    "NondetMeasuredOrders": "7", "NondetMeasuredTrajectories": "7",
}
NEW_WP4_MACROS = {
    "WpFourAfterRebuildsPerCandidate": "10", "WpFourAfterExcluded": "8",
    "WpFourAfterFlipsBeforeLo": "0.05", "WpFourAfterFlipsBeforeHi": "0.19",
    "WpFourAfterFlipsLo": "0.00", "WpFourAfterFlipsHi": "0.05",
}


def test_the_new_macros_are_pinned_registered_once_and_add_only(macros):
    names = [n.name for n in REBUILD_NUMBERS]
    assert len(names) == len(set(names)) and set(names) == set(NONDET_MACROS) | set(NEW_WP4_MACROS)
    assert {n: macros[n] for n in NONDET_MACROS} == NONDET_MACROS
    assert {n: macros[n] for n in NEW_WP4_MACROS} == NEW_WP4_MACROS
    new = set(names)
    old = {(n.source, n.path) for n in NUMBERS if n.name not in new}
    assert not [n.name for n in REBUILD_NUMBERS if (n.source, n.path) in old]
    assert all(n.meaning and n.source == "review_v1.json" for n in REBUILD_NUMBERS)
    assert all(n.path[:2] == ("rebuild", "root_cause") for n in REBUILD_NUMBERS if n.name.startswith("Nondet"))


def test_the_nondet_meanings_say_what_was_measured_and_what_inferred():
    meaning = {n.name: n.meaning for n in REBUILD_NUMBERS}
    # A8 round 3: part (b) left Table 5; the descriptions no longer point at it
    nondet = [m for name, m in meaning.items() if name.startswith("Nondet")]
    assert len(nondet) == 18 and not [m for m in nondet if "part b" in m]
    assert all("not in table tab:rebuild" in m for m in nondet)
    for name in ("NondetMeasuredOrders", "NondetMeasuredTrajectories"):
        assert "measured in these loads" in meaning[name]
        assert "static inference, not probed inside the engine" in meaning[name]
    assert "(measured)" in meaning["NondetRereads"]
    assert "the primary denominator" in meaning["NondetRebuildsSameCondition"]
    for m in meaning.values():
        for word in ("Lane", "U41", "R42", "/mnt/", "PhysX"):
            assert word not in m


# the table as committed: every row pinned literally (and, by the test after it, tied to its macros).  A8 round 2:
# part (a) only, rebuild-deterministic split into its two parts
TABLE_ROWS = (
    "Scenes & 70 & 70 \\\\",
    "Rebuilds per scene & 10 & 10 \\\\",
    "Launches & 700 & 700 \\\\",
    "Flipped, $k/n$ [95\\% CI] & 7/70 [0.05, 0.19] & 0/70 [0.00, 0.05] \\\\",
    "Same scene file & 0/70 & 70/70 \\\\",
    "Same trajectory & 6/70 & 65/70 \\\\",
    "Launches with stored verdict & 688/700 & 700/700 \\\\",
)


def _body(table):
    return tuple(line for line in table.splitlines() if " & " in line and not line.startswith("Stored passing"))


def test_the_table_rows_literally(rebuild):
    table = table_rebuild_tex(rebuild)
    assert _body(table) == TABLE_ROWS
    assert "Stored passing scenes & Before the fix & After the fix \\\\" in table.splitlines()
    assert "(b)" not in table and "Joint order" not in table and "Rebuild-deterministic" not in table


def test_the_two_parts_of_rebuild_deterministic(rebuild, review):
    """Same scene file (S = 1) and same trajectory (T = 1), per phase; both = rebuild-deterministic (65 after, 0
    before); before the fix every rebuild of every scene wrote a different scene file."""
    a = rebuild["scenes"]
    assert {p: (_kn(a[p]["same_scene_file"]), _kn(a[p]["same_trajectory"])) for p in ("before", "after")} == {
        "before": ("0/70", "6/70"), "after": ("70/70", "65/70")}
    cands = review["wp4_after"]["candidates"]
    assert all(c["before"]["S"] == c["before"]["n"] == 10 for c in cands)
    wp4b, wp4a = review["wp4_before"], copy.deepcopy(review["wp4_after"])
    wp4a["candidates"][0]["before"]["S"] = 9
    with pytest.raises(ReviewError, match="wrote the same scene file"):
        scenes(wp4b, wp4a)
    wp4a = copy.deepcopy(review["wp4_after"])
    wp4a["candidates"][0]["T"] = 2
    with pytest.raises(ReviewError, match="one scene file and one trajectory"):
        scenes(wp4b, wp4a)


def _expected_rows(m):
    ci = "{}/{} [{}, {}]".format
    return (
        f"Scenes & {m['WpFourCandidates']} & {m['WpFourAfterCandidates']} \\\\",
        f"Rebuilds per scene & {m['WpFourRebuildsPerCandidate']} & {m['WpFourAfterRebuildsPerCandidate']} \\\\",
        f"Launches & {m['WpFourLaunches']} & {m['WpFourAfterLaunches']} \\\\",
        "Flipped, $k/n$ [95\\% CI] & "
        + ci(m["WpFourAfterFlipsBefore"], m["WpFourCandidates"], m["WpFourAfterFlipsBeforeLo"],
             m["WpFourAfterFlipsBeforeHi"])
        + " & "
        + ci(m["WpFourAfterFlips"], m["WpFourAfterCandidates"], m["WpFourAfterFlipsLo"], m["WpFourAfterFlipsHi"])
        + " \\\\",
        f"Same scene file & {m['WpFourSameSceneFileBefore']}/{m['WpFourCandidates']} & "
        f"{m['WpFourSameSceneFileAfter']}/{m['WpFourAfterCandidates']} \\\\",
        f"Same trajectory & {m['WpFourSameTrajectoryBefore']}/{m['WpFourCandidates']} & "
        f"{m['WpFourSameTrajectoryAfter']}/{m['WpFourAfterCandidates']} \\\\",
        f"Launches with stored verdict & {m['WpFourPass']}/{m['WpFourLaunches']} & "
        f"{m['WpFourAfterPass']}/{m['WpFourAfterLaunches']} \\\\",
    )


def test_every_table_cell_is_the_value_of_a_macro(rebuild, macros):
    assert _body(table_rebuild_tex(rebuild)) == _expected_rows(macros)
    # the split agrees with the rebuild-deterministic macros the text cites
    assert macros["WpFourSameTrajectoryAfter"] == macros["WpFourAfterDeterministic"] == "65"
    assert macros["WpFourSameSceneFileBefore"] == macros["WpFourAfterDeterministicBefore"] == "0"


def test_the_note_numbers_are_macro_values(rebuild, macros):
    note = table_rebuild_tex(rebuild).split("\\end{tabular*}")[-1]
    assert f"({macros['WpFourExcluded']} before, {macros['WpFourAfterExcluded']} after)" in note
    assert f"exact McNemar $p={macros['WpFourAfterMcNemarP']}$" in note
    assert f"After the fix, {macros['WpFourAfterNotDeterministic']} vehicle scenes" in note
    numbers = re.findall(r"(?<![\w.])\d+(?:\.\d+)?", note.replace("95\\%", ""))
    assert set(numbers) <= set(macros.values())


# ---------- the block ----------

def test_the_committed_block_is_the_generator_s(rebuild):
    assert generated_block(REPO, "table_rebuild") == table_rebuild_tex(rebuild)


def test_the_block_is_a_column_float_with_one_tabular_and_a_note_below(rebuild):
    table = table_rebuild_tex(rebuild)
    assert table.startswith("\\begin{table}[t]\n\\centering\n\\linespread{1}\\selectfont\n\\footnotesize\n")
    assert table.endswith("\\end{table}\n")
    assert table.count("\\label{tab:rebuild}") == 1 and table.count("\\caption{") == 1
    assert table.count("\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}") == 1
    assert "\\multicolumn" not in table and not re.search(r"(?<![a-z])p\{", table)  # no full-width note row
    assert ("\\caption{Rebuild stability of the stored passing scenes before and after the fix that writes the scene "
            "file's objects in a fixed order (the checker's verdicts).}") in table
    note = table.split("\\end{tabular*}")[-1]
    # A12 (page budget, PM): the flip and rebuild-deterministic definitions are Section 4's, not the note's
    assert note.startswith("\n\\par\\smallskip\n{\\scriptsize\\raggedright Before the fix every rebuild wrote a "
                           "different scene file, as expected without a fixed object order.")
    assert "flips if" not in note and "one trajectory over all its episodes" not in note
    assert "5 vehicle scenes had one scene file but different trajectories; the cause was not investigated." in note
    for gone in ("(b)", "archived", "Measured in these loads", "Inferred", "joint"):  # part (b) left the table
        assert gone not in note, gone


def test_the_block_uses_the_paper_s_words_only(rebuild):
    table = table_rebuild_tex(rebuild)
    for word in ("v3", "v4", "eval_v4", "verify_v3", "contract", "WP", "Lane", "frozen", "independent", "Independent",
                 "SceneLab", "/mnt", "Verifier", "candidate", "Candidate", "U41", "R42", "diag", "rc3", "archive",
                 "A6", "L1", "D1", "s31-"):
        assert word not in table, word
    for word in ("rebuild", "Flip", "Same scene file", "Same trajectory", "stored", "scene file"):
        assert word in table, word
    assert table.isascii()


def test_the_block_markers_appear_once():
    # where the block sits is not asserted: the paper lane moves whole blocks into the body (controller, A3)
    text = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
    assert text.count("% >>> generated by analysis/make_all.py: table_rebuild -- do not edit\n") == 1
    assert text.count("% <<< generated: table_rebuild\n") == 1
