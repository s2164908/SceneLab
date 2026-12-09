"""Tests of analysis/export_registration_pins.py, on a synthetic store (tmp_path).  No test reads the real store; the
last tests read the committed pins.json and data/MANIFEST.json (repo files) only."""

import builtins
import hashlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import analysis.export_registration_pins as pins
from analysis.export_registration_pins import ExportError, collect, differences, main, parse_sums
from analysis.manifest import sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / pins.OUTPUT_DIR / pins.OUTPUT_NAME

PLAIN = {
    "WP1-operators-v1.md": b"# WP1 operators\n",
    "wp1_operators.json": b'{"ops": []}\n',
    "WP2-checks-v1.md": "# WP2 checks — v1\n".encode(),
}
SEALED = {  # WP17 wordings files listed in SHA256SUMS: must never be opened or hashed
    "WP17-wordings-v1/WP17-wordings-v1.md": b"SEALED v1 wording\n",
    "WP17-wordings-v2/site-wp17-v2.json": b'{"sealed": true}\n',
}
DEVIATIONS = {
    "WP2-DEVIATIONS.md": b"# WP2 deviations\nD1\n",
    "WP10-expert-DEVIATIONS.md": b"# WP10 deviations\n" * 3,
    "WP17-wordings-DEVIATIONS.md": b"SEALED deviation \xff\xfe not utf-8\n",
}
NOT_DEVIATIONS = {"WP3-analysis-v1.md": b"# WP3\n", "drafts/X-DEVIATIONS.md": b"draft\n"}
SEALED_NAMES = {Path(p).name for p in SEALED}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sums(files: dict[str, bytes]) -> bytes:
    return "".join(f"{_sha(data)}  {rel}\n" for rel, data in files.items()).encode()


def make_store(tmp_path: Path, sums: bytes | None = None) -> Path:
    store = tmp_path / "store"
    reg = store / pins.REGISTRATION_DIR
    for rel, data in {**PLAIN, **SEALED, **DEVIATIONS, **NOT_DEVIATIONS}.items():
        (reg / rel).parent.mkdir(parents=True, exist_ok=True)
        (reg / rel).write_bytes(data)
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED}) if sums is None else sums)
    return store


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    return root


@pytest.fixture
def store(tmp_path):
    return make_store(tmp_path)


@pytest.fixture
def sealed_trap(store, monkeypatch):
    """Installed after the store is made: every open of a sealed file fails; opens of the WP17 deviation file are
    logged and must be binary (it may only be streamed into the hash); every opened name is logged in order."""
    real_open = builtins.open
    real_io_open = io.open
    real_read_bytes = Path.read_bytes
    real_read_text = Path.read_text
    streamed: list[str] = []
    opened: list[str] = []

    def check(file, mode="r"):
        name = Path(os.fsdecode(file)).name if isinstance(file, (str, bytes, os.PathLike)) else ""
        opened.append(name)
        assert name not in SEALED_NAMES, f"a WP17 wordings file was opened: {name}"
        if name == "WP17-wordings-DEVIATIONS.md":
            assert mode == "rb", "the WP17 deviation file was opened in text mode"
            streamed.append(name)

    def guarded_open(file, mode="r", *args, **kwargs):
        check(file, mode)
        return real_open(file, mode, *args, **kwargs)

    def guarded_io_open(file, mode="r", *args, **kwargs):
        check(file, mode)
        return real_io_open(file, mode, *args, **kwargs)

    def guarded_read_bytes(self):
        assert self.name not in SEALED_NAMES and self.name != "WP17-wordings-DEVIATIONS.md", self.name
        return real_read_bytes(self)

    def guarded_read_text(self, *args, **kwargs):
        assert self.name not in SEALED_NAMES and self.name != "WP17-wordings-DEVIATIONS.md", self.name
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_io_open)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    return SimpleNamespace(streamed=streamed, opened=opened)


