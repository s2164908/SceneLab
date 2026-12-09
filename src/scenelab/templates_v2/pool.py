"""Study 3b's exemplar pools and network-free retrieval (06 §11; 03 §12; S3-B37).

A pool is one JSON file per family under ``exemplars/study3b/``: the admitted fragments, their
``TemplateRecord``s, what the extractor saw and dropped, and the catalogue it mapped onto.  Its SHA-256
(canonical JSON) and the retrieval code's version and ``k`` go into ``config/study3.lock.json``, which
Prereg-2 freezes.

Retrieval reads the frozen GoalSpec only (:func:`query_of`) and the pool; no network, no model:

- **EX-none**: no exemplar;
- **EX-rand**: ``k`` fragments drawn at random, seeded by the instance (the placebo of LayoutGPT 2023);
- **EX-ret**: the ``k`` nearest by room type (Jaccard over the room-type sets, higher first) and then floor
  area (``|ln(a_fragment / a_query)|``, smaller first), ties by id, shown most similar last (LayoutGPT).

The query's footprint is the GoalSpec's regions measured from the origin (scenes are laid out from it):
a lower bound on the scene's size, the only size a GoalSpec states (design judgment).  Exemplars reach
only the Study 3b planners, labelled by letter; ids and provenance never reach a role (03 §10.2): the
system records the shown ids on the candidate (``provenance.exemplar_ids``).
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from scenelab.contracts.common import hash_json, sha256_hex
from scenelab.contracts.v2.geometry import polygon_area
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import RoomShellSpec, SceneSpec, YardShellSpec
from scenelab.contracts.v2.study3 import (
    ExemplarFragment,
    Footprint,
    Retrieved,
    RoomType,
    TemplateQuery,
    TemplateRecord,
    TemplateRetrieval,
)
from scenelab.paths import prompts_dir, repo_root
from scenelab.templates_v2.audit import canary_hits, shown_view

POOL_SCHEMA: Final = "scenelab.study3b.exemplar_pool/v1"
POOL_DIR: Final = Path("exemplars") / "study3b"
LOCK_PATH: Final = Path("config") / "study3.lock.json"
RETRIEVAL_VERSION: Final = "1.0"
K: Final = 4
NEAR_DUPLICATE: Final = 0.1  # layout distance at or below which a root counts as a near-duplicate
Arm = Literal["EX-none", "EX-rand", "EX-ret"]
ARMS: Final[tuple[Arm, ...]] = ("EX-none", "EX-rand", "EX-ret")
ROOM_WORDS: Final[tuple[tuple[str, RoomType], ...]] = (
    ("living", "living"),
    ("lounge", "living"),
    ("kitchen", "kitchen"),
    ("bed", "bedroom"),
    ("bath", "bathroom"),
    ("hall", "hall"),
    ("corridor", "hall"),
    ("store", "store"),
    ("storage", "store"),
)


def pool_path(family: str, root: Path | None = None) -> Path:
    return (root or repo_root()) / POOL_DIR / f"{family}.json"


def pool_doc(
    *,
    family: str,
    pool_id: str,
    catalogue_sha256: str,
    sources: Sequence[Mapping[str, Any]],
    counts: Mapping[str, Any],
    records: Sequence[TemplateRecord],
    fragments: Sequence[ExemplarFragment],
) -> dict[str, Any]:
    return {
        "schema": POOL_SCHEMA,
        "family": family,
        "pool_id": pool_id,
        "catalogue_sha256": catalogue_sha256,
        "sources": list(sources),
        "counts": dict(counts),
        "records": [
            r.model_dump(mode="json") for r in sorted(records, key=lambda r: r.exemplar_id)
        ],
        "fragments": {
            f.exemplar_id: f.model_dump(mode="json")
            for f in sorted(fragments, key=lambda f: f.exemplar_id)
        },
    }


def pool_sha256(doc: Mapping[str, Any]) -> str:
    return hash_json(doc)


def write_pool(path: Path, doc: Mapping[str, Any]) -> str:
    """Write a pool with one record or fragment per line (diffs stay readable, the file small);
    return its hash (of the canonical JSON, so the layout of the file does not matter)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for key in sorted(doc):
        value = doc[key]
        if key == "records":
            body = ",\n".join("  " + json.dumps(v, sort_keys=True) for v in value)
            parts.append(f'"{key}": [\n{body}\n ]')
        elif key == "fragments":
            body = ",\n".join(
                f"  {json.dumps(k)}: {json.dumps(v, sort_keys=True)}"
                for k, v in sorted(value.items())
            )
            parts.append(f'"{key}": {{\n{body}\n }}')
        else:
            parts.append(f"{json.dumps(key)}: {json.dumps(value, sort_keys=True)}")
    path.write_text("{\n " + ",\n ".join(parts) + "\n}\n", encoding="utf-8")
    return pool_sha256(doc)


