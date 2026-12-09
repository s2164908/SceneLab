"""analysis.export_wp17_s2_eval_v4 (A37): Lane D's eval_v4 v1.3 scoring of the WP17 s2 runs, whitelisted and joined
(6 + 13 + 2 = 21); every stop of the brief on a copied store (exact files, no tree copy) or on the join directly."""

import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

import analysis.export_wp17_s2_eval_v4 as ev
from analysis import export_wp6 as wp6
from analysis.export_wp17_eval_v4 import ExportError

REPO = Path(__file__).resolve().parent.parent
COLD = ev.SCORED_DEFAULT / ev.SUMS_NAME
needs_cold = pytest.mark.skipif(not COLD.is_file(), reason="needs /mnt/cold")
OUT = REPO / ev.OUT_DIR / ev.OUT_NAME


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_repo(repo, *args, **kwargs):
    """git object commands against this repository (a copied root is not a repository)."""
    return wp6._git(REPO, *args, **kwargs)


@pytest.fixture(autouse=True)
def _restore():
    saved = {name: copy.deepcopy(getattr(ev, name)) for name in ("PINS", "EVAL_V4", "EXPECTED_RESULT", "UNIT_SPLIT")}
    yield
    for name, value in saved.items():
        target = getattr(ev, name)
        target.clear()
        target.update(value)


# ---------- no /mnt/cold needed ----------


def test_tree_source_sha256_is_eval_v4_s_rule():
    from eval_v4.source import source_sha256

    assert ev.tree_source_sha256(REPO, "HEAD", "eval_v4") == source_sha256()
    assert ev.tree_source_sha256(REPO, ev.EVAL_V4["tag"], "eval_v4") == ev.EVAL_V4["source_sha256"]


def test_version_off_stops():
    ev.check_version(REPO)
    ev.EVAL_V4["tag_object"] = "0" * 40
    with pytest.raises(ExportError, match="is not tag object"):
        ev.check_version(REPO)
    ev.EVAL_V4["tag_object"] = "981c4d9cf7b7dc43f969314b5798076502c14a96"
    ev.EVAL_V4["source_sha256"] = "0" * 64
    with pytest.raises(ExportError, match="does not have the pinned source sha256"):
        ev.check_version(REPO)


def test_sheets_are_the_frozen_v1_3_ones():
    assert ev.check_sheets(REPO) == ev.SHEETS
    assert list(ev.TASK_IDS) == [f"i27-s2-w{k}" for k in range(4, 11)] == list(ev.SHEETS)


def test_the_committed_import_is_whitelisted_and_adds_up():
    doc = json.loads(OUT.read_text(encoding="utf-8"))
    assert doc["schema"] == ev.SCHEMA and doc["eval_v4"] == ev.EVAL_V4
    assert doc["join"]["split"] == ev.JOIN_SPLIT and sum(doc["join"]["split"].values()) == 21
    assert {u: tuple(v[k] for k in ("with_result", "no_evidence_launch", "model_refusal_no_execution"))
            for u, v in doc["join"]["per_unit"].items()} == ev.UNIT_SPLIT
    assert doc["join"]["model_refusal_no_execution"] == ["s2/W8/11", "s2/W9/33"]
    assert doc["counts"] == {"site": {"adjudication": {"confirmed": 6}, "overall": {"n/a": 6}, "results": 6,
                                      "scene": {"infeasible_for_robot": 6}}}
    assert [u["reason"] for u in doc["unscored"]] == ["no_executions", "no_executions"]
    keys = {k for r in doc["runs"] for k in r}
    assert not keys & {"reason", "detail", "evidence_dir", "checks", "events", "metrics", "value", "threshold"}
    assert all(r["constraint_sheet_sha256"] == ev.SHEETS[r["task_id"]] for r in doc["runs"])
    files = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    assert files[f"{ev.OUT_DIR}/{ev.OUT_NAME}"]["sha256"] == _sha(OUT.read_bytes())


def _rows():
    return [r for r in json.loads((REPO / ev.OUT_DIR / "rows.json").read_text())["rows"] if r["counted"]]


def _results():
    doc = json.loads(OUT.read_text(encoding="utf-8"))
    return {(r["run_id"], r["role"], r["exec_index"]): r for r in doc["runs"]}, doc["unscored"]


