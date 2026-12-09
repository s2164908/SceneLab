"""Deterministic Stage 3.1 calibration derivations.

The K2 checkpoint derives watchdog, job-timeout and per-actor safety values from measured
samples.  This module only computes those values; freezing them into the lock and infrastructure
policy remains an explicit checkpoint operation.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Final

from scenelab.stage31.playmode_results import episode_verdict

CALIBRATION_SCHEMA: Final = "stage31-k2-calibration/v1"
WATCHDOG_RULE: Final = "p99.9 x 1.5"
A_CAL_RULE: Final = "5th percentile of measured deceleration"


class CalibrationError(ValueError):
    """Measured calibration input is missing, non-finite, or outside its physical domain."""


@dataclass(frozen=True)
class TimeoutBound:
    samples: int
    p99_9_s: float
    bound_s: float

    def as_dict(self) -> dict[str, int | float | str]:
        return {
            "samples": self.samples,
            "p99_9_s": self.p99_9_s,
            "rule": WATCHDOG_RULE,
            "bound_s": self.bound_s,
        }


def nearest_rank(values: Sequence[float], percentile: float) -> float:
    """Return a nearest-rank percentile without interpolating between samples."""
    if not values:
        raise CalibrationError("calibration needs at least one sample")
    if not 0 < percentile <= 100:
        raise CalibrationError("percentile must be in (0, 100]")
    checked = [_positive(value, "calibration sample") for value in values]
    rank = max(1, math.ceil(percentile / 100 * len(checked)))
    return sorted(checked)[rank - 1]


def timeout_bound(samples_s: Sequence[float], *, resolution_s: float = 0.1) -> TimeoutBound:
    """Apply the plan's p99.9 x 1.5 rule and round a timeout upward to 0.1 s."""
    if resolution_s <= 0:
        raise CalibrationError("timeout resolution must be positive")
    measured = nearest_rank(samples_s, 99.9)
    raw = Decimal(str(measured)) * Decimal("1.5")
    step = Decimal(str(resolution_s))
    rounded = (raw / step).to_integral_value(rounding=ROUND_CEILING) * step
    return TimeoutBound(
        samples=len(samples_s),
        p99_9_s=round(measured, 9),
        bound_s=float(rounded),
    )


OUTPUT_CAP_RULE: Final = (
    "DEC-99: the next multiple of 1024 at or above 1.25 x the largest observed reply, never below the "
    "p99.9 of measured output tokens rounded up to a multiple of 1024"
)
OUTPUT_CAP_HEADROOM: Final = Decimal("1.25")
OUTPUT_CAP_START: Final = {"compiler": 16384, "planner": 32768, "evolution": 16384}
TOKEN_STEP: Final = 1024


def output_cap_proposal(
    samples_by_role: Mapping[str, Sequence[int]],
    *,
    truncated_by_role: Mapping[str, int] | None = None,
) -> dict[str, object]:
    """Propose each role's hard output cap from measured development calls.

    DEC-99: the proposal is the next multiple of 1024 at or above 1.25 x the largest observed
    reply (a truncated call's size is only a lower bound of what the model would have written), and
    never below the nearest-rank 99.9th percentile rounded up the same way (``p99_9_cap``, the
    earlier rule).  With fewer than 1000 samples the percentile is the sample maximum, which the
    result says (``p99_9_is_sample_max``).  A role with any call that stopped at the cap
    (``truncated``) is flagged ``needs_attention``: its largest observed reply understates the
    need.
    """
    roles: dict[str, object] = {}
    for role, samples in sorted(samples_by_role.items()):
        measured = nearest_rank([float(v) for v in samples], 99.9)
        p99_9_cap = max(TOKEN_STEP, math.ceil(measured / TOKEN_STEP) * TOKEN_STEP)
        largest = int(max(samples))
        headroom = int(
            (Decimal(largest) * OUTPUT_CAP_HEADROOM / TOKEN_STEP).to_integral_value(ROUND_CEILING)
        )
        cap = max(p99_9_cap, headroom * TOKEN_STEP)
        truncated = int((truncated_by_role or {}).get(role, 0))
        roles[role] = {
            "samples": len(samples),
            "max": int(max(samples)),
            "p99_9": int(measured),
            "p99_9_is_sample_max": len(samples) < 1000,
            "p99_9_cap": p99_9_cap,
            "proposed_cap": cap,
            "starting_cap": OUTPUT_CAP_START.get(role),
            "truncated_calls": truncated,
            "needs_attention": truncated > 0,
        }
    return {"schema": "stage31-output-caps/v1", "rule": OUTPUT_CAP_RULE, "roles": roles}


def actor_deceleration(trial_decelerations_m_s2: Sequence[float]) -> float:
    """Freeze the conservative 5th-percentile deceleration for one actor.

    A caller supplies one measured mean deceleration per stopping trial.  Sampling every
    telemetry interval would mix cruise samples into the percentile and make the value depend on
    how long an actor travelled before braking.
    """
    return round(nearest_rank(trial_decelerations_m_s2, 5), 9)


