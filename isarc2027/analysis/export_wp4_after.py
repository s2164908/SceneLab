"""One-off exporter (A13): Lane E's WP4 "after the fix" into ``data/v4/wp4_after/``.

WP4 "after the fix" (registration ``WP4-after.md``, frozen, ``REGISTRATION_SHA256``): the same 70 archived PASS
candidates as WP4 "before the fix", each rebuilt from its archived job and run 10 times on the two frozen runtimes
with Lane C's scene-file-order fix (``scene_file_order`` = ``canonical-v1``) cherry-picked onto them, and the
before/after comparison of registration section 6. Lane E ran it into ``/mnt/cold/scenelab-isarc27/v4/wp4-after``.

Byte copies (sha256 pinned below) into ``data/v4/wp4_after/``: ``summary.json`` (Lane E's ``tools/summarize.py``),
``compare.json`` (``tools/compare.py``: the before/after comparison, with the per-arm hashes of every counted
before launch), ``launches.csv`` (one row per attempt) and ``manifest-after.json`` (the sample and the plan; its
candidates are those of the before manifest).

Checked, not copied, each sha256 pinned and recorded in the MANIFEST entries: ``run_info.json``, the two tools,
``DONE-REPORT.md`` (Lane E's report of the batch), the registration and the before registration, and C0's
"default equals v3" report (``v4/c0/default-equals-v3.md``, WP4-after.md 3.3: applying the after-the-fix rates to
v4 runs also needs it). Two append-only files are not pinned; their sha256 at the time of the export is recorded:
``registration/WP4-after-DEVIATIONS.md`` (must name the registration by its sha256 and hold C1 to
``DEVIATIONS_THROUGH``) and ``wp4-after/EXECUTION-NOTE-E-C0.md`` (Lane E's note of where C0 came from; must name the
C0 report by its pinned sha256).

The files must agree with each other before anything is written: the summary's ``manifest_sha256``, ``compare.json``'s
``inputs`` and ``run_info.json`` name the copies (and the before copies) by their sha256; ``run_info.json`` names the
registration, the manifest and both tools; the manifest names the registration and the before manifest.

Not part of ``make_all`` (``analysis/wp4_after.py`` recomputes every number from the copies and the before files).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Final, NamedTuple

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_v4_rebuilds import WP4_LAUNCHES_SHA256 as BEFORE_LAUNCHES_SHA256
from analysis.export_v4_rebuilds import WP4_MANIFEST_SHA256 as BEFORE_MANIFEST_SHA256
from analysis.export_v4_rebuilds import WP4_REGISTRATION_SHA256 as BEFORE_REGISTRATION_SHA256
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
V4_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4")

SUMMARY_SHA256: Final = "854413e18826e968d57338b406cd5407711e1a24d7470c429ae17abdee6b4a41"
COMPARE_SHA256: Final = "dd14fef275551a699f9d470d0794eab4bae7fa767944b3735cad80b7e332faa0"
LAUNCHES_SHA256: Final = "017e9cde14cc9ec1bf86882301a875056392c93fc630aa2f46da2b3bee7f53b4"
MANIFEST_SHA256: Final = "83873a6a1d467ba4b269e2295c01e1a625748733175e15b64bfa6b7fa418f860"
RUN_INFO_SHA256: Final = "0bc00c0be5bb9b75b86b3171cae53e1a160096f190f7ada4edb17273de133df1"
SUMMARIZER_SHA256: Final = "8365f5c7f8bcd8541695782340148e670f232de53133a002c69e2976f4cf1596"
COMPARE_TOOL_SHA256: Final = "0314aac6143f291b75bde8acb918b84081f7ec78b3fd9f4d5bfbf5b014430640"
DONE_REPORT_SHA256: Final = "5c4b11221314c221c9afca02ffa3407fdabbcc2c14cf2a88dc08646b7111a247"
REGISTRATION_SHA256: Final = "bf8bffde901874d1f0f6a0056d2cb6e69e79aa434b85a4ec473b9d60a7ecb0af"
C0_REPORT_SHA256: Final = "2ee62330552be3f19367c2b25635f3a7cb8b920af9e25c17e9b469c96654b176"

DEVIATIONS_FILE: Final = "registration/WP4-after-DEVIATIONS.md"
DEVIATIONS_THROUGH: Final = "C3"
C0_NOTE_FILE: Final = "wp4-after/EXECUTION-NOTE-E-C0.md"
SUMMARY_SCHEMA: Final = "isarc27-wp4-after-summary/v1"
COMPARE_SCHEMA: Final = "isarc27-wp4-compare/v1"
MANIFEST_SCHEMA: Final = "isarc27-wp4-after-manifest/v1"
REF: Final = "Lane E WP4 after-the-fix rebuilds and the before/after comparison (WP4-after.md)"
OUTPUT_DIR: Final = "data/v4/wp4_after"


class Copy(NamedTuple):
    """One byte copy: the file under ``--v4-dir``, its pinned sha256 name, its name in ``OUTPUT_DIR``."""

    source: str
    pin: str
    name: str


COPIES: Final = (
    Copy("wp4-after/summary.json", "SUMMARY_SHA256", "summary.json"),
    Copy("wp4-after/compare.json", "COMPARE_SHA256", "compare.json"),
    Copy("wp4-after/launches.csv", "LAUNCHES_SHA256", "launches.csv"),
    Copy("wp4-after/manifest-after.json", "MANIFEST_SHA256", "manifest-after.json"),
)
# Checked, not copied: (file under --v4-dir, pin name, MANIFEST field).
CHECKED: Final = (
    ("wp4-after/run_info.json", "RUN_INFO_SHA256", "run_info_sha256"),
    ("wp4-after/tools/summarize.py", "SUMMARIZER_SHA256", "summarizer_sha256"),
    ("wp4-after/tools/compare.py", "COMPARE_TOOL_SHA256", "compare_tool_sha256"),
    ("wp4-after/DONE-REPORT.md", "DONE_REPORT_SHA256", "done_report_sha256"),
    ("registration/WP4-after.md", "REGISTRATION_SHA256", "registration_sha256"),
    ("registration/WP4-before.md", "BEFORE_REGISTRATION_SHA256", "before_registration_sha256"),
    ("c0/default-equals-v3.md", "C0_REPORT_SHA256", "c0_report_sha256"),
)
_HEADING: Final = re.compile(r"^## (C\d+)[：:]", re.MULTILINE)


class ExportError(ValueError):
    """The cold store does not hold the pinned WP4-after files, or they do not agree with each other."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _checked(path: Path, sha256: str) -> bytes:
    """The bytes of ``path``, which must have the pinned ``sha256``."""
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return data


