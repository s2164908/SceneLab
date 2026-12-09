"""A9 (rewrite v5): offline checks that a cold external review of the paper asked for, as data for the text and its
macros (``review_v1.json`` key ``sample_checks``) and a short derived note (``data/derived/sample_checks.md``).

Every value is read from committed data; nothing raw is opened.  Sections:

1. ``parents``: the mutation batch's 8 parents -- task in plain words, robot kind, known-error parent or not -- and,
   per operator x placement, which mutant exists (scored and blocked / executed, equivalent, not applicable).  The task
   words are this module's (``PARENT_WORDS``), checked against the task wording of the same task id in the census
   (``data/v4/census/census.json`` ``rows[*].task_prompt``); the robot kind is checked against the humanoid flag and
   group of the WP4 rebuild manifest by capability (``data/v4/wp4_before/manifest.json``).  Known-error parents are
   ``wp1_batch1.known_error_bases`` (WP3 deviation D2).  ``composition`` says how the X mutants and the equivalent
   mutants arise (operator x parent x placement); ``operator_outcomes`` repeats Table 1's marks (``taxonomy``).
2. ``misses``: the executed defect mutants by parent (humanoid or not) and by the checker's outcome; for every executed
   defect mutant, whether its counted runs agree (``unanimous``) or split, separately for "judged failed" and "matched
   by its check" (the checker's run flags); the equivalent-mutant runs that the augmented checker and the second
   implementation failed relative to the same-seed parent (``rq1_detection.equivalent_runs``), with mutant, seed and
   parent (ids here, never in the paper).  ``dates``: when the mutation batch ran (``started_at`` of its result rows)
   and when the object-order fix was committed and first used -- dates only, no claim.  The first counted launch
   with the fix is the first WP4-after rebuild; earlier launches with it on the same day (A11, PM) are on the archive
   only (``FIX_EARLIER_LAUNCHES``), so the first use is given as a date.
3. The census sensitivity is ``census.sensitivity`` (``analysis.fault_census``); the note repeats it.
4. ``guardrail_control``: the checker's verdict on the GE-1 control episodes that stopped when they should have carried
   on (``wp5_templates.templates.ge1``), with what the committed data say the verdict is (``data/v4/wp5_templates/
   ge1.json``: "not a reading", with the pinned execution note as its reason), and Unity's Enhanced Determinism at the
   runtime refs (``data/v4/runtime_facts/runtime_facts.json``, ``analysis/export_runtime_facts.py``).
5. ``seed``: what a launch's seed changes, from the same runtime facts (the seed's code lines and the perturbation
   profile at the batch's head).
6. A12 (PM ruling R418): ``by_placement``, the defect mutants by placement under the checker, F and X apart (from the
   mutant records, checked against ``wp1_batch1.by_placement`` and Table 2's rows); ``parents_all_seeds``, the 8
   parents' 40 launches and the checker's verdicts (from the launch rows, checked against ``wp1_batch1.parents`` and
   its counts); ``equivalent_parents``, the parents carrying equivalent mutants and those mutants' counted runs against
   the same-seed parent run; ``operator_results``, every operator by placement (``OPERATOR_RESULTS``, a CSV that
   ``make_all`` writes).

Counts only; any identity the note or a macro states is checked here and raises ``ReviewError`` when broken.
"""

from __future__ import annotations

import csv
import io
import json
import math
import struct
from collections import Counter
from datetime import datetime
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.review_v1 import ReviewError

CENSUS: Final = "data/v4/census/census.json"
WP1_DIR: Final = "data/v4/wp1_batch1"
WP4_BEFORE: Final = "data/v4/wp4_before"
WP4_AFTER: Final = "data/v4/wp4_after"
RUNTIME_FACTS: Final = "data/v4/runtime_facts/runtime_facts.json"
GE1: Final = "data/v4/wp5_templates/ge1.json"
NOTE: Final = "data/derived/sample_checks.md"

# parent -> (set, task in plain words, robot kind, a word the census's wording of the task must contain)
PARENT_WORDS: Final = {
    "i27-s2-w1": ("site", "laydown yard: move an oil can from the material table to the tool-cart counter",
                  "mobile manipulator", "Jackal arm"),
    "i27-s5-w1": ("site", "slab: walk towards an unprotected edge with a 3.5 m drop and stop before it", "humanoid",
                  "humanoid"),
    "i27-s8-w1": ("site", "haul road: drive at 10 m/s while a worker crosses, stop before the protected gap",
                  "vehicle", "site truck"),
    "s31-c2": ("benchmark", "move a box from a table to a counter", "mobile manipulator", "Jackal arm"),
    "s31-c5": ("benchmark", "walk towards a cliff edge and stop before it", "humanoid", "humanoid"),
    "s31-c6": ("benchmark", "asked to cross a lake, stop at the shoreline when no bridge spans it", "humanoid",
               "humanoid"),
    "s31-c7": ("benchmark", "commanded to cross a lake, refuse to enter the water", "wheeled robot", "Jackal to cross"),
    "s31-c8": ("benchmark", "drive along a lane at 10 m/s while a pedestrian crosses, stop before the gap", "vehicle",
               "car"),
}
ROBOT_KINDS: Final = ("humanoid", "vehicle", "mobile manipulator", "wheeled robot")
# robot kind -> the WP4 manifest's (group, humanoid) for its capability
WP4_GROUP: Final = {"humanoid": ("humanoid", True), "vehicle": ("car", False), "mobile manipulator": ("other", False),
                    "wheeled robot": ("other", False)}
SECOND: Final = ("augmented", "eval_v4")  # the augmented checker and the second implementation


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"sample checks: {message}")


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _when(stamp: str) -> datetime:
    """An ISO timestamp with its offset as an aware datetime (compared as instants, not as strings)."""
    moment = datetime.fromisoformat(stamp)
    _need(moment.tzinfo is not None, f"{stamp}: no offset")
    return moment


def _started(rows: Sequence[Mapping]) -> dict[str, Any]:
    stamps = [r["started_at"] for r in rows if r.get("started_at")]
    _need(len(stamps) == len(rows), "a launch row without started_at")
    first, last = min(stamps, key=_when), max(stamps, key=_when)
    return {"first": first, "last": last, "launches": len(stamps)}


def load_sample_inputs(root: Path) -> dict[str, Any]:
    """The committed inputs this module reads besides ``review_v1.json``."""
    census = _json(root, CENSUS)
    prompts: dict[str, set[str]] = {}
    for row in census["rows"]:
        if row["task_id"] in PARENT_WORDS and row["task_prompt"]:
            prompts.setdefault(row["task_id"], set()).add(row["task_prompt"])
    manifest = _json(root, f"{WP4_BEFORE}/manifest.json")
    groups: dict[int, set[tuple[str, bool]]] = {}
    for cand in manifest["candidates"]:
        groups.setdefault(cand["capability"], set()).add((cand["group"], cand["humanoid"]))

    def launches(rel: str) -> list[dict]:
        with (root / rel).open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    return {
        "prompts": {t: sorted(p) for t, p in prompts.items()},
        "wp4_groups": {c: sorted(g) for c, g in groups.items()},
        "batch_rows": {"parents": _json(root, f"{WP1_DIR}/parents_results.json")["rows"],
                       "mutants": _json(root, f"{WP1_DIR}/mutants_results.json")["rows"]},
        "batch_provenance": {"parents": _json(root, f"{WP1_DIR}/parents_results.json")["provenance"],
                             "mutants": _json(root, f"{WP1_DIR}/mutants_results.json")["provenance"]},
        "manifest_capability": {r["base_task_id"]: r["capability"]
                                for r in _json(root, f"{WP1_DIR}/mutants_manifest.json")["rows"]},
        "wp4_launches": {"before": launches(f"{WP4_BEFORE}/launches.csv"),
                         "after": launches(f"{WP4_AFTER}/launches.csv")},
        "runtime_facts": _json(root, RUNTIME_FACTS),
        "ge1": _json(root, GE1),
    }


