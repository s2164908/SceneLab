"""A2 (rewrite v5), compacted in A2b: the paper's Table 1 (failure classes, their operators and the checks registered
for them, block ``table_coverage``) and Table 2 (the implemented added checks and their constants, block
``table_checks``) from the committed taxonomy (``data/v4/taxonomy/*.json``, ``analysis/export_taxonomy.py``) and the
mutant counts of WP1 batch 1 (``review_v1.json`` ``wp1_batch1``).

``coverage(root, wp1)`` is the dict ``make_all`` stores as ``review_v1.json`` key ``taxonomy``; the two ``*_tex``
functions render the blocks from that stored dict, so the tables and the macros read the same values.  Per class:

* operators by kind (scored, not applicable, equivalent; the 6 equivalent operators have no class and test F13);
  Table 1 lists them by registered id on an indented line inside the class's name cell (A8 round 3);
* mutants: the defect mutants of the class in the sample (``by_failure_class``); F13: the equivalent mutants on parents
  with no known error (``counts.c_clean``);
* covered by: the pre-engine checks (an operator of the class has a registered rejection text), the checker (the
  groups of the predicates and compile fidelity registered for its operators) and the added checks (registered for
  the class, WP2-checks-v1 §2, or for one of its operators).  An entry that only operators not applicable give is
  marked (``not_applicable_only``): no mutant ever tested it.  Since A8 round 2 (PM ruling R414: the paper evaluates
  the checker only) Table 1 shows the pre-engine checks and the checker; the added checks stay in the dict (and in
  Table 2's block, which is no longer in the paper).

Table 2 is one column wide: per implemented added check, what it measures and its constants grouped by source (one of
regulation clause, literature, author-set prior, assumption, and code for fixed values of the simulation's code).  The
checker's predicates and the pre-engine checks are not in it; their counts and the predicate groups are macros for the
text (``analysis.paper_numbers`` ``CheckerPredicates*``, ``CheckerGroup*``).

The counts are checked against the WP1 batch 1 summary; a mismatch raises ``ReviewError`` (``make_all`` reports it).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from analysis.paper_numbers import EQUIVALENT_WORDS, format_value
from analysis.registration_text import class_added_checks
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD

TAXONOMY_DIR: Final = "data/v4/taxonomy"
FILES: Final = ("classes.json", "operators.json", "checks.json")
KINDS: Final = ("scored", "not_applicable", "equivalent")
CLASS_COUNT: Final = 14
OPERATOR_COUNT: Final = 34
X: Final = "X"
DAGGER: Final = "\\textdagger{}"
UNITS: Final = {"": "", "m": "\\,m", "m/s": "\\,m/s", "m/s2": "\\,m/s$^2$", "s": "\\,s", "kg": "\\,kg",
                "deg": "$^\\circ$"}
LAYER_ORDER: Final = ("pre-engine", "evidence", "scene", "execution", "safety")


def load_taxonomy(root: Path) -> dict[str, Any]:
    return {name: json.loads((root / TAXONOMY_DIR / name).read_text(encoding="utf-8")) for name in FILES}


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"taxonomy: {message}")


# A9 (cold review M3): each scored operator's outcome under the checker, from its mutant-level tally (verify_v3, the
# primary reading matched.no_parse): every mutant blocked before the engine (each blocked one is matched: the rejection
# names the seeded fault), every mutant matched with at least one executed, some matched, none matched.
OUTCOMES: Final = ("blocked", "all", "some", "none")


def operator_outcome(op: str, tally: Mapping) -> str:
    """The outcome of a scored operator under the checker (``OUTCOMES``) from its ``tally.mutant``."""
    n, blocked, matched = tally["n"], tally["a"], tally["matched"]["no_parse"]["k"]
    _need(n > 0 and tally["no_verdict"] == 0 and tally["a_matched"] == blocked,
          f"{op}: {n} mutants, {tally['no_verdict']} without a verdict, {tally['a_matched']} of {blocked} blocked "
          "matched; the outcome marks need every mutant judged and every blocked one matched")
    if blocked == n:
        return "blocked"
    return "all" if matched == n else "some" if matched else "none"


def coverage(taxonomy: Mapping[str, Mapping], wp1: Mapping) -> dict[str, Any]:
    """The dict of Tables 1 and 2 (``review_v1.json`` ``taxonomy``)."""
    try:
        classes = taxonomy["classes.json"]["classes"]
        operators = taxonomy["operators.json"]["operators"]
        checks = taxonomy["checks.json"]
        by_class = wp1["by_failure_class"]
        counts = wp1["counts"]
        groups = checks["checker"]["predicate_groups"]
        added = checks["added"]
    except (KeyError, TypeError) as exc:
        raise ReviewError(f"taxonomy: malformed input ({exc!r})") from None
    order = [c["id"] for c in classes]
    _need(len(order) == CLASS_COUNT and order[-1] == X, f"{len(order)} classes {order}, not F1-F13 and X")
    _need(len(operators) == OPERATOR_COUNT, f"{len(operators)} operators, not {OPERATOR_COUNT}")
    group_of = {p: g["id"] for g in groups for p in g["predicates"]}
    false_alarm = checks["false_alarm_class"]
    ops_of: dict[str, list[Mapping]] = {cid: [] for cid in order}
    for op in operators:
        ops_of[false_alarm if op["kind"] == "equivalent" else op["class"]].append(op)

    # the WP1 batch 1 summary: the scored operators and classes, the not-applicable ones, the mutants
    scored_ids = {op["id"] for op in operators if op["kind"] == "scored"}
    na_ids = {op["id"] for op in operators if op["kind"] == "not_applicable"}
    eq_ids = {op["id"] for op in operators if op["kind"] == "equivalent"}
    _need(set(wp1["by_operator"]) == scored_ids | eq_ids,
          "the scored and equivalent operators are not the ones WP1 batch 1 counts (by_operator)")
    _need({o["operator_id"] for o in wp1["d3"]["operators"]} == na_ids,
          "the not-applicable operators are not WP1 batch 1's (d3)")
    scored_classes = [cid for cid in order if any(op["kind"] == "scored" for op in ops_of[cid]) and cid != false_alarm]
    _need(sorted(by_class) == sorted(scored_classes),
          f"the classes with scored operators {scored_classes} are not WP1 batch 1's {sorted(by_class)}")
    f_mutants = sum(by_class[c]["mutant"]["n"] for c in scored_classes if c != X)
    _need(f_mutants == wp1["w"]["f1_f13"]["mutant"]["n"], f"the F classes' mutants add up to {f_mutants}, not "
          f"{wp1['w']['f1_f13']['mutant']['n']}")
    _need(by_class[X]["mutant"]["n"] == wp1["w"]["x"]["mutant"]["n"], "the X mutants differ from the X total")
    _need(checks["added_implemented"] == wp1["three_judges"]["wp2_check_count"],
          f"{checks['added_implemented']} added checks implemented, WP1 batch 1 counts "
          f"{wp1['three_judges']['wp2_check_count']}")

    by_id = {a["id"]: a for a in added}
    cells = {a["id"]: a["classes"] for a in added}
    operator_checks = {op["id"]: op["added_checks"] for op in operators}
    rows = []
    for c in classes:
        cid = c["id"]
        ops = ops_of[cid]
        live = [op for op in ops if op["kind"] != "not_applicable"]

        def marks(field_of: Any, ops: Sequence[Mapping] = ops, live: Sequence[Mapping] = live) -> dict[str, bool]:
            """entry -> True if only not-applicable operators give it."""
            every = [e for op in ops for e in field_of(op)]
            tested = {e for op in live for e in field_of(op)}
            return {e: e not in tested for e in dict.fromkeys(every)}

        pre = marks(lambda op: ["pre-engine"] if op["pre_engine"] else [])
        checker_marks = marks(lambda op: (["fidelity"] if op["fidelity_elements"] else [])
                              + [group_of[p] for p in op["checker_predicates"]])
        checker_order = ["fidelity", *(g["id"] for g in groups)]
        # the added checks: registered for the class or listed for its operators (the derivation S15 uses too)
        added_rows = [{"id": e.check, "registered": e.registered, "implemented": by_id[e.check]["implemented"],
                       "qualifier": by_id[e.check]["qualifier"], "not_applicable_only": e.not_applicable_only}
                      for e in class_added_checks(cid, cells, operator_checks, [op["id"] for op in ops], na_ids)]
        n_kind = {kind: sum(op["kind"] == kind for op in ops) for kind in KINDS}
        outcomes = {op["id"]: operator_outcome(op["id"], wp1["by_operator"][op["id"]]["tally"]["mutant"])
                    for op in ops if op["kind"] == "scored"}
        if cid in by_class:
            mutants, mutants_kind = by_class[cid]["mutant"]["n"], "defect"
        elif cid == false_alarm:
            mutants, mutants_kind = counts["c_clean"], "equivalent"
        else:
            mutants, mutants_kind = None, None
        rows.append({
            "id": cid, "name": c["name"], "definition": c["definition"], "scene_fault": c["scene_fault"],
            "operators": {kind: [op["id"] for op in ops if op["kind"] == kind] for kind in KINDS},
            "operator_counts": n_kind,
            "operator_outcomes": outcomes,
            "has_operators": bool(ops),
            "has_defect_operators": bool(n_kind["scored"] or n_kind["not_applicable"]),
            "secondary_classes": [{"operator": op["id"], "class": op["secondary_class"]} for op in ops
                                  if op.get("secondary_class")],
            "mutants": mutants, "mutants_kind": mutants_kind,
            "pre_engine": None if not pre else {"not_applicable_only": pre["pre-engine"]},
            "checker": [{"id": g, "not_applicable_only": checker_marks[g]}
                        for g in checker_order if g in checker_marks],
            "added": added_rows,
        })
    kinds = Counter(op["kind"] for op in operators)
    f_rows = [r for r in rows if r["id"] != X]
    return {
        "row_order": order,
        "rows": {r["id"]: r for r in rows},
        "counts": {
            "classes": len(rows),
            "f_classes": len(f_rows),
            "f_scene_fault": sum(r["scene_fault"] for r in f_rows),
            "f_behaviour": sum(not r["scene_fault"] for r in f_rows),
            "f_classes_scored": sum(c != X for c in scored_classes),
            "classes_without_operators": sum(not r["has_operators"] for r in rows),
            "classes_not_applicable_only": sum(r["has_defect_operators"] and not r["operator_counts"]["scored"]
                                               for r in rows),
            "operators": {"registered": len(operators), **{k: kinds[k] for k in KINDS}},
            "added_registered": checks["added_registered"],
            "added_implemented": checks["added_implemented"],
            "checker_predicates": checks["checker"]["predicate_count"],
            "checker_groups": len(groups),
            "group_predicates": {g["id"]: g["count"] for g in groups},
            "f_mutants": f_mutants,
            "operator_outcomes": {
                part: {o: sum(v == o for r in rows if (r["id"] == X) == (part == "x")
                              for v in r["operator_outcomes"].values()) for o in OUTCOMES}
                for part in ("f", "x")},
        },
        "mutants_only_classes": list(checks["mutants_only_classes"]),
        "checks": {"pre_engine": checks["pre_engine"], "checker": checks["checker"], "added": added},
    }


# ---------------------------------------------------------------------------------------------------------------------
# LaTeX


def _tex(text: str) -> str:
    """Plain text for LaTeX: the class ranges with an en dash, the quote marks typeset, nothing else special."""
    for ch in "\\{}$&#^_%~":
        if ch in text:
            raise ReviewError(f"taxonomy table: {text!r} has the character {ch!r}")
    out = text.replace("F1-F13", "F1--F13").replace("F1\u2013F13", "F1--F13").replace(" - ", " -- ")
    if not out.isascii():
        raise ReviewError(f"taxonomy table: {text!r} is not ASCII")
    while '"' in out:
        out = out.replace('"', "``", 1).replace('"', "''", 1)
    return out


def _int(value: int) -> str:
    return format_value(value, "int")


def _number(value: float) -> str:
    places = max(0, -Decimal(str(value)).normalize().as_tuple().exponent)
    return format_value(value, "dec", places)


def constant_tex(constant: Mapping) -> str:
    """``name value unit``; a range as ``low--high``."""
    value = constant["value"]
    if isinstance(value, list):  # a range; "to" when a bound is negative (a minus beside the dash would misread)
        text = (" to " if any(v < 0 for v in value) else "--").join(_number(v) for v in value)
    else:
        text = _number(value)
    return f"{_tex(constant['name'])} {text}{UNITS[constant['unit']]}"


# The source of a constant as one of the table's plain categories: regulation clause, literature, author-set prior,
# assumption, and a fifth, code, for the values that are none of these: fixed values of the simulation's own code (the
# robot's dimensions and derived reach, its declared payload in the task grammar, the scene template's carriageway).
# checks.json keeps the longer source; the note defines the categories.
SOURCE_CATEGORIES: Final = ("regulation clause", "literature", "author-set prior", "assumption", "code")
SOURCE_CATEGORY: Final = {
    "assumption (set during development)": "assumption",
    "author-set prior": "author-set prior",
    "robot code constant": "code",
    "derived from robot code constants": "code",
    "declared capability in the task grammar": "code",
    "scene code (fixed carriageway of the scene template)": "code",
    "safety-parameter file (assumption)": "assumption",
    "safety-parameter file (literature, secondary)": "literature",
    "safety-parameter file (standard clause)": "regulation clause",
}


def source_category(constant: Mapping) -> str:
    if constant["source"] not in SOURCE_CATEGORY:
        raise ReviewError(f"taxonomy table: no category for the source {constant['source']!r}")
    return SOURCE_CATEGORY[constant["source"]]


# Constants a row summarises instead of listing (to keep the one-column table short): check -> (the constants' names,
# the words for them, with {n} for their number).  They share one source; checks.json lists every value.
SUMMARISED: Final = {
    "REACH": (("base height", "carry reach", "arm length", "wrist", "tool", "approach"),
              "reach from {n} arm constants"),
}


def constants_by_source_tex(check: Mapping) -> str:
    """A check's constants grouped by their source category, the most common category first: ``\\emph{assumption}:
    a, b; \\emph{literature}: c``; the constants in ``SUMMARISED`` as one entry where the first of them stands."""
    names, words = SUMMARISED.get(check["id"], ((), ""))
    summarised = [c for c in check["constants"] if c["name"] in names]
    if [c["name"] for c in summarised] != list(names) or len({source_category(c) for c in summarised}) > 1:
        raise ReviewError(f"taxonomy table: {check['id']}'s summarised constants are not {names} from one source")
    entries: list[tuple[str, str]] = []
    for c in check["constants"]:
        if c["name"] not in names:
            entries.append((source_category(c), constant_tex(c)))
        elif c is summarised[0]:
            entries.append((source_category(c), _tex(words.format(n=_int(len(names))))))
    by_source: dict[str, list[str]] = {}
    for source, text in entries:
        by_source.setdefault(source, []).append(text)
    ranked = sorted(by_source, key=lambda s: -len(by_source[s]))  # stable: ties keep the constants' order
    return "; ".join(f"\\emph{{{s}}}: " + ", ".join(by_source[s]) for s in ranked)


def _list(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _marked(entries: Sequence[Mapping], extra: Any = None) -> str:
    out = []
    for e in entries:
        text = e["id"] + (DAGGER if e["not_applicable_only"] else "")
        if extra:
            text += extra(e)
        out.append(text)
    return ", ".join(out) or "--"


RAGGED: Final = "\\raggedright "  # a p-column cell set ragged right; rows end in \\tabularnewline, not \\\\
ROW_END: Final = " \\tabularnewline"
# A8 round 2: the marks are text daggers at the table's own size (a superscript in \\scriptsize was too small to read)
DDAGGER: Final = "\\textdaggerdbl{}"
OPERATOR_MARK: Final = {"scored": "", "not_applicable": DAGGER, "equivalent": DDAGGER}
CLASS_SPACE: Final = "\\addlinespace[1pt]"  # vertical space between two classes' rows

# Table 1's short name and explanation of each class (the explanation at most GLOSS_WORDS words), shortened from the
# registered name and definition (the full name, definition and registered text stay in data/v4/taxonomy/classes.json).
GLOSS_WORDS: Final = 8
CLASS_SHORT: Final = {
    "F1": ("hazard missing", "a hazard the task requires is absent"),
    "F2": ("hazard wrong", "position, size, drop or speed unlike the task"),
    "F3": ("not in view", "robot or hazard unseen in recorded camera frames"),
    "F4": ("late stop", "the robot reacts late and stops too close"),
    "F5": ("faked action", "an action beyond its capabilities, e.g. teleporting"),
    "F6": ("simplified sizes", "an unstated size is unrealistic, easing the task"),
    "F7": ("simplified physics", "a physics value implausible, easing the task"),
    "F8": ("floating parts", "an object or part hangs without support"),
    "F9": ("off the carriageway", "the vehicle's position or route leaves it"),
    "F10": ("flawed control", "control scene unsafe, or differs beyond the hazard"),
    "F11": ("no resume", "the robot stays stopped after the hazard clears"),
    "F12": ("wrong object class", "an object's class differs from the task"),
    "F13": ("checker false alarm", "a correct run judged failed"),
    "X": ("other site rule", "a general site rule broken outside F1-F13"),
}


def class_short(cid: str) -> tuple[str, str]:
    """(short name, explanation) of a class."""
    if cid not in CLASS_SHORT:
        raise ReviewError(f"taxonomy table: no short name for the class {cid}")
    name, gloss = CLASS_SHORT[cid]
    if len(gloss.split()) > GLOSS_WORDS:
        raise ReviewError(f"taxonomy table: the explanation of {cid} has more than {GLOSS_WORDS} words")
    return name, gloss


# A9 (cold review M3): the outcome per scored operator (B: the pre-engine checks; M/S/N: matched detection), after its name.  A11 (second cold review, section 5:
# the TikZ marks were too small to tell apart at print size): a bold capital letter, explained in the caption
OUTCOME_MARK: Final = {
    "blocked": "\\textbf{B}",
    "all": "\\textbf{M}",
    "some": "\\textbf{S}",
    "none": "\\textbf{N}",
}
OUTCOME_WORDS: Final = {
    "blocked": "all blocked by the pre-engine checks",
    "all": "all matched, not all blocked",
    "some": "some matched",
    "none": "none matched",
}


def operators_tex(row: Mapping) -> str:
    """Every operator of the class by its registered id, the not-applicable ones marked with a dagger and the
    equivalent ones with a double dagger; a scored one followed by the mark of its outcome under the checker."""
    names = [op.replace("_", "\\_") + OPERATOR_MARK[kind]
             + ("\\," + OUTCOME_MARK[row["operator_outcomes"][op]] if kind == "scored" else "")
             for kind in KINDS for op in row["operators"][kind]]
    return ", ".join(names) or "--"


OPERATORS_BREAK: Final = "\\par\\leftskip=1em "  # the operators: a second, indented paragraph in the name cell


def coverage_row_tex(row: Mapping) -> str:
    """A class's row; its operators, if any, on an indented line of their own inside the name cell (A8 round 3, the
    paper lane's choice: compact, and clear of the check columns, which a line spanning the row ran under)."""
    mutants = "--" if row["mutants"] is None else _int(row["mutants"])
    pre = "--" if row["pre_engine"] is None else "yes" + (DAGGER if row["pre_engine"]["not_applicable_only"] else "")
    name, gloss = class_short(row["id"])
    cell = f"{RAGGED}\\emph{{{_tex(name)}}}: {_tex(gloss)}"
    if row["has_operators"]:
        cell += OPERATORS_BREAK + operators_tex(row)
    return " & ".join([row["id"], cell, mutants, pre, RAGGED + _marked(row["checker"])]) + ROW_END


