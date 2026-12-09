"""One-off exporter (A4 Part 7, rewrite v5; not part of ``make_all``): the checker's lane predicates on the judged
execution of every observed off-carriageway start, into ``data/v4/lane_predicate/lane_predicate.json`` (read by
``analysis/per_check.py``).

Which runs: the off-carriageway starts of the census (``analysis.fault_census``: ``census.off_lane.hits``, 18 runs).
What is read: the run record's judged execution (``selection.execution_index``, which must be the selected
candidate's hazard execution) and, in its ``verification.predicates``, three keys: ``protected_path_crosses_car_lane``
(hazard arm), ``control_protected_path_crosses_car_lane`` (the same name on the control arm) and
``control_protected_path_off_car_lane`` (the control arm's lane predicate); each is recorded as ``true``, ``false`` or
``absent``.  Nothing is inferred from a verdict.

Where the records are: the original and re-generation batches' records are committed (``data/site/records``,
``data/stage31/records``, ``data/v4/wp7_locked/{site,stage31}/records``; their sha256 is recorded per run).  The
new-wordings batch's records are not committed (sealed wordings); they are read, read-only, from
``/mnt/cold/scenelab-isarc27/v4/wp17-s58/raw/runs/<run_id>/record.json`` and each must have the digest the committed
run index pins (``data/v4/wp17_s58/runs.json`` ``ledger_attempt.run_record_sha256``, the sha256 of the record as
compact sorted JSON: ``analysis.export_wp17._record_digest``); only the three predicate values are kept.

``--check`` recomputes and compares with the committed file, writes nothing, exits 1 on a difference.

    uv run python -m analysis.export_lane_predicate [--root DIR] [--cold DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp17 import _record_digest
from analysis.fault_census import fault_census, load_census_inputs
from analysis.manifest import add_entry, sha256_file

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OUTPUT: Final = "data/v4/lane_predicate/lane_predicate.json"
EXPORTER: Final = "analysis/export_lane_predicate.py"
SCHEMA: Final = "isarc27-lane-predicate/v1"
COLD_RUNS: Final = "/mnt/cold/scenelab-isarc27/v4/wp17-s58/raw/runs"
RECORD_DIRS: Final = {"original": ("data/site/records", "data/stage31/records"),
                      "regeneration": ("data/v4/wp7_locked/site/records", "data/v4/wp7_locked/stage31/records")}
RUN_INDEX: Final = {"new_wordings": "data/v4/wp17_s58/runs.json"}
PREDICATES: Final = {  # key in verification.predicates -> arm
    "protected_path_crosses_car_lane": "hazard",
    "control_protected_path_crosses_car_lane": "control",
    "control_protected_path_off_car_lane": "control",
}


class ExportError(ValueError):
    """A record does not give the judged execution's predicates."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ExportError(message)


def _value(predicates: Mapping, key: str) -> str:
    if key not in predicates:
        return "absent"
    value = predicates[key]
    _need(isinstance(value, bool), f"{key}: {value!r} is not a boolean")
    return "true" if value else "false"


def judged_predicates(key: str, record: Mapping) -> dict[str, Any]:
    """The three lane predicates of the record's judged execution (the selection's hazard execution)."""
    sel = record["selection"]
    _need(isinstance(sel, Mapping) and sel.get("candidate_id"), f"{key}: no selection")
    execution = record["executions"][sel["execution_index"]]
    _need(execution["purpose"] == "hazard" and execution["candidate_id"] == sel["candidate_id"],
          f"{key}: the selection's execution is not the selected candidate's hazard execution")
    predicates = execution["verification"].get("predicates")
    _need(isinstance(predicates, Mapping) and predicates, f"{key}: the judged execution has no predicates")
    return {"execution_index": sel["execution_index"], "status": record["status"],
            "predicates": {k: _value(predicates, k) for k in PREDICATES}}


def collect(root: Path = REPO_ROOT, cold: Path = Path(COLD_RUNS)) -> dict[str, Any]:
    hits = fault_census(load_census_inputs(root))["off_lane"]["hits"]
    sources: dict[str, str] = {}
    runs: dict[str, dict[str, Any]] = {}
    for hit in hits:
        key = f"{hit['batch']}/{hit['run_id']}"
        _need(key not in runs, f"{key}: listed twice")
        if hit["batch"] in RECORD_DIRS:
            paths = [Path(d) / f"{hit['run_id']}.json" for d in RECORD_DIRS[hit["batch"]]]
            paths = [p for p in paths if (root / p).is_file()]
            _need(len(paths) == 1, f"{key}: {len(paths)} committed records")
            rel = paths[0].as_posix()
            record = json.loads((root / rel).read_text(encoding="utf-8"))
            source = {"file": rel, "sha256": sha256_file(root / rel)}
        elif hit["batch"] in RUN_INDEX:
            rel = RUN_INDEX[hit["batch"]]
            if rel not in sources:
                sources[rel] = sha256_file(root / rel)
            index = json.loads((root / rel).read_text(encoding="utf-8"))
            (row,) = [r for r in index["runs"] if r["run_id"] == hit["run_id"]]
            path = cold / hit["run_id"] / "record.json"
            record = json.loads(path.read_text(encoding="utf-8"))
            digest = _record_digest(record)
            _need(digest == row["ledger_attempt"]["run_record_sha256"],
                  f"{key}: the record is not the one the run index pins")
            source = {"file": f"{COLD_RUNS}/{hit['run_id']}/record.json (read-only, not committed)",
                      "record_digest": digest, "pinned_by": rel}
        else:
            raise ExportError(f"{key}: no record source for the batch")
        _need(record["run_id"] == hit["run_id"], f"{key}: the record is another run's")
        runs[key] = {"batch": hit["batch"], "run_id": hit["run_id"], "task_id": hit["task_id"],
                     "checker": hit["checker"], **judged_predicates(key, record), "source": source}
    _need(all(r["status"] == ("passed" if r["checker"] == "pass" else "failed") for r in runs.values()),
          "a record's status is not the census's checker verdict")
    return {
        "schema": SCHEMA,
        "exporter": EXPORTER,
        "what": ("the checker's lane predicates on the judged execution (the selected candidate's hazard execution) "
                 "of every off-carriageway start of the census: protected_path_crosses_car_lane (hazard arm), "
                 "control_protected_path_crosses_car_lane and control_protected_path_off_car_lane (control arm), each "
                 "true, false or absent as read from verification.predicates"),
        "predicates": dict(PREDICATES),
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
              ref=f"generated by {EXPORTER} from the run records of the census's off-carriageway starts (committed "
                  "records; the new-wordings records read-only from cold storage, each checked against the digest the "
                  "committed run index pins)",
              original_path=f"{EXPORTER} (generated; sources per run in the file)",
              extra={"exporter": EXPORTER})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--cold", type=Path, default=Path(COLD_RUNS))
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        doc = collect(args.root, args.cold)
    except (ExportError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        print(f"export_lane_predicate: {error}", file=sys.stderr)
        return 1
    if args.check:
        path = args.root / OUTPUT
        diff = (f"{OUTPUT}: missing" if not path.is_file() else
                f"{OUTPUT}: differs from the export" if path.read_text(encoding="utf-8") != dump(doc) else None)
        if diff:
            print(f"DIFF {diff}")
        print(f"export_lane_predicate --check: {int(diff is not None)} differences")
        return 1 if diff else 0
    print(f"export_lane_predicate: -> {write(doc, args.root).relative_to(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
