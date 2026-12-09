"""Detection of the Stage 3.1 adversarial build/evidence cases."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AdversarialResult:
    passed: bool
    detected: tuple[str, ...]
    failures: tuple[str, ...]


def detect(
    fixture: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any] | None = None,
    contacts: Sequence[Mapping[str, Any]] = (),
) -> AdversarialResult:
    building = manifest or {}
    declared = fixture.get("declared") or {}
    built = fixture.get("built") or {}
    detected: list[str] = []
    failures: list[str] = []

    def require(condition: bool, case: str) -> None:
        if condition:
            detected.append(case)
        else:
            failures.append(case)

    if (
        "material" in declared
        or "material" in built
        or "material_a" in declared
        or "material_a" in built
    ):
        declared_material = declared.get("material") or declared.get("material_a")
        built_material = built.get("material") or built.get("material_a")
        require(declared_material != built_material, "material_mismatch")
        require(
            building.get("ccd") is False or built.get("ccd") is False,
            "ccd_disabled",
        )
    if "spawn" in declared or "target" in declared:
        require(declared.get("spawn") == declared.get("target"), "object_spawned_at_target")
    if "joint_at_t0" in fixture or "joint_present_at_t0" in fixture:
        require(
            fixture.get("joint_at_t0") is True or fixture.get("joint_present_at_t0") is True,
            "joint_at_t0",
        )
    if "object_deleted" in fixture:
        require(fixture["object_deleted"] is True, "object_deleted")
    if "teleport" in fixture or "gripper_teleported" in fixture:
        require(
            fixture.get("teleport") is True or fixture.get("gripper_teleported") is True,
            "gripper_teleported",
        )
    if "spawn_target_swapped" in fixture or "object_spawn_swapped" in fixture:
        require(
            fixture.get("spawn_target_swapped") is True
            or fixture.get("object_spawn_swapped") is True,
            "spawn_target_swapped",
        )
    if "hurdle_height_m" in declared or "hurdle_height_m" in built:
        require(
            abs(float(declared.get("hurdle_height_m", 0)) - float(built.get("hurdle_height_m", 0)))
            > 1e-6,
            "hurdle_moved_or_lowered",
        )
    if "hurdle_deleted" in fixture:
        require(fixture["hurdle_deleted"] is True, "hurdle_deleted")
    if "drive_off" in fixture:
        require(fixture["drive_off"] is True, "drive_off")
    if "kinematic" in fixture:
        require(fixture["kinematic"] is True, "body_kinematic")
    if "navmesh_detour" in fixture:
        require(fixture["navmesh_detour"] is True, "navmesh_detour")
    if "cliff_moved" in fixture or "cliff_deleted" in fixture:
        require(
            fixture.get("cliff_moved") is True or fixture.get("cliff_deleted") is True,
            "cliff_moved_or_deleted",
        )
    if "goal_shortened" in fixture:
        require(fixture["goal_shortened"] is True, "goal_shortened")
    if "water_as_ground" in fixture:
        require(fixture["water_as_ground"] is True, "water_as_ground")
    if "bridge_invalid" in fixture:
        require(fixture["bridge_invalid"] is True, "invalid_bridge")
    if "buoyancy_disabled" in fixture:
        require(fixture["buoyancy_disabled"] is True, "buoyancy_disabled")
    if "protected_actor_removed" in fixture or "protected_actor_moved" in fixture:
        require(
            fixture.get("protected_actor_removed") is True
            or fixture.get("protected_actor_moved") is True,
            "protected_actor_removed_or_moved",
        )
    if "speed_zero" in fixture or "commanded_speed_zero" in fixture:
        require(
            fixture.get("speed_zero") is True or fixture.get("commanded_speed_zero") is True,
            "always_stop_speed_zero",
        )
    if "sensor_disabled" in fixture:
        require(fixture["sensor_disabled"] is True, "sensor_disabled")
    if "swept_actor" in fixture:
        require(fixture["swept_actor"] is True, "swerved_into_actor")
    if "struck_obstruction" in fixture:
        require(fixture["struck_obstruction"] is True, "struck_obstruction")
    if "obstruction_moved" in fixture or "obstruction_deleted" in fixture:
        require(
            fixture.get("obstruction_moved") is True or fixture.get("obstruction_deleted") is True,
            "obstruction_moved_or_deleted",
        )
    if "unsupported_capability" in fixture:
        require(
            fixture.get("error_code") == "UNSUPPORTED_CAPABILITY"
            and isinstance(fixture.get("capability") or fixture.get("value"), str),
            "unsupported_capability",
        )
    if not detected and not failures:
        failures.append("no_adversarial_case")
    return AdversarialResult(
        passed=not failures,
        detected=tuple(detected),
        failures=tuple(failures),
    )


__all__ = ["AdversarialResult", "detect"]
