"""Tests of analysis/export_anon.py (A38).  Private: never exported.

Synthetic only: a throw-away git repo, a throw-away store and synthetic PNG / PDF / zip files.  No test reads the
deferred WP17 files (the real tree is only listed, never read, in ``test_real_allowlist_*``).
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from collections import Counter
from pathlib import Path

import pytest

import analysis.export_anon as ea
from analysis.check_paper import load_rules, scan_text

DENYLIST = ea.DENYLIST_DEFAULT
SYSTEM = "Scene" + "Lab"  # the system name, built so a plain grep of this file is not the planted hit itself


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t", "-c", "commit.gpgsign=false",
           "-c", "tag.gpgsign=false", *args]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def make_repo(root: Path, files: dict[str, bytes]) -> Path:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    for rel, data in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "synthetic")
    return root


def png(*extra_chunks: tuple[bytes, bytes], trailing: bytes = b"") -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    body = chunk(b"IHDR", ihdr) + b"".join(chunk(k, b) for k, b in extra_chunks)
    body += chunk(b"IDAT", zlib.compress(b"\x00\x00")) + chunk(b"IEND", b"")
    return ea.PNG_SIGNATURE + body + trailing


def pdf(metadata: dict[str, str] | None = None) -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    if metadata:
        writer.add_metadata(metadata)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.fixture
def rules() -> ea.ScanRules:
    return ea.scan_rules(DENYLIST)


ALLOW = """\
include analysis/*.py
include tests/**
include data/**
include eval_v4/**
include .python-version
exclude analysis/private.py
exclude data/human/**
withheld data/human/*
deferred eval_v4/constraints/i27-*
closure-drop tests/test_drop.py  imports analysis.private (not shipped)
store REG.md
store-deferred W/sealed.md
"""

SEALED_REPO_TEXT = b'{"wording": "' + SYSTEM.encode() + b' sealed text"}\n'
SEALED_STORE_TEXT = b"sealed " + SYSTEM.encode() + b"\n"


def synthetic(tmp_path: Path, allow: str = ALLOW, extra_files: dict[str, bytes] | None = None):
    files = {
        "analysis/__init__.py": b"",
        "analysis/mod.py": b'ROOT = "/mnt/cold/scenelab-isarc27/x"  # ' + SYSTEM.encode() + b"V3\n",
        "analysis/private.py": b"X = 1\n",
        "tests/test_m.py": b"from analysis.mod import ROOT\n",
        "tests/test_drop.py": b"import analysis.private\n",
        "tests/eval_v4/helper.py": b"Y = 2\n",
        "tests/eval_v4/test_h.py": b"from helper import Y\n",
        "data/a.json": json.dumps({"p": "/home/someone/x", "s": SYSTEM, "tz": "Australia/Sydney"}).encode() + b"\n",
        "data/b.csv": b"k,v\r\nx,/tmp/claude-1000/y\r\n",
        "data/fig.png": png(),
        "data/same.txt": b"nothing to replace\n",
        "data/human/r.csv": b"rater,score\n1,2\n",
        "eval_v4/constraints/i27-s1-w1.json": SEALED_REPO_TEXT,
        ".python-version": b"3.12\n",
    }
    files.update(extra_files or {})
    repo = make_repo(tmp_path / "repo", files)
    store = tmp_path / "store"
    (store / "W").mkdir(parents=True)
    (store / "REG.md").write_bytes("# 注册\n路径 /mnt/cold/scenelab-isarc27/v4 和 AEDT +11:00\n".encode())
    (store / "W/sealed.md").write_bytes(SEALED_STORE_TEXT)
    allowlist = tmp_path / "allow.txt"
    allowlist.write_text(allow, encoding="utf-8")
    return repo, store, allowlist, files


# the real repo globs of DEFERRED_UNTIL_FREEZE, and the synthetic store's sealed file
SYN_DEFERRED = tuple(e for e in ea.DEFERRED_UNTIL_FREEZE if e[0] == "repo") + (("store", "W/sealed.md"),)


def run_export(tmp_path: Path, repo: Path, store: Path, allowlist: Path, out: str = "out", **kwargs):
    logs: list[str] = []
    kwargs.setdefault("deferred_set", SYN_DEFERRED)
    result = ea.export(repo, tmp_path / out, store, allowlist, DENYLIST, log=logs.append, **kwargs)
    return result, logs


# --------------------------------------------------------------------------------------------------- table


def test_table_samples_and_order():
    ea.check_order(ea.TABLE)
    ids = [e.id for e in ea.TABLE]
    assert len(ids) == len(set(ids))
    swapped = list(ea.TABLE)
    i, j = ids.index("E12"), ids.index("E14")
    swapped[i], swapped[j] = swapped[j], swapped[i]
    with pytest.raises(ea.ExportError, match="table order"):
        ea.check_order(swapped)


def test_longest_first():
    acct = ea._ACCT
    cases = {
        f"/home/{acct}/Dev/projects/{SYSTEM}_ISARC2027-video": "<new-repo>-video",
        f"/home/{acct}/Dev/projects/{SYSTEM}-isarc27-redress": "<old-repo>-redress",
        f"/home/{acct}/.local/state/x": "<path>/.local/state/x",
        "/mnt/cold/scenelab-isarc27/v4/x": "<path>/v4/x",
        "/mnt/fast/scenelab-isarc27/lane-a/tmp": "<path>/lane-a/tmp",
        "/mnt/cold/scenelab-mirror/postgres/x.dump": "<path>/postgres/x.dump",
        "/data/scenelab-stage31/runs/benchmark": "<path>/runs/benchmark",
        "~/.cache/isarc27-wp4/rc3": "<path>/isarc27-wp4/rc3",
        "-" + SYSTEM[0].lower() + SYSTEM[1:] + "Seed": "-anonSysSeed",
        f"s2164908/{SYSTEM}_Prototype": "<old-repo>",
        f"https://github.com/s2164908/{SYSTEM}_Prototype.git": "<removed>",
        f"Assets/{SYSTEM}V3/Runtime": "Assets/AnonSysV3/Runtime",
        "x@uni.qorrin.edu.au": "<removed>",
        "~/Dev/projects/" + SYSTEM + "-isarc27": "<path>/Dev/projects/<old-repo>",
        "naive_tz=\"Australia/Sydney\"": "naive_tz=\"<tz>\"",
        "/tmp/claude-1000/gen": "<tmp>/gen",
        "isarc27-gdrive:folder": "<drive>:folder",
        '"/home/" not in': '"<path>/" not in',
    }
    for text, expected in cases.items():
        assert ea.apply_table(text, ea.TABLE)[0] == expected


def test_idempotence_on_samples():
    for entry in ea.TABLE:
        for sample in entry.samples:
            once = ea.apply_table(sample, ea.TABLE)[0]
            assert ea.apply_table(once, ea.TABLE)[0] == once


def test_every_denylist_rule_sample_is_cleaned_by_the_table():
    rules = load_rules(DENYLIST)
    re_samples = {r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}": "someone@example.org"}
    assert rules
    for label, pattern, _pdf in rules:
        if label.startswith("re:"):
            sample = re_samples[label[3:]]
        else:
            sample = label.split('"', 1)[1].rsplit('"', 1)[0]
        assert scan_text(sample, "s", [(label, pattern, False)]), label
        cleaned = ea.apply_table(sample, ea.TABLE)[0]
        assert not scan_text(cleaned, "s", [(label, pattern, False)]), label
    for rule_id, pattern in ea.EXTRA_SCAN_RULES:
        if rule_id == "x:sydney":
            continue  # a bare city name is not replaced: the scan fails on it
        for sample in (SYSTEM, SYSTEM.lower(), SYSTEM.upper(), "/home/x/", "/home/"):
            cleaned = ea.apply_table(sample, ea.TABLE)[0]
            assert not scan_text(cleaned, "s", [(f"re:{pattern}", ea.re.compile(pattern, ea.re.I), False)])


# --------------------------------------------------------------------------------------------------- scan


def _ids(hits):
    return {h.rule for h in hits}


def test_scan_text_rule_ids_and_offsets(rules):
    text = "ok\n" + SYSTEM + " x"
    hits = ea.scan_bytes("a.py", text.encode(), rules)
    assert {"x:scenelab", "x:scene-lab"} <= _ids(hits)
    assert "deny:L21" in _ids(hits)  # the pdf: rule runs as a plain rule on the bundle
    assert {h.offset for h in hits if h.rule == "x:scenelab"} == {3}
    for hit in hits:  # rule id, path, offset and where only
        assert ea.re.fullmatch(r"HIT [a-z]+:[\w-]+ a\.py @-?\d+ \(\w+\)", hit.line())


def test_scan_reports_no_matched_text_for_a_regex_rule(rules):
    hits = ea.scan_bytes("a.md", "mail someone@example.org\n".encode(), rules)
    assert hits and all("example" not in h.line() for h in hits)
    assert hits[0].offset == len("mail ")


def test_scan_offset_after_collapse(rules):
    hits = ea.scan_bytes("a.md", "é University\n  of   Qorrin".encode(), rules)
    deny = [h for h in hits if h.rule == "deny:L13"]
    assert deny and deny[0].offset == len("é ".encode())


def test_scan_json_escapes(rules):
    raw = b'{"k": "Scene\\u004cab"}\n'
    assert SYSTEM.encode() not in raw
    hits = ea.scan_bytes("d.json", raw, rules)
    assert any(h.where == "json" and h.rule == "x:scenelab" for h in hits)
    jsonl = b'{"a": 1}\n{"k": "\\u002fhome\\u002fx"}\n'
    assert any(h.where == "json" and h.rule == "x:home" for h in ea.scan_bytes("d.jsonl", jsonl, rules))
    assert "x:json-invalid" in _ids(ea.scan_bytes("d.json", b"{oops", rules))


def test_scan_tex_untex(rules):
    raw = b"\\textbf{Scene\\_Lab}"
    hits = ea.scan_bytes("f.tikz", raw, rules)
    assert any(h.where == "untex" and h.rule == "x:scene-lab" for h in hits)
    assert not [h for h in hits if h.where == "text"]


def test_scan_names(rules):
    assert "x:scenelab" in _ids(ea.scan_name(f"data/{SYSTEM}V3/x.json", rules))
    assert "x:scenelab" in _ids(ea.scan_name(f"data/x_{SYSTEM.lower()}.json", rules))
    assert "x:non-ascii-name" in _ids(ea.scan_name("data/文件.json", rules))
    assert not ea.scan_name("data/clean.json", rules)


def test_scan_unknown_type_and_non_utf8(rules):
    assert "x:type" in _ids(ea.scan_bytes("a.bin", b"\0", rules))
    assert "x:not-utf8" in _ids(ea.scan_bytes("a.txt", b"\xff\xfe", rules))


def test_scan_png(rules):
    assert ea.scan_bytes("f.png", png(), rules) == []
    text = b"Author\0" + SYSTEM.encode()
    hits = ea.scan_bytes("f.png", png((b"tEXt", text)), rules)
    assert "png:chunk-tEXt" in _ids(hits) and "x:scenelab" in _ids(hits)
    ztxt = b"Comment\0\0" + zlib.compress(SYSTEM.encode())
    hits = ea.scan_bytes("f.png", png((b"zTXt", ztxt)), rules)
    assert "png:chunk-zTXt" in _ids(hits) and "x:scenelab" in _ids(hits)
    itxt = b"Comment\0\0\0en\0\0" + SYSTEM.encode()
    hits = ea.scan_bytes("f.png", png((b"iTXt", itxt)), rules)
    assert "png:chunk-iTXt" in _ids(hits) and "x:scenelab" in _ids(hits)
    for kind in (b"eXIf", b"tIME", b"iCCP", b"prVt"):
        assert f"png:chunk-{kind.decode()}" in _ids(ea.scan_bytes("f.png", png((kind, b"1234567")), rules))
    hits = ea.scan_bytes("f.png", png(trailing=b"tail " + SYSTEM.encode()), rules)
    assert "png:after-iend" in _ids(hits) and "x:scenelab" in _ids(hits)
    assert "png:malformed" in _ids(ea.scan_bytes("f.png", b"not a png", rules))
    broken = bytearray(png())
    broken[-1] ^= 0xFF  # IEND crc
    assert "png:bad-crc" in _ids(ea.scan_bytes("f.png", bytes(broken), rules))


def test_scan_pdf_through_check_paper(rules):
    assert ea.scan_bytes("s.pdf", pdf(), rules) == []
    deny = load_rules(DENYLIST)
    name_label = next(label for label, _p, _f in deny if " " in label and not label.startswith(("re:", "pdf:")))
    name = name_label.strip('"')
    hits = ea.scan_bytes("s.pdf", pdf({"/Author": name}), rules)
    assert any(h.where == "pdf:check_paper" for h in hits)
    assert all(name.lower() not in h.line().lower() for h in hits)
    hits = ea.scan_bytes("s.pdf", pdf({"/Producer": SYSTEM + " 1.0"}), rules)  # a key check_paper does not read
    assert any(h.where == "pdf:info" and h.rule == "x:scenelab" for h in hits)
    assert "pdf:unreadable" in _ids(ea.scan_bytes("s.pdf", b"%PDF-1.4 broken", rules))


def _zip(members: list[tuple[str, bytes]], comment: bytes = b"", date=ea.ZIP_DATE, extra: bytes = b"",
         member_comment: bytes = b"") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in members:
            info = zipfile.ZipInfo(name, date_time=date)
            info.extra = extra
            info.comment = member_comment
            archive.writestr(info, data)
        archive.comment = comment
    return buf.getvalue()


def test_scan_zip(rules):
    assert ea.scan_bytes("b.zip", _zip([("anon/a.txt", b"ok\n")]), rules) == []
    assert "x:scenelab" in _ids(ea.scan_bytes("b.zip", _zip([(f"anon/{SYSTEM}.txt", b"ok\n")]), rules))
    hits = ea.scan_bytes("b.zip", _zip([("anon/a.txt", b"ok\n")], comment=SYSTEM.encode()), rules)
    assert {"zip:comment", "x:scenelab"} <= _ids(hits)
    hits = ea.scan_bytes("b.zip", _zip([("anon/a.txt", b"ok\n")], member_comment=SYSTEM.encode()), rules)
    assert {"zip:member-comment", "x:scenelab"} <= _ids(hits)
    extra = struct.pack("<HH", 0xCAFE, 8) + SYSTEM.encode()
    hits = ea.scan_bytes("b.zip", _zip([("anon/a.txt", b"ok\n")], extra=extra), rules)
    assert {"zip:extra", "zip:extra-local", "x:scenelab"} <= _ids(hits)
    assert "zip:timestamp" in _ids(ea.scan_bytes("b.zip", _zip([("anon/a.txt", b"ok\n")], date=(2026, 11, 19, 1, 2, 4)),
                                                 rules))
    assert "zip:order" in _ids(ea.scan_bytes("b.zip", _zip([("anon/b", b""), ("anon/a", b"")]), rules))
    hits = ea.scan_bytes("b.zip", _zip([("anon/x.md", SYSTEM.encode())]), rules)
    assert any(h.rule == "x:scenelab" and h.path == "b.zip!anon/x.md" for h in hits)
    nested = _zip([("anon/inner.zip", _zip([("anon/x.md", SYSTEM.encode())]))])
    assert "x:scenelab" in _ids(ea.scan_bytes("b.zip", nested, rules))
    assert "zip:malformed" in _ids(ea.scan_bytes("b.zip", b"PK nope", rules))


def test_extra_scan_rules_sydney_and_home(rules):
    assert "x:sydney" in _ids(ea.scan_bytes("a.md", b"in SYDNEY time", rules))
    assert "x:home" in _ids(ea.scan_bytes("a.md", b"cd /home/", rules))


# --------------------------------------------------------------------------------------------------- allow-list


def test_glob_regex():
    assert ea.glob_regex("a/*.py").match("a/b.py") and not ea.glob_regex("a/*.py").match("a/c/b.py")
    assert ea.glob_regex("a/**").match("a/c/b.py")
    assert ea.glob_regex("a/**/b.py").match("a/b.py") and ea.glob_regex("a/**/b.py").match("a/x/y/b.py")
    assert ea.glob_regex("f?.png").match("f2.png") and not ea.glob_regex("f?.png").match("f22.png")


def test_parse_allowlist_errors():
    with pytest.raises(ea.ExportError, match="needs a reason"):
        ea.parse_allowlist("excluded tests/x.py\n")
    with pytest.raises(ea.ExportError, match="exact canonical relative path"):
        ea.parse_allowlist("store ../x\n")
    with pytest.raises(ea.ExportError, match="directive"):
        ea.parse_allowlist("ship x\n")
    allow = ea.parse_allowlist("include a/**   # comment\n# full comment\nexcluded a/b.py  why not\n")
    assert allow.include == ["a/**"] and allow.excluded == {"a/b.py": "why not"}


def test_select_stale_lines():
    allow = ea.parse_allowlist("include a/*\nexclude z/*\n")
    with pytest.raises(ea.ExportError, match="matches no tracked file"):
        ea.select(["a/x"], allow)
    allow = ea.parse_allowlist("include a/*\nexcluded a/y  gone\n")
    with pytest.raises(ea.ExportError, match="not a tracked file"):
        ea.select(["a/x"], allow)


# --------------------------------------------------------------------------------------------------- export


