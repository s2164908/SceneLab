"""tools/eval_v4_adapters/wp17s2.py: Lane C's WP17 s2 export (isarc27-v4-wp17s2-runs/v1, the WP6 layout; PM R308) ->
eval_v4 run indices through wp6.py with its own Flavor. Synthetic runs (status and outcome values made up, no WP17
wording or result read) laid out as Lane C does, <tmp>/site/raw/runs/<run_id>/, from copies of the repo's `site` dev
records under new run_ids and the task ids i27-s2-w4 ... w10, whose task info comes from the base task i27-s2-w1."""

import json
import shutil
from pathlib import Path

import pytest

from eval_v4 import devset, runner
from tests.test_eval_v4_adapters_wp6 import Fx as WP6Fx
from tests.test_eval_v4_adapters_wp6 import pick, reading, sha, tasks, write_json
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp6 as W6
from tools.eval_v4_adapters import wp17s2 as W
from tools.eval_v4_adapters.__main__ import build_parser, main

CONVERTER = {"commit": "0" * 40, "dirty": False}
HOOK_CODE = "INFEASIBLE_FOR_ROBOT"
UNITY_SEED = 1844674407
SCENE = "a" * 64
HOOK_SOURCE = "reach.py:hook"
MARGINS = {"pick_margin_m": -0.2, "place_margin_m": -0.05, "worst_margin_m": -0.2}
HEAD = "b2" * 20
# Lane C's corrected header: these five are objects with the single key "site"
HEADER = {"branch": {"site": "laneC/wp17-s2"}, "head": {"site": HEAD}, "runtime_lock_sha256": {"site": "1" * 64},
          "models_lock_sha256": {"site": "2" * 64}, "unity_project_clean": {"site": ""}, "physics_lock": True,
          "eval_v4": {"tag": "eval-v4-v1.2", "sha": "3" * 40}, "registration": {"sha256": "4" * 64},
          "exporter": {"commit": "5" * 40}, "counts": {"runs": 21}, "notes": "synthetic", "old_record_source": None}
# name -> (task wording k, seed, kind, the eval_v4 roles of the site dev record the run is copied from, counted)
RUNS = {
    "sel": (4, 11, W6.NORMAL, ("gen0", "selected"), True), "fin": (5, 22, W6.NORMAL, ("gen0", "final"), True),
    "hook": (6, 33, W6.HOOK, (), True), "hook2": (7, 11, W6.HOOK, (), True), "none": (8, 22, W6.NORMAL, (), True),
    "notc": (10, 33, W6.NORMAL, ("gen0", "selected"), False),
}
IDS = {n: f"wp17s2-v1-{n}" for n in RUNS}
ROW_ORDER = ("hook", "sel", "err", "fin", "none", "hook2", "notc")  # `err`: an errored attempt of the run `sel`
ROW_KEYS = ("attempt", "batch", "beyond_l_carry", "cell", "cost_usd", "counted", "errored", "errored_reason",
            "evidence_dir", "evidence_launch_dir", "executions", "experiment", "family", "hook_judged",
            "infeasible_for_robot", "infra_retries", "old_record_sha256", "old_run_id", "old_supersedes",
            "pick_margin_m", "place_margin_m", "record_sha256", "result_code", "run_id", "seed", "selected_execution",
            "status", "task_id", "wording_unit", "worst_margin_m")  # the 30 row keys of WP6


def base() -> C.TaskInfo:
    return tasks()[W.BASE_TASK]


