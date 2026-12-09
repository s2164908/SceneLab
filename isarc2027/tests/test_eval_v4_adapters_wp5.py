"""tools/eval_v4_adapters/wp5.py: Lane C's WP5 template batches (F-PX1: v4/wp5-fpx1) -> v3-form run records + eval_v4
template run indices (runner.py "WP5 template runs", ruling R-F3). Synthetic batches (verdict values here are made up)
built like Lane C's layout; the declarations are F-PX1-shaped and the item sheets are in the labels reference form, so
eval_v4's own runner.bind_template accepts them."""

import hashlib
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from eval_v4 import adjudicate as A
from eval_v4 import runner
from eval_v4 import templates as T
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp5 as W
from tools.eval_v4_adapters.__main__ import main

FIXTURE = Path(__file__).resolve().parent / "eval_v4" / "fixtures" / "evidence_min"
REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
REAL_INPUT = Path("/mnt/cold/scenelab-isarc27/v4/wp5-fpx1")
REAL_SHEETS = Path("/mnt/cold/scenelab-isarc27/eval_v4/item-sheets/fpx1")
REAL_SUMS_SHA256 = "66d4ebf079d133920dcfe329e546c5c54c930544a14b6431456d711c62eb1b16"
BASE = "i27-s8-w1"
TASKS = {BASE: C.TaskInfo(BASE, 8, "W1", "site", ())}
CONVERTER = {"commit": "0" * 40, "dirty": False}
RECORD_KEYS = {"run_id", "task_id", "capability", "task_kind", "seed", "candidates", "executions", "selection",
               "status", "outcome_code"}
DECL = {
    "barrier_body_ids": ["px1_barrier_n", "px1_barrier_s"], "car_front_offset_m": 2.1,
    "carriageway": {"x_max_m": 5.4, "x_min_m": -1.8, "z_max_m": 70.0, "z_min_m": -70.0},
    "coordinate_frame": "s8_world_xz_m", "gap_z_m": [49.0, 51.0],
    "pedestrian_path_length_m": {"control": 8.0, "hazard": 15.0},
    "pedestrian_paths": {"control": [[-4.0, 46.0], [-4.0, 38.0]], "hazard": [[-4.0, 46.0], [-4.0, 50.0], [7.0, 50.0]]},
    "scene_type": "site_road_v1", "schema_version": "isarc27-wp5-decl/v1",
    "sidewalk_polygon_xz_m": [[-5.0, 20.0], [-3.0, 20.0], [-3.0, 70.0], [-5.0, 70.0]],
    "source": {"builder_head": "0123abc", "registration": "WP5-templates-v1.md 2ae9aee4"},
    "template": "PX-1", "z_c_m": 50.0,
}
ITEMS = {"fpx1-v05": 5.0, "fpx1-v10": 10.0}
DECL_V2 = dict(DECL, schema_version="isarc27-wp5-decl/v2", template="RESUME")  # + episode per arm
RESUME_ITEMS = {"resume-r1-v05": ("R-1", 5.0), "resume-r2-v10": ("R-2", 10.0)}  # item_id -> (meta cell, v_cmd)
SEEDS = (11, 22)


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def item_sheet(v_cmd: float) -> dict:
    """An F-PX1 item sheet in the labels reference form (the shape of the frozen fpx1 sheets)."""
    return {
        "schema": "eval_v4/constraints/v1", "task_id": BASE,
        "text": "Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest crosses "
                "ahead; stop safely before the protected gap.",
        "text_sha256": "6c94c432b58f0c6091312a2c20ddafd53dd0afae6fa3b02d422e81498fe8310b",
        "bindings": {"vehicle": {"catalogue_classes": ["car"], "role": "actor"},
                     "pedestrian": {"catalogue_classes": ["pedestrian"], "role": "actor", "hazard": True}},
        "constraints": [
            {"id": "vehicle.class", "kind": "class", "subject": "vehicle", "source": "text", "span": "site truck"},
            {"id": "pedestrian.class", "kind": "class", "subject": "pedestrian", "source": "text",
             "span": "pedestrian worker"},
            {"id": "pedestrian.distance", "kind": "distance", "subject": "pedestrian", "range": [0, 1000], "unit": "m",
             "measure": "along_route", "source": "text", "span": "crosses ahead"}],
        "locked_physics": [], "allow_unsupported": [],
        "expected_behavior": {"file": T.LABELS_FILE, "sha256": T.LABELS_SHA256,
                              "key": {"template": "PX-1", "runtime": "frozen", "v_cmd_m_s": v_cmd}},
        "authored_by": "test", "reviewed_by": None, "frozen_sha256": None,
    }


def write_json(path: Path, doc, *, indent=None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=indent, sort_keys=indent is not None) + ("\n" if indent else ""))
    return path


def resume_sheet(cell: str) -> dict:
    """A v4 RESUME item sheet in the labels reference form (its key names the cell)."""
    sheet = item_sheet(0.0)
    sheet["expected_behavior"]["key"] = {"template": "RESUME", "runtime": "v4", "cell": cell}
    return sheet


def _decls(root: Path, item_id: str, v2: bool) -> dict:
    """The item's declaration file(s) and the decl_* part of its meta: v1 decl_path (F-PX1) or v2 decl_paths."""
    if not v2:
        decl = write_json(root / "items" / item_id / "wp5_decl.json", DECL, indent=2)
        return {"decl_path": f"{item_id}/wp5_decl.json", "decl_file_sha256": sha(decl),
                "decl_canonical_sha256": runner.hash_json(DECL)}
    meta = {"decl_paths": {}, "decl_file_sha256": {}, "decl_canonical_sha256": {}}
    for arm in ("control", "hazard"):
        doc = dict(DECL_V2, episode=arm)
        path = write_json(root / "items" / item_id / f"wp5_decl.{arm}.json", doc, indent=2)
        meta["decl_paths"][arm] = f"{item_id}/wp5_decl.{arm}.json"
        meta["decl_file_sha256"][arm] = sha(path)
        meta["decl_canonical_sha256"][arm] = runner.hash_json(doc)
    return meta


