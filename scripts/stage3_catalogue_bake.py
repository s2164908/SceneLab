"""The apartment catalogue bake, Python half (S3-B28): admitted models into the template, measured sizes into a catalogue.

``catalogue/apartment_v1/defs.json`` is the hand-curated input: one entry per admitted asset the family uses (A05 Kenney
Furniture Kit, A10 to A13 Poly Haven) and the owned primitives (the hinged door leaf, the cleaning cart, the mug). Three steps:

``copy``       copies each model (and the one diffuse texture of a Poly Haven model) from the admitted bundle under
               ``/data/scenelab-assets/admitted/`` into ``UnityProjectV2/Assets/SceneLabV2/Catalogue/<source>/`` (A05's repo prefix
               and the others'), after checking its sha256 against the defs and the stage 3 catalogue manifest. Unity then writes the
               ``.meta`` files (``scripts/unity_v2_catalogue_bake.py`` sets the import scale and the editor measures each model); they
               are committed, never written by hand.
``catalogue``  reads the editor's probe (``probe.json``: the measured bounds of every model at its final import scale) and writes
               ``catalogue/apartment_v1/catalogue.json`` (validated by the v2 ``Catalogue`` contract; sizes are the targets, checked against
               the probe within 2%), the builder's sidecar ``UnityProjectV2/Assets/SceneLabV2/Catalogue/apartment_v1.models.json``
               (model path, texture path, the offset that puts the model's bounds on a bottom-centre pivot) and ``bake_report.json``
               (hashes of every input, the catalogue and the sidecar).
``check``      verifies the committed files against ``bake_report.json`` (what the offline test runs).

    uv run --frozen python scripts/stage3_catalogue_bake.py copy
    uv run --frozen python scripts/stage3_catalogue_bake.py catalogue --probe var/unity-v2/catalogue-bake-001/probe.json
    uv run --frozen python scripts/stage3_catalogue_bake.py check

``--family street_yard_v1`` (before the step) bakes the yard's catalogue from ``catalogue/street_yard_v1/defs.json`` the same way (S3-B34);
a yard's defs also list its ground tiles (``tiles``: tile id -> the admitted ground texture of an owned slab) and ``tile_size_m``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.paths import repo_root

DEFS = Path("catalogue/apartment_v1/defs.json")
CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")
REPORT = Path("catalogue/apartment_v1/bake_report.json")
PROBE_COPY = Path("catalogue/apartment_v1/probe.json")
MANIFEST = Path("docs/stage3/assets/catalogue_manifest_draft.json")
ASSETS = Path("/data/scenelab-assets/admitted")
CATALOGUE_ROOT = Path("UnityProjectV2/Assets/SceneLabV2/Catalogue")
SIDECAR = CATALOGUE_ROOT / "apartment_v1.models.json"
SIZE_TOLERANCE = 0.02
FAMILIES = ("apartment_v1", "street_yard_v1")


def use_family(family: str) -> None:
    """Point the module's paths at a family's catalogue (apartment_v1 is the default)."""
    global DEFS, CATALOGUE, REPORT, PROBE_COPY, SIDECAR
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}")
    DEFS = Path(f"catalogue/{family}/defs.json")
    CATALOGUE = Path(f"catalogue/{family}/catalogue.json")
    REPORT = Path(f"catalogue/{family}/bake_report.json")
    PROBE_COPY = Path(f"catalogue/{family}/probe.json")
    SIDECAR = CATALOGUE_ROOT / f"{family}.models.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> str:
    text = json.dumps(value, indent=1, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def text_asset_meta(guid_seed: str) -> str:
    """The .meta Unity writes for a JSON file (a ``TextScriptImporter``), with a guid derived from ``guid_seed``: the template hash covers every
    file under Assets, .meta included, so a data file the builder reads must ship with its .meta or Unity makes one with a random guid."""
    guid = hashlib.md5(guid_seed.encode("utf-8")).hexdigest()
    return (
        "fileFormatVersion: 2\n"
        f"guid: {guid}\n"
        "TextScriptImporter:\n"
        "  externalObjects: {}\n"
        "  userData: \n"
        "  assetBundleName: \n"
        "  assetBundleVariant: \n"
    )


def manifest_files(root: Path) -> dict[str, dict[str, Any]]:
    """Admitted asset id -> {slug, files_root, files: {path: sha256}} from the stage 3 manifest."""
    manifest = load_json(root / MANIFEST)
    return {
        asset["id"]: {
            "slug": asset["slug"],
            "files_root": asset["files_root"],
            "repo_prefix": asset.get("repo_prefix"),
            "files": {f["path"]: f["sha256"] for f in asset["files"]},
        }
        for asset in manifest["assets"]
    }


def model_destination(asset: dict[str, Any]) -> str:
    return f"{CATALOGUE_ROOT.as_posix()}/{asset['source']}/{Path(asset['model']).name}"


def tile_texture_destination(tile: dict[str, Any]) -> str | None:
    texture = tile.get("texture")
    if texture is None:
        return None
    return f"{CATALOGUE_ROOT.as_posix()}/{tile['source']}/textures/{Path(texture).name}"


def texture_destination(asset: dict[str, Any]) -> str | None:
    texture = asset.get("texture")
    if texture is None:
        return None
    return f"{CATALOGUE_ROOT.as_posix()}/{asset['source']}/textures/{Path(texture).name}"


def target_size(defs: dict[str, Any], asset: dict[str, Any]) -> list[float]:
    """The collision box at scale 1 (x, y, z; y up) the catalogue promises for a model asset."""
    if asset.get("scale") is not None:
        return [round(v * float(asset["scale"]), 4) for v in asset["native_size_xyz"]]
    return [round(float(v), 4) for v in asset["size_m_api_xyz"]]


def _place(source: Path, destination: Path, sha256: str) -> int:
    """Copy one admitted file into the template, writable (the admitted bundle is read-only); a kit's shared texture is copied once."""
    if destination.is_file() and sha256_file(destination) == sha256:
        return 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    destination.chmod(0o644)
    return 1


