"""The apartment catalogue bake's defs and Python half (S3-B28), checked offline.

The editor half needs Unity and is checked by the EditMode tests (``CatalogueBakeTests.cs``); here the hand-curated defs
are held against the stage 3 asset manifest, the v2 ``Catalogue`` contract and the template's colour table, and the
tool's steps run on a synthetic probe.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue

REPO = Path(__file__).resolve().parents[1]
MODELS_CS = REPO / "UnityProjectV2/Assets/SceneLabV2/Editor/Build/CatalogueModels.cs"


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "stage3_catalogue_bake", REPO / "scripts" / "stage3_catalogue_bake.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


bake = _module()


@pytest.fixture
def defs() -> dict[str, Any]:
    return copy.deepcopy(bake.load_json(REPO / bake.DEFS))


def _template_variants() -> set[str]:
    """The ids of the template's colour table (``CatalogueModels.VariantColours``) and its default variant."""
    text = MODELS_CS.read_text(encoding="utf-8")
    table = text[text.index("VariantColours") :]
    table = table[: table.index("};")]
    ids = set(re.findall(r'\{\s*"([a-z_]+)"\s*,\s*new Color', table))
    default = re.search(r'DefaultVariant\s*=\s*"([a-z_]+)"', text)
    assert default is not None and ids
    return ids | {default.group(1)}


def _probe(defs: dict[str, Any], scale: float = 1.0) -> dict[str, Any]:
    assets = {}
    for asset_id, asset in defs["assets"].items():
        x, y, z = (v * scale for v in bake.target_size(defs, asset))
        assets[asset_id] = {
            "import_scale": 2.0,
            "use_file_scale": False,
            "size_m": {"x": x, "y": y, "z": z},
            "offset_m": {"x": -0.01, "y": 0.0, "z": 0.02},
            "triangles": asset["triangles"],
        }
    return {"schema_version": "1.0", "unity_version": "6000.3.25f1", "assets": assets}


def test_asset_ids_are_catalogue_ids(defs):
    for asset_id in [*defs["assets"], *defs["owned"]]:
        assert re.fullmatch(r"[a-z][a-z0-9_]{0,63}", asset_id), asset_id
    assert not set(defs["assets"]) & set(defs["owned"])


def test_every_model_hash_is_the_admitted_manifests(defs):
    manifest = bake.manifest_files(REPO)
    for asset_id, asset in defs["assets"].items():
        files = manifest[asset["source"]]["files"]
        assert files.get(asset["model"]) == asset["model_sha256"], asset_id
        if asset.get("texture"):
            assert files.get(asset["texture"]) == asset["texture_sha256"], asset_id


def test_every_model_states_its_size_one_way(defs):
    for asset_id, asset in defs["assets"].items():
        if asset.get("scale") is not None:
            assert asset["native_size_xyz"], asset_id
            assert asset["scale"] == defs["kenney_scale"]["value"], asset_id
        else:
            assert len(asset["size_m_api_xyz"]) == 3, asset_id
            assert all(v > 0 for v in asset["size_m_api_xyz"]), asset_id


def test_variants_physics_materials_and_roles_are_known(defs):
    colours = _template_variants()
    materials = set(defs["physics_materials"])
    for asset_id, spec in {**defs["assets"], **defs["owned"]}.items():
        assert spec["variants"], asset_id
        assert set(spec["variants"]) <= colours, (asset_id, set(spec["variants"]) - colours)
        assert spec["material"] in materials, asset_id


def test_the_bake_builds_a_valid_catalogue_from_a_probe(defs, tmp_path):
    root = tmp_path
    (root / "docs/stage3/assets").mkdir(parents=True)
    (root / "docs/stage3/assets/catalogue_manifest_draft.json").write_bytes(
        (REPO / bake.MANIFEST).read_bytes()
    )
    (root / bake.DEFS).parent.mkdir(parents=True)
    (root / bake.DEFS).write_text(json.dumps(defs), encoding="utf-8")
    probe_path = tmp_path / "probe.json"
    probe_path.write_text(json.dumps(_probe(defs)), encoding="utf-8")
    assert bake.do_catalogue(root, probe_path) == 0
    catalogue = Catalogue.model_validate_json((root / bake.CATALOGUE).read_bytes())
    assert not catalogue.placeholder
    assert set(catalogue.assets) == {*defs["assets"], *defs["owned"]}
    door = catalogue.assets["door_leaf"]
    assert door.hinge_offset_x_m == -0.55  # the 1.2 m doorway of DEC-49 (1.0 m and -0.45 before)
    assert (door.size_m.x, door.size_m.y, door.size_m.z) == (1.1, 2.0, 0.05)
    sidecar = json.loads((root / bake.SIDECAR).read_text(encoding="utf-8"))
    assert sidecar["catalogue_id"] == defs["catalogue_id"]
    assert sidecar["assets"]["mug"]["owned"] == "cylinder"
    assert sidecar["assets"]["table"]["model"].startswith("Assets/SceneLabV2/Catalogue/A05/")
    # a second bake of the same inputs writes the same bytes
    first = (root / bake.CATALOGUE).read_bytes()
    assert bake.do_catalogue(root, probe_path) == 0
    assert (root / bake.CATALOGUE).read_bytes() == first


