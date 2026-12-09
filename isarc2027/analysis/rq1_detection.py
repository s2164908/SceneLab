"""RQ1, where the seeded faults are caught: the detection layers of WP1 mutation batch 1 (paper table ``tab:rq1``).

A pure function of ``review_v1.json``'s ``wp1_batch1`` section (``analysis.wp1_v3`` with the eval_v4 and augmented
columns of ``analysis.wp1_eval_v4``); nothing raw is read again. ``detection_layers`` returns the dict that
``make_all`` stores as ``review_v1.json`` key ``rq1_detection`` (the macros of ``analysis.paper_numbers`` read it);
``table_rq1_tex`` renders the ``table_rq1`` block of ``overleaf/main.tex`` from that stored dict.

Rows, mutant level (a mutant's outcome is the strict majority over its counted runs, as in ``wp1_v3``):

* defect rows -- each scored F class (the F keys of ``by_failure_class``), all F classes (``w.f1_f13``) and X
  (``w.x``): mutants, blocked before the engine (outcome (a)), executed ((b) + (c)), failed ((b), per judge), missed
  ((c)), matched detection (``matched.no_parse``, the primary reading, with its Wilson 95% interval) and the matched
  detections among the executed mutants (``b_matched.no_parse`` of (b) + (c));
* equivalent mutants on clean bases (``c.clean.mutant``): the false alarm is parent-relative (``false_alarm``); failed
  is the raw majority verdict (``false_alarm_raw``, = ``matrix.mutant.C.fail``);
* unmutated parents on clean bases (``c_parents.clean``, one run each, the D9 seed rule): the false alarm is the raw
  verdict, so failed = false alarm.

Plus the operator-level count (scored F operators whose every mutant is matched) and the count reconciliation
(``counts``), whose two identities -- and the ties between the rows and the counts -- raise ``ReviewError`` if broken.

PM ruling R406 adds two counts. ``pre_engine``: the blocked defect mutants of the F and X rows by the kind of their
rejection (``rejection`` of ``wp1_v3``'s blocked record): goal obligations (``GoalObligationError``), robot capability
(``CapabilityRejection``) and a built hazard unlike the goal (``SpecInvalidError``); any other kind (a type or range
rejection) raises, since the note says there is none. ``equivalent_runs``: run by run, the counted runs of the
equivalent mutants on clean bases that each judge failed through a check the same-seed parent run did not fail
(``false_alarm`` of the mutant record, summed), with the mutants and parents they fall on; the note's claims (the
same counted runs for every judge, none reaching a majority, the parents named) raise if broken.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from analysis.paper_numbers import EQUIVALENT_WORDS, format_value
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD

# the three judges, in the table's column order: key in the dict -> column head in the paper's words
JUDGES: Final = ("verify_v3", "augmented", "eval_v4")
F_ALL: Final = "F"
F_CLASSES: Final = 13  # the failure classes F1-F13 of the taxonomy; those without a scored mutant have no row
X: Final = "X"
EQUIVALENT: Final = "equivalent"
PARENTS: Final = "parents"
PARENTS_KNOWN: Final = "parents_known_error"  # A11 (second cold review N8): the known-fault parents get a row too
# R406: the kinds of pre-engine rejection, in the note's order: key -> (exception named by the rejection, words)
PRE_ENGINE_KINDS: Final = {
    "goal_obligation": ("GoalObligationError", "goal obligation"),
    "capability": ("CapabilityRejection", "robot capability"),
    "hazard_mismatch": ("SpecInvalidError", "built hazard unlike the goal"),
}


def _judge_columns(wp1: Mapping) -> dict[str, Mapping]:
    """The three judges in one shape (the verify_v3 column is the section's own keys)."""
    return {
        "verify_v3": {"w": wp1["w"], "c": wp1["c"], "matrix": wp1["matrix"], "by_operator": wp1["by_operator"],
                      "by_failure_class": wp1["by_failure_class"], "mutants": wp1["mutants"],
                      "c_parents": wp1["three_judges"]["verify_v3_c_parents"]},
        "augmented": wp1["augmented"],
        "eval_v4": wp1["eval_v4"],
    }


def _same(row: str, what: str, values: Mapping[str, object]) -> object:
    """The one value the three judges must share (the pipeline's cell, before any judge)."""
    if len(set(map(repr, values.values()))) != 1:
        raise ReviewError(f"rq1 {row}: {what} differs between the judges: {dict(values)}")
    return next(iter(values.values()))


def _rate(node: Mapping) -> dict:
    return {key: node[key] for key in ("k", "n", "rate", "wilson95")}


def _defect_judge(row: str, t: Mapping) -> dict:
    """One judge's cell of a defect row from its mutant-level tally."""
    if t["no_verdict"]:
        raise ReviewError(f"rq1 {row}: {t['no_verdict']} mutants without a verdict")
    if t["n"] != t["a"] + t["b"] + t["c"]:
        raise ReviewError(f"rq1 {row}: n {t['n']} != blocked {t['a']} + failed {t['b']} + passed {t['c']}")
    matched = t["matched"]["no_parse"]
    if matched["n"] != t["n"] or matched["k"] != t["a_matched"] + t["b_matched"]["no_parse"]:
        raise ReviewError(f"rq1 {row}: matched {matched['k']}/{matched['n']} is not the blocked matched "
                          f"{t['a_matched']} + the executed matched {t['b_matched']['no_parse']} of {t['n']}")
    return {
        "blocked": t["a"], "blocked_matched": t["a_matched"], "executed": t["b"] + t["c"], "failed": t["b"],
        "missed": t["c"], "matched": _rate(matched),
        "matched_executed": {"k": t["b_matched"]["no_parse"], "n": t["b"] + t["c"]},
    }


def _defect_row(row: str, tallies: Mapping[str, Mapping]) -> dict:
    cells = {j: _defect_judge(row, tallies[j]) for j in JUDGES}
    shared = {what: _same(row, what, {j: cells[j][what] for j in JUDGES})
              for what in ("blocked", "blocked_matched", "executed")}
    return {
        "kind": "defect", "n": _same(row, "n", {j: tallies[j]["n"] for j in JUDGES}), **shared,
        "judges": {j: {k: cells[j][k] for k in ("failed", "missed", "matched", "matched_executed")} for j in JUDGES},
    }


def _equivalent_row(cols: Mapping[str, Mapping]) -> dict:
    judges = {}
    for j in JUDGES:
        clean, matrix = cols[j]["c"]["clean"]["mutant"], cols[j]["matrix"]["mutant"]["C"]
        if clean["no_verdict"] or clean["n"] != matrix["total"] - matrix["blocked"]:
            raise ReviewError(f"rq1 equivalent ({j}): {clean['n']} with a verdict, matrix {matrix}")
        if clean["false_alarm_raw"]["k"] != matrix["fail"]:
            raise ReviewError(f"rq1 equivalent ({j}): raw false alarms {clean['false_alarm_raw']['k']} != matrix "
                              f"fail {matrix['fail']}")
        judges[j] = {"failed": matrix["fail"], "false_alarm": _rate(clean["false_alarm"]), "n": matrix["total"],
                     "blocked": matrix["blocked"]}
    n, blocked = (_same(EQUIVALENT, what, {j: judges[j].pop(what) for j in JUDGES}) for what in ("n", "blocked"))
    return {"kind": "equivalent", "n": n, "blocked": blocked, "executed": n - blocked, "judges": judges}


def _parents_row(cols: Mapping[str, Mapping], known: bool = False) -> dict:
    """The unmutated parents, one run each (WP3-analysis-v1 3.3 item 2, seed 11 by deviation D9): those with no known
    fault (class C, a failure is a false alarm) or, with ``known``, the two with the template's table height (WP3 D2;
    not class C, a failure would be a detection of that fault; the stored node keeps the name ``false_alarm`` so that
    both rows have one shape)."""
    row, scope = (PARENTS_KNOWN, "known_error_bases") if known else (PARENTS, "clean")
    judges, seeds = {}, {}
    for j in JUDGES:
        cp = cols[j]["c_parents"]
        chosen = [p for p in cp["chosen"] if p["known_error_base"] is known]
        cell = cp[scope]
        if cp["not_evaluable"][scope] or len(chosen) != cell["n"] or any(
                p["verdict"] not in ("pass", "fail") for p in chosen):
            raise ReviewError(f"rq1 {row} ({j}): every such parent must have one executed run with a verdict")
        if sum(p["verdict"] == "fail" for p in chosen) != cell["k"]:
            raise ReviewError(f"rq1 {row} ({j}): failed runs of the chosen parents != c_parents.{scope}.k")
        judges[j] = {"failed": cell["k"], "false_alarm": _rate(cell)}
        seeds[j] = sorted({p["seed"] for p in chosen})
    n = _same(row, "n", {j: judges[j]["false_alarm"]["n"] for j in JUDGES})
    return {"kind": "parents", "n": n, "blocked": 0, "executed": n, "seeds": _same(row, "seeds", seeds),
            "judges": judges, **({"known_fault": True} if known else {})}


def _f_classes(cols: Mapping[str, Mapping]) -> list[str]:
    keys = _same("by_failure_class", "classes", {j: sorted(cols[j]["by_failure_class"]) for j in JUDGES})
    return sorted((c for c in keys if c.startswith("F")), key=lambda c: int(c[1:]))


def _operators(wp1: Mapping, cols: Mapping[str, Mapping], f_row: Mapping) -> dict:
    """The scored F operators (class F*, ground truth W, not X; the not-applicable ones are in no ``by_operator``)
    and, per judge, those whose every mutant is a matched detection."""
    not_applicable = {o["operator_id"] for o in wp1["d3"]["operators"]}
    scored = {}
    for j in JUDGES:
        ops = cols[j]["by_operator"]
        if set(ops) & not_applicable:
            raise ReviewError(f"rq1 operators ({j}): not-applicable operators in by_operator")
        scored[j] = sorted(op for op, d in ops.items()
                           if d["truth"] == "W" and not d["x_class"] and d["failure_class"].startswith("F"))
    ids = _same("operators", "scored F operators", scored)
    mutants = sum(cols["verify_v3"]["by_operator"][op]["tally"]["mutant"]["n"] for op in ids)
    if mutants != f_row["n"]:
        raise ReviewError(f"rq1 operators: the scored F operators have {mutants} mutants, the F row {f_row['n']}")
    all_matched = {}
    for j in JUDGES:
        tallies = {op: cols[j]["by_operator"][op]["tally"]["mutant"] for op in ids}
        all_matched[j] = [op for op, t in tallies.items() if t["n"] and t["matched"]["no_parse"]["k"] == t["n"]]
    return {"scored_f": len(ids), "scored_f_ids": ids,
            "all_matched": {j: len(all_matched[j]) for j in JUDGES}, "all_matched_ids": all_matched}


def _reconciliation(counts: Mapping, rows: Mapping[str, Mapping]) -> dict:
    """``counts``' two identities, and the rows tied to them; raises ``ReviewError`` if any fails."""
    rec = {
        "combos": counts["combos"], "not_applicable": counts["not_applicable_combos"], "blocked": counts["blocked"],
        "executed": counts["executed"], "mutants_in_sample": counts["mutants_in_sample"],
        "defect": counts["w_in_sample"], "equivalent_clean": counts["c_clean"],
        "equivalent_known_error": counts["equivalents_known_error_bases"],
    }
    checks = (
        ("combinations = not applicable + blocked + executed",
         rec["combos"], rec["not_applicable"] + rec["blocked"] + rec["executed"]),
        ("mutants in the sample = defect + equivalent on clean bases + equivalent on known-error bases",
         rec["mutants_in_sample"], rec["defect"] + rec["equivalent_clean"] + rec["equivalent_known_error"]),
        ("mutants in the sample = blocked + executed combinations",
         rec["mutants_in_sample"], rec["blocked"] + rec["executed"]),
        ("defect mutants = F rows + X row", rec["defect"], rows[F_ALL]["n"] + rows[X]["n"]),
        ("blocked combinations = blocked F + blocked X", rec["blocked"], rows[F_ALL]["blocked"] + rows[X]["blocked"]),
        ("equivalent mutants on clean bases = the equivalent row", rec["equivalent_clean"], rows[EQUIVALENT]["n"]),
    )
    for what, left, right in checks:
        if left != right:
            raise ReviewError(f"rq1 reconciliation: {what}: {left} != {right}")
    return rec


def _check_f_sum(rows: Mapping[str, Mapping], classes: list[str]) -> None:
    """The class rows add up to the all-F row."""
    f = rows[F_ALL]
    sums = {what: sum(rows[c][what] for c in classes) for what in ("n", "blocked", "executed")}
    sums |= {f"{j} {what}": sum(rows[c]["judges"][j][what] if what != "matched" else rows[c]["judges"][j][what]["k"]
                                for c in classes) for j in JUDGES for what in ("failed", "matched")}
    whole = {what: f[what] for what in ("n", "blocked", "executed")}
    whole |= {f"{j} {what}": f["judges"][j][what] if what != "matched" else f["judges"][j][what]["k"]
              for j in JUDGES for what in ("failed", "matched")}
    if sums != whole:
        raise ReviewError(f"rq1: the F class rows add up to {sums}, the all-F row is {whole}")


def _pre_engine(wp1: Mapping, rows: Mapping[str, Mapping]) -> dict:
    """R406 item 1: the blocked defect mutants of the F and X rows by the kind of their rejection."""
    kinds = {exc: key for key, (exc, _) in PRE_ENGINE_KINDS.items()}
    out = {}
    for row, x_class in ((F_ALL, False), (X, True)):
        blocked = [m for m in wp1["mutants"] if m["truth"] == "W" and m["x_class"] == x_class and m["outcome"] == "a"]
        other = sorted({m["rejection"] for m in blocked} - set(kinds))
        if other:
            raise ReviewError(f"rq1 pre-engine ({row}): rejections of another kind {other} (the note names three)")
        if len(blocked) != rows[row]["blocked"]:
            raise ReviewError(f"rq1 pre-engine ({row}): {len(blocked)} blocked records, the row has "
                              f"{rows[row]['blocked']}")
        out[row] = {"n": len(blocked), **{key: sum(m["rejection"] == exc for m in blocked)
                                         for key, (exc, _) in PRE_ENGINE_KINDS.items()}}
    out["exceptions"] = {key: exc for key, (exc, _) in PRE_ENGINE_KINDS.items()}
    return out


def _equivalent_runs(cols: Mapping[str, Mapping]) -> dict:
    """R406 item 3: run by run, the equivalent mutants' counted runs each judge failed through a check that the
    same-seed parent run did not fail (parent ids kept here, not in the paper)."""
    judges, counted = {}, {}
    for j in JUDGES:
        eq = [m for m in cols[j]["mutants"] if m["truth"] == "C" and not m["known_error_base"]]
        hit = [m for m in eq if m["false_alarm"]]
        if any(m["false_alarm_mutant"] for m in eq):
            raise ReviewError(f"rq1 equivalent runs ({j}): a mutant is a false alarm by majority")
        counted[j] = sum(m["counted"] for m in eq)
        judges[j] = {"k": sum(m["false_alarm"] for m in eq), "mutants": len(hit),
                     "max_per_mutant": max((m["false_alarm"] for m in hit), default=0), "majority": 0,
                     "parents": sorted({m["base_task_id"] for m in hit}),
                     "runs": [f"{m['mutant_id']}/{r['seed']}" for m in hit for r in m["runs"]
                              if r.get("false_alarm")]}
        if len(judges[j]["runs"]) != judges[j]["k"]:
            raise ReviewError(f"rq1 equivalent runs ({j}): the flagged runs do not add up to the mutants' counts")
    return {"n": _same(EQUIVALENT, "counted runs", counted), "judges": judges}


def detection_layers(wp1: Mapping) -> dict:
    """The ``rq1_detection`` dict of ``review_v1.json`` from its ``wp1_batch1`` section."""
    try:
        cols = _judge_columns(wp1)
        classes = _f_classes(cols)
        rows = {c: _defect_row(c, {j: cols[j]["by_failure_class"][c]["mutant"] for j in JUDGES}) for c in classes}
        rows[F_ALL] = _defect_row(F_ALL, {j: cols[j]["w"]["f1_f13"]["mutant"] for j in JUDGES})
        rows[X] = _defect_row(X, {j: cols[j]["w"]["x"]["mutant"] for j in JUDGES})
        rows[EQUIVALENT] = _equivalent_row(cols)
        rows[PARENTS] = _parents_row(cols)
        rows[PARENTS_KNOWN] = _parents_row(cols, known=True)
        _check_f_sum(rows, classes)
        operators = _operators(wp1, cols, rows[F_ALL])
        reconciliation = _reconciliation(wp1["counts"], rows)
        pre_engine = _pre_engine(wp1, rows)
        equivalent_runs = _equivalent_runs(cols)
        seeds, excluded = len(wp1["seeds"]), wp1["counts"]["excluded_launches"]
    except (KeyError, TypeError, IndexError) as error:
        raise ReviewError(f"rq1: malformed wp1_batch1 ({error!r})") from None
    return {
        "reading": "mutant level (strict majority over the counted runs); matched = matched.no_parse, the primary "
                   "reading (fidelity text not used); blocked = outcome (a), executed = (b) + (c), failed = (b); "
                   "equivalents: false alarm parent-relative, failed raw; parents: one run each, raw verdict",
        "judges": list(JUDGES),
        "seeds_per_mutant": seeds,
        "excluded_launches": excluded,
        "row_order": [*classes, F_ALL, X, EQUIVALENT, PARENTS, PARENTS_KNOWN],
        "rows": rows,
        "operators": operators,
        "reconciliation": reconciliation,
        "pre_engine": pre_engine,
        "equivalent_runs": equivalent_runs,
    }


# ---------- LaTeX (table_rq1) ----------
# A8 round 2 (PM ruling R414): the paper evaluates the checker only.  The dict keeps the three judges (the macros read
# them); the table shows the checker's column: its matched detections and, below, its failures on the scenes with no
# seeded fault.  The note keeps what is needed to read the table (outcome rule, matched detection, the classes without
# a row, the equivalent mutants and parents, the intervals); the reconciliation, the equivalent mutants run by run and
# the rejection reasons are the text's (their macros: WpOneCombos, WpOneNotApplicable, WpOneBlocked, WpOneExecuted,
# WpOneMutantsInSample, WpOneDefectInSample, WpOneEquivCleanInSample, WpOneEquivKnownErrorInSample; EquivRuns,
# EquivRunFail{Checker,Aug,Second}{K,Mutants,MaxPerMutant}; PreEngine{Obligation,Capability,HazardMismatch}{,X}K).

TABLE_JUDGE: Final = "verify_v3"


def _int(value: int) -> str:
    return format_value(value, "int")


def _ci(node: Mapping) -> str:
    """``k/n [lo, hi]``, the bounds as the Wilson interval macros render them (two decimals)."""
    lo, hi = (format_value(b, "dec", 2) for b in node["wilson95"])
    return f"{_int(node['k'])}/{_int(node['n'])} [{lo}, {hi}]"


def _list(values: list[str]) -> str:
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]