def do_copy(root: Path) -> int:
    defs = load_json(root / DEFS)
    manifest = manifest_files(root)
    copied = 0
    for asset_id, asset in sorted(defs["assets"].items()):
        entry = manifest[asset["source"]]
        for kind, relative, expected in (
            ("model", asset["model"], asset["model_sha256"]),
            ("texture", asset.get("texture"), asset.get("texture_sha256")),
        ):
            if relative is None:
                continue
            if entry["files"].get(relative) != expected:
                print(
                    f"{asset_id}: the defs' {kind} sha256 is not the manifest's for {relative}",
                    file=sys.stderr,
                )
                return 1
            source = ASSETS / entry["files_root"] / relative
            if not source.is_file() or sha256_file(source) != expected:
                print(f"{asset_id}: {source} is missing or its sha256 differs", file=sys.stderr)
                return 1
            destination = root / (
                model_destination(asset) if kind == "model" else str(texture_destination(asset))
            )
            copied += _place(source, destination, expected)
    for tile_id, tile in sorted(defs.get("tiles", {}).items()):
        entry = manifest[tile["source"]]
        if entry["files"].get(tile["texture"]) != tile["texture_sha256"]:
            print(
                f"tile {tile_id}: the defs' texture sha256 is not the manifest's", file=sys.stderr
            )
            return 1
        source = ASSETS / entry["files_root"] / tile["texture"]
        if not source.is_file() or sha256_file(source) != tile["texture_sha256"]:
            print(f"tile {tile_id}: {source} is missing or its sha256 differs", file=sys.stderr)
            return 1
        destination = root / str(tile_texture_destination(tile))
        copied += _place(source, destination, tile["texture_sha256"])
    print(json.dumps({"copied_files": copied, "assets": len(defs["assets"])}))
    return 0


