"""DEC-110 withdrawn lip allowance: the raw bytes of S1's cap 6 d6-1 bundles refute its premise.

The 30 Oct hypothesis said the momentum failures of cap6sole2 s51-s53 and cap6base s53 are a foot meeting
the deck's vertical face, and that an allowance for a decelerating residual at the face would absorb them.
On the bytes, at every failing step in the approach (15 s window): the residual momentum change ACCELERATES
the body along its velocity, no foot collider is within the contact offset of the deck, and the reported
normal impulse is 0.  A decelerating-only, deck-face allowance would therefore grant 0 steps; it was not
shipped.  The four seeds went to lane B as a possible undeclared horizontal force.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.support_proximity import box_gap, foot_colliders, static_boxes
from scenelab.verify_v3.telemetry import Telemetry

S1 = Path("/data/scenelab-tmp/s1")
BUNDLES = [
    S1 / "cap6sole2/d6-1/s31-d6-1-s51",
    S1 / "cap6sole2/d6-1/s31-d6-1-s52",
    S1 / "cap6sole2/d6-1/s31-d6-1-s53",
    S1 / "cap6base/d6-1/s31-d6-1-s53",
]
APPROACH_S = (
    14.9,
    15.5,
)  # the shore_a approach of all four seeds (the far-end events are elsewhere)
# built around the pre-RC1 momentum bounds and the 9-step window (conftest.pre_rc1_momentum)
pytestmark = [
    pytest.mark.skipif(not S1.is_dir(), reason="S1's cap 6 bundles are not on this host"),
    pytest.mark.usefixtures("pre_rc1_momentum"),
]


@pytest.mark.parametrize("bundle", BUNDLES, ids=lambda p: f"{p.parent.parent.name}-{p.name}")
def test_the_approach_failures_are_accelerating_pushes_away_from_the_deck_face(
    bundle: Path,
) -> None:
    if not bundle.is_dir():
        pytest.skip("bundle missing")
    manifest = json.loads((bundle / "humanoid_manifest.json").read_text())
    build = json.loads((bundle / "build_manifest.json").read_text())
    audit = HumanoidAudit.parse(bundle / "humanoid_steps.jsonl")
    telemetry = Telemetry.parse(bundle / "telemetry" / "actors.csv")
    rotations = Rotations.parse(bundle / "telemetry" / "rotations.csv")
    feet = foot_colliders(build, "humanoid")
    deck = next(box for box in static_boxes(build) if box.kind == "deck")
    balance = audit.momentum_balance(manifest["mass_kg"], manifest.get("friction_mu_max"))
    bound = THRESHOLDS["momentum_epsilon_horizontal_ns"]
    offset = THRESHOLDS["momentum_support_offset_m"]
    failing = [
        index
        for index, excess in enumerate(balance.horizontal_excess, start=1)
        if excess > bound and APPROACH_S[0] <= audit.steps[index].t <= APPROACH_S[1]
    ]
    assert failing, "the approach events are the point of this test"
    samples = {
        part: [s for s in telemetry.by_actor["humanoid"] if s.part_id == part] for part in feet
    }
    for index in failing:
        step, previous = audit.steps[index], audit.steps[index - 1]
        assert step.contact_impulse_ns is not None and previous.momentum_ns is not None
        assert step.momentum_ns is not None and previous.contact_impulse_ns is not None
        residual = [
            step.momentum_ns[axis] - previous.momentum_ns[axis] - step.contact_impulse_ns[axis]
            for axis in range(3)
        ]
        held = math.hypot(previous.momentum_ns[0], previous.momentum_ns[2])
        along = (
            residual[0] * previous.momentum_ns[0] + residual[2] * previous.momentum_ns[2]
        ) / held
        assert along > 0.0  # the body is sped up, not stopped
        assert abs(step.contact_impulse_ns[1]) < 1e-9  # nothing is reported
        for part, rows in samples.items():
            sample = min(rows, key=lambda s: abs(s.t - step.t))
            quaternion = rotations.at("humanoid", part, frame=sample.frame, t=sample.t)
            assert quaternion is not None
            assert box_gap(feet[part], sample.pose, quaternion, deck) > offset
