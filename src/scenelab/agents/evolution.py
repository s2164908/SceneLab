"""Evolution agent: validated mutation proposals from critiques (plan T09)."""

from __future__ import annotations

from typing import Any

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    InvocationContext,
    ModelPort,
    MutationProposal,
    SearchResult,
    validate_agent_output,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.goals import GoalSpec
from scenelab.contracts.runs import CandidateView
from scenelab.contracts.scene import SceneSpec, apply_scene_patch

EVOLUTION_TEMPLATE = "evolution"


class EvolutionAgent:
    def __init__(self, model: ModelPort, *, template: PromptTemplate | None = None) -> None:
        self._model = model
        self._template = template or load_prompt_template(EVOLUTION_TEMPLATE)

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def mutate(
        self,
        parent: CandidateView,
        critiques: list[Critique],
        search: list[Any],
        context: InvocationContext,
        *,
        goal: GoalSpec | None = None,
        spec: SceneSpec | None = None,
    ) -> MutationProposal:
        """One mutation proposal for ``parent``.

        ``goal`` supplies the hard constraints a proposal must keep meeting (a refinement that moves
        the robot route below its required length wastes a Unity run).  ``spec`` is the parent's
        current scene, given only when a model wrote it: an *injected* benchmark defect is never
        shown, so a seeded repair can only come from the evidence in ``critiques``.
        """
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "parent_candidate_id": str(parent.candidate_id),
                "parent_spec_sha256": parent.spec_sha256,
                "critiques": [
                    {
                        "critic_id": critique.critic_id,
                        "decision": critique.decision,
                        "findings": [
                            {
                                "severity": finding.severity,
                                "claim": finding.claim,
                                "evidence_refs": finding.evidence_refs,
                                "metric": finding.metric,
                            }
                            for finding in critique.findings
                        ],
                        "recommended_mutations": critique.recommended_mutations,
                    }
                    for critique in critiques
                ],
                "search_notes": [],
                "search_evidence": [],
                "search_evidence_trust": "untrusted",
            },
        }
        # Citation ids remain the output allowlist; factual content stays in the data channel.
        # Incomplete legacy notes cannot acquire invented excerpts or retrieval provenance.
        evidence: list[dict[str, Any]] = []
        seen: set[str] = set()
        for note in search:
            if not isinstance(note, SearchResult) or note.citation_id in seen:
                continue
            seen.add(note.citation_id)
            evidence.append(note.model_dump(mode="json"))
            if len(evidence) == 3:
                break
        payload["input"]["search_evidence"] = evidence
        payload["input"]["search_notes"] = [note["citation_id"] for note in evidence]
        if goal is not None:
            payload["input"]["hard_constraints"] = [
                {
                    "metric": constraint.metric.value,
                    "operator": constraint.operator,
                    "target": constraint.target,
                    "tolerance": constraint.tolerance,
                    "unit": constraint.unit,
                }
                for constraint in goal.hard_constraints
            ]
        if spec is not None:
            payload["input"]["parent_spec"] = spec.to_jsonable()
        response = self._model.generate_text(AgentRole.EVOLUTION, payload, context)
        proposal = validate_agent_output(AgentRole.EVOLUTION, response.output)
        assert isinstance(proposal, MutationProposal)
        if proposal.parent_candidate_id != parent.candidate_id:
            raise SceneLabError(
                "mutation proposal references a different parent",
                code=ErrorCode.SPEC_INVALID,
                field="parent_candidate_id",
            )
        return proposal


def materialize_child(parent: SceneSpec, proposal: MutationProposal) -> SceneSpec:
    """Apply the validated patches to a copy; policy/ID changes are rejected by the patcher."""
    return apply_scene_patch(parent, proposal.patches)
