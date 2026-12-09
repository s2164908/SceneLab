"""WP7 (registration WP7-v1 section 4): the locked-physics rerun, compared with the original runs.

``review_v1.json`` key ``wp7_locked`` and the tables of section O. Both segments (Stage 3.1 and site) are
analysed separately and never merged with each other or with v1's 49/81 and 21/27:

* O1 primary outcome: the rerun's pass count by capability with Wilson 95% intervals (not used to select
  anything);
* O2 the cell-paired table (both / only original / only locked / neither) with the exact McNemar test (b, c, p),
  descriptive only;
* O3 the deviations in each run's ``physics_lock.jsonl`` (schema ``isarc27-v4-physics-lock/v1``): evolution
  steps that tried to change a locked field by section 5.1 field family, whether the candidate after the revert
  passed, and runs that ended as a MODEL_REFUSAL whose reason starts with ``physics_lock:``, counted apart from
  ordinary MODEL_REFUSALs;
* O4 the figures v1's tables report (first-round pass, pass after evolution, mean generations, cost), computed by
  ``review_v1.set_summary`` for both arms so the definitions are identical;
* the served model per run, and the limitations of section 4.5.

A cell is (task_id, seed): the rerun's record of a cell is its last ledger attempt. The rerun's cost is the sum of
each run's ``calls.jsonl`` (``calls_cost.json``), because the Stage 3.1 records' ``cost.usd`` is inflated (rc3
predates a4cf574c); the records' figure is reported as recorded. Nothing here runs unless
``data/v4/wp7_locked/provenance.json`` says ``final`` (both segments exported complete): ``wp7_locked_summary``
returns None before that, so ``make_all`` produces no wp7_locked output until the final export.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Final

from analysis.execution import CAPABILITY_NAMES, TASK_SETS, load_records, run_key
from analysis.export_wp7_locked import LOCK_ROW_SCHEMA, LOCKED_FIELDS, OUT_DIR, REGISTRATION_SHA256, SEGMENTS
from analysis.review_v1 import _checked_official, _interval, _kn, _md, _passed, _r, _usd, set_summary
from analysis.site import PHRASINGS, SITE_TASKS
from analysis.stats import exact_mcnemar

SCHEMA: Final = "isarc27-v4-wp7-locked-summary/v1"
Cell = tuple[str, int]  # (task_id, seed)

LOCK_FAMILIES: Final = LOCKED_FIELDS  # the section 5.1 field families, in the registration's order
# Path of a deviation (a JSON pointer built by the lock, ids instead of list indices) -> family. A path no rule
# matches raises: there is no "other" family.
_FAMILY_RULES: Final = (
    ("materials", r"^/materials/[^/]+(/.*)?$"),
    ("material_pairs", r"^/material_pairs/[^/]+(/.*)?$"),
    ("part_materials", r"^/part_materials/[^/]+/[^/]+(/.*)?$"),
    ("part_collisions", r"^/part_collisions/[^/]+/[^/]+(/.*)?$"),
    ("bodies[].mass_kg", r"^/bodies/[^/]+/mass_kg$"),
    ("stepping", r"^/stepping(/.*)?$"),
    ("buoyancy", r"^/buoyancy(/.*)?$"),
    ("stabiliser", r"^/stabiliser(/.*)?$"),
    ("base_scene/robots/*/payload/mass_kg", r"^/base_scene/robots/[^/]+/payload/mass_kg$"),
)
_FAMILY_PATTERNS: Final = tuple((family, re.compile(pattern)) for family, pattern in _FAMILY_RULES)
# The lock's actions (WP7-v1 section 5.2). The first group changes the scene back (the evolution tried to change a
# locked field); the second is only logged, the scene stays as the child wrote it (a new material or part entry).
CHANGING_ACTIONS: Final = frozenset(
    {"reverted", "restored_material", "removed_new_pair", "restored_pair", "restored_part_entry"}
)
LOGGED_ONLY_ACTIONS: Final = frozenset({"kept_new_material", "kept_new_part_entry", "parent_entry_for_missing_part"})
AFTER_REVERT: Final = ("passed", "executed_not_passed", "not_executed", "refused")
REFUSAL_PREFIX: Final = "physics_lock:"
MODEL_REFUSAL: Final = "MODEL_REFUSAL"

# EXECUTION-NOTE-C-4.md (Lane C, written after DONE): WP7-v1 5.6 asks for the calls.jsonl total and the guard difference
GUARD: Final = {
    "source": "EXECUTION-NOTE-C-4.md",
    "sha256": "4dc2c890ffb7fdc1644198026ea30c60733131d2c2bec25eedf52610ad445faf",
    "window": "2026-11-06T16:56 to 2026-11-08T18:27:30+11:00",
    "driver_snapshots": False,
    "reserves": 710,
    "settled_usd": "3.164437",
    "wp7_usd": "2.510485",
    "wp17_v4_2_usd": "0.653952",
}

ORIGINAL_LABEL: Final = "v1, original run"
LOCKED_LABEL: Final = "locked-physics rerun"
PAIR_CLASSES: Final = ("both", "only_original", "only_locked", "neither")
_PAIR_CODES: Final = {"both": "B", "only_original": "O", "only_locked": "L", "neither": "N"}
LABELS: Final = {
    "arms": f"'{ORIGINAL_LABEL}' is the run of data/<segment>/ (v1); '{LOCKED_LABEL}' is the WP7 rerun with "
    "evolution not allowed to change the physics parameters of section 5.1",
    "cell": "a cell is (task_id, seed), i.e. capability, wording group and seed; the pairing unit is the cell",
    "pass": "passed as in v1: status passed with a selected candidate (pass@1: the first executed candidate)",
    "cost": "cost columns of O4: 'as recorded' is the records' cost.usd of both arms, the definition v1 uses and the "
    "like-for-like comparison; the rerun's calls.jsonl sum (complete) is its actual spend. The records' figure is not "
    "the spend: rc3's costs() counts the initial plan twice and leaves out the calls of a plan that failed validation "
    "(v1's Stage 3.1 runs also ran on rc3-era code, WP7-v1 5.3), and the frozen costs() records 0 for a compile that "
    "raised (a run refused at compile)",
    "original_cost": "v1's records are the only cost source for v1 (its calls.jsonl are not in this repository), so the "
    "as-recorded column is the only like-for-like comparison; no difference or ratio of the two measures is computed",
    "mcnemar": "exact McNemar test on the discordant cells (b: only original passed, c: only locked passed), "
    "two-sided, descriptive only",
    "deviation": "a deviation is a lock action that put an evolved physics parameter back (reverted, restored_*, "
    "removed_new_pair); kept_new_* and parent_entry_for_missing_part are logged only (the scene stays as the child wrote "
    "it) and not counted as one; they are given as steps and as actions",
    "counting": "a step counts once per family it contains; runs per family count runs with any such step",
}
# Lane E's DESIGN §4.3 as the PM confirmed it (R155) for the locked rerun
MODEL_VERSION: Final = {
    "source": "Lane E DESIGN §4.3, PM R155",
    "convention": "the provider-returned model (served_model) is recorded per call; a new segment begins only when the PM "
    "declares one after an update announcement; segments are not merged",
    "rerun": "no update was announced during the locked rerun, so the rerun is one segment, and the per-run served_model "
    "is compliant",
    "segments": 1,
}
LIMITATIONS: Final = (
    "The rerun calls the model again: its scenes are not the original run's scenes. The unit of pairing is the "
    "cell (capability, wording group, seed), not the candidate.",
    "The served model is recorded for every run of the rerun. The original run and the rerun are separated in "
    "time, so model drift cannot be excluded.",
    "All intervals are Wilson 95%. The McNemar test is exact and descriptive only. The rerun's pass counts are "
    "not used to select anything.",
)


class Wp7Error(ValueError):
    """The exported rerun is inconsistent, or a deviation is not covered by an explicit rule."""


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(record: Mapping) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# ---------- deviations (O3) ----------


def deviation_family(path: str) -> str:
    """The section 5.1 field family of one deviation path; raises if no rule matches."""
    for family, pattern in _FAMILY_PATTERNS:
        if pattern.match(path):
            return family
    raise Wp7Error(f"physics lock: no rule gives the family of the deviation path {path!r}")


def step_info(row: Mapping) -> dict:
    """One ``physics_lock.jsonl`` row (one evolution step): the families of the deviations that put a locked
    field back, the logged-only actions, whether the step was refused. Raises on an unknown schema or action."""
    if row.get("schema_version") != LOCK_ROW_SCHEMA:
        raise Wp7Error(f"physics lock row: schema {row.get('schema_version')!r}, expected {LOCK_ROW_SCHEMA!r}")
    changing, logged = [], []
    for deviation in row["deviations"]:
        family = deviation_family(deviation["path"])
        action = deviation["action"]
        if action in CHANGING_ACTIONS:
            changing.append(family)
        elif action in LOGGED_ONLY_ACTIONS:
            logged.append(action)
        else:
            raise Wp7Error(f"physics lock row: unknown action {action!r}")
    if row["refused"] and not changing:
        raise Wp7Error("physics lock row: a refused step without a deviation that changed the scene")
    return {
        "round": row["round"],
        "families": [f for f in LOCK_FAMILIES if f in set(changing)],
        "logged_only": sorted(set(logged)),  # the actions the step logged without changing the scene
        "logged_only_actions": logged,  # every such action, repeats included
        "changed": bool(changing),
        "refused": bool(row["refused"]),
        "child_id_after": row["child_id_after"],
    }


def candidate_after_revert(record: Mapping, info: Mapping) -> str:
    """What became of the candidate that came out of a step that put a locked field back: ``refused`` (the scene
    with its physics put back was invalid, so the run ended there); ``passed`` (executed, and it is the selected
    candidate of a run that passed); ``executed_not_passed``; ``not_executed`` (the run ended before it ran)."""
    if info["refused"]:
        return "refused"
    candidate = info["child_id_after"]
    if candidate not in {e["candidate_id"] for e in record["executions"] if e["purpose"] == "hazard"}:
        return "not_executed"
    selection = record["selection"]
    if selection is not None and selection["candidate_id"] == candidate and _passed(record):
        return "passed"
    return "executed_not_passed"


def model_refusal(record: Mapping) -> str | None:
    """None for a run that did not end as MODEL_REFUSAL, else ``physics_lock`` (the reason starts with
    ``physics_lock:``) or ``ordinary``. The reason is read only for that prefix."""
    if record["outcome_code"] != MODEL_REFUSAL:
        return None
    return "physics_lock" if str(record.get("reason") or "").startswith(REFUSAL_PREFIX) else "ordinary"


def deviation_summary(records: Mapping[Cell, Mapping], rows: Mapping[str, Sequence[Mapping]], matrix: str) -> dict:
    """O3 over the rerun's official records; ``rows`` run_id -> its physics_lock.jsonl rows (absent: no evolution)."""
    steps = changed = refused = 0
    runs_with_log = 0
    steps_per_family, runs_per_family = Counter(), Counter()
    after = Counter()
    logged_only, logged_actions = Counter(), Counter()
    runs = []
    runs_with_change = 0
    mr = Counter()
    refused_runs: set[str] = set()
    for key in sorted(records):
        record = records[key]
        run_id = record["run_id"]
        kind = model_refusal(record)
        if kind is not None:
            mr[kind] += 1
        infos = [step_info(row) for row in rows.get(run_id, ())]
        runs_with_log += bool(infos)
        run_families: set[str] = set()
        listed = []
        for info in infos:
            steps += 1
            logged_only.update(info["logged_only"])
            logged_actions.update(info["logged_only_actions"])
            if not info["changed"]:
                continue
            changed += 1
            steps_per_family.update(info["families"])
            run_families.update(info["families"])
            state = candidate_after_revert(record, info)
            after[state] += 1
            if info["refused"]:
                refused += 1
                refused_runs.add(run_id)
            listed.append({"round": info["round"], "families": info["families"], "after_revert": state})
        runs_per_family.update(run_families)
        if listed:
            runs_with_change += 1
            runs.append({"key": run_key(record, matrix), "run_id": run_id, "steps": listed})
    return {
        "runs_with_evolution_log": runs_with_log,
        "steps": steps,
        "steps_with_deviation": changed,
        "runs_with_deviation": runs_with_change,
        "steps_per_family": {f: steps_per_family[f] for f in LOCK_FAMILIES},
        "runs_per_family": {f: runs_per_family[f] for f in LOCK_FAMILIES},
        "after_revert": {s: after[s] for s in AFTER_REVERT},
        "logged_only_steps": {a: logged_only[a] for a in sorted(LOGGED_ONLY_ACTIONS)},  # steps with such an action
        "logged_only_actions": {a: logged_actions[a] for a in sorted(LOGGED_ONLY_ACTIONS)},  # the actions themselves
        "refused_steps": refused,
        "model_refusal": {
            "runs": mr["physics_lock"] + mr["ordinary"],
            "physics_lock": mr["physics_lock"],
            "ordinary": mr["ordinary"],
            "refused_step_runs_end_as_physics_lock_refusal": all(
                model_refusal(records[k]) == "physics_lock" for k in records if records[k]["run_id"] in refused_runs
            ),
        },
        "runs": runs,
    }