def _no_fault_failed(key: str, row: Mapping) -> Mapping:
    """The checker's failures on a row with no seeded fault, k/n with its interval: the lower band's head says
    "failed", so the checker's raw failures must equal the false alarms the interval is computed for."""
    judge = row["judges"][TABLE_JUDGE]
    node = judge["false_alarm"]
    if judge["failed"] != node["k"] or node["n"] != row["n"]:
        raise ReviewError(f"rq1 table: {key}: the checker failed {judge['failed']} of {row['n']}, its false alarms "
                          f"are {node['k']}/{node['n']}; the head says failed")
    return node


def _row_tex(key: str, row: Mapping, label: str) -> str:
    judge = row["judges"][TABLE_JUDGE]
    last = _ci(judge["matched"]) if row["kind"] == "defect" else _ci(_no_fault_failed(key, row))
    cells = [label, _int(row["n"]), _int(row["blocked"]), _int(row["executed"]), _int(judge["failed"]), last]
    return " & ".join(cells) + " \\\\"


def _ranges(classes: list[str]) -> str:
    """``F1, F2, F7, F8, F9`` -> ``F1, F2, F7--F9``: runs of three or more consecutive F classes as ranges."""
    nums, groups = [int(c[1:]) for c in classes], []
    for n in nums:
        if groups and n == groups[-1][-1] + 1:
            groups[-1].append(n)
        else:
            groups.append([n])
    out = []
    for g in groups:
        out += [f"F{g[0]}--F{g[-1]}"] if len(g) > 2 else [f"F{n}" for n in g]
    return ", ".join(out)


