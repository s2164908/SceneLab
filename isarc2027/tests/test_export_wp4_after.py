import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp4_after as export_wp4_after
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp4_after import (
    C0_NOTE_FILE,
    COPIES,
    DEVIATIONS_FILE,
    REF,
    ExportError,
    check_c0_note,
    check_consistency,
    check_deviations,
    main,
)
from analysis.manifest import sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
# pin name -> file under the v4 directory
FILES = {
    "SUMMARY_SHA256": "wp4-after/summary.json",
    "COMPARE_SHA256": "wp4-after/compare.json",
    "LAUNCHES_SHA256": "wp4-after/launches.csv",
    "MANIFEST_SHA256": "wp4-after/manifest-after.json",
    "RUN_INFO_SHA256": "wp4-after/run_info.json",
    "SUMMARIZER_SHA256": "wp4-after/tools/summarize.py",
    "COMPARE_TOOL_SHA256": "wp4-after/tools/compare.py",
    "DONE_REPORT_SHA256": "wp4-after/DONE-REPORT.md",
    "REGISTRATION_SHA256": "registration/WP4-after.md",
    "BEFORE_REGISTRATION_SHA256": "registration/WP4-before.md",
    "C0_REPORT_SHA256": "c0/default-equals-v3.md",
}
PINS = (*FILES, "BEFORE_LAUNCHES_SHA256", "BEFORE_MANIFEST_SHA256")
BEFORE_LAUNCHES = "1" * 64
BEFORE_MANIFEST = "2" * 64


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export_wp4_after, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export_wp4_after, name, value)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dirs(tmp_path, summary=None, compare=None, manifest=None, run_info=None, raw=None, deviations=None, note=None):
    """v4/ whose files the exporter takes as the pinned ones (they agree with each other unless the given fields say
    otherwise; ``raw`` replaces a whole file's bytes); root/ with an empty data/."""
    v4, root = tmp_path / "v4", tmp_path / "root"
    for sub in ("wp4-after/tools", "registration", "c0"):
        (v4 / sub).mkdir(parents=True)
    root.mkdir()
    raw = dict(raw or {})

    def put(name, content):
        data = raw.get(name, content if isinstance(content, bytes) else json.dumps(content, indent=1).encode())
        (v4 / name).write_bytes(data)
        return data

    for name in ("wp4-after/tools/summarize.py", "wp4-after/tools/compare.py", "wp4-after/DONE-REPORT.md",
                 "registration/WP4-after.md", "registration/WP4-before.md", "c0/default-equals-v3.md"):
        put(name, f"{name}\n".encode())
    registration = _sha((v4 / "registration/WP4-after.md").read_bytes())
    c0 = _sha((v4 / "c0/default-equals-v3.md").read_bytes())
    launches = put("wp4-after/launches.csv", b"run_id,round\ns31-x,1\n")
    manifest_bytes = put("wp4-after/manifest-after.json", {
        "schema": "isarc27-wp4-after-manifest/v1", "registration": {"sha256": registration},
        "before_manifest_sha256": BEFORE_MANIFEST, **(manifest or {}),
    })
    put("wp4-after/summary.json", {
        "schema": "isarc27-wp4-after-summary/v1", "manifest_sha256": _sha(manifest_bytes), **(summary or {}),
    })
    put("wp4-after/compare.json", {
        "schema": "isarc27-wp4-compare/v1",
        "inputs": {"after_launches_csv": _sha(launches), "after_manifest": _sha(manifest_bytes),
                   "before_launches_csv": BEFORE_LAUNCHES, "before_manifest": BEFORE_MANIFEST},
        **(compare or {}),
    })
    put("wp4-after/run_info.json", {
        "registration_sha256": registration, "manifest_after_sha256": _sha(manifest_bytes),
        "before_manifest_sha256": BEFORE_MANIFEST,
        "tools_sha256": {"tools/summarize.py": _sha((v4 / "wp4-after/tools/summarize.py").read_bytes()),
                         "tools/compare.py": _sha((v4 / "wp4-after/tools/compare.py").read_bytes())},
        **(run_info or {}),
    })
    default_deviations = (
        f"# deviations\n\nregistration sha256 `{registration}`\n\n## C1：one\n\n## C2：two\n\n## C3：three\n"
    ).encode()
    (v4 / DEVIATIONS_FILE).write_bytes(deviations if deviations is not None else default_deviations)
    (v4 / C0_NOTE_FILE).write_bytes(note if note is not None else f"C0 report sha256 `{c0}`\n".encode())
    for pin, name in FILES.items():
        setattr(export_wp4_after, pin, sha256_file(v4 / name))
    export_wp4_after.BEFORE_LAUNCHES_SHA256 = BEFORE_LAUNCHES
    export_wp4_after.BEFORE_MANIFEST_SHA256 = BEFORE_MANIFEST
    return v4, root


def _run(root, v4):
    return main(["--root", str(root), "--v4-dir", str(v4)])


