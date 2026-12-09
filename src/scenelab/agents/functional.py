"""Functional critic: findings from independently verified evidence (plan T09).

The critic is a proposal generator. Gates come from the Python verifier and are authoritative: a
model can never mark a failed gate as passed, and a blocking claim without an evidence reference is
demoted to an uncertainty. A model is consulted only to diagnose a failure: when every hard gate
passes there is nothing to diagnose, and the first live planner run showed what asking anyway yields
(an abstention with low sufficiency for each candidate whose gates were verified valid).
"""

from __future__ import annotations

from typing import Any

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    CritiqueDraft,
    InvocationContext,
    ModelPort,
    validate_agent_output,
)
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import ErrorEvidence, EvidenceManifest, HardGateReport
from scenelab.contracts.goals import GoalSpec
from scenelab.storage.artifacts import ArtifactReader

FUNCTIONAL_TEMPLATE = "functional_critic"
CRITIC_ID = "functional-1"
# The deterministic verdict when every hard gate passes: no model, so no model id or prompt template.
VERIFIER_MODEL_ID = "deterministic-verifier"
ALL_GATES_PASS_TEMPLATE_SHA256 = sha256_hex("functional-critic:all-gates-pass:v1")


class FunctionalCritic:
    def __init__(
        self,
        model: ModelPort,
        *,
        template: PromptTemplate | None = None,
        reader: ArtifactReader | None = None,
    ) -> None:
        self._model = model
        self._template = template or load_prompt_template(FUNCTIONAL_TEMPLATE)
        self._reader = reader

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def inspect(
        self,
        goal: GoalSpec,
        evidence: EvidenceManifest,
        context: InvocationContext,
        *,
        gates: HardGateReport | None = None,
    ) -> Critique:
        if gates is None:
            if self._reader is None:
                raise SceneLabError(
                    "functional criticism without gates needs an artifact reader",
                    code=ErrorCode.INTERNAL_ERROR,
                )
            from scenelab.evidence.verify import evaluate_hard_gates

            gates = evaluate_hard_gates(evidence, self._reader)
        if gates.valid:
            return Critique(
                critic_id=CRITIC_ID,
                candidate_id=evidence.candidate_id,
                evidence_manifest_sha256=evidence.sha256(),
                model_id=VERIFIER_MODEL_ID,
                prompt_template_sha256=ALL_GATES_PASS_TEMPLATE_SHA256,
                findings=[],
                scores={},
                evidence_sufficiency="high",
                decision="pass",
                uncertainties=[],
                recommended_mutations=[],
            )
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "goal_id": str(goal.goal_id),
                "manifest_sha256": evidence.sha256(),
                "candidate_id": str(evidence.candidate_id),
                "gates_valid": gates.valid,
                "failed_checks": [
                    {
                        "check_id": check.check_id.value,
                        "observed": check.observed,
                        "expected": check.expected,
                        "unit": check.unit,
                    }
                    for check in gates.checks
                    if not check.passed
                ],
            },
        }
        response = self._model.generate_text(AgentRole.FUNCTIONAL_CRITIC, payload, context)
        draft = validate_agent_output(AgentRole.FUNCTIONAL_CRITIC, response.output)
        assert isinstance(draft, CritiqueDraft)
        if draft.evidence_manifest_sha256 != evidence.sha256():
            raise SceneLabError(
                "critique references a different evidence manifest",
                code=ErrorCode.ARTIFACT_INVALID,
                field="evidence_manifest_sha256",
            )
        findings = []
        uncertainties = list(draft.uncertainties)
        for finding in draft.findings:
            if finding.severity == "blocking" and not finding.evidence_refs:
                uncertainties.append(
                    f"uncited blocking claim demoted to uncertainty: {finding.claim}"
                )
                continue
            findings.append(finding)
        decision = draft.decision
        blocking = any(finding.severity == "blocking" for finding in findings)
        if not gates.valid and decision == "pass":
            decision = "fail"  # the verifier, not the model, decides validity
        elif gates.valid and decision == "fail" and not blocking:
            decision = "abstain"
        return Critique(
            critic_id=CRITIC_ID,
            candidate_id=evidence.candidate_id,
            evidence_manifest_sha256=evidence.sha256(),
            model_id=response.model_id,
            prompt_template_sha256=self._template.sha256,
            findings=findings,
            scores=draft.scores,
            evidence_sufficiency=draft.evidence_sufficiency,
            decision=decision,
            uncertainties=uncertainties,
            recommended_mutations=draft.recommended_mutations,
        )

    def inspect_error(
        self, goal: GoalSpec, error: ErrorEvidence, context: InvocationContext
    ) -> Critique:
        """A compiler/import failure is diagnosed from the error evidence; frames stay empty."""
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "goal_id": str(goal.goal_id),
                "stage": error.stage.value,
                "error_code": str(error.error_code),
                "compile_ok": error.compile_ok,
                "log_refs": [str(ref.artifact_id) for ref in error.logs],
                "failed_tests": list(error.failed_tests),
            },
        }
        response = self._model.generate_text(AgentRole.FUNCTIONAL_CRITIC, payload, context)
        draft = validate_agent_output(AgentRole.FUNCTIONAL_CRITIC, response.output)
        assert isinstance(draft, CritiqueDraft)
        return Critique(
            critic_id=CRITIC_ID,
            candidate_id=error.candidate_id,
            evidence_manifest_sha256=error.spec_sha256,
            model_id=response.model_id,
            prompt_template_sha256=self._template.sha256,
            findings=draft.findings,
            scores={},
            evidence_sufficiency="high",
            decision="fail",
            uncertainties=list(draft.uncertainties),
            recommended_mutations=draft.recommended_mutations,
        )

    @staticmethod
    def unavailable(candidate_id: Any, manifest_sha256: str, reason: str) -> Critique:
        """The model gave no usable diagnosis of a failure: a failing verdict with nothing cited.

        The verifier already said the candidate failed, so the decision stays ``fail``; only the model's
        diagnosis is missing, at low sufficiency, and the reason stays on the record.
        """
        return Critique(
            critic_id=CRITIC_ID,
            candidate_id=candidate_id,
            evidence_manifest_sha256=manifest_sha256,
            model_id=VERIFIER_MODEL_ID,
            prompt_template_sha256=ALL_GATES_PASS_TEMPLATE_SHA256,
            findings=[],
            scores={},
            evidence_sufficiency="low",
            decision="fail",
            uncertainties=[reason],
            recommended_mutations=[],
        )

    @staticmethod
    def visual_decision_for_error(error: ErrorEvidence) -> str:
        """A compilation failure has no frames to assess: visual criticism is not applicable."""
        return "not_applicable" if not error.frames else "fail"
