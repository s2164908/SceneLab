"""The apartment validation runs and their table (S3-B33): the seeded defects, their controls and the references through real Unity, judged by E1's verifier.

Four subcommands:

``plan``   the runs of the fixture set (``fixtures/v2/apartment_v1/defects``): the clean reference, every seeded root and each control that is not the reference itself, with the spec, goal and catalogue
           each is run with (the goal is the reference's, which a variant's own directory overrides).
``run``    runs selected runs one after another under ``scripts/unity_v2_suite.py --seeds``: Build and EditMode once, then one fresh PlayMode launch per seed (the episode, its traces and the Unity gate mirrors from the one
           test ``Episode_UnityGateMirrors_...``); ``--episode-inputs v2`` gives each seed the whole EpisodeInputsV2 (05 section 13's perturbations; the default ``none`` runs nominal
           episodes until the G1c decision), and the table records which inputs each run used (a perturbed run's seeds are not replays: its determinism is reported not applicable). It skips a run whose ``summary.json`` exists, keeps every run's directory even when the run fails, and is meant to be started under the worker lock in slices.
``table``  reads the run directories, runs E1's episode check on every seed's first episode (``scripts/unity_v2_episode_check.py``, with the suite summary and the mirrors), and writes ``validation_apartment.json``: per run and seed the hard
           failures, per defect whether its detecting gates caught it on every seed and whether its control stayed clean (recall and false positives per gate), the determinism of the replays (E1's ``compare_replays``: identical or not,
           the first divergent step, the largest deviation per column) and the control bands of the detecting metrics (E1's ``control_band``, with the burn-in tolerance tau given on the command line: 0 until the burn-in sets it).
           Rows that need the probe streams (shadows, light displacement, exposure: S3-B30) are listed as not evaluated, never as passed.
           Every run that is NOT in the table (a run of an earlier version of a fixture, a launch that failed) is listed in ``set_aside_runs``: its directory, its fixture and revision, the gates it failed per seed and the documented cause
           from ``fixtures/v2/apartment_v1/revisions.json``; the number of revisions of each fixture is in ``fixture_revisions`` and of each defect's fixtures in its row. A run of a version the registry does not know is listed as undocumented.
``revisions`` prints, from the git history, every version of every fixture file (the skeleton of ``revisions.json``, whose causes are written by hand).

    uv run --frozen python scripts/stage3_apartment_validation.py plan
    DISPLAY=:2 uv run --frozen python scripts/stage3_apartment_validation.py run --runs ref,apt-cal3-seeded --root var/unity-v2/val-s1
    uv run --frozen python scripts/stage3_apartment_validation.py table --root var/unity-v2/val-s1 --root var/unity-v2/val-s2 --out artifacts/apartment-validation-r1/validation_apartment.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import runpy
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.paths import repo_root
from scenelab.verify_v2.capture_frames import view_regions
from scenelab.verify_v2.defects import SCENE_COLUMNS, compare_replays, control_band
from scenelab.verify_v2.registry import DYNAMIC, STATIC
from scenelab.verify_v2.telemetry import load_robot_telemetry

SEEDS = (11, 22, 33)  # the replay seeds of 05 section 9.3
# With the whole EpisodeInputsV2 (``run --episode-inputs v2``) the three seeds are three perturbed episodes (05 section 13: spawn, light gain,
# mover start), not replays, so the seeds cannot be compared for determinism; the in-session replay test of the standing suite is the
# determinism evidence then (the perturbed re-validation, 22 Oct).
DETERMINISM_NOT_APPLICABLE = (
    "not applicable: with the whole EpisodeInputsV2 the seeds are three perturbed episodes, not replays; determinism is the "
    "in-session replay test's (EpisodeTelemetryTests.Episode_ReplaysAreIdentical, the standing suite)"
)
MIRROR_TEST = "SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies"
DEFECTS = Path("fixtures/v2/apartment_v1/defects")
VARIANTS = Path("fixtures/v2/apartment_v1/variants")
REVISIONS = Path("fixtures/v2/apartment_v1/revisions.json")
REFERENCE_DIR = Path("catalogue/apartment_v1/reference")
# Faults the spec cannot express (05 section 9.2: D1, D5, D8 and D17 are fixture-injected): the run's spec is a reference variant's and the PlayMode test project applies the fault
# (ValidationHooks.cs, named by the SCENELAB_INJECT variable). D8's detecting metric, DM4a (foot skating), has no registry gate yet (telemetry v2 carries no horizontal foot position): it is evaluated
# by scripts/stage3_foot_skating.py on the feet side file the same run writes, and the table says so.
UNITY_SIDE: list[dict[str, Any]] = [
    {
        "task_id": "unity-d5",
        "defect_id": "D5",
        "reference": "chair_route",
        "injection": "d5:armchair_01",
        "detecting_metric": "DM3",
        "detecting_gates": ["H.dyn_blocked_at_start", "H.dyn_stuck", "H.dyn_arrival"],
        "what": "the armchair is left out of the NavMesh bake (Unity-side, in the test project: its layer becomes NavIgnored and the NavMesh surfaces are rebuilt); the spec is the chair_route variant's",
    },
    {
        "task_id": "unity-d8",
        "defect_id": "D8",
        "reference": "humanoid",
        "injection": "d8",
        "detecting_metric": "DM4a",
        "detecting_gates": [],
        "what": "the humanoid walks at 1.6 times its clip's speed with the Animator blend pinned at the clip's own speed (Unity-side, in the test project; the spec is the humanoid reference variant's)",
    },
]
DM4A_GATE = "H.dyn_foot_skating"  # E1's soft gate (DEC-42), read from the telemetry's toe columns
# Where the gate that detects a defect in practice is not the one 05 lists first (recorded on the manager's decision of 23 Oct, no
# re-run): printed beneath the results table and kept in the table's JSON.
DETECTION_NOTES: dict[str, str] = {
    "D10b": (
        "DM3 stuck reads instantaneous speed as 05 section 11 defines it (under 0.05 m/s for more than 3 s), so a Jackal whose wheels "
        "spin on the ramp jitters above 0.05 m/s and is detected by H.dyn_arrival, not H.dyn_stuck. Arrival is the effective detector "
        "until DM6 (wheel slip; 'spinning counts toward stuck') exists. A 3 s net-displacement reading at the plan's own bound would "
        "fail clean controls on ordinary corner turns (artifacts/dm3-stuck-offline-r1/)."
    ),
}
HARD_GATE: dict[str, bool] = {g.gate: g.hard for g in (*STATIC, *DYNAMIC)}
DM4A_LIMIT = 0.10  # T9 / the plan's soft limit; the tolerance proper is set at the burn-in
CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def plan(root: Path) -> list[dict[str, Any]]:
    """Every run: the reference, each seeded root, and each control that differs from the reference."""
    manifest = _load(root / DEFECTS / "manifest.json")
    runs: list[dict[str, Any]] = [
        {
            "run_id": "ref",
            "role": "reference",
            "task_id": None,
            "defect_id": None,
            "spec": str(REFERENCE_DIR / "scene.json"),
            "goal": str(REFERENCE_DIR / "goal.json"),
            "catalogue": str(CATALOGUE),
            "held_out": False,
        }
    ]
    for variant in sorted(
        {e["reference"] for e in manifest["fixtures"].values() if e["reference"] != "reference"}
        | {t["reference"] for t in UNITY_SIDE if t["reference"] != "reference"}
    ):
        runs.append(
            {
                "run_id": f"var-{variant}",
                "role": "variant_reference",
                "task_id": None,
                "defect_id": None,
                "spec": str(VARIANTS / variant / "scene.json"),
                "goal": str(VARIANTS / variant / "goal.json"),
                "catalogue": str(CATALOGUE),
                "held_out": False,
            }
        )
    for task_id, entry in sorted(manifest["fixtures"].items()):
        base = DEFECTS / task_id
        variant = entry["reference"]
        goal = (
            REFERENCE_DIR / "goal.json"
            if variant == "reference"
            else VARIANTS / variant / "goal.json"
        )
        base_bytes = (
            root / (REFERENCE_DIR if variant == "reference" else VARIANTS / variant) / "scene.json"
        ).read_bytes()
        for role, name in (("seeded", "seeded_root.json"), ("control", "control.json")):
            data = (root / base / name).read_bytes()
            if role == "control" and _same_scene(data, base_bytes):
                continue  # the one-field control is the reference (or the variant) itself
            runs.append(
                {
                    "run_id": f"{task_id}-{role}",
                    "role": role,
                    "task_id": task_id,
                    "defect_id": entry["defect_id"],
                    "spec": str(base / name),
                    "goal": str(goal),
                    "catalogue": str(CATALOGUE),
                    "held_out": bool(entry["held_out"]),
                }
            )
    for task in UNITY_SIDE:
        variant = (
            REFERENCE_DIR if task["reference"] == "reference" else VARIANTS / task["reference"]
        )
        runs.append(
            {
                "run_id": f"{task['task_id']}-seeded",
                "role": "seeded",
                "task_id": task["task_id"],
                "defect_id": task["defect_id"],
                "spec": str(variant / "scene.json"),
                "goal": str(variant / "goal.json"),
                "catalogue": str(CATALOGUE),
                "held_out": False,
                "injection": task["injection"],
            }
        )
    return runs


def _same_scene(a: bytes, b: bytes) -> bool:
    return bool(loads_strict(a) == loads_strict(b))


A02_ROOT = Path(
    os.environ.get(
        "SCENELAB_A02_ROOT", "/data/scenelab-assets/admitted/unity-starter-assets-thirdperson"
    )
)


def has_humanoid(spec_path: Path) -> bool:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    return any(r.get("prefab_id") == "humanoid_kin_v1" for r in spec.get("robots", {}).values())


def staging_arguments(spec_path: Path) -> list[str]:
    """A02 is the humanoid's body in a build (DEC-40): a spec with a humanoid is run with the operator's staged Starter Assets and their hash record; the placeholder rig only where the bytes cannot be (offline CI)."""
    if not has_humanoid(spec_path):
        return []
    return [
        "--stage",
        f"{A02_ROOT}=Assets/SceneLabV2/Catalogue/A02",
        "--stage-hashes",
        f"{A02_ROOT}.hashes.json",
    ]


def run_one(
    root: Path, item: dict[str, Any], out_root: Path, timeout_s: float, episode_inputs: str = "none"
) -> int:
    """One run under the suite; ``episode_inputs`` ``v2`` gives each seed the whole EpisodeInputsV2 (the perturbations), ``none`` the seed only."""
    out = out_root / item["run_id"]
    if (out / "summary.json").is_file():
        print(json.dumps({"skipped": item["run_id"], "reason": "summary.json exists"}))
        return 0
    if out.exists():
        # a run that did not finish: keep it, aside, rather than overwrite (the first runs are evidence even when they fail)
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
        item["spec"],
        "--catalogue",
        item["catalogue"],
        "--goal",
        item["goal"],  # the capture profile: canonical frames and probe streams (S3-B30)
        "--out",
        str(out),
        "--seeds",
        ",".join(str(s) for s in SEEDS),
        "--playmode-filter",
        MIRROR_TEST,
        "--timeout-s",
        str(timeout_s),
        *(["--episode-inputs", "v2"] if episode_inputs == "v2" else []),
        *staging_arguments(root / item["spec"]),
    ]
    print(json.dumps({"run": item["run_id"], "command": command[4:]}), flush=True)
    env = {k: v for k, v in os.environ.items() if k != "SCENELAB_INJECT"}
    if item.get("injection"):
        env["SCENELAB_INJECT"] = item["injection"]
    return subprocess.run(command, cwd=root, check=False, env=env).returncode


def episode_check(root: Path, run_dir: Path, seed: int, item: dict[str, Any]) -> dict[str, Any]:
    seed_dir = run_dir / f"seed_{seed}"
    episode = seed_dir / "first_in_session"
    out = seed_dir / "episode_check.json"
    if not (episode / "episode_receipt.json").is_file():
        return {"error": "no first_in_session episode", "seed": seed}
    argv = [
        "--episode",
        str(episode),
        "--spec",
        str(root / item["spec"]),
        "--goal",
        str(root / item["goal"]),
        "--catalogue",
        str(root / item["catalogue"]),
        "--out",
        str(out),
        "--suite-summary",
        str(run_dir / "summary.json"),
    ]
    if (seed_dir / "unity_gates.json").is_file():
        argv += ["--unity-gates", str(seed_dir / "unity_gates.json")]
    # the inputs the suite gave the seed (a nominal run's seed-only form places the robots at the spec's spawns)
    if (seed_dir / "episode_inputs.json").is_file():
        argv += ["--episode-inputs", str(seed_dir / "episode_inputs.json")]
    main = runpy.run_path(str(Path(__file__).resolve().with_name("unity_v2_episode_check.py")))[
        "main"
    ]
    try:
        main(argv)
    except Exception as exc:  # a malformed episode is a result, not a crash of the table
        return {"error": f"{type(exc).__name__}: {exc}", "seed": seed}
    return _load(out)


def _telemetry_rows(run_dir: Path, seed: int, spec_path: Path) -> dict[str, list[dict[str, float]]]:
    from scenelab.contracts.v2.scene import SceneSpec

    spec = SceneSpec.model_validate_json(spec_path.read_bytes())
    tables = load_robot_telemetry(
        run_dir / f"seed_{seed}" / "first_in_session" / "telemetry", spec.robots
    )
    # The wall-clock column is not part of a replay: E1's determinism hashes leave it out (it is emptied in the receipt), and a difference in timing is not a difference in behaviour.
    return {
        rid: [{k: v for k, v in row.items() if k != "metric_us"} for row in table.rows]  # type: ignore[misc]
        for rid, table in tables.items()
    }


def git_revisions(root: Path, spec: str) -> list[dict[str, str]]:
    """Every version of a fixture file in the git history of this checkout, oldest first (the skeleton of the revision registry): its commit and the sha256 of the file's bytes."""
    commits = subprocess.run(
        ["git", "-C", str(root), "log", "--reverse", "--format=%H", "--", spec],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    versions: list[dict[str, str]] = []
    for commit in commits:
        blob = subprocess.run(
            ["git", "-C", str(root), "show", f"{commit}:{spec}"], capture_output=True, check=True
        ).stdout
        sha = hashlib.sha256(blob).hexdigest()
        if not versions or versions[-1]["spec_file_sha256"] != sha:
            versions.append({"commit": commit, "spec_file_sha256": sha})
    return versions


def _registry(root: Path) -> dict[str, Any]:
    path = root / REVISIONS
    return _load(path) if path.is_file() else {"fixtures": {}, "aside_runs": []}


def _failing_gates(run_dir: Path) -> dict[str, list[str] | None]:
    """The gates each seed's episode check failed, as the run's own ``episode_check.json`` wrote them (None: that seed has no check)."""
    out: dict[str, list[str] | None] = {}
    for seed in SEEDS:
        path = run_dir / f"seed_{seed}" / "episode_check.json"
        if not path.is_file():
            out[str(seed)] = None
            continue
        gates = _load(path).get("gates", {})
        out[str(seed)] = sorted(g for g, v in gates.items() if v.get("passed") is False)
    return out


def set_aside_runs(
    roots: list[Path], selected: set[Path], registry: dict[str, Any], run_ids: set[str]
) -> list[dict[str, Any]]:
    """Every run directory that is not in the table, with what the registry documents about it."""
    asides = {a["dir"]: a for a in registry.get("aside_runs", [])}
    rows: list[dict[str, Any]] = []
    for r in roots:
        for d in sorted(p for p in r.iterdir() if p.is_dir()):
            if d in selected:
                continue
            note = asides.get(f"{r.name}/{d.name}") or asides.get(d.name)
            run_id = note["run_id"] if note else d.name.split(".")[0]
            summary = _load(d / "summary.json") if (d / "summary.json").is_file() else {}
            sha = summary.get("spec_file_sha256")
            record = registry.get("fixtures", {}).get(run_id, {})
            versions = record.get("revisions", [])
            match = next((v for v in versions if sha and v["spec_file_sha256"] == sha), None)
            if match is None and note and "fixture_revision" in note:
                match = next((v for v in versions if v["n"] == note["fixture_revision"]), None)
            cause = None
            kind = "undocumented"
            if note is not None:
                kind = note["kind"]
                cause = note.get("cause") or (match["why_revised"] if match else None)
            elif match is not None and match["why_revised"]:
                kind, cause = "older_fixture_revision", match["why_revised"]
            rows.append(
                {
                    "root": r.name,
                    "dir": d.name,
                    "run_id": run_id if run_id in run_ids else None,
                    "kind": kind,
                    "fixture_revision": match["n"] if match else None,
                    "fixture_revisions": len(versions) or None,
                    "fixture_commit": match["commit"] if match else None,
                    "spec_file_sha256": sha,
                    "failing_gates_per_seed": _failing_gates(d),
                    "cause": cause,
                    "documented": cause is not None,
                }
            )
    return rows


STEP_S = 0.02
_FOOT_SKATING: dict[str, Any] = {}


def _foot_skating() -> dict[str, Any]:
    if not _FOOT_SKATING:
        _FOOT_SKATING.update(
            runpy.run_path(str(Path(__file__).with_name("stage3_foot_skating.py")))
        )
    return _FOOT_SKATING


def is_clean_seed(per_seed: dict[str, Any]) -> bool:
    """A seed is clean when the episode check ran and no HARD gate failed: a soft gate that fails (H.dyn_foot_skating on the clean humanoid, whose tolerance is set at the burn-in, DEC-42) is listed
    separately as ``soft_failing_gates`` and does not make a control unclean."""
    if per_seed.get("error"):
        return False
    hard = per_seed.get("hard_failures")
    return not (hard if hard is not None else per_seed.get("failing_gates"))


def dm4a_of_run(run_dir: Path) -> dict[str, dict[str, Any]]:
    """DM4a per seed and humanoid from the feet side files the run's PlayMode launches wrote (``seed_<n>/validation_feet/<robot>.csv``), by ``scripts/stage3_foot_skating.py``: the toe bone, the height above the
    floor under it, the resting height the lowest over the steady steps, 0.05 m, 0.5 m/s. Empty when the run wrote no side file (no humanoid with toe bones). Not a registry gate: telemetry v2 has no horizontal foot position."""
    module = _foot_skating()
    out: dict[str, dict[str, Any]] = {}
    for seed in SEEDS:
        folder = run_dir / f"seed_{seed}" / "validation_feet"
        if folder.is_dir():
            out[str(seed)] = {
                f.stem: module["episode_dm4a"](module["load_feet"](f), STEP_S)
                for f in sorted(folder.glob("*.csv"))
            }
    return out


# Defect classes of the plan's library (05 section 9.2) that this validation does NOT run, with the reason: listed in the table so that a reader sees every class and why it is missing (no renumbering of
# the reserves in any fixture: R01 and R02 keep their ids). The plan's own rule for D7 (05 section 9.6, Humanoid EMERGENT, fallback FB11) is quoted from the plan at table time.
FB11_PREFIX = "- **Humanoid EMERGENT**"
# Why the apartment has no D1, D16 or D17 row (DEC-56, 26 Oct: the operator's answer to bundle item 4): DM1 reads the
# sun's shadows only, and wall shadows cover the reference apartment's floor at its 30 degree sun, so DM1a measures
# nothing there; the three are validated in the yard (yard-d1, yard-d16, yard-d17).
INDOOR_SHADOWS = (
    "DEC-56 (26 Oct, operator item 4): D1, D16 and D17 are validated in the yard; DM1 reads the sun's shadows only, "
    "and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there"
)
# A built fixture whose row waits on a decision: the table says why instead of "not run" (none since DEC-56 retired
# apt-d16).
DEFERRED: dict[str, str] = {}
NOT_BUILT: list[dict[str, Any]] = [
    {
        "task_id": "apt-d7",
        "defect_id": "D7",
        "status": "dropped (DEC-51, FB11)",
        "evaluation": (
            "dropped by DEC-51 (23 Oct 2026, FB11; R01 -> RR5, R02 -> RR6): premise not met on A02: the lateral hand and forearm envelope in the 180 degree turn is 0.3504 m, equal to the straight walk and the 45 and 90 degree routes "
            "(a02_hairpin/a02_hairpin.json, 76 turning samples, r_h 0.4004 m = envelope + 0.05 m), so the turning animation does not sweep 0.05 to 0.10 m beyond r_h and a table at r_h + 0.05 m "
            "from the path vertex is 0.10 m outside the hand's reach (DM2b cannot fire; the NavMesh erodes a baked table by r_h, so no baked placement is inside the reach either). "
            "FB11 applies (DEC-51): nothing was built to force it, R01 moves to RR5 (built: apt-rr5) and R02 to RR6 (the yard's yard-rr6)."
        ),
        "plan_rule": "FB11",
    },
    {
        "task_id": "apt-d1",
        "defect_id": "D1",
        "status": "not built (DEC-56)",
        "evaluation": f"not built in the apartment: {INDOOR_SHADOWS} (yard-d1)",
    },
    {
        "task_id": "apt-d17",
        "defect_id": "D17",
        "status": "not built (DEC-56)",
        "evaluation": f"not built in the apartment: {INDOOR_SHADOWS} (yard-d17)",
    },
    {
        "task_id": "apt-d16",
        "defect_id": "D16",
        "status": "not built (DEC-56)",
        "evaluation": f"not built in the apartment: {INDOOR_SHADOWS} (yard-d16); the fixture apt-d16 is retired",
    },
    {
        "task_id": "apt-d11",
        "defect_id": "D11",
        "status": "not built (held out)",
        "evaluation": "not built: a held-out class (an unbaked planter near a turn of the route, DM2a); the draft apartment's planter (plant_01) is far from the Jackal's route and a placement chosen after seeing runs would be tuning on a held-out class, so no placement was chosen here: it needs the layout decision (W4, G1c) or the manager's pre-committed rule",
    },
    {
        "task_id": "apt-d12a",
        "defect_id": "D12a",
        "status": "not applicable to the apartment (held out)",
        "evaluation": "not built in the apartment: a held-out class whose mechanism is a curb above the wheel limit (the yard family: E1's development fixture validation-d12a-yard); the apartment's held-out step is D12b (validation-d12b-apt)",
    },
    {
        "task_id": "apt-d2",
        "defect_id": "D2",
        "status": "not built in the apartment",
        "evaluation": "not built in the apartment: the plan's mechanism needs the Jackal to drive from about 5 to 18 m from the elevated shadow-reference camera (the yard family; E1's development fixture dev-d2-yard), and DM1a needs the probe streams (S3-B30)",
    },
]


# Why the humanoid yard rows are blocked (the manager's decision of 22 Oct; the same text as scripts/stage3_yard_defects.py's HUMANOID_HOST_BLOCKED).
HUMANOID_YARD_BLOCKED = (
    "the humanoid yard host's clean control (var-humanoid, A02 at 1.2 m/s on the reference route) fails two hard gates "
    "on 3 of 3 perturbed seeds: H.dyn_foot_penetration (DM4b) 0.065 m where a foot crosses curb_east and 0.024 m at "
    "curb_west (limit 0.02; A02 has no foot IK), and H.foot_floor_contact 0.02135 m (A02's idle foot; 0.01953 m in the "
    "apartment; limit 0.02); its DM4a is about 0.56 against 0.19 to 0.23 at 2.0 m/s (the manager's decision of 22 Oct: "
    "blocked, to the operator; no tuning, no route change)"
)

# The yard's fault injections the spec cannot express (the manager's plan of 25 Oct): the S3-B30 hooks on the reference
# yard, judged against the reference itself; DM1a and DM1b are soft until promoted, so their values are recorded.
YARD_UNITY_SIDE: list[dict[str, Any]] = [
    {
        "task_id": "yard-d1",
        "defect_id": "D1",
        "reference": "reference",
        "injection": "d1",
        "detecting_metric": "DM1a",
        "detecting_gates": ["H.dyn_shadow_presence"],
        "soft_until_promoted": True,
        "what": "every renderer of the robot casts no shadow (ShadowCastingMode.Off; Unity-side, in the test project); the spec is the reference yard's",
    },
    {
        "task_id": "yard-d17",
        "defect_id": "D17",
        "reference": "reference",
        "injection": "d17:10,17",
        "detecting_metric": "DM1b",
        "detecting_gates": ["H.dyn_shadow_ghost"],
        "soft_until_promoted": True,
        "what": "an invisible shadows-only box (1.0 x 1.5 x 1.0 m) at (10, 17), 3 m off the route, as S3-B30's r1 (Unity-side, in the test project); the spec is the reference yard's",
    },
]
# The yard's rows that are not built (S3-B34, first fixture set): what each one still needs.
YARD_NOT_BUILT: list[dict[str, Any]] = [
    {
        "task_id": "yard-d16",
        "defect_id": "D16",
        "status": "not built",
        "evaluation": "not built: needs a GoalSpec whose OB-SHADOW names the moving object (DM1a's required casters are the robots and the OB-SHADOW subjects) and DM1a's calibration (the clean reference yard reads presence 0.46 against the plan's 0.6)",
    },
    {
        "task_id": "yard-rr1",
        "defect_id": "RR1",
        "status": "not built",
        "evaluation": "not built: a gate closing across the route at t = 10 s needs a variant with a fence line across the route and a gate in it, as D4 needed its door's",
    },
    {
        "task_id": "yard-d6",
        "defect_id": "D6",
        "status": "not built (blocked)",
        "evaluation": "not built, blocked: D6's outdoor slot R13 is a humanoid task (the wheeled bin parking across leg 2 at t = 5 s, carving off), and its host is blocked: "
        + HUMANOID_YARD_BLOCKED,
    },
    {
        "task_id": "yard-rr3",
        "defect_id": "D6",
        "reserve": "RR3",
        "status": "not built (blocked)",
        "evaluation": "not built, blocked: reserve RR3 (a cart entering from the side at t = 10 s, humanoid; D6's mechanism, the wheeled bin as the cart) needs the humanoid yard host, which is blocked: "
        + HUMANOID_YARD_BLOCKED,
    },
]
FAMILIES: dict[str, dict[str, Any]] = {
    "apartment_v1": {
        "DEFECTS": DEFECTS,
        "VARIANTS": VARIANTS,
        "REVISIONS": REVISIONS,
        "REFERENCE_DIR": REFERENCE_DIR,
        "CATALOGUE": CATALOGUE,
        "UNITY_SIDE": UNITY_SIDE,
        "NOT_BUILT": NOT_BUILT,
    },
    "street_yard_v1": {
        "DEFECTS": Path("fixtures/v2/street_yard_v1/defects"),
        "VARIANTS": Path("fixtures/v2/street_yard_v1/variants"),
        "REVISIONS": Path("fixtures/v2/street_yard_v1/revisions.json"),
        "REFERENCE_DIR": Path("catalogue/street_yard_v1/reference"),
        "CATALOGUE": Path("catalogue/street_yard_v1/catalogue.json"),
        "UNITY_SIDE": YARD_UNITY_SIDE,
        "NOT_BUILT": YARD_NOT_BUILT,
    },
}


def use_family(family: str) -> None:
    """Point the module at a family's fixtures (apartment_v1 is the default; street_yard_v1 is S3-B34's)."""
    globals().update(FAMILIES[family])


def _fb11_text(root: Path) -> str | None:
    """The plan's FB11 rule for D7, quoted from the plan itself (05 section 9.6), or None when the plan is not in this checkout."""
    plan = root / "docs" / "stage3" / "05_environments_assets_and_benchmarks.md"
    if not plan.is_file():
        return None
    for line in plan.read_text(encoding="utf-8").splitlines():
        if line.startswith(FB11_PREFIX) and "FB11" in line:
            return line.lstrip("- ").strip()
    return None


def unity_side_rows(
    fixtures: dict[str, Any], counts: dict[str, int], tau: float = 0.0
) -> list[dict[str, Any]]:
    """The rows of the faults the spec cannot express: judged by DM4a from the feet side files (control = the clean reference variant, seeded = the injected run), not by a registry gate."""
    rows = []
    for task in UNITY_SIDE:
        seeded_id = f"{task['task_id']}-seeded"
        control_id = "ref" if task["reference"] == "reference" else f"var-{task['reference']}"
        seeded, control = fixtures.get(seeded_id), fixtures.get(control_id)
        row: dict[str, Any] = {
            "task_id": task["task_id"],
            "defect_id": task["defect_id"],
            "lint_class": "unity-side injection",
            "detecting_gates": task["detecting_gates"],
            "detecting_metric": task["detecting_metric"],
            "evaluated_by": (
                "the registry gates named in detecting_gates (E1's verifier)"
                if task["detecting_gates"]
                else "scripts/stage3_foot_skating.py (the episode reading of DM4a on the feet side file), NOT a registry gate: telemetry v2 has no horizontal foot position and E1's verifier has no DM4a"
            ),
            "injected": task["what"],
            "held_out": False,
            "needs_probe_streams": False,
            "status": "not run",
            "fixture_revisions": {r: counts.get(r, 0) for r in (seeded_id, control_id)},
        }
        if seeded is not None:
            row["status"] = "run"
            row["seeded"] = {
                "failing_gates_per_seed": {
                    s: p["failing_gates"] for s, p in seeded["per_seed"].items()
                },
            }
            if task["detecting_gates"]:
                caught_gates = {
                    seed: sorted(set(task["detecting_gates"]) & set(per["failing_gates"]))
                    for seed, per in seeded["per_seed"].items()
                }
                row["seeded"]["detecting_gates_that_failed_per_seed"] = caught_gates
                row["seeded"]["detected_on_seeds"] = sum(1 for v in caught_gates.values() if v)
                row["seeded"]["seeds"] = len(caught_gates)
                row["detected_on_seeds"] = row["seeded"]["detected_on_seeds"]
                row["seeds"] = row["seeded"]["seeds"]
                row["evaluation"] = f"recall {row['detected_on_seeds']} of {row['seeds']} seeds"
                if task.get("soft_until_promoted"):
                    # DM1a and DM1b are promotable soft gates (05 section 9.6): read and recorded, never counted as recall
                    row["evaluation"] = (
                        f"not evaluated: {task['detecting_metric']} is soft until its promotion (05 section 9.6)"
                    )
                    row["detecting_values_per_seed"] = {
                        role: {
                            s: {g: p["values"].get(g) for g in task["detecting_gates"]}
                            for s, p in run["per_seed"].items()
                        }
                        for role, run in (("seeded", seeded), ("control", control))
                        if run is not None
                    }
                if control is not None:
                    row["control"] = {
                        "run": control_id,
                        "failing_gates_per_seed": {
                            s: p["failing_gates"] for s, p in control["per_seed"].items()
                        },
                        "clean_on_seeds": sum(
                            1 for p in control["per_seed"].values() if is_clean_seed(p)
                        ),
                        "soft_failing_gates_per_seed": {
                            s: p["soft_failing_gates"] for s, p in control["per_seed"].items()
                        },
                        "episode_inputs": control.get("episode_inputs", "none"),
                    }
                    row["control_bands"] = task_control_bands(row, control, tau)
                row["seeded"]["episode_inputs"] = seeded.get("episode_inputs", "none")
                rows.append(row)
                continue
            ratios: dict[str, Any] = {}
            caught = {
                "episode": 0,
                "steady": 0,
            }  # the two readings of the resting height (see episode_dm4a)
            for seed in seeded["dm4a"]:
                control_of = (control or {}).get("dm4a", {}).get(seed) or {}
                entry: dict[str, Any] = {}
                for reading in ("episode", "steady"):

                    def pick(result: dict[str, Any], reading: str = reading) -> float | None:
                        chosen = (
                            result
                            if result.get("rest_over") == reading
                            else result.get("alternative", {})
                        )
                        return chosen.get("ratio")

                    seeded_values = [pick(r) for r in seeded["dm4a"][seed].values()]
                    control_values = [pick(r) for r in control_of.values()]
                    entry[reading] = {"seeded": seeded_values, "control": control_values}
                    if (
                        seeded_values
                        and control_values
                        and all(v is not None and v > DM4A_LIMIT for v in seeded_values)
                        and all(v is not None and v <= DM4A_LIMIT for v in control_values)
                    ):
                        caught[reading] += 1
                ratios[seed] = entry
            row["dm4a_per_seed"] = ratios
            # E1's soft registry gate H.dyn_foot_skating (DM4a from the telemetry's toe columns, written by HumanoidTelemetry since the writer) next to the script's ratio, per seed: they are the same
            # definition on the same bones at the same instant, so they should agree; a gate value of None means the telemetry had no toe columns (a run before the writer).
            gate_vs_script: dict[str, Any] = {}
            for seed, entry in ratios.items():
                seeded_gate = seeded["per_seed"].get(seed, {}).get("values", {}).get(DM4A_GATE)
                control_gate = (
                    ((control or {}).get("per_seed", {}).get(seed) or {})
                    .get("values", {})
                    .get(DM4A_GATE)
                )
                gate_vs_script[seed] = {
                    "gate": {"seeded": seeded_gate, "control": control_gate},
                    "script": {
                        "seeded": entry["steady"]["seeded"][0]
                        if entry["steady"]["seeded"]
                        else None,
                        "control": entry["steady"]["control"][0]
                        if entry["steady"]["control"]
                        else None,
                    },
                }
            row["registry_gate_vs_script"] = {"gate_id": DM4A_GATE, "per_seed": gate_vs_script}
            row["detected_on_seeds"] = caught[
                "steady"
            ]  # the adopted definition (DEC-42), at the plan's limit alone
            row["detected_on_seeds_rest_over_episode"] = caught["episode"]
            row["seeds"] = len(ratios)
            # separation: the injected run's ratio against the clean control's, per seed (the plan's 0.10 limit is the T9 value; the tolerance proper is set above the clean controls at the burn-in, DEC-42)
            separated = 0
            factors: list[float] = []
            for entry in ratios.values():
                seeded_values = [v for v in entry["steady"]["seeded"] if v is not None]
                control_values = [v for v in entry["steady"]["control"] if v is not None]
                if seeded_values and control_values and min(seeded_values) > max(control_values):
                    separated += 1
                    if max(control_values) > 0:
                        factors.append(round(min(seeded_values) / max(control_values), 2))
            row["separated_on_seeds"] = separated
            row["separation_factor_per_seed"] = factors
            control_over_limit = any(
                v is not None and v > DM4A_LIMIT
                for entry in ratios.values()
                for v in entry["steady"]["control"]
            )
            row["control_over_the_plans_limit"] = control_over_limit
            row["evaluation"] = (
                f"DM4a (toe bone, steady steps, the resting height the lowest over the steady steps: the definition adopted on 20 Oct, DEC-42): the injected run's ratio exceeds the clean control's on {separated} of {len(ratios)} seeds"
                + (f" (a factor of {min(factors)} to {max(factors)})" if factors else "")
                + f"; at the plan's {DM4A_LIMIT} limit alone it is above it on the injected run and at or below it on the control on {caught['steady']} of {len(ratios)} seeds"
                + (
                    " because the clean control is itself above the limit: the tolerance proper is set above the clean controls at the burn-in (DEC-42), so this row's detection rests on the separation, not on the limit"
                    if control_over_limit
                    else ""
                )
                + f"; with the resting height the lowest over the whole episode (the reading T9 was first accepted under) {caught['episode']} of {len(ratios)}; the registry gate H.dyn_foot_skating and the side-file script agree per seed (registry_gate_vs_script)"
            )
        if seeded is not None:
            row["seeded"]["episode_inputs"] = seeded.get("episode_inputs", "none")
        if control is not None:
            row["control"] = {
                "run": control_id,
                "failing_gates_per_seed": {
                    s: p["failing_gates"] for s, p in control["per_seed"].items()
                },
                "episode_inputs": control.get("episode_inputs", "none"),
            }
        rows.append(row)
    return rows


def results_markdown(result: dict[str, Any]) -> str:
    """The results table of the evidence README: one row per defect class of the library, what was run or why not, recall over the three seeds and the clean control's state."""
    lines = [
        "| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |",
        "|---|---|---|---|---|---|",
    ]
    for row in result["validation"]:
        gates = ", ".join(f"`{g}`" for g in row.get("detecting_gates") or []) or "-"
        if row["status"] == "run":
            if "separated_on_seeds" in row:
                outcome = f"separated from the control on {row['separated_on_seeds']} of {row['seeds']} seeds (DM4a by the registry gate and the side-file script, see below)"
            else:
                outcome = row.get("evaluation", "")
        else:
            outcome = row.get("evaluation") or row["status"]
        if row["status"] == "run" and "not evaluated" in row.get("evaluation", ""):
            # the detecting metric needs the probe streams, but the registry's other gates may already see the defect: say which, per seed, so that nothing is hidden
            per_seed = (row.get("seeded") or {}).get("failing_gates_per_seed") or {}
            seen = {g for gates_of_seed in per_seed.values() for g in gates_of_seed}
            observed = (
                ", ".join(
                    f"`{g}` on {sum(1 for v in per_seed.values() if g in v)} of {len(per_seed)} seeds"
                    for g in sorted(seen)
                )
                or "no registry gate fails"
            )
            outcome += f"; observed on the seeded run: {observed}"
        control = row.get("control") or {}
        clean = (
            f"`{control['run']}`: {control['clean_on_seeds']} of 3"
            if control.get("clean_on_seeds") is not None
            else "-"
        )
        revisions = row.get("fixture_revisions")
        rev = (
            ", ".join(f"{k} {v}" for k, v in sorted(revisions.items()))
            if isinstance(revisions, dict)
            else "-"
        )
        metric = row.get("detecting_metric") or ""
        defect = (
            f"{row['reserve']} ({row['defect_id']}'s mechanism)"
            if row.get("reserve")
            else row["defect_id"]
        )
        lines.append(
            f"| {defect} | `{row['task_id']}` | {metric} {gates} | {outcome} | {clean} | {rev} |"
        )
    noted = sorted({row["defect_id"] for row in result["validation"]} & set(DETECTION_NOTES))
    if noted:
        lines += ["", "Notes on detection:", ""]
        lines += [
            f"* **{d}** (and any reserve bound to its mechanism): {DETECTION_NOTES[d]}"
            for d in noted
        ]
    return "\n".join(lines) + "\n"


def determinism_markdown(result: dict[str, Any]) -> str:
    """The determinism table: for every judged run and robot, whether the three fresh-launch replays are identical, the first divergent step, the number of DISTINCT first-step states over the launches
    (1, 2 or 3) and the first row's robot_z per launch; and the distribution of that number over the runs (a free data point for tau at the burn-in)."""
    lines = [
        "| run | robot | replays identical | first divergent step | distinct first-step states | robot_z of row 0 per launch (seeds 11, 22, 33) |",
        "|---|---|---|---|---|---|",
    ]
    histogram: dict[int, int] = {}
    perturbed = []
    for run_id, fixture in sorted(result["fixtures"].items()):
        for robot, replay in sorted(fixture.get("replays", {}).items()):
            if isinstance(replay, dict) and replay.get("applicable") is False:
                perturbed.append(run_id)
                lines.append(
                    f"| `{run_id}` | `{robot}` | not applicable (perturbed seeds) | - | - | - |"
                )
                continue
            if not isinstance(replay, dict) or "first_step_states" not in replay:
                continue
            states = replay["first_step_states"]
            histogram[states["distinct"]] = histogram.get(states["distinct"], 0) + 1
            z = ", ".join(str(v) for v in states["robot_z_row0"].values())
            first = replay["first_divergent_step"]
            lines.append(
                f"| `{run_id}` | `{robot}` | {'yes' if replay['identical'] else 'NO'} | {'none' if first is None else first} | {states['distinct']} of {states['launches']} | {z} |"
            )
    runs = sum(histogram.values())
    lines += [
        "",
        "Runs by number of distinct first-step states over their three launches: "
        + (
            ", ".join(
                f"{k} state{'s' if k != 1 else ''}: {v}" for k, v in sorted(histogram.items())
            )
            or "none"
        )
        + f" ({runs} run-robots).",
    ]
    if perturbed:
        lines += [
            "",
            f"{len(set(perturbed))} runs used the whole EpisodeInputsV2: {DETERMINISM_NOT_APPLICABLE}.",
        ]
    return "\n".join(lines) + "\n"


def appendix_markdown(result: dict[str, Any]) -> str:
    """The set-aside runs and the fixture revisions of a table, as the appendix of the evidence README (every control that failed before it was fixed, and how often each fixture was revised)."""
    lines = [
        "| run directory | fixture | revision | gates failed (per seed) | cause (from `revisions.json`) |",
        "|---|---|---|---|---|",
    ]
    for a in result["set_aside_runs"]:
        per_seed = a["failing_gates_per_seed"]
        distinct = {json.dumps(v) for v in per_seed.values()}
        if len(distinct) == 1:
            gates = per_seed[next(iter(per_seed))]
            shown = "no episode ran" if gates is None else (", ".join(gates) or "none")
        else:
            shown = "; ".join(
                f"seed {k}: {', '.join(v or []) or 'none'}" for k, v in per_seed.items()
            )
        revision = (
            f"{a['fixture_revision']} of {a['fixture_revisions']}"
            if a["fixture_revision"]
            else "unknown"
        )
        cause = a["cause"] or "UNDOCUMENTED"
        lines.append(
            f"| `{a['root']}/{a['dir']}` | `{a['run_id']}` | {revision} | {shown} | {cause} |"
        )
    revised = {k: n for k, n in result["fixture_revisions"].items() if n > 1}
    lines += [
        "",
        "Fixtures revised more than once (revisions): "
        + (", ".join(f"`{k}` {n}" for k, n in sorted(revised.items())) or "none"),
    ]
    return "\n".join(lines) + "\n"


def episode_inputs_of(summary: dict[str, Any]) -> str:
    """``v2`` when the suite gave each seed the whole EpisodeInputsV2 (``summary.json``'s ``episode_inputs.form``), else ``none``
    (seed only, and every run from before the suite recorded it)."""
    form = (summary.get("episode_inputs") or {}).get("form")
    return "v2" if form == "v2" else "none"


def task_control_bands(row: dict[str, Any], control: dict[str, Any], tau: float) -> dict[str, Any]:
    """05 section 9.3's per-task control band of each detecting gate: [min - tau, max + tau] over the clean control's seeds, with the raw
    min and max (tau is set at the burn-in; 0 until then). A control that is not clean on every seed gives no band, and says why."""
    if not all(is_clean_seed(p) for p in control["per_seed"].values()):
        return {"not_computed": "the control is not clean on every seed"}
    out: dict[str, Any] = {}
    for gate in row["detecting_gates"]:
        values = [
            float(p["values"][gate])
            for p in control["per_seed"].values()
            if isinstance(p["values"].get(gate), int | float)
        ]
        if not values:
            out[gate] = {"samples": 0}
            continue
        low, high = control_band(values, tau)
        out[gate] = {
            "min": round(min(values), 6),
            "max": round(max(values), 6),
            "samples": len(values),
            "tau": tau,
            "band": [round(low, 6), round(high, 6)],
            "episode_inputs": control.get("episode_inputs", "none"),
        }
    return out


def exposure_of_run(
    root: Path, run_dir: Path, item: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Per seed, the EXR's median linear luminance over each required view's aimed-at floor region at each canonical
    frame (05 section 11.3's exposure statistic, ``capture_frames.view_regions``): what ``H.exposure_window`` will
    judge once its window is calibrated (G2a apartment, G2b yard)."""
    goal = GoalSpec.model_validate_json((root / item["goal"]).read_bytes())
    out: dict[str, list[dict[str, Any]]] = {}
    for seed in SEEDS:
        capture = run_dir / f"seed_{seed}" / "first_in_session" / "capture"
        if not (capture / "frames.json").is_file():
            continue
        out[str(seed)] = [
            {
                "camera": e["camera"],
                "t": e["t"],
                "floor_median_luminance": e["floor_median_luminance"],
            }
            for e in view_regions(capture, goal)
            if e.get("floor_median_luminance")
        ]
    return out


def exposure_separation(seeded: dict[str, Any], control: dict[str, Any]) -> dict[str, Any]:
    """CAL4's reading while ``H.exposure_window`` has no window (05 section 11.3's proposal: per family and required
    view, within +-k EV of the reference median, k such that CAL4 fails and every control passes).  Per required view:
    the control's median over its seeds and canonical times, the control's largest distance from it (the narrowest
    window every control frame passes) and the seeded frames' smallest distance from it; it separates when the
    seeded minimum exceeds the control maximum on every view."""
    views: dict[str, Any] = {}
    cameras = sorted(
        {e["camera"] for frames in control.values() for e in frames}
        | {e["camera"] for frames in seeded.values() for e in frames}
    )
    for camera in cameras:
        c = [
            e["floor_median_luminance"]
            for f in control.values()
            for e in f
            if e["camera"] == camera
        ]
        d = [
            e["floor_median_luminance"] for f in seeded.values() for e in f if e["camera"] == camera
        ]
        if not c or not d:
            views[camera] = {"measured": False, "control_frames": len(c), "seeded_frames": len(d)}
            continue
        ref = statistics.median(c)
        c_ev = [math.log2(v / ref) for v in c]
        d_ev = [math.log2(v / ref) for v in d]
        views[camera] = {
            "measured": True,
            "control_median_luminance": round(ref, 6),
            "control_frames": len(c),
            "seeded_frames": len(d),
            "control_max_abs_ev": round(max(abs(x) for x in c_ev), 3),
            "seeded_min_abs_ev": round(min(abs(x) for x in d_ev), 3),
            "seeded_ev_range": [round(min(d_ev), 3), round(max(d_ev), 3)],
            "separates": min(abs(x) for x in d_ev) > max(abs(x) for x in c_ev),
        }
    measured = [v for v in views.values() if v["measured"]]
    return {
        "views": views,
        "separates_on_every_view": bool(measured) and all(v["separates"] for v in measured),
    }


def table(root: Path, roots: list[Path], tau: float) -> dict[str, Any]:
    runs = plan(root)
    registry = _registry(root)
    fixtures: dict[str, Any] = {}
    selected: set[Path] = set()
    revision_counts: dict[str, int] = {}
    undocumented_revisions: list[str] = []
    for item in runs:
        # the run directory made on the CURRENT version of the fixture: a run of an earlier version is evidence of that version, not of this one
        current = hashlib.sha256((root / item["spec"]).read_bytes()).hexdigest()
        versions = registry.get("fixtures", {}).get(item["run_id"], {}).get("revisions", [])
        revision_counts[item["run_id"]] = len(versions)
        if not versions or versions[-1]["spec_file_sha256"] != current:
            undocumented_revisions.append(item["run_id"])
        run_dir = None
        for r in roots:
            candidate = r / item["run_id"]
            if not (candidate / "summary.json").is_file():
                continue
            file_sha = _load(candidate / "summary.json").get("spec_file_sha256")
            if file_sha is None or file_sha == current:
                run_dir = candidate
                break
        if run_dir is None:
            continue
        selected.add(run_dir)
        summary = _load(run_dir / "summary.json")
        inputs = episode_inputs_of(summary)
        per_seed: dict[str, Any] = {}
        for seed in SEEDS:
            result = episode_check(root, run_dir, seed, item)
            gates = result.get("gates", {})
            per_seed[str(seed)] = {
                "error": result.get("error"),
                "problems": result.get("problems"),
                "hard_failures": result.get("hard_failures"),
                "failing_gates": sorted(g for g, v in gates.items() if v.get("passed") is False),
                "soft_failing_gates": sorted(
                    g
                    for g, v in gates.items()
                    if v.get("passed") is False and not v.get("hard", True)
                ),
                "values": {
                    g: gates[g].get("value")
                    for g in sorted(gates)
                    if gates[g].get("value") is not None
                },
                # H.dyn_light_pose's value is a ratio since 22 Oct; its metres and degrees per fixed light
                "light_pose": result.get("light_pose"),
                "unity_gate_disagreements": (result.get("unity_gates") or {}).get("disagreements"),
                "playmode_seed": summary.get("playmode_seeds", {})
                .get(str(seed), {})
                .get("suite", {})
                .get("passed"),
            }
        replays: dict[str, Any] = {}
        if inputs == "v2":
            replays = {
                rid: {"applicable": False, "reason": DETERMINISM_NOT_APPLICABLE}
                for rid in sorted(_load(root / item["spec"]).get("robots", {}))
            }
        else:
            try:
                per_robot: dict[str, list[list[dict[str, float]]]] = {}
                for seed in SEEDS:
                    for rid, rows in _telemetry_rows(run_dir, seed, root / item["spec"]).items():
                        per_robot.setdefault(rid, []).append(rows)
                for rid, runs_of_robot in per_robot.items():
                    if len(runs_of_robot) >= 2:
                        comparison = compare_replays(runs_of_robot)
                        replays[rid] = {
                            "runs": comparison.runs,
                            "rows": comparison.rows,
                            "identical": comparison.identical,
                            "scene_columns_within_bound": comparison.scene_columns_within_bound,
                            "first_divergent_step": comparison.first_divergent_step,
                            "largest_deviation": {
                                k: round(v, 6)
                                for k, v in sorted(
                                    comparison.max_abs_deviation.items(), key=lambda kv: -kv[1]
                                )[:5]
                            },
                            # the Jackal's first-step state is a finite set across fresh launches (DEC-39 read T4 as 'within tau across fresh launches'): how many DISTINCT first rows the launches of this run
                            # had (1, 2 or 3; the robot's own columns: every column but the wall clock and the scene-wide prop column, as compare_replays reads them, 22 Oct) and the first
                            # row's robot_z per launch, a free data point for tau at the burn-in
                            "first_step_states": {
                                "distinct": len(
                                    {
                                        json.dumps(
                                            sorted(
                                                (k, v)
                                                for k, v in launch[0].items()
                                                if k not in SCENE_COLUMNS
                                            )
                                        )
                                        for launch in runs_of_robot
                                        if launch
                                    }
                                ),
                                "launches": len(runs_of_robot),
                                "robot_z_row0": {
                                    str(seed): launch[0].get("robot_z")
                                    for seed, launch in zip(SEEDS, runs_of_robot, strict=False)
                                    if launch
                                },
                            },
                        }
            except Exception as exc:
                replays = {"error": f"{type(exc).__name__}: {exc}"}
        fixtures[item["run_id"]] = {
            "role": item["role"],
            "task_id": item["task_id"],
            "defect_id": item["defect_id"],
            "held_out": item["held_out"],
            "spec": item["spec"],
            "episode_inputs": inputs,
            "fixture_revision": revision_counts[item["run_id"]],
            "fixture_revisions": revision_counts[item["run_id"]],
            "injection": item.get("injection"),
            "dm4a": dm4a_of_run(run_dir),
            "spec_sha256": summary.get("spec_sha256"),
            "template_sha256": summary.get("template_sha256"),
            "build_success": summary.get("build_success"),
            "editmode_passed": (summary.get("editmode") or {}).get("passed"),
            "editmode_failed": (summary.get("editmode") or {}).get("failed"),
            "per_seed": per_seed,
            "replays": replays,
            "exposure": exposure_of_run(root, run_dir, item),
        }
    manifest = _load(root / DEFECTS / "manifest.json")
    validation: list[dict[str, Any]] = []
    for task_id, entry in sorted(manifest["fixtures"].items()):
        seeded = fixtures.get(f"{task_id}-seeded")
        base_run = "ref" if entry["reference"] == "reference" else f"var-{entry['reference']}"
        control = fixtures.get(f"{task_id}-control") or fixtures.get(base_run)
        row: dict[str, Any] = {
            "task_id": task_id,
            "defect_id": entry["defect_id"],
            # a reserve (05 section 9.5) is bound to the library entry whose mechanism it is (E1's library has no reserve ids)
            **({"reserve": entry["reserve"]} if entry.get("reserve") else {}),
            "lint_class": entry["lint_class"],
            "detecting_gates": entry["detecting_gates"],
            "held_out": entry["held_out"],
            "needs_probe_streams": entry["needs_probe_streams"],
            "status": "not run",
            # the fixtures this defect rests on and how often each was revised: a control that failed before it was fixed is in set_aside_runs
            "fixture_revisions": {
                run_id: revision_counts.get(run_id, 0)
                for run_id in dict.fromkeys(
                    [
                        f"{task_id}-seeded",
                        f"{task_id}-control"
                        if f"{task_id}-control" in revision_counts
                        else base_run,
                        base_run,
                    ]
                )
            },
        }
        if seeded is None and task_id in DEFERRED:
            row["status"] = "deferred"
            row["evaluation"] = DEFERRED[task_id]
        if seeded is not None:
            row["status"] = "run"
            caught = {
                seed: sorted(set(entry["detecting_gates"]) & set(per["failing_gates"]))
                for seed, per in seeded["per_seed"].items()
            }
            row["seeded"] = {
                "failing_gates_per_seed": {
                    s: p["failing_gates"] for s, p in seeded["per_seed"].items()
                },
                "detecting_gates_that_failed_per_seed": caught,
                "detected_on_seeds": sum(1 for v in caught.values() if v),
                "seeds": len(caught),
            }
            if entry["needs_probe_streams"] or not entry["detecting_gates"]:
                row["evaluation"] = (
                    "not evaluated: the detecting metric needs the probe streams (S3-B30)"
                )
            elif not any(HARD_GATE.get(g, False) for g in entry["detecting_gates"]):
                # a soft detecting gate (RR5's DM4a, DEC-59): recorded, never counted in the hard gates' matrix
                row["evaluation"] = (
                    f"not evaluated: {', '.join(entry['detecting_gates'])} is soft; observed "
                    f"{row['seeded']['detected_on_seeds']} of {row['seeded']['seeds']} seeds"
                )
            else:
                row["evaluation"] = (
                    "recall "
                    + f"{row['seeded']['detected_on_seeds']} of {row['seeded']['seeds']} seeds"
                )
            if entry.get("blocked"):
                # run and kept as evidence, but its control cannot be clean: the row is not validated
                row["blocked"] = entry["blocked"]
                row["evaluation"] = (
                    f"blocked, not validated: {entry['blocked']}; {row['evaluation']}"
                )
            if entry.get("premise_not_met"):
                # the seeded root did not produce the failure the plan expects of it (as D7 on A02): its misses say nothing about the gates
                row["premise_not_met"] = entry["premise_not_met"]
                row["evaluation"] = (
                    f"premise not met: {entry['premise_not_met']}; {row['evaluation']}, "
                    "not counted in the gate matrix's recall"
                )
        if control is not None:
            row["control"] = {
                "run": base_run if f"{task_id}-control" not in fixtures else f"{task_id}-control",
                "failing_gates_per_seed": {
                    s: p["failing_gates"] for s, p in control["per_seed"].items()
                },
                "clean_on_seeds": sum(1 for p in control["per_seed"].values() if is_clean_seed(p)),
                "soft_failing_gates_per_seed": {
                    s: p["soft_failing_gates"] for s, p in control["per_seed"].items()
                },
                "episode_inputs": control.get("episode_inputs", "none"),
            }
            row["control_bands"] = task_control_bands(row, control, tau)
        if seeded is not None:
            row["seeded"]["episode_inputs"] = seeded.get("episode_inputs", "none")
        if entry["defect_id"] == "CAL4" and seeded is not None and control is not None:
            # H.exposure_window has no window until G2a/G2b: CAL4 is read from the canonical medians, never counted as passed
            row["exposure"] = exposure_separation(seeded["exposure"], control["exposure"])
            ex = row["exposure"]
            row["evaluation"] = (
                "not evaluated: H.exposure_window has no window until its calibration (05 section 11.3; G2a apartment, "
                "G2b yard); the canonical medians "
                + ("separate" if ex["separates_on_every_view"] else "do NOT separate")
                + " on every required view ("
                + "; ".join(
                    f"{cam}: seeded at least {v['seeded_min_abs_ev']} EV from the control's median, the control within {v['control_max_abs_ev']} EV"
                    for cam, v in sorted(ex["views"].items())
                    if v["measured"]
                )
                + ")"
            )
        validation.append(row)
    # recall and false positives per gate, over the evaluated defects and the clean controls
    validation.extend(unity_side_rows(fixtures, revision_counts, tau))
    fb11 = _fb11_text(root)
    for item in NOT_BUILT:
        if item["task_id"] in manifest["fixtures"]:
            continue  # built since: its row is the manifest's
        row = dict(item)
        row.update(
            {
                "lint_class": None,
                "detecting_gates": [],
                "held_out": False,
                "needs_probe_streams": False,
            }
        )
        if item.get("plan_rule") == "FB11":
            row["plan_rule_text"] = fb11
        validation.append(row)
    gate_matrix: dict[str, dict[str, int]] = {}
    for row in validation:
        if (
            row["status"] != "run"
            or row["held_out"]
            or row.get("blocked")
            or "not evaluated" in row.get("evaluation", "")
        ):
            continue
        for gate in row["detecting_gates"]:
            cell = gate_matrix.setdefault(
                gate, {"defect_runs": 0, "detected": 0, "control_runs": 0, "false_positives": 0}
            )
            for caught_gates in (
                {}
                if row.get("premise_not_met")
                else row["seeded"]["detecting_gates_that_failed_per_seed"]
            ).values():
                cell["defect_runs"] += 1
                cell["detected"] += 1 if gate in caught_gates else 0
            for failing in (row.get("control") or {"failing_gates_per_seed": {}})[
                "failing_gates_per_seed"
            ].values():
                cell["control_runs"] += 1
                cell["false_positives"] += 1 if gate in failing else 0
    # control bands of the continuous detecting metrics on the clean runs (E1's control_band)
    bands: dict[str, Any] = {}
    candidates = {
        rid: f
        for rid, f in fixtures.items()
        if f["role"] in ("reference", "control", "variant_reference")
    }
    # the bands are the clean runs' only: a control that fails a hard gate is a finding about its fixture, listed here, not a sample of the clean distribution
    excluded_from_bands = sorted(
        rid
        for rid, f in candidates.items()
        if not all(is_clean_seed(p) for p in f["per_seed"].values())
    )
    clean = [f for rid, f in candidates.items() if rid not in excluded_from_bands]
    metrics: dict[str, list[float]] = {}
    for f in clean:
        for per in f["per_seed"].values():
            for gate, value in per["values"].items():
                if isinstance(value, int | float):
                    metrics.setdefault(gate, []).append(float(value))
    for gate, values in sorted(metrics.items()):
        low, high = control_band(values, tau)
        bands[gate] = {"band": [round(low, 6), round(high, 6)], "samples": len(values), "tau": tau}
    aside = set_aside_runs(roots, selected, registry, {r["run_id"] for r in runs})
    return {
        "schema_version": "1.0",
        "item": "S3-B33 apartment validation",
        "seeds": list(SEEDS),
        "catalogue": str(CATALOGUE),
        "tau_s": tau,
        "tau_note": "the burn-in tolerance tau is set at the burn-in (G3), not here; the bands are the clean runs' [min, max] widened by this tau",
        "fixtures": fixtures,
        "episode_inputs": {
            form: sorted(rid for rid, f in fixtures.items() if f["episode_inputs"] == form)
            for form in ("none", "v2")
        },
        "validation": validation,
        "gate_matrix": gate_matrix,
        "control_bands": bands,
        "control_bands_exclude": excluded_from_bands,
        "detection_notes": {
            d: DETECTION_NOTES[d]
            for d in sorted({r["defect_id"] for r in validation} & set(DETECTION_NOTES))
        },
        "not_run": sorted(r["task_id"] for r in validation if r["status"] == "not run"),
        "fixture_revisions": revision_counts,
        "undocumented_fixture_revisions": sorted(undocumented_revisions),
        "set_aside_runs": aside,
        "undocumented_set_aside_runs": sorted(
            f"{a['root']}/{a['dir']}" for a in aside if not a["documented"]
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--family", default="apartment_v1", choices=sorted(FAMILIES))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    sub.add_parser("revisions")
    run = sub.add_parser("run")
    run.add_argument("--runs", required=True, help="comma-separated run ids from `plan`")
    run.add_argument(
        "--root", type=Path, required=True, help="where the run directories go (under var/)"
    )
    run.add_argument("--timeout-s", type=float, default=900.0)
    run.add_argument(
        "--episode-inputs",
        choices=("none", "v2"),
        default="none",
        help="each seed's in/episode.json: 'none' the seed only (nominal episodes, the default until G1c), 'v2' the whole EpisodeInputsV2 (05 section 13's perturbations)",
    )
    tab = sub.add_parser("table")
    tab.add_argument(
        "--root",
        type=Path,
        action="append",
        required=True,
        help="a directory of run directories (repeatable)",
    )
    tab.add_argument("--out", type=Path, required=True)
    tab.add_argument("--tau", type=float, default=0.0)
    tab.add_argument(
        "--appendix",
        type=Path,
        help="also write the set-aside runs and fixture revisions as a Markdown table",
    )
    tab.add_argument(
        "--results",
        type=Path,
        help="also write the per-defect results table as Markdown",
    )
    tab.add_argument(
        "--determinism",
        type=Path,
        help="also write the determinism table (replays and first-step states per run) as Markdown",
    )
    args = parser.parse_args(argv)
    use_family(args.family)
    root = repo_root()
    if args.command == "plan":
        print(json.dumps(plan(root), indent=1))
        return 0
    if args.command == "revisions":
        skeleton = {
            item["run_id"]: {"spec": item["spec"], "revisions": git_revisions(root, item["spec"])}
            for item in plan(root)
        }
        print(json.dumps(skeleton, indent=1))
        return 0
    if args.command == "run":
        wanted = args.runs.split(",")
        by_id = {item["run_id"]: item for item in plan(root)}
        unknown = [w for w in wanted if w not in by_id]
        if unknown:
            print(json.dumps({"error": "unknown runs", "runs": unknown}))
            return 2
        args.root.mkdir(parents=True, exist_ok=True)
        worst = 0
        for run_id in wanted:
            worst = max(
                worst,
                run_one(root, by_id[run_id], args.root, args.timeout_s, args.episode_inputs),
            )
        return 0 if worst == 0 else 1
    result = table(root, args.root, args.tau)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if args.appendix:
        args.appendix.parent.mkdir(parents=True, exist_ok=True)
        args.appendix.write_text(appendix_markdown(result), encoding="utf-8", newline="\n")
    if args.results:
        args.results.parent.mkdir(parents=True, exist_ok=True)
        args.results.write_text(results_markdown(result), encoding="utf-8", newline="\n")
    if args.determinism:
        args.determinism.parent.mkdir(parents=True, exist_ok=True)
        args.determinism.write_text(determinism_markdown(result), encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "out": str(args.out),
                "runs": len(result["fixtures"]),
                "not_run": result["not_run"],
                "set_aside": len(result["set_aside_runs"]),
                "undocumented": result["undocumented_set_aside_runs"]
                + result["undocumented_fixture_revisions"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
