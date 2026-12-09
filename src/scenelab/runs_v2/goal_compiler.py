"""The v2 goal compiler (03 §6.1 and §6.2; 05 §8.2 and §8.4; S3-B39): one task prompt into one GoalSpec v2, once per task.

03 §6.1's role: "Prompt → `GoalSpec v2`; once per task; reviewed by OP (Track G) or defect-blind rater RB (Track R);
frozen and shared".  Every compiled GoalSpec is a DRAFT until that review.  The model (Claude Haiku 5.5, DEC-43, the
v2 lock's ``goal_compiler`` role) is injected as a ``ModelCall`` (``runs_v2.ma_roles``), so every test runs offline
and a live compile goes through the provider like the cells' calls (spend guard, call log, model I/O).

**Inputs** (the manager's design judgments of 23 Oct; Prereg-1 checklist §4): the task prompt, as data; the family's
conventions (its test profiles, its cameras and shadow camera, its robots' ids); the family's catalogue as the
planners see it; and, for a Track R task, the clean scene's **entity index**.  A Track R GoalSpec must name the
seeded root's own ids (its protected ids, its obligations' subjects) and give its start and goal regions in metres,
which prose cannot give; so the compiler sees the scene's ids, its objects' asset ids, its robots' prefabs and its
rooms' (or yard's) floor polygons, and nothing else of the scene.  The index is built by an **allow-list**
(``entity_index`` copies only those fields): no opening width, feature height, transform, physics, navigation role,
motion, light value or parameter can reach the compiler, so no defect's control value can leak into a GoalSpec from
the scene; E2's diff of each GoalSpec against the defect list is the backstop (05 §8.4).

**Output handling:** the reply is parsed strictly (one JSON object; duplicate keys and non-finite numbers refused),
``goal_id``, ``prompt_sha256`` and ``family`` are the system's, and the result must validate as a GoalSpec v2 and,
with an entity index, name only ids the index holds.  An invalid reply gets at most one retry, which sends the
validation error back; a second invalid reply fails loudly (``GoalCompileError``).  Every compile is recorded: the
raw replies, the role prompt's hash, the model, tokens and cost per attempt.
"""

from __future__ import annotations

import json
import math
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final

from pydantic import ValidationError

from scenelab.contracts.common import loads_strict, sha256_hex
from scenelab.contracts.v2 import relation_conventions as rc
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import EPISODE_S
from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.goal import (
    CAMERAS_OF_FAMILY,
    FAMILY_OF_PROFILE,
    PREFAB_OF_PROFILE,
    SHADOW_CAMERA_OF_FAMILY,
    GoalSpec,
    ObLight,
    ObProx,
    ObRobot,
)
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.runs_v2.ma_roles import ModelCall, RoleCall, _text, load_prompt
from scenelab.runs_v2.scheduler import Cost
from scenelab.verify_v2.obligations import ob_light, ob_robot, required_entities_present
from scenelab.verify_v2.registry import DYNAMIC

ROLE: Final = "goal_compiler"
EFFORT: Final = "high"
MAX_OUTPUT_TOKENS: Final = 16384  # config/models.v2.lock.json's goal_compiler role
SYSTEM_FIELDS: Final = ("goal_id", "prompt_sha256")
# The reply's one extra field: each relation's source words in the prompt, read by the relation table, then dropped.
WORDINGS_FIELD: Final = "relation_wordings"
BOUND_PARAM: Final[dict[str, str]] = {
    "near": "max_distance_m",
    "facing": "max_angle_deg",
    "clear_path": "min_clearance_m",
}
ROBOT_IDS: Final[dict[str, str]] = {"jackal_ab_v1": "jackal_0", "humanoid_kin_v1": "hum_0"}
# OB-PROX's distance for an object the route must pass close to, per robot, when the prompt gives none: the relation
# convention table's ``CLOSE_PASS_M`` (contracts/v2/relation_conventions.py; the NavMesh clearance plus 0.25 m), adopted
# by DEC-58 (26 Oct).  The humanoid's still follows r_h, fixed at G1b, so every compile lists each humanoid OB-PROX
# distance at this value as a placeholder (``placeholders``); one edit here sets it everywhere.
ROBOT_OF_PREFAB: Final[dict[str, str]] = {"jackal_ab_v1": "jackal", "humanoid_kin_v1": "humanoid"}
OB_PROX_OBJECT_DISTANCE_M: Final[dict[str, float]] = {
    prefab: rc.CLOSE_PASS_M[robot] for prefab, robot in ROBOT_OF_PREFAB.items()
}  # the relation convention table's close-pass distance, the single source
OB_PROX_PLACEHOLDER_FOR: Final = (
    "the humanoid's r_h at G1b: its close-pass distance follows it (DEC-58)"
)
# The robots whose close-pass distance is still a placeholder (DEC-58 decided the Jackal's).
OB_PROX_PENDING: Final = frozenset({"humanoid_kin_v1"})
# An outdoor Jackal trip laid out in at most about 20 m, so arrival within 30 s holds at 1.0 m/s with stop-and-rotate
# turns (lane C's check F4).
MAX_TRIP_M: Final[dict[str, float]] = {"yard/jackal": 20.0}