class Fx:
    """A WP17 s2 export and its runs (Lane C's layout) in tmp_path."""

    def __init__(self, tmp_path: Path, ids: dict | None = None):
        self.root = (tmp_path / "wp17s2").resolve()
        self.export = self.root / "export" / "wp17s2-runs.json"
        self.ids = {**IDS, **(ids or {})}
        self.rows, self.dirs, self.extra = {}, {}, []
        for name in ROW_ORDER:
            (self.add_attempt if name == "err" else self.add_run)(name)
        self.save()

    def add_run(self, name: str) -> None:
        k, seed, kind, roles, counted = RUNS[name]
        source = pick("site", roles)
        raw = json.loads(Path(source.record_path).read_text())
        task_id = f"i27-s2-w{k}"
        raw.update(run_id=self.ids[name], task_id=task_id, task_kind=f"W{k}", capability=base().capability, seed=seed)
        # invented values (no dev record's status / outcome is used): `none` (no execution) is a model refusal
        raw.update(status="failed", outcome_code=W.MODEL_REFUSAL if name == "none" else "SYNTH_NORMAL")
        if kind == W6.HOOK:
            raw.update(executions=[], selection=None, status="failed", outcome_code=HOOK_CODE,
                       candidates=[{"candidate_id": f"cand-{raw['run_id']}", "round": 0, "parent_id": None}])
        run_dir = self.root / "site" / "raw" / "runs" / raw["run_id"]
        record = write_json(run_dir / "record.json", raw)
        evidence = run_dir / "evidence"
        selected = None if kind == W6.HOOK else reading(source)
        self.dirs[name] = run_dir
        row = {
            "batch": W.ROW_BATCH, "experiment": "site", "family": "s2", "cell": f"s2/W{k}/{seed}", "task_id": task_id,
            "wording_unit": f"s2/W{k}", "seed": seed, "attempt": 1, "counted": counted, "run_id": raw["run_id"],
            "old_run_id": None, "old_record_sha256": None, "old_supersedes": None, "record_sha256": sha(record),
            "status": raw["status"], "result_code": raw["outcome_code"], "infeasible_for_robot": kind == W6.HOOK,
            "hook_judged": kind == W6.HOOK, "beyond_l_carry": None,
            **(MARGINS if kind == W6.HOOK else {key: None for key in MARGINS}),
            "selected_execution": ({"role": "gen0", "exec_index": 0} if kind == W6.HOOK else
                                   None if selected is None else {"role": selected[0], "exec_index": selected[1]}),
            "errored": False, "errored_reason": None, "infra_retries": 0, "evidence_dir": str(evidence),
            "evidence_launch_dir": str(evidence / W6.LAUNCH_NAME) if kind == W6.HOOK else None,
            "cost_usd": 0.4, "executions": len(raw["executions"])}
        assert sorted(row) == sorted(ROW_KEYS)
        self.rows[name] = row
        if kind == W6.HOOK:
            self.add_launch(evidence / W6.LAUNCH_NAME, raw)

    def add_launch(self, launch: Path, raw: dict) -> None:
        job = {"task_id": raw["task_id"], "capability": raw["capability"], "seed": UNITY_SEED, "scene_sha256": SCENE,
               "candidate_id": raw["candidates"][0]["candidate_id"], "purpose": "hazard"}
        write_json(launch / "job.json", job)
        for name in W6.EVIDENCE_FILES[1:]:
            (launch / name).parent.mkdir(parents=True, exist_ok=True)
            (launch / name).write_text("")
        write_json(launch / W6.MARKER_NAME, {
            "schema": W6.MARKER_SCHEMA, "run_id": raw["run_id"], "candidate_id": job["candidate_id"],
            "scene_sha256": SCENE, "control_scene_sha256": None, "not_an_execution": True,
            "does_not_change_result": True, "hook": {"code": HOOK_CODE, "source": f"{HOOK_SOURCE}@{HEAD[:12]}"},
            "seed": UNITY_SEED, "created": "Wed Nov 18 09:00:00 UTC 2026"})
        write_json(launch.parent / W6.SIDECAR_NAME, {
            "schema_version": W6.SIDECAR_SCHEMA, "candidate_id": job["candidate_id"], "scene_sha256": SCENE,
            "capability": raw["capability"], "card_sha256": "e" * 64, "hook_source": HOOK_SOURCE, "judged": True,
            "feasible": False, **MARGINS, "detail": {"pick": "invented"}, "reason": None})

    def add_attempt(self, name: str) -> None:  # an errored attempt of the cell of `sel`: same run_id, renamed dir
        row = dict(self.rows["sel"])
        row.update(counted=False, errored=True, errored_reason="unity_crash", attempt=0, record_sha256=None,
                   evidence_dir=str(Path(row["evidence_dir"]).parents[1] / f"{row['run_id']}-attempt1" / "evidence"))
        self.rows[name] = row

    def save(self, **top) -> None:
        write_json(self.export, {"schema_version": W.EXPORT_SCHEMA, **HEADER, **top,
                                 "rows": [self.rows[n] for n in ROW_ORDER] + self.extra})

    def edit_row(self, name: str, **changes) -> None:
        self.rows[name].update(changes)
        self.save()

    def add_errored(self, run_id: str, cell: str, attempt: int, evidence_dir: str | None = None) -> None:
        row = dict(self.rows["err"])
        runs = Path(row["evidence_dir"]).parents[1]
        row.update(run_id=run_id, cell=cell, attempt=attempt,
                   evidence_dir=evidence_dir or str(runs / f"{run_id}-attempt{attempt}" / "evidence"))
        self.extra.append(row)
        self.save()

    def drop_launch(self, name: str) -> None:
        shutil.rmtree(self.dirs[name] / "evidence" / W6.LAUNCH_NAME)
        write_json(self.dirs[name] / "evidence" / W6.MISSING_NAME, {"note": "launch failed 3 times"})
        self.edit_row(name, evidence_launch_dir=None, selected_execution=None)

    def build(self, batch: str = "b", others=()) -> W6.WP6Batch:
        return W.build_batch(self.export, others, batch=batch, tasks=tasks())

    def write(self, out: Path, batch: str = "b", others=(), **kw) -> dict:
        return W.write_batch(self.build(batch, others), out, converter=CONVERTER, **kw)


