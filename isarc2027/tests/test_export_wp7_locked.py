import json
import shutil
from pathlib import Path

import pytest
from wp7_synthetic import build_source, deviation, lock_row, make_record, run_id_for, write_v1

import analysis.export_wp7_locked as exp
from analysis.wp7_locked import wp7_locked_summary
from analysis.export_wp7_locked import (
    SPECS,
    ExportError,
    SegmentSpec,
    collect_segment,
    main,
    segment_finished,
    v1_cells,
)

REPO = Path(__file__).resolve().parent.parent
MINI = SegmentSpec(
    name="stage31", ledger_matrix="official", runtime_lock_sha256="a" * 64, run_info_head="b" * 40,
    later_head="c" * 40, later_branch="branch-after-c2-stage31", order_sha256="d" * 64, task_set_sha256="e" * 64, model_lock_sha256="f" * 64,
    capabilities=(1, 2), task_kinds=("C", "O1"), seeds=(11, 22), cells=8,
)
MINI_SITE = SegmentSpec(
    name="site", ledger_matrix="site", runtime_lock_sha256="1" * 64, run_info_head="2" * 40, later_head="3" * 40,
    later_branch="branch-after-c2-site",
    order_sha256="4" * 64, task_set_sha256="5" * 64, model_lock_sha256="6" * 64,
    capabilities=(2,), task_kinds=("W1", "W2"), seeds=(11, 22), cells=4,
)


def _cells(spec):
    return [(f"{spec.name}-c{cap}-{kind}", seed, cap, kind)
            for cap in spec.capabilities for kind in spec.task_kinds for seed in spec.seeds]


def _original(spec):
    return [make_record((task, seed), cap, kind, passed=(seed == 11), matrix=spec.ledger_matrix)
            for task, seed, cap, kind in _cells(spec)]


def _locked_runs(spec, *, evolved=()):
    runs = []
    for task, seed, cap, kind in _cells(spec):
        cell = (task, seed)
        if cell in evolved:
            rows = [lock_row(cell, 1, [deviation("/stabiliser/bound_nm")])]
            runs.append((make_record(cell, cap, kind, passed=True, generations=2, matrix=spec.ledger_matrix), rows))
        else:
            runs.append((make_record(cell, cap, kind, passed=seed != 22, matrix=spec.ledger_matrix), None))
    return runs


def _v1(spec):
    return {(r["task_id"], r["seed"]): (r["capability"], r["task_kind"]) for r in _original(spec)}


def _source(tmp_path, spec=MINI, **kwargs):
    source = tmp_path / "cold"
    build_source(source, spec, _locked_runs(spec), **kwargs)
    return source


def _collect(source, spec=MINI, **kwargs):
    return collect_segment(source, spec, _v1(spec), **kwargs)


def _edit(path, edit):
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def _ledger_edit(source, edit):
    path = source / "stage31/raw/ledger.jsonl"
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    edit(entries)
    path.write_text("\n".join(json.dumps(e, sort_keys=True) for e in entries) + "\n", encoding="utf-8")


def test_a_complete_segment_is_copied_byte_for_byte_and_summed(tmp_path):
    source = tmp_path / "cold"
    cell = _cells(MINI)[0][:2]
    runs = _locked_runs(MINI, evolved={cell})
    build_source(source, MINI, runs, served=("model-a", "model-b"), usd_calls=("0.001500", "0.002500", "0.000001"))
    out = _collect(source).files
    run_id = run_id_for(cell)
    raw = source / "stage31/raw"
    assert out[f"records/{run_id}.json"][0] == (raw / f"runs/{run_id}/record.json").read_bytes()
    assert out[f"physics_lock/{run_id}.jsonl"][0] == (raw / f"runs/{run_id}/evidence/pipeline/physics_lock.jsonl").read_bytes()
    for name, path in (("ledger.jsonl", raw / "ledger.jsonl"), ("physics_lock.json", raw / "physics_lock.json"),
                       ("run_info.json", source / "stage31/run_info.json")):
        assert out[name][0] == path.read_bytes() and out[name][1] == str(path)
    assert sum(k.startswith("records/") for k in out) == 8 and sum(k.startswith("physics_lock/") for k in out) == 1
    calls = json.loads(out["calls_cost.json"][0])["runs"]
    assert len(calls) == 8
    # only these columns, summed over calls.jsonl exactly (decimal strings, no float drift)
    assert calls[run_id] == {"calls": 3, "input_tokens": 300, "output_tokens": 60, "usd": "0.004001"}
    assert json.loads(out["models.json"][0])["runs"][run_id] == {
        "calls": 3, "calls_by_served_model": {"model-a": 2, "model-b": 1}, "calls_without_served_model": 0,
        "served_models": ["model-a", "model-b"], "model_ids": ["alias"]}


