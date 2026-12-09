"""S3-B25 T3: name-derived GUIDs and file IDs make a bake byte-stable (``scripts/unity_v2_normalise_assets.py``).

Unity writes random GUIDs and file IDs into every new asset. The normaliser replaces them with values derived from
asset paths and hierarchy positions. The property that matters is that two bakes of one input, whatever random IDs
Unity gave them, normalise to the same bytes: the tests relabel a prefab and a material with random IDs and require
the normalised result to be unchanged, on a synthetic prefab and on the committed Jackal prefab.
"""

from __future__ import annotations

import random
import re
import runpy
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "unity_v2_normalise_assets.py"
A01 = REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Catalogue" / "A01"
PREFIX = "Assets/SceneLabV2/Catalogue/A01"

PREFAB = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!1 &111111111111111111
GameObject:
  m_ObjectHideFlags: 0
  m_Component:
  - component: {fileID: 222222222222222222}
  - component: {fileID: 333333333333333333}
  m_Layer: 12
  m_Name: root
--- !u!4 &222222222222222222
Transform:
  m_GameObject: {fileID: 111111111111111111}
  m_Children:
  - {fileID: 555555555555555555}
  - {fileID: 777777777777777777}
  m_Father: {fileID: 0}
--- !u!171741748 &333333333333333333
ArticulationBody:
  m_GameObject: {fileID: 111111111111111111}
  m_Mass: 16.5
--- !u!1 &444444444444444444
GameObject:
  m_ObjectHideFlags: 0
  m_Component:
  - component: {fileID: 555555555555555555}
  m_Layer: 12
  m_Name: wheel
--- !u!4 &555555555555555555
Transform:
  m_GameObject: {fileID: 444444444444444444}
  m_Children: []
  m_Father: {fileID: 222222222222222222}
--- !u!1 &666666666666666666
GameObject:
  m_ObjectHideFlags: 0
  m_Component:
  - component: {fileID: 777777777777777777}
  - component: {fileID: 888888888888888888}
  m_Layer: 12
  m_Name: wheel
--- !u!4 &777777777777777777
Transform:
  m_GameObject: {fileID: 666666666666666666}
  m_Children: []
  m_Father: {fileID: 222222222222222222}
--- !u!33 &888888888888888888
MeshFilter:
  m_GameObject: {fileID: 666666666666666666}
  m_Mesh: {fileID: 4300000, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 2}
"""

MATERIAL = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!114 &-7990439948038911749
MonoBehaviour:
  m_ObjectHideFlags: 11
  m_Script: {fileID: 11500000, guid: d0353a89b1f911e48b9e16bdc9f2e058, type: 3}
  version: 10
--- !u!21 &2100000
Material:
  m_Name: black
  m_Shader: {fileID: 4800000, guid: 933532a4fcc9baf4fa0491de14d08ed7, type: 3}
"""


def ns() -> dict:
    return runpy.run_path(str(SCRIPT))


def relabel(text: str, seed: int) -> str:
    """What Unity does on a fresh bake: a new random 64-bit ID for every local object."""
    rng = random.Random(seed)
    ids = sorted(set(re.findall(r"^--- !u!\d+ &(-?\d+)", text, re.M)), key=int)
    mapping = {
        i: str(rng.choice((-1, 1)) * rng.randrange(10**15, 9 * 10**18))
        for i in ids
        if abs(int(i)) > 10**12
    }
    text = re.sub(
        r"fileID: (-?\d+)", lambda m: "fileID: " + mapping.get(m.group(1), m.group(1)), text
    )
    return re.sub(
        r"(^--- !u!\d+ &)(-?\d+)",
        lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)),
        text,
        flags=re.M,
    )


def write(tmp: Path, name: str, text: str, guid: str) -> None:
    (tmp / name).write_text(text, encoding="utf-8", newline="\n")
    (tmp / (name + ".meta")).write_text(
        f"fileFormatVersion: 2\nguid: {guid}\n", encoding="utf-8", newline="\n"
    )


def test_relabelled_bakes_normalise_to_the_same_bytes(tmp_path: Path) -> None:
    results = []
    for seed in (1, 2, 3, 4, 5, 6):
        folder = tmp_path / str(seed)
        folder.mkdir()
        write(folder, "robot.prefab", relabel(PREFAB, seed), f"{seed:032x}")
        write(folder, "black.mat", relabel(MATERIAL, seed), f"{seed + 100:032x}")
        ns()["normalise_tree"](folder, PREFIX)
        results.append(
            {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.iterdir()) if p.is_file()}
        )
    assert all(r == results[0] for r in results)
    prefab = results[0]["robot.prefab"]
    ids = re.findall(r"^--- !u!\d+ &(-?\d+)", prefab, re.M)
    assert len(ids) == len(set(ids)) == 8
    referenced = {m for m in re.findall(r"fileID: (\d{13,})", prefab)}
    assert referenced <= set(ids)  # nothing dangles
    # the two wheels have the same name; their place in the hierarchy tells them apart
    assert prefab.count("m_Name: wheel") == 2
    assert "guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in prefab  # an external GUID is left alone


def test_the_material_keeps_unitys_fixed_ids_and_loses_the_random_one(tmp_path: Path) -> None:
    write(tmp_path, "black.mat", relabel(MATERIAL, 9), "1" * 32)
    ns()["normalise_tree"](tmp_path, PREFIX)
    text = (tmp_path / "black.mat").read_text(encoding="utf-8")
    assert "--- !u!21 &2100000" in text
    assert "-7990439948038911749" not in text and "&-" not in text
    assert (
        "guid: 933532a4fcc9baf4fa0491de14d08ed7" in text
        and "guid: d0353a89b1f911e48b9e16bdc9f2e058" in text
    )


def test_a_prefab_with_an_object_outside_the_hierarchy_is_refused(tmp_path: Path) -> None:
    write(
        tmp_path,
        "robot.prefab",
        PREFAB + "--- !u!33 &999999999999999999\nMeshFilter:\n  m_Mesh: {fileID: 0}\n",
        "5" * 32,
    )
    with pytest.raises(ValueError, match="not under the root"):
        ns()["normalise_tree"](tmp_path, PREFIX)


@pytest.mark.skipif(
    not (A01 / "jackal_ab_v1.prefab").is_file(), reason="the Jackal prefab is not committed yet"
)
def test_the_committed_jackal_assets_are_normalised_fixed_points(tmp_path: Path) -> None:
    work = tmp_path / "A01"
    shutil.copytree(A01, work, ignore=shutil.ignore_patterns("*.cs*"))
    before = {
        p.relative_to(work).as_posix(): p.read_bytes() for p in work.rglob("*") if p.is_file()
    }
    prefab = work / "jackal_ab_v1.prefab"
    prefab.write_text(
        relabel(prefab.read_text(encoding="utf-8"), 42), encoding="utf-8", newline="\n"
    )
    ns()["normalise_tree"](work, PREFIX)
    after = {p.relative_to(work).as_posix(): p.read_bytes() for p in work.rglob("*") if p.is_file()}
    assert after == before