# ---------- pairing (O2) ----------


def pair_class(original: bool, locked: bool) -> str:
    return PAIR_CLASSES[(0 if original and locked else 1 if original else 2 if locked else 3)]


def paired_table(original: Mapping[Cell, Mapping], locked: Mapping[Cell, Mapping], matrix: str) -> dict:
    """O2: the cells present in both arms by pair class, the exact McNemar test on b and c, per capability counts
    and the per-cell listing; cells present in only one arm are listed apart and left out of the table."""
    keys = sorted(set(original) & set(locked))
    counts = Counter()
    by_capability: dict[str, Counter] = {}
    cells = []
    for key in keys:
        o, re_run = original[key], locked[key]
        cls = pair_class(_passed(o), _passed(re_run))
        counts[cls] += 1
        by_capability.setdefault(str(o["capability"]), Counter())[cls] += 1
        cells.append({
            "key": run_key(o, matrix), "capability": o["capability"], "task_kind": o["task_kind"], "seed": o["seed"],
            "original": _passed(o), "locked": _passed(re_run), "class": cls,
        })
    b, c = counts["only_original"], counts["only_locked"]
    return {
        "n_paired": len(keys),
        "counts": {cls: counts[cls] for cls in PAIR_CLASSES},
        "b": b,
        "c": c,
        "mcnemar_p": _r(exact_mcnemar(b, c)),
        "by_capability": {
            cap: {**{cls: cnt[cls] for cls in PAIR_CLASSES}, "n": sum(cnt.values()), "b": cnt["only_original"],
                  "c": cnt["only_locked"]}
            for cap, cnt in sorted(by_capability.items(), key=lambda kv: int(kv[0]))
        },
        "cells": cells,
        "unpaired": {
            "original_only": sorted(run_key(original[k], matrix) for k in set(original) - set(locked)),
            "locked_only": sorted(run_key(locked[k], matrix) for k in set(locked) - set(original)),
        },
    }