def test_output_shape_sort_and_counts(store, sealed_trap):
    doc = collect(store)
    assert doc["schema"] == pins.SCHEMA and doc["registration_dir"] == "v4/registration"
    sums = doc["sha256sums"]
    assert sums["path"] == "v4/registration/SHA256SUMS"
    data = _sums({**PLAIN, **SEALED})
    assert (sums["sha256"], sums["bytes"]) == (_sha(data), len(data))
    assert [e["path"] for e in sums["entries"]] == sorted(f"v4/registration/{r}" for r in {**PLAIN, **SEALED})
    by_path = {e["path"].removeprefix("v4/registration/"): e for e in sums["entries"]}
    for rel, raw in {**PLAIN, **SEALED}.items():
        assert by_path[rel]["sha256"] == _sha(raw)
    assert {r: e["check"] for r, e in by_path.items()} == {
        **{r: pins.VERIFIED for r in PLAIN}, **{r: pins.SKIPPED for r in SEALED}}
    assert sums["counts"] == {"listed": 5, "verified": 3, "skipped_wp17_wordings": 2, "absent": 0}
    files = doc["deviations"]["files"]
    assert [f["name"] for f in files] == sorted(DEVIATIONS)  # by name; drafts/ and non-deviation files left out
    for f in files:
        assert f == {"name": f["name"], "path": f"v4/registration/{f['name']}",
                     "sha256": _sha(DEVIATIONS[f["name"]]), "bytes": len(DEVIATIONS[f["name"]])}
    assert doc["deviations"]["glob"] == "v4/registration/*-DEVIATIONS.md"


def test_no_absolute_path_and_no_store_root_in_the_output(tmp_path):
    store = make_store(tmp_path)
    text = pins.dump(collect(store))
    assert str(store) not in text and str(tmp_path) not in text and '"/' not in text


def test_the_glob_picks_up_a_new_deviation_file(tmp_path):
    store = make_store(tmp_path)
    (store / pins.REGISTRATION_DIR / "WP99-new-DEVIATIONS.md").write_bytes(b"new\n")
    names = [f["name"] for f in collect(store)["deviations"]["files"]]
    assert "WP99-new-DEVIATIONS.md" in names and names == sorted(names)


def test_wp17_wordings_are_never_opened_and_the_deviation_file_is_streamed(store, sealed_trap):
    doc = collect(store)
    assert sealed_trap.streamed == ["WP17-wordings-DEVIATIONS.md"]  # opened once, in binary mode, for the stream hash
    wp17 = next(f for f in doc["deviations"]["files"] if f["name"] == "WP17-wordings-DEVIATIONS.md")
    assert wp17["sha256"] == _sha(DEVIATIONS["WP17-wordings-DEVIATIONS.md"])


def test_the_trap_catches_every_read_of_a_sealed_file(store, sealed_trap):
    sealed = store / pins.REGISTRATION_DIR / "WP17-wordings-v1/WP17-wordings-v1.md"
    for read in (sealed.read_bytes, sealed.read_text, lambda: open(sealed, "rb"), lambda: io.open(sealed)):
        with pytest.raises(AssertionError):
            read()
    with pytest.raises(AssertionError):
        (store / pins.REGISTRATION_DIR / "WP17-wordings-DEVIATIONS.md").read_bytes()


def test_a_sealed_file_with_a_wrong_listed_sha_is_still_not_opened(store, sealed_trap):
    sums = _sums({**PLAIN, **SEALED}).replace(_sha(SEALED["WP17-wordings-v1/WP17-wordings-v1.md"]).encode(),
                                              b"0" * 64)
    (store / pins.REGISTRATION_DIR / "SHA256SUMS").write_bytes(sums)
    doc = collect(store)
    assert doc["sha256sums"]["counts"]["skipped_wp17_wordings"] == 2


def test_the_stream_hash_reads_chunks_into_the_hash_only(tmp_path, monkeypatch):
    path = tmp_path / "big.md"
    data = os.urandom(3 * pins._CHUNK + 17)
    path.write_bytes(data)
    assert pins.stream_sha256(path) == (_sha(data), len(data))


def test_a_file_that_changes_while_hashed_stops(tmp_path, monkeypatch):
    path = tmp_path / "x.md"
    path.write_bytes(b"abc")
    real_stat = os.stat
    calls = []

    def growing_stat(p, *args, **kwargs):
        calls.append(p)
        if len(calls) == 2:
            path.write_bytes(b"abcd")
        return real_stat(p, *args, **kwargs)

    monkeypatch.setattr(pins.os, "stat", growing_stat)
    with pytest.raises(ExportError, match="changed while it was hashed"):
        pins.stream_sha256(path)