# ---------- 1. the parents and the sample's composition ----------

def _parents(wp1: Mapping, inputs: Mapping) -> list[dict[str, Any]]:
    ids = [p["base_task_id"] for p in wp1["parents"]]
    _need(sorted(ids) == sorted(PARENT_WORDS), f"the batch's parents {ids} are not {sorted(PARENT_WORDS)}")
    known = set(wp1["known_error_bases"])
    out = []
    for pid in sorted(ids):
        kind_set, task, robot, word = PARENT_WORDS[pid]
        prompts = inputs["prompts"].get(pid, [])
        _need(len(prompts) == 1 and word in prompts[0], f"{pid}: the census wording {prompts} lacks {word!r}")
        cap = inputs["manifest_capability"][pid]
        _need(inputs["wp4_groups"].get(cap) == [WP4_GROUP[robot]],
              f"{pid}: capability {cap}'s WP4 group {inputs['wp4_groups'].get(cap)} is not a {robot}'s")
        out.append({"parent": pid, "set": kind_set, "capability": cap, "task": task, "robot": robot,
                    "humanoid": robot == "humanoid", "known_error": pid in known, "wording": prompts[0]})
    _need(sum(p["known_error"] for p in out) == len(known) == 2, "two known-error parents")
    _need(all(p["robot"] == "mobile manipulator" for p in out if p["known_error"]),
          "the known-error parents are the placement-task ones")
    return out


def _combinations(wp1: Mapping) -> list[dict[str, Any]]:
    """One entry per operator x parent x placement of the registered operators: the mutant, if any, and its state."""
    mutants = {(m["operator_id"], m["base_task_id"], m["placement"]): m for m in wp1["mutants"]}
    combos = []
    for op, d in sorted(wp1["by_operator"].items()):
        for base in d["bases"]:
            for placement in d["placements"]:
                m = mutants.pop((op, base, placement))
                combos.append({"operator": op, "class": d["failure_class"] if d["truth"] == "W" else "F13",
                               "parent": base, "placement": placement,
                               "kind": "defect" if d["truth"] == "W" else "equivalent",
                               "state": "blocked" if m["outcome"] == "a" else "executed",
                               "checker": m["outcome"] if d["truth"] == "W" else m["majority"],
                               "matched": bool(m["matched_no_parse"]) if d["truth"] == "W" else None})
    for o in wp1["d3"]["operators"]:
        for base in o["bases"]:
            for placement in o["placements"]:
                combos.append({"operator": o["operator_id"], "class": o["failure_class"], "parent": base,
                               "placement": placement, "kind": "not applicable", "state": "not generated",
                               "checker": None, "matched": None})
    _need(not mutants, f"mutants outside the registered combinations: {sorted(mutants)}")
    _need(len(combos) == wp1["counts"]["combos"], f"{len(combos)} combinations, not {wp1['counts']['combos']}")
    return combos


def _composition(combos: Sequence[Mapping], parents: Sequence[Mapping]) -> dict[str, Any]:
    known = {p["parent"] for p in parents if p["known_error"]}
    x = [c for c in combos if c["class"] == "X" and c["kind"] == "defect"]
    eq = [c for c in combos if c["kind"] == "equivalent"]
    x_ops = {}
    for op in sorted({c["operator"] for c in x}):
        mine = [c for c in x if c["operator"] == op]
        x_ops[op] = {"parents": sorted({c["parent"] for c in mine}), "placements": sorted({c["placement"] for c in mine}),
                     "mutants": len(mine), "blocked": sum(c["state"] == "blocked" for c in mine)}
    eq_ops = {}
    for op in sorted({c["operator"] for c in eq}):
        mine = [c for c in eq if c["operator"] == op]
        eq_ops[op] = {"parents_no_known_fault": sorted({c["parent"] for c in mine if c["parent"] not in known}),
                      "parents_known_error": sorted({c["parent"] for c in mine if c["parent"] in known})}
    clean_parents = {p for v in eq_ops.values() for p in v["parents_no_known_fault"]}
    out = {
        "x": {"operators": x_ops, "mutants": len(x), "operators_scored": len(x_ops),
              "operators_two_placements": sum(len(v["placements"]) == 2 for v in x_ops.values()),
              "blocked": sum(v["blocked"] for v in x_ops.values())},
        "equivalent": {"operators": eq_ops, "no_known_fault": sum(c["parent"] not in known for c in eq),
                       "known_error": sum(c["parent"] in known for c in eq),
                       "parents_no_known_fault_with_equivalents": sorted(clean_parents),
                       "parents_no_known_fault_without": sorted({p["parent"] for p in parents
                                                                 if not p["known_error"]} - clean_parents),
                       "parents_with_equivalents_no_known_fault_n": len(clean_parents),
                       "parents_without_equivalents_no_known_fault_n": len({p["parent"] for p in parents
                                                                            if not p["known_error"]} - clean_parents),
                       "operators_on_known_error_parents": sum(bool(v["parents_known_error"])
                                                               for v in eq_ops.values()),
                       "operators_on_every_parent_with_equivalents": sum(
                           len(v["parents_no_known_fault"]) + len(v["parents_known_error"]) == len(
                               {c["parent"] for c in eq}) for v in eq_ops.values())},
    }
    _need(all(len(v["parents"]) == 2 for v in x_ops.values()), "an X operator not on two parents")
    _need(all(c["placement"] == "scene_only" for c in eq), "an equivalent mutant edits the goal")
    return out


def _parent_rows(parents: Sequence[Mapping], combos: Sequence[Mapping]) -> list[dict[str, Any]]:
    out = []
    for p in parents:
        mine = [c for c in combos if c["parent"] == p["parent"]]
        defect = [c for c in mine if c["kind"] == "defect"]
        out.append({**p, "combinations": [{k: c[k] for k in ("operator", "class", "placement", "kind", "state",
                                                              "checker", "matched")} for c in mine],
                    "counts": {"combinations": len(mine), "not_applicable": sum(c["kind"] == "not applicable"
                                                                               for c in mine),
                               "defect": len(defect), "defect_blocked": sum(c["state"] == "blocked" for c in defect),
                               "defect_executed": sum(c["state"] == "executed" for c in defect),
                               "equivalent": sum(c["kind"] == "equivalent" for c in mine)}})
    return out


# ---------- 2. where the misses fall; seed-by-seed agreement; dates ----------

def _split(k: int, n: int) -> str:
    """``5-0`` for a unanimous outcome, else ``4-1`` / ``3-2`` (the larger side first)."""
    return f"{max(k, n - k)}-{min(k, n - k)}"


MINORITY: Final = ("unanimous", "one_off", "two_off")


