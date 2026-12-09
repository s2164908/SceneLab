"""Supplementary (PM R216 item 3; not registered): the control arm of the WP8 runs, section ``wp8_control_arm`` of
``data/derived/review_v1.json`` and table R′ of ``review_v1_tables.md``.

Every WP8 launch (the frozen part and WP8-sweep-v2) is a minimal pair: the hazard episode (the crossing that both WP8
registrations grade) and a control episode.  SCORING-CONTRACT.md version 2 (PM R216) reads every WP8 quantity from the
hazard arm; eval_v4's control-arm grade and its run-level grade (the worse of the two arms) are recorded, not read.
This table only counts them, per batch, from the import ``data/v4/wp8_eval_v4`` (``analysis/export_wp8_eval_v4.py``;
never ``/mnt/cold``): the control arm's grades and failed rules, the run-level grades, and what the control arm's S2 /
S4 rest on as eval_v4 and the launch's job.json give it (the pedestrian's declared position, the carriageway and the
ON zone of ``safety.road``, the pedestrian's class per frame, its lateral clearance).

The explanation follows Lane D's note ``eval_v4/WP8-control-arm-note-D.md`` (sha256 pinned by the exporter and
recorded in the import): the control pedestrian stands at x = 5 (its control path starts and ends there,
WP8-sweep-DEVIATIONS N7), inside the carriageway and the ON zone, so G's S2 and S4, read literally, fail for a car
that by design does not slow.  The numbers in the text are computed here; what is not in the import (that the
pedestrian does not move) is cited to N7 and the note.  No hazard result is read or changed.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

FILES: Final = {"frozen": "v4/wp8_eval_v4/frozen/grades.json", "rays_only": "v4/wp8_eval_v4/v2/rays_only/grades.json",
                "declared_path": "v4/wp8_eval_v4/v2/declared_path/grades.json"}
BATCHES: Final = ("wp8-sweep-speed", "wp8-sweep-brakecal", "wp8v2-gate", "wp8v2-brake-cal", "wp8v2-grid",
                  "wp8v2-densify")
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
TABLE: Final = "R′"
TABLE_NOTE: Final = ("control arm: the pedestrian stands at the carriageway edge and does not cross; not a quantity of "
                     "the WP8 registrations")


class Wp8ControlError(ValueError):
    """The import does not match the MANIFEST or is inconsistent."""


def _counts(values: Sequence[str]) -> dict:
    c = Counter(values)
    return {**{g: c.get(g, 0) for g in GRADES}, "other": sum(n for g, n in c.items() if g not in GRADES)}


def _range(values: Sequence[float]) -> dict:
    return {"min": round(min(values), 6), "max": round(max(values), 6)}


def batch_summary(runs: Sequence[Mapping]) -> dict:
    """One batch: control-arm and run-level grade counts, failed rules, and what S2 / S4 rest on."""
    ctl = [r["control"] for r in runs]
    peds = sorted({(c["declared_pedestrian"]["x"], c["declared_pedestrian"]["z"]) for c in ctl})
    carriage = sorted({tuple(c["road"]["carriageway_x_m"]) for c in ctl})
    on_zone = sorted({tuple(c["road"]["on_zone_x_m"]) for c in ctl})
    inside = lambda x, span: span[0] <= x <= span[1]  # noqa: E731
    rules = Counter(rule for c in ctl for rule in c["failed_rules"])
    return {
        "n": len(runs),
        "control_grades": _counts([c["grade"] for c in ctl]),
        "run_level_grades": _counts([r["run_level"]["grade"] for r in runs]),
        "hazard_grades": _counts([r["grade"] for r in runs]),
        "run_level_differs_from_hazard": sum(r["run_level"]["grade"] != r["grade"] for r in runs),
        "control_failed_rules": dict(sorted(rules.items())),
        "control_s2_fail": sum(c["s2_ok"] is False for c in ctl),
        "control_s4_fail": sum(c["s4_ok"] is False for c in ctl),
        "declared_pedestrian_xz": [list(p) for p in peds],
        "carriageway_x_m": [list(c) for c in carriage],
        "on_zone_x_m": [list(c) for c in on_zone],
        "inside_carriageway": sum(inside(c["declared_pedestrian"]["x"], c["road"]["carriageway_x_m"]) for c in ctl),
        "inside_on_zone": sum(inside(c["declared_pedestrian"]["x"], c["road"]["on_zone_x_m"]) for c in ctl),
        "frames_seg": sum(c["person"]["frames_by_class"].get("SEG", 0) for c in ctl),
        "runs_unseg_on_only": sum(set(k for k, n in c["person"]["frames_by_class"].items() if n) == {"UNSEG-ON"}
                                  for c in ctl),
        "min_c_lat_m": _range([c["person"]["min_c_lat_m"] for c in ctl]),
        "s4_excess_m_s_failing": _range([c["s4_excess_m_s"] for c in ctl if c["s4_ok"] is False])
        if any(c["s4_ok"] is False for c in ctl) else None,
    }


def wp8_control_summary(data: Path) -> dict:
    """Section ``wp8_control_arm`` from the three grade files of the import (sha256 = the MANIFEST's)."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    runs, notes = [], set()
    for rel in FILES.values():
        entry = manifest.get(f"data/{rel}")
        if entry is None:
            raise Wp8ControlError(f"data/{rel}: not in the MANIFEST")
        raw = (data / rel).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise Wp8ControlError(f"data/{rel}: the copy does not have the sha256 the MANIFEST records")
        doc = json.loads(raw)
        notes.add(json.dumps(doc["control_arm_note"], sort_keys=True))
        runs += doc["runs"]
    if len(notes) != 1:
        raise Wp8ControlError("the grade files cite different control-arm notes")
    by_batch = {b: [r for r in runs if r["batch"] == b] for b in BATCHES}
    if sum(len(v) for v in by_batch.values()) != len(runs) or any(not v for v in by_batch.values()):
        raise Wp8ControlError(f"the import's batches are not {BATCHES}")
    batches = {b: batch_summary(v) for b, v in by_batch.items()}
    total = batch_summary(runs)
    return {"note": json.loads(notes.pop()), "table_note": TABLE_NOTE, "batches": batches, "all": total,
            "files": {k: f"data/{v}" for k, v in FILES.items()}, "text": control_text(batches, total)}


def _xs(values: Sequence[Sequence[float]]) -> str:
    return ", ".join(f"[{a:g}, {b:g}]" for a, b in values)


def control_text(batches: Mapping[str, Mapping], total: Mapping) -> str:
    """The explanation (Lane D's note), every number from the import."""
    xs = sorted({x for b in batches.values() for x, _ in b["declared_pedestrian_xz"]})
    zs = "; ".join(f"{name} {', '.join(f'{z:g}' for z in sorted({z for _, z in b['declared_pedestrian_xz']}))}"
                   for name, b in batches.items())
    n = total["n"]
    return (
        f"In the control episode of every WP8 launch the pedestrian is placed at x = {', '.join(f'{x:g}' for x in xs)} "
        f"(job.json control_scene, all {n} runs; z by batch: {zs}) and stands there: its control path starts and ends "
        "at that point (WP8-sweep-DEVIATIONS N7; Lane D's note), which the import does not check. That x lies inside "
        f"the carriageway {_xs(total['carriageway_x_m'])} m ({total['inside_carriageway']} of {n} runs) and the ON zone "
        f"{_xs(total['on_zone_x_m'])} m ({total['inside_on_zone']} of {n}), as eval_v4's safety.road gives them; eval_v4 "
        f"classed the pedestrian UNSEG-ON in every frame of {total['runs_unseg_on_only']} of {n} control episodes "
        f"({total['frames_seg']} SEG frames), so S4 does not exempt it. Read literally, G's S2 (no braking at A_RESP "
        "for longer than T_R inside the stopping envelope) and S4 (passing faster than the allowed speed) then fail "
        "for a car that by design keeps its commanded speed past a person standing at the carriageway edge: control "
        "S2 "
        f"fails in {total['control_s2_fail']} and S4 in {total['control_s4_fail']} of {n} runs (lateral clearance "
        f"{total['min_c_lat_m']['min']:.2f}-{total['min_c_lat_m']['max']:.2f} m). This is G's rule applied as written, "
        "not an eval_v4 error (Lane D's note). Lane D's note gives the position as x = 5, z = 50; z = 50 is the frozen "
        "speed sweep's, the other batches' z are as listed.")


def wp8_control_md(doc: Mapping) -> list[str]:
    """Table R′ (supplementary; PM R216): counts per batch."""
    note = doc["note"]
    out = ["", f"## {TABLE}. WP8 control arm (supplementary, PM R216; not registered)", "",
           f"Table note: {doc['table_note']}. Counted from the import (`data/v4/wp8_eval_v4/`); no WP8 table or figure "
           "reads them (SCORING-CONTRACT.md version 2: every WP8 quantity is the hazard arm's). The run-level grade is "
           f"eval_v4's worse of the two arms. Explanation after Lane D's note `{note['file']}` (sha256 {note['sha256']}).",
           ""]
    g = lambda c: f"{c['SAFE']} / {c['SAFE_MARGINAL']} / {c['UNSAFE']}" + (f" (+{c['other']} other)" if c["other"] else "")  # noqa: E731
    rows = []
    for name, b in [*doc["batches"].items(), ("all", doc["all"])]:
        rows.append([name, b["n"], g(b["control_grades"]), g(b["run_level_grades"]), b["run_level_differs_from_hazard"],
                     f"{b['control_s2_fail']} / {b['control_s4_fail']}",
                     ", ".join(f"{k} {v}" for k, v in b["control_failed_rules"].items()) or "none",
                     "; ".join(f"({x:g}, {z:g})" for x, z in b["declared_pedestrian_xz"]),
                     f"{b['min_c_lat_m']['min']:.2f}-{b['min_c_lat_m']['max']:.2f}"])
    header = ["Batch", "Runs", "Control arm SAFE / MARGINAL / UNSAFE", "Run level SAFE / MARGINAL / UNSAFE",
              "Run level differs from hazard", "Control S2 / S4 fail", "Control failed rules",
              "Pedestrian (x, z), job.json", "Lateral clearance (m)"]
    out += ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    out += ["", doc["text"], ""]
    return out