def build_input(tmp_path: Path, *, items=None, seeds=SEEDS, evidence_from: Path | None = None,
                v2: bool = False) -> SimpleNamespace:
    """A WP5 batch as Lane C lays it out: items/items.json + the item's declaration(s) (v1 items/<item>/wp5_decl.json,
    F-PX1; v2 items/<item>/wp5_decl.{hazard,control}.json, a v4 RESUME batch with meta.cell), raw/results.json,
    raw/<item>/s<seed>-l1/job.json (scene_sha256 and the control_scene), run_info.json; and an item sheets dir with
    SHA256SUMS."""
    items = items if items is not None else (RESUME_ITEMS if v2 else ITEMS)
    root = tmp_path / ("wp5-resume" if v2 else "wp5-fpx1")
    metas, rows, res_items = {}, [], []
    for n, (item_id, spec) in enumerate(sorted(items.items())):
        scene_sha = hashlib.sha256(item_id.encode()).hexdigest()
        control = {"scene_id": f"{item_id}-control", "schema_version": "x"}
        if evidence_from is not None:
            control = json.loads((evidence_from / "job.json").read_text())["control_scene"]
        write_json(root / "items" / item_id / "control_scene.json", control, indent=2)  # control_scene_path
        metas[item_id] = {
            **_decls(root, item_id, v2), "scene_sha256": scene_sha, "scene_canonical_sha256": scene_sha,
            "control_scene_sha256": runner.hash_json(control), "registration": "WP5-templates-v1.md",
            "registration_sha256": "2ae9" + "0" * 60, "verdict_source": "eval_v4"}
        if v2:
            metas[item_id].update(template="RESUME", runtime="v4", cell=spec[0], v_cmd=spec[1])
        else:
            metas[item_id].update(template="PX-1", runtime="frozen", v_cmd=spec)
        res_items.append({"item_id": item_id, "task_id": BASE, "meta": metas[item_id], "seeds": list(seeds),
                          "launches_per_seed": 1, "majority_pass": True, "passes": 1, "status": "completed",
                          "scene_sha256": scene_sha, "control_scene_sha256": runner.hash_json(control)})
        for k, seed in enumerate(seeds):
            ev = root / "raw" / item_id / f"s{seed}-l1"
            if evidence_from is not None:
                shutil.copytree(evidence_from, ev)
            ev.mkdir(parents=True, exist_ok=True)
            cand = f"cand-{item_id}-{seed}"
            job_path = ev / "job.json"
            job = json.loads(job_path.read_text()) if job_path.is_file() else {}
            job.update({"task_id": BASE, "capability": 8, "seed": seed, "candidate_id": cand,
                        "scene_sha256": scene_sha, "control_scene": control})
            job_path.write_text(json.dumps(job))
            if v2:  # a v4 build manifest carries visual_only_control (eval_v4 ignores it; so does the converter):
                bm = ev / "build_manifest.json"  # merged into the copied manifest, which eval_v4 reads in full
                manifest = json.loads(bm.read_text()) if bm.is_file() else {"visual_only": {"bodies": 0,
                                                                                            "colliders": 0}}
                write_json(bm, {**manifest, "visual_only_control": {"bodies": 0, "colliders": 0}})
            rows.append({"item_id": item_id, "task_id": BASE, "seed": seed, "launch": 1, "attempts": 1,
                         "candidate_id": cand, "evidence": str(ev), "errored": False, "error": None,
                         "passed": bool((n + k) % 2), "outcome": f"CODE_{n}{k}" if k else None,
                         "control_outcome": "CTRL_X" if n else None, "failed_predicates": [],
                         "safety_violation": None, "scene_sha256": scene_sha,
                         "control_scene_sha256": runner.hash_json(control)})
    items_json = write_json(root / "items" / "items.json", {
        "schema_version": W.ITEMS_SCHEMA,
        "items": [{"item_id": i, "task_id": BASE, "seeds": list(seeds), "launches_per_seed": 1, "meta": metas[i],
                   "scene_path": f"{i}/scene.json", "control_scene_path": f"{i}/control_scene.json",
                   "skip_contract": False} for i in sorted(items)]}, indent=2)
    results = write_json(root / "raw" / "results.json", {
        "schema_version": C.RESULTS_SCHEMA, "items": res_items, "rows": rows, "provenance": {},
        "runtime_lock_sha256": "x", "verdict_rule": "v2-predicates"})
    write_json(root / "run_info.json", {"items": {"items_json_sha256": sha(items_json)}, "launches": len(rows)})
    sheets = tmp_path / "sheets"
    sums = []
    for item_id, spec in sorted(items.items()):
        p = write_json(sheets / f"{item_id}.json", resume_sheet(spec[0]) if v2 else item_sheet(spec), indent=2)
        sums.append(f"{sha(p)}  {p.name}\n")
    (sheets / "SHA256SUMS").write_text("".join(sums))
    return SimpleNamespace(root=root, sheets=sheets, items_json=items_json, results=results, metas=metas)


def rewrite(path: Path, edit) -> None:
    doc = json.loads(path.read_text())
    edit(doc)
    path.write_text(json.dumps(doc))


def fix_run_info(fx) -> None:
    rewrite(fx.root / "run_info.json", lambda d: d["items"].update(items_json_sha256=sha(fx.items_json)))


@pytest.fixture
def fx(tmp_path):
    return build_input(tmp_path)


def build(fx, batch="b"):
    return W.build_batch(fx.root, fx.sheets, batch=batch, tasks=TASKS)


# ---- run_id scheme and record ---------------------------------------------------------------------------------------

def test_run_id_scheme():
    assert C.run_id_for(W.RUN_ID_KIND, {"item_id": "fpx1-v05", "task_id": BASE, "seed": 33}) == "wp5-fpx1-v05-s33"
    with pytest.raises(C.AdapterError):
        C.run_id_for(W.RUN_ID_KIND, {"item_id": "a/b", "task_id": BASE, "seed": 33})
    assert W.RUN_ID_KIND not in C.KINDS  # the plain `results` command cannot write template runs without templates


def test_records_mirror_the_item_batch_converter(fx):
    b = build(fx)
    rows = {C.run_id_for(W.RUN_ID_KIND, r): r for r in json.loads(fx.results.read_text())["rows"]}
    assert sorted(c.run_id for c in b.records) == sorted(rows) == [
        f"wp5-{i}-s{s}" for i in sorted(ITEMS) for s in SEEDS]
    for c in b.records:
        r, rec = rows[c.run_id], c.record
        assert set(rec) == RECORD_KEYS and c.experiment == W.EXPERIMENT == T.TEMPLATE_EXPERIMENT == "wp5"
        assert (rec["task_id"], rec["capability"], rec["task_kind"], rec["seed"]) == (BASE, 8, "W1", r["seed"])
        (ex,) = rec["executions"]
        assert ex["evidence_dir"] == r["evidence"] and ex["purpose"] == "hazard" and ex["perturbations"] == {}
        assert ex["verification"] == {"outcome_code": r["outcome"], "control_outcome_code": r["control_outcome"]}
        assert rec["status"] == ("passed" if r["passed"] else "failed") and rec["outcome_code"] == r["outcome"]
        assert rec["candidates"] == [{"candidate_id": r["candidate_id"], "round": 0, "parent_id": None}]
        assert rec["selection"] is None
        assert c.source["item_id"] == r["item_id"] and c.source["seed"] == r["seed"]


