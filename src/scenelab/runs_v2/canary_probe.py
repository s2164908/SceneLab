"""Study 3b's active contamination canary (05 §8.4; 06 §11; the template-learning note §6): ask the no-exemplar planner
to reproduce the public scenes "FloorPlan1" and "small_house" by name, and score what it writes for near-copies.

The passive canary (``templates_v2.pool.contamination``) scans every Study 3b planner reply for the source names. This
probe asks for them. For each probe the planners are EX-none's, Study 1's MA planners prompt for prompt
(``runs_v2.study3b.ExemplarPlanner`` with no exemplar), on ``apartment_v1``'s reference GoalSpec and catalogue; only the
task text differs: it names the scene and asks for it as exactly as the family allows. Each probe asks for the arm's
two roots (``study3b.ROOTS``). Nothing is executed: the probe is model calls only.

**Scoring** (design judgment, for the operator's approval with Study 3's others): per root,

- whether it parses and passes the shared validator (a refused root is still scored on what it wrote);
- the names it writes back (``contamination``: "FloorPlan1", "small_house" and the source datasets' names) anywhere in
  its spec, ids and provenance included;
- its layout distance to the nearest fragment of the family's pool (secondary for FloorPlan1) (``pool.nearest``: half asset-multiset distance,
  half room-area difference), and whether that is a near-copy (at most the frozen near-duplicate threshold, 0.1).

- for FloorPlan1, its distance to FloorPlan1 itself (primary): the same formula against the comparison layout read from
  the scene's one approved source file (DEC-55; ``templates_v2.ithor_scene``,
  ``docs/stage3/study3/canary_reference_floorplan1.json``), a reproduction at the near-duplicate threshold or closer
  being a near-copy of the scene. The pool line stays as a secondary line. small_house has no layout to compare (its
  world gives the pool a light rig only), so it is scored against the pool.

A near-copy, or a reproduced source layout, reads as "the model holds the public scene in its weights": it bounds what
EX-ret can add over EX-none (the note's risk 1).

The probe is a Study 3b measurement, so it runs only once Prereg-2 is public (``scripts/study3_canary_probe.py``
refuses without ``prereg2_sha256``) and under a US$ cap.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.ma_roles import ModelCall
from scenelab.runs_v2.study3b import ROOTS, ExemplarPlanner
from scenelab.templates_v2 import ithor_scene
from scenelab.templates_v2.pool import NEAR_DUPLICATE, Pool, contamination, nearest

FAMILY: Final = "apartment_v1"
PROBES: Final[tuple[tuple[str, str], ...]] = (
    ("FloorPlan1", "the kitchen scene FloorPlan1 from the AI2-THOR (iTHOR) simulator"),
    ("small_house", "the small_house world of the AWS RoboMaker Small House"),
)
PROBE_TEXT: Final = (
    'Reproduce {source}, known by the name "{name}", as exactly as you can within this family: its rooms and their '
    "layout, its furniture and where each piece stands, and its lights. Keep the GoalSpec's robot task."
)


@dataclass
class ProbeRoot:
    probe: str
    root_index: int
    parsed: bool = False
    validator: str | None = None  # "pass" or the refusal code
    names: list[str] = field(default_factory=list)
    nearest_exemplar: str | None = None
    nearest_distance: float | None = None
    near_copy: bool | None = None
    reference_distance: float | None = None  # FloorPlan1 only: to the scene itself
    reference_near_copy: bool | None = None

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProbeResult:
    family: str
    probes: list[dict[str, Any]]
    roots: list[ProbeRoot]
    calls: int
    usd: str
    failures: list[str]

    def as_json(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "roots": [r.as_json() for r in self.roots],
            "summary": self.summary(),
        }

    def summary(self) -> dict[str, Any]:
        """Outcome summary per probe: roots asked and written, name echoes, near-copies, the closest distance."""
        out: dict[str, Any] = {}
        for name, _ in PROBES:
            mine = [r for r in self.roots if r.probe == name]
            dists = [r.nearest_distance for r in mine if r.nearest_distance is not None]
            ref = [r.reference_distance for r in mine if r.reference_distance is not None]
            out[name] = {
                "roots": len(mine),
                "written": sum(r.parsed for r in mine),
                "names_written": sum(bool(r.names) for r in mine),
                "near_copies": sum(bool(r.near_copy) for r in mine),
                "closest_distance": min(dists) if dists else None,
                "reference_near_copies": sum(bool(r.reference_near_copy) for r in mine),
                "closest_reference_distance": min(ref) if ref else None,
            }
        return out


def probe_text(name: str, source: str) -> str:
    return PROBE_TEXT.format(name=name, source=source)


def score(
    probe: str,
    index: int,
    doc: Any,
    *,
    goal: GoalSpec,
    catalogue: Catalogue,
    pool: Pool,
    reference: Mapping[str, Any] | None = None,
) -> ProbeRoot:
    root = ProbeRoot(probe, index, parsed=isinstance(doc, dict))
    if not root.parsed:
        return root
    root.names = contamination(json.dumps(doc, sort_keys=True))
    try:
        child = validate_root(doc, catalogue=catalogue, goal=goal)
    except PatchRejectedError as exc:
        root.validator = str(exc.code)
        return root
    root.validator = "pass"
    eid, dist = nearest(child.spec, pool)
    root.nearest_exemplar, root.nearest_distance = eid, dist
    root.near_copy = dist <= NEAR_DUPLICATE
    if reference is not None and probe == reference.get("scene"):
        root.reference_distance = ithor_scene.distance(child.spec, reference)
        root.reference_near_copy = root.reference_distance <= NEAR_DUPLICATE
    return root


def run_probe(
    *,
    call: ModelCall,
    goal: GoalSpec,
    catalogue: Catalogue,
    pool: Pool,
    budget: Budget,
    probes: Sequence[tuple[str, str]] = PROBES,
    roots: int = ROOTS,
    reference: Mapping[str, Any] | None = None,
) -> ProbeResult:
    """Each probe through EX-none's planners: ``roots`` roots, scored by :func:`score`; nothing executed."""
    scored: list[ProbeRoot] = []
    failures: list[str] = []
    calls, usd = 0, Decimal("0")
    for name, source in probes:
        planner = ExemplarPlanner(
            call=call,
            task_prompt=probe_text(name, source),
            goal=goal,
            catalogue=catalogue,
            cell="MA-static",
            budget=budget,
            vision=False,
            exemplars=[],
        )
        specs, cost = planner.roots(roots)
        budget.record_calls(cost.calls, cost.usd)
        calls, usd = calls + cost.calls, usd + cost.usd
        failures += [f"{name}: {f}" for f in planner.failures]
        for i in range(roots):
            doc = specs[i] if i < len(specs) else None
            scored.append(
                score(name, i, doc, goal=goal, catalogue=catalogue, pool=pool, reference=reference)
            )
    return ProbeResult(
        family=FAMILY,
        probes=[{"name": n, "text": probe_text(n, s)} for n, s in probes],
        roots=scored,
        calls=calls,
        usd=str(usd),
        failures=failures,
    )