def test_a_mismatch_stops_and_names_the_file(tmp_path):
    store = make_store(tmp_path)
    (store / pins.REGISTRATION_DIR / "wp1_operators.json").write_bytes(b'{"ops": [1]}\n')
    with pytest.raises(ExportError, match=r"cross-check failed: wp1_operators\.json: listed [0-9a-f]{64}, file"):
        collect(store)


def test_main_writes_nothing_on_a_mismatch(tmp_path, capsys):
    store = make_store(tmp_path)
    (store / pins.REGISTRATION_DIR / "WP1-operators-v1.md").write_bytes(b"edited\n")
    root = make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 1
    assert "WP1-operators-v1.md" in capsys.readouterr().err
    assert not (root / pins.OUTPUT_DIR).exists() and not (root / "data/MANIFEST.json").exists()


def test_an_absent_listed_file_stops_and_is_named(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    (store / pins.REGISTRATION_DIR / "WP2-checks-v1.md").unlink()
    with pytest.raises(ExportError, match=r"cross-check failed: WP2-checks-v1\.md: listed, but no such file"):
        collect(store)
    assert main(["--store", str(store), "--root", str(root)]) == 1
    assert "WP2-checks-v1.md: listed, but no such file" in capsys.readouterr().err
    assert not (root / pins.OUTPUT_DIR).exists() and not (root / "data/MANIFEST.json").exists()


def test_check_fails_when_a_listed_file_goes_missing(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    (store / pins.REGISTRATION_DIR / "wp1_operators.json").unlink()
    capsys.readouterr()
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    assert "wp1_operators.json: listed, but no such file" in capsys.readouterr().err


def test_a_crlf_sums_file_stops_before_any_listed_file_is_opened(store, sealed_trap):
    reg = store / pins.REGISTRATION_DIR
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED}).replace(b"\n", b"\r\n"))
    sealed_trap.opened.clear()
    with pytest.raises(ExportError, match="line 1: carriage return"):
        collect(store)
    assert sealed_trap.opened == ["SHA256SUMS"]


@pytest.mark.parametrize("line, message", [
    (f" {'a' * 64}  a.md", "leading or trailing whitespace"),
    (f"{'a' * 64}  a.md ", "leading or trailing whitespace"),
    (f"{'a' * 64}  a.md\t", "leading or trailing whitespace"),
    (f"{'a' * 64}   a.md", "leading or trailing whitespace in the path"),
    (f"{'a' * 64} * a.md", "leading or trailing whitespace in the path"),
    ("   ", "leading or trailing whitespace"),
])
def test_whitespace_around_a_line_or_its_path_stops(line, message):
    with pytest.raises(ExportError, match=message):
        parse_sums(f"{'b' * 64}  b.md\n{line}\n")


def test_an_empty_line_before_the_end_stops_and_the_final_newline_is_fine():
    with pytest.raises(ExportError, match="line 2: empty line"):
        parse_sums(f"{'a' * 64}  a.md\n\n{'b' * 64}  b.md\n")
    assert parse_sums(f"{'a' * 64}  a.md\n") == parse_sums(f"{'a' * 64}  a.md") == [("a.md", "a" * 64)]
    assert parse_sums("") == []


@pytest.mark.parametrize("rel", [
    "./WP17-wordings-v1/WP17-wordings-v1.md",
    "WP17-wordings-v1/./WP17-wordings-v1.md",
    "WP17-wordings-v1/WP17-wordings-v1.md/.",
    ".",
    "./WP1-operators-v1.md",
    "WP17-wordings-v1/../WP1-operators-v1.md",
])
def test_dot_segments_are_refused_before_anything_is_opened(store, sealed_trap, rel):
    reg = store / pins.REGISTRATION_DIR
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED}) + f"{'c' * 64}  {rel}\n".encode())
    sealed_trap.opened.clear()
    with pytest.raises(ExportError, match="not a plain relative path"):
        collect(store)
    assert sealed_trap.opened == ["SHA256SUMS"]  # nothing listed was opened, nothing hashed


