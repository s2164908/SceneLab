"""One-off exporter (A41 fix rounds 2 and 3, PM R365): the crossing pedestrian as the runs built it and as their scenes
declared it, into ``data/v4/pedestrian_built/built.json``.

Read-only on the evidence store (``--store``) and the original Stage 3.1 data (``--data``).  For each batch
(``BATCHES``: an explicit directory of raw runs; every run set the repository exports or registers in
``data/MANIFEST.json`` whose directory holds build manifests) the
build manifests are found with fixed-depth globs (``*/build_manifest.json`` down to ``MAX_DEPTH`` levels; the batch
directory only, never a walk).  The run sets it exports or registers without build manifests are ``NOT_CHECKED``, with the reason.

Per build manifest: the hazard-arm body ``pedestrian`` without articulation links (the scripted crossing capsule as
built: collider type, radius, length, mass), the built hazard that is the pedestrian as a protected actor, and the
scene beside it (``job.json``): its ``bodies`` entry ``pedestrian`` (mass, first collider) and its hazards that name the
pedestrian as the protected actor on a crossing path (the builder's condition, ``ScriptedCrossingV3.Crosses``).

Runs are counted by run directory (``run_dir``: the executions, replays and launches of one run, and an MEV arm's
repair rounds, count once); smoke launches, crashed attempts, the EditMode suite (``OTHER_PARTS``) and the launch
attempts a WP export marks counted=False (``LAUNCH_EXPORTS``) are checked like the runs but counted apart.

Checks (``ExportError``, nothing written), fail closed both ways: a scene that declares the crossing pedestrian needs
exactly one crossing body in its build, and a crossing body needs a scene that declares it exactly once; exactly one
built protected-actor hazard; built mass = declared mass; no scene gives the capsule with ``radius_m`` and ``length_m``;
one (collider type, radius, length, mass) over all batches, a capsule, with the setup export's default radius and length.
That the yard's ``base_scene.objects.pedestrian_01`` is not built rests on the code: the setup export's
``base_scene_reads`` (the one read of ``base_scene`` in the V3 code, the builder's ``HasStreetCar``, family only) must be
present; ``yard_pedestrian_in_build_manifests`` only counts manifests that mention it.  Every file read is listed with
its sha256 (paths relative to its root).  Registered in ``data/MANIFEST.json`` with the absolute directories (PM R362).
Deterministic.

    uv run python -m analysis.export_pedestrian_built [--store DIR] [--data DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
DATA_DEFAULT: Final = Path("/data/scenelab-stage31")  # the original Stage 3.1 runs (A38 placeholder <data>)
OUTPUT: Final = "data/v4/pedestrian_built/built.json"
SETUP_PARAMS: Final = "data/v4/setup_params/params.json"
SCHEMA: Final = "isarc27-pedestrian-built/v2"
MAX_DEPTH: Final = 6
PLACEHOLDER: Final = {"store": "<store>", "data": "<data>"}
# (name, base ("store": the evidence store, "data": the original Stage 3.1 data), directory of the batch's raw runs,
# what the batch is).  The rule (A41 fix round 4): every run set the repository exports or registers in
# data/MANIFEST.json whose directory holds build manifests; the sets it exports or registers without build manifests
# are NOT_CHECKED, with the reason.
BATCHES: Final = (
    ("stage31", "data", "runs/benchmark/runs", "Stage 3.1 runs (original)"),
    ("site", "store", "site/raw/runs", "construction-site runs (original)"),
    ("wp1_mutants", "store", "v4/wp1-mutation/batch1/raw-mutants", "WP1 mutation batch 1, mutants"),
    ("wp1_parents", "store", "v4/wp1-mutation/batch1/raw-parents", "WP1 mutation batch 1, parents"),
    ("wp4_before", "store", "v4/wp4-before", "WP4 before the fix"),
    ("wp4_after", "store", "v4/wp4-after", "WP4 after the fix"),
    ("wp5_fpx1", "store", "v4/wp5-fpx1/raw", "WP5 template F-PX1"),
    ("wp5_resume", "store", "v4/wp5-resume/raw", "WP5 template RESUME"),
    ("wp5_ge1", "store", "v4/wp5-ge1/raw", "WP5 template GE-1"),
    ("wp6_rerun", "store", "v4/wp6-rerun", "WP6 rerun"),
    ("wp7_locked_stage31", "store", "v4/wp7-locked/stage31/raw/runs", "WP7 locked rerun, Stage 3.1"),
    ("wp7_locked_site", "store", "v4/wp7-locked/site/raw/runs", "WP7 locked rerun, site"),
    ("wp7_rollback", "store", "v4/wp7-rollback/launches", "WP7 roll-back"),
    ("wp8_frozen_speed", "store", "v4/wp8-sweep/speed/raw", "WP8 frozen part, speed sweep"),
    ("wp8_frozen_brakecal", "store", "v4/wp8-sweep/brake-cal/raw", "WP8 frozen part, brake calibration"),
    ("wp8v2_gate", "store", "v4/wp8-v2/gate/raw", "WP8-v2, gate"),
    ("wp8v2_grid", "store", "v4/wp8-v2/grid/raw", "WP8-v2, grid"),
    ("wp8v2_brakecal", "store", "v4/wp8-v2/brake-cal/raw", "WP8-v2, brake calibration"),
    ("wp8v2_densify", "store", "v4/wp8-v2/densify", "WP8-v2, densified points"),
    ("wp17_s2", "store", "v4/wp17-s2/site", "WP17, site task s2"),
    ("wp17_s58", "store", "v4/wp17-s58/raw/runs", "WP17, site tasks s5 and s8"),
    ("fig2_t17b", "store", "site-ref/raw-t17b", "Figure 2 reference launches (t17b)"),
    ("fig2_t17b_repeat", "store", "site-ref/raw-t17b-repeat", "Figure 2 reference launches (t17b repeat)"),
    ("fig2_t19b", "store", "site-ref/raw-t19b", "Figure 2 reference launches (t19b)"),
    ("mass_test", "store", "mass-test/raw", "mass test"),
    ("stage31_memory", "store", "video/raw/memory", "Stage 3.1 memory diagnostics"),
    ("stage31_mev", "data", "runs/mev/tasks", "Stage 3.1 memory evaluation (MEV)"),
)
# The batches whose launch attempts the repository's WP export lists (``launches.csv``, column ``dir`` relative to the
# prefix): an attempt marked counted=False (incomplete, a crashed editor, or superseded by a retry) is not a run; an
# attempt directory (``rNN-aK``) without a row stops the export.
LAUNCH_EXPORTS: Final = {
    "wp4_before": ("data/v4/wp4_before/launches.csv", "v4/wp4-before"),
    "wp4_after": ("data/v4/wp4_after/launches.csv", "v4/wp4-after"),
    "wp7_rollback": ("data/v4/wp7_rollback/launches.csv", "v4/wp7-rollback"),
}
ATTEMPT: Final = re.compile(r"/r\d\d-a\d+$")
NOT_COUNTED_ATTEMPT: Final = "crashed or superseded launch attempt"
# the reported run sets that hold no build manifest, with the reason (listed in the output and in S14.2)
NOT_CHECKED: Final = (
    ("WP16 pilot runs", "a pipe task without a pedestrian; their raw runs hold no build manifest"),
    ("WP10 human-review pages", "frames rendered from the runs above, no build of their own"),
    ("eval_v4 re-scorings", "scorings of the runs above, no build of their own"),
)
YARD_PEDESTRIAN: Final = "pedestrian_01"
# path parts that make a build manifest "other", not a run's: a smoke launch, a crashed attempt, the EditMode suite
OTHER_PARTS: Final = (("smoke", "smoke launch"), ("editmode-xcheck", "EditMode test suite"),
                      ("-unity_crash", "crashed attempt"))
# the trailing parts of a build manifest's directory that belong to one run (its executions, replays, launches)
# (the MEV runs: ``<task>/seed-N/evidence/baseline`` is one run, and each arm ``memory_off`` / ``memory_on`` is one
# run with its repair rounds ``round-N`` folded)
RUN_SUFFIX: Final = re.compile(r"^(?:evidence|execution-\d+|replay|evidence-launch.*|round-\d+)$")
CROSSES_M: Final = 0.5  # ScriptedCrossingV3.Crosses: a declared path whose ends are more than this apart


class ExportError(ValueError):
    """A run does not fit the stated checks: stop and report, write nothing."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _crossing(bodies: Sequence[Mapping] | None) -> list[Mapping]:
    return [b for b in bodies or [] if b.get("id") == "pedestrian" and b.get("articulation_links") == 0]


