"""tools/eval_v4_adapters/wp6.py: Lane C's WP6 rerun export (isarc27-v4-wp6-runs/v1) -> eval_v4 run indices. Synthetic
runs (status and outcome values here are made up) laid out as Lane C does, <tmp>/<experiment>/raw/runs/<run_id>/, from
copies of the repo's dev records (read through eval_v4.devset) under new run_ids that are not in the dev set; a hook run
(INFEASIBLE_FOR_ROBOT) has no execution and an evidence launch with a marker."""

import functools
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from eval_v4 import devset, runner
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp6 as W
from tools.eval_v4_adapters.__main__ import build_parser, main

CONVERTER = {"commit": "0" * 40, "dirty": False}
HOOK_CODE = "INFEASIBLE_FOR_ROBOT"
UNITY_SEED = 1547519201
SCENE = "a" * 64
CONTROL_SCENE = "c" * 64
IDS = {n: f"wp6-v1-{n}" for n in ("sel", "fin", "gen", "none", "hook", "hook2", "notc")}
# name -> (kind, experiment, the roles eval_v4 reads of the dev record the run is copied from)
SOURCES = {
    "sel": (W.NORMAL, "stage31", ("gen0", "selected")), "fin": (W.NORMAL, "site", ("gen0", "final")),
    "gen": (W.NORMAL, "stage31", ("gen0",)), "none": (W.NORMAL, "stage31", ()),
    "hook": (W.HOOK, "site", ()), "hook2": (W.HOOK, "stage31", ()), "notc": (W.NORMAL, "stage31", ("gen0",)),
}
ROW_ORDER = ("sel", "fin", "hook", "gen", "err", "none", "hook2", "notc")  # not the run_id order
HOOK_SOURCE = "reach.py:hook"
MARGINS = {"pick_margin_m": -0.12, "place_margin_m": -0.3, "worst_margin_m": -0.3}  # a hook row's, == its sidecar's
HEADER = {"branch": "wp6-rerun", "head": {"stage31": "a1" * 20, "site": "b2" * 20},  # head: {experiment: commit}
          "runtime_lock_sha256": "1" * 64, "models_lock_sha256": "2" * 64, "unity_project_clean": "",
          "physics_lock": True, "eval_v4": {"tag": "eval-v4-v1.2", "sha": "3" * 40},
          "registration": {"sha256": "4" * 64}, "exporter": {"commit": "5" * 40}, "counts": {"runs": 6},
          "notes": "synthetic"}


def source_of(experiment: str) -> str:
    """The marker's hook.source: the sidecar's hook_source + "@" + the first 12 characters of head[experiment]."""
    return f"{HOOK_SOURCE}@{HEADER['head'][experiment][:12]}"


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@functools.cache
def tasks() -> dict:
    return C.task_infos()


@functools.cache
def dev_records() -> tuple:
    return tuple(devset.load_records())


def pick(experiment: str, roles: tuple) -> devset.RunRecord:
    """The first dev record of the experiment whose eval_v4 roles are `roles` (no executions at all for ())."""
    for r in dev_records():
        if r.experiment == experiment and tuple(e.role for e in devset.entries_of(r)) == roles \
                and (roles or not r.executions):
            return r
    raise LookupError((experiment, roles))