def test_join_on_the_committed_data():
    results, unscored = _results()
    assert ev.join(_rows(), results, unscored)["split"] == ev.JOIN_SPLIT


def _result_for(cell: str) -> dict:
    results, _ = _results()
    row = next(r for r in _rows() if r["cell"] == cell)
    template = next(iter(results.values()))
    return {**template, "run_id": row["run_id"], "task_id": row["task_id"], "file": f"site/runs/{row['run_id']}"}


@pytest.mark.parametrize(("cell", "message"), [
    ("s2/W5/11", "a cell without evidence"),  # a no-evidence row scored
    ("s2/W8/11", "a MODEL_REFUSAL run"),  # a refusal scored
])
def test_a_result_for_a_row_without_evidence_or_a_refusal_stops(cell, message):
    results, unscored = _results()
    extra = _result_for(cell)
    results[(extra["run_id"], "gen0", 0)] = extra
    with pytest.raises(ExportError, match=message):
        ev.join(_rows(), results, unscored)


def test_a_result_off_the_evidence_set_stops():
    results, unscored = _results()
    rows = _rows()
    off = next(r for r in rows if r["cell"] == "s2/W4/22")
    off["infeasible_for_robot"] = False  # its result is no longer an evidence run's
    with pytest.raises(ExportError, match="not in the evidence set"):
        ev.join(rows, results, unscored)
    stranger = {**_result_for("s2/W4/22"), "run_id": "s31-" + "0" * 20}
    results[(stranger["run_id"], "gen0", 0)] = stranger
    with pytest.raises(ExportError, match="not a counted WP17 s2 run"):
        ev.join(_rows(), results, unscored)


def test_a_missing_result_or_unscored_record_stops():
    results, unscored = _results()
    first = sorted(results)[0]
    with pytest.raises(ExportError, match="no eval_v4 result for its selected execution"):
        ev.join(_rows(), {k: v for k, v in results.items() if k != first}, unscored)
    with pytest.raises(ExportError, match="unscored records are not the MODEL_REFUSAL runs"):
        ev.join(_rows(), results, unscored[:1])


def test_the_per_unit_split_is_checked():
    results, unscored = _results()
    ev.UNIT_SPLIT["s2/W4"] = (3, 0, 0)
    with pytest.raises(ExportError, match="per-unit split"):
        ev.join(_rows(), results, unscored)


def test_a_result_off_the_expected_verdicts_stops():
    results, _ = _results()
    manifest_counts = {"adjudication": {"confirmed": 6}, "overall": {"n/a": 6}, "scene": {"infeasible_for_robot": 6}}
    ev.check_results(results, _rows(), {"counts": manifest_counts})
    with pytest.raises(ExportError, match="counts"):
        ev.check_results(results, _rows(), {"counts": {**manifest_counts, "overall": {"fail": 6}}})
    first = sorted(results)[0]
    bad = {**results, first: {**results[first], "execution_outcome_code": "DROPPED"}}
    with pytest.raises(ExportError, match="not the expected verdicts"):
        ev.check_results(bad, _rows(), {"counts": manifest_counts})
    bad = {**results, first: {**results[first], "v3_run_outcome": "PLACED"}}
    with pytest.raises(ExportError, match="not the expected verdicts"):
        ev.check_results(bad, _rows(), {"counts": manifest_counts})


def test_wp6_defaults_of_the_shared_helpers_are_unchanged():
    from analysis import export_wp6_eval_v4 as ev6

    line = f"{'a' * 64}  site/runs/s31-{'b' * 20}__gen0__0.json"
    assert ev6.parse_sums(line.encode()) == {"stage31": {}, "site": {f"s31-{'b' * 20}__gen0__0.json":
                                                                      ("a" * 64, f"s31-{'b' * 20}", "gen0", 0)}}
    assert ev6.parse_sums(line.encode(), experiments=("site",)) == {"site": {f"s31-{'b' * 20}__gen0__0.json":
                                                                              ("a" * 64, f"s31-{'b' * 20}", "gen0", 0)}}
    with pytest.raises(ExportError):
        ev6.parse_sums(line.replace("site/", "stage31/").encode(), experiments=("site",))


# ---------- on the real store (/mnt/cold) ----------


