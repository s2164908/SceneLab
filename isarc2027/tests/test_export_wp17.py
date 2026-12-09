"""analysis/export_wp17.py: a synthetic cold store with free-text canaries in every field the whitelist must drop."""

import dataclasses
import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from analysis import export_wp17
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp17 import (
    PINS,
    SHAPE_RULES,
    ExportError,
    check_shape,
    collect,
    filter_record,
    filter_run_info,
    main,
    parse_ledger,
    read_calls,
)
from analysis.manifest import sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
CANARY = "CANARY free text of a sealed wording (do not leak)"
HEAD = "a" * 40
WORDINGS_BYTES = f"# sealed wordings {CANARY}\n".encode()
TASKS = PINS.task_ids
SEEDS = PINS.seeds
CELLS = [(t, s) for t in TASKS for s in SEEDS]
REFUSED = {("i27-s8-w7", 33), ("i27-s8-w9", 11), ("i27-s8-w9", 22)}  # the real run's three declined cells


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _digest(record: dict) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _cost(calls=4, usd="0.010000"):
    return {"calls": calls, "input_tokens": 1000, "output_tokens": 100, "turns": calls, "usd": usd}


def _record(i: int, task: str, seed: int) -> dict:
    refused = (task, seed) in REFUSED
    cap = int(task.split("-")[1][1:])
    code = "MODEL_REFUSAL" if refused else ("SAFE_STOP_CLIFF" if cap == 5 else "SAFE_STOP_PROTECTED_ACTOR")
    candidate = {"candidate_id": f"cand-{i:08x}", "parent_id": None, "round": 0, "scene_sha256": _sha(f"scene{i}")}
    return {
        "run_id": f"s31-{i:020x}",
        "task_id": task,
        "seed": seed,
        "capability": cap,
        "task_kind": task.split("-")[2].upper(),
        "matrix": "site",
        "status": "failed" if refused else "passed",
        "outcome_code": code,
        "model_configuration": "haiku-benchmark-v1",
        "memory_enabled": False,
        "schema_version": "stage31-run/v1",
        "goal_sha256": None if refused else _sha(f"goal{i}"),
        "reason": CANARY,
        "task": CANARY,
        "checkpoint_sha256": _sha("c"),
        "code_sha256": _sha("d"),
        "memory_sha256": None,
        "template_sha256": None,
        "cost": _cost(0, "0") if refused else _cost(),
        "compile": None if refused else {
            "cost": _cost(2, "0.004000"), "goal_sha256": _sha(f"goal{i}"), "samples": [CANARY], "tie_points": [CANARY],
        },
        "selection": None if refused else {
            "candidate_id": candidate["candidate_id"], "execution_index": 0, "passed": True, "replay_index": 1,
            "failure": CANARY, "replay_shares_selection_draw": True,
        },
        "candidates": [] if refused else [candidate],
        "executions": [] if refused else [{"verification": {"predicates": CANARY}}, {"verification": CANARY}],
        "retries": [{"reason": CANARY}] if (task, seed) == ("i27-s5-w4", 11) else [],
        "wall_s": 100.5,
        "worker_wait_s": 1.25,
        "evidence_dir": CANARY,
    }


def _calls(refused: bool) -> list[dict]:
    rows = []
    for k in range(2 if refused else 4):
        rows.append({
            "seq": k, "role": "planner" if k == 0 else "compiler", "model_id": "claude-haiku-5-5",
            "served_model": "claude-haiku-5-5", "input_tokens": 100, "output_tokens": 10,
            "usd": "0.001000" if refused else "0.002500", "outcome": "ok", "attempts": 1, "usage_known": True,
            "prompt_sha256": _sha("p"), "request_sha256": _sha("r"), "request_id": CANARY, "error": CANARY,
            "stop_reason": CANARY, "effort": "low", "latency_ms": 5,
        })
    return rows


def _iso(minute: int) -> str:
    return f"2026-11-06T16:{minute:02d}:00+00:00"