# ---------- one segment ----------


def _row(group: Mapping) -> dict:
    keys = ("n", "pass", "pass_at_1", "after_evolution", "fail", "rate", "ci", "pass_at_1_ci", "mean_hazard_executions",
            "mean_usd_per_run")
    return {k: group[k] for k in keys}


def _arm(summary: Mapping) -> dict:
    return {
        "total": {**_row(summary), "usd_total": summary["usd"]["total"], "usd_per_pass": summary["usd"]["per_pass"]},
        "by_capability": {cap: {"name": g["name"], **_row(g)} for cap, g in summary["by_capability"].items()},
    }


def _with_calls_cost(records: Sequence[Mapping], calls_cost: Mapping[str, Mapping]) -> list[dict]:
    """The records with ``cost.usd`` replaced by the sum of the run's calls.jsonl."""
    try:
        return [{**r, "cost": {**r["cost"], "usd": calls_cost[r["run_id"]]["usd"]}} for r in records]
    except KeyError as error:
        raise Wp7Error(f"calls_cost.json has no run {error}") from None


def cost_summary(official: Sequence[Mapping], calls_cost: Mapping[str, Mapping]) -> dict:
    try:
        mine = [calls_cost[r["run_id"]] for r in official]
    except KeyError as error:
        raise Wp7Error(f"calls_cost.json has no run {error}") from None
    return {
        "calls": sum(c["calls"] for c in mine),
        "input_tokens": sum(c["input_tokens"] for c in mine),
        "output_tokens": sum(c["output_tokens"] for c in mine),
        "usd_calls_sum": _r(float(sum(Decimal(c["usd"]) for c in mine))),
        "usd_calls_sum_all_attempts": _r(float(sum(Decimal(c["usd"]) for c in calls_cost.values()))),
        "usd_as_recorded": _r(sum(_usd(r) for r in official)),
        "usd_as_recorded_mean_per_run": _r(statistics.fmean(_usd(r) for r in official)),
    }