def write_json(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n")
    return path


def reading(record: devset.RunRecord) -> tuple[str, int] | None:
    """What a correct export says of a normal run's selected_execution: the role the report uses and its position."""
    entries = devset.entries_of(record)
    if not entries:
        return None
    role = "selected" if record.selection is not None else ("final" if len(entries) > 1 else "gen0")
    return role, next(e.index for e in entries if e.role == role)


class Fx:
    """An export and its runs (Lane C's layout) built in tmp_path. Every row of ROW_ORDER but `err` (an errored attempt
    that shares the run_id of `sel`, as a re-opened attempt does) is a run or an attempt of its own."""

    def __init__(self, tmp_path: Path, ids: dict | None = None):
        self.root = (tmp_path / "wp6-rerun").resolve()
        self.export = self.root / "export.json"
        self.ids = {**IDS, **(ids or {})}
        self.rows, self.dirs, self.sources, self.extra = {}, {}, {}, []
        for name in ROW_ORDER:
            (self.add_attempt if name == "err" else self.add_run)(name)
        self.save()

    def add_run(self, name: str) -> None:
        kind, experiment, roles = SOURCES[name]
        source = pick(experiment, roles)
        raw = json.loads(Path(source.record_path).read_text())
        raw["run_id"] = run_id = self.ids[name]
        raw["status"] = raw.get("status") or "failed"
        raw["outcome_code"] = raw.get("outcome_code") or "MODEL_REFUSAL"
        if kind == W.HOOK:
            raw.update(executions=[], selection=None, status="failed", outcome_code=HOOK_CODE,
                       candidates=[{"candidate_id": f"cand-{run_id}", "round": 0, "parent_id": None}])
        run_dir = self.root / experiment / "raw" / "runs" / run_id
        record = write_json(run_dir / "record.json", raw)
        evidence = run_dir / "evidence"
        selected = None if kind == W.HOOK else reading(source)
        self.dirs[name], self.sources[name] = run_dir, source
        self.rows[name] = {
            "batch": "wp6", "experiment": experiment, "family": "c02", "cell": f"cell/{name}",
            "task_id": raw["task_id"], "wording_unit": "c02/C", "seed": raw["seed"], "attempt": 1, "counted": True,
            "run_id": run_id, "old_run_id": source.run_id, "old_record_sha256": "0" * 64,
            "record_sha256": sha(record), "status": raw["status"], "result_code": raw["outcome_code"],
            "infeasible_for_robot": kind == W.HOOK,
            **(MARGINS if kind == W.HOOK else {key: None for key in MARGINS}),
            "selected_execution": ({"role": "gen0", "exec_index": 0} if kind == W.HOOK else
                                   None if selected is None else {"role": selected[0], "exec_index": selected[1]}),
            "errored": False, "errored_reason": None, "infra_retries": 0, "evidence_dir": str(evidence),
            "evidence_launch_dir": str(evidence / "evidence-launch") if kind == W.HOOK else None,
            "cost_usd": 0.5, "executions": len(raw["executions"]), "old_supersedes": None}
        if kind == W.HOOK:
            self.add_launch(evidence / "evidence-launch", raw, experiment)
        if name == "notc":
            self.rows[name].update(counted=False)

    def add_launch(self, launch: Path, raw: dict, experiment: str) -> None:
        job = {"task_id": raw["task_id"], "capability": raw["capability"], "seed": UNITY_SEED, "scene_sha256": SCENE,
               "candidate_id": raw["candidates"][0]["candidate_id"], "purpose": "hazard"}
        write_json(launch / "job.json", job)
        for name in W.EVIDENCE_FILES[1:]:  # six files that are only checked for existence (empty content)
            (launch / name).parent.mkdir(parents=True, exist_ok=True)
            (launch / name).write_text("")
        write_json(launch / W.MARKER_NAME, {
            "schema": W.MARKER_SCHEMA, "run_id": raw["run_id"], "candidate_id": job["candidate_id"],
            "scene_sha256": SCENE, "control_scene_sha256": None, "not_an_execution": True,
            "does_not_change_result": True, "hook": {"code": HOOK_CODE, "source": source_of(experiment)},
            "seed": UNITY_SEED, "created": "Sun Nov 15 07:30:00 UTC 2026"})
        write_json(launch.parent / W.SIDECAR_NAME, {  # <evidence_dir>/feasibility_hook.json
            "schema_version": W.SIDECAR_SCHEMA, "candidate_id": job["candidate_id"], "scene_sha256": SCENE,
            "capability": raw["capability"], "card_sha256": "e" * 64, "hook_source": HOOK_SOURCE, "judged": True,
            "feasible": False, **MARGINS, "detail": {"pick": "out of reach"}, "reason": None})

    def add_attempt(self, name: str) -> None:  # an errored attempt of the cell of `sel`: same run_id, renamed dir
        row = dict(self.rows["sel"])
        row.update(counted=False, errored=True, errored_reason="unity_crash", attempt=0, record_sha256=None,
                   evidence_dir=str(Path(row["evidence_dir"]).parents[1] / f"{row['run_id']}-attempt1" / "evidence"))
        self.rows[name] = row

    # -- editing the export or the files it points to (the export is saved again) ------------------------------------
    def save(self, **top) -> None:
        write_json(self.export, {"schema_version": W.EXPORT_SCHEMA, **HEADER, **top,
                                 "rows": [self.rows[n] for n in ROW_ORDER] + self.extra})

    def edit_row(self, name: str, **changes) -> None:
        self.rows[name].update(changes)
        self.save()

    def edit_record(self, name: str, edit, *, resync: bool = True) -> None:
        path = self.dirs[name] / "record.json"
        raw = json.loads(path.read_text())
        edit(raw)
        write_json(path, raw)
        if resync:
            self.rows[name]["record_sha256"] = sha(path)
            self.save()

    def edit_export(self, edit) -> None:
        self.edit_json(self.export, edit)

    def add_errored(self, run_id: str, cell: str, attempt: int, evidence_dir: str | None = None) -> dict:
        """An errored attempt row (appended after the others) of its own directory, renamed as C keeps old attempts."""
        row = dict(self.rows["err"])
        runs = Path(row["evidence_dir"]).parents[1]
        row.update(run_id=run_id, cell=cell, attempt=attempt,
                   evidence_dir=evidence_dir or str(runs / f"{run_id}-attempt{attempt}" / "evidence"))
        self.extra.append(row)
        self.save()
        return row

    def drop_launch(self, name: str, *, note: bool = True) -> None:
        """A hook row whose evidence launch failed after the retries: no launch directory, evidence_launch_dir null,
        selected_execution null (no result file exists for the run; Lane C's export writes null) and C's note
        evidence-launch.missing.json."""
        shutil.rmtree(self.launch(name))
        if note:
            write_json(self.dirs[name] / "evidence" / W.MISSING_NAME, {"note": "launch failed 3 times"})
        self.edit_row(name, evidence_launch_dir=None, selected_execution=None)

    def launch(self, name: str) -> Path:
        return self.dirs[name] / "evidence" / "evidence-launch"

    def sidecar(self, name: str) -> Path:
        return self.dirs[name] / "evidence" / W.SIDECAR_NAME

    def edit_sidecar(self, name: str, edit) -> None:
        self.edit_json(self.sidecar(name), edit)

    def edit_json(self, path: Path, edit) -> None:
        doc = json.loads(path.read_text())
        edit(doc)
        write_json(path, doc)

    def edit_marker(self, name: str, edit) -> None:
        self.edit_json(self.launch(name) / W.MARKER_NAME, edit)

    def edit_job(self, name: str, edit) -> None:
        self.edit_json(self.launch(name) / "job.json", edit)

    def build(self, batch: str = "b", others=()) -> W.WP6Batch:
        return W.build_batch(self.export, others, batch=batch, tasks=tasks())

    def write(self, out: Path, batch: str = "b", others=(), **kw) -> dict:
        return W.write_batch(self.build(batch, others), out, converter=CONVERTER, **kw)


@pytest.fixture
def fx(tmp_path):
    return Fx(tmp_path)


def refused(fx: Fx, tmp_path: Path, match: str, others=()) -> None:
    """The batch is refused and nothing is left behind: no batch directory, no staging directory."""
    out_root = tmp_path / "adapted"
    out_root.mkdir(exist_ok=True)
    with pytest.raises(C.AdapterError, match=match):
        fx.write(out_root / "refused", "refused", others)
    assert not (out_root / "refused").exists() and not list(out_root.glob(".refused.partial-*"))


def other_export(tmp_path: Path, *run_ids: str) -> Path:
    return write_json(tmp_path / "smoke.json", {"schema_version": "x", "rows": [{"run_id": r} for r in run_ids]})


# ---- the positive case ---------------------------------------------------------------------------------------------

def test_a_normal_run_a_hook_run_and_two_excluded_attempts(fx, tmp_path):
    smoke = other_export(tmp_path, "wp6-smoke-1", "wp6-smoke-2")
    out = tmp_path / "adapted" / "wp6-t"
    m = fx.write(out, "wp6-t", [smoke])
    assert sorted(p.name for p in out.glob("run_index.*.json")) == ["run_index.site.json", "run_index.stage31.json"]
    assert sorted(p.name for p in (out / "records").iterdir()) == [IDS["hook"], IDS["hook2"]]  # only synthesized ones
    by_run = {}
    for experiment, runs in (("site", ["fin", "hook"]), ("stage31", ["gen", "hook2", "none", "sel"])):
        path = out / f"run_index.{experiment}.json"
        index = json.loads(path.read_text())
        assert index["schema"] == runner.RUN_INDEX_SCHEMA == "eval_v4/run_index/v1"
        assert index["run_set"] == f"wp6-t-{experiment}" and index["experiment"] == experiment
        assert [Path(r).parent.name for r in index["records"]] == sorted(IDS[n] for n in runs)  # sorted by run_id
        for n in runs:
            entry = next(r for r in index["records"] if Path(r).parent.name == IDS[n])
            if n.startswith("hook"):
                assert entry == f"records/{IDS[n]}/record.json"
            else:  # in place: the original record.json, relative to the index file (never copied)
                assert entry == os.path.relpath(fx.dirs[n] / "record.json", out.resolve())
                assert (path.parent / entry).resolve() == fx.dirs[n] / "record.json"
        run_set, selection = runner.index_items(path)
        assert run_set == index["run_set"]
        for item in selection.items:
            by_run.setdefault(item.entry.run_id, []).append(item)
        assert [u["run_id"] for u in selection.unscored] == ([IDS["none"]] if experiment == "stage31" else [])
    roles = {n: [(i.entry.role, i.entry.index) for i in by_run[IDS[n]]] for n in ("sel", "fin", "gen", "hook", "hook2")}
    assert roles["sel"][0][0] == "gen0" and roles["sel"][1][0] == "selected"
    assert roles["fin"][0][0] == "gen0" and roles["fin"][1][0] == "final" and roles["gen"] == [("gen0", 0)]
    assert roles["hook"] == roles["hook2"] == [("gen0", 0)]
    assert IDS["none"] not in by_run
    for n in ("sel", "fin", "gen"):  # the row's selected_execution is the report's entry
        sel = fx.rows[n]["selected_execution"]
        assert (sel["role"], sel["exec_index"]) in roles[n]
    assert m["counts"] == {"rows": 8, "records": 6, "normal": 4, "hook": 2, "excluded": 2,
                           "by_experiment": {"site": 2, "stage31": 4}}


def test_the_hook_runs_synthesized_record_differs_from_the_original_only_in_executions(fx, tmp_path):
    out = tmp_path / "adapted" / "h"
    fx.write(out, "h")
    for n in ("hook", "hook2"):
        original = json.loads((fx.dirs[n] / "record.json").read_text())
        synth_path = out / "records" / IDS[n] / "record.json"
        synth = json.loads(synth_path.read_text())
        marker = json.loads((fx.launch(n) / W.MARKER_NAME).read_text())
        assert original["executions"] == [] and original["selection"] is None
        assert list(synth) == list(original)  # no key added, none moved
        assert {k: v for k, v in synth.items() if k != "executions"} == {k: v for k, v in original.items()
                                                                          if k != "executions"}
        assert synth["executions"] == [{
            "candidate_id": marker["candidate_id"], "evidence_dir": fx.rows[n]["evidence_launch_dir"],
            "purpose": "hazard", "seed": UNITY_SEED, "perturbations": {},
            "verification": {"outcome_code": HOOK_CODE, "control_outcome_code": None}}]
        assert synth["seed"] == fx.rows[n]["seed"] != UNITY_SEED  # the cell seed is the record's, not the launch's
        assert synth_path.read_text() == C.dumps(synth)  # convert's JSON formatting
        assert fx.rows[n]["evidence_launch_dir"] == f"{fx.rows[n]['evidence_dir']}/evidence-launch"


def test_eval_v4_reads_the_hook_run_as_its_gen0_execution(fx, tmp_path):
    out = tmp_path / "adapted" / "v"
    fx.write(out, "v")
    _, selection = runner.index_items(out / "run_index.site.json")
    (item,) = [i for i in selection.items if i.entry.run_id == IDS["hook"]]
    assert (item.entry.role, item.entry.index, item.entry.same_execution) == ("gen0", 0, False)
    assert item.entry.execution.evidence_dir == fx.rows["hook"]["evidence_launch_dir"]
    assert item.entry.execution.purpose == "hazard" and item.entry.execution.seed == UNITY_SEED
    assert item.entry.seed == fx.rows["hook"]["seed"]
    assert item.verdict.declared_infeasible and item.verdict.run_status == "failed"
    assert item.verdict.verdict_index == 0
    assert item.verdict.executions[0] == {"outcome_code": HOOK_CODE, "control_outcome_code": None,
                                          "control_passed": None}


def test_the_original_records_are_never_changed_or_copied(fx, tmp_path):
    before = {n: sha(fx.dirs[n] / "record.json") for n in fx.dirs}
    out = tmp_path / "adapted" / "u"
    fx.write(out, "u")
    assert {n: sha(fx.dirs[n] / "record.json") for n in fx.dirs} == before
    assert [p.name for p in out.rglob("record.json")] == ["record.json", "record.json"]  # the two synthesized ones


def test_manifest(fx, tmp_path):
    smoke = other_export(tmp_path, "wp6-smoke-1")
    out = tmp_path / "adapted" / "m"
    m = fx.write(out, "m", [smoke])
    assert m == json.loads((out / "MANIFEST.json").read_text())
    assert m["schema"] == W.MANIFEST_SCHEMA and m["kind"] == W.KIND == C.WP6_KIND and m["batch"] == "m"
    assert m["converter"]["commit"] == CONVERTER["commit"] and m["converter"]["source_sha256"] == C.converter_sha256()
    assert m["eval_v4"]["source_sha256"] == runner.source_sha256()
    roles = [(i["role"], i["path"], i["sha256"]) for i in m["inputs"]][:2]
    assert roles == [("export", str(fx.export), sha(fx.export)), ("other_export", str(smoke.resolve()), sha(smoke))]
    assert m["header"] == {"schema_version": W.EXPORT_SCHEMA, **HEADER}  # the export's top-level keys but rows
    assert [r["run_id"] for r in m["runs"]] == sorted(IDS[n] for n in ("sel", "fin", "gen", "none", "hook", "hook2"))
    for r in m["runs"]:
        n = next(k for k, v in IDS.items() if v == r["run_id"])
        assert r["cell"] == f"cell/{n}" and r["kind"] == (W.HOOK if n.startswith("hook") else W.NORMAL)
        assert r["record"] == str(fx.dirs[n] / "record.json") and r["record_sha256"] == fx.rows[n]["record_sha256"]
        assert "status" not in r and "result_code" not in r  # nothing of the verdict side
        if r["kind"] == W.HOOK:
            assert r["marker_sha256"] == sha(fx.launch(n) / W.MARKER_NAME)
            assert r["feasibility_hook_sha256"] == sha(fx.sidecar(n))
            assert r["synthesized_record_sha256"] == sha(out / r["synthesized_record"])
        else:
            assert r["marker_sha256"] is None and r["synthesized_record"] is None \
                and r["synthesized_record_sha256"] is None and r["feasibility_hook_sha256"] is None
    assert [(e["reason"], e["run_id"], e["row"]) for e in m["excluded"]] == [
        ("errored", IDS["sel"], fx.rows["err"]), ("not_counted", IDS["notc"], fx.rows["notc"])]
    assert m["counts"]["normal"] == 4 and m["counts"]["hook"] == 2 and m["counts"]["excluded"] == 2
    for idx in m["indices"]:
        assert idx["sha256"] == sha(out / idx["file"])


def test_the_export_needs_only_its_schema_and_rows_and_for_hook_runs_its_head(fx, tmp_path):
    doc = json.loads(fx.export.read_text())
    write_json(fx.export, {"schema_version": doc["schema_version"], "head": doc["head"], "rows": doc["rows"]})
    assert fx.build().header == {"schema_version": W.EXPORT_SCHEMA, "head": HEADER["head"]}


def test_a_control_arm_with_the_markers_hash_is_accepted(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(control_scene_sha256=CONTROL_SCENE))
    write_json(fx.launch("hook") / "control" / "job.json", {"scene_sha256": CONTROL_SCENE})
    fx.write(tmp_path / "adapted" / "k", "k")


def test_an_out_root_behind_a_symlink_still_resolves(fx, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    fx.write(tmp_path / "link" / "s", "s")  # the staging re-read with runner.index_items would fail on a wrong path
    index = json.loads((real / "s" / "run_index.stage31.json").read_text())
    assert (real / "s" / next(r for r in index["records"] if IDS["sel"] in r)).resolve() \
        == fx.dirs["sel"] / "record.json"


def test_deterministic(fx, tmp_path):
    a, b = tmp_path / "adapted" / "d", tmp_path / "again" / "d"
    fx.write(a, "d", created="2026-01-01T00:00:00+00:00")
    fx.write(b, "d", created="2026-01-01T00:00:00+00:00")
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    for rel in files:
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel


# ---- check: rebuilt from the MANIFEST byte for byte ----------------------------------------------------------------

def test_identity_check_rebuilds_byte_for_byte(fx, tmp_path):
    smoke = other_export(tmp_path, "wp6-smoke-1")
    out = tmp_path / "adapted" / "i"
    fx.write(out, "i", [smoke])
    assert C.identity_check(out, tasks=tasks()) == {"records": 2, "indices": 2, "entries": 6}
    assert C.identity_check(out) == {"records": 2, "indices": 2, "entries": 6}  # with the checkout's own dev records


@pytest.mark.parametrize("damage", ["index", "synthesized", "manifest"])
def test_identity_check_sees_a_changed_file(fx, tmp_path, damage):
    out = tmp_path / "adapted" / "c"
    fx.write(out, "c")
    victim = {"index": out / "run_index.site.json", "synthesized": out / "records" / IDS["hook"] / "record.json",
              "manifest": out / "MANIFEST.json"}[damage]
    victim.write_text(victim.read_text().replace('"normal": 4', '"normal": 5') if damage == "manifest"
                      else victim.read_text() + " ")
    with pytest.raises(C.AdapterError, match="differ"):
        C.identity_check(out, tasks=tasks())


@pytest.mark.parametrize("damage", ["export", "record", "marker"])
def test_identity_check_sees_a_changed_input(fx, tmp_path, damage):
    out = tmp_path / "adapted" / "x"
    fx.write(out, "x")
    if damage == "export":
        fx.save(notes="changed")
    elif damage == "record":
        fx.edit_record("gen", lambda d: d.update(wall_s=1), resync=False)
    else:
        fx.edit_marker("hook", lambda d: d.update(created="later"))
    with pytest.raises(C.AdapterError, match="sha256|differ"):
        C.identity_check(out, tasks=tasks())


# ---- negative tests: each is refused and leaves no output directory ------------------------------------------------
# 1-11: the evidence-launch marker

def test_neg_01_marker_with_one_key_more(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(extra=1))
    refused(fx, tmp_path, "exactly the keys")


def test_neg_02_marker_with_one_key_less(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.pop("created"))
    refused(fx, tmp_path, "exactly the keys")


def test_neg_03_marker_schema(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(schema="isarc27-wp6-evidence-launch/v2"))
    refused(fx, tmp_path, "schema")


def test_neg_04_marker_run_id(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(run_id=IDS["hook2"]))
    refused(fx, tmp_path, "run_id is not the record's")


def test_neg_05_marker_candidate_id(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(candidate_id="cand-other"))
    refused(fx, tmp_path, "candidate_id")


def test_neg_06_marker_scene_sha256(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(scene_sha256="b" * 64))
    refused(fx, tmp_path, "scene_sha256 is not job.json's")


def test_neg_07_control_scene_null_but_a_control_directory(fx, tmp_path):
    write_json(fx.launch("hook") / "control" / "job.json", {"scene_sha256": CONTROL_SCENE})
    refused(fx, tmp_path, "control_scene_sha256 is null but")


def test_neg_08_marker_seed_is_not_job_seed(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(seed=UNITY_SEED + 1))
    refused(fx, tmp_path, "seed is not job.json's")


def test_neg_09_marker_seed_is_a_bool(fx, tmp_path):
    fx.edit_job("hook", lambda d: d.update(seed=1))  # True == 1: only a type check refuses it
    fx.edit_marker("hook", lambda d: d.update(seed=True))
    refused(fx, tmp_path, "seed must be an integer")


def test_neg_10_not_an_execution_is_1(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(not_an_execution=1))
    refused(fx, tmp_path, "not_an_execution must be the JSON value true")


def test_neg_11_hook_code(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(hook={"code": "PLACED", "source": "reach.py:hook"}))
    refused(fx, tmp_path, "hook must be")


# 12-13, 22-25 and the rest of the list

def test_neg_12_hook_record_with_executions(fx, tmp_path):
    execution = {"candidate_id": "cand-wp6-v1-hook", "evidence_dir": "/x", "purpose": "hazard", "seed": 1,
                 "perturbations": {}}
    fx.edit_record("hook", lambda d: d.update(executions=[execution]))
    refused(fx, tmp_path, "executions \\[\\]")


def test_neg_13_record_sha256(fx, tmp_path):
    fx.edit_row("sel", record_sha256="0" * 64)
    refused(fx, tmp_path, "sha256 is not row.record_sha256")


def test_neg_14_run_id_in_the_dev_set(tmp_path):
    dev_id = sorted(devset.devset_run_ids())[0]
    refused(Fx(tmp_path, ids={"gen": dev_id}), tmp_path, "dev-set run_id")


def test_neg_15_one_cell_with_two_counted_rows(fx, tmp_path):
    fx.edit_row("fin", cell=fx.rows["sel"]["cell"])
    refused(fx, tmp_path, "already has the counted row")


@pytest.mark.parametrize("bad", ["wp6 gen", "wp6/gen", ".wp6-gen", "", "wp6-gén", 5])
def test_neg_16_run_id_characters(fx, tmp_path, bad):
    fx.edit_row("gen", run_id=bad)
    refused(fx, tmp_path, "run_id")


def test_neg_17_run_id_also_in_an_other_export(fx, tmp_path):
    refused(fx, tmp_path, "must be disjoint", [other_export(tmp_path, "wp6-smoke-1", IDS["gen"])])


def test_neg_18_normal_run_selected_execution_is_not_an_entry_of_entries_of(fx, tmp_path):
    fx.edit_row("sel", selected_execution={"role": "selected", "exec_index": 99})
    refused(fx, tmp_path, "not an entry of devset.entries_of")


def test_neg_19_hook_run_selected_execution_is_not_gen0_0(fx, tmp_path):
    fx.edit_row("hook", selected_execution={"role": "gen0", "exec_index": 1})
    refused(fx, tmp_path, "selected_execution is")


@pytest.mark.parametrize("name", W.EVIDENCE_FILES)
def test_neg_20_a_missing_evidence_file(fx, tmp_path, name):
    (fx.launch("hook") / name).unlink()
    refused(fx, tmp_path, f"missing in .*{name}")


def test_neg_21_the_output_directory_exists(fx, tmp_path, capsys, monkeypatch):
    out = tmp_path / "adapted" / "taken"
    out.mkdir(parents=True)
    (out / "keep").write_text("x")
    with pytest.raises(C.AdapterError, match="exists"):
        fx.write(out, "taken")
    assert [p.name for p in out.iterdir()] == ["keep"] and not list(out.parent.glob(".taken.partial-*"))
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    assert main(["wp6", "--export", str(fx.export), "--out-root", str(out.parent), "--batch", "taken"]) == 2
    assert "exists" in capsys.readouterr().err


def test_neg_22_counted_and_errored(fx, tmp_path):
    fx.edit_row("gen", errored=True)
    refused(fx, tmp_path, "counted and errored")


def test_neg_23_export_schema_version(fx, tmp_path):
    write_json(fx.export, {**json.loads(fx.export.read_text()), "schema_version": "isarc27-v4-wp6-runs/v2"})
    refused(fx, tmp_path, "schema_version must be")


def test_neg_24_evidence_dir_parent_is_not_the_run_id(fx, tmp_path):
    old = fx.dirs["gen"]
    new = old.with_name("wp6-v1-other")
    shutil.move(old, new)  # everything else stays consistent: only the directory name is not the run_id
    fx.edit_row("gen", evidence_dir=str(new / "evidence"))
    refused(fx, tmp_path, "is not <...>/runs/<run_id>/evidence")


def test_neg_25_evidence_launch_dir_is_not_evidence_dir_slash_evidence_launch(fx, tmp_path):
    launch = fx.launch("hook")
    shutil.move(launch, launch.with_name("evidence-launch-2"))
    fx.edit_row("hook", evidence_launch_dir=str(launch.with_name("evidence-launch-2")))
    refused(fx, tmp_path, "evidence_launch_dir must be exactly")


# ---- more refusals (every other check of the brief) ----------------------------------------------------------------

def test_a_failure_while_staging_leaves_nothing(fx, tmp_path, monkeypatch):
    def fail(directory, rendered):
        raise C.AdapterError("eval_v4 refuses the index")
    monkeypatch.setattr(W, "verify_indices", fail)
    refused(fx, tmp_path, "eval_v4 refuses")


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.update(does_not_change_result=1), "does_not_change_result must be the JSON value true"),
    (lambda d: d.update(not_an_execution="true"), "not_an_execution must be the JSON value true"),
    (lambda d: d.update(hook={"code": "INFEASIBLE_FOR_ROBOT"}), "hook must be"),
    (lambda d: d.update(hook={"code": "INFEASIBLE_FOR_ROBOT", "source": "x", "more": 1}), "hook must be"),
    (lambda d: d.update(hook={"code": "INFEASIBLE_FOR_ROBOT", "source": ""}), "hook must be"),
    (lambda d: d.update(created=""), "created must be"),
    (lambda d: d.update(seed="7"), "seed must be an integer"),
    (lambda d: d.update(control_scene_sha256=5), "control_scene_sha256 must be null or a string"),
    (lambda d: d.update(control_scene_sha256=CONTROL_SCENE), "job.json"),  # a control hash, no control/ directory
])
def test_marker_values(fx, tmp_path, edit, match):
    fx.edit_marker("hook", edit)
    refused(fx, tmp_path, match)


