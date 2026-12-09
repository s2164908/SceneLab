"""threshold-flip-r1: the follower's step rule against the post-DEC-47 template, and the 2 cm threshold.

Reads the run directories in place (``~/Dev/projects/SceneLab-runs/``) and writes ``comparison.json`` and ``comparison.md`` next to this file. For
every seed of every run: the episode check, computed with the ``rule-run`` checkout's verifier (main's Python; the scratch branch changes C#
only), as the validation table computes it; whether the Jackal tipped (least up_y), where the first tilt began (up_y under 0.95) and
what it was doing in the second before; its in-place turns (planar speed under 0.08 m/s, yaw rate over 15 degrees per second) and whether
a wheel could be on the living-room threshold then (chassis within 0.3 m of x = 3.0 and 0.5 m of z = 2.0); and how often the step rule
deferred a turn (``[step-rule]`` lines in the seed's PlayMode log).

    uv run --frozen python artifacts/threshold-flip-r1/analyse.py
"""

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path
from typing import Any

RUNS = Path("/home/user/Dev/projects/SceneLab-runs")
ARCHIVE = RUNS / "archive" / "2026-10-23" / "lane-b"
HERE = Path(__file__).resolve().parent
SEEDS = (11, 22, 33)
VERIFIER = RUNS / "rule-run"

# (label, family, run id, [(side, run dir, checkout whose fixtures the run used)])
ROWS: list[tuple[str, str, str, list[tuple[str, Path, Path]]]] = [
    ("apt cart_parks revision 2 (ffdee27)", "apartment_v1", "var-cart_parks", [
        ("main (DEC-47)", RUNS / "flip-main/var/unity-v2/flip-rev2/var-cart_parks", RUNS / "flip-main"),
        ("step rule", RUNS / "flip-rule/var/unity-v2/flip-rev2/var-cart_parks", RUNS / "flip-rule"),
        ("main, 2 cm threshold", RUNS / "flip-2cm/var/unity-v2/flip-rev2/var-cart_parks", RUNS / "flip-2cm"),
    ]),
]
for run in ("ref", "var-store_route", "var-cart_parks"):
    ROWS.append((f"apt {run}", "apartment_v1", run, [
        ("main (DEC-47)", ARCHIVE / "ipf-run/var-unity-v2/ipf-apt" / run, VERIFIER),
        ("step rule", RUNS / "rule-run/var/unity-v2/rule-apt" / run, VERIFIER),
    ]))
ROWS.append(("apt apt-d6-seeded", "apartment_v1", "apt-d6-seeded", [
    ("main (DEC-47)", RUNS / "base-run/var/unity-v2/base-apt/apt-d6-seeded", VERIFIER),
    ("step rule", RUNS / "rule-run/var/unity-v2/rule-apt/apt-d6-seeded", VERIFIER),
]))
ROWS.append(("yard ref", "street_yard_v1", "ref", [
    ("main (DEC-47)", ARCHIVE / "ipf-run/var-unity-v2/ipf-yard/ref", VERIFIER),
    ("step rule", RUNS / "rule-run/var/unity-v2/rule-yard/ref", VERIFIER),
]))
ROWS.append(("yard var-gate (RR1's control)", "street_yard_v1", "var-gate", [
    ("main (DEC-47)", RUNS / "base-run/var/unity-v2/base-yard/var-gate", VERIFIER),
    ("step rule", RUNS / "rule-run/var/unity-v2/rule-yard/var-gate", VERIFIER),
]))

_plans: dict[tuple[Path, str], dict[str, Any]] = {}


def plan_item(checkout: Path, family: str, run_id: str) -> dict[str, Any]:
    if (checkout, family) not in _plans:
        out = subprocess.run(["uv", "run", "--frozen", "python", "scripts/stage3_apartment_validation.py", "--family", family, "plan"],
                             cwd=checkout, check=True, capture_output=True, text=True).stdout
        data = json.loads(out)
        items = data if isinstance(data, list) else data.get("runs", data)
        _plans[(checkout, family)] = {item["run_id"]: item for item in items}
    return _plans[(checkout, family)][run_id]


