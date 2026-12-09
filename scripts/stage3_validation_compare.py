"""Compare two validation tables row by row (the perturbed re-validation against the nominal one, 22 Oct).

For every defect row of the newer table: the episode inputs, the recall (seeds detected), the control's clean seeds and the
detecting gates' values per seed, beside the older table's; the per-task control band of the newer one; and every clean run
(reference, variant, control) whose hard gates differ between the two. Writes a Markdown table and a JSON file.

    uv run --frozen python scripts/stage3_validation_compare.py --old artifacts/apartment-validation-r2/validation_apartment.json \\
        --new artifacts/apartment-validation-r3/validation_apartment.json --out artifacts/apartment-validation-r3/comparison
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _values(fixture: dict[str, Any] | None, gates: list[str]) -> dict[str, list[float | None]]:
    if not fixture:
        return {}
    return {g: [p["values"].get(g) for _, p in sorted(fixture["per_seed"].items())] for g in gates}


def compare(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    rows = []
    old_rows = {r["task_id"]: r for r in old["validation"]}
    for row in new["validation"]:
        before = old_rows.get(row["task_id"], {})
        gates = row.get("detecting_gates") or []
        seeded_run = f"{row['task_id']}-seeded"
        control_run = (row.get("control") or {}).get("run")
        rows.append(
            {
                "task_id": row["task_id"],
                "defect_id": row["defect_id"],
                "reserve": row.get("reserve"),
                "status": row["status"],
                "evaluation": row.get("evaluation"),
                "evaluation_before": before.get("evaluation"),
                "detected": (row.get("seeded") or {}).get("detected_on_seeds"),
                "detected_before": (before.get("seeded") or {}).get("detected_on_seeds"),
                "control_run": control_run,
                "control_clean": (row.get("control") or {}).get("clean_on_seeds"),
                "control_clean_before": (before.get("control") or {}).get("clean_on_seeds"),
                "seeded_values": _values(new["fixtures"].get(seeded_run), gates),
                "seeded_values_before": _values(old["fixtures"].get(seeded_run), gates),
                "control_values": _values(new["fixtures"].get(control_run), gates),
                "control_values_before": _values(old["fixtures"].get(control_run), gates),
                "control_bands": row.get("control_bands"),
                "episode_inputs": (row.get("control") or {}).get("episode_inputs"),
            }
        )
    clean_changes = []
    new_clean = []
    for run_id, f in sorted(new["fixtures"].items()):
        if f["role"] not in ("reference", "variant_reference", "control"):
            continue
        before = old["fixtures"].get(run_id)
        now = {s: p.get("hard_failures") for s, p in f["per_seed"].items()}
        if before is None:  # a fixture the older table did not have
            new_clean.append({"run": run_id, "hard_failures": now})
            continue
        was = {s: p.get("hard_failures") for s, p in before.get("per_seed", {}).items()}
        if now != was:
            clean_changes.append({"run": run_id, "hard_failures": now, "hard_failures_before": was})
    return {
        "rows": rows,
        "clean_runs_whose_hard_gates_changed": clean_changes,
        "clean_runs_new_in_this_table": new_clean,
    }


def _fmt(values: dict[str, list[float | None]]) -> str:
    return (
        "; ".join(
            f"`{g}` " + ", ".join("-" if v is None else f"{v:g}" for v in vs)
            for g, vs in values.items()
        )
        or "-"
    )


def markdown(result: dict[str, Any]) -> str:
    lines = [
        "| defect | task | result now (perturbed) | before (nominal) | control clean now / before | detecting gates now (seeds 11, 22, 33) | before | control band now (raw min, max) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in result["rows"]:
        bands = r.get("control_bands") or {}
        band = (
            bands.get("not_computed")
            or "; ".join(
                f"`{g}` [{b['min']:g}, {b['max']:g}]" for g, b in bands.items() if "min" in b
            )
            or "-"
        )
        clean = (
            f"`{r['control_run']}` {r['control_clean']} / {r['control_clean_before']}"
            if r["control_run"]
            else "-"
        )
        lines.append(
            f"| {r['reserve'] or r['defect_id']} | `{r['task_id']}` | {r['evaluation'] or r['status']} | {r['evaluation_before'] or '-'} | {clean} | "
            f"{_fmt(r['seeded_values'])} | {_fmt(r['seeded_values_before'])} | {band} |"
        )
    changes = result["clean_runs_whose_hard_gates_changed"]
    lines += ["", f"Clean runs whose hard failures changed: {len(changes)}."]
    for c in changes:
        lines.append(
            f"- `{c['run']}`: now {c['hard_failures']}, before {c['hard_failures_before']}"
        )
    fresh = result.get("clean_runs_new_in_this_table", [])
    if fresh:
        lines += ["", f"Clean runs new in this table (not in the older one): {len(fresh)}."]
        for c in fresh:
            failing = {s: g for s, g in c["hard_failures"].items() if g}
            lines.append(
                f"- `{c['run']}`: "
                + (f"hard failures {failing}" if failing else "no hard failure on any seed")
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old", type=Path, required=True)
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, required=True, help="a path stem: <out>.json and <out>.md"
    )
    args = parser.parse_args(argv)
    result = compare(_load(args.old), _load(args.new))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(
        json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    args.out.with_suffix(".md").write_text(markdown(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "rows": len(result["rows"]),
                "clean_changes": len(result["clean_runs_whose_hard_gates_changed"]),
                "clean_new": len(result["clean_runs_new_in_this_table"]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
