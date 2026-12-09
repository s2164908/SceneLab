import csv
import hashlib
import io
import json

import pytest

import analysis.export_blind_review as export_blind_review
from analysis.export_blind_review import (
    BLIND_REF,
    ITEM_COLUMNS,
    ExportError,
    check_items,
    check_review,
    main,
)
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import sha256_file, verify_manifest

PINS = ("BLIND_REVIEW_SHA256", "BLIND_ITEMS_SHA256", "REPORT_SHA256", "RATINGS_MANIFEST_SHA256", "RATINGS_LONG_SHA256")
REVIEW = {"raters": "x", "items": 30, "kappa_r1_r2": {}, "verify_v3": {}, "pipe_V": {}}


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export_blind_review, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export_blind_review, name, value)


def _items_csv(rows=30):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=["item_id", *ITEM_COLUMNS], lineterminator="\n")
    writer.writeheader()
    writer.writerows({"item_id": f"i{i}", **dict.fromkeys(ITEM_COLUMNS, "x")} for i in range(rows))
    return out.getvalue()


def _dirs(tmp_path):
    """results/ and ratings/ whose files the exporter takes as the pinned ones; root/ with an empty data/."""
    results, ratings, root = tmp_path / "results", tmp_path / "ratings", tmp_path / "root"
    for d in (results, ratings, root / "data"):
        d.mkdir(parents=True)
    (results / "blind_review.json").write_text(json.dumps(REVIEW, indent=1) + "\n", encoding="utf-8")
    (results / "blind_review_items.csv").write_text(_items_csv(), encoding="utf-8")
    (results / "REPORT.md").write_text("report\n", encoding="utf-8")
    (ratings / "MANIFEST.sha256").write_text("manifest\n", encoding="utf-8")
    (ratings / "ratings_long.csv").write_text("long\n", encoding="utf-8")
    for pin, path in (
        ("BLIND_REVIEW_SHA256", results / "blind_review.json"),
        ("BLIND_ITEMS_SHA256", results / "blind_review_items.csv"),
        ("REPORT_SHA256", results / "REPORT.md"),
        ("RATINGS_MANIFEST_SHA256", ratings / "MANIFEST.sha256"),
        ("RATINGS_LONG_SHA256", ratings / "ratings_long.csv"),
    ):
        setattr(export_blind_review, pin, sha256_file(path))
    return results, ratings, root


def _run(root, results, ratings):
    return main(["--root", str(root), "--results-dir", str(results), "--ratings-dir", str(ratings)])


def test_exports_byte_copies_with_provenance(tmp_path):
    results, ratings, root = _dirs(tmp_path)
    assert _run(root, results, ratings) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for name in ("blind_review.json", "blind_review_items.csv"):
        assert (root / "data/blind_v1" / name).read_bytes() == (results / name).read_bytes()
        entry = entries[f"data/blind_v1/{name}"]
        assert entry["repo"] == REPO_SLUG and entry["ref"] == BLIND_REF
        assert entry["original_path"] == str(results / name)
        assert entry["sha256"] == sha256_file(results / name)
        assert entry["report_sha256"] == sha256_file(results / "REPORT.md")
        assert entry["ratings_manifest_sha256"] == sha256_file(ratings / "MANIFEST.sha256")
        assert entry["ratings_long_sha256"] == sha256_file(ratings / "ratings_long.csv")
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


def test_second_run_changes_nothing(tmp_path):
    results, ratings, root = _dirs(tmp_path)
    assert _run(root, results, ratings) == 0
    first = {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    assert _run(root, results, ratings) == 0
    assert {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()} == first


def test_ref_names_the_analysis_commit_and_the_freeze():
    assert BLIND_REF == "Lane D blind review B1, analysis a7b8fbb (analysis/blind_review.py), ratings frozen R88"


@pytest.mark.parametrize(
    ("directory", "name"),
    [
        ("results", "blind_review.json"),
        ("results", "blind_review_items.csv"),
        ("results", "REPORT.md"),
        ("ratings", "MANIFEST.sha256"),
        ("ratings", "ratings_long.csv"),
    ],
)
def test_refuses_a_changed_file(tmp_path, capsys, directory, name):
    results, ratings, root = _dirs(tmp_path)
    ((results if directory == "results" else ratings) / name).write_text("changed\n", encoding="utf-8")
    assert _run(root, results, ratings) == 1
    assert "sha256 is not the pinned" in capsys.readouterr().err
    assert not (root / "data/blind_v1").exists() and not (root / "data/MANIFEST.json").exists()


def test_refuses_a_missing_file(tmp_path, capsys):
    results, ratings, root = _dirs(tmp_path)
    (ratings / "ratings_long.csv").unlink()
    assert _run(root, results, ratings) == 1
    assert "cannot read" in capsys.readouterr().err


def test_the_pins_are_those_of_the_brief():
    assert export_blind_review.BLIND_REVIEW_SHA256 == "240abd2ecc5cfea275b13fec814068a2c734148ac7c5ec44ca5e4b61b832af58"
    assert export_blind_review.BLIND_ITEMS_SHA256 == "033c31cbb1db0bdf15ed89f66947bc5f7cd3ac3e9d731f1fbf7b991ad02de2dc"
    assert export_blind_review.REPORT_SHA256 == "02b0cce545a08ee2177418e6020513b82f69076b98a482a3448ca3f491a3a662"
    assert (export_blind_review.RATINGS_MANIFEST_SHA256
            == "a0615a0cb825694702206f85be00449bab9f5dfb97f2b12cb3313f27dea47c8f")
    assert export_blind_review.RATINGS_LONG_SHA256 == "4f57909c1472875d0c72c184ed3eda7cade8e70bd7d273bd50b368ba10233a83"


def _bytes(doc):
    return json.dumps(doc).encode()


def test_check_review_accepts_the_shape():
    check_review(_bytes(REVIEW))


@pytest.mark.parametrize(
    ("edit", "match"),
    [
        (lambda d: d.pop("pipe_V"), "no"),
        (lambda d: d.pop("kappa_r1_r2"), "no"),
        (lambda d: d.update(items=29), "items"),
    ],
)
def test_check_review_refuses(edit, match):
    doc = json.loads(json.dumps(REVIEW))
    edit(doc)
    with pytest.raises(ExportError, match=match):
        check_review(_bytes(doc))
    with pytest.raises(ExportError, match="not an object"):
        check_review(b"[]")
    with pytest.raises(ExportError, match="not JSON"):
        check_review(b"{")


def test_check_items_refuses_a_missing_column_and_a_wrong_row_count():
    check_items(_items_csv().encode())
    with pytest.raises(ExportError, match="rows"):
        check_items(_items_csv(29).encode())
    with pytest.raises(ExportError, match=r"no columns \['Q3.floating'\]"):
        check_items(_items_csv().replace("Q3.floating", "Q3.other").encode())


def test_sha256_helper_agrees_with_hashlib():
    assert export_blind_review._sha256(b"abc") == hashlib.sha256(b"abc").hexdigest()