class Store:
    """A synthetic cold store: ``source`` (with the layout of the real one), ``wordings`` and the pins for it."""

    def __init__(self, tmp_path: Path):
        self.source = tmp_path / "wp17-s58"
        self.wordings = tmp_path / "registration/WP17-wordings-v2.md"
        self.records: dict[str, dict] = {}
        self.attempts: list[dict] = []
        runs = self.source / "raw/runs"
        runs.mkdir(parents=True)
        self.wordings.parent.mkdir(parents=True)
        self.wordings.write_bytes(WORDINGS_BYTES)
        for i, (task, seed) in enumerate(CELLS):
            record = _record(i, task, seed)
            self.records[record["run_id"]] = record
            run = runs / record["run_id"]
            (run / "evidence/pipeline").mkdir(parents=True)
            (run / "record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
            (run / "evidence/pipeline/calls.jsonl").write_text(
                "\n".join(json.dumps(c) for c in _calls(record["status"] == "failed")) + "\n", encoding="utf-8"
            )
            other = run / "evidence/pipeline/requests.json"  # other evidence: must never be opened
            other.write_text(CANARY, encoding="utf-8")
            other.chmod(0)
            self.attempts.append({
                "type": "attempt", "cell": f"c{record['capability']:02d}/{record['task_kind']}/{seed}",
                "task": CANARY, "attempt": 1, "capability": record["capability"], "seed": seed,
                "status": record["status"], "outcome_code": record["outcome_code"], "reason": CANARY,
                "run_record": str(run / "record.json"), "run_record_sha256": _digest(record),
                "started_at": _iso(i % 50), "ended_at": _iso(i % 50 + 1), "at": _iso(i % 50 + 1),
            })
        sealed = self.source / "logs/sealed"
        sealed.mkdir(parents=True)
        (sealed / "log.jsonl").write_text(CANARY, encoding="utf-8")
        sealed.chmod(0)  # never listed or read
        (self.source / "DONE").write_text("2026-11-08T10:29:00+11:00\n", encoding="utf-8")
        (self.source / "ERROR.2026-11-07T03-32").write_text("cell-001 unknown\n", encoding="utf-8")
        self.header = {
            "type": "header", "at": _iso(0), "created_at": _iso(0), "schema_version": "isarc27-ledger/v1",
            "frozen": {"matrix": "site", "model_configuration": "haiku-benchmark-v1", "memory_enabled": False,
                       "code_sha256": None, "task_set_sha256": _sha("t"), "prompt_sha256": _sha("p"),
                       "prompt_hashes": {"compiler": _sha("c"), "planner": _sha("pl")}},
        }
        self.run_info = {
            "git_head": HEAD, "branch": "main (abc = def)", "checkout": "/home/x/checkout-1",
            "model_configuration": "haiku-benchmark-v1", "physics_lock": False,
            "registration": {"WP17-wordings-v2.md": hashlib.sha256(WORDINGS_BYTES).hexdigest(),
                             "site-wp17-v2.json": _sha("s")},
            "runtime_lock_sha256": _sha("rt"), "schema": "isarc27-run-info/v1",
            "sealed_logging": "logs/*.jsonl are sealed (mode 700)", "template": "Template (X-1-2 §3.4 R5-6)",
            "tools": {"cell.sh": _sha("cell")}, "budget_clearance": "R129-1 (R9): cap US$1.0",
            "written_at": _iso(0), "command": f"bash driver.sh --seeds 11 22 (the {CANARY} remark)",
            "validate_only": {"cells": 42, "note": CANARY},
        }
        self.write_run_info()
        self.write_ledger()

    def write_run_info(self):
        (self.source / "run_info.json").write_text(json.dumps(self.run_info), encoding="utf-8")

    def write_ledger(self):
        lines = [self.header, *self.attempts]
        (self.source / "raw").mkdir(exist_ok=True)
        (self.source / "raw/ledger.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

    @property
    def pins(self):
        total = sum(sum(float(c["usd"]) for c in _calls(r["status"] == "failed")) for r in self.records.values())
        sha = hashlib.sha256((self.source / "raw/ledger.jsonl").read_bytes()).hexdigest()
        return dataclasses.replace(PINS, ledger_sha256=sha, calls_usd=f"{total:.6f}")

    def collect(self, pins=None):
        return collect(self.source, self.wordings, pins or self.pins)

    def edit_record(self, run_id: str, edit):
        path = self.source / "raw/runs" / run_id / "record.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        edit(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path)
    yield s
    for sealed in s.source.glob("logs/sealed"):
        sealed.chmod(0o700)
    for path in s.source.glob("raw/runs/*/evidence/pipeline/requests.json"):
        path.chmod(0o600)


def _first(store) -> str:
    return next(iter(store.records))


# ---------- the whitelist ----------


def test_export_keeps_only_the_whitelisted_fields_and_leaks_no_free_text(store):
    runs_doc, provenance, head = store.collect()
    text = json.dumps(runs_doc) + json.dumps(provenance)
    assert "CANARY" not in text and "sealed wording" not in text and "remark" not in text
    assert head == HEAD
    assert set(runs_doc) == {"schema", "ledger_sha256", "runs"}
    assert len(runs_doc["runs"]) == 42
    row_keys = {
        "run_id", "task_id", "seed", "capability", "task_kind", "matrix", "status", "outcome_code",
        "model_configuration", "memory_enabled", "schema_version", "goal_sha256", "cost", "has_compile", "compile_cost",
        "selection", "n_candidates", "max_round", "n_executions", "n_retries", "wall_s", "worker_wait_s",
        "ledger_attempt", "calls",
    }
    assert all(set(r) == row_keys for r in runs_doc["runs"])
    assert all(set(r["cost"]) == {"calls", "input_tokens", "output_tokens", "turns", "usd"} for r in runs_doc["runs"])
    assert all(set(r["ledger_attempt"]) == {
        "type", "attempt", "capability", "seed", "status", "outcome_code", "run_record_sha256", "started_at",
        "ended_at"} for r in runs_doc["runs"])
    assert all(set(r["selection"]) == {"passed", "execution_index", "replay_index", "candidate_id"}
               for r in runs_doc["runs"] if r["selection"])
    assert all(set(r["calls"]) == {"n", "input_tokens", "output_tokens", "usd", "roles"} for r in runs_doc["runs"])
    assert set(provenance) == {
        "schema", "ledger", "run_info", "run_info_dropped", "markers", "wordings", "record_files", "outcomes",
        "calls", "cost",
    }
    assert provenance["run_info_dropped"] == ["command", "validate_only"]
    assert set(provenance["run_info"]) == {"sha256", *export_wp17.RUN_INFO_KEYS}


def test_filter_record_drops_every_other_field():
    out = filter_record(_record(0, "i27-s5-w4", 11))
    assert "CANARY" not in json.dumps(out)
    assert out["n_retries"] == 1 and out["n_executions"] == 2 and out["max_round"] == 0
    assert out["compile_cost"]["usd"] == "0.004000" and out["has_compile"] is True
    assert out["selection"] == {"passed": True, "execution_index": 0, "replay_index": 1, "candidate_id": "cand-00000000"}
    declined = filter_record(_record(1, "i27-s8-w7", 33))
    assert declined["selection"] is None and declined["compile_cost"] is None and declined["goal_sha256"] is None
    assert declined["max_round"] is None and declined["n_candidates"] == 0 and declined["has_compile"] is False


def test_a_free_text_value_in_a_whitelisted_field_is_refused_without_echoing_it():
    for field in ("status", "outcome_code", "run_id", "task_id", "task_kind", "model_configuration",
                  "schema_version", "goal_sha256", "matrix"):
        record = _record(0, "i27-s5-w4", 11)
        record[field] = CANARY
        with pytest.raises(ExportError) as raised:
            filter_record(record)
        assert "CANARY" not in str(raised.value) and field in str(raised.value)
    record = _record(0, "i27-s5-w4", 11)
    record["selection"]["candidate_id"] = CANARY
    with pytest.raises(ExportError, match="candidate_id") as raised:
        filter_record(record)
    assert "CANARY" not in str(raised.value)
    record = _record(0, "i27-s5-w4", 11)
    record["cost"]["usd"] = CANARY
    with pytest.raises(ExportError, match="cost.usd") as raised:
        filter_record(record)
    assert "CANARY" not in str(raised.value)


def test_the_other_evidence_and_the_sealed_directory_are_never_opened(store):
    # requests.json (mode 0) and logs/sealed (mode 0) would raise if they were read or listed
    store.collect()
    assert os.stat(store.source / "logs/sealed").st_mode & 0o777 == 0


def test_calls_are_read_from_the_one_calls_file_by_name(store):
    run_id = _first(store)
    calls = read_calls(store.source / "raw/runs" / run_id, run_id)
    assert len(calls) == 4 and set(calls[0]) == set(export_wp17.CALLS_FIELDS)
    assert "CANARY" not in json.dumps(calls)


def test_a_second_or_symlinked_calls_file_is_refused(store):
    run_id = _first(store)
    run = store.source / "raw/runs" / run_id
    (run / "evidence/second").mkdir()
    (run / "evidence/second/calls.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ExportError, match="2 calls.jsonl files"):
        read_calls(run, run_id)
    (run / "evidence/second/calls.jsonl").unlink()
    (run / "evidence/second").rmdir()
    real = run / "evidence/pipeline/calls.jsonl"
    elsewhere = store.source.parent / "elsewhere.jsonl"
    elsewhere.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    real.unlink()
    real.symlink_to(elsewhere)
    with pytest.raises(ExportError, match="not a regular file inside the run directory"):
        read_calls(run, run_id)


def test_a_call_with_a_free_text_role_is_refused(store):
    run_id = _first(store)
    path = store.source / "raw/runs" / run_id / "evidence/pipeline/calls.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[0]["role"] = CANARY
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    with pytest.raises(ExportError, match="role") as raised:
        read_calls(path.parents[2], run_id)
    assert "CANARY" not in str(raised.value)


def test_reading_under_a_sealed_directory_is_refused(tmp_path):
    sealed = tmp_path / "logs/sealed"
    sealed.mkdir(parents=True)
    (sealed / "x").write_text("x", encoding="utf-8")
    with pytest.raises(ExportError, match="sealed"):
        export_wp17._read(sealed / "x")


# ---------- run_info ----------


def test_run_info_command_is_always_dropped(store):
    kept, dropped = filter_run_info(store.run_info)
    assert "command" not in kept and dropped == ["command", "validate_only"]
    assert "CANARY" not in json.dumps(kept)
    # no test of its content: even a command of only flags and paths is dropped
    for command in ("bash driver.sh --seeds 11 22 --out /a/b.json --flag", "x.", "", "uv run python -m x --flag"):
        kept, dropped = filter_run_info({**store.run_info, "command": command})
        assert "command" not in kept and dropped == ["command", "validate_only"]
    kept, dropped = filter_run_info({k: v for k, v in store.run_info.items() if k != "command"})
    assert dropped == ["validate_only"]
    assert "command" not in SHAPE_RULES and "run_info.command" not in SHAPE_RULES


def test_a_kept_run_info_string_over_300_characters_is_dropped_and_missing_keys_refused(store):
    long = {**store.run_info, "branch": "b" * 301}
    kept, dropped = filter_run_info(long)
    assert "branch" not in kept and "branch" in dropped
    with pytest.raises(ExportError, match="no \\['template'\\]"):
        filter_run_info({k: v for k, v in store.run_info.items() if k != "template"})
    with pytest.raises(ExportError, match="not an object"):
        filter_run_info([])


# ---------- refusals ----------


def test_ledger_sha256_must_be_the_pinned_one(store):
    with pytest.raises(ExportError, match="ledger.jsonl: sha256 is not the pinned one"):
        store.collect(PINS)


def test_stray_and_missing_run_directories_raise(store):
    (store.source / "raw/runs/s31-ffffffffffffffffffff").mkdir()
    with pytest.raises(ExportError, match="stray \\['s31-ffffffffffffffffffff'\\]"):
        store.collect()
    (store.source / "raw/runs/s31-ffffffffffffffffffff").rmdir()
    run_id = _first(store)
    import shutil

    shutil.rmtree(store.source / "raw/runs" / run_id)
    with pytest.raises(ExportError, match="missing"):
        store.collect()


def test_record_digest_must_match_the_ledger(store):
    run_id = _first(store)
    store.edit_record(run_id, lambda d: d.update(wall_s=1.0))
    with pytest.raises(ExportError, match=f"run {run_id} run_record_sha256 differs"):
        store.collect()


@pytest.mark.parametrize("field, value", [("status", "failed"), ("outcome_code", "SAFE_STOP_PROTECTED_ACTOR"),
                                          ("seed", 99), ("capability", 8)])
def test_ledger_attempt_must_agree_with_its_record(store, field, value):
    run_id = _first(store)
    store.attempts[0][field] = value
    store.write_ledger()
    with pytest.raises(ExportError, match=f"run {run_id} {field} differs from the record"):
        store.collect()


def test_a_record_in_the_wrong_directory_raises(store):
    a, b = list(store.records)[:2]
    pa, pb = (store.source / "raw/runs" / x / "record.json" for x in (a, b))
    pa.write_bytes(pb.read_bytes())
    with pytest.raises(ExportError, match="its run_id is not its directory"):
        store.collect()


def test_a_second_attempt_is_reported_as_a_retry(store):
    store.attempts.append({**store.attempts[0], "attempt": 2})
    store.write_ledger()
    with pytest.raises(ExportError, match="more than one attempt \\(a retry\\)"):
        store.collect()


def test_attempt_number_must_be_one(store):
    store.attempts[0]["attempt"] = 2
    store.write_ledger()
    with pytest.raises(ExportError, match="ledger attempt number 2"):
        store.collect()


def test_ledger_needs_exactly_one_leading_header(store):
    store.header = {**store.header, "type": "attempt"}
    store.write_ledger()
    with pytest.raises(ExportError, match="0 header rows"):
        store.collect()
    store.header = {**store.header, "type": "header"}
    store.attempts.insert(0, {**store.header})
    store.write_ledger()
    with pytest.raises(ExportError, match="2 header rows"):
        store.collect()


def test_run_record_path_must_name_a_run(store):
    store.attempts[0]["run_record"] = "/mnt/x/elsewhere/record.json"
    store.write_ledger()
    with pytest.raises(ExportError, match="not .../runs/<run_id>/record.json"):
        store.collect()


def test_the_runs_must_be_the_designs_cells_once_each(store):
    run_id = list(store.records)[1]
    store.edit_record(run_id, lambda d: d.update(seed=44))
    store.attempts[1]["seed"] = 44
    store.attempts[1]["run_record_sha256"] = _digest(json.loads(
        (store.source / "raw/runs" / run_id / "record.json").read_text(encoding="utf-8")))
    store.write_ledger()
    with pytest.raises(ExportError, match="not the design's 14 task ids x seeds"):
        store.collect()


def test_task_id_capability_and_task_kind_must_agree(store):
    run_id = _first(store)
    store.edit_record(run_id, lambda d: d.update(task_kind="W9"))
    store.attempts[0]["run_record_sha256"] = _digest(json.loads(
        (store.source / "raw/runs" / run_id / "record.json").read_text(encoding="utf-8")))
    store.write_ledger()
    with pytest.raises(ExportError, match="task id, capability and task kind disagree"):
        store.collect()


def test_the_pass_and_fail_counts_are_pinned(store):
    pins = dataclasses.replace(store.pins, passed=40, failed=2)
    with pytest.raises(ExportError, match="39 passed and 3 failed, expected 40 and 2"):
        store.collect(pins)


def test_a_failure_that_is_not_a_model_refusal_is_refused(store):
    pins = dataclasses.replace(store.pins, failure_codes=("BUDGET_EXHAUSTED",))
    with pytest.raises(ExportError, match="failure outcome codes"):
        store.collect(pins)


def test_calls_cost_total_is_pinned(store):
    pins = dataclasses.replace(store.pins, calls_usd="0.653952")
    with pytest.raises(ExportError, match="is not Lane C's 0.653952"):
        store.collect(pins)


def test_done_marker_is_required_and_must_follow_the_last_attempt(store):
    (store.source / "DONE").write_text("2026-11-06T16:00:00+00:00\n", encoding="utf-8")
    with pytest.raises(ExportError, match="DONE: written before the last attempt ended"):
        store.collect()
    (store.source / "DONE").write_text(f"{CANARY}\n", encoding="utf-8")
    with pytest.raises(ExportError, match="DONE: unexpected shape") as raised:
        store.collect()
    assert "CANARY" not in str(raised.value)
    (store.source / "DONE").unlink()
    with pytest.raises(ExportError, match="cannot read"):
        store.collect()


def test_error_markers_must_be_the_known_one_with_a_plain_text(store):
    (store.source / "ERROR.2026-11-08T01-00").write_text("cell-002 unknown\n", encoding="utf-8")
    with pytest.raises(ExportError, match="ERROR markers: 2 found, expected the 1 known"):
        store.collect()
    (store.source / "ERROR.2026-11-08T01-00").unlink()
    (store.source / "ERROR.2026-11-07T03-32").write_text(f"{CANARY}\n", encoding="utf-8")
    with pytest.raises(ExportError, match="text: unexpected shape") as raised:
        store.collect()
    assert "CANARY" not in str(raised.value)


def test_the_wordings_file_must_have_the_sha256_run_info_records(store):
    store.wordings.write_bytes(b"another text")
    with pytest.raises(ExportError, match="WP17-wordings-v2.md: sha256 differs"):
        store.collect()


def test_malformed_input_is_reported_without_values(store):
    store.run_info["registration"] = []
    store.write_run_info()
    with pytest.raises(ExportError, match="run_info.json registration: expected a non-empty object"):
        store.collect()
    run_id = _first(store)
    store.edit_record(run_id, lambda d: d.update(candidates=[{"nothing": CANARY}]))
    store.run_info["registration"] = {"WP17-wordings-v2.md": hashlib.sha256(WORDINGS_BYTES).hexdigest()}
    store.write_run_info()
    store.attempts[0]["run_record_sha256"] = _digest(json.loads(
        (store.source / "raw/runs" / run_id / "record.json").read_text(encoding="utf-8")))
    store.write_ledger()
    with pytest.raises(ExportError, match="an element has no round") as raised:
        store.collect()
    assert "CANARY" not in str(raised.value)


# ---------- the shape check ----------


def test_the_shape_check_accepts_the_export_and_counts_strings(store):
    runs_doc, provenance, _ = store.collect()
    assert check_shape(runs_doc) > 42 * 8 and check_shape(provenance) > 100


def test_the_shape_check_refuses_a_string_without_a_rule_or_with_the_wrong_shape():
    with pytest.raises(ExportError, match="shape: x is a string without a rule"):
        check_shape({"x": "plain"})
    with pytest.raises(ExportError, match="shape: runs.#.status does not have the shape of its rule"):
        check_shape({"runs": [{"status": CANARY}]})
    with pytest.raises(ExportError, match="shape: run_info.branch is a string of 301 characters"):
        check_shape({"run_info": {"branch": "b" * 301}})
    with pytest.raises(ExportError, match="key that is not a plain name"):
        check_shape({"runs": [{CANARY: 1}]})
    with pytest.raises(ExportError, match="shape: runs.#.x is a tuple"):
        check_shape({"runs": [{"x": (1,)}]})
    assert check_shape({"runs": [{"status": "passed", "seed": 11}]}) == 1


def test_every_shape_rule_is_a_valid_regex():
    for pattern, rule in SHAPE_RULES.items():
        re.compile(rule)
        assert pattern


# ---------- main ----------


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    return root


def test_main_writes_both_files_registers_them_and_a_second_run_changes_nothing(store, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(export_wp17, "PINS", store.pins)
    root = _root(tmp_path)
    args = ["--source", str(store.source), "--wordings", str(store.wordings), "--root", str(root)]
    assert main(args) == 0
    assert "export_wp17: 42 runs (39 passed, 3 failed)" in capsys.readouterr().out
    out = root / "data/v4/wp17_s58"
    assert sorted(p.name for p in out.iterdir()) == ["provenance.json", "runs.json"]
    first = {p.name: p.read_bytes() for p in out.iterdir()} | {"MANIFEST": (root / "data/MANIFEST.json").read_bytes()}
    assert "CANARY" not in b"".join(first.values()).decode()
    assert main(args) == 0
    assert {p.name: p.read_bytes() for p in out.iterdir()} | {"MANIFEST": (root / "data/MANIFEST.json").read_bytes()} == first
    files = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert sorted(files) == ["data/v4/wp17_s58/provenance.json", "data/v4/wp17_s58/runs.json"]
    for key, entry in files.items():
        assert entry["sha256"] == sha256_file(root / key)
        assert (entry["repo"], entry["ref"]) == (REPO_SLUG, HEAD)
        assert entry["ledger_sha256"] == store.pins.ledger_sha256
    assert files["data/v4/wp17_s58/runs.json"]["original_path"] == str(store.source / "raw/runs")
    assert files["data/v4/wp17_s58/provenance.json"]["original_path"] == str(store.source)
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


def test_main_refuses_without_writing(store, tmp_path, capsys):
    root = _root(tmp_path)
    args = ["--source", str(store.source), "--wordings", str(store.wordings), "--root", str(root)]
    assert main(args) == 1  # the default pins are the real ledger's
    assert "export_wp17: raw/ledger.jsonl: sha256 is not the pinned one" in capsys.readouterr().err
    assert not (root / "data/v4").exists() and not (root / "data/MANIFEST.json").exists()


def test_parse_ledger_returns_the_header_as_it_is_and_the_whitelisted_attempt_fields(store):
    header, attempts = parse_ledger((store.source / "raw/ledger.jsonl").read_bytes())
    assert header == store.header and len(attempts) == 42
    assert all(set(a) == set(export_wp17.LEDGER_FIELDS) for a in attempts.values())
    assert "CANARY" not in json.dumps(attempts)


# ---------- the real export ----------

COMMITTED = REPO / "data/v4/wp17_s58"


def test_real_export_is_registered_and_has_the_expected_counts():
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    keys = [f"data/v4/wp17_s58/{n}" for n in ("runs.json", "provenance.json")]
    for key in keys:
        assert files[key]["ledger_sha256"] == PINS.ledger_sha256
        assert files[key]["sha256"] == sha256_file(REPO / key)
        assert files[key]["original_path"].startswith("/mnt/cold/scenelab-isarc27/v4/wp17-s58")
    runs = json.loads((COMMITTED / "runs.json").read_text(encoding="utf-8"))
    prov = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))
    assert (len(runs["runs"]), prov["outcomes"]["passed"], prov["outcomes"]["failed"]) == (42, 39, 3)
    assert prov["outcomes"]["by_outcome_code"]["MODEL_REFUSAL"] == 3
    assert prov["calls"]["usd"] == "0.653952" and prov["cost"]["records_usd"] == "0.634276"
    assert [(r["task_id"], r["seed"]) for r in runs["runs"]] == sorted((r["task_id"], r["seed"]) for r in runs["runs"])
    assert prov["ledger"]["sha256"] == PINS.ledger_sha256 == runs["ledger_sha256"]
    assert prov["wordings"]["sha256"] == prov["wordings"]["run_info_sha256"]


def _walk_strings(value, path=()):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk_strings(v, (*path, k))
    elif isinstance(value, list):
        for v in value:
            yield from _walk_strings(v, (*path, "#"))
    elif isinstance(value, str):
        yield ".".join(path), value


# The strings that are not an id, a sha, a time, an enum or a decimal: the run_info metadata the brief whitelists
# (the only ones, with the marker text, that may contain a space).
METADATA_PATHS = {
    "run_info.branch", "run_info.checkout", "run_info.sealed_logging", "run_info.template", "run_info.budget_clearance",
    "markers.errors.#.text",
}
_PLAIN = [
    r"[0-9a-f]{64}", r"[0-9a-f]{40}", r"s31-[0-9a-f]{20}", r"i27-s[58]-w\d{1,2}", r"W\d{1,2}", r"site",
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})", r"\d+(\.\d+)?", r"-?\d+\.\d+",
    r"cand-[0-9a-f]+", r"passed|failed", r"SAFE_STOP_CLIFF|SAFE_STOP_PROTECTED_ACTOR|MODEL_REFUSAL",
    r"haiku-benchmark-v1", r"stage31-run/v1", r"isarc27-wp17-s58-(runs|provenance)/v1", r"attempt|header",
    r"[a-z_]{1,40}", r"ERROR\.[0-9T\-]+", r"[a-z0-9]+(-[a-z0-9]+)*/v\d+", r"[A-Za-z0-9_.\-]+/v\d+",
]


