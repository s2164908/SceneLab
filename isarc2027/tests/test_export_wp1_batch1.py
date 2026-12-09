import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp1_batch1 as export_wp1_batch1
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp1_batch1 import BATCH_REF, COPIES, SOURCES, ExportError, check_consistency, main
from analysis.manifest import add_entry, sha256_file, verify_manifest

BATCH = "wp1-mutation/batch1"
# pin name -> file under the v4 directory
FILES = {
    "MUTANTS_RESULTS_SHA256": f"{BATCH}/raw-mutants/results.json",
    "PARENTS_RESULTS_SHA256": f"{BATCH}/raw-parents/results.json",
    "MUTANTS_MANIFEST_SHA256": f"{BATCH}/mutants/manifest.json",
    "PARENTS_ITEMS_SHA256": f"{BATCH}/parents/items.json",
    "OPERATORS_SHA256": "registration/wp1_operators.json",
    "CHECKS_V3_SHA256": "registration/wp1_operator_checks_v3.json",
    "EXECUTION_NOTE_SHA256": f"{BATCH}/EXECUTION-NOTE-C.md",
    "WP3_ANALYSIS_SHA256": "registration/WP3-analysis-v1.md",
    "WP1_OPERATORS_MD_SHA256": "registration/WP1-operators-v1.md",
}
DEVIATIONS = "registration/WP3-analysis-DEVIATIONS.md"
PINS = tuple(FILES)
HEAD = "a" * 40


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export_wp1_batch1, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export_wp1_batch1, name, value)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _docs():
    """Consistent documents: one defect operator (scene_only blocked, goal_and_scene executed) and one equivalent
    (executed), on one base; two parents' worth of launch rows are not needed by the exporter."""
    operators = {"operators": [
        {"operator_id": "op_w", "failure_class": "F2", "ground_truth": "wrong", "bases": ["b1"],
         "placements": ["scene_only", "goal_and_scene"]},
        {"operator_id": "op_eq", "failure_class": "none", "ground_truth": "equivalent", "bases": ["b1"],
         "placements": ["scene_only"]},
    ]}

    def row(op, placement, truth, cls, rejected):
        return {"mutant_id": f"{op}__b1__{placement}", "operator_id": op, "base_task_id": "b1",
                "placement": placement, "ground_truth": truth, "failure_class": cls,
                "candidate_id": f"cand-{op}-{placement}", "scene_sha256": "s" * 64, "goal_sha256": "g" * 64,
                "contract": {"rejected": rejected, "error": "E" if rejected else None}, "reason": None,
                "status": "generated"}

    rows = [row("op_w", "scene_only", "wrong", "F2", True), row("op_w", "goal_and_scene", "wrong", "F2", False),
            row("op_eq", "scene_only", "equivalent", "none", False)]
    provenance = {"git_head": HEAD, "dirty": False}
    items = [{k: r[k] for k in ("candidate_id", "scene_sha256", "goal_sha256")} | {"item_id": r["mutant_id"]}
             for r in rows if not r["contract"]["rejected"]]
    return {
        "operators": operators,
        "checks": {"operators_file": {"path": "p", "sha256": ""}, "rows": []},
        "manifest": {"rows": rows, "source": {**provenance, "operators_sha256": ""}},
        "mutants": {"items": items, "provenance": dict(provenance), "runtime_lock_sha256": "lock",
                    "rows": [{"item_id": i["item_id"], "seed": 11} for i in items]},
        "parents": {"items": [], "provenance": dict(provenance), "runtime_lock_sha256": "lock", "rows": []},
        "parents_items": {"items": []},
    }


