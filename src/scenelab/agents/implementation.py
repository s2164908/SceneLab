"""Typed implementation planning; the deterministic builder is the default (plan T10)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    ImplementationDraft,
    ImplementationPlan,
    InvocationContext,
    ModelPort,
    validate_agent_output,
)
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.runs import CandidateView
from scenelab.contracts.scene import ExtensionRef, SceneSpec
from scenelab.workers.extensions import ExtensionPolicy, ExtensionValidation, validate_extension

IMPLEMENTATION_TEMPLATE = "implementation"
BUILDER_VERSION = "scenelab.builder.v2"


class ImplementationAgent:
    """``prepare(spec, parent, context) -> ImplementationPlan`` through any ModelPort."""

    def __init__(
        self,
        model: ModelPort,
        *,
        template: PromptTemplate | None = None,
        policy: ExtensionPolicy | None = None,
        validator: Callable[[str, ExtensionPolicy | None], ExtensionValidation] | None = None,
    ) -> None:
        self._model = model
        self._template = template or load_prompt_template(IMPLEMENTATION_TEMPLATE)
        self._policy = policy or ExtensionPolicy()
        self._validator = validator or (
            lambda source, policy: validate_extension(source, policy, roslyn=True)
        )

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def prepare(
        self, spec: SceneSpec, parent: CandidateView | None, context: InvocationContext
    ) -> ImplementationPlan:
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "scene_spec_sha256": spec.sha256(),
                "parent_candidate_id": str(parent.candidate_id) if parent else None,
                "deterministic_builder": BUILDER_VERSION,
            },
        }
        rationale = "deterministic builder"
        extension_source: str | None = None
        try:
            response = self._model.generate_text(AgentRole.IMPLEMENTATION, payload, context)
            draft = validate_agent_output(AgentRole.IMPLEMENTATION, response.output)
            assert isinstance(draft, ImplementationDraft)
            rationale = draft.rationale
            extension_source = draft.extension_source
        except Exception as exc:
            rationale = f"deterministic builder (model unavailable: {type(exc).__name__})"
        extension_ref: ExtensionRef | None = None
        if extension_source is not None:
            validation = self._validator(extension_source, self._policy)
            if validation.valid:
                digest = sha256_hex(extension_source)
                extension_ref = ExtensionRef(
                    source_sha256=digest,
                    artifact_id=uuid.uuid5(uuid.NAMESPACE_URL, f"extension:{digest}"),
                    entry_type="GeneratedExtension",
                    validator_policy_version=validation.policy_version,
                )
            else:
                rationale = (
                    f"{rationale} [extension rejected: {'; '.join(validation.errors)[:500]}]"
                )[:2000]
                extension_source = None
        return ImplementationPlan(
            proposal_id=uuid.uuid5(
                uuid.NAMESPACE_URL, f"plan:{spec.sha256()}:{context.idempotency_key}"
            ),
            scene_spec_sha256=spec.sha256(),
            builder_version=BUILDER_VERSION,
            extension_source=extension_source,
            extension_ref=extension_ref,
            rationale=rationale,
        )

    @staticmethod
    def stage(workspace: Path, plan: ImplementationPlan) -> ExtensionRef | None:
        """Stage an accepted extension into a workspace; returns the pinned reference."""
        if plan.extension_source is None or plan.extension_ref is None:
            return None
        from scenelab.workers.extensions import ExtensionValidation, stage_extension

        return stage_extension(
            workspace,
            plan.extension_source,
            ExtensionValidation(
                valid=True,
                policy_version=plan.extension_ref.validator_policy_version,
                roslyn="skipped",
            ),
        )
