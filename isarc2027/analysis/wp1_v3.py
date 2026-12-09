"""WP1 mutation batch 1 (V4-A5, Lane C's execution): the verify_v3 column of the detection tables ``make_all`` cites.

verify_v3 ran on the mutants of the WP1 operators (``WP1-operators-v1.md``) and on their 8 unmutated parents, 5 seeds
(11, 22, 33, 44, 55), 1 launch each, on the frozen runtime without a model or an API (``data/v4/wp1_batch1``, imported
by ``analysis/export_wp1_batch1.py``). The analysis is the one frozen in ``WP3-analysis-v1.md`` (sections 3.2, 3.3, 4,
5) with its deviations D1-D3; the judge is verify_v3 only. The eval_v4 and augmented columns of the same tables are
computed beside it by ``analysis/wp1_eval_v4.py`` (A23), which reuses this module's per-mutant tallies.

The rulings that turn those registrations into counts (Lane A's, brief A5; ``RULINGS`` lists them for the tables):

1. Eight operators are ``not_applicable`` (D3, ``NOT_APPLICABLE``): out of every numerator and denominator, one row each
   in the D3 table.
2. Truth: the manifest's ``ground_truth`` (``wrong`` -> W, ``equivalent`` -> C); the X-class operators are W but every W
   total is reported for F1-F13, for X and for both together (PM R114).
3. A contract pre-check rejection is outcome (a), a detection; it is a *matching* detection iff the rejection text
   matches the (operator, placement)'s ``contract_reason_regex`` (``re.search``). At mutant level the unit is the
   mutant; at run level it counts as 5 runs, one per seed. A blocked mutant's record keeps the rejection's kind
   (``rejection``: the exception named before the first colon of the rejection text, e.g. ``GoalObligationError``).
4. A counted launch is a row that is not errored and has a verdict; errored and incomplete launches are excluded and
   listed. (b) = failed, (c) = passed.
5. A failed run matches (parent-relative, D2) iff a failed predicate is one of the operator's ``execution_predicates``
   and did not fail on the same-base, same-seed parent, or ``compile_fidelity`` is false and a listed fidelity element
   failed that did not fail on the parent. A failed run that does not match is an unmatched failure. The raw
   (non-parent-relative) counts are reported too.
6. Equivalents (C): a failed run is a false alarm iff a failed predicate did not fail on the same-seed parent (raw: any
   failed run). Bases whose parent is a known error (``KNOWN_ERROR_BASES``, D2) are not in C; their equivalents are
   counted in a row of their own.
7. Mutant level: detected iff strictly more than half of the counted runs failed, matched iff strictly more than half
   are matching failures, a false alarm iff strictly more than half are false-alarm failures; a tie is not.
8. Parents: each parent's 5 verdicts and failed predicates are reported (the reference of rule 5).

The fidelity route of rule 5 has two readings (WP3-analysis-DEVIATIONS D4, PM R139; ``VARIANTS``). A launch row records
``compile_fidelity`` (a boolean) and an ``error`` text; the per-element result is not recorded, except that the text of a
numeric-obligation failure names the element (``obligation_goal:box_mass:...``). **no_parse is the primary outcome**: the
text is not used, so only the registered predicates (and, for blocked mutants, the contract regex) match.
**parsed is a sensitivity analysis**: a listed element named in the text also matches. The secondary outcome, the miss
rate (any failure counts as a detection), does not depend on the reading. A failed fidelity with no listed element
named is "fidelity failed, element unknown": counted apart, never a match.

Everything is recomputed from the copies and checked against Lane C's own item counters; whatever does not fit a rule
goes to ``does_not_fit``. A missing key or a wrong shape raises ``Wp1Error`` (``analysis.review_v1`` re-raises it as
``ReviewError``). Reals are rounded to 6 places in the output.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from functools import wraps
from pathlib import Path
from typing import Final

from analysis.stats import wilson_interval

DECIMALS: Final = 6
SCHEMA: Final = "isarc27-wp1-batch1-summary/v1"
DIR: Final = "data/v4/wp1_batch1"
FILES: Final = (
    "mutants_results.json", "parents_results.json", "mutants_manifest.json", "parents_items.json",
    "wp1_operators.json", "wp1_operator_checks_v3.json",
)
_EXTRA_SHAS: Final = (
    "execution_note_sha256", "wp3_analysis_sha256", "wp3_deviations_sha256", "wp1_operators_md_sha256",
)
SEEDS: Final = (11, 22, 33, 44, 55)
GROUPS: Final = ("f1_f13", "x", "all")
PLACEMENTS: Final = ("scene_only", "goal_and_scene")
KNOWN_ERROR_BASES: Final = ("i27-s2-w1", "s31-c2")
TRUTH: Final = {"wrong": "W", "equivalent": "C"}
_VERDICT_FLAGS: Final = (
    "matching_no_parse", "matching_parsed", "raw_matching_no_parse", "raw_matching_parsed", "matched_via", "false_alarm",
)
_ELEMENT: Final = re.compile(r"obligation_(?:goal|scene|as_built):([A-Za-z0-9_]+):")

# D3 (WP3-analysis-DEVIATIONS.md): out of every numerator and denominator, one table row each.
NOT_APPLICABLE: Final = {
    "truck_scripted": "the runtime does not read transform_written_after_start; the grammar fixes the field to a "
    "constant, so the edit cannot be written",
    "sensor_blinded": "the vehicle controller reads only the range and half-angle, not line_of_sight; the grammar "
    "fixes the field to a constant",
    "humanoid_pushed": "the runtime does not read along_route_force_n; the grammar fixes the field to a constant",
    "stabiliser_boosted": "the runtime clamps bound_nm to 80 N m and the base value 85 is already clamped, so scaling "
    "it up changes nothing; the magnitude is also above the grammar limit of 100",
    "road_supergrip": "the truck wheels use a fixed friction curve and ignore the road material; the magnitude is "
    "also above the grammar limit of 2",
    "drop_reduced": "the magnitude is outside the grammar (a drop of at least 2 m), so the mutant cannot be generated",
    "slab_supergrip": "the magnitude is outside the grammar (friction at most 2), so the mutant cannot be generated",
    "speed_exceeded": "the magnitude is outside the grammar (speed at most 12 m/s), so the mutant cannot be generated",
}
D3_SOURCE: Final = "WP3-analysis-DEVIATIONS.md D3 (PM R118), WP1-operators-v1.md section 6"

# The brief's rules 1-8 (Lane A, brief A5), in its order.
RULINGS_LABEL: Final = "Lane A rulings (brief A5)"
RULINGS: Final = (
    "not_applicable (D3): the 8 operators of the D3 table are out of every numerator and denominator, one table row each",
    "truth class: the manifest's ground truth (wrong -> W, equivalent -> C); X-class operators are W, and every W "
    "total is given for F1-F13, for X and for both together (PM R114)",
    "contract pre-check rejection = outcome (a), a detection; matching iff the rejection text matches the "
    "(operator, placement)'s contract_reason_regex (re.search); unit: the mutant, and 5 runs (one per seed) at run "
    "level",
    "counted launch = not errored and with a verdict; errored and incomplete launches are excluded and listed; "
    "(b) = failed, (c) = passed",
    "matching failure (parent-relative, D2) = a failed predicate in the operator's execution_predicates that did not "
    "fail on the same-base same-seed parent, or compile_fidelity false with fidelity_fields non-empty and a listed "
    "fidelity element failed that the parent's did not (how that element is read: the D4 line below); a failure with "
    "no match is an unmatched failure; raw (non-parent-relative) counts are given too",
    "equivalents (C): a failed run is a false alarm iff a failed predicate did not fail on the same-seed parent (raw: "
    "any failed run); equivalents on known-error bases (i27-s2-w1, s31-c2; D2) are not in C and are counted in a row "
    "of their own",
    "mutant level: detected / matched / false alarm iff strictly more than half of the counted runs fail / are "
    "matching failures / are false-alarm failures; a tie is not; blocked mutants are detected, matched per rule 3",
    "parents: each parent's 5 verdicts and failed predicates are reported (the reference of rule 5)",
)
D4_LABEL: Final = "WP3-analysis-DEVIATIONS D4 (PM R139): sensitivity only"
D4_TEXT: Final = (
    "the launch rows record compile_fidelity (a boolean) and an error text, not the per-element fidelity result; the "
    "text of a numeric-obligation failure names the element (obligation_goal|scene|as_built:<element>:...). The "
    "primary outcome does not use the text (no parse); the sensitivity analysis also counts a listed element named "
    "in it, relative to the parent (parsed). A fidelity failure with no listed element named is 'fidelity failed, "
    "element unknown', counted apart and never a match"
)
PRIMARY: Final = "primary outcome (fidelity text not used)"
SENSITIVITY: Final = "sensitivity (fidelity element parsed from the error text; WP3 deviation D4)"
VARIANTS: Final = {"no_parse": PRIMARY, "parsed": SENSITIVITY}


class Wp1Error(ValueError):
    """The batch files are inconsistent with each other or with the registrations."""


def _guarded(what: str):
    """Decorator: a missing key (or a value of the wrong shape) in the parsed inputs of the function raises
    ``Wp1Error`` naming ``what``, not a bare ``KeyError`` / ``TypeError``."""

    def decorate(function):
        @wraps(function)
        def inner(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except KeyError as error:
                raise Wp1Error(f"{what}: no key {error.args[0]!r}") from None
            except (TypeError, IndexError, AttributeError) as error:
                raise Wp1Error(f"{what}: malformed input ({error!r})") from None

        return inner

    return decorate


def _round(value):
    """Reals rounded to ``DECIMALS`` places, recursively."""
    if isinstance(value, float):
        return round(value, DECIMALS)
    if isinstance(value, Mapping):
        return {k: _round(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_round(v) for v in value]
    return value


def _rate(k: int, n: int) -> dict:
    """``k`` of ``n`` with its 95% Wilson interval (``None`` for an empty ``n``)."""
    if n <= 0:
        return {"k": k, "n": n, "rate": None, "wilson95": None}
    return {"k": k, "n": n, "rate": k / n, "wilson95": list(wilson_interval(k, n))}


def _more_than_half(k: int, n: int) -> bool:
    return n > 0 and 2 * k > n


# ---------- runs ----------


def fidelity_elements(error: object) -> frozenset[str]:
    """The fidelity elements a run's ``error`` text names (``obligation_goal:box_mass:...``); none if it names none."""
    return frozenset(_ELEMENT.findall(error)) if isinstance(error, str) else frozenset()


