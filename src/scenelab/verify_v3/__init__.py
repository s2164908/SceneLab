"""Stage 3.1 verification from written evidence, never Unity's self-report."""

from __future__ import annotations

from scenelab.verify_v3.predicates import PredicateResult, verify_predicates
from scenelab.verify_v3.safety import SafetyResult, recompute_safety

__all__ = ["PredicateResult", "SafetyResult", "recompute_safety", "verify_predicates"]