@pytest.fixture
def fx(tmp_path):
    return Fx(tmp_path)


def refused(fx: Fx, tmp_path: Path, match: str, others=()) -> None:
    out_root = tmp_path / "adapted"
    out_root.mkdir(exist_ok=True)
    with pytest.raises(C.AdapterError, match=match):
        fx.write(out_root / "refused", "refused", others)
    assert not (out_root / "refused").exists() and not list(out_root.glob(".refused.partial-*"))


# ---- the positive case ---------------------------------------------------------------------------------------------

def test_normal_runs_hook_runs_and_excluded_attempts(fx, tmp_path):
    out = tmp_path / "adapted" / "wp17s2"
    m = fx.write(out, "wp17s2")
    assert [p.name for p in out.glob("run_index.*.json")] == ["run_index.site.json"]  # every row is `site`
    assert sorted(p.name for p in (out / "records").iterdir()) == [IDS["hook"], IDS["hook2"]]
    index = json.loads((out / "run_index.site.json").read_text())
    assert index["schema"] == runner.RUN_INDEX_SCHEMA and index["run_set"] == "wp17s2-site"
    runs = ("fin", "hook", "hook2", "none", "sel")
    assert [Path(r).parent.name for r in index["records"]] == sorted(IDS[n] for n in runs)
    _, selection = runner.index_items(out / "run_index.site.json")
    by_run = {}
    for item in selection.items:
        by_run.setdefault(item.entry.run_id, []).append((item.entry.role, item.entry.index))
    assert by_run[IDS["hook"]] == by_run[IDS["hook2"]] == [("gen0", 0)]
    assert [r for r, _ in by_run[IDS["sel"]]] == ["gen0", "selected"] and [r for r, _ in by_run[IDS["fin"]]] \
        == ["gen0", "final"]
    assert [u["run_id"] for u in selection.unscored] == [IDS["none"]]
    assert m["counts"] == {"rows": 7, "records": 5, "normal": 3, "hook": 2, "excluded": 2,
                           "by_experiment": {"site": 5},
                           "by_kind": {"evidence": 2, "no_evidence": 0, "model_refusal": 1, "other_normal": 2}}
    assert [(e["reason"], e["run_id"], e["row"]) for e in m["excluded"]] == [
        ("errored", IDS["sel"], fx.rows["err"]), ("not_counted", IDS["notc"], fx.rows["notc"])]
    assert {r["run_id"]: r["task_id"] for r in m["runs"]} == {IDS[n]: f"i27-s2-w{RUNS[n][0]}" for n in runs}
    assert {r["run_id"]: r["cell"] for r in m["runs"]} == {IDS[n]: fx.rows[n]["cell"] for n in runs}


