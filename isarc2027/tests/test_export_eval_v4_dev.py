import csv
import hashlib
import io
import json
from pathlib import Path

import pytest

import analysis.export_eval_v4_dev as export
from analysis.export_eval_v4_dev import FIELDS, FILTERED_NAME, OUTPUT_DIR, ExportError, collect, main
from analysis.manifest import sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
PINS = ("RUN_MANIFEST_SHA256", "RUNS_CSV_SHA256")
HEADER = ("run_id", "task_id", "experiment", "role", "exec_index", "overall", *FIELDS[4:], "safety.hazard.min_sep_m")
R1, R2 = "s31-" + "a" * 20, "s31-" + "b" * 20


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _csv(rows) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return out.getvalue().encode()


ROWS = [
    [R1, "t1", "stage31", "gen0", "0", "fail", "3.5", "", "1.0"],
    [R1, "t1", "stage31", "selected", "0", "fail", "3.5", "", "1.0"],
    [R2, "t2", "site", "gen0", "0", "pass", "", "", ""],
]


def _source(tmp_path, rows=ROWS, manifest_edit=None, pin=True):
    """A source directory whose two files the exporter takes as the pinned ones."""
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    runs = _csv(rows)
    manifest = {"eval_v4_version": "1.0.0", "eval_v4_source_sha256": export.EVAL_V4_SOURCE_SHA256,
                "run_set": "dev", "devset": True, "csv": {"eval_v4_runs.csv": _sha(runs)}, "runs": 2, "results": 3}
    if manifest_edit:
        manifest_edit(manifest)
    raw = json.dumps(manifest).encode()
    (src / "eval_v4_runs.csv").write_bytes(runs)
    (src / "run_manifest.json").write_bytes(raw)
    if pin:
        export.RUNS_CSV_SHA256, export.RUN_MANIFEST_SHA256 = _sha(runs), _sha(raw)
    return src


def test_synthetic_export_writes_the_filtered_copy_and_manifest_entries(tmp_path):
    src = _source(tmp_path)
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    assert main(["--root", str(root), "--source", str(src)]) == 0
    out = root / OUTPUT_DIR
    assert (out / "run_manifest.json").read_bytes() == (src / "run_manifest.json").read_bytes()
    text = (out / FILTERED_NAME).read_text(encoding="utf-8")
    assert text.splitlines() == [
        ",".join(FIELDS), f"{R1},stage31,gen0,0,3.5,", f"{R1},stage31,selected,0,3.5,", f"{R2},site,gen0,0,,",
    ]
    assert "fail" not in text and "pass" not in text and "min_sep" not in text
    files = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    entry = files[f"{OUTPUT_DIR}/{FILTERED_NAME}"]
    assert entry["source_sha256"] == export.RUNS_CSV_SHA256
    assert entry["run_manifest_sha256"] == export.RUN_MANIFEST_SHA256
    assert entry["eval_v4_version"] == "1.0.0" and entry["eval_v4_source_sha256"] == export.EVAL_V4_SOURCE_SHA256
    assert files[f"{OUTPUT_DIR}/run_manifest.json"]["sha256"] == export.RUN_MANIFEST_SHA256
    assert verify_manifest(root / "data/MANIFEST.json", root) == []
    # deterministic
    first = (out / FILTERED_NAME).read_bytes()
    assert main(["--root", str(root), "--source", str(src)]) == 0
    assert (out / FILTERED_NAME).read_bytes() == first


@pytest.mark.parametrize("case, message", [
    ("csv_sha", "sha256 is not the pinned"),
    ("manifest_sha", "sha256 is not the pinned"),
    ("version", "eval_v4_version"),
    ("source", "eval_v4_source_sha256"),
    ("run_set", "run_set"),
    ("csv_record", "csv["),
    ("results", "number of rows"),
    ("runs", "number of runs"),
])
def test_export_refuses_files_that_are_not_the_pinned_dev_run(tmp_path, case, message):
    edits = {
        "version": lambda m: m.update(eval_v4_version="1.0.1"),
        "source": lambda m: m.update(eval_v4_source_sha256="0" * 64),
        "run_set": lambda m: m.update(run_set="test"),
        "csv_record": lambda m: m["csv"].update({"eval_v4_runs.csv": "0" * 64}),
        "results": lambda m: m.update(results=4),
        "runs": lambda m: m.update(runs=3),
    }
    src = _source(tmp_path, manifest_edit=edits.get(case))
    if case == "csv_sha":
        export.RUNS_CSV_SHA256 = "0" * 64
    if case == "manifest_sha":
        export.RUN_MANIFEST_SHA256 = "0" * 64
    with pytest.raises(ExportError, match=message.replace("[", r"\[")):
        collect(src)


