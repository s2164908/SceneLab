import json
from pathlib import Path

import pytest

import analysis.export_v4_rebuilds as export_v4_rebuilds
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_v4_rebuilds import (
    COPIES,
    WP4_ARMS_REF,
    WP4_REF,
    WP7_REF,
    ExportError,
    check_consistency,
    check_deviations,
    main,
)
from analysis.manifest import sha256_file, verify_manifest

# pin name -> file under the v4 directory
FILES = {
    "WP4_SUMMARY_SHA256": "wp4-before/summary.json",
    "WP4_LAUNCHES_SHA256": "wp4-before/launches.csv",
    "WP4_MANIFEST_SHA256": "wp4-before/manifest.json",
    "WP7_SUMMARY_SHA256": "wp7-rollback/summary.json",
    "WP7_LAUNCHES_SHA256": "wp7-rollback/launches.csv",
    "WP7_MANIFEST_SHA256": "wp7-rollback/manifest.json",
    "WP4_SUMMARIZER_SHA256": "wp4-before/tools/summarize.py",
    "WP7_SUMMARIZER_SHA256": "wp7-rollback/tools/summarize_wp7.py",
    "WP4_RUN_INFO_SHA256": "wp4-before/run_info.json",
    "WP7_RUN_INFO_SHA256": "wp7-rollback/run_info.json",
    "WP4_ARM_HASHES_SHA256": "wp4-before-posthoc/wp4_before_arm_hashes.csv",
    "WP4_ARM_EXPORTER_SHA256": "wp4-before-posthoc/export_arm_hashes.py",
    "WP4_REGISTRATION_SHA256": "registration/WP4-before.md",
    "WP7_REGISTRATION_SHA256": "registration/WP7-v1.md",
}
DEVIATIONS = "registration/WP4-before-DEVIATIONS.md"  # not pinned: append-only, its sha256 is taken at the export
COPIED = [name for name in FILES.values() if name.split("/")[1] in ("summary.json", "launches.csv", "manifest.json")]
COPIED.append("wp4-before-posthoc/wp4_before_arm_hashes.csv")
PINS = tuple(FILES)


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export_v4_rebuilds, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export_v4_rebuilds, name, value)