def _copy_store(tmp_path):
    """The pinned / listed files only (exact paths, no tree copy) under scored/, adapted/ and a root."""
    scored, adapted, root = tmp_path / "scored", tmp_path / "adapted", tmp_path / "root"
    sums = ev.parse_sums((ev.SCORED_DEFAULT / ev.SUMS_NAME).read_bytes(), experiments=ev.EXPERIMENTS)["site"]
    names = [*ev.PINS, *(f"site/{n}" for n in ev.CSV_PINS), ev.SUMMARY[0], *(f"site/runs/{n}" for n in sums)]
    for name in names:
        (scored / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ev.SCORED_DEFAULT / name, scored / name)
    adapted.mkdir()
    for name in (ev.ADAPTED_PIN[0], ev.RUN_INDEX_PIN[0]):
        shutil.copy(ev.ADAPTED_DEFAULT / name, adapted / name)
    for rel in ("data/MANIFEST.json", f"{ev.OUT_DIR}/rows.json", f"{ev.OUT_DIR}/header.json", ev.CHECK_IDS_FILE,
                *(f"{ev.SHEETS_DIR}/{t}.json" for t in ev.SHEETS)):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, root / rel)
    return scored, adapted, root


def _build(scored, adapted, root):
    return ev.build(scored, adapted, root, git=_git_repo)


@needs_cold
def test_real_import_reproduces_the_committed_file():
    assert ev.build(ev.SCORED_DEFAULT, ev.ADAPTED_DEFAULT, REPO) == OUT.read_bytes()


@needs_cold
def test_copied_store_builds_identically(tmp_path):
    assert _build(*_copy_store(tmp_path)) == OUT.read_bytes()


@needs_cold
def test_a_pin_off_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (scored / "rc.log").write_bytes((scored / "rc.log").read_bytes() + b"x\n")
    with pytest.raises(ExportError, match="sha256 is not the pinned / listed"):
        _build(scored, adapted, root)


@needs_cold
def test_a_changed_result_file_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    target = next((scored / "site/runs").iterdir())
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ExportError, match="sha256 is not the pinned / listed"):
        _build(scored, adapted, root)


@needs_cold
def test_an_extra_file_under_runs_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (scored / "site/runs/extra.json").write_text("{}")
    with pytest.raises(ExportError, match="not the listed ones"):
        _build(scored, adapted, root)


@needs_cold
def test_a_sheet_sha_off_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (root / ev.SHEETS_DIR / "i27-s2-w7.json").write_text("{}")
    with pytest.raises(ExportError, match="is not the pinned v1.3 sheet"):
        _build(scored, adapted, root)


@needs_cold
def test_a_result_scored_against_another_sheet_stops(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)
    sheets = dict(ev.SHEETS)
    sheets["i27-s2-w7"] = ev.SHEETS["i27-s2-w6"]
    monkeypatch.setattr(ev, "check_sheets", lambda root, git: sheets)
    with pytest.raises(ExportError, match="constraint sheet is not the repo's v1.3 sheet of i27-s2-w7"):
        _build(scored, adapted, root)


def _real_run() -> tuple[str, dict]:
    sums = ev.parse_sums((ev.SCORED_DEFAULT / ev.SUMS_NAME).read_bytes(), experiments=ev.EXPERIMENTS)["site"]
    name = sorted(sums)[0]
    return name, json.loads((ev.SCORED_DEFAULT / "site/runs" / name).read_bytes())


@needs_cold
def test_a_result_of_another_version_stops():
    from analysis.export_wp6_eval_v4 import extract, load_check_ids

    name, doc = _real_run()
    ids = load_check_ids(REPO)
    assert extract(doc, name, ids, "site", eval_v4=ev.EVAL_V4, task_ids=ev.TASK_IDS)["scene_status"] == \
        "infeasible_for_robot"
    with pytest.raises(ExportError, match="eval_v4 version"):
        extract({**doc, "eval_v4_version": "1.2.0"}, name, ids, "site", eval_v4=ev.EVAL_V4, task_ids=ev.TASK_IDS)


@needs_cold
def test_an_unregistered_check_id_stops():
    from analysis.export_wp6_eval_v4 import extract, load_check_ids

    name, doc = _real_run()
    bad = copy.deepcopy(doc)
    bad["failed_checks"][0]["check_id"] = "W2-NOT-REGISTERED"
    with pytest.raises(ExportError, match="not registered for its layer"):
        extract(bad, name, load_check_ids(REPO), "site", eval_v4=ev.EVAL_V4, task_ids=ev.TASK_IDS)


