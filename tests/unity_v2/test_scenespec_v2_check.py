"""S3-B23 offline checks of the v2 Unity template's C# against the Python v2 contracts.

``tools/SceneSpecV2Check`` compiles the template's pure C# (the owned JSON layer, the SceneSpec v2 and
Catalogue DTOs, motif expansion, the wall layout and the template hash) with the repo-local .NET SDK,
so a schema change that the DTO does not follow fails here, in CI, instead of in a Unity job. What
needs the engine (the builder, ``SceneSpecV2Dto_RoundTrips_CanonicalFixture`` under Unity) runs on the
worker through ``scripts/unity_v2_suite.py``.
"""

from __future__ import annotations

import json
import math
import random
import struct
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.workers.runtime import load_runtime_lock, template_sha256

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "SceneSpecV2Check"
SCENES = sorted((REPO / "fixtures" / "v2" / "scenes").glob("*.json"))
CATALOGUES = sorted((REPO / "fixtures" / "v2" / "catalogues").glob("*.json"))
UNITY_V2 = REPO / "UnityProjectV2"
UNITY_V2_TESTS = UNITY_V2 / "Assets" / "SceneLabV2" / "Tests"

pytestmark = pytest.mark.dotnet


def _scene(path: Path) -> SceneSpec:
    return SceneSpec.model_validate_json(path.read_bytes())


def test_there_are_v2_fixtures_to_check() -> None:
    assert {p.name for p in SCENES} >= {"apartment_canonical.json", "street_yard_canonical.json"}
    assert CATALOGUES


@pytest.mark.parametrize("path", SCENES, ids=lambda p: p.name)
def test_scenespec_v2_dto_round_trips_each_canonical_fixture(check: Any, path: Path) -> None:
    result = check("roundtrip", str(path))
    report = json.loads(result.stdout)
    assert result.returncode == 0, report
    assert report["structural_difference"] is None
    assert report["bytes_identical"] is True
    # The C# canonical writer reproduces Python's bytes, so both sides agree on spec_sha256.
    assert report["dto_sha256"] == _scene(path).sha256()


@pytest.mark.parametrize("path", CATALOGUES, ids=lambda p: p.name)
def test_catalogue_v2_dto_round_trips_each_fixture(check: Any, path: Path) -> None:
    result = check("catalogue-roundtrip", str(path))
    report = json.loads(result.stdout)
    assert result.returncode == 0, report
    catalogue = Catalogue.model_validate_json(path.read_bytes())
    assert report["canonical_sha256"] == catalogue.sha256()


