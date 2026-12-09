import hashlib
import json
import shutil
from pathlib import Path

import pytest

from analysis.export_site_runs import SITE_RUN_REF, ExportError, collect, main

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "data/site"
DESIGN = json.loads((SITE / "design.json").read_text(encoding="utf-8"))
SEEDS = json.loads((SITE / "matrix.json").read_text(encoding="utf-8"))["constants"]["STAGE31_SEEDS"]


def _source(tmp_path: Path) -> Path:
    """The cold-store layout rebuilt from the committed export (the readout's paths stay as recorded)."""
    src = tmp_path / "src"
    (src / "raw/runs").mkdir(parents=True)
    for name in ("readout.json", "fidelity.json", "run_info.json"):
        shutil.copy(SITE / name, src / name)
    shutil.copy(SITE / "ledger.jsonl", src / "raw/ledger.jsonl")
    for record in (SITE / "records").glob("*.json"):
        (src / "raw/runs" / record.stem).mkdir()
        shutil.copy(record, src / "raw/runs" / record.stem / "record.json")
    return src


def _edit_json(path: Path, edit) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _first_run(src: Path) -> tuple[dict, Path]:
    cell = json.loads((src / "readout.json").read_text(encoding="utf-8"))["cells"][0]
    return cell, src / "raw/runs" / Path(cell["record"]).parent.name / "record.json"


def test_export_reproduces_the_committed_files(tmp_path):
    src = _source(tmp_path)
    root = tmp_path / "root"
    (root / "data/site").mkdir(parents=True)
    shutil.copy(SITE / "design.json", root / "data/site/design.json")
    shutil.copy(SITE / "matrix.json", root / "data/site/matrix.json")
    assert main(["--source", str(src), "--root", str(root)]) == 0
    out = root / "data/site"
    written = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.json*"))
    assert len(written) == 2 + 4 + 27  # design, matrix + readout, fidelity, run_info, ledger + records
    for rel in written:
        assert (root / "data/site" / rel).read_bytes() == (SITE / rel).read_bytes(), rel
    manifest = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    committed = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for key, entry in manifest.items():
        assert entry["ref"] == SITE_RUN_REF and entry["sha256"] == committed[key]["sha256"]
        if "/records/" in key:
            assert entry["original_path"] == committed[key]["original_path"]
            assert entry["original_path"].endswith(f"/runs/{Path(key).stem}/record.json")


def test_real_export_is_registered():
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    run_files = {f"data/site/{n}" for n in ("readout.json", "fidelity.json", "run_info.json", "ledger.jsonl")}
    site = {k: v for k, v in files.items() if k in run_files or k.startswith("data/site/records/")}
    assert len(site) == 4 + 27
    assert {v["ref"] for v in site.values()} == {SITE_RUN_REF}
    assert files["data/site/readout.json"]["sha256"] == (
        "58e3a206f685381b063dfa75f6b39671ece78340813a80c3e9230d80ac9172c4"
    )


def test_record_run_id_must_match_its_directory(tmp_path):
    src = _source(tmp_path)
    cell, record = _first_run(src)
    _edit_json(record, lambda d: d.update(run_id="s31-elsewhere"))
    match = f"cell {cell['key']}: record run_id 's31-elsewhere' is not its directory"
    with pytest.raises(ExportError, match=match):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