def test_manifest_kind_schema_header_and_rules(fx, tmp_path):
    out = tmp_path / "adapted" / "m"
    m = fx.write(out, "m")
    assert m == json.loads((out / "MANIFEST.json").read_text())
    assert (m["schema"], m["kind"], m["batch"]) == ("eval_v4_adapters/wp17s2_manifest/v1", "wp17s2", "m")
    assert W.KIND == C.WP17S2_KIND == "wp17s2" and W.DEFAULT_BATCH == "wp17s2" and W.ROW_BATCH == "wp17-s2"
    assert m["header"] == {"schema_version": "isarc27-v4-wp17s2-runs/v1", **HEADER}  # verbatim, site-only objects
    assert m["rules"] == {**W6.RULES, "task": W.RULES["task"]} and list(m["rules"])[-1] == "task"
    assert m["field_sources"] == {**W6.FIELD_SOURCES, "task": W.FIELD_SOURCES["task"],
                                  "counts.by_kind": W.FIELD_SOURCES["counts.by_kind"],
                                  "header.eval_v4": W.FIELD_SOURCES["header.eval_v4"],
                                  "eval_v4": W.FIELD_SOURCES["eval_v4"]}
    assert "pin at run time" in m["field_sources"]["header.eval_v4"] and "not the scoring version" \
        in m["field_sources"]["header.eval_v4"]
    assert m["eval_v4"] == C._eval_v4_block() and m["header"]["eval_v4"] == HEADER["eval_v4"]
    assert m["inputs"][0] == {"role": "export", "path": str(fx.export), "sha256": sha(fx.export)}


def test_deterministic(fx, tmp_path):
    a, b = tmp_path / "adapted" / "d", tmp_path / "again" / "d"
    fx.write(a, "d", created="2026-01-01T00:00:00+00:00")
    fx.write(b, "d", created="2026-01-01T00:00:00+00:00")
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    assert all((a / rel).read_bytes() == (b / rel).read_bytes() for rel in files)


# ---- the base-task rule (PM R308) ----------------------------------------------------------------------------------

def test_task_info_comes_from_the_base_task():
    for k in range(4, 11):
        info = W.task_info(tasks(), f"i27-s2-w{k}")
        assert info == C.TaskInfo(f"i27-s2-w{k}", base().capability, f"W{k}", base().experiment, base().sources)
    assert base().experiment == "site" and W.TASK_IDS == tuple(f"i27-s2-w{k}" for k in range(4, 11))


@pytest.mark.parametrize("task_id", ["i27-s2-w1", "i27-s2-w3", "i27-s2-w11", "i27-s2-w04", "i27-s5-w4", "s31-a",
                                     "I27-S2-W4", ""])
def test_task_info_refuses_a_task_id_outside_w4_to_w10(task_id):
    assert W.task_info(tasks(), task_id) is None


def test_task_info_needs_the_base_tasks_dev_records():
    with pytest.raises(C.AdapterError, match="base task i27-s2-w1 has no dev record"):
        W.task_info({k: v for k, v in tasks().items() if k != W.BASE_TASK}, "i27-s2-w4")


def test_the_manifest_inputs_record_the_base_mapping(fx, tmp_path):
    m = fx.write(tmp_path / "adapted" / "bm", "bm")
    got = [(i["role"], i["path"], i["sha256"]) for i in m["inputs"] if i["role"].startswith("base_task_record:")]
    seen = sorted({fx.rows[n]["task_id"] for n in ROW_ORDER})  # every row's task, excluded rows too (as WP6)
    assert seen == ["i27-s2-w10", "i27-s2-w4", "i27-s2-w5", "i27-s2-w6", "i27-s2-w7", "i27-s2-w8"]
    assert got == [(f"base_task_record:{t}<-i27-s2-w1", s, C.sha256_file(s)) for t in seen for s in base().sources]
    assert len(base().sources) == 3


