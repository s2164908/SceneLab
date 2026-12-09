"""The held-out dry run (S3-B35; 07 row S3-B35: "Dry run of seed 66 on one reference per robot"), through real Unity.

Two subcommands:

``run``    each reference through ``scripts/unity_v2_suite.py``: Build and EditMode once, then one fresh PlayMode launch per
           seed (default 44, 55 and 66: the whole DVC-heldout set, seed 66 the acceptance) with ``--episode-inputs v2
           --dm1a-promoted``. Each launch gets the whole EpisodeInputsV2 (the held-out jitter, seed 66's controller swap and,
           with DM1a counted as promoted for the dry run, the held-out camera). It runs the one test
           ``Episode_AppliesTheEpisodeInputs``, whose episode is the session's first (``first_in_session``) and which asserts
           what was applied. A spec with a humanoid runs with A02 staged (DEC-40). A run whose ``summary.json`` exists is
           skipped. Start it under the worker lock.
``table``  reads the runs and writes ``heldout_dry_run.json`` and the small evidence into ``--out``. For every seed:
           * E1's episode check on the first episode (``scripts/unity_v2_episode_check.py``): hard failures and DVC-valid.
           * What the template applied (``episode_receipt.json``'s ``episode_inputs``).
           * The controller each robot ran and the held-out camera's samples.
           * DM1a and DM1b per camera.
           For every reference, DVC-heldout overall and by component (``replay.dvc_heldout``: seeds 44 and 55 jitter only,
           66 the controller swap).

    uv run --frozen python scripts/stage3_heldout_dry_run.py run --root ~/Dev/projects/SceneLab-runs/s3b35-run/var/heldout-r1
    uv run --frozen python scripts/stage3_heldout_dry_run.py table --root <same> --out artifacts/heldout-dry-run-r1
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import runpy
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.heldout import load_heldout_config
from scenelab.runs_v2.replay import dvc_heldout
from scenelab.verify_v2.shadows import GHOST_MAX, PRESENCE_MIN, evaluate_shadows
from scenelab.verify_v2.traces import load_trace

TEST = "SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs"
REFERENCES: dict[str, dict[str, str]] = {
    "apartment-jackal": {
        "spec": "catalogue/apartment_v1/reference/scene.json",
        "goal": "catalogue/apartment_v1/reference/goal.json",
        "catalogue": "catalogue/apartment_v1/catalogue.json",
        "what": "the reference apartment (S3-B28), the Jackal",
    },
    "apartment-humanoid": {
        "spec": "fixtures/v2/apartment_v1/variants/humanoid/scene.json",
        "goal": "fixtures/v2/apartment_v1/variants/humanoid/goal.json",
        "catalogue": "catalogue/apartment_v1/catalogue.json",
        "what": "the reference apartment's humanoid variant (S3-B33), A02 staged",
    },
    "yard-jackal": {
        "spec": "catalogue/street_yard_v1/reference/scene.json",
        "goal": "catalogue/street_yard_v1/reference/goal.json",
        "catalogue": "catalogue/street_yard_v1/catalogue.json",
        "what": "the draft reference yard (S3-B34), the Jackal",
    },
}
A02_ROOT = Path(
    os.environ.get(
        "SCENELAB_A02_ROOT", "/data/scenelab-assets/admitted/unity-starter-assets-thirdperson"
    )
)
# per seed, the small evidence kept in the artifact (telemetry, probes and the Unity logs stay in the run directory); the swap seed also keeps
# frames.json and a picture of stream B's and the held-out camera's probes at t = 10 s
KEEP = ("episode_inputs.json", "episode_inputs_applied.json", "episode_check.json")
SHEET_STEP = 500  # t = 10 s


def _has_humanoid(spec_path: Path) -> bool:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    return any(r.get("prefab_id") == "humanoid_kin_v1" for r in spec.get("robots", {}).values())


def run_one(root: Path, name: str, out_root: Path, seeds: list[int], timeout_s: float) -> int:
    ref = REFERENCES[name]
    out = out_root / name
    if (out / "summary.json").is_file():
        print(json.dumps({"skipped": name, "reason": "summary.json exists"}), flush=True)
        return 0
    if out.exists():
        aside = out.with_name(out.name + ".unfinished")
        n = 1
        while aside.exists():
            aside = out.with_name(f"{out.name}.unfinished{n}")
            n += 1
        out.rename(aside)
    command = [
        "uv",
        "run",
        "--frozen",
        "python",
        "scripts/unity_v2_suite.py",
        "--spec",
        ref["spec"],
        "--catalogue",
        ref["catalogue"],
        "--goal",
        ref["goal"],
        "--out",
        str(out),
        "--seeds",
        ",".join(str(s) for s in seeds),
        "--episode-inputs",
        "v2",
        "--dm1a-promoted",
        "--playmode-filter",
        TEST,
        "--timeout-s",
        str(timeout_s),
    ]
    if _has_humanoid(root / ref["spec"]):
        command += [
            "--stage",
            f"{A02_ROOT}=Assets/SceneLabV2/Catalogue/A02",
            "--stage-hashes",
            f"{A02_ROOT}.hashes.json",
        ]
    print(json.dumps({"run": name, "command": command[4:]}), flush=True)
    return subprocess.run(command, cwd=root, check=False).returncode


def _episode_check(root: Path, run_dir: Path, seed: int, ref: dict[str, str]) -> dict[str, Any]:
    seed_dir = run_dir / f"seed_{seed}"
    episode = seed_dir / "first_in_session"
    out = seed_dir / "episode_check.json"
    if not (episode / "episode_receipt.json").is_file():
        return {"error": "no first_in_session episode"}
    main = runpy.run_path(str(Path(__file__).resolve().with_name("unity_v2_episode_check.py")))[
        "main"
    ]
    argv = [
        "--episode",
        str(episode),
        "--spec",
        str(root / ref["spec"]),
        "--goal",
        str(root / ref["goal"]),
        "--catalogue",
        str(root / ref["catalogue"]),
        "--out",
        str(out),
        "--suite-summary",
        str(run_dir / "summary.json"),
    ]
    if (seed_dir / "episode_inputs.json").is_file():
        argv += ["--episode-inputs", str(seed_dir / "episode_inputs.json")]
    try:
        main(argv)
    except Exception as exc:  # a malformed episode is a result, not a crash of the table
        return {"error": f"{type(exc).__name__}: {exc}"}
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def shadows_by_camera(root: Path, episode: Path, ref: dict[str, str]) -> dict[str, Any]:
    """DM1a (the lowest presence of a required caster) and DM1b (the largest ghost share) on each camera's probes."""
    capture = episode / "capture"
    if not (capture / "frames.json").is_file():
        return {}
    verdict = evaluate_shadows(
        capture,
        spec=SceneSpec.model_validate_json((root / ref["spec"]).read_bytes()),
        goal=GoalSpec.model_validate_json((root / ref["goal"]).read_bytes()),
        catalogue=Catalogue.model_validate_json((root / ref["catalogue"]).read_bytes()),
        trace=load_trace(episode / "trace"),
    )
    cameras: dict[str, dict[str, Any]] = defaultdict(dict)
    for camera in sorted({c.camera for c in verdict.casters} | {g.camera for g in verdict.ghosts}):
        measured = [
            c.presence
            for c in verdict.casters
            if c.camera == camera and c.status == "measured" and c.presence is not None
        ]
        statuses: dict[str, int] = defaultdict(int)
        for c in verdict.casters:
            if c.camera == camera:
                statuses[c.status] += 1
        shares = [g.share for g in verdict.ghosts if g.camera == camera and g.share is not None]
        dm1a = min(measured) if measured else None
        dm1b = max(shares) if shares else None
        cameras[camera] = {
            "caster_samples": dict(sorted(statuses.items())),
            "dm1a_value": dm1a,
            "dm1a_passed": None if dm1a is None else dm1a >= PRESENCE_MIN,
            "dm1b_value": dm1b,
            "dm1b_passed": None if dm1b is None else dm1b <= GHOST_MAX,
        }
    return dict(cameras)


