"""Check the RB prevalence-arm prompt draft (05 section 8.1, 06 section 2.1; S3-B39): counts, balance and wording.

The draft is ``docs/stage3/tasks_rb/prevalence_prompts.json`` with its Markdown twin ``prevalence_prompts_draft.md``. The checks:
16 prompts, 8 per family and 4 per family x robot; ids unique; robot, prefab and ``test_profile`` consistent with the GoalSpec
contract; every named object id is in that family's catalogue; ``named_catalogue_ids`` is the union of the objects' ids; the text
names its robot (and not the other one), has no digits, units, underscores, catalogue ids or tool and asset-pack names, is ASCII,
and matches its ``text_sha256``; the draft is marked DRAFT and the Markdown carries every id and prompt verbatim.  It also prints
the as-written feature tallies (movers, light, curb or ramp, shade, payload), descriptively.

    uv run --frozen python scripts/check_prevalence_draft.py [--draft docs/stage3/tasks_rb/prevalence_prompts.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.goal import FAMILY_OF_PROFILE, PREFAB_OF_PROFILE

ROOT = Path(__file__).resolve().parents[1]
DRAFT = ROOT / "docs/stage3/tasks_rb/prevalence_prompts.json"
MARKDOWN = "prevalence_prompts_draft.md"

FAMILIES = ("apartment_v1", "street_yard_v1")
ROBOTS = ("jackal", "humanoid")
TOTAL = 16
PER_FAMILY = 8
PER_CELL = 4
MIN_OBJECTS = 3
PROFILE_PREFIX = {"apartment_v1": "room", "street_yard_v1": "yard"}
ROBOT_WORD = {"jackal": "jackal", "humanoid": "humanoid"}
ID_RE = re.compile(r"^PV-\d{2}$")
# A unit standing alone as a word; an apostrophe before it is a contraction ("shop's", "I'm"), not a unit.
UNIT_RE = re.compile(
    r"(?<![\w'])(m|cm|mm|km|metres?|meters?|centimet(?:re|er)s?|degrees?|deg|seconds?|secs?|s|ms|kg|"
    r"grams?|mph|kph|km/h|m/s|percent|per cent)(?![\w'])|[%°]",
    re.IGNORECASE,
)
# Tool, asset-pack, tutorial and study words a user's request would not contain.
BANNED_WORDS = (
    "kenney",
    "poly haven",
    "polyhaven",
    "starter assets",
    "unity",
    "urp",
    "navmesh",
    "articulation",
    "urdf",
    "prefab",
    "catalogue",
    "catalog",
    "tutorial",
    "template",
    "sample scene",
    "asset",
    "defect",
    "hazard",
    "seeded",
    "threshold",
    "goalspec",
    "scenespec",
    "obligation",
    "gate value",
    "test_profile",
    "clearance",
    "margin",
)


def _catalogue_ids(path: Path) -> set[str]:
    return set(json.loads(path.read_text(encoding="utf-8"))["assets"])


def _text_problems(text: str, robot: str, catalogue_ids: set[str]) -> list[str]:
    problems = []
    low = text.lower()
    if not text.isascii():
        problems.append("text is not ASCII")
    if re.search(r"\d", text):
        problems.append("text has a digit")
    unit = UNIT_RE.search(text)
    if unit:
        problems.append(f"text has a unit {unit.group(0)!r}")
    if "_" in text:
        problems.append("text has an underscore (an id?)")
    problems += [f"text names {w!r}" for w in BANNED_WORDS if w in low]
    problems += [
        f"text has catalogue id {c!r}" for c in sorted(catalogue_ids) if "_" in c and c in low
    ]
    if ROBOT_WORD[robot] not in low:
        problems.append(f"text does not name the {robot}")
    other = next(r for r in ROBOTS if r != robot)
    if ROBOT_WORD[other] in low:
        problems.append(f"text names the other robot ({other})")
    return problems


def check(draft_path: Path) -> tuple[list[str], dict[str, Any]]:
    doc = json.loads(draft_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    if "DRAFT" not in str(doc.get("status", "")):
        errors.append("status is not marked DRAFT")
    catalogues: dict[str, set[str]] = {}
    for fam in FAMILIES:
        entry = doc["catalogues"][fam]
        path = ROOT / entry["path"]
        catalogues[fam] = _catalogue_ids(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            errors.append(f"{fam}: catalogue changed since drafting (re-check the named ids)")

    prompts = doc["prompts"]
    if len(prompts) != TOTAL:
        errors.append(f"{len(prompts)} prompts, expected {TOTAL}")
    ids = [p["id"] for p in prompts]
    errors += [f"duplicate id {i}" for i, n in Counter(ids).items() if n > 1]
    texts = [p["prompt"] for p in prompts]
    if len(set(texts)) < len(texts):
        errors.append("two prompts have the same text")
    by_family = Counter(p["family"] for p in prompts)
    by_cell = Counter((p["family"], p["robot"]) for p in prompts)
    for fam in FAMILIES:
        if by_family[fam] != PER_FAMILY:
            errors.append(f"{fam}: {by_family[fam]} prompts, expected {PER_FAMILY}")
        for robot in ROBOTS:
            if by_cell[fam, robot] != PER_CELL:
                errors.append(
                    f"{fam} x {robot}: {by_cell[fam, robot]} prompts, expected {PER_CELL}"
                )

    for p in prompts:
        pid, fam, robot = p["id"], p["family"], p["robot"]
        where = f"{pid}:"
        if not ID_RE.match(pid):
            errors.append(f"{where} id does not match PV-NN")
        if fam not in FAMILIES or robot not in ROBOTS:
            errors.append(f"{where} unknown family {fam!r} or robot {robot!r}")
            continue
        profile = f"{PROFILE_PREFIX[fam]}/{robot}"
        if p["test_profile"] != profile or FAMILY_OF_PROFILE[profile] != fam:
            errors.append(f"{where} test_profile {p['test_profile']!r}, expected {profile!r}")
        if p["prefab_id"] != PREFAB_OF_PROFILE[profile]:
            errors.append(
                f"{where} prefab {p['prefab_id']!r}, expected {PREFAB_OF_PROFILE[profile]!r}"
            )
        if hashlib.sha256(p["prompt"].encode("utf-8")).hexdigest() != p["text_sha256"]:
            errors.append(f"{where} text_sha256 does not match the prompt")
        errors += [f"{where} {msg}" for msg in _text_problems(p["prompt"], robot, catalogues[fam])]
        if len(p["objects"]) < MIN_OBJECTS:
            errors.append(
                f"{where} names {len(p['objects'])} objects, expected at least {MIN_OBJECTS}"
            )
        named: set[str] = set()
        for ob in p["objects"]:
            if not ob["asset_ids"]:
                errors.append(f"{where} {ob['phrase']!r} has no catalogue id")
            for a in ob["asset_ids"]:
                if a not in catalogues[fam]:
                    errors.append(f"{where} {a!r} is not in the {fam} catalogue")
            named.update(ob["asset_ids"])
            if ob["count"] is not None and not (isinstance(ob["count"], int) and ob["count"] >= 1):
                errors.append(f"{where} {ob['phrase']!r} has count {ob['count']!r}")
        if sorted(named) != p["named_catalogue_ids"]:
            errors.append(f"{where} named_catalogue_ids is not the union of the objects' ids")

    md_path = draft_path.with_name(MARKDOWN)
    if not md_path.is_file():
        errors.append(f"{md_path.name} is missing")
    else:
        md = md_path.read_text(encoding="utf-8")
        if "DRAFT" not in md:
            errors.append(f"{md_path.name} is not marked DRAFT")
        for p in prompts:
            if f"### {p['id']} " not in md:
                errors.append(f"{p['id']}: no section in {md_path.name}")
            if f"> {p['prompt']}\n" not in md:
                errors.append(f"{p['id']}: prompt text differs in {md_path.name}")

    aw = [p["as_written"] for p in prompts]
    tallies = {
        "family_x_robot": {f"{f}/{r}": by_cell[f, r] for f in FAMILIES for r in ROBOTS},
        "with_mover": sum(bool(a["movers"]) for a in aw),
        "light_mentioned": sum(bool(a["lights_mentioned"]) for a in aw),
        "curb_or_ramp": dict(Counter(a["curb_or_ramp"] for a in aw)),
        "shade_or_shadow_mentioned": sum(a["shade_or_shadow_mentioned"] for a in aw),
        "payload": sum(a["payload"] for a in aw),
        "objects_named": dict(sorted(Counter(len(p["objects"]) for p in prompts).items())),
    }
    return errors, tallies


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--draft", type=Path, default=DRAFT)
    args = parser.parse_args(argv)
    errors, tallies = check(args.draft)
    print(json.dumps(tallies, indent=1))
    for e in errors:
        print("FAIL", e)
    print("OK" if not errors else f"{len(errors)} problem(s)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
