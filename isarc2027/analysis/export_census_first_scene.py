"""One-off exporter (A5 fix round 1, rewrite v5; not part of ``make_all``): the checker on the planner's first scene of
every census run with a geometry fault, into ``data/v4/census_first_scene/first_scene.json`` (Table 4 (b) and the
reconciliation macros; read by ``analysis/fault_census.py``).

Which runs: every non-superseded row of ``data/v4/census/census.json`` with rule 4 or rule 5 hit (independent or not;
the analysis applies the independence check).  What is read, all committed: the run records of the original batch
(``data/stage31/records``, ``data/site/records``) and of the re-generation batch (``data/v4/wp7_locked/{stage31,site}/
records``): round-0 candidate, selection, the round-0 hazard execution's error and the checker's predicates; for the
new-wordings road and site runs, whose records are not committed, the run index ``data/v4/wp17_s58/runs.json``
(``max_round``, ``n_candidates``, ``n_executions``, ``selection``; no predicates).

Why a separate file: ``make_all`` must not depend on the re-generation batch's record directory (a test rebuilds that
directory from synthetic runs and expects every other derived value unchanged); the census itself is likewise a
committed export of those records.

Per run: the source file and its sha256, the run status, whether the round-0 candidate was selected, whether the
round-0 hazard execution reached the engine (ran without a build or execution error) or why not, and the checker's
predicates that failed on it.  The export refuses (``ExportError``) a passed run whose round-0 candidate is not the
selected, passing one, a failed run whose round-0 execution has neither an error nor a failed predicate, a record
status that differs from the census row's, and a failed run without the checker's predicates.  ``--check``
recomputes and compares with the committed file, writes nothing, exits 1 on a difference.

    uv run python -m analysis.export_census_first_scene [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry, sha256_file

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OUTPUT: Final = "data/v4/census_first_scene/first_scene.json"
EXPORTER: Final = "analysis/export_census_first_scene.py"
SCHEMA: Final = "isarc27-census-first-scene/v1"
CENSUS: Final = "data/v4/census/census.json"
RECORD_DIRS: Final = {"original": ("data/stage31/records", "data/site/records"),
                      "wp7_locked": ("data/v4/wp7_locked/stage31/records", "data/v4/wp7_locked/site/records")}
RUN_INDEX: Final = {"wp17_s58": "data/v4/wp17_s58/runs.json"}
GEOMETRY_RULES: Final = ("rule4", "rule5")


class ExportError(ValueError):
    """The records do not support a first-scene verdict."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ExportError(message)


def from_record(key: str, row_status: str, record: Mapping) -> dict[str, Any]:
    """The first-scene facts of one run record (round 0: its one candidate, its first hazard execution)."""
    _need(record["status"] == row_status, f"{key}: record status {record['status']} is not the census row's")
    r0 = [c["candidate_id"] for c in record["candidates"] if c.get("round") == 0]
    _need(len(r0) == 1, f"{key}: {len(r0)} round-0 candidates")
    hazard = [e for e in record["executions"] if e["candidate_id"] == r0[0] and e["purpose"] == "hazard"]
    if not hazard:
        engine, why, failed = False, "not executed", []
    elif hazard[0]["verification"].get("error") is not None:
        engine, why, failed = False, str(hazard[0]["verification"]["error"]), []
    else:
        preds = hazard[0]["verification"].get("predicates") or {}
        engine, why, failed = True, None, sorted(k for k, v in preds.items() if v is False)
    sel = record.get("selection") or {}
    selected = sel.get("candidate_id") == r0[0] and sel.get("passed") is True
    if row_status == "passed":
        _need(selected and engine and not failed, f"{key}: the run passed, but not on its round-0 scene")
    else:
        _need(not engine or bool(failed), f"{key}: the run failed, but its round-0 scene has neither an error nor a "
              "failed predicate")
    return {"status": record["status"], "round0_selected": selected, "engine": engine, "why_not": why,
            "failed_checks": failed}