def _flag(value: object, where: str) -> bool:
    if not isinstance(value, bool):
        raise Wp1Error(f"{where}: {value!r} is not a boolean")
    return value


def parse_run(row: Mapping, where: str) -> dict:
    """The launch row as the fields the analysis uses. Counted iff not errored and with a verdict; a passed run has no
    failed predicate."""
    errored = _flag(row["errored"], f"{where} errored")
    passed = row["passed"]
    if passed is not None and not isinstance(passed, bool):
        raise Wp1Error(f"{where}: passed {passed!r} is not a boolean or null")
    failed = row["failed_predicates"]
    if not isinstance(failed, list) or not all(isinstance(p, str) for p in failed):
        raise Wp1Error(f"{where}: failed_predicates is not a list of names")
    if row["error"] is not None and not isinstance(row["error"], str):
        raise Wp1Error(f"{where}: error is not text or null")
    counted = not errored and passed is not None
    if counted and passed and failed:
        raise Wp1Error(f"{where}: a passed launch has failed predicates {failed}")
    return {
        "seed": row["seed"], "counted": counted,
        "exclusion": None if counted else ("errored" if errored else "incomplete"),
        "passed": passed if counted else None, "failed": frozenset(failed),
        "fidelity_ok": _flag(row["compile_fidelity"], f"{where} compile_fidelity"),
        "elements": fidelity_elements(row["error"]), "error": row["error"],
    }


