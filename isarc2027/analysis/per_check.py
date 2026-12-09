"""A4 (rewrite v5): per-check counts on the mutation batch and on the old runs (paper table ``tab:percheck``, block
``table_percheck``), and the breakdown by check of the clean parents' and the old runs' failures (W8, W9).

Inputs: ``review_v1.json``'s ``wp1_batch1`` (every run of the three judges with its failed ids, and the parents' runs,
``analysis.wp1_v3`` and ``analysis.wp1_eval_v4``) and ``wp3_old_runs`` (the 70 old runs with no known error,
``analysis.wp3_old``), plus, read again through the loaders of those modules, the second implementation's layer
statuses of every run (``data/v4/wp1_eval_v4/results.json``, ``data/v4/eval_v4_dev_v1_0/verdicts.json``) and the
check-id registration (its ``layers`` and ``wp2_membership``).  Nothing else is read; nothing is judged anew.

Namespaces and judges:

* the checker's predicates (``failed_predicates`` of a checker run; a passed run has none, so for the checker a
  predicate that triggered is one that failed);
* the second implementation's emitted ids (``failed_ids``, e.g. ``S2@control``).  The data keep *triggered* apart from
  *failed*: an id is listed on a run (triggered), and the run records each layer's status (scene, execution,
  safety); an id *failed* when its layer failed on that run.  An id can be listed while its layer passed (on this batch
  and the old runs: ``E1@hazard`` at a marginal grade and ``E4@control``, which the registered rules only report);
  where an id is listed with other ids of its layer and the layer failed, the data do not say which id decided it, so
  "failed" is an upper bound for each of them;
* the augmented checker = the checker plus the added checks, whose ids are the second implementation's ids listed in
  ``wp2_membership`` (``listed``); every listed added-check id fails the augmented verdict (its rule), so for the
  added checks triggered = failed.  Their per-id counts are the second implementation's, restricted to those ids.

Counts, per id and per table row (a row is a set of ids; a run counts once for a row if any of its ids triggered):

* defect mutants (every executed defect mutant of the sample, on any base): runs where the id triggered, runs where it
  triggered and did not trigger on the same-base, same-seed parent run ("new"; the parent's recorded ids are the
  reference, as in the detection results), and mutants where "new" holds in a strict majority of the counted runs;
* the equivalent mutants on parents with no known error (the 119 counted runs): runs where it triggered (raw) and where
  it triggered and not on the same-seed parent run;
* the 6 unmutated parents with no known error: their 30 runs, and the seed-11 runs (the parents' row of Table 3);
* the 70 old runs with no known error (second implementation's ids only: the old runs record no checker predicate);
* precision: k = new defect runs, n = k + equivalent runs where it triggered and not on the same-seed parent run
  (relative to the parent, as Table 3 counts false alarms) + clean parent runs where it triggered (raw: a parent has
  no parent); a rate and its Wilson 95% interval only where n >= 10, else counts only.

The W8/W9 breakdown names the control-design check: ``W2-MINIMAL`` (MINIMAL, "hazard and control scenes differ only at
the hazard"; ``analysis.wp3_old.TEMPLATE_LEVEL_IDS``).  Every identity the module relies on raises ``ReviewError``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.paper_numbers import format_value
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD
from analysis.wp1_eval_v4 import Wp1EvalV4Error, _index, listed, load_import
from analysis.wp1_v3 import SEEDS, _more_than_half, _rate, _round
from analysis.wp3_old import TEMPLATE_LEVEL_IDS, Wp3OldError, load_verdicts

CONTROL_DESIGN: Final = TEMPLATE_LEVEL_IDS  # ("W2-MINIMAL",): the pair check, the template's control design
LAYERS: Final = ("scene", "execution", "safety")
NAMESPACES: Final = ("checker", "second")
LANE_PREDICATE: Final = "data/v4/lane_predicate/lane_predicate.json"  # analysis/export_lane_predicate.py (Part 7)
LANE_KEYS: Final = ("protected_path_crosses_car_lane", "control_protected_path_crosses_car_lane",
                    "control_protected_path_off_car_lane")
MIN_RATE_N: Final = 10  # a rate (with its Wilson interval) only where n >= 10
# The table's rows, in order: key -> (label, namespace, selection).  Selection: None = every id of the namespace (the
# checker's predicates); "W2-..." = one added check as a whole, as Table 2 defines it (every emitted id its
# wp2_membership lists, so rows overlap where an id belongs to two checks); a tuple = those ids; "rest" = every other
# second-implementation id that is not an added-check id.  Added checks in Table 2's order; a dagger marks the second
# implementation's own ids (not part of the augmented checker).
ROWS: Final = (
    ("checker", "The checker's predicates", "checker", None),
    ("pen", "PEN", "second", "W2-PEN"),
    ("float", "FLOAT", "second", "W2-FLOAT"),
    ("rest", "REST", "second", "W2-REST"),
    ("size", "SIZE", "second", "W2-SIZE"),
    ("reach", "REACH", "second", "W2-REACH"),
    ("phys", "PHYS", "second", "W2-PHYS"),
    ("lane", "LANE", "second", "W2-LANE"),
    ("control_safe", "CONTROL-SAFE", "second", "W2-CONTROL-SAFE"),
    ("timing", "TIMING", "second", "W2-TIMING"),
    ("resume", "RESUME", "second", "W2-RESUME"),
    ("minimal", "MINIMAL (control design)", "second", "W2-MINIMAL"),
    ("water", "WATER", "second", "W2-WATER"),
    ("edge_hazard", "Edge gap E1$^\\dagger$", "second", ("E1@hazard",)),
    ("edge_control", "Edge gap E4$^\\dagger$", "second", ("E4@control",)),
    ("other_second", "Other$^\\dagger$", "second", "rest"),
)
ADDED_ROWS: Final = tuple(key for key, _, _, sel in ROWS if isinstance(sel, str) and sel.startswith("W2-"))
OWN_ROWS: Final = ("edge_hazard", "edge_control", "other_second")


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"per-check: {message}")


def _layers_of(row: Mapping) -> dict[str, str]:
    return {layer: row[f"layer_{layer}"] for layer in LAYERS}


def load_per_check_inputs(root: Path) -> dict[str, Any]:
    """The second implementation's layer statuses of every run of the batch and of the old runs, and the check-id
    registration, through the loaders of ``analysis.wp1_eval_v4`` and ``analysis.wp3_old`` (sha256 checked there)."""
    data = root / "data"
    try:
        docs = load_import(data)
        old = load_verdicts(data)
    except (Wp1EvalV4Error, Wp3OldError) as error:
        raise ReviewError(f"per-check inputs: {error}") from None
    ids = docs["eval_v4_check_ids_v2.json"]
    mutant_rows, parent_rows = _index(docs["results.json"]["results"])
    return {
        "layer_of_id": {i: layer for layer, members in ids["layers"].items() for i in members},
        "safety_code_of_id": dict(ids["layers"]["safety"]),
        "wp2_membership": {k: list(v) for k, v in ids["wp2_membership"].items() if isinstance(v, list)},
        "mutant_layers": {key: _layers_of(row) for key, row in mutant_rows.items()},
        "parent_layers": {key: _layers_of(row) for key, row in parent_rows.items()},
        "old_layers": {(r["run_id"], r["role"], r["exec_index"]): _layers_of(r) for r in old["rows"]},
        "lane_predicate": json.loads((root / LANE_PREDICATE).read_text(encoding="utf-8")),
    }


# ---------- the runs ----------

class _Ids:
    """What the second implementation's ids mean: their layer and whether an added check lists them."""

    def __init__(self, inputs: Mapping) -> None:
        self.layer_of = inputs["layer_of_id"]
        self.safety_code = inputs["safety_code_of_id"]
        self.membership = inputs["wp2_membership"]
        self.wp2 = frozenset(i for members in self.membership.values() for i in members)

    def layer(self, check_id: str) -> str:
        base = check_id.split("@", 1)[0]
        _need(base in self.layer_of, f"the id {check_id} has no registered layer")
        return self.layer_of[base]

    def no_resume(self, check_id: str) -> bool:
        """Whether the id is the safety layer's NO_RESUME rule (T1: the vehicle did not resume after a stop)."""
        return self.safety_code.get(check_id.split("@", 1)[0]) == "NO_RESUME"

    def added(self, check_id: str) -> bool:
        return listed(check_id, self.wp2)

    def added_checks(self, check_id: str) -> list[str]:
        return sorted(name for name, members in self.membership.items() if listed(check_id, members))

    def failed(self, triggered: frozenset[str], layers: Mapping[str, str]) -> frozenset[str]:
        """The triggered ids whose layer failed on the run."""
        return frozenset(i for i in triggered if layers[self.layer(i)] == "fail")