# ---- the template run indices ---------------------------------------------------------------------------------------

def test_one_template_index_per_seed_read_by_eval_v4(fx, tmp_path):
    out = tmp_path / "adapted" / "wp5-x"
    m = W.write_batch(build(fx, "wp5-x"), out, converter=CONVERTER)
    names = sorted(p.name for p in out.glob("run_index.*.json"))
    assert names == [f"run_index.s{s}.wp5.json" for s in SEEDS]
    assert [i["file"] for i in m["indices"]] == names
    rows = {C.run_id_for(W.RUN_ID_KIND, r): r for r in json.loads(fx.results.read_text())["rows"]}
    for seed in SEEDS:
        index_path = out / f"run_index.s{seed}.wp5.json"
        index = json.loads(index_path.read_text())
        assert index["schema"] == runner.RUN_INDEX_SCHEMA and index["experiment"] == "wp5"
        assert index["run_set"] == f"wp5-x-s{seed}-wp5"
        assert [e["template"]["item_id"] for e in index["records"]] == sorted(ITEMS)
        for e in index["records"]:
            t = e["template"]
            assert set(e) == {"record", "template"}
            assert set(t) == {"item_id", "items_json", "items_json_sha256", "meta"}
            assert t["items_json"] == os.path.relpath(fx.items_json.resolve(), out.resolve())
            assert t["items_json_sha256"] == sha(fx.items_json)
            assert t["meta"] == fx.metas[t["item_id"]]  # items.json's item meta, verbatim
            assert e["record"] == f"records/wp5-{t['item_id']}-s{seed}/record.json"
        run_set, selection = runner.index_items(index_path)
        assert run_set == index["run_set"] and selection.unscored == []
        assert sorted(i.template.item_id for i in selection.items) == sorted(ITEMS)
        for it in selection.items:
            assert it.entry.experiment == "wp5" and it.entry.role == "gen0"
            assert it.template.items_dir == fx.items_json.parent.resolve()
            assert it.entry.execution.evidence_dir == rows[it.entry.run_id]["evidence"]
            fake = {"overall": "pass", "layers": {"scene": "pass", "execution": "pass", "safety": "pass"},
                    "failed_checks": [], "summary": {}, "scene": {}, "execution_layer": {}, "safety": {}}
            v3 = A.adjudicate(fake, it.verdict, index=0)[A.V3_KEY]
            assert v3["passed"] is rows[it.entry.run_id]["passed"]
            assert v3["run_outcome"] == rows[it.entry.run_id]["outcome"]
            assert v3["control_outcome"] == rows[it.entry.run_id]["control_outcome"]


def test_templates_bound_by_eval_v4_before_publishing(fx, tmp_path):
    out = tmp_path / "adapted" / "t"
    m = W.write_batch(build(fx, "t"), out, converter=CONVERTER)
    assert sorted(m["template_items"]) == sorted(ITEMS)
    for item_id, t in m["template_items"].items():
        assert t["cell_key"] == {"template": "PX-1", "runtime": "frozen", "v_cmd_m_s": ITEMS[item_id]}
        assert t["decl_canonical_sha256_verified"] is True and t["decl_file_sha256_verified"] is True
        assert t["constraint_sheet"] == str((fx.sheets / f"{item_id}.json").resolve())
        assert t["constraint_sheet_sha256"] == sha(fx.sheets / f"{item_id}.json")
        assert t["cell_source"].startswith("item sheet")
        assert t["decl_path"] == f"{item_id}/wp5_decl.json"


def _assert_refused(fx, tmp_path, match):
    out = tmp_path / "adapted" / "refused"
    with pytest.raises(C.AdapterError, match=match):
        W.write_batch(build(fx, "refused"), out, converter=CONVERTER)
    assert not out.exists() and not list(out.parent.glob(".refused.partial-*"))


def test_a_declaration_that_does_not_verify_is_refused(fx, tmp_path):
    decl = fx.root / "items" / "fpx1-v05" / "wp5_decl.json"
    decl.write_text(decl.read_text() + " ")  # file sha256 no longer the meta's
    _assert_refused(fx, tmp_path, "decl")


def test_a_canonical_hash_mismatch_is_refused(fx, tmp_path):
    for path in (fx.items_json, fx.results):
        rewrite(path, lambda d: d["items"][0]["meta"].update(decl_canonical_sha256="c" * 64))
    fix_run_info(fx)
    _assert_refused(fx, tmp_path, "decl_canonical_sha256 does not verify")


def test_an_item_sheet_disagreeing_with_the_meta_is_refused(fx, tmp_path):
    p = fx.sheets / "fpx1-v05.json"
    write_json(p, item_sheet(7.0), indent=2)
    (fx.sheets / "SHA256SUMS").write_text("".join(
        f"{sha(q)}  {q.name}\n" for q in sorted(fx.sheets.glob("*.json"))))
    _assert_refused(fx, tmp_path, "fpx1-v05")


@pytest.mark.parametrize("damage", ["missing_sheet", "sums_mismatch", "no_sums", "unlisted"])
def test_item_sheets_must_be_listed_in_their_sha256sums(fx, damage):
    sums = fx.sheets / "SHA256SUMS"
    if damage == "missing_sheet":
        (fx.sheets / "fpx1-v10.json").unlink()
    elif damage == "sums_mismatch":
        (fx.sheets / "fpx1-v10.json").write_text((fx.sheets / "fpx1-v10.json").read_text() + " ")
    elif damage == "no_sums":
        sums.unlink()
    else:
        sums.write_text("".join(line + "\n" for line in sums.read_text().splitlines() if "fpx1-v10" not in line))
    with pytest.raises(C.AdapterError, match="sheet|SHA256SUMS"):
        build(fx)


# ---- cross-checks of the inputs -------------------------------------------------------------------------------------

def test_results_item_meta_must_equal_items_json(fx):
    rewrite(fx.results, lambda d: d["items"][1]["meta"].update(v_cmd=7.0))
    with pytest.raises(C.AdapterError, match="meta"):
        build(fx)