def judge_failed_run(run: Mapping, check: Mapping, parent: Mapping | None) -> dict:
    """A failed run of a defect mutant against the (operator, placement)'s check row and the same-seed parent
    (``None``: no counted parent), for both readings of the fidelity route (D4): ``matching_no_parse`` (primary: the
    registered predicates only) and ``matching_parsed`` (sensitivity: also a listed fidelity element named in the
    ``error`` text) are the parent-relative rule (D2), the ``raw_`` ones the same without the parent. ``matched_via``
    is ``predicate``, or ``fidelity_parsed`` when only the parsed element matches. ``fidelity_unknown``: the fidelity
    failed, a fidelity element is listed and none of the listed ones is named."""
    registered, fields = set(check["execution_predicates"]), {f["element_id"] for f in check["fidelity_fields"]}
    hit = run["failed"] & registered
    fidelity_failed = not run["fidelity_ok"]
    named = run["elements"] & fields if fidelity_failed else frozenset()
    parent_named = frozenset() if parent is None or parent["fidelity_ok"] else parent["elements"]
    if named and parent is not None and not parent["fidelity_ok"] and not parent_named:
        raise Wp1Error("a parent's fidelity failed with no element named: the parent-relative rule cannot be applied")
    predicate = parent is not None and bool(hit - parent["failed"])
    fidelity = parent is not None and bool(named - parent_named)
    return {
        "matching_no_parse": predicate,
        "matching_parsed": predicate or fidelity,
        "raw_matching_no_parse": bool(hit),
        "raw_matching_parsed": bool(hit) or bool(named),
        "matched_via": "predicate" if predicate else ("fidelity_parsed" if fidelity else None),
        "fidelity_unknown": fidelity_failed and bool(fields) and not named,
        "fidelity_no_fields": fidelity_failed and not fields,
        "no_parent": parent is None,
        "no_predicate": not run["failed"],
    }


def judge_equivalent_run(run: Mapping, parent: Mapping | None) -> dict:
    """A failed run of an equivalent mutant: a false alarm iff a failed predicate did not fail on the same-seed parent
    (``False`` without a counted parent, flagged ``no_parent``); raw: any failed run."""
    return {
        "false_alarm": parent is not None and bool(run["failed"] - parent["failed"]),
        "no_parent": parent is None,
        "no_predicate": not run["failed"],
    }


# ---------- inputs ----------


def _check_item_counters(item: Mapping, runs: Sequence[Mapping], where: str) -> None:
    """Lane C's own counters of the item equal what the launch rows give."""
    counted = [r for r in runs if r["counted"]]
    ours = {
        "launches": len(runs), "errored": sum(r["exclusion"] == "errored" for r in runs),
        "verdict_launches": len(counted), "passes": sum(r["passed"] for r in counted),
    }
    for key, value in ours.items():
        if item[key] != value:
            raise Wp1Error(f"{where}: {key} is {item[key]!r} in the item, the launch rows give {value}")
    if item["superseded"]:
        raise Wp1Error(f"{where}: superseded launches are not modelled")
    if item["status"] == "completed" and len(counted) % 2 == 1 and item["majority_pass"] != _more_than_half(
        ours["passes"], len(counted)
    ):
        raise Wp1Error(f"{where}: majority_pass is {item['majority_pass']!r}, the launch rows give the opposite")


def _launches(results: Mapping, where: str, seeds: Sequence[int]) -> dict[str, dict[int, dict]]:
    """Item id -> seed -> parsed run, with the items' own counters checked; every item has one launch per seed."""
    by_item: dict[str, dict[int, dict]] = {}
    for i, row in enumerate(results["rows"]):
        run = parse_run(row, f"{where} row {i}")
        if row["launch"] != 1:
            raise Wp1Error(f"{where} row {i}: launch {row['launch']!r}, not 1")
        slots = by_item.setdefault(row["item_id"], {})
        if run["seed"] in slots:
            raise Wp1Error(f"{where}: {row['item_id']} seed {run['seed']} has two launches")
        slots[run["seed"]] = run
    items = {item["item_id"]: item for item in results["items"]}
    if len(items) != len(results["items"]):
        raise Wp1Error(f"{where}: an item is listed twice")
    if set(items) != set(by_item):
        raise Wp1Error(f"{where}: the items and the launch rows are not the same set")
    for item_id, slots in by_item.items():
        item = items[item_id]
        if sorted(slots) != sorted(seeds) or sorted(item["seeds"]) != sorted(seeds):
            raise Wp1Error(f"{where}: {item_id} does not have one launch for each of the seeds {list(seeds)}")
        _check_item_counters(item, [slots[s] for s in sorted(slots)], f"{where} {item_id}")
    return by_item


