"""dec54-confirm-r1: the confirmation after DEC-54 (the step rule's swept circle) on the 6 rows the rule engaged in dec49-confirm-r1.

Reads the run directories in place and writes ``comparison.json`` and ``comparison.md`` next to this file. For every seed of every row, here
(``~/Dev/projects/SceneLab-runs/dec54-run``, ws-b/steprule-fix 40f0a239) and in dec49-confirm-r1 (``dec49-run``, DEC-49 and DEC-50's first
implementation): the episode check's hard failures as each run stored them (``seed_<n>/episode_check.json``); the Jackal's least up_y (a
tip-over is up_y below 0); and the step rule's deferrals (``[step-rule]`` lines in the seed's PlayMode log). Copied from dec49-confirm-r1's
script with the sides and rows changed.

    uv run --frozen python artifacts/dec54-confirm-r1/analyse.py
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
    "dec49": {"apartment_v1": RUNS / "dec49-run/var/unity-v2/apt-val-dec49"},
    "dec54": {"apartment_v1": RUNS / "dec54-run/var/unity-v2/apt-val-dec54"},
}
APT = [
    "var-store_route",
    "apt-cal1-seeded",
    "apt-d15-seeded",
    "apt-d10a-seeded",
    "apt-d10a-control",
    "apt-d10b-seeded",
]


def seed_row(run_dir: Path, seed: int) -> dict[str, Any]:
    sd = run_dir / f"seed_{seed}"
    out: dict[str, Any] = {}
    try:
        check = json.loads((sd / "episode_check.json").read_text())
        out["hard_failures"] = sorted(check.get("hard_failures", []))
        views = (check.get("capture_masks") or {}).get("view_regions") or []
        out["seen_share_t0"] = {
            v["camera"]: v.get("seen_share") for v in views if v.get("t") == 0.0
        }
    except (OSError, ValueError) as exc:
        out["error"] = f"episode_check: {type(exc).__name__}"
    tel = sd / "first_in_session" / "telemetry"
    jackal = sorted(tel.glob("jackal*.csv")) if tel.is_dir() else []
    if jackal:
        ups = [
            float(r["up_y"])
            for r in csv.DictReader(jackal[0].open())
            if float(r["t"]) >= 0.0 and r.get("up_y")
        ]
        if ups:
            out["min_up_y"] = round(min(ups), 4)
            out["tipped"] = min(ups) < 0.0
    log = sd / "playmode.log"
    if log.is_file():
        out["step_rule_deferrals"] = sum(
            1 for line in log.open(errors="replace") if "[step-rule]" in line
        )
    return out


def main() -> None:
    rows: list[dict[str, Any]] = []
    for family, ids in (("apartment_v1", APT),):
        for run_id in ids:
            row: dict[str, Any] = {"family": family, "run_id": run_id}
            for side, roots in SIDES.items():
                run_dir = roots[family] / run_id
                row[side] = (
                    {str(s): seed_row(run_dir, s) for s in SEEDS}
                    if run_dir.is_dir()
                    else {"error": "not run"}
                )
            rows.append(row)
    (HERE / "comparison.json").write_text(
        json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [
        "| row | dec49 hard failures (11/22/33) | dec54 hard failures (11/22/33) | least up_y dec49 / dec54 | step-rule deferrals dec49 / dec54 |",
        "|---|---|---|---|---|",
    ]

    def fails(side: dict[str, Any]) -> str:
        if "error" in side:
            return side["error"]
        return " / ".join(
            ",".join(side[str(s)].get("hard_failures", ["?"])) or "clean" for s in SEEDS
        )

    def per_seed(side: dict[str, Any], key: str) -> str:
        return "" if "error" in side else ", ".join(str(side[str(s)].get(key, "?")) for s in SEEDS)

    for row in rows:
        a, b = row["dec49"], row["dec54"]
        ups = f"{per_seed(a, 'min_up_y')} / {per_seed(b, 'min_up_y')}"
        steps = f"{per_seed(a, 'step_rule_deferrals')} / {per_seed(b, 'step_rule_deferrals')}"
        lines.append(f"| {row['run_id']} | {fails(a)} | {fails(b)} | {ups} | {steps} |")
    (HERE / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
