"""Write (or ``--check``) the seeded-defect development fixtures under ``fixtures/v2/defects/``.

Each task binds a 05 §9.2 library entry to one of the canonical v2 scenes and writes the seeded
root and its one-field control as canonical bytes, plus ``manifest.json`` with their hashes and
lintability labels.  These are development fixtures that exercise the injector (S3-B13); the Track R
fixtures are the same tasks bound to E2's clean references once they exist (S3-B33, S3-B34), and
regenerate the same way.  The task list is the fixtures' source: edit it, not the JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import fixtures_dir
from scenelab.verify_v2.defects import (
    HELD_OUT_CLASSES,
    DefectTask,
    Injection,
    fixture_manifest,
    inject,
    is_held_out,
)

APT = "scenes/apartment_canonical.json"
YARD = "scenes/street_yard_canonical.json"
CATALOGUE = {APT: "catalogues/apartment_dev.json", YARD: "catalogues/street_yard_dev.json"}

TASKS: list[DefectTask] = [
    DefectTask(task_id="dev-d2-yard", defect_id="D2", reference=YARD),
    DefectTask(
        task_id="dev-d3-apartment", defect_id="D3", reference=APT, bindings={"robot": "jackal_0"}
    ),
    DefectTask(
        task_id="dev-d4-apartment", defect_id="D4", reference=APT, bindings={"door": "door_01"}
    ),
    DefectTask(
        task_id="dev-d6-apartment", defect_id="D6", reference=APT, bindings={"cart": "cart_01"}
    ),
    DefectTask(task_id="dev-d9-yard", defect_id="D9", reference=YARD, bindings={"robot": "hum_0"}),
    DefectTask(
        task_id="dev-d10a-apartment",
        defect_id="D10a",
        reference=APT,
        bindings={"robot": "jackal_0"},
    ),
    DefectTask(
        task_id="dev-d10b-apartment",
        defect_id="D10b",
        reference=APT,
        bindings={"robot": "jackal_0"},
    ),
    DefectTask(
        task_id="validation-d12a-yard",
        defect_id="D12a",
        reference=YARD,
        bindings={"curb": "curb_1"},
    ),
    DefectTask(
        task_id="validation-d12b-apartment",
        defect_id="D12b",
        reference=APT,
        bindings={"threshold": "thr_kitchen"},
    ),
    DefectTask(
        task_id="dev-d14-apartment", defect_id="D14", reference=APT, bindings={"cart": "cart_01"}
    ),
    DefectTask(
        task_id="dev-d15-apartment",
        defect_id="D15",
        reference=APT,
        bindings={"opening": "door_kitchen"},
    ),
    DefectTask(
        task_id="dev-d16-apartment", defect_id="D16", reference=APT, bindings={"cart": "cart_01"}
    ),
    DefectTask(
        task_id="dev-cal2-apartment", defect_id="CAL2", reference=APT, bindings={"prop": "chair_01"}
    ),
    DefectTask(
        task_id="dev-cal3-apartment",
        defect_id="CAL3",
        reference=APT,
        bindings={"robot": "jackal_0"},
        task_defect={"x": 2.2, "y": 0.0, "z": 1.1},  # inside the cleaning cart's box
        task_control={"x": 1.0, "y": 0.0, "z": 1.5},
    ),
    DefectTask(task_id="dev-cal4-apartment", defect_id="CAL4", reference=APT),
]


def build() -> tuple[dict[Path, bytes], list[Injection]]:
    root = fixtures_dir() / "v2"
    out: dict[Path, bytes] = {}
    injections = []
    for task in TASKS:
        reference = SceneSpec.model_validate(loads_strict((root / task.reference).read_bytes()))
        catalogue = Catalogue.model_validate(
            loads_strict((root / CATALOGUE[task.reference]).read_bytes())
        )
        inj = inject(task, reference, catalogue)
        injections.append(inj)
        for name, data in inj.files().items():
            out[root / "defects" / task.task_id / name] = data
    manifest = fixture_manifest(injections)
    manifest["held_out_classes"] = sorted(HELD_OUT_CLASSES)
    manifest["tasks"] = [
        t.model_dump(mode="json") | {"held_out": is_held_out(t.defect_id)} for t in TASKS
    ]
    out[root / "defects" / "manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode()
    return out, injections


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a fixture is stale")
    args = parser.parse_args(argv)
    files, injections = build()
    bad = [i.task_id for i in injections if i.lintability.startswith("mismatch")]
    if bad:
        print(f"lintability mismatch: {bad}", file=sys.stderr)
        return 1
    stale = []
    for path, data in files.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(str(path))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if stale:
        print("stale fixtures:\n  " + "\n  ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
