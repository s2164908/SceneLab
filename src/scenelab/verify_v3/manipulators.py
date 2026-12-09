"""The bodies whose motion capability 2 and 4 must show to be continuous (plan section 2: "no teleport").

Part ids as the telemetry writes them (``telemetry/actors.csv``), by capability.  The list is the
manipulator itself, not a name guess: the arm's links and pads (capability 2), the humanoid's arms
and hands (capability 4), and the body that carries them (the Jackal chassis, the pelvis and torso).
A jump of any of them between consecutive frames above what the fastest honest speed allows is a
teleport; so is a jump of the manipulated object.
"""

from __future__ import annotations

from typing import Final

MANIPULATOR_PARTS: Final[dict[int, frozenset[str]]] = {
    2: frozenset(
        {
            "jackal_chassis",
            "arm_link_0",
            "arm_link_0_yaw",
            "arm_link_1",
            "arm_link_2",
            "arm_link_3",
            "arm_link_4",
            "left_pad",
            "right_pad",
        }
    ),
    4: frozenset(
        {
            "pelvis",
            "torso",
            "upper_arm_l",
            "upper_arm_r",
            "forearm_l",
            "forearm_r",
            "hand_l",
            "hand_r",
        }
    ),
}


def manipulator_parts(capability: int) -> frozenset[str]:
    """Part ids (no actor id) of the manipulator for ``capability``; empty for the others."""
    return MANIPULATOR_PARTS.get(capability, frozenset())


__all__ = ["MANIPULATOR_PARTS", "manipulator_parts"]
