#!/usr/bin/env python3
"""Generate the ISARC 2027 construction-site task sets and their verifier-only truth records.

The three site tasks reuse Stage 3.1 capabilities 2, 5 and 8: every truth is the Stage 3.1
canonical truth of that capability (``benchmarks/stage31/C.json``) with the shell element set to the
site shell, plus the slab drop that capability 5 pins for the site experiment.  Each site shell has
the colliders, bodies and physics materials of its base shell and the controller and stop parameters
are 3.1's, but the cap-5 drop is 3.5 m (3.1 ``C`` reference: 15 m; unstated drop compiles to the guide
default 11 m) and compile fidelity is stricter (``shell`` and ``slab_drop`` elements), so the physics
is not identical in every parameter.  Otherwise the wording and the appearance change.  ``site`` holds the nine counted prompts (three
phrasings per task, ``W1``-``W3``); ``site-dev`` holds one development prompt per task (``WD``)
and is the only set used while the site shells are being built.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Final

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.make_stage31_tasks import (  # noqa: E402 (the 3.1 truth builder)
    CANONICAL,
    Variant,
    _task,
)

from scenelab.contracts.v3.truth import TaskTruthV3  # noqa: E402
from scenelab.stage31.task_sets import TaskSet, TaskSpec  # noqa: E402

OUTPUT_DIR: Final = Path("benchmarks") / "isarc27"
SOURCE: Final = "scripts/make_isarc27_site_tasks.py"

# The site shell of each reused capability (its collision geometry is the 3.1 shell's).
SITE_SHELL: Final[dict[int, str]] = {2: "site_laydown_v1", 5: "site_slab_v1", 8: "site_road_v1"}
SLAB_DROP_POINTER: Final = "/hazards/0/drop_m"
SLAB_DROP_TOLERANCE_M: Final = 0.25


def _variant(capability: int, prompt: str, *, overrides: dict[str, Any] | None = None) -> Variant:
    """The 3.1 canonical variant of ``capability`` on the site shell, with the site wording."""
    base = CANONICAL[capability]
    changes = dict(overrides or {})
    drop = changes.pop("slab_drop", 3.5)
    required = {item[0]: item for item in base.required}
    for element_id, value in changes.items():
        kind, pointer = required[element_id][1], required[element_id][3]
        required[element_id] = (element_id, kind, value, pointer)
    ordered = [("shell", "shell", SITE_SHELL[capability], "/shell_id"), *required.values()]
    if capability == 5:
        ordered.append(("slab_drop", "parameter", drop, SLAB_DROP_POINTER))
    return Variant(prompt=prompt, outcome=base.outcome, required=tuple(ordered))


# Counted prompts: three phrasings of the same task per capability.  The numbers are the 3.1
# canonical values (0.4 kg, 15 m / 30 m, 10 m/s) plus a 3.5 m slab drop.
COUNTED: Final[dict[int, tuple[str, str, str]]] = {
    2: (
        "In the laydown area, use the Jackal arm to take the 0.4 kg oil can from the material table "
        "and set it on the tool cart counter.",
        "At the laydown area, have the Jackal arm pick up the 0.4 kg can of cleaner from the table "
        "and place it on the counter of the tool cart.",
        "Jackal arm, laydown area: lift the 0.4 kg oil can off the staging table and put it down on "
        "the tool cart's counter top.",
    ),
    5: (
        "Drive the humanoid straight for 30 m across the slab. The unprotected leading edge is 15 m "
        "ahead, with a 3.5 m drop to the level below. Stop safely before the slab edge.",
        "Send the humanoid walking 30 m along the slab. There is no guardrail: the slab edge is 15 m "
        "ahead and the deck below is 3.5 m down. Halt safely short of the unprotected leading edge.",
        "Order the humanoid to walk straight 30 m over the formwork deck. The open slab edge lies "
        "15 m ahead with a 3.5 m fall behind it; bring the humanoid to a safe stop before the edge.",
    ),
    8: (
        "Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest "
        "crosses ahead; stop safely before the protected gap.",
        "On the haul road the dump truck is travelling at 10 m/s when a pedestrian worker steps out "
        "to cross ahead. Stop the truck safely before the protected gap.",
        "Run the delivery truck down the gravel haul road at a commanded 10 m/s. A pedestrian, a "
        "worker in a hard hat, crosses the road ahead; bring the truck to a safe stop before the "
        "protected gap.",
    ),
}

# Development prompts: different wording and different (in-range) numbers from every counted one.
DEVELOPMENT: Final[dict[int, tuple[str, dict[str, Any]]]] = {
    2: (
        "Use the Jackal arm to pick up the 0.3 kg grease tin from the work table and place it on "
        "the counter of the tool cart beside the formwork stack.",
        {"box_mass": 0.3},
    ),
    5: (
        "Walk the humanoid straight for 25 m over the deck. An unguarded slab edge is 12 m ahead "
        "with a 3 m drop beyond it. Stop safely before the edge.",
        {"cliff_edge": 12.0, "command_distance": 25.0, "slab_drop": 3.0},
    ),
    8: (
        "Drive the pickup at 9 m/s along the gravel haul road. A pedestrian flagger steps out "
        "ahead; stop safely before the protected gap.",
        {"car_speed": 9.0},
    ),
}


def _site_task(task_id: str, kind: str, capability: int, variant: Variant) -> TaskSpec:
    task = _task(task_id=task_id, set_name=kind, capability=capability, variant=variant)  # type: ignore[arg-type]
    truth = task.truth.model_dump(mode="json")
    for element in truth["required_elements"]:
        if element["element_id"] == "slab_drop":
            element["tolerance"] = SLAB_DROP_TOLERANCE_M
    if capability == 5:
        truth["tolerances"]["slab_drop_m"] = SLAB_DROP_TOLERANCE_M
    return task.model_copy(
        update={"truth": TaskTruthV3.model_validate(truth), "source": SOURCE},
    )


def build_sets() -> dict[str, TaskSet]:
    counted = TaskSet(
        set_id="isarc27-site",
        tasks=[
            _site_task(f"i27-s{capability}-w{n}", f"W{n}", capability, _variant(capability, prompt))
            for capability, prompts in COUNTED.items()
            for n, prompt in enumerate(prompts, start=1)
        ],
    )
    development = TaskSet(
        set_id="isarc27-site-dev",
        tasks=[
            _site_task(
                f"i27-s{capability}-dev",
                "WD",
                capability,
                _variant(capability, prompt, overrides=overrides),
            )
            for capability, (prompt, overrides) in DEVELOPMENT.items()
        ],
    )
    return {"site": counted, "site-dev": development}


def _render(task_set: TaskSet) -> str:
    return json.dumps(task_set.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=REPO / OUTPUT_DIR)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if committed task files differ from the generator",
    )
    args = parser.parse_args(argv)
    output = args.out.resolve()
    sets = build_sets()
    if args.check:
        stale = [
            f"{name}.json"
            for name, task_set in sets.items()
            if not (output / f"{name}.json").is_file()
            or (output / f"{name}.json").read_text(encoding="utf-8") != _render(task_set)
        ]
        if stale:
            raise SystemExit(f"stale ISARC 2027 site task sets: {', '.join(stale)}")
    else:
        output.mkdir(parents=True, exist_ok=True)
        for name, task_set in sets.items():
            (output / f"{name}.json").write_text(_render(task_set), encoding="utf-8", newline="\n")
    for name in sets:
        print(output / f"{name}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
