"""dec49-confirm-r1: the confirmation batch after DEC-49 (1.2 m doorways on Jackal routes) and DEC-50 (the follower's step rule).

Reads the run directories in place and writes ``comparison.json`` and ``comparison.md`` next to this file. For every seed of every row, here
(``~/Dev/projects/SceneLab-runs/dec49-run``, the branch head) and in r4 (``reval-run``, the DEC-47 template, 1.0 m doorways, no step rule):
the episode check's hard failures as each run stored them (``seed_<n>/episode_check.json``, written by the validation script at run time);
the Jackal's least up_y (a tip-over is up_y below 0); and the step rule's deferrals (``[step-rule]`` lines in the seed's PlayMode log).
For the reference apartment it also lists the required views' seen share at t = 0 (``capture_masks.view_regions``, report only).

    uv run --frozen python artifacts/dec49-confirm-r1/analyse.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

RUNS = Path("/home/user/Dev/projects/SceneLab-runs")
HERE = Path(__file__).resolve().parent
SEEDS = (11, 22, 33)
SIDES = {
    "r4": {"apartment_v1": RUNS / "reval-run/var/unity-v2/apt-val-r4", "street_yard_v1": RUNS / "reval-run/var/unity-v2/yard-val-r4"},
    "dec49": {"apartment_v1": RUNS / "dec49-run/var/unity-v2/apt-val-dec49", "street_yard_v1": RUNS / "dec49-run/var/unity-v2/yard-val-dec49"},
}
APT = ("ref var-cart_parks var-chair_route var-humanoid var-ramp15 var-ramp20 var-store_route apt-cal1-seeded apt-cal2-seeded apt-cal3-seeded "
       "apt-d15-seeded apt-d3-seeded unity-d5-seeded apt-d6-seeded apt-d9-seeded apt-d14-seeded apt-d4-seeded apt-d10a-seeded apt-d10a-control "
       "apt-d10b-seeded").split()
YARD = "ref var-ramp10 var-ramp15 var-ramp20 yard-d10a-seeded yard-d10b-seeded yard-rr6-seeded var-gate yard-rr1-seeded".split()


def seed_row(run_dir: Path, seed: int) -> dict[str, Any]:
    sd = run_dir / f"seed_{seed}"
    out: dict[str, Any] = {}
    try:
        check = json.loads((sd / "episode_check.json").read_text())
        out["hard_failures"] = sorted(check.get("hard_failures", []))
        views = (check.get("capture_masks") or {}).get("view_regions") or []
        out["seen_share_t0"] = {v["camera"]: v.get("seen_share") for v in views if v.get("t") == 0.0}
    except (OSError, ValueError) as exc:
        out["error"] = f"episode_check: {type(exc).__name__}"
    tel = sd / "first_in_session" / "telemetry"
    jackal = sorted(tel.glob("jackal*.csv")) if tel.is_dir() else []
    if jackal:
        ups = [float(r["up_y"]) for r in csv.DictReader(jackal[0].open()) if float(r["t"]) >= 0.0 and r.get("up_y")]
        if ups:
            out["min_up_y"] = round(min(ups), 4)
            out["tipped"] = min(ups) < 0.0
    log = sd / "playmode.log"
    if log.is_file():
        out["step_rule_deferrals"] = sum(1 for line in log.open(errors="replace") if "[step-rule]" in line)
    return out


def main() -> None:
    rows: list[dict[str, Any]] = []
    for family, ids in (("apartment_v1", APT), ("street_yard_v1", YARD)):
        for run_id in ids:
            row: dict[str, Any] = {"family": family, "run_id": run_id}
            for side, roots in SIDES.items():
                run_dir = roots[family] / run_id
                row[side] = {str(s): seed_row(run_dir, s) for s in SEEDS} if run_dir.is_dir() else {"error": "not run"}
            rows.append(row)
    (HERE / "comparison.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["| family | row | r4 hard failures (11/22/33) | dec49 hard failures (11/22/33) | dec49 least up_y | step-rule deferrals |",
             "|---|---|---|---|---|---|"]

    def fails(side: dict[str, Any]) -> str:
        if "error" in side:
            return side["error"]
        return " / ".join(",".join(side[str(s)].get("hard_failures", ["?"])) or "clean" for s in SEEDS)

    for row in rows:
        d = row["dec49"]
        ups = "" if "error" in d else " / ".join(str(d[str(s)].get("min_up_y", "?")) for s in SEEDS)
        steps = "" if "error" in d else " / ".join(str(d[str(s)].get("step_rule_deferrals", "?")) for s in SEEDS)
        fam = "apt" if row["family"] == "apartment_v1" else "yard"
        lines.append(f"| {fam} | {row['run_id']} | {fails(row['r4'])} | {fails(d)} | {ups} | {steps} |")
    (HERE / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