def _parent_refs(wp1: Mapping) -> dict[str, dict[str, list[frozenset[str]]]]:
    """Base -> namespace -> the parent's triggered ids per seed (the reference of "new")."""
    out: dict[str, dict[str, list[frozenset[str]]]] = {}
    for p in wp1["parents"]:
        out.setdefault(p["base_task_id"], {})["checker"] = [frozenset(f) for f in p["failed_predicates"]]
    for p in wp1["eval_v4"]["parents"]:
        out[p["base_task_id"]]["second"] = [frozenset(f) for f in p["failed"]]
    return out


def batch_runs(wp1: Mapping, inputs: Mapping) -> list[dict]:
    """Every counted run of the batch that the table counts: executed defect mutants, equivalent mutants on clean
    parents, clean parents; each with its triggered and failed ids per namespace and its parent's ids."""
    ids = _Ids(inputs)
    refs = _parent_refs(wp1)
    v3 = {m["mutant_id"]: m for m in wp1["mutants"]}
    ev = {m["mutant_id"]: m for m in wp1["eval_v4"]["mutants"]}
    au = {m["mutant_id"]: m for m in wp1["augmented"]["mutants"]}
    _need(set(v3) == set(ev) == set(au), "the three judges do not have the same mutants")
    runs: list[dict] = []
    for mid, m in v3.items():
        if m["precheck"] != "executed" or (m["truth"] == "C" and m["known_error_base"]):
            continue
        kind = "defect" if m["truth"] == "W" else "equivalent"
        for k, seed in enumerate(SEEDS):
            r3, re4, rau = m["runs"][k], ev[mid]["runs"][k], au[mid]["runs"][k]
            _need(r3["seed"] == re4["seed"] == rau["seed"] == seed, f"{mid}: runs out of seed order")
            counted = {r3["verdict"] != "excluded", re4["verdict"] in ("pass", "fail"),
                       rau["verdict"] in ("pass", "fail")}
            _need(len(counted) == 1, f"{mid}/{seed}: counted by some judges only")
            if not counted.pop():
                continue
            second = frozenset(re4["failed_ids"])
            _need(frozenset(rau["failed_wp2"]) == frozenset(i for i in second if ids.added(i)),
                  f"{mid}/{seed}: the augmented checker's added-check ids are not the second implementation's listed "
                  "ones")
            layers = inputs["mutant_layers"][(mid, seed)]
            runs.append({
                "kind": kind, "unit": mid, "base": m["base_task_id"], "seed": seed,
                "verdict": {"verify_v3": r3["verdict"], "eval_v4": re4["verdict"], "augmented": rau["verdict"]},
                "triggered": {"checker": frozenset(r3["failed_predicates"]), "second": second},
                "failed": {"checker": frozenset(r3["failed_predicates"]), "second": ids.failed(second, layers)},
                "parent": {ns: refs[m["base_task_id"]][ns][k] for ns in NAMESPACES},
            })
    clean = [p for p in wp1["parents"] if not p["known_error_base"]]
    for p in clean:
        base = p["base_task_id"]
        for k, seed in enumerate(SEEDS):
            _need(p["verdicts"][k] in ("pass", "fail"), f"parent {base}/{seed} not counted")
            second = refs[base]["second"][k]
            runs.append({
                "kind": "parent", "unit": base, "base": base, "seed": seed,
                "triggered": {"checker": refs[base]["checker"][k], "second": second},
                "failed": {"checker": refs[base]["checker"][k],
                           "second": ids.failed(second, inputs["parent_layers"][(base, seed)])},
                "parent": None,
            })
    return runs


