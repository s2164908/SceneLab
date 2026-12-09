"""OC1, Study 2's cross-group conflicts (04 §7; D4, settled by the manager on 23 Oct as a design judgment for
Prereg-2; ``docs/stage3/study2_design_proposals.md`` §1).  Deterministic; reads the records, their specs, the
catalogue and, for two recoveries, the stored episode traces.

**Which failures count.** A failing (``passed`` false) hard result of M1's gates, each in its registry kind
(``static`` and ``obligation_t0`` static, the rest dynamic):

- ``H.static_penetration`` (a);
- DM2a and DM2b (b);
- ``H.dyn_blocked_at_start`` and ``H.dyn_stuck`` (c);
- DM1a and DM1b (d), only once promoted: a soft result is reported apart as an unpromoted shadow failure.

``H.dyn_prop_displacement`` is not in M1: it is a labelled exploratory line, never in OC1.

**Its parties** (the bodies it names):

- static penetration: ``precheck.deepest_overlap``'s pair, recomputed from the spec and the catalogue;
- DM2a and DM2b: the telemetry's worst pair (``subject_ids``);
- blocked at start: the robot and the nearest object, or the openings its hints name;
- stuck: the robot and its blocker, recovered from the trace;
- DM1a: the failing casters' shadows and the sun;
- DM1b: the ghost's occluder and the sun;
- prop displacement: the prop and its pusher, recovered from the trace.

A stuck robot's blocker is the body nearest its footprint at the last trace sample at or before ``t_first``, within
0.10 m.  A pusher is the moving body (the robot, or an object with motion) nearest the prop over [``t_first`` - 1 s,
``t_first``], within 0.10 m.  A party that cannot be recovered makes the failure **unattributed**: counted and
reported, never cross-group.  DM1b's occluder is recovered from the stored capture (``shadows.ghost_occluder``): the
body outside DM1b's set (``cast_shadows`` off) whose sun-projected footprint covers most of the worst sample's ghost
pixels; a ghost nothing in the spec covers is unattributed.  It matters only once DM1b is promoted.

**Attribution.** Each party maps to the pointer that places it (an object's transform, or its motion when it moves and
the failure is dynamic; a motif member's params; a robot's waypoints; a caster's shadow flags; the light; a shell part).
Its owner is the role ``blame.route`` sends that pointer to under the organisation's ``RoleWriteMap``: zones through
the executed candidate's own spec, Hi-obj's objects through its partition.  **A failure is a cross-group conflict when
its parties' owners are two or more roles.**  SC has one group: its OC1 is not applicable.

**Rates.** Per run: the share of executed candidates (built, in-loop; replays are left out) with at least one static
cross-group conflict (OC1-static), and the same for dynamic (OC1-dynamic).  Each comes with counts.  Also reported:

- OC1-dynamic without the shadow gates (the manager's labelled secondary line for Q2-H1: shadow attribution differs
  structurally between organisations);
- the eligible-failure rate in any grouping;
- the unattributed and unpromoted-shadow counts;
- the exploratory prop-displacement line.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from scenelab.contracts.v2.blame import route
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.geometry import Obb2, obb_overlap_depth, segment_obb_distance
from scenelab.contracts.v2.precheck import OVERLAP_TOL_M, deepest_overlap
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2.record import RunRecordV2

STATIC_GATES: Final = frozenset({"H.static_penetration"})
SHADOW_GATES: Final = frozenset({"H.dyn_shadow_presence", "H.dyn_shadow_ghost"})
PRIMARY_GATES: Final = frozenset(
    {
        "H.static_penetration",
        "H.dyn_robot_penetration",
        "H.dyn_limb_penetration",
        "H.dyn_blocked_at_start",
        "H.dyn_stuck",
        *SHADOW_GATES,
    }
)
EXPLORATORY_GATES: Final = frozenset({"H.dyn_prop_displacement"})
NEAR_M: Final = 0.10
WINDOW_S: Final = 1.0
SUN: Final = "sun"
ORG_WRITE_MAP: Final = {
    "SC": "all",
    "Fn": "Fn",
    "Hi": "Hi",
    "Hi-obj": "Hi-obj",
    "Hy": "Hy",
    "Hy-inv": "Hy-inv",
}
NOT_APPLICABLE: Final = "SC has one group: no conflict can be cross-group"


class Resolver(Protocol):
    """Recovers the parties the gate report does not carry (from the stored traces)."""

    def blocker(self, candidate_id: str, robot_id: str, t: float) -> str | None: ...

    def pusher(self, candidate_id: str, prop_id: str, t: float) -> str | None: ...

    def ghost_occluder(self, candidate_id: str) -> str | None: ...


class NoTraces:
    """No stored traces: every recovered party is unknown."""

    def blocker(self, candidate_id: str, robot_id: str, t: float) -> str | None:
        return None

    def pusher(self, candidate_id: str, prop_id: str, t: float) -> str | None:
        return None

    def ghost_occluder(self, candidate_id: str) -> str | None:
        return None


@dataclass(frozen=True)
class Conflict:
    candidate_id: str
    gate: str
    kind: str  # static | dynamic
    parties: tuple[tuple[str, str], ...]  # (entity, aspect: body | shadow)
    owners: tuple[str, ...]
    unattributed: str | None = None  # why the parties could not be recovered

    @property
    def cross_group(self) -> bool:
        return self.unattributed is None and len(self.owners) >= 2

    @property
    def shadow(self) -> bool:
        return self.gate in SHADOW_GATES

    @property
    def exploratory(self) -> bool:
        return self.gate in EXPLORATORY_GATES


# --- parties and owners ----------------------------------------------------------------------------
def party_pointer(spec: Mapping[str, Any], entity: str, aspect: str, kind: str) -> str | None:
    """The pointer whose owner owns this party; None when no role writes it (template-owned or unknown)."""
    objects = spec.get("objects") or {}
    if entity in objects:
        if aspect == "shadow":
            return f"/objects/{entity}/render/cast_shadows"
        moves = (objects[entity].get("motion") or {}).get("kind", "none") != "none"
        return f"/objects/{entity}/{'motion' if kind == 'dynamic' and moves else 'transform'}"
    if "/" in entity and entity.split("/", 1)[0] in (spec.get("motifs") or {}):
        return f"/motifs/{entity.split('/', 1)[0]}/params"
    if entity in (spec.get("robots") or {}):
        return f"/robots/{entity}/{'render' if aspect == 'shadow' else 'waypoints'}"
    if entity == SUN:
        return "/lighting/sun"
    if entity in ((spec.get("lighting") or {}).get("lights") or {}):
        return f"/lighting/lights/{entity}"
    shell = spec.get("shell") or {}
    for part in ("features", "openings", "rooms"):
        if entity in (shell.get(part) or {}):
            return f"/shell/{part}/{entity}"
    return None


def owners_of(
    org: str,
    spec: Mapping[str, Any],
    parties: Iterable[tuple[str, str]],
    kind: str,
    object_owners: Mapping[str, str] | None = None,
) -> tuple[str, ...]:
    write_map = WRITE_MAPS[ORG_WRITE_MAP[org]]
    roles: set[str] = set()
    for entity, aspect in parties:
        pointer = party_pointer(spec, entity, aspect, kind)
        if pointer is not None:
            roles.update(
                route([pointer], write_map=write_map, spec_doc=spec, object_owners=object_owners)
            )
    return tuple(sorted(roles))


def default_object_owners(spec: Mapping[str, Any]) -> dict[str, str]:
    """Hi-obj's partition when none is given: one owner per object in id order (``Study2Roles``' default; D6 freezes
    five per instance)."""
    return {oid: f"object_owner_{k + 1}" for k, oid in enumerate(sorted(spec.get("objects") or {}))}


def _opening_hints(result: GateResult) -> list[str]:
    return [
        h.split("/")[3]
        for h in result.pointer_hints
        if h.startswith("/shell/openings/") and len(h.split("/")) > 3
    ]


def parties_of(
    result: GateResult,
    spec: SceneSpec,
    catalogue: Catalogue,
    resolver: Resolver,
    candidate_id: str,
) -> tuple[tuple[tuple[str, str], ...], str | None]:
    """The failure's parties, or the reason they cannot be recovered."""
    gate, subjects, t = result.gate, list(result.subject_ids), result.t_first_s or 0.0
    if gate == "H.static_penetration":
        depth, pair = deepest_overlap(spec, catalogue)
        if pair is None or depth <= OVERLAP_TOL_M:
            return (), "the pre-roll's measured depth failed it and the box overlap names no pair"
        return ((pair[0], "body"), (pair[1], "body")), None
    if gate in ("H.dyn_robot_penetration", "H.dyn_limb_penetration"):
        if len(subjects) < 2:
            return (), "the telemetry named no contact pair"
        return tuple((s, "body") for s in subjects[:2]), None
    if gate == "H.dyn_blocked_at_start":
        if len(subjects) >= 2:
            return ((subjects[0], "body"), (subjects[1], "body")), None
        openings = _opening_hints(result)
        if subjects and openings:
            return ((subjects[0], "body"), *((o, "body") for o in openings)), None
        return (), "neither a nearest object nor a narrow opening was recorded"
    if gate == "H.dyn_stuck":
        if not subjects:
            return (), "no robot recorded"
        blocker = resolver.blocker(candidate_id, subjects[0], t)
        if blocker is None:
            return (), "no body within 0.10 m of the stuck robot (or no stored trace)"
        return ((subjects[0], "body"), (blocker, "body")), None
    if gate == "H.dyn_shadow_presence":
        if not subjects:
            return (), "no failing caster recorded"
        return (*((s, "shadow") for s in subjects), (SUN, "body")), None
    if gate == "H.dyn_shadow_ghost":
        occluder = resolver.ghost_occluder(candidate_id)
        if occluder is None:
            return (), "no body outside DM1b's set covers most of the ghost (or no stored capture)"
        return ((occluder, "shadow"), (SUN, "body")), None
    if gate == "H.dyn_prop_displacement":
        if not subjects:
            return (), "no displaced prop recorded"
        pusher = resolver.pusher(candidate_id, subjects[0], t)
        if pusher is None:
            return (
                (),
                "no moving body within 0.10 m of the prop over the last second (or no stored trace)",
            )
        return ((subjects[0], "body"), (pusher, "body")), None
    raise ValueError(f"{gate} is not an OC1 gate")