@needs_cold
def test_the_unregistered_list_of_the_run_manifest_must_be_empty(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)
    path = scored / "site/run_manifest.json"
    doc = json.loads(path.read_text())
    doc["unregistered_check_ids"] = ["W2-NOT-REGISTERED"]
    path.write_text(json.dumps(doc))
    monkeypatch.setitem(ev.PINS, "site/run_manifest.json", _sha(path.read_bytes()))
    with pytest.raises(ExportError, match="unregistered_check_ids"):
        _build(scored, adapted, root)


@needs_cold
def test_the_converter_logs_are_checked(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)
    path = scored / "inputs.log"
    path.write_text(path.read_text().replace("dirty=0", "dirty=1"))
    monkeypatch.setitem(ev.PINS, "inputs.log", _sha(path.read_bytes()))
    with pytest.raises(ExportError, match="inputs.log"):
        _build(scored, adapted, root)


@needs_cold
def test_scoring_contract_must_be_read_first(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (adapted / ev.SCORING_CONTRACT).write_text("contract")
    with pytest.raises(ExportError, match="read it before importing"):
        _build(scored, adapted, root)


def _repin_adapted(monkeypatch, adapted, name, edit):
    path = adapted / name
    doc = json.loads(path.read_text())
    edit(doc)
    path.write_text(json.dumps(doc))
    attr = "ADAPTED_PIN" if name == ev.ADAPTED_PIN[0] else "RUN_INDEX_PIN"
    monkeypatch.setattr(ev, attr, (name, _sha(path.read_bytes())))


@needs_cold
def test_adapted_excluded_must_be_the_rows_without_evidence(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)
    _repin_adapted(monkeypatch, adapted, ev.ADAPTED_PIN[0], lambda d: d.update(excluded=d["excluded"][:12]))
    monkeypatch.setattr(ev, "check_d_logs", lambda scored, manifest: None)  # the logs name the original pin
    with pytest.raises(ExportError, match="excluded"):
        _build(scored, adapted, root)


@needs_cold
def test_adapted_export_pin_must_be_a35_s(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)

    def edit(doc):
        next(i for i in doc["inputs"] if i["role"] == "export")["sha256"] = "0" * 64

    _repin_adapted(monkeypatch, adapted, ev.ADAPTED_PIN[0], edit)
    monkeypatch.setattr(ev, "check_d_logs", lambda scored, manifest: None)
    with pytest.raises(ExportError, match="the export it read"):
        _build(scored, adapted, root)


@needs_cold
def test_run_index_must_be_the_manifest_s_entries(tmp_path, monkeypatch):
    scored, adapted, root = _copy_store(tmp_path)
    _repin_adapted(monkeypatch, adapted, ev.RUN_INDEX_PIN[0], lambda d: d.update(records=d["records"][:-1]))
    monkeypatch.setattr(ev, "check_d_logs", lambda scored, manifest: None)
    pin = ev.RUN_INDEX_PIN

    def edit(doc):
        doc["indices"][0]["sha256"] = pin[1]

    _repin_adapted(monkeypatch, adapted, ev.ADAPTED_PIN[0], edit)
    with pytest.raises(ExportError, match="records are not the MANIFEST's index entries"):
        _build(scored, adapted, root)


@needs_cold
def test_the_committed_import_of_a35_must_be_the_manifest_s(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    path = root / ev.OUT_DIR / "rows.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ExportError, match="rows.json: sha256 is not the MANIFEST's"):
        _build(scored, adapted, root)


@needs_cold
def test_a_no_evidence_row_with_a_result_stops_the_build(tmp_path):
    """s2/W4/22 read as a cell without an evidence launch: its gen0 result is then a no-evidence row scored."""
    from analysis.manifest import add_entry

    scored, adapted, root = _copy_store(tmp_path)
    path = root / ev.OUT_DIR / "rows.json"
    doc = json.loads(path.read_text())
    row = next(r for r in doc["rows"] if r["cell"] == "s2/W4/22")
    row["evidence_launch_dir"] = None
    path.write_text(json.dumps(doc))
    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="r", original_path="o")
    with pytest.raises(ExportError, match="a cell without evidence"):
        _build(scored, adapted, root)
