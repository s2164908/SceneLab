"""Draw the V3-D blind-review sample and write the frame request for the Video lane.

    uv run python -m study.blind.build_sample --vgr-sql <scratch>/visual_gate_reports.sql

Inputs are read only: the Stage 3.1 and site run records in data/, the pilot runs.csv and frames,
and the offline extract of table visual_gate_reports from the pinned cold-mirror dump (the
extract stays outside the repository, as for the first human study).  Outputs go to the key
directory, which Lane H cannot read: sample.json (units, verdicts, weights, skips, input hashes)
and video_request.json (the hazard executions the Video lane replays under R42).
"""

import argparse
import csv
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from analysis.manifest import sha256_file
from study.blind.sample import (
    SEED,
    Quota,
    census,
    pipe_unit,
    record_units,
    sample_units,
    unit_to_dict,
)
from study.build_items import DUMP_SHA256, TIMES, load_bundles, read_copy_table

REPO = Path(__file__).resolve().parents[2]
KEY_DIR = Path("/mnt/cold/scenelab-isarc27/human/blind-v2")
PILOT_RAW = Path("/data/scenelab-evidence/pilot-v1/raw")
DUMP = Path("/mnt/cold/scenelab-mirror/postgres/scenelab-20261102T033144.dump")

QUOTAS = (
    Quota("stage31", "pass", 6),
    Quota("stage31", "fail", 6),
    Quota("site", "pass", 6),
    Quota("pipe", "pass", 4),
    Quota("pipe", "fail", 4),
    Quota("pipe", "abstain", 4),
)

# Every Stage 3.1 / site hazard episode lasts 30.0 s (checked over all records), so the frame
# times are fixed and do not depend on the verdict.
EPISODE_S = 30.0
FRAME_SPEC = {
    "camera": "the episode's own camera only (no camera patch in v3): a static camera fitted to "
              "the scene for capabilities 2 and 4, a camera following the first actor otherwise",
    "capture": "PNG, 1280x720, 10 fps, the whole 30 s hazard episode, raw Unity frames with no "
               "overlays; Lane D picks the frames",
    "picked_times_s": [round(EPISODE_S * k / 7, 3) for k in range(8)],
    "picked_names": "view_k0.png .. view_k7.png (nearest captured frame to each time)",
    "episode": "the full 30 s hazard episode; never cut at the verdict; no control episode",
    "delivery": "frames/<unit_id>/ under the key directory, with frames.sha256 and launches.json "
                "(every R42 launch and its verdict)",
    "replay_rule": "R42: up to 5 launches, keep the first whose verdict matches the archive, "
                   "record every launch; 5 mismatches -> report, D takes the next unit",
}


def _records_digest(paths: Sequence[Path]) -> str:
    h = hashlib.sha256()
    for path in sorted(paths):
        h.update(path.name.encode() + b"\0" + sha256_file(path).encode() + b"\n")
    return h.hexdigest()


def video_request(units) -> list[dict]:
    rows = []
    for u in units:
        if u.family == "pipe":
            continue
        record = json.loads((REPO / "data" / u.family / "records" / f"{u.run_id}.json").read_text())
        hazard = [e for e in record["executions"] if e["purpose"] == "hazard"]
        execution = hazard[u.exec_index]
        evidence = Path(execution["evidence_dir"])
        rows.append({
            "unit_id": u.unit_id,
            "family": u.family,
            "task_id": u.task_id,
            "hazard_execution_index": u.exec_index,
            "evidence_dir": str(evidence),
            "job_sha256": sha256_file(evidence / "job.json"),
            "archived_outcome_code": execution["verification"].get("outcome_code"),
            "archived_execution_verdict": u.verdicts["verify_v3_execution"],
        })
    return rows


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vgr-sql", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=KEY_DIR)
    args = parser.parse_args(argv)

    dump_sha = sha256_file(DUMP)
    if dump_sha != DUMP_SHA256:
        raise AssertionError(f"dump sha256 {dump_sha} is not the pinned {DUMP_SHA256}")
    units = []
    record_paths = []
    for family in ("stage31", "site"):
        records = REPO / "data" / family / "records"
        record_paths += list(records.glob("*.json"))
        units += record_units(records, family)
    with open(PILOT_RAW / "runs.csv", newline="") as f:
        runs = list(csv.DictReader(f))
    bundles = load_bundles(read_copy_table(args.vgr_sql.read_text()), runs, PILOT_RAW)
    units += [pipe_unit(b) for b in bundles]
    pipe_frames = {f"{b.run_id}:{b.replay}": b.frames for b in bundles}

    sampled, skips = sample_units(units, QUOTAS, seed=SEED)
    population = census(units)
    weights = {
        f"{q.family}/{q.stratum}": {"N": population[q.family][q.stratum], "n": q.n,
                                   "weight": population[q.family][q.stratum] / q.n}
        for q in QUOTAS
    }
    sample = {
        "schema": "blind-v2/sample/v1",
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "seed": SEED,
        "quotas": [q.__dict__ for q in QUOTAS],
        "population": population,
        "weights": weights,
        "units": [unit_to_dict(u) for u in sampled],
        "pipe_frames": {
            u.unit_id: {f"{cam}_k{TIMES.index(t)}": str(path)
                        for (cam, t), path in sorted(pipe_frames[u.unit_id].items())}
            for u in sampled if u.family == "pipe"
        },
        "skips": skips,
        "inputs": {
            "records_digest": _records_digest(record_paths),
            "pilot_runs_csv_sha256": sha256_file(PILOT_RAW / "runs.csv"),
            "vgr_extract_sha256": sha256_file(args.vgr_sql),
            "dump_sha256": dump_sha,
        },
    }
    request = {
        "schema": "blind-v2/video-request/v1",
        "frame_spec": FRAME_SPEC,
        "executions": video_request(sampled),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "sample.json").write_text(json.dumps(sample, indent=2) + "\n")
    (args.out / "video_request.json").write_text(json.dumps(request, indent=2) + "\n")
    print(f"sampled {len(sampled)} units, {len(skips)} skips; population {population}")
    print(f"wrote {args.out / 'sample.json'} and {args.out / 'video_request.json'}")


if __name__ == "__main__":
    main()
