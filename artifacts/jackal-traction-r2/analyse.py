"""jackal-traction-r2: each run under improved patch friction against its patch-friction run (apartment r3, yard r3, cart_parks revision 2).

Run from the repository root of a checkout of the scratch branch (the run worktree ``ipf-run``); reads the run directories in place and
writes ``comparison.json`` and ``comparison.md`` next to this file. For every seed of every run, both sides' episode checks are
computed here with this checkout's verifier (``scripts/unity_v2_episode_check.py``, as the validation table runs it), and r3's own
recorded check is read too where it exists, so a difference that comes from the verifier rather than from the run would show. The
Jackal's in-place turns are read from each seed's telemetry: steps with a planar speed below 0.08 m/s and a yaw rate above 15 degrees
per second, grouped into turns; a turn is "at the threshold" when the chassis is within 0.3 m of the living-room threshold's line
(x = 3.0; the step is 0.1 m deep and the wheels 0.131 m from the centre) and 0.5 m of its centre (z = 2.0): a wheel can be on the 3 cm step.

    uv run --frozen python artifacts/jackal-traction-r2/analyse.py
"""

from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

RUNS = Path("/home/user/Dev/projects/SceneLab-runs")
OLD = RUNS / "reval-run" / "var" / "unity-v2"
NEW = RUNS / "ipf-run" / "var" / "unity-v2"
HERE = Path(__file__).resolve().parent
SEEDS = (11, 22, 33)
THRESHOLD_X, THRESHOLD_Z = 3.0, 2.0

# (label, family, run id, patch-friction run dir and its checkout, improved run dir and its checkout)
PAIRS: list[tuple[str, str, str, Path, Path, Path, Path]] = [
    ("apt rev2 cart_parks", "apartment_v1", "var-cart_parks",
     RUNS / "rev2-patch/var/unity-v2/rev2-cart_parks/var-cart_parks", RUNS / "rev2-patch",
     RUNS / "rev2-ipf/var/unity-v2/rev2-cart_parks/var-cart_parks", RUNS / "rev2-ipf"),
]
for run in ("ref", "var-cart_parks", "var-store_route", "apt-d10a-seeded", "apt-d10a-control", "apt-d10b-seeded", "var-ramp15"):
    PAIRS.append((f"apt {run}", "apartment_v1", run, OLD / "apt-val-r3" / run, RUNS / "ipf-run", NEW / "ipf-apt" / run, RUNS / "ipf-run"))
for run, old_root in (("ref", "yard-val-r2"), ("yard-rr6-seeded", "yard-val-r3"), ("var-ramp10", "yard-val-r3"),
                      ("yard-d10b-seeded", "yard-val-r2"), ("var-ramp15", "yard-val-r2")):
    PAIRS.append((f"yard {run}", "street_yard_v1", run, OLD / old_root / run, RUNS / "ipf-run", NEW / "ipf-yard" / run, RUNS / "ipf-run"))

_plans: dict[tuple[Path, str], dict[str, Any]] = {}


def plan_item(checkout: Path, family: str, run_id: str) -> dict[str, Any]:
    key = (checkout, family)
    if key not in _plans:
        out = subprocess.run(
            ["uv", "run", "--frozen", "python", "scripts/stage3_apartment_validation.py", "--family", family, "plan"],
            cwd=checkout, check=True, capture_output=True, text=True,
        ).stdout
        data = json.loads(out)
        items = data if isinstance(data, list) else data.get("runs", data)
        _plans[key] = {item["run_id"]: item for item in items}
    return _plans[key][run_id]