def _labels(classes: list[str]) -> dict[str, str]:
    return {F_ALL: f"All scored F classes ({_ranges(classes)})", X: "X (other site rules)",
            EQUIVALENT: "Equivalent mutants", PARENTS: "Parents", PARENTS_KNOWN: "Known-fault parents"}


def _note(layers: Mapping) -> str:
    rows = layers["rows"]
    defect = [k for k in layers["row_order"] if rows[k]["kind"] == "defect"]
    if any(rows[k]["blocked_matched"] != rows[k]["blocked"] for k in defect):
        raise ReviewError("rq1 table: the note says every blocked mutant is matched, and one is not")
    # claims that moved from the note to the text in A8 round 2 (R414) and stay checked here: the equivalent runs fall
    # on two parents and never reach a majority; the pre-engine reasons add up to the blocked mutants
    runs = layers["equivalent_runs"]["judges"]
    parents = sorted({p for j in JUDGES for p in runs[j]["parents"]})
    if len(parents) != 2 or any(runs[j]["majority"] for j in JUDGES):
        raise ReviewError(f"rq1 table: the text says the equivalent runs fall on two parents and never reach a "
                          f"majority: {parents}")
    pre = layers["pre_engine"]
    for row in (F_ALL, X):
        if sum(pre[row][k] for k in PRE_ENGINE_KINDS) != pre[row]["n"]:
            raise ReviewError(f"rq1 table: the pre-engine reasons of {row} do not add up to its blocked mutants")
    if rows[PARENTS]["seeds"] != rows[PARENTS_KNOWN]["seeds"]:
        raise ReviewError("rq1 table: the note gives one seed for both parent rows")
    seeds = _list([str(s) for s in rows[PARENTS]["seeds"]])
    excluded = layers["excluded_launches"]
    unshown = _ranges([f"F{i}" for i in range(1, F_CLASSES + 1) if f"F{i}" not in layers["row_order"]])
    return (
        f"Outcome: strict majority of {layers['seeds_per_mutant']} runs, one per seed ({excluded} errored "
        f"launch{'' if excluded == 1 else 'es'} not counted). Matched: blocked for the seeded fault's reason, or "
        "failed by a check of that fault that the same-seed parent passed. No scored defect mutant: "
        f"{unshown}. Equivalent mutants {EQUIVALENT_WORDS}. Parents: unmutated, no known fault (known-fault "
        f"parents: an unseeded fault, the template's table height), one run each, seed {seeds}. Wilson 95\\% "
        "intervals; unit: mutant or parent."
    )


