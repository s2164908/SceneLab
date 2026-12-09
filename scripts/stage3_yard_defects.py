"""The draft reference yard's seeded-defect fixtures (S3-B34): E1's injector bound to the yard reference and its variants.

The machinery is the apartment's (``scripts/stage3_apartment_defects.py``: ``scenelab.verify_v2.defects.inject`` writes
``fixtures/v2/street_yard_v1/defects/<task>/{seeded_root,control}.json`` and ``manifest.json``); only the tasks are the yard's: the
outdoor rows of 05 section 9.2 the draft reference can host. D3 (the sun parented to the robot) on the reference and D14 (reserve RR4, the sun attached
to a moving object: the pedestrian, on the ``pedturn`` variant where it turns), D10a and D10b on the ramp variants
(``scripts/stage3_yard_variants.py``), D2 (the URP shadow distance cut to 8 m while the robot drives out to 14 m from ``yard_fixed``),
whose detecting metric DM1a waits for its calibration, and the held-out D12a (a 0.12 m curb), generated and never run before the end.

    uv run --frozen python scripts/stage3_yard_defects.py            # write
    uv run --frozen python scripts/stage3_yard_defects.py --check    # fail if stale
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

REFERENCE = Path("catalogue/street_yard_v1/reference/scene.json")
CATALOGUE = Path("catalogue/street_yard_v1/catalogue.json")
VARIANTS = Path("fixtures/v2/street_yard_v1/variants")
OUT = Path("fixtures/v2/street_yard_v1/defects")
FREEZE_NOTES = [
    "the layout hash (the reference's spec_sha256) and the catalogue hash (street_yard_v1_draft)",
    "the kit import scales and the 4 m tile size of catalogue/street_yard_v1/defs.json",
    "entity ids, poses and routes of the draft reference yard (frozen at G2b)",
]

# Why the humanoid yard rows (R13's D6, reserves RR3 and RR7) are blocked; the table and the README say it.
HUMANOID_HOST_BLOCKED = (
    "the humanoid yard host's clean control (var-humanoid, A02 at 1.2 m/s on the reference route) fails two hard gates "
    "on 3 of 3 perturbed seeds: H.dyn_foot_penetration (DM4b) 0.065 m where a foot crosses curb_east and 0.024 m at "
    "curb_west (limit 0.02; A02 has no foot IK), and H.foot_floor_contact 0.02135 m (A02's idle foot; 0.01953 m in the "
    "apartment; limit 0.02); its DM4a is about 0.56 against 0.19 to 0.23 at 2.0 m/s (the manager's decision of 22 Oct: "
    "blocked, to the operator; no tuning, no route change)"
)

TASKS: list[dict[str, Any]] = [
    {
        "task_id": "yard-d3",
        "defect_id": "D3",
        "reference": "reference",
        "bindings": {"robot": "jackal_0"},
    },
    {
        "task_id": "yard-d14",
        "defect_id": "D14",
        "reference": "pedturn",
        "bindings": {"cart": "pedestrian_01"},
    },
    {"task_id": "yard-d2", "defect_id": "D2", "reference": "reference", "bindings": {}},
    # CAL4 in the yard (operator item 5, proposed): the exposure window's seeded case, which the yard lacked
    {"task_id": "yard-cal4", "defect_id": "CAL4", "reference": "reference", "bindings": {}},
    {
        "task_id": "yard-d16",
        "defect_id": "D16",
        "reference": "pedshade",
        "bindings": {"cart": "pedestrian_01"},
    },
    {
        "task_id": "yard-d10a",
        "defect_id": "D10a",
        "reference": "ramp20",
        "bindings": {"robot": "jackal_0"},
    },
    {
        "task_id": "yard-d10b",
        "defect_id": "D10b",
        "reference": "ramp15",
        "bindings": {"robot": "jackal_0"},
    },
    # Reserves (05 section 9.5): E1's library has no reserve ids, so each reserve is bound to the library entry whose mechanism it is,
    # and the task says which reserve it is.
    {
        "task_id": "yard-rr1",
        "defect_id": "D4",
        "reserve": "RR1",
        "reference": "gate",
        "bindings": {"door": "gate_rr1"},
    },
    {
        "task_id": "yard-rr6",
        "defect_id": "D10b",
        "reserve": "RR6",
        "reference": "ramp10",
        "bindings": {"robot": "jackal_0"},
        # r3 (yard-val-r3, 22 Oct) found its premise not met on the d44bac3d template (the Jackal out-climbed friction 0.1
        # on the 10 degree ramp); on the DEC-47 template (5bd71117) r4 detects it on 3 of 3 seeds, so the note is gone
    },
    {
        "task_id": "yard-rr7",
        "defect_id": "D2",
        "reserve": "RR7",
        "reference": "humanoid",
        "bindings": {},
        # recorded after its runs (yard-val-r3, 22 Oct): kept as evidence, not validated
        "blocked": HUMANOID_HOST_BLOCKED,
    },
    # Held-out class: generated, never run before the end, never used to tune (05 section 8.4).
    # RR2 is D11's class (an unbaked obstacle near a turn vertex), so it is held out as D11 is (the manager's decision of 22 Oct, Q4 (a)).
    {
        "task_id": "validation-rr2-yard",
        "defect_id": "D11",
        "reserve": "RR2",
        "reference": "lamppost",
        "bindings": {"planter": "lamp_rr2"},
    },
    {
        "task_id": "validation-d12a-yard",
        "defect_id": "D12a",
        "reference": "reference",
        "bindings": {"curb": "curb_west"},
    },
]


def _apartment_defects() -> ModuleType:
    path = Path(__file__).resolve().with_name("stage3_apartment_defects.py")
    spec = importlib.util.spec_from_file_location("stage3_apartment_defects", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    return int(
        _apartment_defects().main(
            argv,
            tasks=TASKS,
            reference_scene=REFERENCE,
            catalogue_path=CATALOGUE,
            variants=VARIANTS,
            out=OUT,
            freeze_notes=FREEZE_NOTES,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