@pytest.mark.parametrize("name", ["runs.json", "provenance.json"])
def test_every_committed_string_is_an_id_a_sha_a_time_an_enum_or_whitelisted_metadata(name):
    doc = json.loads((COMMITTED / name).read_text(encoding="utf-8"))
    assert check_shape(doc) > 0
    seen = 0
    for path, value in _walk_strings(doc):
        seen += 1
        assert len(value) <= 300, path
        if path in METADATA_PATHS:
            assert re.fullmatch(export_wp17._META, value), path
        else:
            assert " " not in value, path
            assert any(re.fullmatch(p, value) for p in _PLAIN), path
    assert seen > 100
    text = (COMMITTED / name).read_text(encoding="utf-8")
    assert not any(word in text for word in ("samples", "tie_points", "verification", "evidence_dir", "reason"))


# sha256 of the five run_info metadata strings as the reviewer read them (V4-A7 review, part 3 section 2). A re-export
# with different text fails here until the new text has been looked at and the pins are updated.
REVIEWED_METADATA_SHA256 = {
    "branch": "a907de2a0fb7743823d404a4908bb6cf3f10704effb0da339d430720031baef0",
    "checkout": "3ec56384df19c813a803dd6f2eed790b79b2a19c4ccf56d3a7930ffb4863255c",
    "sealed_logging": "275d77b387f4377819c8fa61354ac38dd0c81fc608cf24d660dc9253ddcd1160",
    "template": "ced8b4ba593ef2ed8f8586103843b3a9ef0146767ffb4d8f83396a45b5070dab",
    "budget_clearance": "a3f79422db9cd3e557c4f2e80a51637c4fc2f1094c852533167dcb2cd74b60ce",
}


