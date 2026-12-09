"""Deterministic offline model roles for the seeded-defect demo (plan T18, simulated executor).

Every decision reads the *evidence payload* the production agents would see: the functional critic
reads the failed hard checks, the vision critic reads the luminance metrics, and the evolution role
maps the cited finding metric to a typed patch.  The hidden case label is never consulted, so this
is a fair stand-in for the live roles in an offline mechanism demo.  Simulated evidence can never
be an accepted research result and the production policy still rejects it at commit time.
"""

from __future__ import annotations

import uuid
from typing import Any

from scenelab.contracts.agents import (
    AgentRole,
    InvocationContext,
    ModelQuote,
    ModelResponse,
    VerifiedFrame,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError

LIGHTING_METRICS = frozenset({"near_mid_ratio", "exit_mid_ratio", "lighting_contrast"})

PATCHES: dict[str, tuple[str, float]] = {
    "pipe_length_m": ("/pipe/centreline/1/z", 20.0),
    "robot_max_z_m": ("/robot/waypoints/1/z", 21.0),
    "near_mid_ratio": ("/lighting/entry_proxy_intensity", 800.0),
    "exit_mid_ratio": ("/lighting/entry_proxy_intensity", 800.0),
    "lighting_contrast": ("/lighting/entry_proxy_intensity", 800.0),
}


def _draft(payload: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    draft: dict[str, Any] = {
        "candidate_id": str(uuid.uuid4()),
        "evidence_manifest_sha256": (payload["input"].get("manifest_sha256") or "0" * 64),
        "findings": [],
        "scores": {},
        "evidence_sufficiency": "high",
        "decision": "pass",
        "uncertainties": [],
        "recommended_mutations": [],
    }
    draft.update(overrides)
    return draft


def functional_output(payload: dict[str, Any]) -> dict[str, Any]:
    if "failed_checks" not in payload["input"]:
        # Error-evidence path: a stage failed before any frame existed.
        stage = str(payload["input"].get("stage", "unknown"))
        findings = []
        for name in payload["input"].get("failed_tests", []):
            metric = None
            if "CentrelineLength" in name:
                metric = "pipe_length_m"
            elif "ReachesGoal" in name:
                metric = "robot_max_z_m"
            if metric is None:
                continue
            findings.append(
                {
                    "finding_id": f"f-{metric}",
                    "severity": "blocking",
                    "claim": f"the {name} test failed; the measured {metric} is off target",
                    "evidence_refs": [f"log:{name}"],
                    "metric": metric,
                    "observed": None,
                    "expected": None,
                    "confidence": "high",
                }
            )
        if not findings:
            findings = [
                {
                    "finding_id": f"f-stage-{stage}",
                    "severity": "blocking",
                    "claim": f"the {stage} stage failed; the scene must be repaired and re-run",
                    "evidence_refs": [f"stage:{stage}"],
                    "metric": None,
                    "confidence": "high",
                }
            ]
        return _draft(
            payload,
            findings=findings,
            decision="fail",
        )
    findings = []
    for check in payload["input"]["failed_checks"]:
        metric = check["check_id"]
        if metric not in {"pipe_length_m", "robot_max_z_m"}:
            continue
        findings.append(
            {
                "finding_id": f"f-{metric}",
                "severity": "blocking",
                "claim": f"the measured {metric} is off target",
                "evidence_refs": [f"metric:{metric}"],
                "metric": metric,
                "observed": check.get("observed"),
                "expected": check.get("expected"),
                "confidence": "high",
            }
        )
    return _draft(payload, findings=findings, decision="fail" if findings else "pass")


def vision_output(payload: dict[str, Any]) -> dict[str, Any]:
    luminance = payload["input"].get("luminance") or {}
    exit_mid = luminance.get("exit_mid_ratio")
    near_mid = luminance.get("near_mid_ratio")
    dark = (exit_mid is not None and exit_mid < 4.0) or (near_mid is not None and near_mid < 1.5)
    findings = []
    if dark:
        findings.append(
            {
                "finding_id": "f-lighting",
                "severity": "blocking",
                "claim": "the pipe interior is dark near the opening; daylight spill is missing",
                "evidence_refs": ["frame:interior_fixed_t0"],
                "metric": "near_mid_ratio",
                "observed": near_mid,
                "expected": 1.5,
                "confidence": "high",
            }
        )
    return _draft(
        payload,
        findings=findings,
        scores={
            "prompt_adherence": 2 if dark else 5,
            "expected_view_robot_visibility": 2 if dark else 5,
        },
        decision="fail" if dark else "pass",
    )


def evolution_output(payload: dict[str, Any]) -> dict[str, Any]:
    metric = ""
    for critique in payload["input"]["critiques"]:
        for finding in critique["findings"]:
            if finding.get("metric") in PATCHES:
                metric = finding["metric"]
                break
        if metric:
            break
    if not metric:
        raise SceneLabError(
            "offline evolution has no cited repairable metric",
            code=ErrorCode.MODEL_SCHEMA_INVALID,
        )
    pointer, value = PATCHES[metric]
    return {
        "parent_candidate_id": payload["input"]["parent_candidate_id"],
        "kind": "refine" if metric in LIGHTING_METRICS else "debug",
        "hypothesis": f"restore the measured {metric}",
        "predicted_metric": "lighting_contrast" if metric in LIGHTING_METRICS else metric,
        "before_value": None,
        "target_value": value,
        "patches": [{"op": "replace", "json_pointer": pointer, "value": value}],
        "evidence_ids": [],
        "search_result_ids": [],
        "reason": "repair the cited evidence",
    }


def ranker_output(payload: dict[str, Any]) -> dict[str, Any]:
    """Prefer the side with the higher recorded numeric score; equal scores are a tie."""
    left, right = payload["input"]["left"], payload["input"]["right"]
    a, b = float(left["numeric_score"]), float(right["numeric_score"])
    winner = "left" if a > b else "right" if b > a else "tie"
    return {
        "winner": winner,
        "reason": "offline ranker: the side with the higher recorded numeric score wins",
        "cited_frame_ids": [],
    }


def meta_review_output(payload: dict[str, Any]) -> dict[str, Any]:
    """Follow the deterministic policy's own suggestion."""
    data = payload["input"]
    return {
        "run_id": data["run_id"],
        "round": data["round"],
        "action": data["fallback_action"],
        "reason": "offline meta-review: follow the deterministic policy",
        "evidence_ids": [],
        "unresolved_disagreements": [],
        "next_focus": None,
    }


class OfflineDefectModel:
    """A ModelPort that answers only the offline demo roles."""

    model_id = "offline-defect-demo-v1"

    def generate_text(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse:
        del context
        role = AgentRole(role)
        if role is AgentRole.FUNCTIONAL_CRITIC:
            output = functional_output(payload)
        elif role is AgentRole.EVOLUTION:
            output = evolution_output(payload)
        elif role is AgentRole.RANKER:
            output = ranker_output(payload)
        elif role is AgentRole.META_REVIEW:
            output = meta_review_output(payload)
        else:
            raise AssertionError(f"offline demo model has no scripted output for {role.value!r}")
        return self._response(output)

    def generate_vision(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame],
        context: InvocationContext,
    ) -> ModelResponse:
        del frames, context
        if AgentRole(role) is not AgentRole.VISION_CRITIC:
            raise AssertionError(f"offline demo model cannot generate vision for {role!r}")
        return self._response(vision_output(payload))

    def quote_call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        context: InvocationContext,
        frames: list[VerifiedFrame] | None = None,
    ) -> ModelQuote:
        del role, payload, context, frames
        from datetime import UTC, datetime, timedelta

        return ModelQuote(
            model_id=self.model_id,
            input_tokens_upper_bound=1000,
            max_output_tokens=512,
            repair_attempts=0,
            cost_upper_bound_usd=0.0,
            price_table_sha256="0" * 64,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )

    def _response(self, output: dict[str, Any]) -> ModelResponse:
        return ModelResponse(
            output=dict(output),
            model_id=self.model_id,
            input_tokens=1000,
            output_tokens=200,
            actual_cost_usd=0.0,
            provider_request_id="offline-demo",
            latency_ms=0.0,
        )