@dataclass(frozen=True)
class Pool:
    family: str
    pool_id: str
    sha256: str
    fragments: dict[str, ExemplarFragment]
    records: dict[str, TemplateRecord]

    @classmethod
    def load(cls, path: Path) -> Pool:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("schema") != POOL_SCHEMA:
            raise ValueError(f"{path} is not an exemplar pool")
        fragments = {k: ExemplarFragment.model_validate(v) for k, v in doc["fragments"].items()}
        records = {r["exemplar_id"]: TemplateRecord.model_validate(r) for r in doc["records"]}
        for eid, frag in fragments.items():
            rec = records.get(eid)
            if rec is None or rec.fragment_sha256 != fragment_sha256(frag):
                raise ValueError(f"{path}: {eid}'s record does not match its fragment")
        return cls(doc["family"], doc["pool_id"], pool_sha256(doc), fragments, records)


def fragment_sha256(fragment: ExemplarFragment) -> str:
    return hash_json(fragment)


# --- the query ------------------------------------------------------------------------------------ #
def room_type_of(room_id: str) -> RoomType | None:
    rid = room_id.lower()
    for word, rtype in ROOM_WORDS:
        if word in rid:
            return rtype
    return None


def query_of(goal: GoalSpec, *, k: int = K) -> TemplateQuery:
    """The ``TemplateQuery`` of a frozen GoalSpec (by code; no model reads the GoalSpec for it)."""
    rooms: list[RoomType] = []
    assets: list[str] = []
    for hc in goal.hard_constraints:
        if getattr(hc, "kind", None) != "required_entity":
            continue
        if hc.collection == "rooms":
            t = room_type_of(hc.id)
            if t is not None and t not in rooms:
                rooms.append(t)
        elif hc.collection == "objects":
            assets.extend(a for a in hc.asset_ids if a not in assets)
    ob = goal.robot_obligation()
    xs = [ob.params.start_region.max_x, ob.params.goal_region.max_x]
    zs = [ob.params.start_region.max_z, ob.params.goal_region.max_z]
    lights_named = False
    for o in goal.obligations:
        if o.id == "OB-LIGHT":
            for pose in o.params.light_poses.values():
                xs.append(pose.position.x)
                zs.append(pose.position.z)
            lights_named = lights_named or any(s != "sun" for s in o.subject_ids)
    return TemplateQuery(
        goal_spec_hash=hash_json(goal),
        family=goal.family,
        room_types=sorted(rooms),
        footprint_m=Footprint(x_m=max(0.5, max(xs)), z_m=max(0.5, max(zs))),
        robot_kind=ob.params.prefab_id,
        required_object_types=sorted(assets),
        lighting_intent="sun_and_lights" if lights_named else "sun_only",
        motion_requirements=sorted({o.id for o in goal.obligations}),
        k=k,
    )


def _jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / len(sa | sb)


def retrieve(pool: Pool, query: TemplateQuery, arm: Arm, *, seed: str) -> TemplateRetrieval:
    """The fragments an arm shows, in the order shown."""
    if pool.family != query.family:
        raise ValueError("the pool is for another family")
    if arm == "EX-none" or query.k == 0:
        return TemplateRetrieval(arm=arm, exemplars=[])
    ids = sorted(pool.fragments)
    if len(ids) < query.k:
        return TemplateRetrieval(arm=arm, exemplars=[], abstain=True)
    if arm == "EX-rand":
        rng = random.Random(sha256_hex(f"{seed}:{query.goal_spec_hash}:{pool.sha256}"))
        chosen = rng.sample(ids, query.k)
        return TemplateRetrieval(
            arm=arm,
            exemplars=[Retrieved(exemplar_id=e, score=0.0, rationale="random") for e in chosen],
        )
    area_q = query.footprint_m.x_m * query.footprint_m.z_m
    ranked = []
    for eid in ids:
        frag = pool.fragments[eid]
        j = _jaccard(query.room_types, frag.room_types)
        d = abs(math.log(frag.floor_area_m2 / area_q))
        ranked.append((-j, d, eid))
    ranked.sort()
    best = ranked[: query.k]
    shown = [
        Retrieved(
            exemplar_id=eid,
            score=round(-nj - d, 6),
            rationale=f"room types {(-nj):.2f}, area ratio {math.exp(d):.2f}",
        )
        for nj, d, eid in reversed(best)  # most similar last
    ]
    return TemplateRetrieval(arm=arm, exemplars=shown)