def test_exports_byte_copies_with_provenance(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert sorted(entries) == sorted(f"data/v4/wp4_after/{c.name}" for c in COPIES) and len(COPIES) == 4
    for copy in COPIES:
        destination = f"data/v4/wp4_after/{copy.name}"
        assert (root / destination).read_bytes() == (v4 / copy.source).read_bytes()
        entry = entries[destination]
        assert entry["repo"] == REPO_SLUG and entry["ref"] == REF and entry["original_path"] == str(v4 / copy.source)
        assert entry["sha256"] == sha256_file(v4 / copy.source)
        assert entry["registration_sha256"] == sha256_file(v4 / "registration/WP4-after.md")
        assert entry["before_registration_sha256"] == sha256_file(v4 / "registration/WP4-before.md")
        assert entry["run_info_sha256"] == sha256_file(v4 / "wp4-after/run_info.json")
        assert entry["summarizer_sha256"] == sha256_file(v4 / "wp4-after/tools/summarize.py")
        assert entry["compare_tool_sha256"] == sha256_file(v4 / "wp4-after/tools/compare.py")
        assert entry["done_report_sha256"] == sha256_file(v4 / "wp4-after/DONE-REPORT.md")
        assert entry["c0_report_sha256"] == sha256_file(v4 / "c0/default-equals-v3.md")
        assert entry["deviations_sha256"] == sha256_file(v4 / DEVIATIONS_FILE)
        assert entry["deviations_through"] == "C3"
        assert entry["c0_note_sha256"] == sha256_file(v4 / C0_NOTE_FILE)
        assert (entry["before_launches_sha256"], entry["before_manifest_sha256"]) == (BEFORE_LAUNCHES, BEFORE_MANIFEST)
        assert set(entry) == {
            "sha256", "repo", "ref", "original_path", "registration_sha256", "before_registration_sha256",
            "run_info_sha256", "summarizer_sha256", "compare_tool_sha256", "done_report_sha256", "c0_report_sha256",
            "deviations_sha256", "deviations_through", "c0_note_sha256", "before_launches_sha256",
            "before_manifest_sha256",
        }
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
    assert "data/other.txt" in entries and len(entries) == 5


@pytest.mark.parametrize("name", list(FILES.values()))
def test_refuses_a_changed_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).write_bytes((v4 / name).read_bytes() + b"changed\n")
    assert _run(root, v4) == 1
    assert "sha256 is not the pinned" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize("name", ["wp4-after/launches.csv", "wp4-after/DONE-REPORT.md", "c0/default-equals-v3.md",
                                  DEVIATIONS_FILE, C0_NOTE_FILE])
def test_refuses_a_missing_file(tmp_path, capsys, name):
    v4, root = _dirs(tmp_path)
    (v4 / name).unlink()
    assert _run(root, v4) == 1
    assert "cannot read" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"summary": {"manifest_sha256": "0" * 64}}, "summary.json: manifest_sha256 is '000"),
        ({"summary": {"schema": "isarc27-wp4-before-summary/v1"}}, "summary.json: schema is 'isarc27-wp4-before"),
        ({"compare": {"schema": "x"}}, "compare.json: schema is 'x'"),
        ({"compare": {"inputs": {}}}, "compare.json: no 'inputs.after_launches_csv'"),
        ({"manifest": {"before_manifest_sha256": "0" * 64}}, "manifest-after.json: before_manifest_sha256 is '000"),
        ({"manifest": {"registration": {"sha256": "0" * 64}}}, "manifest-after.json: registration.sha256 is '000"),
        ({"run_info": {"registration_sha256": "0" * 64}}, "run_info.json: registration_sha256 is '000"),
        ({"run_info": {"manifest_after_sha256": "0" * 64}}, "run_info.json: manifest_after_sha256 is '000"),
        ({"run_info": {"tools_sha256": {"tools/summarize.py": "0" * 64}}}, "run_info.json: tools_sha256.tools/summarize.py is '000"),
        ({"run_info": {"tools_sha256": {}}}, "run_info.json: no 'tools_sha256.tools/summarize.py'"),
        ({"raw": {"wp4-after/summary.json": b"[1]"}}, "summary.json: not a JSON object"),
        ({"raw": {"wp4-after/compare.json": b"not json"}}, "compare.json: not JSON"),
    ],
)
def test_refuses_files_that_disagree(tmp_path, capsys, kwargs, message):
    v4, root = _dirs(tmp_path, **kwargs)
    assert _run(root, v4) == 1
    assert message in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize("key", ["before_launches_csv", "before_manifest"])
def test_compare_must_name_the_before_copies(tmp_path, key):
    v4, _ = _dirs(tmp_path)
    files = {c.source: (v4 / c.source).read_bytes() for c in COPIES}
    run_info = (v4 / "wp4-after/run_info.json").read_bytes()
    check_consistency(files, run_info)
    compare = json.loads(files["wp4-after/compare.json"])
    compare["inputs"][key] = "3" * 64
    files["wp4-after/compare.json"] = json.dumps(compare).encode()
    with pytest.raises(ExportError, match=f"inputs.{key} is '333"):
        check_consistency(files, run_info)


