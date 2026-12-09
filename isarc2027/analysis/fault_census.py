"""A5 (rewrite v5), RQ2: the fault census of generated scenes as numbers, the paper's Table 4 (``tab:census``, block
``table_census``) and the data of Figure 2 (``fig:lane``, ``analysis/off_lane_tikz.py``).

Inputs, all committed and read only: the census of another lane (``data/v4/census/census.json``, one row per run
directory; ``data/v4/census/recurrence.json``, the independence check and the per-wording rates; the rules in
``data/v4/census/RULES.md``), the start of the seeded off-lane faults and their parents measured the census's way
(``data/v4/off_lane_starts/starts.json``, ``analysis/export_off_lane_starts.py``), the mutation batch's verdicts
(``data/v4/wp1_batch1/mutants_results.json``, ``parents_results.json``, ``wp1_operator_checks_v3.json``) and the
added check LANE's carriageway (``data/v4/taxonomy/checks.json``).

``fault_census(inputs)`` is the dict ``make_all`` stores as ``review_v1.json`` key ``census``; ``table_census_tex``
renders the block from that stored dict, so the table and the macros read the same values.  Nothing is reclassified:
every hit is the census row's own field.  The counts are recomputed from the rows and the independence check and must
equal ``recurrence.json`` (the census lane's rates); any difference raises ``ReviewError``.

Readings.  The rows are classified under the census's amendments A2 (rule 1 needs a missing first scene) and A3 (the
renamed deck); these are the census's primary reading and the one the table shows.  The same counts under rule 1 as
first written are kept in ``first_reading`` (the table note gives those that differ); the deck reading does not change
any count (checked).

Units.  The unit is the run, counted only if it is an independent generation (``recurrence.json`` ``independence``:
14 runs in 7 groups of byte-identical planner replies are left out); rules 1-3 count every run of a batch, rules 4
and 5 the road-task / placement-task runs on which the rule is evaluable.  Batches (``BATCHES``) are the census's
rate groups under neutral names; the three first are pooled, the real-height rerun is reported on its own
(RULES.md section 4).
"""

from __future__ import annotations

import itertools
import json
import statistics
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.manifest import sha256_file
from analysis.paper_numbers import format_value
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD
from analysis.stats import wilson_interval

CENSUS: Final = "data/v4/census/census.json"
RECURRENCE: Final = "data/v4/census/recurrence.json"
STARTS: Final = "data/v4/off_lane_starts/starts.json"
CHECKS: Final = "data/v4/taxonomy/checks.json"
OPERATOR_CHECKS: Final = "data/v4/wp1_batch1/wp1_operator_checks_v3.json"
MUTANTS: Final = "data/v4/wp1_batch1/mutants_results.json"
PARENTS: Final = "data/v4/wp1_batch1/parents_results.json"
FIRST_SCENE: Final = "data/v4/census_first_scene/first_scene.json"  # analysis/export_census_first_scene.py
INPUTS: Final = {"census": CENSUS, "recurrence": RECURRENCE, "starts": STARTS, "checks": CHECKS,
                 "operator_checks": OPERATOR_CHECKS, "mutants": MUTANTS, "parents": PARENTS,
                 "first_scene": FIRST_SCENE}
WILSON_MIN_N: Final = 10  # a Wilson interval is given for a rate with n >= 10
# the checker's grasp and placement predicates (pick-and-place tasks); none of them reads a height
GRASP_AND_PLACEMENT: Final = ("derived_outcome_available", "held_object_tracks_gripper", "joint_created_on_two_pads",
                              "joint_removed_at_release", "no_unintended_contact", "placement_holds",
                              "stable_after_release", "task_expected_outcome")

# (key, name in the paper, short column head, the census batches, the recurrence.json rate group, pooled)
BATCHES: Final = (
    ("original", "original", "Orig.", ("original",), "original", True),
    ("regeneration", "re-generation", "Regen.", ("wp7_locked",), "wp7_locked", True),
    ("new_wordings", "new wordings", "New", ("wp17_s58", "wp17_s2"), "wp17", True),
    ("rerun", "real-height rerun", None, ("wp6",), "wp6", False),
)
POOLED: Final = tuple(b[0] for b in BATCHES if b[5])
EVALUABLE: Final = ("hit", "not_hit")


def _hit(rule: str) -> Callable[[Mapping], bool]:
    return lambda row: row[rule]["status"] == "hit"


def _in_rule(rule: str) -> Callable[[Mapping], bool]:
    return lambda row: row[rule]["status"] in EVALUABLE


def _all(row: Mapping) -> bool:
    return True


# (key, row name of Table 4, census rule, recurrence.json rate key, in the denominator, hit)
KINDS: Final = (
    ("no_spec", "No specification", "rule 1", "rule1", _all, lambda r: bool(r["rule1"]["hit"])),
    ("malformed", "Malformed output", "rule 2", "rule2_any_role", _all, lambda r: bool(r["rule2"]["hit"])),
    ("pre_engine", "Fails before the engine", "rule 3, a sub-reason other than an infrastructure retry",
     "rule3_not_only_a_retries", _all, lambda r: bool(r["rule3"]["hit"]) and not r["rule3"]["only_a"]),
    ("off_lane", "Off-carriageway", "rule 4", "rule4", _in_rule("rule4"), _hit("rule4")),
    ("size", "Unrealistic size", "rule 5", "rule5", _in_rule("rule5"), _hit("rule5")),
)
GEOMETRY: Final = {"off_lane": "rule4", "size": "rule5"}
VALUE_WORDS: Final = {"introduced": "introduced", "inherited": "inherited"}
REFERENCE_WORDS: Final = {"outside_spec": "outside spec.", "inside_spec": "in spec."}
SIZE_UNIT: Final = (
    "the independent generations of placement tasks in the three pooled batches whose specification has the table "
    "and the tool-cart deck (runs with no specification, and runs with a byte-identical planner reply, are left out): "
    "{low} from templates with a {low_m} m table top (original and re-generation), all with the fault, and {real} "
    "from templates with a {real_m} m table top (new wordings), none with it; the real-height rerun ({rerun} runs, "
    "none with the fault) is reported apart"
)


def load_census_inputs(root: Path) -> dict[str, Any]:
    out: dict[str, Any] = {key: json.loads((root / rel).read_text(encoding="utf-8")) for key, rel in INPUTS.items()}
    out["census_sha256"] = sha256_file(root / CENSUS)
    return out


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"census: {message}")