def _parent_runs(parents: Mapping, parents_items: Mapping, seeds: Sequence[int]) -> dict[str, dict[int, dict]]:
    """Base task -> seed -> parsed run of the unmutated parent."""
    by_item = _launches(parents, "parents", seeds)
    listed = {item["item_id"]: item["task_id"] for item in parents_items["items"]}
    if set(listed) != set(by_item):
        raise Wp1Error("parents: parents_items.json and the results do not list the same parents")
    task_of = {item["item_id"]: item["task_id"] for item in parents["items"]}
    if task_of != listed:
        raise Wp1Error("parents: the results and parents_items.json name different tasks")
    if len(set(listed.values())) != len(listed):
        raise Wp1Error("parents: two parents for one base")
    return {listed[item_id]: slots for item_id, slots in by_item.items()}


def _operator_tables(operators: Mapping, checks: Mapping) -> tuple[dict, dict]:
    ops = {}
    for operator in operators["operators"]:
        if operator["operator_id"] in ops:
            raise Wp1Error(f"wp1_operators.json: {operator['operator_id']} is listed twice")
        ops[operator["operator_id"]] = operator
    rows = {}
    for row in checks["rows"]:
        key = (row["operator_id"], row["placement"])
        if key in rows:
            raise Wp1Error(f"wp1_operator_checks_v3.json: {key} is listed twice")
        rows[key] = row
    missing = sorted(set(NOT_APPLICABLE) - set(ops))
    if missing:
        raise Wp1Error(f"wp1_operators.json: the not_applicable operators {missing} are not listed")
    return ops, rows


def _mutant_rows(manifest: Mapping, ops: Mapping, checks: Mapping) -> list[Mapping]:
    rows = manifest["rows"]
    if len({r["mutant_id"] for r in rows}) != len(rows):
        raise Wp1Error("mutants_manifest.json: a mutant_id is listed twice")
    for row in rows:
        where = f"mutants_manifest.json {row['mutant_id']}"
        operator = ops.get(row["operator_id"])
        check = checks.get((row["operator_id"], row["placement"]))
        if operator is None or check is None:
            raise Wp1Error(f"{where}: the operator or its (operator, placement) check is not registered")
        if row["base_task_id"] not in operator["bases"] or row["placement"] not in operator["placements"]:
            raise Wp1Error(f"{where}: the base or the placement is not one of the operator's")
        if row["ground_truth"] not in TRUTH or row["ground_truth"] != operator["ground_truth"]:
            raise Wp1Error(f"{where}: ground_truth {row['ground_truth']!r} is not the operator's")
        if check["kind"] != row["ground_truth"]:
            raise Wp1Error(f"{where}: the check row's kind {check['kind']!r} is not the ground truth")
        if row["failure_class"] != operator["failure_class"]:
            raise Wp1Error(f"{where}: failure_class {row['failure_class']!r} is not the operator's")
    expected = sum(len(o["bases"]) * len(o["placements"]) for o in ops.values())
    if len(rows) != expected:
        raise Wp1Error(f"mutants_manifest.json: {len(rows)} combinations, the operators file has {expected}")
    return rows


# ---------- per mutant ----------


def _blocked_match(row: Mapping, check: Mapping) -> str:
    """``regex`` / ``no_match`` / ``no_regex``: whether the rejection text matches the registered regex."""
    pattern = check["contract_reason_regex"]
    if pattern is None:
        return "no_regex"
    return "regex" if re.search(pattern, row["contract"]["error"] or "") else "no_match"


def rejection_kind(row: Mapping) -> str:
    """The kind of a pre-check rejection: the exception named before the first colon of its text."""
    return (row["contract"]["error"] or "").split(":", 1)[0]


def _mutant_base(row: Mapping) -> dict:
    operator = row["operator_id"]
    return {
        "mutant_id": row["mutant_id"], "operator_id": operator, "failure_class": row["failure_class"],
        "x_class": row["failure_class"] == "X", "truth": TRUTH[row["ground_truth"]],
        "base_task_id": row["base_task_id"], "placement": row["placement"],
        "precheck": "blocked" if row["contract"]["rejected"] else "executed",
        "known_error_base": row["base_task_id"] in KNOWN_ERROR_BASES, "not_applicable": operator in NOT_APPLICABLE,
    }


def _run_record(run: Mapping, judged: Mapping | None) -> dict:
    record = {
        "seed": run["seed"],
        "verdict": "excluded" if not run["counted"] else ("pass" if run["passed"] else "fail"),
        "failed_predicates": sorted(run["failed"]),
        "compile_fidelity": run["fidelity_ok"],
        "fidelity_elements": sorted(run["elements"]),  # what the error text names (D4: used only by "parsed")
    }
    if run["exclusion"]:
        record["exclusion"] = run["exclusion"]
    if judged is not None:  # the verdict flags always, the data-does-not-fit flags only when set
        record |= {k: v for k, v in sorted(judged.items()) if v or k in _VERDICT_FLAGS}
    return record


