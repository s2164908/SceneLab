"""Build the defect-blind Track R GoalSpec review package for RB, and check it (05 §8.4; S3-B39; DEC-48).

``build``: one directory per task under the package, named by a neutral id (``T-A01`` and up, in a seeded random
order), holding only the task's clean prompt (``prompt.md``) and its compiled GoalSpec draft (``goalspec.json``, bound
by ``bind_track_r``), plus a README for RB.  The slot each neutral id stands for is written to E2's side only
(``--map``).  The build is refused unless every clean scene is a valid root under its final GoalSpec
(``runs_v2.goal_compiler.root_problems``) and does its own task in motion (``motion_problems``: the bound regions in
rooms, OB-MOVE and OB-PROX along the spec route, and every obligation on recorded clean episodes with ``--runs``): a
Track R task's clean control must satisfy its own task (option (B) and the manager's decision of 23 Oct).  ``check``: fails on
any forbidden string inside the package: a defect, reserve, calibration or slot id, a fixture, variant or registry
name, a gate name tied to a defect, a word that names the seeding, or a defect's parameter value; and on a file whose
name carries a slot or defect id.  The forbidden list is built from E2's defect list and lives with this script, on
E2's side: the package never holds it.

    uv run --frozen python scripts/track_r_rb_package.py build --prompts clean_prompts.json --compiled var/goal-compile/r1 \\
        --package docs/stage3/tasks_rb/<package> --map docs/stage3/tasks_e2/<draft>/rb_package_map.json --seed 20261023
    uv run --frozen python scripts/track_r_rb_package.py check --package docs/stage3/tasks_rb/<package> --defects defect_list.json
"""

from __future__ import annotations

import argparse
import json
import random
import re
import runpy
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.goal_compiler import root_problems

README = """# Track R GoalSpec review: the apartment tasks (DRAFT for the operator's review)

**For RB.** Each `tasks/<id>/` holds one task: the clean prompt a user wrote (`prompt.md`) and the GoalSpec v2 the goal
compiler made from that prompt alone (`goalspec.json`, a DRAFT). Review each GoalSpec against its prompt only.

**Bound fields.** The robot's start and goal regions (`OB-ROBOT`'s `start_region` and `goal_region`) and the light poses
(`OB-LIGHT`'s `sun` and `light_poses`) are bound from the reference scene by a fixed rule, not compiled from the prompt.
Check them only for plausibility against the prompt (is the trip where the prompt puts it; is the sun roughly where the
prompt's words put it); everything else is the compiler's reading of the prompt.

- Does it require what the prompt asks for: the robot, the moving objects, the rooms of the trip, the lights, any
  feature the robot crosses, the payload, a shadow the prompt wants seen?
- Does it require anything the prompt does not ask for: a value, a range, a relation or an obligation with no basis
  in the prompt?
- Are the start and goal regions plausibly where the prompt starts and ends the trip, and is the robot the one the
  prompt names?

Write a verdict per task (accept, or the changes you would make and why). The tasks are in no particular order.
"""

# A later version of the package carries its version's section, a top-level CHANGES.md and one changes.md per task.
README_REVISIONS: Final[dict[int, str]] = {
    2: """
## Version {version}: what changed since the last review

The compiler and the prompts were revised after your review; `CHANGES.md` lists every task, and each changed task's
`changes.md` gives its prompt change and its GoalSpec changes section by section. Re-review only the changed tasks.

- **Every place the prompt names is required:** each room, area, doorway, opening and window, even one named in
  passing (the kitchen of "the kitchen lamp"). A system check lists any the compiler misses; there were none.
- **The minimal faithful reading:** a shadow requirement covers the subjects whose shadows the prompt names (the robot
  alone when it names none).
- **OB-PROX's distance for an object the route passes** is not the compiler's and not the prompt's: it is one system
  convention per robot, a placeholder until the operator sets it. Do not judge the number; judge whether the prompt
  asks for the close pass.
- **The prompts** name the robot ("the humanoid"), carry no digits, and describe only movers that meet the robot's
  route.
""",
    3: """
## Version 3: what changed since version 2

The prompts did not change. The compiler did, and `CHANGES.md` lists the tasks whose GoalSpec changed; each one's
`changes.md` gives the GoalSpec's changes section by section. Re-review only those.

- **Every light the prompt places is fixed by OB-LIGHT**, with its pose bound from the reference scene, as the sun's
  is: the lamps a prompt names are now OB-LIGHT subjects, not only required lights.
- **OB-PROX's close-pass distance** now comes from the system's convention table, one number per robot (a placeholder
  until the operator approves the table). Do not judge the number; judge whether the prompt asks for the close pass.
- **Relations** take their bounds from the same table, by the prompt's own wording. None of these prompts states a
  relation, so none changed.
""",
    4: """
## Version 4: what changed since version 3

One task changed, and `CHANGES.md` names it. Its prompt now describes a different walk past the furniture, and its
GoalSpec follows the prompt. Re-review only that task. Nothing else in the compiler or the other prompts changed.
""",
    # DEC-58 (26 Oct): the operator adopted the convention table; versions 2 and 3 above told RB it was a placeholder.
    5: """
## Version 5: what changed since version 4

No prompt and no GoalSpec changed. One thing that earlier versions called provisional is now decided:

- **OB-PROX's close-pass distance** is the system's adopted convention: the robot's navigation clearance plus 0.25 m,
  0.68 m for the wheeled robot and 0.675 m for the humanoid. It is still not the compiler's and not the prompt's, so do
  not judge the number; judge whether the prompt asks for the close pass.

Your verdict on T-A04, which version 4 rewrote (a new prompt and its GoalSpec), is still open: review T-A04 in full
against its prompt, and confirm or change any verdict you held back while the distance was undecided.
""",
}