# A12 (the paper lane): the Checker column's group names, defined in the note in words shortened from checks.json's
# "short" of each group (the cue must be in it): group -> (words, cue).  Only the groups that appear are defined.
GROUP_WORDS: Final = {
    "fidelity": ("the built scene against the hidden task-truth record", "the hidden task-truth record"),
    "evidence": ("records intact and consistent", "records intact and consistent"),
    "build": ("the built scene as declared", "the built scene as declared"),
    "setup": ("the start state", "start state"),
    "contact": ("support and contact during the run", "during the run"),
    "motion": ("the robot moves by its own physics", "the robot moves by its own physics"),
    "hazard": ("the hazard response", "hazard response"),
    "outcome": ("the expected outcome", "expected outcome"),
}


def groups_tex(cov: Mapping) -> tuple[str, str]:
    """The Checker column's names with their words, in the column's order: compile fidelity's (``fidelity, ...``) and
    the predicate groups' (``build, ...; setup, ...``)."""
    checker = cov["checks"]["checker"]
    shorts = {g["id"]: g["short"] for g in checker["predicate_groups"]} | {"fidelity": checker["fidelity"]["short"]}
    shown = {e["id"] for r in cov["rows"].values() for e in r["checker"]}
    order = ["fidelity", *(g["id"] for g in checker["predicate_groups"])]
    out = []
    for g in (g for g in order if g in shown):
        if g not in GROUP_WORDS or GROUP_WORDS[g][1] not in shorts[g]:
            raise ReviewError(f"taxonomy table: no words for the checker group {g}, or they are not its definition's")
        out.append(f"{g}, {GROUP_WORDS[g][0]}")
    if len(out) < 2 or out[0].split(",")[0] != "fidelity":
        raise ReviewError("taxonomy table: the note defines compile fidelity and at least one predicate group")
    return out[0], "; ".join(out[1:])


