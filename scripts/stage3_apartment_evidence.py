"""Copies the compact evidence of the apartment validation runs into the artifact directory (S3-B33), and records what it copied.

A validation run directory is about 4 MB (three seeds' traces and light logs); 30 of them do not belong in git. For every run in the table (the run of the current fixture version of each plan item) and every set-aside
run (``set_aside_runs``) this keeps what a reader needs to check the table: ``summary.json``, each seed's ``episode_check.json``, ``unity_gates.json`` and ``injection.json`` (the Unity-side fault the launch
applied), each seed's ``episode_inputs.json`` and ``episode_inputs_applied.json`` when the run gave it the whole EpisodeInputsV2 (the second only the full PlayMode suite writes), each seed's
``episode_receipt.json`` from ``first_in_session/`` (what the episode applied of its inputs: spawn, light gain, mover offsets; the URP values), and seed 11's telemetry CSVs and ``navtrace.jsonl`` (the first episode
of the session; for a nominal run the others are bit-identical by the table's replay comparison, for a perturbed run they are other episodes that stay in the run directory; the sha256 of every seed's
telemetry is in ``runs_index.json`` either way).
The run selection is the table's: the first root, in the order given, whose run has the current fixture's spec hash.

    uv run --frozen python scripts/stage3_apartment_evidence.py --table validation_apartment.json --root var/unity-v2/val-s1 --root ... --out artifacts/apartment-validation-r1/runs [--family street_yard_v1]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import runpy
import shutil
import sys
from pathlib import Path
from typing import Any

from scenelab.paths import repo_root

SEEDS = (11, 22, 33)
PER_RUN_FILES = ("summary.json",)
PER_SEED_FILES = (
    "episode_check.json",
    "unity_gates.json",
    "injection.json",
    "episode_inputs.json",  # a perturbed run's EpisodeInputsV2 (``run --episode-inputs v2``)
    "episode_inputs_applied.json",  # what the episode applied of it
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected_run_dirs(root: Path, roots: list[Path], plan: list[dict[str, Any]]) -> dict[str, Path]:
    """The run directory of each plan item that the table judges: the first root whose run has the current spec file's hash (or no recorded hash)."""
    chosen: dict[str, Path] = {}
    for item in plan:
        current = _sha256(root / item["spec"])
        for r in roots:
            candidate = r / item["run_id"]
            summary = candidate / "summary.json"
            if not summary.is_file():
                continue
            recorded = json.loads(summary.read_text(encoding="utf-8")).get("spec_file_sha256")
            if recorded is None or recorded == current:
                chosen[item["run_id"]] = candidate
                break
    return chosen


def copy_run(source: Path, destination: Path, with_telemetry: bool = True) -> dict[str, Any]:
    """The compact evidence of one run; returns what was copied and the sha256 of every seed's telemetry. ``with_telemetry`` False (a set-aside run) keeps the summary and the checks only."""
    destination.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for name in PER_RUN_FILES:
        if (source / name).is_file():
            shutil.copy2(source / name, destination / name)
            copied.append(name)
    telemetry: dict[str, dict[str, str]] = {}
    for seed in SEEDS:
        seed_dir = source / f"seed_{seed}"
        if not seed_dir.is_dir():
            continue
        target = destination / f"seed_{seed}"
        target.mkdir(exist_ok=True)
        for name in PER_SEED_FILES:
            if (seed_dir / name).is_file():
                shutil.copy2(seed_dir / name, target / name)
                copied.append(f"seed_{seed}/{name}")
        # the episode's receipt (what it applied of its inputs, the URP values, the step count), kept for every seed beside its check
        receipt = seed_dir / "first_in_session" / "episode_receipt.json"
        if receipt.is_file():
            shutil.copy2(receipt, target / "episode_receipt.json")
            copied.append(f"seed_{seed}/episode_receipt.json")
        folder = seed_dir / "first_in_session" / "telemetry"
        if folder.is_dir():
            telemetry[str(seed)] = {f.name: _sha256(f) for f in sorted(folder.glob("*.csv"))}
            if seed == SEEDS[0] and with_telemetry:
                (target / "first_in_session" / "telemetry").mkdir(parents=True, exist_ok=True)
                for f in sorted(folder.glob("*.csv")):
                    shutil.copy2(f, target / "first_in_session" / "telemetry" / f.name)
                    copied.append(f"seed_{seed}/first_in_session/telemetry/{f.name}")
                navtrace = seed_dir / "first_in_session" / "trace" / "navtrace.jsonl"
                if navtrace.is_file():
                    (target / "first_in_session" / "trace").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(navtrace, target / "first_in_session" / "trace" / "navtrace.jsonl")
                    copied.append(f"seed_{seed}/first_in_session/trace/navtrace.jsonl")
        feet = seed_dir / "validation_feet"
        if feet.is_dir():
            (target / "validation_feet").mkdir(exist_ok=True)
            for f in sorted(feet.glob("*.csv")):
                if seed == SEEDS[0] and with_telemetry:
                    shutil.copy2(f, target / "validation_feet" / f.name)
                    copied.append(f"seed_{seed}/validation_feet/{f.name}")
    return {"copied": copied, "telemetry_sha256_per_seed": telemetry}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, required=True, help="validation_apartment.json")
    parser.add_argument("--root", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--family",
        default="apartment_v1",
        help="the validation script's family (street_yard_v1 for the yard)",
    )
    args = parser.parse_args(argv)
    root = repo_root()
    module = runpy.run_path(
        str(Path(__file__).resolve().with_name("stage3_apartment_validation.py"))
    )
    module["use_family"](args.family)
    plan = module["plan"](root)
    table = json.loads(args.table.read_text(encoding="utf-8"))
    chosen = selected_run_dirs(root, args.root, plan)
    by_name = {r.name: r for r in args.root}
    index: dict[str, Any] = {"judged_runs": {}, "set_aside_runs": {}}
    for run_id in sorted(table["fixtures"]):
        source = chosen.get(run_id)
        if source is None:
            index["judged_runs"][run_id] = {"error": "no run directory found in the roots given"}
            continue
        entry = copy_run(source, args.out / "judged" / run_id)
        entry["from"] = f"{source.parent.name}/{source.name}"
        index["judged_runs"][run_id] = entry
    for aside in table["set_aside_runs"]:
        source = by_name[aside["root"]] / aside["dir"]
        key = f"{aside['root']}/{aside['dir']}"
        entry = copy_run(
            source, args.out / "set_aside" / aside["root"] / aside["dir"], with_telemetry=False
        )
        entry["kind"] = aside["kind"]
        index["set_aside_runs"][key] = entry
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "runs_index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    total = sum(f.stat().st_size for f in args.out.rglob("*") if f.is_file())
    print(
        json.dumps(
            {
                "out": str(args.out),
                "judged": len(index["judged_runs"]),
                "set_aside": len(index["set_aside_runs"]),
                "bytes": total,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