ID_PATTERNS = (
    r"\bD\d{1,2}[ab]?\b",  # library defects
    r"\bCAL[1-4]\b",
    r"\bRR[1-7]\b",
    r"\bR\d{2}\b",  # Track R slots
    r"\bDM\d[a-d]?\b",
    r"\bLPI\b",
    r"\bH\.(dyn|static)_[a-z_]+",
)
WORDS = (
    "defect",
    "seeded",
    "seeding",
    "control.json",
    "seeded_root",
    "fixture",
    "manifest",
    "revisions",
    "registry",
    "lintab",
    "held-out",
    "held_out",
    "validation-",
    "dev-d",
    "apt-d",
    "unity-d",
    "yard-d",
    "store_route",
    "cart_parks",
    "chair_route",
    "ramp15",
    "ramp20",
    "ramp10",
    "lamppost",
    "pedshade",
    "pedturn",
    "variant",
)


def forbidden_values(defects: dict[str, Any]) -> set[float]:
    values: set[float] = set()
    for slot in defects["slots"].values():
        v = slot.get("defect_value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            values.add(float(v))
    return values


def _numbers(text: str) -> Iterable[float]:
    for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])", text):
        try:
            yield float(m.group(0))
        except ValueError:
            continue


def check(package: Path, defects: dict[str, Any]) -> list[str]:
    hits: list[str] = []
    values = forbidden_values(defects)
    names = {s["defect"].split()[0] for s in defects["slots"].values()} | set(defects["slots"])
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        rel = path.relative_to(package).as_posix()
        for pat in ID_PATTERNS:
            if re.search(pat, rel):
                hits.append(f"{rel}: the file name matches {pat}")
        text = path.read_text(encoding="utf-8")
        lower = text.lower()
        for pat in ID_PATTERNS:
            for m in re.finditer(pat, text):
                hits.append(f"{rel}: {m.group(0)!r}")
        for word in WORDS:
            if word in lower:
                hits.append(f"{rel}: {word!r}")
        for name in names:
            if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text):
                hits.append(f"{rel}: the slot or defect name {name!r}")
        if path.name == "prompt.md":
            for num in _numbers(text):
                if num in values:
                    hits.append(f"{rel}: the defect value {num:g} in the prompt")
        if path.suffix == ".json":
            doc = json.loads(text)
            for key in ("protected_feature_ranges", "relations"):
                for num in _numbers(json.dumps(doc.get(key))):
                    if num in values:
                        hits.append(f"{rel}: the defect value {num:g} in {key}")
    return hits


class AcceptanceError(RuntimeError):
    """A clean scene is not a valid root under its final GoalSpec: the package is refused."""


def _catalogue_for(scene: SceneSpec, root: Path) -> Catalogue:
    paths = sorted((root / "catalogue").glob("*/catalogue.json")) + sorted(
        (root / "fixtures/v2/catalogues").glob("*.json")
    )
    for path in paths:
        cat = Catalogue.model_validate_json(path.read_bytes())
        if cat.sha256() == scene.template_ref.catalogue_sha256:
            return cat
    raise AcceptanceError(f"no catalogue with sha256 {scene.template_ref.catalogue_sha256}")