def spawn_check(episode: Path, inputs_path: Path) -> dict[str, Any]:
    """Each robot's first pre-roll row against Python's ``effective_spawn``: the planar distance (m) and the yaw difference (degrees)."""
    if not inputs_path.is_file() or not (episode / "telemetry").is_dir():
        return {}
    inputs = json.loads(inputs_path.read_text(encoding="utf-8"))
    out: dict[str, Any] = {}
    for rid, robot in sorted(inputs.get("robots", {}).items()):
        path = episode / "telemetry" / f"{rid}.csv"
        if not path.is_file():
            out[rid] = None
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            first = next(csv.DictReader(handle))
        spawn = robot["effective_spawn"]
        dx = float(first["robot_x"]) - spawn["position"]["x"]
        dz = float(first["robot_z"]) - spawn["position"]["z"]
        dyaw = (float(first["robot_yaw_deg"]) - spawn["yaw_deg"] + 180.0) % 360.0 - 180.0
        out[rid] = {
            "lateral_m": robot["lateral_m"],
            "yaw_offset_deg": robot["yaw_deg"],
            "first_row_off_m": round(math.hypot(dx, dz), 6),
            "first_row_yaw_off_deg": round(abs(dyaw), 6),
        }
    return out


def _probe_picture(path: Path) -> Image.Image:
    """A probe PNG made readable: lit floor yellow, shadowed floor dark, everything that is not floor blue."""
    rgba = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32) / 255.0
    r, g, a = rgba[..., 0], rgba[..., 1], rgba[..., 3]
    lit = r + (1.0 - r) * g
    rgb = np.stack(
        [lit * 0.9 * a + 0.1, lit * 0.9 * a + 0.1, (1.0 - a) * 0.6 + lit * a * 0.3], axis=-1
    )
    return Image.fromarray((rgb * 255.0).astype(np.uint8)).resize((640, 360))


