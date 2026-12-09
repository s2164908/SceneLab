"""One-off exporter (A38): the anonymous export for reviewers, ``build/anon/`` and ``build/anon.zip``.

Design: ``v4a-a38-design.md`` (PM R332 with the brief's changes, R333).  This file, the allow-list
(``analysis/anon_allowlist.txt``), the replacement table (``TABLE`` below), the tests and any ``--extra-terms`` file
are private: none of them is exported.

What it does, in order (any problem stops the export with ``ExportError``):

1. Selection.  The allow-list is applied to ``git ls-tree -r HEAD`` (exclude beats include); every repo file is read
   from the git object database, never from the work tree, so untracked or ignored files cannot get in and no directory
   is walked.  The registration documents are read by exact path under the store root (``store`` lines).
   ``withheld`` files ship as a sha only.  A reviewed exclusion (``excluded``) is left out and reported with its reason.
2. Import closure.  Every shipped ``.py`` must import only shipped local modules; a file that does not is dropped, to a
   fixed point, and every drop must be a reviewed ``closure-drop`` line (and every such line must still drop).
3. Deferred set (PM R332 (2), R333).  ``DEFERRED_UNTIL_FREEZE`` names it in the code; right after the selection and
   before any read the export refuses unless the allow-list keeps every member of it ``deferred`` / ``store-deferred``.
   These files are not opened before the evidence freeze: without ``--include-deferred`` only their sha256 is taken
   (the bytes go straight into the hash, never decoded) and they are listed under ``deferred`` in
   ``MANIFEST.anon.json``.
   ``--include-deferred`` refuses unless HEAD carries the tag ``evidence-freeze``
   (``git describe --exact-match --tags --match evidence-freeze HEAD``), checked before anything deferred is read.
4. Replacement.  ``TABLE`` (plus the ``--extra-terms`` entries, merged so that a term that can match a superstring of
   another entry's match comes first) is applied top to bottom to the UTF-8 text of every text file and to every path.
   It is a byte-level text edit: no re-serialising, line endings kept.  PNG and PDF are byte copies.  The table is then
   applied a second time to every output and must change nothing (idempotence).  The registration files on the store
   first go through ``REGISTRATION_TABLE`` (the English translations' stand-ins, PM R426 (a)); what it must leave none
   of (``REGISTRATION_RESIDUE``) stops the export, and a store file that the store's ``SHA256SUMS`` lists must have the
   registered sha256.  ``SOURCE_TRANSFORMS`` (the submission source, ``overleaf/main.tex``, cut after
   ``\\end{document}``, its unused time-zone macros in UTC) runs before the table; ``source_sha256`` stays the sha256
   of the repository's file.  After the table, every other repository file goes through ``replace_tz_prose`` (PM R430:
   in comments, docstrings, skip reasons and hand-written Markdown, offsets as "(local time)" with the clock kept and
   mount points as ``<path>``; zone abbreviations as "(local time)" everywhere; the data keep their recorded offsets).
5. Output.  ``build/anon/``: the files, ``README.md``, ``MANIFEST.anon.json`` (per file: its sha256 and the
   original's ``source_sha256``; the way back is the hash plus the private repo, not reverse replacement) and
   ``SHA256SUMS`` (every other file, ``sha256sum -c`` format).  ``build/anon.zip``: sorted members under ``anon/``,
   fixed timestamps and permissions, no extra fields, no comments.
6. Scan (``check_anon``) of the tree, of the zip as written and of a fresh unzip (which must also equal the tree byte
   for byte): every rule of the base denylist (``pdf:`` rules as plain rules, since the bundle is itself what
   reviewers read), the extra rules ``EXTRA_SCAN_RULES`` and the ``--extra-terms`` literals, through Lane B's public
   ``analysis.check_paper`` names (``load_rules``, ``scan_text``, ``collapse``, ``untex``,
   ``find_identifying_tokens``).  A hit is reported as rule id, path and byte offset only, never the matched text.

``--bundle-tests`` also runs ``pytest`` under bwrap (cold store, lane dirs, /data and ~/Dev hidden; refused without
bwrap, and refused with a venv that could carry repository content, ``check_venv``) on a scratch copy of the exported
files and, side by side, on the same files unreplaced, and writes the failing node ids to
``tests/NEEDS_CAMERA_READY_DATA.txt`` in the bundle; a failure that is not a missing input or a stale pin (rule in the
"Bundle tests" section) stops the export.  The export is not part of ``make_all``.

    uv run python -m analysis.export_anon [--out DIR] [--store DIR] [--extra-terms PATH] [--include-deferred]
                                          [--bundle-tests]
    uv run python -m analysis.export_anon --check PATH [PATH ...]    # scan only (a directory, a zip, a PDF, a file)
"""

from __future__ import annotations

import argparse
import ast
import base64
import binascii
import hashlib
import html
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import unicodedata
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Final
from urllib.parse import unquote, urlparse

from analysis.check_paper import Rule, collapse, find_identifying_tokens, load_rules, scan_text, untex

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
ALLOWLIST_DEFAULT: Final = REPO_ROOT / "analysis/anon_allowlist.txt"
DENYLIST_DEFAULT: Final = REPO_ROOT / "paper/anonymity_denylist.txt"
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
OUT_DEFAULT: Final = REPO_ROOT / "build"
FREEZE_TAG: Final = "evidence-freeze"
# The deferred set (PM R332 (2), R333; review I1): never read before the evidence freeze, whatever the allow-list says.
# Repo entries are globs over tracked paths, store entries exact names under the store root.
DEFERRED_UNTIL_FREEZE: Final = (
    ("repo", "eval_v4/constraints/i27-*"),
    ("repo", "eval_v4/constraints/README.md"),
    ("repo", "eval_v4/constraints/SOURCES.md"),
    ("repo", "eval_v4/constraints/SHA256SUMS"),
    ("store", "WP17-wordings-v1/WP17-wordings-v1.md"),
    ("store", "WP17-wordings-v2/WP17-wordings-v2.md"),
    ("store", "WP17-wordings-v2/site-wp17-v2.json"),
    ("store", "WP17-wordings-DEVIATIONS.md"),
)
SCHEMA: Final = "anon-export-v1"
STORE_PREFIX: Final = "registration"  # store files go to registration/<name> in the bundle
STORE_SOURCE_ROOT: Final = "/mnt/cold/scenelab-isarc27/v4/registration"  # the source_path recorded (through the table)
ZIP_PREFIX: Final = "anon/"
ZIP_DATE: Final = (1980, 1, 1, 0, 0, 0)
ZIP_MODE: Final = 0o100644
NEEDS_DATA_FILE: Final = "tests/NEEDS_CAMERA_READY_DATA.txt"
CONFTEST_FILE: Final = "tests/conftest.py"  # generated with --bundle-tests (PM R428 (1)): skips the classified nodes
GENERATED: Final = ("README.md", "MANIFEST.anon.json", "SHA256SUMS")

TEXT_SUFFIXES: Final = frozenset(
    {".py", ".json", ".jsonl", ".csv", ".md", ".svg", ".tikz", ".toml", ".lock", ".txt", ".tex", ".bib", ".sty", ".html"}
)
TEXT_NAMES: Final = frozenset({".python-version", "SHA256SUMS"})
BINARY_SUFFIXES: Final = frozenset({".png", ".pdf"})
TEX_SUFFIXES: Final = frozenset({".tex", ".bib", ".tikz", ".sty"})


class ExportError(ValueError):
    """The export does not fit the allow-list, the table, the deferred guard or the scan."""


# ---------------------------------------------------------------------------------------------------------------------
# The replacement table (private).  Order rule (design 2.3): a pattern that can match a superstring of another
# pattern's match comes first; checked on the samples by ``check_order``.  Ids are the design's E01-E27 plus E28-E36
# (R332 (4), (9); E35 for a bare ``/home/``; E36 the git author handle, review M4), E37 (the mirror's mount folder) and
# E38 (the camel-case system name; A-7).  The order differs from the
# design's in one place: the GitHub URL (E08) and the e-mail rule (E09) come before the name entries, since an e-mail
# address or a URL can contain a name, the university's domain (E07) or the account id (the sample check found that
# ``<id>@...qorrin.edu.au`` would otherwise keep its local part).


@dataclass(frozen=True)
class Entry:
    id: str
    pattern: str
    replacement: str
    flags: int
    samples: tuple[str, ...]
    template: bool = False  # the replacement is a match template (``\\g<name>``), not a literal

    @property
    def compiled(self) -> re.Pattern[str]:
        return _compile(self.pattern, self.flags)


_COMPILED: dict[tuple[str, int], re.Pattern[str]] = {}


def _compile(pattern: str, flags: int) -> re.Pattern[str]:
    key = (pattern, flags)
    if key not in _COMPILED:
        _COMPILED[key] = re.compile(pattern, flags)
    return _COMPILED[key]


_I: Final = re.IGNORECASE
_ACCT: Final = "yvaro"  # the OS account name (denylist L22)

TABLE: Final[tuple[Entry, ...]] = (
    # (A) URL and e-mail first, then names and the university
    Entry("E08", r"(?:https?://|git@)?(?:www\.)?github\.com[/:]s2164908(?:/[A-Za-z0-9_.-]+)?(?:\.git)?",
          "<removed>", _I,
          ("https://github.com/s2164908/SceneLab_Prototype.git", "git@github.com:s2164908/x", "github.com/s2164908")),
    Entry("E09", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "<removed>", _I,
          ("yvaro.zenthic@qorrin.edu.au", "s2164908@example.org", "xaviel@example.org")),
    Entry("E01", r"Yvaro\s+Zenthic", "<removed>", _I, ("Yvaro Zenthic", "yvaro\nzenthic")),
    Entry("E02", r"Xaviel\s+Zorvath", "<removed>", _I, ("Xaviel Zorvath",)),
    Entry("E03", r"(?:Zenthic,\s*Y|Zorvath,\s*X)\w*", "<removed>", _I,
          ("Zenthic, Yvaro", "Zenthic, Y", "Zorvath, Xaviel", "Zorvath, X")),
    Entry("E04", r"Xaviel", "<removed>", _I, ("Xaviel",)),
    Entry("E05", r"University\s+of\s+Qorrin", "<removed>", _I, ("University of Qorrin",)),
    Entry("E06", r"UQZR", "<removed>", _I, ("UQZR",)),
    Entry("E07", r"Qorrin\.edu(?:\.au)?", "<removed>", _I, ("qorrin.edu.au", "Qorrin.edu")),
    # (B) repository and path compounds, longest first, then the roots and the bare repository names
    Entry("E10", r"s2164908/SceneLab_Prototype", "<old-repo>", 0, ("s2164908/SceneLab_Prototype",)),
    Entry("E11", r"s2164908/SceneLab_ISARC2027", "<new-repo>", 0, ("s2164908/SceneLab_ISARC2027",)),
    Entry("E12", rf"/home/{_ACCT}/Dev/projects/SceneLab_ISARC2027", "<new-repo>", 0,
          (f"/home/{_ACCT}/Dev/projects/SceneLab_ISARC2027",)),
    Entry("E13", rf"/home/{_ACCT}/Dev/projects/SceneLab-isarc27", "<old-repo>", 0,
          (f"/home/{_ACCT}/Dev/projects/SceneLab-isarc27",)),
    # the machine roots (A-7, decision b): the root becomes <path>, the rest of the path is kept, as the registration
    # translations write it (data/v4/registration/en/README.md, R-4): a home directory, the cache directory under it,
    # a mount point with its project folder, the data disk's project folder
    Entry("E14", r"/home/[A-Za-z0-9_.-]+", "<path>", 0, (f"/home/{_ACCT}", "/home/someone")),
    Entry("E35", r"/home/", "<path>/", 0, ("/home/",)),  # a bare /home/ left by E14 (a test's assertion string)
    Entry("E28", r"~/Dev/projects", "<path>/Dev/projects", 0, ("~/Dev/projects",)),
    Entry("E29", r"~/\.cache/isarc27-wp4", "<path>/isarc27-wp4", 0, ("~/.cache/isarc27-wp4",)),
    Entry("E30", r"~/\.config/isarc27", "<path>/.config/isarc27", 0, ("~/.config/isarc27",)),
    Entry("E15", r"/mnt/cold/scenelab-isarc27", "<path>", 0, ("/mnt/cold/scenelab-isarc27",)),
    Entry("E16", r"/mnt/fast/scenelab-isarc27", "<path>", 0, ("/mnt/fast/scenelab-isarc27",)),
    Entry("E37", r"/mnt/cold/scenelab-mirror", "<path>", 0, ("/mnt/cold/scenelab-mirror",)),
    # the data disk's project folders (/data/scenelab-stage31, -evidence, -tmp), then any other absolute path under the
    # data disk's root (/data/site/records/..., PM R430 (2)): the root becomes <path>, the tail is kept.  Not a
    # relative ``data/`` path (``root/data/...``, ``<repo>/data/...``) and not a bare ``"/data/"`` that code checks its
    # output for (a name must follow the slash)
    Entry("E17", r"/data/scenelab[A-Za-z0-9_.-]*", "<path>", 0,
          ("/data/scenelab-stage31", "/data/scenelab-evidence", "/data/scenelab-tmp")),
    Entry("E42", r"(?<![\w.<>}/)\-])(?<!\w`)(?<!\w``)/data/(?P<next>[A-Za-z0-9_{<\-])", r"<path>/\g<next>", 0,
          ("/data/s", "/data/{", "/data/<"), template=True),
    Entry("E31", r"/tmp/claude-1000", "<tmp>", 0, ("/tmp/claude-1000",)),
    Entry("E32", r"Australia/[A-Za-z_]+", "<tz>", 0, ("Australia/Sydney", "Australia/Melbourne")),  # zone names
    Entry("E33", r"isarc27-gdrive", "<drive>", 0, ("isarc27-gdrive",)),
    Entry("E34", r"construction-scene-review", "<drive>", 0, ("construction-scene-review",)),
    Entry("E18", r"SceneLab_ISARC2027", "<new-repo>", 0, ("SceneLab_ISARC2027",)),
    Entry("E19", r"SceneLab_Prototype", "<old-repo>", 0, ("SceneLab_Prototype",)),
    Entry("E20", r"SceneLab[-_]isarc27", "<old-repo>", 0, ("SceneLab-isarc27", "SceneLab_isarc27")),
    # (C) account ids and the given name
    Entry("E36", r"yvarozenthic000", "<user>", _I, ("yvarozenthic000", "Yvarozenthic000")),  # git author handle (M4)
    Entry("E21", r"s2164908", "<user>", _I, ("s2164908",)),
    Entry("E22", r"yzen0000", "<user>", _I, ("yzen0000",)),
    Entry("E23", r"Yvaro", "<removed>", 0, ("Yvaro",)),
    Entry("E24", re.escape(_ACCT), "<user>", _I, (_ACCT, _ACCT.upper())),
    # (D) the system name in three cases (other casings fail the scan)
    Entry("E25", r"SceneLab", "AnonSys", 0, ("SceneLab",)),
    Entry("E26", r"scenelab", "anonsys", 0, ("scenelab",)),
    Entry("E27", r"SCENELAB", "ANONSYS", 0, ("SCENELAB",)),
    Entry("E38", r"sceneLab", "anonSys", 0, ("sceneLab",)),  # a command-line flag of the old repository (-sceneLabSeed)
    # a test that spells the name in two halves so that a grep of the file does not find it (tests/test_author_check.py):
    # the halves become the placeholder's, so the test still looks for the name the bundle's pages would carry
    Entry("E39", r'"Scene"(\s*)\+(\s*)"Lab"', '"Anon" + "Sys"', 0, ('"Scene" + "Lab"',)),
    Entry("E40", r'"scene"(\s*)\+(\s*)"lab"', '"anon" + "sys"', 0, ('"scene" + "lab"',)),
    # the one tracked file name that is not ASCII (the author check's instructions page; the scan refuses such names):
    # its name, in the path and in the builder's constant, becomes ASCII
    Entry("E41", r"说明\.md", "instructions-zh.md", 0, ("说明.md",)),
)

# Scan rules on top of the denylist, for every byte of the bundle (design 2.5, PM R332 (4)): (id, pattern)
EXTRA_SCAN_RULES: Final = (
    ("x:scenelab", r"scenelab"),
    ("x:scene-lab", r"scene[\s_-]?lab"),
    ("x:home", r"/home/"),
    ("x:sydney", r"sydney"),
    ("x:handle", r"zenthic000"),  # what E24 would leave of the git author handle (review M4)
    # PM R430: a time-zone abbreviation or region name anywhere (E32, Z02, Z03, the registration entries G01, G04, G05
    # replace them), and a path under the data disk's root (E17, E42; a bare "/data/" that code checks for is not one)
    ("x:tz-name", r"(?<![A-Za-z])(?:AEDT|AEST)(?![A-Za-z])"
                  r"|(?<![A-Za-z])(?:Australia|Antarctica|Pacific|Asia|Europe|America|Africa|Atlantic|Indian)/[A-Za-z_]+"),
    ("x:data-root", r"(?<![\w.<>}/)\-])(?<!\w`)(?<!\w``)/data/[A-Za-z0-9_{<\-]"),
)
# PM R430, scoped (``scan_text_file``): in the prose of a Python file (``python_prose_spans``) and in a hand-written
# Markdown file (``is_prose_md``) no offset other than UTC's (``TZ_LEFT``, defined with the prose rules below; the data
# keep theirs, fallback (c)); in the prose of a Python file and in every other file no mount point (code keeps the
# literal patterns it checks its output for)
MNT_ROOT: Final = re.compile(r"(?<![\w.<>}/\-])/mnt/[A-Za-z0-9_.\-]+")


def check_order(table: Sequence[Entry]) -> None:
    """Every entry's samples fully match it; an entry that matches inside another's sample comes after that one."""
    for entry in table:
        for sample in entry.samples:
            if entry.compiled.fullmatch(sample) is None:
                raise ExportError(f"table {entry.id}: its sample does not fully match its own pattern")
    for i, outer in enumerate(table):
        for j, inner in enumerate(table):
            if i == j:
                continue
            if any(inner.compiled.search(sample) for sample in outer.samples) and j < i:
                raise ExportError(f"table order: {inner.id} matches inside a sample of {outer.id} but comes first")


# Entries that rename a file without hiding anything (E41: the one non-ASCII file name).  A file's ``source_path`` in
# MANIFEST.anon.json keeps the repository's name, so these entries are not applied to it (A-7 round 4, PM R436 (6)).
RENAME_ONLY: Final = frozenset({"E41"})


def source_path_of(path: str, table: Sequence[Entry]) -> str:
    """The ``source_path`` recorded for a file: its path through the table, except the rename-only entries."""
    return apply_table(path, [e for e in table if e.id not in RENAME_ONLY])[0]


