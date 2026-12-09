"""Fault census of generated scenes: the classification of ``data/v4/census/RULES.md`` (task D-1), as pure functions.

Every function here works on run data that is already loaded (the ``record.json`` dict, the lines of
``evidence/pipeline/io.jsonl``, ``calls.jsonl`` and ``model-io-cache.jsonl``, the ``execution-0`` job read with
``eval_v4.evidence.read_job``, and one eval_v4 result document); ``analysis/export_census.py`` does the reading.  No
model is called and nothing is judged from an image: each rule is a computation on these inputs, with the rule's
inputs and result recorded for every run it applies to, hit or not.

The spec readers are the repository's (RULES.md section 1.3): ``eval_v4.scene_physics.actor_kinds``,
``eval_v4.scene_facts.spec_facts`` on an ``eval_v4.evidence.Job``, and ``eval_v4.faithfulness.VEHICLE_ACTOR_KINDS``.
The constants of rules 4 and 5 are read at run time from ``eval_v4/geometry/legacy_street.json`` and
``eval_v4/defaults/dimensions.json`` (``load_constants``); only the half vehicle width (``HALF_VEHICLE_WIDTH_M``) and the
tolerance (``TOLERANCE``) are fixed here, as RULES.md fixes them.

Section numbers in the comments are RULES.md's.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from eval_v4.evidence import Job
from eval_v4.faithfulness import VEHICLE_ACTOR_KINDS
from eval_v4.scene_facts import SPEC_FLOOR_TOP_Y, Facts, spec_facts
from eval_v4.scene_physics import actor_kinds

SCHEMA: Final = "isarc27-v4-fault-census/v1"
RULES_FILE: Final = "data/v4/census/RULES.md"
GEOMETRY_FILE: Final = "eval_v4/geometry/legacy_street.json"
DIMENSIONS_FILE: Final = "eval_v4/defaults/dimensions.json"

# Rule 4: "Half vehicle width w = 0.9 m (half the 1.8 m vehicle width, as fixed in the census brief)"
HALF_VEHICLE_WIDTH_M: Final = 0.9
# Rules 4, 5, 6: "1e-9" (boundary tolerance, metres)
TOLERANCE: Final = 1e-9

# Rule 1
NO_SPEC_OUTCOMES: Final = frozenset({"MODEL_REFUSAL", "UNSUPPORTED_CAPABILITY"})
# Rule 5: the code-built template's body ids
TABLE_ID: Final = "table"
COUNTER_ID: Final = "counter"
# Rule 5 bookkeeping (not a classification input): body ids that look like a support, recorded beside the deck
SUPPORT_LIKE_TERMS: Final = ("counter", "cart", "deck", "table")
# The readings census.json reports counts under (amendments A2 and A3); rows are classified under the last of each
RULE1_READINGS: Final = ("original", "A2")
DECK_READINGS: Final = ("original_id", "A3")
# Section 3
LANE_CHECK: Final = "W2-LANE.start"
SIZE_CHECK: Final = "W2-SIZE"
ROLE_ORDER: Final = ("gen0", "selected")

ROAD, PLACEMENT, OTHER = "road", "placement", "other"
PLANNER_REPLY, JOB_JSON, NONE = "planner_reply", "job_json", "none"


# ---- constants -----------------------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class Constants:
    carriageway_x_m: tuple[float, float]
    table_top_m: tuple[float, float]
    counter_top_m: tuple[float, float]
    half_width_m: float
    sources: Mapping[str, Any]


def _range(doc: Mapping, path: Sequence[str]) -> tuple[float, float]:
    value: Any = doc
    for key in path:
        value = value[key]
    lo, hi = value
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lo, hi)) or lo > hi:
        raise ValueError(f"{'.'.join(path)}: not a numeric range: {value!r}")
    return float(lo), float(hi)


def constants_from(geometry: Mapping, dimensions: Mapping, *, geometry_sha256: str | None = None,
                   dimensions_sha256: str | None = None) -> Constants:
    """The constants of rules 4 and 5 from the two eval_v4 files (already parsed)."""
    street = _range(geometry, ("layouts", "street_v1", "carriageway_x_m", "range"))
    site = _range(geometry, ("layouts", "site_road_v1", "carriageway_x_m", "range"))
    table = _range(dimensions, ("defaults", "table_top", "range"))
    counter = _range(dimensions, ("defaults", "tool_cart_deck", "range"))
    return Constants(
        carriageway_x_m=street, table_top_m=table, counter_top_m=counter, half_width_m=HALF_VEHICLE_WIDTH_M,
        sources={
            "carriageway_x_m": {"file": GEOMETRY_FILE, "key": "layouts.street_v1.carriageway_x_m.range",
                                "sha256": geometry_sha256, "value": list(street),
                                "site_road_v1_range": list(site), "site_road_v1_same": site == street},
            "table_top_m": {"file": DIMENSIONS_FILE, "key": "defaults.table_top.range", "sha256": dimensions_sha256,
                            "value": list(table)},
            "counter_top_m": {"file": DIMENSIONS_FILE, "key": "defaults.tool_cart_deck.range",
                              "sha256": dimensions_sha256, "value": list(counter)},
            "half_vehicle_width_m": {"value": HALF_VEHICLE_WIDTH_M, "source": f"{RULES_FILE} rule 4 (census brief)"},
            "tolerance_m": TOLERANCE,
            "spec_floor_top_y": SPEC_FLOOR_TOP_Y,
        })


def load_constants(repo_root: Path) -> Constants:
    """Read ``legacy_street.json`` and ``dimensions.json`` of the repository (rules 4 and 5: read, not copied)."""
    raw_g = (repo_root / GEOMETRY_FILE).read_bytes()
    raw_d = (repo_root / DIMENSIONS_FILE).read_bytes()
    return constants_from(json.loads(raw_g), json.loads(raw_d), geometry_sha256=sha256_bytes(raw_g),
                          dimensions_sha256=sha256_bytes(raw_d))


# ---- small helpers -------------------------------------------------------------------------------------

def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def parse_jsonl(text: str) -> list[dict]:
    """The JSON lines of a jsonl file (blank lines skipped)."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _num(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _plain(value):
    """A dataclass / tuple structure as JSON-ready lists and dicts."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def task_family(record: Mapping) -> str:
    """Section 0 'Task family'."""
    capability, task_id = record.get("capability"), str(record.get("task_id") or "")
    if capability in (8, 9) or task_id.startswith("i27-s8-"):
        return ROAD
    if capability == 2 or task_id.startswith("i27-s2-"):
        return PLACEMENT
    return OTHER


def make_job(record: Mapping, scene: Mapping) -> Job:
    """Section 1.3: the Job a planner-reply spec (or the template) is read through."""
    return Job(task_id=record.get("task_id"), capability=record.get("capability"), seed=record.get("seed"),
               scene=scene, goal={})


# ---- section 1: the planner entry, the spec, the template ------------------------------------------------

def planner_entry(io_lines: Sequence[Mapping]) -> Mapping | None:
    """1.1: the last io.jsonl line whose role is "planner"."""
    entries = [line for line in io_lines if isinstance(line, Mapping) and line.get("role") == "planner"]
    return entries[-1] if entries else None


def single_object(text) -> dict | None:
    """1.2: the reply, stripped, parses with json.loads as exactly one JSON object; else None."""
    if not isinstance(text, str):
        return None
    try:
        value = json.loads(text.strip())
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _block_objects(entry: Mapping | None) -> list[dict]:
    out = []
    for block in (entry or {}).get("blocks") or ():
        text = block.get("text") if isinstance(block, Mapping) else None
        if not isinstance(text, str):
            continue
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def template_scene(entry: Mapping | None) -> tuple[Mapping | None, str | None]:
    """1.4: ``catalogue.template_scene`` of the request block whose text is a JSON object with the key ``catalogue``.

    Returns (template, reason it is missing)."""
    if entry is None:
        return None, "no_planner_entry"
    catalogues = [o for o in _block_objects(entry) if "catalogue" in o]
    if not catalogues:
        return None, "no_catalogue_block"
    if len(catalogues) > 1:
        return None, f"{len(catalogues)}_catalogue_blocks"
    catalogue = catalogues[0]["catalogue"]
    template = catalogue.get("template_scene") if isinstance(catalogue, Mapping) else None
    if not isinstance(template, Mapping):
        return None, "no_template_scene"
    return template, None


def task_prompt(io_lines: Sequence[Mapping]) -> tuple[str | None, str | None]:
    """The task wording (``task_prompt`` of a request block): the planner entry's, else the first io line's that has
    one. Returns (text, role it was read from)."""
    entry = planner_entry(io_lines)
    candidates = ([entry] if entry else []) + [line for line in io_lines if line is not entry]
    for line in candidates:
        for obj in _block_objects(line):
            if isinstance(obj.get("task_prompt"), str):
                return obj["task_prompt"], line.get("role")
    return None, None


@dataclasses.dataclass(frozen=True)
class Spec:
    source: str  # planner_reply | job_json | none
    scene: Mapping | None
    job: Job | None  # the Job spec_facts reads
    reason: str | None = None  # why the planner reply was not the spec, or why there is none


def choose_spec(record: Mapping, entry: Mapping | None, job: Job | None, job_error: str | None = None) -> Spec:
    """1.2: planner_reply, else job_json, else none."""
    if entry is not None:
        obj = single_object(entry.get("output"))
        if obj is not None:
            return Spec(PLANNER_REPLY, obj, make_job(record, obj))
        why = "planner_reply_not_single_object"
    else:
        why = "no_planner_entry"
    if job is not None:
        return Spec(JOB_JSON, job.scene, job, why)
    return Spec(NONE, None, None, f"{why}; job_json: {job_error or 'absent'}")


# ---- rule 1 --------------------------------------------------------------------------------------------

def has_round0_candidate(record: Mapping) -> bool:
    return any(isinstance(c, Mapping) and c.get("round") == 0 for c in record.get("candidates") or ())


def rule1(record: Mapping) -> dict:
    """Rule 1 as amended by A2: a refusal outcome AND no round-0 candidate.  A refusal outcome with a round-0
    candidate is ``refusal_after_spec`` (not a hit; rules 2-7 apply).  ``hit_original_reading`` is the rule as first
    written (the outcome code alone), kept for the counts under both readings."""
    code = record.get("outcome_code")
    refusal, round0 = code in NO_SPEC_OUTCOMES, has_round0_candidate(record)
    return {"hit": refusal and not round0, "outcome_code": code, "candidates_round0": round0,
            "refusal_after_spec": refusal and round0, "hit_original_reading": refusal}


# ---- rule 2 --------------------------------------------------------------------------------------------

def reply_shape(text) -> dict:
    """2(b): strip, raw_decode one object at the first ``{``, and look at what remains (white space and one closing
    code fence removed). ``status`` is ``ok`` (nothing remains), ``trailing`` or ``no_object``."""
    if not isinstance(text, str):
        return {"status": "no_object", "reason": "output is not text"}
    stripped = text.strip()
    start = stripped.find("{")
    if start < 0:
        return {"status": "no_object", "reason": "no '{'"}
    try:
        _, end = json.JSONDecoder().raw_decode(stripped, start)
    except ValueError as error:
        return {"status": "no_object", "reason": f"raw_decode: {error.msg}"}
    rest = stripped[end:].strip()
    if rest.startswith("```"):
        rest = rest[3:].strip()
    return {"status": "trailing" if rest else "ok", "before_chars": start, "rest_chars": len(rest)}


def calls_by_seq(calls_lines: Sequence[Mapping]) -> dict:
    """calls.jsonl lines by ``seq`` (the first line of a seq)."""
    calls: dict = {}
    for line in calls_lines:
        calls.setdefault(line.get("seq"), line)
    return calls


RULE2_HIT_REASONS: Final = ("a_healed_braces", "b_trailing")


def rule2(io_lines: Sequence[Mapping], calls_lines: Sequence[Mapping]) -> dict:
    """2: each model reply (io.jsonl line), joined to its calls.jsonl line on ``seq``.

    A hit is (a) healed braces or (b) content after the first object.  A reply with no decodable object is recorded
    (reason ``no_object``, ``no_object`` / ``no_object_roles``) but is not a hit."""
    calls = calls_by_seq(calls_lines)
    replies, recorded = [], []
    for line in io_lines:
        call = calls.get(line.get("seq"))
        shape = reply_shape(line.get("output"))
        healed = call is not None and "reply_healed_braces" in call
        reasons = (["a_healed_braces"] if healed else []) + (["b_trailing"] if shape["status"] == "trailing" else []) \
            + (["no_object"] if shape["status"] == "no_object" else [])
        item = {"seq": line.get("seq"), "role": line.get("role"), "calls_line": call is not None,
                "reply_healed_braces": call.get("reply_healed_braces") if healed else None,
                "trailing_text_chars": call.get("trailing_text_chars") if call is not None else None,
                "shape": shape["status"], "reasons": reasons,
                "hit": any(r in RULE2_HIT_REASONS for r in reasons)}
        replies.append(item)
        if reasons:
            recorded.append(item)
    hits = [h for h in recorded if h["hit"]]
    planner = [h for h in hits if h["role"] == "planner"]
    no_object = [h for h in recorded if "no_object" in h["reasons"]]
    return {
        "hit": bool(hits),
        "a": any("a_healed_braces" in h["reasons"] for h in hits),
        "b": any("b_trailing" in h["reasons"] for h in hits),
        "planner_hit": bool(planner),
        "planner_a": any("a_healed_braces" in h["reasons"] for h in planner),
        "planner_b": any("b_trailing" in h["reasons"] for h in planner),
        "other_role_hit": any(h["role"] != "planner" for h in hits),
        "roles_hit": sorted({h["role"] for h in hits if isinstance(h["role"], str)}),
        "no_object": bool(no_object),
        "no_object_roles": sorted({h["role"] for h in no_object if isinstance(h["role"], str)}),
        "counts": {"replies": len(replies), "a_healed_braces": sum("a_healed_braces" in h["reasons"] for h in hits),
                   "b_trailing": sum("b_trailing" in h["reasons"] for h in hits), "no_object": len(no_object)},
        # every reply with a reason (hit or no_object); ``hit`` per item says which count
        "hits": recorded,
    }


NOT_SINGLE_OBJECT_KINDS: Final = ("healed_braces", "code_fence", "trailing_content", "no_object", "other")


def not_single_object_kind(text, call: Mapping | None) -> str | None:
    """Why a reply is not exactly one JSON object (RULES 1.2), for the report: None when it is one; else, in this
    order, ``healed_braces`` (its calls.jsonl line has ``reply_healed_braces``), ``no_object`` (no object decodes),
    ``trailing_content`` (content after the first object, 2(b)), ``code_fence`` (one object inside a code fence and
    nothing else), ``other`` (for example text before the object, or a JSON value that is not an object)."""
    if single_object(text) is not None:
        return None
    if isinstance(call, Mapping) and "reply_healed_braces" in call:
        return "healed_braces"
    shape = reply_shape(text)
    if shape["status"] == "no_object":
        return "no_object"
    if shape["status"] == "trailing":
        return "trailing_content"
    if text.strip().startswith("```"):
        return "code_fence"
    return "other"


# ---- rule 3 --------------------------------------------------------------------------------------------

def rule3(record: Mapping, rule1_hit: bool) -> dict:
    retries = [{"step": r.get("step"), "reason": r.get("reason")} for r in record.get("retries") or ()
               if isinstance(r, Mapping)]
    executions = [e for e in record.get("executions") or () if isinstance(e, Mapping)]
    errors = []
    for index, execution in enumerate(executions):
        verification = execution.get("verification")
        error = verification.get("error") if isinstance(verification, Mapping) else None
        if error is not None:
            errors.append({"index": index, "candidate_id": execution.get("candidate_id"),
                           "purpose": execution.get("purpose"),
                           "outcome_code": verification.get("outcome_code"), "error": error})
    executed = {e.get("candidate_id") for e in executions}
    unexecuted = [c.get("candidate_id") for c in record.get("candidates") or ()
                  if isinstance(c, Mapping) and c.get("candidate_id") not in executed]
    no_executions = (not rule1_hit) and not executions
    sub = {"a_retries": bool(retries), "b_verification_error": bool(errors),
           "c_candidate_not_executed": bool(unexecuted), "d_no_executions": no_executions}
    reasons = [k for k, v in sub.items() if v]
    return {"hit": bool(reasons), "reasons": reasons, "only_a": reasons == ["a_retries"], "retries": retries,
            "verification_errors": errors, "unexecuted_candidates": unexecuted, "executions": len(executions)}


# ---- rule 4 --------------------------------------------------------------------------------------------

def actor_entries(scene: Mapping) -> dict[str, Mapping]:
    """actor id -> actor object, iterated as ``eval_v4.scene_physics.actor_kinds`` iterates (list or mapping)."""
    actors = scene.get("actors")
    items = actors.items() if isinstance(actors, Mapping) else enumerate(actors or ())
    out = {}
    for key, actor in items:
        if isinstance(actor, Mapping):
            actor_id = actor.get("actor_id", key if isinstance(key, str) else None)
            if isinstance(actor_id, str) and isinstance(actor.get("actor_kind"), str):
                out.setdefault(actor_id, actor)
    return out


def _actor_position(actor: Mapping) -> tuple[float | None, float | None, float | None]:
    pose = actor.get("pose") if isinstance(actor.get("pose"), Mapping) else {}
    position = pose.get("position") if isinstance(pose.get("position"), Mapping) else {}
    return _num(position.get("x")), _num(position.get("z")), _num(pose.get("yaw_deg"))


def vehicle_ids(scene: Mapping) -> list[str]:
    return [a for a, kind in actor_kinds(scene).items() if kind in VEHICLE_ACTOR_KINDS]


def vehicle_values(scene: Mapping, facts: Facts) -> list[dict]:
    """Per car actor: the body start x / z / yaw (``spec_facts``), the actor's own pose, and the value rule 4 uses."""
    entries = actor_entries(scene)
    out = []
    for actor_id in vehicle_ids(scene):
        ax, az, ayaw = _actor_position(entries.get(actor_id, {}))
        body = facts.body(actor_id)
        item = {"actor_id": actor_id, "actor_x": ax, "actor_z": az, "actor_yaw_deg": ayaw, "body": body is not None,
                "body_x": None, "body_z": None, "body_yaw_deg": None}
        if body is not None:
            item["body_yaw_deg"] = body.yaw_deg
            if body.start_xz is not None:
                item["body_x"], item["body_z"] = body.start_xz
        if ax is None:
            item.update(x=None, source=None, not_evaluable="car actor has no numeric pose.position.x")
        elif body is None:
            item.update(x=ax, z=az, yaw_deg=ayaw, source="actor_pose", not_evaluable=None)
        elif body.start_xz is None:
            # RULES rule 4 falls back to the actor only when there is no body; a body without a start position is
            # not foreseen (reported, see export report)
            item.update(x=None, source=None, not_evaluable="car body has no numeric start position")
        else:
            item.update(x=item["body_x"], z=item["body_z"], yaw_deg=body.yaw_deg, source="body",
                        not_evaluable=None)
        item["actor_vs_body"] = (body is not None and item["body_x"] is not None and ax is not None
                                 and item["body_x"] != ax)
        out.append(item)
    return out


def lane_test(x: float, constants: Constants) -> dict:
    lo, hi = constants.carriageway_x_m
    w = constants.half_width_m
    left, right = x - w, x + w
    hit = left < lo - TOLERANCE or right > hi + TOLERANCE
    return {"x_minus_w": left, "x_plus_w": right, "off_road_m": max(0.0, lo - left, right - hi), "hit": hit}


def rule4(scene: Mapping, facts: Facts, constants: Constants) -> dict:
    vehicles = vehicle_values(scene, facts)
    if not vehicles:
        return {"status": "not_evaluable", "hit": None, "reason": "no car actor", "vehicles": []}
    for item in vehicles:
        if item["x"] is not None:
            item.update(lane_test(item["x"], constants))
    evaluable = [v for v in vehicles if v["x"] is not None]
    if not evaluable:
        return {"status": "not_evaluable", "hit": None,
                "reason": "; ".join(sorted({v["not_evaluable"] for v in vehicles})), "vehicles": vehicles}
    hit = any(v["hit"] for v in evaluable)
    return {"status": "hit" if hit else "not_hit", "hit": hit, "reason": None,
            "partial": len(evaluable) < len(vehicles), "vehicles": vehicles}


# ---- rule 5 --------------------------------------------------------------------------------------------

def top_height(facts: Facts, body_id: str) -> tuple[float | None, str | None]:
    body = facts.body(body_id)
    if body is None:
        return None, f"no body {body_id!r}"
    if body.top_y is None:
        return None, f"body {body_id!r} has no usable collider size (or position)"
    return body.top_y - SPEC_FLOOR_TOP_Y, None


def _outside(value: float, rng: tuple[float, float]) -> bool:
    return value < rng[0] - TOLERANCE or value > rng[1] + TOLERANCE


def deck_body_id(body_ids: Iterable[str], reading: str = "A3") -> dict:
    """The spec body rule 5 reads as the tool cart's deck (the one place the deck is identified).

    ``original_id`` (rule 5 as first written): the body ``counter``.  ``A3`` (amendment A3): the body ``counter``;
    when there is none, the one body whose id contains ``counter`` (``deck_renamed``); several or none: not
    evaluable.  Returns ``body_id`` (None: no deck), ``deck_renamed`` and ``reason`` (why there is no deck)."""
    if reading not in DECK_READINGS:
        raise ValueError(f"unknown deck reading {reading!r}")
    ids = list(dict.fromkeys(i for i in body_ids if isinstance(i, str)))
    if COUNTER_ID in ids:
        return {"body_id": COUNTER_ID, "deck_renamed": False, "reason": None}
    if reading == "original_id":
        return {"body_id": None, "deck_renamed": False, "reason": f"no body {COUNTER_ID!r}"}
    named = sorted(i for i in ids if COUNTER_ID in i)
    if len(named) == 1:
        return {"body_id": named[0], "deck_renamed": True, "reason": None}
    if not named:
        return {"body_id": None, "deck_renamed": False,
                "reason": f"no body {COUNTER_ID!r} and no body id containing {COUNTER_ID!r}"}
    return {"body_id": None, "deck_renamed": False,
            "reason": f"no body {COUNTER_ID!r} and {len(named)} body ids containing {COUNTER_ID!r}: {named}"}


def support_like_ids(body_ids: Iterable[str]) -> list[str]:
    """Body ids containing one of ``SUPPORT_LIKE_TERMS`` (recorded only)."""
    return sorted({i for i in body_ids if isinstance(i, str) and any(t in i for t in SUPPORT_LIKE_TERMS)})


def deck_top_height(facts: Facts, reading: str = "A3") -> tuple[float | None, str | None, dict]:
    deck = deck_body_id((b.id for b in facts.bodies), reading)
    if deck["body_id"] is None:
        return None, deck["reason"], deck
    value, reason = top_height(facts, deck["body_id"])
    return value, reason, deck


def rule5(facts: Facts, constants: Constants, deck_reading: str = "A3") -> dict:
    support = support_like_ids(b.id for b in facts.bodies)
    parts = {}
    value, reason = top_height(facts, TABLE_ID)
    rng = constants.table_top_m
    parts["table"] = {"body_id": TABLE_ID, "top_m": value, "range": list(rng),
                      "out_of_range": None if value is None else _outside(value, rng), "not_evaluable": reason}
    value, reason, deck = deck_top_height(facts, deck_reading)
    rng = constants.counter_top_m
    parts["counter"] = {"body_id": deck["body_id"], "top_m": value, "range": list(rng),
                        "out_of_range": None if value is None else _outside(value, rng), "not_evaluable": reason,
                        "deck_reading": deck_reading, "deck_renamed": deck["deck_renamed"],
                        "support_like_ids": support,
                        "other_support_like_ids": [i for i in support if i not in (TABLE_ID, deck["body_id"])]}
    evaluable = [p for p in parts.values() if p["top_m"] is not None]
    if not evaluable:
        return {"status": "not_evaluable", "hit": None,
                "reason": "; ".join(p["not_evaluable"] for p in parts.values()), "bodies": parts, "out": []}
    out = [name for name, p in parts.items() if p["out_of_range"]]
    return {"status": "hit" if out else "not_hit", "hit": bool(out), "reason": None, "bodies": parts, "out": out}


def rule5_reading(r5: Mapping) -> dict:
    """The short form of a rule 5 result kept for the other deck reading."""
    return {"status": r5["status"], "hit": r5["hit"], "out": r5["out"],
            "counter_body_id": r5["bodies"]["counter"]["body_id"], "counter_top_m": r5["bodies"]["counter"]["top_m"]}


# ---- rules 6 and 7 ---------------------------------------------------------------------------------------

def template_values(template: Mapping | None, record: Mapping) -> dict:
    """The template's values rule 6 compares with: car actors' ``pose.position.x``; table / counter top heights."""
    if template is None:
        return {"vehicles": {}, "table_top_m": None, "counter_top_m": None, "counter_body_id": None,
                "vehicle_body_x": {}}
    facts = spec_facts(make_job(record, template))
    entries = actor_entries(template)
    cars = vehicle_ids(template)
    vehicles = {a: _actor_position(entries[a])[0] for a in cars}
    body_x = {a: (facts.body(a).start_xz[0] if facts.body(a) and facts.body(a).start_xz else None) for a in cars}
    counter, _, deck = deck_top_height(facts)
    return {"vehicles": vehicles, "vehicle_body_x": body_x, "table_top_m": top_height(facts, TABLE_ID)[0],
            "counter_top_m": counter, "counter_body_id": deck["body_id"]}


def _origin(value: float, template_value: float | None) -> str:
    if template_value is None:
        return "no_template_value"
    return "inherited" if abs(value - template_value) <= TOLERANCE else "introduced"


def rule6_lane(r4: Mapping, tvals: Mapping, has_template: bool) -> list[dict]:
    out = []
    for v in r4.get("vehicles") or ():
        if not v.get("hit"):
            continue
        cars = tvals["vehicles"]
        if not has_template:
            tv, how = None, "no template"
        elif v["actor_id"] in cars:
            tv, how = cars[v["actor_id"]], "same actor id"
        elif len(cars) == 1:
            tv, how = next(iter(cars.values())), "the template's only car"
        else:
            tv, how = None, f"{len(cars)} template cars, none with this id"
        out.append({"actor_id": v["actor_id"], "value": v["x"], "template_value": tv, "template_match": how,
                    "result": _origin(v["x"], tv)})
    return out


def rule6_size(r5: Mapping, tvals: Mapping) -> list[dict]:
    out = []
    for name in r5.get("out") or ():
        value = r5["bodies"][name]["top_m"]
        tv = tvals[f"{name}_top_m"]
        out.append({"body": name, "value": value, "template_value": tv, "result": _origin(value, tv)})
    return out


# Rule 7 (fixed by RULES.md for each rule)
RULE7: Final = {"rule4": "outside_spec", "rule5": "inside_spec"}


# ---- section 3: cross-check with eval_v4 -------------------------------------------------------------------

def eval_flag(result: Mapping | None, check_id: str) -> dict:
    """eval_v4 flags the fault (``flag`` True), passes it (False), or gives nothing (``None``, with the reason)."""
    if result is None:
        return {"flag": None, "reason": "no eval_v4 result for the run", "rows": []}
    scene = result.get("scene") if isinstance(result.get("scene"), Mapping) else {}
    rows = [c for c in scene.get("checks") or () if isinstance(c, Mapping) and c.get("check_id") == check_id]
    kept = [{"passed": c.get("passed"), "subject": c.get("subject"), "value": c.get("value"),
             "threshold": c.get("threshold")} for c in rows]
    if not rows:
        return {"flag": None, "reason": f"no {check_id} row", "rows": kept}
    if any(c.get("passed") is False for c in rows):
        return {"flag": True, "reason": None, "rows": kept}
    if all(c.get("passed") is True for c in rows):
        return {"flag": False, "reason": None, "rows": kept}
    return {"flag": None, "reason": f"{check_id} passed is None", "rows": kept}


def cross_check(rule: Mapping | None, result: Mapping | None, check_id: str, role: str | None,
                missing_reason: str | None = None) -> dict:
    """Compare a rule's hit with eval_v4's flag. ``rule`` is the rule 4 / 5 block (None: not applied)."""
    flag = eval_flag(result, check_id)
    if result is None and missing_reason:
        flag["reason"] = missing_reason
    out = {"check_id": check_id, "role": role, "eval_v4_flag": flag["flag"], "eval_v4_rows": flag["rows"]}
    rule_hit = None if rule is None else rule.get("hit")
    if rule is None:  # the rule's side is decided first, whatever eval_v4 gives
        out.update(status="rule_not_applied", reason="rule not applied to the run (rule 1 hit or no spec)")
    elif rule_hit is None:
        out.update(status="rule_not_evaluable", reason=rule.get("reason"))
    elif flag["flag"] is None:
        out.update(status="no_eval_v4", reason=flag["reason"])
    else:
        out.update(status="agree" if rule_hit == flag["flag"] else "disagree", reason=None)
    return out


def pick_result(results: Mapping[str, Any]) -> tuple[str | None, Any]:
    """3 'Which result': gen0, else selected. ``results`` maps role -> result (or loader object)."""
    for role in ROLE_ORDER:
        if role in results:
            return role, results[role]
    return None, None


# ---- section 4 inputs (D-2) ------------------------------------------------------------------------------

def independence_inputs(io_lines: Sequence[Mapping], calls_lines: Sequence[Mapping],
                        cache_lines: Sequence[Mapping]) -> dict:
    """The inputs of the independence check (no rate is computed here)."""
    entry = planner_entry(io_lines)
    if entry is None:
        return {"planner_entry": False}
    seq = entry.get("seq")
    calls = [c for c in calls_lines if c.get("seq") == seq]
    cache = [c for c in cache_lines if c.get("seq") == seq]
    cache_planner = [c for c in cache if c.get("role") == "planner"]
    cache_entry = (cache_planner or cache or [None])[-1]
    raw = cache_entry.get("raw") if isinstance(cache_entry, Mapping) else None
    output = entry.get("output")
    return {
        "planner_entry": True, "seq": seq,
        "reply_sha256": sha256_text(output) if isinstance(output, str) else None,
        "calls_line_same_seq": bool(calls),
        "calls_role": calls[-1].get("role") if calls else None,
        # sha256 of the provider request id (section 4 (iii) needs equality only; the raw id is not stored)
        "request_id_sha256": (sha256_text(calls[-1]["request_id"]) if calls
                              and isinstance(calls[-1].get("request_id"), str) else None),
        "cache_entry": cache_entry is not None,
        "cache_role": cache_entry.get("role") if isinstance(cache_entry, Mapping) else None,
        "cache_raw_sha256": sha256_text(raw) if isinstance(raw, str) else None,
        "cache_raw_equals_reply": isinstance(raw, str) and raw == output,
    }


# ---- one run -------------------------------------------------------------------------------------------

def _compare(a: float | None, b: float | None) -> dict:
    return {"reply": a, "job": b, "equal": None if a is None or b is None else a == b}


def spec_vs_job(spec: Spec, job: Job | None) -> dict | None:
    """1.2: for the values rules 4 and 5 read, does the job's equal the reply's (information only)."""
    if spec.source != PLANNER_REPLY or job is None:
        return None
    fr, fj = spec_facts(spec.job), spec_facts(job)
    vr = {v["actor_id"]: v["x"] for v in vehicle_values(spec.scene, fr)}
    vj = {v["actor_id"]: v["x"] for v in vehicle_values(job.scene, fj)}
    out = {f"vehicle_x[{a}]": _compare(vr.get(a), vj.get(a)) for a in sorted(set(vr) | set(vj))}
    out["table_top_m"] = _compare(top_height(fr, TABLE_ID)[0], top_height(fj, TABLE_ID)[0])
    out["counter_top_m"] = _compare(deck_top_height(fr)[0], deck_top_height(fj)[0])
    return out


def hazards(facts: Facts) -> list[dict]:
    return [_plain(h) for h in facts.hazards]


def classify_run(record: Mapping, io_lines: Sequence[Mapping], calls_lines: Sequence[Mapping],
                 job: Job | None, constants: Constants, *, job_error: str | None = None,
                 eval_results: Mapping[str, Any] | None = None, eval_missing: str | None = None) -> dict:
    """One census row (without batch, superseded, eval file bookkeeping: the exporter adds those).

    ``eval_results`` maps role -> the eval_v4 result document of that role (only gen0 / selected are used)."""
    family = task_family(record)
    entry = planner_entry(io_lines)
    template, template_missing = template_scene(entry)
    spec = choose_spec(record, entry, job, job_error)
    r1 = rule1(record)  # A2
    r2 = rule2(io_lines, calls_lines)
    r3 = rule3(record, r1["hit"])
    prompt, prompt_role = task_prompt(io_lines)
    tvals = template_values(template, record)
    row: dict[str, Any] = {
        "run_id": record.get("run_id"), "task_id": record.get("task_id"), "capability": record.get("capability"),
        "seed": record.get("seed"), "status": record.get("status"), "outcome_code": record.get("outcome_code"),
        "family": family,
        "spec_source": spec.source, "spec_reason": spec.reason,
        "planner_entry": entry is not None, "planner_seq": entry.get("seq") if entry else None,
        "planner_reply_single_object": entry is not None and single_object(entry.get("output")) is not None,
        "planner_reply_kind": (not_single_object_kind(entry.get("output"), calls_by_seq(calls_lines).get(
            entry.get("seq"))) if entry is not None else None),
        "candidates_round0": r1["candidates_round0"], "refusal_after_spec": r1["refusal_after_spec"],
        "job_json": job is not None, "job_json_error": job_error,
        "template": {"present": template is not None, "missing": template_missing, **tvals},
        "task_prompt": prompt, "task_prompt_role": prompt_role,
        "rule1": r1, "rule2": r2, "rule3": r3,
    }
    facts = spec_facts(spec.job) if spec.job is not None else None
    row["robots"] = None
    row["actor_kinds"] = None
    row["hazards"] = None
    if spec.scene is not None:
        base = spec.scene.get("base_scene")
        robots = base.get("robots") if isinstance(base, Mapping) else None
        row["robots"] = sorted(k for k in robots if isinstance(k, str)) if isinstance(robots, Mapping) else []
        row["actor_kinds"] = actor_kinds(spec.scene)
        row["hazards"] = hazards(facts)
        row["family_base_scene"] = facts.family
    row["spec_vs_job"] = spec_vs_job(spec, job)

    applied = not r1["hit"] and spec.source != NONE
    r4 = r5 = None
    if family == ROAD:
        if applied:
            r4 = rule4(spec.scene, facts, constants)
            r4["rule6"] = rule6_lane(r4, tvals, template is not None)
            r4["rule7"] = RULE7["rule4"] if r4["hit"] else None
        row["rule4"] = r4 if applied else {"status": "not_applied", "hit": None,
                                           "reason": "rule 1 hit" if r1["hit"] else "spec unreadable"}
    else:
        row["rule4"] = {"status": "not_applicable", "hit": None, "reason": f"{family} task"}
    if family == PLACEMENT:
        if applied:
            r5 = rule5(facts, constants)  # A3
            r5["deck_reading_original_id"] = rule5_reading(rule5(facts, constants, "original_id"))
            r5["rule6"] = rule6_size(r5, tvals)
            r5["rule7"] = RULE7["rule5"] if r5["hit"] else None
        row["rule5"] = r5 if applied else {"status": "not_applied", "hit": None,
                                           "reason": "rule 1 hit" if r1["hit"] else "spec unreadable"}
    else:
        row["rule5"] = {"status": "not_applicable", "hit": None, "reason": f"{family} task"}

    role, result = pick_result(eval_results or {})
    row["eval_v4_role"] = role
    row["cross_check"] = {}
    if family == ROAD:
        row["cross_check"]["rule4"] = cross_check(r4, result, LANE_CHECK, role, eval_missing)
    if family == PLACEMENT:
        row["cross_check"]["rule5"] = cross_check(r5, result, SIZE_CHECK, role, eval_missing)
    row["deck_renamed"] = None if r5 is None else r5["bodies"]["counter"]["deck_renamed"]
    row["classes"] = classes_hit(row)
    return row


def classes_hit(row: Mapping) -> list[str]:
    out = []
    if row["rule1"]["hit"]:
        out.append("rule1")
    if row["rule2"]["hit"]:
        out.append("rule2")
    if row["rule3"]["hit"]:
        out.append("rule3")
    if row["rule4"].get("hit"):
        out.append("rule4")
    if row["rule5"].get("hit"):
        out.append("rule5")
    return out


# ---- summary -------------------------------------------------------------------------------------------

def _tally(rows: Iterable[Mapping], key: str) -> dict:
    out = {"hit": 0, "not_hit": 0, "not_evaluable": 0, "not_applied": 0, "not_applicable": 0}
    for row in rows:
        out[row[key]["status"]] += 1
    out["evaluable"] = out["hit"] + out["not_hit"]
    return out


def reading_status(row: Mapping, rule: str, rule1_reading: str = "A2", deck_reading: str = "A3") -> str:
    """The status of rule 4 / 5 of a row under a reading of rule 1 (A2) and of the deck (A3).  Rows are classified
    under A2 and A3; under the original rule 1 a ``refusal_after_spec`` run hits rule 1 and rules 4-7 are not
    applied to it; under the original deck reading rule 5 is the one recorded in ``deck_reading_original_id``."""
    if rule1_reading not in RULE1_READINGS or deck_reading not in DECK_READINGS:
        raise ValueError(f"unknown reading {rule1_reading!r} / {deck_reading!r}")
    status = row[rule]["status"]
    if status == "not_applicable":
        return status
    if rule1_reading == "original" and row["rule1"]["hit_original_reading"]:
        return "not_applied"
    if rule == "rule5" and deck_reading == "original_id" and "deck_reading_original_id" in row["rule5"]:
        return row["rule5"]["deck_reading_original_id"]["status"]
    return status


def _reading_tally(rows: Sequence[Mapping], rule: str, **reading) -> dict:
    out = {"hit": 0, "not_hit": 0, "not_evaluable": 0, "not_applied": 0, "not_applicable": 0}
    for row in rows:
        out[reading_status(row, rule, **reading)] += 1
    return {**reading, "hit": out["hit"], "evaluable": out["hit"] + out["not_hit"],
            "not_evaluable": out["not_evaluable"], "not_applied": out["not_applied"]}


def readings(rows: Sequence[Mapping]) -> dict:
    """Rule 4 under both readings of rule 1; rule 5 under both readings of rule 1 and of the deck."""
    return {"rule4": [_reading_tally(rows, "rule4", rule1_reading=r1) for r1 in RULE1_READINGS],
            "rule5": [_reading_tally(rows, "rule5", rule1_reading=r1, deck_reading=dk)
                      for r1 in RULE1_READINGS for dk in DECK_READINGS]}


def summarize(rows: Sequence[Mapping], batches: Sequence[str] | None = None) -> dict:
    """Per batch (superseded rows left out, counted apart): hits / evaluable / not evaluable per class."""
    out: dict[str, Any] = {}
    for batch in batches if batches is not None else dict.fromkeys(r["batch"] for r in rows):
        all_rows = [r for r in rows if r["batch"] == batch]
        live = [r for r in all_rows if not r["superseded"]]
        s: dict[str, Any] = {"runs": len(live), "superseded": len(all_rows) - len(live)}
        s["rule1"] = {"hit": sum(r["rule1"]["hit"] for r in live),
                      "hit_original_reading": sum(r["rule1"]["hit_original_reading"] for r in live),
                      "refusal_after_spec": sum(r["rule1"]["refusal_after_spec"] for r in live),
                      "evaluable": len(live), "not_evaluable": 0}
        r2 = [r["rule2"] for r in live]
        s["rule2"] = {"hit": sum(x["hit"] for x in r2),
                      "runs": {"planner": {"a_healed_braces": sum(x["planner_a"] for x in r2),
                                           "b_trailing": sum(x["planner_b"] for x in r2),
                                           "either": sum(x["planner_hit"] for x in r2)},
                               "any_role": {"a_healed_braces": sum(x["a"] for x in r2),
                                            "b_trailing": sum(x["b"] for x in r2),
                                            "either": sum(x["hit"] for x in r2)}},
                      "planner_hit": sum(x["planner_hit"] for x in r2),
                      "other_role_hit": sum(x["other_role_hit"] for x in r2),
                      "no_object_recorded_not_hit": {"runs": sum(x["no_object"] for x in r2),
                                                     "runs_without_a_hit": sum(x["no_object"] and not x["hit"]
                                                                               for x in r2)},
                      "evaluable": len(live), "not_evaluable": 0}
        entries = [r for r in live if r["planner_entry"]]
        kinds = {k: sum(r["planner_reply_kind"] == k for r in entries) for k in NOT_SINGLE_OBJECT_KINDS}
        s["planner_entries"] = {"entries": len(entries), "not_single_object": sum(kinds.values()), "by_kind": kinds}
        s["rule3"] = {"hit": sum(r["rule3"]["hit"] for r in live),
                      "only_a_retries": sum(r["rule3"]["only_a"] for r in live),
                      "by_reason": {k: sum(k in r["rule3"]["reasons"] for r in live)
                                    for k in ("a_retries", "b_verification_error", "c_candidate_not_executed",
                                              "d_no_executions")},
                      "d_no_executions_other_reading": {
                          "reading": ("amendment A5: 'has a spec' read as rule 1 not hit and spec source not none "
                                      "(not used to classify)"),
                          "runs": sum(not r["rule3"]["executions"] and not r["rule1"]["hit"]
                                      and r["spec_source"] != "none" for r in live),
                          "rule3_hit": sum(bool([x for x in r["rule3"]["reasons"] if x != "d_no_executions"]
                                                or (not r["rule3"]["executions"] and not r["rule1"]["hit"]
                                                    and r["spec_source"] != "none")) for r in live)},
                      "evaluable": len(live), "not_evaluable": 0}
        s["rule4"] = _tally(live, "rule4")
        s["rule5"] = _tally(live, "rule5")
        for rule in ("rule4", "rule5"):
            origins: dict[str, int] = {}
            for r in live:
                for item in r[rule].get("rule6") or ():
                    origins[item["result"]] = origins.get(item["result"], 0) + 1
            s[rule]["rule6_items"] = dict(sorted(origins.items()))
            s[rule]["rule7"] = {RULE7[rule]: s[rule]["hit"]}
        # Amendment A1: rule 5 also split by the template's table top height
        split: dict[str, dict] = {}
        for r in live:
            if r["rule5"]["status"] in ("not_applicable",):
                continue
            t = r["template"]["table_top_m"]
            key = "no_template_value" if t is None else f"{t:.6f}"
            cell = split.setdefault(key, {"hit": 0, "not_hit": 0, "not_evaluable": 0, "not_applied": 0})
            cell[r["rule5"]["status"]] += 1
        s["rule5"]["by_template_table_top_m"] = dict(sorted(split.items()))
        by_body = {name: {"out_of_range": 0, "in_range": 0, "not_evaluable": 0} for name in ("table", "counter")}
        for r in live:
            for name, part in (r["rule5"].get("bodies") or {}).items():
                key = "not_evaluable" if part["top_m"] is None else ("out_of_range" if part["out_of_range"]
                                                                     else "in_range")
                by_body[name][key] += 1
        s["rule5"]["by_body"] = by_body
        s["readings"] = readings(live)
        renamed = [r for r in live if r.get("deck_renamed")]
        s["deck_renamed"] = {"runs": len(renamed), "also_rule3_hit": sum(bool(r["rule3"]["hit"]) for r in renamed),
                             "note": "observation only (amendment A3)"}
        s["spec_source"] = {k: sum(r["spec_source"] == k for r in live) for k in (PLANNER_REPLY, JOB_JSON, NONE)}
        xc: dict[str, dict] = {}
        for r in live:
            for rule, c in r["cross_check"].items():
                cell = xc.setdefault(rule, {})
                cell[c["status"]] = cell.get(c["status"], 0) + 1
        s["cross_check"] = {k: dict(sorted(v.items())) for k, v in sorted(xc.items())}
        out[batch] = s
    return out
