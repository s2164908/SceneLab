"""Spike S-URP: apply the URP shadow settings at runtime and check the template hash stays put (S3-B24).

One disposable workspace of ``UnityProjectV2/`` and a series of PlayMode launches of the
``SceneLab.V2.SpikeTests`` assembly's ``UrpOverrideSpikeTests``: two control launches that apply nothing,
then ``--jobs`` launches per route (``clone``: an in-memory copy of the pipeline asset made current;
``restore``: the active asset edited in memory and put back), each with its own shadow distance and
cascade count from the plan's ranges (5 to 150 m, 1 to 4). After every launch the template hash
(``template_sha256`` of the workspace: Assets, Packages, ProjectSettings) is compared with the hash before
the first launch; a route passes when every launch passes its in-process checks (the applied values read
back, the shadow drawn no farther than the applied distance, the original state restored) and no hash
moved. A changed file is named. Run it under the worker lock (runbook rule 3).

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_surp.py --out var/unity-v2/s-urp-001
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.cli import emit
from scenelab.contracts.common import canonical_json_bytes
from scenelab.paths import repo_root, var_dir
from scenelab.workers import unity_cli
from scenelab.workers.runtime import load_runtime_lock, template_sha256, verify_runtime

ASSEMBLY = "SceneLab.V2.SpikeTests"
TEST_FILTER = "SceneLab.V2.SpikeTests.UrpOverrideSpikeTests"
# (shadow distance in metres, cascade count): the plan's ranges, ten of them.
VALUES = [
    (5.0, 1),
    (10.0, 2),
    (20.0, 3),
    (35.0, 4),
    (50.0, 4),
    (75.0, 2),
    (100.0, 3),
    (120.0, 1),
    (150.0, 4),
    (30.0, 2),
]
ROUTES = ("clone", "restore")


def file_hashes(root: Path) -> dict[str, str]:
    """Per-file SHA-256 of what ``template_sha256`` hashes, to name a file that changed."""
    hashes: dict[str, str] = {}
    for directory in ("Assets", "Packages", "ProjectSettings"):
        for path in sorted((root / directory).rglob("*")):
            if path.is_file():
                hashes[path.relative_to(root).as_posix()] = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
    return hashes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--jobs", type=int, default=10, help="launches per route (max 10)")
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=240.0, help="per launch")
    parser.add_argument(
        "--max-failed-launches",
        type=int,
        default=3,
        help="stop after this many launches that exit non-zero",
    )
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args(argv)

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        emit({"error": f"{out} is not empty"})
        return 2
    out.mkdir(parents=True, exist_ok=True)
    template = (repo_root() / "UnityProjectV2").resolve()
    lock = load_runtime_lock(args.runtime_lock)
    verification = verify_runtime(lock)
    if not verification.valid:
        emit({"error": "runtime verification failed"})
        return 1
    workspace = unity_cli.prepare_workspace(
        template,
        spec_bytes=canonical_json_bytes({}),
        episode_bytes=canonical_json_bytes({}),
        var_root=var_dir(),
    )
    before_hash = template_sha256(workspace.root)
    before_files = file_hashes(workspace.root)
    plan: list[tuple[str, float, int]] = [("none", 50.0, 4), ("none", 50.0, 4)]
    for route in ROUTES:
        plan.extend((route, distance, cascades) for distance, cascades in VALUES[: args.jobs])
    launches: list[dict[str, Any]] = []
    failed_launches = 0
    for index, (route, distance, cascades) in enumerate(plan):
        if failed_launches >= args.max_failed_launches:
            break  # the worker lock is not held for a spike that does not run
        name = f"{index:02d}-{route}-{distance:g}m-{cascades}c"
        launch_out = workspace.out / name
        launch_out.mkdir()
        started = time.monotonic()
        result = unity_cli.run_stage(
            lock,
            workspace,
            name,
            [
                "-batchmode",
                "-runTests",
                "-projectPath",
                str(workspace.root),
                "-testPlatform",
                "PlayMode",
                "-assemblyNames",
                ASSEMBLY,
                "-testFilter",
                TEST_FILTER,
                "-testResults",
                str(launch_out / "playmode.xml"),
                "-sceneLabOut",
                str(launch_out),
                "-sceneLabUrpRoute",
                route,
                "-sceneLabUrpDistance",
                f"{distance:g}",
                "-sceneLabUrpCascades",
                str(cascades),
                "-logFile",
                str(launch_out / "playmode.log"),
            ],
            timeout_s=args.timeout_s,
        )
        seconds = round(time.monotonic() - started, 1)
        failed_launches += result.exit_code != 0
        after_hash = template_sha256(workspace.root)
        changed: list[str] = []
        if after_hash != before_hash:
            now = file_hashes(workspace.root)
            changed = sorted(
                path
                for path in set(before_files) | set(now)
                if before_files.get(path) != now.get(path)
            )
        report: dict[str, Any] = {}
        report_path = launch_out / "s_urp.json"
        if report_path.is_file():
            report = json.loads(report_path.read_text(encoding="utf-8"))
        launches.append(
            {
                "launch": name,
                "route": route,
                "requested_distance_m": distance,
                "requested_cascades": cascades,
                "exit_code": result.exit_code,
                "seconds": seconds,
                "template_sha256_after": after_hash,
                "hash_unchanged": after_hash == before_hash,
                "changed_files": changed,
                "applied_distance_m": report.get("applied", {}).get("shadow_distance_m"),
                "applied_cascades": report.get("applied", {}).get("shadow_cascades"),
                "restored_exactly": report.get("restored_exactly"),
                "cutoff_distance_m": report.get("cutoff_distance_m"),
                "effect_consistent_with_distance": report.get("effect_consistent_with_distance"),
            }
        )
        target = out / name
        target.mkdir()
        for source in sorted(launch_out.iterdir()):
            if source.is_file() and source.name != "playmode.log":
                shutil.copy2(source, target / source.name)
        log = launch_out / "playmode.log"
        if log.is_file() and (result.exit_code != 0 or index < 3):
            shutil.copy2(log, target / "playmode.log")

    def cutoff_rises_with_distance(route: str) -> bool:
        """The farthest drawn shadow never moves in when the applied distance grows (up to 50 m)."""
        rows = sorted(
            (
                row
                for row in launches
                if row["route"] == route and row["requested_distance_m"] <= 50
            ),
            key=lambda row: row["requested_distance_m"],
        )
        cutoffs = [row["cutoff_distance_m"] for row in rows if row["cutoff_distance_m"] is not None]
        return all(a <= b for a, b in pairwise(cutoffs))

    def route_passes(route: str) -> bool:
        rows = [row for row in launches if row["route"] == route]
        planned = sum(1 for item in plan if item[0] == route)
        return (
            len(rows) == planned
            and cutoff_rises_with_distance(route)
            and all(
                row["exit_code"] == 0
                and row["hash_unchanged"]
                and row["restored_exactly"] in (True, None)
                and row["effect_consistent_with_distance"] is not False
                and (
                    route == "none"
                    or (
                        row["applied_distance_m"] == row["requested_distance_m"]
                        and row["applied_cascades"] == row["requested_cascades"]
                    )
                )
                for row in rows
            )
        )

    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "item": "S3-B24 S-URP",
        "template": template.name,
        "template_sha256": before_hash,
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "workspace": str(workspace.root),
        "jobs_per_route": args.jobs,
        "launches": launches,
        "launches_planned": len(plan),
        "routes": {route: route_passes(route) for route in ("none", *ROUTES)},
    }
    summary["passed"] = all(summary["routes"].values())
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