@pytest.mark.parametrize("task_id", ["i27-s2-w1", "i27-s2-w3", "i27-s2-w11", "i27-s5-w4"])
def test_a_row_with_a_task_id_outside_w4_to_w10_is_refused(fx, tmp_path, task_id):
    fx.edit_row("notc", task_id=task_id)  # even a row that does not enter the index
    refused(fx, tmp_path, f"task_id '{task_id}' is not a WP17 s2 task id \\(i27-s2-w4 ... i27-s2-w10, PM R308\\)")


def test_a_row_whose_experiment_is_not_the_base_tasks_is_refused(fx, tmp_path):
    fx.edit_row("fin", experiment="stage31")
    refused(fx, tmp_path, "experiment 'stage31' is not 'site', the experiment of the dev records of i27-s2-w1 "
                          "\\(the base task, PM R308\\)$")


def test_the_wp6_experiment_message_still_names_the_rows_task(tmp_path):
    wp6 = WP6Fx(tmp_path)
    wp6.edit_row("fin", experiment="stage31")
    with pytest.raises(C.AdapterError, match=f"the experiment of the dev records of {wp6.rows['fin']['task_id']}$"):
        wp6.build("x")


@pytest.mark.parametrize("pin", [{"tag": "eval-v4-v1.2", "sha": "3" * 40}, {"version": "0.0.1"}, "v1.2", None, []])
def test_header_eval_v4_is_the_run_time_pin_never_read_or_compared(fx, tmp_path, pin):
    fx.save(eval_v4=pin)  # any value: it is copied, not compared with the scorer
    out = tmp_path / "adapted" / "pin"
    m = fx.write(out, "pin")
    assert m["header"]["eval_v4"] == pin and m["eval_v4"] == C._eval_v4_block()
    assert C.identity_check(out, tasks=tasks())["indices"] == 1


def test_a_missing_header_eval_v4_is_not_refused(fx, tmp_path):
    doc = json.loads(fx.export.read_text())
    del doc["eval_v4"]
    write_json(fx.export, doc)
    assert "eval_v4" not in fx.write(tmp_path / "adapted" / "nopin", "nopin")["header"]


# ---- wrong batch / schema; the two paths refuse each other's exports -----------------------------------------------

@pytest.mark.parametrize("batch", ["wp17s2", "wp6", "wp17-s1", "", None])
def test_a_row_batch_other_than_wp17_s2_is_refused(fx, tmp_path, batch):
    fx.edit_row("sel", batch=batch)
    refused(fx, tmp_path, "batch must be 'wp17-s2'")


@pytest.mark.parametrize("schema", [W6.EXPORT_SCHEMA, "isarc27-v4-wp17s2-runs/v2", "isarc27-v4-wp17-s2-runs/v1"])
def test_an_export_schema_other_than_wp17s2_is_refused(fx, tmp_path, schema):
    fx.save(schema_version=schema)
    refused(fx, tmp_path, "schema_version must be 'isarc27-v4-wp17s2-runs/v1'")


def test_the_wp6_path_refuses_a_wp17s2_export_and_its_rows(fx, tmp_path):
    with pytest.raises(C.AdapterError, match="schema_version must be 'isarc27-v4-wp6-runs/v1'"):
        W6.build_batch(fx.export, batch="x", tasks=tasks())
    fx.save(schema_version=W6.EXPORT_SCHEMA)  # with WP6's schema the rows are still refused, by their batch
    with pytest.raises(C.AdapterError, match="batch must be 'wp6'"):
        W6.build_batch(fx.export, batch="x", tasks=tasks())
    fx.save(schema_version=W6.EXPORT_SCHEMA)
    for n in ROW_ORDER:
        fx.rows[n]["batch"] = W6.ROW_BATCH
    fx.save(schema_version=W6.EXPORT_SCHEMA)  # and with WP6's batch too, by their task ids
    with pytest.raises(C.AdapterError, match="task_id 'i27-s2-w6' has no dev record"):
        W6.build_batch(fx.export, batch="x", tasks=tasks())