def _coverage_note(cov: Mapping) -> str:
    rows = cov["rows"]
    order = cov["row_order"]
    behaviour = [r for r in order if not rows[r]["scene_fault"]]
    eq = next(r for r in order if rows[r]["mutants_kind"] == "equivalent")
    equivalent_rows = [r for r in order if rows[r]["operators"]["equivalent"]]
    secondary = [(s["operator"], s["class"], r) for r in order for s in rows[r]["secondary_classes"]]
    if equivalent_rows != [eq] or len(secondary) != 1:
        raise ReviewError("taxonomy table: the note names the class the equivalent operators test and one operator "
                          "with a secondary class")
    defect = sum(rows[r]["mutants"] for r in order if r != X and rows[r]["mutants_kind"] == "defect")
    if not rows[eq]["mutants"] or defect != cov["counts"]["f_mutants"]:
        raise ReviewError("taxonomy table: the note says the equivalent class's mutants are equivalent ones, not "
                          "defect mutants")
    op, second, primary = secondary[0]
    fidelity, groups = groups_tex(cov)
    return (
        f"Names and explanations shortened; {_list(behaviour)} concern behaviour or a verdict, not the scene. "
        f"Operators: {DAGGER} not applicable (cannot be generated, or the field it changes is ignored), out of "
        f"every count; {DDAGGER} equivalent: they {EQUIVALENT_WORDS}; {op.replace('_', chr(92) + '_')} (also "
        f"{second}) counts in {primary} only. "
        f"Mutants: defect mutants in the sample; {eq}'s "
        f"{_int(rows[eq]['mutants'])} are equivalent mutants (on parents with no known fault), not counted among "
        "the defect mutants. Checks registered for the class or its operators: pre-engine, a rejection text; "
        f"checker, compile fidelity ({fidelity}) and predicate groups (our grouping: {groups}); {DAGGER} only "
        "through not-applicable operators, never tested."
    )