def table_sha256(table: Sequence[Entry]) -> str:
    canon = [[e.id, e.pattern, e.flags, e.replacement] + (["template"] if e.template else []) for e in table]
    return hashlib.sha256(json.dumps(canon, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def registration_table_sha256(table: Sequence["RegEntry"]) -> str:
    canon = [[e.id, e.pattern, e.flags, e.scope, e.replacement] for e in table]
    return hashlib.sha256(json.dumps(canon, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def apply_table(text: str, table: Sequence[Entry]) -> tuple[str, Counter[str]]:
    hits: Counter[str] = Counter()
    for entry in table:
        repl = entry.replacement
        if entry.template:
            text, n = entry.compiled.subn(lambda m, repl=repl: m.expand(repl), text)
        else:
            text, n = entry.compiled.subn(lambda _m, repl=repl: repl, text)
        if n:
            hits[entry.id] += n
    return text, hits


# ---------------------------------------------------------------------------------------------------------------------
# The registration entries (A-7, PM R426 (a)): the registration files on the store ship replaced, with the stand-ins of
# the English translations (``data/v4/registration/en/README.md``, rules R-1 to R-7), so that a replaced original and
# its translation use one set of stand-ins.  They apply to the store files only, before ``TABLE`` (which then applies
# as to every file), because in code and data the same letters and words are identifiers (``test_wp8_pm_lists``,
# ``lane_preconditions``, the WP4 / WP7 conditions R1-R4).  Each entry has a scope: ``span`` applies inside a Markdown
# code span or fenced block only, ``prose`` outside them only, ``any`` to both; a file that is not Markdown is prose
# throughout.  Kept as written, as in the translations: a bare agent letter ("C 确认", the letter alone does not name
# an agent mechanically), the word "lane" (also a road lane, a lockrun lane), ids of one digit (WP7's R1-R4, the WP10
# questions Q1-Q3, a route R2), a cited document's ids (R2-2) and a plan's items (计划 Q17); "用户名" (user name),
# "用户数据" (H.264 user data) and a class of users ("登录用户", "组织内用户": ``_USER_CLASSES``) are not the author.
# The registration files' code and data (``STORE_CODE_AND_DATA``) do not go through these entries at all.


@dataclass(frozen=True)
class RegEntry:
    id: str
    pattern: str
    replacement: str
    flags: int
    scope: str  # any, span or prose
    samples: tuple[str, ...]  # each holds a match (check_registration_order)

    @property
    def compiled(self) -> re.Pattern[str]:
        return _compile(self.pattern, self.flags)


ROLES: Final = (  # the README's R-1 table: the agent's letter (or name) and its role
    ("A", "data-and-pipeline agent"), ("B", "paper-writing agent"), ("C", "simulation agent"),
    ("D", "second-implementation agent"), ("E", "rerun-and-checking agent"), ("F", "manual-baseline agent"),
    ("G", "site-safety agent"), ("H", "isolated drafting agent"), ("Video", "video agent"),
    ("RM", "resource-management agent"),
)
_CJK_CHAR: Final = "[\u4e00-\u9fff]"
# 用户 is the author only where it names a person: not 用户名 (a user name) or 用户数据 (H.264 SEI user data), and not a
# class of users that a qualifier right before it names (A-7 round 4, PM R436 (2): 「登录用户」, the signed-in users an
# Activity dashboard lists, and 「仅限组织内用户」, a Workspace sharing setting, in WP10-expert-v1.md)
_USER_CLASSES: Final = ("登录", "组织内", "组织外", "内部", "外部", "普通", "其他", "所有", "匿名", "注册", "终端")
_NOT_AUTHOR: Final = "(?!名|数据)"
_USER: Final = "".join(f"(?<!{q})" for q in _USER_CLASSES) + "用户" + _NOT_AUTHOR
_DECISION: Final = r"(?<![A-Za-z0-9_\\])(?<!计划 )[RUQ]\d{2,}(?![0-9])(?!-\d)"
# "PM" as a word, not the p.m. of a ``date`` output ("Sun Nov  8 07:52:37 PM AEDT 2026": a clock with seconds before it)
_PM_WORD: Final = r"(?<![A-Za-z0-9])(?<!\d\d:\d\d:\d\d )PM(?![A-Za-z0-9])"
_DECISION_AFTER_PM: Final = r"(?:(?<=PM )|(?<=PM 的 ))[RUQ][1-9](?![0-9])(?!-\d)"


def _registration_entries() -> tuple[RegEntry, ...]:
    entries: list[RegEntry] = [
        # R-5: time-zone labels and UTC offsets become "(local time)"
        RegEntry("G01", r"(?<![A-Za-z])(?:Australia|Pacific|Asia|Europe|America|Etc)/[A-Za-z_+-]+", "(local time)", 0,
                 "any", ("Australia/Sydney",)),
        RegEntry("G02", r"[（(]\s*(?:AEDT|AEST|UTC\s*\+\s*\d{1,2}(?::?\d{2})?|\+\d{2}:\d{2})\s*[）)]",
                 "(local time)", 0, "any", ("（AEDT）", "(UTC+11)", "（+11:00）")),
        RegEntry("G02b", r"(?<=[（(])\+\d{2}:\d{2}(?!\d)", "local time", 0, "any", ("（+11:00；",)),
        RegEntry("G03", r"(?<=\d\d:\d\d) ?\+(?:\d{2}:?\d{2}|\d{1,2})(?!\d)", " (local time)", 0, "any",
                 ("19:45:43+11:00", "16:38 +11", "13:47+1100")),
        RegEntry("G04", r" (?:AEDT|AEST|(?:UTC|GMT)\s*\+\s*\d{1,2}(?::?\d{2})?)(?![A-Za-z0-9])", " (local time)",
                 0, "any", (" AEDT", " UTC+11")),
        RegEntry("G05", r"(?<![A-Za-z0-9])(?:AEDT|AEST|(?:UTC|GMT)\s*\+\s*\d{1,2}(?::?\d{2})?)(?![A-Za-z0-9])",
                 "(local time)", 0, "any", ("AEDT", "UTC+11:00")),
        RegEntry("G05b", r" ?\+\d{2}:\d{2}(?!\d)", " (local time)", 0, "any", ("15:0x+11:00",)),
        # R-4: a machine root becomes <path> (and the project folder after it, if its name carries the system's name)
        RegEntry("G06", r"(?<![A-Za-z0-9_./~<>-])(?:/mnt/[A-Za-z0-9_.-]+|/data|/home/[A-Za-z0-9_.-]+|~/\.cache|~)"
                        r"(?:/[A-Za-z0-9_.-]*scenelab[A-Za-z0-9_.-]*)?(?=/)", "<path>", _I, "any",
                 ("/mnt/cold/scenelab-isarc27/v4", "/data/scenelab-stage31/runs", "/home/someone/x", "~/.cache/y", "~/Dev")),
        RegEntry("G07", r"(?<![A-Za-z0-9_./~<>-])(?:/mnt/[A-Za-z0-9_.-]+|/home/[A-Za-z0-9_.-]+)(?![A-Za-z0-9_./-])",
                 "<path>", _I, "any", ("/mnt/fast", "/home/someone")),
        # R-4: a relative path that starts with an agent's own folder
        RegEntry("G08", r"(?<![A-Za-z0-9_./~<>-])(?:pm|PM|lane[_-][A-Za-z]|lane[A-Z])/(?=[A-Za-z0-9_.*<-])",
                 "<agent folder>/", 0, "any", ("pm/review", "lane-c/work", "laneD/eval")),
    ]
    # R-7: an agent's name in a folder, branch or file name (lane-c, lane_g, laneD) becomes <role>
    for n, (letter, role) in enumerate(ROLES, start=1):
        if len(letter) == 1:
            pattern = rf"(?<![A-Za-z0-9])lane(?:[_-][{letter}{letter.lower()}](?![A-Za-z0-9])|{letter}(?![a-z]))"
            samples = (f"lane-{letter.lower()}", f"lane_{letter.lower()}", f"lane{letter}")
        else:
            pattern = rf"(?<![A-Za-z0-9])lane[_-]{letter.lower()}(?![A-Za-z0-9])"
            samples = (f"lane-{letter.lower()}",)
        entries.append(RegEntry(f"G1{n - 1}", pattern, f"<{role}>", 0, "any", samples))
    # R-1: "Lane C" becomes the role (in a code span, the role in angle brackets)
    for n, (letter, role) in enumerate(ROLES, start=1):  # a message tag: "[Lane H] REGISTERED"
        entries.append(RegEntry(f"G2{n - 1}t", rf"(?<=\[)[Ll]ane {letter}(?=\])", f"the {role}", 0, "any",
                                (f"[Lane {letter}] REGISTERED",)))
    for n, (letter, role) in enumerate(ROLES, start=1):
        pattern = rf"(?<![A-Za-z0-9])[Ll]ane {letter}(?![A-Za-z0-9])"
        entries.append(RegEntry(f"G2{n - 1}p", pattern, f"the {role}", 0, "prose", (f"Lane {letter}",)))
        entries.append(RegEntry(f"G2{n - 1}s", pattern, f"<{role}>", 0, "span", (f"Lane {letter}",)))
    entries += [
        # R-3, R-7: a decision number (an R, U or Q and two or more digits; one digit right after "PM") and a folder or
        # file name part named after one (r and its number)
        RegEntry("G30", r"(?<=[/-])r\d{2,}(?=[/.-])", "<decision record>", 0, "any", ("eval_v4/r259/x", "review-r212.md")),
        RegEntry("G31p", _DECISION_AFTER_PM, "[decision record]", 0, "prose", ("PM R6", "PM 的 R6")),
        RegEntry("G31s", _DECISION_AFTER_PM, "<decision record>", 0, "span", ("PM R6",)),
        RegEntry("G32p", _DECISION, "[decision record]", 0, "prose", ("R118", "U41", "Q64")),
        RegEntry("G32s", _DECISION, "<decision record>", 0, "span", ("R259", "U173")),
        # R-2, R-7: PM as a part of a name (pm-sealed, CHECK-PM-form, .../pm/...) and standalone
        RegEntry("G33", r"(?<![A-Za-z0-9])(?:pm|PM)(?=[-_][A-Za-z0-9])|(?<=[A-Za-z0-9][-_])(?:pm|PM)(?![A-Za-z0-9])"
                        r"|(?<=/)(?:pm|PM)(?=/)", "<coordinating agent>", 0, "any", ("pm-sealed", "CHECK-PM-form", "projects/pm/")),
        RegEntry("G34s", _PM_WORD.replace("PM", "(?:pm|PM)"), "<coordinating agent>", 0, "span", ("PM", "pm")),
        RegEntry("G34p", _PM_WORD, "the coordinating agent", 0, "prose", ("PM",)),
        # R-2: 用户 (the user) becomes "the author", spaced from the Chinese text around it
        RegEntry("G35", rf"(?<={_CJK_CHAR}){_USER}(?={_CJK_CHAR})", " the author ", 0, "any", ("照用户的",)),
        RegEntry("G36", rf"(?<={_CJK_CHAR}){_USER}", " the author", 0, "any", ("照用户",)),
        RegEntry("G37", rf"{_USER}(?={_CJK_CHAR})", "the author ", 0, "any", ("用户决定",)),
        RegEntry("G38", _USER, "the author", 0, "any", ("用户",)),
        # R-4: a repository by its directory name (not after the account: TABLE's E08 / E10 take those)
        RegEntry("G40n", r"(?<!s2164908/)(?:(?<=/)scenelab_isarc2027(?![A-Za-z0-9])|scenelab_isarc2027(?=/))",
                 "<new repository>", _I, "any", ("x/SceneLab_ISARC2027", "SceneLab_ISARC2027/analysis")),
        RegEntry("G40p", r"(?<![A-Za-z0-9/])scenelab_isarc2027(?![A-Za-z0-9])", "the new repository", _I, "prose",
                 ("SceneLab_ISARC2027",)),
        RegEntry("G40s", r"(?<!s2164908/)scenelab_isarc2027(?![A-Za-z0-9])", "<new repository>", _I, "span",
                 ("SceneLab_ISARC2027",)),
        RegEntry("G41n", r"(?<!s2164908/)(?:(?<=/)scenelab(?:[-_]isarc27|_prototype)(?![A-Za-z0-9])"
                         r"|scenelab(?:[-_]isarc27|_prototype)(?=/))", "<old repository>", _I, "any",
                 ("projects/SceneLab-isarc27", "SceneLab_Prototype/src")),
        RegEntry("G41p", r"(?<![A-Za-z0-9/])scenelab(?:[-_]isarc27|_prototype)(?![A-Za-z0-9])", "the old repository", _I,
                 "prose", ("SceneLab-isarc27", "SceneLab_Prototype")),
        RegEntry("G41s", r"(?<!s2164908/)scenelab(?:[-_]isarc27|_prototype)(?![A-Za-z0-9])", "<old repository>", _I,
                 "span", ("SceneLab_isarc27", "SceneLab_Prototype")),
        # R-4: the system's name: <system> in a code span or as a part of a name, "the system" in prose
        RegEntry("G42s", r"(?<!s2164908/)scenelab", "<system>", _I, "span", ("SceneLab", "scenelab")),
        RegEntry("G43p", r"(?<!s2164908/)(?:(?<=[A-Za-z0-9_./-])scenelab|scenelab(?=[A-Za-z0-9_./-]))", "<system>", _I,
                 "prose",
                 ("SceneLabV3", "src/scenelab/")),
        RegEntry("G44p", r"scenelab", "the system", _I, "prose", ("SceneLab",)),
    ]
    return tuple(entries)


REGISTRATION_TABLE: Final[tuple[RegEntry, ...]] = _registration_entries()
_REG_IDS: Final = frozenset(e.id for e in REGISTRATION_TABLE)
_FENCE: Final = re.compile(r"^```[^\n]*\n.*?^```[^\n]*$", re.M | re.S)
_SPAN: Final = re.compile(r"`[^`\n]+`")


def check_registration_order(table: Sequence[RegEntry]) -> None:
    """Every sample holds a match of its own entry (samples carry the context a lookaround needs); ids are unique."""
    ids = [e.id for e in table]
    if len(set(ids)) != len(ids):
        raise ExportError("registration table: two entries share an id")
    for entry in table:
        if entry.scope not in ("any", "span", "prose"):
            raise ExportError(f"registration table {entry.id}: unknown scope {entry.scope!r}")
        for sample in entry.samples:
            if entry.compiled.search(sample) is None:
                raise ExportError(f"registration table {entry.id}: its sample holds no match of its own pattern")


def _segments(text: str, markdown: bool) -> list[tuple[str, str]]:
    """(scope, text) pieces: a Markdown file's fenced blocks and code spans are ``span`` (an inline span without its
    backticks, which stay as ``prose``), the rest ``prose``; a file that is not Markdown is one ``prose`` piece."""
    if not markdown:
        return [("prose", text)]
    out: list[tuple[str, str]] = []
    pos = 0
    for fence in _FENCE.finditer(text):
        out += _inline(text[pos:fence.start()])
        out.append(("span", fence.group(0)))
        pos = fence.end()
    return out + _inline(text[pos:])


def _inline(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    for span in _SPAN.finditer(text):
        out += [("prose", text[pos:span.start() + 1]), ("span", span.group(0)[1:-1])]
        pos = span.end() - 1
    return out + [("prose", text[pos:])]


def apply_registration(text: str, markdown: bool, table: Sequence[RegEntry] | None = None
                       ) -> tuple[str, Counter[str]]:
    """The registration entries (default ``REGISTRATION_TABLE``), top to bottom, on each piece of the text in their
    scope."""
    table = REGISTRATION_TABLE if table is None else table
    hits: Counter[str] = Counter()
    pieces = []
    for scope, piece in _segments(text, markdown):
        for entry in table:
            if entry.scope in ("any", scope):
                repl = entry.replacement
                piece, n = entry.compiled.subn(lambda _m, repl=repl: repl, piece)
                if n:
                    hits[entry.id] += n
        pieces.append(piece)
    return "".join(pieces), hits


# Repository files whose time-zone labels and offsets are replaced like the registration files' (A-7 item 7): only the
# time-zone entries (G01-G05b), then the table.  Elsewhere in code and data an offset is a value that code parses.
TZ_FILES: Final = frozenset({"data/v4/census/RULES.md"})
_TZ_IDS: Final = ("G01", "G02", "G02b", "G03", "G04", "G05", "G05b")


def replace_tz_text(name: str, text: str, table: Sequence[Entry]) -> tuple[str, Counter[str]]:
    """A ``TZ_FILES`` file's text: the registration table's time-zone entries, then the table."""
    entries = tuple(e for e in REGISTRATION_TABLE if e.id in _TZ_IDS)
    out, hits = apply_registration(text, PurePosixPath(name).suffix == ".md", entries)
    out, more = apply_table(out, table)
    return out, hits + more


# A complete ISO-8601 timestamp with an explicit UTC offset (PM R430 (1b)): a date, "T" or one space, hh:mm with
# optional seconds and fraction, an optional space, then +hh:mm or +hhmm (or a minus).  Nothing else is touched: no
# lone date, no lone clock, no "Z" (already UTC), no number that is not part of such a string.
# The offset is hh at most 14 and mm below 60, so the end of a time range ("T16:56-18:27") is not one; it ends where the
# offset ends: punctuation after it (``+11:00: x``, ``+11:00.``) is not part of it, a continuation (":00", ".5") is
# (review of round 3c, I1 and M1).
_END_STRICT: Final = r"(?!\w|[:.]\d)"
# In prose a stray "Z" after an offset ("+11:00Z") belongs to it (review of round 3d, m1)
_END: Final = r"(?:Z(?!\w))?" + _END_STRICT


def _iso_offset(sign: str, end: str = _END_STRICT) -> re.Pattern[str]:
    return re.compile(
        r"(?<![\w.:+-])(?P<date>\d{4}-\d{2}-\d{2})(?P<sep>[T ])(?P<h>\d{2}):(?P<mi>\d{2})"
        r"(?::(?P<s>\d{2})(?P<frac>\.\d{1,9})?)?(?P<sp> ?)(?P<sign>" + sign + r")(?P<oh>0\d|1[0-4])(?P<colon>:?)"
        r"(?P<om>[0-5]\d)" + end)


ISO_OFFSET: Final = _iso_offset("[+-]")


def to_utc(match: re.Match[str]) -> str:
    """One ``ISO_OFFSET`` match as the same instant in UTC, written in the same style (separator, precision, the space
    before the offset, the offset with or without its colon): ``2026-11-06T18:40:35+11:00`` ->
    ``2026-11-06T07:40:35+00:00``, ``2026-11-24T08:01+1100`` -> ``2026-11-23T21:01+0000``.  A zero offset, or a
    string that is not a valid date and time, is returned as it is."""
    import datetime as _dt

    g = match.groupdict()
    minutes = int(g["oh"]) * 60 + int(g["om"])
    if minutes == 0 or int(g["om"]) >= 60:
        return match.group(0)
    try:
        y, mo, d = (int(x) for x in g["date"].split("-"))
        local = _dt.datetime(y, mo, d, int(g["h"]), int(g["mi"]), int(g["s"] or 0))
    except ValueError:
        return match.group(0)
    utc = local - _dt.timedelta(minutes=minutes if g["sign"] == "+" else -minutes)
    clock = f"{utc:%H:%M}" + (f":{utc:%S}{g['frac'] or ''}" if g["s"] is not None else "")
    return f"{utc:%Y-%m-%d}{g['sep']}{clock}{g['sp']}+00{g['colon']}00"


def utc_timestamps(text: str) -> tuple[str, int]:
    """Every ``ISO_OFFSET`` timestamp of ``text`` converted to UTC (``to_utc``); returns the text and how many changed."""
    n = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal n
        new = to_utc(match)
        n += new != match.group(0)
        return new

    return ISO_OFFSET.sub(repl, text), n


# ---------------------------------------------------------------------------------------------------------------------
# Time zones and machine roots where a person reads them (PM R430 (1a) and (2), with the fallback (c) of (1b) and the
# PM's ruling on it).  The data, the files generated from them and the tests' values keep the UTC offsets they were
# recorded with: converting the data to UTC changes a date the paper reports (the analysis takes a launch's date in its
# recorded offset; A-7 report, round 3).  So nothing is converted: where the time is read rather than parsed -- a
# Python comment, docstring or skip reason, a hand-written Markdown file (``is_prose_md``) -- the clock is kept as
# recorded and its offset or zone abbreviation is written "(local time)", as in the registration translations (Z01 a
# timestamp with its offset, Z02 a clock with an abbreviation, Z03 an abbreviation on its own, Z04 an offset after a
# lone clock, Z05 an offset on its own); an offset label in a format example ("UTC+11", "GMT+11") becomes ``UTC+hh``
# (Z05 too); a mount point or the data disk's root becomes ``<path>`` (Z06, Z07).  Everywhere (code and the tests'
# values too) a zone abbreviation is written "(local time)" (Z02, Z03); zone names are the table's E32.  Reported as
# ``prose_hits``.

LOCAL: Final = "(local time)"
_AMPM: Final = r"AM|PM|am|pm"
# Z02: a clock (with its seconds and AM/PM, if any) and a zone abbreviation ("00:52 AEDT", "07:52:37 PM AEDT")
_ABBREV_CLOCK: Final = re.compile(
    rf"(?P<clock>(?<![\d:])\d{{1,2}}:\d{{2}}(?::\d{{2}})?(?: (?:{_AMPM}))?) (?:AEDT|AEST)(?![A-Za-z])")
# Z03: a zone abbreviation on its own
_ABBREV: Final = re.compile(r"(?<![A-Za-z])(?:AEDT|AEST)(?![A-Za-z])")
# An offset as a person writes it: +hh:mm or +hhmm (hh at most 14, mm below 60), or a bare +hh only right after a
# clock; a zero offset (UTC) is not one.  ``_END`` (above) ends it before punctuation, so ``16:38 +11.`` and
# ``16:38 +11, then`` hold offsets and "+1500 units", "ratio 1:10 +5" and ``+11:00:00`` do not (review of round 3c,
# I1 and M1).
_HHMM: Final = r"(?!00:?00" + _END + r")(?:0\d|1[0-4]):?[0-5]\d" + _END
_HH_OR_HHMM: Final = r"(?!00(?::?00)?" + _END + r")(?:(?:0\d|1[0-4]):?[0-5]\d|0[1-9]|1[0-4])" + _END
# A clock: hh:mm with two-digit hours 00-23 (so "scale 1:50 +10 cm" holds none; review of round 3d, m2), optional
# seconds and fraction
_CLOCK: Final = r"(?<![\d:.])(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,9})?)?"
# Z01 in prose: a timestamp with a "+" offset (a "-" after a clock is the end of a time range, never touched)
_PROSE_STAMP: Final = _iso_offset(r"\+", _END)
# Z09: a compact (ISO 8601 basic) timestamp or clock with an offset ("20261202T093000+1100", "T0930+1100"; review of
# round 3d, m1)
_COMPACT_OFFSET: Final = re.compile(
    rf"(?<![\w.:+-])(?P<clock>(?:\d{{8}})?T(?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d(?:\.\d{{1,9}})?)?)(?P<sp> ?)\+"
    rf"(?P<off>{_HH_OR_HHMM})")
# Z04: an offset right after a clock that has no date ("13:47+11:00", "16:38 +11"; with a date it is Z01's)
_CLOCK_OFFSET: Final = re.compile(rf"(?P<clock>{_CLOCK})(?P<sp> ?)\+(?P<off>{_HH_OR_HHMM})")
# Z05: an offset label in a format example ("UTC+11", "UTC+10:30", "GMT+11"): the hours become hh
_OFFSET_LABEL: Final = re.compile(
    rf"(?<![A-Za-z])(?P<z>UTC|GMT) ?\+ ?(?!0+(?::?0+)?{_END})(?:1[0-4]|0?\d)(?P<m>:?[0-5]\d)?{_END}")
# Z05 too: an offset on its own, not after a clock ("01:00 on the 7th at +11:00")
_BARE_OFFSET: Final = re.compile(rf"(?<![\w:+])\+(?P<off>{_HHMM})")
# Z05 too: an offset alone in parentheses ("(+11)", "(+11:00)") becomes "(local time)", parentheses included; and
# (Z08) a bare +hh before the word "offset" ("the +11 offset")
_PAREN_OFFSET: Final = re.compile(rf"\(\+(?P<off>{_HH_OR_HHMM})\)")
_SHORT_OFFSET: Final = re.compile(rf"(?<![\w:+])\+(?P<off>0[1-9]|1[0-4]){_END}")
# Z08: an offset in a format example -- inside a code literal (``...`` or `...`) or right before the word "offset"
# ("ISO 8601 with an offset (``2026-11-24T15:45:12+11:00``)", "a +11:00 offset") -- is written +hh:mm (+hhmm, +hh),
# so the description of the format stays true (review of round 3c, M6)
_LITERAL: Final = re.compile(r"(?<!`)(?P<q>``?)(?!`)(?P<body>[^`\n]+?)(?<!`)(?P=q)(?!`)")
_BEFORE_OFFSET: Final = r"(?=\s+offsets?\b)"
# Z06 / Z07: a mount point and the data disk's root named on their own (the table's E15-E17 / E42 take the project
# folders and the paths under /data)
_MOUNT: Final = re.compile(r"(?<![\w.<>}/\-])/mnt/[A-Za-z0-9_\-]+(?:\.[A-Za-z0-9_\-]+)*")
_DATA_ROOT: Final = re.compile(r"(?<![\w.<>}/\-])/data(?![\w/.\-])")
_PROSE_IDS: Final = ("Z01", "Z02", "Z03", "Z04", "Z05", "Z06", "Z07", "Z08", "Z09")


def _unnamed(pattern: str) -> str:
    return re.sub(r"\(\?P<\w+>", "(?:", pattern)


# The scan's x:tz-prose: what Z01, Z04, Z05 and Z09 replace (a Z01 timestamp holds a Z04 clock and offset), so every
# hit is a string the replacement takes, and the replaced text has none
TZ_LEFT: Final = re.compile("|".join(_unnamed(p.pattern) for p in (
    _OFFSET_LABEL, _CLOCK_OFFSET, _COMPACT_OFFSET, _BARE_OFFSET, _PAREN_OFFSET)))
# The scan's x:tz-offset, a backstop independent of the replacement (review of round 3d, m1): in the same prose, any
# "+" and two digits 01-14 (with minutes, if any) not after a letter -- "+11", "(+11)", "+11:00Z", "093000+1100" --
# whatever surrounds it; zero offsets, "U+2212" and "+1" are not hits.  A hit stops the export, for a person to read.
TZ_OFFSET_ANY: Final = re.compile(r"(?<![A-Za-z_])\+(?:0[1-9]|1[0-4])(?::?[0-5]\d)?(?!\d)")


def _local_stamp(m: re.Match[str]) -> str:
    """Z01: an ``ISO_OFFSET`` timestamp with its clock as recorded and "(local time)" for its offset (a zero offset,
    UTC, is kept)."""
    if int(m["oh"]) * 60 + int(m["om"]) == 0:
        return m.group(0)
    clock = f"{m['h']}:{m['mi']}" + (f":{m['s']}{m['frac'] or ''}" if m["s"] is not None else "")
    return f"{m['date']}{m['sep']}{clock} {LOCAL}"


def _sub(pattern: re.Pattern[str], fn, text: str, rule: str, hits: Counter[str]) -> str:
    def repl(m: re.Match[str]) -> str:
        new = fn(m) if callable(fn) else fn
        if new != m.group(0):
            hits[rule] += 1
        return new

    return pattern.sub(repl, text)


def tz_values(text: str) -> tuple[str, Counter[str]]:
    """Zone abbreviations written "(local time)", the clock kept (Z02 after a clock, Z03 on its own): for every
    repository file the export ships (not the registration files, which have their own entries)."""
    hits: Counter[str] = Counter()
    text = _sub(_ABBREV_CLOCK, lambda m: f"{m['clock']} {LOCAL}", text, "Z02", hits)
    text = _sub(_ABBREV, LOCAL, text, "Z03", hits)
    return text, hits


def _example_offset(m: re.Match[str]) -> str:
    """Z08: a ``_PROSE_STAMP``, ``_CLOCK_OFFSET`` or ``_BARE_OFFSET`` match with its offset's digits as ``hh:mm``,
    ``hhmm`` or ``hh`` (a zero offset is kept)."""
    names = m.re.groupindex
    start, end = (m.start("oh"), m.end("om")) if "oh" in names else (m.start("off"), m.end("off"))
    off = m.string[start:end]
    if "oh" in names and int(m["oh"]) * 60 + int(m["om"]) == 0:
        return m.group(0)
    digits = "hh" if len(off) == 2 else "hh:mm" if ":" in off else "hhmm"
    return m.string[m.start():start] + digits + m.string[end:m.end()]


_EXAMPLE_PATTERNS: Final = (_PROSE_STAMP, _CLOCK_OFFSET, _COMPACT_OFFSET, _BARE_OFFSET)
_BEFORE_WORD_PATTERNS: Final = tuple(re.compile(p.pattern + _BEFORE_OFFSET)
                                     for p in _EXAMPLE_PATTERNS + (_SHORT_OFFSET,))


def _format_examples(text: str, hits: Counter[str]) -> str:
    """Z08 (see ``_LITERAL``): offsets inside a code literal, and an offset right before the word "offset"."""
    def literal(m: re.Match[str]) -> str:
        body = m["body"]
        for pattern in _EXAMPLE_PATTERNS:
            body = _sub(pattern, _example_offset, body, "Z08", hits)
        return f"{m['q']}{body}{m['q']}"

    text = _LITERAL.sub(literal, text)
    for pattern in _BEFORE_WORD_PATTERNS:
        text = _sub(pattern, _example_offset, text, "Z08", hits)
    return text


def prose_text(text: str) -> tuple[str, Counter[str]]:
    """A piece of prose (a comment, a docstring, a skip reason, a hand-written Markdown file): an offset in a format
    example as ``+hh:mm`` (Z08), every other non-zero offset and zone abbreviation as "(local time)", the clock kept
    (Z01-Z05, Z09 for a compact timestamp), offset labels as ``UTC+hh`` (Z05), mount points and the data disk's root
    as ``<path>`` (Z06, Z07)."""
    hits: Counter[str] = Counter()
    text = _format_examples(text, hits)
    text = _sub(_PROSE_STAMP, _local_stamp, text, "Z01", hits)
    text, more = tz_values(text)
    hits += more
    text = _sub(_COMPACT_OFFSET, lambda m: f"{m['clock']} {LOCAL}", text, "Z09", hits)
    text = _sub(_CLOCK_OFFSET, lambda m: f"{m['clock']} {LOCAL}", text, "Z04", hits)
    text = _sub(_OFFSET_LABEL, lambda m: f"{m['z']}+hh" + (":mm" if m["m"] else ""), text, "Z05", hits)
    text = _sub(_PAREN_OFFSET, LOCAL, text, "Z05", hits)
    text = _sub(_BARE_OFFSET, LOCAL, text, "Z05", hits)
    text = _sub(_MOUNT, "<path>", text, "Z06", hits)
    text = _sub(_DATA_ROOT, "<path>", text, "Z07", hits)
    return text, hits


def is_prose_md(path: str) -> bool:
    """A hand-written Markdown file of the bundle: not under ``data/`` (generated tables and notes, the data's own
    notes, the registration translations and the census rules, which keep "(local time)") and not a registration
    file."""
    return path.endswith(".md") and not path.startswith(("data/", f"{STORE_PREFIX}/"))


_SKIP_CALLS: Final = frozenset({"skip", "skipif", "xfail", "importorskip"})


def python_prose_spans(source: str) -> list[tuple[int, int]]:
    """Character spans of a Python source's comments, docstrings (module, class, function) and skip reasons (the
    first argument of ``skip``, any ``reason=`` / ``msg=`` argument of ``skip``, ``skipif``, ``xfail``,
    ``importorskip``), sorted, not overlapping.  ``SyntaxError`` if the source does not parse."""
    import tokenize

    tree = ast.parse(source)
    lines = io.StringIO(source).readlines()
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))

    def at(lineno: int, col_bytes: int) -> int:  # ast columns are UTF-8 byte offsets
        return starts[lineno - 1] + len(lines[lineno - 1].encode("utf-8")[:col_bytes].decode("utf-8"))

    spans: list[tuple[int, int]] = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:  # tokenize columns are characters
            spans.append((starts[tok.start[0] - 1] + tok.start[1], starts[tok.end[0] - 1] + tok.end[1]))
    nodes: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                nodes.append(first.value)
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in _SKIP_CALLS:
                args = [node.args[0]] if name == "skip" and node.args else []
                for arg in args + [k.value for k in node.keywords if k.arg in ("reason", "msg")]:
                    nodes += [n for n in ast.walk(arg) if isinstance(n, ast.JoinedStr)
                              or (isinstance(n, ast.Constant) and isinstance(n.value, str))]
    for node in nodes:
        if node.end_lineno is not None:
            spans.append((at(node.lineno, node.col_offset), at(node.end_lineno, node.end_col_offset or 0)))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(set(spans)):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def python_prose(source: str) -> tuple[str, Counter[str]]:
    """``prose_text`` on the comments, docstrings and skip reasons of a Python source (``python_prose_spans``)."""
    try:
        spans = python_prose_spans(source)
    except SyntaxError as exc:
        raise ExportError(f"cannot parse a Python file for its comments (line {exc.lineno})") from exc
    hits: Counter[str] = Counter()
    for start, end in reversed(spans):
        piece, more = prose_text(source[start:end])
        source = source[:start] + piece + source[end:]
        hits += more
    return source, hits


def replace_tz_prose(name: str, text: str) -> tuple[str, Counter[str]]:
    """A repository file's text after the table (not a store file, not a ``TZ_FILES`` file): ``python_prose`` for a
    Python file, ``prose_text`` for a hand-written Markdown file, then ``tz_values`` for every file."""
    hits: Counter[str] = Counter()
    if name.endswith(".py"):
        text, hits = python_prose(text)
    elif is_prose_md(name):
        text, hits = prose_text(text)
    text, more = tz_values(text)
    return text, hits + more


def replace_store_text(name: str, text: str, table: Sequence[Entry]) -> tuple[str, Counter[str]]:
    """A store file's text: the registration entries, then the table (as for every file)."""
    out, hits = apply_registration(text, PurePosixPath(name).suffix == ".md")
    out, more = apply_table(out, table)
    return out, hits + more


# The registration files that are code and data (A-7 round 4, PM R436 (3)): read by programs (status, schema, check
# ids), and some of them also shipped byte for byte under ``eval_v4/registration/``.  They are treated as the
# repository's code and data are, the table and then ``replace_tz_prose`` (identifiers, agent and decision labels and
# recorded offsets kept, machine roots and the system's name replaced), so that a registered file and its repository
# copy ship as one text; the registration entries (``REGISTRATION_TABLE``) apply to the registration documents only.
STORE_CODE_AND_DATA: Final = frozenset({".json", ".py"})


def is_store_code_and_data(name: str) -> bool:
    """A store file (by its name under the store root, or its bundle path) that is code or data."""
    return PurePosixPath(name).suffix in STORE_CODE_AND_DATA


def replace_store_file(name: str, text: str, table: Sequence[Entry]) -> tuple[str, Counter[str]]:
    """A store file's text: a registration document through ``replace_store_text``, code and data
    (``STORE_CODE_AND_DATA``) as a repository file (the table, then ``replace_tz_prose``)."""
    if not is_store_code_and_data(name):
        return replace_store_text(name, text, table)
    out, hits = apply_table(text, table)
    out, more = replace_tz_prose(name, out)
    return out, hits + more


# What the registration entries are to leave in a replaced registration file (the forms the translations' checks
# refuse, tests/test_registration_translations.py): checked on the real store by the tests and counted in the report.
REGISTRATION_RESIDUE: Final = {
    "Lane <X>": re.compile(r"(?<![A-Za-z0-9])[Ll]ane (?:[A-H]|Video|RM)(?![A-Za-z0-9])"),
    "lane-<x>": re.compile(r"(?<![A-Za-z0-9])lane[_-][A-Za-z](?![A-Za-z0-9])"),
    "lane<X>": re.compile(r"(?<![A-Za-z0-9])lane[A-Z](?![a-z])"),
    "PM": re.compile(_PM_WORD),
    "pm/": re.compile(r"(?<![A-Za-z0-9])pm/"),
    "用户": re.compile(_USER),
    "decision number": re.compile(_DECISION + "|" + _DECISION_AFTER_PM),
    "time zone": re.compile(
        r"(?<![A-Za-z])(?:Australia|Pacific|Asia|Europe|America|Etc)/[A-Za-z_]+|(?<![A-Za-z])(?:AEDT|AEST)(?![A-Za-z])"
        r"|(?<![A-Za-z])(?:UTC|GMT)\s*\+\s*\d|\+\d{2}:?\d{2}(?!\d)|(?<=\d:\d\d) ?\+\d{1,2}(?!\d|[.,:]\d)"),
    "machine root": re.compile(r"/mnt/|/home/|(?<![A-Za-z0-9_.<>-])/data/|(?:^|(?<=[\s`(（]))~/", re.M),
    "system name": re.compile(r"scenelab", re.I),
}


def tz_residue(text: str) -> int:
    """How many time-zone labels or offsets a ``TZ_FILES`` text (or a registration text) still holds."""
    return len(REGISTRATION_RESIDUE["time zone"].findall(text))


def registration_residue(text: str) -> dict[str, int]:
    """{form: count} of the forms in ``REGISTRATION_RESIDUE`` that a replaced registration text still holds."""
    counts = {name: len(pattern.findall(text)) for name, pattern in REGISTRATION_RESIDUE.items()}
    return {name: n for name, n in counts.items() if n}


# ---------------------------------------------------------------------------------------------------------------------
# Extra private terms (PM R332 (9)): one literal per line, "#" comments, "literal<TAB>replacement" or <removed>.


@dataclass(frozen=True)
class ExtraTerm:
    lineno: int
    literal: str
    replacement: str


def parse_extra_terms(text: str) -> list[ExtraTerm]:
    terms: list[ExtraTerm] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        literal, sep, replacement = line.partition("\t")
        literal = literal.strip()
        replacement = replacement.strip() if sep else "<removed>"
        if not literal:
            raise ExportError(f"extra terms line {lineno}: empty term")
        if not replacement:
            raise ExportError(f"extra terms line {lineno}: empty replacement")
        terms.append(ExtraTerm(lineno, literal, replacement))
    return terms


def merge_extra_terms(table: Sequence[Entry], terms: Sequence[ExtraTerm]) -> tuple[Entry, ...]:
    """The table with the extra terms joined: longest first, each placed right after the last entry whose sample it
    matches inside (so that entry, the superstring, still applies first), else before every table entry."""
    merged = list(table)
    n_front = 0
    for term in sorted(terms, key=lambda t: (-len(t.literal), t.lineno)):
        pattern = r"\s+".join(map(re.escape, term.literal.split()))  # a line break or double space still matches (M7)
        entry = Entry(f"T{term.lineno:03d}", pattern, term.replacement, _I, (term.literal,))
        after = [i for i, other in enumerate(merged) if any(entry.compiled.search(s) for s in other.samples)]
        if after:
            merged.insert(max(after) + 1, entry)
        else:
            merged.insert(n_front, entry)
            n_front += 1
    result = tuple(merged)
    check_order(result)
    return result


# ---------------------------------------------------------------------------------------------------------------------
# Allow-list


@dataclass(frozen=True)
class ReviewedFailure:
    """A ``reviewed-failure`` line (review M10): the node, the file it refuses (one the table changed), the exported
    failure's exception type, optionally the test-file line (``TYPE@LINE``: for a test that prints no path) and why."""

    node: str
    path: str
    exception: str
    line: int | None
    reason: str


@dataclass
class Allowlist:
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)
    closure_drop: dict[str, str] = field(default_factory=dict)
    closure_keep: dict[str, str] = field(default_factory=dict)
    deferred: list[str] = field(default_factory=list)
    withheld: list[str] = field(default_factory=list)
    store: list[str] = field(default_factory=list)
    store_deferred: list[str] = field(default_factory=list)
    reviewed_failure: dict[str, ReviewedFailure] = field(default_factory=dict)


_DIRECTIVES: Final = ("include", "exclude", "excluded", "closure-drop", "closure-keep", "deferred", "withheld", "store",
                      "store-deferred", "reviewed-failure")


def store_name(arg: str, lineno: int) -> str:
    """A store name exactly as its canonical relative POSIX path: no ``.``, ``..`` or empty part, no absolute path,
    no trailing slash, no glob character (review I4)."""
    parts = arg.split("/")
    if (not arg or arg.startswith("/") or any(p in ("", ".", "..") for p in parts)
            or PurePosixPath(arg).as_posix() != arg or any(c in arg for c in "*?[\\")):
        raise ExportError(f"allow-list line {lineno}: a store name must be an exact canonical relative path")
    return arg


def _reviewed_failure(raw: str, lineno: int) -> ReviewedFailure:
    """``reviewed-failure<TAB>NODE<TAB>PATH<TAB>TYPE[@LINE]<TAB>REASON`` (tabs, so a node id may hold spaces)."""
    fields = raw.rstrip("\r\n").split("\t")
    if len(fields) != 5 or not all(f.strip() for f in fields[1:]):
        raise ExportError(f"allow-list line {lineno}: reviewed-failure needs NODE, PATH, TYPE[@LINE] and a REASON, "
                          "separated by tabs")
    _, node, path, exc, reason = (f.strip() for f in fields)
    line = None
    if "@" in exc:
        exc, _, at = exc.partition("@")
        if not at.isdigit():
            raise ExportError(f"allow-list line {lineno}: reviewed-failure TYPE@LINE needs a line number")
        line = int(at)
    return ReviewedFailure(node, path, exc, line, reason)


def parse_allowlist(text: str) -> Allowlist:
    allow = Allowlist()
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if raw.startswith("reviewed-failure\t"):
            entry = _reviewed_failure(raw, lineno)
            if entry.node in allow.reviewed_failure:
                raise ExportError(f"allow-list line {lineno}: a second reviewed-failure line for one node")
            allow.reviewed_failure[entry.node] = entry
            continue
        line = raw.split(" #", 1)[0].strip() if not raw.lstrip().startswith("#") else ""
        if not line:
            continue
        parts = line.split(None, 2)
        directive = parts[0]
        if directive not in _DIRECTIVES or len(parts) < 2:
            raise ExportError(f"allow-list line {lineno}: cannot read the directive")
        arg = parts[1]
        if directive == "reviewed-failure":
            raise ExportError(f"allow-list line {lineno}: reviewed-failure fields must be separated by tabs")
        if directive in ("excluded", "closure-drop", "closure-keep"):
            if len(parts) < 3 or not parts[2].strip():
                raise ExportError(f"allow-list line {lineno}: {directive} needs a reason")
            target = {"excluded": allow.excluded, "closure-drop": allow.closure_drop,
                      "closure-keep": allow.closure_keep}[directive]
            target[arg] = parts[2].strip()
            continue
        if len(parts) > 2:
            raise ExportError(f"allow-list line {lineno}: unexpected text after the path")
        if directive in ("store", "store-deferred"):
            (allow.store if directive == "store" else allow.store_deferred).append(store_name(arg, lineno))
        else:
            getattr(allow, directive).append(arg)
    return allow


def glob_regex(glob: str) -> re.Pattern[str]:
    out: list[str] = []
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _matches(path: str, globs: Iterable[str]) -> bool:
    return any(glob_regex(g).match(path) for g in globs)


@dataclass
class Selection:
    shipped: list[str]
    deferred: list[str]
    withheld: list[str]
    excluded: dict[str, str]


def _file_id(path: Path) -> tuple[int, int] | None:
    """(st_dev, st_ino) of an existing file (following symlinks), None if it does not exist; never opens it."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino


def check_deferred(
    tracked: Sequence[str],
    selection: Selection,
    allow: Allowlist,
    deferred_set: Sequence[tuple[str, str]],
    store: Path | None = None,
) -> None:
    """The allow-list must keep every member of the deferred set deferred (review I1); checked before any read.
    Store names are canonical (``store_name``); with ``store`` given, the resolved path of every ``store`` file must
    also differ from every deferred store file's (a symlink in the store; only metadata is read, review I4)."""
    repo_globs = [g for kind, g in deferred_set if kind == "repo"]
    store_names = [n for kind, n in deferred_set if kind == "store"]
    if any(kind not in ("repo", "store") for kind, _ in deferred_set):
        raise ExportError("the deferred set has an entry that is neither repo nor store")
    deferred, shipped = set(selection.deferred), set(selection.shipped)
    bad = sorted(p for p in tracked if _matches(p, repo_globs) and (p not in deferred or p in shipped))
    if bad:
        raise ExportError(f"the allow-list does not keep {len(bad)} file(s) of DEFERRED_UNTIL_FREEZE deferred "
                          "(refused before any read)")
    bad_store = sorted(n for n in store_names if n in allow.store or n not in allow.store_deferred)
    if store is not None and not bad_store:
        sealed = {(store / n).resolve() for n in store_names}
        bad_store = sorted(n for n in allow.store if (store / n).resolve() in sealed)
        # a hardlink has its own path: compare (device, inode) too (os.stat: metadata only, review M12)
        sealed_ids = {_file_id(store / n) for n in store_names} - {None}
        bad_store += sorted(n for n in allow.store if n not in bad_store and _file_id(store / n) in sealed_ids)
    if bad_store:
        raise ExportError(f"the allow-list does not keep {len(bad_store)} store file(s) of DEFERRED_UNTIL_FREEZE "
                          "deferred (refused before any read)")


def select(tracked: Sequence[str], allow: Allowlist) -> Selection:
    """Shipped (before the closure), deferred and withheld paths, and the reviewed exclusions."""
    tracked_set = set(tracked)
    for glob in allow.include + allow.exclude + allow.deferred + allow.withheld:
        if not any(glob_regex(glob).match(p) for p in tracked):
            raise ExportError(f"allow-list glob {glob!r} matches no tracked file (stale line)")
    for path in allow.excluded:
        if path not in tracked_set:
            raise ExportError(f"reviewed exclusion {path!r} is not a tracked file (stale line)")
    allowed = [p for p in tracked if _matches(p, allow.include) and not _matches(p, allow.exclude)]
    withheld = sorted(p for p in tracked if _matches(p, allow.withheld))
    if set(withheld) & set(allowed):
        raise ExportError("a withheld file is also allow-listed: " + ", ".join(sorted(set(withheld) & set(allowed))))
    deferred = sorted(p for p in allowed if _matches(p, allow.deferred))
    if any(not _matches(p, allow.include) for p in tracked if _matches(p, allow.deferred)):
        raise ExportError("a deferred file is not allow-listed")
    for path in allow.excluded:
        if path not in allowed:
            raise ExportError(f"reviewed exclusion {path!r} is not allow-listed in the first place")
    shipped = sorted(p for p in allowed if p not in deferred and p not in allow.excluded)
    return Selection(shipped, deferred, withheld, dict(sorted(allow.excluded.items())))


# ---------------------------------------------------------------------------------------------------------------------
# Import closure (design 1.1)


def _module_files(module: str) -> tuple[str, str]:
    base = module.replace(".", "/")
    return f"{base}.py", f"{base}/__init__.py"


def _imports(source: str, path: str) -> list[str]:
    """Dotted module names a file imports (absolute; relative ones resolved against the file's package)."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        raise ExportError(f"{path}: cannot parse ({exc.msg}, line {exc.lineno})") from exc
    package = str(PurePosixPath(path).parent).replace("/", ".")
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".") if package != "." else []
                parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
                base = ".".join(parts + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            names.append(base)
            names.extend(f"{base}.{alias.name}" for alias in node.names if alias.name != "*")
    return names


def closure(shipped: Sequence[str], tracked: Sequence[str], sources: Mapping[str, str],
            keep: Iterable[str] = ()) -> dict[str, list[str]]:
    """Fixed point of the import-closure rule: {dropped path: [unshipped local modules it imports]}.  A ``keep`` path
    (a reviewed ``closure-keep`` test, PM R428 (3)) ships although it imports an unshipped module: it is not dropped
    and its own imports are not counted, so its tests fail as a missing input on both copies and are skipped."""
    keep = set(keep)
    tracked_set = set(tracked)
    tops = {p.split("/", 1)[0] for p in tracked if "/" in p and p.endswith(".py")}
    tops |= {p[:-3] for p in tracked if "/" not in p and p.endswith(".py")}
    current = set(shipped)
    dropped: dict[str, list[str]] = {}
    while True:
        new_drops: dict[str, list[str]] = {}
        for path in sorted(p for p in current if p.endswith(".py") and p not in keep):
            missing: list[str] = []
            here = str(PurePosixPath(path).parent)
            for module in _imports(sources[path], path):
                if not module:
                    continue
                top = module.split(".", 1)[0]
                candidates: list[str] = []
                if top in tops:
                    candidates.extend(_module_files(module))
                if path.startswith("tests/") and here != ".":  # pytest puts the test file's directory on sys.path
                    candidates.extend(f"{here}/{c}" for c in _module_files(module))
                hits = [c for c in candidates if c in tracked_set]
                if hits and not any(c in current for c in hits):
                    missing.append(module)
            if missing:
                new_drops[path] = sorted(set(missing))
        if not new_drops:
            return dropped
        dropped.update(new_drops)
        current -= set(new_drops)


# ---------------------------------------------------------------------------------------------------------------------
# Git access (read only)


def _git(repo: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    proc = subprocess.run(["git", "-C", str(repo), *args], input=input_bytes, capture_output=True, check=False)
    if proc.returncode != 0:
        raise ExportError(f"git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


@dataclass(frozen=True)
class Blob:
    path: str
    mode: str
    oid: str


def resolve_head(repo: Path) -> str:
    """HEAD as a commit id, resolved once per export (the guard, the tree and ``source_tree`` all use it)."""
    return _git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()


def ls_tree(repo: Path, commit: str = "HEAD") -> dict[str, Blob]:
    out = _git(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
    blobs: dict[str, Blob] = {}
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, path_b = record.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = path_b.decode("utf-8")
        if kind != "blob":
            raise ExportError(f"{path}: a {kind} in the tree (submodules are not supported)")
        blobs[path] = Blob(path, mode, oid)
    return blobs


def read_blobs(repo: Path, blobs: Sequence[Blob]) -> dict[str, bytes]:
    """Contents of the blobs (``git cat-file --batch``)."""
    if not blobs:
        return {}
    out = _git(repo, "cat-file", "--batch", input_bytes="".join(f"{b.oid}\n" for b in blobs).encode())
    result: dict[str, bytes] = {}
    pos = 0
    for blob in blobs:
        end = out.index(b"\n", pos)
        header = out[pos:end].decode().split()
        if len(header) != 3 or header[0] != blob.oid or header[1] != "blob":
            raise ExportError(f"{blob.path}: unexpected git cat-file header")
        size = int(header[2])
        result[blob.path] = out[end + 1 : end + 1 + size]
        pos = end + 1 + size + 1
    return result


def hash_blob(repo: Path, blob: Blob) -> str:
    """sha256 of a blob's bytes, streamed into the hash (never decoded, kept or printed)."""
    digest = hashlib.sha256()
    with subprocess.Popen(["git", "-C", str(repo), "cat-file", "blob", blob.oid], stdout=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        while chunk := proc.stdout.read(1 << 20):
            digest.update(chunk)
    if proc.returncode != 0:
        raise ExportError(f"{blob.path}: git cat-file failed")
    return digest.hexdigest()


def hash_file(path: Path) -> str:
    """sha256 of a file at an exact path, streamed (``sha256sum`` semantics; never decoded, kept or printed)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def freeze_guard(repo: Path, commit: str = "HEAD") -> str:
    """Refuse ``--include-deferred`` unless the commit carries the freeze tag; returns the tag name."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "describe", "--exact-match", "--tags", "--match", FREEZE_TAG, commit],
        capture_output=True, check=False,
    )
    tag = proc.stdout.decode().strip()
    if proc.returncode != 0 or tag != FREEZE_TAG:
        raise ExportError(f"--include-deferred refused: HEAD is not the tag {FREEZE_TAG!r}")
    return tag


# ---------------------------------------------------------------------------------------------------------------------
# The scan (check_anon)


@dataclass(frozen=True)
class Hit:
    rule: str
    path: str
    offset: int  # byte offset in the scanned unit; -1 when the unit is decoded text (JSON strings, PDF text)
    where: str

    def line(self) -> str:
        return f"HIT {self.rule} {self.path} @{self.offset} ({self.where})"


@dataclass(frozen=True)
class ScanRules:
    ids: tuple[str, ...]
    rules: tuple[Rule, ...]
    denylist: Path
    rule_set: str = "r430"
    scoped: frozenset[str] = frozenset()  # the scoped rules (``SCOPED_RULES``) this rule set applies


# The scoped rules, applied by ``scan_text_file`` to some files only (not through ``ScanRules.rules``)
SCOPED_RULES: Final = ("x:tz", "x:tz-prose", "x:tz-offset", "x:mnt-root")
_EXTRA_IDS: Final = tuple(rule_id for rule_id, _ in EXTRA_SCAN_RULES)
# The rule sets (PM ruling on R430 (2)), each the set of the extra and scoped rule ids it applies (every denylist and
# extra-terms rule is in each): "r430", the default and the export's, has every rule; "r428", the rules of the R428
# round (without x:tz-name, x:data-root and the scoped x:tz-prose / x:mnt-root), is used only by the supplement's two
# scan tests (tests/test_supplement.py), whose two known hits are to be fixed in the supplement after submission.
RULE_SETS: Final = {
    "r430": frozenset(_EXTRA_IDS + SCOPED_RULES),
    "r428": frozenset(_EXTRA_IDS + SCOPED_RULES) - {"x:tz-name", "x:data-root", "x:tz-prose", "x:tz-offset",
                                                    "x:mnt-root"},
}


def scan_rules(denylist: Path, extra_terms: Sequence[ExtraTerm] = (), rule_set: str = "r430") -> ScanRules:
    """Every denylist rule (``pdf:`` as plain), the extra rules and the extra-terms literals, each with an id; the
    extra rules and the scoped rules of ``rule_set`` (``RULE_SETS``)."""
    if rule_set not in RULE_SETS:
        raise ExportError(f"unknown scan rule set {rule_set!r}")
    rules = load_rules(denylist)
    linenos = [
        n for n, raw in enumerate(Path(denylist).read_text(encoding="utf-8").splitlines(), start=1)
        if raw.strip() and not raw.strip().startswith("#")
    ]
    if len(linenos) != len(rules):
        raise ExportError("denylist: rule count differs from check_paper.load_rules")
    ids = [f"deny:L{n}" for n in linenos]
    all_rules: list[Rule] = list(rules)
    applied = RULE_SETS[rule_set]
    for rule_id, pattern in EXTRA_SCAN_RULES:
        if rule_id not in applied:
            continue
        ids.append(rule_id)
        all_rules.append((f"re:{pattern}", re.compile(pattern, re.IGNORECASE), False))
    for term in extra_terms:
        phrase = collapse(term.literal)
        ids.append(f"term:L{term.lineno}")
        all_rules.append((f'"{phrase}"', re.compile(re.escape(phrase), re.IGNORECASE), False))
    labels = [r[0] for r in all_rules]
    if len(set(labels)) != len(labels):
        raise ExportError("scan rules: two rules share a label")
    return ScanRules(tuple(ids), tuple(all_rules), Path(denylist), rule_set,
                     frozenset(r for r in SCOPED_RULES if r in applied))


def _raw_offset(text: str, pattern: re.Pattern[str]) -> int:
    """Byte offset of the first match in the raw text, or of the collapsed match mapped back; -1 if neither."""
    match = pattern.search(text)
    if match is not None:
        return len(text[: match.start()].encode("utf-8"))
    chars: list[str] = []
    index: list[int] = []
    in_ws = False
    for i, ch in enumerate(text):
        norm = unicodedata.normalize("NFKC", ch)
        if norm and all(c.isspace() for c in norm):
            if not in_ws:
                chars.append(" ")
                index.append(i)
            in_ws = True
            continue
        in_ws = False
        for c in norm:
            chars.append(c)
            index.append(i)
    match = pattern.search("".join(chars))
    if match is None:
        return -1
    return len(text[: index[match.start()]].encode("utf-8"))


# every character of Unicode category Cf (format: zero-width spaces and joiners, bidi marks, soft hyphen, BOM, ...)
_CF: Final = re.compile(
    "[" + "".join(re.escape(chr(c)) for c in range(0x110000) if unicodedata.category(chr(c)) == "Cf") + "]"
)


def scan_unit(text: str, path: str, where: str, rules: ScanRules, offsets: bool = True) -> list[Hit]:
    """Hits of every rule in one piece of text, through check_paper.scan_text; the findings (which carry the matched
    phrase for a ``re:`` rule) are mapped to rule ids and never printed."""
    hits: list[Hit] = []
    if _CF.search(text):  # a zero-width or other format character inside a name (review M1)
        no_cf = _CF.sub("", text)
        hits += [Hit(h.rule, h.path, -1, h.where + "+no-cf") for h in scan_unit(no_cf, path, where, rules, False)]
    findings = scan_text(text, where, rules.rules)
    if not findings:
        return hits
    prefix = f"{where}: "
    for rule_id, (label, pattern, _pdf) in zip(rules.ids, rules.rules, strict=True):
        exact = prefix + label
        if label.startswith("re:"):
            found = any(f.startswith(exact + ' matched "') for f in findings)
        else:
            found = exact in findings
        if found:
            hits.append(Hit(rule_id, path, _raw_offset(text, pattern) if offsets else -1, where))
    return hits


def _json_strings(value: object) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield str(key)
            yield from _json_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _json_strings(item)


HTML_SUFFIXES: Final = frozenset({".svg", ".md", ".html", ".xml"})
_BASE64_RUN: Final = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")


def _py_strings(text: str, path: str) -> str:
    """Every str (and bytes, as latin-1) constant of a Python file, decoded (so ``\\x53`` escapes are seen)."""
    values: list[str] = []
    for node in ast.walk(ast.parse(text, filename=path)):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                values.append(node.value)
            elif isinstance(node.value, bytes):
                values.append(node.value.decode("latin-1"))
    return "\n".join(values)


def _base64_runs(text: str) -> str:
    """The decoded bytes (as latin-1) of every run of 16+ base64 characters that decodes (review M1)."""
    out: list[str] = []
    for match in _BASE64_RUN.finditer(text):
        run = match.group(0)
        try:
            out.append(base64.b64decode(run + "=" * (-len(run) % 4), validate=True).decode("latin-1"))
        except (binascii.Error, ValueError):
            continue
    return "\n".join(out)


def _is_text_name(path: str) -> bool:
    name = PurePosixPath(path).name
    return name in TEXT_NAMES or PurePosixPath(path).suffix in TEXT_SUFFIXES


def scan_name(path: str, rules: ScanRules) -> list[Hit]:
    hits = scan_unit(path, path, "name", rules)
    if not path.isascii():
        hits.append(Hit("x:non-ascii-name", path, 0, "name"))
    return hits


def _tz_scoped(path: str) -> bool:
    """A bundle path whose time-zone labels and offsets the export replaces (the scan's ``x:tz`` rule applies)."""
    rel = path.rsplit("!", 1)[-1].removeprefix(ZIP_PREFIX)
    return (rel.startswith(f"{STORE_PREFIX}/") and not is_store_code_and_data(rel)) or rel in TZ_FILES


def _scan_prose(path: str, text: str, suffix: str, scoped: frozenset[str]) -> list[Hit]:
    """The scoped PM R430 rules (``TZ_LEFT``, ``TZ_OFFSET_ANY``, ``MNT_ROOT``) of ``scoped``: offsets are -1 for a Python file's prose
    (joined)."""
    rel = path.rsplit("!", 1)[-1].removeprefix(ZIP_PREFIX)
    hits: list[Hit] = []
    if suffix == ".py":
        try:
            prose = "\n".join(text[a:b] for a, b in python_prose_spans(text))
        except SyntaxError:
            return hits  # x:py-invalid
        for rule, pattern in (("x:tz-prose", TZ_LEFT), ("x:tz-offset", TZ_OFFSET_ANY), ("x:mnt-root", MNT_ROOT)):
            if rule in scoped and pattern.search(prose):
                hits.append(Hit(rule, path, -1, "py-prose"))
        return hits
    for rule, pattern in (("x:tz-prose", TZ_LEFT), ("x:tz-offset", TZ_OFFSET_ANY)):
        if rule in scoped and is_prose_md(rel) and (match := pattern.search(text)) is not None:
            hits.append(Hit(rule, path, len(text[: match.start()].encode("utf-8")), "text"))
    if "x:mnt-root" in scoped and (match := MNT_ROOT.search(text)) is not None:
        hits.append(Hit("x:mnt-root", path, len(text[: match.start()].encode("utf-8")), "text"))
    return hits


def scan_text_file(path: str, data: bytes, rules: ScanRules) -> list[Hit]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [Hit("x:not-utf8", path, exc.start, "text")]
    text = blank_reviewed(path, text)  # a VERBATIM file's reviewed strings (none for any other path)
    hits = scan_unit(text, path, "text", rules)
    if "x:tz" in rules.scoped and _tz_scoped(path):  # A-7 item 7: a time-zone label or offset ("+11:00", "+1100", "AEDT") left in such a file
        match = REGISTRATION_RESIDUE["time zone"].search(text)
        if match is not None:
            hits.append(Hit("x:tz", path, len(text[: match.start()].encode("utf-8")), "text"))
    suffix = PurePosixPath(path).suffix
    hits += _scan_prose(path, text, suffix, rules.scoped)
    if suffix in TEX_SUFFIXES:
        hits += scan_unit(untex(text), path, "untex", rules, offsets=False)
    if suffix in HTML_SUFFIXES and html.unescape(text) != text:
        hits += scan_unit(html.unescape(text), path, "html-unescaped", rules, offsets=False)
    if suffix == ".py":
        try:
            strings = _py_strings(text, path)
        except SyntaxError:
            hits.append(Hit("x:py-invalid", path, -1, "py"))
        else:
            hits += scan_unit(strings, path, "py-strings", rules, offsets=False)
    decoded = _base64_runs(text)
    if decoded:
        hits += scan_unit(decoded, path, "base64", rules, offsets=False)
    if suffix in (".json", ".jsonl"):
        docs: list[object] = []
        try:
            if suffix == ".json":
                docs.append(json.loads(text))
            else:
                docs.extend(json.loads(line) for line in text.splitlines() if line.strip())
        except json.JSONDecodeError as exc:
            hits.append(Hit("x:json-invalid", path, len(text[: exc.pos].encode("utf-8")), "json"))
        else:
            strings = "\n".join(s for doc in docs for s in _json_strings(doc))
            hits += scan_unit(strings, path, "json", rules, offsets=False)
    return hits


PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
PNG_ALLOWED: Final = frozenset({b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs"})


def _png_text(kind: bytes, body: bytes) -> str:
    """The readable text of a tEXt / zTXt / iTXt chunk (best effort; the chunk is rejected anyway)."""
    try:
        if kind == b"tEXt":
            return body.replace(b"\0", b"\n").decode("latin-1")
        if kind == b"zTXt":
            key, _, rest = body.partition(b"\0")
            return key.decode("latin-1") + "\n" + zlib.decompress(rest[1:]).decode("latin-1")
        if kind == b"iTXt":
            key, _, rest = body.partition(b"\0")
            flag, _method, rest = rest[0], rest[1], rest[2:]
            lang, _, rest = rest.partition(b"\0")
            trans, _, rest = rest.partition(b"\0")
            text = zlib.decompress(rest) if flag else rest
            return "\n".join(x.decode("utf-8", "replace") for x in (key, lang, trans, text))
    except (zlib.error, IndexError):
        return body.decode("latin-1")
    return body.decode("latin-1")


def scan_png(path: str, data: bytes, rules: ScanRules) -> list[Hit]:
    """Chunk walk (after study/wp10/form/check_frames.py): only the allowed chunks; text chunks are also scanned."""
    if not data.startswith(PNG_SIGNATURE):
        return [Hit("png:malformed", path, 0, "png")]
    hits: list[Hit] = []
    pos = len(PNG_SIGNATURE)
    while True:
        if pos + 12 > len(data):
            return hits + [Hit("png:malformed", path, pos, "png")]
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        end = pos + 12 + length
        if end > len(data):
            return hits + [Hit("png:malformed", path, pos, "png")]
        kind, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[end - 4 : end])
        if zlib.crc32(kind + body) != crc:
            hits.append(Hit("png:bad-crc", path, pos, "png"))
        if kind not in PNG_ALLOWED:
            name = kind.decode("latin-1")
            hits.append(Hit(f"png:chunk-{name}", path, pos, "png"))
            if kind in (b"tEXt", b"zTXt", b"iTXt"):
                hits += [Hit(h.rule, path, pos, f"png:{name}") for h in scan_unit(_png_text(kind, body), path,
                                                                                 f"png:{name}", rules, False)]
        pos = end
        if kind == b"IEND":
            break
    if pos < len(data):
        hits.append(Hit("png:after-iend", path, pos, "png"))
        hits += [Hit(h.rule, path, pos, "png:after-iend") for h in
                 scan_unit(data[pos:].decode("latin-1"), path, "png:after-iend", rules, False)]
    return hits


def scan_pdf(path: str, data: bytes, rules: ScanRules) -> list[Hit]:
    """check_paper.find_identifying_tokens on the PDF (denylist, pdf: rules included), plus every /Info key and the
    XMP packet with all rules, plus the extracted text with the extra rules."""
    from pypdf import PdfReader

    hits: list[Hit] = []
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "scan.pdf"
        pdf.write_bytes(data)
        try:
            findings = find_identifying_tokens([], pdf, rules.denylist)
            reader = PdfReader(pdf)
            info = reader.metadata or {}
            info_text = "\n".join(f"{k}\n{v}" for k, v in info.items())
            xmp = reader.trailer["/Root"].get("/Metadata")
            xmp_text = xmp.get_object().get_data().decode("utf-8", "replace") if xmp is not None else ""
            page_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:  # noqa: BLE001 - any unreadable PDF fails the scan
            return [Hit("pdf:unreadable", path, -1, f"pdf ({type(exc).__name__})")]
    deny_ids = [i for i in rules.ids if i.startswith("deny:")]
    for rule_id, (label, _p, _pdf) in zip(deny_ids, rules.rules, strict=False):
        if any(f.split(": ", 1)[1].startswith(label) for f in findings if ": " in f):
            hits.append(Hit(rule_id, path, -1, "pdf:check_paper"))
    hits += scan_unit(info_text, path, "pdf:info", rules, False)
    hits += scan_unit(xmp_text, path, "pdf:xmp", rules, False)
    extra = ScanRules(rules.ids[len(deny_ids):], rules.rules[len(deny_ids):], rules.denylist, rules.rule_set,
                      rules.scoped)
    hits += scan_unit(page_text, path, "pdf:text", extra, False)
    return hits


def scan_zip(path: str, data: bytes, rules: ScanRules) -> list[Hit]:
    """Member names, archive and member comments, extra fields (central and local), timestamps, order, then members."""
    hits: list[Hit] = []
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return [Hit("zip:malformed", path, 0, "zip")]
    with archive:
        if archive.comment:
            hits.append(Hit("zip:comment", path, -1, "zip"))
            hits += scan_unit(archive.comment.decode("latin-1"), path, "zip:comment", rules, False)
        names = [info.filename for info in archive.infolist()]
        if names != sorted(names):
            hits.append(Hit("zip:order", path, -1, "zip"))
        if len(set(names)) != len(names):
            hits.append(Hit("zip:duplicate", path, -1, "zip"))
        for info in archive.infolist():
            member = f"{path}!{info.filename}"
            hits += [Hit(h.rule, member, h.offset, "zip:name") for h in scan_name(info.filename, rules)]
            if info.comment:
                hits.append(Hit("zip:member-comment", member, info.header_offset, "zip"))
                hits += scan_unit(info.comment.decode("latin-1"), member, "zip:member-comment", rules, False)
            if info.extra:
                hits.append(Hit("zip:extra", member, info.header_offset, "zip"))
                hits += scan_unit(info.extra.decode("latin-1"), member, "zip:extra", rules, False)
            local = data[info.header_offset : info.header_offset + 30]
            if len(local) == 30 and local[:4] == b"PK\x03\x04":
                fn_len, extra_len = struct.unpack("<HH", local[26:30])
                if extra_len:
                    start = info.header_offset + 30 + fn_len
                    hits.append(Hit("zip:extra-local", member, info.header_offset, "zip"))
                    hits += scan_unit(data[start : start + extra_len].decode("latin-1"), member, "zip:extra-local",
                                      rules, False)
            else:
                hits.append(Hit("zip:malformed", member, info.header_offset, "zip"))
            if info.date_time != ZIP_DATE:
                hits.append(Hit("zip:timestamp", member, info.header_offset, "zip"))
            if info.is_dir():
                continue
            hits += scan_bytes(member, archive.read(info), rules)
    return hits


def scan_bytes(path: str, data: bytes, rules: ScanRules) -> list[Hit]:
    """Hits for one file by its type (the name is scanned separately)."""
    suffix = PurePosixPath(path.rsplit("!", 1)[-1]).suffix.lower()
    if suffix == ".png":
        return scan_png(path, data, rules)
    if suffix == ".pdf":
        return scan_pdf(path, data, rules)
    if suffix == ".zip":
        return scan_zip(path, data, rules)
    if _is_text_name(path.rsplit("!", 1)[-1]):
        return scan_text_file(path, data, rules)
    return [Hit("x:type", path, -1, "type")]


def scan_tree(root: Path, files: Iterable[str], rules: ScanRules) -> list[Hit]:
    """Every file (exact relative paths, no walk) and every path component."""
    hits: list[Hit] = []
    for rel in sorted(files):
        hits += scan_name(rel, rules)
        hits += scan_bytes(rel, (root / rel).read_bytes(), rules)
    return hits


def check_anon(paths: Sequence[Path], rules: ScanRules) -> list[Hit]:
    """Scan only: a bundle directory, a zip, a PDF or any other file.  A directory is read through the files its
    SHA256SUMS names (no directory is walked), so it must sit next to its ``anon.zip``, whose member set must equal
    those files plus SHA256SUMS (a file planted in the directory but not in the zip is not seen; the export itself
    scans its own file list, the zip and a fresh unzip)."""
    hits: list[Hit] = []
    for target in paths:
        if target.is_dir():
            sums = (target / "SHA256SUMS").read_text(encoding="utf-8")
            files = [line.split("  ", 1)[1] for line in sums.splitlines() if line.strip()] + ["SHA256SUMS"]
            sibling = target.parent / "anon.zip"
            if not sibling.is_file():
                hits.append(Hit("x:no-sibling-zip", target.name, -1, "check"))
            else:
                with zipfile.ZipFile(sibling) as archive:
                    members = sorted(n[len(ZIP_PREFIX):] for n in archive.namelist())
                if members != sorted(files):
                    hits.append(Hit("x:zip-differs-from-sums", target.name, -1, "check"))
            hits += scan_tree(target, files, rules)
        else:
            hits += scan_name(target.name, rules)
            hits += scan_bytes(target.name, target.read_bytes(), rules)
    return hits


# ---------------------------------------------------------------------------------------------------------------------
# Writing


def _dumps(doc: object) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_zip(path: Path, root: Path, files: Sequence[str]) -> None:
    """Deterministic zip: sorted members under ZIP_PREFIX, fixed timestamp and mode, no extra fields, no comment."""
    with zipfile.ZipFile(path, "w") as archive:
        for rel in sorted(files):
            info = zipfile.ZipInfo(ZIP_PREFIX + rel, date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = ZIP_MODE << 16
            info.extra = b""
            info.comment = b""
            archive.writestr(info, (root / rel).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        archive.comment = b""


def unzip_fresh(zip_path: Path, dest: Path) -> list[str]:
    files: list[str] = []
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = info.filename
            if not name.startswith(ZIP_PREFIX) or ".." in PurePosixPath(name).parts or name.endswith("/"):
                raise ExportError(f"zip member {name!r} is outside {ZIP_PREFIX}")
            rel = name[len(ZIP_PREFIX) :]
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))
            files.append(rel)
    return sorted(files)


# ---------------------------------------------------------------------------------------------------------------------
# The submission source (A-7, item 4): overleaf/main.tex ships as the paper's source, without the generated blocks and
# the table parked after \end{document} (not typeset; kept in the repository for the tests and the pipeline), and with
# the generated-block marker lines in neutral wording (no generator path).  Done here, on the exported copy only;
# the repository's main.tex is not changed.  The bundle tests' unreplaced copy gets the same cut file (it is what
# ships, apart from the table).

SUBMISSION_SOURCE: Final = "overleaf/main.tex"
_END_DOCUMENT: Final = re.compile(r"^\\end\{document\}[ \t]*$", re.M)
_BLOCK_OPEN: Final = re.compile(r"^% >>> generated by (?P<gen>\S+): (?P<name>[A-Za-z0-9_]+) -- do not edit$", re.M)
_BLOCK_NOTE: Final = re.compile(r"^% Generated by (?P<gen>\S+) from (?P<src>.+) -- do not edit\.$", re.M)
_GENERATOR: Final = re.compile(r"make_all|analysis[/.]")


def submission_source(text: str) -> str:
    """``main.tex`` cut after its one ``\\end{document}`` line; each block's opening marker and note in neutral wording
    ("% >>> generated block: NAME -- do not edit", "% Generated from SOURCES -- do not edit.").  Refused
    (``ExportError``) when the file has not exactly one ``\\end{document}`` line or a comment line still names the
    generator afterwards."""
    ends = list(_END_DOCUMENT.finditer(text))
    if len(ends) != 1:
        raise ExportError(f"{SUBMISSION_SOURCE}: {len(ends)} \\end{{document}} lines (one expected)")
    end = ends[0].end()
    out = text[: end + 1 if text[end:end + 1] == "\n" else end]
    out = _BLOCK_OPEN.sub(lambda m: f"% >>> generated block: {m['name']} -- do not edit", out)
    out = _BLOCK_NOTE.sub(lambda m: f"% Generated from {m['src']} -- do not edit.", out)
    left = [n for n, line in enumerate(out.splitlines(), start=1)
            if line.lstrip().startswith("%") and _GENERATOR.search(line)]
    if left:
        raise ExportError(f"{SUBMISSION_SOURCE}: comment lines {left[:5]} still name the generator")
    return utc_macros(out)


_MACRO_DEF: Final = re.compile(r"^\\newcommand\{\\(?P<name>[A-Za-z]+)\}\{(?P<value>[^{}\n]*)\}", re.M)
_OFFSET_VALUE: Final = re.compile(r"UTC[+\u2212-]\d{2}(?::\d{2})?")


def utc_macros(text: str) -> str:
    """PM R430 (1a): a macro whose value is a timestamp with an offset is written in UTC (``to_utc``), one whose value
    is an offset ("UTC+11", as ``analysis.wp10_expert.form_closed`` writes it) becomes "UTC+00"; refused
    (``ExportError``) if such a macro is used anywhere but in its own definition (only macros the text does not use
    are changed, so nothing typeset changes)."""
    changed: list[str] = []

    def repl(m: re.Match[str]) -> str:
        value = m["value"]
        if ISO_OFFSET.fullmatch(value):
            new = utc_timestamps(value)[0]
        elif _OFFSET_VALUE.fullmatch(value) and value != "UTC+00":
            new = "UTC+00"
        else:
            return m.group(0)
        if new != value:
            changed.append(m["name"])
        whole, start = m.group(0), m.start("value") - m.start()
        return whole[:start] + new + whole[start + len(value):]

    out = _MACRO_DEF.sub(repl, text)
    used = [name for name in changed if len(re.findall(r"\\" + name + r"(?![A-Za-z])", out)) != 1]
    if used:
        raise ExportError(f"{SUBMISSION_SOURCE}: {', '.join(used)} carry a time zone and are used in the text (only "
                          "unused macros are written in UTC)")
    return out


SOURCE_TRANSFORMS: Final = {SUBMISSION_SOURCE: ("submission-source", submission_source)}

# Files that ship byte for byte, outside the table and the prose rules (A-7 round 4, PM R436 (5)): {path: (reason,
# the exact strings in it that the scan accepts as a reviewed exception)}.  The conference's style file names its
# maintainers by their e-mail addresses in two comments; they are the template's text, not the authors'.  The export
# refuses such a file if the table would change anything in it but those strings, and the scan reads it with those
# strings blanked (any other hit stays a hit).
VERBATIM: Final = {
    "overleaf/ISARC.sty": ("the conference's LaTeX style as distributed; its comments name the template's maintainers",
                           ("redacted@example.invalid", "redacted@example.invalid")),
}


def _bundle_rel(path: str) -> str:
    """The bundle path of a scanned path (a tree path, or ``anon.zip!anon/<path>``)."""
    return path.rsplit("!", 1)[-1].removeprefix(ZIP_PREFIX)


def blank_reviewed(path: str, text: str) -> str:
    """``text`` with the reviewed strings of a ``VERBATIM`` file (by its bundle path) blanked, same length."""
    for literal in VERBATIM.get(_bundle_rel(path), ("", ()))[1]:
        text = text.replace(literal, "x" * len(literal))
    return text


def check_verbatim(path: str, text: str, table: Sequence[Entry]) -> None:
    """A ``VERBATIM`` file: the table, the prose rules and the time-zone values change nothing in it but the reviewed
    strings."""
    blanked = blank_reviewed(path, text)
    out = replace_tz_prose(path, apply_table(blanked, table)[0])[0]
    if out != blanked:
        raise ExportError(f"{path}: a verbatim file holds strings the table would replace besides its reviewed ones")


def registered_sums(store: Path, names: Sequence[str]) -> dict[str, str]:
    """{name: sha256} of the store's ``SHA256SUMS`` (when it is a ``store`` file) for the shipped store files it lists:
    their ``source_sha256`` must be these registered digests (A-7, decision a)."""
    if "SHA256SUMS" not in names:
        return {}
    sums: dict[str, str] = {}
    for line in (store / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, sep, name = line.partition("  ")
        if not sep or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ExportError("store SHA256SUMS: a line is not '<sha256>  <name>'")
        if name in names:
            sums[name] = digest
    return sums


README_TEMPLATE: Final = """# Anonymous code and data bundle

This bundle holds the analysis code, the eval_v4 code, their tests, the generated tables and figures, the per-run
summary rows of the imports, the paper's source and the registration documents of the study, for double-blind review.

## Layout

- `analysis/`: analysis code (importers, tables, numbers); `eval_v4/`: the evaluator, its defaults, geometry,
  registration copies and constraints; `tools/`, `study/`: adapters and the modules the analysis imports;
  `tests/`: the tests.
- `data/`: generated tables and figures (`data/derived/`), per-run summary rows and run-level provenance of the imports
  (`data/v4/`, `data/stage31/`, `data/site/`, ...), and `data/MANIFEST.json` (the data manifest).
- `overleaf/`: the paper's source as submitted (`main.tex`, with `references.bib` and the conference style). The
  repository's `main.tex` also keeps, after `\\end{{document}}`, generated blocks the paper no longer uses; they are
  left out here, and the comment lines that open each generated block do not name the generator. Two macros the text
  does not use (the moment the expert form closed, and its offset) are written in UTC here.
- `registration/`: the registration documents and their DEVIATIONS files, with the replacements below, and the
  registered code and data files (`.json`, `.py`), which have only the replacements of the repository's code and
  data (Registration files). {sums_note}
- `data/v4/registration/en/`: English translations of the registration files the paper relies on (the Chinese
  originals are authoritative); each translation's first line pins its original's registered sha256.
- `MANIFEST.anon.json`: every file with its sha256 here and the sha256 of the original (`source_sha256`); files held
  back are listed with their original sha256 only. `SHA256SUMS`: the sha256 of every file (`sha256sum -c SHA256SUMS`).

The environment is `pyproject.toml` and `uv.lock` (`uv sync --locked`, Python {python}).

## What runs here

{runs_note}

## Replacements

Identifying strings in this bundle (the system, repository, path and account names) were replaced by placeholders
such as `AnonSys` and `<path>`. Only the files rewritten this way have digests that differ from the originals': a
sha256 value inside a data file, a registration document or the paper that pins one of them refers to the original,
unreplaced bytes and does not match the file here. `MANIFEST.anon.json` lists each file's own hash (also in
`SHA256SUMS`) next to the original's `source_sha256`; the two differ exactly for the rewritten files (and for
`overleaf/main.tex`, see Layout), and every other file listed there with a `source_sha256` is the original byte for
byte; the files this export generates (this README, `MANIFEST.anon.json`, `SHA256SUMS` and the two files under
`tests/` described in Tests) have no original, and their `source_sha256` is null. The original files and the replacement mapping will be provided with the
camera-ready version.

The placeholders: `AnonSys` (`anonsys`, `ANONSYS`, `anonSys`) for the system, `<old-repo>` and `<new-repo>` for its two
repositories, `<path>` for the root of an absolute path on the project's machines, with the rest of the path kept, as
in the translations: a home directory (with the cache and configuration directories under it), the project's folders
on the two storage mounts and on the data disk, any other path under the data disk's root, and, in comments,
docstrings and skip reasons, a storage mount or the data disk named on its own. Code that checks its own output for
such roots keeps the literal patterns it checks for (such as `"/mnt/"` and `"/data/"`), and some tests build made-up
paths of the same shape. `<tmp>` and `<drive>` stand for other storage locations, `<tz>` for a time-zone region name,
`<user>` for an account id and `<removed>` for anything else. The `repo` field of `data/MANIFEST.json` names a repository by the same
placeholders. A few data files and exporters already wrote `<store>` (the evidence store) and `<data>` (the Stage 3.1
data disk) themselves; those are kept as they are. Outside the registration documents, code, tests and data keep the project's
internal labels as they are: the agents' work streams ("Lane C", "PM") and the numbers of its decision records
(R118, U41); they name no person, and code and tests use them as identifiers.

Time zones: time-zone names and abbreviations are removed. In comments, docstrings, skip reasons and the hand-written
Markdown files a clock keeps the value it was recorded with and its UTC offset or zone abbreviation is written "(local
time)", as in the registration translations; an offset in a format example is written `UTC+hh` or `+hh:mm`. In code
and in the tests' values a zone abbreviation is written "(local time)" too, and a region zone name becomes `<tz>` (the
few tests that need the real zone are skipped, see Tests). Timestamps in the data, in the files generated from them
and in the tests' values keep the UTC offset they were recorded with, except the two unused macros in
`overleaf/main.tex` (see Layout), which are written in UTC. The registration documents, their translations and
`data/v4/census/RULES.md` write "(local time)" for an offset (below); the registered code and data files keep their
recorded offsets, like the repository's.

## Registration files

The registration documents in `registration/` (the `.md` files) are the registered documents with internal names
replaced by the stand-ins of
the English translations (rules R-1 to R-7 of `data/v4/registration/en/README.md`), so that an original and its
translation use one set of stand-ins: an agent's name ("Lane C", and inside a file, folder or branch name `lane-c`,
`laneD`) becomes its role ("the simulation agent", `<simulation agent>`); "PM" becomes "the coordinating agent"
(`<coordinating agent>` as a part of a name, `<agent folder>` at the start of a relative path); 用户 (the user) becomes
"the author"; a decision number becomes "[decision record]" (`<decision record>` in a code span or a file name); a
path on the project's machines keeps its tail after `<path>`; a repository named by its directory name becomes "the
new repository" or "the old repository"; the system's name becomes "the system" (`<system>` in a code span or a
name); and time-zone labels and UTC offsets become "(local time)" (all times in them are local time). A bare agent letter
("C 确认"), the word "lane", ids of one digit (the WP7 conditions R1-R4, the WP10 questions Q1-Q3), a cited
document's ids (R2-2) and a plan's item ids are kept as written. Because of these replacements the rewritten
files' digests differ from the registered ones (a registered code or data file that no replacement touches is the
registered bytes): each file's registered digest is its `source_sha256` in `MANIFEST.anon.json`, which
for every file `registration/SHA256SUMS` lists is the digest registered there (the export checks this). The
unreplaced originals will be published after review; the English translations' first lines pin the originals'
registered digests.

The registered code and data files (`.json`, `.py`) are read by programs (a status, a schema name, check ids), so
they are not given these stand-ins: like the repository's code and data, they keep the agents' and decision labels
and their recorded UTC offsets, and only the replacements of the system, repository, path and account names apply
(in `MANIFEST.anon.json`, `"replacement"` is `code-and-data` for them and `registration` for the documents). A
registered file that the repository also holds byte for byte (three under `eval_v4/registration/`) is therefore the
same file in both places here.

`data/v4/census/RULES.md` (the census rules and their dated amendments) has the same time-zone replacement: the
offsets in its amendment headings become "(local time)"; its `source_sha256` is the repository file's.

Some files (the registration originals, code comments, the author check's pages in `study/author_check/pack/`) are
written in the authors' working language; the registration files the paper relies on also have English translations
(`data/v4/registration/en/`). The author check's instructions page has a Chinese file name in the repository; here it is
`study/author_check/pack/instructions-zh.md` (the builder's constant says the same), and its `source_path` in
`MANIFEST.anon.json` is the repository's name.

`overleaf/ISARC.sty`, the conference's style file, is shipped as distributed, without any replacement (its comments
name the template's maintainers; `"verbatim"` in `MANIFEST.anon.json`).

## Tests

{tests_note}
{deferred_note}"""

MACROS_NOTE: Final = ("`data/derived/macros.tsv` (each paper macro's name, value and description, written by the "
                      "pipeline) is not in this bundle")
SKIP_WORDS: Final = {  # the categories of NEEDS_DATA_FILE, in the README's words: (one entry, several)
    "missing-input": ("needs", "need", " an input that is not in this bundle (raw run records, the registration "
                      "store, held-back data, a module that is not shipped: they fail the same way on the unreplaced "
                      "files)"),
    "macros.tsv": ("reads", "read", " `data/derived/macros.tsv`"),
    "generated-blocks": ("reads", "read", " a generated block of `overleaf/main.tex` by the repository's marker lines, "
                         "which the submission source here does not carry (see Layout), among them the tests that "
                         "compare the committed blocks with the code that renders them"),
    "stale-pin": ("pins", "pin", " the sha256 of a file's original bytes, and the export rewrote that file (the "
                  "list names the file)"),
    "reviewed": ("refuses", "refuse", " a file the export rewrote because its sha256 is not the one "
                 "`data/MANIFEST.json` records (each reviewed by hand)"),
    "reviewed-value": ("uses", "use", " a value that the export replaced in the test or in a helper module of the "
                       "tests, such as a time zone name (each reviewed by hand)"),
}
TESTS_NOTE_UNCHECKED: Final = (
    "Some tests read raw run records, data held back from this bundle or original-byte pins (sha256 values of the "
    f"unreplaced files); those are expected to fail here. {MACROS_NOTE}, so the tests that read it fail too."
)


def _count_of(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def tests_note(totals: Mapping[str, int] | None, skipped_by: Mapping[str, int]) -> str:
    """The README's Tests paragraph; ``skipped_by``: entries per category of ``NEEDS_DATA_FILE``, and under ``files``
    how many of them are whole test files."""
    if totals is None:
        return TESTS_NOTE_UNCHECKED
    parts = [f"{skipped_by[k]} {SKIP_WORDS[k][0 if skipped_by[k] == 1 else 1]}{SKIP_WORDS[k][2]}"
             for k in SKIP_WORDS if skipped_by.get(k)]
    n_files = skipped_by.get("files", 0)
    n_tests = sum(v for k, v in skipped_by.items() if k != "files") - n_files
    files_note = ("a file that cannot be imported here, counted once below" if n_files == 1
                  else "files that cannot be imported here, each counted once below")
    what = _count_of(n_tests, "test") + (f" and {_count_of(n_files, 'test file')} ({files_note})" if n_files else "")
    return (f"`{CONFTEST_FILE}` is generated by the export: it skips the {what} listed in "
            f"`{NEEDS_DATA_FILE}` (node id, category, reason), which cannot pass here: " + "; ".join(parts) + ". "
            f"{MACROS_NOTE}. The other skips are the tests' own (an input of the project's machines that is not "
            f"here). On this bundle, under the export's sandbox, `pytest` gives {totals['passed']} passed, "
            f"{totals['skipped']} skipped, {totals['failed']} failed and {totals['errors']} errors.")


SUMS_NOTE_NONE: Final = "The store's `SHA256SUMS` is not in this bundle."
RUNS_NOTE_NONE: Final = ("`data/MANIFEST.json` is not in this bundle, so `python -m analysis.make_all` (the pipeline "
                         "that writes the derived files and the paper's generated blocks) does not run here.")


def _codes(paths: Iterable[str]) -> str:
    return ", ".join(f"`{p}`" for p in paths)


def registration_sums_note(listed: Sequence[str], here: Mapping[str, bool], deferred: Iterable[str]) -> str:
    """The README's sentences on ``registration/SHA256SUMS``: ``listed``, the names it lists (in its order); ``here``,
    {name: rewritten} of the listed files in ``registration/``; ``deferred``, the store files held back until the
    evidence freeze.  Every listed file is in exactly one of the three groups the sentences name."""
    held = [n for n in listed if n not in here and n in set(deferred)]
    absent = [n for n in listed if n not in here and n not in held]
    rewritten = sum(here[n] for n in listed if n in here)
    n_here = sum(n in here for n in listed)
    text = (f"`registration/SHA256SUMS` is the registered file verbatim. It lists {_count_of(len(listed), 'file')}: "
            f"{n_here} {'is' if n_here == 1 else 'are'} in `registration/` here, {rewritten} of them rewritten by the "
            "replacements (their registered digest is their `source_sha256`), so `sha256sum -c` there reports "
            f"{'it' if rewritten == 1 else 'those'} as failed")
    if held:
        text += (f"; {len(held)} {'is' if len(held) == 1 else 'are'} held back until the evidence freeze (listed under "
                 f"`deferred` in `MANIFEST.anon.json` with the sha256 only): {_codes(held)}")
    if absent:
        text += (f"; and {len(absent)} other registered {'file is' if len(absent) == 1 else 'files are'} not in this "
                 f"bundle: {_codes(absent)}")
    if held or absent:
        text += "; `sha256sum -c` reports the files not here as missing"
    return text + "."


def _raw_class(path: str, withheld: set[str]) -> str:
    if path in withheld:
        return "withheld"
    if "/records/" in path:
        return "records"
    if "/physics_lock/" in path:
        return "physics_lock"
    if PurePosixPath(path).name == "ledger.jsonl":
        return "ledger"
    return "other"


def runs_note(listed: Mapping[str, str], here: Mapping[str, str], withheld: Iterable[str]) -> str:
    """The README's What-runs-here section: ``listed``, {path: sha256} of ``data/MANIFEST.json``; ``here``, {path:
    sha256} of the bundle's files; ``withheld``, the repository files listed under ``withheld``."""
    held = set(withheld)
    missing = sorted(p for p in listed if p not in here)
    differ = sorted(p for p in listed if p in here and here[p] != listed[p])
    groups: dict[str, list[str]] = {}
    for path in missing:
        groups.setdefault(_raw_class(path, held), []).append(path)

    def dirs(paths: Sequence[str], marker: str) -> str:
        return _codes(sorted({p[: p.index(marker) + len(marker)] for p in paths}))

    parts = []
    if groups.get("records"):
        parts.append(f"{_count_of(len(groups['records']), 'raw run record')} ({dirs(groups['records'], '/records/')})")
    if groups.get("physics_lock"):
        parts.append(f"{_count_of(len(groups['physics_lock']), 'raw physics-lock log')} "
                     f"({dirs(groups['physics_lock'], '/physics_lock/')})")
    if groups.get("ledger"):
        parts.append(f"{_count_of(len(groups['ledger']), 'run ledger')} ({_codes(groups['ledger'])})")
    if groups.get("withheld"):
        parts.append(f"{_count_of(len(groups['withheld']), 'held-back file')} (listed under `withheld` in "
                     f"`MANIFEST.anon.json`: {_codes(groups['withheld'])})")
    if groups.get("other"):
        parts.append(f"{_count_of(len(groups['other']), 'other file')} ({_codes(groups['other'])})")
    missing_text = (f"{len(missing)} of the {len(listed)} files listed there are not in this bundle: "
                    + "; ".join(parts) if missing else f"all {len(listed)} files listed there are in this bundle")
    differ_text = (f"{len(differ)} of the listed files that are here "
                   + ("was rewritten by the replacements, so its sha256 is" if len(differ) == 1 else
                      "were rewritten by the replacements, so their sha256 is")
                   + " not the one recorded there" if differ else "the listed files that are here have the "
                   "sha256 recorded there")
    return (
        "`pytest` runs here; Tests (below) says which tests are skipped and why.\n\n"
        "The pipeline that writes the derived tables and figures and the generated blocks of `overleaf/main.tex` from "
        "the run records, `python -m analysis.make_all`, does not run here, and this bundle does not recompute the "
        "paper's numbers from the run records. Before anything else `make_all` checks every file that "
        f"`data/MANIFEST.json` lists: {missing_text}. Also, {differ_text}. Past that check it would still stop at the "
        "first raw run record it reads.\n\n"
        "What the bundle holds to check the paper's numbers: the per-run summary rows and the summaries the pipeline "
        "wrote from those records (`data/v4/`, `data/stage31/`, `data/site/` and the other directories under `data/`, "
        "with the derived tables, notes and figures in `data/derived/`); the generated blocks of `overleaf/main.tex`, "
        "written by `make_all` in the repository from the full records, whose numbers block holds every number the "
        "text uses as a macro, rendered from the files in `data/derived/` (except the two macros Layout names, written in UTC here; "
        "`analysis/paper_numbers.py` names, for "
        "each macro, the file and key it is read from, and its `numbers_tex` renders the block from them); and the "
        "tests that run here, which check the analysis code and these summaries. The tests that compare the committed "
        "generated blocks with the code that renders them are among the skipped ones (Tests)."
    )


def readme(python: str, totals: Mapping[str, int] | None, skipped_by: Mapping[str, int], n_deferred: int,
           sums_note: str = "", runs_note: str = "") -> bytes:
    deferred_note = ""
    if n_deferred:
        deferred_note = (
            f"\n## Held back until the evidence freeze\n\n{n_deferred} files are listed under `deferred` in "
            "`MANIFEST.anon.json` with their sha256 only.\n"
        )
    text = README_TEMPLATE.format(python=python, tests_note=tests_note(totals, skipped_by), deferred_note=deferred_note,
                                  sums_note=sums_note or SUMS_NOTE_NONE, runs_note=runs_note or RUNS_NOTE_NONE)
    return text.encode("utf-8")


# ---------------------------------------------------------------------------------------------------------------------
# Bundle tests (design 1.5; review I2, I3)
#
# Both copies (the exported files, and the same files unreplaced) run under bwrap with the cold store, the lane
# directories, /data and ~/Dev hidden behind empty tmpfs mounts; only the scratch dir (and the read-only venv) is bound.
# So the only difference between the two copies is the table, and no test can reach a file outside them (the deferred
# set included).  Failures are read from pytest's junit XML, never from the terminal, and classified by one rule:
#   missing-input  the unreplaced copy fails too, with the same exception type at the same lines of the test file;
#   stale-pin      the unreplaced copy passes, and the exported failure's message or assertion / error ("E ") lines
#                  (not the --showlocals locals, not source lines) hold a 64-hex value that is the original or
#                  exported sha256 of a file the table changed;
#   replacement    anything else: the export stops (fix the table, or add a reviewed exclusion).

# BWRAP_HIDDEN: the directories hidden behind an empty tmpfs.  Exactly two paths are bound back in, the running venv
# (``sys.prefix``, read-only) and the scratch dir.  bwrap creates the parent chain of a bind's mount point inside the
# tmpfs, so when the venv or the scratch dir lies under a hidden root (the checkout and its ``.venv`` under ~/Dev or
# /mnt/fast/scenelab-isarc27, pytest's basetemp under /data) that root shows empty directories down to the bound path,
# each level holding just the next name, and nothing else.  Anything else inside a hidden root is a leak
# (``test_bundle_tests_are_sandboxed`` walks every root and allows only that chain).  What the venv holds is read-only
# but visible, so ``check_venv`` keeps repository content out of it (no ``.pth`` or install pointing at the repository
# or a hidden root, no venv that is or contains the repository).
BWRAP_HIDDEN: Final = ("/mnt/cold", "/mnt/fast/scenelab-isarc27", "/data", str(Path.home() / "Dev"))
_LOCATION: Final = re.compile(r"^(\S+?):(\d+): (.*)$", re.MULTILINE)
_E_LINE: Final = re.compile(r"^E\s+([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning)?)(?::|$)", re.MULTILINE)
_E_ANY: Final = re.compile(r"^E\s.*$", re.MULTILINE)
_HEX64: Final = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
_TOTAL: Final = re.compile(r"(\d+) (failed|errors?)\b")


@dataclass(frozen=True)
class Failure:
    node: str
    file: str
    kind: str  # failure or error
    exception: str
    locations: tuple[int, ...]  # the lines of the test file the traceback passes through
    text: str
    evidence: str = ""  # the junit message and the assertion / error ("E ") lines only, no locals or source (M9)


_SMALL: Final = 1 << 20  # the venv's .pth and direct_url.json files are read up to this size, larger ones are refused
_DIST_SUFFIXES: Final = (".dist-info", ".egg-info", ".egg-link")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _within(path: str, base: str) -> bool:
    return path == base or path.startswith(base.rstrip("/") + "/")


def _forms(path: str | Path) -> list[str]:
    """The absolute path as written (normalised) and, when different, with its symlinks resolved."""
    lexical = os.path.abspath(path)
    return list(dict.fromkeys((lexical, os.path.realpath(lexical))))


def _root_of(path: str, venv: Sequence[str], roots: Sequence[str]) -> str | None:
    """The root ``path`` lies inside, as written first and then through its symlinks; a path inside the venv itself is
    fine, unless a symlink in the venv leads out of it into a root.  Nothing is opened, and a path inside a root is
    judged by its text alone."""
    lexical = os.path.abspath(path)
    for candidate in (lexical, None):
        if candidate is None:
            candidate = os.path.realpath(lexical)
        if any(_within(candidate, v) for v in venv):
            continue
        for root in roots:
            if _within(candidate, root):
                return root
    return None


def _read_small(path: Path) -> str:
    try:
        with path.open("rb") as handle:
            data = handle.read(_SMALL + 1)
        if len(data) > _SMALL:
            raise ValueError("larger than 1 MiB")
        return data.decode("utf-8-sig")
    except (OSError, ValueError) as exc:  # UnicodeDecodeError is a ValueError
        raise ExportError(f"--bundle-tests refused: cannot read {path} ({exc}); a venv that cannot be checked is "
                          "refused") from exc


def _site_packages(prefix: Path) -> list[Path]:
    found: dict[str, Path] = {}
    for lib in ("lib", "lib64", "Lib"):
        for pattern in ("python*/site-packages", "python*/dist-packages", "site-packages"):
            for directory in sorted((prefix / lib).glob(pattern)):
                if directory.is_dir():
                    found.setdefault(os.path.realpath(directory), directory)
    return list(found.values())


def check_venv(prefix: Path | None = None, repo_root: Path | None = None, hidden: Sequence[str] | None = None) -> None:
    """Fail closed (``ExportError``) unless the venv ``prefix`` (default ``sys.prefix``), which is bound into the bwrap
    sandbox and put on its ``sys.path``, is free of repository content: ``repo_root`` (default ``REPO_ROOT``) and the
    ``hidden`` roots (default ``BWRAP_HIDDEN``) are not reachable through it.  Refused:
      - a venv that is, or contains, the repository root or a hidden root (binding it would expose them);
      - a ``*.pth`` file in its site-packages that names a path inside the repository or a hidden root (other than the
        venv itself), by a path line (also relative to site-packages, and through symlinks) or by a literal in an
        ``import`` line (a line site.py runs: it starts with "import " or "import<TAB>"; the code is not run or
        analysed; any other line, "importdir/../x" too, is a path);
      - an install of this project (``[project] name`` of the repository's pyproject.toml): ``*.dist-info`` /
        ``*.egg-info`` / ``*.egg-link`` or an ``__editable__`` file of that name, or any ``direct_url.json`` that points
        into the repository or a hidden root;
      - a venv or file that cannot be read or checked (no site-packages, no project name, an unreadable or malformed
        file).
    Only the venv's own site-packages listing and its ``.pth`` and ``direct_url.json`` files are read; the repository
    and the stores are never listed or opened."""
    prefix = Path(sys.prefix if prefix is None else prefix)
    repo_root = REPO_ROOT if repo_root is None else Path(repo_root)
    hidden = BWRAP_HIDDEN if hidden is None else tuple(hidden)
    venv = _forms(prefix)
    roots = [form for root in (repo_root, *hidden) for form in _forms(root)]
    for root in roots:
        if any(_within(root, v) for v in venv):
            raise ExportError(f"--bundle-tests refused: the venv {prefix} is or contains {root}: binding it would show "
                              "the repository or a hidden directory inside the sandbox")
    try:
        project = _norm(tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["name"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ExportError(f"--bundle-tests refused: cannot read the project name from {repo_root / 'pyproject.toml'} "
                          f"({exc!r}); the venv cannot be checked for installs of this project") from exc
    sites = _site_packages(prefix)
    if not sites:
        raise ExportError(f"--bundle-tests refused: no site-packages directory under the venv {prefix} (it cannot be "
                          "checked)")
    for site in sites:
        try:
            entries = sorted(os.listdir(site))
        except OSError as exc:
            raise ExportError(f"--bundle-tests refused: cannot list {site} ({exc}); the venv cannot be "
                              "checked") from exc
        for entry in entries:
            path = site / entry
            lower = entry.lower()
            suffix = next((x for x in _DIST_SUFFIXES if lower.endswith(x)), None)
            own = (_norm(entry[: -len(suffix)].split("-", 1)[0]) == project or _norm(entry[: -len(suffix)]) == project
                   if suffix else entry.startswith("__editable__") and project in _norm(entry))
            if own:
                raise ExportError(f"--bundle-tests refused: {path} in the venv's site-packages is an install of this "
                                  f"project ({project}); the sandbox's venv must hold third-party packages only")
            if lower.endswith(".pth"):
                _check_pth(path, site, venv, roots)
            elif suffix == ".dist-info":
                _check_direct_url(path / "direct_url.json", venv, roots)


def _check_pth(path: Path, site: Path, venv: Sequence[str], roots: Sequence[str]) -> None:
    for line in _read_small(path).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        # site.py's own test (not lstripped, not a bare prefix): such a line is run, the code is not analysed, a path
        # written out is seen; anything else, "importdir/../x" and " import x" too, is a path joined to site-packages
        if line.startswith(("import ", "import\t")):
            text = line
            for form in sorted(venv, key=len, reverse=True):
                text = text.replace(form, "")  # a path inside the venv itself is fine
            root = next((r for r in roots if r in text), None)
            target = f"{root} in an import line"
        else:  # site.py joins the line to the site-packages dir (an absolute line wins)
            target = os.path.join(site, line.rstrip())
            root = _root_of(target, venv, roots)
        if root is not None:
            raise ExportError(f"--bundle-tests refused: the venv's {path} names {target}, inside {root}: the "
                              "repository or a hidden directory would be on the sandbox's import path")


def _check_direct_url(path: Path, venv: Sequence[str], roots: Sequence[str]) -> None:
    if not path.is_file():
        return
    text = _read_small(path)
    try:
        url = json.loads(text)["url"]
        if not isinstance(url, str):
            raise TypeError("url is not a string")
    except (ValueError, KeyError, TypeError) as exc:
        raise ExportError(f"--bundle-tests refused: cannot read {path} (no url: {exc!r}); a venv that cannot be "
                          "checked is refused") from exc
    parsed = urlparse(url)
    if parsed.scheme.rsplit("+", 1)[-1] == "file":
        root = _root_of(unquote(parsed.path), venv, roots)
        if root is not None:
            raise ExportError(f"--bundle-tests refused: {path} points into {root} ({parsed.path}): an install from "
                              "the repository or a hidden directory")


def bwrap_prefix(scratch: Path, workdir: Path) -> list[str]:
    """The bwrap command prefix: the whole file system as it is, the ``BWRAP_HIDDEN`` roots emptied behind tmpfs mounts,
    and exactly two paths bound back in, the venv (read-only) and ``scratch``.  Refused (``ExportError``) without bwrap
    and, through ``check_venv``, with a venv that could carry repository content into the sandbox: this runs before any
    bundle test does (``export`` calls it before it reads anything).  bwrap shows the parent chain of the two bound
    paths as empty directories inside a hidden root, see ``BWRAP_HIDDEN``."""
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise ExportError("--bundle-tests refused: bwrap is not installed (the test copies must run sandboxed)")
    check_venv()
    cmd = [bwrap, "--dev-bind", "/", "/"]
    for hidden in BWRAP_HIDDEN:
        if Path(hidden).is_dir():
            cmd += ["--tmpfs", hidden]
    venv = str(Path(sys.prefix))
    cmd += ["--ro-bind", venv, venv, "--bind", str(scratch), str(scratch), "--chdir", str(workdir)]
    return cmd


def _start_pytest(files: Mapping[str, bytes], scratch: Path, name: str) -> subprocess.Popen[bytes]:
    copy = scratch / name
    for rel, data in files.items():
        target = copy / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (scratch / f"{name}-tmp").mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
    env.update({"GIT_CEILING_DIRECTORIES": str(scratch), "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "200",
                "TMPDIR": str(scratch / f"{name}-tmp")})
    cmd = bwrap_prefix(scratch, copy) + [
        sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--color=no", "--showlocals",
        "--continue-on-collection-errors", f"--basetemp={scratch / (name + '-basetemp')}",
        f"--junitxml={scratch / (name + '-junit.xml')}", "-o", "junit_family=xunit1",
    ]
    return subprocess.Popen(cmd, cwd=scratch, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def _node_id(case: Mapping[str, str]) -> tuple[str, str]:
    """(pytest node id, test file) of a junit xunit1 testcase."""
    file = case.get("file", "")
    classname, name = case.get("classname", ""), case.get("name", "")
    if not classname:  # a collection error: name is the module's dotted path
        file = file or name.replace(".", "/") + ".py"
        return file, file
    module = file[:-3].replace("/", ".") if file.endswith(".py") else ""
    parts = [file]
    if module and classname.startswith(module + "."):
        parts += classname[len(module) + 1 :].split(".")
    elif classname != module:
        parts += [classname]
    return "::".join(parts + [name]), file


def parse_junit(junit: Path, stdout: str, label: str) -> dict[str, Failure]:
    """Every failure and error in the junit XML; the counts must match the suite's and pytest's final totals."""
    import xml.etree.ElementTree as ET  # noqa: N817 - stdlib alias

    if not junit.is_file():
        raise ExportError(f"bundle pytest ({label}): no junit report")
    root = ET.parse(junit).getroot()
    suites = list(root.iter("testsuite"))
    want_failures = sum(int(suite.get("failures", "0")) for suite in suites)
    want_errors = sum(int(suite.get("errors", "0")) for suite in suites)
    failures: dict[str, Failure] = {}
    n_failures = n_errors = 0
    for case in root.iter("testcase"):
        for child in case:
            if child.tag not in ("failure", "error"):
                continue
            n_failures += child.tag == "failure"
            n_errors += child.tag == "error"
            node, file = _node_id(case.attrib)
            text = (child.get("message") or "") + "\n" + (child.text or "")
            evidence = "\n".join([child.get("message") or ""] + _E_ANY.findall(child.text or ""))
            locations = tuple(
                int(m.group(2)) for m in _LOCATION.finditer(child.text or "") if m.group(1).endswith(file)
            )
            final = [m.group(3) for m in _LOCATION.finditer(child.text or "") if not m.group(3).startswith("in ")]
            e_lines = _E_LINE.findall(child.text or "")
            exception = (final[-1] if final else e_lines[-1] if e_lines else child.get("message") or "?").strip()
            if node in failures:  # a failure and a teardown error of one test: keep both texts
                old = failures[node]
                failures[node] = Failure(node, file, old.kind, old.exception, old.locations, old.text + "\n" + text,
                                         old.evidence + "\n" + evidence)
            else:
                failures[node] = Failure(node, file, child.tag, exception.split(":", 1)[0][:80], locations, text,
                                         evidence)
    if (n_failures, n_errors) != (want_failures, want_errors):
        raise ExportError(f"bundle pytest ({label}): junit lists {n_failures} failures / {n_errors} errors, its "
                          f"suite says {want_failures} / {want_errors}")
    totals = {"failed": 0, "error": 0}
    tail = stdout.strip().splitlines()[-1] if stdout.strip() else ""
    for count, word in _TOTAL.findall(tail):
        totals["failed" if word == "failed" else "error"] = int(count)
    if (totals["failed"], totals["error"]) != (n_failures, n_errors):
        raise ExportError(f"bundle pytest ({label}): pytest's totals ({totals['failed']} failed, {totals['error']} "
                          f"errors) differ from the junit report ({n_failures} / {n_errors})")
    return failures


def _run(proc: subprocess.Popen[bytes], scratch: Path, name: str, log_dir: Path) -> str:
    out, _ = proc.communicate()
    stdout = out.decode("utf-8", "replace")
    if proc.returncode not in (0, 1, 5):  # 5: no tests collected
        log_dir.mkdir(parents=True, exist_ok=True)
        private = log_dir / f"bundle-tests-{name}.log"
        private.write_text(stdout, encoding="utf-8")  # private (build/ is never shipped); not printed
        raise ExportError(f"bundle pytest on the {name} copy did not run (exit {proc.returncode}); its output is in "
                          f"{private}")
    return stdout


def classify_failure(
    failure: Failure, unreplaced: Failure | None, pins: Mapping[str, str]
) -> tuple[str, str]:
    """(category, the rule that fired) for one failure of the exported copy (rule above)."""
    if unreplaced is not None:
        same = (unreplaced.exception, unreplaced.locations) == (failure.exception, failure.locations)
        if same:
            where = ",".join(map(str, failure.locations)) or "-"
            return "missing-input", f"unreplaced copy fails the same way ({failure.exception} at lines {where})"
        return "replacement", (f"unreplaced copy fails differently ({unreplaced.exception} at "
                               f"{','.join(map(str, unreplaced.locations)) or '-'} vs {failure.exception} at "
                               f"{','.join(map(str, failure.locations)) or '-'})")
    for value in _HEX64.findall(failure.evidence):  # assertion / error lines only (M9)
        if value in pins:
            return "stale-pin", f"unreplaced copy passes; failure holds the sha256 of {pins[value]}"
    return "replacement", f"unreplaced copy passes; no sha256 of a rewritten file in the failure ({failure.exception})"


def run_bundle_tests(
    exported: Mapping[str, bytes],
    unreplaced: Mapping[str, bytes],
    table: Sequence[Entry],
    scratch: Path,
    pins: Mapping[str, str],
    log_dir: Path,
) -> dict[str, dict[str, object]]:
    """Both copies under bwrap, side by side; {node id: {category, rule, exception}} of every exported failure.
    ``pins``: {sha256: description} of the original and exported bytes of every file the table changed."""
    proc_a = _start_pytest(exported, scratch, "bundle")
    proc_b = _start_pytest(unreplaced, scratch, "unreplaced")
    out_a = _run(proc_a, scratch, "bundle", log_dir)
    out_b = _run(proc_b, scratch, "unreplaced", log_dir)
    fail_a = parse_junit(scratch / "bundle-junit.xml", out_a, "bundle")
    fail_b = {apply_table(node, table)[0]: f for node, f in
              parse_junit(scratch / "unreplaced-junit.xml", out_b, "unreplaced").items()}
    result: dict[str, dict[str, object]] = {}
    changed = sorted({d.rsplit(" (", 1)[0] for desc in pins.values() for d in desc.split(" / ")})
    for node, failure in sorted(fail_a.items()):
        category, rule = classify_failure(failure, fail_b.get(node), pins)
        pinned = sorted({d.rsplit(" (", 1)[0] for v in _HEX64.findall(failure.evidence) if v in pins
                         for d in pins[v].split(" / ")})
        result[node] = {"category": category, "rule": rule, "exception": failure.exception, "node": node,
                        "lines": list(failure.locations), "pinned": pinned,
                        "changed_files_named": [p for p in changed if names_path(failure.evidence, p)],
                        "macros_tsv": "macros.tsv" in failure.text}
        if category != "missing-input":  # the exported copy's message and E lines (no locals), for the review
            result[node]["evidence"] = failure.evidence[:4000]
    return result


def _unique_name(path: str, changed: set[str]) -> bool:
    name = PurePosixPath(path).name
    return sum(PurePosixPath(p).name == name for p in changed) == 1


def names_path(text: str, path: str) -> bool:
    """``path`` occurs in ``text`` as a whole token: not inside a longer path or name (``README.md`` is not named by
    ``eval_v4/README.md``; ``x.json`` is not named by ``x.json.bak``) (review M14). A directory prefix does not count
    either (``./data/x.json``, ``/scratch/copy/data/x.json`` do not name ``data/x.json``): the text alone does not say
    which file such a path is (a test may print a copy under ``tmp_path``, or work in another directory) (A44, M15)."""
    return re.search(r"(?<![\w./-])" + re.escape(path) + r"(?![\w/-]|\.\w)", text) is not None


def _names_file(text: str, path: str) -> bool:
    """The reviewed-failure basename check (M13): ``text`` names the file by its basename or its full repo path (M15)."""
    return names_path(text, PurePosixPath(path).name) or names_path(text, path)


# pytest's regex-mismatch reports print the expected pattern beside the actual message (review M16); the forms, from
# pytest's source (``_pytest/_code/code.py``, ``raises.py``, ``recwarn.py``) and checked on pytest 9.2's junit output:
# - ``Expected regex: '...'`` (pytest >= 8: ``pytest.raises(match=)``, ``ExceptionInfo.match``), actual side
#   ``Actual message: '...'``;
# - ``Regex: '...'`` (``pytest.warns(match=)``; ``ExceptionInfo.match`` in pytest <= 7), actual side
#   ``Emitted warnings: [...]`` / ``Input: '...'``;
# - ``match='...'`` inside a ``RaisesExc(...)`` repr (pytest >= 9, ``RaisesGroup``);
# - a fully escaped ``^...$`` pattern (pytest >= 9): an ndiff after ``AssertionError: `` or ``Raised exception [group]
#   did not match: ``, its ``+`` lines the expected text, its ``-`` and common lines the actual message.
# A repr is one line (it escapes newlines). Dropping text only makes the check stricter.
_EXPECTED_LINE: Final = re.compile(r"^(?:E\s+)?\s*(?:Expected regex|Regex): ")
_STR_REPR: Final = r"(?:'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\")"
_MATCH_ARG: Final = re.compile(rf"\bmatch=(?:re\.compile\({_STR_REPR}(?:, [\w.| ]+)?\)|{_STR_REPR})")
_DIFF_HEADER: Final = re.compile(
    r"^(?:E\s+)?(?:AssertionError:(?:$| (?=$|[-+?] |  |Skipping \d+ identical))|(?:Failed: )?Raised exception"
    r"(?: group)? did not match:(?: |$))")
_DIFF_EXPECTED: Final = re.compile(r"^(?:E\s+)?\s*\+ ")


def actual_messages(evidence: str) -> str:
    """``evidence`` without the expected side of pytest's regex-mismatch reports (forms above); the rest unchanged."""
    out: list[str] = []
    in_diff = False
    for line in evidence.split("\n"):
        if _EXPECTED_LINE.match(line):
            continue
        header = _DIFF_HEADER.match(line)
        if header:
            in_diff = True  # from here on, a "+ " line is the expected side (fail-closed for any later diff)
            if line[header.end():].startswith("+ "):
                continue
        elif in_diff and _DIFF_EXPECTED.match(line):
            continue
        out.append(_MATCH_ARG.sub("match=<expected>", line))
    return "\n".join(out)


def _value_file(path: str, node: str, sources: Mapping[str, str] = {}) -> bool:  # noqa: B006 - read only
    """A file whose replaced value a test uses (``reviewed-failure`` with ``@LINE``): the test file itself, or a helper
    module of the tests that the test file imports (a ``.py`` file under ``tests/``, not a ``test_*.py`` file, such as
    a synthetic-data module; PM R430 (1a): its zone name is replaced).  ``sources`` holds the test file's text; without
    it no helper module is accepted (review of round 3c, M2: not a JSON fixture, not a module the test does not
    import)."""
    test_file = node.split("::", 1)[0]
    if path == test_file:
        return True
    pure = PurePosixPath(path)
    if not (path.startswith("tests/") and pure.suffix == ".py" and not pure.name.startswith("test_")
            and test_file in sources):
        return False
    module = path[:-3].replace("/", ".").removesuffix(".__init__")
    try:
        imported = _imports(sources[test_file], test_file)
    except ExportError:
        return False
    # a bare import of a sibling module ("from helper import Y" with the test's directory on the path) counts too
    sibling = f"{PurePosixPath(test_file).parent}/{module.rsplit('.', 1)[-1]}.py" == path
    return module in imported or (sibling and module.rsplit(".", 1)[-1] in imported)


def check_reviewed(
    failures: dict[str, dict[str, object]], reviewed: Mapping[str, ReviewedFailure], changed: set[str],
    sources: Mapping[str, str] = {},  # noqa: B006 - read only
) -> list[str]:
    """Apply the reviewed-failure lines (review M10, M13); returns the problems (a line that does not hold).
    ``sources``: the test files' texts (``_value_file``)."""
    problems: list[str] = []
    for node, entry in reviewed.items():
        got = failures.get(node)
        if got is None or got["category"] != "replacement":
            problems.append(f"{node}: no longer fails because of the replacement (stale line)")
            continue
        if entry.path not in changed:
            problems.append(f"{node}: {entry.path} is not a file the table changed")
        elif got["exception"] != entry.exception:
            problems.append(f"{node}: the exception is {got['exception']}, the line says {entry.exception}")
        elif entry.line is None and (entry.path not in got["changed_files_named"]  # type: ignore[operator]
                                     or not names_path(actual_messages(str(got.get("evidence", ""))), entry.path)):
            # a path-named line: the path must be in the actual message too, not only in an expected regex (A44 N1)
            problems.append(f"{node}: the failure does not name {entry.path}")
        elif entry.line is not None and entry.line not in got["lines"]:  # type: ignore[operator]
            problems.append(f"{node}: the failure does not pass through line {entry.line} of its test file")
        elif (entry.line is not None and _unique_name(entry.path, changed)
              and not _value_file(entry.path, node, sources)
              and not _names_file(actual_messages(str(got.get("evidence", ""))), entry.path)):
            # @LINE ties a line to a call site; a basename unique among the changed files must be named too (M13), by
            # the basename or the full path (M15), in the actual message, not in an expected regex (M16) -- unless the
            # changed file is the test file itself (A-7): then the line is in the rewritten file (a value the table
            # replaced in the test, such as a time zone name)
            problems.append(f"{node}: the failure does not name {PurePosixPath(entry.path).name}")
        else:
            failures[node] = {**got, "category": "reviewed", "reviewed_path": entry.path,
                              "reviewed_self": entry.line is not None and _value_file(entry.path, node, sources),
                              "rule": f"{got['rule']}; reviewed: {entry.path}, {entry.exception}: {entry.reason}"}
    return problems


# ---------------------------------------------------------------------------------------------------------------------
# The generated conftest (PM R428 (1)): every node the rule above accepted (missing-input, stale-pin, reviewed) is
# skipped in the bundle with its reason, so the bundle's pytest has no failure and no error; a test file that cannot be
# imported (a collection error) is reported as skipped too.  The list with the reasons is NEEDS_DATA_FILE
# (node<TAB>category<TAB>reason); the export then runs the exported copy once more, with the conftest, and stops unless
# nothing fails.

CONFTEST_TEXT: Final = '''"""Generated by the export of this bundle: skips the tests that cannot pass here, each with its reason.

The list, one test per line (node id, category, reason, tab-separated), is NEEDS_CAMERA_READY_DATA.txt next to this
file; README.md says what the categories mean.
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKIPS = {}
for _line in Path(__file__).with_name("NEEDS_CAMERA_READY_DATA.txt").read_text(encoding="utf-8").splitlines():
    _node, _category, _reason = _line.split("\\t")
    SKIPS[_node] = f"{_category}: {_reason}"


class SkippedFile(pytest.File):
    """A test file that cannot be imported here: reported as skipped, with its reason."""

    reason = ""

    def collect(self):
        raise pytest.skip.Exception(self.reason, allow_module_level=True)


def pytest_pycollect_makemodule(module_path, parent):
    reason = SKIPS.get(Path(module_path).resolve().relative_to(ROOT).as_posix())
    if reason is not None:
        skipped = SkippedFile.from_parent(parent, path=Path(module_path))
        skipped.reason = reason
        return skipped
    return None


def pytest_collection_modifyitems(config, items):
    for item in items:
        reason = SKIPS.get(item.nodeid)
        if reason is not None:
            item.add_marker(pytest.mark.skip(reason=reason))
'''


def _reads_blocks(failure: Mapping[str, object]) -> bool:
    """A missing-input failure of ``analysis.tex_blocks`` (``BlockError``): the test reads a generated block of
    ``overleaf/main.tex`` (A-7 round 4: the submission source names no generator in its marker lines and leaves out
    the blocks parked after ``\\end{document}``, so such a test fails on both copies)."""
    return failure.get("category") == "missing-input" and failure.get("exception") == "BlockError"


def skip_reason(failure: Mapping[str, object]) -> str:
    """The reason a classified node is skipped in the bundle (one line, no tab)."""
    category = failure["category"]
    if category == "missing-input":
        if failure.get("macros_tsv"):
            return "reads data/derived/macros.tsv, which is not in this bundle"
        if _reads_blocks(failure):
            return ("reads a generated block of overleaf/main.tex by the repository's marker lines, which the "
                    "submission source here does not carry (it fails the same way on the unreplaced files: BlockError)")
        return (f"needs an input that is not in this bundle (it fails the same way on the unreplaced files: "
                f"{failure['exception']})")
    named = [str(p) for p in failure.get("changed_files_named", [])]  # type: ignore[union-attr]
    target = ", ".join(named) if named else "a file the export rewrote"
    if category == "stale-pin":
        pinned = ", ".join(str(p) for p in failure.get("pinned", [])) or target  # type: ignore[union-attr]
        return f"pins the sha256 of the original bytes of {pinned}, which the export rewrote"
    if category == "reviewed":
        if failure.get("reviewed_self"):
            lines = ",".join(map(str, failure.get("lines", [])))  # type: ignore[arg-type]
            where = (f"at line {lines}" if failure["reviewed_path"] == str(failure.get("node", "")).split("::")[0]
                     else f"through line {lines} of the test file")
            return (f"the export replaced a value in {failure['reviewed_path']} that the test uses {where} "
                    f"({failure['exception']}) (reviewed)")
        target = str(failure.get("reviewed_path") or target)
        return f"refuses {target}, rewritten by the export, because its sha256 is not the original's (reviewed)"
    raise ExportError(f"no skip for a failure of category {category!r}")


def skip_list(failures: Mapping[str, Mapping[str, object]], table: Sequence[Entry]) -> bytes:
    """NEEDS_DATA_FILE: node<TAB>category<TAB>reason, sorted, through the table."""
    lines = []
    for node in sorted(failures):
        category = str(failures[node]["category"])
        if category == "missing-input" and failures[node].get("macros_tsv"):
            category = "macros.tsv"
        elif _reads_blocks(failures[node]):
            category = "generated-blocks"
        elif category == "reviewed" and failures[node].get("reviewed_self"):
            category = "reviewed-value"
        reason = " ".join(skip_reason(failures[node]).split())
        if "\t" in node or "\n" in node:
            raise ExportError(f"a node id with a tab or a line break cannot be listed: {node!r}")
        lines.append(f"{node}\t{category}\t{reason}\n")
    return apply_table("".join(lines), table)[0].encode("utf-8")


def junit_totals(junit: Path) -> dict[str, int]:
    """passed / skipped / failed / errors of a junit report (all its suites)."""
    import xml.etree.ElementTree as ET  # noqa: N817 - stdlib alias

    suites = list(ET.parse(junit).getroot().iter("testsuite"))
    total = {k: sum(int(x.get(k, "0")) for x in suites) for k in ("tests", "skipped", "failures", "errors")}
    return {"passed": total["tests"] - total["skipped"] - total["failures"] - total["errors"],
            "skipped": total["skipped"], "failed": total["failures"], "errors": total["errors"]}


def check_bundle(files: Mapping[str, bytes], scratch: Path, log_dir: Path) -> tuple[dict[str, int], list[str]]:
    """The exported copy with its conftest, once more under bwrap: (totals, nodes that still fail)."""
    proc = _start_pytest(files, scratch, "check")
    out = _run(proc, scratch, "check", log_dir)
    failing = sorted(parse_junit(scratch / "check-junit.xml", out, "check"))
    return junit_totals(scratch / "check-junit.xml"), failing


# ---------------------------------------------------------------------------------------------------------------------
# Sydney report (PM R332 (4)): per registration file, the count and a skeleton of each line (no literal text)

_CJK: Final = re.compile(r"[⺀-鿿豈-﫿＀-￯　-〿]")


def line_skeleton(line: str) -> str:
    """The line with Chinese removed, letters as ``x`` (``sydney`` as ``<SYDNEY>``), digits as ``9``."""
    out = re.sub(r"sydney", "\0", _CJK.sub("", line), flags=re.IGNORECASE)
    out = re.sub(r"[A-Za-z]", "x", out)
    out = re.sub(r"[0-9]", "9", out)
    return re.sub(r"x+", "x", out).replace("\0", "<SYDNEY>").strip()


def sydney_report(name: str, text: str) -> dict[str, object] | None:
    lines = [line for line in text.splitlines() if re.search("sydney", line, re.IGNORECASE)]
    if not lines:
        return None
    return {"file": name, "count": len(re.findall("sydney", text, re.IGNORECASE)),
            "skeletons": [line_skeleton(line) for line in lines]}


# ---------------------------------------------------------------------------------------------------------------------
# The export


@dataclass
class ExportResult:
    files: list[dict[str, object]]
    deferred: list[dict[str, object]]
    withheld: list[dict[str, object]]
    excluded: dict[str, str]
    closure_drops: dict[str, list[str]]
    hits: Counter[str]
    path_hits: Counter[str]
    scan: dict[str, int]
    sydney: list[dict[str, object]]
    bundle_tests: dict[str, dict[str, object]] | None
    zip_sha256: str
    counts: dict[str, int]
    registration_hits: Counter[str] = field(default_factory=Counter)
    prose_hits: Counter[str] = field(default_factory=Counter)


def _is_text(path: str) -> bool:
    return _is_text_name(path)


def export(
    repo: Path,
    out: Path,
    store: Path,
    allowlist: Path,
    denylist: Path,
    extra_terms: Path | None = None,
    include_deferred: bool = False,
    bundle_tests: bool = False,
    log=print,
    deferred_set: Sequence[tuple[str, str]] = DEFERRED_UNTIL_FREEZE,
) -> ExportResult:
    terms = parse_extra_terms(extra_terms.read_text(encoding="utf-8")) if extra_terms is not None else []
    table = merge_extra_terms(TABLE, terms)
    check_registration_order(REGISTRATION_TABLE)
    rules = scan_rules(denylist, terms)
    allow = parse_allowlist(allowlist.read_text(encoding="utf-8"))
    if bundle_tests:
        bwrap_prefix(Path("/"), Path("/"))  # refuse early when bwrap is missing
    commit = resolve_head(repo)
    if include_deferred:
        freeze_guard(repo, commit)  # before anything deferred is read
    tree = ls_tree(repo, commit)
    tracked = sorted(tree)
    selection = select(tracked, allow)
    check_deferred(tracked, selection, allow, deferred_set, store)  # before any read
    for path in selection.shipped + selection.deferred:
        if tree[path].mode not in ("100644", "100755"):
            raise ExportError(f"{path}: mode {tree[path].mode} is not a regular file")
    unknown = sorted(
        p for p in selection.shipped + selection.deferred
        if not _is_text(p) and PurePosixPath(p).suffix.lower() not in BINARY_SUFFIXES
    )
    if unknown:
        raise ExportError("allow-listed files of a type the export does not know: " + ", ".join(unknown))

    # the deferred set: hashed only unless the freeze tag is on HEAD
    shipped_repo = list(selection.shipped)
    deferred_entries: list[dict[str, object]] = []
    if include_deferred:
        shipped_repo = sorted(shipped_repo + selection.deferred)
    else:
        for path in selection.deferred:
            deferred_entries.append({"origin": "repo", "source_path": source_path_of(path, table),
                                     "source_sha256": hash_blob(repo, tree[path])})
    store_names = list(allow.store) + (list(allow.store_deferred) if include_deferred else [])
    if not include_deferred:
        for name in allow.store_deferred:
            source = store / name
            if not source.is_file():
                raise ExportError(f"store file {name} does not exist")
            deferred_entries.append({"origin": "store",
                                     "source_path": source_path_of(f"{STORE_SOURCE_ROOT}/{name}", table),
                                     "source_sha256": hash_file(source)})

    withheld_entries = [
        {"origin": "repo", "source_path": source_path_of(p, table), "source_sha256": hash_blob(repo, tree[p]),
         "reason": "withheld"}
        for p in selection.withheld
    ]

    contents = read_blobs(repo, [tree[p] for p in shipped_repo])
    py_sources = {p: contents[p].decode("utf-8") for p in shipped_repo if p.endswith(".py")}
    bad_keep = sorted(p for p in allow.closure_keep
                      if not p.startswith("tests/") or p not in shipped_repo or p in allow.closure_drop
                      or p not in closure(shipped_repo, tracked, py_sources))
    if bad_keep:
        raise ExportError(f"closure-keep lines that are not a shipped test the closure would drop: {bad_keep}")
    drops = closure(shipped_repo, tracked, py_sources, keep=allow.closure_keep)
    for path in sorted(allow.closure_keep):
        log(f"closure keep (reviewed): {path}")
    if set(drops) != set(allow.closure_drop):
        unreviewed = sorted(set(drops) - set(allow.closure_drop))
        stale = sorted(set(allow.closure_drop) - set(drops))
        raise ExportError(f"import closure: unreviewed drops {unreviewed}, reviewed drops that no longer drop {stale}")
    for path in drops:
        log(f"closure drop (reviewed): {path} imports {', '.join(drops[path])}")
    shipped_repo = [p for p in shipped_repo if p not in drops]

    sources: list[tuple[str, str, bytes]] = []
    originals: dict[tuple[str, str], bytes] = {}  # the bytes before a source transform (SOURCE_TRANSFORMS)
    for p in shipped_repo:
        data = contents[p]
        if p in SOURCE_TRANSFORMS:
            originals[("repo", p)] = data
            data = SOURCE_TRANSFORMS[p][1](data.decode("utf-8")).encode("utf-8")
        sources.append(("repo", p, data))
    for name in store_names:
        source = store / name
        if not source.is_file():
            raise ExportError(f"store file {name} does not exist")
        sources.append(("store", name, source.read_bytes()))
    registered = registered_sums(store, store_names)
    for origin, name, data in sources:
        if origin == "store" and name in registered and _sha256(data) != registered[name]:
            raise ExportError(f"store file {name}: its sha256 is not the one the store's SHA256SUMS registers")

    # replacement, idempotence
    out_files: dict[str, bytes] = {}
    entries: list[dict[str, object]] = []
    total_hits: Counter[str] = Counter()
    reg_total: Counter[str] = Counter()  # REGISTRATION_TABLE ids, kept apart from the table's (table_hits)
    prose_total: Counter[str] = Counter()  # the Z ids (replace_tz_prose), kept apart too (prose_hits)
    path_hits: Counter[str] = Counter()
    sydney: list[dict[str, object]] = []
    n_rewritten = n_text_same = n_binary = 0
    exported_sha: dict[tuple[str, str], tuple[str, bool]] = {}  # (origin, source name): (exported sha256, rewritten)
    for origin, src, data in sources:
        rel_in = src if origin == "repo" else f"{STORE_PREFIX}/{src}"
        rel, p_hits = apply_table(rel_in, table)
        path_hits.update(p_hits)
        if apply_table(rel, table)[0] != rel:
            raise ExportError(f"table not idempotent on a path ({rel_in})")
        if rel in out_files or rel in GENERATED or rel == NEEDS_DATA_FILE:
            raise ExportError(f"two files map to the same bundle path {rel}")
        hits: Counter[str] = Counter()
        if _is_text(src):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ExportError(f"{rel_in}: not UTF-8 text") from exc
            if origin == "store":
                report = sydney_report(src, text)
                if report is not None:
                    sydney.append(report)
                new_text, hits = replace_store_file(src, text, table)
                again = replace_store_file(src, new_text, table)[0]
                residue = {} if is_store_code_and_data(src) else registration_residue(new_text)
                if residue:  # names only, never the text
                    raise ExportError(f"{rel_in}: the registration entries leave {residue}")
            elif origin == "repo" and src in VERBATIM:
                check_verbatim(src, text, table)
                new_text, hits = text, Counter()
                again = new_text
            elif src in TZ_FILES:
                new_text, hits = replace_tz_text(src, text, table)
                again = replace_tz_text(src, new_text, table)[0]
                if tz_residue(new_text):
                    raise ExportError(f"{rel_in}: the time-zone entries leave {tz_residue(new_text)} label(s)")
            else:
                new_text, hits = apply_table(text, table)
                new_text, z_hits = replace_tz_prose(src, new_text)
                hits += z_hits
                again = replace_tz_prose(src, apply_table(new_text, table)[0])[0]
            if again != new_text:
                raise ExportError(f"{rel_in}: the table is not idempotent on this file")
            new = new_text.encode("utf-8")
            if new != data:
                n_rewritten += 1
            else:
                n_text_same += 1
        else:
            new = data
            n_binary += 1
        reg_hits = Counter({k: v for k, v in hits.items() if k in _REG_IDS})
        z_hits = Counter({k: v for k, v in hits.items() if k in _PROSE_IDS})
        hits = Counter({k: v for k, v in hits.items() if k not in _REG_IDS and k not in _PROSE_IDS})
        total_hits.update(hits)
        reg_total.update(reg_hits)
        prose_total.update(z_hits)
        out_files[rel] = new
        exported_sha[(origin, src)] = (_sha256(new), new != data)
        source_path = src if origin == "repo" else f"{STORE_SOURCE_ROOT}/{src}"
        entry: dict[str, object] = {
            "path": rel, "sha256": _sha256(new), "bytes": len(new), "origin": origin,
            "source_path": source_path_of(source_path, table),
            "source_sha256": _sha256(originals.get((origin, src), data)),
            "table_hits": dict(sorted(hits.items())),
        }
        if reg_hits:
            entry["registration_hits"] = dict(sorted(reg_hits.items()))
        if z_hits:
            entry["prose_hits"] = dict(sorted(z_hits.items()))
        if (origin, src) in originals:
            entry["transform"] = SOURCE_TRANSFORMS[src][0]
        if origin == "store" and src in registered:
            entry["registered_in"] = f"{STORE_PREFIX}/SHA256SUMS"
        if origin == "repo" and src in VERBATIM:
            entry["verbatim"] = VERBATIM[src][0]
        if origin == "store" and _is_text(src):
            entry["replacement"] = "code-and-data" if is_store_code_and_data(src) else "registration"
        if p_hits:
            entry["path_table_hits"] = dict(sorted(p_hits.items()))
        entries.append(entry)

    anon = out / "anon"
    if anon.exists():
        shutil.rmtree(anon)
    anon.mkdir(parents=True)
    for rel, data in out_files.items():
        target = anon / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    failures: dict[str, dict[str, object]] | None = None
    bundle_totals: dict[str, int] | None = None
    skipped_by: Counter[str] = Counter()
    if bundle_tests:
        unreplaced = {(src if origin == "repo" else f"{STORE_PREFIX}/{src}"): data for origin, src, data in sources}
        pins: dict[str, str] = {}
        for entry in entries:  # byte-identical copies share a hash: keep every path
            if entry["source_sha256"] != entry["sha256"]:
                for digest, kind in ((entry["source_sha256"], "original"), (entry["sha256"], "exported")):
                    desc = f"{entry['path']} ({kind})"
                    pins[str(digest)] = f"{pins[str(digest)]} / {desc}" if str(digest) in pins else desc
        with tempfile.TemporaryDirectory(prefix="anon-tests-") as tmp:
            failures = run_bundle_tests(out_files, unreplaced, table, Path(tmp), pins, out)
        changed = {str(e["path"]) for e in entries if e["source_sha256"] != e["sha256"]}
        test_texts = {name: data.decode("utf-8", "replace") for name, data in unreplaced.items()
                      if name.startswith("tests/") and name.endswith(".py")}
        problems = check_reviewed(failures, allow.reviewed_failure, changed, test_texts)
        (out / "bundle-tests.json").write_bytes(_dumps(failures))  # every node with its rule (private: build/)
        if problems:
            for problem in problems:
                log(f"reviewed-failure line does not hold: {problem}")
            raise ExportError(f"{len(problems)} reviewed-failure lines do not hold")
        broken = sorted(n for n, f in failures.items() if f["category"] == "replacement")
        by_category = dict(sorted(Counter(f["category"] for f in failures.values()).items()))
        log(f"bundle tests: {len(failures)} failing {by_category}")
        if broken:
            for node in broken:
                log(f"bundle test broken by the replacement: {node} ({failures[node]['exception']})")
            raise ExportError(f"{len(broken)} bundle tests fail because of the replacement (not a missing input or a "
                              "stale pin): fix the table or add a reviewed exclusion")
        if CONFTEST_FILE in out_files:
            raise ExportError(f"{CONFTEST_FILE} is a tracked file: the generated one cannot be added (merge them)")
        needs = skip_list(failures, table)
        conftest = CONFTEST_TEXT.encode("utf-8")
        for rel, data in ((NEEDS_DATA_FILE, needs), (CONFTEST_FILE, conftest)):
            (anon / rel).parent.mkdir(parents=True, exist_ok=True)
            (anon / rel).write_bytes(data)
            out_files[rel] = data
            entries.append({"path": rel, "sha256": _sha256(data), "bytes": len(data), "origin": "generated",
                            "source_path": None, "source_sha256": None, "table_hits": {}})
        with tempfile.TemporaryDirectory(prefix="anon-check-") as tmp:
            bundle_totals, still = check_bundle(out_files, Path(tmp), out)
        log(f"bundle tests with the generated conftest: {bundle_totals}")
        if still:
            for node in still:
                log(f"bundle test still failing with the conftest: {node}")
            raise ExportError(f"{len(still)} bundle tests still fail or error with the generated conftest")
        skipped_by = Counter(line.split("\t")[1] for line in needs.decode("utf-8").splitlines())
        skipped_by["files"] = sum("::" not in line.split("\t")[0] for line in needs.decode("utf-8").splitlines())

    python = contents.get(".python-version", b"3.12").decode("utf-8").strip()
    sums_note = ""
    if "SHA256SUMS" in store_names:
        listed_sums = [line.partition("  ")[2] for line in (store / "SHA256SUMS").read_text(encoding="utf-8")
                       .splitlines() if line.strip()]
        store_here = {name: exported_sha[("store", name)][1] for name in store_names if ("store", name) in exported_sha}
        sums_note = registration_sums_note(listed_sums, store_here,
                                           [] if include_deferred else allow.store_deferred)
    runs = ""
    if "data/MANIFEST.json" in shipped_repo:
        listed_data = {str(k): str(v["sha256"]) for k, v in
                       json.loads(contents["data/MANIFEST.json"].decode("utf-8"))["files"].items()}
        repo_here = {src: sha for (origin, src), (sha, _rw) in exported_sha.items() if origin == "repo"}
        runs = runs_note(listed_data, repo_here, selection.withheld)
    readme_bytes = readme(python, bundle_totals, skipped_by, len(deferred_entries), sums_note, runs)
    (anon / "README.md").write_bytes(readme_bytes)
    out_files["README.md"] = readme_bytes
    entries.append({"path": "README.md", "sha256": _sha256(readme_bytes), "bytes": len(readme_bytes),
                    "origin": "generated", "source_path": None, "source_sha256": None, "table_hits": {}})
    manifest = {
        "schema": SCHEMA,
        "source_tree": _git(repo, "rev-parse", f"{commit}^{{tree}}").decode().strip(),
        "table_sha256": table_sha256(table),
        "registration_table_sha256": registration_table_sha256(REGISTRATION_TABLE),
        "deferred_included": include_deferred,
        "files": sorted(entries, key=lambda e: str(e["path"])),
        "deferred": sorted(deferred_entries, key=lambda e: str(e["source_path"])),
        "withheld": sorted(withheld_entries, key=lambda e: str(e["source_path"])),
    }
    manifest_bytes = _dumps(manifest)
    (anon / "MANIFEST.anon.json").write_bytes(manifest_bytes)
    out_files["MANIFEST.anon.json"] = manifest_bytes
    sums = "".join(f"{_sha256(out_files[rel])}  {rel}\n" for rel in sorted(out_files)).encode("utf-8")
    (anon / "SHA256SUMS").write_bytes(sums)
    out_files["SHA256SUMS"] = sums

    # the three scans
    all_files = sorted(out_files)
    scan_counts: dict[str, int] = {}
    tree_hits = scan_tree(anon, all_files, rules)
    scan_counts["tree"] = len(tree_hits)
    zip_path = out / "anon.zip"
    write_zip(zip_path, anon, all_files)
    zip_bytes = zip_path.read_bytes()
    zip_hits = scan_name(zip_path.name, rules) + scan_zip(zip_path.name, zip_bytes, rules)
    scan_counts["zip"] = len(zip_hits)
    with tempfile.TemporaryDirectory(prefix="anon-unzip-") as tmp:
        unzipped = unzip_fresh(zip_path, Path(tmp))
        if unzipped != all_files:
            raise ExportError("the fresh unzip does not hold the same files as the tree")
        for rel in unzipped:
            if (Path(tmp) / rel).read_bytes() != out_files[rel]:
                raise ExportError(f"the fresh unzip differs from the tree at {rel}")
        unzip_hits = scan_tree(Path(tmp), unzipped, rules)
    scan_counts["unzip"] = len(unzip_hits)
    every = tree_hits + zip_hits + unzip_hits
    if every:
        for hit in every:
            log(hit.line())
        raise ExportError(f"scan: {len(every)} hits (tree {len(tree_hits)}, zip {len(zip_hits)}, "
                          f"unzip {len(unzip_hits)})")

    counts = {
        "files_in_bundle": len(out_files),
        "exported": len(sources),
        "repo": sum(1 for o, _, _ in sources if o == "repo"),
        "store": sum(1 for o, _, _ in sources if o == "store"),
        "rewritten": n_rewritten,
        "transformed": len(originals),
        **({f"bundle_{k}": v for k, v in bundle_totals.items()} if bundle_totals else {}),
        "store_registered": len(registered),
        "text_unchanged": n_text_same,
        "binary_copied": n_binary,
        "generated": len(out_files) - len(sources),
        "withheld": len(withheld_entries),
        "deferred": len(deferred_entries),
        "excluded_reviewed": len(selection.excluded),
        "closure_drops": len(drops),
        "tracked": len(tracked),
    }
    return ExportResult(entries, deferred_entries, withheld_entries, selection.excluded, drops, total_hits, path_hits,
                        scan_counts, sydney, failures, _sha256(zip_bytes), counts, reg_total, prose_total)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    parser.add_argument("--out", type=Path, default=OUT_DEFAULT)
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--allowlist", type=Path, default=ALLOWLIST_DEFAULT)
    parser.add_argument("--denylist", type=Path, default=DENYLIST_DEFAULT)
    parser.add_argument("--extra-terms", type=Path, default=None)
    parser.add_argument("--include-deferred", action="store_true")
    parser.add_argument("--bundle-tests", action="store_true")
    parser.add_argument("--report", type=Path, default=None, help="write the run's counts as JSON here")
    parser.add_argument("--check", type=Path, nargs="+", default=None, help="scan only")
    args = parser.parse_args(argv)
    try:
        if args.check is not None:
            terms = parse_extra_terms(args.extra_terms.read_text(encoding="utf-8")) if args.extra_terms else []
            hits = check_anon(args.check, scan_rules(args.denylist, terms))
            for hit in hits:
                print(hit.line())
            print(f"check_anon: {len(hits)} hits")
            return 1 if hits else 0
        result = export(args.repo, args.out, args.store, args.allowlist, args.denylist, args.extra_terms,
                        args.include_deferred, args.bundle_tests)
    except ExportError as exc:
        print(f"export_anon: {exc}", file=sys.stderr)
        return 1
    report = {
        "counts": result.counts,
        "table_hits": dict(sorted(result.hits.items())),
        "registration_hits": dict(sorted(result.registration_hits.items())),
        "prose_hits": dict(sorted(result.prose_hits.items())),
        "path_table_hits": dict(sorted(result.path_hits.items())),
        "scan": result.scan,
        "excluded": result.excluded,
        "closure_drops": result.closure_drops,
        "sydney": result.sydney,
        "zip_sha256": result.zip_sha256,
        "bundle_tests": result.bundle_tests,
    }
    if args.report is not None:
        args.report.write_bytes(_dumps(report))
    print(json.dumps({k: v for k, v in report.items() if k != "bundle_tests"}, indent=1, sort_keys=True))
    if result.bundle_tests is not None:
        print(f"bundle tests failing: {len(result.bundle_tests)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