def resolved_owned(defs: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """An owned asset with its door-dependent size and hinge filled in from the defs' single door width."""
    if not spec.get("width_from_door"):
        return spec
    door = defs["door"]
    width = round(float(door["width_m"]) - float(door["leaf_clearance_m"]), 4)
    resolved = dict(spec)
    resolved["size_m"] = [width, spec["size_m"][1], spec["size_m"][2]]
    resolved["hinge_offset_x_m"] = round(-width / 2, 4)
    return resolved


def owned_asset(spec: dict[str, Any]) -> dict[str, Any]:
    x, y, z = spec["size_m"]
    return {
        "size_m": {"x": x, "y": y, "z": z},
        "material_variants": spec["variants"],
        "default_physics": {
            "role": spec["role"],
            "mass_kg": spec["mass_kg"],
            "material": spec["material"],
        },
        "default_render": {
            "cast_shadows": spec["cast_shadows"],
            "receive_shadows": spec["receive_shadows"],
            "material_variant": spec["variants"][0],
        },
        "default_nav": {"role": spec["nav"]},
        "licence_tier": "tier1",
        "hinge_offset_x_m": spec.get("hinge_offset_x_m"),
    }


def model_asset(defs: dict[str, Any], asset: dict[str, Any]) -> dict[str, Any]:
    x, y, z = target_size(defs, asset)
    return {
        "size_m": {"x": x, "y": y, "z": z},
        "material_variants": asset["variants"],
        "default_physics": {
            "role": asset["role"],
            "mass_kg": asset["mass_kg"],
            "material": asset["material"],
        },
        "default_render": {
            "cast_shadows": asset["cast_shadows"],
            "receive_shadows": asset["receive_shadows"],
            "material_variant": asset["variants"][0],
        },
        "default_nav": {"role": asset["nav"]},
        "licence_tier": asset["tier"],
        "hinge_offset_x_m": None,
    }


def check_probe(defs: dict[str, Any], probe: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for asset_id, asset in sorted(defs["assets"].items()):
        measured = probe["assets"].get(asset_id)
        if measured is None:
            problems.append(f"{asset_id}: not in the probe")
            continue
        want = target_size(defs, asset)
        have = [measured["size_m"][axis] for axis in "xyz"]
        for axis, w, h in zip("xyz", want, have, strict=True):
            if abs(h - w) > SIZE_TOLERANCE * max(w, 0.05):
                problems.append(
                    f"{asset_id}: measured {axis} {h:.4f} m against the target {w:.4f} m"
                )
    return problems


def do_catalogue(root: Path, probe_path: Path) -> int:
    defs = load_json(root / DEFS)
    probe = load_json(probe_path)
    problems = check_probe(defs, probe)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    assets: dict[str, Any] = {}
    sidecar: dict[str, Any] = {}
    for asset_id, asset in sorted(defs["assets"].items()):
        assets[asset_id] = model_asset(defs, asset)
        measured = probe["assets"][asset_id]
        sidecar[asset_id] = {
            "model": model_destination(asset).removeprefix("UnityProjectV2/"),
            "texture": (texture_destination(asset) or "").removeprefix("UnityProjectV2/") or None,
            "offset_m": measured["offset_m"],
            "size_m": measured["size_m"],
            "triangles": measured["triangles"],
        }
    for asset_id, raw in sorted(defs.get("owned", {}).items()):
        spec = resolved_owned(defs, raw)
        assets[asset_id] = owned_asset(spec)
        sidecar[asset_id] = {
            "owned": spec["shape"],
            "size_m": dict(zip("xyz", spec["size_m"], strict=True)),
        }
    # the yard's ground tiles: owned slabs of tile_size_m, each with an admitted ground texture (05 section 4.3)
    tiles = {
        tile_id: {
            "owned": "tile_slab",
            "texture": (tile_texture_destination(tile) or "").removeprefix("UnityProjectV2/")
            or None,
        }
        for tile_id, tile in sorted(defs.get("tiles", {}).items())
    }
    catalogue = Catalogue.model_validate(
        {
            "schema_version": "2.0",
            "catalogue_id": defs["catalogue_id"],
            "family": defs["family"],
            "placeholder": False,
            "assets": assets,
            "physics_materials": defs["physics_materials"],
            "tiles": sorted(tiles),
            "tile_size_m": defs.get("tile_size_m"),
            "pipe_materials": [],
            "robot_prefabs": {
                k: {kk: vv for kk, vv in v.items() if kk != "source"}
                for k, v in defs["robot_prefabs"].items()
            },
            "layers": defs["layers"],
        }
    )
    catalogue_bytes = catalogue.canonical_json()
    (root / CATALOGUE).parent.mkdir(parents=True, exist_ok=True)
    (root / CATALOGUE).write_bytes(catalogue_bytes)
    sidecar_hash = write_json(
        root / SIDECAR,
        {
            "schema": "scenelab.stage3.catalogue_models/v1",
            "catalogue_id": defs["catalogue_id"],
            "assets": sidecar,
            # only a family with tiles has the keys, so the apartment's sidecar is byte for byte what it was
            **({"tiles": tiles, "tile_size_m": defs["tile_size_m"]} if tiles else {}),
        },
    )
    sidecar_meta = root / SIDECAR.with_name(SIDECAR.name + ".meta")
    sidecar_meta.write_text(text_asset_meta(SIDECAR.as_posix()), encoding="utf-8", newline="\n")
    if probe_path.resolve() != (root / PROBE_COPY).resolve():
        shutil.copy2(probe_path, root / PROBE_COPY)
    manifest = manifest_files(root)
    report = {
        "schema": "scenelab.stage3.catalogue_bake_report/v1",
        "catalogue_id": defs["catalogue_id"],
        "family": defs["family"],
        "defs_sha256": sha256_file(root / DEFS),
        "catalogue_sha256": catalogue.sha256(),
        "catalogue_file_sha256": hashlib.sha256(catalogue_bytes).hexdigest(),
        "sidecar_sha256": sidecar_hash,
        "probe_sha256": sha256_file(root / PROBE_COPY),
        "unity_version": probe.get("unity_version"),
        "assets": {
            asset_id: {
                "source": asset["source"],
                "model": model_destination(asset),
                "model_sha256": asset["model_sha256"],
                "texture": texture_destination(asset),
                "texture_sha256": asset.get("texture_sha256"),
                "size_m": target_size(defs, asset),
                "measured_size_m": [probe["assets"][asset_id]["size_m"][a] for a in "xyz"],
                "import_scale": probe["assets"][asset_id]["import_scale"],
                "triangles": probe["assets"][asset_id]["triangles"],
                "manifest_sha256_matches": manifest[asset["source"]]["files"].get(asset["model"])
                == asset["model_sha256"],
            }
            for asset_id, asset in sorted(defs["assets"].items())
        },
        "owned": sorted(defs["owned"]),
        "door_width_m": defs.get("door", {}).get("width_m"),
    }
    write_json(root / REPORT, report)
    print(
        json.dumps(
            {
                "catalogue_sha256": catalogue.sha256(),
                "assets": len(assets),
                "models": len(defs["assets"]),
                "owned": len(defs["owned"]),
            }
        )
    )
    return 0


def do_check(root: Path) -> int:
    report = load_json(root / REPORT)
    problems: list[str] = []
    if sha256_file(root / DEFS) != report["defs_sha256"]:
        problems.append("defs.json changed since the bake")
    if (
        hashlib.sha256((root / CATALOGUE).read_bytes()).hexdigest()
        != report["catalogue_file_sha256"]
    ):
        problems.append("catalogue.json differs from the bake report")
    if sha256_file(root / SIDECAR) != report["sidecar_sha256"]:
        problems.append("the builder sidecar differs from the bake report")
    if sha256_file(root / PROBE_COPY) != report["probe_sha256"]:
        problems.append("probe.json differs from the bake report")
    sidecar_meta = root / SIDECAR.with_name(SIDECAR.name + ".meta")
    if not sidecar_meta.is_file() or sidecar_meta.read_text(encoding="utf-8") != text_asset_meta(
        SIDECAR.as_posix()
    ):
        problems.append("the builder sidecar has no .meta (or not the one the bake writes)")
    for asset_id, entry in report["assets"].items():
        for kind in ("model", "texture"):
            relative, expected = entry.get(kind), entry.get(f"{kind}_sha256")
            if relative is None:
                continue
            path = root / relative
            if not path.is_file():
                problems.append(f"{asset_id}: {relative} is missing")
            elif sha256_file(path) != expected:
                problems.append(f"{asset_id}: {relative} differs from the admitted bytes")
            elif not path.with_name(path.name + ".meta").is_file():
                problems.append(
                    f"{asset_id}: {relative} has no .meta (Unity writes it, the bake commits it)"
                )
    catalogue = Catalogue.model_validate_json((root / CATALOGUE).read_bytes())
    if catalogue.sha256() != report["catalogue_sha256"]:
        problems.append("the catalogue's canonical hash differs from the report")
    if canonical_json_bytes(catalogue.to_jsonable()) != (root / CATALOGUE).read_bytes():
        problems.append("catalogue.json is not in canonical form")
    print(json.dumps({"problems": problems, "assets": len(report["assets"])}))
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--family", default="apartment_v1", choices=FAMILIES)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("copy")
    cat = sub.add_parser("catalogue")
    cat.add_argument("--probe", type=Path, required=True)
    sub.add_parser("check")
    args = parser.parse_args(argv)
    use_family(args.family)
    root = repo_root()
    if args.command == "copy":
        return do_copy(root)
    if args.command == "catalogue":
        return do_catalogue(root, args.probe)
    return do_check(root)


if __name__ == "__main__":
    sys.exit(main())