def conflicts(
    org: str,
    candidate_id: str,
    report: GateReport,
    spec_doc: Mapping[str, Any],
    catalogue: Catalogue,
    *,
    resolver: Resolver | None = None,
    object_owners: Mapping[str, str] | None = None,
) -> tuple[list[Conflict], int]:
    """A candidate's counted failures, primary and exploratory, and its unpromoted shadow failures."""
    resolver = resolver or NoTraces()
    spec = SceneSpec.model_validate(spec_doc)
    if org == "Hi-obj" and object_owners is None:
        object_owners = default_object_owners(spec_doc)
    out: list[Conflict] = []
    unpromoted = 0
    for r in report.results:
        if r.gate not in PRIMARY_GATES | EXPLORATORY_GATES or r.passed is not False:
            continue
        if not r.hard:
            unpromoted += r.gate in SHADOW_GATES
            continue
        kind = "static" if r.kind in ("static", "obligation_t0") else "dynamic"
        parties, why = parties_of(r, spec, catalogue, resolver, candidate_id)
        owners = owners_of(org, spec_doc, parties, kind, object_owners) if why is None else ()
        out.append(Conflict(candidate_id, r.gate, kind, parties, owners, why))
    return out, unpromoted


# --- per run ---------------------------------------------------------------------------------------
def _share(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": k / n if n else None}


def oc1_run(
    record: RunRecordV2,
    org: str,
    catalogue: Catalogue,
    *,
    resolver: Resolver | None = None,
    object_owners: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """OC1 for one run, over its executed (built, in-loop) candidates."""
    executed = [c for c in record.candidates if c.report is not None and c.report.built]
    found: list[Conflict] = []
    unpromoted = 0
    with_any: dict[str, set[str]] = {
        k: set()
        for k in ("static", "dynamic", "dynamic_no_shadow", "eligible_static", "eligible_dynamic", "exploratory")
    }  # fmt: skip
    for c in executed:
        cid = str(c.candidate_id)
        assert c.report is not None
        cs, u = conflicts(
            org,
            cid,
            c.report,
            record.specs[c.spec_sha256],
            catalogue,
            resolver=resolver,
            object_owners=object_owners,
        )
        unpromoted += u
        found += cs
        for x in cs:
            if x.exploratory:
                if x.cross_group:
                    with_any["exploratory"].add(cid)
                continue
            with_any[f"eligible_{x.kind}"].add(cid)
            if x.cross_group:
                with_any[x.kind].add(cid)
                if x.kind == "dynamic" and not x.shadow:
                    with_any["dynamic_no_shadow"].add(cid)
    n = len(executed)
    primary = [x for x in found if not x.exploratory]
    out: dict[str, Any] = {
        "executed": n,
        "eligible_any_grouping": {
            "static": _share(len(with_any["eligible_static"]), n),
            "dynamic": _share(len(with_any["eligible_dynamic"]), n),
        },
        "unattributed": sum(x.unattributed is not None for x in primary),
        "unpromoted_shadow_failures": unpromoted,
        "exploratory_prop_displacement": {
            **_share(len(with_any["exploratory"]), n),
            "label": "exploratory: prop displacement is not in M1, never in OC1",
            "unattributed": sum(x.unattributed is not None for x in found if x.exploratory),
        },
        "conflicts": [
            {
                "candidate_id": x.candidate_id,
                "gate": x.gate,
                "kind": x.kind,
                "parties": [list(p) for p in x.parties],
                "owners": list(x.owners),
                "cross_group": x.cross_group,
                "unattributed": x.unattributed,
            }
            for x in found
        ],
    }
    if org == "SC":
        out["static"] = out["dynamic"] = out["dynamic_no_shadow"] = {
            "not_applicable": NOT_APPLICABLE
        }
        return out
    out["static"] = {**_share(len(with_any["static"]), n), "conflicts": sum(x.cross_group and x.kind == "static" for x in primary)}  # fmt: skip
    out["dynamic"] = {**_share(len(with_any["dynamic"]), n), "conflicts": sum(x.cross_group and x.kind == "dynamic" for x in primary)}  # fmt: skip
    out["dynamic_no_shadow"] = {
        **_share(len(with_any["dynamic_no_shadow"]), n),
        "label": "secondary: OC1-dynamic without the shadow gates (DM1a, DM1b)",
    }
    return out


# --- recovering parties from the stored traces -------------------------------------------------
class TraceResolver:
    """Blockers, pushers and DM1b's occluders from each candidate's stored episode: the trace in
    ``<candidates>/<id>/job/<episode>/trace/`` and the capture in ``.../<episode>/capture/``."""

    def __init__(self, candidates_dir: Path, specs: Mapping[str, SceneSpec], catalogue: Catalogue):
        self.dir = candidates_dir
        self.specs = specs  # candidate id -> its spec
        self.catalogue = catalogue
        self._cache: dict[str, Any] = {}
        self._occluders: dict[str, str | None] = {}

    def _episode(self, cid: str) -> Path:
        from scenelab.runs_v2.unity_exec import EPISODE_DIR

        return self.dir / cid / "job" / EPISODE_DIR

    def _trace(self, cid: str) -> Any:
        from scenelab.verify_v2.traces import load_trace

        if cid not in self._cache:
            trace = self._episode(cid) / "trace"
            self._cache[cid] = (
                load_trace(trace) if (trace / "trace_header.json").is_file() else None
            )
        return self._cache[cid]

    def _robot_box(self, cid: str, robot_id: str, t: float) -> Obb2 | None:
        trace, spec = self._trace(cid), self.specs.get(cid)
        if trace is None or spec is None or robot_id not in spec.robots:
            return None
        nav = trace.robot_at(robot_id, t)
        if nav is None:
            return None
        info = self.catalogue.robot_prefabs[spec.robots[robot_id].prefab_id]
        return Obb2(
            nav.position.x, nav.position.z, info.half_width_m, info.length_m / 2, nav.yaw_deg
        )

    def blocker(self, candidate_id: str, robot_id: str, t: float) -> str | None:
        trace, robot = self._trace(candidate_id), self._robot_box(candidate_id, robot_id, t)
        if trace is None or robot is None:
            return None
        samples = [s for s in trace.objects if s.t <= t + 1e-9]
        if not samples:
            return None
        last = max(s.t for s in samples)
        best = min(
            ((_gap(robot, s.footprint()), s.id) for s in samples if abs(s.t - last) < 1e-9),
            default=None,
        )
        return best[1] if best is not None and best[0] <= NEAR_M else None

    def pusher(self, candidate_id: str, prop_id: str, t: float) -> str | None:
        trace, spec = self._trace(candidate_id), self.specs.get(candidate_id)
        if trace is None or spec is None:
            return None
        movers = {oid for oid, o in spec.objects.items() if o.motion.kind != "none"}
        best: tuple[float, str] | None = None
        for s in trace.objects:
            if s.id != prop_id or not (t - WINDOW_S - 1e-9 <= s.t <= t + 1e-9):
                continue
            prop = s.footprint()
            near = [
                (_gap(prop, o.footprint()), o.id)
                for o in trace.objects
                if o.id in movers and abs(o.t - s.t) < 1e-9
            ]
            for rid in spec.robots:
                box = self._robot_box(candidate_id, rid, s.t)
                if box is not None:
                    near.append((_gap(prop, box), rid))
            for cand in near:
                if best is None or cand < best:
                    best = cand
        return best[1] if best is not None and best[0] <= NEAR_M else None  # fmt: skip

    def ghost_occluder(self, candidate_id: str) -> str | None:
        from scenelab.verify_v2.shadows import ghost_occluder

        if candidate_id not in self._occluders:
            trace, spec = self._trace(candidate_id), self.specs.get(candidate_id)
            capture = self._episode(candidate_id) / "capture"
            self._occluders[candidate_id] = (
                ghost_occluder(capture, spec=spec, catalogue=self.catalogue, trace=trace)
                if trace is not None and spec is not None and (capture / "frames.json").is_file()
                else None
            )
        return self._occluders[candidate_id]


def _gap(a: Obb2, b: Obb2) -> float:
    """The distance between two boxes' footprints (0 when they overlap): the smallest corner-to-edge distance."""
    if obb_overlap_depth(a, b) > 0:
        return 0.0
    ca, cb = a.corners(), b.corners()
    edges_a = list(zip(ca, ca[1:] + ca[:1], strict=True))
    edges_b = list(zip(cb, cb[1:] + cb[:1], strict=True))
    return min(
        min(segment_obb_distance(p, q, b) for p, q in edges_a),
        min(segment_obb_distance(p, q, a) for p, q in edges_b),
        math.inf,
    )


def trace_resolver(
    candidates_dir: Path, record: RunRecordV2, catalogue: Catalogue
) -> TraceResolver:
    specs = {
        str(c.candidate_id): SceneSpec.model_validate(record.specs[c.spec_sha256])
        for c in record.candidates
    }
    return TraceResolver(candidates_dir, specs, catalogue)


def oc1_rates(runs: Sequence[Mapping[str, Any]], key: str) -> dict[str, Any]:
    """Pooled over runs' executed candidates (each run's ``oc1_run`` output)."""
    rows = [r[key] for r in runs if "k" in r.get(key, {})]
    k, n = sum(r["k"] for r in rows), sum(r["n"] for r in rows)
    return _share(k, n)