def test_the_five_reviewed_run_info_strings_are_pinned_by_sha256():
    run_info = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))["run_info"]
    assert set(REVIEWED_METADATA_SHA256) == {p.split(".", 1)[1] for p in METADATA_PATHS if p.startswith("run_info.")}
    got = {k: hashlib.sha256(run_info[k].encode("utf-8")).hexdigest() for k in REVIEWED_METADATA_SHA256}
    assert got == REVIEWED_METADATA_SHA256  # digests only: a failure prints no values


def test_a_wildcard_shape_rule_also_covers_nested_paths():
    nested = {"run_info": {"tools": {"a": {"b": "0" * 64}}}}
    assert check_shape(nested) == 1
    with pytest.raises(ExportError, match="does not have the shape of its rule"):
        check_shape({"run_info": {"tools": {"a": {"b": "free text"}}}})


def test_committed_run_info_drops_the_command(tmp_path):
    prov = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))
    assert "command" not in prov["run_info"] and prov["run_info_dropped"] == ["command", "validate_only"]
    assert prov["markers"]["errors"][0]["text"] == "cell-001 unknown"
    assert prov["markers"]["errors"][0]["bytes"] == 17 and prov["markers"]["done"]["bytes"] == 26


@pytest.mark.skipif(not export_wp17.SOURCE_DEFAULT.exists(), reason="the cold store is not mounted")
def test_export_of_the_real_store_reproduces_the_committed_files():
    runs_doc, provenance, head = collect(export_wp17.SOURCE_DEFAULT, export_wp17.WORDINGS_DEFAULT)
    for name, doc in (("runs.json", runs_doc), ("provenance.json", provenance)):
        digest = hashlib.sha256(export_wp17._dump(doc).encode()).hexdigest()
        assert digest == sha256_file(COMMITTED / name)  # digests, not the text: a failure prints no values
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert files["data/v4/wp17_s58/runs.json"]["ref"] == head