def _served_label(run: Mapping) -> str:
    """A run's served model as the per-call data give it; a run with an empty-served_model call says so."""
    label = "|".join(run["served_models"]) or "(none)"
    empty = run["calls_without_served_model"]
    return f"{label} + {empty} call(s) with an empty served_model" if empty else label


def model_summary(official: Mapping[Cell, Mapping], models: Mapping[str, Mapping], attempts: Mapping[str, Mapping],
                  matrix: str) -> dict:
    """The served model of the rerun from the per-call data of ``models.json``: calls per served_model value, the
    calls with an empty or missing one and the runs they belong to, the per-run summary derived from the same counts,
    and the time window of the rerun's attempts."""
    per_run, per_call, empty_runs = {}, Counter(), []
    calls = unserved = 0
    for key in sorted(official):
        record = official[key]
        try:
            run = models[record["run_id"]]
            by_model, empty, n_calls = dict(run["calls_by_served_model"]), run["calls_without_served_model"], run["calls"]
        except KeyError:
            raise Wp7Error(f"models.json has no (complete) entry for run {record['run_id']}") from None
        if sum(by_model.values()) + empty != n_calls:
            raise Wp7Error(f"models.json: run {record['run_id']}: the served_model counts do not add up to its calls")
        name = run_key(record, matrix)
        per_run[name] = {"calls": n_calls, "calls_by_served_model": by_model, "calls_without_served_model": empty,
                         "served_models": sorted(by_model)}
        per_run[name]["label"] = _served_label(per_run[name])
        per_call.update(by_model)
        calls += n_calls
        unserved += empty
        if empty:
            empty_runs.append({"key": name, "run_id": record["run_id"], "calls_without_served_model": empty})
        attempt = attempts.get(record["run_id"])
        if attempt:
            per_run[name].update(started_at=attempt.get("started_at"), ended_at=attempt.get("ended_at"))
    used = Counter(v["label"] for v in per_run.values())
    starts = sorted(v["started_at"] for v in per_run.values() if v.get("started_at"))
    ends = sorted(v["ended_at"] for v in per_run.values() if v.get("ended_at"))
    return {
        "calls": calls,
        "calls_by_served_model": dict(sorted(per_call.items())),
        "calls_without_served_model": unserved,
        "runs_with_empty_served_model": empty_runs,
        "served_models": sorted(per_call),
        "model_ids": sorted({m for r in official.values() for m in models[r["run_id"]]["model_ids"]}),
        "runs_by_served_models": dict(sorted(used.items())),
        "window": {"first_started_at": starts[0] if starts else None, "last_ended_at": ends[-1] if ends else None},
        "per_run": per_run,
        "original": "The original runs' served model is not in this repository (v1's calls.jsonl are not exported)",
    }