def old_runs(wp3_old: Mapping, inputs: Mapping) -> list[dict]:
    """The 70 old runs with no known error: the second implementation's triggered and failed ids, the augmented
    checker's added-check ids and the three verdicts."""
    ids = _Ids(inputs)
    out = []
    for r in wp3_old["false_alarms"]["clean_runs"]:
        layers = inputs["old_layers"].get((r["run_id"], r["role"], r["exec_index"]))
        _need(layers is not None, f"old run {r['key']}: no verdicts row for its scored execution")
        second = frozenset(r["failed_check_ids"])
        _need(frozenset(r["failed_wp2_ids"]) == frozenset(i for i in second if ids.added(i)),
              f"old run {r['key']}: the augmented checker's ids are not the listed ones")
        out.append({"key": r["key"], "verdicts": {j: r[j] for j in ("verify_v3", "augmented", "eval_v4")},
                    "triggered": second, "failed": ids.failed(second, layers),
                    "added": frozenset(r["failed_wp2_ids"]), "layers": layers})
    return out


# ---------- counts ----------

def _hit(run: Mapping, ns: str, sel: frozenset[str], what: str = "triggered") -> bool:
    return bool(run[what][ns] & sel)


def _new(run: Mapping, ns: str, sel: frozenset[str]) -> bool:
    return bool((run["triggered"][ns] & sel) - run["parent"][ns])


def _precision(k: int, n: int) -> dict:
    node = {"k": k, "n": n}
    if n >= MIN_RATE_N:
        rate = _rate(k, n)
        node |= {"rate": rate["rate"], "wilson95": rate["wilson95"]}
    return node


def counts(runs: Sequence[Mapping], olds: Sequence[Mapping], ns: str, sel: frozenset[str]) -> dict:
    """The counts of one id or one row (a set of ids) in one namespace."""
    by_kind: dict[str, list[Mapping]] = {k: [r for r in runs if r["kind"] == k] for k in ("defect", "equivalent",
                                                                                         "parent")}
    defect, eq, par = by_kind["defect"], by_kind["equivalent"], by_kind["parent"]

    def majority(rows: Sequence[Mapping], test: Callable[[Mapping], bool]) -> int:
        units: dict[str, list[bool]] = {}
        for r in rows:
            units.setdefault(r["unit"], []).append(test(r))
        return sum(_more_than_half(sum(v), len(v)) for v in units.values())

    out = {
        "defect": {"runs": len(defect), "triggered": sum(_hit(r, ns, sel) for r in defect),
                   "failed": sum(_hit(r, ns, sel, "failed") for r in defect),
                   "new": sum(_new(r, ns, sel) for r in defect),
                   "new_mutants": majority(defect, lambda r: _new(r, ns, sel)),
                   "mutants": len({r["unit"] for r in defect})},
        "equivalent": {"runs": len(eq), "triggered": sum(_hit(r, ns, sel) for r in eq),
                       "failed": sum(_hit(r, ns, sel, "failed") for r in eq),
                       "new": sum(_new(r, ns, sel) for r in eq),
                       "triggered_mutants": majority(eq, lambda r: _hit(r, ns, sel)),
                       "mutants": len({r["unit"] for r in eq})},
        "parents": {"runs": len(par), "triggered": sum(_hit(r, ns, sel) for r in par),
                    "failed": sum(_hit(r, ns, sel, "failed") for r in par),
                    "seed11": sum(_hit(r, ns, sel) for r in par if r["seed"] == SEEDS[0]),
                    "seed11_failed": sum(_hit(r, ns, sel, "failed") for r in par if r["seed"] == SEEDS[0]),
                    "seed11_runs": sum(r["seed"] == SEEDS[0] for r in par)},
    }
    if ns == "second":
        out["old_runs"] = {"runs": len(olds), "triggered": sum(bool(r["triggered"] & sel) for r in olds),
                           "failed": sum(bool(r["failed"] & sel) for r in olds)}
    else:  # the old runs record the checker's verdict, not its predicates
        out["old_runs"] = None
    k = out["defect"]["new"]  # false: equivalent runs relative to the same-seed parent (as Table 3), parents raw
    out["precision"] = _precision(k, k + out["equivalent"]["new"] + out["parents"]["triggered"])
    return out