def _dirs(tmp_path, edit=None, raw=None, deviations=b"deviations\n"):
    """v4/ whose files the exporter takes as the pinned ones (they agree with each other unless ``edit`` changes
    the documents, ``raw`` replaces a whole file's bytes); root/ with an empty data/."""
    v4, root = tmp_path / "v4", tmp_path / "root"
    docs = _docs()
    operators_bytes = json.dumps(docs["operators"], indent=1).encode()
    docs["checks"]["operators_file"]["sha256"] = _sha(operators_bytes)
    docs["manifest"]["source"]["operators_sha256"] = _sha(operators_bytes)
    if edit:
        edit(docs)
    files = {
        FILES["MUTANTS_RESULTS_SHA256"]: docs["mutants"], FILES["PARENTS_RESULTS_SHA256"]: docs["parents"],
        FILES["MUTANTS_MANIFEST_SHA256"]: docs["manifest"], FILES["PARENTS_ITEMS_SHA256"]: docs["parents_items"],
        FILES["CHECKS_V3_SHA256"]: docs["checks"],
    }
    raw = dict(raw or {})
    for name, doc in files.items():
        data = raw.pop(name, json.dumps(doc, indent=1).encode())
        (v4 / name).parent.mkdir(parents=True, exist_ok=True)
        (v4 / name).write_bytes(data)
    for name in (FILES["OPERATORS_SHA256"],):
        (v4 / name).parent.mkdir(parents=True, exist_ok=True)
        (v4 / name).write_bytes(raw.pop(name, json.dumps(docs["operators"], indent=1).encode()))
    for name in (FILES["EXECUTION_NOTE_SHA256"], FILES["WP3_ANALYSIS_SHA256"], FILES["WP1_OPERATORS_MD_SHA256"]):
        (v4 / name).parent.mkdir(parents=True, exist_ok=True)
        (v4 / name).write_bytes(raw.pop(name, f"{name}\n".encode()))
    (v4 / DEVIATIONS).write_bytes(deviations)
    assert not raw
    root.mkdir()
    for pin, name in FILES.items():
        setattr(export_wp1_batch1, pin, sha256_file(v4 / name))
    return v4, root


def _run(root, v4):
    return main(["--root", str(root), "--v4-dir", str(v4)])