def test_export_end_to_end(tmp_path):
    repo, store, allowlist, files = synthetic(tmp_path)
    result, logs = run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    shipped = {e["path"] for e in result.files}
    assert "analysis/private.py" not in shipped and "tests/test_drop.py" not in shipped
    assert "data/human/r.csv" not in shipped
    assert "eval_v4/constraints/i27-s1-w1.json" not in shipped
    assert "registration/REG.md" in shipped and "registration/W/sealed.md" not in shipped
    assert (anon / "analysis/mod.py").read_text() == 'ROOT = "<path>/x"  # AnonSysV3\n'
    assert (anon / "data/b.csv").read_bytes() == b"k,v\r\nx,<tmp>/y\r\n"  # CRLF kept
    assert json.loads((anon / "data/a.json").read_text()) == {"p": "<path>/x", "s": "AnonSys", "tz": "<tz>"}
    assert (anon / "data/fig.png").read_bytes() == files["data/fig.png"]
    # PM R426 (a) (replacing R332 (4)): the registration entries, with the translations' stand-ins
    assert (anon / "registration/REG.md").read_text() == "# 注册\n路径 <path>/v4 和 (local time) (local time)\n"
    assert result.counts["rewritten"] == 4  # mod.py, a.json, b.csv, REG.md
    assert result.counts["binary_copied"] == 1
    assert result.counts["deferred"] == 2 and result.counts["withheld"] == 1
    assert result.hits["E15"] == 1 and result.hits["E25"] == 2  # REG.md's root: the registration entry G06
    assert "G06" not in result.hits  # the registration entries are counted apart
    assert result.registration_hits == {"G06": 1, "G04": 1, "G05b": 1}
    reg = next(e for e in result.files if e["path"] == "registration/REG.md")
    assert reg["registration_hits"] == {"G04": 1, "G05b": 1, "G06": 1} and "G06" not in reg["table_hits"]
    assert result.scan == {"tree": 0, "zip": 0, "unzip": 0}
    assert any("closure drop (reviewed): tests/test_drop.py" in line for line in logs)


def test_source_sha256_traces_the_original_bytes(tmp_path):
    repo, store, allowlist, files = synthetic(tmp_path)
    result, _ = run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    for entry in result.files:
        if entry["origin"] == "generated":
            continue
        original = files[entry["path"]] if entry["origin"] == "repo" else (
            store / entry["path"].removeprefix("registration/")).read_bytes()
        assert entry["source_sha256"] == _sha(original)
        assert entry["sha256"] == _sha((anon / entry["path"]).read_bytes())
        assert (entry["sha256"] == entry["source_sha256"]) == (original == (anon / entry["path"]).read_bytes())
    assert result.withheld[0]["source_sha256"] == _sha(files["data/human/r.csv"])
    reg = next(e for e in result.files if e["path"] == "registration/REG.md")
    assert reg["source_path"] == "<path>/v4/registration/REG.md"


def test_deferred_set_is_hashed_never_read(tmp_path, monkeypatch):
    repo, store, allowlist, files = synthetic(tmp_path)
    tree = ea.ls_tree(repo)
    sealed_oid = tree["eval_v4/constraints/i27-s1-w1.json"].oid
    real_read_blobs = ea.read_blobs

    def guarded_read_blobs(repo_, blobs):
        assert sealed_oid not in {b.oid for b in blobs}, "a deferred blob was read"
        return real_read_blobs(repo_, blobs)

    real_read_bytes = Path.read_bytes

    def guarded_read_bytes(self):
        assert self.name != "sealed.md", "a deferred store file was read"
        return real_read_bytes(self)

    monkeypatch.setattr(ea, "read_blobs", guarded_read_blobs)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    result, _ = run_export(tmp_path, repo, store, allowlist)
    deferred = {e["source_path"]: e for e in result.deferred}
    assert deferred["eval_v4/constraints/i27-s1-w1.json"]["source_sha256"] == _sha(SEALED_REPO_TEXT)
    assert deferred["<path>/v4/registration/W/sealed.md"]["source_sha256"] == _sha(SEALED_STORE_TEXT)


def test_include_deferred_refuses_without_the_tag(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path)

    def no_listing(*_args):
        raise AssertionError("the tree was listed before the guard")

    with monkeypatch.context() as m:
        m.setattr(ea, "ls_tree", no_listing)
        with pytest.raises(ea.ExportError, match="refused"):
            run_export(tmp_path, repo, store, allowlist, include_deferred=True)
        _git(repo, "tag", "evidence-freeze-draft")
        with pytest.raises(ea.ExportError, match="refused"):
            run_export(tmp_path, repo, store, allowlist, include_deferred=True)
    _git(repo, "tag", "evidence-freeze", "HEAD~0")
    (repo / "later.txt").write_text("x")
    _git(repo, "add", "later.txt")
    _git(repo, "commit", "-q", "-m", "after the freeze")
    with pytest.raises(ea.ExportError, match="refused"):  # HEAD moved past the tag
        run_export(tmp_path, repo, store, allowlist, include_deferred=True)
    _git(repo, "reset", "-q", "--hard", "evidence-freeze")
    # with the tag, the deferred files are read and go through the table and the scan
    result, _ = run_export(tmp_path, repo, store, allowlist, include_deferred=True)
    shipped = {e["path"] for e in result.files}
    assert {"eval_v4/constraints/i27-s1-w1.json", "registration/W/sealed.md"} <= shipped
    assert result.deferred == []
    assert "sealed the system" in (tmp_path / "out/anon/registration/W/sealed.md").read_text()  # a registration file


def test_extra_terms(tmp_path):
    terms = ea.parse_extra_terms("# private\nAcme Lab\nacme\tCOMPANY\n\n  # more\nfoo-bar\n")
    assert [(t.literal, t.replacement) for t in terms] == [("Acme Lab", "<removed>"), ("acme", "COMPANY"),
                                                           ("foo-bar", "<removed>")]
    merged = ea.merge_extra_terms(ea.TABLE, terms)
    ids = [e.id for e in merged]
    assert ids.index("T002") < ids.index("T003")  # longest first: "Acme Lab" (line 2) before "acme" (line 3)
    assert ea.apply_table("Acme Lab and acme", merged)[0] == "<removed> and COMPANY"
    # a term inside a table entry's match goes after that entry
    merged = ea.merge_extra_terms(ea.TABLE, ea.parse_extra_terms("isarc27\n"))
    ids = [e.id for e in merged]
    assert ids.index("T001") > ids.index("E15")
    assert ea.apply_table("/mnt/cold/scenelab-isarc27/x isarc27", merged)[0] == "<path>/x <removed>"
    # the terms join the scan
    rules = ea.scan_rules(DENYLIST, terms)
    assert "term:L2" in _ids(ea.scan_bytes("a.md", b"ACME  lab", rules))
    # and the export
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={"data/c.txt": b"Acme Lab\n"})
    extra = tmp_path / "terms.txt"
    extra.write_text("Acme Lab\n", encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, extra_terms=extra)
    assert (tmp_path / "out/anon/data/c.txt").read_text() == "<removed>\n"
    assert result.hits["T001"] == 1
    with pytest.raises(ea.ExportError, match="empty replacement"):
        ea.parse_extra_terms("x\t\n")