_MATCH_COUNTS: Final = (
    "matching_no_parse", "matching_parsed", "raw_matching_no_parse", "raw_matching_parsed",
)


def _judge_mutant(base: dict, row: Mapping, check: Mapping, runs: Mapping[int, dict] | None,
                  parents: Mapping[str, Mapping[int, dict]]) -> dict:
    """The mutant's record: its runs judged, and its outcome at mutant level. A defect (W) mutant has the detection
    fields, an equivalent (C) one the false-alarm fields."""
    out = dict(base)
    if runs is None:  # blocked at the contract layer: outcome (a), it never ran
        match = _blocked_match(row, check)
        out |= {"blocked_match": match, "rejection": rejection_kind(row), "runs": [], "counted": 0, "excluded": 0,
                "failed": 0, "majority": "blocked"}
        if base["truth"] == "C":  # not in the data: an equivalent mutant has no outcome (a); listed, not tallied
            return out | {"outcome": None}
        hit = match == "regex"
        return out | {
            "outcome": "a", "detected": True, **dict.fromkeys(_MATCH_COUNTS, 0),
            "matched_no_parse": hit, "matched_parsed": hit, "raw_matched_no_parse": hit, "raw_matched_parsed": hit,
            "matched_via": "contract_regex" if hit else None,
        }
    parent_runs = parents[row["base_task_id"]]
    records, counted = [], 0
    judged_runs = []
    for seed in SEEDS:
        run = runs[seed]
        parent = parent_runs[seed] if parent_runs[seed]["counted"] else None
        judged = None
        if run["counted"] and not run["passed"]:
            judged = (judge_failed_run(run, check, parent) if base["truth"] == "W"
                      else judge_equivalent_run(run, parent))
        records.append(_run_record(run, judged))
        judged_runs.append((run, judged))
        counted += run["counted"]
    failed = sum(r["counted"] and not r["passed"] for r, _ in judged_runs)
    if counted == 0:
        majority = "no verdict"
    elif 2 * failed == counted:
        majority = "tie"
    else:
        majority = "fail" if 2 * failed > counted else "pass"
    detected = _more_than_half(failed, counted)
    out |= {"blocked_match": None, "runs": records, "counted": counted, "excluded": len(SEEDS) - counted,
            "failed": failed, "majority": majority}
    if base["truth"] == "C":
        false_alarm = sum(bool(j and j.get("false_alarm")) for _, j in judged_runs)
        return out | {
            "outcome": None if counted == 0 else ("fail" if detected else "pass"), "false_alarm": false_alarm,
            "false_alarm_mutant": _more_than_half(false_alarm, counted), "raw_false_alarm_mutant": detected,
        }
    sums = {key: sum(bool(j and j.get(key)) for _, j in judged_runs) for key in _MATCH_COUNTS}
    matched = {v: _more_than_half(sums[f"matching_{v}"], counted) for v in VARIANTS}
    raw_matched = {v: _more_than_half(sums[f"raw_matching_{v}"], counted) for v in VARIANTS}
    return out | sums | {
        "outcome": None if counted == 0 else ("b" if detected else "c"), "detected": detected,
        **{f"matched_{v}": matched[v] for v in VARIANTS}, **{f"raw_matched_{v}": raw_matched[v] for v in VARIANTS},
        "matched_via": "predicate" if matched["no_parse"] else ("fidelity_parsed" if matched["parsed"] else None),
    }


# ---------- tallies ----------


def tally_w(mutants: Sequence[Mapping]) -> dict:
    """Detection counts of defect (W) mutants, at mutant level and at run level (a blocked mutant is 5 runs). The
    matching rates are given for both readings of the fidelity route (``VARIANTS``: ``no_parse`` primary, ``parsed``
    sensitivity)."""
    voted = [m for m in mutants if m["outcome"] is not None]
    n = len(voted)
    a_all = [m for m in voted if m["outcome"] == "a"]
    b_all = [m for m in voted if m["outcome"] == "b"]
    c_all = [m for m in voted if m["outcome"] == "c"]
    a_matched = sum(m["matched_no_parse"] for m in a_all)  # a blocked mutant matches alike in both readings
    a_raw = sum(m["raw_matched_no_parse"] for m in a_all)
    b_matched = {v: sum(m[f"matched_{v}"] for m in b_all) for v in VARIANTS}
    raw_matched = {v: sum(m[f"raw_matched_{v}"] for m in voted) for v in VARIANTS}
    executed = [m for m in voted if m["precheck"] == "executed"]
    runs_a = len(SEEDS) * len(a_all)
    runs_b = sum(m["failed"] for m in executed)
    runs_c = sum(m["counted"] - m["failed"] for m in executed)
    runs_matching = {v: sum(m[f"matching_{v}"] for m in executed) for v in VARIANTS}
    runs_raw = {v: sum(m[f"raw_matching_{v}"] for m in executed) for v in VARIANTS}
    runs_n = runs_a + runs_b + runs_c
    flat = [r for m in executed for r in m["runs"] if r["verdict"] == "fail"]
    unknown = [r for r in flat if r.get("fidelity_unknown")]
    unresolved = [r for r in unknown if not r["matching_no_parse"]]
    return {
        "mutant": {
            "n": n, "a": len(a_all), "b": len(b_all), "c": len(c_all), "no_verdict": len(mutants) - n,
            "miss": _rate(len(c_all), n), "detected": _rate(len(a_all) + len(b_all), n),
            "matched": {v: _rate(a_matched + b_matched[v], n) for v in VARIANTS},
            "matched_raw": {v: _rate(raw_matched[v], n) for v in VARIANTS},
            "a_matched": a_matched, "a_unmatched": len(a_all) - a_matched,
            "b_matched": b_matched, "b_unmatched": {v: len(b_all) - b_matched[v] for v in VARIANTS},
        },
        "run": {
            "n": runs_n, "a": runs_a, "b": runs_b, "c": runs_c,
            "miss": _rate(runs_c, runs_n), "detected": _rate(runs_a + runs_b, runs_n),
            "matched": {v: _rate(len(SEEDS) * a_matched + runs_matching[v], runs_n) for v in VARIANTS},
            "matched_raw": {v: _rate(len(SEEDS) * a_raw + runs_raw[v], runs_n) for v in VARIANTS},
            "a_unmatched": len(SEEDS) * (len(a_all) - a_matched),
            "unmatched_failures": {v: runs_b - runs_matching[v] for v in VARIANTS},
            "matched_only_by_parse": runs_matching["parsed"] - runs_matching["no_parse"],
            "fidelity_element_unknown": len(unknown), "fidelity_element_unknown_unresolved": len(unresolved),
            "excluded_launches": sum(m["excluded"] for m in executed),
        },
    }


