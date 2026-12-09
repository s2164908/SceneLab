"""Renderer of the WP12 supplement (A40b; skeleton WP12-skeleton-A-d2, PM R357).

The source is ``supplement/src/*.md``, one file per section of the skeleton, in English.  No number is typed by hand:
every number in a source file comes from one of these references, which the renderer resolves and refuses when it
cannot:

``\\Name{}``
    a macro of the generated ``numbers`` block of ``overleaf/main.tex``; its LaTeX value becomes plain text
    (``\\ensuremath{-}0.02`` -> ``\u22120.02``).  A bare ``\\Name`` without ``{}`` is refused.
``{{review:/json/pointer}}`` (``{{review:/pointer|.2f}}`` for a float)
    a value of ``data/derived/review_v1.json``.
``{{table:F}}``, ``{{table:V1b}}``, ``{{table:Paper setup numbers (A22)}}``
    a section (``## F.``) or a labelled block (``**V1b.``) of ``data/derived/review_v1_tables.md``, embedded
    verbatim (its heading moved two levels down); never copied by hand.
``{{doc:human_table}}``
    another generated Markdown file of ``data/derived/`` (``DOCS``), embedded verbatim.
``{{linecount:NAME}}``, ``{{linecount:NAME|/json/pointer}}``
    the number of lines of a pinned source (a list with one line per item), which must equal that value of
    ``review_v1.json`` when a pointer is given: the count is the list's, the pointer a cross-check.
``{{quote:NAME:13}}``, ``{{quote:NAME:15-29}}``, ``{{quote:NAME:/json/pointer}}``
    verbatim lines (or a JSON string) of a pinned source (``SOURCES``: path and sha256, checked before reading),
    rendered as a block quote; on its own line.
``{{quote-tex:NAME:10}}``
    a pinned line of LaTeX (Lane B's moved sentences), its macros resolved, as a block quote.
``{{generated:deviations-index}}``, ``{{generated:tables-index}}``, ``{{generated:coverage-matrix}}``
    the indexes of S8 and S9, generated from the registration files' headings and from the repo tables' titles;
    S10's WP17 files (``{{generated:wp17-registration}}``) and constraint-sheet digests
    (``{{generated:constraint-sheets}}``); S7's check of the line E1 quotes (``{{generated:errata-e1-line}}``);
    S15's coverage matrix, generated from the registered failure classes, operator mappings and WP2 checks, and
    S14.3's threshold sources (``{{generated:threshold-sources}}``) from ``safety_params.json``; S19.1's pilot parts
    (``{{generated:pilot-final-replays}}`` from table J, ``{{generated:pilot-one-shot}}`` from ``pilot.json``).
``{{extract:KEY}}``
    a value read out of a pinned source by a narrow pattern (``EXTRACTS``: source, numbered section, one group that
    must match exactly once there, optionally a repo table it must also stand in); listed in the build report.
``{{placeholder:after 12/01|text}}``
    a marked placeholder for text that has no source yet (labels ``PLACEHOLDER_LABELS``), rendered visibly as
    ``[after 12/01: text]`` (``[after the WP10 import: text]``) and listed in the build report; its text is checked for numbers like the source's.
``{{uses:12/01}}``
    on a line of its own: the section may use the names whose values come with the 12/01 import (the WP10 macros
    and ``TThreePost*`` of ``analysis/paper_numbers.py``, and the tables ``PENDING_TABLES``: the four counts of
    WP10-expert-DEVIATIONS D8 and the sampling totals).  Before the import they render as ``[12/01]`` /
    ``[12/01: table V4]`` and are listed in the build report (a WP10 macro is then defined in the numbers block as
    the placeholder ``analysis.paper_numbers.PENDING_TEX``, which counts as not there); after it they must resolve.

``hand_typed_digits`` finds the digits of a source file that are not one of the allowed patterns
(``ALLOWED_NUMBER_PATTERNS``) and ``hand_typed_number_words`` the number words ("two", "three" ...) beside a data noun
("runs", "pages", "conditions" ...) that are not one of ``STRUCTURAL_NUMBER_PHRASES``; ``build`` refuses a source with
any.  A sha prefix typed in a source must be one of
``SHA_PREFIXES`` ({prefix: file}); the build hashes each registered file and refuses a prefix its file does not start
with, and a prefix that is not registered.

Output (``build/supplement/``, git-ignored): ``SUPPLEMENT.md`` (all sections, with the A38 replacement table
applied, then scanned like the anonymous export), ``SUPPLEMENT.tex`` (one standalone file) and, through tectonic,
``SUPPLEMENT.pdf`` (scanned by ``analysis.check_paper`` and the export's PDF scan); ``BUILD-REPORT.md`` (placeholders,
references, pinned sources, scans) and ``PDF-CHECK.md``.

    uv run python -m supplement.render [--out DIR] [--store DIR] [--letters FILE] [--no-pdf]
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NamedTuple

from analysis.registration_text import (
    FAILURE_CLASS_NAMES,  # noqa: F401  (re-exported: tests/test_supplement.py reads render.FAILURE_CLASS_NAMES)
    FALSE_ALARM_CLASS,
    FailureClass,
    RegistrationTextError,
    Wp2Registration,
    class_added_checks,
    operator_mappings,
)
from analysis.registration_text import failure_classes as _failure_classes
from analysis.registration_text import md_cells as _cells
from analysis.registration_text import wp2_registration as _wp2_registration

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SRC_DIR: Final = REPO_ROOT / "supplement" / "src"
OUT_DEFAULT: Final = REPO_ROOT / "build" / "supplement"
# The store (registration files, Lane B's and Lane D's notes) and the copy of the WP10 letters handed to the user are
# parameters of ``build`` / ``context`` (``--store``, ``--letters``); these are today's locations, nothing else reads
# them.  The renderer is not in the anonymous package (S11: the package is the export at the evidence-freeze tag, which
# leaves ``supplement/`` out; the supplement is provided separately).
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
LETTERS_DEFAULT: Final = (Path.home() / "Dev/projects/SceneLab_isarc27/deliver/wp10-invitation-2026-11-08/"
                          "WP10-invitation-letters.md")
REVIEW_JSON: Final = "data/derived/review_v1.json"
PILOT_JSON: Final = "data/derived/pilot.json"
TABLES_MD: Final = "data/derived/review_v1_tables.md"
DENYLIST: Final = "paper/anonymity_denylist.txt"
REGISTRATION: Final = "v4/registration"
TITLE: Final = "Supplementary material"
PLACEHOLDER: Final = "[12/01]"
# A WP10 macro of the numbers block before the 12/01 import (analysis.paper_numbers.PENDING_TEX; a test checks)
PENDING_TEX: Final = "\\PH{12/01}"
# Labels of a marked placeholder ({{placeholder:LABEL|text}}): what the text waits for.  "after coding" went with
# WP10-expert-DEVIATIONS D8 item 2 (no coding): its text waits for the 12/01 import now.
# "after the WP10 import": registered for 12/01, run after WP10-expert-DEVIATIONS D10 since the form was closed early
# (D9; A49 fix round 1); since A50 no section uses it (S2's last one became text), but the label stays valid
PLACEHOLDER_LABELS: Final = ("after 11/25", "after 12/01", "after the WP10 import", "source missing")
DOCS: Final = {"human_table": "data/derived/human_table.md"}
# The repo tables that exist only after the 12/01 import (table Y of analysis/wp10_expert.py; V4 holds a pending note
# until then).
PENDING_TABLES: Final = frozenset({"Y", "V4"})
# S8 indexes every ``*-DEVIATIONS.md`` file of the registration directory (one exact directory, globbed, never walked),
# the WP17 one included since the evidence freeze (PM R370).
DEVIATIONS_GLOB: Final = "*-DEVIATIONS.md"
# Chinese words of the DEVIATIONS headings' entry ids, in English (S8); any other Chinese in an id is refused.
HEADING_WORDS: Final = (("附录", "appendix"), ("更正", "correction"), ("勘误", "erratum"), ("和", "and"))


class RenderError(ValueError):
    """A reference the renderer cannot resolve, a hand-typed number, or a source that does not match its pin."""


# ---------------------------------------------------------------------------------------------------------------------
# The skeleton (WP12-skeleton-A-d2 with its pointer table): one source file per section.


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    file: str | None
    subsections: tuple[str, ...] = ()
    reason: str = ""


SKELETON: Final[tuple[Section, ...]] = (
    Section("S0", "How to read this supplement", "S00-how-to-read.md"),
    Section("S1", "Text moved out of the paper", "S01-moved-text.md", tuple(f"S1.{i}" for i in range(1, 6))),
    Section("S2", "Human review (WP10)", "S02-human-review.md", ("S2.1", "S2.2")),
    Section("S3", "Table 3 in full (WP3)", "S03-table3.md", ("S3.1", "S3.2")),
    Section("S4", "Table F", "S04-table-f.md"),
    Section("S5", "WP8-v2 second prediction", "S05-wp8v2-second-prediction.md"),
    Section("S6", "WP8 scoring version", "S06-wp8-scoring-version.md"),
    Section("S7", "eval_v4 v1.3 errata", "S07-errata.md"),
    Section("S8", "Registration and deviations index", "S08-deviations-index.md"),
    Section("S9", "Repository tables", "S09-repo-tables.md"),
    Section("S10", "WP17", "S10-wp17.md"),
    Section("S11", "Reproducibility package", "S11-package.md"),
    Section("S12", "Remaining expert wording in repo tables", None,
            reason="not a section of the supplement: a repository wording batch (U140, PM R349), done in A39b "
                   "(80224a4); the skeleton has no S13"),
    Section("S14", "Setup parameters and thresholds", "S14-setup.md", ("S14.1", "S14.2", "S14.3")),
    Section("S15", "Coverage matrix", "S15-coverage.md"),
    Section("S16", "Table 2 in full", "S16-table2.md"),
    Section("S17", "Exposures", "S17-exposures.md"),
    Section("S18", "Site rules, reachability, roll-back rule, WP5 templates", "S18-site-wp6-wp7-wp5.md",
            ("S18.1", "S18.2", "S18.3", "S18.4")),
    Section("S19", "Pilot", "S19-pilot.md", ("S19.1", "S19.2", "S19.3")),
    Section("S20", "WP8-v2 and WP5 details", "S20-wp8v2-wp5.md", ("S20.1", "S20.2", "S20.3", "S20.4")),
)


# ---------------------------------------------------------------------------------------------------------------------
# Pinned sources outside the repo tables (quoted verbatim).


@dataclass(frozen=True)
class Source:
    path: str  # relative to the store root (base "store") or the repo (base "repo"), or absolute; base "letters": the
    # file name only, the path is the ``letters`` parameter
    sha256: str  # of the whole file, or of its first ``through_line`` lines (an append-only file)
    what: str
    through_line: int | None = None
    base: str = "store"
    # lines that must not be quoted yet: (first line, last line, why); a quote that touches one is refused
    withheld: tuple[tuple[int, int, str], ...] = ()


SOURCES: Final[dict[str, Source]] = {
    "moved": Source("lane-b/moved-to-supplement.md",
                    "0ead6c3b47b401d514da3afd6238d05f00b0163b1060beeeaec59065ed10ba2a",
                    "Lane B: text moved from main.tex to the supplement (sections 1-5 quoted in S1)"),
    "letters": Source("WP10-invitation-letters.md",
                      "899aef1dd8b9c8854512637144c7a8d6d33e7be1927df5e6949326f2ba82e2d1",
                      "the copy of the WP10 letters handed to the user (WP10-expert-DEVIATIONS D7 (c))",
                      base="letters"),
    "invitation": Source("v4/wp10/WP10-invitation-and-notice-D-v6.md",
                         "b18c7dc16be0b9e32701b884b30649c6388f4ef5deb653bf2959aff7d2cf8d05",
                         "Lane D: invitation v6 (letters and the form's first page)"),
    "table3_diff": Source("lane-b/review-h6/table3-full-version-for-WP12.diff",
                          "e9ca30889645b532114ea0a9c848c28327f6ce9306ddec5b0307c51ca0c5a464",
                          "Lane B: Table 3 with its full notes, for WP12"),
    "errata": Source("eval_v4/errata-v1.3-D.md",
                     "7d805ef4a15dd52b978e63849c7e6c777ae647309f9db2e2ca9b590893ff0c00",
                     "Lane D: eval_v4 v1.3 errata E1-E3"),
    # S7's E1 quotes a line of this file; the pin is the file at the evidence-freeze tag (the tests compare it with
    # the tag's blob), opened since the freeze (PM R370)
    "constraint_sources": Source("eval_v4/constraints/SOURCES.md",
                                 "e7cc5e1ce0dfe9a6dfeb497f76e5b3b3a30f9103b67f2e9f6d36d8f3a0da4306",
                                 "Lane D: the sources of the eval_v4 constraint sheets (E1 checks a line of it)",
                                 base="repo"),
    # S10: the constraint sheets' SHA256SUMS (the file at the evidence-freeze tag); of the sheets themselves only
    # names and sha256 are used
    "constraint_sums": Source("eval_v4/constraints/SHA256SUMS",
                              "0e801a8f0504a2ef53e2598244df0021764f3315f4d2f66776631b80893c832f",
                              "the eval_v4 constraint sheets' SHA256SUMS (names and digests of the frozen sheets)",
                              base="repo"),
    # S10: the WP17 registration (held back until the evidence freeze, opened since; PM R370)
    "wp17_v1": Source("v4/registration/WP17-wordings-v1/WP17-wordings-v1.md",
                      "d9949d4b55c9967a0b3dc17fb018a7a9b765c0469a05af5309ef52f4d80e3f84",
                      "the WP17 wordings' registration v1 (its heading is given in S10)"),
    "wp17_v2": Source("v4/registration/WP17-wordings-v2/WP17-wordings-v2.md",
                      "6f1599e153459bb37011684702c3bba918ac5e5817d8004c6d4528a526606078",
                      "the WP17 wordings' registration v2 (its heading and the lines S10 quotes)"),
    "wp17_deviations": Source("v4/registration/WP17-wordings-DEVIATIONS.md",
                              "b72d343ec8f9cba2f7e1377d7a40ee074abf5e608de382bf3dba73b642384d43",
                              "WP17-wordings-DEVIATIONS (append-only; pinned through line 8, its header, which "
                              "names the ledger's WP17 deviations D1 and D2)", through_line=8),
    "dev_exposure": Source("eval_v4/DEV-EXPOSURE.md",
                           "7e4120192669c5e095e7b76203fb543f68ba1e79f938fa528e2c0d7a99bdbb60",
                           "Lane D: what the eval_v4 developer saw before the v1.0 freeze (append-only; pinned "
                           "through line 8)", through_line=8),
    "wp8_v10_runs": Source("eval_v4/new/v1.0/WP8-RUNS-v1.0.SHA256SUMS",
                           "b7ef853e0738323fca612607ba911ec101bdec5741fc2ab6cdf8c3e29b76a021",
                           "Lane D: the list of the run files of the eval_v4 v1.0 re-scoring, one line per run "
                           "(WP8-sweep-DEVIATIONS N10)"),
    "wp10_registration": Source("v4/registration/WP10-expert-v1.md",
                                "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e",
                                "the WP10 registration (WP10-expert-v1; quoted in Chinese where S2.1 says so)"),
    # S2.2 quotes D8 (append-only; pinned through its last line, the end of D8; D9 and D10 were appended after it, and
    # line 493 is the same line in the file through D10)
    "wp10_deviations": Source("v4/registration/WP10-expert-DEVIATIONS.md",
                              "03a97cfbdf8fda011ab2ce3029256d478b253f5f1b422ea2b7581fa51e7f1760",
                              "WP10-expert-DEVIATIONS (append-only; pinned through line 605, the end of D8; S2.2 quotes "
                              "one line of D8's part on what the paper writes)", through_line=605),
    # S15's coverage matrix (generated; the repo copies of the JSON files are byte-identical to the registered ones,
    # data/MANIFEST.json)
    "wp1_registration": Source("v4/registration/WP1-operators-v1.md",
                               "751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5",
                               "the WP1 operators' registration (§3 failure classes, §6 classes without an operator)"),
    "wp2_checks_v1": Source("v4/registration/WP2-checks-v1.md",
                            "6663becb744d0fd836b6853d1e01cb9816502532d3d60d18c2038e6f63667360",
                            "the WP2 checks' registration v1 (§2: each check's matrix cell)"),
    "wp2_checks_v2": Source("v4/registration/WP2-checks-v2.md",
                            "f03d383a384631124e739c31323af7cf364f8fcb36c12de9d1881c5195c3f972",
                            "the WP2 checks' registration v2 (W2-PHYS's locked set only; the rest of v1 kept)"),
    "wp1_operators": Source("data/v4/wp1_batch1/wp1_operators.json",
                            "ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2",
                            "the WP1 operators (Lane H; each with its failure class)", base="repo"),
    "wp1_checks_v3": Source("data/v4/wp1_batch1/wp1_operator_checks_v3.json",
                            "960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55",
                            "operator -> verify_v3 checks (Lane C)", base="repo"),
    "wp1_checks_v2": Source("data/v4/wp1_eval_v4/wp1_operator_checks_v2.json",
                            "943208de884e7fac854400395991150405adf23a4217f54fdae11d6db843a11a",
                            "operator -> eval_v4 and WP2 checks (Lane A, Lane D)", base="repo"),
    "check_ids_v2": Source("data/v4/wp1_eval_v4/eval_v4_check_ids_v2.json",
                           "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03",
                           "the eval_v4 check ids and the WP2 checks' membership (Lane D)", base="repo"),
    # S14.3: the threshold sources (the copy WP5-safety-v3 pins; analysis.paper_setup.REGISTERED_SAFETY_PARAMS_SHA256)
    "safety_params": Source("data/safety_v1/safety_params.json",
                            "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b",
                            "the safety grades' parameters and their sources (WP5-safety-v3 §1 pins this file)",
                            base="repo"),
    # S18.4: the cause of the WP17 s5 run's scene-layer failure (PM R290 names the file; its §4 only)
    "r289_note": Source("eval_v4/r289/R289-wp17-s8-note-D.md",
                        "58ebf7043594cc6b8e76f49cbae4211dab321987d5fc66adc647ecf1cb068eec",
                        "Lane D: note on the WP17 s8 runs (R289), whose §4 explains the s5 run's W2-MINIMAL failure "
                        "(PM R290; only §4 is used)"),
    "form": Source("study/wp10/form/questions_v3.json",
                   "f62e0c42f96cbc1ac6a35b4fb9c16a0379886d304b76572fa03a45486776ee22",
                   "the WP10 form's questions v3 (form.description is the first page)", base="repo"),
    # S11: the copy of the real anonymous export on the evidence-freeze tag (run 1 of two byte-identical runs), kept
    # read-only in the store by Lane A (FREEZE-SHA256SUMS there; PM R368, R369); the registration's SHA256SUMS, which
    # the package carries verbatim
    "anon_provenance": Source("lane-a/evidence-freeze/PROVENANCE.txt",
                              "9ad098ef7864347548652ac3d9a44debe1a9d282e7c3e305db23c9f11731af7d",
                              "Lane A: where the copy of the export comes from (the tag, its tag object and commit)"),
    "anon_zip": Source("lane-a/evidence-freeze/anon.zip",
                       "ea9e321593a824a4ed228e9ff4fe341107d82669f93c4706c1bb5cf1426556d3",
                       "the anonymous package itself (hashed; its member list is read, and of its members only "
                       "data/MANIFEST.json and analysis/make_all.py)"),
    "anon_manifest": Source("lane-a/evidence-freeze/MANIFEST.anon.json",
                            "0357d471d563c77aa32669d772e172c358c633fe98dbe312753073447a7088ad",
                            "the package's MANIFEST.anon.json (per file: sha256, source_sha256, table_hits)"),
    "anon_report": Source("lane-a/evidence-freeze/export-report.json",
                          "32b46693ec8641bbb548b9d7644eaf071b4d92605d4e6f5bb77115cadef7365c",
                          "the export's --report (counts, scans, table_hits, closure drops, excluded, bundle tests)"),
    "anon_tests": Source("lane-a/evidence-freeze/bundle-tests.json",
                         "0e4c2d22d5a1c37745a1b9cd16547115d842fa3023171359f7fa3c26f274ba9b",
                         "the export's bundle tests: each failing node with its category"),
    "anon_needs": Source("lane-a/evidence-freeze/NEEDS_CAMERA_READY_DATA.txt",
                         "0a77c3a6f53e62034a4a9c3c6f625be8a9eff1f77a1a62806629eb145384e14a",
                         "the package's tests/NEEDS_CAMERA_READY_DATA.txt (one failing node id per line)"),
    "anon_readme": Source("lane-a/evidence-freeze/README.md",
                          "b9e682ec68e76b4eb43179f66d25af3b8d69f60c3b92fdc9cd2124aae1ffa97c",
                          "the package's README.md"),
    "anon_sums": Source("lane-a/evidence-freeze/SHA256SUMS",
                        "b03a9589658934400dbc15eee6e23e695968171c8034877e7f54d5ea06590725",
                        "the package's SHA256SUMS (the shipped bytes)"),
    "anon_known_limit": Source("lane-a/evidence-freeze/KNOWN-LIMIT-R369.txt",
                               "53d7b9b376932224866cb6eb3ac056f5be58a6392f15054ed5fb242680647f33",
                               "Lane A: the R369 known-limit nodes, one node id per line"),
    "registration_sums": Source("v4/registration/SHA256SUMS",
                                "e88d0158d9bd8701cdb0f6ed2740f176709e4243dc681d35bcc6043206f40b5a",
                                "the registration's SHA256SUMS (the original sha256 of each registered file; the "
                                "package's registration/SHA256SUMS is this file verbatim)"),
}


@dataclass(frozen=True)
class Pin:
    """A file whose sha256 starts with a prefix typed in the sources (prefixes of an append-only file's first bytes
    included)."""

    path: str  # as in ``Source``
    base: str = "store"
    through_bytes: int | None = None  # an append-only file: the sha256 is of its first bytes


# The sha prefixes the sources type (eight hex characters, as the paper does), each with the file it is the prefix of.
# The build hashes every file below and refuses a prefix its file does not start with; a prefix typed in a source that
# is not here is refused (A40b fix round 1, M1).
SHA_PREFIXES: Final[dict[str, Pin]] = {
    "0ead6c3b": Pin("lane-b/moved-to-supplement.md"),
    "289d4706": Pin("lane-a/wp10/from-pm/form_snapshot_v3.json"),
    "3c5a17cf": Pin("v4/registration/WP3-analysis-v1.md"),
    "44f93e11": Pin("v4/registration/WP10-expert-v1.md"),
    "58ebf704": Pin("eval_v4/r289/R289-wp17-s8-note-D.md"),
    "c91c425e": Pin("v4/lane-e-checks/WP16-paragraph-check-E-H5.md"),
    "7d805ef4": Pin("eval_v4/errata-v1.3-D.md"),
    "899aef1d": Pin("WP10-invitation-letters.md", base="letters"),
    # WP10-expert-DEVIATIONS.md is append-only: the sha256 of its first 91144 bytes (the file through D8, as
    # analysis/wp10_expert.py pins it; S2.2 quotes D8 from it) and of its first 107801 bytes (the file through D10, D9
    # the early close and D10 the counts, appended together; S2 cites it)
    "03a97cfb": Pin("v4/registration/WP10-expert-DEVIATIONS.md", through_bytes=91144),
    "b466e420": Pin("v4/registration/WP10-expert-DEVIATIONS.md", through_bytes=107801),
    # WP3-analysis-DEVIATIONS.md through D17 (D17 moves D16's lifting of Lane D's restriction to after WP10 D10; S0)
    "7429b5b7": Pin("v4/registration/WP3-analysis-DEVIATIONS.md", through_bytes=67061),
    "b18c7dc1": Pin("v4/wp10/WP10-invitation-and-notice-D-v6.md"),
    "b7ef853e": Pin("eval_v4/new/v1.0/WP8-RUNS-v1.0.SHA256SUMS"),
    "e9ca3088": Pin("lane-b/review-h6/table3-full-version-for-WP12.diff"),
    "f62e0c42": Pin("study/wp10/form/questions_v3.json", base="repo"),
}
# What a typed sha prefix looks like: eight or more hex characters with at least one letter and one digit.
SHA_LIKE: Final = re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{8,64}\b")


@dataclass(frozen=True)
class Extract:
    """A value read out of a pinned Markdown source ({{extract:KEY}}), never typed: the pattern (one group) must match
    exactly once in the source's numbered section ``## N.`` (through the next ``## `` heading)."""

    source: str  # a key of SOURCES
    section: str  # "4": the part under the heading "## 4."
    pattern: str
    what: str
    # (repo table, a block of it, a word): the value names a cell "UNIT/SEED"; exactly one row of that block must begin
    # "| UNIT | SEED |" and have the word
    in_rows: tuple[str, str, str] | None = None


