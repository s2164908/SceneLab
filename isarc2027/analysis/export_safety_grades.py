"""One-off exporter: Lane G's safety grades of every existing capability 5-9 and site arm into
``data/safety_v1/``.

Byte copies of three files of ``/mnt/cold/scenelab-isarc27/safety-review`` (``--review-dir``):

* ``grades.json`` (sha256 ``GRADES_SHA256``): the keys ``inputs``, ``summary`` and ``rows`` (``ROWS`` rows,
  each with a group, arm, run id and a grade in ``GRADES``; the 52 vehicle rows of
  capabilities 8 and 9 also have ``reasons``, a list of rule codes, the 33 rows of capabilities 5-7 none). The per-(group, grade)
  counts recomputed from the rows must equal ``summary`` and every run id must be a Stage 3.1 or site
  record of this repository.
* ``safety_params.json`` (sha256 ``PARAMS_SHA256``): the thresholds of the written safety envelope.
* ``envelope_check.json`` (sha256 ``ENVELOPE_SHA256``): the vehicle-pedestrian quantities that
  ``tools/grade_existing.py`` grades (made by ``tools/envelope_check.py`` from the run telemetry); the WP5
  sensitivity sweep's baseline regression compares its re-run against this copy.

Two more files of the same directory are not copied; their sha256 are checked and recorded in the MANIFEST
entries: ``SAFETY-REVIEW-v1.1.md`` (``REVIEW_SHA256``, the envelope) and ``tools/grade_existing.py``
(``GRADER_SHA256``, the grader that made the grades; a vendored copy lives in ``tools/safety_g/``).
The grades are Lane G's (an LLM agent's review against its written envelope, not a certified expert).

Not part of ``make_all`` (which computes the grade counts from the copies).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
REVIEW_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/safety-review")
OUTPUT_DIR: Final = "data/safety_v1"
GRADES_FILE: Final = "grades.json"
PARAMS_FILE: Final = "safety_params.json"
REVIEW_FILE: Final = "SAFETY-REVIEW-v1.1.md"
ENVELOPE_FILE: Final = "envelope_check.json"
GRADER_FILE: Final = "tools/grade_existing.py"

GRADES_SHA256: Final = "5ab9e07f4253236d864c1bc43e9b9e0acbae2652784944707e881acd2582a893"
PARAMS_SHA256: Final = "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b"
REVIEW_SHA256: Final = "7054b6b44d7e7bd0f6056d3b2c421139a21867304974bd5a5149cdbccde28bd9"
ENVELOPE_SHA256: Final = "f7dfd0e3d82547f324428175d0c8bf916f781f657dc40639ea52cb9a81367eae"
GRADER_SHA256: Final = "ad9351decc409ad9c05eb98203d890bf65ae88cbaef0d0575fec7b0548929dbd"
SAFETY_REF: Final = "Lane G safety review v1.1, grades by tools/grade_existing.py"
ENVELOPE_REF: Final = "Lane G safety review v1.1, envelope quantities by tools/envelope_check.py"

ROWS: Final = 85
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
GRADES_KEYS: Final = ("inputs", "summary", "rows")
SETS: Final = ("stage31", "site")


class ExportError(ValueError):
    """The cold store does not hold the pinned safety-review files, or the grades are inconsistent."""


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


def _run_ids(root: Path) -> dict[str, set[str]]:
    """Set -> run ids of the records under ``root/data/<set>/records``."""
    ids: dict[str, set[str]] = {}
    for matrix in SETS:
        directory = root / "data" / matrix / "records"
        ids[matrix] = {json.loads(p.read_text(encoding="utf-8"))["run_id"] for p in directory.glob("*.json")}
    return ids


def check_grades(raw: bytes, run_ids: dict[str, set[str]]) -> None:
    """``grades.json`` has the keys, ``ROWS`` well-formed rows of known runs and a ``summary`` equal to the
    per-(group, grade) counts of its rows."""
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{GRADES_FILE}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{GRADES_FILE}: not an object")
    missing = [k for k in GRADES_KEYS if k not in doc]
    if missing:
        raise ExportError(f"{GRADES_FILE}: no {missing}")
    rows = doc["rows"]
    if not isinstance(rows, list) or len(rows) != ROWS:
        raise ExportError(f"{GRADES_FILE}: {len(rows) if isinstance(rows, list) else rows!r} rows, not {ROWS}")
    counts: dict[str, Counter] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ExportError(f"{GRADES_FILE}: row {i} is not an object")
        absent = [k for k in ("group", "arm", "run_id", "grade") if k not in row]
        if absent:
            raise ExportError(f"{GRADES_FILE}: row {i} has no {absent}")
        if row["grade"] not in GRADES:
            raise ExportError(f"{GRADES_FILE}: row {i} has grade {row['grade']!r}")
        if "reasons" in row and not isinstance(row["reasons"], list):
            raise ExportError(f"{GRADES_FILE}: row {i} reasons is not a list")
        matrix = str(row["group"]).split("/", 1)[0]
        if row["run_id"] not in run_ids.get(matrix, ()):
            raise ExportError(f"{GRADES_FILE}: row {i} run {row['run_id']!r} is not a {matrix} record")
        counts.setdefault(row["group"], Counter())[row["grade"]] += 1
    recomputed = {g: dict(c) for g, c in counts.items()}
    if recomputed != doc["summary"]:
        raise ExportError(f"{GRADES_FILE}: summary differs from the counts of the rows")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--review-dir", type=Path, default=REVIEW_DIR_DEFAULT)
    args = parser.parse_args(argv)
    try:
        grades = _checked(args.review_dir / GRADES_FILE, GRADES_SHA256)
        params = _checked(args.review_dir / PARAMS_FILE, PARAMS_SHA256)
        _checked(args.review_dir / REVIEW_FILE, REVIEW_SHA256)
        envelope = _checked(args.review_dir / ENVELOPE_FILE, ENVELOPE_SHA256)
        _checked(args.review_dir / GRADER_FILE, GRADER_SHA256)
        check_grades(grades, _run_ids(args.root))
    except (ExportError, OSError, ValueError) as error:
        print(f"export_safety_grades: {error!r}", file=sys.stderr)
        return 1
    extra = {
        "params_sha256": PARAMS_SHA256,
        "review_sha256": REVIEW_SHA256,
        "envelope_sha256": ENVELOPE_SHA256,
        "grader_sha256": GRADER_SHA256,
    }
    manifest = args.root / "data/MANIFEST.json"
    (args.root / OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    for name, data, ref in (
        (GRADES_FILE, grades, SAFETY_REF),
        (PARAMS_FILE, params, SAFETY_REF),
        (ENVELOPE_FILE, envelope, ENVELOPE_REF),
    ):
        path = args.root / OUTPUT_DIR / name
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=ref, original_path=str(args.review_dir / name), extra=extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