def _kn(rows: Sequence[Mapping], in_n: Callable, hit: Callable) -> dict[str, int]:
    base = [r for r in rows if in_n(r)]
    return {"k": sum(1 for r in base if hit(r)), "n": len(base)}


def _wordings(rows: Sequence[Mapping], in_n: Callable, hit: Callable) -> dict[str, int]:
    base = [r for r in rows if in_n(r)]
    words = {r["task_id"] for r in base}
    return {"k": len({r["task_id"] for r in base if hit(r)}), "n": len(words)}


def _rows(census: Mapping, recurrence: Mapping) -> tuple[list[dict], set[tuple[str, str]], dict[str, Any]]:
    """The non-superseded rows, the keys of the runs that fail the independence check, and the counts around them."""
    rows = [r for r in census["rows"] if not r["superseded"]]
    keys = [(r["batch"], r["run_id"]) for r in rows]
    _need(len(keys) == len(set(keys)), "two rows of one (batch, run_id)")
    ind = recurrence["independence"]
    dependent = {(f["batch"], f["run_id"]) for f in ind["failing_runs"]}
    _need(dependent <= set(keys), "a run failing the independence check is not a census row")
    groups = [sorted(g) for g in ind["identical_reply_groups"]]
    in_groups = {tuple(m.split("/", 1)) for g in groups for m in g}
    _need(in_groups == dependent, "the identical-reply groups are not the runs failing the independence check")
    every = ind["all_batches"]
    _need((every["runs"], every["independent"]) == (len(rows), len(rows) - len(dependent)),
          f"recurrence.json counts {every['runs']} runs, {every['independent']} independent; the rows give "
          f"{len(rows)}, {len(rows) - len(dependent)}")
    counts = {"run_directories": len(census["rows"]), "superseded": len(census["rows"]) - len(rows), "runs": len(rows),
              "independent": len(rows) - len(dependent), "identical_groups": len(groups),
              "identical_runs": len(dependent)}
    return rows, dependent, counts


def _batch_rows(rows: Sequence[Mapping]) -> dict[str, list[Mapping]]:
    known = {b for spec in BATCHES for b in spec[3]}
    _need({r["batch"] for r in rows} == known, f"census batches {sorted({r['batch'] for r in rows})} are not "
          f"{sorted(known)}")
    return {key: [r for r in rows if r["batch"] in census_batches] for key, _, _, census_batches, _, _ in BATCHES}


def _check_rate(recurrence: Mapping, rate: str, group: str | None, mine: Mapping, what: str) -> None:
    node = recurrence["rates"][rate]["pooled" if group is None else "by_batch"]
    node = node if group is None else node[group]
    theirs = node["total"]["independent"] if what == "runs" else {
        "k": node["wordings_with_k_ge_1"]["independent"], "n": node["wordings_with_n_ge_1"]["independent"]}
    mine = {"k": mine["k"], "n": mine["n"]}
    _need(dict(theirs) == mine, f"{rate} {group or 'pooled'} {what}: recurrence.json {dict(theirs)}, the rows {mine}")


def _kinds(by_batch: Mapping[str, list], recurrence: Mapping, pooled_all: Sequence[Mapping]) -> dict[str, Any]:
    out = {}
    for key, name, rule, rate, in_n, hit in KINDS:
        entry: dict[str, Any] = {"name": name, "rule": rule, "rate": rate, "by_batch": {}}
        for bkey, _, _, _, group, _ in BATCHES:
            entry["by_batch"][bkey] = _wilson(_kn(by_batch[bkey], in_n, hit))
            _check_rate(recurrence, rate, group, entry["by_batch"][bkey], "runs")
        pooled = [r for b in POOLED for r in by_batch[b]]
        entry["pooled"] = _wilson(_kn(pooled, in_n, hit))
        entry["wordings"] = _wilson(_wordings(pooled, in_n, hit))
        _check_rate(recurrence, rate, None, entry["pooled"], "runs")
        _check_rate(recurrence, rate, None, entry["wordings"], "wordings")
        _need(sum(entry["by_batch"][b]["k"] for b in POOLED) == entry["pooled"]["k"]
              and sum(entry["by_batch"][b]["n"] for b in POOLED) == entry["pooled"]["n"],
              f"{key}: the batches do not add up to the pooled count")
        entry["pooled_all_runs"] = _kn(pooled_all, in_n, hit)
        theirs = recurrence["rates"][rate]["pooled"]["total"]["all"]
        _need(dict(theirs) == entry["pooled_all_runs"], f"{rate} pooled, all runs: recurrence.json {dict(theirs)}, "
              f"the rows {entry['pooled_all_runs']}")
        out[key] = entry
    return out


def _first_reading(by_batch: Mapping[str, list], summary: Mapping, every_row: Sequence[Mapping]) -> dict[str, Any]:
    """Rule 1 as first written (RULES.md before amendment A2): a refusal outcome alone; rules 4 and 5 are then not
    applied to a refusal after a first scene.  Recomputed from the rows (each row records both), checked against the
    census summary's all-run readings, and returned for the pooled independent runs."""
    def r1(r):
        return bool(r["rule1"]["hit_original_reading"])

    def geometry(rule):
        return (lambda r: _in_rule(rule)(r) and not r["refusal_after_spec"],
                lambda r: _hit(rule)(r) and not r["refusal_after_spec"])

    for batch, s in summary.items():
        rows = [r for r in every_row if r["batch"] == batch]
        _need(sum(r1(r) for r in rows) == s["rule1"]["hit_original_reading"], f"{batch}: rule 1 first reading")
        for rule in ("rule4", "rule5"):
            readings = {(x["rule1_reading"], x.get("deck_reading", "A3")): x for x in s["readings"][rule]}
            in_n, hit = geometry(rule)
            first = readings[("original", "A3")]
            _need((first["hit"], first["evaluable"]) == (sum(hit(r) for r in rows), sum(in_n(r) for r in rows)),
                  f"{batch} {rule}: first reading of rule 1")
            amended = readings[("A2", "A3")]
            _need((amended["hit"], amended["evaluable"]) == (sum(_hit(rule)(r) for r in rows),
                                                             sum(_in_rule(rule)(r) for r in rows)),
                  f"{batch} {rule}: amended reading")
            if rule == "rule5":  # the deck read by its first id only: the same counts (checked; nothing to report)
                for reading in ("original", "A2"):
                    _need((readings[(reading, "original_id")]["hit"], readings[(reading, "original_id")]["evaluable"])
                          == (readings[(reading, "A3")]["hit"], readings[(reading, "A3")]["evaluable"]),
                          f"{batch}: the deck reading changes rule 5")
    pooled = [r for b in POOLED for r in by_batch[b]]
    out = {"no_spec": _kn(pooled, _all, r1)}
    for key, rule in GEOMETRY.items():
        out[key] = _kn(pooled, *geometry(rule))
    out["unchanged"] = ["malformed", "pre_engine"]
    out["deck_reading_changes_counts"] = False
    return out