def _sha(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def _dirs(tmp_path, wp4_summary=None, wp7_summary=None, wp7_manifest=None, raw=None, deviations=None):
    """v4/ whose files the exporter takes as the pinned ones (the JSON ones agree with each other unless the
    given fields say otherwise; ``raw`` replaces a whole file's bytes); root/ with an empty data/."""
    v4, root = tmp_path / "v4", tmp_path / "root"
    (v4 / "wp4-before/tools").mkdir(parents=True)
    (v4 / "wp4-before-posthoc").mkdir()
    (v4 / "wp7-rollback/tools").mkdir(parents=True)
    (v4 / "registration").mkdir()
    root.mkdir()
    raw = dict(raw or {})

    def put(name, content):
        data = raw.get(name, content if isinstance(content, bytes) else json.dumps(content, indent=1).encode())
        (v4 / name).write_bytes(data)
        return data

    for name in ("wp4-before/launches.csv", "wp7-rollback/launches.csv"):
        put(name, f"run_id,round\n{name},1\n".encode())
    for name in ("wp4-before/tools/summarize.py", "wp7-rollback/tools/summarize_wp7.py", "wp4-before/run_info.json",
                 "wp7-rollback/run_info.json", "registration/WP4-before.md", "registration/WP7-v1.md",
                 "wp4-before-posthoc/wp4_before_arm_hashes.csv", "wp4-before-posthoc/export_arm_hashes.py"):
        put(name, f"{name}\n".encode())
    # the deviations file names the registration, the script and the CSV by their sha256 (unless told otherwise)
    named = " ".join(_sha(data) for data in (
        (v4 / "registration/WP4-before.md").read_bytes(), (v4 / "wp4-before-posthoc/export_arm_hashes.py").read_bytes(),
        (v4 / "wp4-before-posthoc/wp4_before_arm_hashes.csv").read_bytes(),
    ))
    (v4 / DEVIATIONS).write_bytes(deviations if deviations is not None else f"D1: {named}\n".encode())
    wp4_manifest = put("wp4-before/manifest.json", {"candidates": []})
    wp7_registration = (v4 / "registration/WP7-v1.md").read_bytes()
    wp4_summary_doc = {"manifest_sha256": _sha(wp4_manifest), **(wp4_summary or {})}
    wp4_summary_bytes = put("wp4-before/summary.json", wp4_summary_doc)
    put("wp7-rollback/manifest.json", {"registration_sha256": _sha(wp7_registration), **(wp7_manifest or {})})
    put("wp7-rollback/summary.json", {
        "wp4_summary_sha256": _sha(wp4_summary_bytes), "registration_sha256": _sha(wp7_registration),
        **(wp7_summary or {}),
    })
    for pin, name in FILES.items():
        setattr(export_v4_rebuilds, pin, sha256_file(v4 / name))
    return v4, root


def _run(root, v4):
    return main(["--root", str(root), "--v4-dir", str(v4)])


def test_exports_byte_copies_with_provenance(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert sorted(entries) == sorted(c.destination for c in COPIES) and len(COPIES) == 7
    arms = "data/v4/wp4_before/arm_hashes.csv"
    for copy in COPIES:
        assert (root / copy.destination).read_bytes() == (v4 / copy.source).read_bytes()
        entry = entries[copy.destination]
        if copy.destination == arms:
            assert entry["ref"] == WP4_ARMS_REF and entry["repo"] == REPO_SLUG
            assert entry["original_path"] == str(v4 / "wp4-before-posthoc/wp4_before_arm_hashes.csv")
            assert entry["sha256"] == sha256_file(v4 / "wp4-before-posthoc/wp4_before_arm_hashes.csv")
            assert entry["registration_sha256"] == sha256_file(v4 / "registration/WP4-before.md")
            assert entry["arm_exporter_sha256"] == sha256_file(v4 / "wp4-before-posthoc/export_arm_hashes.py")
            assert entry["deviations_sha256"] == sha256_file(v4 / DEVIATIONS)
            assert set(entry) == {"sha256", "repo", "ref", "original_path", "registration_sha256",
                                  "arm_exporter_sha256", "deviations_sha256"}
            continue
        # the six earlier entries have exactly the fields they had before the post hoc file
        assert not {"arm_exporter_sha256", "deviations_sha256"} & set(entry)
        experiment = "wp4" if copy.source.startswith("wp4") else "wp7"
        assert entry["repo"] == REPO_SLUG and entry["ref"] == (WP4_REF if experiment == "wp4" else WP7_REF)
        assert entry["original_path"] == str(v4 / copy.source)
        assert entry["sha256"] == sha256_file(v4 / copy.source)
        if experiment == "wp4":
            assert entry["registration_sha256"] == sha256_file(v4 / "registration/WP4-before.md")
            assert entry["summarizer_sha256"] == sha256_file(v4 / "wp4-before/tools/summarize.py")
            assert entry["run_info_sha256"] == sha256_file(v4 / "wp4-before/run_info.json")
            assert "wp4_summary_sha256" not in entry
        else:
            assert entry["registration_sha256"] == sha256_file(v4 / "registration/WP7-v1.md")
            assert entry["summarizer_sha256"] == sha256_file(v4 / "wp7-rollback/tools/summarize_wp7.py")
            assert entry["run_info_sha256"] == sha256_file(v4 / "wp7-rollback/run_info.json")
            assert entry["wp4_summary_sha256"] == sha256_file(v4 / "wp4-before/summary.json")
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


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
    from analysis.manifest import add_entry

    add_entry(root / "data/MANIFEST.json", root / "data/other.txt", repo="r", ref="f", original_path="/o")
    assert _run(root, v4) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert "data/other.txt" in entries and len(entries) == 8


@pytest.mark.parametrize("name", list(FILES.values()))
def test_refuses_a_changed_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).write_bytes((v4 / name).read_bytes() + b"changed\n")
    assert _run(root, v4) == 1
    assert "sha256 is not the pinned" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize("name", ["wp7-rollback/launches.csv", "registration/WP4-before.md", "wp4-before/tools/summarize.py"])
def test_refuses_a_missing_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).unlink()
    assert _run(root, v4) == 1
    assert "cannot read" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"wp4_summary": {"manifest_sha256": "0" * 64}}, "wp4-before/summary.json: manifest_sha256 is '000"),
        ({"wp7_summary": {"wp4_summary_sha256": "0" * 64}}, "wp7-rollback/summary.json: wp4_summary_sha256 is '000"),
        ({"wp7_summary": {"registration_sha256": "0" * 64}}, "wp7-rollback/summary.json: registration_sha256 is '000"),
        ({"wp7_manifest": {"registration_sha256": "0" * 64}}, "wp7-rollback/manifest.json: registration_sha256 is '000"),
        ({"raw": {"wp7-rollback/manifest.json": b'{"x": 1}'}}, "no 'registration_sha256'"),
        ({"raw": {"wp4-before/summary.json": b"[1]"}}, "wp4-before/summary.json: no 'manifest_sha256'"),
        ({"raw": {"wp7-rollback/summary.json": b"not json"}}, "wp7-rollback/summary.json: not JSON"),
    ],
)
def test_refuses_files_that_disagree(tmp_path, capsys, kwargs, message):
    v4, root = _dirs(tmp_path, **kwargs)
    assert _run(root, v4) == 1
    assert message in capsys.readouterr().err
    assert not (root / "data").exists()