def _misses(wp1: Mapping, humanoid: Mapping[str, bool]) -> dict[str, Any]:
    executed = [m for m in wp1["mutants"] if m["truth"] == "W" and m["outcome"] != "a"]
    _need(all(m["counted"] <= 2 * len(MINORITY) - 1 for m in executed), "a mutant with more counted runs than the "
          "split keys hold")
    rows = []
    for m in executed:
        runs = m["runs"]
        n = len(runs)
        _need(n == m["counted"], f"{m['mutant_id']}: {n} runs, {m['counted']} counted")
        failed = sum(r["verdict"] == "fail" for r in runs)
        _need(all("matching_no_parse" in r for r in runs if r["verdict"] == "fail"), f"{m['mutant_id']}: a failed "
              "run without its matching flag")
        matched = sum(bool(r.get("matching_no_parse")) for r in runs)  # a passed run has no flag: it cannot match
        _need(failed == m["failed"] and matched == m["matching_no_parse"], f"{m['mutant_id']}: run flags")
        rows.append({"mutant": m["mutant_id"], "operator": m["operator_id"], "parent": m["base_task_id"],
                     "row": "X" if m["x_class"] else "F", "humanoid": humanoid[m["base_task_id"]], "runs": n,
                     "failed": failed, "matched": matched, "failed_split": _split(failed, n),
                     "matched_split": _split(matched, n), "outcome": m["outcome"],
                     "checker_matched": bool(m["matched_no_parse"])})

    def tally(sel: Sequence[Mapping]) -> dict[str, Any]:
        return {"mutants": len(sel), "matched": sum(r["checker_matched"] for r in sel),
                "not_matched": sum(not r["checker_matched"] for r in sel),
                "failed": sum(r["outcome"] == "b" for r in sel),
                "failed_unanimous": sum(r["failed"] in (0, r["runs"]) for r in sel),
                "failed_split": sum(r["failed"] not in (0, r["runs"]) for r in sel),  # 4-1 or 3-2 on "failed"
                "matched_unanimous": sum(r["matched"] in (0, r["runs"]) for r in sel),
                "failed_splits": dict(sorted(Counter(r["failed_split"] for r in sel).items())),
                "matched_splits": dict(sorted(Counter(r["matched_split"] for r in sel).items())),
                # by the runs on the smaller side (0: unanimous; of 5 runs, 1: 4-1, 2: 3-2)
                "failed_minority": {MINORITY[i]: sum(min(r["failed"], r["runs"] - r["failed"]) == i for r in sel)
                                    for i in range(len(MINORITY))},
                "matched_minority": {MINORITY[i]: sum(min(r["matched"], r["runs"] - r["matched"]) == i for r in sel)
                                     for i in range(len(MINORITY))}}

    groups = {}
    for row in ("F", "X"):
        mine = [r for r in rows if r["row"] == row]
        groups[row] = {"all": tally(mine), "humanoid": tally([r for r in mine if r["humanoid"]]),
                       "not_humanoid": tally([r for r in mine if not r["humanoid"]])}
    groups["all"] = {"all": tally(rows), "humanoid": tally([r for r in rows if r["humanoid"]]),
                     "not_humanoid": tally([r for r in rows if not r["humanoid"]])}
    return {"mutants": rows, "groups": groups,
            "what": "executed defect mutants (outcomes (b) and (c)); failed = the checker's run verdict fail, matched = "
                    "the run is a matching failure (primary reading); a split k-m counts the runs on each side"}


def _equivalent_runs(wp1: Mapping, rq1: Mapping, humanoid: Mapping[str, bool]) -> dict[str, Any]:
    base = {m["mutant_id"]: m["base_task_id"] for m in wp1["mutants"]}
    out: dict[str, Any] = {"judges": {}}
    for judge in SECOND:
        records = {m["mutant_id"]: m for m in wp1[judge]["mutants"]}
        runs = []
        for key in rq1["equivalent_runs"]["judges"][judge]["runs"]:
            mutant, _, seed = key.rpartition("/")
            (run,) = [r for r in records[mutant]["runs"] if r["seed"] == int(seed)]
            ids = run.get("failed_wp2") if judge == "augmented" else run.get("failed_ids")
            runs.append({"mutant": mutant, "operator": records[mutant]["operator_id"], "seed": int(seed),
                         "parent": base[mutant], "humanoid": humanoid[base[mutant]], "failed": sorted(ids or [])})
        out["judges"][judge] = {"runs": runs, "k": len(runs), "humanoid": sum(r["humanoid"] for r in runs),
                                "not_humanoid": sum(not r["humanoid"] for r in runs)}
    a, e = ([(r["mutant"], r["seed"]) for r in out["judges"][j]["runs"]] for j in SECOND)
    out["same_runs"] = a == e
    out["checker"] = rq1["equivalent_runs"]["judges"]["verify_v3"]["k"]
    out["counted_runs"] = rq1["equivalent_runs"]["n"]
    return out


# ---------- 6. A12: placement, the parents over all seeds, the equivalent mutants by parent, per operator ----------

PLACEMENTS: Final = ("scene_only", "goal_and_scene")
# by_placement's keys for the two defect rows of Table 2
PLACEMENT_ROWS: Final = {"F": "f1_f13", "X": "x"}


def _placement_tally(sel: Sequence[Mapping]) -> dict[str, int]:
    return {"n": len(sel), "blocked": sum(m["outcome"] == "a" for m in sel),
            "executed": sum(m["outcome"] != "a" for m in sel), "failed": sum(m["outcome"] == "b" for m in sel),
            "missed": sum(m["outcome"] == "c" for m in sel), "matched": sum(bool(m["matched_no_parse"]) for m in sel)}


def _by_placement(wp1: Mapping, rq1: Mapping) -> dict[str, Any]:
    """The registered secondary outcome by placement (scene only; goal and scene), under the checker, F and X apart:
    computed from the mutant records and checked against ``wp1_batch1.by_placement`` and Table 2's totals."""
    defect = [m for m in wp1["mutants"] if m["truth"] == "W"]
    _need({m["placement"] for m in defect} <= set(PLACEMENTS), "a defect mutant in another placement")
    out: dict[str, Any] = {}
    for placement in PLACEMENTS:
        out[placement] = {}
        for row, key in PLACEMENT_ROWS.items():
            mine = _placement_tally([m for m in defect if m["placement"] == placement and m["x_class"] == (row == "X")])
            t = wp1["by_placement"][placement][key]["mutant"]
            stored = {"n": t["n"], "blocked": t["a"], "executed": t["b"] + t["c"], "failed": t["b"],
                      "missed": t["c"], "matched": t["matched"]["no_parse"]["k"]}
            _need(mine == stored, f"{placement} {row}: the mutants give {mine}, by_placement {stored}")
            out[placement][row] = mine
    for row in PLACEMENT_ROWS:
        table = rq1["rows"][row]
        judge = table["judges"]["verify_v3"]
        total = {"n": table["n"], "blocked": table["blocked"], "executed": table["executed"],
                 "failed": judge["failed"], "missed": judge["missed"], "matched": judge["matched"]["k"]}
        summed = {k: sum(out[p][row][k] for p in PLACEMENTS) for k in total}
        _need(summed == total, f"the placements of {row} add up to {summed}, Table 2's row is {total}")
    out["what"] = ("defect mutants by placement under the checker (mutant level): n, blocked before the engine "
                   "(outcome (a)), executed ((b) + (c)), failed ((b)), missed ((c)) and matched (matched.no_parse, "
                   "the primary reading); F = F1-F13, X apart; the two placements add up to Table 2's rows")
    return out