def _overlaps(pooled: Sequence[Mapping]) -> dict[str, Any]:
    hits = {key: hit for key, _, _, _, _, hit in KINDS}
    pairs = {f"{a}+{b}": sum(1 for r in pooled if hits[a](r) and hits[b](r))
             for a, b in itertools.combinations(hits, 2)}
    for key in GEOMETRY:  # RULES.md rule 1: rules 4-7 are not applied to a run that hits rule 1
        _need(pairs[f"no_spec+{key}"] == 0, f"a run with no specification has the {key} fault")
    return {"pairs": pairs, "runs_with_any": sum(1 for r in pooled if any(h(r) for h in hits.values())),
            "precedence": "rules 4 and 5 are not applied to a run that hits rule 1 (RULES.md rule 1); no other "
                          "precedence: a run is counted in every row whose rule it hits"}


def _wilson(node: dict[str, Any]) -> dict[str, Any]:
    """Adds the Wilson 95% interval to a k/n node with n >= WILSON_MIN_N (the macros give it two decimals)."""
    if node["n"] >= WILSON_MIN_N:
        node["wilson95"] = list(wilson_interval(node["k"], node["n"]))
    return node


def _first_scene(row: Mapping, inputs: Mapping) -> dict[str, Any]:
    """The checker on the planner's first scene (round 0) of a run with a geometry fault, from the export of the run
    records (``FIRST_SCENE``): whether it reached the engine (its hazard execution ran, no build or execution error),
    the checker's verdict on it and, if failed, the checker's predicates that failed.  The verdict is the run's; it is
    the first scene's because a passed run had its round-0 candidate selected and a failed run's round-0 execution has
    an error or a failed predicate.  Checked again here; anything else raises."""
    key = f"{row['batch']}/{row['run_id']}"
    facts = inputs["first_scene"]["runs"].get(key)
    _need(facts is not None, f"{key}: no first-scene record of the checker")
    _need(facts["status"] == row["status"], f"{key}: record status {facts['status']} is not the census row's")
    if row["status"] == "passed":
        _need(facts["round0_selected"] and facts["engine"] and not facts["failed_checks"],
              f"{key}: the run passed, but not on its round-0 scene")
    else:
        _need(not facts["engine"] or bool(facts["failed_checks"]), f"{key}: the run failed, but its round-0 scene "
              "has neither an error nor a failed predicate")
    return {"engine": facts["engine"], "why": facts["why_not"], "failed_checks": list(facts["failed_checks"]),
            "passed": row["status"] == "passed"}


def _verdicts(rows: Sequence[Mapping], rule: str, inputs: Mapping) -> dict[str, Any]:
    hits = [r for r in rows if r[rule]["status"] == "hit"]
    first = [_first_scene(r, inputs) for r in hits]
    engine = [f for f in first if f["engine"]]
    failed_checks: dict[str, int] = {}
    for f in engine:
        for name in f["failed_checks"]:
            failed_checks[name] = failed_checks.get(name, 0) + 1
    out = {"hits": len(hits), "engine": len(engine), "passed": sum(f["passed"] for f in engine),
           "failed": sum(not f["passed"] for f in engine), "no_engine": len(first) - len(engine),
           "no_engine_why": sorted({f["why"] for f in first if not f["engine"]}),
           "failed_checks": dict(sorted(failed_checks.items()))}
    _need(not any(f["passed"] for f in first if not f["engine"]), "a passed run that did not reach the engine")
    _need(out["passed"] + out["failed"] == out["engine"] and out["engine"] + out["no_engine"] == out["hits"],
          "the verdicts do not add up")
    out["pass_of_engine"] = _wilson({"k": out["passed"], "n": out["engine"]})
    return out


def _geometry_hits(kinds: Mapping, by_batch: Mapping[str, list], inputs: Mapping) -> None:
    """Per geometry fault: the checker on the first scene (per batch and pooled), the added check (census
    cross-check), inherited / introduced (rule 6) and outside / inside the specification (rule 7), each the same for
    every hit."""
    pooled = [r for b in POOLED for r in by_batch[b]]
    for key, rule in GEOMETRY.items():
        hits = [r for r in pooled if r[rule]["status"] == "hit"]
        statuses = {r["status"] for r in hits}
        _need(statuses <= {"passed", "failed"}, f"{key}: run status {statuses}")
        cross = [r["cross_check"][rule]["status"] for r in hits]
        _need(set(cross) <= {"agree", "disagree", "no_eval_v4"}, f"{key}: cross-check {set(cross)}")
        with_result = [c for c in cross if c != "no_eval_v4"]
        values = {item["result"] for r in hits for item in r[rule]["rule6"]}
        refs = {r[rule]["rule7"] for r in hits}
        _need(len(values) == 1 and len(refs) == 1, f"{key}: rule 6 {values} / rule 7 {refs} differ between hits")
        no_result = {r["run_id"] + r["batch"] for r in hits if r["cross_check"][rule]["status"] == "no_eval_v4"}
        failed = {r["run_id"] + r["batch"] for r in hits if r["status"] == "failed"}
        verdicts = {b: _verdicts(by_batch[b], rule, inputs) for b in POOLED}
        verdicts["pooled"] = _verdicts(pooled, rule, inputs)
        _need(verdicts["pooled"]["passed"] == sum(r["status"] == "passed" for r in hits), f"{key}: verdicts")
        kinds[key].update({
            "checker_passed": {"k": sum(r["status"] == "passed" for r in hits), "n": len(hits)},
            "added_check_failed": _wilson({"k": with_result.count("agree"), "n": len(with_result)}),
            "added_check_no_result": len(cross) - len(with_result),
            "no_result_are_the_checker_failed": no_result == failed,
            "value": values.pop(), "reference": refs.pop(),
            "first_scene": verdicts,
        })


