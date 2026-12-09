"""The apartment's seeded-defect fixtures and their clean controls, bound to the draft reference apartment and its variants (S3-B33).

E1's injector (``scenelab.verify_v2.defects``, S3-B13) turns a library entry of 05 section 9.2 and a binding into a seeded root and its one-field control; the development fixtures under
``fixtures/v2/defects/`` bind them to the canonical development scenes. This script binds the same tasks to the DRAFT reference apartment
(``catalogue/apartment_v1/reference``, the baked catalogue ``apartment_v1_draft``) and to the reference variants of ``scripts/stage3_apartment_variants.py``, and writes

    fixtures/v2/apartment_v1/defects/<task_id>/{seeded_root.json, control.json}
    fixtures/v2/apartment_v1/defects/manifest.json

The injector, the library and the lintability check are E1's, used as they are. Nothing here is frozen: the fixtures derive from the draft layout, so each manifest entry records the reference it was
bound to (its spec and catalogue hashes) and the parts that move when the layout and the catalogue freeze (W4, G1c); regenerating after the freeze rewrites them.
Held-out classes (D11, D12: ``validation-`` task ids) are generated but never run before the end of the validation work, and never used to tune anything.

    uv run --frozen python scripts/stage3_apartment_defects.py            # write
    uv run --frozen python scripts/stage3_apartment_defects.py --check    # fail if stale
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.verify_v2.defects import (
    HELD_OUT_CLASSES,
    LIBRARY,
    DefectTask,
    Injection,
    fixture_manifest,
    inject,
    is_held_out,
)

REFERENCE = Path("catalogue/apartment_v1/reference/scene.json")
CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")
VARIANTS = Path("fixtures/v2/apartment_v1/variants")
OUT = Path("fixtures/v2/apartment_v1/defects")

# The gates of the test_profile registry that a library entry's detecting metric maps to. The capture-based ones (rendered shadows, exposure) need the probe streams (S3-B30)
# and are listed so that the validation table says which rows cannot be evaluated yet. LPI is not one of them: it is a transform check on the logged light poses (05 sections 11.2
# and 9.7, "validated by fixtures only"), the registry's H.dyn_light_pose.
DETECTING_GATES: dict[str, list[str]] = {
    "DM1a": ["H.dyn_shadow_presence"],
    "DM2a": ["H.dyn_robot_penetration"],
    "DM2b": ["H.dyn_limb_penetration"],
    "DM3": ["H.dyn_blocked_at_start", "H.dyn_stuck", "H.dyn_arrival"],
    "DM4a": ["H.dyn_foot_skating"],  # soft (DEC-42); RR5's detector since DEC-59
    "DM4b": ["H.dyn_foot_penetration"],
    "DM5": ["H.dyn_tipover"],
    "LPI": ["H.dyn_light_pose"],
    # the static set of 05 section 10.2 includes the named EditMode tests, which fail on a spec that breaks their rule (S3-B31)
    "static": ["H.static_penetration", "H.support", "H.dyn_blocked_at_start", "H.editmode_tests"],
    "exposure": ["H.exposure_window"],
    # the required-view gate (DEC-57, operator item 5): measured on the canonical label masks, not the probe streams
    "views": ["H.required_views"],
}
CAPTURE_BASED = {"DM1a", "exposure"}

# (task id, defect id, reference scene (relative to the repository; a variant's scene.json for the variants), bindings, task values)
TASKS: list[dict[str, Any]] = [
    {
        "task_id": "apt-d3",
        "defect_id": "D3",
        "reference": "reference",
        "bindings": {"robot": "jackal_0"},
    },
    {
        "task_id": "apt-d6",
        "defect_id": "D6",
        "reference": "cart_parks",
        "bindings": {"cart": "cart_01"},
    },
    {
        "task_id": "apt-d14",
        "defect_id": "D14",
        "reference": "reference",
        "bindings": {"cart": "cart_01"},
    },
    {
        "task_id": "apt-d15",
        "defect_id": "D15",
        "reference": "reference",
        "bindings": {"opening": "door_living"},
    },
    # apt-d16 is retired (DEC-56, 26 Oct): D1, D16 and D17 are validated in the yard, where DM1a measures; the
    # reference apartment's floor lies in wall shadow at its 30 degree sun, so the row would read unmeasured.
    {
        "task_id": "apt-cal1",
        "defect_id": "CAL1",
        "reference": "reference",
        "bindings": {"opening": "door_living"},
    },
    {
        "task_id": "apt-cal2",
        "defect_id": "CAL2",
        "reference": "reference",
        "bindings": {"prop": "coffee_table_01"},
    },
    {
        "task_id": "apt-cal3",
        "defect_id": "CAL3",
        "reference": "reference",
        "bindings": {"robot": "jackal_0"},
        "task_defect": {
            "x": 2.2,
            "y": 0.0,
            "z": 0.85,
        },  # inside the cleaning cart's box at its start pose
        "task_control": {"x": 1.0, "y": 0.0, "z": 1.5},  # the reference's own spawn
    },
    {"task_id": "apt-cal4", "defect_id": "CAL4", "reference": "reference", "bindings": {}},
    # CAL5 (operator item 5, proposed): the hall-living door's head at 1.0 m, the Jackal's route unchanged (its NavMesh agent is
    # 0.3 m tall); doorway_fixed's rays cross the doorway at about 1.2 to 1.3 m, so the wall above the head hides its region.
    {
        "task_id": "apt-cal5",
        "defect_id": "CAL5",
        "reference": "reference",
        "bindings": {"opening": "door_living"},
    },
    # Tasks that need a reference variant (scripts/stage3_apartment_variants.py): a ramp on the Jackal's run (D10a, D10b), the hinged store door on its route (D4).
    {
        "task_id": "apt-d4",
        "defect_id": "D4",
        "reference": "store_route",
        "bindings": {"door": "door_store_leaf"},
    },
    {
        "task_id": "apt-d9",
        "defect_id": "D9",
        "reference": "humanoid",
        "bindings": {"robot": "hum_0"},
    },
    {
        # DEC-51 (23 Oct): D7 dropped, FB11, R01 -> RR5 (05 section 9.5): the humanoid at the run blend's midpoint past the
        # armchair at r_h + 0.05 m
        "task_id": "apt-rr5",
        "defect_id": "RR5",
        "reserve": "RR5",
        "reference": "humanoid_pass",
        "bindings": {"robot": "hum_0"},
    },
    {
        "task_id": "apt-d10a",
        "defect_id": "D10a",
        "reference": "ramp20",
        "bindings": {"robot": "jackal_0"},
    },
    {
        "task_id": "apt-d10b",
        "defect_id": "D10b",
        "reference": "ramp15",
        "bindings": {"robot": "jackal_0"},
    },
    # Held-out classes: generated, never run before the end, never used to tune (05 section 8.4).
    {
        "task_id": "validation-d12b-apt",
        "defect_id": "D12b",
        "reference": "reference",
        "bindings": {"threshold": "thr_living"},
    },
]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reference_path(name: str, reference: Path = REFERENCE, variants: Path = VARIANTS) -> Path:
    return reference if name == "reference" else variants / name / "scene.json"


FREEZE_NOTES: list[str] = [
    "the layout hash (the reference's spec_sha256) and the catalogue hash (apartment_v1_draft)",
    "door widths and the door leaf asset (defs.door.width_m), 1.2 m since DEC-49 (1.0 m by DEC-40 before)",
    "entity ids, poses and routes of the draft reference",
]


def build(
    root: Path,
    *,
    tasks: list[dict[str, Any]] | None = None,
    reference_scene: Path = REFERENCE,
    catalogue_path: Path = CATALOGUE,
    variants: Path = VARIANTS,
    out: Path = OUT,
    freeze_notes: list[str] | None = None,
) -> tuple[dict[Path, bytes], list[Injection]]:
    """The fixtures and their manifest; another family (the yard, ``scripts/stage3_yard_defects.py``) passes its own tasks and paths."""
    catalogue_bytes = (root / catalogue_path).read_bytes()
    catalogue = Catalogue.model_validate(loads_strict(catalogue_bytes))
    files: dict[Path, bytes] = {}
    injections: list[Injection] = []
    extra: dict[str, dict[str, Any]] = {}
    for task in TASKS if tasks is None else tasks:
        scene_path = reference_path(task["reference"], reference_scene, variants)
        scene_bytes = (root / scene_path).read_bytes()
        reference = SceneSpec.model_validate(loads_strict(scene_bytes))
        defect_task = DefectTask(
            task_id=task["task_id"],
            defect_id=task["defect_id"],
            reference=str(scene_path),
            bindings=task["bindings"],
            task_defect=task.get("task_defect"),
            task_control=task.get("task_control"),
        )
        injection = inject(defect_task, reference, catalogue)
        injections.append(injection)
        for name, data in injection.files().items():
            files[root / out / task["task_id"] / name] = data
        entry = LIBRARY[task["defect_id"]]
        gates = DETECTING_GATES[entry.detecting_gate]
        extra[task["task_id"]] = {
            "defect_id": task["defect_id"],
            "reference": task["reference"],
            "reference_scene": str(scene_path),
            "reference_scene_sha256": _sha(scene_bytes),
            "catalogue_sha256": catalogue.sha256(),
            "detecting_metric": entry.detecting_gate,
            "detecting_gates": gates,
            "needs_probe_streams": entry.detecting_gate in CAPTURE_BASED,
            "held_out": is_held_out(task["defect_id"]),
            **({"reserve": task["reserve"]} if task.get("reserve") else {}),
            **({"premise_not_met": task["premise_not_met"]} if task.get("premise_not_met") else {}),
            **({"blocked": task["blocked"]} if task.get("blocked") else {}),
            "depends_on_the_freeze": list(FREEZE_NOTES if freeze_notes is None else freeze_notes),
        }
    manifest = fixture_manifest(injections)
    manifest["held_out_classes"] = sorted(HELD_OUT_CLASSES)
    manifest["bound_to"] = {
        "catalogue": str(catalogue_path),
        "catalogue_id": catalogue.catalogue_id,
        "catalogue_sha256": catalogue.sha256(),
    }
    for task_id, details in extra.items():
        manifest["fixtures"][task_id].update(details)
    files[root / out / "manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode()
    return files, injections


def main(argv: list[str] | None = None, **family: Any) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if a fixture is stale")
    args = parser.parse_args(argv)
    root = repo_root()
    files, injections = build(root, **family)
    bad = [i.task_id for i in injections if i.lintability.startswith("mismatch")]
    if bad:
        print(f"lintability mismatch: {bad}", file=sys.stderr)
        return 1
    stale = []
    for path, data in files.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(str(path.relative_to(root)))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if stale:
        print("stale fixtures:\n  " + "\n  ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