def test_the_wp17s2_path_refuses_a_wp6_export_and_its_rows(tmp_path):
    wp6 = WP6Fx(tmp_path)
    with pytest.raises(C.AdapterError, match="schema_version must be 'isarc27-v4-wp17s2-runs/v1'"):
        W.build_batch(wp6.export, batch="x", tasks=tasks())
    wp6.save(schema_version=W.EXPORT_SCHEMA)  # with this schema the WP6 rows are still refused, by their batch
    with pytest.raises(C.AdapterError, match="batch must be 'wp17-s2'"):
        W.build_batch(wp6.export, batch="x", tasks=tasks())
    for row in wp6.rows.values():
        row["batch"] = W.ROW_BATCH
    wp6.save(schema_version=W.EXPORT_SCHEMA)  # and with this batch too, by their task ids
    with pytest.raises(C.AdapterError, match="is not a WP17 s2 task id"):
        W.build_batch(wp6.export, batch="x", tasks=tasks())


def test_write_batch_refuses_a_batch_of_another_flavor(tmp_path):
    wp6 = WP6Fx(tmp_path).build("x")
    with pytest.raises(C.AdapterError, match="is a WP6 batch, not a WP17 s2 one"):
        W.write_batch(wp6, tmp_path / "adapted" / "x", converter=CONVERTER)
    assert not (tmp_path / "adapted").exists()


# ---- hook runs, attempts and the other WP6 checks, unchanged --------------------------------------------------------

def test_a_hook_run_with_its_evidence_launch_gets_a_synthesized_record(fx, tmp_path):
    out = tmp_path / "adapted" / "h"
    fx.write(out, "h")
    original = json.loads((fx.dirs["hook"] / "record.json").read_text())
    synth = json.loads((out / "records" / IDS["hook"] / "record.json").read_text())
    assert {k: v for k, v in synth.items() if k != "executions"} == {k: v for k, v in original.items()
                                                                      if k != "executions"}
    assert synth["task_id"] == "i27-s2-w6" and synth["seed"] == 33
    assert synth["executions"] == [{
        "candidate_id": f"cand-{IDS['hook']}", "evidence_dir": fx.rows["hook"]["evidence_launch_dir"],
        "purpose": "hazard", "seed": UNITY_SEED, "perturbations": {},
        "verification": {"outcome_code": HOOK_CODE, "control_outcome_code": None}}]


def test_a_hook_run_without_its_evidence_launch_is_excluded(fx, tmp_path):
    fx.drop_launch("hook")
    out = tmp_path / "adapted" / "nl"
    m = fx.write(out, "nl")
    (entry,) = [e for e in m["excluded"] if e["reason"] == W6.NO_LAUNCH]
    assert entry["run_id"] == IDS["hook"] and entry["row"] == fx.rows["hook"]
    assert entry["feasibility_hook_sha256"] == sha(fx.dirs["hook"] / "evidence" / W6.SIDECAR_NAME)
    assert entry["evidence_launch_missing_sha256"] == sha(fx.dirs["hook"] / "evidence" / W6.MISSING_NAME)
    assert m["counts"]["hook"] == 1 and not (out / "records" / IDS["hook"]).exists()
    assert C.identity_check(out, tasks=tasks()) == {"records": 1, "indices": 1, "entries": 4}


# ---- counts.by_kind (PM R315) --------------------------------------------------------------------------------------

def test_by_kind_counts_the_three_kinds_and_the_ordinary_normal_runs(fx, tmp_path):
    fx.drop_launch("hook2")  # hook with launch (hook), hook without (hook2), model refusal (none), normal (sel, fin)
    out = tmp_path / "adapted" / "bk"
    m = fx.write(out, "bk")
    assert m["counts"]["by_kind"] == {"evidence": 1, "no_evidence": 1, "model_refusal": 1, "other_normal": 2}
    assert sum(m["counts"]["by_kind"].values()) == sum(fx.rows[n]["counted"] for n in ROW_ORDER) == 5
    assert m["counts"]["records"] == 4 and m["counts"]["hook"] == 1 and m["counts"]["normal"] == 3
    assert list(m["counts"])[-1] == "by_kind"
    _, selection = runner.index_items(out / "run_index.site.json")
    assert [u["run_id"] for u in selection.unscored] == [IDS["none"]]  # the model refusal: indexed, unscored
    assert C.identity_check(out, tasks=tasks()) == {"records": 1, "indices": 1, "entries": 4}


