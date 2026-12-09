"""One-off exporter (A5, rewrite v5; not part of ``make_all``): the vehicle start of the seeded off-lane faults and of
their parents, read from the job files of the mutation batch, into ``data/v4/off_lane_starts/starts.json`` (paper
Figure 2, ``fig:lane``, and Table 4's comparison sentence; read by ``analysis/fault_census.py``).

Which runs: every operator of failure class F9 in ``data/v4/wp1_batch1/wp1_operators.json`` (the two off-lane
operators), on each of its parents, one run per counted seed (``mutants_results.json`` rows), and the counted runs of
those parents (``parents_results.json`` rows).  The job file of each run is found through the committed build index
``data/v4/pedestrian_built/built.json`` (batches ``wp1_mutants`` and ``wp1_parents``: the store-relative path of every
run's ``job.json`` with its sha256); the export refuses a job file whose sha256 differs from that index, a run the
index does not list, and a counted run without a row.

Per run the vehicle start is measured exactly as the fault census measures it (``data/v4/census/RULES.md`` rule 4,
read-only use of ``analysis/census.py``): the job file is read with the repository's job loader
(``eval_v4.evidence.read_job``), the start x of the ``car`` body from ``eval_v4.scene_facts.spec_facts``, the
carriageway and the half vehicle width from ``analysis.census.load_constants`` (the files the census reads), and
``off_road_m`` = how far the body (start x +- the half width) reaches outside the carriageway.  Kept per run: item, seed,
launch, the job file's store-relative path and sha256, the car actor's and body's start x, the body's two sides and
``off_road_m``.  No absolute path is written.  ``--check`` recomputes and compares with the committed file, writes
nothing, exits 1 on a difference.

    uv run python -m analysis.export_off_lane_starts [--store DIR] [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from analysis.census import load_constants, rule4
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry, sha256_file
from eval_v4.evidence import read_job
from eval_v4.scene_facts import spec_facts

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
OUTPUT: Final = "data/v4/off_lane_starts/starts.json"
EXPORTER: Final = "analysis/export_off_lane_starts.py"
SCHEMA: Final = "isarc27-off-lane-starts/v1"
CLASS: Final = "F9"
OPERATORS: Final = "data/v4/wp1_batch1/wp1_operators.json"
MUTANTS: Final = "data/v4/wp1_batch1/mutants_results.json"
PARENTS: Final = "data/v4/wp1_batch1/parents_results.json"
BUILT: Final = "data/v4/pedestrian_built/built.json"
BUILT_BATCHES: Final = {"mutants": ("wp1_mutants", "raw-mutants"), "parents": ("wp1_parents", "raw-parents")}
STORE_DIR: Final = "v4/wp1-mutation/batch1"
NOTE: Final = ("start x of the car body as the fault census reads it (RULES.md rule 4: spec_facts on the job file, "
               "body start x; off_road_m = max(0, x_min - (x - w), (x + w) - x_max)); one row per counted run")


class ExportError(ValueError):
    """The inputs do not have what the export needs."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ExportError(message)


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _index(built: Mapping, kind: str) -> dict[str, str]:
    """store-relative job path -> sha256, for one batch of the build index."""
    batch, sub = BUILT_BATCHES[kind]
    files = built["batches"][batch]["files"]
    out = {f["job"]: f["job_sha256"] for f in files if f.get("job")}
    _need(all(p.startswith(f"{STORE_DIR}/{sub}/") for p in out), f"{BUILT} {batch}: a job outside {STORE_DIR}/{sub}")
    return out


def _measure(store: Path, rel: str, sha: str, constants) -> dict[str, Any]:
    job, hashes = read_job(store / rel.rsplit("/", 1)[0])
    _need(hashes["job.json"] == sha, f"{rel}: sha256 {hashes['job.json']} is not the build index's {sha}")
    r4 = rule4(job.scene, spec_facts(job), constants)
    _need(r4["status"] in ("hit", "not_hit"), f"{rel}: rule 4 not evaluable ({r4.get('reason')})")
    (car,) = [v for v in r4["vehicles"] if v["actor_id"] == "car"]
    _need(car["source"] == "body" and not car["actor_vs_body"], f"{rel}: the car's body and actor start differ")
    return {"job": rel, "job_sha256": sha, "actor_x": car["actor_x"], "x": car["x"], "x_minus_w": car["x_minus_w"],
            "x_plus_w": car["x_plus_w"], "off_road_m": car["off_road_m"], "hit": car["hit"]}


