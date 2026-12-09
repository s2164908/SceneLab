"""The fragment leakage audit: every exemplar passes it before it enters a pool (03 §12; 06 §8.3).

A template can carry the constants that seeded defects or gates test (a door at a defect's width, a
light at a threshold intensity; the DEC-9 lesson, gap note §6.2).  The audit applies L-gate v2's
constant scan to what a planner is shown of a fragment (:func:`shown_view`), with the fragment's own
rules for which numbers are scanned, in the way L-gate v2 treats catalogue values:

- **scanned** (a hit refuses the fragment): the parameters the defect library seeds and a template
  could set by choice: opening widths and the light rig's range, intensity and spot angle;
- **listed, not hits by rule** (counted per constant in the audit, for the Prereg-2 review): layout
  geometry (room vertices and heights, wall offsets and edge indices, opening heights and sills,
  positions, yaws, extents, zone boxes, the floor area, motif placement) and catalogue defaults (masses,
  the uniform scale).  Geometry is where a layout's information is; a vertex at 4.0 m is not a leaked
  threshold, and a whole-surface exemption is refused in v2.

It also checks structure (no shell feature, no motion, no sun, no robot: those are a task's hazards and
the GoalSpec's) and the contamination canary (no source name such as ``FloorPlan1`` or ``small_house``
anywhere in the fragment).  The audit's result is hashed into the fragment's ``TemplateRecord``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.contracts.v2.study3 import ExemplarFragment
from scenelab.eval.lgate import Constant, Surface, scan_surface
from scenelab.eval.lgate_v2 import all_constants

AUDIT_VERSION: Final = "fragment_audit_v1"
# Pointer patterns (ids replaced by ``*``) whose numbers are scanned.
SCANNED: Final = frozenset(
    {
        "/shell/openings/*/width_m",
        "/lights/*/range_m",
        "/lights/*/intensity",
        "/lights/*/spot_angle_deg",
    }
)
CATALOGUE_DEFAULTS: Final = frozenset(
    {"/objects/*/physics/mass_kg", "/objects/*/transform/uniform_scale"}
)
# The contamination canary of 06 §11 (source scene names) and the source datasets' own names.
CANARY: Final = ("FloorPlan1", "small_house")
_CANARY_RE: Final = re.compile(
    r"floor\s*_?plan\s*\d|small[\s_-]*house|procthor|ai2-?thor|robomaker", re.I
)
ID_COLLECTIONS: Final = frozenset(
    {"rooms", "openings", "features", "zones", "objects", "lights", "motifs", "tile_grid"}
)


def shown_view(fragment: ExemplarFragment) -> dict[str, Any]:
    """What a planner is shown of a fragment: its typed content, without the exemplar id (the
    system records provenance; 03 §10.2), the family or the kind."""
    view = fragment.model_dump(mode="json")
    for key in ("exemplar_id", "family", "kind"):
        view.pop(key, None)
    if not view.get("motifs"):
        view.pop("motifs", None)
    return view


def _leaves(node: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Any]]:
    if isinstance(node, dict):
        for k, v in sorted(node.items()):
            yield from _leaves(v, (*path, str(k)))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _leaves(v, (*path, str(i)))
    else:
        yield path, node


def pattern_of(path: Sequence[str]) -> str:
    """A leaf's pointer with collection ids and list indices replaced by ``*``."""
    out: list[str] = []
    for i, part in enumerate(path):
        prev = path[i - 1] if i else ""
        out.append("*" if prev in ID_COLLECTIONS or part.isdigit() else part)
    return "/" + "/".join(out)


def scanned_text(view: dict[str, Any]) -> tuple[str, list[tuple[str, float]]]:
    """The scanned numbers as ``field: value`` lines (no ids, so no digit of an id is read), and
    the other numbers as (rule, value)."""
    lines: list[str] = []
    listed: list[tuple[str, float]] = []
    for path, value in _leaves(view):
        if isinstance(value, bool) or not isinstance(value, int | float):
            continue
        pat = pattern_of(path)
        if pat in SCANNED:
            lines.append(f"{path[-1]}: {value!r}")
        else:
            rule = "catalogue_value" if pat in CATALOGUE_DEFAULTS else "exemplar_geometry"
            listed.append((rule, float(value)))
    return "\n".join(lines), listed


def structure_problems(fragment: ExemplarFragment) -> list[str]:
    problems: list[str] = []
    if fragment.shell.features:
        problems.append(
            "shell features (thresholds, curbs, ramps) are the GoalSpec's, not an exemplar's"
        )
    for oid, obj in sorted(fragment.objects.items()):
        if obj.motion.kind != "none":
            problems.append(f"object {oid} moves")
    for lid, light in sorted(fragment.lights.items()):
        if light.attach_to != "world":
            problems.append(f"light {lid} is attached to a body")
    return problems


def canary_hits(text: str) -> list[str]:
    return sorted({m.group(0) for m in _CANARY_RE.finditer(text)})


def family_constants(family: str, root: Path | None = None) -> list[Constant]:
    from scenelab.paths import repo_root

    return [c for c in all_constants(root or repo_root()) if c.family == family and c.scannable]


def audit(fragment: ExemplarFragment, constants: Sequence[Constant]) -> dict[str, Any]:
    """The audit of one fragment: passed, hits, listed counts per constant, structure, canary."""
    view = shown_view(fragment)
    text, listed = scanned_text(view)
    surface = Surface("exemplar", fragment.exemplar_id, ("planner",), text, fragment.family)
    hits = scan_surface(surface, constants)
    counts: Counter[str] = Counter()
    for rule, value in listed:
        for c in constants:
            if abs(abs(value) - abs(c.value)) <= 1e-9 * max(1.0, abs(c.value)):
                counts[f"{rule}:{c.name}"] += 1
    structure = structure_problems(fragment)
    canary = canary_hits(json.dumps(view, sort_keys=True))
    return {
        "version": AUDIT_VERSION,
        "exemplar_id": fragment.exemplar_id,
        "family": fragment.family,
        "constants_sha256": hash_json(sorted((c.name, c.value) for c in constants)),
        "passed": not hits and not structure and not canary,
        "hits": [
            {"constant": h.constant, "matched": h.matched, "context": h.context} for h in hits
        ],
        "structure": structure,
        "canary": canary,
        "listed": dict(sorted(counts.items())),
    }


def sanitise_lights(
    fragment: ExemplarFragment, constants: Sequence[Constant]
) -> tuple[ExemplarFragment, int]:
    """The sanitiser's one repair: a light whose range, intensity or spot angle equals a constant is
    removed (a light rig is an extra; an opening that hits is not repaired: the fragment is refused)."""
    keep = {}
    for lid, light in sorted(fragment.lights.items()):
        text, _ = scanned_text({"lights": {lid: light.model_dump(mode="json")}})
        surface = Surface(
            "exemplar", f"{fragment.exemplar_id}#{lid}", ("planner",), text, fragment.family
        )
        if not scan_surface(surface, constants):
            keep[lid] = light
    removed = len(fragment.lights) - len(keep)
    return (fragment.model_copy(update={"lights": keep}) if removed else fragment), removed


def audit_sha256(result: dict[str, Any]) -> str:
    return hash_json(result)