def test_compare_must_name_this_launch_table(tmp_path):
    """A comparison made from another launches.csv is refused even if every file is the pinned one."""
    v4, _ = _dirs(tmp_path)
    files = {c.source: (v4 / c.source).read_bytes() for c in COPIES}
    files["wp4-after/launches.csv"] += b"s31-y,2\n"
    with pytest.raises(ExportError, match="after_launches_csv"):
        check_consistency(files, (v4 / "wp4-after/run_info.json").read_bytes())


def test_the_deviations_sha256_is_taken_at_the_export(tmp_path):
    v4, root = _dirs(tmp_path)
    assert _run(root, v4) == 0
    first = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    (v4 / DEVIATIONS_FILE).write_bytes((v4 / DEVIATIONS_FILE).read_bytes() + "\n## C4：later\n".encode())
    (v4 / C0_NOTE_FILE).write_bytes((v4 / C0_NOTE_FILE).read_bytes() + b"appended\n")
    assert _run(root, v4) == 0
    second = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for key, entry in second.items():
        assert entry["deviations_sha256"] == sha256_file(v4 / DEVIATIONS_FILE) != first[key]["deviations_sha256"]
        assert entry["deviations_through"] == "C4"
        assert entry["c0_note_sha256"] == sha256_file(v4 / C0_NOTE_FILE) != first[key]["c0_note_sha256"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("no sha\n## C1：a\n## C2：b\n## C3：c\n", "does not name the registration"),
        ("{sha}\n## C1：a\n## C3：c\n", "not C1, C2, ... in order"),
        ("{sha}\n## C1：a\n## C2：b\n", "stop at C2, before C3"),
        ("{sha}\n", "stop at none"),
    ],
)
def test_refuses_a_deviations_file_that_is_not_the_registered_one(tmp_path, capsys, text, message):
    v4, root = _dirs(tmp_path)
    (v4 / DEVIATIONS_FILE).write_text(text.replace("{sha}", export_wp4_after.REGISTRATION_SHA256), encoding="utf-8")
    assert _run(root, v4) == 1
    assert message in capsys.readouterr().err and not (root / "data").exists()


def test_the_deviations_check_reads_the_real_headings():
    text = f"x {export_wp4_after.REGISTRATION_SHA256}\n## C1：a\nbody\n## C2: b\n## C3：c\n## Notes\n".encode()
    assert check_deviations(text) == "C3"


def test_refuses_a_c0_note_that_does_not_name_the_c0_report(tmp_path, capsys):
    v4, root = _dirs(tmp_path, note=b"no report named\n")
    assert _run(root, v4) == 1
    assert "does not name the C0 report" in capsys.readouterr().err and not (root / "data").exists()
    with pytest.raises(ExportError, match="C0 report"):
        check_c0_note(b"")


def test_the_pins_are_those_of_the_brief():
    assert export_wp4_after.SUMMARY_SHA256 == "854413e18826e968d57338b406cd5407711e1a24d7470c429ae17abdee6b4a41"
    assert export_wp4_after.COMPARE_SHA256 == "dd14fef275551a699f9d470d0794eab4bae7fa767944b3735cad80b7e332faa0"
    assert export_wp4_after.LAUNCHES_SHA256 == "017e9cde14cc9ec1bf86882301a875056392c93fc630aa2f46da2b3bee7f53b4"
    assert export_wp4_after.DONE_REPORT_SHA256 == "5c4b11221314c221c9afca02ffa3407fdabbcc2c14cf2a88dc08646b7111a247"
    assert export_wp4_after.REGISTRATION_SHA256.startswith("bf8bffde901874d1")
    # the before pins are A2's (the before copies already in data/v4/wp4_before)
    assert export_wp4_after.BEFORE_LAUNCHES_SHA256 == "0b53785b1848f79861c7bdd6fbd4be2db593b726bb450c6d7083d4dd4d659f46"
    assert export_wp4_after.BEFORE_MANIFEST_SHA256 == "d7d3a7fcd92edd4b9d24a9e1eafde0dba7b9e4bd99c9cc092e413adfb126114b"
    assert export_wp4_after.BEFORE_REGISTRATION_SHA256 == (
        "61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70"
    )


def test_the_repo_copies_are_the_pinned_files():
    entries = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for copy in COPIES:
        destination = f"data/v4/wp4_after/{copy.name}"
        assert sha256_file(REPO / destination) == getattr(export_wp4_after, copy.pin) == entries[destination]["sha256"]
        assert entries[destination]["deviations_through"] == "C3"
        assert entries[destination]["deviations_sha256"].startswith("a697848e5be9c9b1")