def _json(raw: bytes, name: str) -> dict:
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{name}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{name}: not a JSON object")
    return doc


def _field(doc: dict, name: str, *path: str) -> object:
    node: object = doc
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise ExportError(f"{name}: no {'.'.join(path)!r}")
        node = node[key]
    return node


def check_consistency(files: dict[str, bytes], run_info: bytes) -> None:
    """The copies (``files``, by ``Copy.source``) and ``run_info.json`` agree with each other and with the pins."""
    summary = _json(files["wp4-after/summary.json"], "summary.json")
    compare = _json(files["wp4-after/compare.json"], "compare.json")
    manifest = _json(files["wp4-after/manifest-after.json"], "manifest-after.json")
    info = _json(run_info, "run_info.json")
    launches_sha = _sha256(files["wp4-after/launches.csv"])
    manifest_sha = _sha256(files["wp4-after/manifest-after.json"])
    expected = (
        ("summary.json", summary, ("schema",), SUMMARY_SCHEMA),
        ("summary.json", summary, ("manifest_sha256",), manifest_sha),
        ("compare.json", compare, ("schema",), COMPARE_SCHEMA),
        ("compare.json", compare, ("inputs", "after_launches_csv"), launches_sha),
        ("compare.json", compare, ("inputs", "after_manifest"), manifest_sha),
        ("compare.json", compare, ("inputs", "before_launches_csv"), BEFORE_LAUNCHES_SHA256),
        ("compare.json", compare, ("inputs", "before_manifest"), BEFORE_MANIFEST_SHA256),
        ("manifest-after.json", manifest, ("schema",), MANIFEST_SCHEMA),
        ("manifest-after.json", manifest, ("registration", "sha256"), REGISTRATION_SHA256),
        ("manifest-after.json", manifest, ("before_manifest_sha256",), BEFORE_MANIFEST_SHA256),
        ("run_info.json", info, ("registration_sha256",), REGISTRATION_SHA256),
        ("run_info.json", info, ("manifest_after_sha256",), manifest_sha),
        ("run_info.json", info, ("before_manifest_sha256",), BEFORE_MANIFEST_SHA256),
        ("run_info.json", info, ("tools_sha256", "tools/summarize.py"), SUMMARIZER_SHA256),
        ("run_info.json", info, ("tools_sha256", "tools/compare.py"), COMPARE_TOOL_SHA256),
    )
    for name, doc, path, want in expected:
        got = _field(doc, name, *path)
        if got != want:
            raise ExportError(f"{name}: {'.'.join(path)} is {got!r}, not {want}")