def test_marker_control_job_scene_must_equal_the_markers_hash(fx, tmp_path):
    fx.edit_marker("hook", lambda d: d.update(control_scene_sha256=CONTROL_SCENE))
    write_json(fx.launch("hook") / "control" / "job.json", {"scene_sha256": "d" * 64})
    refused(fx, tmp_path, "control/job.json scene_sha256 is not control_scene_sha256")


def test_marker_must_be_a_strict_json_object(fx, tmp_path):
    (fx.launch("hook") / W.MARKER_NAME).write_text('{"schema": "x", "schema": "y"}')  # a duplicate key
    refused(fx, tmp_path, "cannot read the evidence-launch marker")
    (fx.launch("hook") / W.MARKER_NAME).write_text("[]")
    refused(fx, tmp_path, "exactly the keys")
    (fx.launch("hook") / W.MARKER_NAME).unlink()
    refused(fx, tmp_path, "cannot read the evidence-launch marker")


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.update(task_id="o2-c2"), "task_id / capability"),
    (lambda d: d.update(capability=d["capability"] + 1), "task_id / capability"),
    (lambda d: d.pop("seed"), "job.json needs"),
    (lambda d: d.pop("scene_sha256"), "job.json needs"),
])
def test_job_json_is_the_records(fx, tmp_path, edit, match):
    fx.edit_job("hook", edit)
    refused(fx, tmp_path, match)


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.update(candidates=[{"candidate_id": "c", "round": 1, "parent_id": None}]), "cannot read the record"),
    (lambda d: d.update(candidates=[]), "candidates"),
    (lambda d: d.update(outcome_code="PLACED"), "result_code is not"),
])
def test_hook_record_shape(fx, tmp_path, edit, match):
    fx.edit_record("hook", edit)
    if match == "result_code is not":
        fx.edit_row("hook", result_code="PLACED")
    refused(fx, tmp_path, match)