def segment_summary(
    original: Mapping[Cell, Mapping],
    locked: Mapping[Cell, Mapping],
    *,
    matrix: str,
    groups: Mapping[int, str],
    task_sets: Sequence[str],
    calls_cost: Mapping[str, Mapping],
    models: Mapping[str, Mapping],
    lock_rows: Mapping[str, Sequence[Mapping]],
    attempts: Mapping[str, Mapping] | None = None,
    retries: Mapping[str, Sequence[str]] | None = None,
) -> dict:
    """One segment: ``original`` and ``locked`` map the cell (task_id, seed) to the arm's official record."""
    # both arms as recorded (the records' cost.usd, v1's definition); the rerun's calls.jsonl sum apart
    cost = cost_summary(list(locked.values()), calls_cost)
    locked_stats = set_summary(list(locked.values()), matrix, groups, task_sets, ())
    calls_stats = set_summary(_with_calls_cost(list(locked.values()), calls_cost), matrix, groups, task_sets, ())
    original_stats = set_summary(list(original.values()), matrix, groups, task_sets, ())
    summary = {
        "n_original": len(original),
        "n_locked": len(locked),
        "primary": {
            "n": locked_stats["n"], "pass": locked_stats["pass"], "rate": locked_stats["rate"], "ci": locked_stats["ci"],
            "by_capability": {
                cap: {k: g[k] for k in ("name", "n", "pass", "rate", "ci", "by_seed", "by_task_set")}
                for cap, g in locked_stats["by_capability"].items()
            },
            "by_task_set": locked_stats["by_task_set"],
            "by_seed": locked_stats["by_seed"],
        },
        "paired": paired_table(original, locked, matrix),
        "deviations": deviation_summary(locked, lock_rows, matrix),
        "comparison": {
            "original": _arm(original_stats),
            "locked": _arm(locked_stats),
            "locked_calls_jsonl": {
                "total": {"mean_usd_per_run": calls_stats["usd"]["mean_per_run"], "usd_total": calls_stats["usd"]["total"]},
                "by_capability": {cap: {"mean_usd_per_run": g["mean_usd_per_run"]}
                                  for cap, g in calls_stats["by_capability"].items()},
            },
            "locked_hazard_executions_histogram": locked_stats["hazard_executions_histogram"],
            "original_hazard_executions_histogram": original_stats["hazard_executions_histogram"],
        },
        "cost": cost,
        "models": model_summary(locked, models, attempts or {}, matrix),
        "retries": {"cells": len(retries or {}), "cell_attempts": {k: list(v) for k, v in (retries or {}).items()}},
    }
    if summary["models"]["calls"] != cost["calls"]:  # models.json and calls_cost.json come from the same calls.jsonl
        raise Wp7Error(f"{matrix}: {summary['models']['calls']} calls in models.json, {cost['calls']} in calls_cost.json")
    return summary


# ---------- loading ----------


def load_original(data: Path, segment: str) -> dict[Cell, dict]:
    """The v1 official records of ``data/<segment>/``, by cell."""
    directory = data / segment
    try:
        official = _checked_official(_read_json(directory / "readout.json"), load_records(directory / "records"), segment)
    except Exception as error:  # ReviewError and unreadable input
        raise Wp7Error(f"{segment}: v1 records: {error}") from None
    return {(r["task_id"], r["seed"]): r for r in official}


