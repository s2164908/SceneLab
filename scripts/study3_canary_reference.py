"""The active canary's FloorPlan1 comparison layout (``templates_v2.ithor_scene``; DEC-55): read from the one approved
source file, outside git, and committed as ``docs/stage3/study3/canary_reference_floorplan1.json``.

    uv run --frozen python scripts/study3_canary_reference.py build   # on the worker, where the source is
    uv run --frozen python scripts/study3_canary_reference.py check   # exit 1 on any problem

``build`` verifies the source's size and SHA-256 against ``ithor_scene.SOURCE`` before reading it (as YAML text only),
then writes the layout.  ``check`` verifies the committed layout's provenance and, where the source is present,
rebuilds it and compares byte for byte (in CI the source is absent and only the provenance is checked).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.paths import repo_root
from scenelab.templates_v2.ithor_scene import SOURCE, comparison_layout, read_scene

REPO: Final = repo_root()
SOURCE_PATH: Final = Path(
    "/data/scenelab-assets/templates/ithor-floorplan1/FloorPlan1_physics.unity"
)
LAYOUT: Final = REPO / "docs" / "stage3" / "study3" / "canary_reference_floorplan1.json"
CATALOGUE: Final = REPO / "catalogue" / "apartment_v1" / "catalogue.json"


def source_problems(path: Path) -> list[str]:
    data = path.read_bytes()
    out = []
    if len(data) != SOURCE["bytes"]:
        out.append(f"{path}: {len(data)} bytes, not {SOURCE['bytes']}")
    if hashlib.sha256(data).hexdigest() != SOURCE["sha256"]:
        out.append(f"{path}: SHA-256 is not the approved file's")
    return out


def layout_bytes(path: Path) -> bytes:
    catalogue = Catalogue.model_validate_json(CATALOGUE.read_bytes())
    doc: dict[str, Any] = comparison_layout(read_scene(path.read_text(encoding="utf-8")), catalogue)
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode()


def check(path: Path) -> list[str]:
    if not LAYOUT.is_file():
        return [f"no {LAYOUT.relative_to(REPO)}: run build where the source is"]
    committed = json.loads(LAYOUT.read_text(encoding="utf-8"))
    problems = (
        []
        if committed.get("source") == SOURCE
        else ["the layout's source is not the approved file"]
    )
    if path.is_file():
        problems += source_problems(path)
        if not problems and LAYOUT.read_bytes() != layout_bytes(path):
            problems.append(f"{LAYOUT.relative_to(REPO)} is stale: run build")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("build", "check"))
    parser.add_argument("--source", type=Path, default=SOURCE_PATH)
    args = parser.parse_args(argv)
    if args.action == "build":
        problems = source_problems(args.source)
        if problems:
            print(json.dumps({"refused": problems}, indent=1))
            return 1
        LAYOUT.write_bytes(layout_bytes(args.source))
        print(json.dumps({"written": str(LAYOUT.relative_to(REPO))}))
        return 0
    problems = check(args.source)
    print(json.dumps({"problems": problems, "source_present": args.source.is_file()}, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
