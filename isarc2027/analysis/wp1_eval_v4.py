"""WP1 mutation batch 1 (V4-A23): the eval_v4 and augmented columns of table K, beside the verify_v3 column
(``analysis/wp1_v3.py``, unchanged).

The analysis is the one frozen in ``WP3-analysis-v1.md`` (sections 2, 3.2, 3.3, 4, 5, 6.1) with its deviations D1-D10;
the judges are eval_v4 v1.2 (Lane D's clean-room checker, ``data/v4/wp1_eval_v4``, imported by
``analysis/export_wp1_eval_v4.py``) and the augmented verifier (verify_v3 plus the WP2 checks, WP3 section 2). The
mapping of an operator to the checks that match it is ``wp1_operator_checks_v2.json`` (``eval_v4`` and
``augmented_wp2`` per operator; the verify_v3 column keeps ``wp1_operator_checks_v3.json``). The unit, the matching rule
(parent-relative, D2), the strict majority (tie = not detected, D5), the Wilson intervals and the 8 ``not_applicable``
operators (D3) are those of ``wp1_v3`` and are computed by its code; only the per-run judgement is new.

The rulings that turn those registrations into counts (Lane A's, brief A23; ``RULINGS`` lists them for the tables):

1. One run is one launch (WP3 3.2); each WP1 run has one execution, so the single ``gen0`` result is the run's verdict
   (exactly one result per run; the join is checked by the exporter). A run counts for a judge iff verify_v3 counted
   it (the one errored launch is in no column) and, for eval_v4, its ``overall`` is ``pass`` or ``fail`` (or ``n/a``
   identified as infeasible, read by 4.7: item 5; any other ``n/a`` is out of the denominator and counted apart).
2. Outcome (a), the contract-layer block, is the pipeline's, before any judge: a blocked mutant is the same cell in all
   three columns and matches iff its rejection text matches the registered contract regex (the verify_v3 rule).
3. eval_v4: (b) = ``overall`` fail, (c) = pass. A failed run matches (parent-relative, D2) iff a failed check id is in
   the operator's ``eval_v4`` list (an unsuffixed safety id matches either arm, ``eval_v4_check_ids_v2.json``) and that
   id did not fail on the same-base same-seed parent; raw: the same without the parent. A failed run that does not
   match is an unmatched failure. A false alarm on C: a failed check id that did not fail on the same-seed parent
   (raw: any failed run). There is no fidelity reading for eval_v4 (the FAITH element is in the check id). Parent-
   relative means the same thing in both columns: the reference is the failed check ids recorded in the parent's own
   row, whatever the parent's ``overall`` is (a parent whose ``overall`` is ``n/a`` is the reference all the same).
4. Augmented (WP3 section 2, D1: 12 WP2 checks, W2-VIS is not built): a run fails iff verify_v3 fails or a failed check
   id belongs to ``wp2_membership`` of ``eval_v4_check_ids_v2.json`` (``W2-PEN`` ... ``W2-WATER``); a WP2 check that is
   not evaluable is not a failure. It matches iff the verify_v3 matching rule holds (``wp1_v3`` rule 5: no parse is the
   primary outcome, parsed the sensitivity analysis, D4) or a failed WP2 id in the operator's ``augmented_wp2`` list
   did not fail on the parent. A false alarm: a verify_v3 false alarm or a failed WP2 id that did not fail on the parent.
5. ``not_evaluable`` (WP3 4.6, read as WP3 deviation D10: ``WP3-analysis-DEVIATIONS.md``, entry D10, PM R259 and R260,
   the file through D10 sha256 26ef3549...): the primary reading is the judge's verdict, eval_v4's ``overall`` equal to
   ``n/a`` (its ``overall`` has only pass, fail and n/a). An ``n/a`` that eval_v4 identified as infeasible (the
   infeasible case, which eval_v4 counts separately) is read by 4.7 (item 6); every other ``n/a`` is out of the
   denominator and counted apart, and the conservative side is reported (W not detected, C no false alarm). A run whose
   ``overall`` is pass or fail is judged and in the denominator even if one of its layers is not evaluable. The
   sensitivity (eval_v4 column only, beside the primary reading, not replacing it): the runs whose
   ``execution_layer.status`` is ``not_evaluable`` (``not_completed`` is a result of the execution layer, not a
   not-evaluable one; the scene and safety layers are not read) are read (i) out of the denominator, (ii)
   conservatively. The augmented column follows WP3 section 2 (an item judged not evaluable is not a failure), has no
   not-evaluable outcome and is not affected.
6. ``INFEASIBLE_FOR_ROBOT`` (WP3 4.7): eval_v4 judges infeasible iff ``scene.infeasible.status`` is ``infeasible``
   (equal to a failed ``INFEASIBLE`` check, checked by the exporter); it is a failure like any other, counts as a
   detection in W only if matching, and as a false alarm in C (parent-relative as every false alarm). Runs where the
   pipeline itself declared infeasible (``pipeline_declared``) and eval_v4 judged infeasible are listed apart. An
   ``overall`` ``n/a`` that eval_v4 identified as infeasible (``counted_separately``, or the infeasible status) is read
   here, as such a failure (D10); this batch has none.
7. C sources (WP3 4.3): the equivalent mutants on clean bases (the known-error bases ``wp1_v3.KNOWN_ERROR_BASES`` are
   not in C, D2: a row of their own) and the unmutated parents (WP3 3.3 item 2, read as D9: the parent run of seed 11,
   else the first of 22, 33, 44, 55 that has an execution, never chosen by verdict; its raw verdict; the two
   known-error parents are not in C; all 5 seeds at run level beside it). A chosen parent whose ``overall`` is ``n/a``
   is counted apart (4.6), not skipped. The parents are reported under the registration's name, the C-class false-alarm
   rate, with the qualifier of D10: they count as correct by construction (unmutated), not by independent measurement;
   their failures come from the original templates, and the old dev set shows the same failures for those templates
   (Lane D's note, section 2).
8. R131 and Lane E's A5 check (D10): ``load_floating`` (W2-FLOAT; PM R131 and WP2-sensitivity-v1 line 104),
   ``truck_off_road`` and ``truck_off_road_left`` (W2-LANE; Lane E's A5 check of 2026-11-08) were marked in advance as
   detected by construction; the mark stays on these three operators whatever the result and the counts are
   unchanged; the matching-detection count without them is a descriptive line added after the results (D10), not a
   registered outcome. 6.1: exact McNemar, verify_v3 against augmented, matching detection, mutant level: b, c, p,
   descriptive. R247: the numbers come from eval_v4 v1.2; the registered v1.0 gave file-by-file identical results.

Everything is recomputed from the copies; whatever does not fit a rule goes to ``does_not_fit``. A missing key or a
wrong shape raises ``Wp1EvalV4Error`` (``analysis.review_v1`` re-raises it as ``ReviewError``). Reals are rounded to 6
places in the output.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import wraps
from pathlib import Path
from typing import Final

from analysis import wp1_v3
from analysis.stats import exact_mcnemar
from analysis.wp1_v3 import (
    PLACEMENTS,
    SEEDS,
    VARIANTS,
    _by,
    _class_order,
    _matrix,
    _more_than_half,
    _rate,
    _round,
    _sha256_file,
    _split,
    tally_c,
    tally_w,
)

SCHEMA: Final = "isarc27-wp1-batch1-eval-v4-columns/v1"
DIR: Final = "data/v4/wp1_eval_v4"
FILES: Final = (
    "results.json", "provenance.json", "wp1_operator_checks_v2.json", "eval_v4_check_ids_v2.json",
    "compare-parents.json", "compare-mutants.json",
)
JUDGES: Final = ("eval_v4", "augmented")
LABELS: Final = {
    "verify_v3": "verify_v3", "eval_v4": "eval_v4 v1.2", "augmented": "augmented (verify_v3 + WP2 checks)",
}
# The WP3 deviation D10 (PM R259, reviewed by Lane D, PM R260): the registration file, the entry, the file as read
DEVIATIONS_FILE: Final = "WP3-analysis-DEVIATIONS.md"
D10_BYTES: Final = 22074
D10_SHA256: Final = "26ef35491ca7c8ddc3674ae19b25cd04b1ede69ab785bb086cdfc5e588d629b7"
D10_CITE: Final = (
    f"WP3 deviation D10 (entry D10 of {DEVIATIONS_FILE}, PM R259 and R260; the file through D10 has {D10_BYTES} bytes, "
    f"sha256 {D10_SHA256})"
)
# Lane D's note on the float and on the unmutated parents (R259, explanation only; sha256 checked against D10's)
D_NOTE: Final = "eval_v4/r259/R259-wp1-float-and-parents-note-D.md"
D_NOTE_SHA256: Final = "47f05fc9254b6b8b5263be8a2d9c437ec896cc3bdae135d766e86d6a01c32ecc"
# Lane E's A5 check of 2026-11-08 (the two truck operators; sha256 of the file)
A5_NOTE: Final = "v4/lane-e-checks/A5-DONE-20261108T1446.md"
A5_SHA256: Final = "2a2c1ae1956ce1a50a4af83b5f74f6052ee8cd00d87fb4d2213a24b8c6e3d60a"
# Marked in advance as detected by construction (D10; load_floating: R131 and WP2-sensitivity-v1 line 104; the two truck
# operators: Lane E's A5 check): the mark
# stays on these three operators whatever the result
MARK_SOURCE: Final = {
    "load_floating": "PM R131 and WP2-sensitivity-v1 line 104",
    "truck_off_road": "Lane E's A5 check", "truck_off_road_left": "Lane E's A5 check",
}
BY_CONSTRUCTION: Final = {
    "load_floating": "W2-FLOAT", "truck_off_road": "W2-LANE", "truck_off_road_left": "W2-LANE",
}
R131_TEXT: Final = (
    "Marked in advance as detected by construction (WP3 deviation D10, PM R259): load_floating (W2-FLOAT) by PM R131 "
    "(2026-11-08) and WP2-sensitivity-v1 line 104; truck_off_road and truck_off_road_left (W2-LANE) by "
    f"Lane E's A5 check of 2026-11-08 ({A5_NOTE}, sha256 {A5_SHA256}); all three marks are earlier than any eval_v4 "
    "judgement of this batch. The mark stays on these three operators whatever the result; the counts are unchanged"
)
R131_FLOAT_TEXT: Final = (
    "the floating load of its two mutants (5 seeds each) was detected by W2-REST in the pre-roll, but W2-REST is not in "
    "the mapping; W2-FLOAT, sampled at t = 0 as registered, passed because the load had already fallen back onto the "
    f"table (Lane D's note {D_NOTE}, sha256 {D_NOTE_SHA256}; an explanation only, no check was changed)"
)
R131_OUTCOME_TEXT: Final = (
    "In this batch the two W2-LANE operators were detected as foreseen. For load_floating, " + R131_FLOAT_TEXT
)
R131_WITHOUT_TEXT: Final = (
    "The count without these three operators is a descriptive line added after the results (D10), not a registered "
    "outcome"
)
R247_TEXT: Final = "The registered eval_v4 v1.0 and v1.2 agree file by file on this batch"
BLOCKED_NOTE: Final = (
    "A mutant blocked at the contract layer (outcome (a)) is the pipeline's, before any judge: it is the same cell in "
    "all three columns and matches by the contract regex rule of the verify_v3 column"
)

# The brief's rules 1-8 (Lane A, brief A23), in its order; 5, 7 and 8 as the WP3 deviation D10 reads them.
RULINGS_LABEL: Final = "Lane A rulings (brief A23; items 5, 7 and 8 as WP3 deviation D10 reads them)"
RULINGS: Final = (
    "unit: one run is one launch; the single gen0 result of a run is its verdict; a run counts iff verify_v3 counted it "
    "(the errored launch is in no column) and, for eval_v4, its overall is pass or fail (or n/a identified as "
    "infeasible, read by 4.7)",
    "outcome (a) is the pipeline's, before any judge: the same cell in all three columns, matched by the contract regex "
    "rule of the verify_v3 column",
    "eval_v4: (b) overall fail, (c) pass; a failed run matches iff a failed check id is in the operator's eval_v4 list "
    "(an unsuffixed safety id matches either arm) and did not fail on the same-base same-seed parent (D2; the "
    "reference is the failed check ids recorded in the parent's row, whatever its overall, in both columns); raw "
    "counts too; a false alarm on C is a failed check id that did not fail on the same-seed parent",
    "augmented (WP3 section 2, 12 WP2 checks after D1): fails iff verify_v3 fails or a WP2 check id fails; a WP2 check "
    "that is not evaluable is not a failure; matches iff the verify_v3 rule (no parse primary, parsed sensitivity, D4) "
    "or a failed WP2 id of the operator's augmented_wp2 list that did not fail on the parent",
    f"not_evaluable (4.6), read as {D10_CITE}: the judge's verdict, overall n/a; an n/a identified as infeasible is "
    "read by 4.7, every other n/a is out of the denominator and counted apart, with the conservative side reported "
    "(W not detected, C no false alarm); sensitivity, eval_v4 column only: the runs whose execution_layer.status is "
    "not_evaluable, (i) out of the denominator, (ii) conservative; the augmented column follows section 2 and is not "
    "affected",
    "INFEASIBLE_FOR_ROBOT (4.7): eval_v4 infeasible (the INFEASIBLE check) is a detection in W only if matching and a "
    "false alarm in C (parent-relative); pipeline-declared and eval_v4-infeasible runs are listed apart; an overall "
    "n/a identified as infeasible is read here (D10)",
    "mutant level (D5): strict majority of the counted runs, a tie is not; Wilson intervals; the 8 not_applicable "
    "operators (D3) are out of everything; the C sources are the equivalents on clean bases and the unmutated "
    "parents (D9: seed 11, else the first of 22, 33, 44, 55 with an execution, never by verdict), the known-error "
    "bases in rows of their own (D2); the parents are the C-class false-alarm rate, as correct by construction "
    "(unmutated), not by independent measurement, their failures coming from the original templates (D10)",
    "the three operators marked in advance (load_floating: PM R131; truck_off_road, truck_off_road_left: Lane E's A5 check) keep the mark whatever the result, the counts "
    "unchanged; the count without them is a descriptive line added after the results (D10), not a registered outcome; "
    "6.1 exact McNemar verify_v3 against augmented on matching detection, mutant level, descriptive; R247 note on v1.0 "
    "against v1.2",
)


class Wp1EvalV4Error(ValueError):
    """The eval_v4 import is inconsistent with the verify_v3 column, the mapping or the registrations."""


def _guarded(what: str):
    """Decorator: a missing key (or a value of the wrong shape) in the parsed inputs raises ``Wp1EvalV4Error``."""

    def decorate(function):
        @wraps(function)
        def inner(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except KeyError as error:
                raise Wp1EvalV4Error(f"{what}: no key {error.args[0]!r}") from None
            except (TypeError, IndexError, AttributeError) as error:
                raise Wp1EvalV4Error(f"{what}: malformed input ({error!r})") from None

        return inner

    return decorate


# ---------- ids ----------


def _base(check_id: str) -> str:
    return check_id.split("@", 1)[0]


def listed(check_id: str, entries: Sequence[str] | frozenset[str]) -> bool:
    """Whether an emitted check id is covered by a list of registered ids: the exact string, or, for an id with an arm
    suffix (``S2@hazard``), the unsuffixed id (``S2``), which matches a failure in either arm
    (``eval_v4_check_ids_v2.json``, ``arm_qualifier``). ``S1@control`` in a list matches only the control arm."""
    return check_id in entries or ("@" in check_id and _base(check_id) in entries)


def wp2_ids(membership: Mapping[str, Sequence[str]]) -> frozenset[str]:
    """The registered ids of the WP2 checks (``wp2_membership`` of the check-ids file: one list of ids per check, and a
    ``note``), all checks together."""
    return frozenset(i for ids in membership.values() if isinstance(ids, list) for i in ids)


# ---------- the per-run judgement ----------


def _failed_set(row: Mapping | None) -> frozenset[str]:
    return frozenset(row["failed_check_ids"]) if row is not None else frozenset()


def execution_layer_not_evaluable(row: Mapping) -> bool:
    """The run's ``execution_layer.status`` is ``not_evaluable`` (the sensitivity of WP3 deviation D10: eval_v4 column
    only; ``not_completed`` is a result of the execution layer, not a not-evaluable one; the scene and safety layers are
    not read)."""
    return row["execution_status"] == "not_evaluable"


def identified_infeasible(row: Mapping) -> bool:
    """eval_v4 identified the run as infeasible and counted it apart (README: such a run's ``overall`` is ``n/a``
    whatever its layers say; ``counted_separately``, or the infeasible status): WP3 4.7 reads it (D10), not 4.6."""
    return bool(row["counted_separately"]) or row["infeasible_status"] == "infeasible"


def _eval_verdict(row: Mapping, nev: str) -> str:
    """``pass`` / ``fail`` / ``not_evaluable`` of an eval_v4 row. The primary reading of WP3 4.6 (D10): ``overall`` is
    ``n/a`` -> not evaluable, unless eval_v4 identified the run as infeasible, which 4.7 reads (a failure: it is judged
    infeasible, counted in W only if matching and as a false alarm in C); a run with ``overall`` pass or fail is judged.
    ``nev`` reads a not-evaluable run: ``out`` (primary: out of the denominator, counted apart) or ``conservative``
    (counted as a pass without a failed id: W not detected, C no false alarm). ``execution_layer`` and
    ``execution_layer_conservative`` also read a run whose execution layer is not evaluable
    (``execution_layer_not_evaluable``) the same two ways, the sensitivity of D10 (such a run's ``overall`` is fail)."""
    if row["overall"] == "n/a" and identified_infeasible(row):
        return "fail"
    unevaluable = row["overall"] == "n/a" or (nev.startswith("execution_layer") and execution_layer_not_evaluable(row))
    if unevaluable:
        return "pass" if nev.endswith("conservative") else "not_evaluable"
    return row["overall"]


def _judge_eval_v4_run(seed: int, truth: str, row: Mapping, parent: Mapping | None, entries: Sequence[str],
                       nev: str) -> dict:
    """One counted-or-not run of an executed mutant for eval_v4: verdict, failed ids, matching / false-alarm flags."""
    verdict = _eval_verdict(row, nev)
    failed = frozenset() if verdict == "pass" and row["overall"] != "pass" else _failed_set(row)
    pfailed = _failed_set(parent)
    record = {"seed": seed, "verdict": verdict, "failed_ids": sorted(failed), "infeasible": "INFEASIBLE" in failed,
              "execution_layer_not_evaluable": execution_layer_not_evaluable(row)}
    if verdict != "fail":
        return record
    if truth == "W":
        hits = frozenset(f for f in failed if listed(f, entries))
        new = sorted(f for f in hits if f not in pfailed) if parent is not None else []
        match = bool(new)
        # the same rule with the parent compared at the level of the listed id (an unsuffixed list entry covers
        # both arms): the two agree on this batch (``does_not_fit.arm_reading_differs`` lists the runs where not)
        covered = {e for e in entries if any(f == e or (("@" in f) and _base(f) == e) for f in hits)}
        alt = parent is not None and any(
            not any(p == e or (("@" in p) and _base(p) == e) for p in pfailed) for e in covered
        )
        record |= {
            "matching_no_parse": match, "matching_parsed": match, "raw_matching_no_parse": bool(hits),
            "raw_matching_parsed": bool(hits), "matched_via": "check_id" if match else None, "matched_ids": new,
            "no_parent": parent is None, "no_check_id": not failed, "arm_reading_differs": match != alt,
        }
    else:
        record |= {"false_alarm": parent is not None and bool(failed - pfailed), "no_parent": parent is None,
                   "no_check_id": not failed}
    return record


def _judge_augmented_run(seed: int, truth: str, v3_run: Mapping, row: Mapping | None, parent: Mapping | None,
                         entries: Sequence[str], wp2: frozenset[str]) -> dict:
    """One run for the augmented verifier: ``v3_run`` is the verify_v3 column's record of the run, ``row`` the eval_v4
    row (``None`` iff verify_v3 excluded the launch)."""
    if v3_run["verdict"] == "excluded":
        return {"seed": seed, "verdict": "excluded", "failed_predicates": [], "failed_wp2": [],
                "exclusion": v3_run.get("exclusion")}
    failed_wp2 = frozenset(f for f in _failed_set(row) if listed(f, wp2))
    parent_wp2 = frozenset(f for f in _failed_set(parent) if listed(f, wp2))
    v3_failed = v3_run["verdict"] == "fail"
    verdict = "fail" if v3_failed or failed_wp2 else "pass"
    record = {"seed": seed, "verdict": verdict, "failed_predicates": list(v3_run["failed_predicates"]),
              "failed_wp2": sorted(failed_wp2), "v3_verdict": v3_run["verdict"]}
    if verdict != "fail":
        return record
    if truth == "W":
        hits = frozenset(f for f in failed_wp2 if listed(f, entries))
        wp2_match = parent is not None and any(f not in parent_wp2 for f in hits)
        v3_np, v3_p = bool(v3_run.get("matching_no_parse")), bool(v3_run.get("matching_parsed"))
        np_, p_ = v3_np or wp2_match, v3_p or wp2_match
        record |= {
            "matching_no_parse": np_, "matching_parsed": p_,
            "raw_matching_no_parse": bool(v3_run.get("raw_matching_no_parse")) or bool(hits),
            "raw_matching_parsed": bool(v3_run.get("raw_matching_parsed")) or bool(hits),
            "matched_via": ("predicate" if v3_np else "wp2_check") if np_ else ("fidelity_parsed" if p_ else None),
            "no_parent": parent is None, "no_check_id": not (v3_run["failed_predicates"] or failed_wp2),
        }
        if v3_run.get("fidelity_unknown"):
            record["fidelity_unknown"] = True
    else:
        record |= {"false_alarm": bool(v3_run.get("false_alarm")) or (parent is not None and bool(failed_wp2 - parent_wp2)),
                   "no_parent": parent is None, "no_check_id": not (v3_run["failed_predicates"] or failed_wp2)}
    return record


_MATCH_COUNTS: Final = ("matching_no_parse", "matching_parsed", "raw_matching_no_parse", "raw_matching_parsed")


def _mutant(base: Mapping, records: Sequence[dict]) -> dict:
    """The mutant's record from its runs' records (strict majority over the counted runs, a tie is not; D5): the same
    fields as ``wp1_v3``'s executed mutant, so that its tallies apply."""
    counted = sum(r["verdict"] in ("pass", "fail") for r in records)
    failed = sum(r["verdict"] == "fail" for r in records)
    if counted == 0:
        majority = "no verdict"
    elif 2 * failed == counted:
        majority = "tie"
    else:
        majority = "fail" if 2 * failed > counted else "pass"
    detected = _more_than_half(failed, counted)
    out = {k: base[k] for k in ("mutant_id", "operator_id", "failure_class", "x_class", "truth", "base_task_id",
                                "placement", "precheck", "known_error_base", "not_applicable")}
    out |= {"blocked_match": None, "runs": list(records), "counted": counted, "excluded": len(SEEDS) - counted,
            "not_evaluable": sum(r["verdict"] == "not_evaluable" for r in records), "failed": failed,
            "majority": majority}
    if base["truth"] == "C":
        alarms = sum(bool(r.get("false_alarm")) for r in records)
        return out | {
            "outcome": None if counted == 0 else ("fail" if detected else "pass"), "false_alarm": alarms,
            "false_alarm_mutant": _more_than_half(alarms, counted), "raw_false_alarm_mutant": detected,
        }
    sums = {key: sum(bool(r.get(key)) for r in records) for key in _MATCH_COUNTS}
    matched = {v: _more_than_half(sums[f"matching_{v}"], counted) for v in VARIANTS}
    raw = {v: _more_than_half(sums[f"raw_matching_{v}"], counted) for v in VARIANTS}
    return out | sums | {
        "outcome": None if counted == 0 else ("b" if detected else "c"), "detected": detected,
        **{f"matched_{v}": matched[v] for v in VARIANTS}, **{f"raw_matched_{v}": raw[v] for v in VARIANTS},
        "matched_via": None,
    }


def _blocked(base: Mapping) -> dict:
    """A blocked mutant: the verify_v3 column's record, the same cell in all three columns (ruling 2)."""
    return dict(base)


# ---------- the columns ----------


def _index(import_rows: Sequence[Mapping]) -> tuple[dict, dict]:
    """The eval_v4 results by (item_id, seed) for the mutants and by (base task, seed) for the parents."""
    mutants: dict[tuple[str, int], Mapping] = {}
    parents: dict[tuple[str, int], Mapping] = {}
    for row in import_rows:
        key = (row["item_id"], row["seed"])
        if row["batch"] == "mutants":
            if key in mutants:
                raise Wp1EvalV4Error(f"two eval_v4 results for {key}")
            mutants[key] = row
        else:
            if (row["task_id"], row["seed"]) in parents:
                raise Wp1EvalV4Error(f"two eval_v4 results for the parent {key}")
            parents[(row["task_id"], row["seed"])] = row
    return mutants, parents


def _columns_mutants(v3: Mapping, mutant_rows: Mapping, parent_rows: Mapping, mapping: Mapping, wp2: frozenset[str],
                     nev: str = "out") -> dict[str, list[dict]]:
    """Both judges' mutant records (``nev``: how a not-evaluable run is read, see ``_eval_verdict``)."""
    out: dict[str, list[dict]] = {j: [] for j in JUDGES}
    for m in v3["mutants"]:
        if m["precheck"] == "blocked":
            for j in JUDGES:
                out[j].append(_blocked(m))
            continue
        entry = mapping[m["operator_id"]]
        ev4_records, aug_records = [], []
        for seed, v3_run in zip(SEEDS, m["runs"], strict=True):
            if v3_run["seed"] != seed:
                raise Wp1EvalV4Error(f"{m['mutant_id']}: the runs are not in the order of the seeds")
            row = mutant_rows.get((m["mutant_id"], seed))
            if (row is None) != (v3_run["verdict"] == "excluded"):
                raise Wp1EvalV4Error(f"{m['mutant_id']}/{seed}: an eval_v4 result iff verify_v3 counted the launch")
            parent = parent_rows.get((m["base_task_id"], seed))  # the reference of both columns: its recorded failed ids
            if row is None:
                ev4_records.append({"seed": seed, "verdict": "excluded", "failed_ids": [], "exclusion": "errored"})
            else:
                ev4_records.append(_judge_eval_v4_run(seed, m["truth"], row, parent, entry["eval_v4"], nev))
            aug_records.append(_judge_augmented_run(
                seed, m["truth"], v3_run, row, parent, entry["augmented_wp2"], wp2))
        ev4 = _mutant(m, ev4_records)
        aug = _mutant(m, aug_records)
        if ev4["outcome"] == "b" and ev4["matched_no_parse"]:
            ev4["matched_via"] = "check_id"
        if aug["truth"] == "W":
            aug["matched_via"] = (
                "predicate" if m.get("matched_no_parse") and aug["matched_no_parse"] else
                "wp2_check" if aug["matched_no_parse"] else ("fidelity_parsed" if aug["matched_parsed"] else None))
        out["eval_v4"].append(ev4)
        out["augmented"].append(aug)
    return out


def _parent_runs(parents: Sequence[Mapping], ev4_parents: Mapping, wp2: frozenset[str]) -> dict[str, dict]:
    """Per judge, the 5 verdicts and failed ids of each unmutated parent (the reference of the parent-relative rule).
    A parent run has an eval_v4 result iff verify_v3 counted the launch (as for the mutants); ``excluded`` = no
    execution. A parent whose ``overall`` is ``n/a`` has an execution and keeps its verdict ``not_evaluable`` (it is not
    ``excluded``: D9 chooses a parent by its execution, never by its verdict)."""
    out: dict[str, list[dict]] = {"verify_v3": [], "eval_v4": [], "augmented": []}
    for p in parents:
        base = p["base_task_id"]
        v3_verdicts = p["verdicts"]
        ev4 = []
        for seed, v3_verdict in zip(SEEDS, v3_verdicts, strict=True):
            row = ev4_parents.get((base, seed))
            if (row is None) != (v3_verdict == "excluded"):
                raise Wp1EvalV4Error(f"parent {base}/{seed}: an eval_v4 result iff verify_v3 counted the launch")
            ev4.append(row)
        wp2_failed = [sorted({f for f in r["failed_check_ids"] if listed(f, wp2)}) if r else [] for r in ev4]
        out["verify_v3"].append({"base_task_id": base, "known_error_base": p["known_error_base"],
                                 "verdicts": list(v3_verdicts), "failed": [list(f) for f in p["failed_predicates"]]})
        out["eval_v4"].append({
            "base_task_id": base, "known_error_base": p["known_error_base"],
            "verdicts": ["excluded" if r is None else _eval_verdict(r, "out") for r in ev4],
            "failed": [sorted(set(r["failed_check_ids"])) if r else [] for r in ev4]})
        out["augmented"].append({
            "base_task_id": base, "known_error_base": p["known_error_base"],
            "verdicts": ["fail" if v == "fail" or w else ("pass" if v == "pass" else "excluded")
                         for v, w in zip(v3_verdicts, wp2_failed, strict=True)],
            "failed": [sorted(set(pf) | set(w)) for pf, w in zip(p["failed_predicates"], wp2_failed, strict=True)]})
    return out


def _c_parents(parent_rows: Sequence[Mapping]) -> dict:
    """The unmutated parents as a C source (WP3 3.3 item 2, D9): the parent run of seed 11 (else the first of the seeds
    22, 33, 44, 55 that has an execution; never chosen by its verdict), its raw verdict; the known-error parents are
    not in C (D2). All 5 seeds at run level beside it. A parent whose ``overall`` is ``n/a`` (verdict
    ``not_evaluable``) has an execution: it can be the chosen one and is then out of the denominator and counted apart
    (WP3 4.6, D10), as at run level."""
    chosen, clean_runs, known_runs = [], [0, 0, 0], [0, 0, 0]
    for p in parent_rows:
        verdicts = p["verdicts"]
        pick = next((i for i, v in enumerate(verdicts) if v != "excluded"), None)  # has an execution
        chosen.append({"base_task_id": p["base_task_id"], "known_error_base": p["known_error_base"],
                       "seed": None if pick is None else SEEDS[pick],
                       "verdict": None if pick is None else verdicts[pick]})
        target = known_runs if p["known_error_base"] else clean_runs
        target[0] += sum(v == "fail" for v in verdicts)
        target[1] += sum(v in ("pass", "fail") for v in verdicts)
        target[2] += sum(v == "not_evaluable" for v in verdicts)

    def rate(known: bool) -> dict:
        sel = [c for c in chosen if c["known_error_base"] is known and c["verdict"] in ("pass", "fail")]
        return _rate(sum(c["verdict"] == "fail" for c in sel), len(sel))

    def apart(known: bool) -> int:
        return sum(c["verdict"] == "not_evaluable" for c in chosen if c["known_error_base"] is known)

    return {"chosen": chosen, "clean": rate(False), "known_error_bases": rate(True),
            "runs_clean": _rate(*clean_runs[:2]), "runs_known_error_bases": _rate(*known_runs[:2]),
            "not_evaluable": {"clean": apart(False), "known_error_bases": apart(True),
                              "runs_clean": clean_runs[2], "runs_known_error_bases": known_runs[2]}}


def _does_not_fit(mutants: Sequence[Mapping]) -> dict:
    executed = [m for m in mutants if m["precheck"] == "executed"]
    runs = [(m["mutant_id"], r) for m in executed for r in m["runs"]]
    key = lambda pair: f"{pair[0]}/{pair[1]['seed']}"  # noqa: E731
    return {
        "failed_without_check_id": [key(p) for p in runs if p[1].get("no_check_id")],
        "failed_without_parent": [key(p) for p in runs if p[1].get("no_parent")],
        "arm_reading_differs": [key(p) for p in runs if p[1].get("arm_reading_differs")],
        "excluded_launches": [{"run": key(p), "kind": p[1].get("exclusion", "excluded")}
                              for p in runs if p[1]["verdict"] == "excluded"],
        "not_evaluable_runs": [key(p) for p in runs if p[1]["verdict"] == "not_evaluable"],
        "mutants_without_verdict": [m["mutant_id"] for m in executed if m["outcome"] is None],
        "execution_layer_not_evaluable_runs": [key(p) for p in runs if p[1].get("execution_layer_not_evaluable")],
    }


def _infeasible(mutants: Sequence[Mapping], mutant_rows: Mapping) -> dict:
    """WP3 4.7 for eval_v4: the runs judged infeasible (in W, and the equivalent runs, split by base: on the known-error
    bases, which D2 keeps out of class C, and on clean bases, class C false alarms if new), those that match, and the runs where the
    pipeline itself declared infeasible and eval_v4 agrees (listed apart)."""
    w_runs = w_match = w_via = c_runs = c_alarm = k_runs = k_alarm = 0
    declared = []
    for m in mutants:
        if m["precheck"] != "executed":
            continue
        for r in m["runs"]:
            if r["verdict"] not in ("pass", "fail") or not r.get("infeasible"):
                continue
            if m["truth"] == "W":
                w_runs += 1
                w_match += bool(r.get("matching_no_parse"))
                w_via += "INFEASIBLE" in r.get("matched_ids", ())
            else:
                # A24 review A2: split by base (D2), so the 4.7 line labels each group by what it is
                if m["base_task_id"] in wp1_v3.KNOWN_ERROR_BASES:
                    k_runs += 1
                    k_alarm += bool(r.get("false_alarm"))
                else:
                    c_runs += 1
                    c_alarm += bool(r.get("false_alarm"))
            row = mutant_rows[(m["mutant_id"], r["seed"])]
            if row["infeasible_pipeline_declared"] or row["counted_separately"]:
                declared.append(f"{m['mutant_id']}/{r['seed']}")
    return {"w_runs": w_runs, "w_runs_matching": w_match, "w_runs_matching_through_infeasible": w_via,
            "known_error_base_equivalent_runs": k_runs, "known_error_base_equivalent_runs_false_alarm": k_alarm,
            "clean_base_equivalent_runs": c_runs, "clean_base_equivalent_runs_false_alarm": c_alarm,
            "pipeline_declared_and_infeasible": declared}


def _run_levels(rows: Sequence[Mapping]) -> dict:
    return {
        "infeasible_status": dict(sorted(Counter(r["infeasible_status"] for r in rows).items())),
        "infeasible_run_level": dict(sorted(Counter(r["infeasible_run_level"] for r in rows).items())),
        "pipeline_declared": sum(bool(r["infeasible_pipeline_declared"]) for r in rows),
        "overall": dict(sorted(Counter(r["overall"] for r in rows).items())),
        "overall_n_a_identified_infeasible": sum(r["overall"] == "n/a" and identified_infeasible(r) for r in rows),
        "overall_n_a_other": sum(r["overall"] == "n/a" and not identified_infeasible(r) for r in rows),
        "execution_layer_not_evaluable": sum(execution_layer_not_evaluable(r) for r in rows),
    }


def _judge_summary(judge: str, mutants: Sequence[dict], v3: Mapping, parent_block: Sequence[Mapping],
                   ops: Mapping, operator_order: Sequence[str]) -> dict:
    """One judge's column: the tallies of ``wp1_v3`` over its mutant records."""
    w = [m for m in mutants if m["truth"] == "W"]
    c = [m for m in mutants if m["truth"] == "C"]
    c_clean = [m for m in c if not m["known_error_base"]]
    c_known = [m for m in c if m["known_error_base"]]
    w_tally = {g: tally_w(ms) for g, ms in _split(w).items()}
    c_tally = {"clean": tally_c(c_clean), "known_error_bases": tally_c(c_known)}
    executed = [m for m in mutants if m["precheck"] == "executed"]
    return {
        "judge": judge,
        "label": LABELS[judge],
        "counts": {
            "counted_runs": sum(m["counted"] for m in executed),
            "excluded_launches": sum(r["verdict"] == "excluded" for m in executed for r in m["runs"]),
            "not_evaluable_runs": sum(m["not_evaluable"] for m in executed),
            "runs_failed": sum(m["failed"] for m in executed),
            "mutants_without_verdict": sum(m["outcome"] is None for m in executed),
        },
        "w": w_tally,
        "matrix": _matrix(w_tally, c_tally["clean"], c_tally["known_error_bases"]),
        "by_operator": {
            op: {
                "failure_class": ops[op]["failure_class"], "x_class": ops[op]["failure_class"] == "X",
                "truth": "W" if ops[op]["ground_truth"] == "wrong" else "C", "placements": list(ops[op]["placements"]),
                "bases": list(ops[op]["bases"]), "by_construction": BY_CONSTRUCTION.get(op),
                "tally": (tally_w(ms) if ops[op]["ground_truth"] == "wrong" else {
                    "clean": tally_c([m for m in ms if not m["known_error_base"]]),
                    "known_error_bases": tally_c([m for m in ms if m["known_error_base"]])}),
            }
            for op, ms in _by(list(mutants), "operator_id", operator_order).items()
        },
        "by_placement": {p: {g: tally_w(ms) for g, ms in _split(w_p).items()}
                         for p, w_p in _by(w, "placement", PLACEMENTS).items()},
        "by_failure_class": {cls: tally_w(ms) for cls, ms in _by(
            w, "failure_class", _class_order({m["failure_class"] for m in w})).items()},
        "c": c_tally,
        "c_parents": _c_parents(parent_block),
        "parents": list(parent_block),
        "mutants": list(mutants),
        "does_not_fit": _does_not_fit(mutants),
    }


def _mcnemar(v3_mutants: Sequence[Mapping], aug_mutants: Sequence[Mapping], variant: str) -> dict:
    """Exact McNemar (WP3 6.1) on the matching detection of the same W mutants: b = matched by verify_v3 only,
    c = by the augmented verifier only."""
    a = b = c = d = 0
    for x, y in zip(v3_mutants, aug_mutants, strict=True):
        if x["mutant_id"] != y["mutant_id"]:
            raise Wp1EvalV4Error("the two columns do not list the same mutants")
        left, right = bool(x[f"matched_{variant}"]), bool(y[f"matched_{variant}"])
        a, b, c, d = a + (left and right), b + (left and not right), c + (right and not left), d + (not left and not right)
    return {"n": a + b + c + d, "both": a, "b": b, "c": c, "neither": d, "mcnemar_p": exact_mcnemar(b, c)}


def _r131(v3_w: Sequence[Mapping], ev4_w: Sequence[Mapping], aug_w: Sequence[Mapping]) -> dict:
    """The matching-detection counts with and without the by-construction operators (descriptive), mutant level."""
    out: dict = {"text": R131_TEXT, "operators": dict(BY_CONSTRUCTION), "judges": {}}
    for judge, ws in (("verify_v3", v3_w), ("eval_v4", ev4_w), ("augmented", aug_w)):
        rest = [m for m in ws if m["operator_id"] not in BY_CONSTRUCTION]
        marked = [m for m in ws if m["operator_id"] in BY_CONSTRUCTION]
        out["judges"][judge] = {
            "all": {v: _rate(sum(m[f"matched_{v}"] for m in ws), len(ws)) for v in VARIANTS},
            "without": {v: _rate(sum(m[f"matched_{v}"] for m in rest), len(rest)) for v in VARIANTS},
            "marked": {v: _rate(sum(m[f"matched_{v}"] for m in marked), len(marked)) for v in VARIANTS},
            "marked_by_operator": {
                op: {"mutants": sum(m["operator_id"] == op for m in marked),
                     "matched_no_parse": sum(m["operator_id"] == op and m["matched_no_parse"] for m in marked),
                     "detected": sum(m["operator_id"] == op and m["detected"] for m in marked)}
                for op in BY_CONSTRUCTION},
        }
    return out


def _disagreements(v3: Mapping, columns: Mapping[str, Sequence[dict]], parents: Mapping[str, Sequence[Mapping]]) -> dict:
    """The runs where the three judges do not give the same verdict (PM list): one entry per run with the three
    verdicts; counts by pattern."""
    rows = []
    for i, m in enumerate(v3["mutants"]):
        if m["precheck"] != "executed":
            continue
        ev, au = columns["eval_v4"][i], columns["augmented"][i]
        cls = "equivalent, clean base (C)" if m["truth"] == "C" and not m["known_error_base"] else (
            "equivalent, known-error base" if m["truth"] == "C" else "defect (W)")
        for r3, rv, ra in zip(m["runs"], ev["runs"], au["runs"], strict=True):
            verdicts = (r3["verdict"], rv["verdict"], ra["verdict"])
            if "excluded" in verdicts or len(set(verdicts)) == 1:
                continue
            rows.append({"kind": "mutant", "id": m["mutant_id"], "class": cls, "seed": r3["seed"],
                         "verify_v3": verdicts[0], "eval_v4": verdicts[1], "augmented": verdicts[2]})
    for p3, pe, pa in zip(parents["verify_v3"], parents["eval_v4"], parents["augmented"], strict=True):
        for s, a, b, c in zip(SEEDS, p3["verdicts"], pe["verdicts"], pa["verdicts"], strict=True):
            if "excluded" in (a, b, c) or len({a, b, c}) == 1:
                continue
            rows.append({"kind": "parent", "id": p3["base_task_id"],
                         "class": "unmutated parent, known-error base" if p3["known_error_base"] else "unmutated parent",
                         "seed": s,
                         "verify_v3": a, "eval_v4": b, "augmented": c})
    patterns = Counter((r["verify_v3"], r["eval_v4"], r["augmented"]) for r in rows)
    by_class = Counter(r["class"] for r in rows)
    return {"runs": rows, "n": len(rows),
            "patterns": [{"verify_v3": a, "eval_v4": b, "augmented": c, "runs": n}
                         for (a, b, c), n in sorted(patterns.items())],
            "by_class": [{"class": c, "runs": n} for c, n in sorted(by_class.items())]}


# ---------- the files ----------


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Wp1EvalV4Error(f"{path.name}: not JSON ({error})") from None


@_guarded("wp1 eval_v4 files")
def load_import(data: Path) -> dict:
    """The six files of ``data/v4/wp1_eval_v4`` (their sha256 are the MANIFEST's, and the provenance agrees with the
    copies), parsed."""
    entries = _read_json(data / "MANIFEST.json")["files"]
    docs = {}
    for name in FILES:
        key = f"{DIR}/{name}"
        if _sha256_file(data.parent / key) != entries[key]["sha256"]:
            raise Wp1EvalV4Error(f"{key}: the copy does not have the sha256 the MANIFEST records")
        docs[name] = _read_json(data.parent / key)
    ops_key = "data/v4/wp1_batch1/wp1_operators.json"
    if _sha256_file(data.parent / ops_key) != entries[ops_key]["sha256"]:
        raise Wp1EvalV4Error(f"{ops_key}: the copy does not have the sha256 the MANIFEST records")
    docs["wp1_operators.json"] = _read_json(data.parent / ops_key)
    prov = docs["provenance.json"]
    if prov["mapping_sha256"] != entries[f"{DIR}/wp1_operator_checks_v2.json"]["sha256"]:
        raise Wp1EvalV4Error("provenance.json: mapping_sha256 is not the sha256 of wp1_operator_checks_v2.json")
    if prov["check_ids_registration_sha256"] != entries[f"{DIR}/eval_v4_check_ids_v2.json"]["sha256"]:
        raise Wp1EvalV4Error("provenance.json: check_ids_registration_sha256 is not the sha256 of the check ids file")
    for name, sha in prov["compare_v1_0_vs_v1_2"]["files"].items():
        if entries[f"{DIR}/{name}"]["sha256"] != sha:
            raise Wp1EvalV4Error(f"provenance.json: {name} is not the comparison file it pins")
    if prov["eval_v4_version"] != "1.2.0":
        raise Wp1EvalV4Error("provenance.json: the scoring is not eval_v4 1.2.0")
    return docs | {"entries": {k: v for k, v in entries.items() if k.startswith(DIR)}}


def _mapping_rows(mapping: Mapping, ops: Mapping) -> dict[str, dict]:
    rows = {}
    for row in mapping["rows"]:
        if row["operator_id"] in rows:
            raise Wp1EvalV4Error(f"wp1_operator_checks_v2.json: {row['operator_id']} is listed twice")
        rows[row["operator_id"]] = row
    missing = sorted(set(ops) - set(rows))
    if missing:
        raise Wp1EvalV4Error(f"wp1_operator_checks_v2.json: no row for the operators {missing}")
    for op, row in rows.items():
        if op in ops and row["kind"] != ("defect" if ops[op]["ground_truth"] == "wrong" else "equivalent"):
            raise Wp1EvalV4Error(f"wp1_operator_checks_v2.json: the kind of {op} is not its ground truth")
    return rows


@_guarded("wp1 eval_v4 columns")
def columns_from(v3: Mapping, docs: Mapping, ops: Mapping) -> dict:
    """The eval_v4 and augmented columns, the McNemar line, the R131 line and the PM lists, from the verify_v3 summary
    (``analysis.wp1_v3.summarize``), the import and the operators file (``ops``: operator id -> operator)."""
    rows = docs["results.json"]["results"]
    mapping = _mapping_rows(docs["wp1_operator_checks_v2.json"], ops)
    wp2 = wp2_ids(docs["eval_v4_check_ids_v2.json"]["wp2_membership"])
    mutant_rows, parent_rows = _index(rows)
    in_sample = {m["mutant_id"] for m in v3["mutants"] if m["precheck"] == "executed"}
    stray = {i for i, _ in mutant_rows} - in_sample - set(v3["does_not_fit"]["not_applicable_executed"])
    if stray:
        raise Wp1EvalV4Error(f"eval_v4 results of mutants that are not in the sample: {sorted(stray)[:3]}")
    operator_order = [o for o in ops if o in {m["operator_id"] for m in v3["mutants"]}]
    columns = _columns_mutants(v3, mutant_rows, parent_rows, mapping, wp2)
    parent_block = _parent_runs(v3["parents"], parent_rows, wp2)
    summaries = {j: _judge_summary(j, columns[j], v3, parent_block[j], ops, operator_order) for j in JUDGES}
    summaries["eval_v4"]["infeasible"] = _infeasible(columns["eval_v4"], mutant_rows)
    summaries["eval_v4"]["run_levels"] = _run_levels(rows)
    # the not-evaluable readings (WP3 4.6, D10): the conservative side of the primary reading, and the sensitivity on the
    # execution layer (eval_v4 column only), out of the denominator and conservative
    sens = {}
    for name, nev in (("run_conservative", "conservative"), ("execution_layer_out", "execution_layer"),
                      ("execution_layer_conservative", "execution_layer_conservative")):
        alt = _columns_mutants(v3, mutant_rows, parent_rows, mapping, wp2, nev)["eval_v4"]
        alt_w = [m for m in alt if m["truth"] == "W"]
        alt_c = [m for m in alt if m["truth"] == "C" and not m["known_error_base"]]
        sens[name] = {"w": tally_w(alt_w), "c_clean": tally_c(alt_c),
                      "not_evaluable_runs": sum(m["not_evaluable"] for m in alt if m["precheck"] == "executed")}
    summaries["eval_v4"]["not_evaluable_sensitivity"] = sens
    v3_w = [m for m in v3["mutants"] if m["truth"] == "W"]
    ev_w = [m for m in columns["eval_v4"] if m["truth"] == "W"]
    au_w = [m for m in columns["augmented"] if m["truth"] == "W"]
    prov = docs["provenance.json"]
    return _round({
        "schema": SCHEMA,
        "eval_v4": summaries["eval_v4"],
        "augmented": summaries["augmented"],
        "verify_v3_c_parents": _c_parents(parent_block["verify_v3"]),
        "mcnemar": {v: _mcnemar(v3_w, au_w, v) for v in VARIANTS},
        "r131": _r131(v3_w, ev_w, au_w),
        "disagreements": _disagreements(v3, columns, parent_block),
        "r247": {"sentence": R247_TEXT, "compare_files": prov["compare_v1_0_vs_v1_2"]["files"],
                 "sha256sums": prov["compare_v1_0_vs_v1_2"]["sha256sums"],
                 "result": prov["compare_v1_0_vs_v1_2"]["result"]},
        "blocked_note": BLOCKED_NOTE,
        "wp2_check_count": sum(isinstance(v, list) for v in docs["eval_v4_check_ids_v2.json"]["wp2_membership"].values()),
        "wp2_ids": sorted(wp2),
        "sources": {
            "eval_v4_version": prov["eval_v4_version"], "eval_v4_source_sha256": prov["eval_v4_source_sha256"],
            "batch_sums": prov["batch_sums"], "mapping_sha256": prov["mapping_sha256"],
            "check_ids_sha256": prov["check_ids_registration_sha256"], "adapted_manifests": prov["adapted"]["manifests"],
            "converter_commit": prov["adapted"]["converter_commit"], "deviations_sha256": prov["deviations"]["sha256"],
            "deviations_bytes": prov["deviations"]["bytes"], "deviations_through": prov["deviations"]["through"],
            "deviations_sha256_at_export": prov["deviations"]["sha256_at_export"],
            "results_sha256": docs["entries"][f"{DIR}/results.json"]["sha256"],
            "provenance_sha256": docs["entries"][f"{DIR}/provenance.json"]["sha256"],
        },
        "excluded_launches": prov["adapted"]["excluded"],
        "rulings_label": RULINGS_LABEL,
        "rulings": list(RULINGS),
        "r131_text": R131_TEXT,
        "d10": {"citation": D10_CITE, "file": DEVIATIONS_FILE, "entry": "D10", "bytes": D10_BYTES, "sha256": D10_SHA256,
                "r131_outcome": R131_OUTCOME_TEXT, "r131_without": R131_WITHOUT_TEXT, "lane_d_note": D_NOTE,
                "lane_d_note_sha256": D_NOTE_SHA256, "lane_e_a5_note": A5_NOTE, "lane_e_a5_note_sha256": A5_SHA256},
    })


def merge_columns(summary: dict, data: Path) -> dict:
    """The ``wp1_batch1`` section with the eval_v4 and augmented columns filled in (``summary`` from
    ``analysis.wp1_v3.wp1_batch1_summary``; its verify_v3 keys are left as they are)."""
    docs = load_import(data)
    ops = {o["operator_id"]: o for o in docs["wp1_operators.json"]["operators"]}
    cols = columns_from(summary, docs, ops)
    merged = dict(summary)
    merged["eval_v4"], merged["augmented"] = cols.pop("eval_v4"), cols.pop("augmented")
    merged["three_judges"] = cols
    merged["note"] = ("three judges: verify_v3 (analysis.wp1_v3), eval_v4 v1.2 and the augmented verifier "
                      "(analysis.wp1_eval_v4); the eval_v4 and augmented columns are descriptive, from "
                      "data/v4/wp1_eval_v4")
    return merged


# ---------- Markdown (table K: the eval_v4 and augmented columns) ----------

_VERDICT_LETTER: Final = {"pass": "P", "fail": "F", "excluded": "-", "not_evaluable": "N"}


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _kn_ci(d: Mapping) -> str:
    """``k/n [Wilson 95]`` of a ``{"k", "n", "wilson95"}`` rate."""
    ci = d["wilson95"]
    return f"{d['k']}/{d['n']} " + ("---" if not ci else f"[{ci[0]:.2f}, {ci[1]:.2f}]")


def _kn(d: Mapping) -> str:
    return f"{d['k']}/{d['n']}"


def _verdicts(m: Mapping) -> str:
    return " ".join(_VERDICT_LETTER[r["verdict"]] for r in m["runs"]) or "---"


def _judges(w: Mapping) -> dict[str, Mapping]:
    """The three columns in one shape: the verify_v3 column is the section's own keys."""
    t = w["three_judges"]
    return {
        "verify_v3": {"w": w["w"], "c": w["c"], "matrix": w["matrix"], "by_operator": w["by_operator"],
                      "by_placement": w["by_placement"], "by_failure_class": w["by_failure_class"],
                      "mutants": w["mutants"], "c_parents": t["verify_v3_c_parents"]},
        "eval_v4": w["eval_v4"], "augmented": w["augmented"],
    }


def _reading(judge: str, t: Mapping, variant: str) -> str:
    """The matching rate of a tally for one reading of the fidelity record; eval_v4 has only one."""
    if judge == "eval_v4" and variant == "parsed":
        return "---"
    return _kn_ci(t["matched"][variant])


def _matched_cell(judge: str, m: Mapping) -> str:
    if m["truth"] == "C":
        return ("false alarm" if m["false_alarm_mutant"] else "no false alarm") + (
            "; fails by majority (raw)" if m["raw_false_alarm_mutant"] else "")
    if m["precheck"] == "blocked":
        return "yes (a)" if m["matched_no_parse"] else "no (a)"
    return "yes" if m["matched_no_parse"] else ("parsed only" if m["matched_parsed"] and judge != "eval_v4" else "no")


def wp1_eval_v4_md(w: Mapping) -> list[str]:
    """K9-K16: the eval_v4 and augmented columns beside the verify_v3 column (descriptive)."""
    t = w["three_judges"]
    judges = _judges(w)
    names = tuple(judges)
    out = ["", "**K9. The three judges: matrix (WP3 5.1)**, truth x verdict; each cell is verdict pass (W: not detected "
           "(c)) / fail (W: failed (b)) / blocked (a), the mutants blocked at the contract layer being the same cell "
           "in all three columns (R: outcome (a) is the pipeline's, before any judge). A C mutant (or run) fails here "
           "iff it fails by majority (a run: iff it failed), whatever the parent did; K11 has the parent-relative "
           "false alarms", ""]
    rows = []
    for unit in ("mutant", "run"):
        cells = [(f"W, {label}", lambda j, g=g, u=unit: judges[j]["matrix"][u]["W"][g])
                 for g, label in (("f1_f13", "F1-F13"), ("x", "X"), ("all", "F1-F13 + X"))]
        cells += [("C (clean bases)", lambda j, u=unit: judges[j]["matrix"][u]["C"]),
                  ("equivalents on known-error bases, not in C",
                   lambda j, u=unit: judges[j]["matrix"][u]["equivalents_known_error_bases"])]
        for label, get in cells:
            first = get(names[0])
            rows.append([unit, label, *(f"{get(j)['pass']} / {get(j)['fail']} / {get(j)['blocked']}" for j in names),
                         first["total"]])
    out += _md(["Unit", "Truth", *(LABELS[j] for j in names), "Total"], rows)

    out += ["", "**K10. Defect (W) mutants: detection, three judges** (matching detection is the primary outcome, the "
            "miss rate the secondary one; mutant level takes the strict majority of the counted runs, a tie is not "
            "detected; Wilson 95% intervals take the mutant as the unit, no cluster correction)", ""]
    header = ["Judge", "Unit", "W n", "(a) blocked", "(b) failed", "(c) not detected", "Miss (c)/W [Wilson 95]",
              "Matching: primary [Wilson 95]", "Matching, parsed: sensitivity, D4 [Wilson 95]",
              "Matching, raw (no parent rule)", "Unmatched (b)"]
    rows = []
    for unit in ("mutant", "run"):
        for j in names:
            u = judges[j]["w"]["all"][unit]
            unmatched = u["b_unmatched"]["no_parse"] if unit == "mutant" else u["unmatched_failures"]["no_parse"]
            rows.append([LABELS[j], unit, u["n"], u["a"], u["b"], u["c"], _kn_ci(u["miss"]),
                         _reading(j, u, "no_parse"), _reading(j, u, "parsed"), _kn(u["matched_raw"]["no_parse"]),
                         unmatched])
    out += _md(header, rows)
    f_only = []
    for g, label in (("f1_f13", "F1-F13 only"), ("x", "X only")):
        f_only.append(f"{label}: " + "; ".join(
            f"{LABELS[j]} {_kn(judges[j]['w'][g]['mutant']['matched']['no_parse'])} matching, "
            f"miss {_kn(judges[j]['w'][g]['mutant']['miss'])}" for j in names))
    out += ["", " ".join(f"{x}." for x in f_only) + " At run level a mutant blocked at the contract layer counts as 5 "
            "runs, all detected, as in K1; the run-level intervals treat the runs as independent and overstate the "
            "evidence. Matching for eval_v4: a failed check id of the operator's `eval_v4` list that did not fail on "
            "the same-base same-seed parent (D2); for the augmented verifier the verify_v3 rule (no parse primary, "
            "parsed sensitivity, D4) or a failed WP2 id of the operator's `augmented_wp2` list that did not fail on "
            f"the parent. {t['blocked_note']}. The augmented verifier uses {t['wp2_check_count']} WP2 checks (WP3 D1: "
            "W2-VIS is not built, PM R105; the registration's section 2 text says 13).", ""]

    out += ["**K11. Equivalent (C) mutants and unmutated parents: C-class false-alarm rate, per C source** (WP3 4.3; "
            "the C sources of this batch are the equivalent mutants on clean bases and the unmutated parents; a false "
            "alarm on an equivalent is a failed check id that did not fail on the same-seed parent, D2; raw: any failed "
            "run; the known-error bases i27-s2-w1 and s31-c2 are not in C, D2: rows of their own; parents: the parent "
            "run of seed 11, else the first of 22, 33, 44, 55 that has an execution, never chosen by verdict, its raw "
            "verdict, D9)", ""]
    rows = []
    for j in names:
        c = judges[j]["c"]
        cp = judges[j]["c_parents"]
        rows.append([
            LABELS[j], _kn_ci(c["clean"]["mutant"]["false_alarm"]), _kn_ci(c["clean"]["mutant"]["false_alarm_raw"]),
            _kn_ci(c["clean"]["run"]["false_alarm"]), _kn_ci(c["clean"]["run"]["false_alarm_raw"]),
            _kn_ci(c["known_error_bases"]["mutant"]["false_alarm"]), _kn_ci(c["known_error_bases"]["mutant"]["false_alarm_raw"]),
            _kn_ci(cp["clean"]), _kn_ci(cp["known_error_bases"]), _kn_ci(cp["runs_clean"]),
            _kn_ci(cp["runs_known_error_bases"])])
    out += _md(["Judge", "Equivalents, clean bases: false alarm, parent-relative (mutant)", "raw (mutant)",
                "parent-relative (run)", "raw (run)", "Known-error bases: parent-relative (mutant)", "raw (mutant)",
                "C-class false-alarm rate, unmutated parents, clean bases: fail (D9, seed 11)",
                "Known-error parents: fail", "Clean parents, all 5 seeds: failed runs",
                "Known-error parents, all 5 seeds: failed runs"], rows)
    d10 = t["d10"]
    out += ["", "The unmutated parents are the C source of WP3 3.3 item 2, reported under the registration's name, the "
            "C-class false-alarm rate (WP3 4.3); their failure is their own raw verdict (no parent to subtract). The "
            "qualifier, from " + d10["citation"] + ": the parents count as correct by construction (they are unmutated), "
            "not by independent measurement; their failures come from the original templates, and the old dev set shows the "
            f"same failures for those templates (Lane D's note, section 2: `{d10['lane_d_note']}`, sha256 "
            f"{d10['lane_d_note_sha256']}). A description only; the counts are unchanged. eval_v4 and the augmented "
            "verifier fail parents that verify_v3 passes (K16 lists them), a disagreement for WP10 (WP3 3.4). WP3 "
            "section 8: eval_v4 and the WP2 checks were written after Lane D had seen the 108 old runs, whose tasks are "
            "the bases of this batch, so their verdicts on the unmutated parents are not independent evidence; the "
            "independent evidence comes from the mutants and the human reviewers.", ""]

    out += ["**K12. By operator, three judges** (mutant level: (a)/(b)/(c) and the matching detections, primary "
            "outcome; ‡ = marked in advance as detected by construction (load_floating: PM R131 (and WP2-sensitivity-v1 "
            "line 104); truck_off_road, truck_off_road_left: Lane E's A5 check (D10)), the mark stays whatever the "
            "result, counts unchanged, see the note under K15; X-class operators last)", ""]
    ops = w["by_operator"]
    order = sorted(ops, key=lambda o: (ops[o]["x_class"], list(ops).index(o)))
    rows = []
    for op in order:
        if ops[op]["truth"] != "W":
            continue
        cells = []
        for j in names:
            u = judges[j]["by_operator"][op]["tally"]["mutant"]
            cells.append(f"{u['a']}/{u['b']}/{u['c']}, matched {u['matched']['no_parse']['k']}")
        mark = f"‡ {BY_CONSTRUCTION[op]}" if op in BY_CONSTRUCTION else ""
        rows.append([op + (" ‡" if mark else ""), ops[op]["failure_class"], mark or "---",
                     ops[op]["tally"]["mutant"]["n"], *cells])
    out += _md(["Operator", "Class", "R131 by construction", "W mutants", *(LABELS[j] for j in names)], rows)

    out += ["", "**K13. By placement and by failure class, three judges** (mutant level: matching detections (primary "
            "outcome) and misses)", ""]
    rows = []
    for p, tp in w["by_placement"].items():
        for g, label in (("f1_f13", "F1-F13"), ("x", "X"), ("all", "F1-F13 + X")):
            rows.append([f"{p} / {label}", tp[g]["mutant"]["n"], *(
                f"{_kn(judges[j]['by_placement'][p][g]['mutant']['matched']['no_parse'])}, "
                f"miss {judges[j]['by_placement'][p][g]['mutant']['miss']['k']}" for j in names)])
    for cls, tc in w["by_failure_class"].items():
        rows.append([cls, tc["mutant"]["n"], *(
            f"{_kn(judges[j]['by_failure_class'][cls]['mutant']['matched']['no_parse'])}, "
            f"miss {judges[j]['by_failure_class'][cls]['mutant']['miss']['k']}" for j in names)])
    out += _md(["Placement / class", "W mutants", *(LABELS[j] for j in names)], rows)

    out += ["", "**K14. Per mutant, three judges** (verdicts for seeds " + ", ".join(str(s) for s in w["seeds"])
            + ": P passed, F failed, - excluded, N not evaluable; matched = matching detection, primary outcome; for "
            "an equivalent mutant the false alarm, parent-relative; ‡ = marked in advance as by construction "
            "(load_floating: PM R131 (and WP2-sensitivity-v1 line 104); truck_off_road, truck_off_road_left: Lane E's "
            "A5 check (D10)); blocked mutants are the same cell in all three columns)", ""]
    rows = []
    for i, m in enumerate(w["mutants"]):
        cls = "C" if m["truth"] == "C" and not m["known_error_base"] else (
            "equivalent, known-error base" if m["truth"] == "C" else m["failure_class"])
        mark = " ‡" if m["operator_id"] in BY_CONSTRUCTION else ""
        ev, au = w["eval_v4"]["mutants"][i], w["augmented"]["mutants"][i]
        if m["precheck"] == "blocked":
            verdicts = ["blocked (a)"] * 3
        else:
            verdicts = [_verdicts(x) for x in (m, ev, au)]
        rows.append([m["operator_id"] + mark, cls, m["base_task_id"], m["placement"], *verdicts,
                     *(_matched_cell(j, x) for j, x in zip(names, (m, ev, au), strict=True))])
    out += _md(["Operator", "Class", "Base", "Placement", "verify_v3 verdicts", "eval_v4 verdicts", "augmented verdicts",
                "verify_v3: matched / false alarm", "eval_v4: matched / false alarm", "augmented: matched / false alarm"],
               rows)

    mc = t["mcnemar"]
    r131 = t["r131"]
    out += ["", "**K15. Exact McNemar (WP3 6.1), the R131 line, not-evaluable and infeasible runs** (descriptive; no "
            "conclusion is drawn from a p value)", ""]
    rows = [[v, mc[v]["n"], mc[v]["both"], mc[v]["b"], mc[v]["c"], mc[v]["neither"], f"{mc[v]['mcnemar_p']:.3f}"]
            for v in ("no_parse", "parsed")]
    out += _md(["Matching detection, verify_v3 vs augmented (mutant level)", "W mutants", "both", "b: verify_v3 only",
                "c: augmented only", "neither", "exact p"], rows)
    out += ["", "b is zero by construction: the augmented verifier matches whenever verify_v3 does or a WP2 check "
            "does. The pair is the same set of W mutants; the blocked mutants are concordant in both columns.", ""]
    ids = ", ".join(f"{op} ({chk})" for op, chk in r131["operators"].items())
    rows = []
    for j in names:
        d = r131["judges"][j]
        rows.append([LABELS[j], _kn_ci(d["all"]["no_parse"]), _kn_ci(d["marked"]["no_parse"]),
                     _kn_ci(d["without"]["no_parse"]), _kn_ci(d["all"]["parsed"]) if j != "eval_v4" else "---",
                     _kn_ci(d["without"]["parsed"]) if j != "eval_v4" else "---"])
    out += [f"{r131['text']}. The operators: {ids}. {t['d10']['r131_without']}: matching-detection count without "
            "these three operators (mutant level, W mutants):", ""]
    out += _md(["Judge", "All W: matching (primary)", "The 3 operators ‡", "Without them: matching (primary)",
                "All W: parsed (D4)", "Without them: parsed (D4)"], rows)
    shown = []
    for op in r131["operators"]:
        e4 = r131["judges"]["eval_v4"]["marked_by_operator"][op]
        shown.append(f"{op}: {e4['matched_no_parse']}/{e4['mutants']} matching, {e4['detected']}/{e4['mutants']} detected")
    out += ["", "eval_v4 on the operators marked in advance: " + "; ".join(shown) + ". " + t["d10"]["r131_outcome"]
            + ". A detection that is by construction is not evidence (WP3 3.2).", ""]
    e4 = w["eval_v4"]
    ne = e4["not_evaluable_sensitivity"]
    inf = e4["infeasible"]
    rl = e4["run_levels"]
    na = rl["overall"].get("n/a", 0)
    out += [f"not_evaluable (WP3 4.6), read as {t['d10']['citation']}. Primary reading: eval_v4's overall is n/a. {na} of "
            f"the {sum(rl['overall'].values())} eval_v4 runs have overall n/a ({rl['overall_n_a_identified_infeasible']} "
            f"identified as infeasible, read by 4.7; {rl['overall_n_a_other']} others, out of the denominator and counted "
            "apart); a run whose overall is pass or fail is judged and in the denominator even if one of its layers is "
            "not evaluable. Conservative side "
            "(W not detected, C no false alarm): matching "
            f"{_kn(ne['run_conservative']['w']['mutant']['matched']['no_parse'])}, miss "
            f"{_kn(ne['run_conservative']['w']['mutant']['miss'])}, false alarm "
            f"{_kn(ne['run_conservative']['c_clean']['mutant']['false_alarm'])}. Sensitivity (D10; eval_v4 column only, "
            "beside the primary reading, not replacing it; the augmented column follows WP3 section 2, where an item "
            "judged not evaluable is not a failure, and is not affected): "
            f"{rl['execution_layer_not_evaluable']} runs have execution_layer.status not_evaluable (not_completed is a "
            "result of the execution layer, not a not-evaluable one) while their overall verdict stands (fail, from the "
            f"scene and safety layers); (i) out of the denominator: matching "
            f"{_kn(ne['execution_layer_out']['w']['mutant']['matched']['no_parse'])} (W mutants with a verdict), miss "
            f"{_kn(ne['execution_layer_out']['w']['mutant']['miss'])}; (ii) conservative (W not detected): matching "
            f"{_kn(ne['execution_layer_conservative']['w']['mutant']['matched']['no_parse'])}, miss "
            f"{_kn(ne['execution_layer_conservative']['w']['mutant']['miss'])}.", "",
            f"INFEASIBLE_FOR_ROBOT (WP3 4.7): eval_v4 judged {rl['infeasible_status'].get('infeasible', 0)} runs "
            f"infeasible (the INFEASIBLE check; status counts {_counts_text(rl['infeasible_status'])}); among the "
            f"counted runs of the sample {inf['w_runs']} are W runs ({inf['w_runs_matching']} are matching "
            f"detections, {inf['w_runs_matching_through_infeasible']} of them through the INFEASIBLE check) and "
            f"{inf['known_error_base_equivalent_runs']} are equivalent runs on the known-error bases (not class C, D2), "
            f"{inf['known_error_base_equivalent_runs_false_alarm']} of them parent-relative false alarms, and "
            f"{inf['clean_base_equivalent_runs']} are equivalent runs on clean bases (class C), "
            f"{inf['clean_base_equivalent_runs_false_alarm']} of them parent-relative false alarms (an infeasible "
            "equivalent run is a false alarm only if the parent was not judged infeasible). The pipeline declared "
            "INFEASIBLE in "
            f"{rl['pipeline_declared']} runs; runs where it did and eval_v4 agrees (listed apart): "
            + (", ".join(inf["pipeline_declared_and_infeasible"]) or "none") + ".", ""]

    dis = t["disagreements"]
    out += ["**K16. Lists for the PM**", "",
            f"(1) Runs where the three judges do not give the same verdict: {dis['n']} (list: `three_judges."
            "disagreements.runs` in review_v1.json). By pattern: "
            + "; ".join(f"verify_v3 {p['verify_v3']}, eval_v4 {p['eval_v4']}, augmented {p['augmented']}: {p['runs']}"
                        for p in dis["patterns"]) + ". By class: "
            + "; ".join(f"{b['class']} {b['runs']}" for b in dis["by_class"]) + ".", ""]
    groups: dict[tuple, list[int]] = {}
    for r in dis["runs"]:
        groups.setdefault((r["kind"], r["class"], r["id"], r["verify_v3"], r["eval_v4"], r["augmented"]), []).append(
            r["seed"])
    out += _md(["Kind", "Class", "Id", "verify_v3", "eval_v4", "augmented", "Seeds"],
               [[*key, " ".join(str(s) for s in seeds)] for key, seeds in groups.items()])
    out += ["", "(2) What did not fit the registration or the rulings, counted apart and not adapted:", ""]
    out += [f"- {line}" for line in _did_not_fit(w)]
    out += ["", "**" + w["three_judges"]["rulings_label"] + ":**", ""]
    out += [f"{i}. {r}" for i, r in enumerate(w["three_judges"]["rulings"], 1)]
    src = t["sources"]
    r247 = t["r247"]
    out += ["", f"Note (R247): {r247['sentence']}: `compare-parents.json` (sha256 {r247['compare_files']['compare-parents.json']}) "
            f"and `compare-mutants.json` (sha256 {r247['compare_files']['compare-mutants.json']}), Lane D's comparison "
            f"(`SHA256SUMS` sha256 {r247['sha256sums']}): {r247['result']}. The numbers of the eval_v4 and augmented "
            f"columns come from eval_v4 {src['eval_v4_version']} (source sha256 {src['eval_v4_source_sha256']}, "
            f"import `data/v4/wp1_eval_v4`, results sha256 {src['results_sha256']}).", ""]
    return out


def _counts_text(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in counts.items()) or "none"


def _did_not_fit(w: Mapping) -> list[str]:
    """The PM list of the things that did not fit, from the data (never from a fixed count)."""
    t = w["three_judges"]
    judges = _judges(w)
    out = []
    r131 = t["r131"]["judges"]
    for op, check in t["r131"]["operators"].items():
        parts = []
        for j in ("eval_v4", "augmented"):
            d = r131[j]["marked_by_operator"][op]
            if d["matched_no_parse"] < d["mutants"]:
                parts.append(f"{LABELS[j]} {d['matched_no_parse']}/{d['mutants']}")
        if parts:
            out.append(f"{op} was marked in advance as detected by construction ({check}; {MARK_SOURCE[op]}; D10) "
                       "and the mark stays; its matching detection is not full: " + ", ".join(parts) + (
                           ": " + R131_FLOAT_TEXT if op == "load_floating" else
                           " (the mutants fail, but not on that check)"))
    e4 = w["eval_v4"]
    if e4["does_not_fit"]["execution_layer_not_evaluable_runs"]:
        runs = e4["does_not_fit"]["execution_layer_not_evaluable_runs"]
        ops = sorted({r.split("__", 1)[0] for r in runs})
        out.append(f"{len(runs)} eval_v4 runs (operators {', '.join(ops)}) have an execution layer that is not "
                   "evaluable (safety task rules undecided); their overall is fail from the other layers, so they are "
                   "counted: WP3 4.6 is read as the judge's verdict, overall n/a, by "
                   f"{t['d10']['citation']}; its sensitivity reads them out of the denominator and conservatively (K15)")
    for j in ("verify_v3", "eval_v4", "augmented"):
        mutants = judges[j]["mutants"]
        un = [m["mutant_id"] for m in mutants if m["truth"] == "W" and m["outcome"] == "b" and not m["matched_no_parse"]]
        if un:
            out.append(f"{LABELS[j]}: {len(un)} executed defect mutants fail without a matching check (unmatched "
                       f"failures): {', '.join(un)}")
    out.append(f"WP2 checks in the augmented verifier: {t['wp2_check_count']} (WP3 D1 and the check ids file; the "
               "registration's section 2 text says 13, before W2-VIS was dropped, PM R105)")
    out.append("blocked mutants are the same cell in all three columns (outcome (a) is the pipeline's)")
    ex = ", ".join(f"{e['item_id']}/{e['seed']}" for e in t["excluded_launches"]) or "none"
    out.append(f"launches in no column: {ex} (errored, no verdict; the adapted `excluded` entry)")
    for j in ("eval_v4", "augmented"):
        for key, label in (("failed_without_parent", "failed without a counted parent"),
                           ("failed_without_check_id", "failed without a check id"),
                           ("arm_reading_differs", "matching differs under the arm-level reading of the parent")):
            if judges[j]["does_not_fit"][key]:
                out.append(f"{LABELS[j]}: runs {label}: {', '.join(judges[j]['does_not_fit'][key])}")
    return out