def motion_problems(
    goal: GoalSpec,
    scene: SceneSpec,
    catalogue: Catalogue,
    clean_scene: str,
    runs: Sequence[Path] = (),
) -> list[str]:
    """Why the clean scene does not do its own task in motion (``scripts/stage3_clean_task_check.py``): a bound
    region not wholly inside a room; an OB-MOVE or OB-PROX subject out of reach along the spec route (L-sim); and,
    when ``runs`` holds a recorded run of the clean scene, any obligation failing on one of its episodes."""
    check = runpy.run_path(str(Path(__file__).with_name("stage3_clean_task_check.py")))
    out: list[str] = []
    robot = goal.robot_obligation().params
    if getattr(scene.shell, "rooms", None):
        for name, box in (("start", robot.start_region), ("goal", robot.goal_region)):
            if check["region_room"](scene, box)["room"] is None:
                out.append(f"OB-ROBOT: the {name} region is not wholly inside a room")
    for r in check["route_obligations"](goal, scene, catalogue):
        if not r["ok"]:
            out.append(
                f"{r['obligation']} {r['subject']}: {r['distance_m']} m from the spec route (limit {r['limit_m']} m)"
            )
    run = check["RUN_OF_SCENE"].get(clean_scene)
    found = next((r for r in runs if run and (r / run).is_dir()), None)
    if found is not None and run:
        for obligation, verdicts in check["episode_obligations"](
            goal, scene, catalogue, found / run
        ).items():
            if obligation == "stale":
                continue  # the run is of an earlier revision of the clean scene: the route check stands alone
            out += [
                f"{obligation.split('#')[0]} on a recorded clean episode: {v}"
                for v in verdicts
                if v.startswith("fail")
            ]
    return out


def acceptance(
    slots: dict[str, Any],
    compiled: Path,
    root: Path | None = None,
    *,
    runs: Sequence[Path] = (),
    waived: dict[str, list[str]] | None = None,
) -> dict[str, list[str]]:
    """Each slot's problems (an empty list when it passes): as a root under its final GoalSpec (static), and doing its
    own task in motion.  A motion problem whose obligation the slot's ``pending_in_motion`` names is waived, not
    refused, and listed in ``waived``: a known open item (R01's close pass waits for items 8 and 19)."""
    root = root or repo_root()
    out: dict[str, list[str]] = {}
    for slot, entry in sorted(slots.items()):
        goal = GoalSpec.model_validate_json((compiled / slot / "goal.json").read_bytes())
        scene = SceneSpec.model_validate_json((root / entry["clean_scene"]).read_bytes())
        catalogue = _catalogue_for(scene, root)
        motion = motion_problems(goal, scene, catalogue, entry["clean_scene"], runs)
        allowed = set((entry.get("pending_in_motion") or {}).get("obligations", []))
        kept = [m for m in motion if m.split()[0] not in allowed]
        if waived is not None and len(kept) < len(motion):
            waived[slot] = [m for m in motion if m.split()[0] in allowed]
        out[slot] = root_problems(goal, scene, catalogue) + kept
    return out


def _changes(previous: Path, tid: str, prompt: str, goal: dict[str, Any]) -> list[str] | None:
    """The task's prompt change and its GoalSpec changes against the previous package (None when nothing changed)."""
    from scenelab.runs_v2.goal_compiler import SYSTEM_FIELDS

    diff = runpy.run_path(str(Path(__file__).with_name("stage3_goal_diff.py")))
    old_dir = previous / "tasks" / tid
    old_prompt = (old_dir / "prompt.md").read_text(encoding="utf-8").strip()
    old_goal = json.loads((old_dir / "goalspec.json").read_text(encoding="utf-8"))
    lines: list[str] = []
    if old_prompt != prompt.strip():
        lines += ["**Prompt**", "", f"- before: {old_prompt}", f"- now: {prompt.strip()}", ""]
    strip = {k: v for k, v in goal.items() if k not in SYSTEM_FIELDS}
    sections = diff["section_diff"](
        strip, {k: v for k, v in old_goal.items() if k not in SYSTEM_FIELDS}
    )
    if sections:
        lines += ["**GoalSpec** (now against before)", ""]
        for k, v in sections.items():
            text = json.dumps(v, sort_keys=True)
            for a, b in (
                ('"only_compiled"', '"only_now"'),
                ('"only_hand_written"', '"only_before"'),
                ('"compiled"', '"now"'),
                ('"hand_written"', '"before"'),
            ):
                text = text.replace(a, b)
            lines.append(f"- `{k}`: `{text}`")
        lines.append("")
    if lines:
        changed = (["prompt"] if old_prompt != prompt.strip() else []) + list(sections)
        lines.insert(0, f"<!-- sections: {', '.join(changed)} -->")
    return lines or None


