"""One-off exporter: Lane E's two finished rebuild experiments into ``data/v4/``.

* WP4 "before the fix" (``WP4-before.md``): each of the 70 archived PASS candidates rebuilt from its archived job and run
  10 times on the frozen runtime; how often the verdict agrees with the archive. Into ``data/v4/wp4_before/``.
* WP7 rollback (``WP7-v1.md`` section 3): four conditions R1-R4, the selected (evolved) candidate with the listed
  fields rolled back to generation 0 and rebuilt 10 times; the control is the same candidate's counted WP4 launches.
  Into ``data/v4/wp7_rollback/``.

Byte copies of ``summary.json``, ``launches.csv`` and ``manifest.json`` of each experiment (their directories under
``--v4-dir``, ``/mnt/cold/scenelab-isarc27/v4``), each refused unless its sha256 is the pinned one. Seven more files are
not copied; their sha256 are checked and recorded in the MANIFEST entries: both summarizers (``tools/summarize.py``,
``tools/summarize_wp7.py``, the code that made the summaries), both ``run_info.json``, the two registrations
(``registration/WP4-before.md``, ``registration/WP7-v1.md``) and the post hoc script below. The files must agree with
each other before anything is written: the WP4 summary's ``manifest_sha256`` is the WP4 manifest's sha256; the WP7
summary's ``wp4_summary_sha256`` is the WP4 summary's and its ``registration_sha256`` (and the WP7 manifest's) is
``WP7-v1.md``'s.

Post hoc (WP4-before-DEVIATIONS.md D1, PM R138): Lane E's per-arm trajectory hashes of the 700 counted WP4 launches,
``wp4-before-posthoc/wp4_before_arm_hashes.csv`` (``WP4_ARM_HASHES_SHA256``), is a seventh byte copy, to
``data/v4/wp4_before/arm_hashes.csv``. The script that made it (``wp4-before-posthoc/export_arm_hashes.py``,
``WP4_ARM_EXPORTER_SHA256``) is the seventh checked file; the MANIFEST entry of the CSV records its sha256, the WP4
registration's and the sha256 of ``registration/WP4-before-DEVIATIONS.md`` at the time of the export (an append-only
file, so not pinned), which must name the CSV and the script by their pinned sha256. The other MANIFEST entries are
unchanged.

Not part of ``make_all`` (which recomputes every number from the copies, ``analysis/rebuilds_v4.py``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Final, NamedTuple

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
V4_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4")

WP4_SUMMARY_SHA256: Final = "33fa998781e37407cd9084921eaba9372c79fe082d02afa625bca0bf9dadf223"
WP4_LAUNCHES_SHA256: Final = "0b53785b1848f79861c7bdd6fbd4be2db593b726bb450c6d7083d4dd4d659f46"
WP4_MANIFEST_SHA256: Final = "d7d3a7fcd92edd4b9d24a9e1eafde0dba7b9e4bd99c9cc092e413adfb126114b"
WP7_SUMMARY_SHA256: Final = "0f4500ef0c482ee6688b23061b815e2a6ee5117e9d00ea60b85971363a03952f"
WP7_LAUNCHES_SHA256: Final = "fa026e043f498f42a1f1eabe23a15811c4faa0e1952b5bd8bafc5294739f16e5"
WP7_MANIFEST_SHA256: Final = "651d9285610f970d0737ea5e5df740c30aace674c425bd06b44b4cb655dff800"
WP4_SUMMARIZER_SHA256: Final = "27c5302a8477dadeaf2578792688ed23dbbd5e3109bb3f5a09e03e9108eb4651"
WP7_SUMMARIZER_SHA256: Final = "8aee94edf78bcd7e140fb369174546ec6076c582fa545a45bc1fa34b6310e768"
WP4_RUN_INFO_SHA256: Final = "1802983b522b01361140a0b6b60c6c33fd4a8e83f3a8e56d167cd1fa7d3c6595"
WP7_RUN_INFO_SHA256: Final = "abeac5e7ac5e36117ae7db011612adc125a7c82ef29c39cbef188c563f53145f"
WP4_ARM_HASHES_SHA256: Final = "5a46f56fe8f850a7650a72b7a717f1cc23d91a29fb43ac76b787af9c9e05bd25"
WP4_ARM_EXPORTER_SHA256: Final = "101e1902cf5010b424ecd977811a6c0c96675ca4fd492a30ec2d30a694ab0f2a"
WP4_REGISTRATION_SHA256: Final = "61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70"
WP7_REGISTRATION_SHA256: Final = "f97ac4692413172120072a2db1a7fd2b79d1d99ce68f892904f9374a0a347571"

WP4_REF: Final = "Lane E WP4 before-the-fix rebuilds (WP4-before.md)"
WP7_REF: Final = "Lane E WP7 rollback rebuilds (WP7-v1.md section 3)"
WP4_ARMS_REF: Final = "Lane E WP4 before-the-fix per-arm hashes, post hoc (WP4-before-DEVIATIONS.md D1, PM R138)"
DEVIATIONS_FILE: Final = "registration/WP4-before-DEVIATIONS.md"
OUTPUT_DIR: Final = "data/v4"


class Copy(NamedTuple):
    """One byte copy: the file under ``--v4-dir``, its pinned sha256 name, its place in the repository."""

    source: str
    pin: str
    destination: str
    ref: str
    experiment: str


COPIES: Final = (
    Copy("wp4-before/summary.json", "WP4_SUMMARY_SHA256", f"{OUTPUT_DIR}/wp4_before/summary.json", WP4_REF, "wp4"),
    Copy("wp4-before/launches.csv", "WP4_LAUNCHES_SHA256", f"{OUTPUT_DIR}/wp4_before/launches.csv", WP4_REF, "wp4"),
    Copy("wp4-before/manifest.json", "WP4_MANIFEST_SHA256", f"{OUTPUT_DIR}/wp4_before/manifest.json", WP4_REF, "wp4"),
    Copy("wp7-rollback/summary.json", "WP7_SUMMARY_SHA256", f"{OUTPUT_DIR}/wp7_rollback/summary.json", WP7_REF, "wp7"),
    Copy("wp7-rollback/launches.csv", "WP7_LAUNCHES_SHA256", f"{OUTPUT_DIR}/wp7_rollback/launches.csv", WP7_REF, "wp7"),
    Copy("wp7-rollback/manifest.json", "WP7_MANIFEST_SHA256", f"{OUTPUT_DIR}/wp7_rollback/manifest.json", WP7_REF, "wp7"),
    Copy(
        "wp4-before-posthoc/wp4_before_arm_hashes.csv", "WP4_ARM_HASHES_SHA256",
        f"{OUTPUT_DIR}/wp4_before/arm_hashes.csv", WP4_ARMS_REF, "wp4_arms",
    ),
)
# Checked, not copied: (file under --v4-dir, pin name).
CHECKED: Final = (
    ("wp4-before/tools/summarize.py", "WP4_SUMMARIZER_SHA256"),
    ("wp7-rollback/tools/summarize_wp7.py", "WP7_SUMMARIZER_SHA256"),
    ("wp4-before/run_info.json", "WP4_RUN_INFO_SHA256"),
    ("wp7-rollback/run_info.json", "WP7_RUN_INFO_SHA256"),
    ("wp4-before-posthoc/export_arm_hashes.py", "WP4_ARM_EXPORTER_SHA256"),
    ("registration/WP4-before.md", "WP4_REGISTRATION_SHA256"),
    ("registration/WP7-v1.md", "WP7_REGISTRATION_SHA256"),
)


class ExportError(ValueError):
    """The cold store does not hold the pinned rebuild files, or they do not agree with each other."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked(path: Path, sha256: str) -> bytes:
    """The bytes of ``path``, which must have the pinned ``sha256``."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return data


def _json_field(raw: bytes, name: str, field: str) -> object:
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{name}: not JSON ({error})") from None
    if not isinstance(doc, dict) or field not in doc:
        raise ExportError(f"{name}: no {field!r}")
    return doc[field]


def check_consistency(files: dict[str, bytes]) -> None:
    """The copies agree with each other (``files``: the six copies by ``Copy.source``)."""
    wp4_manifest, wp4_summary = files["wp4-before/manifest.json"], files["wp4-before/summary.json"]
    wp7_manifest, wp7_summary = files["wp7-rollback/manifest.json"], files["wp7-rollback/summary.json"]
    expected = (
        ("wp4-before/summary.json", "manifest_sha256", wp4_summary, _sha256(wp4_manifest)),
        ("wp7-rollback/summary.json", "wp4_summary_sha256", wp7_summary, _sha256(wp4_summary)),
        ("wp7-rollback/summary.json", "registration_sha256", wp7_summary, WP7_REGISTRATION_SHA256),
        ("wp7-rollback/manifest.json", "registration_sha256", wp7_manifest, WP7_REGISTRATION_SHA256),
    )
    for name, field, raw, want in expected:
        got = _json_field(raw, name, field)
        if got != want:
            raise ExportError(f"{name}: {field} is {got!r}, not {want}")


def check_deviations(raw: bytes) -> None:
    """``WP4-before-DEVIATIONS.md`` names the WP4 registration, the arm-hash CSV and its script by their pinned sha256."""
    text = raw.decode("utf-8", errors="replace")
    for what, sha256 in (
        ("the WP4 registration", WP4_REGISTRATION_SHA256),
        ("the arm-hash script", WP4_ARM_EXPORTER_SHA256),
        ("the arm-hash CSV", WP4_ARM_HASHES_SHA256),
    ):
        if sha256 not in text:
            raise ExportError(f"{DEVIATIONS_FILE}: does not name {what} by its pinned sha256 {sha256}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--v4-dir", type=Path, default=V4_DIR_DEFAULT)
    args = parser.parse_args(argv)
    pins = globals()
    try:
        copies = {c.source: _checked(args.v4_dir / c.source, pins[c.pin]) for c in COPIES}
        for source, pin in CHECKED:
            _checked(args.v4_dir / source, pins[pin])
        check_consistency(copies)
        try:
            deviations = (args.v4_dir / DEVIATIONS_FILE).read_bytes()
        except OSError:
            raise ExportError(f"cannot read {args.v4_dir / DEVIATIONS_FILE}") from None
        check_deviations(deviations)
    except (ExportError, OSError, ValueError) as error:
        print(f"export_v4_rebuilds: {error!r}", file=sys.stderr)
        return 1
    extra = {
        "wp4": {
            "registration_sha256": WP4_REGISTRATION_SHA256,
            "summarizer_sha256": WP4_SUMMARIZER_SHA256,
            "run_info_sha256": WP4_RUN_INFO_SHA256,
        },
        "wp7": {
            "registration_sha256": WP7_REGISTRATION_SHA256,
            "summarizer_sha256": WP7_SUMMARIZER_SHA256,
            "run_info_sha256": WP7_RUN_INFO_SHA256,
            "wp4_summary_sha256": WP4_SUMMARY_SHA256,
        },
        "wp4_arms": {
            "registration_sha256": WP4_REGISTRATION_SHA256,
            "arm_exporter_sha256": WP4_ARM_EXPORTER_SHA256,
            "deviations_sha256": _sha256(deviations),
        },
    }
    manifest = args.root / "data/MANIFEST.json"
    for copy in COPIES:
        path = args.root / copy.destination
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(copies[copy.source])
        add_entry(
            manifest, path, repo=REPO_SLUG, ref=copy.ref, original_path=str(args.v4_dir / copy.source),
            extra=extra[copy.experiment],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