def test_the_door_leaf_follows_the_single_door_width(defs, tmp_path):
    assert defs["door"]["width_m"] >= 1.0
    leaf = bake.resolved_owned(defs, defs["owned"]["door_leaf"])
    assert leaf["size_m"] == [1.1, 2.0, 0.05]  # DEC-49: 1.2 m doorways (a 0.9 m leaf before)
    assert leaf["hinge_offset_x_m"] == -0.55
    defs["door"]["width_m"] = 1.3
    wide = bake.resolved_owned(defs, defs["owned"]["door_leaf"])
    assert wide["size_m"][0] == pytest.approx(1.2)
    assert wide["hinge_offset_x_m"] == pytest.approx(-0.6)
    assert bake.resolved_owned(defs, defs["owned"]["mug"]) is defs["owned"]["mug"]


def test_a_probe_off_its_target_by_more_than_two_percent_is_refused(defs, capsys):
    assert bake.check_probe(defs, _probe(defs)) == []
    assert bake.check_probe(defs, _probe(defs, scale=1.01)) == []
    problems = bake.check_probe(defs, _probe(defs, scale=1.05))
    assert len(problems) >= len(defs["assets"])
    probe = _probe(defs)
    del probe["assets"]["table"]
    assert bake.check_probe(defs, probe) == ["table: not in the probe"]


def test_the_committed_bake_is_current():
    """Once the bake is committed (copy, editor half, catalogue), ``check`` finds nothing to repair."""
    if not (REPO / bake.REPORT).is_file():
        pytest.skip("the bake report is not committed yet")
    assert bake.do_check(REPO) == 0


# --- the draft reference apartment (scripts/stage3_apartment_reference.py) ---------------------------------------


def _reference_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "stage3_apartment_reference", REPO / "scripts" / "stage3_apartment_reference.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


reference = _reference_module()


def _baked_root(defs: dict[str, Any], root: Path, door_width_m: float) -> Path:
    """A repo-shaped directory holding the defs (with this door width) and the catalogue baked from a synthetic probe."""
    defs = copy.deepcopy(defs)
    defs["door"]["width_m"] = door_width_m
    (root / "docs/stage3/assets").mkdir(parents=True, exist_ok=True)
    (root / bake.MANIFEST).write_bytes((REPO / bake.MANIFEST).read_bytes())
    (root / bake.DEFS).parent.mkdir(parents=True, exist_ok=True)
    (root / bake.DEFS).write_text(json.dumps(defs), encoding="utf-8")
    (root / "probe.json").write_text(json.dumps(_probe(defs)), encoding="utf-8")
    assert bake.do_catalogue(root, root / "probe.json") == 0
    return root


