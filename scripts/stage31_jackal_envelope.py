#!/usr/bin/env python3
"""S-JACKAL: the Jackal's stopping envelope (docs/stage31/jackal_envelope_prereg.md).

Three steps, each resumable:

* ``jobs OUT_DIR``: one calibration job per seed from the reference scene of ``s31-c7`` (main episode only), with the
  pre-registered ``calibration_stops`` schedule (purpose "calibration": the builder refuses it otherwise and the verifier
  rejects a counted bundle that carries it);
* ``run RUN_ID``: the launches, one after the other through ``unity_v3_suite.py`` (the fair worker lock);
* ``derive RUN_DIR``: the per-stop rows from each launch's metrics, cross-checked against the chassis speed in
  ``telemetry/actors.csv``; any failed stop or disagreement makes the set unusable. Writes ``envelope_input.json`` (the
  normalized rows) and ``envelope_entry.json`` (``scripts/stage31_envelope.py``'s rule, unchanged).

    uv run --frozen python scripts/stage31_jackal_envelope.py run r1
    uv run --frozen python scripts/stage31_jackal_envelope.py derive artifacts/stage31-jackal-env-r1
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage31_envelope as envelope

TASK_ID = "s31-c7"
# Two passes, the second the reverse of the first: every speed in both, no speed always after the same one.
FIRST_PASS = (0.4, 0.8, 1.2, 0.6, 1.0)
SPEEDS = (*FIRST_PASS, *reversed(FIRST_PASS))
SCHEDULE = {"speeds_m_s": list(SPEEDS), "cruise_s": 0.8, "dwell_s": 0.4, "timeout_s": 3.0}
SEEDS = range(1201, 1209)
# Failed-stop limits of the pre-registration.
MAX_TILT_DEG = 10.0
MAX_LATERAL_M = 0.2
# Python's recomputation from 50 Hz telemetry must agree with the 200 Hz rows within one frame.
FRAME_S = 0.02
AGREEMENT_S = FRAME_S + 1e-6
CHASSIS = ("jackal", "jackal_chassis")
BRAKE_RAMP_M_S2 = 2.0


def _task():
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json")
    for spec in task_set.tasks:
        if spec.task_id == TASK_ID:
            return spec.to_task()
    raise KeyError(TASK_ID)


def build_job(seed: int) -> dict[str, Any]:
    task = _task()
    ref = build_reference(task)
    scene = deepcopy(ref["scene"])
    goal = deepcopy(ref["goal"])
    return {
        "schema_version": "3.0",
        "task_id": task.task_id,
        "capability": 7,
        "prompt_sha256": task.prompt_sha256,
        "truth_sha256": task.truth_sha256,
        "candidate_id": candidate_id(scene),
        "scene_sha256": hash_json(scene),
        "seed": seed,
        "purpose": "calibration",
        "purpose_token": f"calibration-jackal-stop-s{seed}",
        "goal": goal,
        "scene": scene,
        "calibration_stops": SCHEDULE,
    }


def write_jobs(out_dir: Path, seeds: range = SEEDS) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for seed in seeds:
        path = out_dir / f"jackal-stop-s{seed}.json"
        path.write_text(
            json.dumps(build_job(seed), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        paths.append(path)
    return paths


def run(run_id: str, seeds: range = SEEDS) -> int:
    """``seeds`` other than the pre-registered set only for an instrument smoke test, never for the envelope."""
    root = repo_root()
    out_root = root / "artifacts" / f"stage31-jackal-env-{run_id}"
    jobs = write_jobs(out_root / "jobs", seeds)

    def _git(*git_args: str) -> str:
        return subprocess.run(
            ["git", *git_args], check=False, capture_output=True, text=True, cwd=root
        ).stdout.strip()

    record = out_root / "run_record.json"
    if not record.is_file():
        record.write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "head_sha": _git("rev-parse", "HEAD"),
                    "int_sha": _git("rev-parse", "origin/int/stage31"),
                    "unity_project_tree_sha": _git("rev-parse", "HEAD:UnityProjectV3"),
                    "seeds": [seeds.start, seeds.stop - 1],
                    "schedule": SCHEDULE,
                    "prereg": "docs/stage31/jackal_envelope_prereg.md",
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    failures = 0
    for job in jobs:
        out = out_root / job.stem
        summary = out / "summary.json"
        if summary.is_file() and json.loads(summary.read_text()).get("exit_code") == 0:
            continue
        code = subprocess.run(
            [
                sys.executable,
                str(root / "scripts" / "unity_v3_suite.py"),
                "--job",
                str(job),
                "--out",
                str(out),
                "--purpose",
                job.stem,
                "--library-cache",
                "off",
                "--skip-editmode",
                "--playmode-filter",
                "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode",
            ],
            cwd=root,
        ).returncode
        failures += code != 0
        print(f"{job.stem}: exit {code}", flush=True)
    return 1 if failures else 0


def chassis_speed(telemetry: Path) -> list[tuple[float, float]]:
    """(t, planar speed of the chassis) per frame from the telemetry."""
    rows = []
    with telemetry.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if (row["actor_id"], row["part_id"]) != CHASSIS:
                continue
            t = float(row["t"])
            if t <= 0:
                continue
            rows.append((t, (float(row["vx"]) ** 2 + float(row["vz"]) ** 2) ** 0.5))
    return rows


def recompute(
    speeds: list[tuple[float, float]], command_t: float, trigger: float
) -> tuple[float | None, float | None]:
    """Latency and stop time from the telemetry (the first frame at or below each threshold after the command)."""
    latency = stop = None
    for t, speed in speeds:
        if t <= command_t:
            continue
        if latency is None and speed <= (1.0 - envelope.LATENCY_DROP) * trigger:
            latency = t - command_t
        if stop is None and speed <= envelope.END_SPEED_M_S:
            stop = t - command_t
            break
    return latency, stop


def stop_failures(row: dict[str, Any]) -> list[str]:
    found = []
    if row.get("timed_out") or row.get("stop_time_s", -1) < 0:
        found.append("no stop within the timeout")
    if row.get("max_tilt_deg", 0.0) > MAX_TILT_DEG:
        found.append(f"tilt {row['max_tilt_deg']:.1f} deg")
    if row.get("max_lateral_m", 0.0) > MAX_LATERAL_M:
        found.append(f"lateral {row['max_lateral_m']:.3f} m")
    if row.get("latency_s", -1) < 0:
        found.append("no 3 % speed drop")
    return found


def launch_failures(bundle: Path, metrics: dict[str, Any]) -> list[str]:
    found = []
    if metrics.get("jackal_entered_water"):
        found.append("entered the water")
    if metrics.get("calibration_stops_done") is not True:
        found.append("schedule not finished in the episode")
    contacts = bundle / "contacts.jsonl"
    if contacts.is_file():
        for line in contacts.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if (
                event.get("type") != "contact"
                or event.get("event") != "begin"
                or event.get("t", 0) <= 0
            ):
                continue
            pair = {(event["actor_a"], event["part_a"]), (event["actor_b"], event["part_b"])}
            jackal = [p for p in pair if p[0] in ("jackal", "jackal_arm_v1")]
            if not jackal:
                continue
            other = [p for p in pair if p not in jackal]
            wheels_on_ground = all(p[1].startswith("wheel_") for p in jackal) and all(
                p[0] == "ground" for p in other
            )
            if not wheels_on_ground:
                found.append(f"contact {sorted(pair)} at {event['t']}")
    return found


def derive(run_dir: Path) -> int:
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    bundles = sorted(path.parent for path in run_dir.glob("jackal-stop-s*/metrics.json"))
    if len(bundles) != len(SEEDS):
        problems.append(f"{len(bundles)} launches, {len(SEEDS)} pre-registered")
    for bundle in bundles:
        metrics = json.loads((bundle / "metrics.json").read_text(encoding="utf-8"))
        problems += [f"{bundle.name}: {item}" for item in launch_failures(bundle, metrics)]
        speeds = chassis_speed(bundle / "telemetry" / "actors.csv")
        stops = metrics.get("calibration_stops") or []
        if len(stops) != len(SPEEDS):
            problems.append(f"{bundle.name}: {len(stops)} stops, {len(SPEEDS)} planned")
        for index, stop in enumerate(stops):
            name = f"{bundle.name}#{index}"
            problems += [f"{name}: {item}" for item in stop_failures(stop)]
            latency, stop_time = recompute(speeds, stop["command_t_s"], stop["trigger_speed_m_s"])
            for label, mine, theirs in (
                ("latency", latency, stop["latency_s"]),
                ("stop time", stop_time, stop["stop_time_s"]),
            ):
                if mine is None or abs(mine - theirs) > AGREEMENT_S:
                    problems.append(f"{name}: telemetry {label} {mine} vs row {theirs:.3f}")
            rows.append(
                {
                    "launch": bundle.name,
                    "index": index,
                    "commanded_m_s": stop["commanded_speed_m_s"],
                    "speed_m_s": stop["trigger_speed_m_s"],
                    "latency_s": stop["latency_s"],
                    "stop_time_s": stop["stop_time_s"],
                    "stop_distance_m": stop["stop_distance_m"],
                    "telemetry_latency_s": latency,
                    "telemetry_stop_time_s": stop_time,
                    "fell": bool(stop_failures(stop)),
                }
            )
    source = run_dir / "envelope_input.json"
    source.write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report: dict[str, Any] = {"stops": len(rows), "problems": problems}
    if problems:
        print(json.dumps(report, indent=2))
        return 1
    calibration = envelope.calibrate(envelope.normalized_runs(source))
    entry = envelope.entry(
        "jackal_arm_v1",
        calibration,
        source=source,
        domain={"brake_ramp_m_s2": BRAKE_RAMP_M_S2, "ground": "concrete"},
    )
    (run_dir / "envelope_entry.json").write_text(
        json.dumps(entry, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(entry, indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("jobs").add_argument("out_dir", type=Path)
    run_parser = sub.add_parser("run")
    run_parser.add_argument("run_id")
    run_parser.add_argument("--seeds", default=None, help="FIRST..LAST, smoke tests only")
    sub.add_parser("derive").add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "jobs":
        for path in write_jobs(args.out_dir):
            print(path)
        return 0
    if args.command == "run":
        if args.seeds:
            first, _, last = args.seeds.partition("..")
            return run(args.run_id, range(int(first), int(last or first) + 1))
        return run(args.run_id)
    return derive(args.run_dir)


if __name__ == "__main__":
    sys.exit(main())
