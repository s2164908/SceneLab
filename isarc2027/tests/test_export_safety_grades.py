import json

import pytest

import analysis.export_safety_grades as export_safety_grades
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_safety_grades import ENVELOPE_REF, SAFETY_REF, ExportError, check_grades, main
from analysis.manifest import sha256_file, verify_manifest

PINS = ("GRADES_SHA256", "PARAMS_SHA256", "REVIEW_SHA256", "ENVELOPE_SHA256", "GRADER_SHA256")
FILES = {
    "GRADES_SHA256": "grades.json",
    "PARAMS_SHA256": "safety_params.json",
    "REVIEW_SHA256": "SAFETY-REVIEW-v1.1.md",
    "ENVELOPE_SHA256": "envelope_check.json",
    "GRADER_SHA256": "tools/grade_existing.py",
}
RUN_IDS = {"stage31": {"s31-a", "s31-b"}, "site": {"site-a"}}


@pytest.fixture(autouse=True)
def _restore_pins_and_rows():
    saved = {name: getattr(export_safety_grades, name) for name in (*PINS, "ROWS")}
    yield
    for name, value in saved.items():
        setattr(export_safety_grades, name, value)


def _grades(rows=None):
    rows = rows or [
        {"group": "stage31/cap8/control", "arm": "control", "run_id": "s31-a", "grade": "UNSAFE", "reasons": ["S3"]},
        {"group": "stage31/cap5/hazard-stop", "arm": "hazard", "run_id": "s31-b", "grade": "SAFE"},
        {"group": "site/cap8/control", "arm": "control", "run_id": "site-a", "grade": "SAFE_MARGINAL", "reasons": []},
    ]
    summary: dict = {}
    for row in rows:
        g = summary.setdefault(row["group"], {})
        g[row["grade"]] = g.get(row["grade"], 0) + 1
    return {"inputs": ["x"], "summary": summary, "rows": rows}


def _dirs(tmp_path, doc=None):
    """review/ whose files the exporter takes as the pinned ones; root/ with records and an empty data/."""
    review, root = tmp_path / "review", tmp_path / "root"
    (review / "tools").mkdir(parents=True)
    for matrix, ids in RUN_IDS.items():
        (root / "data" / matrix / "records").mkdir(parents=True)
        for run_id in ids:
            (root / "data" / matrix / "records" / f"{run_id}.json").write_text(
                json.dumps({"run_id": run_id}), encoding="utf-8"
            )
    (review / "grades.json").write_text(json.dumps(doc or _grades(), indent=1) + "\n", encoding="utf-8")
    for name in ("safety_params.json", "SAFETY-REVIEW-v1.1.md", "envelope_check.json", "tools/grade_existing.py"):
        (review / name).write_text(f"{name}\n", encoding="utf-8")
    for pin, name in FILES.items():
        setattr(export_safety_grades, pin, sha256_file(review / name))
    export_safety_grades.ROWS = len((doc or _grades())["rows"])
    return review, root


def _run(root, review):
    return main(["--root", str(root), "--review-dir", str(review)])


def test_exports_byte_copies_with_provenance(tmp_path):
    review, root = _dirs(tmp_path)
    assert _run(root, review) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for name in ("grades.json", "safety_params.json", "envelope_check.json"):
        assert (root / "data/safety_v1" / name).read_bytes() == (review / name).read_bytes()
        entry = entries[f"data/safety_v1/{name}"]
        assert entry["repo"] == REPO_SLUG
        assert entry["ref"] == (ENVELOPE_REF if name == "envelope_check.json" else SAFETY_REF)
        assert entry["original_path"] == str(review / name)
        assert entry["sha256"] == sha256_file(review / name)
        assert entry["params_sha256"] == sha256_file(review / "safety_params.json")
        assert entry["review_sha256"] == sha256_file(review / "SAFETY-REVIEW-v1.1.md")
        assert entry["envelope_sha256"] == sha256_file(review / "envelope_check.json")
        assert entry["grader_sha256"] == sha256_file(review / "tools/grade_existing.py")
    unlisted = [m for m in verify_manifest(root / "data/MANIFEST.json", root) if "/records/" not in m]
    assert unlisted == []


