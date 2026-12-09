"""One-off exporter: the slice of the eval_v4 v1.0 dev run that R178 needs, into ``data/v4/eval_v4_dev_v1_0/``.

From ``--source`` (``/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0`` by default, read only), each file refused unless
its sha256 is the pinned one:

* ``run_manifest.json`` -> ``run_manifest.json``, a byte copy (``RUN_MANIFEST_SHA256``): eval_v4's version, source
  sha256, input hashes, counts and the sha256 of the CSV and of every per-run JSON;
* ``eval_v4_runs.csv`` (``RUNS_CSV_SHA256``) -> ``eval_v4_runs_edge_gap.csv``, a field-filtered copy: every row (one
  per scored execution, in the source order), only the columns of ``FIELDS`` (the execution's identity and the two
  any-collider edge gaps), each value copied as the same string (an empty cell is eval_v4's null).  The other
  columns (the per-run verdicts and layer results, the failed rules and checks, the other safety metrics) are never
  written: R178 needs only the edge gaps, and the per-run verdicts go to WP10 by another route (A14); the whitelisted
  verdicts of the same run are ``verdicts.json`` beside these two files (A32, ``analysis/export_eval_v4_dev_verdicts.py``).  The
  source's sha256 is recorded in the MANIFEST entry.

Before anything is written it checks, and raises ``ExportError`` otherwise: the manifest is eval_v4 version
``EVAL_V4_VERSION`` with source sha256 ``EVAL_V4_SOURCE_SHA256``, a dev-set run (``run_set`` dev, ``devset``
true), and records the pinned CSV's sha256; the CSV has the manifest's number of rows (``results``) and of distinct
runs (``runs``) and every column of ``FIELDS``; every row has a known role and an integer execution index, no
(run, role, execution) twice, and every kept edge gap is empty or a finite non-negative decimal.  Both files are
registered in ``data/MANIFEST.json`` with the eval_v4 version and source sha256.  Deterministic; not part of
``make_all`` (``analysis/wp10_t9.py`` reads the copies).

    uv run python -m analysis.export_eval_v4_dev [--source DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0")
OUTPUT_DIR: Final = "data/v4/eval_v4_dev_v1_0"
MANIFEST_NAME: Final = "run_manifest.json"
RUNS_NAME: Final = "eval_v4_runs.csv"
FILTERED_NAME: Final = "eval_v4_runs_edge_gap.csv"

RUN_MANIFEST_SHA256: Final = "04affcb1d09f0e7d8c32ea87ff5419ea37e03011979447a218391a34785c9e56"
RUNS_CSV_SHA256: Final = "b9559882338620a5f1d42097771a933bafb544ff8e34ac7e1c883438f6b2b28d"
EVAL_V4_VERSION: Final = "1.0.0"
EVAL_V4_SOURCE_SHA256: Final = "7f73178c54bf5785baf5ad3b4e0c8007fbe3e39c5693a6ecef4424e9dc06a46d"

HAZARD_GAP: Final = "safety.hazard.edge_gap_any_collider_m"
CONTROL_GAP: Final = "safety.control.edge_gap_any_collider_m"
FIELDS: Final = ("run_id", "experiment", "role", "exec_index", HAZARD_GAP, CONTROL_GAP)
GAP_FIELDS: Final = (HAZARD_GAP, CONTROL_GAP)
ROLES: Final = ("gen0", "selected", "final")
EXPERIMENTS: Final = ("stage31", "site")
_RUN_ID: Final = re.compile(r"s31-[0-9a-f]{20}")
_DECIMAL: Final = re.compile(r"[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?")

REF: Final = f"eval_v4 {EVAL_V4_VERSION} dev run (source sha256 {EVAL_V4_SOURCE_SHA256})"
FILTER: Final = f"analysis/export_eval_v4_dev.py: every row, columns {', '.join(FIELDS)}; values copied verbatim"


class ExportError(ValueError):
    """The cold store does not hold the pinned dev-run files, or they disagree with each other."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked(path: Path, sha256: str) -> bytes:
    """The bytes of ``path``, which must have the pinned ``sha256``."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if _sha256(data) != sha256:
        raise ExportError(f"{path.name}: sha256 is not the pinned {sha256}")
    return data


def _same(got: object, want: object, what: str) -> None:
    if got != want:
        raise ExportError(f"{what} is {got!r}, not {want!r}")


def check_manifest(raw: bytes, csv_sha256: str) -> dict:
    """The run manifest: eval_v4 1.0.0 with the pinned source sha256, a dev-set run, recording ``csv_sha256``."""
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{MANIFEST_NAME}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{MANIFEST_NAME}: not an object")
    _same(doc.get("eval_v4_version"), EVAL_V4_VERSION, f"{MANIFEST_NAME}: eval_v4_version")
    _same(doc.get("eval_v4_source_sha256"), EVAL_V4_SOURCE_SHA256, f"{MANIFEST_NAME}: eval_v4_source_sha256")
    _same(doc.get("run_set"), "dev", f"{MANIFEST_NAME}: run_set")
    _same(doc.get("devset"), True, f"{MANIFEST_NAME}: devset")
    _same((doc.get("csv") or {}).get(RUNS_NAME), csv_sha256, f"{MANIFEST_NAME}: csv[{RUNS_NAME!r}]")
    for key in ("runs", "results"):
        if isinstance(doc.get(key), bool) or not isinstance(doc.get(key), int):
            raise ExportError(f"{MANIFEST_NAME}: {key} is not an integer")
    return doc


def _gap(value: str, what: str) -> str:
    if value == "":
        return value
    if not _DECIMAL.fullmatch(value) or not math.isfinite(float(value)):
        raise ExportError(f"{what} is not empty or a non-negative decimal")
    return value


def filter_runs(raw: bytes, manifest: dict) -> str:
    """The field-filtered CSV text (``FIELDS``, every row in the source order, ``\\n`` line ends)."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ExportError(f"{RUNS_NAME}: not UTF-8") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    missing = [f for f in FIELDS if f not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"{RUNS_NAME}: no column {missing}")
    rows, seen = [], set()
    for line, row in enumerate(reader, start=2):
        what = f"{RUNS_NAME} line {line}"
        if not _RUN_ID.fullmatch(row["run_id"] or ""):
            raise ExportError(f"{what}: run_id is not a run id")
        if row["experiment"] not in EXPERIMENTS:
            raise ExportError(f"{what}: experiment is not one of {EXPERIMENTS}")
        if row["role"] not in ROLES:
            raise ExportError(f"{what}: role is not one of {ROLES}")
        if not (row["exec_index"] or "").isdigit():
            raise ExportError(f"{what}: exec_index is not an integer")
        key = (row["run_id"], row["role"], row["exec_index"])
        if key in seen:
            raise ExportError(f"{what}: run {key[0]} {key[1]} execution {key[2]} is listed twice")
        seen.add(key)
        rows.append([row["run_id"], row["experiment"], row["role"], row["exec_index"],
                     *(_gap(row[f], f"{what}: {f}") for f in GAP_FIELDS)])
    _same(len(rows), manifest["results"], f"{RUNS_NAME}: the number of rows (the manifest's results)")
    _same(len({r[0] for r in rows}), manifest["runs"], f"{RUNS_NAME}: the number of runs (the manifest's runs)")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return out.getvalue()