def make_refusal(fx: Fx, name: str) -> None:
    """Row and record of `name` say MODEL_REFUSAL (invented; the record keeps its executions)."""
    path = fx.dirs[name] / "record.json"
    raw = json.loads(path.read_text())
    raw["outcome_code"] = W.MODEL_REFUSAL
    write_json(path, raw)
    fx.rows[name].update(record_sha256=sha(path), result_code=W.MODEL_REFUSAL)
    fx.save()


def test_by_kind_counts_only_counted_rows(fx, tmp_path):
    make_refusal(fx, "notc")  # a not counted row (with an execution) is in no kind
    m = fx.write(tmp_path / "adapted" / "bk2", "bk2")
    assert m["counts"]["by_kind"] == {"evidence": 2, "no_evidence": 0, "model_refusal": 1, "other_normal": 2}


@pytest.mark.parametrize("name", ["sel", "fin"])
def test_a_model_refusal_with_a_scored_execution_is_refused_not_counted(fx, tmp_path, name):
    make_refusal(fx, name)  # PM R315: a model refusal is MODEL_REFUSAL and no execution; this one has a scored one
    refused(fx, tmp_path, f"rows\\[\\d+\\] {IDS[name]}: counted as model_refusal \\(PM R315\\) but eval_v4 scores "
                          f"an execution")


def test_by_kind_fails_closed():
    run = W6.Run(row_index=0, run_id="r", cell="c", experiment="site", task_id="i27-s2-w4", kind=W6.NORMAL,
                 record_path=Path("/x/record.json"), record_sha256="0" * 64)
    assert W.kind_counts([run], {0: {"result_code": "SYNTH"}}) == {"evidence": 0, "no_evidence": 0,
                                                                   "model_refusal": 0, "other_normal": 1}
    with pytest.raises(C.AdapterError, match="are not the counted rows"):
        W.kind_counts([run], {0: {"result_code": "SYNTH"}, 1: {"result_code": "SYNTH"}})
    refusal = W6.Run(**{**run.__dict__, "unscored": True})
    assert W.kind_counts([refusal], {0: {"result_code": W.MODEL_REFUSAL}})["model_refusal"] == 1
    with pytest.raises(C.AdapterError, match="counted as model_refusal"):
        W.kind_counts([run], {0: {"result_code": W.MODEL_REFUSAL}})  # not unscored: a scored execution
    with pytest.raises(C.AdapterError, match="does not sum to the 1 counted rows"):
        W.kind_counts([W6.Run(**{**run.__dict__, "kind": "other"})], {0: {"result_code": "SYNTH"}})


def test_a_wp6_manifest_has_no_by_kind(tmp_path):
    m = WP6Fx(tmp_path).write(tmp_path / "adapted" / "w6", "w6")
    assert "by_kind" not in m["counts"] and W6.WP6.kind_counts is None


def test_the_hook_source_is_checked_against_head_site(fx, tmp_path):
    fx.save(head={"site": "c3" * 20})  # head is an object with the single key `site`; the marker names b2b2...
    refused(fx, tmp_path, "hook.source is not the sidecar's hook_source")


def test_a_run_id_whose_attempts_are_all_errored_is_valid(fx, tmp_path):
    for attempt in (1, 2, 3):
        fx.add_errored("wp17s2-v1-lost", "s2/W9/11", attempt)
    m = fx.write(tmp_path / "adapted" / "lost", "lost")
    assert [e["reason"] for e in m["excluded"]] == ["errored", "not_counted", "errored", "errored", "errored"]


def test_an_errored_attempt_on_the_counted_rows_path_is_refused(fx, tmp_path):
    fx.edit_row("err", evidence_dir=fx.rows["sel"]["evidence_dir"])
    refused(fx, tmp_path, "official path")


def test_two_live_rows_of_one_run_id_are_refused(fx, tmp_path):
    fx.edit_row("err", errored=False)
    refused(fx, tmp_path, "are not just the one counted row")


def test_a_dev_set_run_id_is_refused(tmp_path):
    refused(Fx(tmp_path, ids={"fin": sorted(devset.devset_run_ids())[0]}), tmp_path, "dev-set run_id")