def _all_ids(runs: Sequence[Mapping], olds: Sequence[Mapping], ns: str) -> list[str]:
    seen = {i for r in runs for i in r["triggered"][ns]}
    if ns == "second":
        seen |= {i for r in olds for i in r["triggered"]}
    return sorted(seen)


def _row_ids(runs: Sequence[Mapping], olds: Sequence[Mapping], ids: _Ids) -> dict[str, list[str]]:
    """Each table row's ids.  An added check's row is the whole check (its ids may also be another check's); the
    second implementation's own ids are split between the two edge rows and the rest, each id once."""
    out: dict[str, list[str]] = {}
    second = _all_ids(runs, olds, "second")
    _need(sorted(sel for _, _, _, sel in ROWS if isinstance(sel, str) and sel.startswith("W2-"))
          == sorted(ids.membership), "the rows are not the registered added checks")
    for key, _, ns, sel in ROWS:
        if ns == "checker":
            out[key] = _all_ids(runs, olds, "checker")
        elif isinstance(sel, tuple):
            _need(set(sel) <= set(second), f"row {key}: an id never triggered")
            out[key] = list(sel)
        elif sel == "rest":
            named = {i for k in OWN_ROWS if k != key for i in out[k]}
            out[key] = [i for i in second if not ids.added(i) and i not in named]
        else:
            out[key] = [i for i in second if listed(i, ids.membership[sel])]
    _need(not any(ids.added(i) for k in OWN_ROWS for i in out[k]), "an added-check id in a dagger row")
    own = sorted(i for k in OWN_ROWS for i in out[k])
    added = {i for k in ADDED_ROWS for i in out[k]}
    _need(own == sorted(i for i in second if not ids.added(i)) and len(own) == len(set(own))
          and added == {i for i in second if ids.added(i)}, "the rows do not cover every second-implementation id")
    return out


def overlaps(rows: Mapping[str, Mapping]) -> dict[str, list[str]]:
    """The ids that more than one added check's row counts -> those rows (in table order)."""
    out: dict[str, list[str]] = {}
    for key in ADDED_ROWS:
        for i in rows[key]["ids"]:
            out.setdefault(i, []).append(key)
    return {i: keys for i, keys in sorted(out.items()) if len(keys) > 1}


def _parents_by_check(runs: Sequence[Mapping], ids: _Ids) -> dict:
    """W8: per clean parent, its seed-11 run per judge: verdict, triggered and failed ids."""
    out = {}
    for r in sorted((r for r in runs if r["kind"] == "parent" and r["seed"] == SEEDS[0]), key=lambda r: r["unit"]):
        second_t, second_f = r["triggered"]["second"], r["failed"]["second"]
        added = frozenset(i for i in second_t if ids.added(i))
        checker = r["triggered"]["checker"]
        out[r["unit"]] = {
            "checker": {"failed": bool(checker), "ids": sorted(checker)},
            "augmented": {"failed": bool(checker or added), "ids": sorted(checker | added)},
            "second": {"failed": bool(second_f), "triggered": sorted(second_t), "failed_ids": sorted(second_f),
                       "layers_failed": sorted({ids.layer(i) for i in second_f})},
        }
    return out


def _w8(parents: Mapping, ids: _Ids) -> dict:
    """The counts of the parents' sentence."""
    cd = set(CONTROL_DESIGN)

    def safety(sel: Sequence[str], added_only: bool) -> bool:
        return any(ids.layer(i) == "safety" and (ids.added(i) or not added_only) for i in sel)

    aug = {b: p["augmented"] for b, p in parents.items()}
    sec = {b: p["second"] for b, p in parents.items()}
    out = {
        "parents": len(parents),
        "augmented": {"failed": sum(a["failed"] for a in aug.values()),
                      "control_design": sum(bool(cd & set(a["ids"])) for a in aug.values()),
                      "only_control_design": sum(a["failed"] and set(a["ids"]) <= cd for a in aug.values()),
                      "added_safety": sum(safety(a["ids"], True) for a in aug.values()),
                      "added_safety_with_control_design": sum(safety(a["ids"], True) and bool(cd & set(a["ids"]))
                                                              for a in aug.values())},
        "second": {"failed": sum(s["failed"] for s in sec.values()),
                   "control_design": sum(bool(cd & set(s["triggered"])) for s in sec.values()),
                   "only_control_design": sum(s["failed"] and set(s["triggered"]) <= cd for s in sec.values()),
                   "only_control_design_failed_layer": sum(s["failed"] and set(s["failed_ids"]) <= cd
                                                           for s in sec.values()),
                   "added_safety": sum(safety(s["triggered"], True) for s in sec.values()),
                   "added_safety_with_control_design": sum(safety(s["triggered"], True)
                                                           and bool(cd & set(s["triggered"])) for s in sec.values()),
                   "edge": sum(s["failed"] and any(i.startswith("E") and ids.layer(i) == "safety"
                                                   for i in s["triggered"]) for s in sec.values())},
    }
    for judge in ("augmented", "second"):
        _need(out[judge]["control_design"] == out[judge]["failed"], f"parents ({judge}): a failed clean parent "
              "without the control-design check")
        _need(out[judge]["added_safety_with_control_design"] == out[judge]["added_safety"],
              f"parents ({judge}): the descriptions say every added safety rule co-occurs with MINIMAL")
    return out


