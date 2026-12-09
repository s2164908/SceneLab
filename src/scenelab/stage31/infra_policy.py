"""The frozen Stage 3.1 infrastructure policy.

The policy is data in ``config/stage31_infra_policy_v1.json``.  It distinguishes an
infrastructure failure, which may resume at the last completed evaluation step, from a
functional outcome, which is final.  ``harness_defect`` is infrastructure but raises
ATTENTION immediately because retrying the same defective harness cannot help.

The load watchdog and job timeout are derived at K2 from measured p99.9 values by the plan's
``p99.9 x 1.5`` rule; a caller that needs a runnable policy must request calibration and will fail
until they are frozen.  Until then the load watchdog may carry a ``provisional`` value (29 Oct: an
editor that re-opens a populated Library hangs in about 0.2 % of launches and a hang otherwise costs
the 900 s suite backstop): it stops a launch whose project has not loaded, but it never counts as
calibrated, so ``require_calibrated`` and the gate's ``watchdog`` check still refuse it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root

POLICY_SCHEMA: Final = "scenelab.stage31.infra-policy/v1"
POLICY_ID: Final = "stage31_infra_policy_v1"
POLICY_PATH: Final = Path("config") / "stage31_infra_policy_v1.json"
RETRYABLE_REASONS: Final = frozenset(
    {
        "unity_crash",
        "suite_timeout",
        "worker_fault",
        "display_unavailable",
        "provider_outage",
    }
)
ATTENTION_REASONS: Final = frozenset({"harness_defect"})
MAX_RETRIES: Final = 2
EVALUATION_STEPS: Final = (
    "compile",
    "plan",
    "execute",
    "evolve",
    "select",
    "replay",
)
_TOP_LEVEL_KEYS = frozenset(
    {
        "schema",
        "policy_id",
        "retryable_reasons",
        "attention_reasons",
        "functional_policy",
        "max_retries",
        "resume_from_last_completed_step",
        "watchdog",
    }
)
_WATCHDOG_KEYS = frozenset(
    {"status", "rule", "load_s", "job_timeout_s", "suite_timeout_s", "evidence"}
)


class InfraPolicyError(ValueError):
    """The infrastructure policy is malformed or is not yet runnable."""


class InfraDecision(StrEnum):
    RETRY = "retry"
    ATTENTION = "attention"
    FUNCTIONAL_FINAL = "functional_final"


@dataclass(frozen=True)
class WatchdogCalibration:
    status: str
    rule: str
    load_s: float | None
    job_timeout_s: float | None
    suite_timeout_s: float | None = None
    evidence: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        return (
            self.status == "frozen"
            and self.load_s is not None
            and self.job_timeout_s is not None
            and self.suite_timeout_s is not None
            and bool(self.evidence)
        )

    @property
    def effective_load_s(self) -> float | None:
        """The load watchdog the executors apply: provisional or frozen, never a pending one."""
        return self.load_s if self.status in {"provisional", "frozen"} else None

    @property
    def effective_job_timeout_s(self) -> float | None:
        """The job timeout the executors apply: only a frozen one."""
        return self.job_timeout_s if self.complete else None

    @property
    def effective_suite_timeout_s(self) -> float | None:
        """The per-launch suite timeout the executors apply: only a frozen one."""
        return self.suite_timeout_s if self.complete else None


@dataclass(frozen=True)
class InfraPolicy:
    retryable_reasons: frozenset[str]
    attention_reasons: frozenset[str]
    functional_policy: str
    max_retries: int
    resume_from_last_completed_step: bool
    watchdog: WatchdogCalibration
    canonical: dict[str, Any]

    @classmethod
    def load(cls, path: Path | None = None) -> InfraPolicy:
        policy_path = path or repo_root() / POLICY_PATH
        try:
            doc = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise InfraPolicyError(f"{policy_path}: cannot read policy: {exc}") from exc
        return cls.from_mapping(doc)

    @classmethod
    def from_mapping(cls, doc: Mapping[str, Any]) -> InfraPolicy:
        actual = set(doc)
        if actual != _TOP_LEVEL_KEYS:
            raise InfraPolicyError(
                f"policy keys differ: missing {sorted(_TOP_LEVEL_KEYS - actual)}, "
                f"unknown {sorted(actual - _TOP_LEVEL_KEYS)}"
            )
        if doc["schema"] != POLICY_SCHEMA or doc["policy_id"] != POLICY_ID:
            raise InfraPolicyError("policy schema or id does not match stage31_infra_policy_v1")
        retryable = _string_set(doc["retryable_reasons"], "retryable_reasons")
        attention = _string_set(doc["attention_reasons"], "attention_reasons")
        if retryable != RETRYABLE_REASONS:
            raise InfraPolicyError(f"retryable reasons differ from the plan: {sorted(retryable)}")
        if attention != ATTENTION_REASONS:
            raise InfraPolicyError(f"attention reasons differ from the plan: {sorted(attention)}")
        if retryable & attention:
            raise InfraPolicyError("a reason cannot both retry and raise attention")
        if doc["functional_policy"] != "everything_else_is_functional_and_final":
            raise InfraPolicyError("everything outside the closed infrastructure list is final")
        if doc["max_retries"] != MAX_RETRIES:
            raise InfraPolicyError(f"max_retries must be {MAX_RETRIES}")
        if doc["resume_from_last_completed_step"] is not True:
            raise InfraPolicyError("infrastructure retries must resume, not restart")
        watchdog_doc = doc["watchdog"]
        if not isinstance(watchdog_doc, dict) or set(watchdog_doc) != _WATCHDOG_KEYS:
            raise InfraPolicyError(
                "watchdog must contain exactly status, rule, load_s, job_timeout_s, "
                "suite_timeout_s and evidence"
            )
        for key in ("load_s", "job_timeout_s", "suite_timeout_s"):
            value = watchdog_doc[key]
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
            ):
                raise InfraPolicyError(f"watchdog.{key} must be null or a positive number")
        evidence_doc = watchdog_doc["evidence"]
        if evidence_doc is not None and (
            not isinstance(evidence_doc, list)
            or not all(isinstance(v, str) and v for v in evidence_doc)
        ):
            raise InfraPolicyError("watchdog.evidence must be null or a list of paths")
        watchdog = WatchdogCalibration(
            status=str(watchdog_doc["status"]),
            rule=str(watchdog_doc["rule"]),
            load_s=watchdog_doc["load_s"],
            job_timeout_s=watchdog_doc["job_timeout_s"],
            suite_timeout_s=watchdog_doc["suite_timeout_s"],
            evidence=tuple(evidence_doc or ()),
        )
        if watchdog.status not in {"pending_k2", "provisional", "frozen"}:
            raise InfraPolicyError("watchdog.status must be pending_k2, provisional or frozen")
        if watchdog.status == "provisional" and (
            watchdog.load_s is None
            or watchdog.job_timeout_s is not None
            or watchdog.suite_timeout_s is not None
        ):
            raise InfraPolicyError(
                "a provisional watchdog needs a positive load_s and no job_timeout_s"
            )
        if watchdog.status == "frozen" and not watchdog.complete:
            raise InfraPolicyError(
                "a frozen watchdog needs positive load_s, job_timeout_s, suite_timeout_s "
                "and its evidence paths"
            )
        if (
            watchdog.suite_timeout_s is not None
            and watchdog.job_timeout_s is not None
            and watchdog.suite_timeout_s < watchdog.job_timeout_s
        ):
            raise InfraPolicyError("the suite timeout cannot be shorter than the job timeout")
        if watchdog.status == "pending_k2" and (
            watchdog.load_s is not None
            or watchdog.job_timeout_s is not None
            or watchdog.suite_timeout_s is not None
        ):
            raise InfraPolicyError("a pending watchdog cannot claim uncalibrated bounds")
        canonical = json.loads(json.dumps(doc, sort_keys=True))
        return cls(
            retryable_reasons=retryable,
            attention_reasons=attention,
            functional_policy=str(doc["functional_policy"]),
            max_retries=int(doc["max_retries"]),
            resume_from_last_completed_step=True,
            watchdog=watchdog,
            canonical=canonical,
        )

    def sha256(self) -> str:
        return hash_json(self.canonical)

    def decide(self, reason: str, *, failures_including_current: int) -> InfraDecision:
        """Decide after one attempt failed.

        ``failures_including_current`` is 1 for the original failure, 2 after one retry, and
        3 after two retries.  A third infrastructure failure raises ATTENTION.
        """
        if failures_including_current < 1:
            raise ValueError("failures_including_current must be at least 1")
        if reason in self.attention_reasons:
            return InfraDecision.ATTENTION
        if reason in self.retryable_reasons:
            if failures_including_current <= self.max_retries:
                return InfraDecision.RETRY
            return InfraDecision.ATTENTION
        return InfraDecision.FUNCTIONAL_FINAL

    def require_calibrated(self) -> WatchdogCalibration:
        if not self.watchdog.complete:
            raise InfraPolicyError(
                "the Stage 3.1 watchdog is not frozen; derive load_s, job_timeout_s and suite_timeout_s at K2"
            )
        return self.watchdog

    @staticmethod
    def resume_at(completed_steps: tuple[str, ...]) -> str:
        """The first uncompleted step, enforcing the evaluation's fixed order."""
        if completed_steps != EVALUATION_STEPS[: len(completed_steps)]:
            raise ValueError(
                f"completed steps must be a prefix of {EVALUATION_STEPS}, got {completed_steps}"
            )
        if len(completed_steps) == len(EVALUATION_STEPS):
            return "complete"
        return EVALUATION_STEPS[len(completed_steps)]


def _string_set(value: object, name: str) -> frozenset[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise InfraPolicyError(f"{name} must be a list of strings")
    if len(value) != len(set(value)):
        raise InfraPolicyError(f"{name} contains duplicates")
    return frozenset(value)


def policy_sha256(path: Path | None = None) -> str:
    return InfraPolicy.load(path).sha256()