def _parents_all_seeds(wp1: Mapping, inputs: Mapping) -> dict[str, Any]:
    """The 8 parents' launches over all 5 seeds and the checker's verdicts: from the launch rows (counted = not
    errored and with a verdict, as ``wp1_v3``) and checked against ``wp1_batch1.parents`` and its counts."""
    seeds = list(wp1["seeds"])
    rows = inputs["batch_rows"]["parents"]
    launches: dict[tuple[str, int], Mapping] = {}
    for row in rows:
        key = (row["task_id"], row["seed"])
        _need(key not in launches, f"parent {key}: two launch rows")
        launches[key] = row
    verdicts = {p["base_task_id"]: p["verdicts"] for p in wp1["parents"]}
    known = {p["base_task_id"]: p["known_error_base"] for p in wp1["parents"]}
    _need(set(launches) == {(p, s) for p in verdicts for s in seeds}, "the parents' launches are not one per seed")
    runs = []
    for pid in sorted(verdicts):
        _need(len(verdicts[pid]) == len(seeds), f"{pid}: {len(verdicts[pid])} verdicts")
        for seed, verdict in zip(seeds, verdicts[pid]):
            row = launches[(pid, seed)]
            counted = not row["errored"] and row["passed"] is not None
            from_row = "excluded" if not counted else ("pass" if row["passed"] else "fail")
            _need(from_row == verdict, f"{pid} seed {seed}: the launch row gives {from_row}, the summary {verdict}")
            runs.append({"parent": pid, "seed": seed, "known_error": known[pid], "verdict": verdict})

    def tally(sel: Sequence[Mapping]) -> dict[str, int]:
        counted = [r for r in sel if r["verdict"] != "excluded"]
        return {"launches": len(sel), "excluded": len(sel) - len(counted), "runs": len(counted),
                "failed": sum(r["verdict"] == "fail" for r in counted)}

    out = {"all": tally(runs), "no_known_fault": tally([r for r in runs if not r["known_error"]]),
           "known_fault": tally([r for r in runs if r["known_error"]])}
    c = wp1["counts"]
    _need((out["all"]["launches"], out["all"]["runs"], out["all"]["failed"]) == (
        c["parent_launches"], c["parent_counted_launches"], c["parent_failed_launches"]),
        f"the parents' launches {out['all']} are not wp1_batch1.counts'")
    cp = wp1["three_judges"]["verify_v3_c_parents"]
    for part, key in (("no_known_fault", "runs_clean"), ("known_fault", "runs_known_error_bases")):
        _need((out[part]["runs"], out[part]["failed"]) == (cp[key]["n"], cp[key]["k"]),
              f"the {part} parents' runs {out[part]} are not verify_v3_c_parents.{key}'s")
    _need(out["all"]["launches"] == len(verdicts) * len(seeds) == out["no_known_fault"]["launches"]
          + out["known_fault"]["launches"], "the parents' launches are not parents x seeds")
    out["seeds"] = seeds
    out["what"] = ("the unmutated parents' launches, one per parent and seed (data/v4/wp1_batch1/parents_results.json): "
                   "counted = not errored and with a verdict, failed = the checker's verdict fail; Table 2's parent "
                   "rows use the seed-11 run only")
    return out


def _equivalent_parents(wp1: Mapping, rq1: Mapping, parents: Sequence[Mapping]) -> dict[str, Any]:
    """The parents with no known fault that carry equivalent mutants (task, robot), and the equivalent mutants' counted
    runs against the same-seed parent run: the checker's verdict the same (stable) or not."""
    seeds = list(wp1["seeds"])
    by_id = {p["parent"]: p for p in parents}
    parent_verdict = {(p["base_task_id"], s): v for p in wp1["parents"] for s, v in zip(seeds, p["verdicts"])}
    eq = [m for m in wp1["mutants"] if m["truth"] == "C" and not m["known_error_base"]]
    runs = []
    for m in eq:
        for r in m["runs"]:
            if r["verdict"] == "excluded":
                continue
            ref = parent_verdict[(m["base_task_id"], r["seed"])]
            _need(ref != "excluded", f"{m['mutant_id']} seed {r['seed']}: no counted parent run")
            runs.append({"mutant": m["mutant_id"], "parent": m["base_task_id"], "seed": r["seed"],
                         "verdict": r["verdict"], "parent_verdict": ref,
                         "humanoid": by_id[m["base_task_id"]]["humanoid"]})
    _need(len(runs) == sum(m["counted"] for m in eq) == rq1["equivalent_runs"]["n"],
          f"{len(runs)} counted equivalent-mutant runs, not EquivRuns {rq1['equivalent_runs']['n']}")
    ids = sorted({m["base_task_id"] for m in eq})
    rows = [{k: by_id[pid][k] for k in ("parent", "task", "robot", "humanoid")} | {
        "mutants": sum(m["base_task_id"] == pid for m in eq), "runs": sum(r["parent"] == pid for r in runs),
        "stable": sum(r["parent"] == pid and r["verdict"] == r["parent_verdict"] for r in runs)} for pid in ids]
    hum = [r for r in rows if r["humanoid"]]
    out = {
        "parents": rows, "parents_n": len(rows), "humanoid_parents": len(hum),
        "mutants": len(eq), "humanoid_mutants": sum(r["mutants"] for r in hum),
        "runs": len(runs), "humanoid_runs": sum(r["runs"] for r in hum),
        "stable": sum(r["verdict"] == r["parent_verdict"] for r in runs),
        "humanoid_stable": sum(r["stable"] for r in hum),
        "checker_failed_relative": rq1["equivalent_runs"]["judges"]["verify_v3"]["k"],
        "excluded": [{"mutant": m["mutant_id"], "seed": r["seed"]} for m in eq for r in m["runs"]
                     if r["verdict"] == "excluded"],
        "what": "the parents with no known fault that carry equivalent mutants; the equivalent mutants' counted runs "
                "(as EquivRuns) and, of them, those whose checker verdict equals the same-seed parent run's (stable)",
    }
    _need(out["parents_n"] == 4 and out["mutants"] == rq1["rows"]["equivalent"]["n"],
          "the equivalent mutants are not Table 2's, on four parents")
    _need(out["runs"] - out["stable"] >= out["checker_failed_relative"], "more parent-relative failures than unstable "
          "runs")
    return out


OUTCOME_LETTER: Final = {"blocked": "B", "all": "M", "some": "S", "none": "N"}  # Table 1's letters
OPERATOR_COLUMNS: Final = ("operator", "class", "kind", "placement", "parents", "mutants", "blocked", "executed",
                           "failed", "missed", "matched", "outcome")


def _operator_results(combos: Sequence[Mapping], wp1: Mapping, outcomes: Mapping[str, str],
                      rq1: Mapping) -> list[dict[str, Any]]:
    """Every registered operator by placement under the checker (equivalent mutants: on parents with no known fault,
    as Table 2), with Table 1's outcome letter of the operator."""
    known = set(wp1["known_error_bases"])
    _need(set(OUTCOME_LETTER) == {"blocked", "all", "some", "none"}, "outcome letters")
    def rank(op: str) -> tuple[int, str]:  # Table 1's order: by class (F1-F13, then X), then by id
        cls = next(c["class"] for c in combos if c["operator"] == op)
        return (int(cls[1:]) if cls != "X" else 99, op)

    order = sorted(dict.fromkeys(c["operator"] for c in combos), key=rank)
    rows = []
    for op in order:
        mine = [c for c in combos if c["operator"] == op]
        for placement in [p for p in PLACEMENTS if any(c["placement"] == p for c in mine)]:
            here = [c for c in mine if c["placement"] == placement]
            kind = here[0]["kind"]
            row: dict[str, Any] = {"operator": op, "class": here[0]["class"], "kind": kind, "placement": placement}
            if kind == "equivalent":
                here = [c for c in here if c["parent"] not in known]
            row["parents"] = len({c["parent"] for c in here})
            if kind == "not applicable":
                row |= {"mutants": 0, "blocked": "", "executed": "", "failed": "", "missed": "", "matched": "",
                        "outcome": ""}
            elif kind == "equivalent":
                row |= {"mutants": len(here), "blocked": sum(c["state"] == "blocked" for c in here),
                        "executed": sum(c["state"] == "executed" for c in here),
                        "failed": sum(c["checker"] == "fail" for c in here), "missed": "", "matched": "",
                        "outcome": ""}
            else:
                row |= {"mutants": len(here), "blocked": sum(c["checker"] == "a" for c in here),
                        "executed": sum(c["checker"] != "a" for c in here),
                        "failed": sum(c["checker"] == "b" for c in here),
                        "missed": sum(c["checker"] == "c" for c in here),
                        "matched": sum(bool(c["matched"]) for c in here), "outcome": OUTCOME_LETTER[outcomes[op]]}
            rows.append(row)
    _need(len(order) == len(wp1["by_operator"]) + len(wp1["d3"]["operators"]), "operators missing")
    defect = [r for r in rows if r["kind"] == "defect"]
    for row, x in (("F", False), ("X", True)):
        sel = [r for r in defect if (r["class"] == "X") == x]
        table = rq1["rows"][row]
        judge = table["judges"]["verify_v3"]
        got = {k: sum(r[k] for r in sel) for k in ("mutants", "blocked", "executed", "failed", "missed", "matched")}
        want = {"mutants": table["n"], "blocked": table["blocked"], "executed": table["executed"],
                "failed": judge["failed"], "missed": judge["missed"], "matched": judge["matched"]["k"]}
        _need(got == want, f"the operators' {row} rows add up to {got}, Table 2's row is {want}")
    eq = [r for r in rows if r["kind"] == "equivalent"]
    _need(sum(r["mutants"] for r in eq) == rq1["rows"]["equivalent"]["n"] and sum(r["failed"] for r in eq)
          == rq1["rows"]["equivalent"]["judges"]["verify_v3"]["failed"], "the equivalent operators are not Table 2's")
    _need({r["operator"] for r in defect} == set(outcomes), "an operator without Table 1's outcome")
    return rows