def test_exports_byte_copies_with_provenance(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert sorted(entries) == sorted(c.destination for c in COPIES) and len(COPIES) == 6
    for copy in COPIES:
        assert (root / copy.destination).read_bytes() == (v4 / copy.source).read_bytes()
        entry = entries[copy.destination]
        assert entry["repo"] == REPO_SLUG and entry["ref"] == BATCH_REF
        assert entry["original_path"] == str(v4 / copy.source)
        assert entry["sha256"] == sha256_file(v4 / copy.source)
        assert entry["execution_note_sha256"] == sha256_file(v4 / FILES["EXECUTION_NOTE_SHA256"])
        assert entry["wp3_analysis_sha256"] == sha256_file(v4 / FILES["WP3_ANALYSIS_SHA256"])
        assert entry["wp1_operators_md_sha256"] == sha256_file(v4 / FILES["WP1_OPERATORS_MD_SHA256"])
        assert entry["wp3_deviations_sha256"] == sha256_file(v4 / DEVIATIONS)
        assert entry["git_head"] == HEAD
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


def test_the_deviations_file_is_recorded_not_pinned(tmp_path):
    """It is append-only: whatever its sha256 is at export time is stored, and exporting again after an append
    updates the stored sha256 of every entry."""
    v4, root = _dirs(tmp_path, deviations=b"D1\n")
    assert _run(root, v4) == 0
    manifest = root / "data/MANIFEST.json"
    first = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    assert {e["wp3_deviations_sha256"] for e in first.values()} == {_sha(b"D1\n")}
    (v4 / DEVIATIONS).write_bytes(b"D1\nD4\n")
    assert _run(root, v4) == 0
    second = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    assert {e["wp3_deviations_sha256"] for e in second.values()} == {_sha(b"D1\nD4\n")}
    assert {k: v["sha256"] for k, v in first.items()} == {k: v["sha256"] for k, v in second.items()}


def test_second_run_changes_nothing(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    first = {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    assert _run(root, v4) == 0
    assert {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()} == first


def test_keeps_the_other_manifest_entries(tmp_path):
    v4, root = _dirs(tmp_path)
    (root / "data").mkdir()
    (root / "data/other.txt").write_text("x\n", encoding="utf-8")
    add_entry(root / "data/MANIFEST.json", root / "data/other.txt", repo="r", ref="f", original_path="/o")
    assert _run(root, v4) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert "data/other.txt" in entries and len(entries) == 7


@pytest.mark.parametrize("name", list(FILES.values()))
def test_refuses_a_changed_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).write_bytes((v4 / name).read_bytes() + b"changed\n")
    assert _run(root, v4) == 1
    assert "sha256 is not the pinned" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize("name", [FILES["PARENTS_RESULTS_SHA256"], FILES["EXECUTION_NOTE_SHA256"], DEVIATIONS])
def test_refuses_a_missing_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).unlink()
    assert _run(root, v4) == 1
    assert "cannot read" in capsys.readouterr().err
    assert not (root / "data").exists()


def _edit(function):
    return {"edit": function}


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda d: d["mutants"]["provenance"].update(git_head="b" * 40), "mutants_results.json: provenance.git_head"),
        (lambda d: d["parents"]["provenance"].update(git_head="b" * 40), "parents_results.json: provenance.git_head"),
        (lambda d: d["manifest"]["source"].update(dirty=True), "mutants_manifest.json: source.dirty is True"),
        (lambda d: d["mutants"]["provenance"].update(dirty=True), "mutants_results.json: provenance.dirty is True"),
        (lambda d: d["parents"].update(runtime_lock_sha256="other"), "parents_results.json: runtime_lock_sha256"),
        (lambda d: d["manifest"]["source"].update(operators_sha256="0" * 64), "source.operators_sha256 is '000"),
        (lambda d: d["checks"]["operators_file"].update(sha256="0" * 64), "operators_file.sha256 is '000"),
        (lambda d: d["manifest"]["rows"].pop(), "differ from those of wp1_operators.json"),
        (lambda d: d["manifest"]["rows"][0].update(ground_truth="equivalent"), "differ from those of wp1_operators"),
        (lambda d: d["manifest"]["rows"][0].update(failure_class="F1"), "differ from those of wp1_operators"),
        (lambda d: d["manifest"]["rows"].append(dict(d["manifest"]["rows"][0])), "a mutant_id is listed twice"),
        (lambda d: d["mutants"]["items"].append({**d["mutants"]["items"][0], "item_id": "ghost"}),
         "executed item 'ghost' is not a manifest row"),
        (lambda d: d["mutants"]["items"].append({**d["mutants"]["items"][0], "item_id": "op_w__b1__scene_only"}),
         "executed item 'op_w__b1__scene_only' was rejected by the contract pre-check"),
        (lambda d: d["mutants"]["items"][0].update(scene_sha256="x"), "item 'op_w__b1__goal_and_scene' scene_sha256"),
        (lambda d: d["mutants"]["items"][1].update(candidate_id="other"), "item 'op_eq__b1__scene_only' candidate_id"),
        (lambda d: d["mutants"]["items"].pop(), "'op_eq__b1__scene_only' was not executed, not rejected"),
        (lambda d: d["mutants"]["rows"].append({"item_id": "ghost", "seed": 11}), "launch rows of unknown items"),
        (lambda d: d["manifest"].pop("source"), "mutants_manifest.json: no 'source'"),
        (lambda d: d["mutants"].pop("provenance"), "mutants_results.json: no 'provenance.git_head'"),
    ],
)
def test_refuses_files_that_disagree(tmp_path, capsys, edit, message):
    v4, root = _dirs(tmp_path, edit=edit)
    assert _run(root, v4) == 1
    assert message in capsys.readouterr().err
    assert not (root / "data").exists()


def test_a_row_that_was_not_executed_is_fine_with_a_skip_reason(tmp_path):
    def skipped(docs):
        docs["mutants"]["items"].pop()
        docs["mutants"]["rows"].pop()
        docs["manifest"]["rows"][-1]["reason"] = "skipped: not generated"

    v4, root = _dirs(tmp_path, edit=skipped)
    assert _run(root, v4) == 0