def build(
    prompts: Path,
    compiled: Path,
    package: Path,
    map_path: Path,
    seed: int,
    previous: Path | None = None,
    version: int = 1,
    runs: Sequence[Path] = (),
) -> dict[str, str]:
    slots = json.loads(prompts.read_text(encoding="utf-8"))["slots"]
    waived: dict[str, list[str]] = {}
    failing = {k: v for k, v in acceptance(slots, compiled, runs=runs, waived=waived).items() if v}
    if failing:
        raise AcceptanceError(
            f"{len(failing)} of {len(slots)} clean scenes are not valid roots under their GoalSpecs or do not do "
            f"their own tasks in motion: {failing}"
        )
    order = sorted(slots)
    random.Random(seed).shuffle(order)
    mapping: dict[str, str] = {}
    changed: dict[str, list[str] | None] = {}
    (package / "tasks").mkdir(parents=True, exist_ok=False)
    for n, slot in enumerate(order, start=1):
        tid = f"T-A{n:02d}"
        mapping[tid] = slot
        goal = compiled / slot / "goal.json"
        out = package / "tasks" / tid
        out.mkdir()
        (out / "prompt.md").write_text(slots[slot]["prompt"].strip() + "\n", encoding="utf-8")
        doc = json.loads(goal.read_text(encoding="utf-8"))
        (out / "goalspec.json").write_text(
            json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        if previous is not None:
            changed[tid] = _changes(previous, tid, slots[slot]["prompt"], doc)
            if changed[tid]:
                (out / "changes.md").write_text(
                    "\n".join(
                        [f"# {tid}: changes since the last review", "", *(changed[tid] or [])]
                    ),
                    encoding="utf-8",
                )
    readme = README.replace(
        "(DRAFT for the operator's review)", f"(version {version}, DRAFT for the operator's review)"
    )
    if previous is not None:
        readme += README_REVISIONS[version].format(version=version)
        index = [
            f"# Changes in version {version}",
            "",
            "| Task | Changed | What changed |",
            "|---|---|---|",
        ]
        for tid, c in changed.items():
            what = c[0].removeprefix("<!-- sections: ").removesuffix(" -->") if c else ""
            index.append(f"| {tid} | {'yes: see its changes.md' if c else 'no'} | {what} |")
        (package / "CHANGES.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    (package / "README.md").write_text(readme, encoding="utf-8")
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(
        json.dumps(
            {
                "status": "DRAFT, E2's side of the firewall: never forwarded to RB",
                "seed": seed,
                "package": package.as_posix(),
                "neutral_id_to_slot": mapping,
                "version": version,
                "acceptance_waived_in_motion": waived,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    b = sub.add_parser("build")
    b.add_argument("--prompts", type=Path, required=True)
    b.add_argument("--compiled", type=Path, required=True)
    b.add_argument("--package", type=Path, required=True)
    b.add_argument("--map", type=Path, required=True)
    b.add_argument("--seed", type=int, required=True)
    b.add_argument(
        "--previous", type=Path, help="the package RB last reviewed: write the change log"
    )
    b.add_argument("--version", type=int, default=1)
    b.add_argument(
        "--runs",
        type=Path,
        action="append",
        default=[],
        help="a re-validation root of recorded clean episodes (repeatable)",
    )
    c = sub.add_parser("check")
    c.add_argument("--package", type=Path, required=True)
    c.add_argument("--defects", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.mode == "build":
        try:
            mapping = build(
                args.prompts,
                args.compiled,
                args.package,
                args.map,
                args.seed,
                previous=args.previous,
                version=args.version,
                runs=args.runs,
            )
        except AcceptanceError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(
            json.dumps(
                {"tasks": len(mapping), "valid_roots": len(mapping), "package": str(args.package)}
            )
        )
        return 0
    hits = check(args.package, json.loads(args.defects.read_text(encoding="utf-8")))
    print(json.dumps({"package": str(args.package), "forbidden": hits, "ok": not hits}, indent=2))
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