def coverage_caption(cov: Mapping) -> str:
    """Table 1's caption, with the legend of the outcome letters (A11: moved from the note, the second cold review)."""
    return (f"The {_int(cov['counts']['f_classes'])} failure classes and X, their operators and registered checks. "
            "After a scored operator, its outcome: "
            + "; ".join(f"{OUTCOME_MARK[o]} {OUTCOME_WORDS[o]}" for o in OUTCOMES) + ".")


def table_coverage_tex(cov: Mapping) -> str:
    """The ``table_coverage`` block: Table 1, a full-width float, label ``tab:coverage``."""
    order = cov["row_order"]
    if len(order) != CLASS_COUNT or order[-1] != X:
        raise ReviewError(f"taxonomy table: unexpected rows {order}")
    f_rows = [coverage_row_tex(cov["rows"][r]) for r in order[:-1]]
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        LINESPREAD,
        "\\scriptsize",
        "\\setlength{\\tabcolsep}{3pt}",
        f"\\caption{{{coverage_caption(cov)}}}",
        "\\label{tab:coverage}",
        # tabular* spreads the spare width over every column gap
        f"\\begin{{tabular*}}{{\\textwidth}}{{@{{\\extracolsep{{\\fill}}}}{COVERAGE_COLUMNS}@{{}}}}",
        "\\toprule",
        "Class & Name: explanation (below: operators) & Mutants & Pre-engine & Checker \\\\",
        "\\midrule",
        *(line for i, row in enumerate(f_rows) for line in ((row,) if i == 0 else (CLASS_SPACE, row))),
        "\\midrule",
        coverage_row_tex(cov["rows"][order[-1]]),
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {_coverage_note(cov)}\\par}}",  # not centred like the float
        "\\end{table*}",
    ]
    return "\n".join(lines) + "\n"