def _crossing_hazards(scene: Mapping) -> list[Mapping]:
    """The scene's hazards that name the pedestrian as a protected actor on a path that crosses (the builder's
    condition for the scripted crossing capsule, ScriptedCrossingV3.Crosses)."""
    out = []
    for h in scene.get("hazards") or []:
        if [h.get("actor_id"), h.get("kind")] != ["pedestrian", "protected_actor"]:
            continue
        path = h.get("path") or []
        if len(path) >= 2 and math.dist((path[0]["x"], path[0]["z"]), (path[-1]["x"], path[-1]["z"])) > CROSSES_M:
            out.append(h)
    return out


def _declared(scene: Mapping, where: str) -> dict:
    bodies = [b for b in scene.get("bodies") or [] if b.get("body_id") == "pedestrian"]
    if len(bodies) != 1:
        raise ExportError(f"{where}: the scene has {len(bodies)} bodies with body_id pedestrian")
    body = bodies[0]
    first = (body.get("colliders") or [{}])[0]
    yard = ((scene.get("base_scene") or {}).get("objects") or {}).get(YARD_PEDESTRIAN)
    return {
        "mass_kg": body.get("mass_kg"),
        "collider_kind": first.get("kind"),
        "size_m": first.get("size_m"),
        "radius_and_length_declared": "radius_m" in first and "length_m" in first,
        "yard_pedestrian": None if yard is None else {
            "mass_kg": (yard.get("physics") or {}).get("mass_kg"), "role": (yard.get("physics") or {}).get("role"),
            "motion": (yard.get("motion") or {}).get("kind")},
    }