def test_a_hook_run_needs_its_evidence_launch_dir(fx, tmp_path):
    fx.edit_row("hook", evidence_launch_dir=None)
    refused(fx, tmp_path, "evidence_launch_dir must be exactly")


@pytest.mark.parametrize("bad", [{"role": "selected", "exec_index": 0}, {"role": "gen0", "exec_index": False},
                                 {"role": "gen0", "exec_index": 0, "x": 1}, {"role": "gen0"}, None, "gen0/0"])
def test_hook_selected_execution_is_exactly_gen0_0(fx, tmp_path, bad):
    fx.edit_row("hook", selected_execution=bad)  # a hook row WITH an evidence launch still needs gen0/0
    refused(fx, tmp_path, "selected_execution")


def test_a_hook_run_with_its_evidence_launch_still_has_gen0_0(fx, tmp_path):
    assert fx.rows["hook"]["selected_execution"] == {"role": "gen0", "exec_index": 0}
    assert fx.rows["hook"]["evidence_launch_dir"] is not None and fx.launch("hook").is_dir()
    m = fx.write(tmp_path / "adapted" / "launch-gen0", "launch-gen0")
    assert IDS["hook"] in [r["run_id"] for r in m["runs"]] and m["counts"]["hook"] == 2


def test_a_normal_run_has_no_evidence_launch(fx, tmp_path):
    fx.edit_row("gen", evidence_launch_dir=str(fx.dirs["gen"] / "evidence" / "evidence-launch"))
    refused(fx, tmp_path, "evidence_launch_dir null")