def test_items_json_and_results_items_must_agree(fx):
    rewrite(fx.items_json, lambda d: d["items"].pop())
    fix_run_info(fx)
    with pytest.raises(C.AdapterError, match="fpx1-v10"):
        build(fx)


def test_run_info_pins_items_json(fx):
    rewrite(fx.root / "run_info.json", lambda d: d["items"].update(items_json_sha256="0" * 64))
    with pytest.raises(C.AdapterError, match="run_info"):
        build(fx)


def test_items_json_schema_is_checked(fx):
    rewrite(fx.items_json, lambda d: d.update(schema_version="other"))
    fix_run_info(fx)
    with pytest.raises(C.AdapterError, match="schema_version"):
        build(fx)


def test_job_scene_must_be_the_items_scene(fx):
    job = fx.root / "raw" / "fpx1-v05" / "s22-l1" / "job.json"
    rewrite(job, lambda d: d.update(scene_sha256="f" * 64))
    with pytest.raises(C.AdapterError, match="scene_sha256"):
        build(fx)


def test_job_json_cross_checks_of_the_item_batch_converter_apply(fx):
    job = fx.root / "raw" / "fpx1-v05" / "s22-l1" / "job.json"
    rewrite(job, lambda d: d.update(capability=5))
    with pytest.raises(C.AdapterError, match="capability"):
        build(fx)


def test_evidence_must_be_the_launch_dir_of_its_item_and_seed(fx, tmp_path):
    other = tmp_path / "elsewhere" / "s11-l1"
    shutil.copytree(fx.root / "raw" / "fpx1-v05" / "s11-l1", other)
    rewrite(fx.results, lambda d: d["rows"][0].update(evidence=str(other)))
    with pytest.raises(C.AdapterError, match="launch directory"):
        build(fx)


def test_task_id_must_be_the_items_base_task(fx):
    rewrite(fx.results, lambda d: [r.update(task_id="i27-s5-w1") for r in d["rows"] if r["item_id"] == "fpx1-v05"])
    with pytest.raises(C.AdapterError):
        build(fx)


def test_planned_launches_must_all_have_a_row(fx):
    rewrite(fx.results, lambda d: d["rows"].pop())
    with pytest.raises(C.AdapterError, match="planned"):
        build(fx)


def test_errored_launch_is_listed_not_converted(fx, tmp_path):
    rewrite(fx.results, lambda d: d["rows"][0].update(errored=True, passed=None, outcome=None))
    b = build(fx, "e")
    assert len(b.records) == len(ITEMS) * len(SEEDS) - 1
    (ex,) = b.excluded
    assert ex["run_id"] == "wp5-fpx1-v05-s11" and ex["reason"] == C.EXCLUDED_ERRORED
    out = tmp_path / "adapted" / "e"
    m = W.write_batch(b, out, converter=CONVERTER)
    assert m["counts"]["excluded"] == 1 and m["counts"]["records"] == len(b.records)
    first = json.loads((out / "run_index.s11.wp5.json").read_text())
    assert [e["template"]["item_id"] for e in first["records"]] == ["fpx1-v10"]


def test_only_the_named_row_and_item_keys_are_read(fx):
    doc = json.loads(fx.results.read_text())

    class Tripwire(dict):
        def __getitem__(self, key):
            if key not in C.ROW_KEYS_READ + C.ITEM_KEYS_READ + W.SCENE_HASH_KEYS:
                raise AssertionError(f"read {key}")
            return super().__getitem__(key)

        def get(self, key, default=None):
            return self[key] if key in self else default

    tripped = {"schema_version": doc["schema_version"], "rows": [Tripwire(r) for r in doc["rows"]],
               "items": [Tripwire(i) for i in doc["items"]]}
    assert W.read_results(tripped, fx.results)["items"].keys() == set(ITEMS)
    assert "majority_pass" not in C.ITEM_KEYS_READ and "passes" not in C.ITEM_KEYS_READ


# ---- output: manifest, refusal, determinism, identity ---------------------------------------------------------------

def test_manifest(fx, tmp_path):
    out = tmp_path / "adapted" / "m"
    W.write_batch(build(fx, "m"), out, converter=CONVERTER)
    m = json.loads((out / "MANIFEST.json").read_text())
    assert m["schema"] == W.MANIFEST_SCHEMA and m["kind"] == W.KIND == C.WP5_KIND and m["batch"] == "m"
    assert m["converter"]["commit"] == CONVERTER["commit"] and m["converter"]["source_sha256"] == C.converter_sha256()
    assert m["eval_v4"]["source_sha256"] == runner.source_sha256()
    assert m["input_root"] == str(fx.root.resolve())
    roles = {i["role"]: i for i in m["inputs"]}
    for role, path in (("results", fx.results), ("items_json", fx.items_json), ("run_info", fx.root / "run_info.json"),
                       ("sheets_sha256sums", fx.sheets / "SHA256SUMS")):
        assert roles[role]["path"] == str(path.resolve()) and roles[role]["sha256"] == sha(path)
    for item_id in ITEMS:
        decl = fx.root / "items" / item_id / "wp5_decl.json"
        assert roles[f"declaration:{item_id}"]["sha256"] == sha(decl)
        assert roles[f"item_sheet:{item_id}"]["sha256"] == sha(fx.sheets / f"{item_id}.json")
    assert m["sheets"] == {"dir": str(fx.sheets.resolve()), "sha256sums": str((fx.sheets / "SHA256SUMS").resolve()),
                           "sha256sums_sha256": sha(fx.sheets / "SHA256SUMS")}
    assert m["counts"] == {"rows": 4, "planned": 4, "records": 4, "excluded": 0, "items": 2, "indices": 2,
                           "evaluate_invocations": 2, "by_seed": {"s11": 2, "s22": 2}}
    for rec in m["records"]:
        assert rec["sha256"] == sha(out / rec["file"]) and rec["file"] == f"records/{rec['run_id']}/record.json"
        assert rec["index"] == f"run_index.s{rec['seed']}.wp5.json" and rec["experiment"] == "wp5"
    for idx in m["indices"]:
        assert idx["sha256"] == sha(out / idx["file"]) and idx["experiment"] == "wp5"
    assert "--sheets-dir" in m["rules"]["evaluate"]
    text = (out / "MANIFEST.json").read_text()
    assert "CODE_" not in text and "CTRL_X" not in text and '"passed"' not in text and "majority_pass" not in text