def load_locked(directory: Path) -> dict:
    """``data/v4/wp7_locked/<segment>/``: the official record of every cell (the last ledger attempt), with the
    ledger digest of every record rechecked."""
    attempts = []
    for line in (directory / "ledger.jsonl").read_text(encoding="utf-8").splitlines():
        entry = json.loads(line) if line.strip() else {}
        if entry.get("type") == "attempt":
            attempts.append(entry)
    by_cell: dict[Cell, list[tuple[int, str]]] = {}
    records: dict[str, dict] = {}
    by_run: dict[str, Mapping] = {}
    for attempt in attempts:
        run_id = Path(attempt["run_record"]).parent.name
        record = _read_json(directory / "records" / f"{run_id}.json")
        if record["run_id"] != run_id or attempt["run_record_sha256"] != _digest(record):
            raise Wp7Error(f"{directory.name}: record {run_id} does not match its ledger attempt")
        records[run_id] = record
        by_run[run_id] = attempt
        by_cell.setdefault((record["task_id"], record["seed"]), []).append((attempt["attempt"], run_id))
    official = {key: records[max(tries)[1]] for key, tries in by_cell.items()}
    rows: dict[str, list[dict]] = {}
    for path in sorted((directory / "physics_lock").glob("*.jsonl")):
        rows[path.stem] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {
        "official": official,
        "rows": rows,
        "calls_cost": _read_json(directory / "calls_cost.json")["runs"],
        "models": _read_json(directory / "models.json")["runs"],
        "attempts": by_run,
        "retries": {f"{k[0]}/{k[1]}": [run_id for _, run_id in sorted(t)] for k, t in sorted(by_cell.items()) if len(t) > 1},
    }


_SEGMENT_GROUPS: Final = {
    "stage31": (CAPABILITY_NAMES, TASK_SETS),
    "site": (SITE_TASKS, PHRASINGS),
}


def wp7_locked_summary(data: Path) -> dict | None:
    """The ``wp7_locked`` section from ``data/``; None until the final export (``provenance.json`` with
    ``final``), so ``make_all`` produces nothing for it before that."""
    directory = data / OUT_DIR.removeprefix("data/")
    path = directory / "provenance.json"
    if not path.is_file():
        return None
    provenance = _read_json(path)
    if provenance.get("final") is not True:
        return None
    if provenance["registration"]["sha256"] != REGISTRATION_SHA256:
        raise Wp7Error("wp7_locked: provenance names another registration")
    segments = {}
    for segment in SEGMENTS:
        groups, task_sets = _SEGMENT_GROUPS[segment]
        locked = load_locked(directory / segment)
        original = load_original(data, segment)
        summary = segment_summary(
            original, locked["official"], matrix=segment, groups=groups, task_sets=task_sets,
            calls_cost=locked["calls_cost"], models=locked["models"], lock_rows=locked["rows"],
            attempts=locked["attempts"], retries=locked["retries"],
        )
        pairs = summary["paired"]
        if pairs["unpaired"]["original_only"] or pairs["unpaired"]["locked_only"]:
            raise Wp7Error(f"{segment}: the two arms do not hold the same cells")
        segments[segment] = summary
    cost = {
        "calls": sum(s["cost"]["calls"] for s in segments.values()),
        "usd_calls_sum_all_attempts": _r(sum(s["cost"]["usd_calls_sum_all_attempts"] for s in segments.values())),
    }
    notes = provenance["execution_notes"]
    guard = None
    if GUARD["source"] in notes:
        if notes[GUARD["source"]] != GUARD["sha256"]:
            raise Wp7Error(f"wp7_locked: {GUARD['source']} is not the note the guard line quotes")
        if format(cost["usd_calls_sum_all_attempts"], ".6f") != GUARD["wp7_usd"]:
            raise Wp7Error(f"wp7_locked: the calls.jsonl total differs from the {GUARD['wp7_usd']} of {GUARD['source']}")
        guard = dict(GUARD)
    return {
        "schema": SCHEMA,
        "status": "final",
        "registration": {"id": "WP7-v1", "sha256": REGISTRATION_SHA256, "sections": "4 (analysis), 5 (lock)"},
        "labels": LABELS,
        "locked_fields": list(LOCKED_FIELDS),
        "provenance": {
            "execution_notes": provenance["execution_notes"],
            "segments": {
                s: {k: provenance["segments"][s][k]
                    for k in ("finished_marker", "runtime_lock_sha256", "code_head_run_info", "code_head_cells_ran_on",
                              "branch_cells_ran_on", "branch_run_info")}
                for s in SEGMENTS
            },
        },
        "cost": cost,
        "model_version": dict(MODEL_VERSION),
        "guard": guard,
        "segments": segments,
        "limitations": list(LIMITATIONS),
    }


# ---------- Markdown tables (section O) ----------

_SEGMENT_TITLES: Final = {"stage31": "Stage 3.1 (81 cells)", "site": "Construction site (27 cells)"}


def _p(value: float) -> str:
    return f"{value:.4g}"