def probe_sheet(episode: Path, out: Path) -> bool:
    """Stream B's probe and the held-out camera's at the same step, side by side."""
    capture = episode / "capture"
    left, right = (
        capture / "probe_b" / f"{SHEET_STEP:04d}.png",
        capture / "probe_heldout" / f"{SHEET_STEP:04d}.png",
    )
    if not (left.is_file() and right.is_file()):
        return False
    sheet = Image.new("RGB", (1280, 360))
    sheet.paste(_probe_picture(left), (0, 0))
    sheet.paste(_probe_picture(right), (640, 0))
    sheet.save(out, optimize=True)
    return True


def _frames_of_kind(episode: Path) -> dict[str, int]:
    index = episode / "capture" / "frames.json"
    if not index.is_file():
        return {}
    counts: dict[str, int] = defaultdict(int)
    for sample in json.loads(index.read_text(encoding="utf-8"))["samples"]:
        counts[str(sample["kind"])] += 1
    return dict(sorted(counts.items()))


def table(root: Path, run_root: Path, out: Path) -> dict[str, Any]:
    config = load_heldout_config()
    out.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "item": "S3-B35",
        "acceptance": "07 row S3-B35: dry run of seed 66 on one reference per robot",
        "heldout_config_sha256": config.sha256(),
        "test": TEST,
        "references": {},
    }
    for name, ref in REFERENCES.items():
        run_dir = run_root / name
        summary_path = run_dir / "summary.json"
        if not summary_path.is_file():
            result["references"][name] = {"what": ref["what"], "error": "not run"}
            continue
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        seeds: dict[str, Any] = {}
        reports: dict[int, GateReport] = {}
        for key, item in sorted(summary.get("playmode_seeds", {}).items()):
            seed = int(key)
            seed_dir = run_dir / f"seed_{seed}"
            episode = seed_dir / "first_in_session"
            check = _episode_check(root, run_dir, seed, ref)
            receipt_path = episode / "episode_receipt.json"
            receipt = (
                json.loads(receipt_path.read_text(encoding="utf-8"))
                if receipt_path.is_file()
                else {}
            )
            applied = receipt.get("episode_inputs") or {}
            row = {
                "suite_passed": item["suite"]["passed"],
                "seconds": item["seconds"],
                "test_failures": item["suite"].get("failed", []),
                "controller": applied.get("controller"),
                "heldout_camera": applied.get("heldout_camera"),
                "light_gain": applied.get("light_gain"),
                "applied": applied.get("applied"),
                "spawn_check": spawn_check(episode, seed_dir / "episode_inputs.json"),
                "frames_by_kind": _frames_of_kind(episode),
                "shadows_by_camera": shadows_by_camera(root, episode, ref),
                "hard_failures": check.get("hard_failures"),
                "dvc_valid": check.get("dvc_valid"),
                "problems": check.get("problems", receipt.get("problems")),
                "robots": check.get("robots"),
                "error": check.get("error"),
            }
            seeds[key] = row
            if check.get("dvc_valid") is not None and "error" not in check:
                # dvc_heldout reads GateReport.dvc_valid(); a stand-in carries the episode check's verdict
                reports[seed] = _Verdict(bool(check["dvc_valid"]))  # type: ignore[assignment]
            target = out / name / f"seed_{seed}"
            target.mkdir(parents=True, exist_ok=True)
            for file in KEEP:
                source = seed_dir / file
                if source.is_file():
                    shutil.copy2(source, target / file)
            if receipt_path.is_file():
                shutil.copy2(receipt_path, target / "episode_receipt.json")
            frames = episode / "capture" / "frames.json"
            if seed == config.controller_swap_seed and frames.is_file():
                shutil.copy2(frames, target / "frames.json")
                probe_sheet(episode, target / "probe_b_vs_heldout_t10.png")
        heldout = dvc_heldout(reports, built=bool(summary.get("build_success")))
        result["references"][name] = {
            "what": ref["what"],
            "spec": ref["spec"],
            "suite_passed": summary.get("passed"),
            "staged": summary.get("staged"),
            "episode_inputs": summary.get("episode_inputs"),
            "seeds": seeds,
            "dvc_heldout": {
                part: {
                    "valid": getattr(heldout, part).valid,
                    "per_seed": {str(k): v for k, v in getattr(heldout, part).per_seed.items()},
                    "reason": getattr(heldout, part).reason,
                }
                for part in ("overall", "jitter_only", "controller_swap")
            },
        }
        shutil.copy2(summary_path, out / name / "summary.json")
    (out / "heldout_dry_run.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return result


class _Verdict:
    def __init__(self, valid: bool) -> None:
        self._valid = valid

    def dvc_valid(self) -> bool:
        return self._valid


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--root", type=Path, required=True, help="where the run directories go")
    run.add_argument("--refs", default=",".join(REFERENCES))
    run.add_argument("--seeds", default="44,55,66")
    run.add_argument("--timeout-s", type=float, default=1800.0)
    tab = sub.add_parser("table")
    tab.add_argument("--root", type=Path, required=True)
    tab.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    root = repo_root()
    if args.command == "run":
        code = 0
        seeds = [int(s) for s in args.seeds.split(",")]
        for name in args.refs.split(","):
            code = max(code, run_one(root, name, args.root.resolve(), seeds, args.timeout_s))
        return code
    result = table(root, args.root.resolve(), args.out)
    print(
        json.dumps(
            {
                name: {
                    "suite_passed": r.get("suite_passed"),
                    "dvc_heldout": {k: v["valid"] for k, v in r.get("dvc_heldout", {}).items()},
                }
                for name, r in result["references"].items()
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
