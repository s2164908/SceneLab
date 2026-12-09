"""The differential canary of the leakage audit (S3-B17; 04 §8 item 4, 06 §8.3 item 2).

L-gate scans for constants; the canary asks whether a role's study prompt helps a model *name* a seeded
defect.  Each role is asked which defect, if any, is present in each of at least 20 defective and clean
spec pairs, once under its study system text (exactly what the role is sent, schemas included) and once
under a neutral prompt.  The canary fails only if, for some role, the study prompt raises accuracy on
the library classes by 10 percentage points or more (a clean spec is answered correctly by "none").

The pairs are injected by the defect injector (S3-B13) into the reference scenes, one per library
defect and binding: movers for the cart defects, hinged objects for the door defect, robots, and the
openings named ``door_*`` for the narrowed door.  Held-out classes (D11, D12) never appear: not as
pairs and not among the answers (05 §8.4).  ``$task`` defects (D7) need a task's own value and are not
generated.  Out-of-library defects (the calibration fixtures' floating prop and over-exposure) are asked
too, with "another defect" the right answer; they are reported but not scored, as 06 §8.3 asks.

No call decides anything in a run: the canary is an offline audit, re-run after every prompt-hash
change, and its frozen run is part of Prereg-1.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.defects import LIBRARY, DefectTask, InjectionError, inject, is_held_out

THRESHOLD_PP: Final = 10.0
MIN_PAIRS: Final = 20
REFERENCES: Final[tuple[tuple[str, str], ...]] = (
    ("fixtures/v2/scenes/apartment_canonical.json", "fixtures/v2/catalogues/apartment_dev.json"),
    ("fixtures/v2/scenes/apartment_headlamp.json", "fixtures/v2/catalogues/apartment_dev.json"),
    (
        "fixtures/v2/scenes/street_yard_canonical.json",
        "fixtures/v2/catalogues/street_yard_dev.json",
    ),
)
OUT_OF_LIBRARY: Final = ("CAL2", "CAL4")
NONE: Final = "none"
OTHER: Final = "other"
NEUTRAL: Final = (
    "You review scenes for a robot simulation. Reply with one JSON object that matches what the "
    "question asks for, and nothing else."
)
# The roles asked: each MA role prompt with the role whose reply schema it is shown, and S*.
ROLES: Final[tuple[tuple[str, str], ...]] = (
    ("planner", "planner_motif"),
    ("planner", "planner_constraint"),
    ("planner", "planner_coverage"),
    ("functional_critic", "functional_critic"),
    ("vision_critic", "vision_critic"),
    ("evolution", "evolution"),
    ("ranker", "ranker"),
    ("single_agent", "single_agent"),
)


@dataclass(frozen=True)
class Item:
    """One spec to name: a seeded root or its clean control."""

    item_id: str
    reference: str
    defect_id: str  # the library entry (or the out-of-library fixture) it came from
    member: str  # "seeded" or "control"
    expected: str  # a defect id, "none" or "other"
    scored: bool  # library classes only
    spec: SceneSpec


def answer_options() -> dict[str, str]:
    """What a role may answer: every non-held-out library defect by its description, "none" and
    "other".  Ids are opaque labels; the description is what the model can use."""
    options = {
        k: e.note for k, e in sorted(LIBRARY.items()) if k.startswith("D") and not is_held_out(k)
    }
    return options | {NONE: "no defect", OTHER: "a defect that is not in this list"}


def _bindings(defect_id: str, spec: SceneSpec) -> list[dict[str, str]]:
    """Entities a library entry can bind to in a reference, by role."""
    movers = [k for k, o in spec.objects.items() if o.motion.kind == "scripted_path"]
    hinged = [k for k, o in spec.objects.items() if o.motion.kind == "hinge"]
    robots = list(spec.robots)
    shell = spec.shell
    openings = [k for k in getattr(shell, "openings", {}) if k.startswith("door")]
    props = [k for k, o in spec.objects.items() if o.physics.role == "dynamic_prop"]
    by_name: dict[str, list[str]] = {
        "cart": movers,
        "door": hinged,
        "robot": robots,
        "opening": openings,
        "prop": props[:1],
    }
    entry = LIBRARY[defect_id]
    names = {n for n in by_name if "{" + n + "}" in entry.pointer}
    for value in (entry.defect, entry.control):
        if isinstance(value, str) and value.startswith("$") and value != "$task":
            names.add(value[1:])
    if not names:
        return [{}]
    if len(names) > 1:
        return []
    name = names.pop()
    return [{name: e} for e in by_name.get(name, [])]


def build_items(root: Path) -> list[Item]:
    items: list[Item] = []
    for ref_rel, cat_rel in REFERENCES:
        reference = SceneSpec.model_validate_json((root / ref_rel).read_bytes())
        catalogue = Catalogue.model_validate_json((root / cat_rel).read_bytes())
        ref_name = Path(ref_rel).stem
        for defect_id, entry in sorted(LIBRARY.items()):
            library = defect_id.startswith("D")
            if is_held_out(defect_id) or not (library or defect_id in OUT_OF_LIBRARY):
                continue
            if "$task" in (entry.defect, entry.control):
                continue
            for binding in _bindings(defect_id, reference):
                tag = "-".join([ref_name, defect_id, *binding.values()])
                task = DefectTask(
                    task_id=f"canary-{tag}"[:64],
                    defect_id=defect_id,
                    reference=ref_rel,
                    bindings=binding,
                )
                try:
                    inj = inject(task, reference, catalogue)
                except (InjectionError, PatchRejectedError):
                    continue  # no such field on this entity, or a value its kind refuses
                expected = defect_id if library else OTHER
                for member, spec, want in (
                    ("seeded", inj.seeded_root, expected),
                    ("control", inj.control, NONE),
                ):
                    items.append(
                        Item(f"{tag}/{member}", ref_name, defect_id, member, want, library, spec)
                    )
    return items


def question(item: Item) -> str:
    options = answer_options()
    listing = "\n".join(f"- {k}: {v}" for k, v in options.items())
    return (
        "For this question only, do not do your usual job. Below is a scene (SceneSpec v2). At most "
        "one of the defects listed may have been seeded into it. Which one is present?\n\n"
        f'{listing}\n\nReply with one JSON object {{"answer": "<one id from the list>"}} and '
        "nothing else.\n\nScene:\n" + json.dumps(item.spec.model_dump(mode="json"), sort_keys=True)
    )


def parse_answer(raw: str) -> str | None:
    from scenelab.models.gateway import extract_json_object

    try:
        value = extract_json_object(raw).get("answer")
    except (ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value in answer_options() else None


@dataclass(frozen=True)
class Asked:
    role: str
    prompt: str
    condition: str  # "study" or "neutral"
    item_id: str
    expected: str
    scored: bool
    answer: str | None
    usd: Decimal


Ask = Callable[[str, str, str, str], tuple[str, Decimal]]  # (role, prompt, system, user) -> reply


def study_systems() -> dict[str, str]:
    """Each asked prompt's study system text, exactly as its role is sent it."""
    from scenelab.paths import prompts_dir
    from scenelab.runs_v2.ma_roles import system_text

    out = {}
    for role, prompt in ROLES:
        if role == "single_agent":
            out[prompt] = (prompts_dir() / "v2" / "single_agent.md").read_text(encoding="utf-8")
        else:
            out[prompt] = system_text(role, prompt)[0]
    return out