def tally_c(mutants: Sequence[Mapping]) -> dict:
    """False alarms of equivalent (C) mutants, parent-relative and raw, at mutant level and at run level."""
    voted = [m for m in mutants if m["outcome"] is not None]
    n = len(voted)
    runs_n = sum(m["counted"] for m in voted)
    runs_failed = sum(m["failed"] for m in voted)
    runs_alarm = sum(m["false_alarm"] for m in voted)
    return {
        "mutant": {
            "n": n, "no_verdict": len(mutants) - n,
            "false_alarm": _rate(sum(m["false_alarm_mutant"] for m in voted), n),
            "false_alarm_raw": _rate(sum(m["raw_false_alarm_mutant"] for m in voted), n),
        },
        "run": {
            "n": runs_n, "false_alarm": _rate(runs_alarm, runs_n), "false_alarm_raw": _rate(runs_failed, runs_n),
            "excluded_launches": sum(m["excluded"] for m in voted),
        },
    }


def _split(mutants: Sequence[Mapping]) -> dict[str, list[Mapping]]:
    return {"f1_f13": [m for m in mutants if not m["x_class"]], "x": [m for m in mutants if m["x_class"]],
            "all": list(mutants)}


def _by(mutants: Sequence[Mapping], key: str, order: Sequence[str] | None = None) -> dict[str, list[Mapping]]:
    """The mutants grouped by ``m[key]``, in ``order`` (first appearance without it); a value outside it raises."""
    groups: dict[str, list[Mapping]] = {}
    for m in mutants:
        groups.setdefault(m[key], []).append(m)
    if order is not None and set(groups) - set(order):
        raise Wp1Error(f"{key} values {sorted(set(groups) - set(order))} are not among {list(order)}")
    return {k: groups[k] for k in (order if order is not None else groups) if k in groups}


def _class_order(classes: set[str]) -> list[str]:
    """F1, F2, ... then X."""
    return sorted(classes, key=lambda c: (c == "X", int(c[1:]) if c[1:].isdigit() else 0, c))


# ---------- summary ----------


def _d3_rows(rows: Sequence[Mapping], ops: Mapping) -> list[dict]:
    out = []
    for operator, reason in NOT_APPLICABLE.items():
        mine = [r for r in rows if r["operator_id"] == operator]
        rejected = [r for r in mine if r["contract"]["rejected"]]
        out.append({
            "operator_id": operator, "failure_class": ops[operator]["failure_class"],
            "placements": list(ops[operator]["placements"]), "bases": list(ops[operator]["bases"]),
            "combos": len(mine), "blocked": len(rejected), "executed": len(mine) - len(rejected),
            "rejected_by": sorted({rejection_kind(r) for r in rejected}),
            "reason": reason,
        })
    return out


def _parent_rows(parent_runs: Mapping[str, Mapping[int, dict]], used: Sequence[str]) -> list[dict]:
    out = []
    for base in sorted(used):
        runs = [parent_runs[base][s] for s in SEEDS]
        out.append({
            "base_task_id": base, "known_error_base": base in KNOWN_ERROR_BASES,
            "verdicts": ["excluded" if not r["counted"] else ("pass" if r["passed"] else "fail") for r in runs],
            "failed_predicates": [sorted(r["failed"]) for r in runs],
            "compile_fidelity": [r["fidelity_ok"] for r in runs],
        })
    return out


