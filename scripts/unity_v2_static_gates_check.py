"""Compare a Unity build's static gates with the Python pre-check for the same spec (S3-B28 slice 2).

The v2 builder runs ``StaticGates`` on the bodies it built at the end of P5 and writes ``static_findings`` (code, pointer), ``builder_placement_mismatches`` and
``static_bodies_checked`` into ``build_phases.json`` (``docs/unity_io_contract_v2.md`` section 11). This reads a suite run's ``build_phases.json`` and
computes ``scenelab.contracts.v2.precheck.precheck_errors`` on the spec and catalogue the run was given: they must agree, and the builder must have placed every body
where the spec says.

    uv run --frozen python scripts/unity_v2_static_gates_check.py --run var/unity-v2/apt-r1 --spec SPEC.json --catalogue CATALOGUE.json [--out report.json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import SceneSpec


def unity_gates(phases: dict[str, Any]) -> dict[str, Any]:
    """The P5 record's static gate values of a ``build_phases.json``."""
    for phase in phases["phases"]:
        if phase.get("phase") == "P5":
            values = phase.get("values", {})
            if "static_findings" not in values:
                raise ValueError(
                    "the build ran no static gates (no catalogue, or a build before S3-B28 slice 2)"
                )
            return {
                "findings": sorted((f["code"], f["pointer"]) for f in values["static_findings"]),
                "mismatches": values["builder_placement_mismatches"],
                "bodies": phase.get("counts", {}).get("static_bodies_checked", 0),
            }
    raise ValueError("no P5 phase in build_phases.json")


def compare(phases: dict[str, Any], spec: SceneSpec, catalogue: Catalogue) -> dict[str, Any]:
    unity = unity_gates(phases)
    python = sorted((e.code, e.pointer) for e in precheck_errors(spec, catalogue))
    return {
        "bodies_checked": unity["bodies"],
        "builder_placement_mismatches": unity["mismatches"],
        "unity_findings": [list(f) for f in unity["findings"]],
        "python_findings": [list(f) for f in python],
        "agree": unity["findings"] == python and unity["mismatches"] == 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--run", type=Path, required=True, help="a suite run directory (holds build_phases.json)"
    )
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    phases = json.loads((args.run / "build_phases.json").read_text(encoding="utf-8"))
    spec = SceneSpec.model_validate_json(args.spec.read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    report = compare(phases, spec, catalogue)
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0 if report["agree"] else 1


if __name__ == "__main__":
    sys.exit(main())
