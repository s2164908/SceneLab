"""``FakeCriticPort``: scripted critiques keyed by candidate; records inputs."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from scenelab.contracts.agents import Critique, InvocationContext
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.evidence import EvidenceManifest
from scenelab.contracts.goals import GoalSpec

CritiqueFactory = Callable[[EvidenceManifest, InvocationContext], Critique]


class FakeCriticPort:
    PROMPT_SHA256 = sha256_hex("fake-critic-prompt-v1")

    def __init__(self, critic_id: str = "fake-critic") -> None:
        self.critic_id = critic_id
        self.calls: list[tuple[GoalSpec, EvidenceManifest, InvocationContext]] = []
        self._by_candidate: dict[UUID, Critique | CritiqueFactory] = {}
        self.default_decision = "pass"

    def script(self, candidate_id: UUID, critique: Critique | CritiqueFactory) -> FakeCriticPort:
        self._by_candidate[candidate_id] = critique
        return self

    def inspect(
        self, goal: GoalSpec, evidence: EvidenceManifest, context: InvocationContext
    ) -> Critique:
        self.calls.append((goal, evidence, context))
        scripted = self._by_candidate.get(evidence.candidate_id)
        if callable(scripted):
            return scripted(evidence, context)
        if scripted is not None:
            return scripted
        return Critique(
            critic_id=self.critic_id,
            candidate_id=evidence.candidate_id,
            evidence_manifest_sha256=evidence.sha256(),
            model_id=None,
            prompt_template_sha256=self.PROMPT_SHA256,
            scores={
                "prompt_adherence": 4,
                "expected_view_robot_visibility": 4,
                "composition": 4,
                "material_plausibility": 4,
            },
            evidence_sufficiency="high",
            decision=self.default_decision,  # type: ignore[arg-type]
        )
