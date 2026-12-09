"""The as-built Stage 3.1 Jackal: one table for every number the declaration needs.

Source: asset A01, ``jackal_description`` 0.8.10 (``UnityProjectV3/Assets/SceneLabV2/Catalogue/A01/
jackal_ab_v1.prefab``, expanded URDF ``.../A01/source/jackal.urdf``) plus the 5-DoF arm of
``Runtime/Arm/JackalArm5V3.cs`` (``LinkMassKg``).  ``scene_factory`` declares the robot from this
table, and ``tests/stage31/test_jackal_as_built.py`` compares it with the build manifest a real
Unity build writes for the Jackal (``jackal`` body: ``link_masses_kg``, ``chassis_collider_*``), so the
declaration cannot drift from the robot.

Frames: the scene frame is Unity's (x right, y up, z forward).  The URDF's chassis box is
0.42 (length, forward) x 0.31 (width) x 0.184 (height).
"""

from __future__ import annotations

from typing import Final

# Mass of every link, by the part id the contact stream uses.  The chassis and wheels are the
# URDF's; the arm links are the lane C arm's (kg).
LINK_MASSES_KG: Final[dict[str, float]] = {
    "jackal_chassis": 16.523,
    "wheel_lf": 0.477,
    "wheel_rf": 0.477,
    "wheel_lr": 0.477,
    "wheel_rr": 0.477,
    "arm_link_0": 0.5,
    "arm_link_0_yaw": 0.5,
    "arm_link_1": 1.0,
    "arm_link_2": 0.8,
    "arm_link_3": 0.5,
    "arm_link_4": 0.3,
    "left_pad": 0.1,
    "right_pad": 0.1,
}

# Sum of the table; the mass the scene declares and the build must report (kg).
TOTAL_MASS_KG: Final = round(sum(LINK_MASSES_KG.values()), 3)

# The chassis collision box in the scene frame (width x, height y, length z) in metres.
CHASSIS_COLLIDER_SIZE_M: Final = (0.31, 0.184, 0.42)

# Height of the chassis box centre above the chassis link origin (URDF: box origin z = 0.092).
CHASSIS_COLLIDER_CENTRE_ABOVE_ORIGIN_M: Final = 0.092

# Height of the chassis link origin above the floor with the wheels resting on it:
# wheel radius 0.098 minus the wheel joint's offset 0.0345.
ROOT_HEIGHT_M: Final = 0.0635

# The mid_mount frame (the arm base) above the chassis link origin: the URDF's chassis_height.
MID_MOUNT_HEIGHT_M: Final = 0.184

# Where the declared body sits: the box centre above the floor.
CHASSIS_COLLIDER_CENTRE_HEIGHT_M: Final = round(
    ROOT_HEIGHT_M + CHASSIS_COLLIDER_CENTRE_ABOVE_ORIGIN_M, 4
)

# The base footprint's front (chassis and wheels, the arm excluded) ahead of the chassis link origin,
# along the heading: the chassis box reaches 0.21 m, the front wheel meshes 0.228 m (build manifest
# ``buoyancy_parts``).  DEC-71 measures the water-stop policy distance from this point.
BASE_FOOTPRINT_FRONT_M: Final = 0.229


# Volume the forced-entry prediction displaces: every as-built collider that can enter the water
# (chassis box, the four wheel meshes as oriented bounding boxes, the arm links and pads), from the
# build manifest's ``buoyancy_parts`` (lane D, 28 Oct).  The Jackal sinks only above
# 1000 x this volume in total mass (32.555 kg, a carried payload above 10.32 kg).
BUOYANCY_VOLUME_M3: Final = 0.03255502