@pytest.mark.parametrize("empty", [None, "", "  ", "missing"])
def test_a_call_without_a_served_model_is_counted_not_listed(tmp_path, empty):
    source = _source(tmp_path)  # two calls per run, both served by model-a
    run_id = run_id_for(_cells(MINI)[0][:2])
    path = source / f"stage31/raw/runs/{run_id}/evidence/pipeline/calls.jsonl"
    calls = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if empty == "missing":
        del calls[0]["served_model"]
    else:
        calls[0]["served_model"] = empty
    path.write_text("".join(json.dumps(c) + "\n" for c in calls), encoding="utf-8")
    out = _collect(source).files
    models = json.loads(out["models.json"][0])["runs"]
    assert models[run_id] == {"calls": 2, "calls_by_served_model": {"model-a": 1}, "calls_without_served_model": 1,
                              "served_models": ["model-a"], "model_ids": ["alias"]}
    other = run_id_for(_cells(MINI)[1][:2])
    assert models[other]["calls_by_served_model"] == {"model-a": 2} and models[other]["calls_without_served_model"] == 0
    assert json.loads(out["calls_cost.json"][0])["runs"][run_id]["calls"] == 2  # still a call, still paid for


def test_provenance_records_the_notes_markers_and_finish_marker(tmp_path):
    source = _source(tmp_path)
    got = _collect(source)
    assert set(got.notes) == {"EXECUTION-NOTE-C.md", "EXECUTION-NOTE-C-2.md", "EXECUTION-NOTE-C-3.md"}
    assert got.notes["EXECUTION-NOTE-C.md"] == exp._sha256((source / "EXECUTION-NOTE-C.md").read_bytes())
    assert got.markers == {"ERROR.2026-01-01T00-00": "cell-001 rc=241\n"}
    assert got.info["finished_marker"] == "logs/driver.log: driver: stage31 matrix complete"
    assert got.info["partial"] is False and got.info["cells"] == 8 and got.info["retries"] == {}


def test_the_finish_marker_can_be_the_done_file(tmp_path):
    source = _source(tmp_path, finished=False)
    with pytest.raises(ExportError, match="no finish marker"):
        _collect(source)
    (source / "DONE").write_text("2026-11-08T00:00:00+11:00\n", encoding="utf-8")
    assert segment_finished(source, "stage31") == "DONE" and not _collect(source).info["partial"]


def test_another_segments_complete_line_does_not_finish_this_one(tmp_path):
    source = _source(tmp_path, finished=False)
    (source / "logs").mkdir()
    (source / "logs/driver.log").write_text("x driver: site matrix complete\n", encoding="utf-8")
    assert segment_finished(source, "stage31") is None


def test_an_unfinished_segment_is_exported_only_with_allow_partial(tmp_path):
    source = tmp_path / "cold"
    runs = _locked_runs(MINI)[:5]
    build_source(source, MINI, runs, finished=False)
    with pytest.raises(ExportError, match="no finish marker"):
        _collect(source)
    got = _collect(source, allow_partial=True)
    assert got.info["partial"] is True and got.info["cells"] == 5


def test_fewer_cells_than_v1_are_refused_even_when_finished(tmp_path):
    source = tmp_path / "cold"
    build_source(source, MINI, _locked_runs(MINI)[:7])
    with pytest.raises(ExportError, match="missing 1"):
        _collect(source)
    assert _collect(source, allow_partial=True).info["partial"] is True