def build_k2_calibration(
    *,
    load_times_s: Sequence[float],
    job_times_s: Sequence[float],
    trials_by_actor: Mapping[str, Sequence[float]],
) -> dict[str, object]:
    """Build the reviewable K2 facts; this does not mutate or freeze committed config."""
    if not trials_by_actor:
        raise CalibrationError("at least one actor needs stopping trials")
    actors = {
        actor_id: {
            "trials": len(values),
            "rule": A_CAL_RULE,
            "a_cal_m_s2": actor_deceleration(values),
        }
        for actor_id, values in sorted(trials_by_actor.items())
        if actor_id
    }
    if len(actors) != len(trials_by_actor):
        raise CalibrationError("actor ids must be non-empty")
    return {
        "schema": CALIBRATION_SCHEMA,
        "load_watchdog": timeout_bound(load_times_s).as_dict(),
        "job_timeout": timeout_bound(job_times_s).as_dict(),
        "deceleration": actors,
    }


def suite_timeout_s(job_timeout_s: float) -> float:
    """The per-launch suite timeout: the job timeout rounded up to the next 10 s."""
    return float(math.ceil(job_timeout_s / 10) * 10)


def freeze_infra_policy_document(
    document: Mapping[str, object],
    calibration: Mapping[str, object],
    *,
    evidence: Sequence[str] = ("K2 calibration",),
) -> dict[str, object]:
    """Return a validated copy with K2 bounds applied; ``evidence`` names the derivation inputs."""
    from scenelab.stage31.infra_policy import InfraPolicy

    output = json.loads(json.dumps(document))
    expected_schema = "scenelab.stage31.infra-policy/v1"
    if output.get("schema") != expected_schema:
        raise CalibrationError("not a Stage 3.1 infrastructure policy")
    if calibration.get("schema") != CALIBRATION_SCHEMA:
        raise CalibrationError("not a Stage 3.1 K2 calibration")
    load = calibration.get("load_watchdog")
    job = calibration.get("job_timeout")
    if not isinstance(load, Mapping) or not isinstance(job, Mapping):
        raise CalibrationError("calibration timeout facts are missing")
    load_s = _positive(load.get("bound_s"), "load watchdog bound")
    job_s = _positive(job.get("bound_s"), "job timeout bound")
    output["watchdog"] = {
        "status": "frozen",
        "rule": WATCHDOG_RULE,
        "load_s": load_s,
        "job_timeout_s": job_s,
        "suite_timeout_s": suite_timeout_s(job_s),
        "evidence": list(evidence),
    }
    InfraPolicy.from_mapping(output)
    return output


BUNDLE_DIR_KEY = "__bundle_dir"


def watchdog_samples(summaries: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Healthy-run timings from ``stage31-unity-suite/v1`` summaries.

    A run is healthy when its EPISODE TEST passed (the bundle's ``playmode-results.xml``, found
    through the summary's ``__bundle_dir``) and no stage was stopped or timed out; the suite exit
    code is not the criterion, because a full-filter run's code also reflects unrelated tests.  A
    bundle whose results show more than the episode tests executed is REFUSED, named in
    ``refused_bundles`` (never silently dropped).  A summary with no bundle directory cannot be
    checked and is counted in ``unchecked_runs``.  ``job_times_s`` are the suite wall times;
    ``load_times_s`` are the per-launch times to load that the suite records as ``load_s`` (older
    summaries do not carry it and are counted in ``without_load_s``).
    """
    jobs: list[float] = []
    loads: list[float] = []
    skipped = without_load = unchecked = 0
    refused: list[str] = []
    for summary in summaries:
        stages = summary.get("stages")
        directory = summary.get(BUNDLE_DIR_KEY)
        if not isinstance(directory, (str, Path)):
            unchecked += 1
            continue
        verdict = episode_verdict(Path(directory))
        if verdict.status == "refused":
            refused.append(verdict.message(Path(directory)))
            continue
        if (
            not verdict.passed
            or not isinstance(stages, list)
            or any(isinstance(s, Mapping) and s.get("timed_out") for s in stages)
        ):
            skipped += 1
            continue
        wall = summary.get("wall_s")
        if isinstance(wall, (int, float)) and not isinstance(wall, bool) and wall > 0:
            jobs.append(float(wall))
        for stage in stages:
            value = stage.get("load_s") if isinstance(stage, Mapping) else None
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
                loads.append(float(value))
            else:
                without_load += 1
    return {
        "job_times_s": jobs,
        "load_times_s": loads,
        "unhealthy_runs_skipped": skipped,
        "unchecked_runs": unchecked,
        "refused_bundles": refused,
        "stages_without_load_s": without_load,
    }


def _positive(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CalibrationError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise CalibrationError(f"{name} must be finite and positive")
    return result


__all__ = [
    "A_CAL_RULE",
    "BUNDLE_DIR_KEY",
    "CALIBRATION_SCHEMA",
    "WATCHDOG_RULE",
    "CalibrationError",
    "TimeoutBound",
    "actor_deceleration",
    "build_k2_calibration",
    "freeze_infra_policy_document",
    "nearest_rank",
    "suite_timeout_s",
    "timeout_bound",
]
