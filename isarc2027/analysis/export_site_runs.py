"""One-off exporter: the official construction-site runs (Task 11) into data/site/.

Reads the cold store (``/mnt/cold/scenelab-isarc27/site/`` by default, read only) and copies, byte
for byte:

* ``readout.json`` -> ``data/site/readout.json`` (``stage31_gate_readout.py`` over the 27 cells);
* ``fidelity.json`` -> ``data/site/fidelity.json`` (failing compile-fidelity elements, see
  ``analysis.site.load_fidelity``);
* ``run_info.json`` -> ``data/site/run_info.json`` and ``raw/ledger.jsonl`` ->
  ``data/site/ledger.jsonl`` (provenance of the run);
* each readout cell's ``raw/runs/<run_id>/record.json`` -> ``data/site/records/<run_id>.json``.

Before writing anything it checks, and raises ``ExportError`` otherwise (also for malformed input):
the readout has no pending cells or problems, a clean code commit equal to ``run_info.json``'s
``git_head`` and to ``--ref``; its cells are exactly the design's tasks x ``STAGE31_SEEDS``, each
once; every cell's record lies at ``<readout source>/runs/<run_id>/record.json``, the record's
``run_id`` equals that directory name, and its ``task_id``, ``seed``, capability and task kind are
present and equal the cell's, with the task id mapping to the cell key's capability and phrasing in
``data/site/design.json``; the run directory holds no other runs; the ledger's sha256 equals the
readout's ``ledger_sha256``, and each cell has exactly one ledger attempt, whose record digest
(sha256 of the record's canonical JSON, as ``RunRecord.sha256``), status and outcome code agree
with the record; the fidelity file lists only run ids of cells. Every file is registered in
``data/MANIFEST.json`` with the run's code commit as ``ref`` and its cold-store path as
``original_path``. Deterministic; not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/site")
SITE_RUN_REF: Final = "561a38b2e6e88e78ff89760fc8b65bdbc491189f"  # old-repo commit the site runs used
READOUT_SCHEMA: Final = "stage31-gate-readout/v1"


class ExportError(ValueError):
    """The cold store does not hold a complete, consistent site run."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_digest(record: Mapping) -> str:
    """The ledger's ``run_record_sha256``: sha256 of the record as compact JSON with sorted keys."""
    return _sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _json(data: bytes, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({error})") from None


def _check_provenance(readout: Mapping, run_info: Mapping, ref: str) -> None:
    if readout.get("schema") != READOUT_SCHEMA:
        raise ExportError(f"readout.json: schema {readout.get('schema')!r}, expected {READOUT_SCHEMA!r}")
    if readout.get("pending_cells") or readout.get("pending") or readout.get("problems"):
        raise ExportError("readout.json: has pending cells or problems")
    provenance = readout.get("provenance") or {}
    if provenance.get("git_dirty") is not False:
        raise ExportError("readout.json: code commit is not recorded as clean")
    commits = {"--ref": ref, "readout code_commit": provenance.get("code_commit"),
               "run_info git_head": run_info.get("git_head")}
    if len(set(commits.values())) != 1:
        raise ExportError("code commits disagree: " + ", ".join(f"{k} {v}" for k, v in commits.items()))


def _task_cells(design: Mapping) -> dict[str, tuple[int, str]]:
    """task_id -> (capability, phrasing) of the site task set."""
    return {t["task_id"]: (t["capability"], t["task_kind"]) for t in design["tasks"]}


def _check_record(cell: Mapping, record: Mapping, run_id: str, tasks: Mapping[str, tuple[int, str]]) -> None:
    key = cell["key"]
    if record.get("run_id") != run_id:
        raise ExportError(f"cell {key}: record run_id {record.get('run_id')!r} is not its directory {run_id}")
    for field in ("task_id", "seed", "capability", "task_kind"):
        if field not in cell or field not in record or record[field] != cell[field]:
            raise ExportError(
                f"cell {key}: record {run_id} {field} {record.get(field)!r} differs from the cell's "
                f"{cell.get(field)!r}"
            )
    if record["task_id"] not in tasks:
        raise ExportError(f"cell {key}: task {record['task_id']!r} is not in data/site/design.json")
    capability, kind = tasks[record["task_id"]]
    expected = f"c{capability:02d}/{kind}/{record['seed']}"
    if key != expected:
        raise ExportError(
            f"cell {key}: record {run_id} (task {record['task_id']}) belongs to cell {expected}"
        )


def _check_ledger(ledger: bytes, readout: Mapping, records: Mapping[str, bytes]) -> None:
    """``records``: cell key -> record bytes."""
    if _sha256(ledger) != readout.get("ledger_sha256"):
        raise ExportError("ledger.jsonl: sha256 differs from the readout's ledger_sha256")
    attempts: dict[str, list[Mapping]] = {}
    for number, line in enumerate(ledger.decode("utf-8").splitlines(), 1):
        entry = _json(line.encode("utf-8"), f"ledger.jsonl line {number}")
        if isinstance(entry, dict) and entry.get("type") == "attempt":
            attempts.setdefault(entry.get("cell"), []).append(entry)
    if set(attempts) != set(records):
        raise ExportError("ledger.jsonl: attempt cells differ from the readout cells")
    for key, data in records.items():
        if len(attempts[key]) != 1:
            raise ExportError(f"ledger.jsonl: cell {key} has {len(attempts[key])} attempts, expected 1")
        (attempt,) = attempts[key]
        record = json.loads(data)
        if attempt.get("run_record_sha256") != _record_digest(record):
            raise ExportError(f"ledger.jsonl: cell {key} run_record_sha256 differs from the record's digest")
        for field in ("status", "outcome_code"):
            if attempt.get(field) != record.get(field):
                raise ExportError(f"ledger.jsonl: cell {key} {field} differs from the record")


def collect(source: Path, design: Mapping, seeds: Sequence[int], ref: str) -> dict[str, tuple[bytes, Path]]:
    """data/site path -> (bytes, cold-store path), after every check; raises ``ExportError`` (also for
    malformed input). ``seeds``: ``STAGE31_SEEDS`` of ``data/site/matrix.json``."""
    try:
        return _collect(source, design, seeds, ref)
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise ExportError(f"malformed input: {error!r}") from None


def _check_cell_set(readout: Mapping, design: Mapping, seeds: Sequence[int]) -> None:
    keys = [cell["key"] for cell in readout["cells"]]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        raise ExportError(f"readout.json: duplicate cells {', '.join(duplicates)}")
    wanted = {f"c{t['capability']:02d}/{t['task_kind']}/{seed}" for t in design["tasks"] for seed in seeds}
    missing, extra = sorted(wanted - set(keys)), sorted(set(keys) - wanted)
    if missing or extra:
        raise ExportError(f"readout.json: cells differ from the design (missing {missing}, extra {extra})")


def _collect(source: Path, design: Mapping, seeds: Sequence[int], ref: str) -> dict[str, tuple[bytes, Path]]:
    raw = source / "raw"
    files = {
        "readout.json": source / "readout.json",
        "fidelity.json": source / "fidelity.json",
        "run_info.json": source / "run_info.json",
        "ledger.jsonl": raw / "ledger.jsonl",
    }
    try:
        blobs = {name: path.read_bytes() for name, path in files.items()}
    except OSError as error:
        raise ExportError(f"cannot read {error.filename}") from None
    readout = _json(blobs["readout.json"], "readout.json")
    run_info = _json(blobs["run_info.json"], "run_info.json")
    _check_provenance(readout, run_info, ref)
    _check_cell_set(readout, design, seeds)
    tasks = _task_cells(design)
    runs_dir = Path(readout["source"]) / "runs"
    out = {name: (blobs[name], files[name]) for name in files}
    by_key: dict[str, bytes] = {}
    run_ids = set()
    for cell in readout["cells"]:
        recorded = Path(cell["record"])
        run_id = recorded.parent.name
        if recorded != runs_dir / run_id / "record.json":
            raise ExportError(f"cell {cell['key']}: record {recorded} is not under {runs_dir}")
        path = raw / "runs" / run_id / "record.json"
        try:
            data = path.read_bytes()
        except OSError:
            raise ExportError(f"cell {cell['key']}: cannot read {path}") from None
        _check_record(cell, _json(data, str(path)), run_id, tasks)
        by_key[cell["key"]] = data
        run_ids.add(run_id)
        out[f"records/{run_id}.json"] = (data, recorded)
    stray = sorted(p.name for p in (raw / "runs").iterdir() if p.name not in run_ids)
    if stray:
        raise ExportError(f"raw/runs holds runs that are not readout cells: {', '.join(stray)}")
    _check_ledger(blobs["ledger.jsonl"], readout, by_key)
    fidelity = _json(blobs["fidelity.json"], "fidelity.json")
    unknown = sorted(set(fidelity.get("runs", {})) - run_ids) if isinstance(fidelity, dict) else ["?"]
    if unknown:
        raise ExportError(f"fidelity.json: runs that are not readout cells: {', '.join(unknown)}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--ref", default=SITE_RUN_REF, help="old-repo commit the site runs used")
    args = parser.parse_args(argv)
    site = args.root / "data/site"
    try:
        try:
            design = json.loads((site / "design.json").read_text(encoding="utf-8"))
            matrix = json.loads((site / "matrix.json").read_text(encoding="utf-8"))
            seeds = matrix["constants"]["STAGE31_SEEDS"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ExportError(f"cannot read data/site/design.json or matrix.json: {error!r}") from None
        files = collect(args.source, design, seeds, args.ref)
    except ExportError as error:
        print(f"export_site_runs: {error}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    for rel, (data, original) in files.items():
        out = site / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        add_entry(manifest, out, repo=REPO_SLUG, ref=args.ref, original_path=str(original))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