def test_a_cell_that_v1_does_not_have_is_refused_always(tmp_path):
    source = tmp_path / "cold"
    runs = _locked_runs(MINI)
    stranger = make_record(("stage31-other", 11), 1, "C", passed=True)
    build_source(source, MINI, [*runs, (stranger, None)])
    with pytest.raises(ExportError, match="not a cell of v1"):
        _collect(source, allow_partial=True)


def test_a_cell_whose_capability_differs_from_v1_is_refused(tmp_path):
    source = tmp_path / "cold"
    runs = _locked_runs(MINI)
    task, seed, _, kind = _cells(MINI)[0]
    runs[0] = (make_record((task, seed), 2, kind, passed=True), None)
    build_source(source, MINI, runs)
    with pytest.raises(ExportError, match="differ from v1's cell"):
        _collect(source)


@pytest.mark.parametrize("mutate, message", [
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(runtime_lock_sha256="0" * 64)), "runtime lock"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(git_head="0" * 40)), "git_head"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(physics_lock=False)), "physics_lock"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(budget_usd_per_run="5")), "budget"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(memory="on")), "memory"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(schema="other")), "schema"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d.update(order_sha256="0" * 64)), "order_sha256"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d["registration"].update(sha256="0" * 64)), "registered sha256"),
    (lambda s: _edit(s / "stage31/run_info.json", lambda d: d["execution_note"].update(sha256="0" * 64)), "execution note"),
    (lambda s: (s / "EXECUTION-NOTE-C-2.md").write_text("no heads here\n", encoding="utf-8"), "does not name the head"),
    (lambda s: (s / "EXECUTION-NOTE-C-2.md").unlink(), "EXECUTION-NOTE-C-2.md is missing"),
    (lambda s: (s / "EXECUTION-NOTE-C-3.md").unlink(), "EXECUTION-NOTE-C-3.md is missing"),
    (lambda s: _edit(s / "stage31/raw/physics_lock.json", lambda d: d.update(physics_lock=False)), "physics_lock is not true"),
    (lambda s: _edit(s / "stage31/raw/physics_lock.json", lambda d: d.update(locked_fields=["materials"])), "nine locked fields"),
    (lambda s: _ledger_edit(s, lambda e: e[0]["frozen"].update(matrix_order_sha256="0" * 64)), "ledger header"),
    (lambda s: _ledger_edit(s, lambda e: e[0]["frozen"].update(memory_enabled=True)), "ledger header"),
    (lambda s: _ledger_edit(s, lambda e: e[1].update(run_record_sha256="0" * 64)), "run_record_sha256"),
    (lambda s: _ledger_edit(s, lambda e: e[1].update(status="failed" if e[1]["status"] == "passed" else "passed")), "status"),
    (lambda s: _ledger_edit(s, lambda e: e[1].update(outcome_code="OTHER")), "outcome_code"),
    (lambda s: _ledger_edit(s, lambda e: e[1].update(cell="c01/C/99")), "cell"),
    (lambda s: _ledger_edit(s, lambda e: e.append(dict(e[1]))), "two ledger attempts"),
    (lambda s: _ledger_edit(s, lambda e: e.insert(0, {"type": "attempt"})), "exactly one header"),
    (lambda s: shutil.rmtree(s / "stage31/raw/runs/" / run_id_for(_cells(MINI)[0][:2]) / "evidence"), "cannot read"),
    (lambda s: (s / "stage31/raw/runs/s31-stray").mkdir(), "does not list"),
])
def test_refusals(tmp_path, mutate, message):
    source = _source(tmp_path)
    mutate(source)
    with pytest.raises(ExportError, match=message):
        _collect(source)


def test_a_record_that_differs_from_its_ledger_digest_is_refused(tmp_path):
    source = _source(tmp_path)
    run_id = run_id_for(_cells(MINI)[0][:2])
    _edit(source / f"stage31/raw/runs/{run_id}/record.json", lambda d: d.update(wall_s=1.0))
    with pytest.raises(ExportError, match="run_record_sha256"):
        _collect(source)