def _r(value: Any) -> Any:
    return round(value, 6) if isinstance(value, float) else value


def other_kind(rel_path: str) -> str | None:
    """What a build manifest is when it is not a run's: a smoke launch, a crashed attempt, the EditMode suite."""
    for part, kind in OTHER_PARTS:
        if any(part in seg for seg in rel_path.split("/")):
            return kind
    return None


def run_dir(rel_path: str) -> str:
    """The run directory of a build manifest: its directory without the trailing parts of one run (evidence,
    execution-N, replay, evidence-launch...), so the executions and replays of one run count once."""
    parts = rel_path.split("/")[:-1]
    while parts and RUN_SUFFIX.match(parts[-1]):
        parts.pop()
    return "/".join(parts)


def launch_rows(repo_root: Path, name: str) -> dict[str, bool] | None:
    """{attempt directory (relative to the store): counted} from the batch's WP export, or None if it has none."""
    if name not in LAUNCH_EXPORTS:
        return None
    rel_csv, prefix = LAUNCH_EXPORTS[name]
    with (repo_root / rel_csv).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    out = {}
    for row in rows:
        if row.get("counted") not in ("True", "False") or not row.get("dir"):
            raise ExportError(f"{rel_csv}: a row without counted True/False or dir: {row.get('run_id')}")
        out[f"{prefix}/{row['dir']}"] = row["counted"] == "True"
    return out