@pytest.mark.parametrize("field, value", [("seed", 99), ("task_id", "i27-s5-w1"), ("task_kind", "W9")])
def test_record_must_match_its_cell(tmp_path, field, value):
    src = _source(tmp_path)
    cell, record = _first_run(src)
    _edit_json(record, lambda d: d.update({field: value}))
    with pytest.raises(ExportError, match=f"cell {cell['key']}: record .* {field}"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_task_id_must_map_to_the_cell_key(tmp_path):
    src = _source(tmp_path)
    cell, record = _first_run(src)
    other = next(t["task_id"] for t in DESIGN["tasks"] if t["task_id"] != cell["task_id"]
                 and t["capability"] == cell["capability"])

    def retask(doc):
        next(c for c in doc["cells"] if c["key"] == cell["key"])["task_id"] = other

    _edit_json(src / "readout.json", retask)
    _edit_json(record, lambda d: d.update(task_id=other))
    with pytest.raises(ExportError, match=f"cell {cell['key']}: record .* belongs to cell"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_stray_run_directory_raises(tmp_path):
    src = _source(tmp_path)
    (src / "raw/runs/s31-stray").mkdir()
    with pytest.raises(ExportError, match="not readout cells: s31-stray"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_record_outside_the_readout_source_raises(tmp_path):
    src = _source(tmp_path)
    cell, _ = _first_run(src)
    _edit_json(src / "readout.json", lambda d: d["cells"][0].update(record="/elsewhere/runs/x/record.json"))
    with pytest.raises(ExportError, match=f"cell {cell['key']}: record /elsewhere"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_code_commit_must_agree(tmp_path):
    src = _source(tmp_path)
    with pytest.raises(ExportError, match="code commits disagree"):
        collect(src, DESIGN, SEEDS, "0" * 40)
    _edit_json(src / "run_info.json", lambda d: d.update(git_head="1" * 40))
    with pytest.raises(ExportError, match="run_info git_head 1111"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_ledger_must_match_the_readout(tmp_path):
    src = _source(tmp_path)
    with open(src / "raw/ledger.jsonl", "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(ExportError, match="ledger_sha256"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def _rewrite_ledger(src: Path, edit) -> None:
    """Edit the ledger rows (row 0 is the header, row 1 the first attempt); re-pin the readout's sha256."""
    ledger = src / "raw/ledger.jsonl"
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    edit(rows)
    data = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode("utf-8")
    ledger.write_bytes(data)
    _edit_json(src / "readout.json", lambda d: d.update(ledger_sha256=hashlib.sha256(data).hexdigest()))


@pytest.mark.parametrize(
    "edit, match",
    [
        (lambda rows: rows[1].update(run_record_sha256="0" * 64), "run_record_sha256 differs"),
        (lambda rows: rows[1].update(status="infra_failed"), "status differs"),
        (lambda rows: rows[1].update(outcome_code="X"), "outcome_code differs"),
        (lambda rows: rows.append(dict(rows[1])), "2 attempts"),
        (lambda rows: rows.pop(1), "attempt cells differ"),
    ],
)
def test_ledger_attempts_must_match_the_records(tmp_path, edit, match):
    src = _source(tmp_path)
    _rewrite_ledger(src, edit)
    with pytest.raises(ExportError, match=match):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_fidelity_must_name_readout_runs(tmp_path):
    src = _source(tmp_path)
    _edit_json(src / "fidelity.json", lambda d: d["runs"].update({"s31-unknown": [[]]}))
    with pytest.raises(ExportError, match="fidelity.json: runs that are not readout cells: s31-unknown"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_failed_export_writes_nothing(tmp_path):
    src = _source(tmp_path)
    (src / "raw/runs/s31-stray").mkdir()
    root = tmp_path / "root"
    (root / "data/site").mkdir(parents=True)
    shutil.copy(SITE / "design.json", root / "data/site/design.json")
    shutil.copy(SITE / "matrix.json", root / "data/site/matrix.json")
    assert main(["--source", str(src), "--root", str(root)]) == 1
    assert sorted(p.name for p in (root / "data/site").iterdir()) == ["design.json", "matrix.json"]
    assert not (root / "data/MANIFEST.json").exists()


def test_duplicate_cell_raises(tmp_path):
    src = _source(tmp_path)
    _edit_json(src / "readout.json", lambda d: d["cells"].append(dict(d["cells"][0])))
    with pytest.raises(ExportError, match="duplicate cells c"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_missing_cell_raises(tmp_path):
    src = _source(tmp_path)
    cell, _ = _first_run(src)
    _edit_json(src / "readout.json", lambda d: d["cells"].pop(0))
    with pytest.raises(ExportError, match=f"cells differ from the design \\(missing \\['{cell['key']}'\\]"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_field_missing_on_both_sides_raises(tmp_path):
    src = _source(tmp_path)
    cell, record = _first_run(src)
    _edit_json(record, lambda d: d.pop("capability"))
    _edit_json(src / "readout.json", lambda d: d["cells"][0].pop("capability"))
    with pytest.raises(ExportError, match=f"cell {cell['key']}: record .* capability"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)


def test_malformed_readout_raises_export_error(tmp_path):
    src = _source(tmp_path)
    _edit_json(src / "readout.json", lambda d: d.pop("source"))
    with pytest.raises(ExportError, match="malformed input"):
        collect(src, DESIGN, SEEDS, SITE_RUN_REF)
