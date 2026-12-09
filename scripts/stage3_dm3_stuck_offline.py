"""DM3 stuck, offline: the plan's rule against a 3 s net-displacement reading on recorded episodes (lane A, 23 Oct; no Unity, no model).

The evidence of artifacts/dm3-stuck-offline-r1/ (the manager kept DM3 as 05 §11 writes it).  It reads the raw run roots under
~/Dev/projects/SceneLab-runs/ (specs by the hashes the suite recorded, as stage3_gate_value_recheck.py finds them) and lane B's
traction traces in artifacts/jackal-traction-r1/traces/, and writes one JSON.

    uv run --frozen python scripts/stage3_dm3_stuck_offline.py artifacts/dm3-stuck-offline-r1/results.json

current : speed_m_s < 0.05 for > 3 s while not within the goal radius (verifier._stuck; 05 §11)
window  : net planar displacement over every 3 s window < 0.15 m (0.05 m/s x 3 s) while not within the goal radius
          at any sample of the window ("speed" read as the 3 s average velocity)
"""

import csv
import json
import math
import runpy
import sys
from collections import Counter
from pathlib import Path

from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2 import verifier as V
from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.telemetry import STEP_S, load_robot_telemetry

WINDOW_S, BOUND_M = 3.0, 0.15
R = Path.home() / "Dev/projects/SceneLab-runs"
A = R / "archive/2026-10-22"
ROOTS = [
    (A / "s3-radius-run/var/unity-v2/val-r455", "afedfd6"),
    (A / "s3-radius-run/var/unity-v2/val-r7", "afedfd6"),
    (A / "s3-radius-run8/var/unity-v2/val-r8", "3f29d97"),
    (A / "s3-radius-run8/var/unity-v2/val-r9", "3f29d97"),
    (A / "s3-radius-run8/var/unity-v2/val-d6", "3f29d97"),
    (A / "s3-radius-run9/var/unity-v2/val-d6b", "606ac67"),
    (R / "reval-run/var/unity-v2/apt-val-r3", "7cc47dc"),
    (A / "s3-yard-run/var/unity-v2/yard-val-r1", "dc7dd3e"),
    (A / "s3-yard-run2/var/unity-v2/yard-val-r1-d14", "dfaf92d"),
    (R / "reval-run/var/unity-v2/yard-val-r2", "7cc47dc"),
    (R / "reval-run/var/unity-v2/yard-val-r3", "0e43fc7"),
    (A / "spec-apply-run/var/unity-v2/spec-apply-r1", "97e08db"),
    (A / "spec-apply-run/var/unity-v2/spec-apply-r2", "97e08db"),
    (A / "spec-apply-run/var/unity-v2/spec-apply-com-r1/apartment_v1", "97e08db"),
    (A / "spec-apply-run/var/unity-v2/spec-apply-com-r1/street_yard_v1", "97e08db"),
    (A / "spec-apply-run/var/unity-v2/spec-apply-diag-r1", "97e08db"),
    (A / "spec-apply-main/var/unity-v2/spec-apply-diag-r1", "a17ff4f"),
    (A / "spec-apply-main/var/unity-v2/spec-apply-diag-r2", "a17ff4f"),
]
STUCK = next(g for g in gates_for("room/jackal") if g.gate == "H.dyn_stuck")


def window_rule(track, goal, radius):
    """track: [(t, x, z)] at the step; first t of a stuck window, and the smallest net displacement of any window."""
    n = round(WINDOW_S / STEP_S)
    first, smallest = None, math.inf
    for i in range(n, len(track)):
        t, x, z = track[i]
        _, x0, z0 = track[i - n]
        if any(
            math.hypot(px - goal[0], pz - goal[1]) <= radius for _, px, pz in track[i - n : i + 1]
        ):
            continue
        d = math.hypot(x - x0, z - z0)
        smallest = min(smallest, d)
        if d < BOUND_M and first is None:
            first = t
    return first, (None if math.isinf(smallest) else round(smallest, 4))