def episode_check(checkout: Path, family: str, run_id: str, run_dir: Path, seed: int, out: Path) -> dict[str, Any]:
    seed_dir = run_dir / f"seed_{seed}"
    if not (seed_dir / "first_in_session" / "episode_receipt.json").is_file():
        return {"error": "no first_in_session episode"}
    item = plan_item(checkout, family, run_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    argv = ["uv", "run", "--frozen", "python", "scripts/unity_v2_episode_check.py", "--episode", str(seed_dir / "first_in_session"),
            "--spec", str(checkout / item["spec"]), "--goal", str(checkout / item["goal"]), "--catalogue", str(checkout / item["catalogue"]),
            "--out", str(out), "--suite-summary", str(run_dir / "summary.json")]
    for name, flag in (("unity_gates.json", "--unity-gates"), ("episode_inputs.json", "--episode-inputs")):
        if (seed_dir / name).is_file():
            argv += [flag, str(seed_dir / name)]
    subprocess.run(argv, cwd=VERIFIER, check=False, capture_output=True, text=True)
    try:
        return json.loads(out.read_text())
    except (OSError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def gates(check: dict[str, Any]) -> dict[str, Any]:
    if "error" in check:
        return {"error": check["error"]}
    g = check.get("gates", {})
    robot = next(iter(check.get("robots", {}).values()), {})
    return {"hard_failures": sorted(check.get("hard_failures", [])),
            "arrival_s": (g.get("H.dyn_arrival") or {}).get("value"),
            "stuck_s": (g.get("H.dyn_stuck") or {}).get("value"),
            "final_distance_to_goal_m": robot.get("final_distance_to_goal_m")}


def motion(run_dir: Path, seed: int, apartment: bool) -> dict[str, Any]:
    path = run_dir / f"seed_{seed}" / "first_in_session" / "telemetry" / "jackal_0.csv"
    if not path.is_file():
        return {"error": "no telemetry"}
    rows = [r for r in csv.DictReader(path.open()) if float(r["t"]) >= 0.0]
    ups = [float(r["up_y"]) for r in rows]
    tilt = next((i for i, u in enumerate(ups) if u < 0.95), None)
    out: dict[str, Any] = {"min_up_y": round(min(ups), 4), "tipped": min(ups) < 0.0}
    if tilt is not None:
        r = rows[tilt]
        before = rows[max(0, tilt - 50):tilt + 1]
        rates = [abs(((float(b["robot_yaw_deg"]) - float(a["robot_yaw_deg"]) + 180.0) % 360.0 - 180.0) / 0.02) for a, b in zip(before, before[1:])]
        out["first_tilt"] = {"t_s": float(r["t"]), "at": [round(float(r["robot_x"]), 3), round(float(r["robot_z"]), 3)],
                             "grounded": "".join(r[f"wheel_grounded_{w}"] for w in ("fl", "fr", "rl", "rr")),
                             "max_yaw_rate_deg_s_1s_before": round(max(rates), 1) if rates else None,
                             "speed_m_s": float(r["speed_m_s"] or 0.0)}
    turns: list[dict[str, Any]] = []
    current: list[dict[str, float]] = []
    for a, b in zip(rows, rows[1:]):
        rate = ((float(b["robot_yaw_deg"]) - float(a["robot_yaw_deg"]) + 180.0) % 360.0 - 180.0) / 0.02
        if float(b["speed_m_s"] or 0.0) < 0.08 and abs(rate) > 15.0:
            if current and float(b["t"]) - current[-1]["t"] > 0.07:
                turns.append(_turn(current, apartment))
                current = []
            current.append({"t": float(b["t"]), "rate": rate, "x": float(b["robot_x"]), "z": float(b["robot_z"]),
                            "rear": int(b["wheel_grounded_rl"] or 0) + int(b["wheel_grounded_rr"] or 0)})
    if current:
        turns.append(_turn(current, apartment))
    out["turns"] = [t for t in turns if t["turned_deg"] >= 5.0]
    log = run_dir / f"seed_{seed}" / "playmode.log"
    out["step_rule_deferrals"] = sum(1 for line in log.open(errors="replace") if "[step-rule]" in line) if log.is_file() else None
    return out


def _turn(samples: list[dict[str, float]], apartment: bool) -> dict[str, Any]:
    duration = samples[-1]["t"] - samples[0]["t"] + 0.02
    turned = sum(abs(s["rate"]) * 0.02 for s in samples)
    return {"t_start_s": round(samples[0]["t"], 2), "turned_deg": round(turned, 1), "mean_rate_deg_s": round(turned / duration, 1),
            "at": [round(samples[0]["x"], 2), round(samples[0]["z"], 2)],
            "at_threshold": apartment and any(abs(s["x"] - 3.0) <= 0.3 and abs(s["z"] - 2.0) <= 0.5 for s in samples),
            "rear_airborne_s": round(sum(0.02 for s in samples if s["rear"] < 2), 2)}


def main() -> int:
    result = []
    for label, family, run_id, sides in ROWS:
        entry: dict[str, Any] = {"label": label, "family": family, "run_id": run_id, "sides": {}}
        for side, run_dir, checkout in sides:
            seeds = {}
            for seed in SEEDS:
                check = episode_check(checkout, family, run_id, run_dir, seed,
                                      HERE / "checks" / label.split(" (")[0].replace(" ", "_") / side.replace(" ", "_").replace(",", "").replace("(", "").replace(")", "") / f"seed_{seed}.json")
                seeds[str(seed)] = {"gates": gates(check), "jackal": motion(run_dir, seed, family == "apartment_v1")}
            entry["sides"][side] = {"run_dir": str(run_dir), "seeds": seeds}
        result.append(entry)
    (HERE / "comparison.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["| row | side | seed | hard failures | arrival s | stuck s | tipped (least up_y) | first tilt | step-rule deferrals | in-place turns at the threshold |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for entry in result:
        for side, data in entry["sides"].items():
            for seed, s in data["seeds"].items():
                g, j = s["gates"], s["jackal"]
                fails = g.get("error") or (", ".join(g["hard_failures"]) or "none")
                tilt = j.get("first_tilt")
                tilt_text = (f"t {tilt['t_s']:.2f} s at ({tilt['at'][0]}, {tilt['at'][1]}), wheels {tilt['grounded']}, {tilt['max_yaw_rate_deg_s_1s_before']}°/s before"
                             if tilt else "-")
                thr = [t for t in j.get("turns", []) if t["at_threshold"]]
                thr_text = "; ".join(f"{t['mean_rate_deg_s']}°/s, rear airborne {t['rear_airborne_s']} s" for t in thr) or "-"
                lines.append(f"| {entry['label']} | {side} | {seed} | {fails} | {g.get('arrival_s')} | {g.get('stuck_s')} | "
                             f"{'yes' if j.get('tipped') else 'no'} ({j.get('min_up_y')}) | {tilt_text} | {j.get('step_rule_deferrals')} | {thr_text} |")
    (HERE / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