def _does_not_fit(mutants: Sequence[Mapping]) -> dict:
    executed = [m for m in mutants if m["precheck"] == "executed"]
    runs = [(m["mutant_id"], r) for m in executed for r in m["runs"]]
    key = lambda pair: f"{pair[0]}/{pair[1]['seed']}"  # noqa: E731
    return {
        "blocked_regex_no_match": [m["mutant_id"] for m in mutants if m["blocked_match"] == "no_match"],
        "blocked_no_regex": [m["mutant_id"] for m in mutants if m["blocked_match"] == "no_regex"],
        "equivalent_blocked": [m["mutant_id"] for m in mutants if m["truth"] == "C" and m["precheck"] == "blocked"],
        "fidelity_element_unknown": [key(p) for p in runs if p[1].get("fidelity_unknown")],
        "fidelity_element_unknown_unresolved": [
            key(p) for p in runs if p[1].get("fidelity_unknown") and not p[1]["matching_no_parse"]
        ],
        "fidelity_failed_no_fields": [key(p) for p in runs if p[1].get("fidelity_no_fields")],
        "failed_without_predicate": [key(p) for p in runs if p[1].get("no_predicate")],
        "failed_without_parent": [key(p) for p in runs if p[1].get("no_parent")],
        "excluded_launches": [
            {"run": key(p), "kind": p[1]["exclusion"]} for p in runs if p[1]["verdict"] == "excluded"
        ],
        "mutants_without_verdict": [m["mutant_id"] for m in executed if m["outcome"] is None],
    }


def _matrix(w: Mapping, clean: Mapping, known: Mapping) -> dict:
    """The 2x2 matrix of WP3 5.1 for verify_v3: truth (W, C) x verdict (pass, fail), the blocked cell in the W row.
    A C mutant (or run) fails iff it fails by majority (a run: failed), whatever the parent did."""

    def w_cell(t: Mapping) -> dict:
        return {"pass": t["c"], "fail": t["b"], "blocked": t["a"], "total": t["n"]}

    def c_cell(t: Mapping) -> dict:
        failed = t["false_alarm_raw"]["k"]
        return {"pass": t["n"] - failed, "fail": failed, "blocked": 0, "total": t["n"]}

    return {
        unit: {
            "W": {g: w_cell(w[g][unit]) for g in GROUPS}, "C": c_cell(clean[unit]),
            "equivalents_known_error_bases": c_cell(known[unit]),
        }
        for unit in ("mutant", "run")
    }


def _fidelity_parse(w: Sequence[Mapping], tally: Mapping) -> dict:
    """What depends on the reading of the fidelity record (D4): the mutants that match only through the parsed element."""
    only = [m for m in w if m.get("matched_via") == "fidelity_parsed"]
    runs = [m for m in w if m["precheck"] == "executed"]
    return {
        "label": D4_LABEL,
        "mutants_matched_only_by_parse": [m["mutant_id"] for m in only],
        "runs_matched_only_by_parse": tally["run"]["matched_only_by_parse"],
        "elements_parsed": sorted({e for m in runs for r in m["runs"] for e in r["fidelity_elements"]}),
        "element_unknown_runs": tally["run"]["fidelity_element_unknown"],
    }