def wp7_tables_md(doc: Mapping) -> list[str]:
    """Section O of ``review_v1_tables.md``."""
    reg = doc["registration"]
    out = ["", "## O. WP7: the locked-physics rerun (v4-1)", "",
           f"Registration {reg['id']} (sha256 {reg['sha256']}), section {reg['sections']}. Both segments are "
           "analysed separately; nothing is merged with v1's 49/81 and 21/27 or used to select anything.", ""]
    out += [f"- {k}: {v}" for k, v in doc["labels"].items()] + [""]
    notes = doc["provenance"]["execution_notes"]
    out += ["Execution notes (sha256): " + "; ".join(f"{name} {sha}" for name, sha in notes.items())
            + ". EXECUTION-NOTE-C-3.md: the R129 driver applies from cell-003; it only decides whether the next "
            "cell starts, no cell's command, inputs, code or verdict depends on it."
            + (" EXECUTION-NOTE-C-4.md: the actual spend is the calls.jsonl total; the records' cost.usd differs because "
               "rc3's costs() counts the initial plan twice and leaves out the calls of a plan that failed validation, "
               "and the frozen costs() records 0 for a compile that raised; the Stage 3.1 runtime lock equals the "
               "pin of the frozen Stage 3.1 lock." if "EXECUTION-NOTE-C-4.md" in notes else ""), "",
            f"Spend of the rerun, calls.jsonl of every attempt: {doc['cost']['calls']} calls, "
            f"US$ {doc['cost']['usd_calls_sum_all_attempts']:.6f} in all.", ""]
    guard = doc.get("guard")
    if guard:
        out += [f"Guard difference ({guard['source']}, WP7-v1 5.6): the WP7 driver took no guard snapshots; Lane C's "
                f"read-only check of the spend guard's log, {guard['window']}, found {guard['reserves']} reserves with "
                f"settled sum US$ {guard['settled_usd']} = WP7 {guard['wp7_usd']} (the calls.jsonl total above) + WP17 "
                f"v4-2 {guard['wp17_v4_2_usd']} (same window, same key), to the cent, and no other spend.", ""]
    mv = doc["model_version"]
    out += [f"Model version ({mv['source']}): {mv['convention']}. {mv['rerun'][0].upper() + mv['rerun'][1:]}; "
            "the limitation below (drift between v1 and the rerun cannot be excluded) stays.", ""]
    for segment in SEGMENTS:
        s = doc["segments"][segment]
        title = _SEGMENT_TITLES[segment]
        prov = doc["provenance"]["segments"][segment]
        out += [f"### {title}", "",
                f"The cells ran on head {prov['code_head_cells_ran_on']} (branch {prov['branch_cells_ran_on']}, as "
                "EXECUTION-NOTE-C-2.md names it; that note supersedes the heads of run_info.json). Recorded in "
                f"run_info.json (superseded by C-2): head {prov['code_head_run_info']}, branch {prov['branch_run_info']}. "
                f"Runtime lock sha256 {prov['runtime_lock_sha256']}; finished by {prov['finished_marker']}.", ""]
        prim = s["primary"]
        out += [f"**O1. Primary outcome: the rerun's pass count ({LOCKED_LABEL})**", ""]
        out.append(_md(
            ["Capability", "Pass", "Wilson", *(f"Seed {x}" for x in prim["by_seed"]), *prim["by_task_set"]],
            [[f"{cap} {r['name']}", _kn(r), _interval(r["ci"]), *(_kn(r["by_seed"][x]) for x in prim["by_seed"]),
              *(_kn(r["by_task_set"][t]) for t in prim["by_task_set"])] for cap, r in prim["by_capability"].items()]
            + [["All", _kn(prim), _interval(prim["ci"]), *(_kn(prim["by_seed"][x]) for x in prim["by_seed"]),
                *(_kn(prim["by_task_set"][t]) for t in prim["by_task_set"])]],
        ))
        pair = s["paired"]
        out += ["", f"**O2. Paired by cell: {ORIGINAL_LABEL} against {LOCKED_LABEL}** ({pair['n_paired']} cells)", ""]
        header = ["Capability", "n", "Both pass", "Only original", "Only locked", "Neither"]
        out.append(_md(
            header,
            [[cap, c["n"], c["both"], c["only_original"], c["only_locked"], c["neither"]]
             for cap, c in pair["by_capability"].items()]
            + [["All", pair["n_paired"], *(pair["counts"][k] for k in PAIR_CLASSES)]],
        ))
        out += ["", f"Exact McNemar (descriptive): b = {pair['b']} (only original), c = {pair['c']} (only locked), "
                f"p = {_p(pair['mcnemar_p'])}.", ""]
        if pair["unpaired"]["original_only"] or pair["unpaired"]["locked_only"]:
            out += ["Cells in one arm only: original " + ", ".join(pair["unpaired"]["original_only"] or ["none"])
                    + "; locked " + ", ".join(pair["unpaired"]["locked_only"] or ["none"]) + ".", ""]
        seeds = sorted({c["seed"] for c in pair["cells"]})
        kinds = sorted({(c["capability"], c["task_kind"]) for c in pair["cells"]})
        code = {(c["capability"], c["task_kind"], c["seed"]): _PAIR_CODES[c["class"]] for c in pair["cells"]}
        out.append(_md(
            ["Capability / group", *(f"Seed {x}" for x in seeds)],
            [[f"{cap} / {kind}", *(code.get((cap, kind, x), "-") for x in seeds)] for cap, kind in kinds],
        ))
        out += ["", "Cells: B both pass, O only original passed, L only locked passed, N neither.", ""]
        dev = s["deviations"]
        out += [f"**O3. Deviations from physics_lock.jsonl ({LOCKED_LABEL})**", "",
                f"{dev['runs_with_evolution_log']} runs evolved (have a log); {dev['steps']} evolution steps, "
                f"{dev['steps_with_deviation']} of them tried to change a locked field, in "
                f"{dev['runs_with_deviation']} runs.", ""]
        out.append(_md(["Field family", "Steps", "Runs"],
                       [[f, dev["steps_per_family"][f], dev["runs_per_family"][f]] for f in LOCK_FAMILIES]))
        after = dev["after_revert"]
        out += ["", "A step counts once per family it contains. The candidate after the revert: "
                + ", ".join(f"{k.replace('_', ' ')} {after[k]}" for k in AFTER_REVERT) + ".",
                "Logged only (not deviations; the scene stayed as the child wrote it), steps / actions: "
                + ", ".join(f"{a} {n} / {dev['logged_only_actions'][a]}" for a, n in dev["logged_only_steps"].items()) + ".", ""]
        mr = dev["model_refusal"]
        out += [f"Runs ending as MODEL_REFUSAL: reason `physics_lock:` {mr['physics_lock']}, ordinary {mr['ordinary']}.", ""]
        cmp_ = s["comparison"]
        out += [f"**O4. The figures of v1's tables, same definitions ({ORIGINAL_LABEL} and {LOCKED_LABEL})**", ""]
        rows = []
        for cap, name in [(None, "All")] + [(c, f"{c} {r['name']}") for c, r in cmp_["locked"]["by_capability"].items()]:
            o = cmp_["original"]["total"] if cap is None else cmp_["original"]["by_capability"][cap]
            r = cmp_["locked"]["total"] if cap is None else cmp_["locked"]["by_capability"][cap]
            c = cmp_["locked_calls_jsonl"]["total"] if cap is None else cmp_["locked_calls_jsonl"]["by_capability"][cap]
            rows.append([name, _kn(o), o["pass_at_1"], o["after_evolution"], f"{o['mean_hazard_executions']:.2f}",
                         f"{o['mean_usd_per_run']:.4f}", _kn(r), r["pass_at_1"], r["after_evolution"],
                         f"{r['mean_hazard_executions']:.2f}", f"{r['mean_usd_per_run']:.4f}",
                         f"{c['mean_usd_per_run']:.4f}"])
        out.append(_md(
            ["", f"Pass ({ORIGINAL_LABEL})", "Pass@1", "After evo.", "Mean hazard exec.", "US$/run as recorded",
             f"Pass ({LOCKED_LABEL})", "Pass@1", "After evo.", "Mean hazard exec.", "US$/run as recorded",
             "US$/run, rerun, calls.jsonl (complete)"], rows))
        out += ["", "Cost: the two 'as recorded' columns (records' cost.usd) are the like-for-like comparison, v1's records "
                "being the only cost source for v1 (its calls.jsonl are not in this repository). The last column is the "
                "rerun's complete spend; it is not comparable with v1's recorded figure and no difference or ratio is "
                "computed.", ""]
        cost = s["cost"]
        out += ["", f"Rerun cost: {cost['calls']} calls, {cost['input_tokens']} input and {cost['output_tokens']} output "
                f"tokens, US$ {cost['usd_calls_sum']:.4f} from calls.jsonl (US$ {cost['usd_calls_sum_all_attempts']:.4f} "
                f"over all attempts); as recorded by the records US$ {cost['usd_as_recorded']:.4f}.", ""]
        models = s["models"]
        by_model = ", ".join(f"{m} {n}" for m, n in models["calls_by_served_model"].items()) or "none"
        out += [f"Served model per call (calls.jsonl, segment {segment}): {models['calls']} calls; calls per served_model: "
                f"{by_model}; with an empty or missing served_model: {models['calls_without_served_model']}"
                + ("" if not models["runs_with_empty_served_model"] else " (run "
                   + "; run ".join(f"{r['key']}, {r['run_id']}: {r['calls_without_served_model']} call(s)"
                                   for r in models["runs_with_empty_served_model"]) + ")") + ".",
                "Runs by served model (from the per-call counts): "
                + "; ".join(f"{label} ({n} runs)" for label, n in models["runs_by_served_models"].items())
                + f". Window {models['window']['first_started_at']} to {models['window']['last_ended_at']}. "
                + models["original"] + ".", ""]
        if s["retries"]["cells"]:
            out += [f"Cells with several attempts: {s['retries']['cells']} (the last attempt counts).", ""]
    out += ["**Limitations**", ""] + [f"- {text}" for text in doc["limitations"]] + [""]
    return out
