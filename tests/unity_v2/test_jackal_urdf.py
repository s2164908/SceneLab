"""S3-B25: the Jackal URDF the offline import reads, and the expander that makes it from A01's xacro.

The expander (``scripts/jackal_urdf_expand.py``) evaluates the few xacro constructs the Jackal file uses with an
``ast``-whitelisted evaluator. These tests pin it on a small synthetic xacro, check the committed
``Catalogue/A01/source/jackal.urdf`` against the numbers 05 §5.1 and the A01 package state (six links, five
joints, 18.431 kg, track 0.37559 m, wheelbase 0.262 m, the chassis box 0.420 x 0.310 m), and, when the admitted
bytes are on this machine, regenerate the file from them and require the committed bytes.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

REPO = Path(__file__).resolve().parents[2]
URDF = (
    REPO
    / "UnityProjectV2"
    / "Assets"
    / "SceneLabV2"
    / "Catalogue"
    / "A01"
    / "source"
    / "jackal.urdf"
)
ADMITTED = Path("/data/scenelab-assets/admitted/clearpath-jackal/extracted")
SCRIPT = REPO / "scripts" / "jackal_urdf_expand.py"


def expander() -> dict:
    return runpy.run_path(str(SCRIPT))


def floats(text: str) -> list[float]:
    return [float(t) for t in text.split()]


def test_the_expander_evaluates_properties_macros_blocks_and_conditions(tmp_path: Path) -> None:
    xacro = tmp_path / "t.xacro"
    xacro.write_text(
        """<?xml version="1.0"?>
<robot name="t" xmlns:xacro="http://www.ros.org/wiki/xacro">
  <xacro:property name="PI" value="3.141592653589793"/>
  <xacro:property name="w" value="0.4"/>
  <xacro:macro name="wheel" params="prefix *pose">
    <link name="${prefix}_link"/>
    <joint name="${prefix}_joint" type="continuous">
      <parent link="base"/><child link="${prefix}_link"/>
      <xacro:insert_block name="pose"/>
    </joint>
  </xacro:macro>
  <xacro:wheel prefix="left"><origin xyz="${w/2} ${-w/2} 0" rpy="${PI/2} 0 0"/></xacro:wheel>
  <xacro:if value="$(optenv ANYTHING 0)"><link name="never"/></xacro:if>
  <xacro:unless value="$(optenv ANYTHING 0)"><link name="always"/></xacro:unless>
  <xacro:include filename="$(find nothing)/x.xacro"/>
  <gazebo reference="left_link"><mu1 value="1"/></gazebo>