def _runs(rows: list[Mapping], item: str) -> list[Mapping]:
    out = sorted((r for r in rows if r["item_id"] == item and not r["errored"]), key=lambda r: r["seed"])
    _need(bool(out), f"no counted run of {item}")
    _need(len({r["seed"] for r in out}) == len(out), f"{item}: two counted runs of one seed")
    return out


def collect(store: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    operators = [o for o in _json(root, OPERATORS)["operators"] if o["failure_class"] == CLASS]
    _need(len(operators) == 2, f"{len(operators)} operators of class {CLASS}, expected the two off-lane ones")
    mutants, parents = _json(root, MUTANTS)["rows"], _json(root, PARENTS)["rows"]
    built = _json(root, BUILT)
    index = {kind: _index(built, kind) for kind in BUILT_BATCHES}
    constants = load_constants(root)
    out: dict[str, list[dict[str, Any]]] = {"mutants": [], "parents": []}
    bases = sorted({b for o in operators for b in o["bases"]})
    for kind, items in (("mutants", [(o["operator_id"], b, p) for o in operators for b in o["bases"]
                                     for p in o["placements"]]),
                        ("parents", [(None, b, None) for b in bases])):
        rows = mutants if kind == "mutants" else parents
        for operator, base, placement in items:
            item = f"{operator}__{base}__{placement}" if operator else f"parent__{base}"
            for run in _runs(rows, item):
                rel = f"{STORE_DIR}/{BUILT_BATCHES[kind][1]}/{item}/s{run['seed']}-l{run['launch']}/job.json"
                _need(rel in index[kind], f"{rel}: not in the build index {BUILT}")
                out[kind].append({"item_id": item, "operator_id": operator, "parent": base, "seed": run["seed"],
                                  "launch": run["launch"], **_measure(store, rel, index[kind][rel], constants)})
    return {
        "schema": SCHEMA,
        "exporter": EXPORTER,
        "failure_class": CLASS,
        "operators": [{"operator_id": o["operator_id"], "bases": list(o["bases"]), "placements": list(o["placements"]),
                       "edits": o["edits"]} for o in operators],
        "constants": {"carriageway_x_m": list(constants.carriageway_x_m), "half_width_m": constants.half_width_m},
        "mutants": out["mutants"],
        "parents": out["parents"],
        "note": NOTE,
        "sources": {rel: {"sha256": sha256_file(root / rel)} for rel in (OPERATORS, MUTANTS, PARENTS, BUILT)}
        | {"job files": {"path": f"store {STORE_DIR}/raw-mutants and raw-parents (one job.json per counted run)",
                         "sha256": "per row, checked against the build index"}},
    }


def dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def write(doc: Mapping, root: Path) -> Path:
    path = root / OUTPUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(doc), encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG,
              ref=f"generated by {EXPORTER} from the job files of the mutation batch's off-lane mutants and their "
                  f"parents (store {STORE_DIR}; sha256 checked against {BUILT})",
              original_path=f"{EXPORTER} (generated; sources in the file's sources block)",
              extra={"exporter": EXPORTER, "built_sha256": doc["sources"][BUILT]["sha256"]})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        doc = collect(args.store, args.root)
    except (ExportError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        print(f"export_off_lane_starts: {error}", file=sys.stderr)
        return 1
    if args.check:
        path = args.root / OUTPUT
        diff = (f"{OUTPUT}: missing" if not path.is_file() else
                f"{OUTPUT}: differs from the export" if path.read_text(encoding="utf-8") != dump(doc) else None)
        if diff:
            print(f"DIFF {diff}")
        print(f"export_off_lane_starts --check: {int(diff is not None)} differences")
        return 1 if diff else 0
    print(f"export_off_lane_starts: -> {write(doc, args.root).relative_to(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