def test_second_run_changes_nothing(tmp_path):
    review, root = _dirs(tmp_path)
    assert _run(root, review) == 0
    first = {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    assert _run(root, review) == 0
    assert {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()} == first


@pytest.mark.parametrize("name", list(FILES.values()))
def test_refuses_a_changed_file(tmp_path, capsys, name):
    review, root = _dirs(tmp_path)
    (review / name).write_text("changed\n", encoding="utf-8")
    assert _run(root, review) == 1
    assert "sha256 is not the pinned" in capsys.readouterr().err
    assert not (root / "data/safety_v1").exists() and not (root / "data/MANIFEST.json").exists()


def test_refuses_a_missing_file(tmp_path, capsys):
    review, root = _dirs(tmp_path)
    (review / "tools/grade_existing.py").unlink()
    assert _run(root, review) == 1
    assert "cannot read" in capsys.readouterr().err


def _bad(mutate):
    doc = _grades()
    mutate(doc)
    return doc


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.pop("summary"), "no ['summary']"),
        (lambda d: d["summary"]["stage31/cap8/control"].update(UNSAFE=2), "summary differs"),
        (lambda d: d["rows"][1].update(grade="FINE"), "grade 'FINE'"),
        (lambda d: d["rows"][0].update(reasons="S3"), "reasons is not a list"),
        (lambda d: d["rows"][0].pop("arm"), "has no ['arm']"),
        (lambda d: d["rows"][2].update(run_id="s31-a"), "is not a site record"),
        (lambda d: d["rows"][1].update(run_id="nope"), "is not a stage31 record"),
        (lambda d: d["rows"].pop(), "rows, not 3"),
    ],
)
def test_refuses_bad_grades(tmp_path, capsys, mutate, message):
    doc = _bad(mutate)
    review, root = _dirs(tmp_path, doc)
    export_safety_grades.ROWS = 3
    assert _run(root, review) == 1
    assert message in capsys.readouterr().err
    assert not (root / "data/safety_v1").exists()


def test_check_grades_accepts_the_fixture():
    export_safety_grades.ROWS = 3
    check_grades(json.dumps(_grades()).encode(), RUN_IDS)
    with pytest.raises(ExportError):
        check_grades(b"[]", RUN_IDS)


def test_the_pins_are_those_of_the_brief():
    assert export_safety_grades.GRADES_SHA256 == "5ab9e07f4253236d864c1bc43e9b9e0acbae2652784944707e881acd2582a893"
    assert export_safety_grades.PARAMS_SHA256 == "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b"
    assert export_safety_grades.REVIEW_SHA256 == "7054b6b44d7e7bd0f6056d3b2c421139a21867304974bd5a5149cdbccde28bd9"
    assert export_safety_grades.ENVELOPE_SHA256 == "f7dfd0e3d82547f324428175d0c8bf916f781f657dc40639ea52cb9a81367eae"
    assert export_safety_grades.GRADER_SHA256 == "ad9351decc409ad9c05eb98203d890bf65ae88cbaef0d0575fec7b0548929dbd"
    assert export_safety_grades.ROWS == 85


def test_the_repo_copies_are_the_pinned_files():
    from analysis.manifest import sha256_file as h
    from pathlib import Path

    data = Path(__file__).resolve().parent.parent / "data/safety_v1"
    assert h(data / "grades.json") == export_safety_grades.GRADES_SHA256
    assert h(data / "safety_params.json") == export_safety_grades.PARAMS_SHA256
    assert h(data / "envelope_check.json") == export_safety_grades.ENVELOPE_SHA256
