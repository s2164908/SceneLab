"""Read a real episode's telemetry v2 and traces with E1's readers and run the v2 verifier on them (S3-B27).

The Unity PlayMode launch (``EpisodeTelemetryTests``, run by ``scripts/unity_v2_suite.py --playmode``)
writes ``episode/telemetry/<robot_id>.csv``, ``episode/trace/*`` and ``episode/episode_receipt.json``. This
script is the acceptance link to S3-B10 and S3-B12: it loads them through ``scenelab.verify_v2``'s strict
readers (a column, row count or range the readers reject fails here), then runs ``verify_episode`` with the
spec, GoalSpec and catalogue the job was built from, and writes the gate report and a short summary of what
each robot did. It is a check of the evidence, not a gate: the verifier's verdict on a fixture is recorded,
and a hard failure on a canonical fixture is expected where the fixture was written to contain a defect.

    uv run --frozen python scripts/unity_v2_episode_check.py \\
        --episode artifacts/telemetry-v2-r1/street_yard/episode \\
        --spec fixtures/v2/scenes/street_yard_canonical.json \\
        --goal fixtures/v2/goals/street_yard_canonical.json \\
        --catalogue fixtures/v2/catalogues/street_yard_dev.json --out <dir>/episode_check.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import uuid
from pathlib import Path
from typing import Any

from scenelab.cli import emit
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import EpisodeInputsV2
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.capture_frames import (
    index_problems,
    load_index,
    required_views_verdict,
    view_regions,
)
from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.shadows import evaluate_shadows
from scenelab.verify_v2.telemetry import (
    EPISODE_ROWS,
    PRE_ROLL_ROWS,
    Telemetry,
    load_robot_telemetry,
)
from scenelab.verify_v2.traces import load_trace
from scenelab.verify_v2.verifier import (
    TELEMETRY_GATES,
    BuildFacts,
    light_pose_extent,
    verify_episode,
)


def _floats(values: list[float | None]) -> list[float]:
    return [v for v in values if v is not None]


def unity_gate_disagreements(
    unity: dict[str, dict[str, Any]],
    spec: SceneSpec,
    telemetry: dict[str, Telemetry],
    profile: str,
) -> list[dict[str, Any]]:
    """Where the PlayMode mirrors' verdicts (``unity_gates.json``, ``GateMirrors``) differ from the Python gates on the same telemetry (05 section 10.2: the Python gate decides,
    the disagreement is logged). One entry per robot and gate: the verdict, value and first time on each side."""
    defs = {g.gate: g for g in gates_for(profile)}
    out: list[dict[str, Any]] = []
    for rid, verdicts in sorted(unity.items()):
        for gate, mirror in sorted(verdicts.items()):
            d = defs.get(gate)
            if d is None or gate not in TELEMETRY_GATES or rid not in telemetry:
                continue
            result = TELEMETRY_GATES[gate](d, spec, rid, telemetry[rid])
            python = {"passed": result.passed, "value": result.value, "first_t": result.t_first_s}

            def same(a: Any, b: Any) -> bool:
                return (a is None) == (b is None) and (
                    a is None or math.isclose(a, b, abs_tol=1e-6)
                )

            if (
                python["passed"] != mirror["passed"]
                or not same(python["value"], mirror["value"])
                or not same(python["first_t"], mirror["first_t"])
            ):
                out.append({"robot": rid, "gate": gate, "unity": mirror, "python": python})
    return out


def urp_check(receipt: dict[str, Any], spec: SceneSpec) -> tuple[dict[str, Any], list[str]]:
    """The spec's /lighting/urp against what the run applied (``episode_receipt.json``'s ``urp``, ``UrpOverride.cs``).

    A receipt without it comes from a run before S3-B30 r5, which rendered with the pipeline asset's 50 m and 4
    cascades whatever the spec said; that is reported, not a problem. A recorded value that differs from the spec's is.
    """
    want = {
        "shadow_distance_m": spec.lighting.urp.shadow_distance_m,
        "cascade_count": spec.lighting.urp.cascade_count,
    }
    urp = receipt.get("urp")
    if not isinstance(urp, dict) or not urp.get("applied"):
        reason = "not recorded: a run before S3-B30 r5 rendered with the pipeline asset's shadow distance and cascades"
        record = {
            "spec": want,
            "applied": False,
            "note": reason if urp is None else urp.get("problem", reason),
        }
        note = str(record["note"])
        return record, [] if urp is None else [note if note.startswith("urp:") else f"urp: {note}"]
    got = {
        "shadow_distance_m": urp.get("shadow_distance_m"),
        "cascade_count": urp.get("cascade_count"),
    }
    problems = [
        f"urp: {key} applied {got[key]}, the spec says {want[key]}"
        for key in want
        if got[key] is None or not math.isclose(float(got[key]), float(want[key]), abs_tol=1e-4)
    ]
    return {"spec": want, "applied": True, "run": got, "asset": urp.get("asset")}, problems


def capture_masks(capture: Path, goal: GoalSpec) -> dict[str, Any]:
    """The label masks' problems and the required views' region measurements (``capture_frames.view_regions``)."""
    problems = index_problems(load_index(capture))
    return {"problems": problems, "view_regions": [] if problems else view_regions(capture, goal)}


def robot_summary(telemetry: Telemetry, goal: tuple[float, float]) -> dict[str, Any]:
    episode = telemetry.episode()
    final = episode[-1]
    x, z = final.get("robot_x"), final.get("robot_z")
    speeds = _floats(telemetry.column("speed_m_s", episode))
    summary: dict[str, Any] = {
        "rows": len(telemetry.rows),
        "pre_roll_rows": sum(1 for r in telemetry.rows if r["t"] < 0),  # type: ignore[operator]
        "episode_rows": len(episode),
        "physics_steps_all_one": all(r.get("physics_steps") == 1.0 for r in telemetry.rows),
        "final_distance_to_goal_m": round(math.hypot(x - goal[0], z - goal[1]), 4)
        if isinstance(x, float) and isinstance(z, float)
        else None,
        "max_speed_m_s": round(max(speeds), 4) if speeds else None,
        "path_statuses": sorted({str(r["path_status"]) for r in telemetry.rows}),
    }
    for column in (
        "robot_max_pen_m",
        "limb_max_pen_m",
        "limb_min_margin_m",
        "prop_max_pen_m",
        "contact_count",
    ):
        values = _floats(telemetry.column(column))
        summary[column] = (
            {"min": round(min(values), 6), "max": round(max(values), 6)} if values else None
        )
    arrived = next(
        (
            r["t"]
            for r in episode
            if isinstance(r.get("robot_x"), float)
            and math.hypot(r["robot_x"] - goal[0], r["robot_z"] - goal[1]) <= 0.25  # type: ignore[operator]
        ),
        None,
    )
    summary["t_arrival_s"] = arrived
    return summary


def read_episode_inputs(path: Path) -> EpisodeInputsV2 | None:
    """The suite's ``seed_<n>/episode_inputs.json``: the whole EpisodeInputsV2 of a perturbed run, or None for the seed-only form of a
    nominal run (``{"seed", "seed_set", "spec_sha256"}``, no robots), whose robots start at the spec's spawns."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    return EpisodeInputsV2.model_validate(doc) if "robots" in doc else None