def _reconciliation(every_batch: Mapping[str, list], dependent: set, inputs: Mapping) -> dict[str, Any]:
    """The old matrix's "17 of 19": the original batch's runs with a geometry fault whose first scene reached the
    engine, and of those the ones the checker passed; over every run (byte-identical replies included) and over the
    independent generations."""
    rows = every_batch["original"]
    out = {}
    for label, use in (("all_runs", rows), ("independent", [r for r in rows
                                                            if (r["batch"], r["run_id"]) not in dependent])):
        firsts = [_first_scene(r, inputs) for r in use
                  if any(r[rule]["status"] == "hit" for rule in GEOMETRY.values())]
        engine = [f for f in firsts if f["engine"]]
        out[label] = {"hits": len(firsts), "engine": len(engine), "passed": sum(f["passed"] for f in engine)}
        for key, rule in GEOMETRY.items():  # per fault kind (no run has both: checked by the overlaps)
            kind = [_first_scene(r, inputs) for r in use if r[rule]["status"] == "hit"]
            ran = [f for f in kind if f["engine"]]
            out[label][key] = {"hits": len(kind), "engine": len(ran), "passed": sum(f["passed"] for f in ran)}
        _need(sum(out[label][key]["engine"] for key in GEOMETRY) == out[label]["engine"]
              and sum(out[label][key]["passed"] for key in GEOMETRY) == out[label]["passed"],
              f"original batch ({label}): a run with both geometry faults")
    out["what"] = ("original batch, runs with an off-carriageway or unrealistic-size fault whose first scene reached "
                   "the engine (an execution without a build or execution error), and of those the ones the checker "
                   "passed")
    return out


def _size_templates(by_batch: Mapping[str, list]) -> dict[str, Any]:
    """Rule 5 by the template's table top (amendment A1), for the sentence on what the 43 are."""
    pooled = [r for b in POOLED for r in by_batch[b] if r["rule5"]["status"] in EVALUABLE]
    tops = sorted({r["template"]["table_top_m"] for r in pooled})
    _need(len(tops) == 2, f"pooled placement runs: template table tops {tops}, expected a low and a real one")
    low_m, real_m = tops
    low = [r for r in pooled if r["template"]["table_top_m"] == low_m]
    real = [r for r in pooled if r["template"]["table_top_m"] == real_m]
    _need(all(r["rule5"]["status"] == "hit" for r in low), "a run from the low-table template without the fault")
    _need(not any(r["rule5"]["status"] == "hit" for r in real), "a run from the real-height template with the fault")
    _need({r["batch"] for r in real} == {"wp17_s2"}, "the real-height pooled runs are not the new wordings")
    rerun = [r for r in by_batch["rerun"] if r["rule5"]["status"] in EVALUABLE]
    _need({r["template"]["table_top_m"] for r in rerun} == {real_m} and not any(r["rule5"]["hit"] for r in rerun),
          "the real-height rerun: another template or a fault")
    out = {"low": {"table_top_m": low_m, "k": len(low), "n": len(low)},
           "real": {"table_top_m": real_m, "k": 0, "n": len(real)},
           "rerun": {"table_top_m": real_m, "k": 0, "n": len(rerun)}}
    out["unit"] = SIZE_UNIT.format(low=len(low), low_m=low_m, real=len(real), real_m=real_m, rerun=len(rerun))
    return out


def _planner_replies(census: Mapping) -> dict[str, Any]:
    """Planner replies that are not a single JSON object, original batch, counted two ways (the census counts both)."""
    last = census["summary"]["original"]["planner_entries"]
    turns = census["header"]["planner_replies"]["by_batch"]["original"]
    out = {
        "last_reply": {"k": last["not_single_object"], "n": last["entries"],
                       "healed_braces": last["by_kind"]["healed_braces"], "code_fence": last["by_kind"]["code_fence"],
                       "what": "the last planner reply of each run (the one the census classifies), runs not "
                               "superseded"},
        "every_turn": {"k": turns["planner_lines_not_single_object"], "n": turns["planner_lines"],
                       "healed_braces": turns["planner_lines_by_kind"]["healed_braces"],
                       "code_fence": turns["planner_lines_by_kind"]["code_fence"],
                       "what": "every planner reply, repair turns included, of every run directory (the superseded "
                               "one too)"},
    }
    for node in out.values():
        _need(node["healed_braces"] + node["code_fence"] == node["k"], "the planner kinds do not add up")
    return out


def _malformed_code_fence(rows: Sequence[Mapping]) -> dict[str, Any]:
    """A11 (second cold review N7): Table 3's (tab:census) malformed output is rule 2 of RULES.md, under which a reply that is one
    object only wrapped in a code fence is not a hit (2(b) removes one closing fence; the opening one lies before the
    first brace).  Checked on the rows: every reply that counts as a hit has text after its object or healed braces,
    and no run's used planner reply that is only fenced (``planner_reply_kind`` code_fence) is itself a hit; runs with
    such a reply that are hits are hits through another reply (counted here)."""
    _need(all(h["shape"] == "trailing" or "a_healed_braces" in h["reasons"]
              for r in rows for h in r["rule2"]["hits"] if h["hit"]), "a rule-2 hit with neither text after its "
          "object nor healed braces")
    fenced = [r for r in rows if r["planner_reply_kind"] == "code_fence"]
    _need(not any(h["hit"] and h["seq"] == r["planner_seq"] for r in fenced for h in r["rule2"]["hits"]),
          "a used planner reply only wrapped in a code fence counts as malformed")
    return {"fenced_planner_replies": len(fenced),
            "fenced_runs_hit_through_another_reply": sum(r["rule2"]["hit"] for r in fenced),
            "what": "runs (not superseded, every batch, byte-identical replies included) whose used planner reply is "
                    "one object only wrapped in a code fence; that reply is never a rule-2 hit, and the runs among "
                    "them that hit rule 2 do so through another reply (an earlier planner turn or another role)"}