def episode_check(checkout: Path, family: str, run_id: str, run_dir: Path, seed: int, out: Path) -> dict[str, Any]:
    seed_dir = run_dir / f"seed_{seed}"
    episode = seed_dir / "first_in_session"
    if not (episode / "episode_receipt.json").is_file():
        return {"error": "no first_in_session episode"}
    item = plan_item(checkout, family, run_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    argv = ["uv", "run", "--frozen", "python", "scripts/unity_v2_episode_check.py", "--episode", str(episode),
            "--spec", str(checkout / item["spec"]), "--goal", str(checkout / item["goal"]),
            "--catalogue", str(checkout / item["catalogue"]), "--out", str(out), "--suite-summary", str(run_dir / "summary.json")]
    if (seed_dir / "unity_gates.json").is_file():
        argv += ["--unity-gates", str(seed_dir / "unity_gates.json")]
    if (seed_dir / "episode_inputs.json").is_file():
        argv += ["--episode-inputs", str(seed_dir / "episode_inputs.json")]
    # the verifier and the telemetry readers are this checkout's (main d2ee598's Python), for both sides
    subprocess.run(argv, cwd=RUNS / "ipf-run", check=False, capture_output=True, text=True)
    try:
        return json.loads(out.read_text())
    except (OSError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def gate_summary(check: dict[str, Any]) -> dict[str, Any]:
    if "error" in check:
        return {"error": check["error"]}
    gates = check.get("gates", {})

    def value(name: str) -> Any:
        g = gates.get(name)
        return None if g is None else g.get("value")

    robot = next(iter(check.get("robots", {}).values()), {})
    return {
        "hard_failures": sorted(check.get("hard_failures", [])),
        "arrival_s": value("H.dyn_arrival"),
        "stuck_s": value("H.dyn_stuck"),
        "tipover": value("H.dyn_tipover"),
        "final_distance_to_goal_m": robot.get("final_distance_to_goal_m"),
        "soft_failures": sorted(k for k, g in gates.items() if not g.get("hard") and g.get("passed") is False),
    }


def turns(run_dir: Path, seed: int, apartment: bool) -> dict[str, Any]:
    path = run_dir / f"seed_{seed}" / "first_in_session" / "telemetry" / "jackal_0.csv"
    if not path.is_file():
        return {"error": "no telemetry"}
    rows = list(csv.DictReader(path.open()))
    out: list[dict[str, Any]] = []
    current: list[dict[str, float]] = []
    min_up, max_tilt = 1.0, 0.0
    previous = None
    for row in rows:
        t = float(row["t"])
        if t < 0:
            previous = row
            continue
        up = float(row["up_y"])
        min_up = min(min_up, up)
        max_tilt = max(max_tilt, float(row["support_tilt_deg"] or 0.0))
        if previous is not None:
            dt = t - float(previous["t"])
            dyaw = (float(row["robot_yaw_deg"]) - float(previous["robot_yaw_deg"]) + 180.0) % 360.0 - 180.0
            rate = dyaw / dt if dt > 0 else 0.0
            speed = float(row["speed_m_s"] or 0.0)
            grounded = sum(int(row[f"wheel_grounded_{w}"] or 0) for w in ("fl", "fr", "rl", "rr"))
            sample = {"t": t, "rate": rate, "x": float(row["robot_x"]), "z": float(row["robot_z"]), "up": up,
                      "tilt": float(row["support_tilt_deg"] or 0.0), "grounded": grounded,
                      "rear": int(row["wheel_grounded_rl"] or 0) + int(row["wheel_grounded_rr"] or 0)}
            if speed < 0.08 and abs(rate) > 15.0:
                if current and t - current[-1]["t"] > 0.07:
                    out.append(_turn(current, apartment))
                    current = []
                current.append(sample)
        previous = row
    if current:
        out.append(_turn(current, apartment))
    return {"min_up_y": round(min_up, 4), "max_support_tilt_deg": round(max_tilt, 2), "flipped": min_up < 0.0,
            "turns": [t for t in out if t["turned_deg"] >= 5.0]}


def _turn(samples: list[dict[str, float]], apartment: bool) -> dict[str, Any]:
    duration = samples[-1]["t"] - samples[0]["t"] + 0.02
    turned = sum(abs(s["rate"]) * 0.02 for s in samples)
    at_threshold = apartment and any(abs(s["x"] - THRESHOLD_X) <= 0.3 and abs(s["z"] - THRESHOLD_Z) <= 0.5 for s in samples)
    return {
        "t_start_s": round(samples[0]["t"], 2),
        "duration_s": round(duration, 2),
        "turned_deg": round(turned, 1),
        "mean_rate_deg_s": round(turned / duration, 1),
        "at": [round(samples[0]["x"], 2), round(samples[0]["z"], 2)],
        "at_threshold": at_threshold,
        "min_up_y": round(min(s["up"] for s in samples), 4),
        "max_support_tilt_deg": round(max(s["tilt"] for s in samples), 2),
        "fewest_wheels_grounded": min(int(s["grounded"]) for s in samples),
        "rear_airborne_s": round(sum(0.02 for s in samples if s["rear"] < 2), 2),
    }


def main() -> int:
    result: list[dict[str, Any]] = []
    for label, family, run_id, old_dir, old_checkout, new_dir, new_checkout in PAIRS:
        entry: dict[str, Any] = {"label": label, "family": family, "run_id": run_id, "patch_dir": str(old_dir), "improved_dir": str(new_dir), "seeds": {}}
        for seed in SEEDS:
            side: dict[str, Any] = {}
            for name, run_dir, checkout in (("patch", old_dir, old_checkout), ("improved", new_dir, new_checkout)):
                check = episode_check(checkout, family, run_id, run_dir, seed, HERE / "checks" / label.replace(" ", "_") / name / f"seed_{seed}.json")
                recorded = run_dir / f"seed_{seed}" / "episode_check.json"
                side[name] = {
                    "gates": gate_summary(check),
                    "recorded_gates": gate_summary(json.loads(recorded.read_text())) if recorded.is_file() else None,
                    "jackal": turns(run_dir, seed, family == "apartment_v1"),
                }
            entry["seeds"][str(seed)] = side
        result.append(entry)
        print(label, file=sys.stderr)
    (HERE / "comparison.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["| run | seed | patch: hard failures | improved: hard failures | arrival s (patch → improved) | stuck s | in-place turns, mean deg/s (patch → improved) | at the threshold | min up_y |",
             "|---|---|---|---|---|---|---|---|---|"]
    for entry in result:
        for seed, side in entry["seeds"].items():
            p, i = side["patch"], side["improved"]

            def fails(s: dict[str, Any]) -> str:
                g = s["gates"]
                return g.get("error") or (", ".join(g["hard_failures"]) or "none")

            def rate(s: dict[str, Any]) -> str:
                ts = s["jackal"].get("turns", [])
                return "/".join(str(t["mean_rate_deg_s"]) for t in ts) or "-"

            def thr(s: dict[str, Any]) -> str:
                ts = [t for t in s["jackal"].get("turns", []) if t["at_threshold"]]
                return "/".join(f"{t['mean_rate_deg_s']}°/s rear-air {t['rear_airborne_s']} s" for t in ts) or "-"

            lines.append(
                f"| {entry['label']} | {seed} | {fails(p)} | {fails(i)} | {p['gates'].get('arrival_s')} → {i['gates'].get('arrival_s')} | "
                f"{p['gates'].get('stuck_s')} → {i['gates'].get('stuck_s')} | {rate(p)} → {rate(i)} | {thr(p)} → {thr(i)} | "
                f"{p['jackal'].get('min_up_y')} → {i['jackal'].get('min_up_y')} |"
            )
    (HERE / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