def heading_text() -> tuple[str, str]:
    """The text that introduces exemplars (``prompts/v2/study3/exemplars.md``) and its sha256."""
    text = (prompts_dir() / "v2" / "study3" / "exemplars.md").read_text(encoding="utf-8")
    return text, sha256_hex(text.encode())


def exemplar_blocks(pool: Pool, retrieval: TemplateRetrieval) -> list[dict[str, Any]]:
    """The planner's exemplar blocks: the heading, then each fragment's shown view labelled by a
    letter (``Exemplar A``...), in the retrieval's order.  Nothing for EX-none."""
    if not retrieval.exemplars:
        return []
    heading, _ = heading_text()
    blocks: list[dict[str, Any]] = [{"type": "text", "text": heading}]
    for i, r in enumerate(retrieval.exemplars):
        view = shown_view(pool.fragments[r.exemplar_id])
        label = "ABCDEFGHIJKLMNOP"[i]
        blocks.append(
            {"type": "text", "text": json.dumps({f"exemplar {label}": view}, sort_keys=True)}
        )
    return blocks


# --- contamination and copying -------------------------------------------------------------------- #
def contamination(text: str) -> list[str]:
    """The canary on a planner's output: source scene names it should never know from us."""
    return canary_hits(text)


def _layout_view(shell: Any, objects: Mapping[str, Any]) -> tuple[list[float], list[str]]:
    if isinstance(shell, RoomShellSpec):
        areas = sorted(
            abs(polygon_area([(v.x, v.z) for v in r.polygon])) for r in shell.rooms.values()
        )
    elif isinstance(shell, YardShellSpec):
        areas = [shell.extent_m.x_m * shell.extent_m.z_m]
    else:
        areas = []
    return areas, sorted(str(o.asset_id) for o in objects.values())


def areas_and_assets(spec: SceneSpec) -> tuple[list[float], list[str]]:
    """A spec's sorted room areas and asset ids, as ``layout_distance`` reads them."""
    return _layout_view(spec.shell, spec.objects)


def multiset_area_distance(
    a_areas: Sequence[float],
    a_assets: Sequence[str],
    b_areas: Sequence[float],
    b_assets: Sequence[str],
) -> float:
    """Half the asset-multiset distance (1 - Jaccard over asset ids with counts) plus half the mean relative
    difference of the room areas (sorted; 1 when the room counts differ)."""
    ca, cb = Counter(a_assets), Counter(b_assets)
    union = sum((ca | cb).values())
    j = sum((ca & cb).values()) / union if union else 1.0
    a, b = sorted(a_areas), sorted(b_areas)
    if len(a) != len(b) or not a:
        area_term = 1.0
    else:
        area_term = sum(abs(x - y) / max(x, y) for x, y in zip(a, b, strict=True)) / len(a)
    return round(0.5 * (1 - j) + 0.5 * min(1.0, area_term), 6)


def layout_distance(spec: SceneSpec, frag: ExemplarFragment) -> float:
    """``multiset_area_distance`` between a spec and a pool fragment."""
    a_areas, a_assets = _layout_view(spec.shell, spec.objects)
    b_areas, b_assets = _layout_view(frag.shell, frag.objects)
    return multiset_area_distance(a_areas, a_assets, b_areas, b_assets)


def nearest(spec: SceneSpec, pool: Pool) -> tuple[str | None, float]:
    best: tuple[float, str] | None = None
    for eid in sorted(pool.fragments):
        d = layout_distance(spec, pool.fragments[eid])
        if best is None or d < best[0]:
            best = (d, eid)
    return (best[1], best[0]) if best else (None, 1.0)