def editmode_verdict(suite_summary: Path | None) -> tuple[bool, str]:
    """What ``H.editmode_tests`` (the named EditMode tests executed and passed) reads: the suite's ``summary.json``, whose EditMode stage passes only when every required test
    executed and none failed or is missing; true by assumption, and said so, when no summary is given."""
    if suite_summary is None:
        return True, "assumed true: no --suite-summary"
    editmode = json.loads(suite_summary.read_text(encoding="utf-8")).get("editmode") or {}
    passed = (
        editmode.get("passed") is True
        and not editmode.get("failed")
        and not editmode.get("missing")
        and editmode.get("executed", 0) > 0
        and editmode.get("executed") == editmode.get("total")
    )
    return (
        passed,
        f"the suite summary {suite_summary.name}: {editmode.get('executed')} of {editmode.get('total')} executed",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--episode", type=Path, required=True, help="the episode/ directory")
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--goal", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="where to write the JSON report")
    parser.add_argument(
        "--unity-gates",
        type=Path,
        default=None,
        help="the run's unity_gates.json (the PlayMode mirrors' verdicts): disagreements with the Python gates are logged",
    )
    parser.add_argument(
        "--suite-summary",
        type=Path,
        default=None,
        help="the run's suite summary.json: H.editmode_tests is true only when its EditMode stage passed with every required test executed",
    )
    parser.add_argument(
        "--episode-inputs",
        type=Path,
        default=None,
        help="the suite's seed_<n>/episode_inputs.json: for a perturbed run (the whole EpisodeInputsV2) H.static_penetration places each robot at its "
        "effective spawn; the seed-only form of a nominal run, or no file, leaves the spec's spawn",
    )
    args = parser.parse_args(argv)

    spec = SceneSpec.model_validate_json(args.spec.read_bytes())
    goal = GoalSpec.model_validate_json(args.goal.read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    episode_inputs = (
        None if args.episode_inputs is None else read_episode_inputs(args.episode_inputs)
    )
    receipt = json.loads((args.episode / "episode_receipt.json").read_text(encoding="utf-8"))

    problems: list[str] = list(receipt.get("problems", []))
    urp, urp_problems = urp_check(receipt, spec)
    problems.extend(urp_problems)
    editmode_passed, editmode_source = editmode_verdict(args.suite_summary)
    telemetry = load_robot_telemetry(args.episode / "telemetry", spec.robots)
    trace = load_trace(args.episode / "trace")
    for rid, tel in telemetry.items():
        if len(tel.rows) != PRE_ROLL_ROWS + EPISODE_ROWS:
            problems.append(f"{rid}: {len(tel.rows)} rows")
    capture = args.episode / "capture"
    shadows = (
        evaluate_shadows(capture, spec=spec, goal=goal, catalogue=catalogue, trace=trace)
        if (capture / "frames.json").is_file()
        else None
    )
    views = required_views_verdict(capture, goal)
    report = verify_episode(
        profile=goal.test_profile,
        spec=spec,
        goal=goal,
        catalogue=catalogue,
        trace=trace,
        telemetry=telemetry,
        build=BuildFacts(
            compiled=True,
            editmode_passed=editmode_passed,
            required_views_ok=bool(views["passed"]),
            frames_complete=True,
        ),
        candidate_id=uuid.uuid4(),
        episode_seed=trace.header.episode_seed,
        worker_seconds=float(receipt.get("wall_seconds", 0.0)),
        shadows=shadows,
        episode_inputs=episode_inputs,
    )
    summary = {
        "schema_version": "1.0",
        "episode": str(args.episode),
        "spec_sha256_of_trace_header": trace.header.spec_sha256,
        "trace_header_simulated": trace.header.simulated,
        "readers": "scenelab.verify_v2.telemetry.load_robot_telemetry + traces.load_trace (strict)",
        "problems": problems,
        # the spec's /lighting/urp as the run applied it (S3-B30 r5)
        "urp": urp,
        "editmode_tests": {"passed": editmode_passed, "source": editmode_source},
        "robots": {
            rid: robot_summary(tel, (spec.robots[rid].goal.x, spec.robots[rid].goal.z))
            for rid, tel in sorted(telemetry.items())
        },
        "trace": {
            "object_samples": len(trace.objects),
            "nav_samples": len(trace.nav),
            "light_samples": len(trace.lights),
        },
        "gates": {
            r.gate: {"passed": r.passed, "hard": r.hard, "value": r.value, "t_first_s": r.t_first_s}
            for r in report.results
        },
        "hard_failures": sorted(r.gate for r in report.hard_failures()),
        "dvc_valid": report.dvc_valid(),
        # LPI's two components beside its ratio (H.dyn_light_pose's value since 22 Oct): per fixed light, the worst displacement and turn
        "light_pose": {
            lid: None
            if ext is None
            else {"worst_m": round(ext[0], 6), "worst_deg": round(ext[1], 6)}
            for lid, ext in light_pose_extent(goal, trace).items()
        },
        "episode_inputs_file": None if args.episode_inputs is None else str(args.episode_inputs),
        # DM1a and DM1b from the shadow probes (S3-B30), when the episode has a capture
        "shadows": None if shadows is None else shadows.summary(),
        # the canonical label masks: what each required view shows of the region it is aimed at (report only; the
        # H.required_views rule, DEC-57, is required_views_verdict below)
        "capture_masks": None if shadows is None else capture_masks(capture, goal),
        # H.required_views (DEC-57): each required view's measures and verdict
        "required_views": views,
    }
    if args.unity_gates is not None:
        unity = json.loads(args.unity_gates.read_text(encoding="utf-8"))["robots"]
        summary["unity_gates"] = {
            "robots": sorted(unity),
            "disagreements": unity_gate_disagreements(unity, spec, telemetry, goal.test_profile),
        }
    args.out.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    emit({"out": str(args.out), "problems": problems, "hard_failures": summary["hard_failures"]})
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