def test_a_normal_run_has_no_evidence_launch_directory(fx, tmp_path):
    (fx.dirs["gen"] / "evidence" / "evidence-launch").mkdir(parents=True)
    refused(fx, tmp_path, "a normal run has no")


@pytest.mark.parametrize("name, bad, match", [
    ("sel", {"role": "gen0", "exec_index": 0}, "reporting role"),  # an entry, but the report reads `selected`
    ("fin", {"role": "gen0", "exec_index": 0}, "reporting role"),
    ("sel", {"role": "selected", "exec_index": True}, "exec_index must be an integer"),
    ("sel", {"role": "selected", "exec_index": 1, "x": 1}, "selected_execution must be"),
    ("sel", {"role": "selected"}, "selected_execution must be"),
    ("sel", None, "scores an execution"),  # a scored record with a null selected_execution
    ("none", {"role": "gen0", "exec_index": 0}, "no scored execution"),  # an unscored record with one
])
def test_normal_run_selected_execution(fx, tmp_path, name, bad, match):
    fx.edit_row(name, selected_execution=bad)
    refused(fx, tmp_path, match)


@pytest.mark.parametrize("field, value", [("run_id", "wp6-v1-else"), ("task_id", "o2-c2"), ("seed", 9999),
                                          ("status", "weird"), ("outcome_code", "WEIRD")])
def test_record_agrees_with_its_row(fx, tmp_path, field, value):
    fx.edit_record("gen", lambda d: d.update({field: value}))
    refused(fx, tmp_path, "record's")


def test_a_record_eval_v4_cannot_read(fx, tmp_path):
    fx.edit_record("gen", lambda d: d.update(executions="none"))
    refused(fx, tmp_path, "cannot read the record")


def test_a_missing_record(fx, tmp_path):
    (fx.dirs["gen"] / "record.json").unlink()
    refused(fx, tmp_path, "cannot read record.json")


@pytest.mark.parametrize("edit", [
    lambda row: row.update(batch="wp7"), lambda row: row.update(experiment="site"),
    lambda row: row.update(experiment="wp5"), lambda row: row.update(counted="true"),
    lambda row: row.update(errored=0), lambda row: row.update(infeasible_for_robot=None),
    lambda row: row.update(task_id="no-such-task"), lambda row: row.pop("counted"),
])
def test_every_row_is_checked_even_an_excluded_one(fx, tmp_path, edit):
    edit(fx.rows["notc"])
    fx.save()
    refused(fx, tmp_path, "rows\\[7\\]")


