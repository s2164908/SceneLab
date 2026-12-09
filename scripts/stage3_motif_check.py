"""Hash the owned motifs' expansions on a catalogue and check the Unity build placed every member where Python says (S3-B28).

The motifs (Row, AgainstWall, TileGrid; 03 section 5.1) are expanded by ``scenelab.contracts.v2.motifs`` (the reference) and mirrored by
``MotifExpansion.cs``. ``motif_report`` expands every motif of a scene on a catalogue and hashes each motif's members (canonical JSON of id, asset,
position and yaw, rounded to 1e-6 m) and all of them together; with a Unity build's ``hierarchy.json`` it also checks that each member exists as
``obj:<motif>/<k>`` at the expected position and heading (within 1 mm and 0.1 degrees) with the catalogue box as its collider.

    uv run --frozen python scripts/stage3_motif_check.py --scene catalogue/apartment_v1/reference/scene.json \\
        --catalogue catalogue/apartment_v1/catalogue.json [--hierarchy RUN/hierarchy.json] --out motifs.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.scene import SceneSpec

POSITION_TOL_M = 1e-3
YAW_TOL_DEG = 0.1
BOX_TOL_M = 1e-3


def _digest(rows: list[dict[str, Any]]) -> str:
    return hashlib.sha256(canonical_json_bytes(rows)).hexdigest()


def motif_report(
    spec: SceneSpec, catalogue: Catalogue, hierarchy: dict[str, Any] | None = None
) -> dict[str, Any]:
    members = expand_all(spec, catalogue)
    rows_by_motif: dict[str, list[dict[str, Any]]] = {}
    for m in members:
        rows_by_motif.setdefault(m.motif_id, []).append(
            {
                "id": m.id,
                "asset_id": m.asset_id,
                "x": round(m.x, 6),
                "y": round(m.y, 6),
                "z": round(m.z, 6),
                "yaw_deg": round(m.yaw_deg % 360.0, 6),
            }
        )
    report: dict[str, Any] = {
        "schema": "scenelab.stage3.motif_report/v1",
        "scene_id": spec.scene_id,
        "catalogue_sha256": catalogue.sha256(),
        "motifs": {
            motif_id: {
                "kind": spec.motifs[motif_id].motif,
                "members": len(rows),
                "sha256": _digest(rows),
            }
            for motif_id, rows in sorted(rows_by_motif.items())
        },
        "all_members_sha256": _digest(
            [r for _, rows in sorted(rows_by_motif.items()) for r in rows]
        ),
        "member_count": len(members),
    }
    if hierarchy is not None:
        report["parity"] = parity(
            members_rows=rows_by_motif, catalogue=catalogue, hierarchy=hierarchy
        )
    return report


def parity(
    *,
    members_rows: dict[str, list[dict[str, Any]]],
    catalogue: Catalogue,
    hierarchy: dict[str, Any],
) -> dict[str, Any]:
    by_pointer = {e["pointer"]: e for e in hierarchy["entities"]}
    problems: list[str] = []
    checked = 0
    worst_position = 0.0
    worst_yaw = 0.0
    for motif_id, rows in sorted(members_rows.items()):
        for row in rows:
            k = row["id"].split("/", 1)[1]
            pointer = f"/motifs/{motif_id}/members/{k}"
            entity = by_pointer.get(pointer)
            if entity is None:
                problems.append(f"{pointer}: not built")
                continue
            checked += 1
            if entity["name"] != f"obj:{row['id']}":
                problems.append(f"{pointer}: named {entity['name']}")
            pos = entity["position"]
            error = max(
                abs(pos["x"] - row["x"]), abs(pos["y"] - row["y"]), abs(pos["z"] - row["z"])
            )
            yaw = entity["euler_deg"]["y"] % 360.0
            yaw_error = abs((yaw - row["yaw_deg"] + 180.0) % 360.0 - 180.0)
            worst_position = max(worst_position, error)
            worst_yaw = max(worst_yaw, yaw_error)
            if error > POSITION_TOL_M:
                problems.append(f"{pointer}: {error:.4f} m from the Python expansion")
            if yaw_error > YAW_TOL_DEG:
                problems.append(f"{pointer}: heading {yaw_error:.3f} degrees off")
            box = catalogue.assets[row["asset_id"]].size_m
            size = entity["collider_bounds"]["size"]
            # the collider's bounds are axis aligned: compare the footprint's diagonal-free extents only for yaw multiples of 90
            if (
                round(row["yaw_deg"]) % 90 == 0
                and abs(row["yaw_deg"] - round(row["yaw_deg"])) < 1e-6
            ):
                swap = round(row["yaw_deg"]) % 180 == 90
                want = (box.z, box.y, box.x) if swap else (box.x, box.y, box.z)
                got = (size["x"], size["y"], size["z"])
                if max(abs(w - g) for w, g in zip(want, got, strict=True)) > BOX_TOL_M:
                    problems.append(f"{pointer}: collider {got} against the catalogue box {want}")
    return {
        "members_checked": checked,
        "worst_position_error_m": round(worst_position, 6),
        "worst_heading_error_deg": round(worst_yaw, 6),
        "problems": problems,
        "ok": not problems,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--hierarchy", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    spec = SceneSpec.model_validate_json(args.scene.read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    hierarchy = json.loads(args.hierarchy.read_text(encoding="utf-8")) if args.hierarchy else None
    report = motif_report(spec, catalogue, hierarchy)
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0 if report.get("parity", {"ok": True})["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