# Track R's binding (the manager's decision of 23 Oct, option (B)): after the compile, OB-LIGHT's poses and OB-ROBOT's
# regions are copied from the clean scene in code, not written by the model.  The start region is a box of this
# half-size round the clean spawn; the goal region is DM3's arrival radius round the clean goal (the registry's
# ``H.dyn_arrival`` goal_radius_m), for both robots and both families.
START_REGION_HALF_M: Final = 0.5
GOAL_REGION_HALF_M: Final = float(
    next(g for g in DYNAMIC if g.gate == "H.dyn_arrival").params["goal_radius_m"]
)
BOUND_FROM: Final = "clean_reference"

# The entity index's allow-list: what of a clean scene the compiler may see.  ``entity_index`` copies exactly these and
# nothing else; ``tests/runs_v2/test_goal_compiler.py`` checks that every other field is dropped.
ENTITY_INDEX_FIELDS: Final[dict[str, str]] = {
    "family": "the scene's family",
    "rooms": "each room's id and its floor polygon (x, z in metres)",
    "ground": "a yard's floor: the rectangle of its ground slab (x, z in metres)",
    "openings": "each opening's id",
    "features": "each feature's id (threshold, curb, ramp)",
    "objects": "each object's id and asset id",
    "robots": "each robot's id and prefab id",
    "lights": "each light's id, and the sun's",
    "zones": "each zone's id",
    "motifs": "each motif's id",
}


class GoalCompileError(RuntimeError):
    """The compiler's reply was invalid twice: no GoalSpec."""


def entity_index(scene: SceneSpec | Mapping[str, Any]) -> dict[str, Any]:
    """The clean scene as the compiler may see it: ids, asset ids, prefabs and floor polygons, by the allow-list above."""
    doc = scene.model_dump(mode="json") if isinstance(scene, SceneSpec) else dict(scene)
    shell = doc["shell"]
    out: dict[str, Any] = {"family": doc["family"]}
    rooms = shell.get("rooms") or {}
    if rooms:
        out["rooms"] = {
            rid: {
                "floor_polygon": [{"x": float(p["x"]), "z": float(p["z"])} for p in room["polygon"]]
            }
            for rid, room in sorted(rooms.items())
        }
    extent = shell.get("extent_m")
    if extent:
        x, z = float(extent["x_m"]), float(extent["z_m"])
        out["ground"] = {
            "floor_polygon": [
                {"x": 0.0, "z": 0.0},
                {"x": x, "z": 0.0},
                {"x": x, "z": z},
                {"x": 0.0, "z": z},
            ]
        }
    out["openings"] = sorted(shell.get("openings") or {})
    out["features"] = sorted(shell.get("features") or {})
    out["objects"] = {
        oid: {"asset_id": str(o["asset_id"])} for oid, o in sorted(doc["objects"].items())
    }
    out["robots"] = {
        rid: {"prefab_id": str(r["prefab_id"])} for rid, r in sorted(doc["robots"].items())
    }
    out["lights"] = ["sun", *sorted((doc.get("lighting") or {}).get("lights") or {})]
    out["zones"] = sorted(doc.get("zones") or {})
    out["motifs"] = sorted(doc.get("motifs") or {})
    return out


def conventions(family: str) -> dict[str, Any]:
    """The family's fixed conventions: its test profiles by robot, its cameras and shadow camera, its robots' ids."""
    profiles = {
        str(prefab): profile
        for profile, fam in FAMILY_OF_PROFILE.items()
        if fam == family and (prefab := PREFAB_OF_PROFILE[profile]) is not None
    }
    return {
        "family": family,
        "test_profile_of_robot_prefab": profiles,
        "cameras": list(CAMERAS_OF_FAMILY[family]),
        "shadow_camera": SHADOW_CAMERA_OF_FAMILY.get(family),
        "robot_id_of_prefab": dict(ROBOT_IDS),
        "episode_s": EPISODE_S,
        "sun_id": "sun",
        "ob_prox_object_distance_m_of_robot_prefab": dict(OB_PROX_OBJECT_DISTANCE_M),
        "relation_conventions": relation_table(family),
        "max_trip_m_of_test_profile": {
            k: v for k, v in MAX_TRIP_M.items() if FAMILY_OF_PROFILE[k] == family
        },
    }


