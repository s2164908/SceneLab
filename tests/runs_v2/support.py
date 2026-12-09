"""Fakes for the run-scheduler tests: a deterministic executor and scripted roles (no model, no Unity).

The fake executor scores the canonical apartment: the robot is stuck behind the cart (a dynamic
gate) unless the cart carves the NavMesh, and the exposure sets a soft margin.  It stands in for the
builder and verifier only so the scheduler's logic can be tested; its reports are not evidence.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any
from uuid import UUID

from scenelab.contracts.v2.episode import EpisodeInputsV2
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Cost

PARENT = "00000000-0000-4000-8000-000000000000"


def unity_receipt(inputs: EpisodeInputsV2, *, spawn_error_m: float = 0.0) -> dict[str, Any]:
    """The ``episode_inputs`` block a v2 episode's receipt carries (contract §16), as the template
    writes it for these inputs: what was asked for, and under ``applied`` what it did."""
    return {
        "form": "episode_v2",
        "seed": inputs.seed,
        "seed_set": inputs.seed_set,
        "protocol_sha256": inputs.protocol_sha256,
        "spec_sha256": inputs.spec_sha256,
        "light_gain": inputs.light_gain,
        "mover_time_offsets_s": dict(inputs.mover_time_offsets_s),
        "controller": inputs.controller,
        "heldout_camera": inputs.heldout_camera,
        "robots": {
            rid: {
                "lateral_m": p.lateral_m,
                "yaw_deg": p.yaw_deg,
                "effective_spawn": {
                    **p.effective_spawn.position.model_dump(),
                    "yaw_deg": p.effective_spawn.yaw_deg,
                },
            }
            for rid, p in inputs.robots.items()
        },
        "applied": {
            "robots": {
                rid: {"spawn_error_m": spawn_error_m, "spawn_error_deg": 0.0}
                for rid in inputs.robots
            },
            "controllers": {
                rid: f"jackal_skid_steer_v1/{inputs.controller}" for rid in inputs.robots
            },
        },
    }


def fake_report(spec: SceneSpec, cid: UUID, *, worker_s: float = 120.0) -> GateReport:
    cart = spec.objects["cart_01"]
    carving = cart.nav.role == "obstacle_carving"
    ev = spec.lighting.exposure.fixed_ev
    return GateReport(
        candidate_id=cid,
        spec_sha256=spec.sha256(),
        episode_seed=0,
        built=True,
        worker_seconds=worker_s,
        results=[
            GateResult(
                gate="H.static_penetration",
                kind="static",
                hard=True,
                passed=True,
                value=0.0,
                threshold=0.01,
            ),
            GateResult(gate="OB-ROBOT", kind="obligation_t0", hard=True, passed=True),
            GateResult(
                gate="H.dyn_stuck",
                kind="dynamic",
                hard=True,
                passed=carving,
                value=0.0 if carving else 7.4,
                threshold=3.0,
                t_first_s=None if carving else 6.2,
                subject_ids=["jackal_0", "cart_01"],
                pointer_hints=["/objects/cart_01/nav/role", "/objects/cart_01/motion"],
                evidence_ids=["frame:abcd1234:chase_t10"],
            ),
            GateResult(gate="OB-MOVE", kind="obligation_dynamic", hard=True, passed=True),
            GateResult(
                gate="H.soft_exposure",
                kind="static",
                hard=False,
                passed=True,
                soft_margin=round(1 - abs(ev) / 4, 6),
            ),
        ],
    )


def ev_patch(ev: float) -> ScenePatch:
    return ScenePatch.model_validate(
        {
            "parent_id": PARENT,
            "ops": [{"op": "replace", "path": "/lighting/exposure/fixed_ev", "value": ev}],
        }
    )


class FakeRoles:
    """Planners propose three roots at different exposures; a debug child makes the cart carve; a
    refine child moves the exposure towards 0; the ranker prefers the smallest |EV|."""

    def __init__(
        self, base: SceneSpec, *, call_usd: str = "0.002", repeat_refine: bool = False
    ) -> None:
        self.base = base
        self.cost = Cost(calls=1, usd=Decimal(call_usd))
        self.repeat_refine = repeat_refine
        self.calls: list[str] = []

    def _with_ev(self, ev: float) -> SceneSpec:
        doc = self.base.model_dump(mode="json")
        doc["lighting"]["exposure"]["fixed_ev"] = ev
        return SceneSpec.model_validate(doc)

    def roots(self, n: int) -> tuple[list[SceneSpec], Cost]:
        self.calls.append("roots")
        return [self._with_ev(ev) for ev in (1.5, 1.0, 2.0)][:n], Cost(
            calls=n, usd=self.cost.usd * n
        )

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        self.calls.append(kind)
        if kind == "debug":
            patch = ScenePatch.model_validate(
                {
                    "parent_id": str(parent.candidate_id),
                    "declared_events": ["NAV_ROLE_CHANGED"],
                    "ops": [
                        {
                            "op": "replace",
                            "path": "/objects/cart_01/nav/role",
                            "value": "obstacle_carving",
                        }
                    ],
                }
            )
            return patch, self.cost
        ev = parent.spec.lighting.exposure.fixed_ev
        new = ev if self.repeat_refine else round(ev / 2, 3)
        return ev_patch(new), self.cost

    def critique(self, candidates: Sequence[Candidate]) -> Cost:
        self.calls.append("critique")
        return Cost(calls=2, usd=self.cost.usd * 2)

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[UUID], Cost]:
        self.calls.append("rank")
        order = sorted(eligible, key=lambda c: abs(c.spec.lighting.exposure.fixed_ev))
        return [c.candidate_id for c in order], self.cost
