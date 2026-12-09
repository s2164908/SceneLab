"""A2 (rewrite v5), compacted in A2b: the taxonomy (data/v4/taxonomy, analysis/export_taxonomy.py), Tables 1 and 2
(analysis/taxonomy.py, blocks table_coverage and table_checks) and their macros.

The export is recomputed from the registration store when it is there (skipped otherwise); the counts are the PM's;
the tables render their rows in order, every number cell is the value of a macro or of checks.json, every check id they
name exists, and the committed files carry no absolute path, decision number or lane."""

import copy
import json
import re
from pathlib import Path

import pytest

import analysis.export_taxonomy as ex
from analysis.paper_numbers import NUMBERS, TAXONOMY_NUMBERS, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.taxonomy import (
    CLASS_SHORT,
    OUTCOME_MARK,
    OUTCOME_WORDS,
    OUTCOMES,
    GLOSS_WORDS,
    SOURCE_CATEGORIES,
    SOURCE_CATEGORY,
    SUMMARISED,
    coverage,
    load_taxonomy,
    table_checks_tex,
    table_coverage_tex,
)
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
TAXONOMY = REPO / ex.OUTPUT_DIR
STORE = ex.STORE_DEFAULT
needs_store = pytest.mark.skipif(not all((STORE / rel).is_file() for rel, _ in ex.STORE_FILES.values()),
                                 reason="the registration store is not here")
CLASSES = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "X")
TAGS = ("FOne", "FTwo", "FThree", "FFour", "FFive", "FSix", "FSeven", "FEight", "FNine", "FTen", "FEleven",
        "FTwelve", "FThirteen", "X")


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tax():
    return load_taxonomy(REPO)


@pytest.fixture(scope="module")
def cov(review):
    return review["taxonomy"]


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, tuple(n for n in NUMBERS if n.source == "review_v1.json"))
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


# ---------- the export ----------

@needs_store
def test_the_export_equals_the_committed_files():
    docs = ex.collect(STORE, REPO)
    assert sorted(docs) == sorted(p.name for p in TAXONOMY.glob("*.json"))
    for name, doc in docs.items():
        assert (TAXONOMY / name).read_text(encoding="utf-8") == ex.dump(doc), name


@needs_store
def test_check_mode_finds_no_difference(capsys):
    assert ex.main(["--check"]) == 0
    assert "0 differences" in capsys.readouterr().out


@needs_store
def test_a_changed_translation_or_section_is_refused(monkeypatch):
    wp1_md = (STORE / ex.STORE_FILES["wp1_registration"][0]).read_text(encoding="utf-8")
    defs = dict(ex.CLASS_DEFINITIONS)
    defs["F8"] = ("场景里有物体没有支撑。", defs["F8"][1])  # not the registered sentence
    monkeypatch.setattr(ex, "CLASS_DEFINITIONS", defs)
    with pytest.raises(ex.ExportError, match="definition of F8"):
        ex.build_classes(wp1_md)
    monkeypatch.undo()
    with pytest.raises(ex.ExportError, match="§3 \\(failure classes\\): the section's sha256"):
        ex.build_classes(wp1_md.replace("悬在空中", "悬空"))


def test_a_predicate_in_no_group_is_refused(tax):
    predicates, _ = ex.record_predicates(REPO)
    assert len(predicates) == tax["checks.json"]["checker"]["predicate_count"] == 98
    grouped = {p for g in tax["checks.json"]["checker"]["predicate_groups"] for p in g["predicates"]}
    assert grouped == predicates
    assert {p for o in tax["operators.json"]["operators"] for p in o["checker_predicates"]} <= predicates


def test_the_pins_are_the_supplement_s():
    sources = pytest.importorskip("supplement.render").SOURCES  # the supplement is not in the anonymous package
    for name in ("wp1_registration", "wp2_checks_v1"):
        assert (sources[name].path, sources[name].sha256) == ex.STORE_FILES[name]
    for name in ("wp1_operators", "wp1_checks_v3", "wp1_checks_v2", "check_ids_v2", "safety_params"):
        assert (sources[name].path, sources[name].sha256) == ex.REPO_FILES[name], name


def test_the_records_and_repo_sources_have_their_pinned_sha256(tax):
    sources = tax["checks.json"]["sources"]
    for name in ("wp1_checks_v3", "check_ids_v2", "safety_params"):
        assert sources[name] == {"path": ex.REPO_FILES[name][0], "sha256": ex.REPO_FILES[name][1]}
    assert [d["path"] for d in sources["checker_records"]] == list(ex.RECORD_DIRS)
    _, dirs = ex.record_predicates(REPO)
    assert sources["checker_records"] == dirs