def collect(source: Path) -> tuple[bytes, bytes]:
    """(the run manifest's bytes, the filtered CSV's bytes), every check passed."""
    manifest_raw = _checked(source / MANIFEST_NAME, RUN_MANIFEST_SHA256)
    runs_raw = _checked(source / RUNS_NAME, RUNS_CSV_SHA256)
    manifest = check_manifest(manifest_raw, RUNS_CSV_SHA256)
    return manifest_raw, filter_runs(runs_raw, manifest).encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    args = parser.parse_args(argv)
    try:
        manifest_raw, filtered = collect(args.source)
    except (ExportError, OSError) as error:
        print(f"export_eval_v4_dev: {error}", file=sys.stderr)
        return 1
    extra = {"eval_v4_version": EVAL_V4_VERSION, "eval_v4_source_sha256": EVAL_V4_SOURCE_SHA256}
    manifest = args.root / "data/MANIFEST.json"
    out_dir = args.root / OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MANIFEST_NAME).write_bytes(manifest_raw)
    add_entry(manifest, out_dir / MANIFEST_NAME, repo=REPO_SLUG, ref=REF,
              original_path=str(args.source / MANIFEST_NAME), extra=extra)
    (out_dir / FILTERED_NAME).write_bytes(filtered)
    add_entry(manifest, out_dir / FILTERED_NAME, repo=REPO_SLUG, ref=REF, original_path=str(args.source / RUNS_NAME),
              extra=extra | {"source_sha256": RUNS_CSV_SHA256, "run_manifest_sha256": RUN_MANIFEST_SHA256,
                             "filter": FILTER})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
