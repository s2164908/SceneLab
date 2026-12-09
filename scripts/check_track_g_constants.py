"""E2's forbidden-constants check on the Track G prompt draft (07 S3-B39), rerunnable on every revision.

The draft's own self-check (``scripts/check_track_g_draft.py``) is RA's: counts, balance and wording rules, written
without the defect library or the gate registry. This is the checker's side, which may read both:

* **prompt text:** any measure (a digit, or a unit word), any asset-source, tutorial or template name, internal
  vocabulary or code, any catalogue or record entity id, and any defect library description
  (``verify_v2.defects.LIBRARY`` notes, the held-out classes D11 and D12 among them: 06 check L4);
* **record numbers:** every numeric leaf of a record against the leakage gate's constants of its family
  (``eval.lgate_v2.all_constants``: the defect library and fixtures, the test-profile thresholds and parameters, the
  obligation tolerances, visual gate v2), unit for unit (metres with metres, degrees with degrees), flagged when it is
  equal to one or within 10 % of it.  A hit means the clean task the record compiles to may sit at a gate's edge or
  on a defect's value.  Two derived constants join the list, the NavMesh clearance each robot keeps from a baked
  obstacle (``H.dyn_blocked_at_start``: radius less the voxel), because ``OB-PROX`` measures from the path centre;
* **catalogue:** every object's asset exists in its family's catalogue, and a mover's physics role differs from the
  asset's default only where the record says so.

    uv run --frozen python scripts/check_track_g_constants.py [--records PATH] [--json OUT]

Exit 1 if a prompt text or a catalogue reference fails; record-number hits are findings for review, not failures.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.relation_conventions import CLOSE_PASS_M

REPO = Path(__file__).resolve().parents[1]
RECORDS = REPO / "docs" / "stage3" / "tasks" / "track_g_template_records.json"
NEAR = 0.10  # within 10 % of a constant

# Counting words are fine in a prompt ("two crates", "a pair of bollards"); a measure is not.
MEASURE_WORDS = frozenset(
    [
        "metre",
        "metres",
        "meter",
        "meters",
        "centimetre",
        "centimetres",
        "cm",
        "mm",
        "kilo",
        "kilos",
        "kilogram",
        "kilograms",
        "degree",
        "degrees",
        "percent",
        "inch",
        "inches",
    ]  # "foot" and "feet" are body and ramp words here ("the foot of the ramp")
)
SOURCE_NAMES = (
    "Kenney",
    "Furniture Kit",
    "City Kit",
    "Car Kit",
    "Nature Kit",
    "Starter Kit",
    "Starter Assets",
    "Asset Store",
    "Unity Learn",
    "Unity",
    "URP",
    "Poly Haven",
    "PolyHaven",
    "Quaternius",
    "Synty",
    "POLYGON",
    "Mixamo",
    "Sketchfab",
    "ambientCG",
    "UnityProjectV2",
    "SceneLab",
    "apartment_v1",
    "street_yard_v1",
    "tutorial",
    "template",
    "reference scene",
)
INTERNAL_WORDS = (
    "GoalSpec",
    "SceneSpec",
    "obligation",
    "fixture",
    "defect",
    "seeded",
    "DVC",  # "gate" is a real yard object (the sliding gate), so it is not on this list
    "NavMesh",
    "carve",
    "carving",
    "collider",
    "kinematic",
    "rigidbody",
    "friction",
    "slip",
    "tip over",
    "tipover",
    "threshold",
    "payload",
    "collision",
    "penetration",
    "telemetry",
    "unbaked",
    "parented",
    "wheel limit",
)
CODES = re.compile(r"\b(?:OB-[A-Z]+|DM\d[ab]?|LPI|D\d{1,2}[ab]?|CAL\d|H\.[a-z_]+)\b")
SKIP_KEYS = frozenset({"balance_pair", "min_count"})  # counts and labels, not quantities
# The close-pass limit per robot (checklist item 19, finding F1 of docs/stage3/tasks/track_g_checks_2026-10-23.md):
# DEC-58 (26 Oct) adopted the relation convention table's, the NavMesh clearance + 0.25 m (the humanoid's follows r_h at
# G1b).  The records keep "set by E1"; None would fall back to a record's own number.
CLOSE_PASS_LIMIT_M: dict[str, float] | None = dict(CLOSE_PASS_M)


@dataclass(frozen=True)
class Finding:
    prompt_id: str
    kind: str  # "text" | "record_number" | "catalogue"
    severity: str  # "fail" (must change) or "review" (a finding for E1 and OP)
    where: str
    detail: str


@dataclass(frozen=True)
class Const:
    family: str
    name: str
    value: float
    unit: str
    source: str


def _unit(name: str) -> str:
    """The unit of a constant or a record key, read from its last name part: metres, metres per second, degrees,
    seconds, or a bare number."""
    tail = re.split(r"[/.=:]", name.lower().split("=")[0])[-1]
    if tail.endswith("_m_s"):
        return "m/s"
    if tail.endswith("_m") or tail in ("height_m", "width_m"):
        return "m"
    if tail.endswith("_deg") or tail in ("azimuth_deg", "elevation_deg"):
        return "deg"
    if tail.endswith("_s"):
        return "s"
    return "-"


def constants() -> list[Const]:
    """The leakage gate's per-family constants, each with a unit (a threshold's from its gate, a library value's
    from its pointer, a fixture value's from its pointer, a parameter's from its name), and the NavMesh clearances."""
    from scenelab.eval.lgate_v2 import all_constants
    from scenelab.verify_v2.defects import LIBRARY
    from scenelab.verify_v2.registry import DYNAMIC, STATIC

    gate_units = {g.gate: (g.unit or "-") for g in (*STATIC, *DYNAMIC)}
    pointers = {e.defect_id: e.pointer for e in LIBRARY.values()}
    out: list[Const] = []
    for c in all_constants(REPO):
        name = c.name
        if name.endswith(".threshold"):
            unit = {"m": "m", "s": "s", "deg": "deg"}.get(
                gate_units.get(name[: -len(".threshold")], "-"), "-"
            )
        elif name.startswith("library:"):
            unit = _unit(pointers[name.split(":", 1)[1].split("=")[0]])
        else:
            unit = _unit(name)
        out.append(Const(c.family, name, float(c.value), unit, c.source))
    blocked = next(g for g in DYNAMIC if g.gate == "H.dyn_blocked_at_start").params
    for family in ("apartment_v1", "street_yard_v1"):
        for robot in ("jackal", "humanoid"):
            clearance = round(blocked[f"radius_{robot}_m"] - blocked["voxel_m"], 4)
            out.append(
                Const(
                    family,
                    f"NavMesh clearance of the {robot} (radius - voxel)",
                    clearance,
                    "m",
                    "src/scenelab/verify_v2/registry.py",
                )
            )
    return out


def numeric_leaves(node: Any, path: str = "") -> Iterator[tuple[str, float]]:
    if isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        yield path, float(node)
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from numeric_leaves(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from numeric_leaves(value, f"{path}/{i}")


def record_numbers(record: dict[str, Any], consts: list[Const]) -> list[Finding]:
    found: list[Finding] = []
    for path, value in numeric_leaves(record):
        key = path.rsplit("/", 1)[-1]
        unit = _unit(key)
        if key in SKIP_KEYS or unit == "-":
            continue
        for c in consts:
            if c.family != record["family"] or c.unit != unit or c.value == 0:
                continue
            gap = abs(abs(value) - abs(c.value)) / abs(c.value)
            if gap <= NEAR + 1e-9:
                how = "equals" if gap < 1e-9 else f"is within {gap:.0%} of"
                found.append(
                    Finding(
                        record["id"],
                        "record_number",
                        "review",
                        path,
                        f"{value:g} {unit} {how} {c.name} = {c.value:g} ({c.source})",
                    )
                )
    return found


def text_findings(record: dict[str, Any], ids: set[str], asset_ids: set[str]) -> list[Finding]:
    from scenelab.verify_v2.defects import LIBRARY, is_held_out

    text, pid = record["prompt"], record["id"]
    lowered = text.lower()
    out: list[Finding] = []

    def add(where: str, detail: str) -> None:
        out.append(Finding(pid, "text", "fail", where, detail))

    for m in re.finditer(r"\d", text):
        add("digit", text[max(0, m.start() - 25) : m.start() + 25])
    for word in re.findall(r"[A-Za-z]+", text):
        if word.lower() in MEASURE_WORDS:
            add("measure word", word)
    for name in SOURCE_NAMES:
        if re.search(rf"\b{re.escape(name.lower())}\b", lowered):
            add("source or template name", name)
    for word in INTERNAL_WORDS:
        if re.search(rf"\b{re.escape(word.lower())}\b", lowered):
            add("internal word", word)
    for m in CODES.finditer(text):
        add("internal code", m.group(0))
    for token in re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", text):
        if token in ids or token in asset_ids:
            add("id", token)
    for did, entry in LIBRARY.items():
        if entry.note.lower() in lowered:
            add(
                "defect description",
                f"{did} ({'held-out' if is_held_out(did) else 'dev'}): {entry.note}",
            )
    return out


def catalogue_findings(record: dict[str, Any], catalogue: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    assets = catalogue["assets"]
    by_id = {o["id"]: o for o in record.get("objects", [])}
    for obj in record.get("objects", []):
        if obj["asset"] not in assets:
            out.append(
                Finding(
                    record["id"],
                    "catalogue",
                    "fail",
                    f"objects/{obj['id']}",
                    f"no asset {obj['asset']!r} in {record['family']}",
                )
            )
    for mover in record.get("movers", []):
        asset_id = by_id.get(mover["id"], {}).get("asset", "")
        default = (assets.get(asset_id, {}).get("default_physics") or {}).get("role")
        if default is not None and default != mover.get("physics_role"):
            severity = "review" if mover.get("overrides_catalogue_default") else "fail"
            out.append(
                Finding(
                    record["id"],
                    "catalogue",
                    severity,
                    f"movers/{mover['id']}",
                    f"{mover.get('physics_role')} over the catalogue default {default} ({asset_id})",
                )
            )
    return out


LEVEL_WORDS = re.compile(
    r"\b(?:sunken|raised|lower yard|landing|up the ramp (?:onto|into|to)|down (?:a|the) (?:short )?ramp (?:into|to))\b"
)


def _close_pass_limit(record: dict[str, Any]) -> float | None:
    """The convention's limit for the record's robot once set, else the record's own number; None while the record
    leaves it to E1 ("set by E1", RA's revision dbe0821)."""
    if CLOSE_PASS_LIMIT_M is not None:
        return CLOSE_PASS_LIMIT_M[record["robot"]]
    value = record["route_proximity"].get("max_distance_m")
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def feasibility(records: list[dict[str, Any]], consts: list[Const]) -> dict[str, Any]:
    """Mechanical lists for E1's feasibility review (the doc gives the reasoning): the OB-PROX window each robot has
    between its NavMesh clearance and the close-pass limit, ramps whose wording implies a second floor level, prompts
    whose only crossing mover is a door, cars made movers, payloads with a curb or ramp, outdoor spot lights, and dev
    prompts that stage a curb crossing or a planter on the route (the held-out classes' situations)."""
    clear = {
        robot: next(
            c.value for c in consts if c.name.startswith(f"NavMesh clearance of the {robot}")
        )
        for robot in ("jackal", "humanoid")
    }
    limits = {r["id"]: _close_pass_limit(r) for r in records if r.get("route_proximity")}
    out: dict[str, Any] = {
        "ob_prox_window_m": {
            r["id"]: round(limit - clear[r["robot"]], 3)
            for r in records
            if (limit := limits.get(r["id"])) is not None
        },
        "close_pass_limit_unset": sorted(rid for rid, limit in limits.items() if limit is None),
        "ramp_implies_levels": [
            r["id"]
            for r in records
            if r.get("curb_or_ramp")
            and LEVEL_WORDS.search(r["prompt"])
            and any(f.get("kind") == "ramp" for f in r.get("features", []))
        ],
        "door_only_movers": [
            r["id"]
            for r in records
            if r.get("movers") and all(m["motion"] == "hinge" for m in r["movers"])
        ],
        "car_movers": sorted(
            {
                r["id"]
                for r in records
                for m in r.get("movers", [])
                if m.get("overrides_catalogue_default")
            }
        ),
        "payload_with_curb_or_ramp": [
            r["id"]
            for r in records
            if r["motion_task"].get("payload_required") and r.get("curb_or_ramp")
        ],
        "outdoor_spot_lights": [
            r["id"]
            for r in records
            if r["family"] == "street_yard_v1"
            and any(light["type"] == "spot" for light in r.get("lights", []))
        ],
        "dev_curb_crossings": [
            r["id"]
            for r in records
            if r["id"].startswith("DEV")
            and any(f.get("kind") == "curb" for f in r.get("features", []))
        ],
        "dev_planter_on_route": [
            r["id"]
            for r in records
            if r["id"].startswith("DEV")
            and any("planter" in s for s in r.get("route_proximity", {}).get("subjects", []))
        ],
    }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--records", type=Path, default=RECORDS)
    parser.add_argument("--json", type=Path, default=None, help="write every finding here")
    args = parser.parse_args(argv)
    records = json.loads(args.records.read_text(encoding="utf-8"))["records"]
    catalogues = {
        f: json.loads((REPO / "catalogue" / f / "catalogue.json").read_text(encoding="utf-8"))
        for f in ("apartment_v1", "street_yard_v1")
    }
    consts = constants()
    findings: list[Finding] = []
    for record in records:
        ids = {o["id"] for o in record.get("objects", [])}
        ids |= {light["id"] for light in record.get("lights", [])}
        ids |= {f["id"] for f in record.get("features", []) if isinstance(f, dict) and "id" in f}
        findings += text_findings(record, ids, set(catalogues[record["family"]]["assets"]))
        findings += record_numbers(record, consts)
        findings += catalogue_findings(record, catalogues[record["family"]])
    fails = [f for f in findings if f.severity == "fail"]
    lists = feasibility(records, consts)
    by_constant = Counter(
        f.detail.split(" of " if " of " in f.detail else " equals ", 1)[-1].split(" (")[0]
        for f in findings
        if f.kind == "record_number"
    )
    summary = {
        "records": len(records),
        "constants": len(consts),
        "fail": len(fails),
        "review": len(findings) - len(fails),
        "record_number_hits_by_constant": dict(by_constant.most_common()),
        "ob_prox_window_m": sorted(set(lists["ob_prox_window_m"].values())),
        **{k: v for k, v in lists.items() if k != "ob_prox_window_m"},
    }
    if args.json is not None:
        args.json.write_text(
            json.dumps({"summary": summary, "findings": [asdict(f) for f in findings]}, indent=1)
            + "\n",
            encoding="utf-8",
        )
    print(json.dumps(summary, indent=1))
    for f in fails:
        print(f"FAIL {f.prompt_id} {f.kind} {f.where}: {f.detail}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
