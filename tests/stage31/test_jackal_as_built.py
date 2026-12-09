"""The Jackal declaration cannot drift from the robot Unity builds.

``jackal_as_built`` is the one table of as-built numbers.  The committed Unity build manifest of a real
run (``artifacts/stage31-jackal-grav-cap2-r4``) reports what the build produced for the ``jackal`` body; the
table, the scene factory's declarations and that manifest must agree.
"""

from __future__ import annotations

import json

import pytest

from scenelab.paths import repo_root
from scenelab.stage31 import jackal_as_built as table
from scenelab.stage31.scene_factory import build_scene

MANIFEST = repo_root() / "artifacts" / "stage31-jackal-grav-cap2-r4" / "build_manifest.json"


def _built() -> dict[str, object]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return next(body for body in manifest["bodies"] if body["id"] == "jackal")


def test_the_table_is_self_consistent() -> None:
    assert pytest.approx(sum(table.LINK_MASSES_KG.values()), abs=1e-9) == table.TOTAL_MASS_KG
    assert (
        pytest.approx(table.ROOT_HEIGHT_M + table.CHASSIS_COLLIDER_CENTRE_ABOVE_ORIGIN_M)
        == table.CHASSIS_COLLIDER_CENTRE_HEIGHT_M
    )


def test_the_unity_build_matches_the_table() -> None:
    built = _built()
    assert built["placeholder"] is False
    assert built["mass_kg"] == pytest.approx(table.TOTAL_MASS_KG, abs=1e-3)
    masses = built["link_masses_kg"]
    assert isinstance(masses, dict)
    assert set(masses) == set(table.LINK_MASSES_KG)
    for part, mass in table.LINK_MASSES_KG.items():
        assert masses[part] == pytest.approx(mass, abs=1e-3), part
    assert built["chassis_collider_size_m"] == pytest.approx(
        list(table.CHASSIS_COLLIDER_SIZE_M), abs=1e-3
    )
    assert built["chassis_collider_centre_above_origin_m"] == pytest.approx(
        table.CHASSIS_COLLIDER_CENTRE_ABOVE_ORIGIN_M, abs=1e-3
    )
    assert built["root_height_m"] == pytest.approx(table.ROOT_HEIGHT_M, abs=1e-3)
    assert built["mid_mount_height_m"] == pytest.approx(table.MID_MOUNT_HEIGHT_M, abs=1e-3)
    assert built["articulation_links"] == len(table.LINK_MASSES_KG)


@pytest.mark.parametrize("capability", [1, 2, 7])
def test_the_scene_declares_the_as_built_jackal(capability: int) -> None:
    scene = build_scene(capability, task_id=f"s31-c{capability}")
    declared = [row for row in scene["part_materials"] if row["body_id"] == "jackal"]
    assert len(declared) == 1
    assert declared[0]["mass_kg"] == pytest.approx(table.TOTAL_MASS_KG)
    body = next(row for row in scene["bodies"] if row["body_id"] == "jackal")
    assert body["mass_kg"] == pytest.approx(table.TOTAL_MASS_KG)
    assert body["colliders"][0]["size_m"] == list(table.CHASSIS_COLLIDER_SIZE_M)


def test_every_joint_turns_about_its_intended_world_axis() -> None:
    """The manifest's rest-pose world axes: yaw up, pitch and wheels lateral, roll forward."""
    axes = _built()["joint_axes_world"]
    assert isinstance(axes, dict)
    expected = {
        "arm_link_0_yaw": (0.0, 1.0, 0.0),
        "arm_link_1": (1.0, 0.0, 0.0),
        "arm_link_2": (1.0, 0.0, 0.0),
        "arm_link_3": (1.0, 0.0, 0.0),
        "arm_link_4": (0.0, 0.0, 1.0),
        "left_pad": (1.0, 0.0, 0.0),
        "right_pad": (1.0, 0.0, 0.0),
    }
    for part, axis in expected.items():
        assert axes[part] == pytest.approx(list(axis), abs=1e-3), part
    for wheel in ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr"):
        assert abs(axes[wheel][0]) == pytest.approx(1.0, abs=1e-3), wheel


def _forward_extent(part: dict[str, object]) -> float:
    """Largest z of an oriented box part (centre, rotation xyzw, size) in the chassis frame."""
    x, y, z, w = part["rotation_xyzw"]  # type: ignore[misc]
    half = [value / 2 for value in part["size_m"]]  # type: ignore[attr-defined]
    centre = part["centre_m"]
    best = float("-inf")
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                vx, vy, vz = sx * half[0], sy * half[1], sz * half[2]
                tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
                best = max(best, centre[2] + vz + w * tz + (x * ty - y * tx))  # type: ignore[index]
    return best


def test_the_base_footprint_front_matches_the_built_chassis_and_wheels() -> None:
    manifest = json.loads(
        (
            repo_root() / "artifacts" / "stage31-safety-clock-c7-r1" / "build_manifest.json"
        ).read_text(encoding="utf-8")
    )
    parts = next(
        body["buoyancy_parts"]
        for body in manifest.get("forced_entry_bodies", manifest["bodies"])
        if body.get("buoyancy_parts")
    )
    base = [
        _forward_extent(part)
        for part in parts
        if part["part_id"] == "jackal_chassis" or str(part["part_id"]).startswith("wheel_")
    ]
    assert max(base) == pytest.approx(table.BASE_FOOTPRINT_FRONT_M, abs=2e-3)
