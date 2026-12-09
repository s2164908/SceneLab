"""One-off exporter (A22; not part of ``make_all``): the setup parameters of the paper's section 3 (Unity version,
physics solver and step, the car controller's constants, the arm's degrees of freedom) from the old repository, read at
fixed commits, into ``data/v4/setup_params/params.json``.

The old repository (``~/Dev/projects/SceneLab-isarc27``) is read ONLY through ``git -C <repo> show <ref>:<path>``,
``ls-tree``, ``log -1 --format=%H`` and (A41 fix round 3, ``base_scene_reads``) ``grep -n -F <text> <ref> -- <pathspec>``
(objects, never its working tree); nothing is written to it. The three refs are
full commit shas (branch names move, so none is used):

* ``e0e747b9...`` the frozen v4 runtime of WP7 site / WP17 / WP8 (PM ledger), the primary one;
* ``aacb7a96...`` tag ``stage31-rc3``, the Stage 3.1 runtime of the old dev-set runs;
* ``d08475c6...`` ``isarc27/v4-frozen-rc3``, the WP7 Stage 3.1 runtime.

The Unity project is the one ``config/runtime.v3.lock.json`` names as the template (``template_dir``
``UnityProjectV3``, editor ``6000.3.25f1``, both checked against the files below at every ref).  Per parameter
(``SPECS``) one source line is found by a regular expression that must match exactly one line of the file at each
ref; the value is parsed from it.  Every parameter must have the same value at all three refs, else ``ExportError``
(stop and report, no pick).  ``params.json`` carries, per parameter, the value, unit, the primary ref (full sha), the
path, the git blob sha of the file, the line number(s) and the line's text, and for the other two refs the blob sha
and line numbers; the runtime lock's blob sha at each ref is recorded too.

The physics step.  ``TimeManager.asset`` says ``Fixed Timestep`` 0.02 s (50 Hz), but every episode calls
``ManualStepClock.Configure()`` (``EpisodeRunnerV3.cs:83``), which sets ``Physics.simulationMode = Script`` and
``Time.fixedDeltaTime = FrameSeconds`` (0.02 s, equal to TimeManager's value), and each frame runs
``StepsPerFrame`` = 4 manual ``Physics.Simulate(PhysicsStepSeconds)`` calls, so the integration step is
``PhysicsStepSeconds`` = 0.005 s (200 Hz) and TimeManager's 0.02 s is the frame (50 Hz); ``m_AutoSimulation: 1`` of
DynamicsManager.asset is overridden at run time (controller ruling, checked against the code at the primary ref).
``physics_step_hz`` (200, from ``PhysicsStepSeconds``) and ``physics_frame_hz`` (50, from ``FrameSeconds``) are
derived parameters, ``physics_clock`` records why TimeManager's value is not the step, and the exporter checks that
the lines that put it in force are the same at all three refs (``EpisodeRunnerV3.cs`` and ``ManualStepClock.cs``
have the same blob at the three refs; UnityProjectV3 is the lock's template at each).  ``agreement`` is generated:
it names every cited file whose blob differs between the refs while the values cited from it agree.  A ``blocked`` entry would
list a macro whose sources disagree and that needs a ruling; there is none among the A22 parameters.

A24 adds ``contact_offset_m`` (``ContactOffsetM``): DynamicsManager.asset ``m_DefaultContactOffset``, Unity's default
contact offset of the project; if the three refs differed the export would stop and name both values (they do not).

A41 adds the humanoid and the crossing pedestrian (``HUMANOID_SPECS``), from the code the frozen v4 runtime builds them
with: the scene builder (``SceneBuilderV3.cs``) builds every humanoid actor as ``PhysHumanoidV3`` (the V2
``HumanoidBody`` is not used by it) except, in capabilities 8 and 9, a humanoid whose declared path crosses the lane,
which is a scripted rigid capsule (``ScriptedCrossingV3``).  A spec may match a span of lines (``multiline``: the
pattern runs over the whole file and must match exactly once; the line of its group is recorded, with the span):
the masses are arguments of multi-line ``Link(`` calls.  These specs are ``tolerant``: a file absent at a ref other
than the primary is recorded as absent in ``also_at``, and a value that differs between the refs blocks the parameter
(``blocked``, all values listed, no pick) instead of stopping the export.  Derived (``derived_from``, ``formula``):
the total mass (pelvis, torso and head, plus each side's arm and leg links times the sides; the link count this implies
must equal ``LinkCount``), each joint torque limit (the build's drive force limit, the manifest's declaration and, for
the legs, the gait's limit must agree, else the joint is blocked: the hip's yaw drive is, 60 at build and 80 in the
gait), the pelvis torque limit (``min(CeilingTorqueNm, ProvisionalBoundCapNm)``, the clamp of ``Configure``), and the
pedestrian capsule's radius and height (the builder's placeholder size as the scale of Unity's capsule primitive, used
when the scene declares no capsule collider; its mass is the builder's default when the scene declares none).

A45 (user U150) adds where the humanoid's commanded speed comes from (``SPEED_SPECS``): the job's ``goal`` (BuildEntryV3,
the same goal for the scene, the control scene and the forced-entry scene), its ``command.speed_m_s`` (the builder's
``CommandSpeed``: the value when it is a number, else the fallback), the speed the articulated humanoid is built with
(0 for the protected pedestrian of capabilities 8 and 9, which stands; else ``CommandSpeed(goal, 0)``), which actor is a
humanoid, the humanoid's capability when the scene declares none, the stand when the speed is below 0, the car's and the
Jackal's use of the same field, the calibration program that alone changes the speed after the build, and (fix round 1)
the actor loop of ``Construct`` (an array of actors, else an object, else ``robots``; the id fallback).  The defaults
are the A41 walking-speed specs.  ``analysis/export_humanoid_speed.py`` applies these rules to the runs.

Registered in ``data/MANIFEST.json``.  Deterministic; nothing is written if a check fails.

    uv run python -m analysis.export_setup_params [--old-repo DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OLD_REPO_DEFAULT: Final = Path.home() / "Dev" / "projects" / "SceneLab-isarc27"
OUTPUT_DIR: Final = "data/v4/setup_params"
OUTPUT_NAME: Final = "params.json"
SCHEMA: Final = "isarc27-setup-params/v1"
TEMPLATE_DIR: Final = "UnityProjectV3"
RUNTIME_DIR: Final = f"{TEMPLATE_DIR}/Assets/SceneLabV3/Runtime"
LOCK_PATH: Final = "config/runtime.v3.lock.json"
ARM_CARD: Final = "eval_v4/robots/jackal_arm5.json"  # this repo: the arm's capability card ("5-DoF")
ORIGINAL_PATH: Final = (
    f"{TEMPLATE_DIR}/ProjectSettings/, {RUNTIME_DIR}/, {TEMPLATE_DIR}/Assets/SceneLabV3/Editor/Build/SceneBuilderV3.cs, "
    f"{TEMPLATE_DIR}/Assets/SceneLabV3/Editor/BuildEntryV3.cs, "
    f"{TEMPLATE_DIR}/Assets/SceneLabV3/Editor/Build/CalibrationReachBuilderV3.cs "
    f"and UnityProjectV2/.../Jackal/JackalBody.cs of the old repository, and {LOCK_PATH}, read with git show at the "
    "refs of the ref field"
)


@dataclass(frozen=True)
class Ref:
    name: str
    sha: str
    role: str


REFS: Final = (
    Ref("frozen_v4", "e0e747b9e686e907c25b3a64ecbb5beb6e88b988",
        "the frozen v4 runtime of WP7 site / WP17 / WP8 (PM ledger); the primary ref"),
    Ref("stage31_rc3", "aacb7a9636bc293e814bcfeaf690f107b11ea83c",
        "tag stage31-rc3, the Stage 3.1 runtime of the old dev-set runs"),
    Ref("wp7_stage31", "d08475c6ca79b2e9ac4058dc999d9a1679647800",
        "isarc27/v4-frozen-rc3, the WP7 Stage 3.1 runtime"),
)

SOLVER_NAMES: Final = {0: "PGS", 1: "TGS"}  # Unity's SolverType: 0 ProjectedGaussSeidel, 1 TemporalGaussSeidel
_FLOAT: Final = r"([0-9]+(?:\.[0-9]+)?)"


@dataclass(frozen=True)
class Spec:
    """One parameter: the file (relative to the old repo's root), a regular expression with one group that must match
    exactly one line of it, and how to parse the group."""

    key: str
    path: str
    pattern: str
    kind: str  # "str", "int" or "float"
    unit: str | None
    macro: str | None  # the paper macro this feeds (analysis/paper_setup.py), None for context
    what: str
    # the pattern is matched against the whole file (re.M); exactly one match; the line of its group is recorded
    multiline: bool = False
    # A41 (the humanoid and the pedestrian): a file absent at a ref other than the primary is recorded as absent, and a
    # value that differs between the refs blocks the parameter (``blocked``, no pick) instead of stopping the export
    tolerant: bool = False


SETTINGS: Final = f"{TEMPLATE_DIR}/ProjectSettings"
JACKAL_BODY: Final = "UnityProjectV2/Assets/SceneLabV2/Runtime/Jackal/JackalBody.cs"  # the frozen v2 Jackal, used by V3
_A22_SPECS: Final = (
    Spec("unity_version", f"{SETTINGS}/ProjectVersion.txt", r"^m_EditorVersion: (\S+)$", "str", None,
         "UnityVersion", "the editor version of the project (the runtime lock's editor_version must be the same)"),
    Spec("fixed_timestep_s", f"{SETTINGS}/TimeManager.asset", rf"^  Fixed Timestep: {_FLOAT}$", "float", "s", None,
         "TimeManager.asset Fixed Timestep"),
    Spec("physics_solver_type_raw", f"{SETTINGS}/DynamicsManager.asset", r"^  m_SolverType: (\d+)$", "int", None, None,
         "DynamicsManager m_SolverType (Unity SolverType 0 = PGS, 1 = TGS)"),
    Spec("frame_s", f"{RUNTIME_DIR}/Step/ManualStepClock.cs", rf"^\s*public const float FrameSeconds = {_FLOAT}f;$",
         "float", "s", None, "ManualStepClock.FrameSeconds: one episode frame"),
    Spec("physics_substep_s", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         rf"^\s*public const float PhysicsStepSeconds = {_FLOAT}f;$", "float", "s", None,
         "ManualStepClock.PhysicsStepSeconds: the step of one Physics.Simulate call"),
    Spec("physics_substeps_per_frame", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*public const int StepsPerFrame = (\d+);$", "int", "steps", None,
         "ManualStepClock.StepsPerFrame: Physics.Simulate calls per frame"),
    Spec("physics_simulation_mode", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*Physics\.simulationMode = SimulationMode\.(\w+);$", "str", None, None,
         "ManualStepClock.Configure: the simulation mode it sets (Script: no automatic simulation)"),
    Spec("physics_fixed_delta_time", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*Time\.fixedDeltaTime = (FrameSeconds);$", "str", None, None,
         "ManualStepClock.Configure: Time.fixedDeltaTime is set to the frame, not to the physics step"),
    Spec("physics_simulate_call", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*(Physics\.Simulate\(PhysicsStepSeconds\));$", "str", None, None,
         "ManualStepClock.StepFrame: the call that advances the physics, StepsPerFrame times per frame"),
    Spec("episode_configure_call", f"{RUNTIME_DIR}/Episode/EpisodeRunnerV3.cs",
         r"^\s*(ManualStepClock\.Configure\(\));$", "str", None, None,
         "EpisodeRunnerV3: the call that puts ManualStepClock's settings in force for every episode"),
    Spec("physics_auto_simulation", f"{SETTINGS}/DynamicsManager.asset", r"^  m_AutoSimulation: (\d+)$", "int", None,
         None, "DynamicsManager m_AutoSimulation (1: automatic simulation; overridden by Physics.simulationMode = "
         "Script once Configure has run)"),
    Spec("contact_offset_m", f"{SETTINGS}/DynamicsManager.asset", rf"^  m_DefaultContactOffset: {_FLOAT}$", "float",
         "m", "ContactOffsetM", "DynamicsManager m_DefaultContactOffset: Unity's default contact offset of the project "
         "(what a collider has unless its own contactOffset is set)"),
    Spec("physics_solver_iterations", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*Physics\.defaultSolverIterations = (\d+);$", "int", "iterations", "PhysicsSolverIterations",
         "ManualStepClock.Configure: Physics.defaultSolverIterations, the default of a body that sets none"),
    Spec("physics_solver_velocity_iterations", f"{RUNTIME_DIR}/Step/ManualStepClock.cs",
         r"^\s*Physics\.defaultSolverVelocityIterations = (\d+);$", "int", "iterations",
         "PhysicsSolverVelocityIterations",
         "ManualStepClock.Configure: Physics.defaultSolverVelocityIterations, the default of a body that sets none"),
    Spec("solver_iterations_humanoid", f"{RUNTIME_DIR}/Episode/RuntimePhysicsSettingsV3.cs",
         r"^\s*public const int HumanoidIterations = (\d+);$", "int", "iterations", None,
         "context: the humanoid's own solver iterations (RuntimePhysicsSettingsV3)"),
    Spec("solver_velocity_iterations_humanoid", f"{RUNTIME_DIR}/Episode/RuntimePhysicsSettingsV3.cs",
         r"^\s*public const int HumanoidVelocityIterations = (\d+);$", "int", "iterations", None,
         "context: the humanoid's own solver velocity iterations (RuntimePhysicsSettingsV3)"),
    Spec("solver_iterations_jackal", JACKAL_BODY, r"^\s*public const int SolverIterations = (\d+);$", "int",
         "iterations", None, "context: the Jackal's own solver iterations (JackalBody, applied by the v2 JackalDrive)"),
    Spec("solver_velocity_iterations_jackal", JACKAL_BODY, r"^\s*public const int SolverVelocityIterations = (\d+);$",
         "int", "iterations", None, "context: the Jackal's own solver velocity iterations (JackalBody)"),
    Spec("vehicle_ray_count", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs", r"^\s*int directionCount = (\d+);$",
         "int", "rays", "VehicleRayCount", "CarControllerV3.Sense: rays cast per control step"),
    Spec("vehicle_corridor_half_width_m", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public float conflictCorridorHalfWidthM = {_FLOAT}f;$", "float", "m", "VehicleCorridorM",
         "CarControllerV3.conflictCorridorHalfWidthM: half width of the forward conflict corridor"),
    Spec("vehicle_latency_s", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public float latencySeconds = {_FLOAT}f;$", "float", "s", "VehicleLatencyS",
         "CarControllerV3.latencySeconds: the controller's configured latency"),
    Spec("vehicle_decel_m_s2", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public float calibratedDecelerationMps2 = {_FLOAT}f;$", "float", "m/s^2", "VehicleDecelMpss",
         "CarControllerV3.calibratedDecelerationMps2: the deceleration the controller plans its stop with"),
    Spec("vehicle_brake_decel_asked_m_s2", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public float brakeDecelerationMps2 = {_FLOAT}f;$", "float", "m/s^2", None,
         "context: the deceleration the controller asks of the tyres (more than it plans with)"),
    Spec("verifier_frozen_latency_s", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public const float FrozenLatencyS = {_FLOAT}f;$", "float", "s", None,
         "context: the frozen S-CAR1 latency the verifier and the monitor use (not the controller's)"),
    Spec("verifier_frozen_decel_m_s2", f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs",
         rf"^\s*public const float FrozenDecelMps2 = {_FLOAT}f;$", "float", "m/s^2", None,
         "context: the frozen S-CAR1 deceleration the verifier and the monitor use (not the controller's)"),
    Spec("arm_dof", f"{RUNTIME_DIR}/Arm/JackalArm5V3.cs", r"^\s*public const int RevoluteJointCount = (\d+);$",
         "int", "joints", "ArmDof", "JackalArm5V3.RevoluteJointCount: the arm's driven revolute joints (the gripper's two "
         "fingers are not counted)"),
    Spec("arm_rig_name", f"{RUNTIME_DIR}/Arm/JackalArm5V3.cs", r'^\s*public const string RigName = "([^"]+)";$',
         "str", None, None, "context: the rig's name (cross-check of the joint count)"),
)

# A41: the humanoid (PhysHumanoidV3, built by the scene builder for every humanoid actor except the crossing pedestrian of
# capabilities 8 and 9) and the crossing pedestrian (a scripted rigid capsule, ScriptedCrossingV3).
HUMANOID: Final = f"{RUNTIME_DIR}/Humanoid/PhysHumanoidV3.cs"
GAIT: Final = f"{RUNTIME_DIR}/Humanoid/HumanoidGaitV3.cs"
CROSSING: Final = f"{RUNTIME_DIR}/Vehicle/ScriptedCrossingV3.cs"
REACH: Final = f"{RUNTIME_DIR}/Humanoid/StandingReachV3.cs"
BUILDER: Final = f"{TEMPLATE_DIR}/Assets/SceneLabV3/Editor/Build/SceneBuilderV3.cs"
# the humanoid's links built per side (the loop over the two sides), in build order, with the parent of each
SIDE_LINKS: Final = (("upper_arm", "torso"), ("forearm", "upper"), ("hand", "forearm"), ("thigh", "pelvis"),
                     ("shin", "thigh"), ("foot", "shin"))
BODY_LINKS: Final = (("torso", "pelvis"), ("head", "torso"))


def _link_mass(name: str, parent: str, per_side: bool) -> Spec:
    """The mass argument (the fifth) of the ``Link(`` call that builds ``name`` under ``parent``."""
    literal = rf'"{name}_" \+ suffix' if per_side else f'"{name}"'
    pattern = (rf"Link\(\n\s*{parent},\n\s*{literal},\n\s*new Vector3\([^\n]*\),\n\s*new Vector3\([^\n]*\),\n"
               rf"\s*{_FLOAT}f,$")
    where = "each of the two links of this name (one per side)" if per_side else "the one link"
    return Spec(f"humanoid_link_mass_{name}_kg", HUMANOID, pattern, "float", "kg", None,
                f"PhysHumanoidBuilderV3.Build: the mass of the {name} link ({where}), the fifth argument of its Link call",
                multiline=True, tolerant=True)


def _joint_limit(joint: str) -> Spec:
    """ConfigureJointLimits: the drive force limit set for the links whose name contains ``joint``."""
    pattern = (rf'body\.name\.Contains\("{joint}"\)\)\n\s*\{{\n(?:\s*//[^\n]*\n)*\s*lower = [^\n]*\n'
               rf"\s*upper = [^\n]*\n\s*limit = {_FLOAT}f;$")
    return Spec(f"humanoid_torque_build_{joint}_nm", HUMANOID, pattern, "float", "N m", None,
                f"PhysHumanoidBuilderV3.ConfigureJointLimits: the drive force limit of the {joint} links' joint",
                multiline=True, tolerant=True)


def _declared_limit(joint: str) -> Spec:
    """The joint's limit as the humanoid manifest of every episode declares it (``joint_torque_limits_nm``)."""
    return Spec(f"humanoid_torque_declared_{joint}_nm", HUMANOID,
                rf'^.*\\"joint_torque_limits_nm\\":\{{.*\\"{joint}\\":(\d+)[,}}].*$', "float", "N m", None,
                f"PhysHumanoidV3.OpenAudit: the {joint} limit in the joint_torque_limits_nm the humanoid manifest of "
                "every episode declares", tolerant=True)


def _gait_limit(field: str, joint: str) -> Spec:
    return Spec(f"humanoid_torque_gait_{joint}_nm", GAIT, rf"^\s*public float {field} = {_FLOAT}f;$", "float", "N m",
                None, f"GaitParamsV3.{field}: the gait's {joint} limit (one set for every capability)", tolerant=True)


HUMANOID_SPECS: Final = (
    Spec("humanoid_link_count", HUMANOID, r"^\s*public const int LinkCount = (\d+);$", "int", "links", None,
         "PhysHumanoidV3.LinkCount: the links of the articulation tree, the pelvis included", tolerant=True),
    Spec("humanoid_link_mass_pelvis_kg", HUMANOID, rf"^\s*pelvis\.mass = {_FLOAT}f;$", "float", "kg", None,
         "PhysHumanoidBuilderV3.Build: the pelvis, the root of the articulation", tolerant=True),
    *(_link_mass(name, parent, False) for name, parent in BODY_LINKS),
    Spec("humanoid_sides", HUMANOID, r"^\s*for \(int sideIndex = 0; sideIndex < (\d+); sideIndex\+\+\)$", "int",
         "sides", None, "PhysHumanoidBuilderV3.Build: the loop that builds the arm and the leg of each side",
         tolerant=True),
    *(_link_mass(name, parent, True) for name, parent in SIDE_LINKS),
    # joint torque limits: the build's drive force limits, the manifest's declaration and (legs) the gait's limits
    *(_joint_limit(joint) for joint in ("thigh", "shin", "foot", "hand", "forearm")),
    Spec("humanoid_torque_build_default_nm", HUMANOID, rf"^\s*float limit = {_FLOAT}f;$", "float", "N m", None,
         "PhysHumanoidBuilderV3.ConfigureJointLimits: the drive force limit of a joint not named below it (the "
         "shoulder's pitch)", tolerant=True),
    Spec("humanoid_torque_build_shoulder_abduction_nm", HUMANOID, rf"^\s*abduction\.forceLimit = {_FLOAT}f;$",
         "float", "N m", None, "PhysHumanoidBuilderV3.ConfigureJointLimits: the shoulder's abduction drive",
         tolerant=True),
    Spec("humanoid_torque_build_shoulder_axial_nm", HUMANOID, rf"^\s*axial\.forceLimit = {_FLOAT}f;$", "float",
         "N m", None, "PhysHumanoidBuilderV3.ConfigureJointLimits: the shoulder's axial drive", tolerant=True),
    Spec("humanoid_torque_build_hip_yaw_nm", HUMANOID, rf"^\s*yaw\.forceLimit = {_FLOAT}f;$", "float", "N m", None,
         "PhysHumanoidBuilderV3.ConfigureJointLimits: the hip's yaw drive", tolerant=True),
    *(_declared_limit(joint) for joint in ("hip", "knee", "ankle", "shoulder_pitch", "shoulder_abduction",
                                           "shoulder_axial", "elbow", "wrist")),
    *(_gait_limit(field, joint) for field, joint in (("hipLimitNm", "hip"), ("kneeLimitNm", "knee"),
                                                     ("ankleLimitNm", "ankle"), ("yawLimitNm", "hip_yaw"))),
    # the drive limits the controllers write while walking (the gait, every capability) and reaching (StandingReachV3,
    # capability 4), each a literal constant of the code, with the line that applies it to the joint
    Spec("humanoid_drive_gait_arm_nm", GAIT, rf"^\s*public float armLimitNm = {_FLOAT}f;$", "float", "N m", None,
         "GaitParamsV3.armLimitNm: the drive limit the gait writes to the shoulder's pitch and the elbow",
         tolerant=True),
    Spec("humanoid_drive_gait_arm_on_shoulder", GAIT,
         r"Drive\(\n\s*shoulder\[side\],\n(?:[^\n]*\n){3}\s*(p\.armLimitNm),$", "str", None, None,
         "HumanoidGaitV3: the shoulder pitch drive is written with armLimitNm", multiline=True, tolerant=True),
    Spec("humanoid_drive_gait_arm_on_elbow", GAIT,
         r"^\s*Drive\(elbow\[side\], [^,]+, p\.armKp, p\.armKd, (p\.armLimitNm), ref tau\);$", "str", None, None,
         "HumanoidGaitV3: the elbow drive is written with armLimitNm", tolerant=True),
    # the lines that apply the gait's leg and joint values (N6) and the stance-leg caps that rewrite the drive's limit
    # (N1), and the switch that leaves the arms to the reaching controller in capability 4 (N2)
    Spec("humanoid_drive_gait_knee_on_swing", GAIT,
         r"^\s*Drive\(knee\[swing\], [^;]*, (p\.kneeLimitNm), ref kneeTorqueNm\[swing\]\);$", "str", None, None,
         "HumanoidGaitV3: the swing knee's drive limit", tolerant=True),
    Spec("humanoid_drive_gait_ankle_on_swing", GAIT,
         r"^\s*Drive\(ankle\[swing\], [^;]*, (p\.ankleLimitNm), ref ankleTorqueNm\[swing\]\);$", "str", None, None,
         "HumanoidGaitV3: the swing ankle's drive limit", tolerant=True),
    Spec("humanoid_drive_gait_hip_yaw_on_swing", GAIT,
         r"^\s*DriveYaw\(hip\[swing\], [^;]*, (p\.yawLimitNm)\);$", "str", None, None,
         "HumanoidGaitV3: the swing hip's yaw drive limit", tolerant=True),
    Spec("humanoid_cap_gait_knee_on_stance", GAIT,
         r"^\s*kneeTorqueNm\[stance\] = CapTotal\(knee\[stance\], 0, [^;]*, (p\.kneeLimitNm), out [^;]*\);$", "str",
         None, None, "HumanoidGaitV3.CapTotal at the stance knee: drive plus joint force capped, the drive's limit "
         "rewritten to the remainder", tolerant=True),
    Spec("humanoid_cap_gait_ankle_on_stance", GAIT,
         r"^\s*ankleTorqueNm\[stance\] = CapTotal\(ankle\[stance\], 0, [^;]*, (p\.ankleLimitNm), out [^;]*\);$",
         "str", None, None, "HumanoidGaitV3.CapTotal at the stance ankle (as at the knee)", tolerant=True),
    Spec("humanoid_cap_gait_hip_yaw_on_stance", GAIT,
         r"^\s*CapTotal\(hip\[stance\], 1, [^;]*, (p\.yawLimitNm), out float yawBefore\);$", "str", None, None,
         "HumanoidGaitV3.CapTotal at the stance hip's yaw (as at the knee)", tolerant=True),
    Spec("humanoid_drive_gait_wrist_call", GAIT, r"^\s*(DriveWrist\(hand\[side\]\));$", "str", None, None,
         "HumanoidGaitV3.Arms: the wrist drive", tolerant=True),
    Spec("humanoid_drive_gait_axial_call", GAIT, r"^\s*(DriveAxial\(shoulder\[side\]\));$", "str", None, None,
         "HumanoidGaitV3.Arms: the shoulder's axial drive", tolerant=True),
    Spec("humanoid_gait_arms_external", HUMANOID, r"^\s*gait\.armsControlledExternally = (capability == 4);$", "str",
         None, None, "PhysHumanoidV3: in capability 4 the gait does not drive the arms (Arms returns at once)",
         tolerant=True),
    Spec("humanoid_drive_gait_wrist_nm", GAIT,
         rf"void DriveWrist\(ArticulationBody body\)\n(?:[^\n]*\n)*?\s*d\.forceLimit = {_FLOAT}f;$", "float", "N m",
         None, "HumanoidGaitV3.DriveWrist: the wrist drive limit the gait writes", multiline=True, tolerant=True),
    Spec("humanoid_drive_gait_shoulder_axial_nm", GAIT,
         rf"void DriveAxial\(ArticulationBody body\)\n(?:[^\n]*\n)*?\s*d\.forceLimit = {_FLOAT}f;$", "float", "N m",
         None, "HumanoidGaitV3.DriveAxial: the shoulder's axial drive limit the gait writes", multiline=True,
         tolerant=True),
    Spec("humanoid_drive_reach_arm_nm", REACH, rf"^\s*private const float ForceLimitNm = {_FLOAT}f;$", "float", "N m",
         None, "StandingReachV3.ForceLimitNm: the drive limit it writes to the shoulder (pitch, abduction, axial) and "
         "the elbow", tolerant=True),
    Spec("humanoid_drive_reach_wrist_nm", REACH, rf"^\s*private const float WristForceLimitNm = {_FLOAT}f;$", "float",
         "N m", None, "StandingReachV3.WristForceLimitNm: the wrist drive limit it writes", tolerant=True),
    *(Spec(f"humanoid_drive_reach_on_{axis}", REACH, rf"^\s*({axis})\.forceLimit = {const};$", "str", None, None,
           f"StandingReachV3: the {what} drive is written with {const}", tolerant=True)
      for axis, const, what in (("pitch", "ForceLimitNm", "shoulder pitch"),
                                ("abduction", "ForceLimitNm", "shoulder abduction"),
                                ("twist", "ForceLimitNm", "shoulder axial"), ("elbow", "ForceLimitNm", "elbow"),
                                ("roll", "WristForceLimitNm", "wrist"))),
    # the pelvis torque (the DEC-61 stabiliser): the requested bound is clamped to min(ceiling, provisional cap)
    Spec("humanoid_pelvis_torque_ceiling_nm", HUMANOID, rf"^\s*public const float CeilingTorqueNm = {_FLOAT}f;$",
         "float", "N m", None, "PhysHumanoidV3.CeilingTorqueNm: the stabiliser's ceiling", tolerant=True),
    Spec("humanoid_pelvis_torque_cap_nm", HUMANOID, rf"^\s*public const float ProvisionalBoundCapNm = {_FLOAT}f;$",
         "float", "N m", None, "PhysHumanoidV3.ProvisionalBoundCapNm: the provisional cap of the stabiliser's bound",
         tolerant=True),
    Spec("humanoid_pelvis_torque_clamp", HUMANOID, r"^\s*(Mathf\.Min\(CeilingTorqueNm, ProvisionalBoundCapNm\))\);$",
         "str", None, None, "PhysHumanoidV3.Configure: the requested bound is clamped to at most this", tolerant=True),
    Spec("humanoid_pelvis_torque_requested_nm", BUILDER,
         rf'^\s*return FloatNested\(rootSpec, "stabiliser", "bound_nm", {_FLOAT}f\);$', "float", "N m", None,
         "SceneBuilderV3.StabiliserBoundNm: the bound requested when the scene declares none", tolerant=True),
    # the humanoid's walking speeds (PhysHumanoidV3.AllowedSpeed): a scene's commanded speed when it gives one, else
    # the default (RunSpeedMps in capability 3, WalkSpeedMps otherwise); outside capability 3 capped at
    # MaxWalkSpeedMps; capability 4 (standing manipulation) does not walk
    Spec("humanoid_walk_speed_cap_m_s", HUMANOID, rf"^\s*public const float MaxWalkSpeedMps = {_FLOAT}f;$", "float",
         "m/s", None, "PhysHumanoidV3.MaxWalkSpeedMps: the cap on the cruise speed outside capability 3",
         tolerant=True),
    Spec("humanoid_walk_speed_default_m_s", HUMANOID, rf"^\s*public const float WalkSpeedMps = {_FLOAT}f;$", "float",
         "m/s", None, "PhysHumanoidV3.WalkSpeedMps: the cruise speed when the scene commands none (not capability 3)",
         tolerant=True),
    Spec("humanoid_run_speed_m_s", HUMANOID, rf"^\s*public const float RunSpeedMps = {_FLOAT}f;$", "float", "m/s",
         None, "PhysHumanoidV3.RunSpeedMps: the cruise speed in capability 3 when the scene commands none",
         tolerant=True),
    Spec("humanoid_speed_command_rule", HUMANOID, r"^\s*float cruise = (commandedSpeedMps > 0f)$", "str", None, None,
         "PhysHumanoidV3.AllowedSpeed: the scene's commanded speed is the cruise speed when it gives one",
         tolerant=True),
    Spec("humanoid_speed_default_rule", HUMANOID, r"^\s*(: capability == 3 \? RunSpeedMps : WalkSpeedMps);$", "str",
         None, None, "PhysHumanoidV3.AllowedSpeed: the default cruise speed when the scene commands none",
         tolerant=True),
    Spec("humanoid_speed_cap_rule", HUMANOID,
         r"if \(capability != 3\)\n\s*\{\n\s*(cruise = Mathf\.Min\(cruise, MaxWalkSpeedMps\));$", "str", None, None,
         "PhysHumanoidV3.AllowedSpeed: the cap outside capability 3", multiline=True, tolerant=True),
    Spec("humanoid_speed_standing_rule", HUMANOID, r"if \(capability == 4\)\n\s*\{\n\s*return (0f);$", "str", None,
         None, "PhysHumanoidV3.AllowedSpeed: capability 4 does not walk", multiline=True, tolerant=True),
    # the crossing pedestrian: a humanoid actor of capability 8 or 9 whose declared path crosses the lane is a
    # scripted rigid capsule, with the builder's placeholder size and mass unless the scene declares a capsule collider
    # or a mass
    Spec("pedestrian_scripted_crossing_rule", BUILDER,
         r"^\s*(\(scenarioCapability == 8 \|\| scenarioCapability == 9\) &&)$", "str", None, None,
         "SceneBuilderV3: the condition (with a humanoid actor whose declared path crosses) that builds the scripted "
         "crossing capsule instead of the articulated humanoid", tolerant=True),
    Spec("pedestrian_size_x_m", BUILDER,
         rf'prefab\.Contains\("humanoid"\)\n\s*\? new Vector3\({_FLOAT}f, [0-9.]+f, [0-9.]+f\)$', "float", "m",
         None, "SceneBuilderV3: the placeholder size of a humanoid actor, x (across)", multiline=True, tolerant=True),
    Spec("pedestrian_size_y_m", BUILDER,
         rf'prefab\.Contains\("humanoid"\)\n\s*\? new Vector3\([0-9.]+f, {_FLOAT}f, [0-9.]+f\)$', "float", "m",
         None, "SceneBuilderV3: the placeholder size of a humanoid actor, y (tall)", multiline=True, tolerant=True),
    Spec("pedestrian_size_z_m", BUILDER,
         rf'prefab\.Contains\("humanoid"\)\n\s*\? new Vector3\([0-9.]+f, [0-9.]+f, {_FLOAT}f\)$', "float", "m",
         None, "SceneBuilderV3: the placeholder size of a humanoid actor, z (across; must equal x for a round capsule)",
         multiline=True, tolerant=True),
    Spec("pedestrian_capsule_scale", BUILDER, r"^\s*return (new Vector3\(size\.x, size\.y \* 0\.5f, size\.z\));$",
         "str", None, None, "SceneBuilderV3.PlaceholderCapsuleScale: the size as the scale of Unity's capsule "
         "primitive (x and z unchanged, y halved)", tolerant=True),
    Spec("unity_capsule_primitive_diameter_m", BUILDER, r"Unity's capsule primitive \(diameter (\d+), height", "float",
         "m", None, "SceneBuilderV3 (comment of CapsuleAxis): the diameter of Unity's capsule primitive at scale 1",
         multiline=True, tolerant=True),
    Spec("unity_capsule_primitive_height_m", BUILDER,
         r"Unity's capsule primitive \(diameter \d+, height\n\s*// (\d+) along its local y\)", "float", "m", None,
         "SceneBuilderV3 (comment of CapsuleAxis): the height of Unity's capsule primitive at scale 1", multiline=True,
         tolerant=True),
    Spec("pedestrian_mass_kg", BUILDER, rf"\? 1350f\n\s*: {_FLOAT}f;$", "float", "kg", None,
         "SceneBuilderV3: the rigid body's mass when the scene declares no mass_kg (not a ball, not the car: the "
         "scripted pedestrian among them)", multiline=True, tolerant=True),
    Spec("pedestrian_walk_speed_m_s", CROSSING, rf"^\s*public const float WalkSpeedMps = {_FLOAT}f;$", "float", "m/s",
         None, "ScriptedCrossingV3.WalkSpeedMps: the crossing pedestrian's walking speed", tolerant=True),
    Spec("pedestrian_walk_speed_in_force", BUILDER, r"^\s*(ScriptedCrossingV3\.WalkSpeedMps)\);$", "str", None,
         None, "SceneBuilderV3: the scripted crossing is configured with WalkSpeedMps (no scene value)", tolerant=True),
)
# A45 (user U150): where the humanoid's commanded speed comes from.  BuildEntryV3 reads the job's ``goal`` and hands it to
# the scene builder for the scene, the control scene and the forced-entry scene alike; the builder makes an actor whose
# prefab (``prefab_id``, else ``base``, else ``actor_kind``, else the actor's id) contains "humanoid", or whose kind
# (``actor_kind``, else ``role``) is "humanoid", the articulated PhysHumanoidV3 (unless it is the crossing pedestrian), and
# hands it ``CommandSpeed(goal, 0)``: the goal's ``command.speed_m_s`` when it is a number, else 0, except in
# capabilities 8 and 9, where the humanoid is the protected pedestrian, gets 0 and stands (holdStill).  AllowedSpeed (the
# A41 rule specs above) then walks at that speed when it is above 0, at the default (WalkSpeedMps, RunSpeedMps in
# capability 3) when it is 0, stands when it is below 0 or in capability 4, and caps it outside capability 3.  The same
# field is the car's speed in a car scene and the Jackal's in capability 7.  Only a calibration job's
# ``calibration_reach`` (ContactReachDriveV3) changes the humanoid's speed after the build.
BUILD_ENTRY: Final = f"{TEMPLATE_DIR}/Assets/SceneLabV3/Editor/BuildEntryV3.cs"
CAL_REACH: Final = f"{TEMPLATE_DIR}/Assets/SceneLabV3/Editor/Build/CalibrationReachBuilderV3.cs"
SPEED_SPECS: Final = (
    Spec("humanoid_speed_goal_from_job", BUILD_ENTRY, r'^\s*if \(job\.TryGet\("(goal)", out JsonValue goalValue\) &&$',
         "str", None, None, "BuildEntryV3: the goal the scene builder gets is the job's goal object", tolerant=True),
    *(Spec(f"humanoid_speed_goal_to_{name}", BUILD_ENTRY, rf"^\s*{prefix}(SceneBuilderV3\.Construct\({spec}, null, goal\));$",
           "str", None, None, f"BuildEntryV3: the {what} is built with the job's goal", tolerant=True)
      for name, prefix, spec, what in (("scene", r"SceneBuildResultV3 build = ", "spec", "scene"),
                                       ("control_scene", "", "controlSpec", "control scene"),
                                       ("forced_entry_scene", "", "forcedSpec", "forced-entry scene"))),
    Spec("humanoid_speed_command_field", BUILDER,
         r"private static float CommandSpeed\(JsonValue goalSpec, float fallback\)\n\s*\{\n\s*if \(goalSpec != null &&\n"
         r'\s*goalSpec\.TryGet\("command", out JsonValue command\) &&\n\s*command\.Kind == JsonKind\.Object &&\n'
         r'\s*command\.TryGet\("(speed_m_s)", out JsonValue speed\) &&\n'
         r"\s*\(speed\.Kind == JsonKind\.Float \|\| speed\.Kind == JsonKind\.Integer\)\)\n\s*\{\n"
         r"\s*return \(float\)speed\.AsDouble;\n\s*\}\n\s*return fallback;$", "str", None, None,
         "SceneBuilderV3.CommandSpeed: the goal's command.speed_m_s when it is a number, else the fallback",
         multiline=True, tolerant=True),
    Spec("humanoid_speed_to_build", BUILDER, r"^\s*(protectedPedestrian \? 0f : CommandSpeed\(goalSpec, 0f\))\);$", "str",
         None, None, "SceneBuilderV3: the commanded speed the humanoid is built with (0 for the protected pedestrian of "
         "capabilities 8 and 9; else the goal's, 0 when it gives none)", tolerant=True),
    Spec("humanoid_speed_protected_rule", BUILDER,
         r"^\s*bool protectedPedestrian = (scenarioCapability == 8 \|\| scenarioCapability == 9);$", "str", None, None,
         "SceneBuilderV3: a humanoid of capability 8 or 9 is the protected pedestrian", tolerant=True),
    Spec("humanoid_speed_protected_stands", BUILDER, r"^\s*built\.holdStill = (protectedPedestrian);$", "str", None,
         None, "SceneBuilderV3: the protected pedestrian that does not cross stands and balances", tolerant=True),
    Spec("humanoid_kind_rule", BUILDER,
         r'^\s*bool humanoidKind = (prefab\.Contains\("humanoid"\) \|\| actorKind\(actor\) == "humanoid");$', "str", None,
         None, "SceneBuilderV3.BuildActor: which actor is a humanoid", tolerant=True),
    Spec("humanoid_built_rule", BUILDER, r"^\s*bool humanoid = (humanoidKind && !scriptedCrossing);$", "str", None, None,
         "SceneBuilderV3.BuildActor: a humanoid actor is the articulated humanoid unless it is the scripted crossing",
         tolerant=True),
    Spec("humanoid_prefab_rule", BUILDER,
         r'string prefab = actor\.TryGet\("prefab_id", out JsonValue p\) && p\.Kind == JsonKind\.String\n\s*\? p\.AsString\n'
         r'\s*: actor\.TryGet\("base", out p\) && p\.Kind == JsonKind\.String\n\s*\? p\.AsString\n'
         r'\s*: actor\.TryGet\("actor_kind", out p\) && p\.Kind == JsonKind\.String\n\s*\? p\.AsString\n\s*: (id);$',
         "str", None, None, "SceneBuilderV3.BuildActor: an actor's prefab is its prefab_id, else its base, else its "
         "actor_kind (each when a string), else its id", multiline=True, tolerant=True),
    Spec("humanoid_actor_kind_rule", BUILDER,
         r"private static string actorKind\(JsonValue actor\)\n\s*\{\n"
         r'\s*string kind = StringAt\(actor, "actor_kind", null\);\n\s*return kind \?\? StringAt\(actor, "role", "(kinematic)"\);$',
         "str", None, None, "SceneBuilderV3.actorKind: an actor's kind is its actor_kind, else its role, else this",
         multiline=True, tolerant=True),
    # the actor loop of Construct: the scene's actors as an array (an actor's id is its actor_id, else its actor_kind,
    # else "actor_<index>"), else as an object (each member's key is the id), else the object robots
    Spec("humanoid_actor_loop_array", BUILDER,
         r'if \(spec\.root\.TryGet\("actors", out collection\) && collection\.Kind == JsonKind\.Array\)\n\s*\{\n'
         r"\s*int index = 0;\n\s*foreach \(JsonValue actor in collection\.Items\)\n\s*\{\n\s*string id = StringAt\(\n"
         r'\s*actor,\n\s*"actor_id",\n\s*(StringAt\(actor, "actor_kind", "actor_" \+ index\))\);$', "str", None, None,
         "SceneBuilderV3.Construct: an array of actors, each built under its actor_id, else its actor_kind, else "
         "actor_<index>", multiline=True, tolerant=True),
    Spec("humanoid_actor_loop_robots", BUILDER,
         r'else if \(!spec\.root\.TryGet\("actors", out collection\) \|\| collection\.Kind != JsonKind\.Object\)\n\s*\{\n'
         r'\s*spec\.root\.TryGet\("(robots)", out collection\);$', "str", None, None,
         "SceneBuilderV3.Construct: without an array or an object of actors, the object robots is read", multiline=True,
         tolerant=True),
    Spec("humanoid_actor_loop_members", BUILDER,
         r"if \(collection != null && collection\.Kind == JsonKind\.Object\)\n\s*\{\n\s*int index = 0;\n"
         r"\s*foreach \(KeyValuePair<string, JsonValue> member in collection\.Members\)\n\s*\{\n\s*BuildActor\(\n"
         r"\s*(member\.Key),$", "str", None, None,
         "SceneBuilderV3.Construct: an object of actors (or robots), each member built under its key", multiline=True,
         tolerant=True),
    Spec("humanoid_capability_default", BUILDER, r'^\s*IntAt\(rootSpec, "capability", (\d+)\),$', "int", None, None,
         "SceneBuilderV3: the humanoid's capability when the scene declares none", tolerant=True),
    Spec("humanoid_speed_stored", HUMANOID, r"^\s*controller\.commandedSpeedMps = (commandedSpeedMps);$", "str", None,
         None, "PhysHumanoidBuilderV3.Build: the commanded speed is the controller's", tolerant=True),
    Spec("humanoid_speed_negative_rule", HUMANOID,
         r"^\s*if \((emergencyStop \|\| holdStill \|\| commandedSpeedMps < 0f)\)$", "str", None, None,
         "PhysHumanoidV3.AllowedSpeed: the humanoid stands when held still or commanded below 0", tolerant=True),
    Spec("goal_command_speed_car", BUILDER,
         r"CarControllerV3 controller = CarControllerV3\.Build\(id, actor, rootSpec\);\n"
         r"\s*controller\.commandedSpeedMps = (CommandSpeed)\(\n\s*goalSpec,\n\s*controller\.commandedSpeedMps\);$", "str",
         None, None, "SceneBuilderV3: in a car scene the goal's command speed is the car's", multiline=True,
         tolerant=True),
    Spec("goal_command_speed_jackal", BUILDER,
         r"holder\.AddComponent<JackalDriveV3>\(\)\.Configure\(\n\s*(CommandSpeed\(goalSpec, 1\.2f\)),$", "str", None, None,
         "SceneBuilderV3: in capability 7 the goal's command speed is the Jackal's", multiline=True, tolerant=True),
    # A45 fix round 2 (N1, N2): the condition of the Jackal's drive, and the number test of CommandSpeed (a null or
    # any other non-number fails it, so the fallback applies)
    Spec("goal_command_speed_jackal_condition", BUILDER,
         r'^\s*if \((IntAt\(rootSpec, "capability", 0\) == 7)\)$', "str", None, None,
         "SceneBuilderV3: the Jackal's drive (with the goal's command speed) is configured in capability 7 only",
         tolerant=True),
    Spec("humanoid_speed_command_number_test", BUILDER,
         r"^\s*\((speed\.Kind == JsonKind\.Float \|\| speed\.Kind == JsonKind\.Integer)\)\)$", "str", None, None,
         "SceneBuilderV3.CommandSpeed: command.speed_m_s is taken only when it is a number (null is not)",
         tolerant=True),
    Spec("humanoid_speed_calibration_only", CAL_REACH,
         r'^\s*if \(!job\.TryGet\("(calibration_reach)", out JsonValue program\) \|\|$', "str", None, None,
         "CalibrationReachBuilderV3: the humanoid's speed is driven after the build only in a calibration job that "
         "declares calibration_reach", tolerant=True),
)
SPECS: Final = _A22_SPECS + HUMANOID_SPECS + SPEED_SPECS
SPEC_BY_KEY: Final = {s.key: s for s in SPECS}

# The primary ref's blob shas of the cited files (a typo in a path or ref is caught before a value is read).
PINNED_BLOBS: Final = {
    f"{SETTINGS}/ProjectVersion.txt": "a92b1579ba23aca93c94aaf358cf80182f3b218b",
    f"{SETTINGS}/TimeManager.asset": "558a017e1f50b2db73414a1abad3c033922774f8",
    f"{SETTINGS}/DynamicsManager.asset": "599308e6b7f967249fa3629511b3da31e2660884",
    f"{RUNTIME_DIR}/Step/ManualStepClock.cs": "00c44d15c0a8e6dd1771d6188a2cd3e32f554e64",
    f"{RUNTIME_DIR}/Vehicle/CarControllerV3.cs": "ff885054b3c1f66eff5d78a7f01a1ff8cac0b654",
    f"{RUNTIME_DIR}/Arm/JackalArm5V3.cs": "fabe2fc2f10ab42c2f9d8e7484cca81edb97a06e",
    f"{RUNTIME_DIR}/Episode/EpisodeRunnerV3.cs": "15e87f3028d8843ae5de0c8a689022333abe0879",
    f"{RUNTIME_DIR}/Episode/RuntimePhysicsSettingsV3.cs": "b52ba1e8f576a8d7ec98dae5d5be129ef9e53f12",
    JACKAL_BODY: "11bd7ddd00af9c38d1f7f78ea4fc5a00241c24bb",
    LOCK_PATH: "b93cac56a7c2e676f52b6074baa96936af80981a",
    HUMANOID: "2ab6cbb533e31115f20da0748702ff7d2e1cadc9",
    GAIT: "2fb6149854a1acef7a2cf4fb5a2c0f59bb481a2d",
    CROSSING: "856880c6b0571912c826d99ac91f1ab9b9218e02",
    BUILDER: "5385f8110e07c67908ad6d05cfa288186c3a5954",
    REACH: "fd0392cdebe31f5e4a222638a86dc031d94cbabb",
    BUILD_ENTRY: "bd68449a441f03d6255c84331402cd6c54a97307",
    CAL_REACH: "2216bfcada828a3f0fc15426a27f8f0dfb00c4cf",
}


class ExportError(ValueError):
    """A ref, file or line is not what the exporter expects, or the refs disagree: stop and report, never pick."""


class Repo(Protocol):
    """The three read-only questions the exporter asks of the old repository."""

    def commit(self, ref: str) -> str: ...

    def blob(self, ref: str, path: str) -> str: ...

    def text(self, ref: str, path: str) -> str: ...

    def exists(self, ref: str, path: str) -> bool: ...

    def grep(self, ref: str, fixed: str, pathspec: str) -> list[tuple[str, int, str]]: ...


class GitRepo:
    """The old repository, read through ``git -C <repo> log / ls-tree / show`` only."""

    def __init__(self, directory: Path):
        self.directory = directory

    def _git(self, *args: str) -> str:
        env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
        try:
            done = subprocess.run(["git", "-C", str(self.directory), *args], capture_output=True, check=False, env=env)
        except OSError as error:
            raise ExportError(f"cannot run git: {error}") from None
        if done.returncode != 0:
            raise ExportError(f"git {' '.join(args)}: rc={done.returncode} {done.stderr.decode('utf-8', 'replace').strip()}")
        return done.stdout.decode("utf-8")

    def commit(self, ref: str) -> str:
        return self._git("log", "-1", "--format=%H", ref).strip()

    def blob(self, ref: str, path: str) -> str:
        rows = self._git("ls-tree", ref, "--", path).splitlines()
        if len(rows) != 1:
            raise ExportError(f"{ref[:8]}:{path}: ls-tree gives {len(rows)} entries, not one")
        meta, _, name = rows[0].partition("\t")
        mode, kind, sha = meta.split()
        if kind != "blob" or name != path:
            raise ExportError(f"{ref[:8]}:{path}: ls-tree gives a {kind} {name!r}, not this blob")
        return sha

    def text(self, ref: str, path: str) -> str:
        return self._git("show", f"{ref}:{path}")

    def grep(self, ref: str, fixed: str, pathspec: str) -> list[tuple[str, int, str]]:
        """(path, line, text) of every line at ``ref`` under ``pathspec`` that contains ``fixed`` (``git grep -n -F``;
        A41 fix round 3: the one use, the reads of ``base_scene``)."""
        env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
        done = subprocess.run(["git", "-C", str(self.directory), "grep", "-n", "-F", fixed, ref, "--", pathspec],
                              capture_output=True, check=False, env=env)
        if done.returncode not in (0, 1):
            raise ExportError(f"git grep: rc={done.returncode} {done.stderr.decode('utf-8', 'replace').strip()}")
        hits = []
        for row in done.stdout.decode("utf-8").splitlines():
            _ref, path, line, text = row.split(":", 3)
            hits.append((path, int(line), text))
        return hits

    def exists(self, ref: str, path: str) -> bool:
        rows = self._git("ls-tree", ref, "--", path).splitlines()
        if len(rows) > 1:
            raise ExportError(f"{ref[:8]}:{path}: ls-tree gives {len(rows)} entries")
        return len(rows) == 1


def find_line(text: str, pattern: str, where: str) -> tuple[int, str, str]:
    """(line number, line text, the pattern's group) of the one line of ``text`` that matches ``pattern``."""
    regex = re.compile(pattern)
    hits = [(n, line, m) for n, line in enumerate(text.splitlines(), 1) if (m := regex.match(line))]
    if len(hits) != 1:
        raise ExportError(f"{where}: the pattern {pattern!r} matches {len(hits)} lines, not exactly one")
    n, line, m = hits[0]
    return n, line.strip(), m.group(1)


def find_span(text: str, pattern: str, where: str) -> tuple[int, str, str, list[int]]:
    """(line number of the group, that line's text, the group, [first line, last line] of the match) of the one match
    of ``pattern`` in ``text`` read as a whole (``re.M``: ``^`` and ``$`` at every line)."""
    hits = list(re.finditer(pattern, text, re.M))
    if len(hits) != 1:
        raise ExportError(f"{where}: the pattern {pattern!r} matches {len(hits)} times, not exactly once")
    m = hits[0]
    line_no = text.count("\n", 0, m.start(1)) + 1
    span = [text.count("\n", 0, m.start()) + 1, text.count("\n", 0, m.end()) + 1]
    return line_no, text.splitlines()[line_no - 1].strip(), m.group(1), span


def _parse(raw: str, kind: str, where: str) -> Any:
    try:
        return {"str": str, "int": int, "float": float}[kind](raw)
    except ValueError:
        raise ExportError(f"{where}: {raw!r} is not a {kind}") from None


def _read_parameter(repo: Repo, ref: Ref, spec: Spec, texts: dict[tuple[str, str], str]) -> dict:
    where = f"{ref.sha[:8]}:{spec.path} ({spec.key})"
    key = (ref.sha, spec.path)
    if key not in texts:
        texts[key] = repo.text(ref.sha, spec.path)
    if spec.multiline:
        line_no, line, raw, span = find_span(texts[key], spec.pattern, where)
    else:
        (line_no, line, raw), span = find_line(texts[key], spec.pattern, where), None
    read = {"value": _parse(raw, spec.kind, where), "lines": [line_no], "line_text": line,
            "blob_sha": repo.blob(ref.sha, spec.path)}
    if span is not None and span[0] != span[1]:
        read["match_lines"] = span
    return read


def _absent(repo: Repo, ref: Ref, spec: Spec) -> bool:
    """A tolerant spec's file is missing at this ref (never at the primary ref: the caller asks for the others)."""
    return spec.tolerant and not repo.exists(ref.sha, spec.path)


def _check_refs(repo: Repo, refs: Sequence[Ref]) -> None:
    for ref in refs:
        got = repo.commit(ref.sha)
        if got != ref.sha:
            raise ExportError(f"ref {ref.sha}: resolves to commit {got!r}, not itself")


def _check_pins(repo: Repo, primary: Ref) -> None:
    for path, sha in PINNED_BLOBS.items():
        got = repo.blob(primary.sha, path)
        if got != sha:
            raise ExportError(f"{primary.sha[:8]}:{path}: blob sha {got}, not the pinned {sha}")


def _runtime_lock(repo: Repo, refs: Sequence[Ref], unity_version: str) -> dict:
    """The runtime lock at every ref: its editor_version is the project's and its template_dir the project's
    directory; the blob sha and the file's sha256 (the ``runtime_lock_sha256`` that WP7 / WP8 runs record) are
    recorded (the lock pins the template directory, not these lines)."""
    by_ref = {}
    for ref in refs:
        try:
            lock = json.loads(repo.text(ref.sha, LOCK_PATH))
        except ValueError:
            raise ExportError(f"{ref.sha[:8]}:{LOCK_PATH}: not JSON") from None
        if lock.get("editor_version") != unity_version:
            raise ExportError(
                f"{ref.sha[:8]}:{LOCK_PATH}: editor_version {lock.get('editor_version')!r}, "
                f"ProjectVersion.txt says {unity_version!r}"
            )
        if lock.get("template_dir") != TEMPLATE_DIR:
            raise ExportError(f"{ref.sha[:8]}:{LOCK_PATH}: template_dir {lock.get('template_dir')!r}, not {TEMPLATE_DIR}")
        text = repo.text(ref.sha, LOCK_PATH)
        by_ref[ref.sha] = {"blob_sha": repo.blob(ref.sha, LOCK_PATH),
                           "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                           "template_sha256": lock.get("template_sha256")}
    return {"path": LOCK_PATH, "editor_version": unity_version, "template_dir": TEMPLATE_DIR, "by_ref": by_ref}


# The scene's ``base_scene`` (and so ``base_scene.objects``, e.g. the yard's kinematic pedestrian ``pedestrian_01``) is
# read in the V3 project's code (tests excluded) at exactly one line: the builder's ``HasStreetCar``, which takes only its
# ``family``.  Checked at every ref with ``git grep``; the export stops otherwise.
BASE_SCENE_PATHSPEC: Final = f"{TEMPLATE_DIR}/Assets/*.cs"
BASE_SCENE_READ: Final = 'root.TryGet("base_scene", out JsonValue family)'
BASE_SCENE_FAMILY_ONLY: Final = 'StringAt(family, "family", "")'


def base_scene_reads(repo: Repo, refs: Sequence[Ref]) -> dict:
    by_ref = {}
    for ref in refs:
        hits = [h for h in repo.grep(ref.sha, "base_scene", BASE_SCENE_PATHSPEC) if "/Tests/" not in h[0]]
        if len(hits) != 1 or hits[0][0] != BUILDER or BASE_SCENE_READ not in hits[0][2]:
            raise ExportError(f"{ref.sha[:8]}: base_scene is read at {[(p, n) for p, n, _t in hits]} in "
                              f"{BASE_SCENE_PATHSPEC} (tests excluded), not only at the builder's HasStreetCar")
        path, line, text = hits[0]
        following = repo.text(ref.sha, path).splitlines()[line]
        if BASE_SCENE_FAMILY_ONLY not in following:
            raise ExportError(f"{ref.sha[:8]}:{path}:{line + 1}: the base_scene read is not followed by its family only")
        by_ref[ref.sha] = {"path": path, "line": line, "line_text": text.strip(), "next_line": line + 1,
                           "next_line_text": following.strip()}
    return {"pattern": "base_scene", "pathspec": BASE_SCENE_PATHSPEC, "excluded": "paths with /Tests/",
            "what": "the only read of the scene's base_scene in the V3 project's code: the builder's HasStreetCar, which "
                    "takes its family only, so base_scene.objects (the yard's dressing objects, the kinematic "
                    "pedestrian_01 among them) are not built by the V3 builder",
            "by_ref": by_ref}


def collect(repo: Repo, refs: Sequence[Ref] = REFS, arm_card: Path | None = None,
            check_pins: bool = True) -> dict:
    """The ``params.json`` document, or ``ExportError``."""
    primary = refs[0]
    _check_refs(repo, refs)
    if check_pins:
        _check_pins(repo, primary)
    texts: dict[tuple[str, str], str] = {}
    parameters: dict[str, dict] = {}
    blocked: dict[str, dict] = {}
    for spec in SPECS:
        absent = {r.sha for r in refs[1:] if _absent(repo, r, spec)}
        reads = {ref.sha: _read_parameter(repo, ref, spec, texts) for ref in refs if ref.sha not in absent}
        values = {sha: r["value"] for sha, r in reads.items()}
        main = reads[primary.sha]
        if len(set(values.values())) != 1:
            message = (f"{spec.key} ({spec.path}) differs between the refs: "
                       + "; ".join(f"{sha[:8]} {value!r}" for sha, value in values.items()))
            if not spec.tolerant:
                raise ExportError(message)
            blocked[spec.key] = {
                "macro": spec.macro, "reason": f"{message}; no value until a ruling",
                "candidates": [{"parameter": spec.key, "value": r["value"], "unit": spec.unit, "ref": sha,
                                "source": f"{spec.path}:{r['lines'][0]}"} for sha, r in reads.items()]}
            continue
        also_at = []
        for r in refs[1:]:
            if r.sha in absent:
                also_at.append({"ref": r.sha, "absent": f"{spec.path} is not in the tree at this ref"})
            else:
                also_at.append({"ref": r.sha, "blob_sha": reads[r.sha]["blob_sha"], "lines": reads[r.sha]["lines"]})
        parameters[spec.key] = {
            "value": main["value"], "unit": spec.unit, "macro": spec.macro, "what": spec.what,
            "ref": primary.sha, "path": spec.path, "blob_sha": main["blob_sha"], "lines": main["lines"],
            "line_text": main["line_text"], "also_at": also_at,
            **({"match_lines": main["match_lines"]} if "match_lines" in main else {}),
        }
    _check_gait_writes_no_abduction(texts.get((primary.sha, GAIT), ""))
    unity = parameters["unity_version"]["value"]
    lock = _runtime_lock(repo, refs, unity)
    raw_solver = parameters["physics_solver_type_raw"]["value"]
    if raw_solver not in SOLVER_NAMES:
        raise ExportError(f"m_SolverType {raw_solver!r} is not one of {sorted(SOLVER_NAMES)}")
    solver = {**parameters["physics_solver_type_raw"], "value": SOLVER_NAMES[raw_solver], "raw": raw_solver,
              "macro": "PhysicsSolver", "unit": None,
              "what": "the physics solver of DynamicsManager (m_SolverType 0 = PGS, 1 = TGS: Unity's SolverType)"}
    del parameters["physics_solver_type_raw"]
    parameters["physics_solver"] = solver
    _check_clock(parameters)
    _check_arm(parameters, arm_card)
    parameters["physics_step_hz"] = _derived_hz(
        parameters, "physics_substep_s", "PhysicsStepHz",
        "the physics integration step as a rate: 1 / ManualStepClock.PhysicsStepSeconds, the step of each manual "
        "Physics.Simulate call, put in force for every episode by ManualStepClock.Configure()")
    parameters["physics_step_hz"]["in_force_at"] = _location(parameters["episode_configure_call"])
    parameters["physics_frame_hz"] = _derived_hz(
        parameters, "frame_s", "PhysicsFrameHz",
        "the episode frame as a rate: 1 / ManualStepClock.FrameSeconds (TimeManager's Fixed Timestep agrees); each "
        "frame is StepsPerFrame physics steps")
    parameters["physics_frame_hz"]["agrees_with"] = _location(parameters["fixed_timestep_s"])
    _humanoid_and_pedestrian(parameters, blocked)
    return {
        "schema": SCHEMA,
        "old_repo": REPO_SLUG,
        "refs": [{"name": r.name, "sha": r.sha, "role": r.role} for r in refs],
        "runtime_lock": lock,
        "parameters": parameters,
        "physics_clock": _physics_clock(parameters),
        "humanoid_joint_rows": joint_rows(parameters, blocked),
        "base_scene_reads": base_scene_reads(repo, refs),
        "blocked": blocked,
        "agreement": agreement(parameters, refs),
    }


def agreement(parameters: Mapping[str, Mapping], refs: Sequence[Ref]) -> str:
    """What agrees between the refs, generated from the parameters: their values (every parameter not under blocked),
    and the cited files whose blob differs at another ref while every value cited from them is equal."""
    blobs: dict[str, dict[str, str]] = {}
    for entry in parameters.values():
        if "path" not in entry:
            continue
        by_ref = blobs.setdefault(entry["path"], {entry["ref"]: entry["blob_sha"]})
        for at in entry["also_at"]:
            if "blob_sha" in at:
                by_ref[at["ref"]] = at["blob_sha"]
    names = {r.sha: r.name for r in refs}
    differing = {path: by_ref for path, by_ref in sorted(blobs.items()) if len(set(by_ref.values())) > 1}
    text = ("every parameter not under blocked has the same value at all refs where its file exists (a ref where it "
            "does not is recorded as absent in also_at); the cited files' blob shas are in also_at; ")
    if not differing:
        return text + "every cited file has the same blob at every ref where it exists"
    parts = []
    for path, by_ref in differing.items():
        cited = sorted(k for k, e in parameters.items() if e.get("path") == path)
        parts.append(f"{path} (" + ", ".join(f"{names[sha]} {blob[:8]}" for sha, blob in by_ref.items())
                     + f"; cited by {len(cited)} parameters, each with the same value at every ref)")
    return (text + "the cited files have the same blob at every ref where they exist, except "
            + "; ".join(parts) + ": there the blob differs while the cited values agree")


def _location(entry: Mapping) -> dict:
    return {"value": entry["value"], "ref": entry["ref"], "path": entry["path"], "lines": entry["lines"],
            "line_text": entry["line_text"], "blob_sha": entry["blob_sha"], "also_at": entry["also_at"]}


def _derived_hz(parameters: Mapping[str, Mapping], source: str, macro: str, what: str) -> dict:
    """A rate in Hz derived from the step parameter ``source`` (an integer when it is one)."""
    src = parameters[source]
    hz = 1 / src["value"]
    value = int(round(hz)) if abs(hz - round(hz)) < 1e-9 else round(hz, 6)
    return {**_location(src), "value": value, "unit": "Hz", "macro": macro, "what": what, "derived_from": source,
            "formula": f"1 / {source}", "source_value_s": src["value"]}


def _physics_clock(parameters: Mapping[str, Mapping]) -> dict:
    """Why TimeManager's Fixed Timestep is the frame and not the physics step (controller ruling, from the code)."""
    value = {k: parameters[k]["value"] for k in parameters}
    return {
        "physics_step_s": value["physics_substep_s"], "physics_step_hz": value["physics_step_hz"],
        "frame_s": value["frame_s"], "frame_hz": value["physics_frame_hz"],
        "substeps_per_frame": value["physics_substeps_per_frame"],
        "in_force_at": _location(parameters["episode_configure_call"]),
        "configure_sets": {
            "simulation_mode": _location(parameters["physics_simulation_mode"]),
            "fixed_delta_time": _location(parameters["physics_fixed_delta_time"]),
        },
        "step_call": _location(parameters["physics_simulate_call"]),
        "timemanager_fixed_timestep": {**_location(parameters["fixed_timestep_s"]), "unit": "s", "equals": "frame_s"},
        "auto_simulation": _location(parameters["physics_auto_simulation"]),
        "why_timemanager_is_not_the_physics_step": (
            "Every episode calls ManualStepClock.Configure() (EpisodeRunnerV3.cs), which sets Physics.simulationMode "
            "to Script, so the automatic simulation of DynamicsManager (m_AutoSimulation 1) does not run, and sets "
            "Time.fixedDeltaTime to FrameSeconds (0.02 s, the value TimeManager.asset also has).  Each frame then "
            "runs StepsPerFrame manual Physics.Simulate(PhysicsStepSeconds) calls, so the integration step is "
            "PhysicsStepSeconds and the 0.02 s Fixed Timestep is the frame.  Controller ruling, checked against the "
            "code at the frozen v4 ref; the same lines and blobs at the other two refs"),
    }


def _check_clock(parameters: Mapping[str, Mapping]) -> None:
    if parameters["physics_simulation_mode"]["value"] != "Script":
        raise ExportError(
            f"ManualStepClock.Configure sets the simulation mode {parameters['physics_simulation_mode']['value']!r}, "
            "not Script: the manual steps are not what advances the physics"
        )
    frame = parameters["frame_s"]["value"]
    sub, per = parameters["physics_substep_s"]["value"], parameters["physics_substeps_per_frame"]["value"]
    if abs(frame - sub * per) > 1e-9:
        raise ExportError(f"ManualStepClock: {per} sub-steps of {sub} s are not the frame of {frame} s")
    if abs(frame - parameters["fixed_timestep_s"]["value"]) > 1e-9:
        raise ExportError(
            f"ManualStepClock.FrameSeconds {frame} is not TimeManager's Fixed Timestep "
            f"{parameters['fixed_timestep_s']['value']}"
        )


def _check_arm(parameters: Mapping[str, Mapping], arm_card: Path | None) -> None:
    """The joint count agrees with the rig's name and with this repo's arm card (``5-DoF``)."""
    dof, rig = parameters["arm_dof"]["value"], parameters["arm_rig_name"]["value"]
    if rig != f"jackal_arm_{dof}dof":
        raise ExportError(f"the arm rig is named {rig!r} but has {dof} revolute joints")
    if arm_card is None:
        return
    try:
        card = json.loads(arm_card.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ExportError(f"cannot read the arm card {arm_card}") from None
    if f"{dof}-DoF" not in str(card.get("description")):
        raise ExportError(f"{ARM_CARD}: the description does not say {dof}-DoF")


# The joint torque limits.  Rule: a joint's declared upper limit is the value its entry in the humanoid manifest of every
# episode declares, which must equal the builder's drive limit for that joint and, for the hip, the knee and the ankle,
# the gait's preregistered limit field (hipLimitNm, kneeLimitNm, ankleLimitNm: "one set for every capability, K0
# preregistration"); a joint the manifest does not declare (the hip's yaw) gets no declared limit, and the values the
# code writes for it are listed, blocked, with no pick.  The drive limits the controllers write while walking or
# reaching are not limits: they are reported per joint beside the declared limit (``humanoid_joint_rows``), each only
# where the code writes it as a literal constant, otherwise "not exported".
JOINT_LIMIT_SOURCES: Final = {
    "hip": ("humanoid_torque_build_thigh_nm", "humanoid_torque_declared_hip_nm", "humanoid_torque_gait_hip_nm"),
    "knee": ("humanoid_torque_build_shin_nm", "humanoid_torque_declared_knee_nm", "humanoid_torque_gait_knee_nm"),
    "ankle": ("humanoid_torque_build_foot_nm", "humanoid_torque_declared_ankle_nm", "humanoid_torque_gait_ankle_nm"),
    "shoulder_pitch": ("humanoid_torque_build_default_nm", "humanoid_torque_declared_shoulder_pitch_nm"),
    "shoulder_abduction": ("humanoid_torque_build_shoulder_abduction_nm",
                           "humanoid_torque_declared_shoulder_abduction_nm"),
    "shoulder_axial": ("humanoid_torque_build_shoulder_axial_nm", "humanoid_torque_declared_shoulder_axial_nm"),
    "elbow": ("humanoid_torque_build_forearm_nm", "humanoid_torque_declared_elbow_nm"),
    "wrist": ("humanoid_torque_build_hand_nm", "humanoid_torque_declared_wrist_nm"),
    "hip_yaw": ("humanoid_torque_build_hip_yaw_nm", "humanoid_torque_gait_hip_yaw_nm"),
}


# One row per joint axis: (joint, declared limit (an agreed limit of JOINT_LIMIT_SOURCES) or None, the builder's drive
# limit, while walking (the gait), while reaching (StandingReachV3)).  A cell is a parameter (a literal constant), with the
# parameter of the line that applies it to this joint, or a string: why no value is exported.
NOT_WRITTEN_BY_GAIT: Final = ("not written by the gait (its only zDrive write is in CapTotal, which it calls for the "
                              "pitch and yaw axes only): the builder's drive limit stays in force")
HIP_PITCH_GAIT: Final = ("not exported: the gait writes HipPitchLimit, computed from hipLimitNm and yawLimitNm (the cap on "
                         "the pitch and yaw torque together), and at the swing hip the smaller of that and "
                         "swingHipLimitNm")
REACH_ARMS_ONLY: Final = ("not driven by StandingReachV3, which drives the arms only; the legs stay under the gait "
                          "(the walking column)")
STANCE_CAP: Final = ("the gait's value: the drive limit at the swing leg, and at the stance leg the cap on the drive force "
                     "plus the joint force (CapTotal), which rewrites the drive's limit to the computed remainder (not "
                     "exported)")
ARMS_NOT_IN_CAP_4: Final = "the gait's value; in capability 4 the gait does not drive the arms (the reaching column)"
HIP_AS_A_WHOLE: Final = "the humanoid manifest declares the hip as a whole (the row above), no separate yaw value"
# One row per joint axis: (joint, declared limit (an agreed limit of JOINT_LIMIT_SOURCES) or None, the builder's drive
# limit, while walking (the gait), while reaching (StandingReachV3)).  A cell is (parameter (a literal constant), the
# parameter of the line that applies it to the joint, a note) or a string: why no value is exported.
JOINT_ROWS: Final = (
    ("hip (pitch axis; the declared value is for the hip as a whole)", "humanoid_torque_limit_hip_nm",
     "humanoid_torque_build_thigh_nm", HIP_PITCH_GAIT, REACH_ARMS_ONLY),
    ("hip yaw", HIP_AS_A_WHOLE, "humanoid_torque_build_hip_yaw_nm",
     ("humanoid_torque_gait_hip_yaw_nm", "humanoid_drive_gait_hip_yaw_on_swing", STANCE_CAP), REACH_ARMS_ONLY),
    ("knee", "humanoid_torque_limit_knee_nm", "humanoid_torque_build_shin_nm",
     ("humanoid_torque_gait_knee_nm", "humanoid_drive_gait_knee_on_swing", STANCE_CAP), REACH_ARMS_ONLY),
    ("ankle", "humanoid_torque_limit_ankle_nm", "humanoid_torque_build_foot_nm",
     ("humanoid_torque_gait_ankle_nm", "humanoid_drive_gait_ankle_on_swing", STANCE_CAP), REACH_ARMS_ONLY),
    ("shoulder pitch", "humanoid_torque_limit_shoulder_pitch_nm", "humanoid_torque_build_default_nm",
     ("humanoid_drive_gait_arm_nm", "humanoid_drive_gait_arm_on_shoulder", ARMS_NOT_IN_CAP_4),
     ("humanoid_drive_reach_arm_nm", "humanoid_drive_reach_on_pitch", None)),
    ("shoulder abduction", "humanoid_torque_limit_shoulder_abduction_nm", "humanoid_torque_build_shoulder_abduction_nm",
     ("humanoid_torque_build_shoulder_abduction_nm", None, NOT_WRITTEN_BY_GAIT),
     ("humanoid_drive_reach_arm_nm", "humanoid_drive_reach_on_abduction", None)),
    ("shoulder axial", "humanoid_torque_limit_shoulder_axial_nm", "humanoid_torque_build_shoulder_axial_nm",
     ("humanoid_drive_gait_shoulder_axial_nm", "humanoid_drive_gait_axial_call", ARMS_NOT_IN_CAP_4),
     ("humanoid_drive_reach_arm_nm", "humanoid_drive_reach_on_twist", None)),
    ("elbow", "humanoid_torque_limit_elbow_nm", "humanoid_torque_build_forearm_nm",
     ("humanoid_drive_gait_arm_nm", "humanoid_drive_gait_arm_on_elbow", ARMS_NOT_IN_CAP_4),
     ("humanoid_drive_reach_arm_nm", "humanoid_drive_reach_on_elbow", None)),
    ("wrist", "humanoid_torque_limit_wrist_nm", "humanoid_torque_build_hand_nm",
     ("humanoid_drive_gait_wrist_nm", "humanoid_drive_gait_wrist_call", ARMS_NOT_IN_CAP_4),
     ("humanoid_drive_reach_wrist_nm", "humanoid_drive_reach_on_roll", None)),
)
# the parameters a note rests on (they must be exported, else the export stops)
NOTE_EVIDENCE: Final = {
    STANCE_CAP: ("humanoid_cap_gait_knee_on_stance", "humanoid_cap_gait_ankle_on_stance",
                 "humanoid_cap_gait_hip_yaw_on_stance"),
    ARMS_NOT_IN_CAP_4: ("humanoid_gait_arms_external",),
}


def _cell(parameters: Mapping[str, Mapping], blocked: Mapping, cell: object) -> dict:
    if isinstance(cell, str):
        return {"value": None, "not_exported": cell}
    key, applied, note = cell  # type: ignore[misc]
    names = [key] + ([applied] if applied else []) + list(NOTE_EVIDENCE.get(note, ()))
    missing = _blocked_inputs(names, parameters, blocked)
    if missing:
        return {"value": None, "not_exported": f"{missing} blocked"}
    out: dict = {"value": parameters[key]["value"], "parameter": key}
    if applied:
        out["applied_at"] = _location(parameters[applied])
    if note:
        out["note"] = note
        evidence = NOTE_EVIDENCE.get(note, ())
        if evidence:
            out["note_rests_on"] = [_location(parameters[k]) for k in evidence]
    return out


def joint_rows(parameters: Mapping[str, Mapping], blocked: Mapping) -> list[dict]:
    """``humanoid_joint_rows``: per joint axis the declared upper limit, the builder's drive limit and the limits the
    controllers write while walking and reaching (literal constants only; see JOINT_LIMIT_SOURCES)."""
    rows = []
    for joint, declared, builder, walking, reaching in JOINT_ROWS:
        rows.append({
            "joint": joint,
            "declared": _cell(parameters, blocked, (declared, None, None)) if declared in parameters
            or declared in blocked else _cell(parameters, blocked, declared),
            "builder": _cell(parameters, blocked, (builder, None, None)),
            "walking": _cell(parameters, blocked, walking),
            "reaching": _cell(parameters, blocked, reaching),
        })
    return rows


def _check_gait_writes_no_abduction(text: str) -> None:
    """The gait writes a zDrive (the shoulder's abduction axis) only in CapTotal, and calls CapTotal for axes 0 and 1
    only, so the builder's abduction drive limit stays in force while walking (N5)."""
    if not text:
        raise ExportError(f"{GAIT}: not at the primary ref")
    writes = re.findall(r"\.zDrive = ", text)
    axes = re.findall(r"\bCapTotal\([^,()]+(?:\[[^\]]*\])?, (\d+),", text)
    if len(writes) != 1 or "body.zDrive = d;" not in text or not axes or set(axes) - {"0", "1"}:
        raise ExportError(f"{GAIT}: a zDrive is written outside CapTotal or CapTotal is called for axis 2 "
                          f"(zDrive writes {len(writes)}, CapTotal axes {sorted(set(axes))})")


def _derived(parameters: Mapping[str, Mapping], value: float, unit: str, what: str, inputs: Sequence[str],
             formula: str) -> dict:
    """A value computed from exported parameters (their files, blobs and lines are in their own entries)."""
    return {"value": round(value, 6), "unit": unit, "macro": None, "what": what, "derived_from": list(inputs),
            "formula": formula, "inputs": {k: parameters[k]["value"] for k in inputs}}


def _blocked_inputs(names: Sequence[str], parameters: Mapping, blocked: Mapping) -> list[str]:
    missing = [n for n in names if n not in parameters]
    unexplained = [n for n in missing if n not in blocked]
    if unexplained:
        raise ExportError(f"parameters {unexplained} are neither exported nor blocked")
    return missing


def _humanoid_and_pedestrian(parameters: dict[str, dict], blocked: dict[str, dict]) -> None:
    """A41: the humanoid's total mass and link count, its joint and pelvis torque limits, and the crossing pedestrian's
    capsule (radius, height) from the exported lines; an input that is blocked blocks what is derived from it."""

    def derive(key: str, inputs: Sequence[str], make: Callable[[], dict]) -> None:
        missing = _blocked_inputs(inputs, parameters, blocked)
        if missing:
            blocked[key] = {"macro": None, "reason": f"derived from {missing}, which are blocked", "candidates": []}
        else:
            parameters[key] = make()

    body = ["humanoid_link_mass_pelvis_kg", *(f"humanoid_link_mass_{name}_kg" for name, _ in BODY_LINKS)]
    side = [f"humanoid_link_mass_{name}_kg" for name, _ in SIDE_LINKS]

    def mass() -> dict:
        sides = parameters["humanoid_sides"]["value"]
        built = 1 + len(BODY_LINKS) + sides * len(SIDE_LINKS)
        if built != parameters["humanoid_link_count"]["value"]:
            raise ExportError(f"the builder makes {built} links, PhysHumanoidV3.LinkCount says "
                              f"{parameters['humanoid_link_count']['value']}")
        total = sum(parameters[k]["value"] for k in body) + sides * sum(parameters[k]["value"] for k in side)
        return _derived(parameters, total, "kg", "the humanoid's total mass: the pelvis, the torso and the head, and "
                        "each side's arm and leg links (built once per side); the link count it implies equals "
                        "PhysHumanoidV3.LinkCount", [*body, "humanoid_sides", *side],
                        " + ".join(body) + " + humanoid_sides x (" + " + ".join(side) + ")")

    derive("humanoid_mass_kg", [*body, "humanoid_sides", *side, "humanoid_link_count"], mass)

    for joint, sources in JOINT_LIMIT_SOURCES.items():
        key = f"humanoid_torque_limit_{joint}_nm"
        missing = _blocked_inputs(sources, parameters, blocked)
        if missing:
            blocked[key] = {"macro": None, "reason": f"its sources {missing} are blocked", "candidates": []}
            continue
        values = {k: parameters[k]["value"] for k in sources}
        if len(set(values.values())) != 1:
            blocked[key] = {
                "macro": None,
                "reason": f"the {joint} limit is set or declared with different values ("
                          + "; ".join(f"{k} {v:g}" for k, v in values.items()) + "); no value until a ruling",
                "candidates": [{"parameter": k, "value": parameters[k]["value"], "unit": "N m",
                                "ref": parameters[k]["ref"],
                                "source": f"{parameters[k]['path']}:{parameters[k]['lines'][0]}"} for k in sources]}
            continue
        parameters[key] = _derived(parameters, values[sources[0]], "N m",
                                   f"the humanoid's {joint.replace('_', ' ')} joint torque limit: the same value in "
                                   "every place that sets or declares it", sources, " = ".join(sources))

    def pelvis() -> dict:
        ceiling = parameters["humanoid_pelvis_torque_ceiling_nm"]["value"]
        cap = parameters["humanoid_pelvis_torque_cap_nm"]["value"]
        entry = _derived(parameters, min(ceiling, cap), "N m",
                         "the pelvis torque limit (the DEC-61 stabiliser's bound): PhysHumanoidV3.Configure clamps the "
                         "requested bound to min(CeilingTorqueNm, ProvisionalBoundCapNm); the bound requested when the "
                         "scene declares none is above it, so this is the bound unless a scene asks for less",
                         ["humanoid_pelvis_torque_ceiling_nm", "humanoid_pelvis_torque_cap_nm"],
                         "min(humanoid_pelvis_torque_ceiling_nm, humanoid_pelvis_torque_cap_nm)")
        entry["in_force_at"] = _location(parameters["humanoid_pelvis_torque_clamp"])
        entry["requested_default_nm"] = parameters["humanoid_pelvis_torque_requested_nm"]["value"]
        return entry

    derive("humanoid_pelvis_torque_limit_nm", ["humanoid_pelvis_torque_ceiling_nm", "humanoid_pelvis_torque_cap_nm",
                                               "humanoid_pelvis_torque_clamp", "humanoid_pelvis_torque_requested_nm"],
           pelvis)

    capsule = ["pedestrian_size_x_m", "pedestrian_size_y_m", "pedestrian_size_z_m", "pedestrian_capsule_scale",
               "unity_capsule_primitive_diameter_m", "unity_capsule_primitive_height_m"]

    def radius() -> dict:
        x, z = parameters["pedestrian_size_x_m"]["value"], parameters["pedestrian_size_z_m"]["value"]
        if x != z:
            raise ExportError(f"the placeholder size's x {x} and z {z} differ: the capsule's radius is not x / 2")
        return _derived(parameters, parameters["unity_capsule_primitive_diameter_m"]["value"]
                        * parameters["pedestrian_size_x_m"]["value"] / 2, "m",
                        "the crossing pedestrian capsule's radius when the scene declares no capsule collider: the "
                        "placeholder size's x (equal to its z) is the x scale of Unity's capsule primitive "
                        "(PlaceholderCapsuleScale); the primitive's diameter at scale 1 is Unity's, which the code does "
                        "not state: the builder's comment does",
                        ["unity_capsule_primitive_diameter_m", "pedestrian_size_x_m"],
                        "unity_capsule_primitive_diameter_m x pedestrian_size_x_m / 2")

    def height() -> dict:
        return _derived(parameters, parameters["unity_capsule_primitive_height_m"]["value"]
                        * parameters["pedestrian_size_y_m"]["value"] * 0.5, "m",
                        "the crossing pedestrian capsule's height when the scene declares no capsule collider: "
                        "PlaceholderCapsuleScale makes half the placeholder size's y the y scale of Unity's capsule "
                        "primitive; the primitive's height at scale 1 is Unity's, which the code does not state: the "
                        "builder's comment does", ["unity_capsule_primitive_height_m", "pedestrian_size_y_m"],
                        "unity_capsule_primitive_height_m x pedestrian_size_y_m x 0.5")

    derive("pedestrian_capsule_radius_m", capsule, radius)
    derive("pedestrian_capsule_height_m", capsule, height)


def _dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def write(doc: Mapping, root: Path) -> Path:
    out = root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    path = out / OUTPUT_NAME
    path.write_text(_dump(doc), encoding="utf-8", newline="\n")
    refs = ", ".join(f"{r['name']} {r['sha']}" for r in doc["refs"])
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG, ref=f"old repository at {refs}",
              original_path=ORIGINAL_PATH, extra={"exporter": "analysis/export_setup_params.py"})
    return path


def main(argv: list[str] | None = None, repo_factory: Callable[[Path], Repo] = GitRepo) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old-repo", type=Path, default=OLD_REPO_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        doc = collect(repo_factory(args.old_repo), arm_card=args.root / ARM_CARD)
    except ExportError as error:
        print(f"export_setup_params: {error}", file=sys.stderr)
        return 1
    path = write(doc, args.root)
    print(f"export_setup_params: {len(doc['parameters'])} parameters at {len(doc['refs'])} refs -> {path}")
    for name, entry in doc["blocked"].items():
        print(f"export_setup_params: BLOCKED {name}: {entry['reason']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