def test_a_record_in_another_directory_than_its_run_id_is_refused(tmp_path):
    source = _source(tmp_path)
    run_id = run_id_for(_cells(MINI)[0][:2])
    _edit(source / f"stage31/raw/runs/{run_id}/record.json", lambda d: d.update(run_id="s31-other"))
    with pytest.raises(ExportError, match="record run_id"):
        _collect(source)


def test_a_stray_run_directory_is_tolerated_while_the_segment_runs(tmp_path):
    source = _source(tmp_path)
    (source / "stage31/raw/runs/s31-in-progress/evidence").mkdir(parents=True)
    assert _collect(source, allow_partial=True).info["cells"] == 8


@pytest.mark.parametrize("mutate, message", [
    (lambda row: row.update(schema_version="isarc27-v4-physics-lock/v0"), "schema"),
    (lambda row: row.pop("refused"), "keys"),
    (lambda row: row.update(extra=1), "keys"),
    (lambda row: row.update(run_label="s31-other"), "run_label"),
    (lambda row: row.update(refused="no"), "wrong type"),
    (lambda row: row.update(child_id_after=None), "no child id"),
    (lambda row: row.update(deviations={}), "not a list"),
    (lambda row: row["deviations"][0].pop("action"), "deviation"),
])
def test_a_malformed_physics_lock_row_is_refused(tmp_path, mutate, message):
    source = tmp_path / "cold"
    cell = _cells(MINI)[0][:2]
    build_source(source, MINI, _locked_runs(MINI, evolved={cell}))
    path = source / f"stage31/raw/runs/{run_id_for(cell)}/evidence/pipeline/physics_lock.jsonl"
    row = json.loads(path.read_text(encoding="utf-8"))
    mutate(row)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ExportError, match=message):
        _collect(source)


def test_a_refused_row_has_no_child_after_and_is_accepted(tmp_path):
    source = tmp_path / "cold"
    cell = _cells(MINI)[0][:2]
    task, seed, cap, kind = _cells(MINI)[0]
    runs = _locked_runs(MINI)
    row = lock_row(cell, 1, [deviation("/stabiliser/bound_nm")], refused=True)
    runs[0] = (make_record(cell, cap, kind, passed=False, outcome="MODEL_REFUSAL", reason="physics_lock: x"), [row])
    build_source(source, MINI, runs)
    assert f"physics_lock/{run_id_for(cell)}.jsonl" in _collect(source).files


def test_a_call_without_cost_or_model_is_refused(tmp_path):
    source = _source(tmp_path)
    run_id = run_id_for(_cells(MINI)[0][:2])
    (source / f"stage31/raw/runs/{run_id}/evidence/pipeline/calls.jsonl").write_text('{"usd": "0.1"}\n', encoding="utf-8")
    with pytest.raises(ExportError, match="not a call"):
        _collect(source)


def test_several_attempts_for_a_cell_are_exported_and_reported(tmp_path):
    source = tmp_path / "cold"
    runs = _locked_runs(MINI)
    task, seed, cap, kind = _cells(MINI)[0]
    first = make_record((task, seed), cap, kind, passed=False, attempt=1)
    second = make_record((task, seed), cap, kind, passed=True, attempt=2)
    runs[0:1] = [(first, None, 1), (second, None, 2)]
    build_source(source, MINI, runs)
    got = _collect(source)
    assert got.info["attempts"] == 9 and got.info["cells"] == 8
    assert got.info["retries"] == {f"{task}/{seed}": [first["run_id"], second["run_id"]]}
    assert f"records/{first['run_id']}.json" in got.files and f"records/{second['run_id']}.json" in got.files


def test_attempt_numbers_must_run_from_one_without_gaps(tmp_path):
    source = tmp_path / "cold"
    runs = _locked_runs(MINI)
    task, seed, cap, kind = _cells(MINI)[0]
    runs[0:1] = [(make_record((task, seed), cap, kind, passed=False, attempt=1), None, 1),
                 (make_record((task, seed), cap, kind, passed=True, attempt=3), None, 3)]
    build_source(source, MINI, runs)
    with pytest.raises(ExportError, match="attempt numbers"):
        _collect(source)


def test_malformed_input_is_an_export_error(tmp_path):
    source = _source(tmp_path)
    (source / "stage31/raw/ledger.jsonl").write_text('{"type": "header"}\n{"type": "attempt"}\n', encoding="utf-8")
    with pytest.raises(ExportError):
        _collect(source)


