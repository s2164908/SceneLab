"""Re-check recorded episodes after the 22 Oct change to two gate values (``H.dyn_light_pose`` and ``H.static_penetration``).

LPI's value became the worst normalised excess (a ratio against 1.0, the verdict rule unchanged), and ``H.static_penetration``
became the larger of the built scene's box overlap before any physics step (the pre-check's rule (1), robots at the episode's
effective spawn) and the pre-roll's measured depth.  This script runs the verifier as it was before the change (``--old-commit``,
loaded from git) and as it is now on the SAME inputs for every recorded episode under the given run roots, and lists every value
change and every verdict change of any gate, so a change can only come from the two gates.

Inputs per run directory (``<root>/<run>/summary.json``): the spec and catalogue are found by the file hashes the suite recorded
(``spec_file_sha256``, ``catalogue_sha256``) among every version of ``fixtures/`` and ``catalogue/`` in the repository's history;
the GoalSpec is the summary's goal path (else, for a summary that predates it, the validation plan's goal for that run id) at the
run's commit (``--root DIR=COMMIT``; LPI reads only which lights it fixes); the episode inputs are the suite's
``seed_<n>/episode_inputs.json`` (a nominal run's seed-only form leaves the spec's spawns).  DM1a and DM1b are not evaluated (no
shadow verdict is passed to either verifier; neither gate changed).  Nothing under the run roots is written.

    uv run --frozen python scripts/stage3_gate_value_recheck.py --old-commit 8781b66 \\
        --root ~/Dev/projects/SceneLab-runs/reval-run/var/unity-v2/apt-val-r3=7cc47dc --out artifacts/gate-value-recheck-r1
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import runpy
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import EpisodeInputsV2
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.precheck import deepest_overlap
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.verify_v2 import verifier as new_verifier
from scenelab.verify_v2.telemetry import load_robot_telemetry
from scenelab.verify_v2.traces import load_trace

CHANGED = ("H.dyn_light_pose", "H.static_penetration")


def _git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo_root()), *args], input=data, capture_output=True, check=True
    ).stdout


def old_verifier(commit: str) -> ModuleType:
    """The verifier module as it was at ``commit``, imported beside the current one (its imports resolve to the current
    modules; only ``contracts/v2/precheck.py`` changed besides it, additively)."""
    source = _git("show", f"{commit}:src/scenelab/verify_v2/verifier.py")
    path = Path(tempfile.mkdtemp(prefix="old-verifier-")) / f"verifier_{commit}.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location(f"scenelab_verifier_{commit}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


def blob_index() -> dict[str, tuple[str, str]]:
    """sha256 of the bytes -> (blob, path) for every version of every file under ``fixtures/`` and ``catalogue/`` on any ref."""
    raw = _git(
        "log",
        "--all",
        "--format=",
        "--raw",
        "--no-abbrev",
        "--no-renames",
        "--",
        "fixtures",
        "catalogue",
    ).decode()
    blobs: dict[str, str] = {}
    for line in raw.splitlines():
        if line.startswith(":"):
            meta, path = line.split("\t", 1)
            new = meta.split()[3]
            if set(new) != {"0"}:
                blobs.setdefault(new, path)
    contents = _git("cat-file", "--batch", data="\n".join(blobs).encode() + b"\n")
    out: dict[str, tuple[str, str]] = {}
    at = 0
    while at < len(contents):
        header_end = contents.index(b"\n", at)
        blob, _, size = contents[at:header_end].decode().split()
        body = contents[header_end + 1 : header_end + 1 + int(size)]
        out[hashlib.sha256(body).hexdigest()] = (blob, blobs[blob])
        at = header_end + 1 + int(size) + 1
    return out


def _bytes_by_hash(sha: str, index: dict[str, tuple[str, str]]) -> tuple[bytes, str] | None:
    hit = index.get(sha)
    if hit is None:
        return None
    return _git("cat-file", "blob", hit[0]), hit[1]


def _gates(report: Any) -> dict[str, dict[str, Any]]:
    return {
        r.gate: {
            "passed": r.passed,
            "hard": r.hard,
            "value": r.value,
            "unit": r.unit,
            "threshold": r.threshold,
        }
        for r in report.results
    }


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, abs_tol=1e-9)
    return bool(a == b)


def episode(
    seed_dir: Path,
    spec: SceneSpec,
    goal: GoalSpec,
    catalogue: Catalogue,
    old: ModuleType,
    check: dict[str, Any],
) -> dict[str, Any]:
    ep = seed_dir / "first_in_session"
    telemetry = load_robot_telemetry(ep / "telemetry", spec.robots)
    trace = load_trace(ep / "trace")
    receipt = json.loads((ep / "episode_receipt.json").read_text(encoding="utf-8"))
    editmode_passed, _ = check["editmode_verdict"](seed_dir.parent / "summary.json")
    inputs_path = seed_dir / "episode_inputs.json"
    inputs: EpisodeInputsV2 | None = (
        check["read_episode_inputs"](inputs_path) if inputs_path.is_file() else None
    )
    common: dict[str, Any] = {
        "profile": goal.test_profile,
        "spec": spec,
        "goal": goal,
        "catalogue": catalogue,
        "trace": trace,
        "telemetry": telemetry,
        "candidate_id": uuid.UUID(int=0),
        "episode_seed": trace.header.episode_seed,
        "worker_seconds": float(receipt.get("wall_seconds", 0.0)),
    }
    facts = {
        "compiled": True,
        "editmode_passed": editmode_passed,
        "required_views_ok": True,
        "frames_complete": True,
    }
    before = old.verify_episode(**common, build=old.BuildFacts(**facts))
    after = new_verifier.verify_episode(
        **common, build=new_verifier.BuildFacts(**facts), episode_inputs=inputs
    )
    g0, g1 = _gates(before), _gates(after)
    changes = [
        {"gate": gate, "before": g0.get(gate), "after": g1.get(gate)}
        for gate in sorted(set(g0) | set(g1))
        if not (
            gate in g0
            and gate in g1
            and all(_same(g0[gate][k], g1[gate][k]) for k in ("passed", "hard", "value"))
        )
    ]
    recorded = seed_dir / "episode_check.json"
    sanity: dict[str, Any] = {}
    if recorded.is_file():
        then = json.loads(recorded.read_text(encoding="utf-8")).get("gates", {})
        for gate in CHANGED:
            if gate in then and gate in g0:
                sanity[gate] = (
                    _same(then[gate].get("value"), g0[gate]["value"])
                    and then[gate].get("passed") == g0[gate]["passed"]
                )
    return {
        "episode_inputs": "v2" if inputs is not None else "none",
        "changes": changes,
        "verdict_flips": [
            c["gate"]
            for c in changes
            if (c["before"] or {}).get("passed") != (c["after"] or {}).get("passed")
        ],
        "unexpected": [c["gate"] for c in changes if c["gate"] not in CHANGED],
        "hard_failures_before": sorted(r.gate for r in before.hard_failures()),
        "hard_failures_after": sorted(r.gate for r in after.hard_failures()),
        "dvc_valid_before": before.dvc_valid(),
        "dvc_valid_after": after.dvc_valid(),
        "static_penetration_parts": static_parts(spec, catalogue, telemetry, inputs),
        "light_pose_extent": {
            lid: None if ext is None else [round(ext[0], 6), round(ext[1], 6)]
            for lid, ext in new_verifier.light_pose_extent(goal, trace).items()
        },
        "recorded_check_agrees_with_old_verifier": sanity,
    }


def static_parts(
    spec: SceneSpec, catalogue: Catalogue, telemetry: dict[str, Any], inputs: EpisodeInputsV2 | None
) -> dict[str, Any]:
    """``H.static_penetration``'s two parts: the built overlap (and its pair) and the pre-roll's measured depth."""
    spawns = (
        None if inputs is None else {rid: p.effective_spawn for rid, p in inputs.robots.items()}
    )
    built, pair = deepest_overlap(spec, catalogue, spawns)
    measured = max(new_verifier._measured_static_penetration(t) for t in telemetry.values())
    return {"built_m": round(built, 6), "built_pair": pair, "measured_m": round(measured, 6)}


def clean(run: str) -> bool:
    """A clean scene (a reference, a variant, a control or an audit read-back), as opposed to a seeded root."""
    return "seeded" not in run


def plan_goals() -> dict[str, str]:
    """``<family>/<run id>`` -> goal path and spec path -> goal path, from the validation plans
    (``stage3_apartment_validation.py plan``) of this checkout, both families (run ids such as ``ref`` exist in both)."""
    validation = runpy.run_path(
        str(Path(__file__).resolve().with_name("stage3_apartment_validation.py"))
    )
    out: dict[str, str] = {}
    for family in validation["FAMILIES"]:
        validation["use_family"](family)
        for item in validation["plan"](repo_root()):
            out[f"{family}/{item['run_id']}"] = out[item["spec"]] = item["goal"]
    return out


def _input_bytes(
    sha: str, path: str, commit: str, index: dict[str, tuple[str, str]]
) -> tuple[bytes, str, bool] | None:
    """A recorded input's bytes: the version whose sha256 the suite recorded, else the path at the run's commit (flagged: the
    recorded hash did not match any version, e.g. a dev catalogue the suite rewrote)."""
    hit = _bytes_by_hash(sha, index)
    if hit is not None:
        return hit[0], hit[1], True
    try:
        return _git("show", f"{commit}:{path}"), f"{commit}:{path}", False
    except subprocess.CalledProcessError:
        return None


def recheck_root(
    root: Path,
    commit: str,
    index: dict[str, tuple[str, str]],
    old: ModuleType,
    check: dict[str, Any],
    goals: dict[str, str],
) -> dict[str, Any]:
    runs: dict[str, Any] = {}
    for summary_path in sorted(root.glob("*/summary.json")):
        run_dir = summary_path.parent
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        family = Path(str(summary.get("catalogue"))).parent.name
        goal_path = (
            summary.get("goal")
            or goals.get(f"{family}/{run_dir.name}")
            or goals.get(str(summary.get("spec")))
        )
        entry: dict[str, Any] = {
            "spec": summary.get("spec"),
            "goal": goal_path,
            "clean": clean(run_dir.name),
        }
        spec_hit = _input_bytes(
            str(summary.get("spec_file_sha256")), str(summary.get("spec")), commit, index
        )
        cat_hit = _input_bytes(
            str(summary.get("catalogue_sha256")), str(summary.get("catalogue")), commit, index
        )
        if spec_hit is None or cat_hit is None or not goal_path:
            entry["error"] = (
                f"not found: {'spec ' if spec_hit is None else ''}{'catalogue ' if cat_hit is None else ''}"
                f"{'goal' if not goal_path else ''}".strip()
            )
            runs[run_dir.name] = entry
            continue
        try:
            goal_bytes = _git("show", f"{commit}:{goal_path}")
            spec = SceneSpec.model_validate_json(spec_hit[0])
            goal = GoalSpec.model_validate_json(goal_bytes)
            catalogue = Catalogue.model_validate_json(cat_hit[0])
        except Exception as exc:  # an input that no longer parses is a result, not a crash
            entry["error"] = f"{type(exc).__name__}: {exc}"[:400]
            runs[run_dir.name] = entry
            continue
        entry["spec_found_at"] = spec_hit[1]
        entry["catalogue_found_at"] = cat_hit[1]
        entry["recorded_hashes_matched"] = {"spec": spec_hit[2], "catalogue": cat_hit[2]}
        entry["goal_at"] = f"{commit}:{goal_path}"
        seeds: dict[str, Any] = {}
        for seed_dir in sorted(run_dir.glob("seed_*")):
            if not (seed_dir / "first_in_session" / "episode_receipt.json").is_file():
                continue
            try:
                seeds[seed_dir.name] = episode(seed_dir, spec, goal, catalogue, old, check)
            except Exception as exc:  # a malformed episode is a result, not a crash
                seeds[seed_dir.name] = {"error": f"{type(exc).__name__}: {exc}"[:400]}
        entry["seeds"] = seeds
        runs[run_dir.name] = entry
    return {"root": str(root), "commit": commit, "runs": runs}


def _fmt(g: dict[str, Any] | None) -> str:
    if g is None:
        return "-"
    value = g.get("value")
    verdict = {True: "pass", False: "FAIL", None: "n/a"}[g.get("passed")]
    return f"{verdict} {value if value is not None else '-'} {g.get('unit') or ''}".strip()


def markdown(result: dict[str, Any]) -> str:
    lines = [
        "| root | run | seed | inputs | gate | before (8781b66) | after | verdict flip |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in result["roots"]:
        name = Path(r["root"]).name
        for run, entry in r["runs"].items():
            if "error" in entry:
                lines.append(f"| {name} | {run} | - | - | error | {entry['error']} | | |")
                continue
            for seed, ep in entry["seeds"].items():
                if "error" in ep:
                    lines.append(f"| {name} | {run} | {seed} | - | error | {ep['error']} | | |")
                    continue
                for c in ep["changes"]:
                    flip = "**yes**" if c["gate"] in ep["verdict_flips"] else "no"
                    lines.append(
                        f"| {name} | {run} | {seed} | {ep['episode_inputs']} | `{c['gate']}` | {_fmt(c['before'])} | {_fmt(c['after'])} | {flip} |"
                    )
    return "\n".join(lines) + "\n"


def totals(result: dict[str, Any]) -> dict[str, Any]:
    episodes = errors = 0
    flips: list[dict[str, Any]] = []
    unexpected: list[dict[str, Any]] = []
    changed: dict[str, int] = dict.fromkeys(CHANGED, 0)
    agree: dict[str, list[int]] = {g: [0, 0] for g in CHANGED}
    deepest_clean: dict[str, Any] = {"built_m": 0.0}
    for r in result["roots"]:
        for run, entry in r["runs"].items():
            if "error" in entry:
                errors += 1
                continue
            for seed, ep in entry["seeds"].items():
                if "error" in ep:
                    errors += 1
                    continue
                episodes += 1
                for c in ep["changes"]:
                    if c["gate"] in changed:
                        changed[c["gate"]] += 1
                for gate in ep["verdict_flips"]:
                    flips.append(
                        {
                            "root": Path(r["root"]).name,
                            "run": run,
                            "seed": seed,
                            "gate": gate,
                            "clean": entry["clean"],
                        }
                    )
                for gate in ep["unexpected"]:
                    unexpected.append(
                        {"root": Path(r["root"]).name, "run": run, "seed": seed, "gate": gate}
                    )
                for gate, ok in ep["recorded_check_agrees_with_old_verifier"].items():
                    agree[gate][0 if ok else 1] += 1
                parts = ep["static_penetration_parts"]
                if entry["clean"] and parts["built_m"] > deepest_clean["built_m"]:
                    deepest_clean = {
                        "root": Path(r["root"]).name,
                        "run": run,
                        "seed": seed,
                        **parts,
                    }
    return {
        "episodes": episodes,
        "errors": errors,
        "episodes_with_a_value_change": changed,
        "verdict_flips": flips,
        "clean_runs_flipped_to_failing": [f for f in flips if f["clean"]],
        "changes_outside_the_two_gates": unexpected,
        # the over-coverage risk: the deepest built box overlap on a clean run (the limit is 0.01 m)
        "deepest_built_overlap_on_a_clean_run": deepest_clean,
        "recorded_episode_check_agrees_with_the_old_verifier": {
            g: {"agree": a, "disagree": d} for g, (a, d) in agree.items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--old-commit", required=True, help="the commit whose verifier is the 'before'"
    )
    parser.add_argument(
        "--root",
        action="append",
        required=True,
        help="DIR=COMMIT: a run root and the commit its runs were made at",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    old = old_verifier(args.old_commit)
    index = blob_index()
    check = runpy.run_path(str(Path(__file__).resolve().with_name("unity_v2_episode_check.py")))
    goals = plan_goals()
    roots = []
    for item in args.root:
        directory, _, commit = item.rpartition("=")
        roots.append(recheck_root(Path(directory).expanduser(), commit, index, old, check, goals))
    result = {"schema_version": "1.0", "old_commit": args.old_commit, "roots": roots}
    result["totals"] = totals(result)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "recheck.json").write_text(
        json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    (args.out / "changes.md").write_text(markdown(result), encoding="utf-8", newline="\n")
    print(json.dumps(result["totals"], indent=1))
    return 1 if result["totals"]["clean_runs_flipped_to_failing"] else 0


if __name__ == "__main__":
    sys.exit(main())