@pytest.mark.parametrize("cell", [["c02/C/11"], {"cell": 1}, 5, None, True])
def test_a_cell_is_a_string_in_every_row_even_an_excluded_one(fx, tmp_path, cell):
    fx.edit_row("notc", cell=cell)  # a list used to be an unhashable key: TypeError, not a refusal
    refused(fx, tmp_path, "rows\\[7\\] wp6-v1-notc: cell must be a string")


def test_an_excluded_row_needs_a_cell_too(fx, tmp_path):
    del fx.rows["notc"]["cell"]
    fx.save()
    refused(fx, tmp_path, "rows\\[7\\] has no cell")


@pytest.mark.parametrize("key", ["cell", "seed", "status", "result_code", "record_sha256", "selected_execution",
                                 "evidence_dir", "evidence_launch_dir"])
def test_an_index_row_needs_its_keys(fx, tmp_path, key):
    del fx.rows["gen"][key]
    fx.save()
    refused(fx, tmp_path, key)


@pytest.mark.parametrize("path", ["relative/runs/wp6-v1-gen/evidence", "{d}/evidence/", "{d}/../wp6-v1-gen/evidence",
                                  "{d}//evidence", "{d}/evidence/x"])
def test_evidence_dir_is_a_normalised_absolute_path_of_its_run(fx, tmp_path, path):
    fx.edit_row("gen", evidence_dir=path.format(d=fx.dirs["gen"]))
    refused(fx, tmp_path, "evidence_dir")


def test_evidence_dir_grandparent_is_runs(fx, tmp_path):
    old = fx.dirs["gen"]
    elsewhere = old.parent.with_name("not-runs") / old.name  # <...>/not-runs/<run_id>/evidence
    elsewhere.parent.mkdir()
    shutil.move(old, elsewhere)
    fx.edit_row("gen", evidence_dir=str(elsewhere / "evidence"))
    refused(fx, tmp_path, "is not <...>/runs/<run_id>/evidence")


def test_a_run_id_twice_among_the_counted_rows(fx, tmp_path):
    fx.edit_row("fin", run_id=IDS["sel"])
    refused(fx, tmp_path, "already the counted run")


def test_a_hook_runs_id_in_an_other_export_is_refused_too(fx, tmp_path):
    refused(fx, tmp_path, "disjoint", [other_export(tmp_path, IDS["hook2"])])


def test_an_excluded_attempt_may_share_a_run_id_with_a_counted_one(fx, tmp_path):
    assert fx.rows["err"]["run_id"] == fx.rows["sel"]["run_id"]
    fx.write(tmp_path / "adapted" / "share", "share")  # ... which is what a re-opened attempt does


@pytest.mark.parametrize("doc", [{"schema_version": W.EXPORT_SCHEMA}, {"schema_version": W.EXPORT_SCHEMA, "rows": {}},
                                 {"schema_version": W.EXPORT_SCHEMA, "rows": []}, [], {"rows": []}])
def test_an_export_needs_rows_and_a_counted_one(fx, tmp_path, doc):
    write_json(fx.export, doc)
    refused(fx, tmp_path, "rows|schema_version|no counted row")


def test_an_other_export_must_be_an_export(fx, tmp_path):
    bad = write_json(tmp_path / "bad.json", {"rows": [{"nope": 1}]})
    refused(fx, tmp_path, "not an export", [bad])


# ---- fix round 1: attempts of one run_id or one cell ----------------------------------------------------------------

def test_fix_a_two_rows_that_are_not_errored_share_a_run_id(fx, tmp_path):
    fx.edit_row("notc", run_id=IDS["gen"])  # `gen` is counted, `notc` is not errored either
    refused(fx, tmp_path, "are not just the one counted row")


def test_fix_a_the_one_row_that_is_not_errored_must_be_the_counted_one(fx, tmp_path):
    fx.edit_row("err", run_id=IDS["notc"])  # {errored attempt, a not errored row that is not counted}
    refused(fx, tmp_path, "are not just the one counted row")


def test_fix_b_a_not_errored_not_counted_row_in_the_cell_of_a_counted_row(fx, tmp_path):
    fx.edit_row("notc", cell=fx.rows["sel"]["cell"])
    refused(fx, tmp_path, "no re-run by result")


def test_fix_c_an_errored_row_with_the_evidence_dir_of_a_counted_row(fx, tmp_path):
    fx.edit_row("err", evidence_dir=fx.rows["sel"]["evidence_dir"])
    refused(fx, tmp_path, "official path")


@pytest.mark.parametrize("spelling", ["{d}/", "{d}/.", "{d}/../evidence", "{d}/../../{r}/evidence/"])
def test_fix_c_compares_the_normalised_path_of_an_errored_row(fx, tmp_path, spelling):
    official = fx.rows["sel"]["evidence_dir"]  # <...>/runs/<run_id>/evidence
    fx.edit_row("err", evidence_dir=spelling.format(d=official, r=IDS["sel"]))
    refused(fx, tmp_path, "official path")


@pytest.mark.parametrize("bad", ["relative/evidence", "", ["x"], {"a": 1}, 5, None])
def test_an_errored_rows_evidence_dir_is_an_absolute_path_string(fx, tmp_path, bad):
    fx.edit_row("err", evidence_dir=bad)  # a list used to be an unhashable key: TypeError, not a refusal
    refused(fx, tmp_path, "an errored row needs its evidence_dir, an absolute path string")


def test_an_errored_row_without_an_evidence_dir_is_refused(fx, tmp_path):
    del fx.rows["err"]["evidence_dir"]
    fx.save()
    refused(fx, tmp_path, "an errored row needs its evidence_dir")


def test_fix_d_a_run_id_whose_rows_are_all_errored_is_valid(fx, tmp_path):
    for attempt in (1, 2, 3):  # registration 4: three attempts, all errored
        fx.add_errored("wp6-v1-lost", "cell/lost", attempt)
    m = fx.write(tmp_path / "adapted" / "lost", "lost")
    assert [e["reason"] for e in m["excluded"]] == ["errored", "not_counted", "errored", "errored", "errored"]
    assert [e["run_id"] for e in m["excluded"]].count("wp6-v1-lost") == 3 and m["counts"]["excluded"] == 5
    assert C.identity_check(tmp_path / "adapted" / "lost", tasks=tasks())["indices"] == 2


# ---- fix round 1: a hook row whose evidence launch failed after the retries ------------------------------------------

def test_a_hook_row_with_no_evidence_launch_is_excluded_not_refused(fx, tmp_path):
    fx.drop_launch("hook")
    out = tmp_path / "adapted" / "nl"
    m = fx.write(out, "nl")
    (entry,) = [e for e in m["excluded"] if e["reason"] == "no_evidence_launch"]
    assert entry["run_id"] == IDS["hook"] and entry["row"] == fx.rows["hook"] and entry["cell"] == "cell/hook"
    assert entry["feasibility_hook_sha256"] == sha(fx.sidecar("hook"))
    assert entry["evidence_launch_missing_sha256"] == sha(fx.dirs["hook"] / "evidence" / W.MISSING_NAME)
    assert [e["row_index"] for e in m["excluded"]] == sorted(e["row_index"] for e in m["excluded"])
    assert IDS["hook"] not in [r["run_id"] for r in m["runs"]] and m["counts"]["hook"] == 1
    assert not (out / "records" / IDS["hook"]).exists()
    site = json.loads((out / "run_index.site.json").read_text())
    assert [Path(r).parent.name for r in site["records"]] == [IDS["fin"]]  # in no index
    assert C.identity_check(out, tasks=tasks()) == {"records": 1, "indices": 2, "entries": 5}


