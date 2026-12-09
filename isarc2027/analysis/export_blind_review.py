"""One-off exporter: Lane D's blind-review batch B1 (V3-D; LLM-agent raters of Lane H, not people) into
``data/blind_v1/``.

Byte copies of two files of ``/mnt/cold/scenelab-isarc27/human/blind-v2/results/B1`` (``--results-dir``):

* ``blind_review.json`` (sha256 ``BLIND_REVIEW_SHA256``): the keys ``raters``, ``items`` (30), ``kappa_r1_r2``,
  ``verify_v3`` and ``pipe_V``.
* ``blind_review_items.csv`` (sha256 ``BLIND_ITEMS_SHA256``): 30 rows with at least the columns ``family``,
  ``T1``, ``T2``, ``verify_v3``, ``V`` and ``Q3.floating``.

``REPORT.md`` of the same directory is not copied; its sha256 (``REPORT_SHA256``) is checked and recorded.
The ratings were frozen before unblinding (PM ruling R88): at export time the ``MANIFEST.sha256`` and
``ratings_long.csv`` of ``--ratings-dir`` (``/mnt/cold/scenelab-isarc27/blind-review/ratings/B1``) must have
``RATINGS_MANIFEST_SHA256`` and ``RATINGS_LONG_SHA256``; they are hashed, not read. The MANIFEST entries
carry all four hashes (``report_sha256``, ``ratings_manifest_sha256``, ``ratings_long_sha256``; the entry's
own ``sha256`` is that of the copy). The analysis is ``analysis/blind_review.py`` at commit ``ANALYSIS_COMMIT``.

Not part of ``make_all`` (which computes the review numbers from the copies).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
RESULTS_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/human/blind-v2/results/B1")
RATINGS_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/blind-review/ratings/B1")
OUTPUT_DIR: Final = "data/blind_v1"
REVIEW_FILE: Final = "blind_review.json"
ITEMS_FILE: Final = "blind_review_items.csv"
REPORT_FILE: Final = "REPORT.md"
RATINGS_MANIFEST_FILE: Final = "MANIFEST.sha256"
RATINGS_LONG_FILE: Final = "ratings_long.csv"

BLIND_REVIEW_SHA256: Final = "240abd2ecc5cfea275b13fec814068a2c734148ac7c5ec44ca5e4b61b832af58"
BLIND_ITEMS_SHA256: Final = "033c31cbb1db0bdf15ed89f66947bc5f7cd3ac3e9d731f1fbf7b991ad02de2dc"
REPORT_SHA256: Final = "02b0cce545a08ee2177418e6020513b82f69076b98a482a3448ca3f491a3a662"
RATINGS_MANIFEST_SHA256: Final = "a0615a0cb825694702206f85be00449bab9f5dfb97f2b12cb3313f27dea47c8f"
RATINGS_LONG_SHA256: Final = "4f57909c1472875d0c72c184ed3eda7cade8e70bd7d273bd50b368ba10233a83"
ANALYSIS_COMMIT: Final = "a7b8fbb"
BLIND_REF: Final = (
    f"Lane D blind review B1, analysis {ANALYSIS_COMMIT} (analysis/blind_review.py), ratings frozen R88"
)

N_ITEMS: Final = 30
REVIEW_KEYS: Final = ("raters", "items", "kappa_r1_r2", "verify_v3", "pipe_V")
ITEM_COLUMNS: Final = ("family", "T1", "T2", "verify_v3", "V", "Q3.floating")


class ExportError(ValueError):
    """The cold store does not hold the pinned blind-review files."""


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


def check_review(raw: bytes) -> None:
    """``blind_review.json`` has the keys the review numbers read and ``N_ITEMS`` items."""
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{REVIEW_FILE}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{REVIEW_FILE}: not an object")
    missing = [k for k in REVIEW_KEYS if k not in doc]
    if missing:
        raise ExportError(f"{REVIEW_FILE}: no {missing}")
    if doc["items"] != N_ITEMS:
        raise ExportError(f"{REVIEW_FILE}: items is {doc['items']!r}, not {N_ITEMS}")


def check_items(raw: bytes) -> None:
    """``blind_review_items.csv`` has ``N_ITEMS`` rows and the columns the review numbers read."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    missing = [c for c in ITEM_COLUMNS if c not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"{ITEMS_FILE}: no columns {missing}")
    rows = sum(1 for _ in reader)
    if rows != N_ITEMS:
        raise ExportError(f"{ITEMS_FILE}: {rows} rows, not {N_ITEMS}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR_DEFAULT)
    parser.add_argument("--ratings-dir", type=Path, default=RATINGS_DIR_DEFAULT)
    args = parser.parse_args(argv)
    try:
        review = _checked(args.results_dir / REVIEW_FILE, BLIND_REVIEW_SHA256)
        items = _checked(args.results_dir / ITEMS_FILE, BLIND_ITEMS_SHA256)
        _checked(args.results_dir / REPORT_FILE, REPORT_SHA256)
        _checked(args.ratings_dir / RATINGS_MANIFEST_FILE, RATINGS_MANIFEST_SHA256)
        _checked(args.ratings_dir / RATINGS_LONG_FILE, RATINGS_LONG_SHA256)
        check_review(review)
        check_items(items)
    except (ExportError, OSError, ValueError) as error:
        print(f"export_blind_review: {error!r}", file=sys.stderr)
        return 1
    extra = {
        "report_sha256": REPORT_SHA256,
        "ratings_manifest_sha256": RATINGS_MANIFEST_SHA256,
        "ratings_long_sha256": RATINGS_LONG_SHA256,
    }
    manifest = args.root / "data/MANIFEST.json"
    (args.root / OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    for name, data in ((REVIEW_FILE, review), (ITEMS_FILE, items)):
        path = args.root / OUTPUT_DIR / name
        path.write_bytes(data)
        add_entry(
            manifest, path, repo=REPO_SLUG, ref=BLIND_REF, original_path=str(args.results_dir / name), extra=extra
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