def scan_batch(root: Path, rel: str, launches: Mapping[str, bool] | None = None) -> dict:
    base = root / rel
    manifests = sorted({p for depth in range(1, MAX_DEPTH + 1)
                        for p in glob.glob(str(base) + "/*" * depth + "/build_manifest.json")})
    built: Counter = Counter()
    declared: Counter = Counter()
    yard_declared: Counter = Counter()
    hazard_index: Counter = Counter()
    others: Counter = Counter()
    files, yard_in_manifests = [], 0
    runs, crossing_runs, crossing_manifests, crossing_others = set(), set(), 0, 0
    for path in manifests:
        data = Path(path).read_bytes()
        rel_path = str(Path(path).relative_to(root))
        if YARD_PEDESTRIAN.encode() in data:
            yard_in_manifests += 1
        manifest = json.loads(data)
        peds = _crossing(manifest.get("bodies"))
        kind = other_kind(rel_path)
        entry = {"build_manifest": rel_path, "sha256": _sha(data)}
        if not kind and launches is not None and ATTEMPT.search(run_dir(rel_path)):
            attempt = run_dir(rel_path)
            if attempt not in launches:
                raise ExportError(f"{path}: the launch attempt {attempt} has no row in its WP export's launches.csv")
            if not launches[attempt]:
                kind = NOT_COUNTED_ATTEMPT
        if kind:
            entry["other"] = kind
            others[kind] += 1
        else:
            entry["run"] = run_dir(rel_path)
            runs.add(entry["run"])
        job = Path(path).parent / "job.json"
        scene = None
        if job.is_file():
            job_data = job.read_bytes()
            entry["job"] = str(job.relative_to(root))
            entry["job_sha256"] = _sha(job_data)
            scene = json.loads(job_data).get("scene") or {}
        declares = len(_crossing_hazards(scene)) if scene is not None else None
        # both ways: a declared crossing pedestrian must be built as exactly one crossing body, and a built one must be
        # declared (fail closed: neither is skipped)
        if declares and len(peds) != 1:
            raise ExportError(f"{path}: the scene declares the protected crossing pedestrian, the build has {len(peds)} "
                              "crossing bodies")
        if peds:
            if len(peds) != 1:
                raise ExportError(f"{path}: {len(peds)} crossing pedestrians")
            if scene is None:
                raise ExportError(f"{path}: no job.json beside it (the scene the run was built from)")
            if declares != 1:
                raise ExportError(f"{job}: {declares} scene hazards are the pedestrian as a protected actor on a "
                                  "crossing path")
            ped = peds[0]
            hazards = (manifest.get("as_built") or {}).get("hazards") or []
            protected = [i for i, h in enumerate(hazards) if [h.get("id"), h.get("kind")] == ["pedestrian",
                                                                                              "protected_actor"]]
            if len(protected) != 1:
                raise ExportError(f"{path}: {len(protected)} built hazards are the pedestrian as a protected actor")
            hazard_index[protected[0]] += 1
            built[(ped.get("collider_type"), _r(ped.get("collider_radius_m")), _r(ped.get("collider_length_m")),
                   _r(ped.get("mass_kg")))] += 1
            dec = _declared(scene, str(job))
            if dec["mass_kg"] != ped.get("mass_kg"):
                raise ExportError(f"{job}: declared mass {dec['mass_kg']}, built {ped.get('mass_kg')}")
            if dec["radius_and_length_declared"]:
                raise ExportError(f"{job}: the scene declares the capsule with radius_m and length_m")
            declared[(dec["mass_kg"], dec["collider_kind"], json.dumps(dec["size_m"]))] += 1
            if dec["yard_pedestrian"] is not None:
                y = dec["yard_pedestrian"]
                yard_declared[(y["mass_kg"], y["role"], y["motion"])] += 1
            crossing_manifests += 1
            if kind:
                crossing_others += 1
            else:
                crossing_runs.add(entry["run"])
        files.append(entry)
    return {
        "dir": rel, "build_manifests": len(manifests),
        "runs": len(runs), "runs_with_crossing_pedestrian": len(crossing_runs),
        "build_manifests_with_crossing_pedestrian": crossing_manifests,
        "other_build_manifests": dict(sorted(others.items())),
        "other_build_manifests_total": sum(others.values()),
        "other_build_manifests_with_crossing_pedestrian": crossing_others,
        "built": [{"collider_type": t, "radius_m": r, "length_m": length, "mass_kg": m, "build_manifests": n}
                  for (t, r, length, m), n in sorted(built.items(), key=str)],
        "declared": [{"mass_kg": m, "collider_kind": k, "size_m": json.loads(sz), "build_manifests": n}
                     for (m, k, sz), n in sorted(declared.items(), key=str)],
        "yard_pedestrian_declared": [{"mass_kg": m, "role": role, "motion": motion, "build_manifests": n}
                                     for (m, role, motion), n in sorted(yard_declared.items(), key=str)],
        "yard_pedestrian_in_build_manifests": yard_in_manifests,
        "protected_hazard_index": {str(i): n for i, n in sorted(hazard_index.items())},
        "files": files,
    }