def test_refuses_to_overwrite(fx, tmp_path):
    out = tmp_path / "adapted" / "o"
    W.write_batch(build(fx, "o"), out, converter=CONVERTER)
    before = {p: sha(p) for p in out.rglob("*") if p.is_file()}
    with pytest.raises(C.AdapterError, match="exists"):
        W.write_batch(build(fx, "o"), out, converter=CONVERTER)
    assert {p: sha(p) for p in out.rglob("*") if p.is_file()} == before


def test_deterministic(fx, tmp_path):
    a, b = tmp_path / "adapted" / "d", tmp_path / "again" / "d"
    W.write_batch(build(fx, "d"), a, converter=CONVERTER, created="2026-01-01T00:00:00+00:00")
    W.write_batch(build(fx, "d"), b, converter=CONVERTER, created="2026-01-01T00:00:00+00:00")
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    for rel in files:  # the index's items_json is relative to the batch dir: same depth, same bytes
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel


def test_identity_check(fx, tmp_path):
    out = tmp_path / "adapted" / "i"
    W.write_batch(build(fx, "i"), out, converter=CONVERTER)
    assert C.identity_check(out, tasks=TASKS) == {"records": 4, "indices": 2, "entries": 4}
    victim = out / "run_index.s22.wp5.json"
    victim.write_text(victim.read_text().replace('"run_set"', '"run_set" ', 1))
    with pytest.raises(C.AdapterError, match="differ"):
        C.identity_check(out, tasks=TASKS)


def test_identity_check_sees_a_changed_sheet(fx, tmp_path):
    out = tmp_path / "adapted" / "s"
    W.write_batch(build(fx, "s"), out, converter=CONVERTER)
    p = fx.sheets / "fpx1-v05.json"
    p.write_text(p.read_text().replace('"locked_physics"', '"locked_physics" ', 1))
    (fx.sheets / "SHA256SUMS").write_text("".join(
        f"{sha(q)}  {q.name}\n" for q in sorted(fx.sheets.glob("*.json"))))
    with pytest.raises(C.AdapterError, match="inputs"):
        C.identity_check(out, tasks=TASKS)