def test_the_deviations_sha256_is_taken_at_the_export_and_changes_only_the_arm_entry(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    first = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    named = (v4 / DEVIATIONS).read_bytes()
    (v4 / DEVIATIONS).write_bytes(named + b"D2: a later, appended entry\n")  # the file is append-only
    assert _run(root, v4) == 0
    second = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    arms = "data/v4/wp4_before/arm_hashes.csv"
    assert second[arms]["deviations_sha256"] == sha256_file(v4 / DEVIATIONS) != first[arms]["deviations_sha256"]
    assert {k: v for k, v in second.items() if k != arms} == {k: v for k, v in first.items() if k != arms}


def test_refuses_a_missing_deviations_file(tmp_path, capsys):
    v4, root = _dirs(tmp_path)
    (v4 / DEVIATIONS).unlink()
    assert _run(root, v4) == 1
    assert "cannot read" in capsys.readouterr().err and not (root / "data").exists()


@pytest.mark.parametrize("missing", ["WP4_REGISTRATION_SHA256", "WP4_ARM_EXPORTER_SHA256", "WP4_ARM_HASHES_SHA256"])
def test_refuses_a_deviations_file_that_does_not_name_the_pinned_files(tmp_path, capsys, missing):
    v4, root = _dirs(tmp_path)
    names = ("WP4_REGISTRATION_SHA256", "WP4_ARM_EXPORTER_SHA256", "WP4_ARM_HASHES_SHA256")
    kept = [getattr(export_v4_rebuilds, name) for name in names if name != missing]
    (v4 / DEVIATIONS).write_text("D1: " + " ".join(kept) + "\n", encoding="utf-8")
    assert _run(root, v4) == 1
    assert "does not name" in capsys.readouterr().err and not (root / "data").exists()
    with pytest.raises(ExportError, match="does not name the WP4 registration"):
        check_deviations(b"nothing")


def test_the_wp7_summary_must_name_this_wp4_summary(tmp_path, capsys):
    """A WP7 summary computed against another WP4 summary is refused even if both files are the pinned ones."""
    v4, root = _dirs(tmp_path)
    wp7 = json.loads((v4 / "wp7-rollback/summary.json").read_text(encoding="utf-8"))
    files = {c.source: (v4 / c.source).read_bytes() for c in COPIES}
    check_consistency(files)
    wp7["wp4_summary_sha256"] = "1" * 64
    files["wp7-rollback/summary.json"] = json.dumps(wp7).encode()
    with pytest.raises(ExportError, match="wp4_summary_sha256"):
        check_consistency(files)


def test_the_pins_are_those_of_the_brief():
    assert export_v4_rebuilds.WP4_SUMMARY_SHA256 == "33fa998781e37407cd9084921eaba9372c79fe082d02afa625bca0bf9dadf223"
    assert export_v4_rebuilds.WP4_LAUNCHES_SHA256 == "0b53785b1848f79861c7bdd6fbd4be2db593b726bb450c6d7083d4dd4d659f46"
    assert export_v4_rebuilds.WP4_MANIFEST_SHA256 == "d7d3a7fcd92edd4b9d24a9e1eafde0dba7b9e4bd99c9cc092e413adfb126114b"
    assert export_v4_rebuilds.WP7_SUMMARY_SHA256 == "0f4500ef0c482ee6688b23061b815e2a6ee5117e9d00ea60b85971363a03952f"
    assert export_v4_rebuilds.WP7_LAUNCHES_SHA256 == "fa026e043f498f42a1f1eabe23a15811c4faa0e1952b5bd8bafc5294739f16e5"
    assert export_v4_rebuilds.WP7_MANIFEST_SHA256 == "651d9285610f970d0737ea5e5df740c30aace674c425bd06b44b4cb655dff800"
    assert export_v4_rebuilds.WP4_SUMMARIZER_SHA256 == "27c5302a8477dadeaf2578792688ed23dbbd5e3109bb3f5a09e03e9108eb4651"
    assert export_v4_rebuilds.WP7_SUMMARIZER_SHA256 == "8aee94edf78bcd7e140fb369174546ec6076c582fa545a45bc1fa34b6310e768"
    assert export_v4_rebuilds.WP4_RUN_INFO_SHA256 == "1802983b522b01361140a0b6b60c6c33fd4a8e83f3a8e56d167cd1fa7d3c6595"
    assert export_v4_rebuilds.WP7_RUN_INFO_SHA256 == "abeac5e7ac5e36117ae7db011612adc125a7c82ef29c39cbef188c563f53145f"
    assert export_v4_rebuilds.WP4_ARM_HASHES_SHA256 == "5a46f56fe8f850a7650a72b7a717f1cc23d91a29fb43ac76b787af9c9e05bd25"
    assert export_v4_rebuilds.WP4_ARM_EXPORTER_SHA256 == "101e1902cf5010b424ecd977811a6c0c96675ca4fd492a30ec2d30a694ab0f2a"
    assert export_v4_rebuilds.WP4_REGISTRATION_SHA256 == "61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70"
    assert export_v4_rebuilds.WP7_REGISTRATION_SHA256 == "f97ac4692413172120072a2db1a7fd2b79d1d99ce68f892904f9374a0a347571"


def test_the_docstring_counts_the_checked_files():
    assert len(export_v4_rebuilds.CHECKED) == 7
    assert "Seven more files are\nnot copied" in export_v4_rebuilds.__doc__


def test_the_destinations():
    assert [c.destination for c in COPIES] == [
        "data/v4/wp4_before/summary.json", "data/v4/wp4_before/launches.csv", "data/v4/wp4_before/manifest.json",
        "data/v4/wp7_rollback/summary.json", "data/v4/wp7_rollback/launches.csv", "data/v4/wp7_rollback/manifest.json",
        "data/v4/wp4_before/arm_hashes.csv",
    ]
    assert [c.source for c in COPIES] == COPIED


def test_the_repo_copies_are_the_pinned_files():
    repo = Path(__file__).resolve().parent.parent
    for copy in COPIES:
        assert sha256_file(repo / copy.destination) == getattr(export_v4_rebuilds, copy.pin)
