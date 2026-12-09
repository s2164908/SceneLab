"""jackal-traction-r2: the diagnostics' tables (``diagnostics/tables.md``) from the committed JSON, against their patch-friction runs.

Reads ``diagnostics/jackal_traction.json`` (this run, improved patch friction loaded), ``../jackal-traction-r1/jackal_traction.json``,
``diagnostics/jackal_rotation.json`` against ``../jackal-rotation-r1/jackal_rotation.json`` and ``diagnostics/jackal_doorway_turn.json``
against the three launches in ``../apartment-validation-r1/jackal_doorway_turn/``. A hold is "holds" under 1 cm in 4 s, "creeps" when it
moved more but ends slower than 5 mm/s, else "slides"; a row whose window left the measured state (the robot off its wheels, the chassis
touching, or off the plane) is marked with an asterisk.

    uv run --frozen python artifacts/jackal-traction-r2/diagnostics_tables.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ART = HERE.parent


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def hold_word(row: dict[str, Any]) -> str:
    if abs(row["displacement_m"]) < 0.01 and abs(row["end_speed_m_s"]) < 0.005:
        return "holds"
    if abs(row["end_speed_m_s"]) < 0.005:
        return "creeps"
    return "slides"


def climb_word(row: dict[str, Any]) -> str:
    v = row["window_mean_speed_m_s"]
    return f"{v:+.2f}"


def grid(rows: list[dict[str, Any]], word: Any, title: str) -> list[str]:
    mus = sorted({round(r["wheel_friction"], 2) for r in rows})
    slopes = sorted({int(r["slope_deg"]) for r in rows})
    out = [f"### {title}", "", "| μ \\ slope | " + " | ".join(f"{s}°" for s in slopes) + " |", "|---|" + "---|" * len(slopes)]
    for mu in mus:
        cells = []
        for s in slopes:
            r = next(x for x in rows if round(x["wheel_friction"], 2) == mu and int(x["slope_deg"]) == s)
            star = "" if r.get("window_valid", True) else "*"
            cells.append(f"{word(r)}{star} ({r['traction_needed_per_normal']:.3f})")
        out.append(f"| {mu} | " + " | ".join(cells) + " |")
    return out + [""]


def main() -> int:
    r2 = load(HERE / "diagnostics" / "jackal_traction.json")
    r1 = load(ART / "jackal-traction-r1" / "jackal_traction.json")
    lines = [
        "# jackal-traction-r2: diagnostic tables",
        "",
        f"Improved patch friction as loaded: **{r2['project_setting']['improved_patch_friction_as_loaded']}** (read by part D before it ran).",
        "",
        "## The curve under the project's setting (part D)",
        "",
        "Each cell: the verdict, then in brackets the contact force per unit normal force the motion needed, (a + g sin θ) / (g cos θ), which",
        "equals the friction applied while the robot slides at a steady speed. tan θ: 2° 0.035, 4° 0.070, 6° 0.105, 8° 0.141, 10° 0.176,",
        "12° 0.213, 14° 0.249, 16° 0.287, 18° 0.325, 20° 0.364.",
        "",
    ]
    lines += grid(r2["curve_hold"], hold_word, "Wheels held still (1 s settle, then 4 s)")
    lines += grid(r2["curve_climb"], climb_word, "Wheels driven at 0.7 m/s (the window's mean speed up the slope, m/s; 0.69 is the commanded speed)")
    lines += ["### The follower on the D10b-style ramp (part D)", "",
              "| slope | μ | verdict | arrival s | max progress m | climb m/s | longest below 0.05 m/s |", "|---|---|---|---|---|---|---|"]
    for f in r2["curve_follower"]:
        lines.append(f"| {f['slope_deg']:.0f}° | {f['wheel_friction']:.2f} | {f['verdict']} | {f['arrival_t_s']} | {f['max_progress_m']} | "
                     f"{f['climb_planar_speed_m_s']} | {f['stuck_longest_s']} s |")
    lines += ["", "## Forced modes (parts B and C) against r1", "",
              "The forced patch-friction rows (`patch_friction`) are r1's `template` rows re-run on fresh materials with the project now loading improved",
              "patch friction; equal numbers mean the runtime switch, not the asset, decides the mode.", "",
              "| part | case | r1 (patch) | r2 forced patch | r1 improved | r2 forced improved |", "|---|---|---|---|---|---|"]

    def key_b(f: dict[str, Any]) -> tuple[Any, ...]:
        return (round(f["slope_deg"]), round(f["wheel_friction"], 2))

    def key_c(f: dict[str, Any]) -> tuple[Any, ...]:
        return (f["test"], round(f["slope_deg"]), round(f["wheel_friction"], 2), f["wheel_shape"], f["solver_iterations"])

    for part, key, fmt in (("B follower", key_b, lambda f: f"{f['verdict']}, max {f['max_progress_m']}"),
                           ("C incline", key_c, lambda f: f"{f['verdict']}, {f['displacement_m']} m")):
        src = "follower" if part.startswith("B") else "incline"
        old = {(f["mode"], key(f)): f for f in r1[src]}
        new = {(f["mode"], key(f)): f for f in r2[src]}
        for (mode, k), f in sorted(new.items(), key=lambda kv: str(kv[0])):
            if mode != "patch_friction":
                continue
            a, c = old.get(("template", k)), old.get(("improved_patch", k))
            d = new.get(("improved_patch", k))
            lines.append(f"| {part} | {k} | {fmt(a) if a else '-'} | {fmt(f)} | {fmt(c) if c else '-'} | {fmt(d) if d else '-'} |")

    rot_old = load(ART / "jackal-rotation-r1" / "jackal_rotation.json")
    rot_new = load(HERE / "diagnostics" / "jackal_rotation.json")

    def rkey(r: dict[str, Any]) -> tuple[Any, ...]:
        return (r["ground_mu"], r["wheel_mu"], r["commanded_yaw_rate_rad_s"], r["drive_damping"], r["drive_force_limit_nm"], r["joint_friction"], r["from_motion"])

    old_rows = {rkey(r): r for r in rot_old["rows"]}
    lines += ["", "## In-place rotation (JackalRotationTests) against jackal-rotation-r1 (patch friction)", "",
              "Efficiency: the chassis's yaw rate over the last 2 s divided by the commanded rate; the template's drive (damping 50, 20 Nm, joint friction 0.05).", "",
              "| ground μ | wheel μ | commanded rad/s | from motion | r1 efficiency | r2 efficiency |", "|---|---|---|---|---|---|"]
    for r in rot_new["rows"]:
        if r["drive_damping"] == 50.0 and r["joint_friction"] > 0 and rkey(r) in old_rows:
            o = old_rows[rkey(r)]
            lines.append(f"| {r['ground_mu']:.1f} | {r['wheel_mu']:.1f} | {r['commanded_yaw_rate_rad_s']} | {r['from_motion']} | {o['efficiency_last_2s']} | {r['efficiency_last_2s']} |")
    settled = sum(1 for r in rot_new["law_rows"] if r["settled"])
    lines += ["", f"The rotation law (`JackalDriver.RotationCommand`) settles in {settled} of {len(rot_new['law_rows'])} cases (45, 90, 180 and -90 degrees on grounds 0.6 and 2.0, wheels 0.3, 1.0 and 1.5); "
              f"largest final error {max(r['final_error_deg_after_2s'] for r in rot_new['law_rows'])} degrees.", ""]

    base = ART / "apartment-validation-r1" / "jackal_doorway_turn"
    old_cells: dict[tuple[Any, ...], list[dict[str, Any]]] = {}

    def dkey(c: dict[str, Any]) -> tuple[Any, ...]:
        return (c.get("scenario", "single_corner"), c["floor"], round(c["threshold_height_m"], 3), round(c["corner_distance_past_the_far_edge_m"], 2))

    for n in (1, 2, 3):
        for name, field in (("grid_box_and_room_meshes", "cells"), ("corner_chain", "cells_corner_chain")):
            for c in load(base / name / f"launch_{n}.json")[field]:
                old_cells.setdefault(dkey(c), []).append(c)
    new_doc = load(HERE / "diagnostics" / "jackal_doorway_turn.json")
    lines += ["## Turning in place past a threshold (JackalDoorwayTurnTests) against r1's three patch-friction launches", "",
              "| scenario | floor | threshold | corner past the far edge | flipped (r1, of 3 → r2) | max yaw rate °/s (r1 → r2) | steps with a rear wheel airborne (r1 → r2) | min up_y (r1 → r2) |",
              "|---|---|---|---|---|---|---|---|"]
    for c in new_doc["cells"] + new_doc["cells_corner_chain"]:
        k = dkey(c)
        o = old_cells.get(k, [])
        if not o:
            continue
        lines.append(f"| {k[0]} | {k[1]} | {k[2] * 100:.1f} cm | {k[3]} m | {sum(x['flipped'] for x in o)} → {int(c['flipped'])} | "
                     f"{o[0]['max_yaw_rate_deg_per_s']} → {c['max_yaw_rate_deg_per_s']} | {o[0]['steps_with_a_rear_wheel_airborne']} → {c['steps_with_a_rear_wheel_airborne']} | "
                     f"{o[0]['min_up_y']} → {c['min_up_y']} |")
    (HERE / "diagnostics" / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