EXTRACTS: Final[dict[str, Extract]] = {
    # S2.1: the review window as the recruitment letter registered it (§1 line 25; WP10-expert-DEVIATIONS D8 (a))
    "invitation-window": Extract("invitation", "1", r"(The review will be open from 23 to 30 November 2026)\.",
                                 "the review window as the recruitment letter gives it"),
    # S2.2: the form's first page, word for word the same as invitation v6 §4 (WP10-expert-DEVIATIONS D8, reason 1)
    "form-aggregate": Extract("invitation", "4", r"(Your answers will be analysed together with those of the other "
                              r"reviewers and may be reported in aggregate in a research paper)\.",
                              "the sentence of the form's first page that D8's reason 1 rests on"),
    "r289-quaternion": Extract("r289_note", "4", r"四元数分量 (\d\.\d+e-\d+)",
                               "the difference of a quaternion component of the humanoid's initial orientation "
                               "between the hazard and the control scene of the WP17 s5 run"),
    "r289-wp6-cell": Extract("r289_note", "4", r"WP6 的 (c\d\d/O\d/\d\d) 也有同样的",
                             "the WP6 rerun cell with the same difference",
                             in_rows=("U", "U\u2032.", "W2-MINIMAL")),
    "r289-ground-cells": Extract("r289_note", "4", r"另外有 (\d+) 个地面格子不同",
                                 "how many ground cells of the pair differ (inside the hazard zone)"),
    # S2.2: the day the link letter went out, as D8 records the user's date (its part on what the paper writes; A50)
    "link-letter-date": Extract("wp10_deviations", "D8", r"实际上链接信 (\d{1,2} November 2026) 发出",
                                "the day the link letter went out (the date the user gave)"),
}


# ---------------------------------------------------------------------------------------------------------------------
# Macros