def _pedestrian_paths(pooled: Sequence[Mapping], hits: Sequence[Mapping], group_of: Mapping[str, str]) -> dict:
    """A11 (second cold review, section 6 item 3): the crossing pedestrian's declared path in the specification of
    each off-carriageway run (the census row's ``hazards``, kind ``protected_actor``: the path's x from its first to
    its last point), against the vehicle's start x.  The parents' paths are not in the committed data (their scene
    files are on the archive only), so nothing here is about them."""
    by_key = {(group_of[r["batch"]], r["run_id"]): r for r in pooled}
    spans = []
    for h in hits:
        peds = [z for z in by_key[(h["batch"], h["run_id"])]["hazards"] if z["kind"] == "protected_actor"]
        _need(len(peds) == 1 and len(peds[0]["path"]) >= 2, f"{h['run_id']}: not one pedestrian with a path")
        xs = [pt[0] for pt in peds[0]["path"]]
        spans.append({"run_id": h["run_id"], "batch": h["batch"], "x_min": min(xs), "x_max": max(xs),
                      "start_x": h["x"], "start_inside": min(xs) <= h["x"] <= max(xs)})
    shapes = sorted({(s["x_min"], s["x_max"]) for s in spans}, key=lambda s: -sum(
        1 for t in spans if (t["x_min"], t["x_max"]) == s))
    widest = (min(s["x_min"] for s in spans), max(s["x_max"] for s in spans))
    _need(widest in shapes, "no run's path spans the widest range")
    return {
        "runs": spans,
        "spans": [{"x_min": a, "x_max": b, "runs": sum(1 for s in spans if (s["x_min"], s["x_max"]) == (a, b))}
                  for a, b in shapes],
        "widest": {"x_min": widest[0], "x_max": widest[1],
                   "runs": sum(1 for s in spans if (s["x_min"], s["x_max"]) == widest)},
        "start_inside": sum(s["start_inside"] for s in spans),
        "n": len(spans),
        "what": "the pedestrian's declared path in each off-carriageway run's specification (x of its points, m), "
                "and whether the vehicle's start x lies within the path's x range",
    }


X_GRIDS_M: Final = (1.0, 0.5, 0.25, 0.1)


def _on_grid(x: float, grid: float) -> bool:
    return abs(x / grid - round(x / grid)) < 1e-9


def _off_lane(pooled: Sequence[Mapping], group_of: Mapping[str, str]) -> dict[str, Any]:
    hits = []
    for r in sorted((r for r in pooled if r["rule4"]["status"] == "hit"), key=lambda r: (r["batch"], r["run_id"])):
        cars = [v for v in r["rule4"]["vehicles"] if v.get("hit")]
        _need(len(cars) == 1, f"{r['batch']}/{r['run_id']}: {len(cars)} vehicles off the carriageway")
        (t,) = [i["template_value"] for i in r["rule4"]["rule6"]]
        hits.append({"batch": group_of[r["batch"]], "run_id": r["run_id"], "task_id": r["task_id"], "seed": r["seed"],
                     "x": cars[0]["x"], "off_road_m": cars[0]["off_road_m"],
                     "checker": "pass" if r["status"] == "passed" else "fail", "template_x": t})
    templates = {h.pop("template_x") for h in hits}
    _need(len(templates) == 1, f"the off-carriageway runs' templates start the vehicle at {templates}")
    # A8 round 2 (Figure 2's caption): the start x is drawn as the specification gives it, not rounded; the coarsest of
    # these grids that holds every start (the model wrote round numbers)
    grid = next((g for g in X_GRIDS_M if all(_on_grid(h["x"], g) for h in hits)), None)
    return {
        "hits": hits,
        "x_grid_m": grid,
        "start_x": {"min": min(h["x"] for h in hits), "max": max(h["x"] for h in hits)},
        "off_road_m": {"min": min(h["off_road_m"] for h in hits), "max": max(h["off_road_m"] for h in hits)},
        "template_start_x": templates.pop(),
        "side": sorted({"left" if h["x"] < 0 else "right" for h in hits}),
    }


# A9 (cold review M7): the off-carriageway count under other vehicle half widths, recomputed with rule 4 on the
# committed rows' start x (nothing else of the rule changes), and whether the size count depends on the table's lower
# bound.  The unit is Table 4's: the independent generations of the pooled batches on which the rule is evaluable.
SENSITIVITY_HALF_WIDTHS_M: Final = (0.8, 0.9, 1.0)


def _off_lane_hit(row: Mapping, lane: Sequence[float], w: float, tol: float) -> bool:
    """Rule 4 (RULES.md): a vehicle whose body [x - w, x + w] is not inside the carriageway, with the census's
    tolerance; every evaluable vehicle of the row."""
    return any(v["x"] - w < lane[0] - tol or v["x"] + w > lane[1] + tol for v in row["rule4"]["vehicles"]
               if v.get("not_evaluable") is None)