def test_a_run_id_also_in_an_other_export_is_refused(fx, tmp_path):
    other = write_json(tmp_path / "wp6.json", {"schema_version": "x", "rows": [{"run_id": IDS["fin"]}]})
    refused(fx, tmp_path, "must be disjoint", [other])


def test_a_marker_with_one_key_more_is_refused(fx, tmp_path):
    marker = fx.dirs["hook"] / "evidence" / W6.LAUNCH_NAME / W6.MARKER_NAME
    write_json(marker, {**json.loads(marker.read_text()), "extra": 1})
    refused(fx, tmp_path, "exactly the keys")


# ---- check: rebuilt from the MANIFEST byte for byte ----------------------------------------------------------------

def test_identity_check_round_trip(fx, tmp_path):
    other = write_json(tmp_path / "wp6.json", {"schema_version": "x", "rows": [{"run_id": "wp6-v1-x"}]})
    out = tmp_path / "adapted" / "i"
    fx.write(out, "i", [other])
    assert C.identity_check(out, tasks=tasks()) == {"records": 2, "indices": 1, "entries": 5}
    assert C.identity_check(out) == {"records": 2, "indices": 1, "entries": 5}  # the checkout's own dev records


@pytest.mark.parametrize("damage", ["index", "synthesized", "manifest", "export", "base_role"])
def test_identity_check_sees_a_difference(fx, tmp_path, damage):
    out = tmp_path / "adapted" / "c"
    fx.write(out, "c")
    victim = {"index": out / "run_index.site.json", "synthesized": out / "records" / IDS["hook"] / "record.json",
              "manifest": out / "MANIFEST.json", "base_role": out / "MANIFEST.json"}.get(damage)
    if damage == "export":
        fx.save(notes="changed")
    elif damage == "manifest":
        victim.write_text(victim.read_text().replace('"normal": 3', '"normal": 4'))
    elif damage == "base_role":
        victim.write_text(victim.read_text().replace("<-i27-s2-w1", "<-i27-s2-w2"))
    else:
        victim.write_text(victim.read_text() + " ")
    with pytest.raises(C.AdapterError, match="sha256|differ"):
        C.identity_check(out, tasks=tasks())


def test_a_wp17s2_manifest_is_not_checked_as_a_wp6_one(fx, tmp_path):
    out = tmp_path / "adapted" / "k"
    fx.write(out, "k")
    m = json.loads((out / "MANIFEST.json").read_text())
    with pytest.raises(C.AdapterError, match="is not eval_v4_adapters/wp6_manifest/v1"):
        W6.identity_check(out, m, tasks=tasks())


# ---- the command ---------------------------------------------------------------------------------------------------

def test_cli_wp17s2_and_check(fx, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    assert build_parser().parse_args(["wp17s2", "--export", "e"]).batch == "wp17s2"
    out_root = tmp_path / "adapted"
    args = ["wp17s2", "--export", str(fx.export), "--out-root", str(out_root)]
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "run_index.site.json  run_set wp17s2-site  records 5" in text and "normal 3, hook 2, excluded 2" in text
    assert "by kind evidence 2, no_evidence 0, model_refusal 1, other_normal 2" in text
    assert "INFEASIBLE" not in text and "failed" not in text  # no verdict value is printed
    assert json.loads((out_root / "wp17s2" / "MANIFEST.json").read_text())["kind"] == "wp17s2"
    assert main(args) == 2 and "exists" in capsys.readouterr().err
    assert main(["check", str(out_root / "wp17s2")]) == 0
    assert "identical" in capsys.readouterr().out
    fx.edit_row("sel", batch="wp17s2")
    assert main(args + ["--batch", "d"]) == 2
    assert "batch must be 'wp17-s2'" in capsys.readouterr().err and not (out_root / "d").exists()


def test_the_cli_refuses_a_dirty_converter_and_a_foreign_data_root(fx, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": True})
    base_args = ["wp17s2", "--export", str(fx.export), "--out-root", str(tmp_path / "adapted")]
    assert main(base_args) == 2 and "dirty" in capsys.readouterr().err
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    assert main(base_args + ["--data-root", str(tmp_path)]) == 2 and "--allow-test-data-root" in capsys.readouterr().err
