"""The ``test_profile`` gate registry (05 §10.1 and §10.2; S3-B12 with the Python half of S3-B31).

Gates are keyed by family x robot: ``room/jackal``, ``room/humanoid``, ``yard/jackal``,
``yard/humanoid``.  Each entry fixes a gate's generic name (never a defect's), the metric it reads,
its kind (static, dynamic, obligation), whether it is hard (inside DVC), its threshold and unit.
Thresholds are the plan's engineering choices (design judgment), preregistered with +/-50%
sensitivity analyses; promotable gates (DM1a, DM1b, OB-SHADOW) and the exposure window stay soft
until their promotion or calibration rule says otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Literal

from scenelab.contracts.v2.gates import GateKind

Robot = Literal["jackal", "humanoid"]
Profile = Literal["room/jackal", "room/humanoid", "yard/jackal", "yard/humanoid"]
PROFILES: Final[tuple[str, ...]] = ("room/jackal", "room/humanoid", "yard/jackal", "yard/humanoid")


@dataclass(frozen=True)
class GateDef:
    gate: str
    metric: str
    kind: GateKind
    hard: bool
    threshold: float | None
    unit: str | None
    robots: tuple[Robot, ...] = ("jackal", "humanoid")
    promotable: bool = False  # soft until a promotion or calibration rule passes
    params: dict[str, float] = field(default_factory=dict)


# Static gates (05 §10.2): t = 0 and the 2 s pre-roll.
STATIC: Final[tuple[GateDef, ...]] = (
    GateDef("H.compiles", "build", "static", True, None, None),
    GateDef("H.editmode_tests", "build", "static", True, None, None),
    GateDef("H.required_entities", "spec", "static", True, 0.0, "count"),
    # the GoalSpec's relations on the built scene at t = 0 (05 §10.2, 06 §5; verify_v2/relations.py)
    GateDef("H.goal_relations", "relations", "static", True, 0.0, "count"),
    GateDef("H.static_penetration", "penetration", "static", True, 0.01, "m"),
    GateDef("H.support", "support", "static", True, 0.01, "m"),
    # the required-view rule (DEC-57, 26 Oct; docs/stage3/required_view_gate_proposal.md): RV-1, a fixed camera's aimed-at region
    # projects to min_region_px and the threshold's share of it is seen at t = 0; RV-2, the chase rig shows the robot in
    # chase_min_robot_px in chase_min_frames of its canonical frames (verify_v2/capture_frames.py)
    GateDef(
        "H.required_views",
        "masks",
        "static",
        True,
        0.25,
        "share",
        params={"min_region_px": 200, "chase_min_robot_px": 1000, "chase_min_frames": 2},
    ),
    GateDef("H.evidence_complete", "evidence", "static", True, None, None),
    GateDef("H.foot_floor_contact", "feet", "static", True, 0.02, "m", robots=("humanoid",)),
    GateDef("H.exposure_window", "exposure", "static", False, None, "EV", promotable=True),
)
# Dynamic gates (05 §10.1, §11.2).
DYNAMIC: Final[tuple[GateDef, ...]] = (
    GateDef("H.dyn_robot_penetration", "DM2a", "dynamic", True, 0.01, "m"),
    GateDef(
        "H.dyn_limb_penetration",
        "DM2b",
        "dynamic",
        True,
        0.01,
        "m",
        robots=("humanoid",),
        params={"after_s": 0.5},
    ),
    GateDef(
        # DM3 blocked(0), D5: the path comes closer to an object than the NavMesh keeps from what it baked,
        # agent radius less the voxel size (Jackal 0.455 - 0.025 = 0.43 m since DEC-46; the humanoid's radius is the
        # template placeholder 0.45 m until G1b fixes r_h); objects the agent passes under (underside at or
        # above its height) or over (top at or below its climb) are skipped.  Radii and heights are the
        # builder's (NavBake.VoxelSizeM, JackalBody.AgentHeightM, HumanoidBody).
        "H.dyn_blocked_at_start",
        "DM3",
        "dynamic",
        True,
        None,
        None,
        params={
            "voxel_m": 0.025,
            "radius_jackal_m": 0.455,  # DEC-46 (G1b decision, made 21 Oct): was 0.36
            "height_jackal_m": 0.30,
            "radius_humanoid_m": 0.45,
            "height_humanoid_m": 1.8,
            "climb_m": 0.05,
        },
    ),
    GateDef("H.dyn_stuck", "DM3", "dynamic", True, 3.0, "s", params={"speed_m_s": 0.05}),
    GateDef("H.dyn_arrival", "DM3", "dynamic", True, 30.0, "s", params={"goal_radius_m": 0.25}),
    GateDef(
        "H.dyn_foot_penetration",
        "DM4b",
        "dynamic",
        True,
        0.02,
        "m",
        robots=("humanoid",),
        params={"min_steps": 11},
    ),
    GateDef(
        # DM4a (05 section 10, soft in the humanoid profile), defined by the operator on 2026-10-20
        # (DEC-42): the toe bone; rest height = the foot's lowest height above the floor under the toe
        # over the steady steps; steady = at least 90 percent of the drive speed; a step skates when a
        # foot moves faster than 0.5 m/s horizontally within 0.05 m of its rest height.  The tolerance
        # above the clean controls is set at burn-in (control band).
        "H.dyn_foot_skating",
        "DM4a",
        "dynamic",
        False,
        0.10,
        "ratio",
        robots=("humanoid",),
        params={"speed_m_s": 0.5, "height_m": 0.05, "steady_fraction": 0.9, "moving_m_s": 0.1},
    ),
    GateDef(
        "H.dyn_tipover",
        "DM5",
        "dynamic",
        True,
        45.0,
        "deg",
        robots=("jackal",),
        params={"min_s": 0.5, "min_grounded": 2},
    ),
    GateDef("H.dyn_light_pose", "LPI", "dynamic", True, 0.01, "m", params={"max_deg": 0.5}),
    GateDef("H.dyn_prop_displacement", "props", "dynamic", True, 0.1, "m"),
    GateDef("H.dyn_shadow_presence", "DM1a", "dynamic", False, 0.6, "ratio", promotable=True),
    GateDef("H.dyn_shadow_ghost", "DM1b", "dynamic", False, 0.02, "ratio", promotable=True),
)


def gates_for(profile: str) -> list[GateDef]:
    """The registry entry for a profile: every gate that applies to its robot."""
    if profile not in PROFILES:
        raise KeyError(f"unknown test_profile {profile!r}")
    robot = profile.split("/")[1]
    return [g for g in (*STATIC, *DYNAMIC) if robot in g.robots]


@dataclass(frozen=True)
class Promotion:
    gate: str
    promote: bool
    recall: float
    false_positives: int
    fixtures: int
    controls: int


def promotion_rule(
    gate: str, *, fixture_fails: list[bool], control_passes: list[bool]
) -> Promotion:
    """05 §9.6 and §9.7: a promotable gate becomes hard only with 100% recall on its defect fixtures
    (every fixture x seed fails it) and no false positive on the clean controls (every control x seed
    passes it), in every family where it applies.  Empty evidence never promotes."""
    recall = sum(fixture_fails) / len(fixture_fails) if fixture_fails else 0.0
    fps = sum(1 for p in control_passes if not p)
    promote = bool(fixture_fails) and bool(control_passes) and recall == 1.0 and fps == 0
    return Promotion(gate, promote, recall, fps, len(fixture_fails), len(control_passes))