def _sensitivity(by_batch: Mapping[str, list], lane: Sequence[float], w: float, tol: float,
                 table_range: Sequence[float], deck_range: Sequence[float], kinds: Mapping) -> dict[str, Any]:
    road = {b: [r for r in by_batch[b] if r["rule4"]["status"] in EVALUABLE] for b in POOLED}
    pooled = [r for b in POOLED for r in road[b]]
    _need(all(v.get("not_evaluable") is None and isinstance(v["x"], (int, float))
              for r in pooled for v in r["rule4"]["vehicles"]), "an evaluable road run with a vehicle without x")
    half_widths = []
    for hw in SENSITIVITY_HALF_WIDTHS_M:
        by = {b: {"k": sum(_off_lane_hit(r, lane, hw, tol) for r in road[b]), "n": len(road[b])} for b in POOLED}
        node = {"half_width_m": hw, "by_batch": by, "pooled": {"k": sum(v["k"] for v in by.values()),
                                                               "n": len(pooled)}}
        if hw == w:  # the census's own half width: the recomputation must give the rows' hits, run by run
            _need([_off_lane_hit(r, lane, hw, tol) for r in pooled] == [r["rule4"]["status"] == "hit" for r in pooled],
                  "rule 4 recomputed at the census's half width differs from the rows")
            _need(node["pooled"]["k"] == kinds["off_lane"]["pooled"]["k"], "the recomputed off-lane count")
        half_widths.append(node)
    # a run is a hit iff the half width exceeds the distance from its start x to the nearer carriageway edge
    # (negative when x is outside); so the count at the census's w holds while w stays in (largest such distance of a
    # hit, smallest of a run without the fault]
    dist = [(min(v["x"] - lane[0], lane[1] - v["x"]) for v in r["rule4"]["vehicles"]) for r in pooled]
    dist = [round(min(d), 6) for d in dist]
    hits = [d for d, r in zip(dist, pooled, strict=True) if r["rule4"]["status"] == "hit"]
    clear = [d for d, r in zip(dist, pooled, strict=True) if r["rule4"]["status"] != "hit"]
    _need(max(hits) < w <= min(clear), "the census's half width is not between the hits' and the others' distances")
    place = [r for b in POOLED for r in by_batch[b] if r["rule5"]["status"] in EVALUABLE]

    def tops(rows: Sequence[Mapping], body: str) -> list[float]:
        return sorted({r["rule5"]["bodies"][body]["top_m"] for r in rows if body in r["rule5"]["bodies"]
                       and r["rule5"]["bodies"][body]["top_m"] is not None})

    size_hits = [r for r in place if r["rule5"]["status"] == "hit"]
    size_clear = [r for r in place if r["rule5"]["status"] != "hit"]
    _need(len(size_hits) == kinds["size"]["pooled"]["k"], "the size hits")
    table_hit, deck_hit = tops(size_hits, "table"), tops(size_hits, "counter")
    _need(len(table_hit) == 1, f"the size hits' table tops {table_hit}: the note says they are one height")
    # a lower bound for the table (the upper one unchanged) leaves the count as it is while no hit's table top rises to
    # it and no other run's table top falls below it: the hits' tops stay below any bound above them, and a bound at or
    # below them changes no hit either, since every hit's deck is out of the deck range as well (checked); a bound
    # above the others' table top (0.75 m) would add them
    deck_alone = sum(1 for r in size_hits if r["rule5"]["bodies"].get("counter", {}).get("out_of_range"))
    other_tops = tops(size_clear, "table")
    _need(len(other_tops) == 1 and max(table_hit) < other_tops[0] <= table_range[1],
          f"the other runs' table tops {other_tops}: the note says they are one height within the range")
    _need(deck_alone == len(size_hits), "a size hit whose deck is in range: a low table bound could change it")
    return {
        "off_lane": {
            "unit": "independent generations of road tasks in the pooled batches with an evaluable vehicle (Table 4)",
            "census_half_width_m": w, "carriageway_x_m": list(lane), "half_widths": half_widths,
            "same_count": {"above_m": max(hits), "up_to_m": min(clear),
                           "what": "the pooled count equals the census's for every half width w with above_m < w <= "
                                   "up_to_m (a run is a hit iff w exceeds its start's distance to the nearer edge)"},
            "start_distance_to_edge_m": {"hits": sorted(hits), "others": sorted(set(clear))},
        },
        "size": {
            "unit": "independent generations of placement tasks in the pooled batches, rule 5 evaluable (Table 4)",
            "table_range_m": list(table_range), "deck_range_m": list(deck_range), "hits": len(size_hits),
            "hit_table_tops_m": table_hit, "hit_deck_tops_m": deck_hit,
            "other_table_tops_m": other_tops, "other_deck_tops_m": tops(size_clear, "counter"),
            "hits_with_the_deck_out_of_range": deck_alone,
            "hits_table_top_m": max(table_hit),
            "lower_bound_unchanged_up_to_m": other_tops[0],
            "what": "the count is unchanged for any table lower bound up to the other runs' table top "
                    "(lower_bound_unchanged_up_to_m): above the hits' table top the hits stay below it, and at or "
                    "below it the deck alone is out of its range in every hit; a bound above the other runs' table "
                    "top would add them",
        },
    }


def _lane_test(x: float, lane: Sequence[float], w: float) -> float:
    return max(0.0, lane[0] - (x - w), (x + w) - lane[1])


def _seeded(starts: Mapping, mutants: Mapping, parents: Mapping, operator_checks: Mapping,
            lane: Sequence[float], w: float) -> dict[str, Any]:
    """The seeded off-lane faults: start x and off_road_m from the job files, the checker's verdict and, per mutant,
    the checker's predicates that failed and did not fail on the parent with the same seed."""
    _need(starts["constants"] == {"carriageway_x_m": list(lane), "half_width_m": w},
          "the off-lane export's constants are not the census's")
    parent_x = {r["x"] for r in starts["parents"]}
    _need(len(parent_x) == 1, f"the parents start the vehicle at {parent_x}")
    template_x = parent_x.pop()
    coverage = {(r["operator_id"], r["placement"]): r for r in operator_checks["rows"]}
    parent_rows = {(r["task_id"], r["seed"]): r for r in parents["rows"] if not r["errored"]}
    items = {i["item_id"]: i for i in mutants["items"]}
    operators, records = [], []
    for op in starts["operators"]:
        runs = [r for r in starts["mutants"] if r["operator_id"] == op["operator_id"]]
        xs = {r["x"] for r in runs}
        _need(len(xs) == 1, f"{op['operator_id']}: start x {xs} differs between runs")
        x = xs.pop()
        edits = {e["value"] for e in op["edits"]}
        _need(edits == {x}, f"{op['operator_id']}: the job files' start x {x} is not the operator's value {edits}")
        off = _lane_test(x, lane, w)
        _need(all(abs(r["off_road_m"] - off) < 1e-9 for r in runs), f"{op['operator_id']}: off_road_m differs")
        operators.append({"operator_id": op["operator_id"], "start_x": x, "offset_m": abs(x - template_x),
                          "off_road_m": off, "parents": sorted(op["bases"]), "runs": len(runs)})
        for base in sorted(op["bases"]):
            (placement,) = op["placements"]
            item_id = f"{op['operator_id']}__{base}__{placement}"
            cov = coverage[(op["operator_id"], placement)]
            seeds = sorted((r for r in mutants["rows"] if r["item_id"] == item_id and not r["errored"]),
                           key=lambda r: r["seed"])
            by_seed = {}
            for r in seeds:
                p = parent_rows[(base, r["seed"])]
                by_seed[str(r["seed"])] = sorted(set(r["failed_predicates"]) - set(p["failed_predicates"]))
            sets = [set(v) for v in by_seed.values()]
            every, some = set.intersection(*sets), set.union(*sets)
            matching = sorted(set(cov["execution_predicates"]) & some)
            records.append({
                "item_id": item_id, "operator_id": op["operator_id"], "parent": base,
                "checker_majority": "pass" if items[item_id]["majority_pass"] else "fail",
                "runs_failed": {"k": sum(not r["passed"] for r in seeds), "n": len(seeds)},
                "matching_check": {"coverage": cov["a_priori_coverage"], "predicates": list(cov["execution_predicates"]),
                                   "note": cov["note"], "failed": matching},
                "failed_not_on_parent": {"every_seed": sorted(every), "some_seeds": sorted(some - every),
                                         "by_seed": by_seed},
            })
    fails = [r for r in records if r["checker_majority"] == "fail" and not r["matching_check"]["failed"]]
    common = set.intersection(*(set(r["failed_not_on_parent"]["every_seed"]) for r in records))
    offsets = {o["offset_m"] for o in operators}
    _need(len(offsets) == 1, f"the two operators move the vehicle by {offsets}")
    sides = {"left" if o["start_x"] < template_x else "right": o for o in operators}
    _need(sorted(sides) == ["left", "right"], "the two operators do not move the vehicle to both sides")
    return {
        "template_start_x": template_x,
        "injected_offset_m": offsets.pop(),
        "operators": operators,
        "sides": sides,
        "mutants": records,
        "failed_without_matching_check": {"k": len(fails), "n": len(records)},
        "common_failed_predicates": sorted(common),
        "note": ("the checker has no check of the vehicle against the carriageway (wp1_operator_checks_v3.json: "
                 "coverage none, 'the carriageway is not in the scene; no lane check'); it fails every seeded "
                 "off-lane mutant by majority through predicates of the pedestrian conflict that did not fail on "
                 f"the parent with the same seed; common to every run of the {len(records)} mutants: "
                 f"{', '.join(sorted(common))}"),
    }