def from_index(key: str, row_status: str, index_row: Mapping) -> dict[str, Any]:
    """A passed run of the run index whose only candidate is its round-0 scene (the index has no predicates)."""
    _need(index_row["status"] == row_status, f"{key}: index status {index_row['status']} is not the census row's")
    _need(row_status == "passed", f"{key}: a failed run without the checker's predicates")
    _need(index_row["max_round"] == 0 and index_row["n_candidates"] == 1 and index_row["n_executions"] >= 1
          and index_row["selection"]["passed"] is True, f"{key}: the run passed, but not on its round-0 scene")
    return {"status": "passed", "round0_selected": True, "engine": True, "why_not": None, "failed_checks": []}


def collect(root: Path = REPO_ROOT) -> dict[str, Any]:
    census = json.loads((root / CENSUS).read_text(encoding="utf-8"))
    runs: dict[str, dict[str, Any]] = {}
    sources: dict[str, str] = {CENSUS: sha256_file(root / CENSUS)}
    indexes: dict[str, Any] = {}
    for row in census["rows"]:
        if row["superseded"] or not any(row[rule]["status"] == "hit" for rule in GEOMETRY_RULES):
            continue
        key = f"{row['batch']}/{row['run_id']}"
        paths = [Path(d) / f"{row['run_id']}.json" for d in RECORD_DIRS.get(row["batch"], ())]
        paths = [p for p in paths if (root / p).is_file()]
        if paths:
            _need(len(paths) == 1, f"{key}: {len(paths)} records")
            rel = paths[0].as_posix()
            facts = from_record(key, row["status"], json.loads((root / rel).read_text(encoding="utf-8")))
            source = {"file": rel, "sha256": sha256_file(root / rel)}
        elif row["batch"] in RUN_INDEX:
            rel = RUN_INDEX[row["batch"]]
            if rel not in indexes:
                indexes[rel] = json.loads((root / rel).read_text(encoding="utf-8"))
                sources[rel] = sha256_file(root / rel)
            (index_row,) = [x for x in indexes[rel]["runs"] if x["run_id"] == row["run_id"]]
            facts = from_index(key, row["status"], index_row)
            source = {"file": rel, "sha256": sources[rel]}
        else:
            raise ExportError(f"{key}: no committed record of the checker")
        runs[key] = {**facts, "source": source}
    return {
        "schema": SCHEMA,
        "exporter": EXPORTER,
        "what": ("the checker on the planner's first scene (round 0) of every census run with an off-carriageway or "
                 "unrealistic-size fault: reached the engine (its hazard execution ran without a build or execution "
                 "error), the run's status, whether the round-0 candidate was the selected, passing one, and the "
                 "checker's predicates that failed on it"),
        "runs": dict(sorted(runs.items())),
        "sources": sources,
    }


def dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def write(doc: Mapping, root: Path) -> Path:
    path = root / OUTPUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(doc), encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG,
              ref=f"generated by {EXPORTER} from the committed run records and run index of the census's runs with a "
                  "geometry fault (sources and their sha256 in the file)",
              original_path=f"{EXPORTER} (generated; sources in the file's sources block and per run)",
              extra={"exporter": EXPORTER, "census_sha256": doc["sources"][CENSUS]})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        doc = collect(args.root)
    except (ExportError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        print(f"export_census_first_scene: {error}", file=sys.stderr)
        return 1
    if args.check:
        path = args.root / OUTPUT
        diff = (f"{OUTPUT}: missing" if not path.is_file() else
                f"{OUTPUT}: differs from the export" if path.read_text(encoding="utf-8") != dump(doc) else None)
        if diff:
            print(f"DIFF {diff}")
        print(f"export_census_first_scene --check: {int(diff is not None)} differences")
        return 1 if diff else 0
    print(f"export_census_first_scene: -> {write(doc, args.root).relative_to(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