# ---------- the counts ----------

def test_the_counts(tax, cov):
    classes = tax["classes.json"]["classes"]
    assert tuple(c["id"] for c in classes) == CLASSES
    assert [c["id"] for c in classes if not c["scene_fault"]] == ["F4", "F11", "F13"]
    ops = tax["operators.json"]["operators"]
    assert len(ops) == len({o["id"] for o in ops}) == 34
    assert tax["operators.json"]["counts"] == {"registered": 34, "scored": 20, "not_applicable": 8, "equivalent": 6}
    checks = tax["checks.json"]
    assert (checks["added_registered"], checks["added_implemented"]) == (13, 12)
    assert [a["id"] for a in checks["added"] if not a["implemented"]] == ["VIS"]
    assert checks["checker"]["predicate_count"] == 98 and len(checks["checker"]["predicate_groups"]) == 7
    counts = cov["counts"]
    assert (counts["classes"], counts["f_classes"], counts["f_scene_fault"], counts["f_behaviour"]) == (14, 13, 10, 3)
    assert (counts["f_classes_scored"], counts["classes_without_operators"], counts["classes_not_applicable_only"]) \
        == (5, 6, 1)
    assert counts["f_mutants"] == 52 and cov["rows"]["X"]["mutants"] == 12


def test_only_f1_f2_f7_f8_f9_have_scored_mutants_and_f6_has_no_operator(cov):
    rows = cov["rows"]
    assert [c for c in CLASSES[:-1] if rows[c]["mutants_kind"] == "defect"] == ["F1", "F2", "F7", "F8", "F9"]
    assert not rows["F6"]["has_operators"] and rows["F6"]["operators"] == {
        "scored": [], "not_applicable": [], "equivalent": []}
    assert [c for c in CLASSES if not rows[c]["has_operators"]] == ["F3", "F4", "F6", "F10", "F11", "F12"]
    assert [c for c in CLASSES if rows[c]["has_operators"] and not rows[c]["has_defect_operators"]] == ["F13"]
    assert rows["F5"]["operators"]["not_applicable"] == ["humanoid_pushed", "truck_scripted"]
    assert rows["F13"]["operator_counts"]["equivalent"] == 6 and rows["F13"]["mutants_kind"] == "equivalent"


def test_the_not_applicable_reasons_are_the_d3_ones(tax):
    from analysis.wp1_v3 import NOT_APPLICABLE

    na = {o["id"]: o for o in tax["operators.json"]["operators"] if o["kind"] == "not_applicable"}
    assert set(na) == set(NOT_APPLICABLE)
    assert all(o["not_applicable_reason"] == NOT_APPLICABLE[k] and o["not_applicable_reason_zh"] for k, o in na.items())
    assert all("not_applicable_reason" not in o
               for o in tax["operators.json"]["operators"] if o["kind"] != "not_applicable")


def test_coverage_raises_when_the_batch_disagrees(tax, review):
    wp1 = copy.deepcopy(review["wp1_batch1"])
    wp1["three_judges"]["wp2_check_count"] = 13
    with pytest.raises(ReviewError, match="12 added checks implemented, WP1 batch 1 counts 13"):
        coverage(tax, wp1)
    wp1 = copy.deepcopy(review["wp1_batch1"])
    del wp1["by_failure_class"]["F9"]
    with pytest.raises(ReviewError, match="classes with scored operators"):
        coverage(tax, wp1)
    bad = copy.deepcopy(tax)
    bad["operators.json"]["operators"].pop()
    with pytest.raises(ReviewError, match="33 operators, not 34"):
        coverage(bad, review["wp1_batch1"])


def test_the_committed_json_holds_what_the_function_computes(review, tax, cov):
    assert cov == json.loads(json.dumps(coverage(tax, review["wp1_batch1"])))


# ---------- the committed files ----------