def _w9(olds: Sequence[Mapping], ids: _Ids) -> dict:
    """W9: the old runs' failures by check (the verdicts are wp3_old's; the counts are recomputed here)."""
    cd = frozenset(CONTROL_DESIGN)
    aug = [r for r in olds if r["verdicts"]["augmented"] == "fail"]
    sec = [r for r in olds if r["verdicts"]["eval_v4"] == "fail"]
    checker = [r for r in olds if r["verdicts"]["verify_v3"] == "fail"]

    def safety(sel: frozenset[str], added_only: bool = False) -> bool:
        return any(ids.layer(i) == "safety" and (ids.added(i) or not added_only) for i in sel)

    def has_layer(run: Mapping, layer: str) -> bool:
        return any(ids.layer(i) == layer for i in run["triggered"])

    out = {
        "runs": len(olds), "checker_failed": len(checker),
        "augmented": {
            "failed": len(aug), "control_design": sum(bool(r["added"] & cd) for r in aug),
            # only because of it: no other added-check id and the checker passed
            "only_control_design": sum(bool(r["added"]) and r["added"] <= cd and r["verdicts"]["verify_v3"] != "fail"
                                       for r in aug),
            "without_control_design": sum(not r["added"] & cd for r in aug),
            "checker_failed": sum(r["verdicts"]["verify_v3"] == "fail" for r in aug),
            "checker_failed_without_added": sum(r["verdicts"]["verify_v3"] == "fail" and not r["added"] for r in aug),
            "added_safety": sum(safety(r["added"]) for r in aug),
            "added_safety_with_control_design": sum(safety(r["added"]) and bool(r["added"] & cd) for r in aug),
        },
        "second": {
            "failed": len(sec), "control_design": sum(bool(r["triggered"] & cd) for r in sec),
            "only_control_design": sum(bool(r["triggered"]) and r["triggered"] <= cd for r in sec),
            "only_control_design_failed_layer": sum(bool(r["failed"]) and r["failed"] <= cd for r in sec),
            "without_control_design": sum(not r["triggered"] & cd for r in sec),
            "safety": sum(safety(r["triggered"]) for r in sec),
            "safety_failed_layer": sum(r["layers"]["safety"] == "fail" and safety(r["triggered"]) for r in sec),
            "added_safety": sum(safety(r["triggered"], True) for r in sec),
            "edge_only_safety": sum(safety(r["triggered"]) and not safety(r["triggered"], True) for r in sec),
            "safety_with_control_design": sum(safety(r["triggered"]) and bool(r["triggered"] & cd) for r in sec),
            "safety_failed_layer_with_control_design": sum(
                r["layers"]["safety"] == "fail" and safety(r["triggered"]) and bool(r["triggered"] & cd) for r in sec),
            "added_safety_with_control_design": sum(safety(r["triggered"], True) and bool(r["triggered"] & cd)
                                                    for r in sec),
            "layer": {layer: sum(any(ids.layer(i) == layer for i in r["triggered"]) for r in sec)
                      for layer in LAYERS},
            # by the layer's status rather than by a listed id: a layer can fail with none of its ids listed
            "layer_failed": {layer: sum(r["layers"][layer] == "fail" for r in sec) for layer in LAYERS},
            "execution_failed_no_id": sum(r["layers"]["execution"] == "fail" and not has_layer(r, "execution")
                                          for r in sec),
            "execution_failed_no_id_no_resume": sum(
                r["layers"]["execution"] == "fail" and not has_layer(r, "execution")
                and any(ids.no_resume(i) for i in r["triggered"]) for r in sec),
        },
    }
    a, s = out["augmented"], out["second"]
    _need(a["control_design"] + a["without_control_design"] == a["failed"], "old runs: augmented split")
    _need(s["control_design"] + s["without_control_design"] == s["failed"], "old runs: second split")
    _need(s["added_safety"] + s["edge_only_safety"] == s["safety"], "old runs: safety split")
    for judge in ("augmented", "second"):  # the macro descriptions say every one co-occurs with MINIMAL
        _need(out[judge]["added_safety_with_control_design"] == out[judge]["added_safety"],
              f"old runs ({judge}): an added safety rule triggered without MINIMAL")
    # the macro descriptions: scene and execution ids are listed only on a failed layer; the safety layer's failed
    # runs are all among the runs with a safety id listed; the execution layer failed on the runs with an id listed
    # and on the runs without one, all of which list NO_RESUME
    _need(not any(r["layers"][layer] != "fail" and has_layer(r, layer) for r in sec
                  for layer in ("scene", "execution")), "old runs: a scene or execution id listed on a layer that "
          "did not fail")
    _need(s["layer_failed"]["scene"] == s["layer"]["scene"], "old runs: scene layer failed / scene id listed")
    _need(s["layer_failed"]["safety"] == s["safety_failed_layer"], "old runs: safety layer failed without an id")
    _need(s["layer_failed"]["execution"] == s["layer"]["execution"] + s["execution_failed_no_id"],
          "old runs: execution layer failed / listed / no id")
    _need(s["execution_failed_no_id_no_resume"] == s["execution_failed_no_id"],
          "old runs: an execution layer failure with no id and no NO_RESUME listed")
    _need(not any(r["triggered"] for r in olds if r["verdicts"]["eval_v4"] != "fail" and r["failed"]),
          "old runs: a passing run of the second implementation with an id in a failed layer")
    # A8 round 2 (a half-sentence for the text): the second implementation's failed old runs without MINIMAL by the
    # layers that failed; the scene-only ones all list SIZE (checked)
    without = [r for r in sec if not r["triggered"] & cd]

    def failed_layers(run: Mapping) -> tuple[str, ...]:
        return tuple(layer for layer in LAYERS if run["layers"][layer] == "fail")

    def lists(run: Mapping, check: str) -> bool:
        return any(check in ids.added_checks(i) for i in run["triggered"])

    scene_only = [r for r in without if failed_layers(r) == ("scene",)]
    out["second"]["without_control_design_layers"] = {
        "execution": sum("execution" in failed_layers(r) for r in without),
        "scene_and_execution": sum(failed_layers(r) == ("scene", "execution") for r in without),
        "execution_only": sum(failed_layers(r) == ("execution",) for r in without),
        "scene_only": len(scene_only),
        "scene_only_size": sum(lists(r, "W2-SIZE") for r in scene_only),
        "safety": sum("safety" in failed_layers(r) for r in without),
        "size": sum(lists(r, "W2-SIZE") for r in without),
        "phys": sum(lists(r, "W2-PHYS") for r in without),
    }
    wl = out["second"]["without_control_design_layers"]
    _need(wl["safety"] == 0 and wl["execution"] == wl["scene_and_execution"] + wl["execution_only"]
          and wl["execution"] + wl["scene_only"] == len(without) and wl["scene_only_size"] == wl["scene_only"],
          "old runs: the second implementation's failed runs without MINIMAL are not execution (with or without the "
          "scene layer) or scene only with SIZE, and no safety layer")
    return out