def check_deviations(raw: bytes) -> str:
    """``WP4-after-DEVIATIONS.md`` names the registration by its pinned sha256 and its entries are C1, C2, ... up to
    at least ``DEVIATIONS_THROUGH`` in order; the last entry's name."""
    text = raw.decode("utf-8", errors="replace")
    if REGISTRATION_SHA256 not in text:
        raise ExportError(f"{DEVIATIONS_FILE}: does not name the registration by its pinned sha256")
    names = _HEADING.findall(text)
    if names != [f"C{i}" for i in range(1, len(names) + 1)]:
        raise ExportError(f"{DEVIATIONS_FILE}: the entries are {names}, not C1, C2, ... in order")
    if len(names) < int(DEVIATIONS_THROUGH[1:]):
        raise ExportError(f"{DEVIATIONS_FILE}: the entries stop at {names[-1] if names else 'none'}, before "
                          f"{DEVIATIONS_THROUGH}")
    return names[-1]


def check_c0_note(raw: bytes) -> None:
    """Lane E's C0 note names the C0 report by its pinned sha256."""
    if C0_REPORT_SHA256 not in raw.decode("utf-8", errors="replace"):
        raise ExportError(f"{C0_NOTE_FILE}: does not name the C0 report by its pinned sha256")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--v4-dir", type=Path, default=V4_DIR_DEFAULT)
    args = parser.parse_args(argv)
    pins = globals()
    try:
        copies = {c.source: _checked(args.v4_dir / c.source, pins[c.pin]) for c in COPIES}
        checked = {field: _checked(args.v4_dir / source, pins[pin]) for source, pin, field in CHECKED}
        check_consistency(copies, checked["run_info_sha256"])
        deviations = _read(args.v4_dir / DEVIATIONS_FILE)
        through = check_deviations(deviations)
        note = _read(args.v4_dir / C0_NOTE_FILE)
        check_c0_note(note)
    except (ExportError, OSError, ValueError) as error:
        print(f"export_wp4_after: {error!r}", file=sys.stderr)
        return 1
    extra = {
        **{field: pins[pin] for _, pin, field in CHECKED},
        "deviations_sha256": _sha256(deviations),  # append-only: the version at the time of the export
        "deviations_through": through,
        "c0_note_sha256": _sha256(note),  # append-only: the version at the time of the export
        "before_launches_sha256": BEFORE_LAUNCHES_SHA256,
        "before_manifest_sha256": BEFORE_MANIFEST_SHA256,
    }
    manifest = args.root / "data/MANIFEST.json"
    for copy in COPIES:
        path = args.root / OUTPUT_DIR / copy.name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(copies[copy.source])
        add_entry(manifest, path, repo=REPO_SLUG, ref=REF, original_path=str(args.v4_dir / copy.source), extra=extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