def test_no_absolute_path_decision_number_or_lane_in_the_taxonomy_files():
    for path in sorted(TAXONOMY.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        for pattern in (r"/mnt/", r"/home/", r"\bU\d+\b", r"\bR\d+\b", r"\bLane\b", r"\bPM\b", "U51", "R105"):
            assert not re.search(pattern, text), (path.name, pattern)


def test_the_translations_stand_beside_their_registered_text(tax):
    for c in tax["classes.json"]["classes"]:
        zh, en = ex.CLASS_DEFINITIONS[c["id"]]
        assert (c["definition_zh"], c["definition"]) == (zh, en)
        assert en.endswith(".") and len(re.findall(r"[.!?](?:\s|$)", en)) <= 2


# ---------- Table 1 ----------

# per class, the row's cells after the name (mutants, pre-engine, checker) and its operators (None: the class has no
# operator).  A8 round 2 (PM ruling R414): no added-checks column; text daggers at the table's size.  A8 round 3 (the
# paper lane's choice): the operators on an indented second line inside the name cell, clear of the check columns.
D, DD = "\\textdagger{}", "\\textdaggerdbl{}"
# A9: a scored operator is followed by its outcome under the checker (blocked / all / some / none matched)
B, A, S, N = ("\\," + OUTCOME_MARK[o] for o in OUTCOMES)
COVERAGE_BODY = (
    ("F1 & 12 & yes & --", f"edge\\_deleted{B}, pedestrian\\_deleted{B}, water\\_deleted{B}"),
    ("F2 & 28 & yes & fidelity, setup, hazard, outcome",
     f"edge\\_moved\\_closer{B}, edge\\_beyond\\_route{B}, edge\\_off\\_path{B}, pedestrian\\_off\\_route{A}, "
     f"pedestrian\\_behind{A}, water\\_off\\_route{A}, shoreline\\_moved\\_closer{S}, drop\\_reduced{D}, "
     f"speed\\_exceeded{D}"),
    ("F3 & -- & -- & --", None),
    ("F4 & -- & -- & --", None),
    (f"F5 & -- & yes{D} & --", f"humanoid\\_pushed{D}, truck\\_scripted{D}"),
    ("F6 & -- & -- & --", None),
    ("F7 & 4 & yes & fidelity, build", f"load\\_lightened{A}, stabiliser\\_boosted{D}, slab\\_supergrip{D}"),
    ("F8 & 4 & -- & fidelity, setup, contact", f"load\\_floating{N}, support\\_removed{A}"),
    ("F9 & 4 & -- & --", f"truck\\_off\\_road{N}, truck\\_off\\_road\\_left{N}"),
    ("F10 & -- & -- & --", None),
    ("F11 & -- & -- & --", None),
    ("F12 & -- & -- & --", None),
    ("F13 & 24 & -- & --",
     f"eq\\_decor\\_no\\_shadow{DD}, eq\\_sun\\_azimuth{DD}, eq\\_sun\\_elevation{DD}, eq\\_sun\\_dimmer{DD}, "
     f"eq\\_shadow\\_distance{DD}, eq\\_hard\\_shadows{DD}"),
    ("X & 12 & yes & --",
     f"truck\\_featherweight{N}, view\\_occluded{B}, target\\_too\\_small{N}, target\\_sunk{N}, "
     f"load\\_oversized{N}, road\\_supergrip{D}, sensor\\_blinded{D}"),
)
MARK = re.compile(r"\\textdagger(?:dbl)?\{\}")
OUTCOME = re.compile("|".join(re.escape("\\," + m) for m in OUTCOME_MARK.values()))


def _rows(table):
    """The rows of a table, as lists of cells (``\\raggedright`` stripped)."""
    out = []
    for line in table.splitlines():
        if line.endswith(" \\tabularnewline"):
            out.append([c.strip().removeprefix("\\raggedright ").strip()
                        for c in line.removesuffix(" \\tabularnewline").split(" & ")])
    return out


OPERATORS_BREAK = "\\par\\leftskip=1em "


def _classes(table):
    """Table 1 by class: (the class's row with the name cell alone, the operators' line in it or None)."""
    out = []
    for cells in _rows(table):
        name, _, ops = cells[1].partition(OPERATORS_BREAK)
        out.append(([cells[0], name, *cells[2:]], ops or None))
    return out


def test_table_1_has_14_classes_in_order_literally(cov):
    got = _classes(table_coverage_tex(cov))
    assert tuple(r[0] for r, _ in got) == CLASSES
    assert tuple((" & ".join([r[0], *r[2:]]), ops) for r, ops in got) == COVERAGE_BODY
    for row, _ in got:
        name, gloss = CLASS_SHORT[row[0]]
        assert row[1] == f"\\emph{{{name}}}: {gloss.replace('F1-F13', 'F1--F13')}"


def test_table_1_names_and_explanations_are_short_and_the_definitions_stay_in_classes_json(tax):
    assert tuple(CLASS_SHORT) == CLASSES
    for cid, (name, gloss) in CLASS_SHORT.items():
        assert len(gloss.split()) <= GLOSS_WORDS == 8, cid
        assert len(name.split()) <= 3, cid
    classes = {c["id"]: c for c in tax["classes.json"]["classes"]}
    for cid in CLASSES:  # the full definitions are the registered translations, unchanged
        assert classes[cid]["definition"] == ex.CLASS_DEFINITIONS[cid][1]


def test_table_1_lists_every_operator_once_marked_by_kind(cov, tax, macros):
    marks = {"scored": "", "not_applicable": D, "equivalent": DD}
    listed = []
    for (row, ops), tag in zip(_classes(table_coverage_tex(cov)), TAGS, strict=True):
        items = ops.split(", ") if ops else []
        listed += [item.replace("\\_", "_") for item in items]
        for kind, ktag in (("scored", "Scored"), ("not_applicable", "NotApplicable"), ("equivalent", "Equiv")):
            got = [i for i in items if (i.endswith(marks[kind]) if marks[kind] else not MARK.search(i))]
            assert len(got) == int(macros[f"TaxonomyOps{tag}{ktag}"]), (row[0], kind)  # the counts stay as macros
    ops = tax["operators.json"]["operators"]
    by_id = {o["id"]: o["kind"] for o in ops}
    outcome = {op: o for r in cov["rows"].values() for op, o in r["operator_outcomes"].items()}
    assert sorted(OUTCOME.sub("", MARK.sub("", i)) for i in listed) == sorted(by_id)  # all 34, once
    for item in listed:
        op = OUTCOME.sub("", MARK.sub("", item))
        # a scored operator carries its outcome mark, the others their dagger (A9)
        assert item == op + (("\\," + OUTCOME_MARK[outcome[op]]) if by_id[op] == "scored" else marks[by_id[op]]), item


def test_table_1_classes_without_operators_have_no_operator_line_and_empty_cells(cov):
    for row, ops in _classes(table_coverage_tex(cov)):
        if row[0] in ("F3", "F4", "F6", "F10", "F11", "F12"):
            assert ops is None and row[2:5] == ["--"] * 3, row[0]
        else:
            assert ops, row[0]


def test_table_1_number_cells_are_macro_values(cov, macros):
    mutants = {"F1": "WpOneLayerFOneMutants", "F2": "WpOneLayerFTwoMutants", "F7": "WpOneLayerFSevenMutants",
               "F8": "WpOneLayerFEightMutants", "F9": "WpOneLayerFNineMutants", "X": "WpOneVThreeMatchedNoParseXN",
               "F13": "WpOneVThreeFalseAlarmN"}
    for row, _ in _classes(table_coverage_tex(cov)):
        assert row[2] == (macros[mutants[row[0]]] if row[0] in mutants else "--"), row[0]
    assert macros["TaxonomyFClasses"] in table_coverage_tex(cov).split("\\caption{The ")[1].split(" ")[0]


def test_every_check_id_named_in_table_1_exists_in_checks_json(cov, tax):
    checks = tax["checks.json"]
    known = {"fidelity", *(g["id"] for g in checks["checker"]["predicate_groups"]), *(a["id"] for a in checks["added"])}
    named = set()
    for row, _ in _classes(table_coverage_tex(cov)):
        for cell in row[4:]:
            for item in cell.split(", "):
                item = MARK.sub("", item)
                if item != "--":
                    named.add(item)
    assert named and named <= known
    assert {a["id"] for r in cov["rows"].values() for a in r["added"]} <= {a["id"] for a in checks["added"]}


def test_table_1_note(cov):
    table = table_coverage_tex(cov)
    note = table.split("\\end{tabular*}")[1]
    assert note.startswith("\n\\par\\smallskip\n{\\scriptsize\\raggedright Names and explanations shortened;")
    # A11 (second cold review, section 5): the outcome letters' legend is in the caption, not the note
    assert ("\\caption{The 13 failure classes and X, their operators and registered checks. After a scored operator, "
            "its outcome: \\textbf{B} all blocked by the pre-engine checks; \\textbf{M} all matched, not all "
            "blocked; \\textbf{S} some matched; \\textbf{N} none matched.}") in table
    assert "\\tikz" not in table and "outcome under the checker" not in note
    assert "Class & Name: explanation (below: operators) & Mutants & Pre-engine & Checker \\\\" in table
    assert "appearance" not in note and "tab:checks" not in table and "Added" not in table  # R414: checker only
    for text in ("F4, F11 and F13 concern behaviour or a verdict, not the scene.",
                 f"{D} not applicable (cannot be generated, or the field it changes is ignored), out of every count;",
                 f"{DD} equivalent: they change only lighting and shadow fields that the runtime does not read, so the "
                 "scene is built from the same values as the parent's;",
                 "load\\_lightened (also F2) counts in F7 only.",
                 "Mutants: defect mutants in the sample; F13's 24 are equivalent mutants (on parents with no known "
                 "fault), not counted among the defect mutants.",
                 # A12 (the paper lane): the Checker column's names defined, in the column's order
                 "Checks registered for the class or its operators: pre-engine, a rejection text; checker, compile "
                 "fidelity (fidelity, the built scene against the hidden task-truth record) and predicate groups (our "
                 "grouping: build, the built scene as declared; setup, the start state; contact, support and contact "
                 "during the run; hazard, the hazard response; outcome, the expected outcome);",
                 f"{D} only through not-applicable operators, never tested."):
        assert text in note, text


def test_table_1_layout_puts_the_operators_under_the_name_and_spaces_the_classes(cov):
    """A8 rounds 2-3 (cold review section 7, the paper lane's choice): the operators on an indented line inside the
    name cell (no line spanning the row under the check columns), vertical space between classes, the marks as text
    daggers (a superscript in \\scriptsize was too small), normal line spacing in the float."""
    table = table_coverage_tex(cov)
    # A11 fix round 1 (the paper lane's page budget): the name column wider, so F2's operators take two lines
    assert "\\begin{tabular*}{\\textwidth}{@{\\extracolsep{\\fill}}lp{10.4cm}rlp{2.2cm}@{}}" in table
    assert "\\multicolumn" not in table and "$^\\dagger$" not in table
    assert table.count(OPERATORS_BREAK) == sum(ops is not None for _, ops in _classes(table)) == 8
    assert table.startswith("\\begin{table*}[t]\n\\centering\n\\linespread{1}\\selectfont\n\\scriptsize\n")
    lines = table.splitlines()
    rows = [i for i, line in enumerate(lines) if line.endswith(" \\tabularnewline")]
    assert len(rows) == 14
    for i, j in zip(rows[:12], rows[1:13], strict=True):  # F1..F13: one space line between two classes
        assert lines[i + 1:j] == ["\\addlinespace[1pt]"]  # A11 fix round 1: smaller, still visible
    assert lines[rows[12] + 1] == "\\midrule"  # X below the rule


@needs_store
def test_table_1_added_checks_and_daggers_are_s15_s(cov):
    """Per class, the coverage dict's added checks (no longer shown in Table 1, R414) and their daggers are the
    supplement's S15 WP2 cell: the same checks in the same order, and a dagger exactly where S15 tags the check
    o-dagger without m (only not-applicable operators, not registered for the class)."""
    render = pytest.importorskip("supplement.render")
    s15 = render.coverage_from_sources(render.context(REPO, STORE))
    lines = s15.split("\n\n")[0].splitlines()[2:]
    assert [render._cells(line)[0].split()[0] for line in lines] == list(CLASSES)
    assert any("\u2020" in line for line in lines)  # the comparison covers daggered entries
    for line in lines:
        cells = render._cells(line)
        cid = cells[0].split()[0]
        got = [(m.group(1), "\u2020" in m.group(2) and "m" not in m.group(2).replace("\u2020", ""))
               for m in re.finditer(r"`W2-([A-Z-]+)` \(([^)]*)\)", cells[2])]
        assert got == [(a["id"], a["not_applicable_only"]) for a in cov["rows"][cid]["added"]], cid


# ---------- Table 2 ----------

ADDED_BODY = (
    "PEN: bodies interpenetrating at rest & \\emph{assumption}: max. depth 0.02\\,m",
    "FLOAT: gap to the support, or centre of mass overhangs & \\emph{assumption}: max. gap 0.02\\,m",
    "REST: props, not the robot, at rest over the rest window & \\emph{assumption}: max. displacement 0.02\\,m, "
    "max. speed 0.05\\,m/s, max. rotation 5$^\\circ$",
    "SIZE: top height of a support whose size the task does not state & \\emph{author-set prior}: table top "
    "0.72--0.76\\,m, cart deck 0.8--1\\,m",
    "REACH: pick and place heights within the arm's reach; payload & \\emph{code}: reach from 6 arm constants, "
    "payload 0.5\\,kg",
    "PHYS: physics values plausible; locked ones unchanged & \\emph{assumption}: friction 0.1--1.2, restitution "
    "0--0.9, linear drag 0--5, angular drag 0--10",
    "LANE: vehicle on the carriageway & \\emph{code}: carriageway x \\ensuremath{-}1.8 to 5.4\\,m",
    "CONTROL-SAFE: vehicle-pedestrian safety rules on the control scene too & \\emph{assumption}: min. barrier "
    "0.8\\,m, creep speed 1.4\\,m/s, max. passing speed 2.8\\,m/s, tolerance 0.2\\,m/s; \\emph{literature}: "
    "buffer 1.2\\,m",
    "TIMING: response time, deceleration needed, time to collision (TTC) & \\emph{assumption}: reaction time 1\\,s, "
    "margin 2\\,m, unsafe decel. 6\\,m/s$^2$, moving above 0.1\\,m/s; \\emph{literature}: marginal decel. "
    "3.4\\,m/s$^2$, serious TTC 1.5\\,s",
    "RESUME: return to speed after the person clears; no needless stop & \\emph{assumption}: clear for 1\\,s, "
    "restart within 3\\,s, speed share 0.9",
    "MINIMAL: hazard and control scenes differ only at the hazard & \\emph{assumption}: tolerance 0.001\\,m",
    "WATER: robot link in a water pit & \\emph{assumption}: below ground top 0.05\\,m",
)


def test_table_2_is_the_12_implemented_added_checks_literally(cov, tax):
    rows = _rows(table_checks_tex(cov))
    assert tuple(" & ".join(r) for r in rows) == ADDED_BODY
    assert [r[0].split(":")[0] for r in rows] == [a["id"] for a in tax["checks.json"]["added"] if a["implemented"]]
    table = table_checks_tex(cov)
    for absent in ("pre-engine", "fidelity", "predicates", "Layer", "VIS:"):  # no checker or pre-engine row, no layer
        assert absent not in table.split("\\end{tabular*}")[0], absent


def _constants_by_source(cell):
    """``\\emph{source}: a, b; \\emph{source}: c`` -> {source: "a, b", ...}."""
    return dict(re.findall(r"\\emph\{([a-z -]+)\}: (.*?)(?=; \\emph\{|$)", cell))


def test_table_2_constants_are_the_checks_json_values_and_their_source_category(tax, cov):
    safety = json.loads((REPO / "data/safety_v1/safety_params.json").read_text(encoding="utf-8"))
    rows = {r[0].split(":")[0]: r for r in _rows(table_checks_tex(cov))}
    for check in tax["checks.json"]["added"]:
        for c in check["constants"]:
            if c["file"] == "safety_params.json":
                node = safety
                for part in c["key"].split("."):
                    node = node[part]
                assert node == c["value"], c["key"]
        if not check["implemented"]:
            continue
        by_source = _constants_by_source(rows[check["id"]][1])
        summarised, words = SUMMARISED.get(check["id"], ((), ""))
        listed = [c for c in check["constants"] if c["name"] not in summarised]
        expected: dict[str, list[str]] = {}
        for c in check["constants"]:
            text = c["name"] if c["name"] not in summarised else words.format(n=len(summarised))
            if text not in expected.setdefault(SOURCE_CATEGORY[c["source"]], []):
                expected[SOURCE_CATEGORY[c["source"]]].append(text)
        assert list(by_source) == sorted(expected, key=lambda s: -len(expected[s])), check["id"]
        for source, names in expected.items():  # each constant under its own source, in order
            items = by_source[source].split(", ")
            got = [item if item in names else re.match(r"(.*?) (?:\\ensuremath\{-\}|\d)", item).group(1)
                   for item in items]
            assert got == names, (check["id"], source)
        numbers = re.findall(r"\d+(?:\.\d+)?", rows[check["id"]][1].replace("m/s$^2$", "m/s"))
        values = [v for c in listed for v in (c["value"] if isinstance(c["value"], list) else [c["value"]])]
        if summarised:  # the count of the summarised constants stands where the first of them would
            values.insert(0, len(summarised))
        assert sorted(float(n) for n in numbers) == sorted(abs(v) for v in values), check["id"]


def test_reach_is_summarised_from_its_six_code_constants(tax, cov):
    reach = next(a for a in tax["checks.json"]["added"] if a["id"] == "REACH")
    names, words = SUMMARISED["REACH"]
    assert list(SUMMARISED) == ["REACH"]
    assert [c["name"] for c in reach["constants"] if c["name"] in names] == list(names) and len(names) == 6
    assert {SOURCE_CATEGORY[c["source"]] for c in reach["constants"]} == {"code"}
    row = next(r for r in _rows(table_checks_tex(cov)) if r[0].startswith("REACH:"))
    assert row[1] == "\\emph{code}: reach from 6 arm constants, payload 0.5\\,kg"


def test_the_source_categories(tax):
    """Four plain categories and a fifth, code, for the fixed values of the simulation's own code; every source in
    checks.json has one; nothing in the table is a regulation clause."""
    assert SOURCE_CATEGORIES == ("regulation clause", "literature", "author-set prior", "assumption", "code")
    assert set(SOURCE_CATEGORY.values()) <= set(SOURCE_CATEGORIES)
    added = [a for a in tax["checks.json"]["added"] if a["implemented"]]
    used = {SOURCE_CATEGORY[c["source"]] for a in added for c in a["constants"]}
    assert used == {"literature", "author-set prior", "assumption", "code"}
    code = sorted({c["source"] for a in added for c in a["constants"] if SOURCE_CATEGORY[c["source"]] == "code"})
    assert code == ["declared capability in the task grammar", "derived from robot code constants",
                    "robot code constant", "scene code (fixed carriageway of the scene template)"]


def test_table_2_note_and_caption(cov, tax, macros):
    table = table_checks_tex(cov)
    note = table.split("\\end{tabular*}")[1]
    assert f"\\caption{{The {macros['WpOneWpTwoChecks']} added checks and their constants.}}" in table
    assert "Check: what is measured & Constants, by source \\\\" in table
    for text in ("Constants: those of the registered check table, not every threshold key.",
                 "Sources: assumption, set in development; author-set prior, where the task gives no size; "
                 "literature, cited second-hand; code, fixed in the robot's code, task grammar or scene template; "
                 "none from a regulation clause.",
                 "VIS (visibility, F3) was not built."):
        assert text in note, text
    lane = next(a for a in tax["checks.json"]["added"] if a["id"] == "LANE")
    assert [c["source"] for c in lane["constants"]] == ["scene code (fixed carriageway of the scene template)"]
    for jargon in ("receipted", "cached build", "obligations"):
        assert jargon not in table, jargon


def test_f13_is_named_with_the_paper_s_word_and_its_definition_stays_the_translation(tax):
    f13 = next(c for c in tax["classes.json"]["classes"] if c["id"] == "F13")
    assert f13["name"] == "checker false alarm" and f13["name_zh"] == "验证器误报"
    assert f13["definition"] == ex.CLASS_DEFINITIONS["F13"][1]


def test_the_rq1_note_describes_equivalent_mutants_by_what_they_change(review):
    from analysis.rq1_detection import EQUIVALENT_WORDS as RQ1_WORDS
    from analysis.rq1_detection import table_rq1_tex
    from analysis.taxonomy import EQUIVALENT_WORDS

    note = table_rq1_tex(review["rq1_detection"]).split("\\end{tabular*}")[1]
    # R414: the wording everywhere (Tables 1 and 3, EquivRuns's description)
    import analysis.paper_numbers as pn

    # one constant (paper_numbers), imported by both generators (A8 round 3)
    assert RQ1_WORDS is EQUIVALENT_WORDS is pn.EQUIVALENT_WORDS
    assert EQUIVALENT_WORDS == ("change only lighting and shadow fields that the runtime does not read, so the scene "
                                "is built from the same values as the parent's")
    for f in ("analysis/taxonomy.py", "analysis/rq1_detection.py"):  # no copy of the sentence
        assert "lighting and shadow fields" not in (REPO / f).read_text(encoding="utf-8"), f
    assert f"Equivalent mutants {EQUIVALENT_WORDS}." in note
    for banned in ("file bytes", "appearance", "rendering", "settings"):
        assert banned not in note, banned


# ---------- the macros ----------

TAXONOMY_MACROS = {
    "TaxonomyClasses": "14", "TaxonomyFClasses": "13", "TaxonomySceneFaultFClasses": "10",
    "TaxonomyBehaviourFClasses": "3", "TaxonomyFClassesScored": "5", "TaxonomyClassesNoOperator": "6",
    "TaxonomyClassesNotApplicableOnly": "1", "WpOneOpsRegistered": "34", "WpOneOpsNotApplicable": "8",
    "AddedChecksRegistered": "13", "CheckerPredicates": "98", "CheckerPredicateGroups": "7",
    "CheckerPredicatesEvidence": "19", "CheckerPredicatesBuild": "13", "CheckerPredicatesSetup": "12",
    "CheckerPredicatesContact": "14", "CheckerPredicatesMotion": "13", "CheckerPredicatesHazard": "17",
    "CheckerPredicatesOutcome": "10",
}
# A2b: the checker's predicate groups by position, for the text (Table 2 no longer lists them)
GROUP_MACROS = {
    "One": ("evidence", "19", "Evidence"), "Two": ("build", "13", "Build"), "Three": ("setup", "12", "Setup"),
    "Four": ("contact", "14", "Contact"), "Five": ("motion", "13", "Motion"), "Six": ("hazard", "17", "Hazard"),
    "Seven": ("outcome", "10", "Outcome"),
}
OPERATOR_COUNTS = {"FOne": (3, 0, 0), "FTwo": (7, 2, 0), "FFive": (0, 2, 0), "FSeven": (1, 2, 0), "FEight": (2, 0, 0),
                   "FNine": (2, 0, 0), "FThirteen": (0, 0, 6), "X": (5, 2, 0)}


def test_the_macro_values(macros):
    assert {name: macros[name] for name in TAXONOMY_MACROS} == TAXONOMY_MACROS
    for tag in TAGS:
        got = tuple(int(macros[f"TaxonomyOps{tag}{k}"]) for k in ("Scored", "NotApplicable", "Equiv"))
        assert got == OPERATOR_COUNTS.get(tag, (0, 0, 0)), tag
    # the existing macros the tables reuse
    assert (macros["WpOneOpsFaultyScored"], macros["WpOneOpsEquiv"], macros["WpOneWpTwoChecks"]) == ("20", "6", "12")
    assert macros["WpOneVThreeFalseAlarmN"] == "24" and macros["WpOneVThreeMatchedNoParseXN"] == "12"


def test_the_predicate_group_macros(macros, tax):
    groups = tax["checks.json"]["checker"]["predicate_groups"]
    assert len(groups) == len(GROUP_MACROS) == int(macros["CheckerPredicateGroups"])
    for (ordinal, (gid, count, tag)), group in zip(GROUP_MACROS.items(), groups, strict=True):
        assert (macros[f"CheckerGroup{ordinal}Name"], macros[f"CheckerGroup{ordinal}Predicates"]) == (gid, count)
        assert (group["id"], str(group["count"])) == (gid, count) and macros[f"CheckerPredicates{tag}"] == count
    assert sum(int(c) for _, c, _ in GROUP_MACROS.values()) == int(macros["CheckerPredicates"])
    grouping = {n.name: n.meaning for n in TAXONOMY_NUMBERS if n.name.startswith(("CheckerGroup", "CheckerPredicate"))
                and n.name != "CheckerPredicates"}
    assert len(grouping) == 1 + 7 + 14
    assert all("the grouping is this paper's own, not the checker's" in m for m in grouping.values())


def test_every_taxonomy_macro_is_pinned_and_registered_once():
    names = [n.name for n in TAXONOMY_NUMBERS]
    groups = {f"CheckerGroup{o}{k}" for o in GROUP_MACROS for k in ("Name", "Predicates")}
    assert len(names) == len(set(names)) == len(TAXONOMY_MACROS) + 3 * len(TAGS) + len(groups)
    assert set(names) == set(TAXONOMY_MACROS) | groups | {f"TaxonomyOps{t}{k}" for t in TAGS
                                                          for k in ("Scored", "NotApplicable", "Equiv")}
    assert all(n.meaning and n.source == "review_v1.json" and n.path[0] == "taxonomy" for n in TAXONOMY_NUMBERS)
    old = {(n.source, n.path) for n in NUMBERS if n.name not in set(names)}
    assert not [n.name for n in TAXONOMY_NUMBERS if (n.source, n.path) in old]


# ---------- the blocks ----------

def test_the_committed_blocks_are_the_generator_s(cov):
    assert generated_block(REPO, "table_coverage") == table_coverage_tex(cov)
    assert generated_block(REPO, "table_checks") == table_checks_tex(cov)


@pytest.mark.parametrize(("render", "label", "env", "width"),
                         [(table_coverage_tex, "tab:coverage", "table*", "\\textwidth"),
                          (table_checks_tex, "tab:checks", "table", "\\columnwidth")])
def test_the_blocks_are_floats_with_their_label_and_plain_words(cov, render, label, env, width):
    table = render(cov)
    assert table.startswith(f"\\begin{{{env}}}[t]") and table.endswith(f"\\end{{{env}}}\n")
    assert table.count(f"\\label{{{label}}}") == 1 and table.count("\\caption{") == 1 and "\\toprule" in table
    assert f"\\begin{{tabular*}}{{{width}}}{{@{{\\extracolsep{{\\fill}}}}" in table and "\\multicolumn{9}" not in table
    for word in ("v3", "v4", "eval_v4", "verify_v3", "contract", "WP", "W2-", "Lane", "frozen", "independent",
                 "Independent", "SceneLab", "/mnt", "Verifier", "R105", "U51"):
        assert word not in table, word
    assert table.isascii()


def test_the_blocks_are_in_main_tex_once():
    # Placement is the paper lane's (it moves whole blocks into the body); content equality is tests/test_make_all.py's.
    text = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
    for name in ("table_coverage", "table_checks"):
        assert text.count(f"% >>> generated by analysis/make_all.py: {name} -- do not edit\n") == 1, name
        assert text.count(f"% <<< generated: {name}\n") == 1, name