def _summary(rows: Mapping[str, Mapping]) -> dict:
    """A8 round 2: three counts over the added checks' rows, for the text: the checks with a new defect run, those that
    triggered on a run with no seeded or known fault (an equivalent-mutant run, a parent run or an old run) and those
    that never triggered."""
    added = [rows[k] for k in ADDED_ROWS]
    no_fault = [r for r in added if r["equivalent"]["triggered"] or r["parents"]["triggered"]
                or r["old_runs"]["triggered"]]
    silent = [r for r in added if not (r["defect"]["triggered"] or r["equivalent"]["triggered"]
                                       or r["parents"]["triggered"] or r["old_runs"]["triggered"])]
    out = {"added_checks": len(added),
           "added_new_defect": [r["check"] for r in added if r["defect"]["new"]],
           "added_no_fault": [r["check"] for r in no_fault],
           "added_never": [r["check"] for r in silent]}
    return out | {f"{key}_n": len(out[key]) for key in ("added_new_defect", "added_no_fault", "added_never")}


def _judge_totals(runs: Sequence[Mapping], ids: _Ids) -> dict:
    """Per judge, the equivalent runs it failed with an id that did not trigger on the same-seed parent run (its
    false-alarm runs, as Table 3 counts them): the checker's predicates, the second implementation's ids, and for the
    augmented checker its predicates or its added-check ids; and the second implementation's runs with such an id
    that it passed (an id listed without failing its layer)."""
    eq = [r for r in runs if r["kind"] == "equivalent"]

    def new(r: Mapping, ns: str, keep: Callable[[str], bool] = lambda _: True) -> bool:
        return any(keep(i) for i in r["triggered"][ns] - r["parent"][ns])

    def failed(r: Mapping, judge: str) -> bool:
        return r["verdict"][judge] == "fail"

    return {
        "verify_v3": {"equivalent_new_runs": sum(failed(r, "verify_v3") and new(r, "checker") for r in eq)},
        "eval_v4": {"equivalent_new_runs": sum(failed(r, "eval_v4") and new(r, "second") for r in eq),
                    "equivalent_new_runs_passed": sum(not failed(r, "eval_v4") and new(r, "second") for r in eq)},
        "augmented": {"equivalent_new_runs": sum(failed(r, "augmented") and (new(r, "checker")
                                                                            or new(r, "second", ids.added))
                                                 for r in eq)},
    }


def lane_predicate(wp1: Mapping, export: Mapping, census_hits: Sequence[Mapping]) -> dict:
    """Part 7: the checker's lane predicates on the observed off-carriageway starts (as read from their judged
    executions by ``analysis/export_lane_predicate.py``) and on the F9 mutants' runs (the batch records the failed
    predicates only, so there a predicate that did not fail is true or absent, not told apart)."""
    runs = export["runs"]
    _need(sorted(f"{h['batch']}/{h['run_id']}" for h in census_hits) == sorted(runs),
          "the lane-predicate export is not of the census's off-carriageway starts")
    _need(tuple(sorted(export["predicates"])) == tuple(sorted(LANE_KEYS)), "the export reads other predicates")
    observed = {key: {v: sum(r["predicates"][key] == v for r in runs.values()) for v in ("true", "false", "absent")}
                for key in LANE_KEYS}
    f9 = [m for m in wp1["mutants"] if m["failure_class"] == "F9" and m["precheck"] == "executed"]
    f9_runs = [r for m in f9 for r in m["runs"] if r["verdict"] in ("pass", "fail")]
    failed = {key: sum(key in r["failed_predicates"] for r in f9_runs) for key in LANE_KEYS}
    return {
        "observed": {"runs": len(runs), "checker_passed": sum(r["checker"] == "pass" for r in runs.values()),
                     "arm": dict(export["predicates"]), "values": observed},
        "f9": {"mutants": len(f9), "runs": len(f9_runs),
               "values": {key: {"false": failed[key], "not_failed": len(f9_runs) - failed[key]} for key in LANE_KEYS},
               "mutants_false_every_run": {key: sum(all(key in r["failed_predicates"] for r in m["runs"]
                                                        if r["verdict"] in ("pass", "fail")) for m in f9)
                                           for key in LANE_KEYS},
               "recorded": "failed predicates only: a predicate that did not fail is true or absent"},
    }


