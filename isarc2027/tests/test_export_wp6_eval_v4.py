"""analysis.export_wp6_eval_v4 (A30): Lane D's eval_v4 v1.2 scoring of WP6, whitelisted and joined (21 + 4 + 2 = 27)."""

import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

import analysis.export_wp6_eval_v4 as ev
from analysis.export_wp17_eval_v4 import ExportError

REPO = Path(__file__).resolve().parent.parent
COLD = ev.SCORED_DEFAULT / ev.SUMS_NAME
needs_cold = pytest.mark.skipif(not COLD.is_file(), reason="needs /mnt/cold")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def _restore():
    saved = copy.deepcopy(ev.PINS)
    yield
    ev.PINS.clear()
    ev.PINS.update(saved)


def test_sums_lines_are_strict():
    good = f"{'a' * 64}  stage31/runs/s31-{'b' * 20}__gen0__0.json\n".encode()
    assert ev.parse_sums(good)["stage31"] == {f"s31-{'b' * 20}__gen0__0.json": ("a" * 64, f"s31-{'b' * 20}", "gen0", 0)}
    for bad in (f"{'a' * 64}  other/runs/s31-{'b' * 20}__gen0__0.json", f"{'a' * 64}  site/runs/s31-{'b' * 20}__replay__0.json",
                f"{'a' * 64} site/runs/s31-{'b' * 20}__gen0__0.json"):
        with pytest.raises(ExportError):
            ev.parse_sums(bad.encode())


def test_extract_refuses_an_unknown_value():
    doc = {"schema": ev.RUN_SCHEMA, "eval_v4_version": "1.2.0", "eval_v4_source_sha256": ev.EVAL_V4["source_sha256"],
           "experiment": "site", "overall": "maybe"}
    with pytest.raises(ExportError):
        ev.extract(doc, "x.json", {}, "site")


def _copy_store(tmp_path):
    scored, adapted, root = tmp_path / "scored", tmp_path / "adapted", tmp_path / "root"
    shutil.copytree(ev.SCORED_DEFAULT, scored)
    adapted.mkdir()
    shutil.copy(ev.ADAPTED_DEFAULT / ev.ADAPTED_PIN[0], adapted / ev.ADAPTED_PIN[0])
    for rel in ("data/v4/wp6/rows.json", "data/v4/wp6/header.json", ev.CHECK_IDS_FILE):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, root / rel)
    shutil.copytree(REPO / ev.SHEETS_DIR, root / ev.SHEETS_DIR)
    return scored, adapted, root


@needs_cold
def test_real_import_reproduces_the_committed_file_and_the_join_adds_up():
    data = ev.build(ev.SCORED_DEFAULT, ev.ADAPTED_DEFAULT, REPO)
    assert (REPO / "data/v4/wp6" / ev.OUT_NAME).read_bytes() == data
    doc = json.loads(data)
    assert doc["join"]["split"] == {"with_result": 21, "no_evidence_launch": 4, "model_refusal_no_execution": 2}
    assert sum(doc["join"]["split"].values()) == 27
    assert doc["join"]["no_evidence_launch"] == ["s2/W1/11", "s2/W1/22", "s2/W1/33", "s2/W3/11"]
    assert doc["join"]["model_refusal_no_execution"] == ["s2/W3/22", "s2/W3/33"]
    assert doc["counts"] == {"site": {"overall": {"n/a": 3}, "results": 3},
                             "stage31": {"overall": {"fail": 18, "n/a": 6}, "results": 24}}
    assert doc["adapted"]["counts"] == ev.FACTS["adapted_counts"]
    assert doc["eval_v4"]["tag_object"] == "136503f53295547d96eaf15e9e5fe1b1fd16f2a6"
    # the whitelist: no free text, no evidence path
    keys = {k for r in doc["runs"] for k in r}
    assert not keys & {"reason", "detail", "evidence_dir", "checks", "events"}


@needs_cold
def test_copied_store_builds_identically(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    assert ev.build(scored, adapted, root) == (REPO / "data/v4/wp6" / ev.OUT_NAME).read_bytes()


@needs_cold
def test_join_that_does_not_add_up_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    path = root / "data/v4/wp6/rows.json"
    doc = json.loads(path.read_text())
    row = next(r for r in doc["rows"] if r["cell"] == "c06/C/11")
    row["selected_execution"] = None  # one fewer row with a result: 20 + 4 + 2 != 27
    path.write_text(json.dumps(doc))
    with pytest.raises(ExportError, match="join"):
        ev.build(scored, adapted, root)


@needs_cold
def test_selected_execution_without_a_result_file_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    path = root / "data/v4/wp6/rows.json"
    doc = json.loads(path.read_text())
    next(r for r in doc["rows"] if r["cell"] == "c06/C/22")["selected_execution"] = {"role": "final", "exec_index": 1}
    path.write_text(json.dumps(doc))
    with pytest.raises(ExportError, match="no eval_v4 result for its selected execution"):
        ev.build(scored, adapted, root)


@needs_cold
def test_a_changed_result_file_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    target = next((scored / "site/runs").iterdir())
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ExportError, match="sha256 is not the pinned / listed"):
        ev.build(scored, adapted, root)


@needs_cold
def test_a_file_not_listed_stops(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (scored / "site/runs/extra.json").write_text("{}")
    with pytest.raises(ExportError, match="not the listed ones"):
        ev.build(scored, adapted, root)


@needs_cold
def test_scoring_contract_must_be_read_first(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (adapted / ev.SCORING_CONTRACT).write_text("contract")
    with pytest.raises(ExportError, match="read it before importing"):
        ev.build(scored, adapted, root)


@needs_cold
def test_constraint_sheet_must_be_the_repo_s(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    (root / ev.SHEETS_DIR / "o2-c6.json").write_text("{}")
    with pytest.raises(ExportError, match="constraint sheet"):
        ev.build(scored, adapted, root)


@needs_cold
def test_csv_must_agree_with_the_json(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    csv_path = scored / "site" / ev.RUNS_CSV
    text = csv_path.read_text().replace("infeasible_for_robot", "ok", 1)
    csv_path.write_text(text)
    manifest_path = scored / "site/run_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["csv"][ev.RUNS_CSV] = _sha(text.encode())
    manifest_path.write_text(json.dumps(manifest))
    ev.PINS["site/run_manifest.json"] = _sha(manifest_path.read_bytes())
    with pytest.raises(ExportError, match="differs from its run JSON|no run JSON"):
        ev.build(scored, adapted, root)


@needs_cold
def test_adapted_excluded_must_be_r276_s(tmp_path):
    scored, adapted, root = _copy_store(tmp_path)
    path = adapted / ev.ADAPTED_PIN[0]
    doc = json.loads(path.read_text())
    doc["excluded"] = doc["excluded"][:3]
    path.write_text(json.dumps(doc))
    pin = ev.ADAPTED_PIN
    try:
        ev.ADAPTED_PIN = (pin[0], _sha(path.read_bytes()))
        with pytest.raises(ExportError, match="excluded"):
            ev.build(scored, adapted, root)
    finally:
        ev.ADAPTED_PIN = pin