def test_a_null_evidence_launch_dir_with_the_directory_present_is_refused(fx, tmp_path):
    fx.edit_row("hook", evidence_launch_dir=None)  # the evidence-launch directory is still there
    refused(fx, tmp_path, "evidence_launch_dir must be exactly")


def test_no_evidence_launch_needs_its_missing_note(fx, tmp_path):
    fx.drop_launch("hook", note=False)
    refused(fx, tmp_path, "cannot read evidence-launch.missing.json")


def test_the_missing_note_must_be_strict_json(fx, tmp_path):
    fx.drop_launch("hook")
    (fx.dirs["hook"] / "evidence" / W.MISSING_NAME).write_text('{"a": 1, "a": 2}')
    refused(fx, tmp_path, "cannot read evidence-launch.missing.json")


def test_no_evidence_launch_row_is_checked_like_every_index_row(fx, tmp_path):
    fx.drop_launch("hook")
    fx.edit_record("hook", lambda d: d.update(outcome_code="PLACED"))  # the row and its record agree, the code is not
    fx.edit_row("hook", result_code="PLACED")
    refused(fx, tmp_path, "result_code is not")


def test_no_evidence_launch_record_is_checked_too(fx, tmp_path):
    fx.drop_launch("hook")
    fx.edit_row("hook", record_sha256="0" * 64)
    refused(fx, tmp_path, "sha256 is not row.record_sha256")


def test_no_evidence_launch_still_needs_its_sidecar(fx, tmp_path):
    fx.drop_launch("hook")
    fx.edit_sidecar("hook", lambda d: d.update(judged=False))
    refused(fx, tmp_path, "judged true")


def test_no_evidence_launch_leaves_out_the_comparisons_with_the_marker(fx, tmp_path):
    fx.drop_launch("hook")  # there is no marker: scene_sha256 and hook_source are not compared
    fx.edit_sidecar("hook", lambda d: d.update(scene_sha256="9" * 64, hook_source="x.py"))
    fx.write(tmp_path / "adapted" / "nl2", "nl2")
    fx.edit_sidecar("hook", lambda d: d.update(capability=d["capability"] + 1))  # but the record's capability is
    refused(fx, tmp_path, "capability is not the record's")


def test_no_evidence_launch_sidecar_candidate_id_is_the_records_first_candidate(fx, tmp_path):
    fx.drop_launch("hook")  # no marker to compare with: the record's candidates[0] stands in
    fx.edit_sidecar("hook", lambda d: d.update(candidate_id="cand-else"))
    refused(fx, tmp_path, "candidate_id is not the record's candidates\\[0\\]")


def test_no_evidence_launch_record_has_the_hook_record_shape(fx, tmp_path):
    fx.drop_launch("hook")
    fx.edit_record("hook", lambda d: d.pop("selection"))
    refused(fx, tmp_path, "the key selection with the value null")


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.update(selection="x"), "cannot read the record"),
    (lambda d: d.update(candidates=[]), "non-empty candidates"),
    (lambda d: d.update(candidates=[{"candidate_id": "c", "round": 1, "parent_id": None}]), "cannot read the record"),
    (lambda d: d.update(executions=[{"candidate_id": "cand-wp6-v1-hook", "evidence_dir": "/x", "purpose": "hazard",
                                     "seed": 1, "perturbations": {}}]), "executions \\[\\]"),
])
def test_no_evidence_launch_record_shape_refusals(fx, tmp_path, edit, match):
    fx.drop_launch("hook")
    fx.edit_record("hook", edit)
    refused(fx, tmp_path, match)


def test_no_evidence_launch_row_selected_execution_is_null(fx, tmp_path):
    fx.drop_launch("hook")  # drop_launch writes null, as Lane C's export does
    assert fx.rows["hook"]["selected_execution"] is None
    m = fx.write(tmp_path / "adapted" / "nl-null", "nl-null")
    (entry,) = [e for e in m["excluded"] if e["reason"] == "no_evidence_launch"]
    assert entry["row"]["selected_execution"] is None and IDS["hook"] not in [r["run_id"] for r in m["runs"]]


@pytest.mark.parametrize("bad", [{"role": "gen0", "exec_index": 0}, {"role": "gen0", "exec_index": 1},
                                 {"role": "selected", "exec_index": 0}, {"role": "gen0", "exec_index": False},
                                 {"role": "gen0", "exec_index": 0, "x": 1}, {}, "gen0/0", "", 0, False, []])
def test_no_evidence_launch_row_selected_execution_other_than_null_is_refused(fx, tmp_path, bad):
    fx.drop_launch("hook")
    fx.edit_row("hook", selected_execution=bad)  # gen0/0 would point the join at a result file that does not exist
    refused(fx, tmp_path, "no_evidence_launch hook run's selected_execution is null")


def test_a_no_evidence_launch_row_needs_the_key_selected_execution(fx, tmp_path):
    fx.drop_launch("hook")
    fx.rows["hook"].pop("selected_execution")
    fx.save()
    refused(fx, tmp_path, "selected_execution")


def test_a_batch_where_no_counted_row_has_a_run_is_refused(fx, tmp_path):
    fx.drop_launch("hook")
    fx.edit_export(lambda d: d.update(rows=[r for r in d["rows"] if r["run_id"] == IDS["hook"]]))
    refused(fx, tmp_path, "no counted row has a run to index")


# ---- fix round 1: smaller refusals ----------------------------------------------------------------------------------

def test_a_hook_record_needs_the_key_selection_with_the_value_null(fx, tmp_path):
    fx.edit_record("hook", lambda d: d.pop("selection"))
    refused(fx, tmp_path, "the key selection with the value null")


def test_job_json_candidate_id_is_the_markers(fx, tmp_path):
    fx.edit_job("hook", lambda d: d.update(candidate_id="cand-other"))
    refused(fx, tmp_path, "job.json candidate_id is not the marker's")


@pytest.mark.parametrize("damage", ["batch", "converter", "created", "inputs", "schema", "runs", "indices", "header",
                                    "excluded", "counts", "inputs_without_path", "inputs_not_objects", "no_export"])
def test_a_manifest_with_missing_keys_is_refused_not_a_key_error(fx, tmp_path, damage):
    out = tmp_path / "adapted" / "mk"
    fx.write(out, "mk")
    path = out / "MANIFEST.json"
    m = json.loads(path.read_text())
    if damage == "inputs_without_path":
        del m["inputs"][0]["path"]
    elif damage == "inputs_not_objects":
        m["inputs"] = [1]
    elif damage == "no_export":
        m["inputs"] = [i for i in m["inputs"] if i["role"] != "export"]
    else:
        del m[damage]
    write_json(path, m)
    with pytest.raises(C.AdapterError):
        C.identity_check(out, tasks=tasks())