def per_check(wp1: Mapping, wp3_old: Mapping, inputs: Mapping, census_hits: Sequence[Mapping]) -> dict:
    """``review_v1.json`` key ``per_check``."""
    try:
        ids = _Ids(inputs)
        runs = batch_runs(wp1, inputs)
        olds = old_runs(wp3_old, inputs)
        row_ids = _row_ids(runs, olds, ids)
        by_id = {ns: {i: counts(runs, olds, ns, frozenset([i])) for i in _all_ids(runs, olds, ns)}
                 for ns in NAMESPACES}
        for i, node in by_id["second"].items():
            node |= {"layer": ids.layer(i), "added_checks": ids.added_checks(i)}
        rows = {key: {"label": label, "namespace": ns, "check": sel if isinstance(sel, str) and sel != "rest" else None,
                      "ids": row_ids[key],
                      **counts(runs, olds, ns, frozenset(row_ids[key]))}
                for key, label, ns, sel in ROWS}
        added = {name: counts(runs, olds, "second", frozenset(i for i in _all_ids(runs, olds, "second")
                                                               if listed(i, members)))
                 for name, members in sorted(ids.membership.items())}
        parents = _parents_by_check(runs, ids)
        judges = _judge_totals(runs, ids)
        totals = {kind: sum(r["kind"] == kind for r in runs) for kind in ("defect", "equivalent", "parent")}
        result = {
            "reading": "per check id: triggered = listed on the run; failed = listed and its layer failed (second "
                       "implementation; the checker's predicates and the added checks: triggered = failed); new = "
                       "triggered and not on the same-base same-seed parent run; precision k = new defect runs, n = k "
                       "+ new equivalent runs + clean parent runs where it triggered (raw); a rate only where n >= 10",
            "control_design_ids": list(CONTROL_DESIGN),
            "runs": {**totals, "old": len(olds),
                     "defect_mutants": len({r["unit"] for r in runs if r["kind"] == "defect"}),
                     "equivalent_mutants": len({r["unit"] for r in runs if r["kind"] == "equivalent"}),
                     "parents": len({r["unit"] for r in runs if r["kind"] == "parent"})},
            "ids": by_id,
            "added_checks": added,
            "row_order": [key for key, *_ in ROWS],
            "overlaps": overlaps(rows),
            "rows": rows,
            "judges": judges,
            "parents": parents,
            "summary": _summary(rows),
            "w8": _w8(parents, ids),
            "w9": _w9(olds, ids),
            "lane_predicate": lane_predicate(wp1, inputs["lane_predicate"], census_hits),
        }
    except (KeyError, TypeError, IndexError) as error:
        raise ReviewError(f"per-check: malformed input ({error!r})") from None
    _check(result, wp1, wp3_old)
    return _round(result)  # reals to 6 places, as the other sections


def _check(result: Mapping, wp1: Mapping, wp3_old: Mapping) -> None:
    """The identities with the judges' own totals."""
    r = result["runs"]
    eq = [m for m in wp1["mutants"] if m["truth"] == "C" and not m["known_error_base"]]
    _need(r["equivalent"] == sum(m["counted"] for m in eq), "equivalent runs != the counted runs of Table 3's row")
    w = wp1["w"]["all"]["mutant"]
    _need(r["defect_mutants"] == w["b"] + w["c"], "defect mutants != the executed ones")
    # the checker: a run triggers a predicate iff the checker failed it; its row counts every failed run
    ch = result["rows"]["checker"]
    failed_runs = sum(run["verdict"] == "fail" for m in wp1["mutants"] if m["truth"] == "W" for run in m["runs"])
    _need(ch["defect"]["triggered"] == failed_runs, "checker row: defect runs != the checker's failed defect runs")
    _need(ch["equivalent"]["new"] == sum(m["false_alarm"] for m in eq), "checker: equivalent new runs != false alarms")
    for judge in ("eval_v4", "augmented"):
        alarms = sum(m["false_alarm"] for m in wp1[judge]["mutants"] if m["truth"] == "C" and not m["known_error_base"])
        _need(result["judges"][judge]["equivalent_new_runs"] == alarms,
              f"{judge}: equivalent runs with a new id != its false-alarm runs")
    cp = {j: wp1[j]["c_parents"]["clean"]["k"] for j in ("eval_v4", "augmented")}
    _need(result["w8"]["second"]["failed"] == cp["eval_v4"] and result["w8"]["augmented"]["failed"] == cp["augmented"],
          "parents: failed seed-11 runs != Table 3's parents row")
    j = wp3_old["false_alarms"]["clean"]["judges"]
    w9 = result["w9"]
    _need((w9["augmented"]["failed"], w9["second"]["failed"], w9["checker_failed"])
          == (j["augmented"]["k"], j["eval_v4"]["k"], j["verify_v3"]["k"]), "old runs: failures != Table 3's counts")
    b = wp3_old["false_alarms"]["clean_failures_by_check"]
    for judge, key in (("augmented", "augmented"), ("second", "eval_v4")):
        for what in ("only_control_design", "without_control_design"):
            src = {"only_control_design": "only_template_level", "without_control_design": "without_template_level"}
            _need(w9[judge][what] == b[key][src[what]], f"old runs ({judge}): {what} != wp3_old's")
        _need(w9[judge]["control_design"] == b[key]["with_template_level"], f"old runs ({judge}): control design")


# ---------- LaTeX (table_percheck) ----------

ROW_LABELS: Final = {key: label for key, label, _, _ in ROWS}
EDGE_ROWS: Final = ("edge_hazard", "edge_control")


def _int(value: int) -> str:
    return format_value(value, "int")