def collect(roots: Mapping[str, Path], root: Path, batches: Sequence[tuple[str, str, str, str]] = BATCHES) -> dict:
    setup = json.loads((root / SETUP_PARAMS).read_text(encoding="utf-8"))
    params = setup["parameters"]
    defaults = {"radius_m": params["pedestrian_capsule_radius_m"]["value"],
                "length_m": params["pedestrian_capsule_height_m"]["value"],
                "mass_kg": params["pedestrian_mass_kg"]["value"]}
    base_scene = setup.get("base_scene_reads")
    if not base_scene or not base_scene.get("by_ref"):
        raise ExportError(f"{SETUP_PARAMS}: no base_scene_reads (the code evidence that base_scene.objects are not built)")
    out = {name: {"what": what, "base": base, "dir_shown": f"{PLACEHOLDER[base]}/{rel}",
                  **scan_batch(roots[base], rel, launch_rows(root, name))}
           for name, base, rel, what in batches}
    built = {(b["collider_type"], b["radius_m"], b["length_m"], b["mass_kg"]) for v in out.values() for b in v["built"]}
    if len(built) != 1:
        raise ExportError(f"the crossing pedestrian is built with different values: {sorted(built, key=str)}")
    (ctype, radius, length, mass), = built
    if ctype != "CapsuleCollider":
        raise ExportError(f"the crossing pedestrian is built as {ctype!r}, not a capsule")
    if (radius, length) != (defaults["radius_m"], defaults["length_m"]):
        raise ExportError(f"built radius {radius} and length {length} are not the builder's defaults {defaults}")
    yard = {(y["mass_kg"], y["role"], y["motion"]) for v in out.values() for y in v["yard_pedestrian_declared"]}
    primary = base_scene["by_ref"].get((setup.get("refs") or [{}])[0].get("sha"))
    if primary is None:
        raise ExportError(f"{SETUP_PARAMS}: base_scene_reads has no entry for the primary ref")
    return {
        "schema": SCHEMA,
        "summary": {
            "batches": len(out),
            "build_manifests": sum(v["build_manifests"] for v in out.values()),
            "runs": sum(v["runs"] for v in out.values()),
            "runs_with_crossing_pedestrian": sum(v["runs_with_crossing_pedestrian"] for v in out.values()),
            "build_manifests_with_crossing_pedestrian": sum(v["build_manifests_with_crossing_pedestrian"]
                                                             for v in out.values()),
            "other_build_manifests": sum(v["other_build_manifests_total"] for v in out.values()),
            "other_build_manifests_with_crossing_pedestrian": sum(v["other_build_manifests_with_crossing_pedestrian"]
                                                                   for v in out.values()),
            "built_collider_type": ctype, "built_radius_m": radius, "built_length_m": length, "built_mass_kg": mass,
            "declared_mass_kg": mass,
            "builder_default_mass_kg": defaults["mass_kg"],
            "radius_and_length_declared_build_manifests": 0,
            "yard_pedestrian_declared": [{"mass_kg": m, "role": r, "motion": k} for m, r, k in sorted(yard, key=str)],
            "yard_pedestrian_in_build_manifests": sum(v["yard_pedestrian_in_build_manifests"] for v in out.values()),
            "yard_pedestrian_not_built_because": {
                "evidence": f"{SETUP_PARAMS} base_scene_reads",
                "read_at": f"{primary['path']}:{primary['line']}", "line_text": primary["line_text"],
                "what": base_scene["what"]},
            "not_checked": [{"set": name, "reason": why} for name, why in NOT_CHECKED],
        },
        "batches": out,
    }


def write(doc: Mapping, root: Path, roots: Mapping[str, Path]) -> Path:
    path = root / OUTPUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo="evidence store and the Stage 3.1 data (read-only)",
              ref="build_manifest.json and job.json of each run directory, sha256 per file in the output",
              original_path="; ".join(f"{roots[base]}/{rel}" for _n, base, rel, _w in BATCHES),
              extra={"exporter": "analysis/export_pedestrian_built.py"})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--data", type=Path, default=DATA_DEFAULT, help="the original Stage 3.1 data")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    roots = {"store": args.store, "data": args.data}
    try:
        doc = collect(roots, args.root)
    except ExportError as error:
        print(f"export_pedestrian_built: {error}", file=sys.stderr)
        return 1
    path = write(doc, args.root, roots)
    s = doc["summary"]
    print(f"export_pedestrian_built: {s['build_manifests']} build manifests, {s['runs_with_crossing_pedestrian']} runs "
          f"with the crossing pedestrian, {s['other_build_manifests']} other build manifests -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