@pytest.mark.parametrize("line, message", [
    ("nothex  a.md", "not '<sha256>  <path>'"),
    (f"{'a' * 64} a.md", "not '<sha256>  <path>'"),
    (f"{'a' * 64}  /abs/a.md", "not a plain relative path"),
    (f"{'a' * 64}  ../a.md", "not a plain relative path"),
    (f"{'a' * 64}  d//a.md", "not a plain relative path"),
])
def test_a_malformed_sums_line_stops(line, message):
    with pytest.raises(ExportError, match=message):
        parse_sums(line + "\n")


def test_a_path_listed_twice_stops():
    with pytest.raises(ExportError, match="listed twice"):
        parse_sums(f"{'a' * 64}  a.md\n{'b' * 64}  a.md\n")


def test_binary_mode_marker_is_accepted():
    assert parse_sums(f"{'a' * 64} *a.md\n") == [("a.md", "a" * 64)]


def test_a_symlink_to_a_sealed_file_is_refused_unread(store, sealed_trap):
    reg = store / pins.REGISTRATION_DIR
    (reg / "alias.md").symlink_to(reg / "WP17-wordings-v1/WP17-wordings-v1.md")
    sums = _sums({**PLAIN, **SEALED}) + f"{'c' * 64}  alias.md\n".encode()
    (reg / "SHA256SUMS").write_bytes(sums)
    with pytest.raises(ExportError, match="alias.md: resolves to a WP17 wordings file"):
        collect(store)


def test_a_hardlink_to_a_sealed_file_is_refused_unread(store, sealed_trap):
    reg = store / pins.REGISTRATION_DIR
    os.link(reg / "WP17-wordings-v2/site-wp17-v2.json", reg / "hard.json")
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED}) + f"{'c' * 64}  hard.json\n".encode())
    with pytest.raises(ExportError, match="hard.json: resolves to a WP17 wordings file"):
        collect(store)


def test_a_deviation_file_hardlinked_to_a_sealed_file_is_refused_unread(store, sealed_trap):
    reg = store / pins.REGISTRATION_DIR
    os.link(reg / "WP17-wordings-v1/WP17-wordings-v1.md", reg / "WP5-x-DEVIATIONS.md")
    with pytest.raises(ExportError, match="WP5-x-DEVIATIONS.md: resolves to a WP17 wordings file"):
        collect(store)


def test_a_symlinked_deviation_file_is_refused(tmp_path):
    store = make_store(tmp_path)
    reg = store / pins.REGISTRATION_DIR
    (reg / "WP6-x-DEVIATIONS.md").symlink_to(reg / "WP2-DEVIATIONS.md")
    with pytest.raises(ExportError, match="a symlink"):
        collect(store)


def test_a_listed_file_outside_the_registration_dir_is_refused(tmp_path):
    store = make_store(tmp_path)
    reg = store / pins.REGISTRATION_DIR
    outside = tmp_path / "outside.md"
    outside.write_bytes(b"x\n")
    (reg / "out.md").symlink_to(outside)
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED, "out.md": b"x\n"}))
    with pytest.raises(ExportError, match="resolves outside"):
        collect(store)