</robot>""",
        encoding="utf-8",
    )
    ns = expander()
    source = ET.fromstring(xacro.read_text(encoding="utf-8"))
    robot = ns["Expander"]().expand(source)
    names = {e.get("name") for e in robot}
    assert names == {"left_link", "left_joint", "always"}
    origin = next(e for e in robot if e.get("name") == "left_joint").find("origin")
    assert origin is not None
    assert floats(origin.get("xyz", "")) == [0.2, -0.2, 0.0]
    assert floats(origin.get("rpy", ""))[0] == pytest.approx(1.5707963267948966, abs=0)


@pytest.mark.parametrize(
    "expression",
    ["__import__('os').system('true')", "w.real", "w ** 2", "[1]", "abs(w)", "unknown + 1"],
)
def test_the_evaluator_refuses_everything_but_arithmetic(expression: str) -> None:
    with pytest.raises(ValueError):
        expander()["evaluate"](expression, {"w": 1.0})


def test_the_committed_urdf_has_the_reduced_structure_and_the_a01_numbers() -> None:
    robot = ET.parse(URDF).getroot()
    links = {link.get("name"): link for link in robot.findall("link")}
    joints = {joint.get("name"): joint for joint in robot.findall("joint")}
    assert set(links) == {
        "base_link",
        "chassis_link",
        "front_left_wheel_link",
        "front_right_wheel_link",
        "rear_left_wheel_link",
        "rear_right_wheel_link",
    }
    assert len(joints) == 5
    assert {j.get("type") for n, j in joints.items() if n != "base_link_joint"} == {"continuous"}
    mass = sum(float(m.get("value", "0")) for m in robot.iter("mass"))
    assert mass == pytest.approx(18.431, abs=1e-9)
    assert abs(mass - 18.43) / 18.43 < 0.01  # T2: mass within 1% of 18.43 kg
    wheels = [
        floats(joints[n].find("origin").get("xyz", "")) for n in joints if n.endswith("_wheel")
    ]  # type: ignore[union-attr]
    assert sorted({round(abs(w[1]) * 2, 5) for w in wheels}) == [0.37559]  # track
    assert sorted({round(abs(w[0]) * 2, 5) for w in wheels}) == [0.262]  # wheelbase
    box = links["chassis_link"].find("collision/geometry/box")
    assert box is not None and floats(box.get("size", "")) == [0.42, 0.31, 0.184]
    assert robot.find(".//cylinder") is not None
    meshes = {m.get("filename") for m in robot.iter("mesh")}
    assert meshes == {
        "package://jackal_description/meshes/jackal-base.stl",
        "package://jackal_description/meshes/jackal-fender.stl",
        "package://jackal_description/meshes/jackal-wheel.stl",
    }


def test_the_committed_urdf_is_the_expansion_of_the_admitted_xacro() -> None:
    candidates = sorted(ADMITTED.glob("jackal-*/jackal_description/urdf/jackal.urdf.xacro"))
    if not candidates:
        pytest.skip(
            "the admitted Jackal bytes (A01) are not on this machine (/data/scenelab-assets)"
        )
    assert expander()["expand_file"](candidates[0]) == URDF.read_text(encoding="utf-8")


# --- the import runner's provenance checks (scripts/unity_v2_jackal_import.py) ---------------------------------
RUNNER = REPO / "scripts" / "unity_v2_jackal_import.py"
IMPORTER_ROOT = Path("/data/scenelab-assets/tools/urdf-importer-v0.5.2")


def test_the_runner_scans_an_editor_log_for_compile_errors_warnings_and_invalid_aabb() -> None:
    log = (
        "Assets/x.cs(3,4): error CS0246: type not found\n"
        "Assets/x.cs(3,4): error CS0246: type not found\n"
        "Packages/y.cs(9,1): warning CS0618: obsolete\n"
        "Packages/y.cs(12,1): warning CS0618: obsolete\n"
        "Invalid AABB inf\nSome.Exception: boom\n"
    )
    ns = runpy.run_path(str(RUNNER))
    path = Path(__file__).parent / "_log_fixture.txt"
    path.write_text(log, encoding="utf-8")
    try:
        scan = ns["scan_log"](path)
    finally:
        path.unlink()
    assert scan["compile_error_count"] == 1  # the same error line counts once
    assert scan["warning_counts"] == {"CS0618": 2}
    assert scan["invalid_aabb"] == 1


def test_the_runner_verifies_a01_and_the_importer_against_their_recorded_hashes(
    tmp_path: Path,
) -> None:
    if (
        not ADMITTED.parent.is_dir()
        or not (IMPORTER_ROOT / "URDF-Importer-90f353e.tar.gz").is_file()
    ):
        pytest.skip(
            "the admitted A01 bytes or the importer tarball are not on this machine (/data/scenelab-assets)"
        )
    ns = runpy.run_path(str(RUNNER))
    provenance = ns["verify_a01"](REPO / ns["A01_MANIFEST"], ns["A01_ROOT"])
    meshes = ns["locate_meshes"](Path(provenance["root"]), provenance["files"])
    assert sorted(meshes) == sorted(ns["MESHES"]) and all(p.is_file() for p in meshes.values())
    package = ns["prepare_importer"](IMPORTER_ROOT, tmp_path)
    workspace = tmp_path / "ws"
    (workspace / "Packages").mkdir(parents=True)
    ns["overlay_importer"](package, workspace)
    embedded = workspace / "Packages" / "com.unity.robotics.urdf-importer"
    assert (embedded / "Runtime" / "Unity.Robotics.URDFImporter.asmdef").is_file()
    assert not (embedded / "Editor").exists() and not (embedded / "Tests").exists()
    import json

    manifest = json.loads((embedded / "package.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "com.unity.robotics.urdf-importer" and "dependencies" not in manifest


def test_the_runner_refuses_a_changed_importer_tarball(tmp_path: Path) -> None:
    ns = runpy.run_path(str(RUNNER))
    (tmp_path / ns["IMPORTER_TARBALL"]).write_bytes(b"not the importer")
    with pytest.raises(ValueError, match="sha256"):
        ns["prepare_importer"](tmp_path, tmp_path / "work")