def _float_leaves(node: Any, path: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    if isinstance(node, dict):
        return [leaf for key in sorted(node) for leaf in _float_leaves(node[key], (*path, key))]
    if isinstance(node, list):
        return [leaf for i, item in enumerate(node) for leaf in _float_leaves(item, (*path, i))]
    return [path] if isinstance(node, float) else []


def _set(node: Any, path: tuple[Any, ...], value: float) -> None:
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def test_dto_round_trips_valid_variants_with_awkward_floats(check: Any, tmp_path: Path) -> None:
    """Perturb float leaves of the fixtures with full-precision values; keep the variants the
    Python contract accepts and require the C# DTO to reproduce each one byte for byte."""
    rng = random.Random(20261015)
    written = 0
    for source in SCENES:
        base = json.loads(source.read_bytes())
        leaves = _float_leaves(base)
        for k in range(25):
            doc = json.loads(json.dumps(base))
            for path in rng.sample(leaves, min(6, len(leaves))):
                value = _walk(doc, path)
                _set(doc, path, value * (1 + rng.uniform(-1e-3, 1e-3)) + rng.uniform(-1e-7, 1e-7))
            try:
                spec = SceneSpec.model_validate(doc)
            except ValueError:
                continue
            (tmp_path / f"{source.stem}_{k:02d}.json").write_bytes(spec.canonical_json())
            written += 1
    assert written >= 10, "too few valid variants to be a check"
    result = check("roundtrip-dir", str(tmp_path))
    reports = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(reports) == written
    assert result.returncode == 0, [r for r in reports if not r["passed"]]


def _walk(node: Any, path: tuple[Any, ...]) -> Any:
    for key in path:
        node = node[key]
    return node


def test_unknown_and_missing_keys_are_refused_with_their_pointer(
    check: Any, tmp_path: Path
) -> None:
    doc = json.loads(SCENES[0].read_bytes())
    first = sorted(doc["objects"])[0]
    doc["objects"][first]["nav"]["colour"] = "red"
    (tmp_path / "extra.json").write_bytes(canonical_json_bytes(doc))
    report = json.loads(check("roundtrip", str(tmp_path / "extra.json")).stdout)
    assert report["passed"] is False
    assert report["pointer"] == f"/objects/{first}/nav"
    del doc["objects"][first]["nav"]["colour"]
    del doc["lighting"]["exposure"]
    (tmp_path / "missing.json").write_bytes(canonical_json_bytes(doc))
    report = json.loads(check("roundtrip", str(tmp_path / "missing.json")).stdout)
    assert report["passed"] is False
    assert report["pointer"] == "/lighting"


@pytest.mark.parametrize("family", ["apartment", "street_yard"])
def test_motif_expansion_matches_the_python_reference_exactly(check: Any, family: str) -> None:
    scene = REPO / "fixtures" / "v2" / "scenes" / f"{family}_canonical.json"
    catalogue_path = REPO / "fixtures" / "v2" / "catalogues" / f"{family}_dev.json"
    result = check("expand-motifs", str(scene), str(catalogue_path))
    assert result.returncode == 0, result.stderr
    members = json.loads(result.stdout)
    reference = expand_all(
        _scene(scene), Catalogue.model_validate_json(catalogue_path.read_bytes())
    )
    assert [m["id"] for m in members] == [m.id for m in reference]
    for got, want in zip(members, reference, strict=True):
        assert (got["asset_id"], got["motif_id"]) == (want.asset_id, want.motif_id)
        for key in ("x", "y", "z", "yaw_deg"):
            assert got[key] == pytest.approx(getattr(want, key), abs=1e-9), (want.id, key)


def test_walls_keep_every_room_interior_and_cut_each_opening(check: Any) -> None:
    scene = REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"
    result = check("walls", str(scene))
    assert result.returncode == 0, result.stderr
    layout = json.loads(result.stdout)
    spec = _scene(scene)
    assert {o["id"] for o in layout["openings"]} == set(spec.shell.openings)  # type: ignore[union-attr]
    for piece in layout["pieces"]:
        assert piece["thickness"] == (0.02 if piece["shared"] else 0.1)
        assert piece["top"] > piece["bottom"] and piece["length"] > 0
    for opening in layout["openings"]:
        # No piece fills the opening's gap: none overlaps its centre within its vertical range.
        for piece in layout["pieces"]:
            yaw = math.radians(piece["yaw_deg"])
            along = (opening["cx"] - piece["cx"]) * math.sin(yaw) + (
                opening["cz"] - piece["cz"]
            ) * math.cos(yaw)
            across = (opening["cx"] - piece["cx"]) * math.cos(yaw) - (
                opening["cz"] - piece["cz"]
            ) * math.sin(yaw)
            inside = abs(along) < piece["length"] / 2 - 1e-6 and abs(across) <= piece["thickness"]
            mid = 0.5 * (opening["bottom"] + opening["top"])
            assert not (inside and piece["bottom"] < mid < piece["top"]), (opening["id"], piece)


def test_python_float_repr_is_reproduced(check: Any, tmp_path: Path) -> None:
    rng = random.Random(4)
    values = [0.1, 20.0, -0.0, 1e-05, 0.0001, 1e15, 1e16, 5e-324, 1.7976931348623157e308]
    values += [math.nextafter(2.0**k, math.inf) for k in range(-1000, 1000, 37)]
    values += [math.nextafter(2.0**k, 0.0) for k in range(-1000, 1000, 37)]
    while len(values) < 6000:
        value = struct.unpack("<d", struct.pack("<Q", rng.getrandbits(64)))[0]
        if math.isfinite(value):
            values.append(value)
        values.append(round(rng.uniform(-100, 100), rng.randint(0, 7)))
    bits = tmp_path / "bits.txt"
    bits.write_text(
        "".join(f"{struct.unpack('<Q', struct.pack('<d', v))[0]:016x}\n" for v in values),
        encoding="utf-8",
        newline="\n",
    )
    result = check("repr", str(bits))
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [repr(float(v)) for v in values]


@pytest.mark.parametrize("project", ["UnityProject", "UnityProjectV2"])
def test_csharp_template_hash_matches_python(check: Any, project: str) -> None:
    result = check("template-hash", str(REPO / project))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == template_sha256(REPO / project)


def test_the_stage2_template_is_untouched() -> None:
    """The v2 builder lives in UnityProjectV2/: UnityProject/ still hashes to the pinned value."""
    lock = load_runtime_lock(REPO / "config" / "runtime.lock.json")
    assert template_sha256(REPO / "UnityProject") == lock.template_sha256


def test_every_v2_template_asset_has_a_unique_committed_meta() -> None:
    guids: dict[str, Path] = {}
    for path in sorted((UNITY_V2 / "Assets").rglob("*")):
        if path.suffix == ".meta":
            assert path.with_suffix("").exists(), f"orphan meta {path}"
            guid = next(
                line.split(":", 1)[1].strip()
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith("guid:")
            )
            assert guid not in guids, f"{path} repeats the GUID of {guids.get(guid)}"
            guids[guid] = path
        else:
            assert path.with_name(path.name + ".meta").exists(), f"{path} has no .meta"


def test_no_unity_v2_test_names_a_fixture_value() -> None:
    """As for the stage 2 suite: tests run on whatever spec a job supplies (unity_io_contract §6)."""
    names: set[str] = set()
    for path in SCENES:
        doc = json.loads(path.read_bytes())
        names.add(doc["scene_id"])
        for key in ("objects", "robots", "zones", "motifs"):
            names.update(doc[key])
        names.update(doc["shell"].get("rooms", {}))
        names.update(doc["lighting"]["lights"])
    offenders = [
        f"{source.name}: {name}"
        for source in sorted(UNITY_V2_TESTS.rglob("*.cs"))
        for name in sorted(names)
        if f'"{name}"' in source.read_text(encoding="utf-8")
    ]
    assert offenders == [], f"a v2 Unity test is tied to a fixture: {offenders}"