def _stack(*lines: str) -> str:
    """A head cell of several lines, bottom-aligned (a narrow column under a long head)."""
    return "\\begin{tabular}[b]{@{}c@{}}" + "\\\\".join(lines) + "\\end{tabular}"


LABEL_COLUMN: Final = "p{2.2cm}"  # the row labels, wrapped ragged right (the all-F label is two lines)


def table_rq1_tex(layers: Mapping) -> str:
    """The ``table_rq1`` block: a one-column float, label ``tab:rq1``, from the stored ``rq1_detection`` dict (A8 round
    3, the paper lane's choice: one column now that the table shows the checker only)."""
    rows = layers["rows"]
    order = layers["row_order"]
    defect = [k for k in order if rows[k]["kind"] == "defect"]
    classes = [k for k in defect if k not in (F_ALL, X)]
    if order != [*classes, F_ALL, X, EQUIVALENT, PARENTS, PARENTS_KNOWN]:
        raise ReviewError(f"rq1 table: unexpected row order {order}")
    labels = {k: "\\raggedright " + v for k, v in _labels(classes).items()}
    ci = "$k/n$ [95\\% CI]"
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        LINESPREAD,
        "\\scriptsize",
        "\\setlength{\\tabcolsep}{2pt}",
        "\\caption{Seeded faults by failure class: the layer that caught them and the checker's matched "
        "detections; below, its failures on scenes with no seeded fault.}",
        "\\label{tab:rq1}",
        # tabular* spreads the spare width over every column gap
        f"\\begin{{tabular*}}{{\\columnwidth}}{{@{{\\extracolsep{{\\fill}}}}{LABEL_COLUMN}rrrrc@{{}}}}",
        "\\toprule",
        f"Class & $n$ & {_stack('Blocked', 'pre-engine')} & Executed & {_stack('Failed', '(checker)')} & "
        f"{_stack('Matched detection,', ci)} \\\\",
        "\\midrule",
        *(_row_tex(k, rows[k], k) for k in classes),
        "\\midrule",
        _row_tex(F_ALL, rows[F_ALL], labels[F_ALL]),
        _row_tex(X, rows[X], labels[X]),
        "\\midrule",
        # one line, right-aligned over the number columns, ending over the column it heads; ruled under the columns
        # it spans (A9, carried over from the A8 review: a rule under the last column only did not match the head)
        f" & \\multicolumn{{5}}{{r}}{{Failed with no seeded fault, {ci}}} \\\\",
        "\\cmidrule(l){2-6}",
        _row_tex(EQUIVALENT, rows[EQUIVALENT], labels[EQUIVALENT]),
        _row_tex(PARENTS, rows[PARENTS], labels[PARENTS]),
        _row_tex(PARENTS_KNOWN, rows[PARENTS_KNOWN], labels[PARENTS_KNOWN]),
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {_note(layers)}\\par}}",  # not centred like the float
        "\\end{table}",
    ]
    return "\n".join(lines) + "\n"
