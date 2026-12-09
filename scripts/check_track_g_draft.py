"""Self-check for the DRAFT Track G prompts and template records (RA role, S3-B39; 05 §8.1 to §8.3).

Asserts the counts, the family x robot balance, the shadow balance and every per-prompt template rule
of 05 §8.2 on ``docs/stage3/tasks/track_g_template_records.json``, against the family catalogues and
the GoalSpec v2 contract (relation subjects, cameras, prefabs), plus the revision-round-1 rules: no
number for the close-pass distance, single-level wording for ramps, and doors and gates that open
clearly ahead of the robot.  It also checks that the generated
half of ``docs/stage3/tasks/track_g_prompts_draft.md`` matches the records; ``--render`` rewrites it.

    uv run --frozen python scripts/check_track_g_draft.py [--render]

The records are a DRAFT for the operator's review: passing this check is not a sign-off.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.common import RESERVED_IDS, SUN
from scenelab.contracts.v2.goal import (
    CAMERAS_OF_FAMILY,
    FAMILY_OF_PROFILE,
    PREFAB_OF_PROFILE,
    RELATION_SUBJECTS,
    SHADOW_CAMERA_OF_FAMILY,
)

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "docs/stage3/tasks/track_g_template_records.json"
DRAFT_MD = ROOT / "docs/stage3/tasks/track_g_prompts_draft.md"
CATALOGUES = {
    "apartment_v1": ROOT / "catalogue/apartment_v1/catalogue.json",
    "street_yard_v1": ROOT / "catalogue/street_yard_v1/catalogue.json",
}
BEGIN = "<!-- BEGIN GENERATED: scripts/check_track_g_draft.py --render -->"
END = "<!-- END GENERATED -->"

# 05 §8.1 and §8.2: 40 prompts at S-plus, 10 per family x robot cell, plus 3 dev prompts per family.
TRACK_G_N = 40
CELL_N = 10
DEV_PER_FAMILY = 3
# "Shadow visible" is 4 of 8 per cell at S-full, so 5 of 10 at S-plus; one per balance pair keeps
# every even prefix of a cell (S-full 8, S-min 6) at exactly half.
SHADOW_PER_CELL = 5
PAIRS = range(1, 6)
OBJECTS = (8, 20)
LIGHTS = (1, 3)
RELATIONS = (3, 6)
# The close-pass distance is re-derived for the system as built (revision round 1): records carry
# no number for it, only this marker.
PROX_DISTANCE = "set by E1"
PROX_MIN_COUNT = 2
CELLS = [(f, r) for f in ("apartment_v1", "street_yard_v1") for r in ("jackal", "humanoid")]
PROFILE_OF = {
    (fam, prof.split("/")[1]): prof for prof, fam in FAMILY_OF_PROFILE.items() if "/" in prof
}
# Same pattern as ``EntityId`` in scenelab.contracts.v2.common.
ENTITY_ID = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
RECORD_ID = re.compile(r"^(G-(AJ|AH|YJ|YH)-(0[1-9]|10)|DEV-(AJ|AH|YJ|YH)-[1-3])$")
CELL_CODE = {"apartment_v1": "A", "street_yard_v1": "Y", "jackal": "J", "humanoid": "H"}
CARS = {"sedan", "hatchback", "taxi", "suv", "van", "delivery_van", "truck"}
OBLIGATION_OF = {
    "mover": "OB-MOVE",
    "route_proximity": "OB-PROX",
    "curb": "OB-PROX",
    "ramp": "OB-PROX",
    "light": "OB-LIGHT",
    "shadow": "OB-SHADOW",
    "robot": "OB-ROBOT",
}
# Tutorial, template and asset-store names, internal vocabulary, and words that name a gate metric
# or a defect mechanism: none may appear in a prompt (05 §8.2, §8.4).  Digits are refused separately.
BANNED = [
    r"kenney",
    r"poly ?haven",
    r"\bunity\b",
    r"asset ?store",
    r"starter assets",
    r"third person",
    r"mixamo",
    r"quaternius",
    r"synty",
    r"sketchfab",
    r"\bkyle\b",
    r"turtlebot",
    r"husky",
    r"unitree",
    r"ml-agents",
    r"procthor",
    r"\bthor\b",
    r"ai2",
    r"robomaker",
    r"boat ?attack",
    r"\burp\b",
    r"nav2",
    r"gazebo",
    r"cloisim",
    r"gopher",
    r"awsim",
    r"habitat",
    r"hm3d",
    r"clearpath",
    r"navmesh",
    r"ragdoll",
    r"prefab",
    r"articulation",
    r"collider",
    r"controller",
    r"animator",
    r"template",
    r"goalspec",
    r"scenespec",
    r"obligation",
    r"test.profile",
    r"\bdefect",
    r"seed",
    r"fixture",
    r"threshold",
    r"margin",
    r"clearance",
    r"tolerance",
    r"friction",
    r"\bslip",
    r"\bskid",
    r"\btip",
    r"topple",
    r"overturn",
    r"collid",
    r"collision",
    r"penetrat",
    r"skat",
    r"ghost",
    r"flicker",
    r"bearing",
    r"exposure",
    r"cent(re|er) of mass",
    r"\bheavy",
    r"payload",
    r"\bwheel",
    r"solver",
    r"physics",
    r"replay",
    r"telemetry",
    r"\bgates?\b(?= (?:value|check|pass|fail))",
]
# Both shells are single-level (revision round 1): a ramp is a short wedge crossed on the route, so
# no record text may imply floor levels.  Layout notes may say "on one level".
LEVEL_WORDS = [
    r"\bsunken\b",
    r"\braised\b",
    r"\blower\b",
    r"\blanding\b",
    r"\blevels?\b",
    r"\bupstairs\b",
    r"\bdownstairs\b",
    r"\b(?:top|bottom|foot) of the ramp\b",
    r"\bdown (?:a|the) (?:short )?ramp\b",
]
# A robot that reaches a closed door waits, and a long wait fails the task: a door or gate that
# opens must be worded as opening clearly ahead of the robot (closing behind it is fine).
DOOR_ASSETS = {"door_leaf", "gate_leaf"}
LATE_OPENING = re.compile(
    r"\b(?:just )?as (?:it|the robot|the humanoid) (?:arrives|approaches|sets off|leaves|gets there)\b"
)
JACCARD_MAX = 0.6
TIMES = "\u00d7"  # the multiplication sign in the rendered Markdown


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z']+", text.lower()))


def check_record(rec: dict[str, Any], cats: dict[str, dict[str, Any]]) -> list[str]:
    errs: list[str] = []
    rid = rec.get("id", "?")

    def err(msg: str) -> None:
        errs.append(f"{rid}: {msg}")

    if rec.get("status") != "DRAFT":
        err("status is not DRAFT")
    if not RECORD_ID.match(rid):
        err("id does not match G-<cell>-NN or DEV-<cell>-N")
    family, robot = rec["family"], rec["robot"]
    if family not in CATALOGUES or robot not in ("jackal", "humanoid"):
        err(f"unknown family or robot {family!r}/{robot!r}")
        return errs
    code = CELL_CODE[family] + CELL_CODE[robot]
    if f"-{code}-" not in rid:
        err(f"id does not carry the cell code {code}")
    expect_set = "dev" if rid.startswith("DEV-") else "track_g"
    if rec["set"] != expect_set:
        err(f"set {rec['set']!r} should be {expect_set!r}")
    profile = rec["test_profile"]
    if PROFILE_OF.get((family, robot)) != profile or FAMILY_OF_PROFILE.get(profile) != family:
        err(f"test_profile {profile!r} does not fit {family}/{robot}")
    if PREFAB_OF_PROFILE.get(profile) != rec["robot_prefab"]:
        err(f"robot_prefab {rec['robot_prefab']!r} does not match {profile!r}")
    if rec["set"] == "track_g" and rec["balance_pair"] not in PAIRS:
        err("Track G prompt without a balance pair 1..5")
    if rec["set"] == "dev" and rec["balance_pair"] is not None:
        err("dev prompt with a balance pair")

    cat = cats[family]["assets"]
    robot_id = rec["robot_id"]
    objects = rec["objects"]
    object_ids = [o["id"] for o in objects]
    feature_ids = [f["id"] for f in rec["features"]]
    light_ids = [li["id"] for li in rec["lights"]]
    ids = [robot_id, *object_ids, *feature_ids, *(i for i in light_ids if i != SUN)]
    for i in ids:
        if not ENTITY_ID.match(i) or i in RESERVED_IDS:
            err(f"bad entity id {i!r}")
    for i, n in Counter(ids).items():
        if n > 1:
            err(f"entity id {i!r} used {n} times")

    # Objects: 8-20 catalogue objects of this family.
    if not OBJECTS[0] <= len(objects) <= OBJECTS[1]:
        err(f"{len(objects)} objects, not {OBJECTS[0]}-{OBJECTS[1]}")
    asset_of = {}
    for o in objects:
        asset_of[o["id"]] = o["asset"]
        if o["asset"] not in cat:
            err(f"object {o['id']}: asset {o['asset']!r} is not in the {family} catalogue")

    # Lights: 1-3 at specified poses, at least one shadowing the route.
    lights = rec["lights"]
    if not LIGHTS[0] <= len(lights) <= LIGHTS[1]:
        err(f"{len(lights)} lights, not {LIGHTS[0]}-{LIGHTS[1]}")
    suns = [li for li in lights if li["type"] == "sun"]
    if len(suns) > 1 or any(li["id"] != SUN for li in suns):
        err("at most one sun, with id 'sun'")
    for li in lights:
        if li["type"] == "sun":
            if not (0 <= li["azimuth_deg"] < 360 and 0 <= li["elevation_deg"] <= 90):
                err("sun azimuth or elevation out of range")
        elif li["type"] in ("point", "spot"):
            if not li.get("placement") or not li.get("height_m"):
                err(f"light {li['id']}: no placement or height")
        else:
            err(f"light {li['id']}: type {li['type']!r}")
        if not li.get("casts_shadows"):
            err(f"light {li['id']} casts no shadows")
    if not any(li.get("shadows_route") for li in lights):
        err("no light shadows the route")

    # Relations: 3-6, subjects from the collections H.goal_relations measures (goal.py).
    members = {"objects": set(object_ids), "robots": {robot_id}, "features": set(feature_ids)}
    rels = rec["relations"]
    if not RELATIONS[0] <= len(rels) <= RELATIONS[1]:
        err(f"{len(rels)} relations, not {RELATIONS[0]}-{RELATIONS[1]}")
    need_param = {
        "near": "max_distance_m",
        "facing": "max_angle_deg",
        "clear_path": "min_clearance_m",
    }
    for r in rels:
        kind = r["kind"]
        if kind not in RELATION_SUBJECTS:
            err(f"relation kind {kind!r}")
            continue
        subjects = [r["a"], r["b"]] + ([r["c"]] if kind == "between" else [])
        if (kind == "between") != (r.get("c") is not None):
            err(f"relation {kind} {r['a']}: c is set for 'between' only")
        for sid, allowed in zip(subjects, RELATION_SUBJECTS[kind], strict=False):
            if not any(sid in members[col] for col in allowed):
                err(f"relation {kind} {r['a']}-{r['b']}: {sid!r} is not one of {allowed}")
        p = need_param.get(kind)
        if p is not None and r["params"].get(p) is None:
            err(f"relation {kind} {r['a']}-{r['b']} needs params.{p}")

    # Route close past at least two objects; the distance is E1's, never a number here.
    prox = rec["route_proximity"]
    if len(set(prox["subjects"])) < PROX_MIN_COUNT or not set(prox["subjects"]) <= set(object_ids):
        err("route proximity needs two or more distinct objects of this prompt")
    if not PROX_MIN_COUNT <= prox["min_count"] <= len(prox["subjects"]):
        err("route proximity min_count must be 2..len(subjects)")
    if prox["max_distance_m"] != PROX_DISTANCE:
        err(f"route proximity distance must read {PROX_DISTANCE!r}, not a number")
    for h in rec["hazards"]:
        # A standalone number; digits inside ids (``armchair_01``, ``E1``) do not count.
        if h["kind"] == "route_proximity" and re.search(r"(?<![a-z0-9_])\d", h["hazard"].lower()):
            err("the close-pass hazard text carries a number")

    # At least one scripted mover crossing the route.
    movers = rec["movers"]
    if not any(m.get("crosses_route") for m in movers):
        err("no scripted mover crosses the route")
    for m in movers:
        asset = asset_of.get(m["id"])
        if asset is None:
            err(f"mover {m['id']} is not one of the prompt's objects")
            continue
        entry = cat.get(asset, {})
        physics = entry.get("default_physics") or {}
        role = physics.get("role") if isinstance(physics, dict) else physics
        if m["motion"] not in ("scripted_path", "hinge"):
            err(f"mover {m['id']}: motion {m['motion']!r}")
        if m["motion"] == "hinge" and entry.get("hinge_offset_x_m") is None:
            err(f"mover {m['id']}: {asset} has no hinge")
        if role != "kinematic_mover" and not (
            asset in CARS and m.get("overrides_catalogue_default")
        ):
            err(f"mover {m['id']}: {asset} is not a kinematic mover")
        if m.get("physics_role") != "kinematic_mover":
            err(f"mover {m['id']}: physics_role must be kinematic_mover")

    # Curbs and ramps: outdoor Jackal prompts have one; indoor shells have ramps only.
    kinds = [f["kind"] for f in rec["features"]]
    if any(k not in ("curb", "ramp") for k in kinds):
        err(f"feature kinds {kinds}")
    if family == "apartment_v1" and "curb" in kinds:
        err("an apartment shell has ramps, not curbs")
    if family == "street_yard_v1" and robot == "jackal" and not kinds:
        err("an outdoor Jackal prompt needs a curb or a ramp")
    if rec["curb_or_ramp"] != bool(kinds):
        err("curb_or_ramp disagrees with the features")

    # Shadow requirement: the robot's sun shadow in the stream-B camera or chase.
    shadow = rec["shadow"]
    text = rec["prompt"]
    low = text.lower()
    if shadow is not None:
        if shadow["subject"] != robot_id:
            err("the shadow subject must be the robot")
        if shadow["camera"] not in (SHADOW_CAMERA_OF_FAMILY[family], "chase"):
            err(f"shadow camera {shadow['camera']!r} is not stream B or chase")
        if shadow["camera"] not in CAMERAS_OF_FAMILY[family]:
            err(f"camera {shadow['camera']!r} is not a {family} camera")
        if not suns:
            err("a shadow requirement is worded for the sun, but there is no sun")
    elif "camera" in low:
        err("a prompt without a shadow requirement names a camera")

    if robot == "humanoid" and rec["motion_task"]["payload_required"]:
        err("the humanoid has no payload")
    if rec["strata"]["payload"] != rec["motion_task"]["payload_required"]:
        err("strata.payload disagrees with the motion task")

    # Hazards map onto obligations; every staged hazard is listed.
    hz = rec["hazards"]
    for h in hz:
        if OBLIGATION_OF.get(h["kind"]) != h["obligation"]:
            err(f"hazard {h['kind']} maps to {h['obligation']}, not {OBLIGATION_OF.get(h['kind'])}")
    by_kind = defaultdict(list)
    for h in hz:
        by_kind[h["kind"]].append(tuple(h["subjects"]))
    if sorted(by_kind["mover"]) != sorted((m["id"],) for m in movers):
        err("mover hazards do not match the movers")
    if by_kind["route_proximity"] != [tuple(prox["subjects"])]:
        err("route proximity hazard missing or different")
    feats = sorted(by_kind["curb"] + by_kind["ramp"])
    if feats != sorted((f,) for f in feature_ids):
        err("curb/ramp hazards do not match the features")
    if sorted(by_kind["light"]) != sorted((i,) for i in light_ids):
        err("light hazards do not match the lights")
    if (by_kind["shadow"] == [(robot_id,)]) != (shadow is not None) or len(by_kind["shadow"]) > 1:
        err("shadow hazard does not match the shadow requirement")
    if by_kind["robot"] != [(robot_id,)]:
        err("exactly one OB-ROBOT hazard on the robot")

    # Recorded strata (05 §8.3 hazard-load bins) agree with the record.
    n_obj, n_mov = len(objects), len(movers)
    strata = {
        "objects_n": n_obj,
        "objects_bin": "8-13" if n_obj <= 13 else "14-20",
        "movers_n": n_mov,
        "movers_bin": "1" if n_mov == 1 else ">=2",
        "lights_n": len(lights),
        "relations_n": len(rels),
        "shadow": shadow is not None,
        "curb_or_ramp": bool(kinds),
        "payload": rec["motion_task"]["payload_required"],
    }
    if rec["strata"] != strata:
        err(f"strata differ from the record: {strata}")

    # Prompt text: natural English with no digits, ids, product or internal names; every anchor present.
    if re.search(r"\d", text):
        err("prompt contains a digit")
    if "_" in text:
        err("prompt contains an underscore (a catalogue or entity id)")
    for pat in BANNED:
        if re.search(pat, low):
            err(f"prompt matches banned term /{pat}/")
    name = "jackal" if robot == "jackal" else "humanoid"
    other = "humanoid" if robot == "jackal" else "jackal"
    if name not in low or other in low:
        err(f"prompt must name the {name} and not the {other}")
    described = " ".join(
        [
            text,
            rec["layout_notes"].replace("on one level", ""),
            rec["lighting_intent"],
            *(str(v) for v in rec["motion_task"].values()),
            *(li["placement"] for li in lights),
            *(f["where"] for f in rec["features"]),
            *(m["path"] for m in movers),
        ]
    ).lower()
    for pat in LEVEL_WORDS:
        if re.search(pat, described):
            err(f"record implies floor levels: /{pat}/")
    sentences = re.split(r"(?<=[.;])\s+", low)
    for m in movers:
        if asset_of.get(m["id"]) not in DOOR_ASSETS or "open" not in m["path"]:
            continue
        said = [s for s in sentences if m["anchor"].lower() in s]
        if not said or "ahead" not in said[0] or LATE_OPENING.search(said[0]):
            err(f"mover {m['id']}: an opening door or gate must be worded as clearly ahead")
    anchors = [("object", o["id"], o["anchor"]) for o in objects]
    anchors += [("relation", f"{r['kind']} {r['a']}", r["anchor"]) for r in rels]
    anchors += [("mover", m["id"], m["anchor"]) for m in movers]
    anchors += [("light", li["id"], li["anchor"]) for li in lights]
    anchors += [("feature", f["id"], f["anchor"]) for f in rec["features"]]
    anchors.append(("proximity", "route", prox["anchor"]))
    if shadow is not None:
        anchors.append(("shadow", shadow["camera"], shadow["anchor"]))
    for what, which, anchor in anchors:
        if not anchor or anchor.lower() not in low:
            err(f"{what} {which}: anchor {anchor!r} is not in the prompt")
    return errs


def check_all(doc: dict[str, Any]) -> tuple[list[str], list[str]]:
    cats = {f: json.loads(p.read_text(encoding="utf-8")) for f, p in CATALOGUES.items()}
    recs = doc["records"]
    errs: list[str] = []
    notes: list[str] = []
    if doc.get("status") != "DRAFT":
        errs.append("file: status is not DRAFT")
    for i, n in Counter(r["id"] for r in recs).items():
        if n > 1:
            errs.append(f"file: id {i} appears {n} times")
    for r in recs:
        errs += check_record(r, cats)

    tg = [r for r in recs if r["set"] == "track_g"]
    dev = [r for r in recs if r["set"] == "dev"]
    if len(tg) != TRACK_G_N:
        errs.append(f"file: {len(tg)} Track G prompts, not {TRACK_G_N}")
    for fam in CATALOGUES:
        fam_dev = [r for r in dev if r["family"] == fam]
        if len(fam_dev) != DEV_PER_FAMILY or {r["robot"] for r in fam_dev} != {
            "jackal",
            "humanoid",
        }:
            errs.append(f"file: {fam} needs {DEV_PER_FAMILY} dev prompts covering both robots")
    for fam, rob in CELLS:
        cell = [r for r in tg if (r["family"], r["robot"]) == (fam, rob)]
        tag = f"cell {fam}/{rob}"
        if len(cell) != CELL_N:
            errs.append(f"{tag}: {len(cell)} prompts, not {CELL_N}")
        n_shadow = sum(r["shadow"] is not None for r in cell)
        if n_shadow != SHADOW_PER_CELL:
            errs.append(f"{tag}: {n_shadow} shadow prompts, not {SHADOW_PER_CELL}")
        for pair in PAIRS:
            members = [r for r in cell if r["balance_pair"] == pair]
            if len(members) != 2 or sum(r["shadow"] is not None for r in members) != 1:
                errs.append(f"{tag}: pair {pair} must hold two prompts, exactly one with a shadow")
        # Design choice of this draft: both hazard-load bins of 05 §8.3 are filled evenly per cell.
        for key in ("objects_bin", "movers_bin"):
            c = Counter(r["strata"][key] for r in cell)
            if sorted(c.values()) != [CELL_N // 2, CELL_N // 2]:
                errs.append(f"{tag}: {key} not split five and five: {dict(c)}")
        if rob == "jackal" and fam == "street_yard_v1" and not all(r["curb_or_ramp"] for r in cell):
            errs.append(f"{tag}: every outdoor Jackal prompt needs a curb or a ramp")
        cams = Counter(r["shadow"]["camera"] for r in cell if r["shadow"])
        notes.append(
            f"{tag}: shadow {n_shadow}/{len(cell)} {dict(cams)}; "
            f"objects {dict(Counter(r['strata']['objects_bin'] for r in cell))}; "
            f"movers {dict(Counter(r['strata']['movers_bin'] for r in cell))}; "
            f"curb/ramp {sum(r['curb_or_ramp'] for r in cell)}; "
            f"payload {sum(r['motion_task']['payload_required'] for r in cell)}"
        )

    worst = (0.0, "", "")
    for a, b in itertools.combinations(recs, 2):
        wa, wb = _words(a["prompt"]), _words(b["prompt"])
        j = len(wa & wb) / len(wa | wb)
        if j > worst[0]:
            worst = (j, a["id"], b["id"])
    if worst[0] > JACCARD_MAX:
        errs.append(
            f"file: prompts {worst[1]} and {worst[2]} are too alike (word overlap {worst[0]:.2f})"
        )
    notes.append(f"most alike pair: {worst[1]} / {worst[2]} (word overlap {worst[0]:.2f})")
    return errs, notes


def _cam_phrase(rec: dict[str, Any]) -> str:
    return "no" if rec["shadow"] is None else f"yes, `{rec['shadow']['camera']}`"


def render(doc: dict[str, Any]) -> str:
    recs = doc["records"]
    out = [BEGIN, "", "## Balance (computed from the records)", ""]
    out.append(
        "| Cell | Prompts | Shadow (camera) | Objects 8-13 / 14-20 | Movers 1 / ≥2 | Curb or ramp | Payload |"
    )
    out.append("|---|---|---|---|---|---|---|")
    for fam, rob in CELLS:
        cell = [
            r for r in recs if r["set"] == "track_g" and (r["family"], r["robot"]) == (fam, rob)
        ]
        cams = Counter(r["shadow"]["camera"] for r in cell if r["shadow"])
        cam_txt = ", ".join(f"{n} `{c}`" for c, n in sorted(cams.items()))
        ob = Counter(r["strata"]["objects_bin"] for r in cell)
        mv = Counter(r["strata"]["movers_bin"] for r in cell)
        out.append(
            f"| {fam} {TIMES} {rob} | {len(cell)} | {sum(cams.values())} ({cam_txt}) | "
            f"{ob['8-13']} / {ob['14-20']} | {mv['1']} / {mv['>=2']} | "
            f"{sum(r['curb_or_ramp'] for r in cell)} | {sum(r['motion_task']['payload_required'] for r in cell)} |"
        )
    tg = [r for r in recs if r["set"] == "track_g"]
    out.append(
        f"| **All Track G** | {len(tg)} | {sum(r['shadow'] is not None for r in tg)} | "
        f"{sum(r['strata']['objects_bin'] == '8-13' for r in tg)} / {sum(r['strata']['objects_bin'] == '14-20' for r in tg)} | "
        f"{sum(r['strata']['movers_bin'] == '1' for r in tg)} / {sum(r['strata']['movers_bin'] == '>=2' for r in tg)} | "
        f"{sum(r['curb_or_ramp'] for r in tg)} | {sum(r['motion_task']['payload_required'] for r in tg)} |"
    )
    sections: list[tuple[str, str, str | None, str | None]] = [
        (f"Track G: apartment {TIMES} Jackal", "track_g", "apartment_v1", "jackal"),
        (f"Track G: apartment {TIMES} humanoid", "track_g", "apartment_v1", "humanoid"),
        (f"Track G: yard {TIMES} Jackal", "track_g", "street_yard_v1", "jackal"),
        (f"Track G: yard {TIMES} humanoid", "track_g", "street_yard_v1", "humanoid"),
        ("Dev / burn-in prompts (tuning only, never reported)", "dev", None, None),
    ]
    for title, set_, sec_fam, sec_rob in sections:
        out += ["", f"## {title}", ""]
        for r in recs:
            if r["set"] != set_ or (sec_fam and (r["family"], r["robot"]) != (sec_fam, sec_rob)):
                continue
            pair = (
                f"pair {r['balance_pair']} · "
                if r["balance_pair"]
                else f"{r['family']} {TIMES} {r['robot']} · "
            )
            out.append(f"### {r['id']} · {pair}shadow: {_cam_phrase(r)}")
            out.append("")
            out.append(f"> {r['prompt']}")
            out.append("")
            s = r["strata"]
            feats = ", ".join(f"{f['kind']} `{f['id']}`" for f in r["features"]) or "none"
            movers = ", ".join(f"`{m['id']}` ({m['motion']})" for m in r["movers"])
            lights = ", ".join(
                f"sun {li['azimuth_deg']:g}°/{li['elevation_deg']:g}°"
                if li["type"] == "sun"
                else f"{li['type']} `{li['id']}`"
                for li in r["lights"]
            )
            out.append(
                f"- **Task:** {r['motion_task']['summary']} Payload: {'yes' if r['motion_task']['payload_required'] else 'no'}."
            )
            out.append(f"- **Lights ({s['lights_n']}):** {lights}. {r['lighting_intent']}")
            out.append(
                f"- **Objects:** {s['objects_n']} · **relations:** {s['relations_n']} · **movers:** {movers} · "
                f"**close passes:** {', '.join('`' + i + '`' for i in r['route_proximity']['subjects'])} · **curb/ramp:** {feats}"
            )
            out.append("")
    out.append(END)
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--render", action="store_true", help="rewrite the generated part of the draft Markdown"
    )
    args = ap.parse_args()
    doc = json.loads(RECORDS.read_text(encoding="utf-8"))
    errs, notes = check_all(doc)

    md = DRAFT_MD.read_text(encoding="utf-8")
    if BEGIN not in md or END not in md:
        errs.append(f"{DRAFT_MD.name}: generated-section markers missing")
    else:
        head, rest = md.split(BEGIN, 1)
        tail = rest.split(END, 1)[1]
        generated = render(doc)
        if args.render:
            DRAFT_MD.write_text(head + generated.rstrip("\n") + tail, encoding="utf-8")
            print(f"rendered {DRAFT_MD.relative_to(ROOT)}")
        elif BEGIN + rest.split(END, 1)[0] + END != generated.rstrip("\n"):
            errs.append(f"{DRAFT_MD.name}: generated section is stale; run with --render")
        if "DRAFT" not in head:
            errs.append(f"{DRAFT_MD.name}: not marked DRAFT")

    for n in notes:
        print(n)
    if errs:
        print(f"\n{len(errs)} problem(s):")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"\nOK: {len(doc['records'])} records pass (DRAFT; not a sign-off)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