def judge(spec, tel_dir):
    out = {}
    for rid, tel in load_robot_telemetry(tel_dir, spec.robots).items():
        cur = V._stuck(STUCK, spec, rid, tel)
        arr = V._arrival(
            next(g for g in gates_for("room/jackal") if g.gate == "H.dyn_arrival"), spec, rid, tel
        )
        track = [(t, x, z) for t, x, z, _ in V._robot_track(tel)]
        goal = spec.robots[rid].goal
        wfirst, wmin = window_rule(track, (goal.x, goal.z), 0.25)
        out[rid] = {
            "current_stuck": cur.passed is False,
            "current_longest_s": cur.value,
            "current_t": cur.t_first_s,
            "window_stuck": wfirst is not None,
            "window_t": wfirst,
            "window_min_disp_m": wmin,
            "arrival_pass": arr.passed is True,
            "prefab": spec.robots[rid].prefab_id,
        }
    return out


check = runpy.run_path(str(Path(__file__).resolve().with_name("stage3_gate_value_recheck.py")))
index = check["blob_index"]()
rows = []
for root, commit in ROOTS:
    for summary_path in sorted(root.glob("*/summary.json")):
        run_dir = summary_path.parent
        summary = json.loads(summary_path.read_text())
        hit = check["_input_bytes"](
            str(summary.get("spec_file_sha256")), str(summary.get("spec")), commit, index
        )
        if hit is None:
            rows.append({"root": root.name, "run": run_dir.name, "error": "spec not found"})
            continue
        spec = SceneSpec.model_validate_json(hit[0])
        for seed_dir in sorted(run_dir.glob("seed_*")):
            tel = seed_dir / "first_in_session" / "telemetry"
            if not tel.is_dir():
                continue
            try:
                for rid, v in judge(spec, tel).items():
                    rows.append(
                        {
                            "root": root.name,
                            "run": run_dir.name,
                            "seed": seed_dir.name,
                            "robot": rid,
                            **v,
                        }
                    )
            except Exception as exc:
                rows.append(
                    {
                        "root": root.name,
                        "run": run_dir.name,
                        "seed": seed_dir.name,
                        "error": f"{type(exc).__name__}: {exc}"[:200],
                    }
                )
# the replay run's own candidates and replays (dev, MA on the canonical apartment)
dev = R / "lanea-replay/var/stage3-dev/ma-g-apartment-replays-r1/candidates"
for cdir in sorted(dev.glob("*/")):
    spec = SceneSpec.model_validate_json((cdir / "spec.json").read_bytes())
    for tel in sorted(cdir.glob("**/first_in_session/telemetry")):
        for rid, v in judge(spec, tel).items():
            rows.append(
                {
                    "root": "dev-replays-r1",
                    "run": cdir.name[:8],
                    "seed": str(tel.parent.parent.relative_to(cdir)),
                    "robot": rid,
                    **v,
                }
            )
# lane B's traction traces (every 0.1 s, z along the ramp): the same two rules on what they record
trace_rows = []
for name in sorted(Path("artifacts/jackal-traction-r1/traces").glob("*.csv")):
    with name.open(encoding="utf-8") as fh:
        rs = list(csv.DictReader(fh))
    t = [float(r["t_s"]) for r in rs]
    z = [float(r["z_m"]) for r in rs]
    v = [float(r["planar_speed_m_s"]) for r in rs]
    arrived = [r["arrived"] == "1" for r in rs]
    dt = t[1] - t[0]
    need = round(3.0 / dt) + 1
    run = best = 0
    cur = False
    for vi, ai in zip(v, arrived, strict=True):
        run = run + 1 if (vi < 0.05 and not ai) else 0
        best = max(best, run)
        cur = cur or run >= need
    n = round(3.0 / dt)
    win = False
    smallest = math.inf
    for i in range(n, len(t)):
        if any(arrived[i - n : i + 1]):
            continue
        d = abs(z[i] - z[i - n])
        smallest = min(smallest, d)
        win = win or d < BOUND_M
    trace_rows.append(
        {
            "trace": Path(name).stem.replace("jackal_traction_follower_", ""),
            "arrived": any(arrived),
            "current_stuck": cur,
            "current_longest_s": round(best * dt, 2),
            "window_stuck": win,
            "window_min_disp_m": None if math.isinf(smallest) else round(smallest, 3),
        }
    )
out = {"rows": rows, "traces": trace_rows}
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
ok = [r for r in rows if "error" not in r]
print("episodes x robots:", len(ok), "errors:", len([r for r in rows if "error" in r]))
print("changes (current -> window):", Counter((r["current_stuck"], r["window_stuck"]) for r in ok))