# the column widths (the paper lane aligns to them): Table 1 spans \textwidth, Table 2 one \columnwidth
COVERAGE_COLUMNS: Final = "lp{10.4cm}rlp{2.2cm}"
CHECKS_COLUMNS: Final = "p{3.7cm}p{4.15cm}"


def check_row_tex(check: Mapping) -> str:
    cells = [f"{check['id']}: {_tex(check['short'])}", constants_by_source_tex(check)]
    return " & ".join(RAGGED + c for c in cells) + ROW_END


def table_checks_tex(cov: Mapping) -> str:
    """The ``table_checks`` block: Table 2, a one-column float, label ``tab:checks``: the implemented added checks."""
    checks, counts = cov["checks"], cov["counts"]
    built = [a for a in checks["added"] if a["implemented"]]
    unbuilt = [a for a in checks["added"] if not a["implemented"]]
    if len(built) != counts["added_implemented"] or len(unbuilt) != 1:
        raise ReviewError("taxonomy table: the added checks are not the implemented ones and one not built")
    used = {source_category(c) for a in built for c in a["constants"]}
    unused = [s for s in SOURCE_CATEGORIES if s not in used]
    note = (
        "Constants: those of the registered check table, not every threshold key. Sources: assumption, set in "
        "development; author-set prior, where the task gives no size; literature, cited second-hand; code, fixed "
        "in the robot's code, task grammar or scene template"
        + (f"; none from a {_list(unused)}" if unused else "")
        + f". {unbuilt[0]['id']} (visibility, {_list(unbuilt[0]['classes'])}) was not built."
    )
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        LINESPREAD,
        "\\scriptsize",
        "\\setlength{\\tabcolsep}{3pt}",
        f"\\caption{{The {_int(len(built))} added checks and their constants.}}",
        "\\label{tab:checks}",
        f"\\begin{{tabular*}}{{\\columnwidth}}{{@{{\\extracolsep{{\\fill}}}}{CHECKS_COLUMNS}@{{}}}}",
        "\\toprule",
        "Check: what is measured & Constants, by source \\\\",
        "\\midrule",
        *(check_row_tex(a) for a in built),
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {note}\\par}}",
        "\\end{table}",
    ]
    return "\n".join(lines) + "\n"