@pytest.mark.parametrize("name", [FILES["MUTANTS_RESULTS_SHA256"], FILES["MUTANTS_MANIFEST_SHA256"]])
def test_refuses_a_file_that_is_not_json(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path, raw={name: b"not json"})
    assert _run(root, v4) == 1
    assert "not JSON" in capsys.readouterr().err
    assert not (root / "data").exists()


def test_refuses_a_file_that_is_not_an_object(tmp_path, capsys):
    v4, root = _dirs(tmp_path, raw={FILES["PARENTS_ITEMS_SHA256"]: b"[1]"})
    assert _run(root, v4) == 1
    assert "not an object" in capsys.readouterr().err


def test_check_consistency_takes_the_copies_by_source(tmp_path):
    v4, _ = _dirs(tmp_path)
    files = {c.source: (v4 / c.source).read_bytes() for c in COPIES}
    check_consistency(files)
    manifest = json.loads(files[SOURCES["mutants_manifest"]])
    manifest["source"]["git_head"] = "c" * 40
    files[SOURCES["mutants_manifest"]] = json.dumps(manifest).encode()
    with pytest.raises(ExportError, match="provenance.git_head"):
        check_consistency(files)


def test_the_pins_are_those_of_the_brief():
    assert export_wp1_batch1.MUTANTS_RESULTS_SHA256 == "39e77d32dae60d16748bba9e094b70b3715a51855de4d49cf2a662f214a27c77"
    assert export_wp1_batch1.PARENTS_RESULTS_SHA256 == "eec49a2cf05566f9ec7c1d1d91a1f1670717147d43fb2bdb873ddb5aa04d4368"
    assert export_wp1_batch1.MUTANTS_MANIFEST_SHA256 == "dc75c3f250a7d2ef8b181dbdfa31deb57765d5a3b16ecb130f950e1c493f978b"
    assert export_wp1_batch1.PARENTS_ITEMS_SHA256 == "e7a34ffc6f1b6ad4a7c1b0495e0c751cd04d728920eb434f57fbebb4f70673fa"
    assert export_wp1_batch1.OPERATORS_SHA256 == "ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2"
    assert export_wp1_batch1.CHECKS_V3_SHA256 == "960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55"
    assert export_wp1_batch1.EXECUTION_NOTE_SHA256 == "70ff59d61323dbddb1bb9a463e8fa35d3e49467d35090bd412130ed22e367082"
    assert export_wp1_batch1.WP3_ANALYSIS_SHA256 == "3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86"
    assert export_wp1_batch1.WP1_OPERATORS_MD_SHA256 == "751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5"


def test_the_destinations_and_sources():
    assert [c.destination for c in COPIES] == [
        f"data/v4/wp1_batch1/{n}.json" for n in (
            "mutants_results", "parents_results", "mutants_manifest", "parents_items", "wp1_operators",
            "wp1_operator_checks_v3")
    ]
    assert [c.source for c in COPIES] == [
        f"{BATCH}/raw-mutants/results.json", f"{BATCH}/raw-parents/results.json", f"{BATCH}/mutants/manifest.json",
        f"{BATCH}/parents/items.json", "registration/wp1_operators.json", "registration/wp1_operator_checks_v3.json",
    ]
    assert len(export_wp1_batch1.CHECKED) == 3 and "Four more files are not copied" in export_wp1_batch1.__doc__


def test_the_repo_copies_are_the_pinned_files():
    repo = Path(__file__).resolve().parent.parent
    for copy in COPIES:
        assert sha256_file(repo / copy.destination) == getattr(export_wp1_batch1, copy.pin)


def test_the_real_copies_pass_the_consistency_checks():
    repo = Path(__file__).resolve().parent.parent
    check_consistency({c.source: (repo / c.destination).read_bytes() for c in COPIES})