def catalogue_view(catalogue: Catalogue) -> dict[str, Any]:
    """The catalogue as the planners see it (``MARoles.roots``)."""
    return {
        "assets": {
            k: {"size_m": a.size_m.model_dump(), "material_variants": a.material_variants}
            for k, a in catalogue.assets.items()
        },
        "physics_materials": sorted(catalogue.physics_materials),
        "tiles": catalogue.tiles,
        "catalogue_sha256": catalogue.sha256(),
    }


def relation_table(family: str) -> dict[str, Any]:
    """The relation convention table as the compiler sees it for a family: each wording's class, each class's kind
    and bound, and the wordings that never become relations."""
    classes: dict[str, Any] = {}
    for cls, conv in rc.CONVENTIONS.items():
        if conv.bound is None:
            bound: Any = None
        elif conv.kind == "clear_path":
            bound = dict(conv.bound)  # per robot
        else:
            bound = conv.bound.get(family)
            if bound is None:
                continue  # a vehicle class outside the yard
        classes[cls] = {"kind": conv.kind, "bound": bound, "unit": conv.unit, "rule": conv.rule}
    return {
        "status": rc.STATUS,
        "wordings": dict(rc.WORDINGS),
        "with_reads_as": "on (support) when one subject is a tabletop prop smaller than the other, else adjacent",
        "vehicle_classes_need_two_vehicles": True,
        "classes": classes,
        "not_relations": dict(rc.NOT_RELATIONS),
    }


def reply_schema() -> dict[str, Any]:
    """GoalSpec v2's schema without the fields the system fills, with the relations' source wordings."""
    schema = GoalSpec.model_json_schema()
    for name in SYSTEM_FIELDS:
        schema.get("properties", {}).pop(name, None)
    schema["required"] = [r for r in schema.get("required", []) if r not in SYSTEM_FIELDS]
    schema.setdefault("properties", {})[WORDINGS_FIELD] = {
        "type": "array",
        "items": {"type": "string"},
        "description": "for each relation, in order, the prompt's own words it comes from (the system sets its bound)",
    }
    return schema


def system_text() -> tuple[str, str]:
    """The compiler's system text (the shared preamble, its role prompt and the reply's schema) and the role prompt's
    sha256 (the hash the Prereg-1 package freezes with ``prompts/v2/*.md``)."""
    text, digest = load_prompt(ROLE)
    return text + "\nJSON schema of the reply:\n" + json.dumps(
        reply_schema(), sort_keys=True
    ), digest


def named_ids(goal: GoalSpec) -> set[str]:
    """Every entity id the GoalSpec names."""
    ids: set[str] = set(goal.protected_ids) | set(goal.protected_feature_ranges)
    for hc in goal.hard_constraints:
        ids.add(hc.id)
    for rel in goal.relations:
        ids |= {rel.a, rel.b} | ({rel.c} if rel.c else set())
    for req in goal.dynamic_requirements:
        dumped = req.model_dump()
        ids |= {dumped[k] for k in ("robot_id",) if dumped.get(k)}
        ids |= set(dumped.get("light_ids") or []) | set(dumped.get("subject_ids") or [])
    for ob in goal.obligations:
        ids |= set(ob.subject_ids)
        params = ob.params.model_dump()
        if params.get("robot_id"):
            ids.add(params["robot_id"])
        ids |= set((params.get("light_poses") or {}).keys())
    return ids


def index_ids(index: Mapping[str, Any]) -> set[str]:
    ids: set[str] = set()
    for key in ("rooms", "objects", "robots"):
        ids |= set(index.get(key) or {})
    for key in ("openings", "features", "lights", "zones", "motifs"):
        ids |= set(index.get(key) or [])
    return ids


def strict_object(raw: str) -> dict[str, Any]:
    """The reply's one JSON object, parsed strictly: a code fence or surrounding prose is tolerated, as Stage 2's
    gateway does, but any duplicate key or non-finite number is refused (``loads_strict``)."""
    body = raw.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
        body = body.rsplit("```", 1)[0].strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("the reply contains no JSON object")
    doc = loads_strict(body[start : end + 1])
    if not isinstance(doc, dict):
        raise ValueError("the reply's JSON is not an object")
    return doc


def _assets_of(doc: Mapping[str, Any], index: Mapping[str, Any] | None) -> dict[str, list[str]]:
    out = {
        h["id"]: list(h.get("asset_ids") or [])
        for h in doc.get("hard_constraints") or []
        if isinstance(h, dict) and h.get("collection") == "objects" and "id" in h
    }
    for oid, obj in ((index or {}).get("objects") or {}).items():
        out.setdefault(oid, [])
        if not out[oid]:
            out[oid] = [obj["asset_id"]]
    return out