# ---- fix round 1: the hook sidecar feasibility_hook.json ----------------------------------------------------------

def test_the_sidecar_of_a_hook_run_is_read_and_its_sha256_recorded(fx, tmp_path):
    m = fx.write(tmp_path / "adapted" / "sc", "sc")
    by_run = {r["run_id"]: r for r in m["runs"]}
    for n in ("hook", "hook2"):
        assert by_run[IDS[n]]["feasibility_hook_sha256"] == sha(fx.sidecar(n))
    assert by_run[IDS["sel"]]["feasibility_hook_sha256"] is None


def test_the_sidecar_is_not_read_for_a_normal_run(fx, tmp_path):
    for n in ("sel", "fin", "gen", "none"):
        (fx.dirs[n] / "evidence").mkdir(parents=True, exist_ok=True)
        (fx.dirs[n] / "evidence" / W.SIDECAR_NAME).write_text("not json")
    fx.write(tmp_path / "adapted" / "ns", "ns")


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.update(extra=1), "exactly the keys"),
    (lambda d: d.pop("detail"), "exactly the keys"),
    (lambda d: d.update(schema_version="isarc27-wp6-feasibility-hook/v2"), "schema_version must be"),
    (lambda d: d.update(judged=False), "judged true"),
    (lambda d: d.update(judged=1), "judged true"),
    (lambda d: d.update(feasible=True), "feasible false"),
    (lambda d: d.update(feasible=0), "feasible false"),
    (lambda d: d.update(reason="unreachable"), "reason null"),
    (lambda d: d.update(candidate_id="cand-else"), "candidate_id / scene_sha256 are not the marker's"),
    (lambda d: d.update(scene_sha256="9" * 64), "candidate_id / scene_sha256 are not the marker's"),
    (lambda d: d.update(capability=d["capability"] + 1), "capability is not the record's"),
    (lambda d: d.update(capability=str(d["capability"])), "capability must be an integer"),
    (lambda d: d.update(pick_margin_m=-0.5), "row.pick_margin_m is not a number equal"),
    (lambda d: d.update(place_margin_m=-0.5), "row.place_margin_m is not a number equal"),
    (lambda d: d.update(worst_margin_m=-0.5), "row.worst_margin_m is not a number equal"),
    (lambda d: d.update(worst_margin_m=None), "row.worst_margin_m is not a number equal"),
    (lambda d: d.update(hook_source="other.py:hook"), "hook.source is not the sidecar's hook_source"),
])
def test_sidecar_refusals(fx, tmp_path, edit, match):
    fx.edit_sidecar("hook", edit)
    refused(fx, tmp_path, match)


@pytest.mark.parametrize("key", ["worst_margin_m", "pick_margin_m", "place_margin_m"])
@pytest.mark.parametrize("bad", [None, True, "-0.3", [-0.3]])
def test_a_hook_rows_margins_are_numbers_equal_to_the_sidecars(fx, tmp_path, key, bad):
    fx.edit_row("hook", **{key: bad})
    refused(fx, tmp_path, f"row.{key} is not a number equal")


def test_a_bool_margin_is_not_a_number_even_where_it_equals(fx, tmp_path):
    fx.edit_sidecar("hook", lambda d: d.update(worst_margin_m=True, pick_margin_m=True, place_margin_m=True))
    fx.edit_row("hook", worst_margin_m=True, pick_margin_m=True, place_margin_m=True)
    refused(fx, tmp_path, "is not a number equal")


def test_a_missing_or_malformed_sidecar(fx, tmp_path):
    fx.sidecar("hook").write_text("[]")
    refused(fx, tmp_path, "exactly the keys")
    fx.sidecar("hook").write_text('{"judged": true, "judged": true}')
    refused(fx, tmp_path, "cannot read feasibility_hook.json")
    fx.sidecar("hook").unlink()
    refused(fx, tmp_path, "cannot read feasibility_hook.json")


@pytest.mark.parametrize("source", [HOOK_SOURCE, f"{HOOK_SOURCE}@", f"{HOOK_SOURCE}@{'b2' * 6}0",
                                    f"{HOOK_SOURCE}@{'b2' * 5}", f"{HOOK_SOURCE}@{'B2' * 6}",
                                    f"{HOOK_SOURCE}@{'a1' * 6}", f"{HOOK_SOURCE}:{'b2' * 6}", f"x@{'b2' * 6}"])
def test_the_markers_hook_source_must_end_with_at_and_the_first_12_of_head(fx, tmp_path, source):
    # hook is a `site` run: head["site"] starts with b2b2b2b2b2b2; the suffix must be missing, wrong, too long or short
    fx.edit_marker("hook", lambda d: d.update(hook={"code": HOOK_CODE, "source": source}))
    refused(fx, tmp_path, "hook.source is not the sidecar's hook_source")


@pytest.mark.parametrize("head", [None, "b2" * 20, [], {}, {"stage31": "a1" * 20}, {"site": "B2" * 20},
                                  {"site": "b2" * 19}, {"site": "b2" * 21}, {"site": 5}, {"site": "g2" * 20},
                                  {"stage31": "a1" * 20, "site": None}])
def test_the_export_head_must_be_an_object_of_40_hex_commits(fx, tmp_path, head):
    fx.save(head=head)
    refused(fx, tmp_path, "head must be an object with a 40 lowercase hex")


def test_a_missing_head_key_is_refused(fx, tmp_path):
    fx.edit_export(lambda d: d.pop("head"))
    refused(fx, tmp_path, "head must be an object")


def test_head_is_only_needed_for_hook_runs(fx, tmp_path):
    for n in ("hook", "hook2"):
        fx.edit_row(n, counted=False)
    fx.edit_export(lambda d: d.pop("head"))
    fx.write(tmp_path / "adapted" / "nohead", "nohead")


# ---- the command ---------------------------------------------------------------------------------------------------

def test_cli_wp6_and_check(fx, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    assert build_parser().parse_args(["wp6", "--export", "e"]).batch == "wp6-rerun" == W.DEFAULT_BATCH
    smoke = other_export(tmp_path, "wp6-smoke-1")
    out_root = tmp_path / "adapted"
    args = ["wp6", "--export", str(fx.export), "--other-export", str(smoke), "--batch", "c", "--out-root",
            str(out_root)]
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "run_index.site.json" in text and "run_index.stage31.json" in text and "normal 4, hook 2, excluded 2" in text
    assert "INFEASIBLE" not in text and "failed" not in text  # no verdict value is printed
    assert main(args) == 2  # exists
    assert main(["check", str(out_root / "c")]) == 0
    assert "identical" in capsys.readouterr().out
    fx.edit_marker("hook", lambda d: d.update(extra=1))
    assert main(["wp6", "--export", str(fx.export), "--batch", "d", "--out-root", str(out_root)]) == 2
    assert "exactly the keys" in capsys.readouterr().err and not (out_root / "d").exists()


def test_the_cli_refuses_a_dirty_converter_and_a_foreign_data_root(fx, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": True})
    base = ["wp6", "--export", str(fx.export), "--out-root", str(tmp_path / "adapted")]
    assert main(base) == 2 and "dirty" in capsys.readouterr().err
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    assert main(base + ["--data-root", str(tmp_path)]) == 2 and "--allow-test-data-root" in capsys.readouterr().err
    assert not (tmp_path / "adapted").exists()
