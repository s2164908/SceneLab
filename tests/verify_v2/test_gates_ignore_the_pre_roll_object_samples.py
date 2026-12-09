"""No gate reads an object sample from the pre-roll (t < 0) (contract §8; the humanoid replay diagnosis, 22 Oct).

A dynamic prop settles into one of two states at the first object sample (t = -2.0) per scene load, up to 0.11 mm apart on the
apartment's floor lamp, so Unity's Episode_ReplaysAreIdentical bounds that sample at 1 mm and every later one at 0.1 mm. That is
sound only while no gate reads a pre-roll sample. This test moves every object sample with t < 0 onto the robot's start, and then
50 m away, and requires every gate's verdict and value to stay what the untouched trace gives.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from scenelab.contracts.v2.common import Vec3
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.verify_v2.traces import EpisodeTrace
from tests.verify_v2.test_dm_verifier import family, verify
from tests.verify_v2.trace_support import kinematic_trace


def _with_pre_roll(trace: EpisodeTrace) -> EpisodeTrace:
    """The trace with the pre-roll object samples Unity writes (every 0.5 s from t = -2.0), each object at its t = 0 pose."""
    at0 = [s for s in trace.objects if abs(s.t) < 1e-9]
    pre = [s.model_copy(update={"t": t}) for t in (-2.0, -1.5, -1.0, -0.5) for s in at0]
    return dataclasses.replace(trace, objects=tuple(pre) + trace.objects, _by_object={})


def _moved(
    trace: EpisodeTrace, x: float, z: float, *, pre_roll: bool, ids: set[str] | None = None
) -> EpisodeTrace:
    """Every object sample of the pre-roll (``pre_roll``) or of the episode, of ``ids`` (default: every object), moved to (x, z)."""
    objects = [
        s.model_copy(update={"center": Vec3(x=x, y=s.center.y, z=z)})
        if (s.t < 0) == pre_roll and (ids is None or s.id in ids)
        else s
        for s in trace.objects
    ]
    return dataclasses.replace(trace, objects=tuple(objects), _by_object={})


def _with_far_prox_subject(goal: GoalSpec, subject: str) -> GoalSpec:
    """The GoalSpec with one more OB-PROX: ``subject`` within 0.05 m of the executed path (a static object far from it fails it)."""
    doc = goal.model_dump(mode="json")
    rid = goal.robot_obligation().subject_ids[0]
    doc["obligations"].append(
        {
            "id": "OB-PROX",
            "subject_ids": [subject],
            "params": {"robot_id": rid, "max_distance_m": 0.05, "min_count": 1},
        }
    )
    return GoalSpec.model_validate(doc)


def _verdicts(out: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    return {r.gate: (r.passed, r.value) for r in out["report"].results}


@pytest.mark.parametrize("name", ["apartment", "street_yard"])
def test_no_gate_reads_an_object_sample_from_the_pre_roll(name: str) -> None:
    """Every pre-roll object sample put on the robot's start, then 50 m away: no gate's verdict or value moves. The GoalSpec gains an
    OB-PROX on the static object farthest from the route, and the mover of OB-MOVE has its episode samples moved off the route, so
    both obligations fail and a pre-roll sample on the route would flip either one if it were read."""
    spec, goal, cat = family(name)
    trace = _with_pre_roll(kinematic_trace(spec, cat))
    assert any(s.t < 0 for s in trace.objects), (
        "the trace must have pre-roll object samples to move"
    )
    start = next(iter(spec.robots.values())).spawn.position
    static = sorted(
        (oid for oid, o in spec.objects.items() if o.motion.kind == "none"),
        key=lambda oid: (
            -(
                (spec.objects[oid].transform.position.x - start.x) ** 2
                + (spec.objects[oid].transform.position.z - start.z) ** 2
            )
        ),
    )
    goal = _with_far_prox_subject(goal, static[0])
    movers = {oid for ob in goal.obligations if ob.id == "OB-MOVE" for oid in ob.subject_ids}
    trace = _moved(trace, start.x + 40.0, start.z + 40.0, pre_roll=False, ids=movers)
    nominal = _verdicts(verify(spec, goal, cat, trace=trace))
    assert any(g.startswith("OB-PROX") and v[0] is False for g, v in nominal.items()), (
        "the far OB-PROX subject must fail"
    )
    assert nominal["OB-MOVE"][0] is False, "the mover moved off the route must fail OB-MOVE"
    for x, z in ((start.x, start.z), (start.x + 50.0, start.z + 50.0)):
        moved = _verdicts(verify(spec, goal, cat, trace=_moved(trace, x, z, pre_roll=True)))
        changed = {g: (nominal[g], moved[g]) for g in nominal if nominal[g] != moved.get(g)}
        assert changed == {}, f"gates that read pre-roll object samples: {changed}"