def _two_segment_root(tmp_path, monkeypatch, *, finished_site=True):
    monkeypatch.setitem(SPECS, "stage31", MINI)
    monkeypatch.setitem(SPECS, "site", MINI_SITE)
    monkeypatch.setattr(exp, "SEGMENTS", ("stage31", "site"))
    root, source = tmp_path / "root", tmp_path / "cold"
    for spec in (MINI, MINI_SITE):
        write_v1(root, spec.name, _original(spec))
        build_source(source, spec, _locked_runs(spec), finished=finished_site or spec is MINI)
    return root, source


def test_main_exports_both_segments_and_registers_everything(tmp_path, monkeypatch):
    root, source = _two_segment_root(tmp_path, monkeypatch)
    assert main(["--source", str(source), "--root", str(root)]) == 0
    out = root / "data/v4/wp7_locked"
    provenance = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["final"] is True and set(provenance["segments"]) == {"stage31", "site"}
    assert len(list((out / "stage31/records").glob("*.json"))) == 8 and len(list((out / "site/records").glob("*.json"))) == 4
    manifest = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    on_disk = {p.relative_to(root).as_posix() for p in out.rglob("*") if p.is_file()}
    assert on_disk == set(manifest)  # every file is registered, nothing else is
    records = {k: v for k, v in manifest.items() if k.startswith("data/v4/wp7_locked/stage31/records/")}
    assert {v["ref"] for v in records.values()} == {MINI.later_head}
    one = next(iter(records.values()))
    run_info = manifest["data/v4/wp7_locked/stage31/run_info.json"]  # segment-level files carry the provenance
    assert set(run_info["execution_note_sha256"]) == {"EXECUTION-NOTE-C.md", "EXECUTION-NOTE-C-2.md", "EXECUTION-NOTE-C-3.md"}
    assert (run_info["code_head_cells_ran_on"], run_info["code_head_run_info"]) == (MINI.later_head, MINI.run_info_head)
    assert run_info["code_branch_cells_ran_on"] == MINI.later_branch
    assert "execution_note_sha256" not in one
    assert one["original_path"].startswith(str(source)) and one["original_path"].endswith("/record.json")
    first = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert main(["--source", str(source), "--root", str(root)]) == 0  # deterministic
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == first


def test_the_branch_the_cells_ran_on_is_the_notes_not_run_infos(tmp_path):
    source = _source(tmp_path)
    info = _collect(source).info
    assert info["branch_cells_ran_on"] == "branch-after-c2-stage31" and info["branch_run_info"] == "run-info-branch-stage31"
    assert info["code_head_cells_ran_on"] == MINI.later_head and info["code_head_run_info"] == MINI.run_info_head
    # the note must put that head on that branch
    note = source / "EXECUTION-NOTE-C-2.md"
    note.write_text(note.read_text(encoding="utf-8").replace("branch-after-c2-stage31", "another-branch"), encoding="utf-8")
    with pytest.raises(ExportError, match="on branch branch-after-c2-stage31"):
        _collect(source)