def _kn(k: int, n: int) -> str:
    return "--" if n == 0 else f"{_int(k)}/{_int(n)}"


def _kn0(k: int, n: int) -> str:
    """A count cell: ``k/n``, also ``0/0``."""
    return f"{_int(k)}/{_int(n)}"


def _row_tex(key: str, row: Mapping) -> str:
    d, e, p, o, pr = row["defect"], row["equivalent"], row["parents"], row["old_runs"], row["precision"]
    cells = [ROW_LABELS[key], _kn0(d["new"], d["triggered"]), _kn0(e["new"], e["triggered"]), _int(p["triggered"]),
             "--" if o is None else _int(o["triggered"]), _kn(pr["k"], pr["n"])]
    return " & ".join(cells) + " \\\\"


def _silent(row: Mapping) -> bool:
    """Never triggered: on the batch nor on the old runs (such a row is named in the note, not drawn)."""
    return not (row["defect"]["triggered"] or row["equivalent"]["triggered"] or row["parents"]["triggered"]
                or (row["old_runs"] or {}).get("triggered"))


def _overlap_text(pc: Mapping) -> str:
    """Which ids two added checks share: "S2, S5, S6 (control episode) in CONTROL-SAFE and TIMING; ..."."""
    groups: dict[tuple[str, ...], list[str]] = {}
    for i, keys in pc["overlaps"].items():
        groups.setdefault(tuple(keys), []).append(i)
    parts = []
    for keys, members in groups.items():
        arms = {m.split("@")[1] if "@" in m else "" for m in members}
        _need(len(arms) == 1, f"table: shared ids of {keys} on different arms")
        arm = arms.pop()
        names = ", ".join(m.split("@")[0] for m in members)
        parts.append(f"{names}{f' ({arm} episode)' if arm else ''} in "
                     + " and ".join(ROW_LABELS[k].split(" (")[0] for k in keys))
    return "; ".join(parts)


def _note(pc: Mapping) -> str:
    rows, runs = pc["rows"], pc["runs"]
    for key in ("checker", "other_second"):
        r = rows[key]
        _need(r["defect"]["new"] == r["defect"]["triggered"] and r["equivalent"]["triggered"] == 0
              and r["parents"]["triggered"] == 0, f"table: the note says row {key} triggers only on defect mutants "
              "and never where the parent run did")
    for key in [k for k in pc["row_order"] if k not in EDGE_ROWS]:
        r = rows[key]
        _need(all(r[w]["failed"] == r[w]["triggered"] for w in ("defect", "equivalent", "parents"))
              and (r["old_runs"] is None or r["old_runs"]["failed"] == r["old_runs"]["triggered"]),
              f"table: the note says only E1 and E4 trigger without failing (row {key})")
    silent = [ROW_LABELS[k] for k in ADDED_ROWS if _silent(rows[k])]
    _need(not any(_silent(rows[k]) for k in pc["row_order"] if k not in ADDED_ROWS), "table: a silent own row")
    fails = {k: ", ".join(_int(rows[k][w]["failed"]) for w in ("defect", "equivalent", "parents", "old_runs"))
             for k in EDGE_ROWS}
    return (
        "Runs where a check triggered (a row counts a run once); new: not on the same-seed parent run. Defect: "
        f"{_int(runs['defect'])} runs of {_int(runs['defect_mutants'])} executed defect mutants; Equiv.: "
        f"{_int(runs['equivalent'])} runs of the equivalent mutants; Parents: {_int(runs['parent'])} runs of the "
        f"{_int(runs['parents'])} parents with no known fault; Old: {_int(runs['old'])} earlier runs with no known "
        "fault (the checker's predicates not recorded). Precision: new defect runs over those plus new Equiv.\\ runs "
        "(as in Table~\\ref{tab:rq1}) and Parents runs (raw). Added checks whole (Table~\\ref{tab:checks}); rows "
        f"overlap (the second implementation's rule ids): {_overlap_text(pc)}"
        + (f"; {_list_words(silent)} never triggered" if silent else "")
        + ". $^\\dagger$: the second implementation only; Other: in the batch, new defect runs only. E1 and E4 can "
        f"trigger without failing the safety layer (failed: E1 {fails['edge_hazard']}; E4 {fails['edge_control']})."
    )


def _list_words(values: Sequence[str]) -> str:
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]


def table_percheck_tex(pc: Mapping) -> str:
    """The ``table_percheck`` block: a one-column float, label ``tab:percheck``, from the stored ``per_check`` dict."""
    order = pc["row_order"]
    _need(order == [key for key, *_ in ROWS], f"table: unexpected rows {order}")
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        LINESPREAD,
        "\\scriptsize",
        "\\setlength{\\tabcolsep}{2pt}",
        "\\caption{Checks that triggered on the mutation batch and on earlier runs.}",
        "\\label{tab:percheck}",
        "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}lrrrrr@{}}",
        "\\toprule",
        " & Defect & \\multicolumn{3}{c}{No seeded or known fault} & \\\\",
        "\\cmidrule(lr){3-5}",
        "Check & new/all & Equiv.\\ new/all & Parents & Old & Precision \\\\",
        "\\midrule",
        _row_tex("checker", pc["rows"]["checker"]),
        "\\midrule",
        *(_row_tex(k, pc["rows"][k]) for k in ADDED_ROWS if not _silent(pc["rows"][k])),
        "\\midrule",
        *(_row_tex(k, pc["rows"][k]) for k in OWN_ROWS),
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {_note(pc)}\\par}}",
        "\\end{table}",
    ]
    return "\n".join(lines) + "\n"