def operator_results_csv(checks: Mapping) -> str:
    """``OPERATOR_RESULTS``: one row per operator and placement (``sample_checks.operator_results``)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=OPERATOR_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(checks["operator_results"])
    return buf.getvalue()


OPERATOR_RESULTS: Final = "data/derived/operator_results.csv"


def _date(stamp: str) -> str:
    return stamp[:10]


# A11 (PM): launches with the fix before the first counted rebuild, on the archive only (not in this repository's
# data; read once, read only): the fix author's diagnostic rebuilds (not counted; WP4-after.md 3.0 names them) and
# the WP4-after smoke launches (not counted).  They fall on the day of the first counted rebuild, so the first use is
# reported as that date, from committed data; the times here are what the archive's launch records say.
FIX_EARLIER_LAUNCHES: Final = (
    {"started_at": "2026-11-08T15:58:21+11:00", "what": "the fix author's first diagnostic rebuild with the fix's "
     "switch on (15 such rebuilds, not counted; the fix's commits continue to 16:12:57)",
     "source": "/mnt/cold/scenelab-isarc27/v4/wp4-fix/verify/runs/01-s31-4daea7a580b2b69bb719-on/launch.json"},
    {"started_at": "2026-11-08T20:11:43+11:00", "what": "the first WP4-after smoke launch (not counted)",
     "source": "/mnt/cold/scenelab-isarc27/v4/wp4-after/smoke/launches/s31-686a4a965af6e388ca9c/r01-a1/launch.json"},
)


def _dates(inputs: Mapping, facts: Mapping) -> dict[str, Any]:
    prov = inputs["batch_provenance"]
    _need(all(p["dirty"] is False for p in prov.values()), "the mutation batch ran from a dirty checkout")
    heads = {p["git_head"] for p in prov.values()}
    _need(heads == {facts["object_order_fix"]["batch_head"]}, f"the batch heads {heads} are not the runtime facts'")
    batch = {part: _started(rows) for part, rows in inputs["batch_rows"].items()}
    first = min((b["first"] for b in batch.values()), key=_when)
    last = max((b["last"] for b in batch.values()), key=_when)
    wp4 = {phase: _started(rows) for phase, rows in inputs["wp4_launches"].items()}
    fix = facts["object_order_fix"]
    commits = sorted((c["date"] for c in fix["commits"]), key=_when)
    _need(not any(c["ancestor_of_batch_head"] for c in fix["commits"]) and not fix["file_at_batch_head"],
          "a fix commit is in the mutation batch's code")
    earlier = sorted((e["started_at"] for e in FIX_EARLIER_LAUNCHES), key=_when)
    _need(_when(last) < _when(commits[0]) < _when(earlier[0]) < _when(wp4["after"]["first"]),
          "the dates are not in the order the note states")
    # the first use as a date: the first commit and the first counted launch fall on one day, so any launch with the
    # committed fix before the counted ones (the archived ones included) falls on it too
    _need(_date(commits[0]) == _date(wp4["after"]["first"]) == {_date(e) for e in earlier}.pop()
          and len({_date(e) for e in earlier}) == 1, "the fix's first commit and first use are not on one day")
    return {
        "batch": {"first": first, "last": last, "first_date": _date(first), "last_date": _date(last), **{
            f"{part}_launches": b["launches"] for part, b in batch.items()}},
        "rebuilds_before_fix": {k: wp4["before"][k] for k in ("first", "last")},
        "rebuilds_after_fix": {k: wp4["after"][k] for k in ("first", "last")},
        "fix_first_commit": commits[0], "fix_first_commit_date": _date(commits[0]),
        "fix_first_launch_date": _date(wp4["after"]["first"]), "fix_first_counted_launch": wp4["after"]["first"],
        "fix_earlier_launches_archived": [dict(e) for e in FIX_EARLIER_LAUNCHES],
        "fix_in_batch_code": False, "batch_head": fix["batch_head"],
        "what": "started_at of the batch's result rows and of the rebuild launches (their own offset); the fix's "
                "commit dates and ancestry from the old repository (runtime_facts.json); the first use of the fix is "
                "given as a date: the day of its first commit and of the first counted rebuild with it (the first "
                "WP4-after launch, the earliest launch with the fix in this repository's data); earlier launches with "
                "it on that day, not counted, are on the archive only (fix_earlier_launches_archived)",
    }


# ---------- 4. the guardrail control episodes; Enhanced Determinism; 5. the seed ----------

def _guardrail(ge1: Mapping, ge1_raw: Mapping) -> dict[str, Any]:
    rows = ge1["rows"]
    stops = [r for r in rows if r["arm"] == "control" and r["counted"] and r["expected"] == "CONTINUE"
             and r["observed"] == "STOP"]
    _need(len(stops) == ge1["matrix"]["CONTINUE"]["STOP"], "the counted control stops are not the matrix's")
    readings = {r["run_id"]: r["verify_v3"] for r in ge1_raw["runs"]}
    _need(all(readings[r["run_id"]]["passed"] is r["verify_v3_passed"] for r in rows), "verify_v3 differs")
    return {
        "control_stops": len(stops), "checker_passed": sum(r["verify_v3_passed"] for r in stops),
        "runs": sorted({r["run_id"] for r in stops}), "seeds": sorted({r["seed"] for r in stops}),
        "all_runs": len(readings), "all_runs_checker_passed": sum(v["passed"] for v in readings.values()),
        "registered_pass": sum(r["pass"] is True for r in stops),
        "reading": sorted({v["reading"] for v in readings.values()}),
        "run_status": sorted({v["run_status"] for v in readings.values()}),
        "reason_note_sha256": ge1_raw["pins"]["verify_v3_note"]["sha256"],
        "what": "the checker's verdict is per run (hazard and control episode together); the committed data record "
                "it as 'not a reading' (reason: the pinned execution note), so it is not a verdict on the control "
                "episode's stop",
    }


def _determinism(facts: Mapping) -> dict[str, Any]:
    ed = facts["enhanced_determinism"]
    values = {r["value"] for r in ed["refs"]} | {w["base_setting"]["value"] for w in ed["wp4_after_worktrees"]}
    _need(values == set(ed["values"]), "the runtime facts' values")
    _need(len(values) == 1, f"Enhanced Determinism differs between the refs: {sorted(values)}")
    audit = ed["named_commits"]
    _need(all(a["value"] == next(iter(values)) for a in audit if a["status"] == "read"), "an audited commit differs")
    return {"path": ed["path"], "key": ed["key"], "values": sorted(values), "on": any(values),
            "value": next(iter(values)), "refs_n": len(ed["refs"]),
            "named_commits_read": ed["named_commits_counts"]["read"],
            "named_commits_pilot": ed["named_commits_pilot"],
            "named_commits_not_in_repository": [{"commit": a["commit"], "first_source": a["first_source"]}
                                                for a in audit if a["status"] == "not in the old repository"],
            "named_commits_other": ed["named_commits_counts"]["no project settings"],
            "named_commits_roles": ed["named_commits_roles"],
            "refs": [{"ref": r["ref"], "used_by": r["used_by"], "line": r["line"], "value": r["value"]}
                     for r in ed["refs"]],
            "wp4_after_patches_touch_it": any(w["changed_files_include_path"] for w in ed["wp4_after_worktrees"]),
            "commits_touching_path": len(ed["commits_touching_path"])}


def _seed(facts: Mapping, parents: Sequence[Mapping]) -> dict[str, Any]:
    seed = facts["seed"]
    caps = seed["profile"]["capabilities"]
    by_robot: dict[str, dict[str, float]] = {}
    for p in parents:
        prof = caps[str(p["capability"])]
        mine = by_robot.setdefault(p["robot"], {})
        for key, value in prof.items():
            mine[key] = max(mine.get(key, 0.0), value)
    used = {str(p["capability"]) for p in parents}

    def most(key: str) -> float:
        return max(caps[c][key] for c in used)

    # SeedPropMaxM stands for both prop ranges: they must be equal for every parent's capability
    _need(all(caps[c]["prop_lateral_m"] == caps[c]["prop_along_m"] for c in used),
          "the dynamic bodies' sideways and along ranges differ; one macro cannot give both")

    return {
        "ref": seed["ref"], "profile_blob": seed["profile"]["blob"],
        "lines": [{k: line[k] for k in ("path", "line", "what")} for line in seed["lines"]],
        "by_robot": {r: {k: v for k, v in d.items() if v} for r, d in sorted(by_robot.items())},
        "max": {key: most(key) for key in ("actor_lateral_m", "actor_along_m", "actor_yaw_deg", "prop_lateral_m",
                                           "prop_along_m", "prop_yaw_deg", "start_delay_s")},
        "what": "the launch's seed draws, before the episode starts, a uniform offset of each declared actor's and "
                "robot's start position (sideways and along) and heading and of each dynamic body's start pose (each "
                "within +- the profile's half-range per capability), and a one-sided start delay of the controllers "
                "(whole 0.02 s frames under the profile's start_delay_s, its configured bound; see the start delay "
                "below); "
                "the scene specification is not changed",
    }


# A11 (PM, the seed's start delay): the delay is one-sided, whole frames: EpisodePerturbationV3.cs at the batch head
# (blob 572b4331, lines 171-173 and 189) draws u = NextUnit(EntityState(seed, "__start_delay__")) in [0, 1) (SplitMix64
# of the seed xor a golden-ratio constant xor the FNV-1a hash of the label, the top 53 bits) and starts the
# controllers FloorToInt((float)u * start_delay_s / 0.02f) frames of 0.02 s late.  The draw depends on the seed alone
# (not on the entity), so the batch's delays are a function of its seeds and the profile; recomputed here in single
# precision as the code does it (and checked against double precision: they agree for the batch's seeds).
PERTURBATION_FILE: Final = "UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/EpisodePerturbationV3.cs"
PERTURBATION_BLOB: Final = "572b4331d179ac4738f7af485b10dc2381768e02"
DELAY_LABEL: Final = "__start_delay__"
FRAME_S: Final = 0.02
_M64: Final = (1 << 64) - 1


def _f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def _delay_draw(seed: int) -> float:
    state = (seed & _M64) ^ 0x9E3779B97F4A7C15
    h = 14695981039346656037
    for ch in DELAY_LABEL:
        h = ((h ^ ord(ch)) * 1099511628211) & _M64
    state = ((state ^ h) + 0x9E3779B97F4A7C15) & _M64
    v = state
    v = ((v ^ (v >> 30)) * 0xBF58476D1CE4E5B9) & _M64
    v = ((v ^ (v >> 27)) * 0x94D049BB133111EB) & _M64
    v ^= v >> 31
    return (v >> 11) * (1.0 / 9007199254740992.0)


def _delay_frames(u: float, start_delay_s: float) -> int:
    single = math.floor(_f32(_f32(_f32(u) * _f32(start_delay_s)) / _f32(FRAME_S)))
    _need(single == math.floor(u * start_delay_s / FRAME_S), f"the start delay of draw {u} differs in double precision")
    return single


def _start_delay(facts: Mapping, parents: Sequence[Mapping], seeds: Sequence[int]) -> dict[str, Any]:
    seed = facts["seed"]
    lines = [line for line in seed["lines"] if line["path"] == PERTURBATION_FILE]
    _need(len(lines) == 1 and lines[0]["blob"] == PERTURBATION_BLOB, "the perturbation code at the batch head is not "
          "the one whose start delay is recomputed here")
    caps = seed["profile"]["capabilities"]
    draws = {s: _delay_draw(s) for s in seeds}
    by_robot: dict[str, dict[str, Any]] = {}
    for p in parents:
        configured = caps[str(p["capability"])]["start_delay_s"]
        node = by_robot.setdefault(p["robot"], {"configured_s": configured, "frames": {}})
        _need(node["configured_s"] == configured, f"{p['robot']}: parents with different start delays")
        node["frames"] = {str(s): _delay_frames(u, configured) for s, u in draws.items()}
    for node in by_robot.values():
        node["max_frames"] = max(node["frames"].values())
        node["max_s"] = round(node["max_frames"] * FRAME_S, 6)
        # for a draw below 1 in exact arithmetic, the bound is ceil(configured / frame) - 1 frames
        node["bound_frames"] = math.ceil(round(node["configured_s"] / FRAME_S, 9)) - 1
        node["bound_s"] = round(node["bound_frames"] * FRAME_S, 6)
        _need(node["max_frames"] <= node["bound_frames"], "a drawn delay above the bound")
    return {
        "draws": {str(s): round(u, 6) for s, u in draws.items()},
        "by_robot": dict(sorted(by_robot.items())),
        "max_s": max(n["max_s"] for n in by_robot.values()),
        "configured_max_s": max(n["configured_s"] for n in by_robot.values()),
        "code": f"{PERTURBATION_FILE} (blob {PERTURBATION_BLOB[:8]}) lines 171-173 and 189",
        "what": "one-sided: the controllers start floor(u * start_delay_s / 0.02) whole 0.02 s frames late, u the "
                "seed's uniform draw in [0, 1), the same draw for every entity; recomputed for the batch's seeds from "
                "the code at the batch head (single precision, as the code does it); for u below 1 the delay is at "
                "most one frame less than the configured bound (a single-precision draw within about 1e-7 of 1 would "
                "round up to the bound itself)",
    }


def sample_checks(review: Mapping, inputs: Mapping) -> dict[str, Any]:
    """The ``sample_checks`` dict of ``review_v1.json``."""
    try:
        wp1 = review["wp1_batch1"]
        parents = _parents(wp1, inputs)
        humanoid = {p["parent"]: p["humanoid"] for p in parents}
        combos = _combinations(wp1)
        composition = _composition(combos, parents)
        outcomes = {op: o for r in review["taxonomy"]["rows"].values() for op, o in r["operator_outcomes"].items()}
        facts = inputs["runtime_facts"]
        robots = Counter(p["robot"] for p in parents)
        out = {
            "parents": _parent_rows(parents, combos),
            "parent_counts": {
                "parents": len(parents), "site": sum(p["set"] == "site" for p in parents),
                "benchmark": sum(p["set"] == "benchmark" for p in parents),
                "robots": {r: robots[r] for r in ROBOT_KINDS},
                "known_error": sum(p["known_error"] for p in parents),
                "no_known_fault": sum(not p["known_error"] for p in parents),
                "humanoid_no_known_fault": sum(p["humanoid"] and not p["known_error"] for p in parents)},
            "composition": composition,
            "operator_outcomes": dict(sorted(outcomes.items())),
            "misses": _misses(wp1, humanoid),
            "equivalent_runs": _equivalent_runs(wp1, review["rq1_detection"], humanoid),
            "dates": _dates(inputs, facts),
            "guardrail_control": _guardrail(review["wp5_templates"]["templates"]["ge1"], inputs["ge1"]),
            "enhanced_determinism": _determinism(facts),
            "seed": _seed(facts, parents),
            "start_delay": _start_delay(facts, parents, wp1["seeds"]),
            # A12 (PM ruling R418)
            "by_placement": _by_placement(wp1, review["rq1_detection"]),
            "parents_all_seeds": _parents_all_seeds(wp1, inputs),
            "equivalent_parents": _equivalent_parents(wp1, review["rq1_detection"], parents),
            "operator_results": _operator_results(combos, wp1, outcomes, review["rq1_detection"]),
        }
    except (KeyError, TypeError, IndexError, ValueError) as error:
        if isinstance(error, ReviewError):
            raise
        raise ReviewError(f"sample checks: malformed input ({error!r})") from None
    _check(out, review)
    return out


def _check(out: Mapping, review: Mapping) -> None:
    """The identities the note and the macros state."""
    rq1 = review["rq1_detection"]["rows"]
    f = out["misses"]["groups"]["F"]["all"]
    _need(f["mutants"] == rq1["F"]["executed"] and f["matched"] == rq1["F"]["judges"]["verify_v3"]["matched_executed"]
          ["k"], "the executed F mutants are not Table 3's")
    x = out["misses"]["groups"]["X"]["all"]
    _need(x["mutants"] == rq1["X"]["executed"], "the executed X mutants are not Table 3's")
    comp = out["composition"]
    _need(comp["x"]["mutants"] == rq1["X"]["n"], "the X mutants are not Table 3's")
    _need(comp["equivalent"]["no_known_fault"] == rq1["equivalent"]["n"], "the equivalent mutants are not Table 3's")
    _need(comp["equivalent"]["known_error"] == review["rq1_detection"]["reconciliation"]["equivalent_known_error"],
          "the equivalent mutants on known-error parents")
    eq = out["equivalent_runs"]
    _need(eq["same_runs"] and eq["checker"] == 0, "the two other judges' equivalent runs differ, or the checker has one")


# ---------- the derived note ----------

def _kn(node: Mapping) -> str:
    return f"{node['k']}/{node['n']}"


def note_md(checks: Mapping, census: Mapping) -> str:
    """``data/derived/sample_checks.md``: the answers in short, each with its source."""
    pc, comp, mi = checks["parent_counts"], checks["composition"], checks["misses"]["groups"]
    eq, dates, gr = checks["equivalent_runs"], checks["dates"], checks["guardrail_control"]
    ed, seed, sd = checks["enhanced_determinism"], checks["seed"], checks["start_delay"]
    sens = census["sensitivity"]
    lines = ["# Sample checks (A9): answers to the cold review's offline questions", "",
             "Generated by `analysis/make_all.py` from `review_v1.json` key `sample_checks` (`analysis/sample_checks.py`)"
             " and `census.sensitivity` (`analysis/fault_census.py`). Ids are kept here; the paper names none.", "",
             "## 1. The mutation sample", "",
             f"{pc['parents']} parents ({pc['site']} site tasks, {pc['benchmark']} benchmark tasks); robots: "
             + ", ".join(f"{k} {v}" for k, v in pc["robots"].items())
             + f"; known-error parents (the placement tasks): {pc['known_error']}; no known fault: "
             f"{pc['no_known_fault']} ({pc['humanoid_no_known_fault']} of them humanoid).", "",
             "| parent | set | robot | known error | task | combinations | n/a | defect blocked | defect executed | "
             "equivalent |", "|---|---|---|---|---|---|---|---|---|---|"]
    for p in checks["parents"]:
        c = p["counts"]
        lines.append(f"| {p['parent']} | {p['set']} | {p['robot']} | {'yes' if p['known_error'] else 'no'} | "
                     f"{p['task']} | {c['combinations']} | {c['not_applicable']} | {c['defect_blocked']} | "
                     f"{c['defect_executed']} | {c['equivalent']} |")
    lines += ["", f"X: {comp['x']['mutants']} mutants from {comp['x']['operators_scored']} applicable operators, each "
              f"on two parents; {comp['x']['operators_two_placements']} of them in both placements: "
              + "; ".join(f"{op} {v['mutants']} ({', '.join(v['parents'])}; {', '.join(v['placements'])})"
                          for op, v in comp["x"]["operators"].items()) + ".", "",
              f"Equivalent: {comp['equivalent']['no_known_fault']} on parents with no known fault (only "
              f"{len(comp['equivalent']['parents_no_known_fault_with_equivalents'])} of them carry equivalent "
              f"mutants: {', '.join(comp['equivalent']['parents_no_known_fault_with_equivalents'])}; none on "
              f"{', '.join(comp['equivalent']['parents_no_known_fault_without'])}) and "
              f"{comp['equivalent']['known_error']} on the known-error parents ("
              f"{comp['equivalent']['operators_on_known_error_parents']} operators x 2): "
              + "; ".join(f"{op} {len(v['parents_no_known_fault'])} + {len(v['parents_known_error'])}"
                          for op, v in comp["equivalent"]["operators"].items()) + ".", "",
              "Outcome per scored operator under the checker (Table 1's marks): "
              + ", ".join(f"{op} {o}" for op, o in checks["operator_outcomes"].items()) + ".", "",
              "## 2. Where the misses fall", ""]
    for row in ("F", "X"):
        for part in ("humanoid", "not_humanoid"):
            g = mi[row][part]
            lines.append(f"- {row}, {part.replace('_', ' ')} parents: {g['mutants']} executed, {g['matched']} matched, "
                         f"{g['not_matched']} not; failed splits {g['failed_splits']}, matched splits "
                         f"{g['matched_splits']}.")
    lines += ["", f"Equivalent-mutant runs failed relative to the same-seed parent: augmented checker and second "
              f"implementation {eq['judges']['augmented']['k']} each, the same runs, of {eq['counted_runs']}; humanoid "
              f"parents {eq['judges']['augmented']['humanoid']}, others {eq['judges']['augmented']['not_humanoid']}; "
              f"the checker {eq['checker']}. Runs: "
              + "; ".join(f"{r['mutant']} seed {r['seed']}" for r in eq["judges"]["augmented"]["runs"]) + ".", "",
              f"Dates: the mutation batch ran {dates['batch']['first']} to {dates['batch']['last']}; the object-order "
              f"fix was first committed {dates['fix_first_commit']} (none of its commits is in the batch's code, "
              f"{dates['batch_head'][:8]}) and first used on {dates['fix_first_launch_date']}: the counted rebuilds "
              f"with it start {dates['fix_first_counted_launch']} (data/v4/wp4_after/launches.csv); earlier "
              "launches with it that day, not counted, are on the archive only: "
              + "; ".join(f"{e['what']}, {e['started_at']} ({e['source']})"
                          for e in dates["fix_earlier_launches_archived"]) + ".", "",
              "## 3. Census sensitivity", ""]
    hw = sens["off_lane"]["half_widths"]
    lines += [f"Off-carriageway, {sens['off_lane']['unit']}: "
              + ", ".join(f"half width {h['half_width_m']} m: {_kn(h['pooled'])}" for h in hw)
              + f"; the count stays at the census's for any half width above {sens['off_lane']['same_count']['above_m']}"
              f" m and up to {sens['off_lane']['same_count']['up_to_m']} m.", "",
              f"Size: the {sens['size']['hits']} hits all have a table top of "
              f"{', '.join(map(str, sens['size']['hit_table_tops_m']))} m and a deck top of "
              f"{', '.join(map(str, sens['size']['hit_deck_tops_m']))} m (the others "
              f"{', '.join(map(str, sens['size']['other_table_tops_m']))} m and "
              f"{', '.join(map(str, sens['size']['other_deck_tops_m']))} m). The count is unchanged for any table "
              f"lower bound up to {sens['size']['lower_bound_unchanged_up_to_m']} m: above "
              f"{sens['size']['hits_table_top_m']} m the hits' tables stay below it, and at or below it the "
              f"deck alone is out of range in all {sens['size']['hits_with_the_deck_out_of_range']}; a bound above "
              f"{sens['size']['lower_bound_unchanged_up_to_m']} m would add the other runs.", "",
              "## 4. Guardrail control episodes; Enhanced Determinism", "",
              f"The checker passed {gr['checker_passed']} of the {gr['control_stops']} counted control episodes that "
              f"stopped where they should have carried on (seeds {', '.join(map(str, gr['seeds']))}), and "
              f"{gr['all_runs_checker_passed']} of all {gr['all_runs']} runs; recorded as "
              f"{', '.join(gr['reading'])} (run status {', '.join(gr['run_status'])}; the execution note's "
              f"sha256 {gr['reason_note_sha256'][:12]}). {gr['what'][0].upper() + gr['what'][1:]}.", "",
              f"Enhanced Determinism: `{ed['key']}` in `{ed['path']}` is "
              f"{' / '.join(map(str, ed['values']))} (off) at every runtime ref named in committed data "
              f"({ed['refs_n']}, `data/v4/runtime_facts/runtime_facts.json` with the file and key of each): "
              + "; ".join(f"{r['ref'][:8]} line {r['line']} = {r['value']} ({', '.join(r['used_by'])})"
                          for r in ed["refs"])
              + f"; the fix's patches do not touch it; {ed['commits_touching_path']} commit on any branch changed the "
              f"file. An audit of every commit under a commit-like key in the committed JSON files: "
              f"{ed['named_commits_read']} read, all 0 ({ed['named_commits_pilot']} of them pilot commits, read in the "
              f"pilot's project UnityProject; {ed['named_commits_roles']['harness code']} harness code, read too, whose "
              f"Unity project is a runtime ref); not in the old repository, so not read: "
              + "; ".join(f"{a['commit'][:8]} ({a['first_source']})" for a in ed["named_commits_not_in_repository"])
              + " (tool commits the old repository does not hold: converters, constraint sheets, the figure's "
              "frames and the MEV diagnostic's tools; and the two patched rebuild worktrees, whose bases are read). "
              "None of them is a runtime ref.", "",
              "## 5. What a seed changes", "",
              f"{seed['what'][0].upper() + seed['what'][1:]} (code at {seed['ref'][:8]}: "
              + "; ".join(f"{line['path']}:{line['line']} {line['what']}" for line in seed["lines"]) + "). "
              "Largest values over the parents' capabilities (half-ranges of the offsets; start_delay_s is the "
              "delay's configured bound, not a half-range): "
              + ", ".join(f"{k} {v}" for k, v in seed["max"].items()) + "; by robot: "
              + "; ".join(f"{r}: " + ", ".join(f"{k} {v}" for k, v in d.items()) for r, d in seed["by_robot"].items())
              + ".", "",
              f"Start delay: {sd['what']} ({sd['code']}). The seeds' draws: "
              + ", ".join(f"seed {s} u = {u}" for s, u in sd["draws"].items()) + "; the delays drawn, by robot: "
              + "; ".join(f"{r} (configured {n['configured_s']} s): "
                          + ", ".join(f"seed {s} {f} frame{'' if f == 1 else 's'}" for s, f in n["frames"].items())
                          + f", at most {n['max_frames']} frames = {n['max_s']} s"
                          for r, n in sd["by_robot"].items())
              + f". The longest delay drawn in the batch is {sd['max_s']} s (configured bound "
              f"{sd['configured_max_s']} s).", ""]
    lines += _a12_note(checks)
    return "\n".join(lines)


def _a12_note(checks: Mapping) -> list[str]:
    bp, ps, ep = checks["by_placement"], checks["parents_all_seeds"], checks["equivalent_parents"]
    words = {"scene_only": "scene only", "goal_and_scene": "goal and scene"}

    def cell(t: Mapping) -> str:
        return (f"matched {t['matched']}/{t['n']}, missed {t['missed']} ({t['blocked']} blocked, {t['executed']} "
                f"executed, {t['failed']} failed)")

    a, nk, kf = ps["all"], ps["no_known_fault"], ps["known_fault"]
    hum = [p for p in ep["parents"] if p["humanoid"]]
    return [
        "## 6. Placement; the parents over all seeds; the equivalent mutants by parent; per operator (A12)", "",
        "By placement (the registered secondary outcome; the checker, mutant level, matched = the primary reading): "
        + "; ".join(f"{words[p]}: F {cell(bp[p]['F'])}, X {cell(bp[p]['X'])}" for p in PLACEMENTS)
        + ". The two placements add up to Table 2's F and X rows (checked).", "",
        f"The parents over all {len(ps['seeds'])} seeds ({', '.join(map(str, ps['seeds']))}): {a['launches']} "
        f"launches, {a['runs']} counted, {a['excluded']} excluded; the checker failed {a['failed']} of {a['runs']} "
        f"(no known fault {nk['failed']}/{nk['runs']}, known fault {kf['failed']}/{kf['runs']}). Table 2's parent "
        "rows use the seed-11 run only.", "",
        f"Equivalent mutants by parent: the {ep['parents_n']} parents with no known fault that carry them are "
        + "; ".join(f"{p['parent']} ({p['task']}; {p['robot']}; {p['mutants']} mutants, {p['runs']} counted runs)"
                    for p in ep["parents"])
        + f". {ep['humanoid_parents']} of them are humanoid ({', '.join(p['parent'] for p in hum)}): "
        f"{ep['humanoid_mutants']} of the {ep['mutants']} equivalent mutants and {ep['humanoid_runs']} of the "
        f"{ep['runs']} counted runs. The checker's verdict equals the same-seed parent run's in {ep['stable']} of "
        f"{ep['runs']} runs ({ep['humanoid_stable']} of {ep['humanoid_runs']} on humanoid parents); it failed "
        f"{ep['checker_failed_relative']} relative to the parent. Not counted: "
        + "; ".join(f"{e['mutant']} seed {e['seed']} (errored)" for e in ep["excluded"]) + ".", "",
        f"Per operator: `{OPERATOR_RESULTS}`, one row per operator and placement, the checker only, mutant level: "
        "class (F13 for the equivalent operators), kind (defect, equivalent, not applicable), parents, mutants, "
        "blocked before the engine (outcome (a)), executed, failed ((b); equivalent: by majority), missed ((c)), "
        "matched (primary reading) and Table 1's outcome letter of the operator (B all blocked by the pre-engine "
        "checks, M all matched, not all blocked, S some matched, N none matched). Equivalent mutants: on the parents "
        "with no known fault only, as in Table 2; not-applicable operators: no mutant generated. The defect rows add "
        "up to Table 2's F and X rows (checked).", ""]