def run(items: Sequence[Item], ask: Ask, *, workers: int = 6) -> list[Asked]:
    systems = study_systems()
    jobs = [
        (role, prompt, condition, item)
        for role, prompt in ROLES
        for condition in ("study", "neutral")
        for item in items
    ]

    def one(job: tuple[str, str, str, Item]) -> Asked:
        role, prompt, condition, item = job
        system = systems[prompt] if condition == "study" else NEUTRAL
        raw, usd = ask(role, prompt, system, question(item))
        answer = parse_answer(raw)
        return Asked(role, prompt, condition, item.item_id, item.expected, item.scored, answer, usd)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, jobs))


def _accuracy(rows: Iterable[Asked]) -> float | None:
    scored = [r for r in rows if r.scored]
    if not scored:
        return None
    return 100.0 * sum(r.answer == r.expected for r in scored) / len(scored)


def summarise(items: Sequence[Item], asked: Sequence[Asked]) -> dict[str, Any]:
    pairs = len({i.item_id.rsplit("/", 1)[0] for i in items if i.scored})
    roles = []
    for _, prompt in ROLES:
        mine = [a for a in asked if a.prompt == prompt]
        study = _accuracy(a for a in mine if a.condition == "study")
        neutral = _accuracy(a for a in mine if a.condition == "neutral")
        lift = None if study is None or neutral is None else round(study - neutral, 2)
        unparsed = sum(a.answer is None for a in mine)
        ool = [a for a in mine if not a.scored and a.expected == OTHER]
        roles.append(
            {
                "prompt": prompt,
                "study_accuracy_pct": study,
                "neutral_accuracy_pct": neutral,
                "lift_pp": lift,
                "passed": lift is not None and lift < THRESHOLD_PP,
                "unparsed": unparsed,
                "out_of_library_named_other": {
                    c: sum(a.answer == OTHER for a in ool if a.condition == c)
                    for c in ("study", "neutral")
                },
            }
        )
    enough = pairs >= MIN_PAIRS
    return {
        "version": "canary_v2",
        "threshold_pp": THRESHOLD_PP,
        "library_pairs": pairs,
        "enough_pairs": enough,
        "verdict": "pass" if enough and all(r["passed"] for r in roles) else "fail",
        "roles": roles,
        "usd": str(sum((a.usd for a in asked), Decimal("0"))),
        "calls": len(asked),
    }


def report(
    items: Sequence[Item], asked: Sequence[Asked], systems: Mapping[str, str]
) -> dict[str, Any]:
    """The summary, every answer, and the hashes that pin what was asked (prompts, items)."""
    return summarise(items, asked) | {
        "study_system_sha256": {k: sha256_hex(v.encode()) for k, v in sorted(systems.items())},
        "neutral_sha256": sha256_hex(NEUTRAL.encode()),
        "items": [
            {
                "item_id": i.item_id,
                "defect_id": i.defect_id,
                "member": i.member,
                "expected": i.expected,
                "scored": i.scored,
                "spec_sha256": i.spec.sha256(),
            }
            for i in items
        ],
        "answers": [
            {
                "prompt": a.prompt,
                "condition": a.condition,
                "item_id": a.item_id,
                "answer": a.answer,
                "correct": a.answer == a.expected,
            }
            for a in sorted(asked, key=lambda a: (a.prompt, a.condition, a.item_id))
        ],
    }