def _paths(a: Any, b: Any, prefix: str = "") -> set[str]:
    """The JSON paths at which two documents differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for key in sorted(set(a) | set(b)):
            out |= _paths(a.get(key), b.get(key), f"{prefix}/{key}")
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = set()
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            out |= _paths(x, y, f"{prefix}/{i}")
        return out
    return set() if a == b else {prefix}


@pytest.mark.parametrize("width", [1.0, 1.3])
def test_the_reference_apartment_passes_validation_and_the_precheck_at_both_candidate_doors(
    defs, tmp_path, width
):
    files = reference.build(_baked_root(defs, tmp_path, width))
    spec = json.loads(files["scene.json"])
    assert spec["family"] == "apartment_v1"
    assert {m["motif"] for m in spec["motifs"].values()} == {"Row", "AgainstWall", "TileGrid"}
    widths = {o["width_m"] for k, o in spec["shell"]["openings"].items() if k.startswith("door_")}
    assert widths == {width}


def test_the_door_width_is_one_parameter_of_the_reference_apartment(defs, tmp_path):
    narrow = reference.build(_baked_root(defs, tmp_path / "a", 1.0))
    wide = reference.build(_baked_root(defs, tmp_path / "b", 1.3))
    changed = _paths(json.loads(narrow["scene.json"]), json.loads(wide["scene.json"]))
    assert changed == {
        "/shell/openings/door_living/width_m",
        "/shell/openings/door_store/width_m",
        "/shell/openings/door_kitchen/width_m",
        "/shell/features/thr_living/width_m",
        "/template_ref/catalogue_sha256",
    }
    assert json.loads(narrow["goal.json"]) == json.loads(wide["goal.json"])


def test_the_committed_reference_apartment_is_current():
    if not (REPO / bake.REPORT).is_file():
        pytest.skip("the bake report is not committed yet")
    assert reference.main(["--check"]) == 0


# --- motif hashes and the Unity parity check (scripts/stage3_motif_check.py) -------------------------------------


def _motif_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "stage3_motif_check", REPO / "scripts" / "stage3_motif_check.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


motif_check = _motif_module()


def _scene_and_catalogue(defs: dict[str, Any], root: Path) -> tuple[Any, Any]:
    from scenelab.contracts.v2.scene import SceneSpec

    baked = _baked_root(defs, root, 1.0)
    files = reference.build(baked)
    return (
        SceneSpec.model_validate_json(files["scene.json"]),
        Catalogue.model_validate_json((baked / bake.CATALOGUE).read_bytes()),
    )


def _fake_hierarchy(spec: Any, catalogue: Any, shift_m: float = 0.0) -> dict[str, Any]:
    """What a faithful build would log for the motif members (axis-aligned collider bounds of the catalogue boxes)."""
    entities = []
    for m in motif_check.expand_all(spec, catalogue):
        box = catalogue.assets[m.asset_id].size_m
        swap = round(m.yaw_deg) % 180 == 90
        size = (
            {"x": box.z, "y": box.y, "z": box.x} if swap else {"x": box.x, "y": box.y, "z": box.z}
        )
        k = m.id.split("/", 1)[1]
        entities.append(
            {
                "pointer": f"/motifs/{m.motif_id}/members/{k}",
                "name": f"obj:{m.id}",
                "position": {"x": m.x + shift_m, "y": m.y, "z": m.z},
                "euler_deg": {"x": 0.0, "y": m.yaw_deg % 360.0, "z": 0.0},
                "collider_bounds": {"size": size},
            }
        )
    return {"entities": entities}


def test_motif_hashes_are_stable_and_the_parity_check_finds_a_displaced_member(defs, tmp_path):
    spec, catalogue = _scene_and_catalogue(defs, tmp_path)
    first = motif_check.motif_report(spec, catalogue)
    again = motif_check.motif_report(spec, catalogue)
    assert first == again
    assert set(first["motifs"]) == {
        "kitchen_chairs",
        "kitchen_units",
        "living_shelves",
        "store_boxes",
    }
    assert {m["kind"] for m in first["motifs"].values()} == {"Row", "AgainstWall", "TileGrid"}
    assert first["member_count"] == sum(m["members"] for m in first["motifs"].values())
    ok = motif_check.motif_report(spec, catalogue, _fake_hierarchy(spec, catalogue))
    assert ok["parity"]["ok"], ok["parity"]["problems"]
    assert ok["parity"]["members_checked"] == first["member_count"]
    bad = motif_check.motif_report(spec, catalogue, _fake_hierarchy(spec, catalogue, shift_m=0.01))
    assert not bad["parity"]["ok"]


def test_every_template_asset_has_a_meta():
    """The template hash covers every file under Assets, .meta included: a file Unity has to give a .meta makes the Build launch's P0 fail."""
    assets = REPO / "UnityProjectV2" / "Assets"
    missing = []
    for path in sorted(assets.rglob("*")):
        if path.name.endswith(".meta") or path.name.startswith("."):
            continue
        if not path.with_name(path.name + ".meta").is_file():
            missing.append(path.relative_to(REPO).as_posix())
    assert missing == []


# --- the yard (S3-B34) -------------------------------------------------------------------------------------------
def _load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_the_committed_yard_bake_is_current_and_carries_its_tiles():
    spec = importlib.util.spec_from_file_location(
        "stage3_catalogue_bake_yard_view", REPO / "scripts" / "stage3_catalogue_bake.py"
    )
    assert spec is not None and spec.loader is not None
    yard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(yard)
    yard.use_family("street_yard_v1")
    if not (REPO / yard.REPORT).is_file():
        pytest.skip("the yard bake report is not committed yet")
    assert yard.do_check(REPO) == 0
    catalogue = Catalogue.model_validate_json((REPO / yard.CATALOGUE).read_bytes())
    assert catalogue.family == "street_yard_v1" and catalogue.tile_size_m == 4.0
    assert catalogue.tiles == ["grass", "pavement", "road"]
    sidecar = json.loads((REPO / yard.SIDECAR).read_text(encoding="utf-8"))
    assert set(sidecar["tiles"]) == set(catalogue.tiles)
    assert all(
        t["texture"].startswith("Assets/SceneLabV2/Catalogue/A1") for t in sidecar["tiles"].values()
    )


def test_the_apartment_bake_stays_the_default_family():
    assert Path("catalogue/apartment_v1/defs.json") == bake.DEFS
    assert "tiles" not in json.loads((REPO / bake.SIDECAR).read_text(encoding="utf-8"))


def test_the_committed_reference_yard_is_current():
    yard_reference = _load_script("stage3_yard_reference")
    if not (REPO / yard_reference.CATALOGUE).is_file():
        pytest.skip("the yard catalogue is not committed yet")
    assert yard_reference.main(["--check"]) == 0