@pytest.mark.parametrize("row, message", [
    ([R2, "t2", "site", "gen0", "0", "pass", "-1.0", "", ""], "non-negative decimal"),
    ([R2, "t2", "site", "gen0", "0", "pass", "nan", "", ""], "non-negative decimal"),
    ([R2, "t2", "site", "repaired", "0", "pass", "", "", ""], "role"),
    ([R2, "t2", "site", "gen0", "x", "pass", "", "", ""], "exec_index"),
    ([R2, "t2", "lab", "gen0", "0", "pass", "", "", ""], "experiment"),
    (["run-2", "t2", "site", "gen0", "0", "pass", "", "", ""], "run_id"),
    ([R1, "t1", "stage31", "gen0", "0", "fail", "3.5", "", "1.0"], "listed twice"),
])
def test_export_refuses_malformed_rows(tmp_path, row, message):
    src = _source(tmp_path, rows=[*ROWS[:2], row], manifest_edit=lambda m: m.update(runs=len({R1, row[0]})))
    with pytest.raises(ExportError, match=message):
        collect(src)


def test_export_failure_writes_nothing(tmp_path, capsys):
    src = _source(tmp_path)
    export.RUNS_CSV_SHA256 = "0" * 64
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    assert main(["--root", str(root), "--source", str(src)]) == 1
    assert "pinned" in capsys.readouterr().err
    assert not (root / OUTPUT_DIR).exists() and not (root / "data/MANIFEST.json").exists()


# ---------- the committed copies ----------


def test_committed_copies_have_the_pinned_and_recorded_sha256():
    files = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    manifest_key, runs_key = f"{OUTPUT_DIR}/run_manifest.json", f"{OUTPUT_DIR}/{FILTERED_NAME}"
    assert sha256_file(REPO / manifest_key) == files[manifest_key]["sha256"] == export.RUN_MANIFEST_SHA256
    assert export.RUN_MANIFEST_SHA256.startswith("04affcb1d09f0e7d")
    assert export.RUNS_CSV_SHA256.startswith("b9559882338620a5")
    assert export.EVAL_V4_SOURCE_SHA256.startswith("7f73178c")
    assert sha256_file(REPO / runs_key) == files[runs_key]["sha256"]
    assert files[runs_key]["source_sha256"] == export.RUNS_CSV_SHA256
    for key in (manifest_key, runs_key):
        assert files[key]["eval_v4_version"] == "1.0.0"
        assert files[key]["eval_v4_source_sha256"] == export.EVAL_V4_SOURCE_SHA256
    manifest = json.loads((REPO / manifest_key).read_text())
    assert (manifest["eval_v4_version"], manifest["eval_v4_source_sha256"]) == ("1.0.0", export.EVAL_V4_SOURCE_SHA256)
    assert manifest["csv"]["eval_v4_runs.csv"] == export.RUNS_CSV_SHA256
    rows = list(csv.DictReader(io.StringIO((REPO / runs_key).read_text(encoding="utf-8"))))
    assert len(rows) == manifest["results"] == 187 and len({r["run_id"] for r in rows}) == manifest["runs"] == 97


@pytest.mark.skipif(not (export.SOURCE_DEFAULT / "eval_v4_runs.csv").is_file(), reason="cold store not mounted")
def test_committed_filtered_copy_is_what_the_exporter_makes_from_the_cold_store():
    manifest_raw, filtered = collect(export.SOURCE_DEFAULT)
    assert manifest_raw == (REPO / OUTPUT_DIR / "run_manifest.json").read_bytes()
    assert filtered == (REPO / OUTPUT_DIR / FILTERED_NAME).read_bytes()