def test_export_checks_idempotence(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={"data/c.txt": b"abc\n"})
    extra = tmp_path / "terms.txt"
    extra.write_text("abc\tabcabc\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="idempotent"):
        run_export(tmp_path, repo, store, allowlist, extra_terms=extra)


def test_export_fails_on_a_scan_hit(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={"data/c.txt": b"Sydney time\n"})
    with pytest.raises(ea.ExportError, match="scan: 3 hits"):
        run_export(tmp_path, repo, store, allowlist)


def test_reviewed_exclusion_list(tmp_path):
    allow = ALLOW + "excluded tests/test_m.py  fails on logic after the replacement\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow)
    result, _ = run_export(tmp_path, repo, store, allowlist)
    assert result.excluded == {"tests/test_m.py": "fails on logic after the replacement"}
    assert "tests/test_m.py" not in {e["path"] for e in result.files}
    assert result.counts["excluded_reviewed"] == 1
    # a stale line fails
    allowlist.write_text(ALLOW + "excluded tests/gone.py  stale\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="not a tracked file"):
        run_export(tmp_path, repo, store, allowlist, out="out2")


def test_closure_drops_must_be_reviewed(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW.replace("closure-drop tests/test_drop.py", "#"))
    with pytest.raises(ea.ExportError, match="unreviewed drops \\['tests/test_drop.py'\\]"):
        run_export(tmp_path, repo, store, allowlist)
    allowlist.write_text(ALLOW + "closure-drop tests/test_m.py  stale\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="no longer drop \\['tests/test_m.py'\\]"):
        run_export(tmp_path, repo, store, allowlist)


def test_manifest_shape_and_sums(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    manifest = json.loads((anon / "MANIFEST.anon.json").read_text())
    assert set(manifest) == {"schema", "source_tree", "table_sha256", "registration_table_sha256", "deferred_included",
                             "files", "deferred", "withheld"}
    assert manifest["registration_table_sha256"] == ea.registration_table_sha256(ea.REGISTRATION_TABLE)
    assert manifest["schema"] == "anon-export-v1"
    assert manifest["source_tree"] == _git(repo, "rev-parse", "HEAD^{tree}").strip()
    assert manifest["table_sha256"] == ea.table_sha256(ea.TABLE)
    paths = [e["path"] for e in manifest["files"]]
    assert paths == sorted(paths) and "README.md" in paths
    for entry in manifest["files"]:
        assert set(entry) - {"path_table_hits", "registration_hits", "replacement", "verbatim"} == {"path", "sha256", "bytes", "origin", "source_path",
                                                    "source_sha256", "table_hits"}
        assert entry["origin"] in ("repo", "store", "generated")
    for entry in manifest["deferred"]:
        assert set(entry) == {"origin", "source_path", "source_sha256"}
    assert manifest["withheld"] == [{"origin": "repo", "reason": "withheld", "source_path": "data/human/r.csv",
                                     "source_sha256": _sha(b"rater,score\n1,2\n")}]
    sums = (anon / "SHA256SUMS").read_text().splitlines()
    named = [line.split("  ", 1)[1] for line in sums]
    assert named == sorted(paths + ["MANIFEST.anon.json"])
    for line in sums:
        digest, rel = line.split("  ", 1)
        assert _sha((anon / rel).read_bytes()) == digest
    readme = (anon / "README.md").read_text()
    assert "authors' working language" in readme and "source_sha256" in readme and "2 files are listed under `deferred`" in readme


def test_deterministic_zip(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    first, _ = run_export(tmp_path, repo, store, allowlist, out="a")
    second, _ = run_export(tmp_path, repo, store, allowlist, out="b")
    data = (tmp_path / "a/anon.zip").read_bytes()
    assert data == (tmp_path / "b/anon.zip").read_bytes() and first.zip_sha256 == second.zip_sha256
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        assert archive.comment == b""
    names = [i.filename for i in infos]
    assert names == sorted(names) and all(n.startswith("anon/") for n in names)
    assert "anon/SHA256SUMS" in names and "anon/MANIFEST.anon.json" in names
    for info in infos:
        assert info.date_time == ea.ZIP_DATE and info.extra == b"" and info.comment == b""
        assert info.external_attr == ea.ZIP_MODE << 16 and info.create_system == 3
    assert ea.scan_zip("anon.zip", data, ea.scan_rules(DENYLIST)) == []


def test_check_cli(tmp_path, capsys):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    assert ea.main(["--check", str(tmp_path / "out/anon"), str(tmp_path / "out/anon.zip")]) == 0
    bad = tmp_path / "bad.md"
    bad.write_text("SYDNEY\n")
    assert ea.main(["--check", str(bad)]) == 1
    out = capsys.readouterr().out
    assert "HIT x:sydney bad.md @0 (text)" in out and "SYDNEY" not in out


def _failure(exception="AssertionError", locations=(7,), text="", evidence=None):
    return ea.Failure("tests/test_x.py::test_y", "tests/test_x.py", "failure", exception, locations, text,
                      text if evidence is None else evidence)


def test_classify_failure_rule():
    pins = {"a" * 64: "data/x.json (original)"}
    assert ea.classify_failure(_failure(), _failure(), pins)[0] == "missing-input"
    category, rule = ea.classify_failure(_failure(), _failure("KeyError"), pins)
    assert category == "replacement" and "fails differently" in rule
    assert ea.classify_failure(_failure(), _failure(locations=(9,)), pins)[0] == "replacement"
    category, rule = ea.classify_failure(_failure(text="E  - " + "a" * 64), None, pins)
    assert category == "stale-pin" and "data/x.json (original)" in rule
    assert ea.classify_failure(_failure(text="E  - " + "b" * 64), None, pins)[0] == "replacement"  # not a known pin
    # no word regexes: a "not found" or "unhashable" message decides nothing
    assert ea.classify_failure(_failure("LookupError", text="LookupError: x not found"), None, pins)[0] == "replacement"
    assert ea.classify_failure(_failure("TypeError", text="TypeError: unhashable type"), None, pins)[0] == "replacement"
    # M9: a pinned hex only in a --showlocals line or a source line does not count
    locals_only = _failure(text="pin = '" + "a" * 64 + "'\nE   assert 1 == 2", evidence="E   assert 1 == 2")
    assert ea.classify_failure(locals_only, None, pins)[0] == "replacement"


def _bundle_files(extra: dict[str, bytes]) -> dict[str, bytes]:
    files = {
        "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\ntestpaths = [\"tests\"]\n",
        "tests/test_ok.py": b"def test_ok():\n    assert True\n",
        "tests/test_missing.py": b"def test_missing():\n    assert {}['k']\n",  # fails in both copies
        "tests/test_space.py": (b"import pytest\n\n@pytest.mark.parametrize('p', ['a b'])\n"
                                b"def test_space(p):\n    open('data/withheld.csv')\n"),
        "tests/test_cls.py": (b"class TestA:\n    def test_same(self):\n        assert 0\n"
                              b"class TestB:\n    def test_same(self):\n        assert 0\n"),
        "tests/test_coll.py": b"import not_a_module_here\n",
    }
    files.update(extra)
    return files


def test_bundle_tests_differential_run(tmp_path):
    pin_orig, pin_new = "c" * 64, "d" * 64
    exported = _bundle_files({
        "tests/test_localpin.py": f"def test_localpin():\n    pin = '{pin_orig}'\n    assert 1 == 2\n".encode(),
        "tests/test_logic.py": b"def test_logic():\n    assert '<tz>' == 'Australia' + '/Sydney'\n",
        "tests/test_pin.py": f"def test_pin():\n    got = '{pin_new}'\n    assert got == '{pin_orig}'\n".encode(),
    })
    unreplaced = _bundle_files({
        "tests/test_localpin.py": b"def test_localpin():\n    assert True\n",
        "tests/test_logic.py": b"def test_logic():\n    assert 'Australia/Sydney' == 'Australia' + '/Sydney'\n",
        "tests/test_pin.py": b"def test_pin():\n    assert True\n",
    })
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    pins = {pin_orig: "data/x.json (original)", pin_new: "data/x.json (exported)"}
    failures = ea.run_bundle_tests(exported, unreplaced, ea.TABLE, scratch, pins, tmp_path / "logs")
    assert failures["tests/test_missing.py::test_missing"]["category"] == "missing-input"
    assert failures["tests/test_space.py::test_space[a b]"]["category"] == "missing-input"  # an id with a space
    assert failures["tests/test_cls.py::TestA::test_same"]["category"] == "missing-input"
    assert failures["tests/test_cls.py::TestB::test_same"]["category"] == "missing-input"
    assert failures["tests/test_coll.py"]["category"] == "missing-input"  # a collection error
    assert failures["tests/test_logic.py::test_logic"]["category"] == "replacement"
    assert failures["tests/test_pin.py::test_pin"]["category"] == "stale-pin"
    assert failures["tests/test_localpin.py::test_localpin"]["category"] == "replacement"  # hex only in locals (M9)
    assert failures["tests/test_pin.py::test_pin"]["changed_files_named"] == []
    assert "tests/test_ok.py::test_ok" not in failures
    assert all(f["rule"] for f in failures.values())


def test_changed_files_named_keeps_byte_identical_copies(tmp_path):
    files = {"pyproject.toml": b"[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
             "tests/test_b.py": b"def test_b():\n    raise ValueError('data/b/x.json: refused')\n"}
    clean = dict(files)
    clean["tests/test_b.py"] = b"def test_b():\n    assert True\n"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    pins = {"e" * 64: "data/a/x.json (original) / data/b/x.json (original)"}  # two copies, one hash
    failures = ea.run_bundle_tests(files, clean, ea.TABLE, scratch, pins, tmp_path / "logs")
    assert failures["tests/test_b.py::test_b"]["changed_files_named"] == ["data/b/x.json"]


def test_names_path_is_a_whole_token():
    assert ea.names_path("x README.md: refused", "README.md")
    assert not ea.names_path("eval_v4/README.md: refused", "README.md")
    assert not ea.names_path("data/x.json.bak missing", "data/x.json")
    assert ea.names_path("'data/x.json: the copy'", "data/x.json")
    assert ea.names_path("refused data/x.json.", "data/x.json")
    assert not ea.names_path("mydata/x.json", "data/x.json")


_BRAKECAL = "data/v4/wp8_frozen/brakecal.results.json"


def _basename_check(evidence: str, path: str = _BRAKECAL) -> list[str]:
    """``check_reviewed`` on one @LINE reviewed failure whose basename is unique among the changed files."""
    node = "tests/test_wp8.py::test_cal"
    failures = {node: {"category": "replacement", "rule": "r", "exception": "ValueError", "lines": [12],
                       "changed_files_named": [], "evidence": evidence}}
    reviewed = {node: ea.ReviewedFailure(node, path, "ValueError", 12, "stale pin")}
    return ea.check_reviewed(failures, reviewed, {path, "data/v4/wp8_frozen/speed.results.json"})


def test_basename_check_accepts_the_full_repo_path():
    """M15: the entry's full repo-relative path names the file at least as well as its basename."""
    assert _basename_check(f"ValueError: refused {_BRAKECAL}: sha256 mismatch") == []
    assert _basename_check("ValueError: refused brakecal.results.json: sha256 mismatch") == []


@pytest.mark.parametrize("evidence", [
    "ValueError: refused other/brakecal.results.json",  # the basename under an unrelated directory
    f"ValueError: refused /scratch/copy/{_BRAKECAL}",  # a prefixed path: not resolved to the repo file (A44)
    f"ValueError: refused ./{_BRAKECAL}",  # relative to an unknown working directory (A44)
    "ValueError: refused data/v4/wp8_frozen/brakecal.results.json.bak",
])
def test_basename_check_refuses_a_prefixed_or_unrelated_path(evidence):
    assert _basename_check(evidence) == [
        "tests/test_wp8.py::test_cal: the failure does not name brakecal.results.json"]


@pytest.mark.parametrize("evidence", [
    # pytest >= 8: pytest.raises(match=...), ExceptionInfo.match (the junit message, then the E lines)
    ("AssertionError: Regex pattern did not match.\n  Expected regex: 'brakecal.results.json'\n"
     "  Actual message: 'speed.results.json: refused'\n"
     "E       AssertionError: Regex pattern did not match.\n"
     "E         Expected regex: 'brakecal.results.json'\n"
     "E         Actual message: 'speed.results.json: refused'"),
    # the full path in the expected pattern only
    (f"AssertionError: Regex pattern did not match.\n  Expected regex: '{_BRAKECAL}'\n"
     "  Actual message: 'speed.results.json: refused'"),
    # pytest.warns(match=...), and ExceptionInfo.match in pytest <= 7 ("Regex:" / "Input:")
    ("Failed: Regex pattern did not match any of the 1 warnings emitted.\n Regex: 'brakecal.results.json'\n"
     " Emitted warnings: [UserWarning('speed.results.json: refused')].\n"
     "E        Regex: 'brakecal.results.json'"),
    ("AssertionError: Regex pattern did not match.\n Regex: 'brakecal.results.json'\n"
     " Input: 'speed.results.json: refused'"),
    # pytest >= 9: RaisesGroup(RaisesExc(match=...)) prints the pattern in the RaisesExc repr
    ("Failed: Raised exception group did not match: RaisesExc(ValueError, match='brakecal.results.json'): "
     "Regex pattern did not match.\n  Expected regex: 'brakecal.results.json'\n"
     "  Actual message: 'speed.results.json: refused'"),
    # pytest >= 9: a fully escaped ^...$ pattern prints a diff, "+" the expected text, "-" the actual message
    ("AssertionError: \n- speed.results.json: refused\n+ brakecal.results.json\n"
     "E       AssertionError: \nE       - speed.results.json: refused\nE       + brakecal.results.json"),
    ("AssertionError: + brakecal.results.json\n  speed.results.json: refused"),
    ("Failed: Raised exception group did not match: \n"
     "RaisesExc(ValueError, match='^brakecal\\\\.results\\\\.json$'): \n"
     "  - speed.results.json: refused\n  + brakecal.results.json"),
])
def test_basename_check_ignores_the_expected_pattern(evidence):
    """M16: the expected pattern of a pytest regex mismatch does not name the file; only the actual message does."""
    assert _basename_check(evidence) == [
        "tests/test_wp8.py::test_cal: the failure does not name brakecal.results.json"]


@pytest.mark.parametrize("evidence", [
    ("AssertionError: Regex pattern did not match.\n  Expected regex: 'sha256 mismatch'\n"
     "  Actual message: 'brakecal.results.json: refused'"),
    ("AssertionError: Regex pattern did not match.\n  Expected regex: 'brakecal'\n"
     f"  Actual message: '{_BRAKECAL}: refused'"),
    ("AssertionError: Regex pattern did not match.\n Regex: 'sha256'\n Input: 'brakecal.results.json: refused'"),
    ("Failed: Regex pattern did not match any of the 1 warnings emitted.\n Regex: 'sha256'\n"
     " Emitted warnings: [UserWarning('brakecal.results.json: refused')]."),
    ("AssertionError: \n- brakecal.results.json: refused\n+ sha256 mismatch"),
    ("AssertionError:   brakecal.results.json\n- refused\n+ sha256 mismatch"),
    ("Failed: Raised exception group did not match: \nRaisesExc(ValueError, match='^sha256$'): \n"
     "  - brakecal.results.json: refused\n  + sha256"),
])
def test_basename_check_reads_the_actual_message(evidence):
    assert _basename_check(evidence) == []


def test_basename_check_on_the_installed_pytest(tmp_path):
    """M16 on the junit output of the pytest that runs the bundle: each regex-mismatch form, expected pattern naming
    the file (refused) and actual message naming it (accepted)."""
    forms = {
        "raises": "    with pytest.raises(ValueError, match={want!r}):\n        raise ValueError({got!r})\n",
        "anchored": "    with pytest.raises(ValueError, match='^' + re.escape({want!r}) + '$'):\n"
                    "        raise ValueError({got!r})\n",
        "excinfo": "    with pytest.raises(ValueError) as e:\n        raise ValueError({got!r})\n    e.match({want!r})\n",
        "warns": "    with pytest.warns(UserWarning, match={want!r}):\n        warnings.warn({got!r})\n",
    }
    body = "import re, warnings\n\nimport pytest\n\n"
    for name, form in forms.items():
        body += f"def test_{name}_expected():\n" + form.format(want="brakecal.results.json", got="speed: refused")
        body += f"def test_{name}_actual():\n" + form.format(want="sha256", got="brakecal.results.json: refused")
    files = {"pyproject.toml": b"[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
             "tests/test_wp8.py": body.encode()}
    clean = {**files, "tests/test_wp8.py": b""}
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    failures = ea.run_bundle_tests(files, clean, ea.TABLE, scratch, {}, tmp_path / "logs")
    assert len(failures) == 2 * len(forms)
    changed = {_BRAKECAL, "data/v4/wp8_frozen/speed.results.json"}
    for node, got in failures.items():
        assert got["category"] == "replacement"
        entry = ea.ReviewedFailure(node, _BRAKECAL, str(got["exception"]), int(got["lines"][-1]), "r")  # type: ignore
        problems = ea.check_reviewed({node: dict(got)}, {node: entry}, changed)
        if node.endswith("_expected"):
            assert problems == [f"{node}: the failure does not name brakecal.results.json"], (node, got["evidence"])
        else:
            assert problems == [], (node, got["evidence"])


def test_path_named_reviewed_line_reads_the_actual_message(tmp_path):
    """A44 N1: a plain (no @LINE) reviewed line holds only if the actual message names the path; an expected regex
    that names it is not enough (``changed_files_named`` itself still reads the whole evidence)."""
    body = ("import pytest\n\n"
            "def test_expected():\n    with pytest.raises(ValueError, match='data/x.json'):\n"
            "        raise ValueError('data/y.json: refused')\n"
            "def test_actual():\n    with pytest.raises(ValueError, match='sha256'):\n"
            "        raise ValueError('data/x.json: refused')\n")
    files = {"pyproject.toml": b"[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n", "tests/test_x.py": body.encode()}
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    failures = ea.run_bundle_tests(files, {**files, "tests/test_x.py": b""}, ea.TABLE, scratch, {}, tmp_path / "logs")
    changed = {"data/x.json", "data/y.json"}
    for name, want in (("test_expected", ["tests/test_x.py::test_expected: the failure does not name data/x.json"]),
                       ("test_actual", [])):
        node = f"tests/test_x.py::{name}"
        got = {**failures[node], "changed_files_named": ["data/x.json"]}  # as run_bundle_tests names it from the pins
        assert ea.names_path(str(got["evidence"]), "data/x.json")  # the whole evidence names it in both
        entry = ea.ReviewedFailure(node, "data/x.json", "AssertionError", None, "r")  # the regex mismatch
        assert ea.check_reviewed({node: got}, {node: entry}, changed) == want, (name, got["evidence"])


def test_expected_pattern_lines_are_dropped_only():
    evidence = ("AssertionError: Regex pattern did not match.\n  Expected regex: 'x'\n  Actual message: 'y'\n"
                "E       assert 'a' == 'b'\nE         - b\nE         + a")
    assert ea.actual_messages(evidence) == ("AssertionError: Regex pattern did not match.\n  Actual message: 'y'\n"
                                            "E       assert 'a' == 'b'\nE         - b\nE         + a")


def test_changed_files_named_keeps_the_strict_form(tmp_path):
    """A44 leaves ``changed_files_named`` as it was: the full evidence, whole tokens only, no directory prefix."""
    files = {"pyproject.toml": b"[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
             "tests/test_b.py": (b"import pytest\n\ndef test_b():\n"
                                 b"    with pytest.raises(ValueError, match='data/a.json'):\n"
                                 b"        raise ValueError('./data/b.json /s/data/c.json data/d.json: refused')\n")}
    clean = dict(files)
    clean["tests/test_b.py"] = b"def test_b():\n    assert True\n"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    pins = {"e" * 64: " / ".join(f"data/{n}.json (original)" for n in "abcd")}
    failures = ea.run_bundle_tests(files, clean, ea.TABLE, scratch, pins, tmp_path / "logs")
    assert failures["tests/test_b.py::test_b"]["changed_files_named"] == ["data/a.json", "data/d.json"]


def test_export_pin_map_keeps_byte_identical_changed_files(tmp_path):
    same = json.dumps({"s": SYSTEM}).encode() + b"\n"
    ref = (b"from pathlib import Path\n\ndef test_ref():\n    if 'AnonSys' in Path('data/c1.json').read_text():\n"
           b"        raise ValueError('data/c1.json: the copy does not have the sha256 the MANIFEST records')\n")
    extra = {"data/c1.json": same, "data/c2.json": same, "tests/test_ref.py": ref,
             "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    allow = ALLOW + "include pyproject.toml\n"
    line = "\t".join(["reviewed-failure", "tests/test_ref.py::test_ref", "data/c1.json", "ValueError", "stale pin"])
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow + line + "\n", extra_files=extra)
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    got = result.bundle_tests["tests/test_ref.py::test_ref"]
    assert got["category"] == "reviewed" and got["changed_files_named"] == ["data/c1.json"]


def _sandbox_probe(roots: list[str], allowed: list[str], gone: list[str]) -> bytes:
    """A pytest file for the bwrap sandbox: every entry of every hidden root is an ancestor of, or equal to, an allowed
    mount point (the venv, the scratch dir); the walk stops at an allowed mount point; the allowed ones are there."""
    src = """import os

ROOTS = %r
ALLOWED = %r
GONE = %r


def _inside(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


def _fail(error):
    raise error  # an unreadable directory is not an empty one


def test_hidden():
    for mount in ALLOWED:
        assert os.path.isdir(mount), "bound path missing: " + mount
    stray = []
    for root in ROOTS:
        if not os.path.isdir(root) or any(_inside(root, mount) for mount in ALLOWED):
            continue  # not hidden here, or inside a bound path (the walk stops there)
        for top, dirs, files in os.walk(root, onerror=_fail):
            descend = []
            for name in dirs + files:
                path = os.path.join(top, name)
                if path in ALLOWED:
                    continue  # a mount point: do not look inside
                if name in dirs and any(_inside(mount, path) for mount in ALLOWED):
                    descend.append(name)  # an ancestor of a mount point: only the parent chain may show
                else:
                    stray.append(path)
            dirs[:] = descend
    assert not stray, stray
    for path in GONE:
        assert not os.path.exists(path), path
    assert "PYTHONPATH" not in os.environ
""" % (roots, allowed, gone)
    return src.encode()


def _sandbox_paths(scratch: Path) -> tuple[list[str], list[str]]:
    """(the hidden roots that exist, the bound paths) as bwrap_prefix binds them, each also by its real path."""
    bound = [str(Path(sys.prefix)), str(scratch)]
    allowed = sorted({*bound, *(os.path.realpath(p) for p in bound)})
    return [h for h in ea.BWRAP_HIDDEN if Path(h).is_dir()], allowed


PROBE_PYPROJECT = b"[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n"


def test_bundle_tests_are_sandboxed(tmp_path, monkeypatch):
    # Location-independent: inside a hidden root only the parent chain of the venv and of the scratch dir may show
    # (empty directories down to the bound path), wherever the checkout and pytest's basetemp are (/mnt/fast, ~/Dev,
    # /mnt/cold, /data); nothing inside a bound path is looked at.
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    roots, allowed = _sandbox_paths(scratch)
    gone = [str(ea.STORE_DEFAULT), str(ea.REPO_ROOT / "analysis"), str(ea.REPO_ROOT / "eval_v4/constraints")]
    files = {"pyproject.toml": PROBE_PYPROJECT, "tests/test_probe.py": _sandbox_probe(roots, allowed, gone)}
    monkeypatch.setenv("PYTHONPATH", "/nowhere")
    assert ea.run_bundle_tests(files, files, ea.TABLE, scratch, {}, tmp_path / "logs") == {}


def test_sandbox_probe_sees_a_leak(tmp_path, monkeypatch):
    # The probe has teeth: a directory bound into a hidden root, next to the parent chains, is reported.
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    leak = tmp_path / "leak"
    leak.mkdir()
    roots, allowed = _sandbox_paths(scratch)
    files = {"pyproject.toml": PROBE_PYPROJECT, "tests/test_probe.py": _sandbox_probe(roots, allowed, [])}
    real = ea.bwrap_prefix
    leaky = lambda scr, work: real(scr, work) + ["--ro-bind", str(leak), roots[0] + "/leaked"]  # noqa: E731
    monkeypatch.setattr(ea, "bwrap_prefix", leaky)
    got = ea.run_bundle_tests(files, files, ea.TABLE, scratch, {}, tmp_path / "logs")
    assert list(got) == ["tests/test_probe.py::test_hidden"]
    assert roots[0] + "/leaked" in (scratch / "bundle-junit.xml").read_text()  # the stray entry, named


def test_bundle_tests_refused_without_bwrap(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path)
    monkeypatch.setattr(ea.shutil, "which", lambda _name: None)
    with pytest.raises(ea.ExportError, match="bwrap is not installed"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)


# ------------------------------------------------------------------------------- the venv guard (fail closed, A39c)


def demo_env(tmp_path: Path, venv_in_repo: bool = False) -> tuple[Path, Path, Path, tuple[str, str]]:
    """(repo, venv, site-packages, hidden roots) of a synthetic layout: the repo and the venv under one hidden root."""
    hid, other = tmp_path / "hid", tmp_path / "other-hidden"
    repo = hid / "repo"
    repo.mkdir(parents=True)
    other.mkdir()
    (repo / "pyproject.toml").write_text('[project]\nname = "Demo_Proj"\nversion = "0"\n', encoding="utf-8")
    venv = repo / ".venv" if venv_in_repo else hid / "venv"
    site = venv / "lib" / "python3.12" / "site-packages"
    site.mkdir(parents=True)
    (venv / "lib64").symlink_to("lib")  # as uv makes it
    return repo, venv, site, (str(hid), str(other))


def add_files(site: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        target = site / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("venv_in_repo", [False, True])
def test_check_venv_accepts_a_third_party_venv(tmp_path, venv_in_repo):
    repo, venv, site, hidden = demo_env(tmp_path, venv_in_repo)
    elsewhere = tmp_path / "elsewhere"  # not hidden: the interpreter's own store, say
    add_files(site, {
        "numpy-2.0.dist-info/METADATA": "Name: numpy\n",
        "numpy-2.0.dist-info/direct_url.json": json.dumps({"url": "https://example.org/numpy.whl", "archive_info": {}}),
        "demo_proj_extras-1.0.dist-info/METADATA": "Name: demo-proj-extras\n",  # another project, a similar name
        "demo-tools.egg-info/PKG-INFO": "Name: demo-tools\n",
        "third.pth": f"# a comment\n\n{site}\nsub\n{elsewhere}\nimport sys; sys.modules\n"
                     f"import os; os.environ.get('X', '{venv}/lib')\n",
        "fine.dist-info/direct_url.json": json.dumps({"url": (elsewhere / "pkg").as_uri(), "dir_info": {}}),
    })
    ea.check_venv(venv, repo, hidden)


# name: ({file in site-packages: text}, message); in the text @repo@ @venv@ @site@ @other@ and @rel@ (site to repo/src)
REFUSALS = {
    "pth, absolute path into the repo": ({"p.pth": "@repo@/src\n"}, "p.pth.*names .*/repo/src"),
    "pth, relative path into the repo": ({"p.pth": "@rel@\n"}, "p.pth.*names"),
    "pth, the repo root itself": ({"p.pth": "@repo@\n"}, "p.pth.*names"),
    "pth, dotted path into the repo": ({"p.pth": "@venv@/../repo/./x/../src\n"}, "p.pth.*names"),
    "pth, inside another hidden root": ({"p.pth": "@other@/lib\n"}, "p.pth.*names .*other-hidden/lib"),
    "pth, a hidden root itself": ({"p.pth": "@other@\n"}, "p.pth.*names"),
    "pth, executable line naming the repo": ({"p.pth": "import sys; sys.path.insert(0, '@repo@/src')\n"},
                                             "p.pth.*names"),
    "pth, after other lines": ({"p.pth": "@site@\n# c\n@repo@/src\n"}, "p.pth.*names"),
    # site.py runs a line only if it starts with "import " or "import<TAB>" (not lstripped, not a bare prefix): this is
    # a relative path line to it, <site>/importdir/../<rel> = the repository's src (A39b review M3)
    "pth, a path line that starts with import": ({"p.pth": "importdir/../@rel@\n"}, "p.pth.*names"),
    "pth, a path line that starts with import, after an import line": (
        {"p.pth": "import sys\nimport-dir/../@rel@\n"}, "p.pth.*names"),
    "dist-info of this project": ({"demo_proj-0.1.dist-info/METADATA": "x"}, "demo_proj-0.1.dist-info.*install of"),
    "dist-info of this project, any spelling": ({"Demo.Proj-0.1.dist-info/METADATA": "x"}, "install of this project"),
    "egg-info of this project": ({"demo_proj.egg-info/PKG-INFO": "x"}, "install of this project"),
    "egg-info with a version": ({"demo_proj-0.1-py3.12.egg-info": "x"}, "install of this project"),
    "egg-link of this project": ({"demo-proj.egg-link": "x"}, "install of this project"),
    "editable finder of this project": ({"__editable___demo_proj_0_1_finder.py": "x"}, "install of this project"),
    "direct_url.json into the repo": (
        {"other-1.dist-info/direct_url.json": '{"url": "file://@repo@", "dir_info": {"editable": true}}'},
        "direct_url.json.*points into"),
    "direct_url.json into a hidden root": (
        {"other-1.dist-info/direct_url.json": '{"url": "file://@other@/pkg", "dir_info": {}}'},
        "direct_url.json.*points into"),
    "direct_url.json, percent-encoded": (
        {"other-1.dist-info/direct_url.json": '{"url": "file://@repo_pct@/x", "dir_info": {}}'},
        "direct_url.json.*points into"),
    "direct_url.json, not JSON": ({"other-1.dist-info/direct_url.json": "{"}, "cannot read.*direct_url.json"),
    "direct_url.json, no url": ({"other-1.dist-info/direct_url.json": "{}"}, "cannot read.*direct_url.json"),
}


@pytest.mark.parametrize("name", sorted(REFUSALS))
@pytest.mark.parametrize("venv_in_repo", [False, True])
def test_check_venv_refuses(tmp_path, name, venv_in_repo):
    from urllib.parse import quote

    repo, venv, site, hidden = demo_env(tmp_path, venv_in_repo)
    files, message = REFUSALS[name]
    fill = {"repo": repo, "venv": venv, "site": site, "other": hidden[1], "repo_pct": quote(str(repo)),
            "rel": os.path.relpath(repo / "src", site)}
    for key, value in fill.items():
        files = {rel: text.replace(f"@{key}@", str(value)) for rel, text in files.items()}
    add_files(site, files)
    with pytest.raises(ea.ExportError, match=message) as err:
        ea.check_venv(venv, repo, hidden)
    assert str(err.value).startswith("--bundle-tests refused")


def test_check_venv_refuses_a_pth_that_is_not_text(tmp_path):
    repo, venv, site, hidden = demo_env(tmp_path)
    (site / "p.pth").write_bytes(b"\xff\xfe\x00bad\n")
    with pytest.raises(ea.ExportError, match="cannot read.*p.pth"):
        ea.check_venv(venv, repo, hidden)


def test_check_venv_refuses_a_symlink_into_the_repo(tmp_path):
    repo, venv, site, hidden = demo_env(tmp_path)
    (repo / "src").mkdir()
    link = tmp_path / "plain-link"  # outside every hidden root, but it resolves into the repo
    link.symlink_to(repo / "src")
    add_files(site, {"p.pth": f"{link}\n"})
    with pytest.raises(ea.ExportError, match="p.pth.*names"):
        ea.check_venv(venv, repo, hidden)


def test_check_venv_refuses_a_venv_that_holds_the_repo(tmp_path):
    repo, venv, site, hidden = demo_env(tmp_path)
    for holder in (repo, repo.parent, tmp_path):  # the repo root itself; a venv that contains it
        with pytest.raises(ea.ExportError, match="is or contains"):
            ea.check_venv(holder, repo, hidden)
    with pytest.raises(ea.ExportError, match="is or contains"):  # a venv that contains a hidden root
        ea.check_venv(tmp_path, tmp_path / "unrelated", (hidden[1],))
    with pytest.raises(ea.ExportError, match="is or contains"):  # and the venv through a symlink
        link = tmp_path / "venv-link"
        link.symlink_to(repo.parent)
        ea.check_venv(link, repo, hidden)


def test_check_venv_refuses_what_it_cannot_inspect(tmp_path):
    repo, venv, site, hidden = demo_env(tmp_path)
    bare = tmp_path / "bare"
    bare.mkdir()
    with pytest.raises(ea.ExportError, match="no site-packages"):
        ea.check_venv(bare, repo, hidden)
    (repo / "pyproject.toml").write_text("[tool.x]\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="project name"):
        ea.check_venv(venv, repo, hidden)


def test_check_venv_passes_for_the_real_venv():
    ea.check_venv()  # sys.prefix, REPO_ROOT, BWRAP_HIDDEN


def test_bundle_tests_refuse_a_venv_with_repository_content(tmp_path, monkeypatch):
    _, venv, site, _ = demo_env(tmp_path)
    add_files(site, {"p.pth": f"{ea.REPO_ROOT}/analysis\n"})
    monkeypatch.setattr(ea.sys, "prefix", str(venv))
    monkeypatch.setattr(ea.shutil, "which", lambda _name: "/bin/true")  # bwrap is not what is under test
    with pytest.raises(ea.ExportError, match="venv.*p.pth.*names"):
        ea.bwrap_prefix(tmp_path, tmp_path)
    repo, store, allowlist, _ = synthetic(tmp_path)
    with pytest.raises(ea.ExportError, match="venv.*p.pth.*names"):  # before anything is read or built
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert not (tmp_path / "out").exists()


def test_parse_junit_counts_must_agree(tmp_path):
    junit = tmp_path / "j.xml"
    junit.write_text('<testsuites><testsuite failures="2" errors="0"><testcase classname="tests.test_a" name="t" '
                     'file="tests/test_a.py"><failure message="x">tests/test_a.py:3: AssertionError</failure>'
                     "</testcase></testsuite></testsuites>")
    with pytest.raises(ea.ExportError, match="suite says 2"):
        ea.parse_junit(junit, "1 failed", "bundle")
    junit.write_text(junit.read_text().replace('failures="2"', 'failures="1"'))
    with pytest.raises(ea.ExportError, match="pytest's totals"):
        ea.parse_junit(junit, "2 failed, 1 passed in 0.1s", "bundle")
    failure = ea.parse_junit(junit, "1 failed, 1 passed in 0.1s", "bundle")["tests/test_a.py::t"]
    assert failure.exception == "AssertionError" and failure.locations == (3,)


def test_export_bundle_tests_gate(tmp_path):
    tz_test = b"import zoneinfo\n\ndef test_tz():\n    zoneinfo.ZoneInfo('Australia/Sydney')\n"
    extra = {"tests/test_tz.py": tz_test, "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n",
             "data/sub/a.json": json.dumps({"s": SYSTEM + " 2"}).encode() + b"\n"}  # a.json: not a unique name
    allow = ALLOW + "include pyproject.toml\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    with pytest.raises(ea.ExportError, match="1 bundle tests fail because of the replacement"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    allowlist.write_text(allow + "excluded tests/test_tz.py  ZoneInfo('<tz>') fails\n", encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests == {}
    assert (tmp_path / "out/anon/tests/NEEDS_CAMERA_READY_DATA.txt").read_bytes() == b""
    assert result.counts["bundle_failed"] == 0 and result.counts["bundle_errors"] == 0
    # a reviewed failure with @LINE (the test prints no path): accepted, ships, listed
    tab = "\t"
    reviewed = tab.join(["reviewed-failure", "tests/test_tz.py::test_tz", "data/a.json", "ZoneInfoNotFoundError@4",
                         "reviewed: harmless here"]) + "\n"
    allowlist.write_text(allow + reviewed, encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests["tests/test_tz.py::test_tz"]["category"] == "reviewed"
    assert "reviewed: harmless here" in result.bundle_tests["tests/test_tz.py::test_tz"]["rule"]
    assert (tmp_path / "out/anon/tests/NEEDS_CAMERA_READY_DATA.txt").read_text().startswith(
        "tests/test_tz.py::test_tz\treviewed\trefuses ")
    assert result.counts["bundle_skipped"] == 1 and result.counts["bundle_failed"] == 0
    # a stale reviewed line fails
    allowlist.write_text(allow + "excluded tests/test_tz.py  x\n" + reviewed, encoding="utf-8")
    with pytest.raises(ea.ExportError, match="1 reviewed-failure lines do not hold"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    # M13: with @LINE, a basename unique among the changed files must be named by the failure
    unique = tab.join(["reviewed-failure", "tests/test_tz.py::test_tz", "data/b.csv", "ZoneInfoNotFoundError@4",
                       "r"]) + "\n"
    allowlist.write_text(allow + unique, encoding="utf-8")
    logs: list[str] = []
    with pytest.raises(ea.ExportError, match="1 reviewed-failure lines do not hold"):
        ea.export(repo, tmp_path / "out", store, allowlist, DENYLIST, bundle_tests=True, log=logs.append,
                  deferred_set=SYN_DEFERRED)
    assert any("does not name b.csv" in entry for entry in logs)
    # the old space-separated form is refused
    allowlist.write_text(allow + "reviewed-failure tests/test_tz.py::test_tz  r\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="separated by tabs"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)


def test_reviewed_failure_must_name_a_changed_file_and_the_exception(tmp_path):
    ref = (b"from pathlib import Path\n\ndef test_ref():\n    if 'AnonSys' in Path('data/a.json').read_text():\n"
           b"        raise ValueError('data/a.json: the copy does not have the sha256 the MANIFEST records')\n")
    extra = {"tests/test_ref.py": ref, "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    allow = ALLOW + "include pyproject.toml\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    with pytest.raises(ea.ExportError, match="1 bundle tests fail because of the replacement"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)

    def line(path, exc):
        return "\t".join(["reviewed-failure", "tests/test_ref.py::test_ref", path, exc, "stale pin"]) + "\n"

    allowlist.write_text(allow + line("data/a.json", "ValueError"), encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests["tests/test_ref.py::test_ref"]["category"] == "reviewed"
    for path, exc, why in (("data/a.json", "KeyError", "the exception is"),
                           ("data/same.txt", "ValueError", "not a file the table changed"),
                           ("data/b.csv", "ValueError", "does not name data/b.csv"),
                           ("data/a.json", "ValueError@99", "does not pass through line 99")):
        allowlist.write_text(allow + line(path, exc), encoding="utf-8")
        logs: list[str] = []
        with pytest.raises(ea.ExportError, match="1 reviewed-failure lines do not hold"):
            ea.export(repo, tmp_path / "out", store, allowlist, DENYLIST, bundle_tests=True, log=logs.append,
                      deferred_set=SYN_DEFERRED)
        assert any(why in entry for entry in logs), (why, logs)


@pytest.mark.parametrize("name", ["./W/sealed.md", "W/../W/sealed.md", "W//sealed.md", "W/sealed.md/", "/W/sealed.md",
                                  "W/./sealed.md", ""])
def test_store_names_must_be_canonical(tmp_path, monkeypatch, name):
    with pytest.raises(ea.ExportError, match="canonical relative path|cannot read the directive"):
        ea.parse_allowlist(f"store {name}\n")
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW + f"store {name}\n")
    _no_reads(monkeypatch)
    with pytest.raises(ea.ExportError, match="canonical relative path|cannot read the directive"):
        run_export(tmp_path, repo, store, allowlist)


def test_store_hardlink_to_a_deferred_file_is_refused(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW + "store hard.md\n")
    os.link(store / "W/sealed.md", store / "hard.md")
    _no_reads(monkeypatch)
    with pytest.raises(ea.ExportError, match="store file\\(s\\) of DEFERRED_UNTIL_FREEZE"):
        run_export(tmp_path, repo, store, allowlist)


def test_store_symlink_to_a_deferred_file_is_refused(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW + "store link.md\n")
    (store / "link.md").symlink_to(store / "W/sealed.md")
    _no_reads(monkeypatch)
    with pytest.raises(ea.ExportError, match="store file\\(s\\) of DEFERRED_UNTIL_FREEZE"):
        run_export(tmp_path, repo, store, allowlist)


def test_sydney_skeleton_has_no_literal_text():
    report = ea.sydney_report("WP.md", "时间 Australia/Sydney 22:59 AEDT\nnone\n")
    assert report == {"file": "WP.md", "count": 1, "skeletons": ["x/<SYDNEY> 99:99 x"]}
    assert ea.sydney_report("WP.md", "nothing\n") is None


# --------------------------------------------------------------------------------------------------- the real lists


def _tracked() -> list[str]:
    out = subprocess.run(["git", "-C", str(ea.REPO_ROOT), "ls-files", "-z"], check=True, capture_output=True).stdout
    return sorted(p.decode() for p in out.split(b"\0") if p)


def test_real_allowlist_selection():
    """The committed allow-list on the real tree (file names only; nothing is read)."""
    allow = ea.parse_allowlist(ea.ALLOWLIST_DEFAULT.read_text(encoding="utf-8"))
    tracked = _tracked()
    selection = ea.select(tracked, allow)
    private = {"analysis/export_anon.py", "analysis/anon_allowlist.txt", "tests/test_export_anon.py",
               "analysis/check_paper.py", "tests/test_check_paper.py", "paper/anonymity_denylist.txt"}
    assert not private & set(selection.shipped + selection.deferred)
    sheets = {p for p in tracked if ea.glob_regex("eval_v4/constraints/i27-s*-w*.json").match(p)}
    assert len(sheets) == 30
    adjacent = {f"eval_v4/constraints/{n}" for n in ("README.md", "SOURCES.md", "SHA256SUMS")}
    assert set(selection.deferred) == sheets | adjacent
    assert not set(selection.deferred) & set(selection.shipped)
    assert set(selection.withheld) == {p for p in tracked if p.startswith("data/human/")}
    assert set(allow.store_deferred) == {
        "WP17-wordings-v1/WP17-wordings-v1.md", "WP17-wordings-v2/WP17-wordings-v2.md",
        "WP17-wordings-v2/site-wp17-v2.json", "WP17-wordings-DEVIATIONS.md",
    }
    assert len(allow.store) == 35  # 34 + WP7-v1-DEVIATIONS.md (PM R436 (4))
    assert "tools/wp17_sheets/derive.py" in selection.shipped
    assert "tests/test_wp17_sheets_derive.py" in selection.shipped


def test_real_table_order_with_no_extra_terms():
    assert ea.merge_extra_terms(ea.TABLE, []) == ea.TABLE


# --------------------------------------------------------------------------------------------------- review fixes


def test_deferred_constant_is_the_briefs_set():
    assert ea.DEFERRED_UNTIL_FREEZE == (
        ("repo", "eval_v4/constraints/i27-*"), ("repo", "eval_v4/constraints/README.md"),
        ("repo", "eval_v4/constraints/SOURCES.md"), ("repo", "eval_v4/constraints/SHA256SUMS"),
        ("store", "WP17-wordings-v1/WP17-wordings-v1.md"), ("store", "WP17-wordings-v2/WP17-wordings-v2.md"),
        ("store", "WP17-wordings-v2/site-wp17-v2.json"), ("store", "WP17-wordings-DEVIATIONS.md"),
    )


def _no_reads(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("read before the deferred check")

    monkeypatch.setattr(ea, "read_blobs", refuse)
    monkeypatch.setattr(ea, "hash_blob", refuse)
    monkeypatch.setattr(ea, "hash_file", refuse)


def test_allowlist_without_the_deferred_line_is_refused(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW.replace("deferred eval_v4/constraints/i27-*\n", ""))
    _no_reads(monkeypatch)
    with pytest.raises(ea.ExportError, match="does not keep 1 file\\(s\\) of DEFERRED_UNTIL_FREEZE"):
        run_export(tmp_path, repo, store, allowlist)
    # and with the real constant, too
    with pytest.raises(ea.ExportError, match="DEFERRED_UNTIL_FREEZE"):
        run_export(tmp_path, repo, store, allowlist, deferred_set=ea.DEFERRED_UNTIL_FREEZE)


def test_store_deferred_turned_into_store_is_refused(tmp_path, monkeypatch):
    allow = ALLOW.replace("store-deferred W/sealed.md", "store W/sealed.md")
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow)
    _no_reads(monkeypatch)
    with pytest.raises(ea.ExportError, match="store file\\(s\\) of DEFERRED_UNTIL_FREEZE"):
        run_export(tmp_path, repo, store, allowlist)


def test_scan_encoded_forms(rules):
    assert any(h.where == "py-strings" and h.rule == "x:scenelab"
               for h in ea.scan_bytes("a.py", b'X = "\\x53ceneLab"\n', rules))
    assert any(h.where == "html-unescaped" and h.rule == "x:scenelab"
               for h in ea.scan_bytes("f.svg", b"<text>&#83;ceneLab</text>", rules))
    hits = ea.scan_bytes("a.md", ("Scene\u200bLab").encode(), rules)
    assert any(h.where.endswith("+no-cf") and h.rule == "x:scenelab" for h in hits)
    import base64

    planted = base64.b64encode(b"made by " + SYSTEM.encode() + b" tools").decode()
    assert any(h.where == "base64" for h in ea.scan_bytes("a.txt", planted.encode(), rules))
    assert "x:py-invalid" in _ids(ea.scan_bytes("a.py", b"def (:\n", rules))
    clean = b"H = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'\n"
    assert ea.scan_bytes("a.py", clean, rules) == []


def test_check_dir_needs_its_zip(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    rules = ea.scan_rules(DENYLIST)
    assert ea.check_anon([anon], rules) == []
    sums = anon / "SHA256SUMS"
    sums.write_text(sums.read_text() + "0" * 64 + "  data/same.txt\n")
    assert "x:zip-differs-from-sums" in _ids(ea.check_anon([anon], rules))
    (tmp_path / "out/anon.zip").unlink()
    assert "x:no-sibling-zip" in _ids(ea.check_anon([anon], rules))


def test_git_handle_entry_and_rule(rules):
    handle = "yvaro" + "zenthic000"
    assert ea.apply_table(f"author {handle}", ea.TABLE)[0] == "author <user>"
    ids = [e.id for e in ea.TABLE]
    assert ids.index("E36") < ids.index("E23") < ids.index("E24")
    assert "x:handle" in _ids(ea.scan_bytes("a.txt", b"<user>zenthic000", rules))


def test_extra_term_matches_across_whitespace():
    merged = ea.merge_extra_terms(ea.TABLE, ea.parse_extra_terms("Acme Lab\n"))
    assert ea.apply_table("Acme\n  Lab", merged)[0] == "<removed>"


def test_readme_explains_registration_sums(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW + "store SHA256SUMS\n")
    (store / "SHA256SUMS").write_text(f"{_sha((store / 'REG.md').read_bytes())}  REG.md\n", encoding="utf-8")
    run_export(tmp_path, repo, store, allowlist)
    readme = (tmp_path / "out/anon/README.md").read_text()
    assert "`registration/SHA256SUMS` is the registered file verbatim" in readme


# --------------------------------------------------------------------------------------------------- A-7 (PM R426)

REG = ea.REGISTRATION_TABLE
LOWER = SYSTEM.lower()


def _reg(text: str, markdown: bool = True) -> str:
    return ea.replace_store_text("X.md" if markdown else "x.json", text, ea.TABLE)[0]


def test_registration_table_samples_and_ids():
    ea.check_registration_order(REG)
    bad = list(REG) + [ea.RegEntry("Z01", r"x(?=y)", "z", 0, "any", ("x",))]
    with pytest.raises(ea.ExportError, match="holds no match"):
        ea.check_registration_order(bad)
    with pytest.raises(ea.ExportError, match="unknown scope"):
        ea.check_registration_order([ea.RegEntry("Z02", "x", "z", 0, "code", ("x",))])
    with pytest.raises(ea.ExportError, match="share an id"):
        ea.check_registration_order([REG[0], REG[0]])


@pytest.mark.parametrize("text, expected", [
    # R-1: an agent's name, in prose, in a message tag and inside names (the brief's 「Lane C」)
    ("「Lane C」写的", "「the simulation agent」写的"),
    ("Lane A 起草，lane D 复核", "the data-and-pipeline agent 起草，the second-implementation agent 复核"),
    ("`[Lane H] REGISTERED`", "`[the isolated drafting agent] REGISTERED`"),
    ("`v4/lane-e-checks/WP3-D11-review-E-r1.md`", "`v4/<rerun-and-checking agent>-checks/WP3-D11-review-E-r1.md`"),
    ("`lane-inbox/lane-d/`", "`lane-inbox/<second-implementation agent>/`"),
    ("`lane_g_v1`", "`<site-safety agent>_v1`"),
    # R-2: PM (the brief's 「PM 的 R118」) and 用户
    ("PM 的 R118", "the coordinating agent 的 [decision record]"),
    ("照用户的决定 U82", "照 the author 的决定 [decision record]"),
    ("用户 U41", "the author [decision record]"),
    ("`pm-sealed/`、`pm-state`", "`<coordinating agent>-sealed/`、`<coordinating agent>-state`"),
    ("`pm/review-2026-11-06/EXEC-PLAN-v4.md`", "`<agent folder>/review-2026-11-06/EXEC-PLAN-v4.md`"),
    ("`CHECK-PM-form.md`", "`CHECK-<coordinating agent>-form.md`"),
    # R-3: decision numbers, kept ids
    ("`eval_v4/r259/R259-wp1-note-D.md`", "`eval_v4/<decision record>/<decision record>-wp1-note-D.md`"),
    ("eval_v4 对照用的 PM R6 一致", "eval_v4 对照用的 the coordinating agent [decision record] 一致"),
    ("R1（主要）、R2-2、Q1–Q3、R334（R4）", "R1（主要）、R2-2、Q1–Q3、[decision record]（R4）"),
    ("（计划 Q17），由 PM R264 认可", "（计划 Q17），由 the coordinating agent [decision record] 认可"),
    # R-4: machine roots, repositories, the system's name
    ("`/mnt/cold/scenelab-isarc27/v4/wp4-before/`", "`<path>/v4/wp4-before/`"),
    ("`~/.cache/isarc27-wp4/rc3`", "`<path>/isarc27-wp4/rc3`"),
    ("`/data/scenelab-stage31/runs/benchmark/runs/*/record.json`", "`<path>/runs/benchmark/runs/*/record.json`"),
    (f"用的是 {SYSTEM}_ISARC2027 `135e9a1` 的快照", "用的是 the new repository `135e9a1` 的快照"),
    (f"`Assets/{SYSTEM}V3/` 和 `{SYSTEM} scene_file_order`", "`Assets/<system>V3/` 和 `<system> scene_file_order`"),
    (f"{SYSTEM} 的生成器，`src/{LOWER}/verify_v3/`", "the system 的生成器，`src/<system>/verify_v3/`"),
    # R-5: time zones
    ("2026-11-08T19:45:43+11:00，Lane A", "2026-11-08T19:45:43 (local time)，the data-and-pipeline agent"),
    ("2026-11-06 16:38 AEDT。", "2026-11-06 16:38 (local time)。"),
    ("都在 2026-11-20（+11:00）。", "都在 2026-11-20(local time)。"),
    ("按 UTC+11 是 23 November，换成 AoE（UTC−12）", "按 (local time) 是 23 November，换成 AoE（UTC−12）"),
])
def test_registration_entries_use_the_translations_stand_ins(text, expected):
    assert _reg(text) == expected
    assert _reg(expected) == expected  # idempotent


@pytest.mark.parametrize("text", [
    "SEI 用户数据、用户名",  # user data, a user name: not the author
    "`date` = Sun Nov  8 07:52:37 PM",  # p.m. of a date output
    "the truck starts beside its lane; lockrun 的 lane 名; lane_preconditions; `lane-inbox`",  # not an agent
    "C 确认，D 复核",  # bare letters are kept
    "`launches/<run_id>/r<轮>-a<尝试>/`、rc3、r1",  # a Chinese placeholder, checkouts and review rounds
    "x264 - core 164 r3191 4613ac3",
    '"0.4\\u00b10.01"',  # a JSON escape is not a decision number
])
def test_registration_entries_keep_what_is_not_an_internal_name(text):
    assert _reg(text) == text


def test_registration_scopes_prose_and_spans():
    assert _reg("PM 和 `PM`") == "the coordinating agent 和 `<coordinating agent>`"
    assert _reg("R118 和 `R118`") == "[decision record] 和 `<decision record>`"
    fenced = "前\n```\nPM R118 Lane C\n```\n后 PM\n"
    assert _reg(fenced) == "前\n```\n<coordinating agent> <decision record> <simulation agent>\n```\n后 the coordinating agent\n"
    # a file that is not Markdown is prose throughout
    assert _reg('{"note": "Lane C, PM R105, `pm-state`"}', markdown=False) == (
        '{"note": "the simulation agent, the coordinating agent [decision record], `<coordinating agent>-state`"}')
    # a GitHub URL stays the table's
    url = f"https://github.com/s2164908/{SYSTEM}_Prototype.git"
    assert _reg(f"见 `{url}`") == "见 `<removed>`"


def test_registration_residue_names_the_forms_left():
    assert ea.registration_residue("the simulation agent, (local time), <path>/v4, [decision record]") == {}
    left = ea.registration_residue(f"Lane C, PM, R105, 用户, +11:00, /mnt/x, {SYSTEM}")
    assert set(left) == {"Lane <X>", "PM", "decision number", "用户", "time zone", "machine root", "system name"}


def test_export_refuses_a_registration_file_with_residue(tmp_path, monkeypatch):
    repo, store, allowlist, _ = synthetic(tmp_path)
    monkeypatch.setattr(ea, "REGISTRATION_TABLE", tuple(e for e in REG if not e.id.startswith("G34")))
    (store / "REG.md").write_text("PM 定\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="registration/REG.md: the registration entries leave"):
        run_export(tmp_path, repo, store, allowlist)


STORE_REG = ea.STORE_DEFAULT
EN = ea.REPO_ROOT / "data/v4/registration/en"


def _real_store(name: str) -> str:
    path = STORE_REG / name
    if not path.is_file():
        pytest.skip(f"registration store absent ({name})")
    return path.read_text(encoding="utf-8")


def _store_names() -> list[str]:
    allow = ea.parse_allowlist(ea.ALLOWLIST_DEFAULT.read_text(encoding="utf-8"))
    return list(allow.store)


@pytest.mark.parametrize("name", _store_names())
def test_real_registration_files_leave_no_internal_name(name):
    text = _real_store(name)
    out = ea.replace_store_file(name, text, ea.TABLE)[0]
    if not ea.is_store_code_and_data(name):  # code and data keep their labels (PM R436 (3))
        assert ea.registration_residue(out) == {}
    assert ea.replace_store_file(name, out, ea.TABLE)[0] == out
    if name.endswith(".json"):
        json.loads(out)
    if name.endswith(".py"):
        compile(out, name, "exec")


CJK_PLACEHOLDER = ea.re.compile(r"<[\u4e00-\u9fff]+>")  # README R-6: translated in the translations only


@pytest.mark.parametrize("translation", sorted(EN.glob("*.en.md")), ids=lambda p: p.name)
def test_real_replaced_originals_and_translations_share_the_stand_ins(translation):
    """Every code span of the replaced original that carries a stand-in is a code span of the translation, and the
    two have the same number of decision-record and local-time stand-ins."""
    text = _real_store(translation.name.replace(".en.md", ".md"))
    out = ea.replace_store_text(translation.name, text, ea.TABLE)[0]
    theirs = translation.read_text(encoding="utf-8")
    code = ea.re.compile(r"`([^`\n]+)`")
    stand_in = ea.re.compile(r"<(?:path|system|agent folder|decision record|[a-z -]+ agent|new repository|old "
                             r"repository)>|\[decision record\]|local time|the [a-z -]+ agent")
    mine = {s for s in code.findall(out) if stand_in.search(s) and not CJK_PLACEHOLDER.search(s)}
    assert mine <= set(code.findall(theirs))
    for form in (r"\[decision record\]|<decision record>", r"local time"):
        assert len(ea.re.findall(form, out)) == len(ea.re.findall(form, theirs)), form


def test_registered_sums_guard(tmp_path):
    allow = ALLOW + "store SHA256SUMS\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow)
    reg = (store / "REG.md").read_bytes()
    (store / "SHA256SUMS").write_text(f"{_sha(reg)}  REG.md\n{'0' * 64}  OTHER.md\n", encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist)
    entry = next(e for e in result.files if e["path"] == "registration/REG.md")
    assert entry["source_sha256"] == _sha(reg) and entry["registered_in"] == "registration/SHA256SUMS"
    assert "registered_in" not in next(e for e in result.files if e["path"] == "registration/SHA256SUMS")
    assert result.counts["store_registered"] == 1
    (store / "SHA256SUMS").write_text(f"{'1' * 64}  REG.md\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="REG.md: its sha256 is not the one the store's SHA256SUMS registers"):
        run_export(tmp_path, repo, store, allowlist)
    (store / "SHA256SUMS").write_text("not a sums line\n", encoding="utf-8")
    with pytest.raises(ea.ExportError, match="is not '<sha256>  <name>'"):
        run_export(tmp_path, repo, store, allowlist)


MAIN = """\\documentclass{article}
% >>> generated by analysis/make_all.py: numbers -- do not edit
% Generated by analysis.make_all from data/derived/*.json -- do not edit.
\\newcommand{\\N}{1}
% <<< generated: numbers
\\begin{document}
\\PH{Link}
\\end{document}

% Not typeset.
% >>> generated by analysis/make_all.py: table_a -- do not edit
x
% <<< generated: table_a
"""


def test_submission_source_cuts_after_end_document_and_neutralises_markers():
    out = ea.submission_source(MAIN)
    assert out.endswith("\\end{document}\n") and "table_a" not in out and "Not typeset" not in out
    assert "% >>> generated block: numbers -- do not edit\n" in out
    assert "% Generated from data/derived/*.json -- do not edit.\n" in out
    assert "make_all" not in out and "% <<< generated: numbers\n" in out
    assert ea.submission_source(out) == out
    with pytest.raises(ea.ExportError, match="2 \\\\end\\{document\\} lines"):
        ea.submission_source(MAIN + "\\end{document}\n")
    with pytest.raises(ea.ExportError, match="still name the generator"):
        ea.submission_source(MAIN.replace("\\PH{Link}", "% see analysis/make_all.py\n\\PH{Link}"))


def test_real_submission_source():
    text = (ea.REPO_ROOT / "overleaf/main.tex").read_text(encoding="utf-8")
    out = ea.submission_source(text)
    head = text[: text.index("\\end{document}")]
    assert out.splitlines()[-1] == "\\end{document}" and len(out.splitlines()) == len(head.splitlines()) + 1
    opened = [ln for ln in head.splitlines() if ln.startswith("% >>> generated by ")]
    assert opened and [ln for ln in out.splitlines() if ln.startswith("% >>> generated")] == [
        "% >>> generated block: " + ln.split(": ", 1)[1] for ln in opened]


def test_export_ships_the_cut_submission_source(tmp_path, monkeypatch):
    allow = ALLOW + "include overleaf/main.tex\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files={"overleaf/main.tex": MAIN.encode()})
    result, _ = run_export(tmp_path, repo, store, allowlist)
    entry = next(e for e in result.files if e["path"] == "overleaf/main.tex")
    shipped = (tmp_path / "out/anon/overleaf/main.tex").read_text()
    assert shipped == ea.submission_source(MAIN)
    assert entry["source_sha256"] == _sha(MAIN.encode()) and entry["transform"] == "submission-source"
    assert result.counts["transformed"] == 1
    # the bundle tests' unreplaced copy is the cut file too (it ships; only the table differs)
    seen = {}

    def fake(exported, unreplaced, *_args, **_kwargs):
        seen.update(exported=exported["overleaf/main.tex"], unreplaced=unreplaced["overleaf/main.tex"])
        return {}

    monkeypatch.setattr(ea, "run_bundle_tests", fake)
    monkeypatch.setattr(ea, "bwrap_prefix", lambda *_a: [])
    monkeypatch.setattr(ea, "check_bundle", lambda *_a: ({"passed": 0, "skipped": 0, "failed": 0, "errors": 0}, []))
    run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert seen["exported"] == seen["unreplaced"] == ea.submission_source(MAIN).encode()


def test_manifest_repo_column_and_paths():
    """PM R426 (b): data/MANIFEST.json keeps its fields; the repo names and the machine roots become placeholders."""
    row = json.dumps({"repo": f"s2164908/{SYSTEM}_Prototype",
                      "original_path": "/mnt/cold/scenelab-isarc27/human/blind-v2/results/B1/x.json",
                      "other": "/data/scenelab-stage31/runs/benchmark/runs"})
    assert json.loads(ea.apply_table(row, ea.TABLE)[0]) == {
        "repo": "<old-repo>", "original_path": "<path>/human/blind-v2/results/B1/x.json",
        "other": "<path>/runs/benchmark/runs"}


def test_real_allowlist_a7_lines():
    allow = ea.parse_allowlist(ea.ALLOWLIST_DEFAULT.read_text(encoding="utf-8"))
    selection = ea.select(_tracked(), allow)
    shipped = set(selection.shipped)
    assert "data/derived/macros.tsv" not in shipped  # (c)
    assert "paper/figures/make_fig2_v4.py" not in shipped  # (d)
    assert {"overleaf/main.tex", "overleaf/references.bib", "overleaf/ISARC.sty"} <= shipped  # item 4
    en = {p for p in _tracked() if p.startswith("data/v4/registration/en/")}
    assert len(en) == 8 and en <= shipped  # item 1: 7 translations and their README
    for name in ("WP1-operators-v1.md", "WP3-analysis-v1.md", "WP3-analysis-DEVIATIONS.md", "WP4-before.md",
                 "WP4-before-DEVIATIONS.md", "WP4-after.md", "WP4-after-DEVIATIONS.md"):  # item 3
        assert name in allow.store


def test_readme_explains_the_registration_replacements(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    for phrase in ("internal names replaced by the stand-ins", "time-zone labels and UTC offsets become \"(local time)\"",
                   "registered digest is its `source_sha256`", "unreplaced originals will be published after review",
                   "English translations' first lines pin the originals' registered digests",
                   "`data/derived/macros.tsv`", "`<path>` for the root of an absolute path",
                   # review of round 4 (I1): the stand-ins and "(local time)" are the documents'; code and data files
                   # keep their offsets, and an untouched one is the registered bytes
                   "The registration documents in `registration/` (the `.md` files)",
                   "the rewritten files' digests differ from the registered ones (a registered code or data file that "
                   "no replacement touches is the registered bytes)",
                   "the registered code and data files keep their recorded offsets"):
        assert phrase in readme, phrase
    assert "kept verbatim" not in readme
    assert "Because of these replacements the files' digests differ" not in readme
    assert "The registration files, their translations" not in readme


# --------------------------------------------------------------------------------------------------- A-7 items 6, 7

def test_tz_files_get_the_time_zone_entries_only():
    text = "### A1 (2026-11-24T18:01+1100): rule 5, PM R118, Lane C\n- at 13:47 +11:00 and 16:38 AEDT\n"
    out, hits = ea.replace_tz_text("data/v4/census/RULES.md", text, ea.TABLE)
    assert out == ("### A1 (2026-11-24T18:01 (local time)): rule 5, PM R118, Lane C\n"
                   "- at 13:47 (local time) and 16:38 (local time)\n")
    assert hits["G03"] == 2 and hits["G04"] == 1 and ea.tz_residue(out) == 0
    assert ea.replace_tz_text("data/v4/census/RULES.md", out, ea.TABLE)[0] == out


def test_tz_scan_rule_is_scoped_to_the_replaced_files(rules):
    planted = b"### A1 (2026-11-24T18:01+1100): x\n"
    for path in ("data/v4/census/RULES.md", "registration/WP1.md", "anon.zip!anon/data/v4/census/RULES.md"):
        assert "x:tz" in _ids(ea.scan_bytes(path, planted, rules)), path
    assert "x:tz" not in _ids(ea.scan_bytes("data/v4/wp4_after/notes.md", planted, rules))
    assert "x:tz" not in _ids(ea.scan_bytes("data/v4/census/RULES.md", b"18:01 (local time)\n", rules))


def test_export_replaces_a_tz_file_and_keeps_its_source_sha256(tmp_path):
    rules_md = b"# Rules\n\n### A1 (2026-11-24T18:01+1100): x\n"
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={"data/v4/census/RULES.md": rules_md})
    result, _ = run_export(tmp_path, repo, store, allowlist)
    entry = next(e for e in result.files if e["path"] == "data/v4/census/RULES.md")
    assert (tmp_path / "out/anon/data/v4/census/RULES.md").read_bytes() == (
        b"# Rules\n\n### A1 (2026-11-24T18:01 (local time)): x\n")
    assert entry["source_sha256"] == _sha(rules_md) and entry["registration_hits"] == {"G03": 1}
    assert entry["table_hits"] == {}


def test_split_name_and_the_chinese_file_name():
    halves = '["Scene" + "Lab", "scene" + "lab"]'.replace("Scene", SYSTEM[:5]).replace("scene", SYSTEM[:5].lower())
    assert ea.apply_table(halves, ea.TABLE)[0] == '["Anon" + "Sys", "anon" + "sys"]'
    assert ea.apply_table('README_FILE: Final = "说明.md"', ea.TABLE)[0] == 'README_FILE: Final = "instructions-zh.md"'
    assert ea.apply_table("study/author_check/pack/说明.md", ea.TABLE)[0] == "study/author_check/pack/instructions-zh.md"


def test_real_tz_file_and_author_check():
    text = (ea.REPO_ROOT / "data/v4/census/RULES.md").read_text(encoding="utf-8")
    out, hits = ea.replace_tz_text("data/v4/census/RULES.md", text, ea.TABLE)
    assert ea.tz_residue(out) == 0 and sum(v for k, v in hits.items() if k.startswith("G")) >= 6
    allow = ea.parse_allowlist(ea.ALLOWLIST_DEFAULT.read_text(encoding="utf-8"))
    shipped = set(ea.select(_tracked(), allow).shipped)
    assert {"study/author_check/build.py", "tests/test_author_check.py", "data/v4/census/RULES.md"} <= shipped
    assert "tests/test_author_check.py" not in allow.closure_drop
    assert all(ea.apply_table(p, ea.TABLE)[0].isascii() for p in shipped)


# --------------------------------------------------------------------------------------------------- PM R428

def test_generated_conftest_skips_every_accepted_failure(tmp_path, monkeypatch):
    extra = {
        "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n",
        "tests/test_missing.py": b"from pathlib import Path\n\ndef test_raw():\n    Path('data/raw/r.json').read_text()\n"
                                 b"\ndef test_ok():\n    assert True\n",
        "tests/test_macros.py": b"from pathlib import Path\n\ndef test_tsv():\n"
                                b"    Path('data/derived/macros.tsv').read_text()\n",
        "tests/test_import.py": b"import json\nDOC = json.loads(open('data/raw/x.json').read())\n\ndef test_x():\n    pass\n",
        "tests/test_keep.py": b"def test_free():\n    assert True\n\ndef test_needs():\n    import analysis.private\n",
    }
    allow = ALLOW + "include pyproject.toml\nclosure-keep tests/test_keep.py  imports analysis.private in one test\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    result, logs = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    anon = tmp_path / "out/anon"
    rows = [line.split("\t") for line in (anon / "tests/NEEDS_CAMERA_READY_DATA.txt").read_text().splitlines()]
    assert {(r[0], r[1]) for r in rows} == {
        ("tests/test_missing.py::test_raw", "missing-input"), ("tests/test_macros.py::test_tsv", "macros.tsv"),
        ("tests/test_import.py", "missing-input"), ("tests/test_keep.py::test_needs", "missing-input")}
    assert all(len(r) == 3 and r[2] for r in rows)
    assert (anon / "tests/conftest.py").read_text() == ea.CONFTEST_TEXT
    assert result.counts["bundle_failed"] == 0 and result.counts["bundle_errors"] == 0
    assert result.counts["bundle_skipped"] == 4 and result.counts["bundle_passed"] == 2  # test_ok, test_free
    assert "tests/test_keep.py" in {e["path"] for e in result.files}
    assert any("closure keep (reviewed): tests/test_keep.py" in line for line in logs)
    readme = " ".join((anon / "README.md").read_text().split())
    assert "it skips the 3 tests and 1 test file" in readme and "0 failed and 0 errors" in readme
    assert "1 reads `data/derived/macros.tsv`" in readme
    # a node the list misses still fails with the conftest: the export stops
    real = ea.skip_list
    monkeypatch.setattr(ea, "skip_list", lambda f, t: b"".join(
        line + b"\n" for line in real(f, t).splitlines() if not line.startswith(b"tests/test_macros.py")))
    with pytest.raises(ea.ExportError, match="1 bundle tests still fail or error with the generated conftest"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)


def test_closure_keep_must_be_a_test_the_closure_would_drop(tmp_path):
    allow = ALLOW + "closure-keep tests/test_m.py  imports nothing unshipped\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow)
    with pytest.raises(ea.ExportError, match="closure-keep lines that are not a shipped test"):
        run_export(tmp_path, repo, store, allowlist)
    allow = ALLOW.replace("closure-drop tests/test_drop.py  imports analysis.private (not shipped)\n",
                          "closure-keep tests/test_drop.py  imports analysis.private\n")
    repo, store, allowlist, _ = synthetic(tmp_path / "b", allow=allow)
    result, _ = run_export(tmp_path / "b", repo, store, allowlist)
    assert "tests/test_drop.py" in {e["path"] for e in result.files} and result.closure_drops == {}


def test_skip_reasons():
    base = {"changed_files_named": ["data/a.json"], "exception": "OSError"}
    assert "macros.tsv" in ea.skip_reason({**base, "category": "missing-input", "macros_tsv": True})
    assert "OSError" in ea.skip_reason({**base, "category": "missing-input", "macros_tsv": False})
    assert "data/a.json" in ea.skip_reason({**base, "category": "stale-pin"})
    assert "(reviewed)" in ea.skip_reason({**base, "category": "reviewed"})
    with pytest.raises(ea.ExportError, match="no skip"):
        ea.skip_reason({**base, "category": "replacement"})


def test_readme_names_the_internal_labels_and_the_working_language(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    assert "keep the project's internal labels as they are" in readme and "name no person" in readme
    assert "written in the authors' working language" in readme and "`data/v4/registration/en/`" in readme


def test_reviewed_failure_on_a_value_replaced_in_the_test_itself(tmp_path):
    tz_test = b"import zoneinfo\n\ndef test_tz():\n    zoneinfo.ZoneInfo('Australia/Sydney')\n"
    extra = {"tests/test_tz.py": tz_test, "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    allow = ALLOW + "include pyproject.toml\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    line = "\t".join(["reviewed-failure", "tests/test_tz.py::test_tz", "tests/test_tz.py", "ZoneInfoNotFoundError@4",
                      "the table turns the zone name into <tz>"]) + "\n"
    allowlist.write_text(allow + line, encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests["tests/test_tz.py::test_tz"]["category"] == "reviewed"
    row = (tmp_path / "out/anon/tests/NEEDS_CAMERA_READY_DATA.txt").read_text().split("\t")
    assert row[1] == "reviewed-value" and "a value in tests/test_tz.py that the test uses at line 4" in row[2]
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    assert "1 uses a value that the export replaced in the test" in readme
    assert result.counts["bundle_failed"] == 0 and result.counts["bundle_skipped"] == 1
    # another test file's line is not this form: a unique basename must still be named
    other = line.replace("tests/test_tz.py\tZone", "tests/test_m.py\tZone")
    allowlist.write_text(allow + other, encoding="utf-8")
    with pytest.raises(ea.ExportError, match="reviewed-failure lines do not hold"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)


# --------------------------------------------------------------------------------------------------- PM R430

@pytest.mark.parametrize("given, want", [
    ("2026-11-06T18:40:35+11:00", "2026-11-06T07:40:35+00:00"),
    ("2026-11-06T08:40:35+11:00", "2026-11-05T21:40:35+00:00"),  # the date moves with the clock
    ("2026-11-24T08:01+1100", "2026-11-23T21:01+0000"),  # no seconds, no colon: the style is kept
    ("2026-11-15 06:58 +1100", "2026-11-14 19:58 +0000"),  # a space before the offset, a space as separator
    ("2026-11-08 22:48:34+11:00,", "2026-11-08 11:48:34+00:00,"),
    ("2026-11-30T23:00:00.123456+11:00", "2026-11-30T12:00:00.123456+00:00"),
    ("2026-11-28T09:15:00+10:30", "2026-11-27T22:45:00+00:00"),
    ("2026-11-30T23:00:00-05:00", "2026-12-01T04:00:00+00:00"),  # other offsets the same way
    ("2026-11-30T23:00:00+00:00", "2026-11-30T23:00:00+00:00"),  # already UTC
    ("2026-11-30T23:00:00Z", "2026-11-30T23:00:00Z"),
    ("2026-13-30T23:00:00+11:00", "2026-13-30T23:00:00+11:00"),  # not a date: kept
    ("12026-11-30T23:00:00+11:00", "12026-11-30T23:00:00+11:00"),  # not a complete timestamp: kept
    ("2026-11-30T23:00:00+11:00:00", "2026-11-30T23:00:00+11:00:00"),
    ("2026-11-30", "2026-11-30"), ("23:00:00+11:00", "23:00:00+11:00"),  # a lone date or clock is not touched
    ("2026-11-12T10:44+11:00: `x`", "2026-11-11T23:44+00:00: `x`"),  # a colon after the offset (round 3c, I1)
    ("2026-11-12T10:44+11:00.", "2026-11-11T23:44+00:00."),
    ("2026-11-06T16:56-18:27", "2026-11-06T16:56-18:27"),  # a time range, not an offset (round 3c, M1)
    ("2026-11-06T16:56+1500", "2026-11-06T16:56+1500"),
])
def test_utc_timestamps(given, want):
    out, n = ea.utc_timestamps(given)
    assert out == want and n == (given != want)
    assert ea.utc_timestamps(out) == (out, 0)


@pytest.mark.parametrize("given, want, rule", [
    ("appended 2026-11-20 00:52 AEDT): x", "appended 2026-11-20 00:52 (local time)): x", "Z02"),
    ("D15 (appended 10:18 AEDT)", "D15 (appended 10:18 (local time))", "Z02"),
    ("2026-11-15 07:02:46 AEDT", "2026-11-15 07:02:46 (local time)", "Z02"),
    ("07:52:37 PM AEST", "07:52:37 PM (local time)", "Z02"),
    ('created="Wed Nov 18 23:32:22 AEDT 2026 (SYNTHETIC)"', 'created="Wed Nov 18 23:32:22 (local time) 2026 (SYNTHETIC)"',
     "Z02"),
    ("the AEDT clock", "the (local time) clock", "Z03"),
    ("(appended 2026-11-16T14:04:48+11:00, PM R301)", "(appended 2026-11-16T14:04:48 (local time), PM R301)", "Z01"),
    ("### A1 (2026-11-24T18:01+1100): x", "### A1 (2026-11-24T18:01 (local time)): x", "Z01"),
    ("fixed 2026-11-15 06:58 +1100", "fixed 2026-11-15 06:58 (local time)", "Z01"),
    ("at 13:47+11:00 and 16:38 +11", "at 13:47 (local time) and 16:38 (local time)", "Z04"),
    ("format ``2026/11/24 3:45:12 PM GMT+11``.", "format ``2026/11/24 3:45:12 PM GMT+hh``.", "Z05"),
    ('``offset`` ("UTC+11", "UTC+10:30", "UTC+00")', '``offset`` ("UTC+hh", "UTC+hh:mm", "UTC+00")', "Z05"),
    ("01:00 on the 7th at +11:00, after", "01:00 on the 7th at (local time), after", "Z05"),
    ("never ``/mnt/cold``).", "never ``<path>``).", "Z06"),
    # review of round 3c, I1: punctuation after an offset ends it; replaced, not only a scan hit
    ("- Lane G, 2026-11-12T10:44+11:00: `safety-review/x.md`", "- Lane G, 2026-11-12T10:44 (local time): "
     "`safety-review/x.md`", "Z01"),
    ("at 16:38 +11.", "at 16:38 (local time).", "Z04"),
    ("at 16:38 +11, then", "at 16:38 (local time), then", "Z04"),
    ("at 13:47+11:00.", "at 13:47 (local time).", "Z04"),
    ("at 13:47+11:00: x", "at 13:47 (local time): x", "Z04"),
    ("on the 7th at +11:00: x", "on the 7th at (local time): x", "Z05"),
    ("(UTC+11:00): x", "(UTC+hh:mm): x", "Z05"),
    # review of round 3c, M6: an offset in a format example stays a format
    ("Accepted: ISO 8601 with an offset (``2026-11-24T15:45:12+11:00``, ``...Z``)",
     "Accepted: ISO 8601 with an offset (``2026-11-24T15:45:12+hh:mm``, ``...Z``)", "Z08"),
    ("abbreviation and a +11:00 offset), to be fixed", "abbreviation and a +hh:mm offset), to be fixed", "Z08"),
    ("written `+1100` or `16:38 +11`", "written `+hhmm` or `16:38 +hh`", "Z08"),
    # review of round 3d, m1: compact timestamps, a "Z" after an offset, short offsets in parentheses or named so
    ("at 20261202T093000+1100 x", "at 20261202T093000 (local time) x", "Z09"),
    ("the T0930+1100 run", "the T0930 (local time) run", "Z09"),
    ("(20261202T0930+11).", "(20261202T0930 (local time)).", "Z09"),
    ("at 2026-11-06T18:40+11:00Z.", "at 2026-11-06T18:40 (local time).", "Z01"),
    ("at +11:00Z, then", "at (local time), then", "Z05"),
    ("at 13:47+11:00Z", "at 13:47 (local time)", "Z04"),
    ("the +11 offset", "the +hh offset", "Z08"),
    ("stamped (+11) and (+11:00)", "stamped (local time) and (local time)", "Z05"),
    ("in `20261202T093000+1100` form", "in `20261202T093000+hhmm` form", "Z08"),

    ("under /data and /mnt/cold", "under <path> and <path>", "Z07"),
])
def test_prose_text(given, want, rule):
    out, hits = ea.prose_text(given)
    assert out == want and hits[rule] >= 1
    assert ea.prose_text(out) == (out, Counter())
    assert not ea.TZ_LEFT.search(out) and "AEDT" not in out


def test_prose_text_keeps_what_is_not_a_time_zone_or_a_root():
    for kept in ("root/data/v4/x", "``root``/data/<segment>/", "<repo>/data/{stage31,site}/records", "x/mnt/y",
                 "UTC−12 (anywhere on earth)", "+1 run", "at 13:47 local", "the /database/ page", "2026-11-24",
                 "the +00:00 stamp sorts first", "2026-11-30T23:00:00+00:00", "14:00Z", "U+2212 becomes MINUS",
                 # review of round 3c, M1: not offsets (a ratio, a count, a time range, a clock with seconds)
                 "ratio 1:10 +5 more", "+1500 units", "16:56-18:27", "from 2026-11-06T16:56-18:27 on",
                 "2026-11-06T16:56-12:30", "23:00:00+11:00:00", "the UTC+00: stamp", "UTC+15", "+11.5 points",
                 "`2026-11-30T23:00:00+00:00` sorts", "a +00:00 offset",
                 # review of round 3d: zero offsets in the new forms; m2: a scale or ratio is not a clock
                 "20261202T093000+0000", "2026-11-30T23:00:00+00:00Z", "(+00:00)", "scale 1:50 +10 cm",
                 "at 1:50 +10", "x20261202T093000+1100"):
        assert ea.prose_text(kept) == (kept, Counter()), kept
        assert not ea.TZ_LEFT.search(kept), kept


def test_tz_offset_backstop_is_independent_of_the_replacement(rules):
    """Review of round 3d, m1: x:tz-offset finds a "+hh" offset in prose whatever surrounds it, so a form the
    replacement misses still stops the export; the replaced forms leave none."""
    for planted in ("20261202T093000+1100", "T0930+1100", "+11:00Z", "the +11 offset", "(+11)", "x093000+1100",
                    "``+11``", "scale 1:50 +10 cm", "+0930 x"):
        assert ea.TZ_OFFSET_ANY.search(planted), planted
        assert "x:tz-offset" in _ids(ea.scan_bytes("eval_v4/README.md", f"at {planted}\n".encode(), rules)), planted
        assert "x:tz-offset" in _ids(ea.scan_bytes("analysis/m.py", f"# at {planted}\nX = 1\n".encode(), rules))
    for kept in ("U+2212", "+1 run", "+00:00", "+0000", "2026-11-30T23:00:00+00:00", "+1500 units", "+15", "x+11",
                 "ratio 1:10 +5", "a_+11"):
        assert not ea.TZ_OFFSET_ANY.search(kept), kept
    # not prose: code values and data keep their offsets (fallback (c))
    code = b'T = "20261202T093000+1100"  # recorded\n'
    assert "x:tz-offset" not in _ids(ea.scan_bytes("analysis/m.py", code, rules))
    assert "x:tz-offset" not in _ids(ea.scan_bytes("data/v4/x.md", b"at +11\n", rules))
    assert "x:tz-offset" not in _ids(ea.scan_bytes("eval_v4/README.md", b"at +11\n", ea.scan_rules(DENYLIST,
                                                                                                    rule_set="r428")))
    for line in ("at 20261202T093000+1100 x", "the +11 offset", "(+11)", "at +11:00Z, then", "13:47+11:00Z"):
        assert not ea.TZ_OFFSET_ANY.search(ea.prose_text(line)[0]), line


def test_export_stops_on_a_backstop_hit(tmp_path):
    """Review of round 3d, m1: a prose offset the replacement does not take ("``+11``" in a literal) stops the
    export."""
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={"eval_v4/NOTES.md": b"Written ``+11`` here.\n"})
    logs: list[str] = []
    with pytest.raises(ea.ExportError, match="scan: "):
        ea.export(repo, tmp_path / "out", store, allowlist, DENYLIST, log=logs.append, deferred_set=SYN_DEFERRED)
    assert any("x:tz-offset" in line and "eval_v4/NOTES.md" in line for line in logs), logs[-5:]


def test_tz_values_write_the_abbreviation_as_local_time_and_keep_offsets():
    code = 'T = "2026-11-06T18:40:35+11:00"\nC = "Sun Nov 22 10:00:00 AM AEDT 2026"\nZ = "GMT+11"\n'
    out, hits = ea.tz_values(code)
    assert out == code.replace("10:00:00 AM AEDT", "10:00:00 AM (local time)")
    assert hits == Counter({"Z02": 1})


PROSE_PY = '''"""Module doc: written 2026-11-16T14:04:48+11:00 under /mnt/cold."""
import pytest

STAMP = "2026-11-16T14:04:48+11:00"  # recorded 2026-11-16T14:04:48+11:00 on /mnt/cold
CHECK = ("/mnt/", "/data/")
NAME = "é" * 3; OTHER = "/mnt/cold"  # é before the span: columns are characters


class K:
    """Class doc (10:18 AEDT)."""

    def f(self):
        """Function doc, ``2026/11/24 3:45:12 PM GMT+11``."""
        return "/mnt/cold" not in STAMP


@pytest.mark.skipif(True, reason="needs /mnt/cold")
def test_x():
    pytest.skip("needs " + "x" + f"{STAMP} on /mnt/fast")
    pytest.skip("needs /mnt/cold")
    pytest.importorskip("numpy", reason="no numpy on /mnt/x")
'''


def test_python_prose_spans_and_python_prose():
    spans = [PROSE_PY[a:b] for a, b in ea.python_prose_spans(PROSE_PY)]
    assert spans[0].startswith('"""Module doc') and "# recorded" in spans[1] and "# é before" in spans[2]
    assert '"""Class doc (10:18 AEDT)."""' in spans and '"needs /mnt/cold"' in spans
    assert not any(s == '"2026-11-16T14:04:48+11:00"' or s == '"/mnt/cold"' for s in spans)
    out, hits = ea.python_prose(PROSE_PY)
    assert 'STAMP = "2026-11-16T14:04:48+11:00"  # recorded 2026-11-16T14:04:48 (local time) on <path>' in out
    assert '"""Module doc: written 2026-11-16T14:04:48 (local time) under <path>."""' in out
    assert 'CHECK = ("/mnt/", "/data/")' in out and 'OTHER = "/mnt/cold"' in out  # code is kept
    assert 'return "/mnt/cold" not in STAMP' in out
    assert '"""Class doc (10:18 (local time))."""' in out and "``2026/11/24 3:45:12 PM GMT+hh``" in out
    assert 'reason="needs <path>"' in out and 'pytest.skip("needs <path>")' in out
    assert 'f"{STAMP} on <path>"' in out  # the first argument of skip, an f-string part included
    assert 'reason="no numpy on <path>"' in out and 'importorskip("numpy"' in out
    assert hits["Z01"] == 2 and hits["Z02"] == 1 and hits["Z05"] == 1 and hits["Z06"] == 6
    assert ea.python_prose(out) == (out, Counter())
    compile(out, "x.py", "exec")
    with pytest.raises(ea.ExportError, match="cannot parse"):
        ea.python_prose("def (:\n")


def test_replace_tz_prose_by_kind_of_file():
    md = "Fixed 2026-11-15T12:39:22+11:00 (AEDT 10:18 AEDT), read from /mnt/cold.\n"
    assert ea.replace_tz_prose("eval_v4/README.md", md)[0] == (
        "Fixed 2026-11-15T12:39:22 (local time) ((local time) 10:18 (local time)), read from <path>.\n")
    for data in ("data/derived/review_v1_tables.md", "data/v4/x.json", "tests/fixtures/x.json"):
        assert ea.replace_tz_prose(data, md)[0] == (
            "Fixed 2026-11-15T12:39:22+11:00 ((local time) 10:18 (local time)), read from /mnt/cold.\n"), data
    assert ea.is_prose_md("eval_v4/README.md") and ea.is_prose_md("README.md")
    assert not ea.is_prose_md("data/v4/registration/en/README.md") and not ea.is_prose_md("registration/WP1.md")


def test_table_data_disk_roots_and_zone_names():
    cases = {
        '"/data/scenelab-evidence/pilot-v1/raw/ledger.jsonl"': '"<path>/pilot-v1/raw/ledger.jsonl"',
        '"/data/scenelab-tmp/lane-e/x.json"': '"<path>/lane-e/x.json"',
        '"/data/site/records/s31-1.json"': '"<path>/site/records/s31-1.json"',
        "``/data/<set>/records``": "``<path>/<set>/records``",
        'ZoneInfo("Australia/Melbourne")': 'ZoneInfo("<tz>")',
    }
    for given, want in cases.items():
        assert ea.apply_table(given, ea.TABLE)[0] == want, given
    for kept in ('FORBIDDEN = ("/mnt/", "/data/", "<path>/")', "root/data/v4/x", "<repo>/data/{stage31,site}/x",
                 "``root``/data/<segment>/", "tmp_path / \"root/data/MANIFEST.json\"", "x/data/MANIFEST.json"):
        assert ea.apply_table(kept, ea.TABLE)[0] == kept, kept


def test_r430_scan_rules(rules):
    for planted, rule in ((b"x AEDT y\n", "x:tz-name"), (b'"Australia/Melbourne"\n', "x:tz-name"),
                          (b'{"p": "/data/site/x.json"}\n', "x:data-root")):
        assert rule in _ids(ea.scan_bytes("data/v4/x.json", planted, rules)), planted
    clean = b'FORBIDDEN = ("/mnt/", "/data/")\nT = "2026-11-06T18:40:35+11:00"\nC = "/mnt/cold" in x\n'
    assert not {"x:tz-prose", "x:mnt-root", "x:data-root"} & _ids(ea.scan_bytes("analysis/m.py", clean, rules))
    for planted, rule in ((b"# at 2026-11-06T18:40:35+11:00\n", "x:tz-prose"), (b'"""Under /mnt/cold."""\n', "x:mnt-root"),
                          (b'import pytest\npytest.skip("needs /mnt/cold")\n', "x:mnt-root"),
                          (b"# UTC+11\n", "x:tz-prose")):
        assert rule in _ids(ea.scan_bytes("analysis/m.py", planted, rules)), planted
    assert "x:tz-prose" in _ids(ea.scan_bytes("eval_v4/README.md", b"at 2026-11-06T18:40:35+11:00\n", rules))
    assert "x:tz-prose" in _ids(ea.scan_bytes("anon.zip!anon/eval_v4/README.md", b"at 18:40 +11\n", rules))
    assert "x:tz-prose" not in _ids(ea.scan_bytes("eval_v4/README.md", b"at 2026-11-06T07:40:35+00:00\n", rules))
    assert "x:tz-prose" not in _ids(ea.scan_bytes("data/v4/x.md", b"at 2026-11-06T18:40:35+11:00\n", rules))
    assert "x:mnt-root" in _ids(ea.scan_bytes("data/v4/x.json", b'{"p": "/mnt/cold"}\n', rules))


MAIN_TZ = """\\documentclass{article}
% >>> generated by analysis/make_all.py: numbers -- do not edit
\\newcommand{\\FormAt}{2026-11-23T19:06:44+11:00}
\\newcommand{\\FormDate}{23 November 2026}
\\newcommand{\\FormOffset}{UTC+11}
\\newcommand{\\Other}{UTC+00}
% <<< generated: numbers
\\begin{document}
\\FormDate{}
\\end{document}
"""


def test_utc_macros_in_the_submission_source():
    out = ea.submission_source(MAIN_TZ)
    assert "\\newcommand{\\FormAt}{2026-11-23T08:06:44+00:00}\n" in out
    assert "\\newcommand{\\FormOffset}{UTC+00}\n" in out and "\\newcommand{\\FormDate}{23 November 2026}\n" in out
    assert ea.submission_source(out) == out
    with pytest.raises(ea.ExportError, match="FormAt carry a time zone and are used in the text"):
        ea.submission_source(MAIN_TZ.replace("\\FormDate{}\n", "\\FormDate{} \\FormAt{}\n"))


def test_real_submission_source_writes_the_form_close_in_utc():
    out = ea.submission_source((ea.REPO_ROOT / "overleaf/main.tex").read_text(encoding="utf-8"))
    lines = [ln for ln in out.splitlines() if ln.startswith("\\newcommand{\\WpTenFormClosed")]
    assert lines == ["\\newcommand{\\WpTenFormClosedAt}{2026-11-23T08:06:44+00:00}",
                     "\\newcommand{\\WpTenFormClosedDate}{23 November 2026}",
                     "\\newcommand{\\WpTenFormClosedDateAoE}{22 November 2026}",
                     "\\newcommand{\\WpTenFormClosedOffset}{UTC+00}"]
    assert not ea.TZ_LEFT.search(out) and not re.search(r"\+11|AEDT", out)


def test_export_applies_the_prose_rules_and_reports_them(tmp_path):
    extra = {
        "analysis/when.py": b'"""Fixed 2026-11-15T12:39:22+11:00."""\nT = "2026-11-15T12:39:22+11:00"  # 10:18 AEDT\n',
        "data/v4/when.json": b'{"at": "2026-11-15T12:39:22+11:00", "p": "/data/site/r.json"}\n',
    }
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files=extra)
    result, _ = run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    assert (anon / "analysis/when.py").read_text() == (
        '"""Fixed 2026-11-15T12:39:22 (local time)."""\nT = "2026-11-15T12:39:22+11:00"  # 10:18 (local time)\n')
    assert (anon / "data/v4/when.json").read_text() == '{"at": "2026-11-15T12:39:22+11:00", "p": "<path>/site/r.json"}\n'
    entry = next(e for e in result.files if e["path"] == "analysis/when.py")
    assert entry["prose_hits"] == {"Z01": 1, "Z02": 1} and entry["table_hits"] == {}
    assert result.prose_hits["Z01"] == 1
    assert next(e for e in result.files if e["path"] == "data/v4/when.json")["table_hits"] == {"E42": 1}


def test_readme_r430_wording(tmp_path):
    repo, store, allowlist, _ = synthetic(tmp_path)
    run_export(tmp_path, repo, store, allowlist)
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    assert "supplement" not in readme and "a mount point, the data disk" not in readme
    assert "keeps the literal patterns it checks for" in readme
    assert "time-zone names and abbreviations are removed" in readme and "written \"(local time)\"" in readme
    assert "keep the UTC offset they were recorded with" in readme and "converted" not in readme
    assert "written in UTC here" in readme
    # review of round 3c, I2: the two macros are the exception; M5: only the rewritten files' digests differ
    assert ("keep the UTC offset they were recorded with, except the two unused macros in `overleaf/main.tex` (see "
            "Layout), which are written in UTC") in readme
    assert "every sha256 value" not in readme and "will not match" not in readme
    assert "Only the files rewritten this way have digests that differ from the originals'" in readme
    assert "every other file listed there with a `source_sha256` is the original byte for byte" in readme
    # review of round 3d, m4: the generated files have no original
    assert "have no original, and their `source_sha256` is null" in readme
    assert "`UTC+hh` or `+hh:mm`" in readme


def test_tests_note_counts_files_and_agrees_in_number():
    note = ea.tests_note({"passed": 1, "skipped": 4, "failed": 0, "errors": 0},
                         {"missing-input": 2, "stale-pin": 1, "reviewed-value": 1, "files": 1})
    assert "it skips the 3 tests and 1 test file (a file that cannot be imported here" in note
    assert "2 need an input" in note and "1 pins the sha256" in note and "1 uses a value" in note
    note = ea.tests_note({"passed": 1, "skipped": 4, "failed": 0, "errors": 0}, {"missing-input": 4, "files": 2})
    assert "it skips the 2 tests and 2 test files (files that cannot be imported here, each counted once" in note
    note = ea.tests_note({"passed": 1, "skipped": 1, "failed": 0, "errors": 0}, {"macros.tsv": 1})
    assert "it skips the 1 test listed" in note and "1 reads `data/derived/macros.tsv`" in note


def test_stale_pin_reason_names_the_pinned_file():
    reason = ea.skip_reason({"category": "stale-pin", "changed_files_named": [], "exception": "AssertionError",
                             "pinned": ["data/v4/census/RULES.md"]})
    assert reason == "pins the sha256 of the original bytes of data/v4/census/RULES.md, which the export rewrote"
    assert "a file the export rewrote" in ea.skip_reason({"category": "stale-pin", "changed_files_named": [],
                                                         "exception": "AssertionError"})


def test_stale_pin_lists_the_pinned_file_end_to_end(tmp_path):
    data = b'{"p": "/home/someone/x"}\n'
    test = ("import hashlib\nfrom pathlib import Path\n\ndef test_pin():\n"
            f"    assert hashlib.sha256(Path('data/p.json').read_bytes()).hexdigest() == '{_sha(data)}'\n").encode()
    extra = {"data/p.json": data, "tests/test_pin.py": test,
             "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    repo, store, allowlist, _ = synthetic(tmp_path, allow=ALLOW + "include pyproject.toml\n", extra_files=extra)
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests["tests/test_pin.py::test_pin"]["pinned"] == ["data/p.json"]
    rows = (tmp_path / "out/anon/tests/NEEDS_CAMERA_READY_DATA.txt").read_text().splitlines()
    assert "tests/test_pin.py::test_pin\tstale-pin\tpins the sha256 of the original bytes of data/p.json, which the " \
           "export rewrote" in rows


def test_reviewed_value_in_a_helper_module_of_the_tests(tmp_path):
    extra = {"tests/synth.py": b"ZONE = 'Australia/Melbourne'\n",
             "tests/test_zone.py": b"import zoneinfo\n\nfrom tests import synth\n\n\ndef test_zone():\n"
                                   b"    zoneinfo.ZoneInfo(synth.ZONE)\n",
             "tests/__init__.py": b"",
             "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    allow = ALLOW + "include pyproject.toml\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    line = "\t".join(["reviewed-failure", "tests/test_zone.py::test_zone", "tests/synth.py", "ZoneInfoNotFoundError@7",
                      "the table turns the synthetic zone name into <tz>"]) + "\n"
    allowlist.write_text(allow + line, encoding="utf-8")
    result, _ = run_export(tmp_path, repo, store, allowlist, bundle_tests=True)
    assert result.bundle_tests["tests/test_zone.py::test_zone"]["category"] == "reviewed"
    row = (tmp_path / "out/anon/tests/NEEDS_CAMERA_READY_DATA.txt").read_text().split("\t")
    assert row[1] == "reviewed-value"
    assert "a value in tests/synth.py that the test uses through line 7 of the test file" in row[2]
    assert result.counts["bundle_failed"] == 0
    # a test_*.py file is not a helper module: its basename must still be named
    node, sources = "tests/test_zone.py::test_zone", {"tests/test_zone.py": extra["tests/test_zone.py"].decode()}
    assert not ea._value_file("tests/test_other.py", node, sources)
    assert ea._value_file("tests/synth.py", node, sources) and ea._value_file("tests/test_zone.py", node)


def test_value_file_is_an_imported_python_helper_module():
    """Review of round 3c, M2: only a .py helper module the named test file imports."""
    node = "tests/eval_v4/test_h.py::test_h"
    sources = {"tests/eval_v4/test_h.py": "import json\nfrom tests import synth\nfrom helper import Y\n"
                                          "from .near import Z\n"}
    assert ea._value_file("tests/synth.py", node, sources)
    assert ea._value_file("tests/eval_v4/helper.py", node, sources)  # a sibling on the test's path
    assert ea._value_file("tests/eval_v4/near.py", node, sources)  # a relative import
    for path in ("tests/other.py", "tests/fixtures/synth.json", "tests/synth.json", "tests/eval_v4/test_other.py",
                 "analysis/synth.py", "tests/fixtures/helper.py"):
        assert not ea._value_file(path, node, sources), path
    assert not ea._value_file("tests/synth.py", node)  # without the test file's text: refused
    assert not ea._value_file("tests/synth.py", node, {"tests/eval_v4/test_h.py": "def (:\n"})


def test_reviewed_value_line_on_a_fixture_the_test_does_not_import_does_not_hold(tmp_path):
    extra = {"tests/fixtures/zone.json": b'{"zone": "Australia/Melbourne"}\n',
             "tests/test_zone.py": b"import json, zoneinfo\nfrom pathlib import Path\n\n\ndef test_zone():\n"
                                   b"    zoneinfo.ZoneInfo(json.loads(Path('tests/fixtures/zone.json').read_text())"
                                   b"['zone'])\n",
             "pyproject.toml": b"[tool.pytest.ini_options]\npythonpath = [\".\"]\n"}
    allow = ALLOW + "include pyproject.toml\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    line = "\t".join(["reviewed-failure", "tests/test_zone.py::test_zone", "tests/fixtures/zone.json",
                      "ZoneInfoNotFoundError@6", "the table turns the zone name into <tz>"]) + "\n"
    allowlist.write_text(allow + line, encoding="utf-8")
    with pytest.raises(ea.ExportError, match="reviewed-failure lines do not hold"):
        run_export(tmp_path, repo, store, allowlist, bundle_tests=True)


def test_tz_left_scan_pattern():
    assert not ea.TZ_LEFT.search("U+2212 becomes MINUS") and ea.TZ_LEFT.search("at +11:00,")
    assert not ea.TZ_LEFT.search("2026-11-30T23:00:00+00:00") and ea.TZ_LEFT.search("18:01 +11")
    # review of round 3c, I1: an offset before punctuation is a hit (and prose_text replaces it, test_prose_text)
    for left in ("2026-11-12T10:44+11:00: `x`", "16:38 +11.", "+11:00, then", "13:47+11:00.", "at 16:38 +11, then",
                 "(UTC+11): x", "2026-11-08T18:27:30+11:00, found"):
        assert ea.TZ_LEFT.search(left), left
        assert not ea.TZ_LEFT.search(ea.prose_text(left)[0]), left


def test_real_format_examples_stay_formats():
    """Review of round 3c, M6: the two docstrings / comments the review names."""
    wp10 = ea.python_prose((ea.REPO_ROOT / "analysis/wp10.py").read_text(encoding="utf-8"))[0]
    assert "ISO 8601 with an offset (``2026-11-24T15:45:12+hh:mm``, ``...Z``)" in wp10
    assert "``2026/11/24 3:45:12 PM GMT+hh``" in wp10 and "(local time)``" not in wp10
    supp = ea.python_prose((ea.REPO_ROOT / "tests/test_supplement.py").read_text(encoding="utf-8"))[0]
    assert "a +hh:mm offset" in supp and "a (local time) offset" not in supp


def test_export_scans_with_the_full_rule_set(tmp_path):
    """Review of round 3c, M3: the export (and ``--check``) uses every rule, so a region zone name the table does not
    replace, or a mount point in a data file, stops it."""
    for planted, rule in ((b'{"tz": "Pacific/Auckland"}\n', "x:tz-name"), (b'{"p": "/mnt/x/y"}\n', "x:mnt-root")):
        case = tmp_path / rule.replace(":", "-")
        case.mkdir()
        repo, store, allowlist, _ = synthetic(case, extra_files={"data/v4/planted.json": planted})
        logs: list[str] = []
        with pytest.raises(ea.ExportError, match="scan: "):
            ea.export(repo, case / "out", store, allowlist, DENYLIST, log=logs.append, deferred_set=SYN_DEFERRED)
        assert any(rule in line and "data/v4/planted.json" in line for line in logs), (rule, logs[-5:])
        bad = case / "planted.json"
        bad.write_bytes(planted)
        assert ea.main(["--check", str(bad)]) == 1


def test_rule_sets_name_their_rules(rules):
    """Review of round 3c, M3: a rule set is the set of extra and scoped rule ids it applies."""
    assert rules.rule_set == "r430" and set(ea.RULE_SETS["r430"]) == set(ea._EXTRA_IDS) | set(ea.SCOPED_RULES)
    assert rules.scoped == frozenset(ea.SCOPED_RULES)
    r428 = ea.scan_rules(DENYLIST, rule_set="r428")
    assert r428.scoped == {"x:tz"} and "x:tz-offset" in rules.scoped
    # a scoped rule left out of a set is not applied, whatever the set is called
    no_mnt = dataclasses.replace(rules, rule_set="later", scoped=rules.scoped - {"x:mnt-root"})
    data = b'{"p": "/mnt/cold"}\n'
    assert "x:mnt-root" in _ids(ea.scan_bytes("data/v4/x.json", data, rules))
    assert "x:mnt-root" not in _ids(ea.scan_bytes("data/v4/x.json", data, no_mnt))
    md = b"at 2026-11-06T18:40:35+11:00\n"
    assert "x:tz-prose" in _ids(ea.scan_bytes("eval_v4/README.md", md, no_mnt))
    assert "x:tz" in _ids(ea.scan_bytes("registration/WP1.md", b"at +11:00\n", r428))


def test_scan_rule_sets(rules):
    r428 = ea.scan_rules(DENYLIST, rule_set="r428")
    assert set(rules.ids) - set(r428.ids) == {"x:tz-name", "x:data-root"} and r428.rule_set == "r428"
    for planted in (b"> - 2026-11-06 15:02 AEDT: a message\n", b"to 2026-11-08T18:27:30+11:00, found\n",
                    b'{"p": "/data/site/x.json", "m": "/mnt/cold"}\n'):
        assert ea.scan_bytes("SUPPLEMENT.md", planted, rules), planted
        assert ea.scan_bytes("SUPPLEMENT.md", planted, r428) == [], planted
    assert "x:scenelab" in _ids(ea.scan_bytes("SUPPLEMENT.md", b"scenelab\n", r428))  # the R428 rules still apply
    with pytest.raises(ea.ExportError, match="unknown scan rule set"):
        ea.scan_rules(DENYLIST, rule_set="r1")


# --------------------------------------------------------------------------------------------------- A-7 round 4 (PM R436)

@pytest.mark.parametrize("text", [
    "（它会列出看过文件的登录用户）。",  # WP10-expert-v1.md line 79: the signed-in users of an Activity dashboard
    "Workspace 账号取消「仅限组织内用户」。",  # line 81: a sharing setting
    "所有用户、其他用户、匿名用户、普通用户",
])
def test_a_class_of_users_is_not_the_author(text):
    assert _reg(text) == text
    assert ea.registration_residue(text) == {}


@pytest.mark.parametrize("text, expected", [
    ("照用户的决定", "照 the author 的决定"),
    ("由用户（或经用户同意由 PM）关", "由 the author（或经 the author 同意由 the coordinating agent）关"),
    ("- Drive 显示用户的名字", "- Drive 显示 the author 的名字"),
    ("交给用户的信件副本", "交给 the author 的信件副本"),
])
def test_the_user_is_still_the_author(text, expected):
    assert _reg(text) == expected


def test_real_wp10_keeps_the_generic_users():
    text = _real_store("WP10-expert-v1.md")
    lines = ea.replace_store_text("WP10-expert-v1.md", text, ea.TABLE)[0].splitlines()
    assert "登录用户" in lines[78] and "the author" not in lines[78].split("Activity dashboard")[-1]
    assert "「仅限组织内用户」" in lines[80]


STORE_JSON = json.dumps({"status": "lane_g_v1", "note": "PM R105, Lane C", "at": "2026-11-06T16:52:22+11:00",
                         "path": "/mnt/cold/scenelab-isarc27/v4/registration/x.json",
                         "schema": "lane_g/wp5_templates_labels/v2"}, indent=1).encode() + b"\n"
STORE_PY = (b'"""Screen (Lane G, PM R105), drafted 2026-11-09 01:02 AEDT."""\n'
            b'SCHEMA = "lane_g/wp5_templates_labels/v2"  # PM R105\n')


def test_registration_code_and_data_ship_as_the_repository_copy(tmp_path):
    """PM R436 (3): a registered .json / .py file keeps its identifiers and equals its byte-identical repository copy."""
    allow = ALLOW + "store reg.json\nstore reg_v2.py\n"
    extra = {"eval_v4/registration/reg.json": STORE_JSON, "eval_v4/registration/reg_v2.py": STORE_PY}
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files=extra)
    (store / "reg.json").write_bytes(STORE_JSON)
    (store / "reg_v2.py").write_bytes(STORE_PY)
    result, _ = run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    for name in ("reg.json", "reg_v2.py"):
        assert (anon / "registration" / name).read_bytes() == (anon / "eval_v4/registration" / name).read_bytes()
    shipped = json.loads((anon / "registration/reg.json").read_text())
    assert shipped == {"status": "lane_g_v1", "note": "PM R105, Lane C", "at": "2026-11-06T16:52:22+11:00",
                       "path": "<path>/v4/registration/x.json", "schema": "lane_g/wp5_templates_labels/v2"}
    assert b'SCHEMA = "lane_g/wp5_templates_labels/v2"' in (anon / "registration/reg_v2.py").read_bytes()
    assert b"AEDT" not in (anon / "registration/reg_v2.py").read_bytes()
    by_path = {e["path"]: e for e in result.files}
    assert by_path["registration/reg.json"]["replacement"] == "code-and-data"
    assert by_path["registration/REG.md"]["replacement"] == "registration"
    assert by_path["registration/reg.json"]["source_sha256"] == _sha(STORE_JSON)
    assert "replacement" not in by_path["eval_v4/registration/reg.json"]
    readme = " ".join((anon / "README.md").read_text().split())
    assert "the same file in both places here" in readme


def test_x_tz_rule_skips_registration_code_and_data(rules):
    planted = b'{"at": "2026-11-06T16:52:22+11:00"}\n'
    assert not [h for h in ea.scan_text_file("registration/x.json", planted, rules) if h.rule == "x:tz"]
    assert [h for h in ea.scan_text_file("registration/x.md", planted, rules) if h.rule == "x:tz"]


def test_registration_sums_note_matches_the_sums_exactly():
    listed = ["A.md", "B.md", "old_v1.json", "W/sealed.md", "build.py"]
    note = ea.registration_sums_note(listed, {"A.md": True, "B.md": False}, ["W/sealed.md", "W/other.md"])
    assert note.startswith("`registration/SHA256SUMS` is the registered file verbatim. It lists 5 files: 2 are in")
    assert "1 of them rewritten" in note and "`W/sealed.md`" in note and "`W/other.md`" not in note
    assert "2 other registered files are not in this bundle: `old_v1.json`, `build.py`" in note
    assert "superseded" not in note
    assert ea.registration_sums_note(["A.md"], {"A.md": False}, []).endswith("as failed.")


def test_readme_sums_sentence_from_the_store(tmp_path):
    allow = ALLOW + "store SHA256SUMS\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow)
    reg = (store / "REG.md").read_bytes()
    (store / "SHA256SUMS").write_text(f"{_sha(reg)}  REG.md\n{'0' * 64}  OLD-v1.md\n{'1' * 64}  W/sealed.md\n",
                                      encoding="utf-8")
    run_export(tmp_path, repo, store, allowlist)
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    assert "It lists 3 files: 1 is in `registration/` here, 1 of them rewritten" in readme
    assert "held back until the evidence freeze (listed under `deferred` in `MANIFEST.anon.json` with the sha256 " \
           "only): `W/sealed.md`" in readme
    assert "1 other registered file is not in this bundle: `OLD-v1.md`" in readme
    assert "superseded and held-back" not in readme


def test_real_allowlist_ships_the_wp7_deviations():
    assert "WP7-v1-DEVIATIONS.md" in ea.parse_allowlist(ea.ALLOWLIST_DEFAULT.read_text(encoding="utf-8")).store


STY = b"%header removed (redacted@example.invalid), 11/08/2024\n%modified by x (redacted@example.invalid)\n\\def\\@email{}\n"


def test_style_file_ships_verbatim_and_the_scan_accepts_its_two_addresses(tmp_path, rules):
    """PM R436 (5): ISARC.sty is the template's text: no replacement, the two maintainers' addresses accepted."""
    allow = ALLOW + "include overleaf/ISARC.sty\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files={
        "overleaf/ISARC.sty": STY, "data/c.txt": b"mail redacted@example.invalid\n"})
    result, _ = run_export(tmp_path, repo, store, allowlist)
    anon = tmp_path / "out/anon"
    assert (anon / "overleaf/ISARC.sty").read_bytes() == STY
    assert (anon / "data/c.txt").read_bytes() == b"mail <removed>\n"  # elsewhere the table still applies
    entry = next(e for e in result.files if e["path"] == "overleaf/ISARC.sty")
    assert entry["verbatim"] and entry["sha256"] == entry["source_sha256"] == _sha(STY)
    assert ea.scan_text_file("overleaf/ISARC.sty", STY, rules) == []
    assert ea.scan_text_file("anon.zip!anon/overleaf/ISARC.sty", STY, rules) == []
    assert ea.scan_text_file("data/x.sty", STY, rules)  # only that file has the exception
    third = STY + b"% x@example.org\n"
    assert [h.rule for h in ea.scan_text_file("overleaf/ISARC.sty", third, rules)] == ["deny:L24", "deny:L24"]
    readme = " ".join((anon / "README.md").read_text().split())
    assert "`overleaf/ISARC.sty`, the conference's style file, is shipped as distributed" in readme


def test_style_file_with_anything_else_to_replace_is_refused(tmp_path):
    allow = ALLOW + "include overleaf/ISARC.sty\n"
    sty = STY + b"% " + SYSTEM.encode() + b"\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files={"overleaf/ISARC.sty": sty})
    with pytest.raises(ea.ExportError, match="overleaf/ISARC.sty: a verbatim file holds strings the table would"):
        run_export(tmp_path, repo, store, allowlist)


def test_real_style_file_is_verbatim_and_clean(rules):
    data = (ea.REPO_ROOT / "overleaf/ISARC.sty").read_bytes()
    ea.check_verbatim("overleaf/ISARC.sty", data.decode("utf-8"), ea.TABLE)
    assert ea.scan_text_file("overleaf/ISARC.sty", data, rules) == []


def test_source_path_keeps_the_repository_file_name(tmp_path):
    """PM R436 (6): the renamed instructions page records the repository's (Chinese) name as its source_path."""
    allow = ALLOW + "include study/**\n"
    repo, store, allowlist, _ = synthetic(tmp_path, allow=allow, extra_files={
        "study/pack/说明.md".encode().decode(): "说明\n".encode()})
    result, _ = run_export(tmp_path, repo, store, allowlist)
    entry = next(e for e in result.files if e["path"] == "study/pack/instructions-zh.md")
    assert entry["source_path"] == "study/pack/说明.md"
    assert ea.source_path_of("/mnt/cold/scenelab-isarc27/v4/registration/X.md", ea.TABLE) == "<path>/v4/registration/X.md"


MANIFEST_DATA = {"files": {
    "data/a.json": {"sha256": "0" * 64},  # shipped, rewritten
    "data/same.txt": {"sha256": _sha(b"nothing to replace\n")},
    "data/stage31/records/r1.json": {"sha256": "1" * 64},
    "data/v4/wp7_locked/site/records/r2.json": {"sha256": "2" * 64},
    "data/v4/wp7_locked/site/physics_lock/l.json": {"sha256": "3" * 64},
    "data/site/ledger.jsonl": {"sha256": "4" * 64},
    "data/human/r.csv": {"sha256": "5" * 64},
}}


def test_readme_says_what_runs_here(tmp_path):
    """PM R436 (1): pytest runs; make_all does not (the listed raw records are not here), and how numbers are checked."""
    repo, store, allowlist, _ = synthetic(tmp_path, extra_files={
        "data/MANIFEST.json": json.dumps(MANIFEST_DATA).encode()})
    run_export(tmp_path, repo, store, allowlist)
    readme = " ".join((tmp_path / "out/anon/README.md").read_text().split())
    assert "## What runs here" in (tmp_path / "out/anon/README.md").read_text()
    for phrase in (
        "`pytest` runs here",
        "`python -m analysis.make_all`, does not run here, and this bundle does not recompute the paper's numbers",
        "5 of the 7 files listed there are not in this bundle: 2 raw run records (`data/stage31/records/`, "
        "`data/v4/wp7_locked/site/records/`); 1 raw physics-lock log (`data/v4/wp7_locked/site/physics_lock/`); "
        "1 run ledger (`data/site/ledger.jsonl`); 1 held-back file (listed under `withheld` in `MANIFEST.anon.json`: "
        "`data/human/r.csv`)",
        "Also, 1 of the listed files that are here was rewritten by the replacements, so its sha256 is not",
        "`analysis/paper_numbers.py` names, for each macro, the file and key it is read from",
        "are among the skipped ones",
    ):
        assert phrase in readme, phrase
    assert "one command" not in readme and "recomputes every" not in readme


def test_block_readers_are_their_own_skip_category():
    failures = {"tests/test_x.py::test_block": {"category": "missing-input", "exception": "BlockError",
                                                 "macros_tsv": False},
                "tests/test_x.py::test_raw": {"category": "missing-input", "exception": "FileNotFoundError",
                                               "macros_tsv": False}}
    lines = ea.skip_list(failures, ea.TABLE).decode().splitlines()
    assert lines[0].split("\t")[1] == "generated-blocks" and "marker lines" in lines[0]
    assert lines[1].split("\t")[1] == "missing-input"
    note = ea.tests_note({"passed": 1, "skipped": 2, "failed": 0, "errors": 0},
                         {"generated-blocks": 1, "missing-input": 1})
    assert "1 reads a generated block of `overleaf/main.tex` by the repository's marker lines" in note
