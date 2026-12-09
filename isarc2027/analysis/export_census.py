"""Exporter (task D-1): the fault census of ``data/v4/census/RULES.md`` into ``data/v4/census/census.json``.

Reads the run directories of five batches read-only and classifies every run with ``analysis.census`` (rules 1-7 and
the eval_v4 cross-check).  No directory tree is walked:

* ``original``: the Stage 3.1 run root and the site run root, each listed one level deep (RULES.md section 0); the
  attempt the batch counts is the one ``data/{stage31,site}/readout.json`` ``cells[*].record`` names, every other
  directory is ``superseded`` (by the counted run of the same ``task_id`` and ``seed``);
* ``wp7_locked``: the run ids are the file names of ``data/v4/wp7_locked/{stage31,site}/records/*.json``;
* ``wp6``: ``data/v4/wp6/rows.json`` ``rows[*]`` (``experiment``, ``run_id``; ``counted`` false would be superseded);
* ``wp17_s58``: ``data/v4/wp17_s58/runs.json`` ``runs[*].run_id``;
* ``wp17_s2``: ``data/v4/wp17_s2/rows.json`` ``rows[*]`` (as WP6).

Smoke runs are in no index and are not read.  The eval_v4 result files are joined per batch (section 3):

* ``original``: ``data/v4/eval_v4_dev_v1_0/verdicts.json`` ``rows[*]`` (``run_id``, ``role``, ``exec_index``,
  ``json_sha256``) -> ``<run_id>__<role>__<exec_index>.json`` of eval_v4 dev v1.0;
* ``wp7_locked``: eval_v4 v1.1 ``wp7-locked/RUNS.SHA256SUMS`` (no repository export of these results exists);
* ``wp6``: ``data/v4/wp6/eval_v4.json`` ``runs[*]`` (``file``, ``sha256``) under eval_v4 v1.2 ``wp6-rerun``;
* ``wp17_s58``: ``data/v4/wp17_eval_v4/results.json`` ``results[*]`` (``file``, ``file_sha256``) under v1.2 ``wp17-s58``;
* ``wp17_s2``: ``data/v4/wp17_s2/eval_v4.json`` ``runs[*]`` (``file``, ``sha256``) under v1.3 ``wp17s2``.

Every result file is checked against the index's sha256 before it is read.  The machine paths of the roots are only
this module's defaults (``ROOTS_DEFAULT``, overridable on the command line); the committed JSON names batches, run
ids, segment names and index files only.

    uv run python -m analysis.export_census [--root DIR] [--<root name> DIR ...] [--check]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from analysis import census as C
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry
from eval_v4.evidence import EvidenceError, MissingEvidence, read_job

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OUTPUT: Final = "data/v4/census/census.json"
BATCHES: Final = ("original", "wp7_locked", "wp6", "wp17_s58", "wp17_s2")

# The run and eval_v4 roots (machine configuration; never written to the committed JSON)
ROOTS_DEFAULT: Final = {
    "original_stage31": Path("/data/scenelab-stage31/runs/benchmark/runs"),
    "original_site": Path("/mnt/cold/scenelab-isarc27/site/raw/runs"),
    "wp7_locked": Path("/mnt/cold/scenelab-isarc27/v4/wp7-locked"),
    "wp6": Path("/mnt/cold/scenelab-isarc27/v4/wp6-rerun"),
    "wp17_s58": Path("/mnt/cold/scenelab-isarc27/v4/wp17-s58"),
    "wp17_s2": Path("/mnt/cold/scenelab-isarc27/v4/wp17-s2"),
    "eval_original": Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/runs"),
    "eval_wp7_locked": Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1/wp7-locked"),
    "eval_wp6": Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2/wp6-rerun"),
    "eval_wp17_s58": Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2/wp17-s58"),
    "eval_wp17_s2": Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.3/wp17s2"),
}

# Which file and key of the repository lists each batch's runs (RULES.md section 0: a lookup, named in the header)
RUN_INDEX: Final = {
    "original": {"directories": "<Stage 3.1 run root>/* and <site run root>/* (one level)",
                 "counted": "data/stage31/readout.json cells[*].record, data/site/readout.json cells[*].record",
                 "cross_check": "eval_v4/defaults/devset_run_ids.json run_ids"},
    "wp7_locked": {"directories": "data/v4/wp7_locked/{stage31,site}/records/*.json (file name = run_id)"},
    "wp6": {"directories": "data/v4/wp6/rows.json rows[*].{experiment,run_id}", "counted": "rows[*].counted"},
    "wp17_s58": {"directories": "data/v4/wp17_s58/runs.json runs[*].run_id"},
    "wp17_s2": {"directories": "data/v4/wp17_s2/rows.json rows[*].{experiment,run_id}",
                "counted": "rows[*].counted"},
}
EVAL_INDEX: Final = {
    "original": {"index": "data/v4/eval_v4_dev_v1_0/verdicts.json rows[*] (run_id, role, exec_index, json_sha256)",
                 "results": "eval_v4 dev v1.0 runs/<run_id>__<role>__<exec_index>.json"},
    "wp7_locked": {"index": "eval_v4 v1.1 wp7-locked RUNS.SHA256SUMS",
                   "results": "eval_v4 v1.1 wp7-locked/{stage31,site}/runs/<run_id>__<role>__<index>.json"},
    "wp6": {"index": "data/v4/wp6/eval_v4.json runs[*] (file, sha256)", "results": "eval_v4 v1.2 wp6-rerun/<file>"},
    "wp17_s58": {"index": "data/v4/wp17_eval_v4/results.json results[*] (file, file_sha256)",
                 "results": "eval_v4 v1.2 wp17-s58/<file>"},
    "wp17_s2": {"index": "data/v4/wp17_s2/eval_v4.json runs[*] (file, sha256)",
                "results": "eval_v4 v1.3 wp17s2/<file>"},
}
# The census brief's expected number of run directories per batch, and why the census finds fewer where it does
EXPECTED_DIRECTORIES: Final = {"original": 109, "wp7_locked": 108, "wp6": 30, "wp17_s58": 42, "wp17_s2": 22}
EXPECTED_DIFFERENCE: Final = {
    "wp6": "3 smoke runs are not counted (they are in no index, RULES.md section 0)",
    "wp17_s2": "1 smoke run is not counted (it is in no index, RULES.md section 0)",
}
MANIFEST: Final = "data/MANIFEST.json"


class ExportError(RuntimeError):
    pass


@dataclasses.dataclass
class RunRef:
    batch: str
    segment: str
    run_id: str
    directory: Path
    counted: bool | None = None  # None: decided from the record (original batch)


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---- run lists ---------------------------------------------------------------------------------------------

def original_runs(root: Path, roots: Mapping[str, Path]) -> list[RunRef]:
    counted = set()
    for seg in ("stage31", "site"):
        for cell in _json(root / f"data/{seg}/readout.json")["cells"]:
            counted.add(Path(cell["record"]).parent.name)
    refs = []
    for seg, key in (("stage31", "original_stage31"), ("site", "original_site")):
        for d in sorted(p for p in roots[key].iterdir() if p.is_dir()):
            refs.append(RunRef("original", seg, d.name, d, d.name in counted))
    names = {r.run_id for r in refs}
    if not counted <= names:
        raise ExportError(f"original: readout names runs with no directory: {sorted(counted - names)}")
    return refs


def wp7_runs(root: Path, roots: Mapping[str, Path]) -> list[RunRef]:
    refs = []
    for seg in ("stage31", "site"):
        for f in sorted((root / f"data/v4/wp7_locked/{seg}/records").glob("*.json")):
            refs.append(RunRef("wp7_locked", seg, f.stem, roots["wp7_locked"] / seg / "raw/runs" / f.stem, True))
    return refs


def rows_runs(root: Path, roots: Mapping[str, Path], batch: str, index: str) -> list[RunRef]:
    refs = []
    for row in _json(root / index)["rows"]:
        seg = row["experiment"]
        refs.append(RunRef(batch, seg, row["run_id"], roots[batch] / seg / "raw/runs" / row["run_id"],
                           row.get("counted") is not False))
    return refs


def s58_runs(root: Path, roots: Mapping[str, Path]) -> list[RunRef]:
    return [RunRef("wp17_s58", "site", r["run_id"], roots["wp17_s58"] / "raw/runs" / r["run_id"], True)
            for r in _json(root / "data/v4/wp17_s58/runs.json")["runs"]]


def all_runs(root: Path, roots: Mapping[str, Path]) -> list[RunRef]:
    return (original_runs(root, roots) + wp7_runs(root, roots)
            + rows_runs(root, roots, "wp6", "data/v4/wp6/rows.json") + s58_runs(root, roots)
            + rows_runs(root, roots, "wp17_s2", "data/v4/wp17_s2/rows.json"))


# ---- eval_v4 indexes ---------------------------------------------------------------------------------------

def _parse_name(name: str) -> tuple[str, str, int]:
    stem = name[:-len(".json")] if name.endswith(".json") else name
    run_id, role, index = stem.split("__")
    return run_id, role, int(index)


def eval_index(root: Path, roots: Mapping[str, Path], batch: str) -> dict[str, dict[str, list[dict]]]:
    """run_id -> role -> [{file (relative to the batch's eval root), sha256, path}]."""
    entries: list[tuple[str, str]] = []  # (relative file, sha256)
    if batch == "original":
        for row in _json(root / "data/v4/eval_v4_dev_v1_0/verdicts.json")["rows"]:
            entries.append((f"{row['run_id']}__{row['role']}__{row['exec_index']}.json", row["json_sha256"]))
    elif batch == "wp7_locked":
        sums = roots["eval_wp7_locked"] / "RUNS.SHA256SUMS"
        for line in sums.read_text(encoding="utf-8").splitlines():
            if line.strip():
                sha, rel = line.split(None, 1)
                entries.append((rel.strip().removeprefix("./"), sha))
    elif batch == "wp6":
        entries = [(r["file"], r["sha256"]) for r in _json(root / "data/v4/wp6/eval_v4.json")["runs"]]
    elif batch == "wp17_s58":
        entries = [(r["file"], r["file_sha256"]) for r in _json(root / "data/v4/wp17_eval_v4/results.json")["results"]]
    elif batch == "wp17_s2":
        entries = [(r["file"], r["sha256"]) for r in _json(root / "data/v4/wp17_s2/eval_v4.json")["runs"]]
    base = roots[f"eval_{batch}"]
    out: dict[str, dict[str, list[dict]]] = {}
    for rel, sha in entries:
        run_id, role, index = _parse_name(Path(rel).name)
        out.setdefault(run_id, {}).setdefault(role, []).append(
            {"file": rel, "sha256": sha, "index": index, "path": base / rel})
    return out


def load_results(by_role: Mapping[str, list[dict]] | None) -> tuple[dict[str, Any], dict, str | None]:
    """(role -> result doc for gen0 / selected, bookkeeping, reason when none is usable)."""
    if not by_role:
        return {}, {}, "no eval_v4 result listed for the run"
    role, items = C.pick_result({r: by_role[r] for r in C.ROLE_ORDER if r in by_role})
    if role is None:
        return {}, {"roles_listed": sorted(by_role)}, f"no gen0 or selected result (listed: {sorted(by_role)})"
    items = sorted(items, key=lambda i: i["index"])
    item = items[0]
    info = {"role": role, "file": item["file"], "sha256": item["sha256"], "roles_listed": sorted(by_role),
            "files_of_role": len(items)}
    try:
        raw = item["path"].read_bytes()
    except OSError:
        return {}, info, "eval_v4 result file not readable"
    if C.sha256_bytes(raw) != item["sha256"]:
        return {}, info, "eval_v4 result file sha256 differs from the index"
    return {role: json.loads(raw)}, info, None


# ---- one run directory -------------------------------------------------------------------------------------

def _jsonl(path: Path) -> list[dict]:
    return C.parse_jsonl(path.read_text(encoding="utf-8")) if path.is_file() else []


def read_run(ref: RunRef) -> dict:
    d = ref.directory
    record = _json(d / "record.json")
    pipe = d / "evidence/pipeline"
    job, job_error = None, None
    try:
        job, _ = read_job(d / "evidence/execution-0")
    except MissingEvidence:
        job_error = "absent"
    except EvidenceError as error:
        job_error = f"{type(error).__name__}: {str(error).replace(str(d), '<run>')}"
    missing = [f for f in ("calls.jsonl", "io.jsonl", "model-io-cache.jsonl") if not (pipe / f).is_file()]
    return {"record": record, "io": _jsonl(pipe / "io.jsonl"), "calls": _jsonl(pipe / "calls.jsonl"),
            "cache": _jsonl(pipe / "model-io-cache.jsonl"), "job": job, "job_error": job_error,
            "missing_files": missing}


def _exec0_dir_name(record: Mapping) -> str | None:
    ex = record.get("executions") or []
    if not ex or not isinstance(ex[0], Mapping) or not isinstance(ex[0].get("evidence_dir"), str):
        return None
    return Path(ex[0]["evidence_dir"]).name


# ---- the document ------------------------------------------------------------------------------------------

def build(root: Path, roots: Mapping[str, Path]) -> dict:
    constants = C.load_constants(root)
    refs = all_runs(root, roots)
    evals = {b: eval_index(root, roots, b) for b in BATCHES}
    rows, independence = [], []
    kinds0 = dict.fromkeys(C.NOT_SINGLE_OBJECT_KINDS, 0)
    planner_counts = {b: {"planner_lines": 0, "planner_lines_not_single_object": 0,
                          "planner_lines_by_kind": dict(kinds0), "planner_entries": 0,
                          "planner_entries_not_single_object": 0, "planner_entries_by_kind": dict(kinds0)}
                      for b in BATCHES}
    for ref in refs:
        data = read_run(ref)
        record = data["record"]
        if record.get("run_id") != ref.run_id:
            raise ExportError(f"{ref.batch}/{ref.run_id}: record.json run_id {record.get('run_id')!r}")
        results, info, missing = load_results(evals[ref.batch].get(ref.run_id))
        row = C.classify_run(record, data["io"], data["calls"], data["job"], constants, job_error=data["job_error"],
                             eval_results=results, eval_missing=missing)
        row = {"batch": ref.batch, "segment": ref.segment, **row, "superseded": not ref.counted,
               "superseded_by": None, "eval_v4": {**info, "missing": missing},
               "missing_pipeline_files": data["missing_files"],
               "executions0_evidence_dir": _exec0_dir_name(record)}
        rows.append(row)
        independence.append({"batch": ref.batch, "run_id": ref.run_id,
                             **C.independence_inputs(data["io"], data["calls"], data["cache"])})
        pc = planner_counts[ref.batch]
        calls = C.calls_by_seq(data["calls"])
        for line in data["io"]:
            if line.get("role") == "planner":
                pc["planner_lines"] += 1
                kind = C.not_single_object_kind(line.get("output"), calls.get(line.get("seq")))
                if kind is not None:
                    pc["planner_lines_not_single_object"] += 1
                    pc["planner_lines_by_kind"][kind] += 1
        if row["planner_entry"]:
            pc["planner_entries"] += 1
            if row["planner_reply_kind"] is not None:
                pc["planner_entries_not_single_object"] += 1
                pc["planner_entries_by_kind"][row["planner_reply_kind"]] += 1
    # superseded_by: the counted run of the same (batch, task_id, seed)
    live = {}
    for row in rows:
        if not row["superseded"]:
            key = (row["batch"], row["task_id"], row["seed"])
            if key in live:
                raise ExportError(f"two counted runs of {key}: {live[key]}, {row['run_id']}")
            live[key] = row["run_id"]
    for row in rows:
        if row["superseded"]:
            row["superseded_by"] = live.get((row["batch"], row["task_id"], row["seed"]))
    order = {b: i for i, b in enumerate(BATCHES)}
    rows.sort(key=lambda r: (order[r["batch"]], r["run_id"]))
    independence.sort(key=lambda r: (order[r["batch"]], r["run_id"]))

    devset = set(_json(root / "eval_v4/defaults/devset_run_ids.json")["run_ids"])
    original_ids = {r["run_id"] for r in rows if r["batch"] == "original"}
    batches = {}
    for b in BATCHES:
        br = [r for r in rows if r["batch"] == b]
        batches[b] = {"directories": len(br), "expected_by_brief": EXPECTED_DIRECTORIES[b],
                      "found_minus_expected": len(br) - EXPECTED_DIRECTORIES[b],
                      "difference_explained": EXPECTED_DIFFERENCE.get(b),
                      "by_segment": {s: sum(r["segment"] == s for r in br) for s in sorted({r["segment"] for r in br})},
                      "superseded": sorted(r["run_id"] for r in br if r["superseded"]),
                      "run_index": RUN_INDEX[b], "eval_v4": EVAL_INDEX[b]}
    batches["original"]["devset_run_ids_equal"] = original_ids == devset
    disagreements, unreadable, renamed = [], [], []
    for r in rows:
        for rule, c in r["cross_check"].items():
            if c["status"] == "disagree":
                disagreements.append({"batch": r["batch"], "run_id": r["run_id"], "task_id": r["task_id"],
                                      "seed": r["seed"], "superseded": r["superseded"], "rule": rule,
                                      "rule_result": _rule_side(r[rule]), "eval_v4": {
                                          "role": c["role"], "check_id": c["check_id"], "flag": c["eval_v4_flag"],
                                          "rows": c["eval_v4_rows"]},
                                      "family_base_scene": r.get("family_base_scene")})
        if r.get("deck_renamed"):
            deck = r["rule5"]["bodies"]["counter"]
            renamed.append({"batch": r["batch"], "run_id": r["run_id"], "task_id": r["task_id"], "seed": r["seed"],
                            "superseded": r["superseded"], "deck_body_id": deck["body_id"],
                            "deck_top_m": deck["top_m"], "deck_out_of_range": deck["out_of_range"],
                            "rule5_A3": {"status": r["rule5"]["status"], "hit": r["rule5"]["hit"],
                                         "out": r["rule5"]["out"]},
                            "rule5_original_id": r["rule5"]["deck_reading_original_id"],
                            "rule3_hit": r["rule3"]["hit"], "rule3_reasons": r["rule3"]["reasons"]})
        if r["spec_source"] == C.NONE:
            unreadable.append({"batch": r["batch"], "run_id": r["run_id"], "task_id": r["task_id"],
                               "seed": r["seed"], "family": r["family"], "superseded": r["superseded"],
                               "outcome_code": r["outcome_code"], "rule1_hit": r["rule1"]["hit"],
                               "reason": r["spec_reason"]})
    def ids(pred):
        return [f"{r['batch']}/{r['run_id']}" for r in rows if pred(r)]

    # where the data does not fit RULES.md as written (the rows are classified literally; listed for the controller)
    fit = {
        "refusal_after_spec": {
            "what": "outcome MODEL_REFUSAL / UNSUPPORTED_CAPABILITY with a round-0 candidate: under amendment A2 rule 1 "
                    "is not hit and rules 2-7 apply (under the original rule 1 they would not)",
            "runs": ids(lambda r: r["refusal_after_spec"])},
        "rule1_hit_but_executed": {
            "what": "rule 1 hit (A2: refusal outcome and no round-0 candidate) although record.json has executions; "
                    "rules 4-7 are not applied, as rule 1 says",
            "runs": ids(lambda r: r["rule1"]["hit"] and r["rule3"]["executions"] > 0)},
        "spec_none_without_rule1": {
            "what": "no single-object planner reply and no execution-0/job.json, rule 1 not hit (runs the "
                    "reachability hook ended before the engine); spec unreadable, rules 4-7 not applied",
            "runs": ids(lambda r: r["spec_source"] == C.NONE and not r["rule1"]["hit"])},
        "planner_entry_but_no_round0": {
            "what": "a planner entry exists but candidates has no round-0 entry (rule 1 not hit)",
            "runs": ids(lambda r: r["planner_entry"] and not r["candidates_round0"] and not r["rule1"]["hit"])},
        "rule2_no_object_only": {
            "what": "a reply recorded as no_object under rule 2 and no (a) or (b) reply: rule 2 not hit",
            "runs": ids(lambda r: r["rule2"]["no_object"] and not r["rule2"]["hit"])},
        "rule5_body_not_evaluable": {
            "what": "placement run evaluable for rule 5 on one body only: the other body is not found under the rule's "
                    "body ids (table: 'table'; deck under amendment A3: 'counter', else the one id containing "
                    "'counter'), or has no usable collider; the spec may hold it under another id, see "
                    "rule5.bodies.counter.support_like_ids and other_support_like_ids (the spec's body ids "
                    "containing counter, cart, deck or table; recorded, not used)",
            "runs": ids(lambda r: r["rule5"]["status"] in ("hit", "not_hit")
                        and any(p["top_m"] is None for p in r["rule5"]["bodies"].values()))},
        "deck_renamed": {
            "what": "the deck found by amendment A3's second clause (no body 'counter', one id containing 'counter')",
            "runs": ids(lambda r: r.get("deck_renamed"))},
        "executions0_not_execution_0": {
            "what": "record.json executions[0].evidence_dir is not execution-0",
            "runs": ids(lambda r: r["executions0_evidence_dir"] not in (None, "execution-0"))},
        "missing_pipeline_files": {"what": "a pipeline file is absent", "runs": ids(lambda r: r["missing_pipeline_files"])},
    }
    rules_raw = (root / C.RULES_FILE).read_bytes()
    header = {
        "rules": {"file": C.RULES_FILE, "sha256": C.sha256_bytes(rules_raw)},
        "constants": constants.sources,
        "batches": batches,
        "data_fit": fit,
        "planner_replies": {"by_batch": planner_counts, "all": _sum_counts(planner_counts.values()),
                            "test": "RULES 1.2: the reply text, stripped, parses with json.loads as one JSON object",
                            "expected_by_brief": "8 of about 122 (original batch); the counts above are what the census "
                                                 "found, mostly replies whose root object closes early (healed braces)"},
        "readings": {
            "rows": "every row is classified under amendment A2 (rule 1) and amendment A3 (the deck body)",
            "rule1_reading": {"original": "rule 1 hits on the outcome code alone (RULES.md rule 1 as first written)",
                              "A2": "rule 1 hits on the outcome code and no round-0 candidate (amendment A2)"},
            "deck_reading": {"original_id": "the deck is the body 'counter' (rule 5 as first written)",
                             "A3": "the body 'counter', else the one body whose id contains 'counter' (amendment A3)"},
            "counts": "summary.<batch>.readings: rule 4 per rule1_reading, rule 5 per rule1_reading and deck_reading",
        },
        "notes": [
            "rows: every run directory of the five batches; superseded rows are left out of the summary counts",
            "rule2.hits lists every reply recorded under rule 2, including no_object replies; each item's own 'hit' "
            "flag says whether it is a hit",
            "rule2.hit is (a) or (b); a reply in which no object decodes is recorded (rule2.no_object) and is not a "
            "hit; summary.<batch>.rule2.runs counts runs with (a), with (b) and with either, for the planner role "
            "and for any role",
            "header.planner_replies counts every run directory (superseded ones too); summary.<batch>.planner_entries "
            "counts the last planner reply of the runs in the summary",
            "independence_inputs: the provider request id is stored as its sha256 (request_id_sha256)",
            "rule3 is read from record.json only; a run ended by the reachability hook before the engine has its "
            "candidate without an execution (c) and no executions (d)",
            "cross_check statuses: agree, disagree, no_eval_v4, rule_not_evaluable, rule_not_applied",
        ],
    }
    return {"schema": C.SCHEMA, "header": header, "summary": C.summarize(rows, BATCHES), "rows": rows,
            "disagreements": disagreements, "spec_unreadable": unreadable,
            "deck_renamed": {"description": "every run whose deck was found by amendment A3's second clause, with "
                             "its rule 5 result under A3 (and under the original id rule) and whether it hit rule 3 "
                             "(observation only)", "runs": renamed},
            "independence_inputs": {"description": "RULES.md section 4 inputs per run (D-2 computes the check): "
                                    "sha256 of the planner reply, its seq, the calls.jsonl line with that seq "
                                    "(sha256 of its provider request_id), the model-io-cache entry with that seq "
                                    "(sha256 of raw)",
                                    "rows": independence}}


def _sum_counts(items) -> dict:
    """Key-wise sum of count dicts (nested dicts summed key-wise)."""
    out: dict = {}
    for item in items:
        for k, v in item.items():
            out[k] = _sum_counts([out.get(k, {}), v]) if isinstance(v, Mapping) else out.get(k, 0) + v
    return out


def _rule_side(rule: Mapping) -> dict:
    if "vehicles" in rule:
        return {"hit": rule["hit"], "status": rule["status"],
                "vehicles": [{k: v.get(k) for k in ("actor_id", "x", "source", "x_minus_w", "x_plus_w", "off_road_m",
                                                    "actor_x", "body_x", "yaw_deg")} for v in rule["vehicles"]]}
    if "bodies" in rule:
        return {"hit": rule["hit"], "status": rule["status"], "out": rule["out"],
                "bodies": {k: {"top_m": v["top_m"], "range": v["range"]} for k, v in rule["bodies"].items()}}
    return {"hit": rule.get("hit"), "status": rule.get("status"), "reason": rule.get("reason")}


def dumps(doc: object) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode("utf-8")


FORBIDDEN: Final = ("/mnt/", "/data/", "/home/")


def check_clean(raw: bytes) -> list[str]:
    text = raw.decode("utf-8")
    return [term for term in FORBIDDEN if term in text]


def register(root: Path, doc: Mapping) -> None:
    """Register RULES.md and census.json in ``data/MANIFEST.json`` (``analysis.manifest.add_entry``)."""
    manifest = root / MANIFEST
    rules_sha = doc["header"]["rules"]["sha256"]
    add_entry(manifest, root / C.RULES_FILE, repo=REPO_SLUG,
              ref="Lane D task D-1 fault census: classification and sampling rules, amendments appended",
              original_path=f"{C.RULES_FILE}: written in this repository before the census was run (amendments "
                            "appended in its section Amendments)",
              extra={"exporter": "analysis/export_census.py"})
    add_entry(manifest, root / OUTPUT, repo=REPO_SLUG,
              ref=f"Lane D task D-1 fault census, analysis/export_census.py under {C.RULES_FILE} sha256 {rules_sha}",
              original_path="made by analysis/export_census.py from the run directories of five batches (found "
                            "through the repository indexes its header names; roots are machine configuration)",
              extra={"exporter": "analysis/export_census.py", "rules_sha256": rules_sha, "schema": C.SCHEMA})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    for key, default in ROOTS_DEFAULT.items():
        parser.add_argument(f"--{key.replace('_', '-')}", dest=key, type=Path, default=default)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    roots = {k: getattr(args, k) for k in ROOTS_DEFAULT}
    try:
        doc = build(args.root, roots)
    except (ExportError, OSError, ValueError, KeyError) as error:
        print(f"export_census: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    raw = dumps(doc)
    leaks = check_clean(raw)
    if leaks:
        print(f"export_census: machine paths in the output: {leaks}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    if args.check:
        try:
            committed = out.read_bytes()
        except OSError as error:
            print(f"export_census: {error}", file=sys.stderr)
            return 1
        if committed != raw:
            print("export_census: --check: the recomputed census differs from the committed file", file=sys.stderr)
            return 1
        print("export_census: --check: 0 differences")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    register(args.root, doc)
    s = doc["summary"]
    for b in BATCHES:
        print(f"{b}: {doc['header']['batches'][b]['directories']} dirs, " + ", ".join(
            f"{k} {s[b][k]['hit']}" for k in ("rule1", "rule2", "rule3", "rule4", "rule5")))
    print(f"disagreements {len(doc['disagreements'])}, spec unreadable {len(doc['spec_unreadable'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