def fault_census(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """The ``census`` dict of ``review_v1.json``."""
    try:
        return _fault_census(inputs)
    except (KeyError, TypeError, IndexError, ValueError) as error:
        if isinstance(error, ReviewError):
            raise
        raise ReviewError(f"census: malformed input ({error!r})") from None


def _fault_census(inputs: Mapping[str, Any]) -> dict[str, Any]:
    census, recurrence = inputs["census"], inputs["recurrence"]
    if "census_sha256" in inputs:
        _need(recurrence["header"]["census"]["sha256"] == inputs["census_sha256"], "recurrence.json is not of this "
              "census.json")
        _need(inputs["first_scene"]["sources"][CENSUS] == inputs["census_sha256"], "the first-scene export is not of "
              "this census.json")
    rows, dependent, counts = _rows(census, recurrence)
    independent = [r for r in rows if (r["batch"], r["run_id"]) not in dependent]
    by_batch = _batch_rows(independent)
    every_batch = _batch_rows(rows)
    pooled = [r for b in POOLED for r in by_batch[b]]
    pooled_all = [r for b in POOLED for r in every_batch[b]]
    group_of = {cb: key for key, _, _, cbs, _, _ in BATCHES for cb in cbs}

    c = census["header"]["constants"]
    lane, w = c["carriageway_x_m"]["value"], c["half_vehicle_width_m"]["value"]
    (lane_check,) = [a for a in inputs["checks"]["added"] if a["id"] == "LANE"]
    (carriageway,) = [k for k in lane_check["constants"] if k["name"] == "carriageway x"]
    _need(carriageway["value"] == lane, f"the added check LANE's carriageway {carriageway['value']} is not the "
          f"census's {lane}")
    (size_check,) = [a for a in inputs["checks"]["added"] if a["id"] == "SIZE"]
    size_ranges = {k["name"]: k["value"] for k in size_check["constants"]}
    _need(size_ranges == {"table top": c["table_top_m"]["value"], "cart deck": c["counter_top_m"]["value"]},
          "the added check SIZE's ranges are not the census's")

    kinds = _kinds(by_batch, recurrence, pooled_all)
    _geometry_hits(kinds, by_batch, inputs)
    words = {r["task_id"] for r in independent}
    per_wording = [sum(1 for r in independent if r["task_id"] == t) for t in sorted(words)]
    retry_only = sum(1 for r in pooled if r["rule3"]["hit"] and r["rule3"]["only_a"])
    _need(retry_only == recurrence["rates"]["rule3_only_a_retries"]["pooled"]["total"]["independent"]["k"],
          "runs with only an infrastructure retry")
    renamed = census["deck_renamed"]["runs"]
    _need(len(renamed) == len(census["header"]["data_fit"]["deck_renamed"]["runs"]), "deck_renamed lists differ")
    off_lane = _off_lane(pooled, group_of)
    off_lane["pedestrian_path"] = _pedestrian_paths(pooled, off_lane["hits"], group_of)
    seeded = _seeded(inputs["starts"], inputs["mutants"], inputs["parents"], inputs["operator_checks"], lane, w)
    _need(seeded["template_start_x"] == off_lane["template_start_x"], "the parents of the seeded faults and the "
          "templates of the off-carriageway runs start the vehicle at different x")
    _need(len(off_lane["hits"]) == kinds["off_lane"]["pooled"]["k"], "the figure's starts are not the table's hits")
    return {
        "batches": [{"key": k, "name": n, "head": h, "census_batches": list(cb), "rate_group": g, "pooled": p}
                    for k, n, h, cb, g, p in BATCHES],
        "batch_count": len(BATCHES),
        **counts,
        "wordings": len(words),
        "generations_per_wording": {"mean": statistics.fmean(per_wording), "min": min(per_wording),
                                    "max": max(per_wording)},
        "kinds": kinds,
        "reading": "amendments A2 (rule 1) and A3 (deck) of RULES.md, the census's primary reading",
        "first_reading": _first_reading(by_batch, census["summary"], rows),
        "overlaps": _overlaps(pooled),
        "pre_engine_retry_only": retry_only,
        "size_templates": _size_templates(by_batch),
        "planner_replies": _planner_replies(census),
        "malformed_code_fence": _malformed_code_fence(rows),
        "batch_runs": {key: {"runs": len(every_batch[key]), "independent": len(by_batch[key])} for key, *_ in BATCHES},
        "deck_renamed": {"runs": len(renamed), "of": "all census runs (amendment A3; observation only)"},
        "constants": {"carriageway_x_m": list(lane), "half_width_m": w, "table_top_m": list(c["table_top_m"]["value"]),
                      "deck_top_m": list(c["counter_top_m"]["value"])},
        "off_lane": off_lane,
        "seeded": seeded,
        "reconciliation": _reconciliation(every_batch, dependent, inputs),
        "sensitivity": _sensitivity(by_batch, lane, w, c["tolerance_m"], list(c["table_top_m"]["value"]),
                                    list(c["counter_top_m"]["value"]), kinds),
    }


# ---------- LaTeX (table_census) ----------

def _int(value: int) -> str:
    return format_value(value, "int")


def _kn_tex(node: Mapping) -> str:
    return f"{_int(node['k'])}/{_int(node['n'])}"


def _dec(value: float, places: int) -> str:
    return format_value(value, "dec", places)


def _note(c: Mapping) -> str:
    k, st = c["kinds"], c["size_templates"]
    size = k["size"]
    pooled = size["first_scene"]["pooled"]
    _need(k["off_lane"]["by_batch"]["rerun"]["n"] == 0, "the note says the real-height rerun has no road task")
    _need(all(c["batch_runs"]["rerun"]["independent"] == k[key]["by_batch"]["rerun"]["n"]
              for key in ("no_spec", "malformed", "pre_engine")), "the note's rerun count is not the rate's n")
    _need(pooled["no_engine_why"] == ["build failed"], "the note says the scenes that did not reach the engine "
          "failed to build")
    # the added checks left the table in A8 round 2; the macro descriptions (CensusSizeAddedNoResult,
    # CensusOffLaneAddedNoResult) still state these two identities
    _need(size["no_result_are_the_checker_failed"] and k["off_lane"]["added_check_no_result"] == 0,
          "the runs without an added-check result are the ones the checker did not pass")
    _need(size["added_check_no_result"] == pooled["no_engine"] + pooled["failed"],
          "the added check is not computed for the runs not passed: not reaching the engine, or fail")
    _need(not k["off_lane"]["first_scene"]["pooled"]["failed_checks"], "the note names failed checks for size only")
    # A8 round 2: the note names the failed predicates by what they test (grasp, placement, contact, outcome) and says
    # every failed run failed all of them
    failed = pooled["failed_checks"]
    _need(sorted(failed) == sorted(GRASP_AND_PLACEMENT) and set(failed.values()) == {pooled["failed"]},
          f"the note says each of the {pooled['failed']} failed size runs failed the same "
          f"{len(GRASP_AND_PLACEMENT)} grasp, placement, contact and outcome predicates")
    return (
        # A12 (page budget, PM): independent generations, value and reference geometry are Section 4's definitions
        "(a) Independent generations (Section~\\ref{sec:method}); the real-height rerun "
        f"({_int(c['batch_runs']['rerun']['independent'])} runs) is not shown. $n$: runs of the batch, or of its "
        "road tasks (off-carriageway) or placement tasks (size). Wordings (of the row's tasks): with the fault in a "
        "run / all. Geometry faults are sought only with a specification. Before the engine: "
        f"{_int(c['pre_engine_retry_only'])} runs not counted whose only reason was a retried infrastructure failure. "
        "Size: all "
        f"{_int(st['low']['n'])} runs from {_dec(st['low']['table_top_m'], 2)}\\,m table-top templates, none of "
        f"{_int(st['real']['n'])} from {_dec(st['real']['table_top_m'], 2)}\\,m. (b) Value and reference "
        "geometry as in Section~\\ref{sec:method}. Verdicts: on the first scene, which every passed run used. Not "
        "reaching the engine: build failed. Fail: each run failed the "
        f"same {_int(len(GRASP_AND_PLACEMENT))} grasp, placement, contact and outcome predicates, none on height."
    )


# (b): the fault kind's attributes, set under its name in the head (not a data row), and the rows by verdict
ATTRIBUTE_LABEL: Final = "Value; reference geometry"
GEOMETRY_ROWS: Final = (
    ("Not reaching the engine", lambda g: _int(g["first_scene"]["pooled"]["no_engine"])),
    ("The checker's verdict: pass", lambda g: _int(g["first_scene"]["pooled"]["passed"])),
    ("The checker's verdict: fail", lambda g: _int(g["first_scene"]["pooled"]["failed"])),
)
CAPTION: Final = "Faults in the planner's first scenes. In (a) rows overlap, so a column does not sum."


def table_census_tex(c: Mapping) -> str:
    """The ``table_census`` block: a single-column float, label ``tab:census``, from the stored ``census`` dict."""
    heads = [b["head"] for b in c["batches"] if b["pooled"]]
    k = c["kinds"]
    rows = [f"{k[key]['name']} & " + " & ".join(_kn_tex(k[key]["by_batch"][b]) for b in POOLED)
            + f" & {_kn_tex(k[key]['pooled'])} & {_kn_tex(k[key]['wordings'])} \\\\"
            for key, *_ in KINDS]
    geometry = [f"{label} & " + " & ".join(cell(k[key]) for key in GEOMETRY) + " \\\\" for label, cell in GEOMETRY_ROWS]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        LINESPREAD,
        "\\scriptsize",
        "\\setlength{\\tabcolsep}{3pt}",
        f"\\caption{{{CAPTION}}}",
        "\\label{tab:census}",
        "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}lrrrrr@{}}",
        "\\toprule",
        "(a) Fault & " + " & ".join(heads) + " & Pooled & Wordings \\\\",
        "\\midrule",
        *rows,
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\vspace{1pt}",
        "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}lrr@{}}",
        "\\toprule",
        "(b) Runs with the fault & " + " & ".join(f"{k[key]['name']}, {_int(k[key]['first_scene']['pooled']['hits'])}"
                                                  for key in GEOMETRY) + " \\\\",
        f"\\emph{{{ATTRIBUTE_LABEL}}} & " + " & ".join(
            f"\\emph{{{VALUE_WORDS[k[key]['value']]}; {REFERENCE_WORDS[k[key]['reference']]}}}" for key in GEOMETRY)
        + " \\\\",
        "\\midrule",
        *geometry,
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {_note(c)}\\par}}",
        "\\end{table}",
    ]
    return "\n".join(lines) + "\n"