_NEWCOMMAND: Final = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{")


def _braced(text: str, start: int) -> int:
    """Index just past the brace that closes the group opened right before ``start``; -1 if it never closes."""
    depth = 1
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def parse_macros(block: str) -> dict[str, str]:
    """``\\newcommand{\\Name}{value}`` lines of a generated numbers block: name -> raw LaTeX value."""
    macros: dict[str, str] = {}
    for number, line in enumerate(block.splitlines(), 1):
        if not line.startswith("\\newcommand"):
            continue
        m = _NEWCOMMAND.match(line)
        end = _braced(line, m.end()) if m else -1
        if m is None or end < 0 or (end < len(line) and line[end] != "%"):
            raise RenderError(f"numbers block line {number}: cannot read {line[:60]!r}")
        if m.group(1) in macros:
            raise RenderError(f"numbers block: \\{m.group(1)} defined twice")
        macros[m.group(1)] = line[m.end():end - 1]
    return macros


def numbers_block(root: Path) -> str:
    from analysis.tex_blocks import generated_block

    return generated_block(root, "numbers")


_TEX_TEXT: Final = (
    (re.compile(r"\\ensuremath\{([^{}]*)\}"), lambda m: m.group(1)),
    (re.compile(r"\\textsuperscript\{([^{}]*)\}"), lambda m: m.group(1)),
    (re.compile(r"\\([$%&#_])"), lambda m: m.group(1)),
    (re.compile(r"\\,"), lambda _m: "\u2009"),
    (re.compile(r"---"), lambda _m: "\u2014"),
    (re.compile(r"--"), lambda _m: "\u2013"),
    (re.compile(r"~"), lambda _m: " "),
)


def macro_text(value: str) -> str:
    """A macro's LaTeX value as plain text; a value with any other LaTeX is refused."""
    text = value
    for pattern, repl in _TEX_TEXT:
        text = pattern.sub(repl, text)
    text = re.sub(r"(?<![\w.])-(?=\d)", "\u2212", text)
    if "\\" in text or "{" in text or "}" in text:
        raise RenderError(f"macro value {value!r}: LaTeX the renderer does not convert")
    return text


# ---------------------------------------------------------------------------------------------------------------------
# Repo tables (data/derived/review_v1_tables.md)


_LABEL: Final = re.compile(r"^([A-Z][\u2032\u2033\u2034\u2057]*)\. (.+)$")
_BLOCK: Final = re.compile(r"^\*\*([A-Z][\u2032\u2033\u2034\u2057]*\d+[a-z]*)\. ")


@dataclass(frozen=True)
class TableSection:
    heading: str  # the text after "## "
    label: str  # "F", "H′", ... or "" for an unlettered section
    title: str  # the heading without its label
    body: str  # the lines after the heading, trailing blank lines dropped


def split_tables(md: str) -> list[TableSection]:
    sections: list[TableSection] = []
    current: str | None = None
    lines: list[str] = []

    def close() -> None:
        if current is not None:
            m = _LABEL.match(current)
            body = "\n".join(lines).strip("\n")
            sections.append(TableSection(current, m.group(1) if m else "", m.group(2) if m else current, body))

    for line in md.splitlines():
        if line.startswith("## "):
            close()
            current, lines = line[3:].strip(), []
        elif current is not None:
            lines.append(line)
    close()
    return sections


def _demote(text: str, levels: int = 2) -> str:
    return re.sub(r"^(#+) ", lambda m: "#" * min(len(m.group(1)) + levels, 6) + " ", text, flags=re.M)


def find_table(tables: Sequence[TableSection], name: str) -> str:
    """The section with this label or heading (verbatim, heading demoted), or the labelled block of that name."""
    hits = [s for s in tables if s.label == name or s.heading == name or s.heading.startswith(name + ":")]
    if len(hits) > 1:
        raise RenderError(f"repo table {name!r} is ambiguous ({len(hits)} sections); name it by its heading")
    if hits:
        s = hits[0]
        return f"#### {s.heading}\n\n" + _demote(s.body) + "\n"
    blocks = []
    for s in tables:
        lines = s.body.splitlines()
        for i, line in enumerate(lines):
            if line.startswith(f"**{name}. "):
                end = next((j for j in range(i + 1, len(lines)) if _BLOCK.match(lines[j])), len(lines))
                blocks.append("\n".join(lines[i:end]).strip("\n") + "\n")
    if len(blocks) > 1:
        raise RenderError(f"repo table block {name!r} is ambiguous")
    if not blocks:
        raise RenderError(f"no repo table {name!r} in {TABLES_MD}")
    return blocks[0]


def _doc_text(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip("\n")
    return _demote(text, 3) + "\n"


# ---------------------------------------------------------------------------------------------------------------------
# Rendering one section


@dataclass
class Context:
    macros: Mapping[str, str]
    pending: frozenset[str]  # macro names whose values come with the 12/01 import
    pending_tables: frozenset[str]
    review: Mapping
    tables: Sequence[TableSection]
    docs: Mapping[str, str]
    sources: Mapping[str, Source]
    store: Path
    repo: Path = REPO_ROOT
    letters: Path | None = None  # the copy of the WP10 letters (source base "letters")
    sha_pins: Mapping[str, Pin] = field(default_factory=lambda: SHA_PREFIXES)
    embedded: Mapping[str, str] = field(default_factory=dict)
    used_sources: dict[str, str] = field(default_factory=dict)  # name -> path read
    pilot: Mapping = field(default_factory=dict)  # data/derived/pilot.json (S19.1)


def import_warnings(review: Mapping) -> list[str]:
    """The build report's warning line of the 12/01 import (PM R384 2: counts that do not add up, a count before the X5
    cutoff), none before the import."""
    warnings = review.get("wp10_expert", {}).get("warnings", []) if imported(review) else []
    return [f"- WARNING, 12/01 import: {'; '.join(warnings)}"] if warnings else []


def imported(review: Mapping) -> bool:
    """The 12/01 import has happened (the same test as paper_numbers.wp10_expert_numbers)."""
    return "wp10_expert" in review


@dataclass
class Rendered:
    markdown: str
    pending: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    macros: list[str] = field(default_factory=list)
    placeholders: list[str] = field(default_factory=list)  # "label: text" of each {{placeholder:...}}
    extracted: list[str] = field(default_factory=list)  # "key: value" of each {{extract:...}}


_DIRECTIVE: Final = re.compile(r"\{\{([a-z-]+):([^{}]*)\}\}")
_USES: Final = "{{uses:12/01}}"
_MACRO: Final = re.compile(r"\\([A-Za-z]+)(\{\})?")
_BLOCK_KINDS: Final = frozenset({"quote", "quote-tex", "table", "doc", "generated"})


def _pointer(doc: object, pointer: str) -> object:
    if not pointer.startswith("/"):
        raise RenderError(f"JSON pointer {pointer!r} does not start with /")
    node = doc
    for raw in pointer[1:].split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, Mapping) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
            raise RenderError(f"no value at {pointer}")
    return node


def _review_value(ctx: Context, spec: str) -> str:
    pointer, _, fmt = spec.partition("|")
    value = _pointer(ctx.review, pointer)
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise RenderError(f"{pointer}: not a number or a string")
    if fmt:
        return format(value, fmt)
    if isinstance(value, float):
        raise RenderError(f"{pointer}: a float needs a format, e.g. {{{{review:{pointer}|.2f}}}}")
    return str(value)


def _resolve(ctx: Context, base: str, path: str) -> Path:
    """Where a source lives: under the store, under the repo, or (base "letters") at the ``letters`` parameter."""
    if base == "letters":
        if ctx.letters is None:
            raise RenderError("the path of the WP10 letters is not given (--letters)")
        return ctx.letters
    return Path(path) if Path(path).is_absolute() else (ctx.repo if base == "repo" else ctx.store) / path


def _source_bytes(ctx: Context, name: str) -> tuple[Source, bytes]:
    """A pinned source's bytes, after its sha256 is checked (refused on a mismatch); never decoded here."""
    if name not in ctx.sources:
        raise RenderError(f"unknown source {name!r}")
    src = ctx.sources[name]
    path = _resolve(ctx, src.base, src.path)
    data = path.read_bytes()
    pinned = data if src.through_line is None else b"".join(data.splitlines(keepends=True)[: src.through_line])
    if hashlib.sha256(pinned).hexdigest() != src.sha256:
        what = "the file" if src.through_line is None else f"its first {src.through_line} lines"
        raise RenderError(f"source {name!r}: sha256 of {what} is not the pinned {src.sha256[:12]}...")
    ctx.used_sources[name] = str(path)
    return src, data


def _source_lines(ctx: Context, name: str) -> tuple[Source, list[str], bytes]:
    src, data = _source_bytes(ctx, name)
    return src, [ln.decode("utf-8").rstrip("\r\n") for ln in data.splitlines(keepends=True)], data


def verify_sha_pins(ctx: Context) -> dict[str, str]:
    """Hash every registered file and require its sha256 to start with the registered prefix; {prefix: file name}."""
    verified: dict[str, str] = {}
    for prefix, pin in sorted(ctx.sha_pins.items()):
        path = _resolve(ctx, pin.base, pin.path)
        if not path.is_file():
            raise RenderError(f"sha prefix {prefix}: {pin.path} is not there")
        data = path.read_bytes()
        if pin.through_bytes is not None:
            data = data[:pin.through_bytes]
        digest = hashlib.sha256(data).hexdigest()
        if not digest.startswith(prefix):
            raise RenderError(f"sha prefix {prefix}: the sha256 of {pin.path} is {digest[:12]}..., not {prefix}...")
        verified[prefix] = path.name
    return verified


def unknown_sha_prefixes(text: str, registered: Iterable[str]) -> list[str]:
    """The sha-like tokens of a source text (outside directives and macros) that are not a registered prefix."""
    text = re.sub(rf"\{{\{{[^{{}}]*\}}\}}|\\[A-Za-z]+\{{\}}|{_alternatives(PINNED_IDENTIFIERS)}", " ", text)
    known = set(registered)
    return sorted({m.group(0) for m in SHA_LIKE.finditer(text) if m.group(0) not in known})


def _refuse_withheld(name: str, src: Source, spec: str) -> None:
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", spec)
    if not m:
        return
    first, last = int(m.group(1)), int(m.group(2) or m.group(1))
    for lo, hi, why in src.withheld:
        if first <= hi and lo <= last:
            raise RenderError(f"source {name!r}: lines {spec} include lines {lo}-{hi}, which are withheld: {why}")


def _quoted_lines(ctx: Context, name: str, spec: str) -> list[str]:
    if name in ctx.sources:  # before the file is read
        _refuse_withheld(name, ctx.sources[name], spec)
    src, lines, data = _source_lines(ctx, name)
    if spec.startswith("/"):
        value = _pointer(json.loads(data.decode("utf-8")), spec)
        if not isinstance(value, str):
            raise RenderError(f"source {name!r} {spec}: not a string")
        return value.splitlines()
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", spec)
    if not m:
        raise RenderError(f"source {name!r}: cannot read the line spec {spec!r}")
    first, last = int(m.group(1)), int(m.group(2) or m.group(1))
    if not 1 <= first <= last <= len(lines):
        raise RenderError(f"source {name!r}: lines {spec} are outside the file")
    if src.through_line is not None and last > src.through_line:
        raise RenderError(f"source {name!r}: line {last} is after the pinned prefix (through line {src.through_line})")
    return lines[first - 1:last]


def _blockquote(lines: Iterable[str]) -> str:
    out = []
    for line in lines:
        text = re.sub(r"^>\s?", "", line)
        out.append(f"> {text}" if text.strip() else ">")
    return "\n".join(out) + "\n"


def _tex_line(ctx: Context, line: str) -> str:
    def macro(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in ("ensuremath",):
            return m.group(0)
        if name not in ctx.macros:
            raise RenderError(f"quoted LaTeX: unknown macro \\{name}")
        return macro_text(ctx.macros[name])

    text = re.sub(r"\\([A-Za-z]+)(?:\{\})?", macro, line)
    return macro_text(text)


def numbered_section(lines: Sequence[str], number: str) -> list[str]:
    """The lines under the heading ``## N.`` of a Markdown file (or ``## D8（…`` of a DEVIATIONS file, A50), through
    the line before the next ``## `` heading."""
    starts = [i for i, ln in enumerate(lines) if re.match(rf"## {re.escape(number)}(?:\.(?:\s|$)|（)", ln)]
    if len(starts) != 1:
        raise RenderError(f"no single heading '## {number}.' ({len(starts)} found)")
    end = next((i for i in range(starts[0] + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return list(lines[starts[0]:end])


def extracted_value(ctx: Context, key: str) -> str:
    """{{extract:KEY}}: the one match of ``EXTRACTS[KEY]`` in its source's section (the source's sha256 checked)."""
    if key not in EXTRACTS:
        raise RenderError(f"unknown extract {key!r}")
    ex = EXTRACTS[key]
    _src, lines, _data = _source_lines(ctx, ex.source)
    found = [m.group(1) for ln in numbered_section(lines, ex.section) for m in re.finditer(ex.pattern, ln)]
    if len(found) != 1:
        raise RenderError(f"extract {key!r}: {len(found)} matches in §{ex.section} of {ex.source!r}, not one")
    value = found[0]
    if ex.in_rows is not None:
        table, block, word = ex.in_rows
        lines_t = find_table(ctx.tables, table).splitlines()
        starts = [i for i, ln in enumerate(lines_t) if re.match(rf"#+ {re.escape(block)} ", ln)]
        if len(starts) != 1:
            raise RenderError(f"extract {key!r}: table {table} has no single block {block}")
        end = next((i for i in range(starts[0] + 1, len(lines_t)) if lines_t[i].startswith("#")), len(lines_t))
        unit, _, seed = value.rpartition("/")
        rows = [ln for ln in lines_t[starts[0]:end] if ln.startswith(f"| {unit} | {seed} |") and word in ln]
        if len(rows) != 1:
            raise RenderError(f"extract {key!r}: block {block} of table {table} has {len(rows)} rows of {unit} seed "
                              f"{seed} with {word}, not one")
    return value


def _expand(kind: str, arg: str, ctx: Context, allow_pending: bool, res: Rendered) -> str:
    if kind == "review":
        return _review_value(ctx, arg)
    if kind == "extract":
        value = extracted_value(ctx, arg)
        res.extracted.append(f"{arg}: {value}")
        return value
    if kind == "placeholder":
        label, _, body = arg.partition("|")
        if label not in PLACEHOLDER_LABELS:
            raise RenderError(f"placeholder label {label!r} is not one of {PLACEHOLDER_LABELS}")
        if not body.strip():
            raise RenderError(f"placeholder {label!r} has no text")
        if hand_typed_digits(body, ctx.sha_pins):
            raise RenderError(f"placeholder {label!r}: hand-typed numbers {hand_typed_digits(body, ctx.sha_pins)[:5]}")
        if hand_typed_number_words(body):
            raise RenderError(f"placeholder {label!r}: counts in words {hand_typed_number_words(body)[:5]}")
        res.placeholders.append(f"{label}: {body}")
        return f"[{label}: {body}]"
    if kind == "table":
        arg, _, option = arg.partition("|")
        if arg in ctx.pending_tables and not imported(ctx.review):
            if not allow_pending:
                raise RenderError(f"table {arg} is available after the 12/01 import; the section has no {_USES}")
            res.pending.append(f"table {arg}")
            return f"[12/01: table {arg}]\n"
        res.tables.append(arg + (f" ({option})" if option else ""))
        text = find_table(ctx.tables, arg)
        if option:
            if not option.startswith("except:"):
                raise RenderError(f"table {arg}: unknown option {option!r}")
            for block in option.removeprefix("except:").split(","):
                part = find_table(ctx.tables, block.strip())
                if part not in text:
                    raise RenderError(f"table {arg}: block {block.strip()} is not in it")
                text = text.replace(part, "")
        return re.sub(r"\n{3,}", "\n\n", text)
    if kind == "doc":
        if arg not in ctx.docs:
            raise RenderError(f"no generated doc {arg!r}")
        res.tables.append(f"doc {arg}")
        return _doc_text(ctx.docs[arg])
    if kind == "quote":
        name, _, spec = arg.partition(":")
        return _blockquote(_quoted_lines(ctx, name, spec))
    if kind == "quote-tex":
        name, _, spec = arg.partition(":")
        return _blockquote(_tex_line(ctx, line) for line in _quoted_lines(ctx, name, spec))
    if kind == "linecount":  # {{linecount:NAME}} or {{linecount:NAME|/pointer}} (must equal that value of review_v1.json)
        name, _, pointer = arg.partition("|")
        _src, lines, _data = _source_lines(ctx, name)
        count = sum(1 for line in lines if line.strip())
        if pointer and _pointer(ctx.review, pointer) != count:
            raise RenderError(f"{{{{linecount:{arg}}}}}: the lines of {name!r} are {count}, {pointer} of "
                              f"{REVIEW_JSON} is {_pointer(ctx.review, pointer)}")
        return str(count)
    if kind == "generated":
        if arg == "deviations-index":
            return deviations_index(ctx.store)
        if arg == "wp17-registration":
            return wp17_registration(ctx)
        if arg == "constraint-sheets":
            return constraint_sheets(ctx)
        if arg == "errata-e1-line":
            return errata_e1_line(ctx)
        if arg == "tables-index":
            return tables_index(ctx.tables, ctx.embedded)
        if arg == "coverage-matrix":
            return coverage_from_sources(ctx)
        if arg == "threshold-sources":
            _src, _lines, data = _source_lines(ctx, "safety_params")
            return threshold_sources(json.loads(data.decode("utf-8")), _pointer(ctx.review, "/wp5/parameter_sources"))
        if arg == "pedestrian-batches":
            return pedestrian_batches(_pointer(ctx.review, "/paper_setup/pedestrian_built/batches"),
                                      _pointer(ctx.review, "/paper_setup/pedestrian_built/summary/not_checked"))
        if arg == "humanoid-speeds":
            return humanoid_speeds(_pointer(ctx.review, "/paper_setup/humanoid_speed/batches"),
                                   _pointer(ctx.review, "/paper_setup/humanoid_speed/summary"),
                                   _pointer(ctx.review, "/paper_setup/pedestrian_built/batches"))
        if arg == "humanoid-joint-limits":
            return humanoid_joint_limits(_pointer(ctx.review, "/paper_setup/humanoid_joint_rows"))
        if arg == "pilot-one-shot":
            return pilot_one_shot(ctx.pilot, ctx.macros)
        if arg == "pilot-final-replays":
            return pilot_final_replays(_pointer(ctx.review, "/wp16/table"))
        if arg in PACKAGE_PARTS:
            return PACKAGE_PARTS[arg](load_package(ctx))
        if arg == "form-questions":
            _src, _lines, data = _source_lines(ctx, "form")
            return form_questions(json.loads(data.decode("utf-8")))
        raise RenderError(f"no generated part {arg!r}")
    raise RenderError(f"unknown directive {{{{{kind}:{arg}}}}}")


def render_section(text: str, ctx: Context, section: str) -> Rendered:
    """One source file to Markdown (see the module docstring)."""
    res = Rendered("")
    lines = text.splitlines()
    allow_pending = _USES in [ln.strip() for ln in lines]
    if any(_USES in ln and ln.strip() != _USES for ln in lines):
        raise RenderError(f"{section}: {_USES} must stand on its own line")
    text = "\n".join(ln for ln in lines if ln.strip() != _USES) + "\n"
    text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)
    unknown = unknown_sha_prefixes(text, ctx.sha_pins)
    if unknown:
        raise RenderError(f"{section}: sha prefix {unknown[0]} is not in SHA_PREFIXES (the registry of typed prefixes)")
    found = hand_typed_digits(text, ctx.sha_pins)
    if found:
        raise RenderError(f"{section}: hand-typed numbers {found[:5]}")
    words = hand_typed_number_words(text)
    if words:
        raise RenderError(f"{section}: hand-typed counts in words {words[:5]}")

    expansions: list[str] = []

    def stash(m: re.Match[str]) -> str:
        kind, arg = m.group(1), m.group(2)
        if kind in _BLOCK_KINDS:
            start = m.string.rfind("\n", 0, m.start()) + 1
            end = m.string.find("\n", m.end())
            if m.string[start:m.start()].strip() or m.string[m.end():end if end >= 0 else None].strip():
                raise RenderError(f"{section}: {{{{{kind}:...}}}} must stand on its own line")
        expansions.append(_expand(kind, arg, ctx, allow_pending, res))
        return f"\x00{len(expansions) - 1}\x00"

    text = _DIRECTIVE.sub(stash, text)
    if "{{" in text or "}}" in text:
        raise RenderError(f"{section}: unknown directive near {text[text.find('{{'):][:40]!r}")

    def macro(m: re.Match[str]) -> str:
        name = m.group(1)
        if m.group(2) is None:
            raise RenderError(f"{section}: \\{name} without {{}}")
        res.macros.append(name)
        value = ctx.macros.get(name)
        if value is not None and value != PENDING_TEX:
            return macro_text(value)
        if name not in ctx.pending:
            raise RenderError(f"{section}: unknown macro \\{name}")
        if not imported(ctx.review):
            if not allow_pending:
                raise RenderError(f"{section}: \\{name} is available after the 12/01 import; the section has no "
                                  f"{_USES}")
            res.pending.append(f"\\{name}")
            return PLACEHOLDER
        raise RenderError(f"{section}: \\{name} has no value after the 12/01 import")

    text = _MACRO.sub(macro, text)
    # a block expansion ends in a newline, which the source line's own newline follows
    text = re.sub(r"\x00(\d+)\x00\n?",
                  lambda m: expansions[int(m.group(1))] if expansions[int(m.group(1))].endswith("\n")
                  and m.group(0).endswith("\n") else expansions[int(m.group(1))] + (
                      "\n" if m.group(0).endswith("\n") else ""), text)
    res.markdown = re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"
    return res


# ---------------------------------------------------------------------------------------------------------------------
# Hand-typed numbers
#
# A number in a source file passes only as one of the shapes below, and each shape is as narrow as the sources need: a
# fixed list of prefixes with the highest number each is cited with, the plan's two dates, the registered sha prefixes,
# the benchmark's own label ranges.  A count in the shape of an id (``X71``, ``s71``, ``D4 items 71 and 7``) or of a
# date (``9/27``) is not one of them.  An author who needs a new id extends the list, which is a reviewed change.


# Entry and registration ids (WP3-analysis-DEVIATIONS D13, form question B2, check F13, table block K11, limitation
# L13, threshold question T9, wording W10, work package WP17, operator rule X3, table Y1 ...): the prefix and the
# highest number the sources cite.  The stratum letters P and N are not here: a count such as "P71" is not an id (the
# WP8 notes N1, N9 and N10 are named below, next to the registration file that has them).
ID_FAMILIES: Final = {"B": 9, "C": 10, "D": 17, "E": 3, "F": 13, "K": 13, "L": 16, "M": 4, "O": 2, "PX": 1, "Q": 3,
                      "RQ": 3, "T": 10, "V": 5, "W": 10, "WP": 17, "X": 5, "Y": 7}
ID_SUFFIX: Final = {"V": "[a-z]?"}  # table blocks V1b, V2b
# Identifiers of single runs that a source may name (WP3's one run on which the two readings differ).
PINNED_IDENTIFIERS: Final = ("c04/O1/22", "s31-1e0501491c8707e44ed3")
# Code and data identifiers that carry a digit.
CODE_IDENTIFIERS: Final = ("drac_unsafe_m_s2", "eval_v4_source_sha256", "eval_v4_version", "eval_v4", "questions_v3",
                           "review_v1_tables", "review_v1", "verify_v3", "wp1_operator_checks_v2",
                           "wp1_operator_checks_v3", "eval_v4_check_ids_v2", "wp5_templates", "ge1.json", "wp8_frozen",
                           "eval_v4/r289/R289-wp17-s8-note-D.md", "data/safety_v1/safety_params.json",
                           "analysis/wp5.py", "v4/lane-e-checks/WP16-paragraph-check-E-H5.md",
                           "data/pilot_v1/mechanisms.json", "PhysHumanoidV3", "ScriptedCrossingV3",
                           "data/v4/pedestrian_built/built.json", "data/v4/humanoid_speed/speeds.json",
                           "source_sha256", "sha256sum")
# How far (characters) a "line N" may stand from the pinned file or the quote it numbers the lines of.
LINE_REFERENCE_REACH: Final = 300
# The WP8 notes (WP8-sweep-DEVIATIONS) are cited only in a paragraph that names a WP8-sweep registration file.
WP8_NOTES: Final = ("N1", "N9", "N10")


def _upto(limit: int) -> str:
    return "(?:" + "|".join(str(i) for i in range(limit, 0, -1)) + ")"


def _alternatives(words: Iterable[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=lambda w: (-len(w), w)))


def _pinned_file_names() -> frozenset[str]:
    return frozenset(Path(src.path).name for src in SOURCES.values())


def _ids_pattern() -> str:
    families = "|".join(f"{prefix}{_upto(limit)}{ID_SUFFIX.get(prefix, '')}" for prefix, limit in ID_FAMILIES.items())
    skeleton = _alternatives(i for s in SKELETON for i in (s.id, *s.subsections))
    return rf"\b(?:{skeleton}|{families}|R[1-3]\d\d|U1\d\d)\b"


_LIST_OF: Final = r"(?:(?:, | and |\u2013)"  # between the numbers of "items 1 and 4", "capabilities 5, 6 and 7"
_ITEMS: Final = rf"(?: items? [1-9]\b{_LIST_OF}[1-9]\b)*)?"


def _valid_iso_date(m: re.Match[str], _text: str) -> bool:
    import datetime

    try:
        datetime.date.fromisoformat(m.group(0))
    except ValueError:
        return False
    return True


def _near_a_pinned_file(m: re.Match[str], text: str) -> bool:
    """A "line N" counts only beside the pinned file (or the quote) it numbers the lines of."""
    window = text[max(0, m.start() - LINE_REFERENCE_REACH):m.end() + LINE_REFERENCE_REACH]
    return "{{quote" in window or any(name in window for name in _pinned_file_names())


def _in_a_wp8_sweep_paragraph(m: re.Match[str], text: str) -> bool:
    start = text.rfind("\n", 0, m.start()) + 1
    end = text.find("\n", m.end())
    return "WP8-sweep" in text[start:end if end >= 0 else None]


class NumberPattern(NamedTuple):
    name: str
    regex: str  # ``@SHA@`` stands for the alternation of the registered sha prefixes
    check: Callable[[re.Match[str], str], bool] | None = None  # (match, the whole source text): is this one allowed


ALLOWED_NUMBER_PATTERNS: Final = (  # applied in this order (the specific ones before the general ids)
    NumberPattern("directive", r"\{\{[^{}]*\}\}"),
    NumberPattern("macro", r"\\[A-Za-z]+\{\}"),
    NumberPattern("a run the source names", rf"(?<![\w/-])(?:{_alternatives(PINNED_IDENTIFIERS)})(?![\w/-])"),
    NumberPattern("code identifier", rf"\b(?:{_alternatives(CODE_IDENTIFIERS)})\b"),
    NumberPattern("the plan's two dates", r"(?<![\d/])(?:11/25|12/01)(?![\d/])"),
    NumberPattern("ISO date (a valid one)", r"\b20\d\d-\d\d-\d\d\b", _valid_iso_date),
    NumberPattern("sha prefix of SHA_PREFIXES", r"\b(?:@SHA@)\b"),
    NumberPattern("sha256 name", r"\b(?:sha|SHA)-?256(?:SUMS)?\b"),
    NumberPattern("ADJ-3, the control rulings W10-1 and W10-2, the template GE-1", r"\bADJ-3\b|\bW10-[12]\b|\bGE-1\b"),
    NumberPattern("the level of an interval", r"\b95%(?= interval)"),
    NumberPattern("benchmark stage", r"\bStage 3\.1\b"),
    NumberPattern("capability (one to nine)", rf"\bcapabilit(?:y|ies) [1-9]\b{_LIST_OF}[1-9]\b)*"),
    NumberPattern("task label (c1-c9, s1-s8)", r"\bc[1-9]\b|\bs[1-8]\b"),
    NumberPattern("a WP8 note", rf"\b(?:{'|'.join(WP8_NOTES)})\b", _in_a_wp8_sweep_paragraph),
    NumberPattern("section or registration reference",
                  rf"(?:§[1-9](?:\.[1-9])*\b|{_ids_pattern()}){_ITEMS}"),
    NumberPattern("a pinned file's line numbers", rf"\blines? \d{{1,3}}\b{_LIST_OF}\d{{1,3}}\b)*", _near_a_pinned_file),
    NumberPattern("the paper's tables, figures and sections", r"\b(?:Table|Figure|Section)s? [1-9](?:\.[1-9])*\b"),
    NumberPattern("version", r"\bv[1-6](?:\.[0-3])?\b"),
)
_NUMBER: Final = re.compile(r"\d+(?:[.,/]\d+)*")


def hand_typed_digits(text: str, sha_prefixes: Iterable[str] | None = None) -> list[tuple[int, str]]:
    """(line, token) of every number left after the allowed patterns are removed; a sha prefix is allowed only if it
    is one of ``sha_prefixes`` (default ``SHA_PREFIXES``)."""
    alternatives = _alternatives(SHA_PREFIXES if sha_prefixes is None else sha_prefixes) or "(?!)"
    work = text
    for pattern in ALLOWED_NUMBER_PATTERNS:
        regex = re.compile(pattern.regex.replace("@SHA@", alternatives))

        def blank(m: re.Match[str], check=pattern.check) -> str:
            if check is not None and not check(m, text):
                return m.group(0)
            return re.sub(r"[^\n]", " ", m.group(0))

        work = regex.sub(blank, work)  # same length and newlines, so positions stay those of ``text``
    return [(text.count("\n", 0, m.start()) + 1, m.group(0)) for m in _NUMBER.finditer(work)]


# A count written in words is a hand-typed count as much as one in digits ("only two conditions have runs that ...",
# "in two of them T1 passed"): it stays true only until a table is regenerated.  The check flags a number word (one to
# nineteen, the tens, "dozen", "hundred"; a compound such as "fifty-five" by its last part) beside a data noun (up to
# three words between: "one Stage 3.1 run", "four known-error-base parents", "eleven of the C-class parents"), and
# "two of them"; a phrase of STRUCTURAL_NUMBER_PHRASES is a count of the design, not of data, and passes.  The nouns
# include those of the WP10 composition (parents, disagreements, sources, layers, strata; A40b re-review N-2).
NUMBER_WORDS: Final = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                       "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
                       "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "dozen",
                       "hundred")
DATA_NOUNS: Final = ("run", "runs", "page", "pages", "condition", "conditions", "arm", "arms", "cell", "cells",
                     "reviewer", "reviewers", "mutant", "mutants", "candidate", "candidates", "parent", "parents",
                     "disagreement", "disagreements", "item", "items", "task", "tasks", "case", "cases", "source",
                     "sources", "layer", "layers", "stratum", "strata")
# How many words may stand between the number word and the data noun.
NUMBER_WORD_REACH: Final = 3
# Keep this short.  The first three are counts of the design that need no allowance today (their nouns are not data
# nouns) and stay listed as the documented structural counts: B's five sentences moved to S1, the three judges of the
# paper's Table 2, the form's four background questions; the last is the paper's own caption of Table 2.
STRUCTURAL_NUMBER_PHRASES: Final = ("three judges", "five sentences", "four questions", "one run each")


def hand_typed_number_words(text: str) -> list[tuple[int, str]]:
    """(line, phrase) of every number word beside a data noun, outside directives, macros and the structural phrases."""

    def blank(m: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    work = re.sub(r"\{\{[^{}]*\}\}|\\[A-Za-z]+\{\}", blank, text)
    for phrase in STRUCTURAL_NUMBER_PHRASES:
        work = re.sub(re.escape(phrase), blank, work, flags=re.I)
    words, many = _alternatives(NUMBER_WORDS), _alternatives(NUMBER_WORDS[1:])
    patterns = (rf"\b(?:{words})\b(?:\s+[\w.\-]+){{0,{NUMBER_WORD_REACH}}}?\s+(?:{_alternatives(DATA_NOUNS)})\b",
                rf"\b(?:{many})\s+of\s+(?:them|these|those)\b")
    hits = sorted((m.start(), m.group(0)) for pattern in patterns for m in re.finditer(pattern, work, flags=re.I))
    return [(text.count("\n", 0, start) + 1, " ".join(phrase.split())) for start, phrase in hits]


# ---------------------------------------------------------------------------------------------------------------------
# Generated indexes (S8, S9)


_CJK: Final = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")


def _heading_entry(heading: str, file: str) -> tuple[str, str]:
    head = re.split(r"[（，：(,:；;]", heading, maxsplit=1)[0]
    for zh, en in HEADING_WORDS:
        head = head.replace(zh, f" {en} ")
    head = re.sub(r"\s+", " ", head).strip()
    if not head or _CJK.search(head):
        raise RenderError(f"{file}: heading id {head!r} has words HEADING_WORDS does not translate")
    date = re.search(r"\d{4}-\d{2}-\d{2}", heading)
    return head, date.group(0) if date else "no date in the heading"


def _natural(name: str) -> list[int | str]:
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


def deviation_files(store: Path) -> list[str]:
    """The DEVIATIONS files of the registration directory (a glob of that one directory), in the order of the work
    packages (WP2 before WP10)."""
    return sorted((p.name for p in (store / REGISTRATION).glob(DEVIATIONS_GLOB) if p.is_file()), key=_natural)


def deviation_entries(data: bytes, name: str) -> list[tuple[str, str]]:
    """(id, date) of each entry of a DEVIATIONS file: its ``## `` headings."""
    return [_heading_entry(m.group(1).strip(), name)
            for m in re.finditer(r"^## (.+)$", data.decode("utf-8"), flags=re.M)]


def deviations_index(store: Path, deviations: Sequence[str] | None = None) -> str:
    """S8: the registration files of ``SHA256SUMS`` and, per DEVIATIONS file (every one of the registration
    directory, ``deviation_files``), its sha256 and every entry's id and date, read from the ``## `` headings."""
    deviations = deviation_files(store) if deviations is None else deviations
    if not deviations:
        raise RenderError("no DEVIATIONS file in the registration directory")
    reg = store / REGISTRATION
    out = ["Registration files (`SHA256SUMS` of the registration store, verbatim names and digests):", "",
           "| File | sha256 |", "|---|---|"]
    for line in (reg / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        sha, name = line.split(maxsplit=1)
        out.append(f"| `{name.lstrip('*')}` | `{sha}` |")
    out += ["", "DEVIATIONS files (append-only, so not in `SHA256SUMS`; the digest is of the file as read for this "
                "build, and each entry is one heading of the file):", ""]
    for name in deviations:
        data = (reg / name).read_bytes()
        rows = deviation_entries(data, name)
        count = f"{len(rows)} entr{'y' if len(rows) == 1 else 'ies'}"
        out += [f"`{name}` (sha256 `{hashlib.sha256(data).hexdigest()}`, {count})", "",
                "| Entry | Date in the heading |", "|---|---|"]
        out += [f"| {entry} | {date} |" for entry, date in rows]
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# ---------------------------------------------------------------------------------------------------------------------
# S10 (WP17) and S7's E1, opened since the evidence freeze (PM R370)
#
# The WP17 registration files are the ``WP17-wordings`` lines of the registration's ``SHA256SUMS`` (pinned); the two
# wording files' headings come from their pinned copies, whose sha256 must be the registered one.  Of the constraint
# sheets ``eval_v4/constraints/i27-*`` only names and sha256 are used: the list is the sheets' ``SHA256SUMS`` (pinned),
# each listed sheet is hashed (its bytes are never decoded) and must match, and the ``i27-*`` files of that one
# directory (globbed, never walked) must be exactly the listed ones.

WP17_PREFIX: Final = "WP17-wordings"
WP17_DEVIATIONS: Final = "WP17-wordings-DEVIATIONS.md"
# The registered WP17 files whose heading S10 gives, each with its pinned copy (a key of SOURCES).
WP17_HEADINGS: Final = {"WP17-wordings-v1/WP17-wordings-v1.md": "wp17_v1",
                        "WP17-wordings-v2/WP17-wordings-v2.md": "wp17_v2"}
SHEET_PREFIX: Final = "i27-"


def _first_heading(ctx: Context, name: str) -> str:
    _src, lines, _data = _source_lines(ctx, name)
    if not lines or not lines[0].startswith("# "):
        raise RenderError(f"source {name!r}: its first line is not a heading")
    return lines[0][2:].strip()


def wp17_registration(ctx: Context) -> str:
    """S10: the WP17 files of the registration's ``SHA256SUMS`` (in its order, as S8 lists them) with their digests and
    the wording files' headings, and the WP17 DEVIATIONS file (digest as read, entry ids; S8 gives the dates)."""
    _src, lines, _data = _source_lines(ctx, "registration_sums")
    sums = _sums("\n".join(ln for ln in lines if ln.strip()), "the registration's SHA256SUMS")
    wp17 = [(n, sha) for n, sha in sums.items() if n.startswith(WP17_PREFIX)]  # in SHA256SUMS's order, as in S8
    missing = sorted(set(WP17_HEADINGS) - {n for n, _sha in wp17})
    if missing:
        raise RenderError(f"the registration's SHA256SUMS has no line for {missing}")
    for name, key in WP17_HEADINGS.items():
        if ctx.sources[key].sha256 != sums[name]:
            raise RenderError(f"the pinned copy {key!r} is not the registered {name}")
    out = ["| File | sha256 | Heading of the file (verbatim) |", "|---|---|---|"]
    for name, sha in wp17:
        heading = _first_heading(ctx, WP17_HEADINGS[name]) if name in WP17_HEADINGS else "\u2014"
        if "|" in heading:
            raise RenderError(f"the heading of {name} has a table bar")
        out.append(f"| `{name}` | `{sha}` | {heading} |")
    path = ctx.store / REGISTRATION / WP17_DEVIATIONS
    if not path.is_file():
        raise RenderError(f"{WP17_DEVIATIONS} is not in the registration directory")
    data = path.read_bytes()
    entries = [entry for entry, _date in deviation_entries(data, WP17_DEVIATIONS)]
    if not entries:
        raise RenderError(f"{WP17_DEVIATIONS} has no entry")
    digest = hashlib.sha256(data).hexdigest()
    out += ["", f"`{WP17_DEVIATIONS}` (append-only, so not in `SHA256SUMS`; sha256 `{digest}` "
                f"of the file as read for this build) has {len(entries)} entr{'y' if len(entries) == 1 else 'ies'} of "
                f"its own, {_join(entries)}; S8 lists them with their dates."]
    return "\n".join(out) + "\n"


def constraint_sheets(ctx: Context) -> str:
    """S10: the names and sha256 of the ``i27-*`` constraint sheets, from their pinned ``SHA256SUMS``, each sheet's
    bytes hashed again (never decoded)."""
    src, lines, data = _source_lines(ctx, "constraint_sums")
    sums = _sums("\n".join(ln for ln in lines if ln.strip()), "the constraint sheets' SHA256SUMS")
    sheets = sorted(((n, sha) for n, sha in sums.items() if n.startswith(SHEET_PREFIX)), key=lambda x: _natural(x[0]))
    if not sheets:
        raise RenderError(f"the constraint sheets' SHA256SUMS lists no {SHEET_PREFIX}* sheet")
    directory = _resolve(ctx, src.base, src.path).parent
    on_disk = sorted((p.name for p in directory.glob(f"{SHEET_PREFIX}*") if p.is_file()), key=_natural)
    if on_disk != [n for n, _sha in sheets]:
        raise RenderError(f"the {SHEET_PREFIX}* files of {directory.name}/ are not the ones its SHA256SUMS lists")
    for name, sha in sheets:
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != sha:
            raise RenderError(f"the sha256 of {name} is not the one its SHA256SUMS lists")
    out = [f"`{src.path}` (sha256 `{hashlib.sha256(data).hexdigest()}`) lists {len(sums)} sheets; its {len(sheets)} "
           f"`{SHEET_PREFIX}*` lines, each sheet hashed again for this build:", "", "| Sheet | sha256 |", "|---|---|"]
    out += [f"| `{name}` | `{sha}` |" for name, sha in sheets]
    return "\n".join(out) + "\n"


_E1_WHERE: Final = re.compile(r"^- \*\*Where:\*\* `(?P<file>[^`]+)`, line (?P<line>\d+) ")
_E1_TEXT: Final = re.compile(r'^- \*\*Text now:\*\* "(?P<text>[^"]+)"$')


def errata_e1_line(ctx: Context) -> str:
    """S7: E1 names a line of ``SOURCES.md`` and the text it has; the text must stand in that line of the pinned file
    (the file at the evidence-freeze tag)."""
    _src, lines, _data = _source_lines(ctx, "errata")
    starts = [i for i, ln in enumerate(lines) if ln.startswith("## E1 ")]
    if len(starts) != 1:
        raise RenderError(f"the errata have {len(starts)} headings of E1, not one")
    end = next((i for i in range(starts[0] + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    where = [m for ln in lines[starts[0]:end] if (m := _E1_WHERE.match(ln))]
    said = [m for ln in lines[starts[0]:end] if (m := _E1_TEXT.match(ln))]
    if len(where) != 1 or len(said) != 1:
        raise RenderError("E1 of the errata has no single place and text")
    target = ctx.sources["constraint_sources"]
    if where[0].group("file") != target.path:
        raise RenderError(f"E1 names {where[0].group('file')}, not the pinned {target.path}")
    number = int(where[0].group("line"))
    _tsrc, target_lines, target_data = _source_lines(ctx, "constraint_sources")
    if not 1 <= number <= len(target_lines) or said[0].group("text") not in target_lines[number - 1]:
        raise RenderError(f"the text E1 quotes is not in line {number} of {target.path}")
    digest = hashlib.sha256(target_data).hexdigest()
    return (f"The text E1 quotes stands verbatim in line {number} of `{target.path}` (sha256 `{digest}`, the file at "
            "the evidence-freeze tag); the build checks it.\n")


def form_questions(form: Mapping) -> str:
    """S2.1: the form's pages and questions as the reviewers saw them, from ``questions_v3.json`` (the scene page is
    the template of every scene page; ``{k}``, ``{M}`` and ``{kk}`` are filled per page by the form builder)."""
    out = [f"Form title: \"{form['form']['title']}\". Confirmation after submitting: "
           f"\"{form['form']['confirmation']}\"", ""]
    for page in form["pages"]:
        out += [f"**{page.get('title') or page.get('heading')}** ({page['kind']} page)", ""]
        if page.get("intro"):
            out += [page["intro"], ""]
        for para in page.get("paragraphs") or ():
            out += [f"> {para}", ">"]
        if page.get("paragraphs"):
            out = out[:-1] + [""]
        for image in page.get("images") or ():
            out.append(f"- image `{image['file']}`: {image['caption']}")
        if page.get("clip"):
            out += [f"- clip `{page['clip']['file']}`: {page['clip']['label']}"]
        if page.get("task_prefix"):
            out.append(f"- the task line, prefixed \"{page['task_prefix'].strip()}\"")
        for q in page.get("questions") or ():
            opts = " / ".join(q["options"]) if q.get("options") else "free text"
            req = "required" if q.get("required") else "optional"
            out.append(f"- **{q['id']}** {q['title']} ({opts}; {req})" + (f" Help line: {q['help']}" if q.get("help")
                                                                        else ""))
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# ---------------------------------------------------------------------------------------------------------------------
# Generated coverage matrix (S15): failure classes x checks, from the registered files only.
#
# The classes and their definitions are WP1-operators-v1 §3 (Lane C's F1-F13 and the X class, in Chinese); the
# English names below are this supplement's translation, and each is used only if the registered Chinese name is the
# one beside it.  The checks of a class come from two registered places, each marked in the cell:
#   (o)  the operator mappings, per operator of the class: wp1_operator_checks_v3.json (verify_v3, Lane C) and
#        wp1_operator_checks_v2.json (eval_v4 and the WP2 checks of the augmented verifier, Lane A and Lane D);
#   (m)  the WP2 check's matrix cell in the check table of WP2-checks-v1 §2, which WP2-checks-v2 keeps for every
#        check (it changes only W2-PHYS's locked set); a WP2 check's eval_v4 ids are its wp2_membership in
#        eval_v4_check_ids_v2.json.
# "—" means the registered files assign no check; "see note a / b" means no registered file maps the cell (note a: a
# class without any operator; note b: the false-alarm class, measured on the equivalent operators).


# The class names (FAILURE_CLASS_NAMES, the translation used only for the registered Chinese beside it) and
# FALSE_ALARM_CLASS (the class measured on the equivalent operators, WP1-operators-v1 §5) are
# analysis.registration_text's, shared with the taxonomy export.
# The F3 cell (WP2-checks-v1 §2, W2-VIS not built by PM R105; WP10-expert-v1 §7.1, which gives the cell Q1; since
# WP10-expert-DEVIATIONS D8 item 2 the review gives the cell no data).  The label the W2-VIS paragraph registers for the matrix cell is
# read from that paragraph (``Wp2Registration.human_review_label``); this is its English translation, used only if the
# Chinese label beside it is the registered one.
HUMAN_REVIEW_LABELS: Final = {"明确不覆盖（由专家判断）": "explicitly not covered by a check (WP2-checks-v1 §2)"}
HUMAN_REVIEW_CELL: Final = ("the human review gives this cell no data: Q1 is not reported, as nothing of the review's "
                            "response is (WP10-expert-DEVIATIONS D8 item 2)")
NO_NEW_CHECK: Final = "— (no new check; WP1 mutants only)"
# A class the registration leaves to the WP1 mutants although no WP1 operator has it: nothing covers it (note a).
NO_NEW_CHECK_NO_OPERATOR: Final = ("— (no new check; left to WP1 mutants, but no WP1 operator has this class: "
                                   "see note a)")
# ... or although every WP1 operator of the class is not applicable (†): no mutant of the class ever ran (note c).
NO_NEW_CHECK_ALL_NOT_APPLICABLE: Final = ("— (no new check; left to WP1 mutants, but every WP1 operator of this class "
                                          "is not applicable †: see note c)")
# A check row of WP2-checks-v1 §2 may mark its matrix cell for one kind of robot ("这一格对人形标「明确不覆盖」"); the
# qualifier is read from the row and goes with the cell.  The English below is this supplement's translation, used
# only for the Chinese beside it.  analysis.registration_text.QUALIFIED_CHECKS: the rows that must carry one (W2-REACH:
# humanoids not covered).
CELL_QUALIFIER_SUBJECTS: Final = {"人形": "humanoids"}
CELL_QUALIFIER_LABELS: Final = {"明确不覆盖": "explicitly not covered"}


# eval_v4 ids that fit a failure class by their definition (the code or sentence the id file gives them) although no
# registered file maps them to it: a judgement, kept apart from the mappings.  The build refuses a pair whose id is not
# in the id file or is mapped to the class after all, so the note cannot go stale unnoticed.
FITS_BY_DEFINITION: Final = {"F4": ("S3", "E1"), "F11": ("E5", "E6"), "F12": ("FAITH.class",)}
DAGGER: Final = "†"  # an entry that rests only on operators that were not applicable (cannot be generated)


def human_review_cell(label_zh: str) -> str:
    """The F3 cell: the registered label ("explicitly not covered by a check"), then the review that answers it."""
    if label_zh not in HUMAN_REVIEW_LABELS:
        raise RenderError(f"WP2-checks-v1 §2: the matrix label {label_zh!r} is not the one the translation is of: "
                          f"{sorted(HUMAN_REVIEW_LABELS)}")
    return f"{HUMAN_REVIEW_LABELS[label_zh]}, registered as {label_zh}; {HUMAN_REVIEW_CELL}"


def failure_classes(md: str) -> list[FailureClass]:
    """F1-F13 and X of WP1-operators-v1 §3 (``analysis.registration_text.failure_classes``), a mismatch refused."""
    try:
        return _failure_classes(md)
    except RegistrationTextError as exc:
        raise RenderError(str(exc)) from exc


def wp2_registration(md: str) -> Wp2Registration:
    """The check table of WP2-checks-v1 §2 (``analysis.registration_text.wp2_registration``), a mismatch refused."""
    try:
        return _wp2_registration(md)
    except RegistrationTextError as exc:
        raise RenderError(str(exc)) from exc


def _ordered(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _tagged(names: Sequence[str], from_o: set[str], from_m: set[str], live_o: set[str] | None = None,
            qualifiers: Mapping[str, str] | None = None) -> str:
    """The names with their tags: o (an operator mapping; o† if every operator behind it is not applicable, so
    ``live_o``, the names an applicable operator maps, lacks it) and m (the WP2 check's matrix cell; with the
    registered qualifier of that cell, ``qualifiers``, after a semicolon)."""
    live = from_o if live_o is None else live_o
    qualifiers = qualifiers or {}

    def tag(n: str) -> str:
        parts = [("o" if n in live else "o" + DAGGER) if n in from_o else "", "m" if n in from_m else ""]
        text = ", ".join(t for t in parts if t)
        return "(" + text + (f"; {qualifiers[n]}" if n in from_m and n in qualifiers else "") + ")"

    return ", ".join(f"`{n}` {tag(n)}" for n in names)


def _arm_of(cid: str, arms: Sequence[str]) -> tuple[str, str | None]:
    """("S4", "control") for "S4@control"; ("S4", None) for "S4", which matches a failure in either arm."""
    bare, _, arm = cid.partition("@")
    if arm and arm not in arms:
        raise RenderError(f"eval_v4 id {cid}: the arm {arm!r} is not one of {list(arms)} (arm_qualifier)")
    return bare, arm or None


def coverage_matrix(classes: Sequence[FailureClass], wp2: Wp2Registration, operators: Mapping, checks_v3: Mapping,
                    checks_v2: Mapping, check_ids: Mapping, not_applicable: Iterable[str] = (),
                    fits: Mapping[str, Sequence[str]] = FITS_BY_DEFINITION) -> str:
    """S15: rows the failure classes, columns verify_v3 / WP2 checks (augmented) / eval_v4 / human review; then the
    notes, the ids that fit a class by definition, the eval_v4 ids (per arm) no registered file maps to a class and the
    operators per class.  An entry that rests only on not-applicable operators carries a dagger."""
    ids = {cid for layer in check_ids["layers"].values() for cid in layer}
    definitions = {cid: text for layer in check_ids["layers"].values() for cid, text in layer.items()}
    if not isinstance(check_ids.get("arm_qualifier"), str):
        raise RenderError("eval_v4_check_ids_v2.json: no arm_qualifier")
    arms = _ordered(re.findall(r"@(\w+)", check_ids["arm_qualifier"]))
    if len(arms) < 2:
        raise RenderError(f"eval_v4_check_ids_v2.json: arm_qualifier names the arms {arms}")
    class_ids = [c.id for c in classes]
    try:  # the mappings fit together (analysis.registration_text, shared with the taxonomy export)
        maps = operator_mappings(operators, checks_v3, checks_v2, check_ids, class_ids, wp2)
    except RegistrationTextError as exc:
        raise RenderError(str(exc)) from exc
    membership, ops, v2, v3 = maps.membership, maps.operators, maps.v2, maps.v3
    operator_checks = {oid: maps.added_checks(oid) for oid in ops}
    na = set(not_applicable)
    qual: dict[str, str] = {}  # check -> the registered qualifier of its matrix cell, in English
    for check, (who, mark_zh) in wp2.qualifiers.items():
        if who not in CELL_QUALIFIER_SUBJECTS or mark_zh not in CELL_QUALIFIER_LABELS:
            raise RenderError(f"WP2-checks-v1 §2: the qualifier of {check}'s cell, {who!r} / {mark_zh!r}, is not one "
                              "the translation knows")
        qual[check] = f"{CELL_QUALIFIER_SUBJECTS[who]} {CELL_QUALIFIER_LABELS[mark_zh]}"
    id_qual = {cid: qual[check] for check, members in membership.items() if check in qual for cid in members}

    def mark(label: str, supporting: Sequence[Mapping]) -> str:
        """The label, with a dagger if no applicable operator is behind it."""
        return label if any(row["operator_id"] not in na for row in supporting) else f"{label} {DAGGER}"

    def v3_cell(of_class: list[str]) -> str:
        rows = [row for oid in of_class for row in v3[oid]]
        parts = []
        if any(row["contract_reason_regex"] for row in rows):
            parts.append(mark("contract pre-check", [row for row in rows if row["contract_reason_regex"]]))
        fid = _ordered(f["element_id"] for row in rows for f in row["fidelity_fields"])
        pred = _ordered(p for row in rows for p in row["execution_predicates"])
        if fid:
            parts.append("fidelity " + ", ".join(
                mark(f"`{f}`", [row for row in rows if any(x["element_id"] == f for x in row["fidelity_fields"])])
                for f in fid))
        if pred:
            parts.append("predicates " + ", ".join(
                mark(f"`{p}`", [row for row in rows if p in row["execution_predicates"]]) for p in pred))
        none = _ordered(f"{row['operator_id']}" + (f" {DAGGER}" if row["operator_id"] in na else "")
                        for row in rows if row["a_priori_coverage"] == "none")
        partial = [f"{row['operator_id']} ({row['placement']})" + (f" {DAGGER}" if row["operator_id"] in na else "")
                   for row in rows if row["a_priori_coverage"] == "partial"]
        if not parts:
            return f"— (a priori none: {', '.join(none)})" if none else "—"
        if none:
            parts.append("a priori none: " + ", ".join(none))
        if partial:
            parts.append("a priori partial for " + ", ".join(partial))
        return "; ".join(parts)

    table = ["| Failure class | verify_v3 | WP2 checks (augmented verifier) | eval_v4 | Human review |",
             "|---|---|---|---|---|"]
    cell_ids: dict[str, set[str]] = {}  # the eval_v4 ids (bare) each class's eval_v4 cell lists
    for c in classes:
        of_class = [oid for oid, op in ops.items() if op["failure_class"] == c.id]
        registered = [check for check, cells in wp2.cells.items() if c.id in cells]
        live = [oid for oid in of_class if oid not in na]  # the operators that could be generated
        added = class_added_checks(c.id, wp2.cells, operator_checks, of_class, na)  # shared with Table 1
        aug_o = {e.check for e in added if e.from_operators}
        aug_live = {e.check for e in added if e.tested}
        checks = [e.check for e in added]
        eval_o = _ordered(cid for oid in of_class for cid in v2[oid]["eval_v4"])
        eval_live = {cid for oid in live for cid in v2[oid]["eval_v4"]}
        eval_m = _ordered(cid for check in registered for cid in membership.get(check, ()))
        unbuilt = [check for check in registered if check not in membership]
        note = "see note b" if c.id == FALSE_ALARM_CLASS else "see note a"
        # verify_v3
        v3c = v3_cell(of_class) if of_class else note
        # WP2 checks
        if checks:
            wp2c = ", ".join(_tagged([check], aug_o, set(registered), aug_live, qual)
                             + (", not built" if check in unbuilt else "") for check in checks)
        else:
            wp2c = ("—" if c.id not in wp2.mutants_only
                    else NO_NEW_CHECK if live else NO_NEW_CHECK_ALL_NOT_APPLICABLE if of_class
                    else NO_NEW_CHECK_NO_OPERATOR)
        # eval_v4
        names = _ordered([*eval_o, *eval_m])
        cell_ids[c.id] = {cid.partition("@")[0] for cid in names}
        parts = [_tagged(names, set(eval_o), set(eval_m), eval_live, id_qual)] if names else []
        parts += [f"`{check}` not built" for check in unbuilt]
        if c.id == FALSE_ALARM_CLASS or (not of_class and not names):
            parts.append(note)
        ev4c = "; ".join(parts) or "—"
        human = human_review_cell(wp2.human_review_label) if c.id in wp2.human_review else "—"
        label = f"{c.id} {c.name_en} ({c.name_zh}" + ("; behaviour or verdict)" if c.behaviour else ")")
        table.append(f"| {label} | {v3c} | {wp2c} | {ev4c} | {human} |")

    equivalents = [oid for oid, op in ops.items() if op["ground_truth"] == "equivalent"]
    no_ops = [c.id for c in classes if c.id != FALSE_ALARM_CLASS and not any(
        op["failure_class"] == c.id for op in ops.values())]
    mapped: dict[str, set[str | None]] = {}  # id -> the arms a registered file maps it for (None: either arm)
    for cid in [*(i for row in v2.values() for i in row["eval_v4"]),
                *(i for check, cells in wp2.cells.items() if cells for i in membership.get(check, ()))]:
        bare, arm = _arm_of(cid, arms)
        mapped.setdefault(bare, set()).add(arm)
    unmapped = []
    for cid in sorted(ids - {check for check in wp2.cells if check not in membership}):
        got = mapped.get(cid, set())
        left = [] if None in got else [arm for arm in arms if arm not in got]
        if left:  # an id mapped for one arm only is listed with the arm that is not
            unmapped.append(f"`{cid}`" if len(left) == len(arms) else f"`{cid}` ({', '.join(left)} arm)")
    fits_lines = []
    for c in classes:
        fitting = fits.get(c.id, ())
        for one in fitting:
            if one not in ids:
                raise RenderError(f"{c.id}: the id {one} that fits it by definition is not in "
                                  "eval_v4_check_ids_v2.json")
            if one in cell_ids[c.id]:
                raise RenderError(f"{c.id}: the id {one} is mapped to it by a registered file, so it is not one that "
                                  "fits the class but is unmapped")
        if fitting:
            named = [f"`{one}`" + (f" ({definitions[one]})" if definitions[one] else "") for one in fitting]
            many = len(named) > 1
            verb, pronoun = ("fit", "them") if many else ("fits", "it")
            fits_lines.append(f"- {c.id} {c.name_en} ({c.name_zh}): {_join(named)} {verb} the class by definition; "
                              f"no registered file maps {pronoun} to the class, so its cells do not list {pronoun}.")
    if set(fits) - {c.id for c in classes}:
        raise RenderError(f"the ids that fit a class by definition name a class outside F1-F13 and X: {sorted(fits)}")
    note_c = (["**Note c.** † on an entry means that it rests only on operators marked † in the operators table below. "
               "Those operators were not applicable (WP3-analysis-DEVIATIONS D3): their mutants cannot be generated, "
               "or change nothing the runtime reads. So no mutant of the class ever exercised the entry and the cell "
               "was never mutation-tested for it; the mapping is registered, not tested. An (m) beside it is the "
               "registered matrix cell, which is not a test either.", ""]
              if DAGGER in "\n".join(table) else [])
    out = ["\n".join(table), "",
           "Legend: the verify_v3 column lists, for the operators of the class, the contract pre-check (a rejection "
           "text registered for the operator), the truth elements meant to fail (fidelity) and the predicates meant "
           "to cover the defect, from `wp1_operator_checks_v3.json`; \"a priori\" is Lane C's descriptive "
           "`a_priori_coverage` of an (operator, placement) there, not analysed. In the other columns, (o) = listed "
           "for an operator of the class in `wp1_operator_checks_v2.json`; (m) = in the WP2 check's matrix cell in "
           "WP2-checks-v1 §2, kept by WP2-checks-v2 (a WP2 check's eval_v4 ids are its `wp2_membership`); \"—\" = the "
           "registered files assign no check to the cell.", "",
           "**Note a.** No operator of WP1-operators-v1 has this class (" + ", ".join(no_ops) + "; §6 gives the reasons, "
           "quoted below). The operator mappings are per operator, so no registered file assigns a verify_v3 check to "
           "these classes, nor an eval_v4 check where no WP2 check is registered for them.", "",
           f"**Note b.** {FALSE_ALARM_CLASS} is a judge's error, measured rather than detected by a check: on the "
           "equivalent operators (" + ", ".join(equivalents) + "), which change only fields the runtime does not read, "
           "a failure on a check the unmutated parent did not fail is a false alarm (`wp1_operator_checks_v2.json`, "
           "`matching_rule`; repository table K).", "",
           *note_c,
           "eval_v4 ids not mapped to any class by these files (every id of `eval_v4_check_ids_v2.json` that no "
           "operator lists and no registered WP2 cell holds; an id without an arm suffix counts for either arm, one "
           "with a suffix for that arm only, so an id mapped for one arm is listed with the other arm): "
           + ", ".join(unmapped) + ".", "",
           "Ids that fit a class by definition (the code or sentence `eval_v4_check_ids_v2.json` gives them) but that "
           "no registered file maps to it, so its cells do not list them (a judgement of this supplement, not a "
           "registered mapping):", "", *fits_lines, "",
           "Operators per class (WP1-operators-v1 §4; placements in brackets; † not applicable, out of every count, "
           "WP3-analysis-DEVIATIONS D3):", "", "| Class | Operators |", "|---|---|"]
    for c in classes:
        listed = []
        for oid, op in ops.items():
            if op["failure_class"] != c.id:
                continue
            extra = [", ".join(op["placements"])]
            if op.get("secondary_class"):
                extra.append(f"secondary class {op['secondary_class']}")
            if op.get("site_rule") and c.id == "X":
                extra.append(f"site rule {op['site_rule']}")
            listed.append(f"{oid} ({'; '.join(extra)})" + (" †" if oid in na else ""))
        out.append(f"| {c.id} | {', '.join(listed) or '—'} |")
    out.append(f"| equivalent (no class; {FALSE_ALARM_CLASS}, note b) | "
               + ", ".join(f"{oid} ({', '.join(ops[oid]['placements'])})" + (" †" if oid in na else "")
                           for oid in equivalents) + " |")
    return "\n".join(out) + "\n"


def coverage_from_sources(ctx: Context) -> str:
    """S15 from the pinned files, after checking that the mappings name the pinned operators, check ids and WP2 file,
    and that WP2-checks-v2 names the v1 file it keeps."""
    from analysis.wp1_v3 import NOT_APPLICABLE

    def text(name: str) -> str:
        return _source_lines(ctx, name)[2].decode("utf-8")

    docs = {name: json.loads(text(name)) for name in ("wp1_operators", "wp1_checks_v3", "wp1_checks_v2", "check_ids_v2")}
    for name in ("wp1_checks_v3", "wp1_checks_v2"):
        if docs[name]["operators_file"]["sha256"] != ctx.sources["wp1_operators"].sha256:
            raise RenderError(f"{name}: its operators_file is not the pinned wp1_operators.json")
    if docs["wp1_checks_v2"]["check_ids_file"]["sha256"] != ctx.sources["check_ids_v2"].sha256:
        raise RenderError("wp1_checks_v2: its check_ids_file is not the pinned eval_v4_check_ids_v2.json")
    if docs["wp1_checks_v2"]["wp2_file"]["sha256"] != ctx.sources["wp2_checks_v1"].sha256:
        raise RenderError("wp1_checks_v2: its wp2_file is not the pinned WP2-checks-v1.md")
    if ctx.sources["wp2_checks_v1"].sha256 not in text("wp2_checks_v2"):
        raise RenderError("WP2-checks-v2 does not name the WP2-checks-v1 file it keeps")
    return coverage_matrix(failure_classes(text("wp1_registration")), wp2_registration(text("wp2_checks_v1")),
                           docs["wp1_operators"], docs["wp1_checks_v3"], docs["wp1_checks_v2"], docs["check_ids_v2"],
                           not_applicable=NOT_APPLICABLE)


def _join(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ---------------------------------------------------------------------------------------------------------------------
# S14.3: the threshold sources (safety_params.json ``sources``, the file WP5-safety-v3 pins)


# The tags that the ``ref`` texts of safety_params.json carry, in English; a ref with any other Chinese is refused.
SOURCE_TAGS: Final = {"二手": "secondary; not read in the original", "原文": "original text checked"}
KIND_NAMES: Final = {"standard": "standard clause", "literature": "literature", "assumed": "assumption"}
# The unit of a threshold, from the suffix of its key (the file records no units); any other suffix is refused.
UNIT_SUFFIXES: Final = (("_m_s2", "m/s²"), ("_m_s", "m/s"), ("_m", "m"), ("_s", "s"))
# The rule that picks the assumptions whose value is borrowed from a standard clause (WP5-safety-v3 §1, "借用条款数值的
# 假设"): kind assumption, and the ref says the value is borrowed by analogy.
ANALOGY_PHRASE: Final = "borrowed by analogy"


def translate_tags(ref: str) -> str:
    """A ``ref`` text as recorded, with its Chinese tags in English (``SOURCE_TAGS``); other Chinese is refused."""
    out = ref
    for zh, en in SOURCE_TAGS.items():
        out = out.replace(zh, en)
    if _CJK.search(out):
        raise RenderError(f"safety_params.json ref {ref!r}: Chinese the tag map does not know ({_CJK.findall(out)})")
    return out


def threshold_unit(key_path: str) -> str:
    leaf = key_path.rsplit(".", 1)[-1]
    for suffix, unit in UNIT_SUFFIXES:
        if leaf.endswith(suffix):
            return unit
    raise RenderError(f"{key_path}: no unit for its suffix")


def _param_value(params: Mapping, key_path: str) -> str:
    from analysis.paper_setup import PaperSetupError, _path_value

    try:
        value = _path_value(params, key_path)
    except PaperSetupError as exc:
        raise RenderError(str(exc)) from exc
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RenderError(f"safety_params.json {key_path}: {value!r} is not a number")
    return f"{value:g} {threshold_unit(key_path)}"


def analogy_keys(params: Mapping) -> list[str]:
    """The source entries that are an assumption whose ref says the value is borrowed by analogy (``ANALOGY_PHRASE``)."""
    from analysis.wp5 import SOURCE_KINDS

    return [key for key, entry in params["sources"].items()
            if SOURCE_KINDS.get(entry.get("kind")) == "assumed" and ANALOGY_PHRASE in entry.get("ref", "")]


def threshold_sources(params: Mapping, recorded: Mapping) -> str:
    """The source entries that are a standard clause or literature, then the assumptions borrowed by analogy, from
    safety_params.json; the kinds are ``analysis.wp5.source_counts``'s and must be the ones ``review_v1.json`` records
    (``recorded`` = ``/wp5/parameter_sources``)."""
    from analysis.wp5 import SOURCE_KINDS, Wp5Error, source_counts

    try:
        counts = source_counts(params)
    except Wp5Error as exc:
        raise RenderError(str(exc)) from exc
    for kind in ("standard", "literature"):
        if counts[f"{kind}_keys"] != list(recorded[f"{kind}_keys"]) or counts[kind] != recorded[kind]:
            raise RenderError(f"safety_params.json: the {kind} entries differ from review_v1.json's /wp5/parameter_sources")
    head = ["| Key path | Value | Kind | Source as recorded (`ref`) |", "|---|---|---|---|"]
    rows = [f"| `{key}` | {_param_value(params, key)} | {KIND_NAMES[kind]} | "
            f"{translate_tags(params['sources'][key]['ref'])} |"
            for kind in ("standard", "literature") for key in counts[f"{kind}_keys"]]
    literature = [params["sources"][key]["ref"] for key in counts["literature_keys"]]
    if not literature or not all("二手" in ref for ref in literature):
        raise RenderError("safety_params.json: not every literature entry is tagged 二手 (secondary)")
    analogies = analogy_keys(params)
    if not analogies:
        raise RenderError("safety_params.json: no assumption is borrowed by analogy")
    for key in analogies:
        if SOURCE_KINDS[params["sources"][key]["kind"]] != "assumed":
            raise RenderError(f"{key}: an analogy that is not an assumption")
    tags = "; ".join(f"{zh} → \"{en}\"" for zh, en in SOURCE_TAGS.items())
    out = [*head, *rows, "",
           f"The `ref` texts are as recorded, their Chinese tags translated ({tags}); the unit comes from the key's "
           "suffix. Every literature entry is tagged 二手: secondary literature, not read in the original.", "",
           f"Assumptions whose value is borrowed by analogy from a standard clause (kind assumption, and the `ref` says "
           f"\"{ANALOGY_PHRASE}\"; WP5-safety-v3 §1):", "",
           "| Key path | Value | Source as recorded (`ref`) |", "|---|---|---|"]
    out += [f"| `{key}` | {_param_value(params, key)} | {translate_tags(params['sources'][key]['ref'])} |"
            for key in analogies]
    return "\n".join(out) + "\n"


def pilot_final_replays(table: Mapping) -> str:
    """S19.1: the pilot conditions with runs that never completed a final replay, each with table J's H none / H fail
    counts and the reason those give (table J: H none = no final replay was scheduled; H fail = a scheduled one failed
    to execute or the hard gates failed, so a run without a completed final replay in a condition with no H none run
    had one scheduled that failed to execute)."""
    conditions = table["conditions"]
    short = [c for c, v in conditions.items() if v["reached_final_replay"] < v["n"]]
    if not short:
        raise RenderError("wp16 table: every run of every condition completed a final replay")
    reasons: dict[str, str] = {}
    parts = []
    for c in short:
        v = conditions[c]
        missing, h = v["n"] - v["reached_final_replay"], v["h"]
        head = f"{c}: {v['reached_final_replay']} of {v['n']} runs completed at least one final replay; "
        if h["none"] == missing:
            reasons[c] = "none"
            parts.append(head + f"H none {h['none']} (no final replay was scheduled), H fail {h['fail']}")
        elif h["none"] == 0 and h["fail"] >= missing:
            reasons[c] = "fail"
            parts.append(head + f"H none 0, H fail {h['fail']}: a final replay was scheduled for every run, so its "
                                "runs without a completed one had a scheduled final replay that failed to execute")
        else:
            reasons[c] = "mixed"
            parts.append(head + f"H none {h['none']}, H fail {h['fail']}: which of these runs lack a completed final "
                                "replay cannot be read from table J alone")
    out = [f"Conditions with runs that never completed a final replay (table J): {_join(short)}.", "",
           *(f"- {p}." for p in parts), ""]
    kinds = set(reasons.values())
    if "mixed" not in kinds and len(short) > 1:
        out.append("The reasons differ between these conditions." if len(kinds) > 1
                   else "The reasons are the same in these conditions.")
    others = [c for c in conditions if c not in short]
    if others:
        out.append(f"Every run of the other conditions ({', '.join(others)}) completed one.")
    return "\n".join(out).rstrip("\n") + "\n"


def pedestrian_batches(batches: Sequence[Mapping], not_checked: Sequence[Mapping]) -> str:
    """S14.2: the batches the pedestrian export read (``/paper_setup/pedestrian_built/batches``), runs counted by run
    directory, then the reported run sets it could not read, with the reason (``.../summary/not_checked``)."""
    if not batches:
        raise RenderError("review_v1.json has no pedestrian batches")
    out = ["| Batch | Directory | Build manifests read | Runs with the crossing pedestrian (run directories) | "
           "Other build manifests checked (of which with the crossing pedestrian) |", "|---|---|---|---|---|"]
    for b in batches:
        for key in ("build_manifests", "runs_with_crossing_pedestrian", "other_build_manifests_total",
                    "other_build_manifests_with_crossing_pedestrian"):
            if isinstance(b[key], bool) or not isinstance(b[key], int):
                raise RenderError(f"pedestrian batch {b.get('name')}: {key} is not a count")
        out.append(f"| {b['what']} | `{b['dir_shown']}` | {b['build_manifests']} | {b['runs_with_crossing_pedestrian']} "
                   f"| {b['other_build_manifests_total']} ({b['other_build_manifests_with_crossing_pedestrian']}) |")
    out += ["", "Run sets the repository exports or registers that hold no build manifest, not checked, with the "
                "reason:", ""]
    out += [f"- {n['set']}: {n['reason']}." for n in not_checked] or ["- none"]
    return "\n".join(out) + "\n"


SPEED_SOURCES: Final = ("declared", "default", "none_capability_4", "standing_negative")
SPEED_COUNTS: Final = ("runs", "runs_with_commanded_humanoid", "runs_no_humanoid", "runs_protected_pedestrian_only")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _code(where: Mapping) -> str:
    return f"{where['file']} line {where['line']}"


def _speed_cell(s: Mapping, batch: str) -> str:
    caps = s["capabilities"]
    where = f"capability {caps[0]}" if len(caps) == 1 else "capabilities " + ", ".join(str(c) for c in caps)
    counts = f"{where}; {_plural(s['scenes'], 'scene')}, {_plural(s['runs'], 'run')}"
    if s["source"] in ("declared", "default"):
        return f"{s['speed_m_s']:g} {s['source']} ({counts})"
    if s["source"] == "none_capability_4":
        return f"none given: the humanoid stands ({counts})"
    if s["source"] == "standing_negative":
        return f"below zero: the humanoid stands ({counts})"
    raise RenderError(f"humanoid speed batch {batch}: unknown source {s['source']!r}")


def _sets(sets: Sequence[str] | None) -> str:
    return "" if sets is None else " with `set` " + " or ".join(f"`{x}`" for x in sets)


CAR_ROW_KINDS: Final = {"run": "per run", "item": "per item, `meta.v_cmd`", "speed": "per speed, with its seeds"}


def _car_row_kind(per: str) -> str:
    if per not in CAR_ROW_KINDS:
        raise RenderError(f"humanoid speed summary: unknown car speed row kind {per!r}")
    return CAR_ROW_KINDS[per]


def _car_reported(r: Mapping) -> str:
    """One WP8 batch's car speed exports: the file's rows (by ``set``) and the review_v1.json pointers, each with what
    one row is (fix round 2, N-M1)."""
    review = " and ".join(f"`{p['pointer']}`{_sets(p['sets'])} ({_car_row_kind(p['per'])})" for p in r["review"])
    return (f"{r['what']}: `{r['file']}` `{r['list']}`{_sets(r['sets'])} ({_car_row_kind(r['per'])}), "
            f"`review_v1.json` {review}")


def _protected_against_crossing(batches: Sequence[Mapping], crossing: Sequence[Mapping]) -> str:
    """The protected-pedestrian runs per batch against the pedestrian table's crossing runs (fix round 2, N3): the
    batches where they differ; a batch with more crossing than protected runs is refused (no rule explains it)."""
    by_name = {b["name"]: b["runs_with_crossing_pedestrian"] for b in crossing}
    if sorted(by_name) != sorted(b["name"] for b in batches):
        raise RenderError("the humanoid speed batches are not the pedestrian table's")
    differ = [(b["what"], b["runs_protected_pedestrian_only"], by_name[b["name"]]) for b in batches
              if b["runs_protected_pedestrian_only"] != by_name[b["name"]]]
    if any(p < c for _what, p, c in differ):
        raise RenderError("a batch has more runs with the crossing pedestrian than with the protected pedestrian only")
    if not differ:
        return ("In every batch the runs with the protected pedestrian only are as many as the pedestrian table's runs "
                "with the crossing pedestrian.")
    but = "; ".join(f"{what} ({p} against {c})" for what, p, c in differ)
    return ("The runs with the protected pedestrian only are as many as the pedestrian table's runs with the crossing "
            f"pedestrian in each batch except {but}; a protected pedestrian that does not cross stands.")


def humanoid_speeds(batches: Sequence[Mapping], summary: Mapping, crossing: Sequence[Mapping]) -> str:
    """S14.2 (A45): each batch's commanded speeds of the humanoid (``/paper_setup/humanoid_speed/batches``): the runs,
    the distinct speeds with their source, capabilities, scenes and runs, and the runs without a commanded humanoid;
    then the note: the unit, the sources (capability 4 with its code line), the runs whose job gives null, the
    protected-pedestrian runs against the pedestrian table's crossing runs (``crossing``:
    ``/paper_setup/pedestrian_built/batches``), and where the car's commanded speed (the same field in capabilities 8
    and 9) is reported (``.../summary``)."""
    if not batches:
        raise RenderError("review_v1.json has no humanoid speed batches")
    out = ["| Batch | Runs | Runs with a commanded humanoid | Commanded speed (m/s): source, capabilities; scenes, runs | "
           "Runs with no humanoid actor | Runs with the protected pedestrian only (capabilities 8 and 9) |",
           "|---|---|---|---|---|---|"]
    for b in batches:
        counts = [b[k] for k in SPEED_COUNTS] + [n for s in b["speeds"] for n in (s["scenes"], s["runs"])]
        if any(isinstance(n, bool) or not isinstance(n, int) for n in counts):
            raise RenderError(f"humanoid speed batch {b.get('name')}: a value is not a count")
        if b["runs"] != b["runs_with_commanded_humanoid"] + b["runs_no_humanoid"] + b["runs_protected_pedestrian_only"]:
            raise RenderError(f"humanoid speed batch {b['name']}: the runs do not add up")
        cells = [_speed_cell(s, b["name"]) for s in b["speeds"]]
        out.append(f"| {b['what']} | {b['runs']} | {b['runs_with_commanded_humanoid']} | {'; '.join(cells) or '—'} "
                   f"| {b['runs_no_humanoid']} | {b['runs_protected_pedestrian_only']} |")
    note = ["A scene is a distinct `scene_sha256` of a batch. Runs are counted by run directory, as in the pedestrian "
            "table; a run whose executions, replays or repair rounds built different scenes counts once in the runs "
            "columns and once in each of its scenes, so the scenes at a speed may outnumber its runs. \"declared\": "
            "the goal's speed; \"default\": the runtime's default; \"none given\": capability 4, where no scene gives "
            f"a speed and the humanoid stands whatever the goal gives ({_code(summary['standing_rule'])}); \"below "
            f"zero\": a declared speed below zero, with which the humanoid stands ({_code(summary['negative_rule'])})."]
    if summary["scenes_default"] == 0 and summary["scenes_capped"] == 0:
        note.append("No scene of these batches leaves the speed to the default, and none is capped.")
    else:
        note.append(f"Scenes at the default: {summary['scenes_default']}; scenes whose declared speed is capped: "
                    f"{summary['scenes_capped']}.")
    null = summary["runs_speed_null"]
    total = sum(null.values())
    if total:
        tail = ("none of these runs has a humanoid actor." if null["commanded"] == 0 and null["protected_pedestrian"] == 0
                else f"{null['commanded']} of them have a commanded humanoid, which takes the default, and "
                     f"{null['protected_pedestrian']} the protected pedestrian only.")
        note.append(f"In {_plural(total, 'run')} the job gives null for `{summary['field']}`, which the builder treats as "
                    f"no speed (`CommandSpeed` takes it only when it is a number, {_code(summary['number_test'])}); "
                    f"{tail}")
    note.append(_protected_against_crossing(batches, crossing))
    car = summary["car_speed"]
    reported = "; ".join(_car_reported(r) for r in car["reported_in"])
    note.append(f"In capabilities 8 and 9 the field is the car's commanded speed "
                f"({_code(summary['car_takes_field'])}). The WP8 exports report it, as `v_cmd`, for their batches "
                f"({_plural(car['reported_runs'], 'run')} with the protected pedestrian only): {reported or 'none'}. "
                f"In the other batches ({_plural(car['not_exported_runs'], 'run')} with the protected pedestrian only) "
                "it is not exported: it is the same field in each run's `job.json`, a raw run record held back from "
                "the package.")
    out += ["", " ".join(note)]
    return "\n".join(out) + "\n"


JOINT_COLUMNS: Final = (("declared", "Declared upper limit"), ("builder", "Builder's drive limit"),
                         ("walking", "While walking: the gait's value"),
                         ("reaching", "While reaching, capability 4: drive limit"))


def humanoid_joint_limits(rows: Sequence[Mapping]) -> str:
    """S14.2: the humanoid's joint torque table from the setup export (``/paper_setup/humanoid_joint_rows``): the
    declared upper limit, the builder's drive limit and the drive limits the controllers write, in N m; a cell without
    an exported value gets a lettered note with the export's reason."""
    if not rows:
        raise RenderError("review_v1.json has no humanoid joint rows")
    notes: dict[str, str] = {}
    out = ["| Joint | " + " | ".join(title for _key, title in JOINT_COLUMNS) + " |",
           "|---" * (len(JOINT_COLUMNS) + 1) + "|"]
    for row in rows:
        cells = []
        for key, _title in JOINT_COLUMNS:
            cell = row[key]
            if cell.get("value") is None:
                reason = cell.get("not_exported")
                if not reason:
                    raise RenderError(f"joint row {row['joint']}: {key} has neither a value nor a reason")
                letter = notes.setdefault(reason, "abcdefghij"[len(notes)])
                cells.append(f"— ({letter})")
            else:
                value = cell["value"]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise RenderError(f"joint row {row['joint']}: {key} is not a number")
                note = cell.get("note")
                cells.append(f"{value:g}" + (f" ({notes.setdefault(note, 'abcdefghij'[len(notes)])})" if note else ""))
        out.append(f"| {row['joint']} | " + " | ".join(cells) + " |")
    out += ["", "All values in N m.", "", *(f"- ({letter}) {reason}." for reason, letter in notes.items())]
    return "\n".join(out) + "\n"


# The condition the paper calls one-shot (PM R255 W1, W2): B adds feedback on failed tests to A's single candidate; A
# has no feedback.  ``rich_feedback`` of data/pilot_v1/mechanisms.json, as data/derived/pilot.json does not carry it.
ONE_SHOT_CONDITION: Final = "B"
NO_FEEDBACK_CONDITION: Final = "A"


def pilot_one_shot(pilot: Mapping, macros: Mapping[str, str], condition: str = ONE_SHOT_CONDITION) -> str:
    """S19.1: the one-shot condition's feedback never fired, from ``data/derived/pilot.json``: the condition has no
    child candidate and none of its failed runs failed at the hard gate H (``analysis/pilot.py`` counts the failures
    by gate of A and B only after checking candidates = initial candidates = initial H passes).  Refused when the data
    say otherwise, or when the paper's macros (``ChildCandidatesB``, ``PilotABFailedRuns``) differ from the file."""
    children = _pointer(pilot, f"/child_candidates/{condition}")
    initial = _pointer(pilot, f"/design/initial_candidates/{condition}")
    at_h = _pointer(pilot, f"/gates/{condition}/failures_by_gate/H")
    at_v = _pointer(pilot, f"/gates/{condition}/failures_by_gate/V")
    ab_failed = _pointer(pilot, "/ab_failed_runs")
    if children != 0 or at_h != 0:
        raise RenderError(f"pilot.json: condition {condition} has {children} child candidates and {at_h} runs "
                          "failed at H, so its feedback may have fired")
    for name, value in ((f"ChildCandidates{condition}", children), ("PilotABFailedRuns", ab_failed)):
        if macros.get(name) != str(value):
            raise RenderError(f"pilot.json gives {value}, the paper's \\{name} is {macros.get(name)!r}")
    both = [NO_FEEDBACK_CONDITION, condition]
    if ab_failed != sum(_pointer(pilot, f"/gates/{c}/failures_by_gate/V") for c in both):
        raise RenderError("pilot.json: ab_failed_runs is not the failures at V of A and B")
    return (f"Over all runs of condition {condition} (both phases; `data/derived/pilot.json`): {initial} initial "
            f"candidate per run and {children} child candidates (candidates made after the initial one, which is "
            f"what feedback would produce); failed runs by gate, counted by `analysis/pilot.py` only after it has "
            f"checked that the condition's candidates, initial candidates and initial candidates that passed the hard "
            f"gate H are equally many (every candidate an initial one that passed H): H {at_h}, V {at_v} "
            f"({NO_FEEDBACK_CONDITION} and {condition} together: {macros['PilotABFailedRuns']} failed runs, all at "
            "V). "
            f"So {condition}'s feedback never fired: every candidate passed H at once, none was followed by a child "
            f"candidate, and every failed run of {condition} failed at the visual gate V.\n")


def _mark(title: str) -> str:
    low = title.lower()
    marks = [m for m in ("not registered", "supplementary") if m in low]
    return "; ".join(marks) if marks else "no such mark"


def tables_index(tables: Sequence[TableSection], embedded: Mapping[str, str]) -> str:
    """S9: every section of review_v1_tables.md: name, title, place in the zip, the title's mark, where the PDF has
    it."""
    out = ["| Table | Title | In the zip | Marked in its title | In this supplement |", "|---|---|---|---|---|"]
    for s in tables:
        where = embedded.get(s.label) if s.label and sum(t.label == s.label for t in tables) == 1 else None
        where = where or embedded.get(s.heading) or next(
            (v for k, v in embedded.items() if s.heading.startswith(k + ":")), None)
        out.append(f"| {s.label or '(no letter)'} | {s.title} | `{TABLES_MD}` | {_mark(s.title)} | "
                   f"{where or 'zip only'} |")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------------------------------------------------
# Markdown to LaTeX (the subset the sources and the repo tables use)


_TEX_ESC: Final = {"\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "$": "\\$", "&": "\\&", "#": "\\#",
                   "%": "\\%", "_": "\\_", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}"}
_BREAK_AFTER: Final = frozenset("_/.-,:=@")


def _esc(text: str, breaks: bool = False) -> str:
    out = []
    for ch in text:
        out.append(_TEX_ESC.get(ch, ch))
        if breaks and ch in _BREAK_AFTER:
            out.append("\\allowbreak{}")
    return "".join(out)


def _inline(text: str) -> str:
    parts = re.split(r"(`[^`]*`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) >= 2:
            out.append("\\texttt{" + _esc(part[1:-1], breaks=True) + "}")
            continue
        words = re.split(r"(\s+)", part.replace("\\|", "|"))
        esc = "".join(_esc(w, breaks=len(w) > 24) for w in words)
        esc = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", esc)
        out.append(esc)
    return "".join(out)


def _table(rows: list[str]) -> str:
    head = _cells(rows[0])
    body = [_cells(r) for r in rows[2:]]
    n = max([len(head)] + [len(b) for b in body])
    head += [""] * (n - len(head))
    body = [b + [""] * (n - len(b)) for b in body]
    weights = []
    for j in range(n):
        cells = [re.sub(r"[`*]", "", row[j]) for row in [head, *body]]
        longest = max(len(c) for c in cells)
        word = max((len(w) for c in cells for w in c.split()), default=1)  # a column fits its longest word
        weights.append(max(4.0, 1.4 * min(float(word), 30.0), min(float(longest), 80.0) ** 0.8))
    total = sum(weights)
    cols = "".join(f">{{\\raggedright\\arraybackslash}}p{{\\dimexpr{w / total:.3f}\\linewidth-2\\tabcolsep\\relax}}"
                   for w in weights)
    size = "\\footnotesize" if n <= 4 else "\\scriptsize"
    out = [f"{{{size}\\setlength{{\\tabcolsep}}{{3pt}}", f"\\begin{{longtable}}{{@{{}}{cols}@{{}}}}", "\\toprule",
           " & ".join("\\textbf{" + _inline(c) + "}" for c in head) + " \\\\", "\\midrule", "\\endhead"]
    out += [" & ".join(_inline(c) for c in row) + " \\\\" for row in body]
    out += ["\\bottomrule", "\\end{longtable}}"]
    return "\n".join(out)


_HEADINGS: Final = {1: "section", 2: "subsection", 3: "subsubsection", 4: "paragraph", 5: "subparagraph",
                    6: "subparagraph"}
_SEPARATOR: Final = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_ITEM: Final = re.compile(r"^(\s*)(?:[-*]|\d+\.)\s+")


def _list(lines: list[str]) -> str:
    """A list (and nested lists by indentation) to itemize / enumerate."""
    base = len(_ITEM.match(lines[0]).group(1))
    kind = "enumerate" if re.match(r"\s*\d+\.", lines[0]) else "itemize"
    items: list[list[str]] = []
    for line in lines:
        m = _ITEM.match(line)
        if m and len(m.group(1)) == base:
            items.append([line[m.end():]])
        else:
            items[-1].append(line[base + 2:] if line.startswith(" " * (base + 2)) else line.strip())
    out = [f"\\begin{{{kind}}}"]
    for item in items:
        first, rest = item[0], item[1:]
        out.append("\\item " + _inline(first) + ("\n" + md_to_tex("\n".join(rest)) if rest else ""))
    out.append(f"\\end{{{kind}}}")
    return "\n".join(out)


def md_to_tex(md: str) -> str:
    """The body of the LaTeX document for this Markdown."""
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        h = re.match(r"^(#{1,6}) (.+)$", line)
        if h:
            level, title = len(h.group(1)), _inline(h.group(2).strip())
            cmd = _HEADINGS[level]
            out.append(f"\\{cmd}*{{{title}}}" + (f"\\addcontentsline{{toc}}{{{cmd}}}{{{title}}}" if level <= 2
                                                  else "\\mbox{}\\\\" if level >= 4 else ""))
            i += 1
            continue
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            body = "\\\\\n".join(_esc(x, breaks=True) or "~" for x in lines[i + 1:j])
            out.append("\\begin{quote}\\ttfamily\\small " + body + "\\end{quote}")
            i = j + 1
            continue
        if line.startswith(">"):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            inner = "\n".join(re.sub(r"^>\s?", "", x) for x in lines[i:j])
            out.append("\\begin{quote}\n" + md_to_tex(inner) + "\n\\end{quote}")
            i = j
            continue
        if line.lstrip().startswith("|") and i + 1 < len(lines) and _SEPARATOR.match(lines[i + 1]):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            out.append(_table(lines[i:j]))
            i = j
            continue
        if _ITEM.match(line):
            j = i + 1
            while j < len(lines) and lines[j].strip() and (_ITEM.match(lines[j]) or lines[j].startswith(" ")):
                j += 1
            out.append(_list(lines[i:j]))
            i = j
            continue
        if re.fullmatch(r"\s*(-{3,}|\*{3,})\s*", line):
            out.append("\\par\\noindent\\rule{\\linewidth}{0.4pt}")
            i += 1
            continue
        j = i
        para = []
        while j < len(lines) and lines[j].strip() and not re.match(r"^(#{1,6} |>|```|\|)", lines[j]) \
                and not (j > i and _ITEM.match(lines[j])):
            para.append(lines[j].strip())
            j += 1
        if not para:  # a line no other branch takes (e.g. a "|" line that starts no table): plain text
            para, j = [line.strip()], i + 1
        out.append(_inline(" ".join(para)))
        i = j
    return "\n\n".join(out)


PREAMBLE: Final = r"""\documentclass[10pt,a4paper]{article}
\usepackage[margin=2cm]{geometry}
\usepackage{fontspec}
\usepackage{xeCJK}
\setmainfont{DejaVu Serif}
\setsansfont{DejaVu Sans}
\setmonofont{DejaVu Sans Mono}[Scale=0.9]
\setCJKmainfont{Noto Serif CJK SC}
\setCJKsansfont{Noto Serif CJK SC}
\setCJKmonofont{Noto Sans Mono CJK SC}
\usepackage{longtable,booktabs,array}
\usepackage[hidelinks]{hyperref}
\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt}
\setcounter{secnumdepth}{0}
\setcounter{tocdepth}{2}
\sloppy
\setlength{\emergencystretch}{3em}
\renewcommand{\arraystretch}{1.15}
"""


def tex_document(md: str, title: str = TITLE) -> str:
    return (PREAMBLE + f"\\hypersetup{{pdftitle={{{title}}}, pdfauthor={{}}, pdfsubject={{}}, pdfkeywords={{}}, "
            "pdfcreator={}}\n"
            f"\\title{{{title}}}\n\\author{{}}\n\\date{{}}\n\\begin{{document}}\n\\maketitle\n\\tableofcontents\n"
            "\\clearpage\n" + md_to_tex(md) + "\n\\end{document}\n")


# ---------------------------------------------------------------------------------------------------------------------
# S11: the anonymous package, generated from the pinned copy of the real export on the evidence-freeze tag
#
# Every count of S11 comes from the files below (``SOURCES`` anon_*): ``MANIFEST.anon.json``, the export's report,
# its bundle tests, the package's ``SHA256SUMS``, ``README.md`` and ``tests/NEEDS_CAMERA_READY_DATA.txt``, Lane A's
# R369 list and the registration's ``SHA256SUMS``.  ``load_package`` checks that they agree with each other before
# anything is rendered.  Only metadata of the deferred files is used (paths, sha256, rule ids); none is opened.

FREEZE_TAG: Final = "evidence-freeze"
_PROVENANCE: Final = re.compile(r"\btag (?P<tag>\S+) \(tag object (?P<tag_object>[0-9a-f]{40}), "
                                r"commit (?P<commit>[0-9a-f]{40})\)")
_PROVENANCE_RUNS: Final = re.compile(r"\brun (?P<run>\d+) of (?P<runs>\d+) \(byte-identical\)")
ZIP_ROOT: Final = "anon"  # the directory of anon.zip that holds the package (analysis/export_anon.py, export)
# The kinds of withheld files S11 names (every withheld path must be one of them, and every kind must occur).
WITHHELD_KINDS: Final = (
    ("rater responses", re.compile(r"data/human/ratings_v\d+\.csv")),
    ("response exclusions", re.compile(r"data/human/excluded_responses\.csv")),
    ("the item key", re.compile(r"data/human/key\.json")),
)
# The excluded test file's reason, as S11's sentence reads it: a test passes a time zone by name, the table turns it
# into "<tz>", the zone cannot be loaded, and the file's other tests were checked to pass.
_EXCLUDED_TZ: Final = re.compile(r'passes \w+="[^"]+", which the table turns into "<tz>"; ZoneInfo\("<tz>"\) raises '
                                 r'ZoneInfoNotFoundError in the bundle \(.*checked: the other \d+ tests of '
                                 r'(?P<file>[\w.]+)\b.* pass there\)')
# The rule ids of the replacement table that occur in the package, in words, without the strings they replace (the
# placeholder each writes is read from the table itself).  A rule id the export reports without words here is refused.
REPLACEMENT_RULE_WORDS: Final = {
    "E10": "the old repository's name on the hosting site, with its account",
    "E11": "the new repository's name on the hosting site, with its account",
    "E12": "the path of the new repository's checkout",
    "E13": "the path of the old repository's checkout",
    "E14": "a home directory with its account name",
    "E35": "a bare home-directory prefix that E14 leaves",
    "E28": "the projects directory under the home directory",
    "E29": "a cache directory under the home directory",
    "E30": "a configuration directory under the home directory",
    "E15": "the evidence store's root on the archive disk",
    "E16": "the store's working root on the fast disk",
    "E17": "the root of the run records' data directory",
    "E31": "a temporary directory",
    "E32": "a time zone name",
    "E33": "the name of a shared drive",
    "E34": "the name of a shared folder",
    "E18": "the new repository's bare name",
    "E20": "the old repository's bare name (with a hyphen or an underscore)",
    "E25": "the system's name, capitalised",
    "E26": "the system's name in lower case",
    "E27": "the system's name in upper case",
}
# The rules S11's U152 sentence covers in words: in the deferred set the system's name, the old repository's name and
# the store and data paths; in the other registration files also other storage paths (home, projects, cache,
# configuration, the old checkout, the store's working root), the new repository's name and a shared drive and folder.
U152_DEFERRED_RULES: Final = frozenset({"E15", "E17", "E19", "E20", "E25", "E26", "E27"})
U152_OTHER_RULES: Final = U152_DEFERRED_RULES | {"E12", "E13", "E14", "E16", "E18", "E28", "E29", "E30", "E35", "E33",
                                                 "E34"}
# The bundle-test categories (``analysis/export_anon.py``, "Bundle tests"), in order, each with what it means.
TEST_CATEGORIES: Final = (
    ("missing-input", "the copy with the original bytes fails the same way (the same exception at the same lines of "
                      "the test): the test reads an input that is not in the package (raw run records, held-back "
                      "data)"),
    ("stale-pin", "the copy with the original bytes passes, and the failure holds the original or the shipped sha256 "
                  "of a file the table rewrote: the test pins the original bytes"),
    ("reviewed", "the copy with the original bytes passes and the failure holds no sha256, but each was checked one "
                 "by one before the export and recorded with the test, the rewritten file and the exception; in every "
                 "one the failure names the rewritten file but holds no sha256 of it"),
    ("replacement", "any other failure, one the replacement itself causes; the export stops on it"),
)


@dataclass(frozen=True)
class Package:
    tag: str
    tag_object: str  # checked against git by the tests; not printed (it points into the private repository)
    commit: str  # likewise not printed
    runs: int  # how many byte-identical runs of the export PROVENANCE.txt names
    zip_sha256: str
    manifest: Mapping
    report: Mapping
    tests: Mapping[str, Mapping]
    registration_sums: Mapping[str, str]  # registered file name -> its original sha256
    known_limit: tuple[str, ...]
    data_manifest: Mapping[str, Mapping]  # the shipped data/MANIFEST.json's files (read from anon.zip)
    make_all_source: str  # the shipped analysis/make_all.py (read from anon.zip)


def _zip_members(zip_bytes: bytes, files: Mapping[str, Mapping], wanted: Sequence[str]) -> dict[str, bytes]:
    """The members ``wanted`` of anon.zip, each checked against its sha256 in MANIFEST.anon.json; refuses a zip whose
    member list is not exactly the manifest's files and the two files written after it.  No other member is read."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            names = set(archive.namelist())
            expected = {f"{ZIP_ROOT}/{p}" for p in [*files, "MANIFEST.anon.json", "SHA256SUMS"]}
            if names != expected:
                raise RenderError("anon.zip does not hold exactly the files of MANIFEST.anon.json")
            out = {}
            for path in wanted:
                if path not in files:
                    raise RenderError(f"MANIFEST.anon.json: {path} is not shipped")
                out[path] = archive.read(f"{ZIP_ROOT}/{path}")
                if hashlib.sha256(out[path]).hexdigest() != files[path]["sha256"]:
                    raise RenderError(f"anon.zip: {path} is not the file MANIFEST.anon.json lists")
            return out
    except zipfile.BadZipFile as exc:
        raise RenderError("anon.zip is not a zip file") from exc


def _sums(text: str, what: str) -> dict[str, str]:
    """``sha256sum`` lines -> {name: sha256}; refuses a line it cannot read or a name twice."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S.*)", line)
        if not m or m.group(2) in out:
            raise RenderError(f"{what}: cannot read the line {line[:80]!r}")
        out[m.group(2)] = m.group(1)
    return out


def _node_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


def load_package(ctx: Context) -> Package:
    """The pinned copy of the export, its parts checked against each other (any disagreement is refused)."""
    def text(name: str) -> str:
        return _source_bytes(ctx, name)[1].decode("utf-8")

    provenance = text("anon_provenance")
    m, runs = _PROVENANCE.search(provenance), _PROVENANCE_RUNS.search(provenance)
    if not m or m.group("tag") != FREEZE_TAG:
        raise RenderError(f"PROVENANCE.txt does not name the tag {FREEZE_TAG} with its tag object and commit")
    if not runs or int(runs.group("runs")) < 2 or not 1 <= int(runs.group("run")) <= int(runs.group("runs")):
        raise RenderError("PROVENANCE.txt does not name a copy of one of at least two byte-identical runs")
    zip_bytes = _source_bytes(ctx, "anon_zip")[1]
    zip_sha = hashlib.sha256(zip_bytes).hexdigest()
    manifest_bytes = _source_bytes(ctx, "anon_manifest")[1]
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    report = json.loads(text("anon_report"))
    tests = json.loads(text("anon_tests"))
    if report.get("zip_sha256") != zip_sha:
        raise RenderError("export-report.json: zip_sha256 is not the sha256 of anon.zip")
    if report.get("bundle_tests") != tests:
        raise RenderError("export-report.json: bundle_tests differ from bundle-tests.json")
    needs = _node_lines(text("anon_needs"))
    if len(needs) != len(set(needs)) or set(needs) != set(tests):
        raise RenderError("NEEDS_CAMERA_READY_DATA.txt does not list exactly the failing nodes of bundle-tests.json")
    files = {f["path"]: f for f in manifest["files"]}
    if len(files) != len(manifest["files"]):
        raise RenderError("MANIFEST.anon.json lists a path twice")
    for path, name in (("README.md", "anon_readme"), ("tests/NEEDS_CAMERA_READY_DATA.txt", "anon_needs")):
        if path not in files or files[path]["sha256"] != hashlib.sha256(_source_bytes(ctx, name)[1]).hexdigest():
            raise RenderError(f"MANIFEST.anon.json: {path} is not the pinned copy")
    shipped = {**{p: f["sha256"] for p, f in files.items()},
               "MANIFEST.anon.json": hashlib.sha256(manifest_bytes).hexdigest()}
    if _sums(text("anon_sums"), "SHA256SUMS") != shipped:
        raise RenderError("SHA256SUMS does not list exactly the files of MANIFEST.anon.json with their sha256")
    reg_bytes = _source_bytes(ctx, "registration_sums")[1]
    reg = files.get("registration/SHA256SUMS")
    if reg is None or reg["sha256"] != hashlib.sha256(reg_bytes).hexdigest() or reg["sha256"] != reg["source_sha256"]:
        raise RenderError("the package's registration/SHA256SUMS is not the registration's SHA256SUMS verbatim")
    known = tuple(_node_lines(text("anon_known_limit")))
    bad = [n for n in known if tests.get(n, {}).get("category") != "missing-input"]
    if not known or bad or len(set(known)) != len(known):
        raise RenderError(f"KNOWN-LIMIT-R369.txt: nodes that are not missing-input failures of the export: {bad[:3]}")
    members = _zip_members(zip_bytes, files, ("data/MANIFEST.json", "analysis/make_all.py"))
    return Package(m.group("tag"), m.group("tag_object"), m.group("commit"), int(runs.group("runs")), zip_sha,
                   manifest, report, tests, _sums(reg_bytes.decode("utf-8"), "registration SHA256SUMS"), known,
                   json.loads(members["data/MANIFEST.json"].decode("utf-8"))["files"],
                   members["analysis/make_all.py"].decode("utf-8"))


def _deferred_set() -> tuple[list[re.Pattern[str]], list[str]]:
    """(the repo globs, the package paths of the store files) of the exporter's ``DEFERRED_UNTIL_FREEZE``."""
    from analysis.export_anon import DEFERRED_UNTIL_FREEZE, STORE_PREFIX, glob_regex

    return ([glob_regex(g) for kind, g in DEFERRED_UNTIL_FREEZE if kind == "repo"],
            [f"{STORE_PREFIX}/{n}" for kind, n in DEFERRED_UNTIL_FREEZE if kind == "store"])


def deferred_paths(manifest: Mapping) -> list[str]:
    """The package paths of the deferred set (repo globs over the shipped paths, store files by name)."""
    globs, store = _deferred_set()
    paths = {f["path"] for f in manifest["files"]}
    missing = [p for p in store if p not in paths]
    if missing or not manifest.get("deferred_included") or manifest.get("deferred"):
        raise RenderError(f"the package does not ship the whole deferred set (missing {missing[:3]})")
    return sorted(f["path"] for f in manifest["files"]
                  if f["path"] in store or (f["origin"] == "repo" and any(g.match(f["path"]) for g in globs)))


def _rewritten(f: Mapping) -> bool:
    hits = bool(f["table_hits"])
    if f["origin"] != "generated" and hits != (f["sha256"] != f["source_sha256"]):
        raise RenderError(f"MANIFEST.anon.json: {f['path']}: table_hits and the change of its bytes disagree")
    return f["origin"] != "generated" and hits


def _is_text_path(path: str) -> bool:
    """The exporter's rule for a text file (the rest are byte copies)."""
    from analysis.export_anon import _is_text

    return _is_text(path)


def _ordered_ids(ids: Iterable[str]) -> list[str]:
    return sorted(ids, key=lambda i: (re.sub(r"\d+", "", i), int(re.sub(r"\D", "", i) or 0)))


def rewritten_registration(manifest: Mapping) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    """U152: ((path, rule ids) of each deferred file the table rewrote, (path, rule ids) of each other registration
    file it rewrote), from ``MANIFEST.anon.json`` (``table_hits`` non-empty)."""
    deferred = set(deferred_paths(manifest))
    rows = [(f["path"], _ordered_ids(f["table_hits"])) for f in sorted(manifest["files"], key=lambda f: f["path"])
            if _rewritten(f)]
    return ([r for r in rows if r[0] in deferred],
            [r for r in rows if r[0] not in deferred and r[0].startswith("registration/")])


def package_contents(pkg: Package) -> str:
    """S11: what the package is and holds (counts of the export's report, checked against the manifest)."""
    c, files = pkg.report["counts"], pkg.manifest["files"]
    origin = Counter(f["origin"] for f in files)
    generated = [f["path"] for f in files if f["origin"] == "generated"] + ["MANIFEST.anon.json", "SHA256SUMS"]
    checks = {"repo": origin["repo"], "store": origin["store"], "generated": len(generated),
              "files_in_bundle": len(files) + 2, "exported": origin["repo"] + origin["store"],
              "withheld": len(pkg.manifest["withheld"])}
    bad = [k for k, v in checks.items() if c.get(k) != v]
    if bad or c["rewritten"] + c["text_unchanged"] + c["binary_copied"] != c["exported"]:
        raise RenderError(f"export-report.json counts disagree with MANIFEST.anon.json: {bad}")
    if c["rewritten"] != sum(1 for f in files if _rewritten(f)):
        raise RenderError("export-report.json: the rewritten count is not the files with table_hits")
    withheld = pkg.manifest["withheld"]
    if any(w["reason"] != "withheld" or not w["source_path"].startswith("data/human/") for w in withheld):
        raise RenderError("a withheld file outside data/human/ needs its own description in S11")
    kinds: dict[str, list[str]] = {words: [] for words, _rx in WITHHELD_KINDS}
    for w in withheld:
        matched = [words for words, rx in WITHHELD_KINDS if rx.fullmatch(w["source_path"])]
        if len(matched) != 1:
            raise RenderError(f"a withheld file of a kind S11 does not name: {w['source_path']}")
        kinds[matched[0]].append(w["source_path"].removeprefix("data/human/"))
    if not all(kinds.values()):
        raise RenderError(f"S11 names withheld kinds the package does not withhold: "
                          f"{[k for k, v in kinds.items() if not v]}")
    binary = sorted(f["path"] for f in files if f["origin"] != "generated" and not _is_text_path(f["path"]))
    if len(binary) != c["binary_copied"] or any(_rewritten(f) for f in files if f["path"] in binary):
        raise RenderError("export-report.json: the binary count is not the manifest's files of no text type")
    kinds_binary = ", ".join(sorted({Path(b).suffix.lower().lstrip(".").upper() for b in binary}))
    if any(p.startswith("supplement/") for p in (f["path"] for f in files)):
        raise RenderError("the package holds supplement/ files; S11 says it does not")
    deferred = deferred_paths(pkg.manifest)
    store = sum(1 for p in deferred if p.startswith("registration/"))
    withheld_words = _join([f"{words} ({', '.join(f'`{n}`' for n in sorted(names))})"
                            for words, names in kinds.items()])
    return (
        f"The package is `anon.zip`, sha256 `{pkg.zip_sha256}`. It is the export of the tree "
        f"`{pkg.manifest['source_tree']}` (the `source_tree` of `MANIFEST.anon.json`) of the commit to which the tag "
        f"`{pkg.tag}` points; each of the {pkg.runs} runs of the export gave the same bytes. "
        f"It holds {c['files_in_bundle']} files: {c['repo']} from the repository (of the {c['tracked']} files the "
        f"commit tracks), {c['store']} registration files from the store (under `registration/`), and "
        f"{c['generated']} that the export writes ({', '.join(f'`{g}`' for g in generated)}). Of the "
        f"{c['exported']} exported files the table rewrote {c['rewritten']}; {c['text_unchanged']} text files are "
        f"unchanged and {c['binary_copied']} binary files{f' ({kinds_binary})' if binary else ''} are byte copies. The deferred set "
        f"(`DEFERRED_UNTIL_FREEZE` of the exporter: the WP17 wording registrations and the files under "
        f"`eval_v4/constraints/` that the exporter names with them), which was not read before the freeze, is in "
        f"the package: {len(deferred)} files, {store} of them from the store. Withheld: {len(withheld)} files under "
        f"`data/human/`, {withheld_words}; `MANIFEST.anon.json` lists them with their original sha256 only. "
        f"No file of `supplement/` is in the package.\n")


def package_rules(pkg: Package) -> str:
    """S11: the table's rules that occur in the package, in words, with their placeholder and count."""
    from analysis.export_anon import TABLE

    placeholder = {e.id: e.replacement for e in TABLE}
    hits = pkg.report["table_hits"]
    per_file: Counter[str] = Counter()
    for f in pkg.manifest["files"]:
        per_file.update(f["table_hits"])
    unknown = [i for i in hits if i not in REPLACEMENT_RULE_WORDS or i not in placeholder]
    if unknown:
        raise RenderError(f"rule ids without words in REPLACEMENT_RULE_WORDS: {unknown}")
    if dict(per_file) != dict(hits):
        raise RenderError("export-report.json table_hits are not the sum of MANIFEST.anon.json's per-file table_hits")
    out = ["| Rule | Replaced by | What it replaces | Replacements in the package |", "|---|---|---|---|"]
    out += [f"| {i} | `{placeholder[i]}` | {REPLACEMENT_RULE_WORDS[i]} | {hits[i]} |" for i in _ordered_ids(hits)]
    paths = pkg.report.get("path_table_hits")
    out += ["", "No file path was rewritten." if not paths else
            f"File paths were rewritten too: {', '.join(f'{k} ({v})' for k, v in sorted(paths.items()))}."]
    return "\n".join(out) + "\n"


def package_registration(pkg: Package) -> str:
    """S11, U152: the registration and constraint files the table rewrote, with their rule ids (never the words), and
    whether the registration's ``SHA256SUMS`` lists the original sha256."""
    deferred, other = rewritten_registration(pkg.manifest)
    outside = [p for p, _ids in deferred if not p.startswith("registration/")]
    if (len(outside) != 1 or not outside[0].startswith("eval_v4/constraints/")
            or any(not p.startswith("registration/WP17-") for p, _ids in deferred if p not in outside)):
        raise RenderError(f"S11 says the rewritten deferred files are WP17 registration files and a constraint file: "
                          f"{[p for p, _ids in deferred]}")
    for rows, allowed in ((deferred, U152_DEFERRED_RULES), (other, U152_OTHER_RULES)):
        beyond = sorted({i for _p, ids in rows for i in ids} - allowed)
        if beyond:
            raise RenderError(f"S11's sentence on the rewritten registration files does not cover the rules {beyond}")
    files = {f["path"]: f for f in pkg.manifest["files"]}
    unlisted: list[str] = []

    def listed(path: str) -> str:
        name = path.removeprefix("registration/")
        if path.startswith("registration/") and pkg.registration_sums.get(name) == files[path]["source_sha256"]:
            return "listed"
        if path.startswith("registration/") and name in pkg.registration_sums:
            raise RenderError(f"registration SHA256SUMS lists {name} with another sha256 than its source_sha256")
        unlisted.append(path)
        return "not listed"

    def table(rows: list[tuple[str, list[str]]]) -> list[str]:
        out = ["| File in the package | Rules | Original sha256 in `registration/SHA256SUMS` |", "|---|---|---|"]
        return out + [f"| `{p}` | {', '.join(ids)} | {listed(p)} |" for p, ids in rows]

    out = [f"The deferred set ({len(deferred)} files rewritten):", "", *table(deferred), "",
           f"The other registration files from the store ({len(other)} files rewritten):", "", *table(other), ""]
    if any(not (p.endswith("-DEVIATIONS.md") or not p.startswith("registration/")) for p in unlisted):
        raise RenderError(f"a rewritten registration file outside SHA256SUMS that S11 does not explain: {unlisted}")
    out.append("The files marked \"not listed\" are the DEVIATIONS files and the constraint file outside "
               "`registration/`: their original sha256 is not in the registration's `SHA256SUMS`; it is in "
               "`MANIFEST.anon.json` (`source_sha256`)." if unlisted else "Every original sha256 is listed.")
    return "\n".join(out) + "\n"


def _top_modules(modules: Sequence[str]) -> list[str]:
    return sorted(m for m in modules if not any(m.startswith(o + ".") for o in modules if o != m))


def package_tests(pkg: Package) -> str:
    """S11: the failing bundle tests by category, the excluded test file and the closure drops."""
    tests = pkg.tests
    names = [name for name, _ in TEST_CATEGORIES]
    if any(t["category"] not in names for t in tests.values()):
        raise RenderError("bundle-tests.json has a category S11 does not describe")
    if any(t["category"] == "replacement" for t in tests.values()):
        raise RenderError("bundle-tests.json has a replacement failure (the export should have stopped)")
    if any("reviewed: " not in t["rule"] or "stale pin" not in t["rule"].split("reviewed: ", 1)[1]
           for t in tests.values() if t["category"] == "reviewed"):
        raise RenderError("a reviewed failure that is not recorded as a stale pin")
    out = ["| Category | Failing nodes | Test files | What it means |", "|---|---|---|---|"]
    for name, words in TEST_CATEGORIES:
        nodes = [n for n, t in tests.items() if t["category"] == name]
        out.append(f"| {name} | {len(nodes)} | {len({n.split('::')[0] for n in nodes})} | {words} |")
    out += ["", f"All {len(tests)} failing nodes, of {len({n.split('::')[0] for n in tests})} test files, are listed "
                "in `tests/NEEDS_CAMERA_READY_DATA.txt`, one node id per line.", ""]
    excluded = pkg.report["excluded"]
    if len(excluded) != 1 or pkg.report["counts"].get("excluded_reviewed") != len(excluded):
        raise RenderError("S11 describes exactly one excluded test file")
    for path, why in excluded.items():
        m = _EXCLUDED_TZ.search(why)
        if not m or m.group("file") != path.rsplit("/", 1)[-1]:
            raise RenderError("an excluded test file whose reason S11 does not describe")
    out += [f"Left out: `{path}`. One of its tests passes a time zone by name, which the table rewrites to "
            "`<tz>`, so the zone cannot be loaded in the package; this is a failure of the replacement, not of "
            "the code, and the file's other tests were checked to pass on the package." for path in sorted(excluded)]
    drops = pkg.report["closure_drops"]
    if pkg.report["counts"]["closure_drops"] != len(drops):
        raise RenderError("export-report.json: the closure-drop count is not the list's")
    out += ["", "Dropped because they import modules that are not in the package: "
            + "; ".join(f"`{path}` (" + ", ".join(f"`{m}`" for m in _top_modules(mods)) + ")"
                        for path, mods in sorted(drops.items())) + "."]
    return "\n".join(out) + "\n"


def package_known_limit(pkg: Package) -> str:
    """S11, R369: how many nodes Lane A's list names, and their test files."""
    files = sorted({n.split("::")[0] for n in pkg.known_limit})
    return (f"The list names {len(pkg.known_limit)} nodes, in {', '.join(f'`{f}`' for f in files)}.\n")


def _first_line(tree: ast.AST, match: Callable[[ast.AST], bool]) -> int | None:
    lines = [n.lineno for n in ast.walk(tree) if hasattr(n, "lineno") and match(n)]
    return min(lines) if lines else None


def _make_all_steps(source: str) -> dict[str, int]:
    """The lines of the shipped ``analysis/make_all.py`` that S11 cites, in the order ``main`` runs them: the check of
    ``data/MANIFEST.json`` (``verify_manifest``), the call of ``_outputs`` (which reads ``study/out/items.csv``) and
    the read of the paper's source; refused when one is not found or they are in another order."""
    from analysis.tex_blocks import MAIN_TEX

    tree = ast.parse(source)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if "main" not in funcs or "_outputs" not in funcs:
        raise RenderError("analysis/make_all.py has no main or no _outputs")

    def call(name: str) -> Callable[[ast.AST], bool]:
        return lambda n: isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name

    def const(value: str) -> Callable[[ast.AST], bool]:
        return lambda n: isinstance(n, ast.Constant) and n.value == value

    main = funcs["main"]
    verify = _first_line(main, lambda n: call("verify_manifest")(n)
                         and any(const("data/MANIFEST.json")(c) for c in ast.walk(n)))
    steps = {"verify_manifest": verify, "_outputs": _first_line(main, call("_outputs")),
             "items.csv": _first_line(funcs["_outputs"], const("study/out/items.csv")),
             "main.tex": _first_line(main, lambda n: isinstance(n, ast.Name) and n.id == "MAIN_TEX")}
    if MAIN_TEX != "overleaf/main.tex" or None in steps.values():
        raise RenderError(f"analysis/make_all.py: a step S11 cites is not found: {steps}")
    if not steps["verify_manifest"] < steps["_outputs"] < steps["main.tex"]:
        raise RenderError(f"analysis/make_all.py: main does not check data/MANIFEST.json first: {steps}")
    return steps  # type: ignore[return-value]


def package_make_all(pkg: Package) -> str:
    """S11 (rerunning): ``analysis/make_all.py`` is shipped and stops first at its check of ``data/MANIFEST.json``
    (the files the package holds back and the rewritten files, counted here from the shipped manifest); it also reads
    ``study/out/items.csv`` and ``overleaf/main.tex``, which are not shipped; every failing node of its tests is a
    missing input (checked here; the sentence names no count of them)."""
    files = {f["path"]: f for f in pkg.manifest["files"]}
    nodes = [t for n, t in pkg.tests.items() if n.startswith("tests/test_make_all.py::")]
    if ("analysis/make_all.py" not in files or "overleaf/main.tex" in files or "study/out/items.csv" in files
            or not nodes or any(t["category"] != "missing-input" for t in nodes)):
        raise RenderError("S11's sentence on make_all does not hold for this package")
    steps = _make_all_steps(pkg.make_all_source)
    listed = pkg.data_manifest
    absent = sorted(k for k in listed if k not in files)
    changed = sorted(k for k in listed if k in files and files[k]["sha256"] != listed[k]["sha256"])
    if not absent or not changed:
        raise RenderError(f"data/MANIFEST.json: S11 says it lists files held back ({len(absent)}) and rewritten "
                          f"files ({len(changed)})")
    if any(not files[k]["table_hits"] or files[k]["source_sha256"] != listed[k]["sha256"] for k in changed):
        raise RenderError("data/MANIFEST.json lists a shipped file with a sha256 that is not its original bytes'")
    unlisted = [p for p in files if p.startswith("data/") and p.split("/")[1] not in ("MANIFEST.json", "derived")
                and p not in listed]
    if unlisted:
        raise RenderError(f"the package ships data files that data/MANIFEST.json does not list: {unlisted[:3]}")
    withheld = {w["source_path"] for w in pkg.manifest["withheld"]} & set(absent)
    among = f" (the {len(withheld)} withheld files of `data/human/` among them)" if withheld else ""
    return (f"`analysis/make_all.py`, which regenerates `data/derived/` and the paper's generated blocks, is in the "
            f"package but does not run there. Its `main` first checks the files under `data/` against "
            f"`data/MANIFEST.json` (`verify_manifest`, line {steps['verify_manifest']} of the shipped file) and stops "
            f"if any is missing or differs: that manifest lists {len(absent)} files that are not in the package"
            f"{among}, and for {len(changed)} files the table rewrote it gives the sha256 of the original bytes. "
            f"After that check `main` also reads inputs that are not shipped, among them `study/out/items.csv` "
            f"(in `_outputs`, line {steps['items.csv']}, which `main` calls on line {steps['_outputs']}) and, last, "
            f"the paper's source `overleaf/main.tex` (line {steps['main.tex']}). The failing nodes of "
            f"`tests/test_make_all.py` are all missing-input.\n")


# S11's generated parts ({{generated:NAME}}), each from the checked copy of the export.
PACKAGE_PARTS: Final[dict[str, Callable[[Package], str]]] = {
    "package-contents": package_contents,
    "package-rules": package_rules,
    "package-registration": package_registration,
    "package-make-all": package_make_all,
    "package-tests": package_tests,
    "package-known-limit": package_known_limit,
}


# ---------------------------------------------------------------------------------------------------------------------
# The build


@dataclass
class BuildReport:
    pending: dict[str, list[str]] = field(default_factory=dict)
    placeholders: dict[str, list[str]] = field(default_factory=dict)  # section -> "label: text"
    extracted: dict[str, list[str]] = field(default_factory=dict)  # section -> "key: value"
    tables: dict[str, list[str]] = field(default_factory=dict)
    macros: dict[str, int] = field(default_factory=dict)
    replacements: dict[str, int] = field(default_factory=dict)
    scan_hits: list[str] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)
    sha_pins: dict[str, str] = field(default_factory=dict)  # typed sha prefix -> the file it was checked against
    pdf_status: str = "not built"
    check_paper: list[str] = field(default_factory=list)
    pdf_scan_hits: list[str] = field(default_factory=list)
    tex_warnings: list[str] = field(default_factory=list)

    def clean(self) -> bool:
        return not (self.scan_hits or self.check_paper or self.pdf_scan_hits)


def pending_names() -> frozenset[str]:
    """Every macro name whose value comes with the 12/01 import."""
    from analysis.paper_numbers import TTHREE_POST_NUMBERS, WP10_EXPERT_MACRO_NAMES

    return frozenset(WP10_EXPERT_MACRO_NAMES) | {n.name for n in TTHREE_POST_NUMBERS}


def context(root: Path, store: Path, letters: Path | None = LETTERS_DEFAULT) -> Context:
    pending = pending_names()
    embedded: dict[str, str] = {}
    for section in SKELETON:
        if section.file and (SRC_DIR / section.file).is_file():
            text = (SRC_DIR / section.file).read_text(encoding="utf-8")
            for m in re.finditer(r"\{\{table:([^{}|]+)(?:\|[^{}]*)?\}\}", text):
                embedded.setdefault(m.group(1), section.id)
    return Context(
        macros=parse_macros(numbers_block(root)),
        pending=pending,
        pending_tables=PENDING_TABLES,
        review=json.loads((root / REVIEW_JSON).read_text(encoding="utf-8")),
        pilot=json.loads((root / PILOT_JSON).read_text(encoding="utf-8")),
        tables=split_tables((root / TABLES_MD).read_text(encoding="utf-8")),
        docs={k: (root / v).read_text(encoding="utf-8") for k, v in DOCS.items()},
        sources=SOURCES,
        store=store,
        repo=root,
        letters=letters,
        embedded=embedded,
    )


def render_all(ctx: Context, report: BuildReport) -> str:
    parts = []
    for section in SKELETON:
        if section.file is None:
            continue
        res = render_section((SRC_DIR / section.file).read_text(encoding="utf-8"), ctx, section.id)
        parts.append(res.markdown)
        if res.pending:
            report.pending[section.id] = res.pending
        if res.placeholders:
            report.placeholders[section.id] = res.placeholders
        if res.extracted:
            report.extracted[section.id] = res.extracted
        if res.tables:
            report.tables[section.id] = res.tables
        report.macros[section.id] = len(res.macros)
    report.sources = {k: v for k, v in sorted(ctx.used_sources.items())}
    return "\n".join(parts)


def _anonymise(md: str, report: BuildReport) -> str:
    from analysis.export_anon import TABLE, apply_table

    text, hits = apply_table(md, TABLE)
    if apply_table(text, TABLE)[0] != text:
        raise RenderError("the A38 table is not idempotent on the supplement")
    report.replacements = dict(sorted(hits.items()))
    return text


def _scan_md(path: Path, root: Path) -> list[str]:
    from analysis.export_anon import scan_rules, scan_text_file

    rules = scan_rules(root / DENYLIST)
    return [h.line() for h in scan_text_file(path.name, path.read_bytes(), rules)]


def _pdf(out: Path, root: Path, report: BuildReport) -> None:
    tectonic = shutil.which("tectonic")
    if tectonic is None:
        report.pdf_status = "not built: no tectonic on PATH"
        return
    env = {**os.environ, "SOURCE_DATE_EPOCH": "0"}
    proc = subprocess.run(["nice", "-n", "19", tectonic, "-Z", "deterministic-mode", "--outdir", str(out),
                           str(out / "SUPPLEMENT.tex")], capture_output=True, text=True, env=env, check=False)
    report.tex_warnings = sorted({ln.strip() for ln in proc.stderr.splitlines()
                                  if "Missing character" in ln or ln.startswith("error")})
    pdf = out / "SUPPLEMENT.pdf"
    if proc.returncode != 0 or not pdf.is_file():
        report.pdf_status = f"tectonic failed (exit {proc.returncode}): {proc.stderr.strip()[-400:]}"
        return
    from analysis.check_paper import find_identifying_tokens, find_title_problems, page_count
    from analysis.export_anon import scan_pdf, scan_rules

    tex = [out / "SUPPLEMENT.tex"]
    report.check_paper = find_identifying_tokens(tex, pdf, root / DENYLIST) + find_title_problems(tex, pdf)
    report.pdf_scan_hits = [h.line() for h in scan_pdf(pdf.name, pdf.read_bytes(), scan_rules(root / DENYLIST))]
    report.pdf_status = f"built: {page_count(pdf)} pages, sha256 {hashlib.sha256(pdf.read_bytes()).hexdigest()}"


def _placeholders_md(report: BuildReport) -> str:
    out = ["## Other placeholders (text without a source yet, {{placeholder:...}})", ""]
    out += [f"- {s}: [{p}]" for s, items in report.placeholders.items() for p in items] or ["- none"]
    return "\n".join(out) + "\n"


def _report_md(report: BuildReport, root: Path) -> str:
    def sha(rel: str) -> str:
        return hashlib.sha256((root / rel).read_bytes()).hexdigest()

    out = ["# Supplement build report (generated by supplement/render.py; do not edit)", "",
           f"- inputs: `{REVIEW_JSON}` {sha(REVIEW_JSON)}, `{PILOT_JSON}` {sha(PILOT_JSON)}, `{TABLES_MD}` {sha(TABLES_MD)}, numbers block of "
           f"`overleaf/main.tex` {hashlib.sha256(numbers_block(root).encode('utf-8')).hexdigest()}",
           f"- 12/01 import present: {'yes' if imported(json.loads((root / REVIEW_JSON).read_text(encoding='utf-8'))) else 'no'}",
           *import_warnings(json.loads((root / REVIEW_JSON).read_text(encoding="utf-8"))),
           "", "## Placeholders available after 12/01 or the WP10 import", ""]
    total = 0
    for section, names in report.pending.items():
        counts = Counter(names)
        total += len(names)
        out.append(f"- {section} ({len(names)}): " + ", ".join(f"`{n}`" + (f" x{c}" if c > 1 else "")
                                                               for n, c in counts.items()))
    out += ["", f"Total placeholders: {total}."]
    out += ["", *_placeholders_md(report).rstrip("\n").splitlines()]
    out += ["", "## Values extracted from pinned sources ({{extract:...}})", ""]
    out += [f"- {s}: {item} ({EXTRACTS[item.split(':')[0]].source}, §{EXTRACTS[item.split(':')[0]].section})"
            for s, items in report.extracted.items() for item in items] or ["- none"]
    out += ["", "## Repo tables and docs embedded", ""]
    out += [f"- {s}: " + ", ".join(t for t in names) for s, names in report.tables.items()]
    out += ["", "## Macro references per section", ""]
    out += [f"- {s}: {n}" for s, n in report.macros.items()]
    out += ["", "## Pinned sources read", ""]
    out += [f"- `{name}`: {SOURCES[name].what}; sha256 {SOURCES[name].sha256}"
            + (f" (first {SOURCES[name].through_line} lines)" if SOURCES[name].through_line else "")
            for name in report.sources]
    out += ["", "## Typed sha prefixes checked against their files (SHA_PREFIXES)", ""]
    out += [f"- {prefix}...: {name}" for prefix, name in report.sha_pins.items()] or ["- none"]
    out += ["", "## A38 replacements applied to SUPPLEMENT.md (entry id: count)", ""]
    out += [f"- {k}: {v}" for k, v in report.replacements.items()] or ["- none"]
    out += ["", "## Anonymity scan of SUPPLEMENT.md (analysis.export_anon scan_text_file)", ""]
    out += [f"- {h}" for h in report.scan_hits] or ["- clean"]
    return "\n".join(out) + "\n"


def _pdf_report(report: BuildReport) -> str:
    out = ["# Supplement PDF check (generated by supplement/render.py; do not edit)", "", f"- PDF: {report.pdf_status}",
           "", "## analysis.check_paper (denylist incl. pdf: rules; title)", ""]
    out += [f"- {p}" for p in report.check_paper] or ["- clean"]
    out += ["", "## analysis.export_anon scan_pdf", ""]
    out += [f"- {h}" for h in report.pdf_scan_hits] or ["- clean"]
    out += ["", "## tectonic warnings (missing characters, errors)", ""]
    out += [f"- {w}" for w in report.tex_warnings] or ["- none"]
    return "\n".join(out) + "\n"


def build(root: Path = REPO_ROOT, store: Path = STORE_DEFAULT, out: Path = OUT_DEFAULT, pdf: bool = True,
          letters: Path | None = LETTERS_DEFAULT) -> BuildReport:
    report = BuildReport()
    ctx = context(root, store, letters)
    report.sha_pins = verify_sha_pins(ctx)
    md = _anonymise(render_all(ctx, report), report)
    out.mkdir(parents=True, exist_ok=True)
    (out / "SUPPLEMENT.md").write_text(md, encoding="utf-8")
    report.scan_hits = _scan_md(out / "SUPPLEMENT.md", root)
    (out / "SUPPLEMENT.tex").write_text(tex_document(md), encoding="utf-8")
    (out / "BUILD-REPORT.md").write_text(_report_md(report, root), encoding="utf-8")
    if pdf:
        _pdf(out, root, report)
    else:
        report.pdf_status = "not built: --no-pdf"
    (out / "PDF-CHECK.md").write_text(_pdf_report(report), encoding="utf-8")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT_DEFAULT)
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT, help="the evidence store's root")
    parser.add_argument("--letters", type=Path, default=LETTERS_DEFAULT, help="the copy of the WP10 letters")
    parser.add_argument("--no-pdf", action="store_true")
    args = parser.parse_args(argv)
    report = build(REPO_ROOT, args.store, args.out, pdf=not args.no_pdf, letters=args.letters)
    total = sum(len(v) for v in report.pending.values())
    others = sum(len(v) for v in report.placeholders.values())
    print(f"SUPPLEMENT.md: {total} placeholders (12/01), {others} other placeholders; scan "
          f"{'clean' if not report.scan_hits else report.scan_hits}")
    print(f"PDF: {report.pdf_status}")
    for line in report.check_paper + report.pdf_scan_hits + report.tex_warnings:
        print(line)
    return 0 if report.clean() else 1


if __name__ == "__main__":
    sys.exit(main())