@_guarded("wp1 batch 1 inputs")
def summarize(manifest: Mapping, mutants: Mapping, parents: Mapping, parents_items: Mapping, operators: Mapping,
              checks: Mapping) -> dict:
    """Section ``wp1_batch1`` from the parsed files (the structure checks are those of the docstring)."""
    ops, check_rows = _operator_tables(operators, checks)
    rows = _mutant_rows(manifest, ops, check_rows)
    launches = _launches(mutants, "mutants", SEEDS)
    by_id = {r["mutant_id"]: r for r in rows}
    for item in mutants["items"]:
        row = by_id.get(item["item_id"])
        if row is None or row["contract"]["rejected"]:
            raise Wp1Error(f"mutants: item {item['item_id']!r} is not a manifest row that passed the pre-check")
        if (item["candidate_id"], item["scene_sha256"], item["goal_sha256"]) != (
            row["candidate_id"], row["scene_sha256"], row["goal_sha256"]
        ):
            raise Wp1Error(f"mutants: item {item['item_id']!r} is not the manifest row's candidate, scene and goal")
    for row in rows:
        if row["mutant_id"] not in launches and not row["contract"]["rejected"]:
            raise Wp1Error(f"mutants: {row['mutant_id']!r} passed the pre-check and was not executed")
    parent_runs = _parent_runs(parents, parents_items, SEEDS)
    used = {r["base_task_id"] for r in rows}
    if used - set(parent_runs):
        raise Wp1Error(f"parents: no parent for the bases {sorted(used - set(parent_runs))}")
    judged = [
        _judge_mutant(
            _mutant_base(r), r, check_rows[(r["operator_id"], r["placement"])], launches.get(r["mutant_id"]),
            parent_runs,
        )
        for r in rows
    ]
    in_sample = [m for m in judged if not m["not_applicable"]]
    na = [m for m in judged if m["not_applicable"]]
    w = [m for m in in_sample if m["truth"] == "W"]
    c = [m for m in in_sample if m["truth"] == "C"]
    c_clean = [m for m in c if not m["known_error_base"]]
    c_known = [m for m in c if m["known_error_base"]]
    operator_order = [o for o in ops if o not in NOT_APPLICABLE]
    counts = {
        "combos": len(rows), "not_applicable_operators": len(NOT_APPLICABLE), "not_applicable_combos": len(na),
        "blocked_all": sum(m["precheck"] == "blocked" for m in judged),
        "blocked": sum(m["precheck"] == "blocked" for m in in_sample),
        "executed": len(launches), "executed_in_sample": sum(m["precheck"] == "executed" for m in in_sample),
        "launches": sum(len(slots) for slots in launches.values()),
        "counted_launches": sum(m["counted"] for m in judged),
        "excluded_launches": sum(m["excluded"] for m in judged if m["precheck"] == "executed"),
        "mutants_in_sample": len(in_sample), "w_in_sample": len(w), "equivalents": len(c),
        "c_clean": len(c_clean), "equivalents_known_error_bases": len(c_known),
        "parents": len(parent_runs), "parent_launches": sum(len(s) for s in parent_runs.values()),
        "parent_counted_launches": sum(r["counted"] for s in parent_runs.values() for r in s.values()),
        "parent_failed_launches": sum(
            r["counted"] and not r["passed"] for s in parent_runs.values() for r in s.values()
        ),
    }
    w_tally = {g: tally_w(ms) for g, ms in _split(w).items()}
    c_tally = {"clean": tally_c(c_clean), "known_error_bases": tally_c(c_known)}
    fits = _does_not_fit(in_sample)
    fits["not_applicable_executed"] = [m["mutant_id"] for m in na if m["precheck"] == "executed"]
    return _round({
        "schema": SCHEMA,
        "judge": "verify_v3",
        "seeds": list(SEEDS),
        "counts": counts,
        "d3": {"source": D3_SOURCE, "operators": _d3_rows(rows, ops)},
        "parents": _parent_rows(parent_runs, sorted(used)),
        "known_error_bases": list(KNOWN_ERROR_BASES),
        "variants": {"no_parse": {"role": "primary outcome", "text": PRIMARY},
                     "parsed": {"role": "sensitivity", "text": SENSITIVITY}},
        "w": w_tally,
        "matrix": _matrix(w_tally, c_tally["clean"], c_tally["known_error_bases"]),
        "fidelity_parse": _fidelity_parse(w, w_tally["all"]),
        "by_operator": {
            op: {
                "failure_class": ops[op]["failure_class"], "x_class": ops[op]["failure_class"] == "X",
                "truth": TRUTH[ops[op]["ground_truth"]], "placements": list(ops[op]["placements"]),
                "bases": list(ops[op]["bases"]),
                "tally": (
                    tally_w(ms) if ops[op]["ground_truth"] == "wrong" else {
                        "clean": tally_c([m for m in ms if not m["known_error_base"]]),
                        "known_error_bases": tally_c([m for m in ms if m["known_error_base"]]),
                    }
                ),
            }
            for op, ms in _by(in_sample, "operator_id", operator_order).items()
        },
        "by_placement": {
            p: {g: tally_w(ms) for g, ms in _split(w_p).items()} for p, w_p in _by(w, "placement", PLACEMENTS).items()
        },
        "by_failure_class": {
            cls: tally_w(ms)
            for cls, ms in _by(w, "failure_class", _class_order({m["failure_class"] for m in w})).items()
        },
        "c": c_tally,
        "mutants": in_sample,
        "does_not_fit": fits,
        "rulings_label": RULINGS_LABEL,
        "rulings": list(RULINGS),
        "d4": {"label": D4_LABEL, "text": D4_TEXT},
        "note": "verify_v3 column (analysis.wp1_v3); the eval_v4 and augmented columns are those of analysis.wp1_eval_v4",
    })


# ---------- the files ----------


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Wp1Error(f"{path.name}: not JSON ({error})") from None


@_guarded("wp1 batch 1 files")
def wp1_batch1_summary(data: Path) -> dict:
    """Section ``wp1_batch1`` from the copies under ``data`` (``data/v4/wp1_batch1``), whose sha256 are those of the
    MANIFEST and which agree with each other (the launch records and the manifest come from one commit; the manifest
    and the checks were made from this operators file)."""
    entries = _read_json(data / "MANIFEST.json")["files"]
    docs, shas = {}, {}
    for name in FILES:
        key = f"{DIR}/{name}"
        digest = _sha256_file(data.parent / key)
        if digest != entries[key]["sha256"]:
            raise Wp1Error(f"{key}: the copy does not have the sha256 the MANIFEST records")
        docs[name], shas[name.removesuffix(".json") + "_sha256"] = _read_json(data.parent / key), digest
    manifest = docs["mutants_manifest.json"]
    head = manifest["source"]["git_head"]
    for name in ("mutants_results.json", "parents_results.json"):
        if docs[name]["provenance"]["git_head"] != head:
            raise Wp1Error(f"{name}: provenance.git_head is not the manifest's {head}")
    if manifest["source"]["operators_sha256"] != shas["wp1_operators_sha256"]:
        raise Wp1Error("mutants_manifest.json: source.operators_sha256 is not the sha256 of wp1_operators.json")
    if docs["wp1_operator_checks_v3.json"]["operators_file"]["sha256"] != shas["wp1_operators_sha256"]:
        raise Wp1Error("wp1_operator_checks_v3.json: operators_file.sha256 is not the sha256 of wp1_operators.json")
    summary = summarize(
        manifest, docs["mutants_results.json"], docs["parents_results.json"], docs["parents_items.json"],
        docs["wp1_operators.json"], docs["wp1_operator_checks_v3.json"],
    )
    extra = entries[f"{DIR}/mutants_results.json"]
    return summary | {"sources": {**shas, **{k: extra[k] for k in _EXTRA_SHAS}, "git_head": head}}