def test_main_is_deterministic_and_registers_the_manifest(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    path = root / pins.OUTPUT_DIR / pins.OUTPUT_NAME
    first = path.read_bytes()
    assert first.decode() == pins.dump(collect(store))
    assert main(["--store", str(store), "--root", str(root)]) == 0
    assert path.read_bytes() == first
    entry = json.loads((root / "data/MANIFEST.json").read_text())["files"]["data/v4/registration_pins/pins.json"]
    assert entry == {"sha256": sha256_file(path), "repo": pins.REPO_SLUG, "ref": pins.REF,
                     "original_path": f"{store}/v4/registration/", "exporter": pins.EXPORTER}
    assert verify_manifest(root / "data/MANIFEST.json", root) == []
    assert "5 SHA256SUMS entries (3 verified, 2 WP17 wordings skipped, 0 absent), 3 deviation files" in \
        capsys.readouterr().out


def test_check_passes_on_equal(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    before = (root / "data/MANIFEST.json").read_bytes()
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 0
    assert "0 differences" in capsys.readouterr().out
    assert (root / "data/MANIFEST.json").read_bytes() == before


def test_check_names_each_difference_and_writes_nothing(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    path = root / pins.OUTPUT_DIR / pins.OUTPUT_NAME
    committed = path.read_bytes()
    reg = store / pins.REGISTRATION_DIR
    with open(reg / "WP2-DEVIATIONS.md", "ab") as handle:  # an append to a deviation file
        handle.write(b"D2\n")
    (reg / "WP8-new-DEVIATIONS.md").write_bytes(b"new\n")
    capsys.readouterr()
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    out = capsys.readouterr().out
    old = len(DEVIATIONS["WP2-DEVIATIONS.md"])
    assert f"DIFF deviations.files.WP2-DEVIATIONS.md.bytes: committed {old}, now {old + 3}" in out
    assert "DIFF deviations.files.WP2-DEVIATIONS.md.sha256: committed" in out
    assert "DIFF deviations.files.WP8-new-DEVIATIONS.md: new (not in the committed file)" in out
    assert "3 differences" in out
    assert path.read_bytes() == committed


def test_check_names_a_changed_sums_file(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    reg = store / pins.REGISTRATION_DIR
    (reg / "WP4-before.md").write_bytes(b"# WP4\n")
    (reg / "SHA256SUMS").write_bytes(_sums({**PLAIN, **SEALED, "WP4-before.md": b"# WP4\n"}))
    capsys.readouterr()
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    out = capsys.readouterr().out
    assert "DIFF sha256sums.sha256: committed" in out and "DIFF sha256sums.bytes: committed" in out
    assert "DIFF sha256sums.entries.v4/registration/WP4-before.md: new (not in the committed file)" in out
    assert "DIFF sha256sums.counts.listed: committed 5, now 6" in out


def test_check_fails_on_a_mismatch_in_the_store(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    (store / pins.REGISTRATION_DIR / "wp1_operators.json").write_bytes(b"{}\n")
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    assert "wp1_operators.json: listed" in capsys.readouterr().err


def test_check_without_a_committed_file_fails(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_check_flags_a_non_canonical_committed_file(tmp_path, capsys):
    store, root = make_store(tmp_path), make_root(tmp_path)
    assert main(["--store", str(store), "--root", str(root)]) == 0
    path = root / pins.OUTPUT_DIR / pins.OUTPUT_NAME
    path.write_text(json.dumps(json.loads(path.read_text())))
    assert main(["--store", str(store), "--root", str(root), "--check"]) == 1
    assert "canonical form" in capsys.readouterr().out


def test_differences_matches_list_entries_by_name_and_reports_order():
    a = {"files": [{"name": "A", "x": 1}, {"name": "B", "x": 2}]}
    b = {"files": [{"name": "B", "x": 2}, {"name": "A", "x": 1}]}
    assert differences(a, b) == ["files: order differs"]
    assert differences(a, {"files": [{"name": "A", "x": 1}]}) == ["files.B: in the committed file only"]
    assert differences({"k": 1}, {"k": 2}) == ["k: committed 1, now 2"]


def test_the_committed_file_is_registered_and_consistent():
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    text = COMMITTED.read_text(encoding="utf-8")
    assert text == pins.dump(doc)
    manifest = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    entry = manifest[f"{pins.OUTPUT_DIR}/{pins.OUTPUT_NAME}"]
    assert entry["sha256"] == sha256_file(COMMITTED) and entry["exporter"] == pins.EXPORTER
    assert entry["original_path"] == "/mnt/cold/scenelab-isarc27/v4/registration/" and entry["ref"] == pins.REF
    sums = doc["sha256sums"]
    counts = sums["counts"]
    assert counts["absent"] == 0 and counts["listed"] == len(sums["entries"])
    assert counts["listed"] == counts["verified"] + counts["skipped_wp17_wordings"]
    assert all((e["check"] == pins.SKIPPED) == pins.is_wp17_wordings(e["path"].removeprefix("v4/registration/"))
               for e in sums["entries"])
    names = [f["name"] for f in doc["deviations"]["files"]]
    assert names == sorted(names) and "WP17-wordings-DEVIATIONS.md" in names
    assert not any(e["path"].removeprefix("v4/registration/") in names for e in sums["entries"])
    assert "/mnt/" not in text and "/home/" not in text and "scenelab" not in text.lower()