def test_final_needs_both_segments_complete_in_one_go(tmp_path, monkeypatch):
    root, source = _two_segment_root(tmp_path, monkeypatch, finished_site=False)
    assert main(["--source", str(source), "--root", str(root), "--segment", "stage31"]) == 0
    out = root / "data/v4/wp7_locked/provenance.json"
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False
    assert main(["--source", str(source), "--root", str(root), "--segment", "site"]) == 1  # unfinished
    assert main(["--source", str(source), "--root", str(root), "--segment", "both"]) == 1
    assert main(["--source", str(source), "--root", str(root), "--segment", "site", "--allow-partial"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False  # a partial segment never makes it final
    (source / "DONE").write_text("x\n", encoding="utf-8")
    # two complete exports of one segment each never make it final: only one `--segment both` run does
    assert main(["--source", str(source), "--root", str(root), "--segment", "site"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False
    assert main(["--source", str(source), "--root", str(root), "--segment", "stage31"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False
    assert main(["--source", str(source), "--root", str(root), "--segment", "both"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is True
    assert main(["--source", str(source), "--root", str(root), "--segment", "site"]) == 0  # one segment again
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False


def test_main_writes_nothing_when_a_check_fails(tmp_path, monkeypatch, capsys):
    root, source = _two_segment_root(tmp_path, monkeypatch)
    _edit(source / "site/run_info.json", lambda d: d.update(physics_lock=False))
    assert main(["--source", str(source), "--root", str(root)]) == 1
    assert "site: run_info.json: physics_lock" in capsys.readouterr().err
    assert not (root / "data/v4").exists() and not (root / "data/MANIFEST.json").exists()


def test_v1_cells_must_be_the_registered_grid(tmp_path):
    root = tmp_path / "root"
    records = _original(MINI)[:-1]
    write_v1(root, "stage31", records)
    with pytest.raises(ExportError, match="registered 8-cell grid"):
        v1_cells(root, MINI)
    write_v1(root, "stage31", _original(MINI))
    assert len(v1_cells(root, MINI)) == 8


def test_the_registered_specs_agree_with_the_pinned_v1_data():
    site_info = json.loads((REPO / "data/site/run_info.json").read_text(encoding="utf-8"))
    site = SPECS["site"]
    assert (site.order_sha256, site.task_set_sha256, site.model_lock_sha256, site.runtime_lock_sha256) == (
        site_info["order_sha256"], site_info["task_set_sha256"], site_info["model_lock_sha256"],
        site_info["runtime_lock_sha256"])
    gate = json.loads((REPO / "data/stage31/gate_record.json").read_text(encoding="utf-8"))
    assert SPECS["stage31"].order_sha256 == gate["matrix_order_sha256"]
    assert (SPECS["stage31"].cells, SPECS["site"].cells) == (81, 27)
    assert SPECS["site"].runtime_lock_sha256 == "a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d"
    for name, spec in SPECS.items():
        assert len(v1_cells(REPO, spec)) == spec.cells, name


# ---------- the real cold store: pipeline facts only (no result of the rerun is read, printed or asserted) ----------

COLD = Path("/mnt/cold/scenelab-isarc27/v4/wp7-locked")


def _cell_set(directory):
    return {tuple(json.loads(p.read_text(encoding="utf-8"))[k] for k in ("task_id", "seed"))
            for p in directory.glob("*.json")}


@pytest.mark.skipif(not (COLD / "DONE").is_file(), reason="the cold store is not mounted, or v4-1 is not finished")
def test_the_real_cold_store_exports_through_the_whole_pipeline(tmp_path):
    root = tmp_path / "root"
    for name in ("stage31", "site"):
        shutil.copytree(REPO / "data" / name, root / "data" / name, ignore=shutil.ignore_patterns("*.csv"))
    # both segments are finished: every check passes, without --allow-partial
    assert main(["--source", str(COLD), "--root", str(root), "--segment", "both"]) == 0
    out = root / "data/v4/wp7_locked"
    provenance = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["final"] is True
    notes = {p.name for p in COLD.glob("EXECUTION-NOTE-C*.md")}  # whichever addenda Lane C has written so far
    assert set(provenance["execution_notes"]) == notes >= {"EXECUTION-NOTE-C.md", "EXECUTION-NOTE-C-2.md", "EXECUTION-NOTE-C-3.md"}
    for name, n in (("stage31", 81), ("site", 27)):
        spec = SPECS[name]
        attempts = [json.loads(line) for line in (out / name / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[1:]]
        records = sorted(p.stem for p in (out / name / "records").glob("*.json"))
        assert len(records) == len(attempts) == n  # record count; the digests were checked on export
        assert sorted(Path(a["run_record"]).parent.name for a in attempts) == records
        assert _cell_set(out / name / "records") == set(v1_cells(root, spec))  # the cell set is v1's
        info = provenance["segments"][name]
        assert info["partial"] is False and info["cells"] == n and info["runtime_lock_sha256"] == spec.runtime_lock_sha256
    # the analysis runs end to end on the export; what it computes is not looked at here
    assert wp7_locked_summary(root / "data")["status"] == "final"