def bind_relations(
    doc: dict[str, Any],
    prompt: str,
    family: str,
    catalogue: Catalogue,
    index: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Each relation's bound from the relation convention table, by the prompt words the reply gives for it
    (``relation_wordings``): the wording must be in the prompt and in the table (not under ``not_relations``), its
    class must give the relation's kind, and a bound the reply gave must be the table's.  Sets the bounds in ``doc``
    and returns one entry per relation for the compile record."""
    rels = doc.get("relations") or []
    words = doc.pop(WORDINGS_FIELD, None)
    if not rels:
        return []
    if (
        not isinstance(words, list)
        or len(words) != len(rels)
        or not all(isinstance(w, str) for w in words)
    ):
        raise ValueError(
            f"give {WORDINGS_FIELD}: one string per relation, in order ({len(rels)} relations), each the prompt's own "
            "words for it"
        )
    robot_ob = next(
        (
            o
            for o in doc.get("obligations") or []
            if isinstance(o, dict) and o.get("id") == "OB-ROBOT"
        ),
        {},
    )
    robot = ROBOT_OF_PREFAB.get(str((robot_ob.get("params") or {}).get("prefab_id")))
    robots = (
        set(robot_ob.get("subject_ids") or [])
        | {
            h["id"]
            for h in doc.get("hard_constraints") or []
            if isinstance(h, dict) and h.get("collection") == "robots"
        }
        | set((index or {}).get("robots") or {})
    )
    assets = _assets_of(doc, index)

    def nav_ignored(aid: str) -> bool:
        a = catalogue.assets.get(aid)
        return a is not None and a.default_nav.role == "ignored"

    def area(aid: str) -> float:
        a = catalogue.assets.get(aid)
        return a.size_m.x * a.size_m.z if a is not None else math.inf

    lower = " ".join(prompt.lower().split())
    out: list[dict[str, Any]] = []
    for i, (rel, wording) in enumerate(zip(rels, words, strict=True)):
        if not isinstance(rel, dict):
            raise ValueError(f"relation {i} is not an object")
        w = " ".join(wording.lower().split())
        if not w or w not in lower:
            raise ValueError(f"{WORDINGS_FIELD}[{i}] {wording!r} is not the prompt's own words")
        a, b = rel.get("a"), rel.get("b")
        sa, sb = assets.get(str(a), []), assets.get(str(b), [])
        both_vehicles = bool(sa) and bool(sb) and set(sa + sb) <= rc.VEHICLES
        tabletop = bool(sa and sb) and (
            (
                all(map(nav_ignored, sa))
                and not all(map(nav_ignored, sb))
                and area(sa[0]) < area(sb[0])
            )
            or (
                all(map(nav_ignored, sb))
                and not all(map(nav_ignored, sa))
                and area(sb[0]) < area(sa[0])
            )
        )
        cls = rc.classify(w, both_vehicles=both_vehicles, tabletop_prop=tabletop)
        if cls is None:
            raise ValueError(
                f"relation {i} ({rel.get('kind')} {a} {b}, from {wording!r}): not a relation wording in the "
                "conventions' relation table, or one under not_relations: leave that relation out"
            )
        kind, bound = rc.bound_for(cls, family, robot_subject=bool({a, b} & robots), robot=robot)
        if rel.get("kind") != kind:
            raise ValueError(
                f"relation {i} from {wording!r} is a {kind!r} relation in the table, not {rel.get('kind')!r}"
            )
        given = {k: v for k, v in (rel.get("params") or {}).items() if v is not None}
        want = {BOUND_PARAM[kind]: bound} if bound is not None else {}
        if given and (
            set(given) != set(want) or any(abs(float(given[k]) - want[k]) > 1e-9 for k in want)
        ):
            raise ValueError(
                f"relation {i} ({kind} {a} {b}, from {wording!r}): its bound is the table's ({want or 'none'}), not "
                f"{given}; leave the bound out and the system sets it"
            )
        rel["params"] = want
        out.append({"relation": i, "wording": wording, "class": cls, "kind": kind, "bound": bound})
    return out


def _validate(
    raw: str,
    *,
    prompt_sha256: str,
    goal_id: uuid.UUID,
    family: str,
    index: Mapping[str, Any] | None,
    prompt: str = "",
    catalogue: Catalogue | None = None,
    relations_out: list[dict[str, Any]] | None = None,
) -> GoalSpec:
    doc = strict_object(raw)
    for name in SYSTEM_FIELDS:
        doc.pop(name, None)
    if doc.get("family", family) != family:
        raise ValueError(f"family {doc.get('family')!r}: this task is {family!r}")
    if catalogue is not None:
        bound = bind_relations(doc, prompt, family, catalogue, index)
        if relations_out is not None:
            relations_out[:] = bound
    else:
        doc.pop(WORDINGS_FIELD, None)
    _check_light_poses(doc)
    goal = GoalSpec.model_validate(
        {**doc, "goal_id": str(goal_id), "prompt_sha256": prompt_sha256, "family": family}
    )
    lights = {"sun", *((index or {}).get("lights") or [])}
    protected_lights = sorted(set(goal.protected_ids) & lights)
    if protected_lights:
        raise ValueError(
            f"lights are kept by OB-LIGHT, never protected: remove {protected_lights} from protected_ids"
        )
    _check_prox_distances(goal, index)
    _check_lights_and_passes(goal)
    if index is not None:
        unknown = sorted(named_ids(goal) - index_ids(index))
        if unknown:
            raise ValueError(f"ids not in the entity index: {unknown}")
    return goal


# What a light's pose is, for the retry (G-AJ-02, 23 Oct: with no scene the model left the poses out after being told
# only to add the lights to OB-LIGHT).  A shape, never a value: the model writes the pose the prompt's words describe.
POSE_SHAPE: Final = (
    'each is {"position": {"x", "y", "z"} in metres, inside the room or place the prompt puts the light, y its '
    'height; "yaw_deg", "pitch_deg", "roll_deg": Unity Euler angles, pitch_deg 90 aims it straight down}; with no '
    "entity index, write the pose the prompt's words describe"
)


def _check_light_poses(doc: Mapping[str, Any]) -> None:
    """Each light OB-LIGHT fixes needs its pose in ``params.light_poses``: say which ones lack it, and what a pose is
    (the schema's own error names neither)."""
    for ob in doc.get("obligations") or []:
        if not isinstance(ob, Mapping) or ob.get("id") != "OB-LIGHT":
            continue
        subjects = [s for s in ob.get("subject_ids") or [] if s != "sun"]
        poses = (ob.get("params") or {}).get("light_poses") or {}
        missing = [s for s in subjects if s not in poses]
        if missing:
            raise ValueError(
                f"OB-LIGHT fixes {missing} without a pose: give params.light_poses a pose for each light subject; "
                f"{POSE_SHAPE}"
            )


def _check_lights_and_passes(goal: GoalSpec) -> None:
    """Every light the prompt places (a required light) is fixed by OB-LIGHT; an OB-PROX requires each subject it
    names (``min_count`` is their number: "past X and Y" means both)."""
    required = sorted(h.id for h in goal.hard_constraints if h.collection == "lights")
    lit = {s for ob in goal.obligations if isinstance(ob, ObLight) for s in ob.subject_ids}
    unfixed = [lid for lid in required if lid not in lit]
    if unfixed:
        raise ValueError(
            f"every light the prompt places is an OB-LIGHT subject with its pose: add {unfixed} to OB-LIGHT's "
            f"subject_ids and a pose for each to its params.light_poses; {POSE_SHAPE}"
        )
    for ob in goal.obligations:
        if isinstance(ob, ObProx) and ob.params.min_count != len(ob.subject_ids):
            raise ValueError(
                f"OB-PROX over {ob.subject_ids}: min_count {ob.params.min_count} must be the number of its subjects "
                f"({len(ob.subject_ids)}): each object the prompt names as passed is required"
            )


def _check_prox_distances(goal: GoalSpec, index: Mapping[str, Any] | None) -> None:
    """OB-PROX's distance is never the model's: 0 for a feature the route crosses, the conventions' value
    (``OB_PROX_OBJECT_DISTANCE_M``, DEC-58's; the humanoid's follows r_h at G1b) for an object it passes."""
    prefab = goal.robot_obligation().params.prefab_id
    passing = OB_PROX_OBJECT_DISTANCE_M[prefab]
    features = set((index or {}).get("features") or [])
    for ob in goal.obligations:
        if not isinstance(ob, ObProx):
            continue
        d = ob.params.max_distance_m
        crossed = [s for s in ob.subject_ids if s in features]
        if crossed and d != 0:
            raise ValueError(
                f"OB-PROX over the features {crossed} must have max_distance_m 0, not {d}"
            )
        if d not in (0, passing) or (index is not None and d == 0 and not crossed):
            raise ValueError(
                f"OB-PROX over {ob.subject_ids}: max_distance_m {d} is neither 0 (a feature the route crosses) nor "
                f"the conventions' ob_prox_object_distance_m_of_robot_prefab for {prefab} ({passing}); never "
                "choose a distance"
            )


# The named-entity post-check (RB's review of 23 Oct): which places the prompt names that the GoalSpec does not
# require.  With an entity index, each room, opening and zone of the scene is matched by a written rule on its id;
# without one (Track G), place phrases from a fixed vocabulary are matched to required ids by their key word.  It lists
# and never refuses: a reviewer reads the list.
_ROOM_WORDS: Final = (
    "front hall",
    "hallway",
    "hall",
    "living room",
    "kitchen",
    "store room",
    "study",
    "dining room",
    "lounge",
    "guest bedroom",
    "bedroom",
    "bathroom",
    "workshop",
    "warehouse",
    "office",
    "corridor",
    "landing",
)
_AREA_WORDS: Final = (
    "back yard",
    "side yard",
    "delivery yard",
    "yard",
    "street",
    "pavement",
    "lane",
    "plaza",
    "car park",
    "garden",
    "courtyard",
    "square",
    "driveway",
)
_QUALIFIERS: Final = frozenset(
    {
        "front",
        "back",
        "side",
        "delivery",
        "guest",
        "room",
        "the",
        "a",
        "an",
        "its",
        "through",
        "into",
        "from",
        "across",
        "past",
        "by",
        "near",
        "at",
        "of",
        "to",
        "on",
        "in",
        "towards",
        "along",
        "beside",
        "and",
        "with",
    }
)
_ALIASES: Final = {"hallway": "hall"}


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "


def _index_named(prompt: str, index: Mapping[str, Any]) -> dict[str, str]:
    """Index entity id -> the phrase that names it, by these rules: a room or zone by its id's word (``living`` in
    "living room", ``hall`` in "hallway"); a window by its side ("west window"); a doorway ``door_<room>`` by "<room>
    door", "<room>-room door(way)" or "door(way)/threshold of the <room>"; an opening ``door_<a>_<b>`` by "<a> ...
    opens onto/into the <b>" or the reverse."""
    text = _words(prompt)
    out: dict[str, str] = {}

    def find(pattern: str) -> str | None:
        m = re.search(pattern, text)
        return m.group(0).strip() if m else None

    rooms = list(index.get("rooms") or {})
    # a zone named after a room is that room's (the room covers it); the yard's zones are its places
    zones = [z for z in index.get("zones") or [] if z.removeprefix("z_") not in rooms]
    for pid in [*rooms, *zones]:
        word = pid.removeprefix("z_").replace("_", " ")
        if hit := find(rf" {word}"):
            out[pid] = hit
    for oid in index.get("openings") or []:
        parts = oid.split("_")
        hit = None
        if parts[-1] == "window":
            hit = find(rf" {' '.join(parts[:-1])} window ")
        elif parts[0] == "door" and len(parts) == 2:
            r = parts[1]
            hit = find(rf" {r}( room)? door(way)? ") or find(
                rf" (door|doorway|threshold) (of|to|into) the {r}"
            )
        elif parts[0] == "door" and len(parts) == 3:
            a, b = parts[1], parts[2]
            hit = find(rf" {a}( room)? [^.]*?opens? (on|in)?to the {b}") or find(
                rf" {b}( room)? [^.]*?opens? (on|in)?to the {a}"
            )
        if hit:
            out[oid] = hit
    return out


def named_unrequired(
    prompt: str, goal: GoalSpec, index: Mapping[str, Any] | None = None
) -> list[dict[str, str]]:
    """The places (rooms, areas, doorways, openings, windows) the prompt names that no required entity covers."""
    required = {h.id for h in goal.hard_constraints}
    if index is not None:
        return [
            {"id": eid, "phrase": phrase}
            for eid, phrase in sorted(_index_named(prompt, index).items())
            if eid not in required
        ]
    text = _words(prompt)
    ids = [
        h.id
        for h in goal.hard_constraints
        if h.collection in ("rooms", "zones", "openings", "objects")
    ]
    phrases = [w for w in (*_ROOM_WORDS, *_AREA_WORDS) if f" {w} " in text]
    phrases += [
        m.group(0).strip()
        for m in re.finditer(r" [a-z]+( [a-z]+)? (window|door|doorway|gate) ", text)
    ]
    out: list[dict[str, str]] = []
    for phrase in dict.fromkeys(phrases):
        words = [_ALIASES.get(w, w) for w in phrase.split() if w not in _QUALIFIERS]
        kind = {"window": "window", "door": "door", "doorway": "door", "gate": "gate"}.get(
            words[-1]
        )
        keys = words[:-1] if kind else words
        key = keys[-1] if keys else None
        if not any((key is None or key in i) and (kind is None or kind in i) for i in ids):
            out.append({"id": "", "phrase": " ".join(words)})
    return out


def _box(x: float, z: float, half: float) -> dict[str, float]:
    return {
        "min_x": round(x - half, 6),
        "min_z": round(z - half, 6),
        "max_x": round(x + half, 6),
        "max_z": round(z + half, 6),
    }


def bind_track_r(
    goal: GoalSpec, scene: SceneSpec | Mapping[str, Any]
) -> tuple[GoalSpec, list[dict[str, Any]]]:
    """Track R's deterministic binding (a documented system step): each light the compiled GoalSpec's OB-LIGHT fixes
    gets the clean scene's pose by id (the sun's azimuth and elevation; a light's position and rotation), and
    OB-ROBOT's start and goal regions are built round the clean spawn and goal by the fixed rule above.  Nothing else
    is touched.  Returns the bound GoalSpec and one entry per bound field, each ``bound_from: clean_reference``."""
    spec = scene if isinstance(scene, SceneSpec) else SceneSpec.model_validate(scene)
    doc = goal.model_dump(mode="json")
    bound: list[dict[str, Any]] = []
    for i, ob in enumerate(goal.obligations):
        params = doc["obligations"][i]["params"]
        if isinstance(ob, ObLight):
            for sid in ob.subject_ids:
                if sid == "sun":
                    sun = spec.lighting.sun
                    params["sun"] = {
                        "azimuth_deg": float(sun.azimuth_deg),
                        "elevation_deg": float(sun.elevation_deg),
                    }
                    bound.append(
                        {
                            "path": f"/obligations/{i}/params/sun",
                            "value": params["sun"],
                            "bound_from": BOUND_FROM,
                        }
                    )
                elif sid in spec.lighting.lights:
                    pose = spec.lighting.lights[sid].pose.model_dump(mode="json")
                    params.setdefault("light_poses", {})[sid] = pose
                    bound.append(
                        {
                            "path": f"/obligations/{i}/params/light_poses/{sid}",
                            "value": pose,
                            "bound_from": BOUND_FROM,
                        }
                    )
        elif isinstance(ob, ObRobot):
            robot = spec.robots[ob.subject_ids[0]]
            params["start_region"] = _box(
                robot.spawn.position.x, robot.spawn.position.z, START_REGION_HALF_M
            )
            params["goal_region"] = _box(robot.goal.x, robot.goal.z, GOAL_REGION_HALF_M)
            for key in ("start_region", "goal_region"):
                bound.append(
                    {
                        "path": f"/obligations/{i}/params/{key}",
                        "value": params[key],
                        "bound_from": BOUND_FROM,
                    }
                )
    return GoalSpec.model_validate(doc), bound


def placeholders(goal: GoalSpec) -> list[dict[str, Any]]:
    """Each OB-PROX distance on objects that is still the conventions' placeholder, as ``{path, value,
    placeholder_for}``: since DEC-58 only the humanoid's (``OB_PROX_PENDING``: it follows r_h at G1b).  A feature's
    distance 0 is not one, and a distance the prompt stated is not."""
    prefab = goal.robot_obligation().params.prefab_id
    value = OB_PROX_OBJECT_DISTANCE_M.get(prefab) if prefab in OB_PROX_PENDING else None
    out: list[dict[str, Any]] = []
    for i, ob in enumerate(goal.obligations):
        if isinstance(ob, ObProx) and value is not None and ob.params.max_distance_m == value:
            out.append(
                {
                    "path": f"/obligations/{i}/params/max_distance_m",
                    "value": value,
                    "placeholder_for": OB_PROX_PLACEHOLDER_FOR,
                }
            )
    return out


def root_problems(goal: GoalSpec, scene: SceneSpec, catalogue: Catalogue) -> list[str]:
    """Why the scene is not a valid root under the GoalSpec (empty when it is): the shared validator with its
    pre-check, ``H.required_entities``, and the static (t = 0) OB-ROBOT and OB-LIGHT checks.  Track R's acceptance:
    every clean scene must pass under its final GoalSpec.  (``H.goal_relations`` needs the built scene's t = 0 bodies,
    and OB-MOVE, OB-PROX and OB-SHADOW need an episode, so they are checked in Unity.)"""
    problems: list[str] = []
    missing = required_entities_present(goal, scene)
    if missing:
        problems.append(f"H.required_entities: missing {missing}")
    try:
        validate_root(scene, catalogue=catalogue, goal=goal)
    except PatchRejectedError as exc:
        rej = exc.to_rejection()
        problems.append(f"validate_root: {rej.code}: {[f.message for f in rej.field_errors][:6]}")
    for ob in goal.obligations:
        if isinstance(ob, ObRobot):
            ok, why, detail = ob_robot(ob, scene, None)
        elif isinstance(ob, ObLight):
            ok, why, detail = ob_light(ob, scene, None)
        else:
            continue
        if not ok:
            problems.append(f"{ob.id} at t = 0: {why} {detail}")
    return problems


@dataclass
class CompileAttempt:
    raw: str
    error: str | None
    input_tokens: int
    output_tokens: int
    usd: str


@dataclass
class CompileResult:
    goal: GoalSpec
    record: dict[str, Any]


@dataclass
class GoalCompiler:
    """One compile per task; see the module docstring."""

    call: ModelCall
    catalogue: Catalogue
    model_id: str = "claude-haiku-5-5"
    attempts: list[CompileAttempt] = field(default_factory=list)

    def compile(
        self,
        prompt: str,
        *,
        family: str,
        scene: SceneSpec | Mapping[str, Any] | None = None,
        goal_id: uuid.UUID | None = None,
        label: str = "task",
    ) -> CompileResult:
        self.attempts = []
        system, role_digest = system_text()
        prompt_sha256 = sha256_hex(prompt.encode())
        gid = goal_id or uuid.uuid4()
        index = entity_index(scene) if scene is not None else None
        if index is not None and index["family"] != family:
            raise ValueError(f"the scene is {index['family']!r}, the task {family!r}")
        blocks: list[dict[str, Any]] = [
            _text({"task_prompt": prompt}),
            _text({"conventions": conventions(family)}),
            _text({"catalogue": catalogue_view(self.catalogue)}),
        ]
        if index is not None:
            blocks.append(_text({"entity_index": index}))
        error: str | None = None
        for attempt in (1, 2):
            sent = (
                blocks
                if error is None
                else [
                    *blocks,
                    _text(
                        {
                            "previous_reply_error": error,
                            "instruction": "the previous reply was refused for this error; reply again with a GoalSpec that fixes it",
                        }
                    ),
                ]
            )
            raw, cost = self.call(
                RoleCall(ROLE, role_digest, system, sent, EFFORT, MAX_OUTPUT_TOKENS)
            )
            relations: list[dict[str, Any]] = []
            try:
                goal = _validate(
                    raw,
                    prompt_sha256=prompt_sha256,
                    goal_id=gid,
                    family=family,
                    index=index,
                    prompt=prompt,
                    catalogue=self.catalogue,
                    relations_out=relations,
                )
                error = None
            except (ValueError, ValidationError) as exc:
                error = f"{type(exc).__name__}: {exc}"[:4000]
            self.attempts.append(
                CompileAttempt(raw, error, cost.input_tokens, cost.output_tokens, str(cost.usd))
            )
            if error is None:
                record = self._record(label, prompt, role_digest, index, goal)
                record["relations_from_table"] = relations
                return CompileResult(goal, record)
            if attempt == 2:
                break
        raise GoalCompileError(f"{label}: two invalid replies; last error: {error}")

    def _record(
        self,
        label: str,
        prompt: str,
        role_digest: str,
        index: Mapping[str, Any] | None,
        goal: GoalSpec | None,
    ) -> dict[str, Any]:
        usd = sum((Decimal(a.usd) for a in self.attempts), Decimal("0"))
        return {
            "schema_version": "1.0",
            "status": "DRAFT for human review (03 section 6.1: RB for Track R, the operator for Track G)",
            "label": label,
            "role": ROLE,
            "role_prompt_sha256": role_digest,
            "model_id": self.model_id,
            "task_prompt": prompt,
            "task_prompt_sha256": sha256_hex(prompt.encode()),
            "catalogue_sha256": self.catalogue.sha256(),
            "entity_index": dict(index) if index is not None else None,
            "attempts": [vars(a) for a in self.attempts],
            "input_tokens": sum(a.input_tokens for a in self.attempts),
            "output_tokens": sum(a.output_tokens for a in self.attempts),
            "usd": str(usd),
            "goal": goal.model_dump(mode="json") if goal is not None else None,
            # the places the prompt names that the GoalSpec does not require (a list for the reviewer)
            "named_unrequired": named_unrequired(prompt, goal, index) if goal is not None else None,
        }

    def failed_record(self, label: str, prompt: str, scene: Any = None) -> dict[str, Any]:
        """The record of a compile that raised, for the caller to store."""
        _, digest = system_text()
        return self._record(
            label, prompt, digest, entity_index(scene) if scene is not None else None, None
        )


def total_cost(results: Sequence[Mapping[str, Any]]) -> Cost:
    return Cost(
        calls=sum(len(r["attempts"]) for r in results),
        usd=sum((Decimal(r["usd"]) for r in results), Decimal("0")),
        input_tokens=sum(int(r["input_tokens"]) for r in results),
        output_tokens=sum(int(r["output_tokens"]) for r in results),
    )