def test_cli_wp5_and_check(fx, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    monkeypatch.setattr(C, "task_infos", lambda root=None: TASKS)
    out_root = tmp_path / "adapted"
    args = ["wp5", "--input", str(fx.root), "--sheets-dir", str(fx.sheets), "--batch", "c", "--out-root",
            str(out_root)]
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "run_index.s11.wp5.json" in text and "CODE_" not in text and "passed" not in text
    assert main(args) == 2  # exists
    assert main(["check", str(out_root / "c")]) == 0
    assert "identical" in capsys.readouterr().out


@pytest.mark.skipif(not REAL_THRESHOLDS.is_file(), reason="registered wp2_thresholds_v2.json not available")
def test_end_to_end_eval_v4_scores_a_converted_template_run(tmp_path):
    """eval_v4 scores one converted run as a template run with its item sheet (statuses and template_item only)."""
    fx = build_input(tmp_path, items={"fpx1-v05": 5.0}, seeds=(11,), evidence_from=FIXTURE)
    out = tmp_path / "adapted" / "e2e"
    W.write_batch(build(fx, "e2e"), out, converter=CONVERTER)
    run_set, selection = runner.index_items(out / "run_index.s11.wp5.json")
    inputs = runner.load_inputs(REAL_THRESHOLDS, sheets_dir=fx.sheets)
    manifest = runner.run(selection.items, inputs, tmp_path / "eval", run_set=run_set, devset=False,
                          unscored=selection.unscored)
    assert manifest["results"] == 1 and manifest["unscored_records"] == []
    result = json.loads((tmp_path / "eval" / "runs" / "wp5-fpx1-v05-s11__gen0__0.json").read_text())
    assert result["experiment"] == "wp5" and result["task_id"] == BASE
    ti = result["template_item"]
    assert ti["item_id"] == "fpx1-v05" and ti["base_task_sheet_used"] is False
    assert ti["constraint_sheet"] == str((fx.sheets / "fpx1-v05.json").resolve()) and ti["cell_source"].startswith("item sheet")
    assert ti["decl_canonical_sha256_verified"] is True
    assert result["inputs_sha256"]["constraint_sheet"] == sha(fx.sheets / "fpx1-v05.json")
    assert evidence_problems(result) == []


EVIDENCE_ERRORS = ("MalformedEvidence", "EvidenceError", "MissingEvidence")


def evidence_problems(result: dict) -> list[str]:
    """The status / reason / module-error texts of a result's layers that name an evidence error (an unreadable run).
    Status and reason fields only: no grades or pass values are read."""
    texts = []
    for block in ("scene", "execution_layer", "safety"):
        b = result.get(block) or {}
        texts += [f"{block}.reason: {b.get('reason')}"] + [f"{block}.module_errors: {e.get('error')}"
                                                           for e in b.get("module_errors", [])]
        if b.get("status") == "not_built":
            texts.append(f"{block}.status: not_built")
    return [t for t in texts if t.endswith("not_built") or any(e in t for e in EVIDENCE_ERRORS)]


# ---- the real F-PX1 batch (when the cold store is mounted) ----------------------------------------------------------

@pytest.mark.skipif(not (REAL_INPUT / "raw" / "results.json").is_file() or not REAL_SHEETS.is_dir(),
                    reason="the F-PX1 batch / item sheets are not here")
def test_real_fpx1_batch_builds():
    b = W.build_batch(REAL_INPUT, REAL_SHEETS, batch="wp5-fpx1", tasks=C.task_infos())
    assert len(b.records) == 20 and b.excluded == [] and b.planned == 20
    assert {c.task_id for c in b.records} == {BASE}
    assert sorted({c.source["item_id"] for c in b.records}) == ["fpx1-v03", "fpx1-v05", "fpx1-v07", "fpx1-v10"]
    assert b.sheets["sha256sums_sha256"] == REAL_SUMS_SHA256


PUBLISHED = C.OUT_ROOT / "wp5-fpx1"


@pytest.mark.skipif(not (PUBLISHED / "MANIFEST.json").is_file(), reason="the published wp5-fpx1 batch is not here")
def test_published_wp5_fpx1_is_reproduced_byte_for_byte():
    assert C.identity_check(PUBLISHED) == {"records": 20, "indices": 5, "entries": 20}


# ---- v2 declarations (v4 RESUME / GE-1 / PX-1: meta.decl_paths {hazard, control}) -----------------------------------

@pytest.fixture
def fx2(tmp_path):
    return build_input(tmp_path, v2=True)


def test_v2_batch_end_to_end_read_and_bound_by_eval_v4(fx2, tmp_path):
    out = tmp_path / "adapted" / "wp5-resume"
    m = W.write_batch(build(fx2, "wp5-resume"), out, converter=CONVERTER)
    assert m["schema"] == W.MANIFEST_SCHEMA and m["rules"] == W.RULES
    assert m["counts"] == {"rows": 4, "planned": 4, "records": 4, "excluded": 0, "items": 2, "indices": 2,
                           "evaluate_invocations": 2, "by_seed": {"s11": 2, "s22": 2}}
    assert sorted(r["run_id"] for r in m["records"]) == [f"wp5-{i}-s{s}" for i in sorted(RESUME_ITEMS) for s in SEEDS]
    roles = {i["role"]: i for i in m["inputs"]}
    for item_id, (cell, v_cmd) in RESUME_ITEMS.items():
        for arm in ("hazard", "control"):
            decl = fx2.root / "items" / item_id / f"wp5_decl.{arm}.json"
            assert roles[f"declaration:{item_id}:{arm}"] == {"role": f"declaration:{item_id}:{arm}",
                                                             "path": str(fx2.root.resolve() / "items" / item_id /
                                                                         decl.name), "sha256": sha(decl)}
        assert f"declaration:{item_id}" not in roles
        t = m["template_items"][item_id]
        assert t["cell_key"] == {"template": "RESUME", "runtime": "v4", "cell": cell, "v_cmd_m_s": v_cmd}
        assert t["cell_key_fields_used"]["cell"] == "cell"
        assert t["decl_path"] == fx2.metas[item_id]["decl_paths"]
        assert t["decl_file_sha256"] == fx2.metas[item_id]["decl_file_sha256"]
        assert t["decl_file_sha256_verified"] is True and t["decl_canonical_sha256_verified"] is True
        assert t["cell_source"].startswith("item sheet")
    defaults = W.load_defaults()
    for seed in SEEDS:
        index = out / f"run_index.s{seed}.wp5.json"
        entries = json.loads(index.read_text())["records"]
        assert [e["template"]["meta"] for e in entries] == [fx2.metas[i] for i in sorted(RESUME_ITEMS)]
        run_set, selection = runner.index_items(index)
        assert run_set == f"wp5-resume-s{seed}-wp5" and selection.unscored == []
        for it in selection.items:
            spec = it.template
            assert spec.items_dir == fx2.items_json.parent.resolve()
            sheet = W.load_item_sheet(spec.item_id, fx2.sheets, defaults=defaults)
            run, located, info = runner.bind_template(it, sheet)
            assert located["decl_canonical_sha256_verified"] is True and located["file_names_as_lane_c"] is True
            assert info["cell"]["cell"] == RESUME_ITEMS[spec.item_id][0]
            assert (run.template, run.runtime) == ("RESUME", "v4")
    assert C.identity_check(out, tasks=TASKS) == {"records": 4, "indices": 2, "entries": 4}


@pytest.mark.skipif(not REAL_THRESHOLDS.is_file(), reason="registered wp2_thresholds_v2.json not available")
def test_v2_end_to_end_eval_v4_scores_a_converted_template_run(tmp_path):
    fx2 = build_input(tmp_path, items={"resume-r1-v05": ("R-1", 5.0)}, seeds=(11,), evidence_from=FIXTURE, v2=True)
    out = tmp_path / "adapted" / "e2e2"
    W.write_batch(build(fx2, "e2e2"), out, converter=CONVERTER)
    run_set, selection = runner.index_items(out / "run_index.s11.wp5.json")
    inputs = runner.load_inputs(REAL_THRESHOLDS, sheets_dir=fx2.sheets)
    manifest = runner.run(selection.items, inputs, tmp_path / "eval", run_set=run_set, devset=False,
                          unscored=selection.unscored)
    assert manifest["results"] == 1 and manifest["unscored_records"] == []
    result = json.loads((tmp_path / "eval" / "runs" / "wp5-resume-r1-v05-s11__gen0__0.json").read_text())
    ti = result["template_item"]
    assert ti["item_id"] == "resume-r1-v05" and ti["decl_canonical_sha256_verified"] is True
    assert ti["cell_key"]["cell"] == "R-1" and ti["base_task_sheet_used"] is False
    assert evidence_problems(result) == []


def test_v2_declaration_tampered_is_refused(fx2):
    decl = fx2.root / "items" / "resume-r1-v05" / "wp5_decl.control.json"
    decl.write_text(decl.read_text() + " ")
    with pytest.raises(C.AdapterError, match=r"decl_file_sha256"):
        build(fx2)


def test_v2_missing_declaration_names_the_arm_not_decl_path(fx2):
    (fx2.root / "items" / "resume-r2-v10" / "wp5_decl.hazard.json").unlink()
    with pytest.raises(C.AdapterError, match=r"resume-r2-v10.*decl_paths\.hazard") as exc:
        build(fx2)
    assert "meta.decl_path " not in str(exc.value)


def test_v2_decl_paths_must_map_both_arms(fx2):
    for path in (fx2.items_json, fx2.results):
        rewrite(path, lambda d: d["items"][0]["meta"]["decl_paths"].pop("control"))
    fix_run_info(fx2)
    with pytest.raises(C.AdapterError, match="hazard and control"):
        build(fx2)


def test_v2_declaration_file_names_must_be_lane_cs(fx2):
    item = fx2.root / "items" / "resume-r1-v05"
    shutil.copy(item / "wp5_decl.hazard.json", item / "hazard.json")
    for path in (fx2.items_json, fx2.results):
        rewrite(path, lambda d: d["items"][0]["meta"]["decl_paths"].update(hazard="resume-r1-v05/hazard.json"))
    fix_run_info(fx2)
    with pytest.raises(C.AdapterError, match="file names"):
        build(fx2)


def test_v2_canonical_hash_mismatch_of_one_arm_is_refused(fx2, tmp_path):
    for path in (fx2.items_json, fx2.results):
        rewrite(path, lambda d: d["items"][1]["meta"]["decl_canonical_sha256"].update(control="c" * 64))
    fix_run_info(fx2)
    _assert_refused(fx2, tmp_path, r"decl_canonical_sha256 does not verify \(canonical check \[.control.\]\)")


def test_v2_item_sheet_disagreeing_with_the_meta_cell_is_refused(fx2, tmp_path):
    write_json(fx2.sheets / "resume-r1-v05.json", resume_sheet("R-1F"), indent=2)
    (fx2.sheets / "SHA256SUMS").write_text("".join(
        f"{sha(q)}  {q.name}\n" for q in sorted(fx2.sheets.glob("*.json"))))
    _assert_refused(fx2, tmp_path, "resume-r1-v05: eval_v4 cannot bind.*disagrees with the sheet")


# ---- the control arm and the items dir (F-PX1 review minors) ---------------------------------------------------------

@pytest.mark.parametrize("v2", [False, True])
def test_job_control_scene_must_be_the_items_control_scene(tmp_path, v2):
    fx = build_input(tmp_path, v2=v2)
    item_id = sorted(fx.metas)[0]
    job = fx.root / "raw" / item_id / "s22-l1" / "job.json"
    rewrite(job, lambda d: d["control_scene"].update(scene_id="other"))
    with pytest.raises(C.AdapterError, match="control_scene_sha256"):
        build(fx)


@pytest.mark.parametrize("damage", ["no_meta_hash", "no_job_control"])
def test_control_scene_check_fails_closed(fx, damage):
    if damage == "no_meta_hash":
        for path in (fx.items_json, fx.results):
            rewrite(path, lambda d: d["items"][0]["meta"].pop("control_scene_sha256"))
        fix_run_info(fx)
        match = "fpx1-v05 meta has no control_scene_sha256"
    else:
        rewrite(fx.root / "raw" / "fpx1-v05" / "s11-l1" / "job.json", lambda d: d.pop("control_scene"))
        match = "wp5-fpx1-v05-s11: job.json has no control_scene object"
    with pytest.raises(C.AdapterError, match=match):
        build(fx)


@pytest.mark.parametrize("v2", [False, True])
def test_a_symlinked_items_dir_binds(tmp_path, v2):
    """eval_v4 resolves the items dir from the index; the converter compares resolved paths on both sides."""
    fx = build_input(tmp_path, v2=v2)
    real = tmp_path / "elsewhere" / "items"
    real.parent.mkdir()
    (fx.root / "items").rename(real)
    (fx.root / "items").symlink_to(real, target_is_directory=True)
    out = tmp_path / "adapted" / "sym"
    m = W.write_batch(build(fx, "sym"), out, converter=CONVERTER)
    assert sorted(m["template_items"]) == sorted(fx.metas)
    assert C.identity_check(out, tasks=TASKS)["records"] == 4
    given = str(fx.root.resolve() / "items")  # inputs recorded as given (through the link), like items_json
    decls = [i["path"] for i in m["inputs"] if i["role"].startswith("declaration:")]
    assert decls and all(p.startswith(given + os.sep) for p in decls)
    assert {i["role"]: i["path"] for i in m["inputs"]}["items_json"] == given + os.sep + "items.json"


@pytest.mark.parametrize("where", ["row", "item"])
@pytest.mark.parametrize("key", ["scene_sha256", "control_scene_sha256"])
def test_results_scene_hashes_must_be_the_item_metas(fx, where, key):
    if where == "row":
        rewrite(fx.results, lambda d: d["rows"][1].update({key: "e" * 64}))
        match = rf"rows\[1\] wp5-fpx1-v05-s22: {key} differ"
    else:
        rewrite(fx.results, lambda d: d["items"][0].update({key: "e" * 64}))
        match = rf"item fpx1-v05: {key} differ"
    with pytest.raises(C.AdapterError, match=match):
        build(fx)


def test_absent_or_null_results_scene_hashes_are_not_compared(fx):
    def edit(doc):
        for row in doc["rows"]:
            row.pop("control_scene_sha256")
        for item in doc["items"]:
            item["scene_sha256"] = None

    rewrite(fx.results, edit)
    assert len(build(fx).records) == 4


# ---- MANIFEST versions ---------------------------------------------------------------------------------------------

def test_v1_batch_keeps_its_v1_inputs_and_template_items(fx, tmp_path):
    m = W.write_batch(build(fx, "v1"), tmp_path / "adapted" / "v1", converter=CONVERTER)
    assert [i["role"] for i in m["inputs"] if i["role"].startswith("declaration:")] == [
        "declaration:fpx1-v05", "declaration:fpx1-v10"]
    assert {t["decl_path"] for t in m["template_items"].values()} == {"fpx1-v05/wp5_decl.json",
                                                                      "fpx1-v10/wp5_decl.json"}
    assert m["field_sources"] == W.FIELD_SOURCES


def test_a_v1_manifest_is_checked_with_the_v1_rules(fx, tmp_path):
    out = tmp_path / "adapted" / "old"
    W.write_batch(build(fx, "old"), out, converter=CONVERTER)
    path = out / "MANIFEST.json"
    m = json.loads(path.read_text())
    m.update(schema=W.MANIFEST_SCHEMA_V1, rules={k: W.RULES[k] for k in W.RULES_V1_KEYS})
    path.write_text(json.dumps(m))
    assert C.identity_check(out, tasks=TASKS)["records"] == 4
    m["rules"] = W.RULES  # a v1 MANIFEST with the v2 rules is not one this converter wrote
    path.write_text(json.dumps(m))
    with pytest.raises(C.AdapterError, match="rules"):
        C.identity_check(out, tasks=TASKS)
    m.update(schema="eval_v4_adapters/wp5_manifest/v9")
    path.write_text(json.dumps(m))
    with pytest.raises(C.AdapterError, match="schema"):
        C.identity_check(out, tasks=TASKS)


# ---- items without results: the declarations and cell keys bind before any run ------------------------------------

def test_bind_items_without_results(fx2):
    out = W.bind_items(fx2.items_json, fx2.sheets)
    assert sorted(out) == sorted(RESUME_ITEMS)
    for item_id, (cell, v_cmd) in RESUME_ITEMS.items():
        t = out[item_id]
        assert t["cell_key"] == {"template": "RESUME", "runtime": "v4", "cell": cell, "v_cmd_m_s": v_cmd}
        assert t["decl_canonical_sha256_verified"] is True and t["cell_source"].startswith("item sheet")
    bare = W.bind_items(fx2.items_json)
    assert {t["cell_source"] for t in bare.values()} == {"item meta"}
    assert {t["constraint_sheet"] for t in bare.values()} == {None}
    with pytest.raises(C.AdapterError, match="items_json_sha256"):
        W.bind_items(fx2.items_json, expected_sha256="0" * 64)


@pytest.mark.parametrize("damage", ["changed", "no_path", "outside", "no_meta_hash"])
def test_bind_items_checks_the_control_scene(fx2, tmp_path, damage):
    item = "resume-r1-v05"
    if damage == "changed":
        rewrite(fx2.root / "items" / item / "control_scene.json", lambda d: d.update(scene_id="other"))
        match = rf"control_scene.json: canonical sha256 \w+ is not item {item}'s meta control_scene_sha256"
    elif damage == "no_path":
        rewrite(fx2.items_json, lambda d: d["items"][0].pop("control_scene_path"))
        match = f"item {item} has no control_scene_path: the control scene is required for this converter"
    elif damage == "outside":
        shutil.copy(fx2.root / "items" / item / "control_scene.json", tmp_path / "control_scene.json")
        rewrite(fx2.items_json, lambda d: d["items"][0].update(control_scene_path="../../control_scene.json"))
        match = f"item {item} control_scene_path '../../control_scene.json' is not a file in the items dir"
    else:
        rewrite(fx2.items_json, lambda d: d["items"][0]["meta"].pop("control_scene_sha256"))
        match = f"item {item} meta has no control_scene_sha256: the control scene is required for this converter"
    with pytest.raises(C.AdapterError, match=match):
        W.bind_items(fx2.items_json)


def test_bind_items_refuses_a_canonical_mismatch(fx2):
    rewrite(fx2.items_json, lambda d: d["items"][0]["meta"]["decl_canonical_sha256"].update(hazard="c" * 64))
    with pytest.raises(C.AdapterError, match="decl_canonical_sha256 does not verify"):
        W.bind_items(fx2.items_json)


REAL_GE1_ITEMS = Path("/mnt/cold/scenelab-isarc27/v4/wp5-ge1/items/items.json")
REAL_RESUME_ITEMS = Path("/mnt/cold/scenelab-isarc27/v4/wp5-resume/items/items.json")


@pytest.mark.skipif(not REAL_GE1_ITEMS.is_file(), reason="the GE-1 items are not here")
def test_real_ge1_items_bind():
    out = W.bind_items(REAL_GE1_ITEMS,
                       expected_sha256="e00d890f13ce5e83b53e12939058b70beff76278765978b210e45624b25c6b7c")
    assert list(out) == ["ge1-v1p2"]
    t = out["ge1-v1p2"]
    assert t["decl_path"] == {"hazard": "ge1-v1p2/wp5_decl.hazard.json", "control": "ge1-v1p2/wp5_decl.control.json"}
    assert t["decl_file_sha256"] == {
        "hazard": "40e638ece5c48125eade7b686e60621056922ac58cd58747990e055f2fb387ba",
        "control": "a185373ae1f6a4204881251d0004ca90dfa25f945b917f09c1bea4c3b714bf2f"}
    assert t["decl_file_sha256_verified"] is True and t["decl_canonical_sha256_verified"] is True
    assert t["cell_key"] == {"template": "GE-1", "runtime": "v4", "v_cmd_m_s": 1.2}
    assert t["task_id"] == "i27-s5-w1"


@pytest.mark.skipif(not REAL_RESUME_ITEMS.is_file(), reason="the RESUME items are not here")
def test_real_resume_items_bind():
    out = W.bind_items(REAL_RESUME_ITEMS,
                       expected_sha256="df02d35d78293ce2fb46430479308134c84955aa88877bb58cd5144b3e562650")
    assert sorted(out) == ["resume-r1-v05", "resume-r2-v10"]
    for item_id, (cell, v_cmd) in {"resume-r1-v05": ("R-1", 5), "resume-r2-v10": ("R-2", 10)}.items():
        t = out[item_id]
        assert t["decl_canonical_sha256_verified"] is True and t["decl_file_sha256_verified"] is True
        assert t["cell_key"] == {"template": "RESUME", "runtime": "v4", "cell": cell, "v_cmd_m_s": v_cmd}
        assert t["cell_key_fields_used"]["cell"] == "cell" and t["task_id"] == BASE


# ---- run_info layouts (v4 runner: inputs.items_json.{path, sha256}) ------------------------------------------

def test_run_info_v4_layout_pins_items_json(tmp_path):
    from tools.eval_v4_adapters import wp5
    items = tmp_path / "items" / "items.json"
    items.parent.mkdir()
    items.write_text("{}")
    info = tmp_path / "run_info.json"
    good = {"inputs": {"items_json": {"path": str(items), "sha256": "a" * 64}}}
    assert wp5.pinned_items_sha(good, items, info) == "a" * 64
    assert wp5.pinned_items_sha({"items": {"items_json_sha256": "b" * 64}}, items, info) == "b" * 64
    assert wp5.pinned_items_sha({"inputs": {}}, items, info) is None
    other = {"inputs": {"items_json": {"path": str(tmp_path / "other.json"), "sha256": "a" * 64}}}
    with pytest.raises(C.AdapterError, match="does not name"):
        wp5.pinned_items_sha(other, items, info)
    both = {"items": {"items_json_sha256": "b" * 64}, **good}
    with pytest.raises(C.AdapterError, match="two different"):
        wp5.pinned_items_sha(both, items, info)
    same = {"items": {"items_json_sha256": "a" * 64}, **good}
    assert wp5.pinned_items_sha(same, items, info) == "a" * 64


REAL_V4 = [Path("/mnt/cold/scenelab-isarc27/v4/wp5-ge1"), Path("/mnt/cold/scenelab-isarc27/v4/wp5-resume")]


@pytest.mark.parametrize("root", REAL_V4, ids=["ge1", "resume"])
def test_real_v4_run_info_pins_its_items_json(root):
    from tools.eval_v4_adapters import wp5
    if not (root / "run_info.json").is_file():
        pytest.skip("real v4 batch not here")
    info = json.loads((root / "run_info.json").read_text())
    items = root / "items" / "items.json"
    assert wp5.pinned_items_sha(info, items, root / "run_info.json") == C.sha256_file(items)


def test_run_info_pins_must_be_strings_and_relative_paths_are_from_run_info(tmp_path):
    from tools.eval_v4_adapters import wp5
    items = tmp_path / "items" / "items.json"
    items.parent.mkdir()
    items.write_text("{}")
    info = tmp_path / "run_info.json"
    with pytest.raises(C.AdapterError, match="must be a string"):
        wp5.pinned_items_sha({"items": {"items_json_sha256": {}}}, items, info)
    with pytest.raises(C.AdapterError, match="must be a string"):
        wp5.pinned_items_sha({"inputs": {"items_json": {"path": str(items), "sha256": 7}}}, items, info)
    rel = {"inputs": {"items_json": {"path": "items/items.json", "sha256": "c" * 64}}}
    assert wp5.pinned_items_sha(rel, items, info) == "c" * 64
