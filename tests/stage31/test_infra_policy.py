from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.infra_policy import (
    EVALUATION_STEPS,
    POLICY_PATH,
    InfraDecision,
    InfraPolicy,
    InfraPolicyError,
    policy_sha256,
)

ROOT = Path(__file__).resolve().parents[2]
POLICY = repo_root() / POLICY_PATH


def test_the_committed_policy_has_the_plan_s_closed_lists() -> None:
    policy = InfraPolicy.load()
    assert policy.retryable_reasons == {
        "unity_crash",
        "suite_timeout",
        "worker_fault",
        "display_unavailable",
        "provider_outage",
    }
    assert policy.attention_reasons == {"harness_defect"}
    assert policy.max_retries == 2
    assert policy.resume_from_last_completed_step is True
    # 30 Oct, K2 (manager-approved): frozen at 1.5 x the maximum of every completed measurement since int 110
    # (docs/stage31/operations.md): load 1.5 x 126.9 s = 190.3 s, job 1.5 x 153.8 s = 230.7 s, suite 240 s
    assert policy.watchdog.status == "frozen"
    assert policy.watchdog.load_s == 190.3
    assert policy.watchdog.job_timeout_s == 230.7
    assert policy.watchdog.suite_timeout_s == 240.0


def test_the_policy_hash_is_canonical_and_file_layout_independent(tmp_path: Path) -> None:
    doc = json.loads(POLICY.read_text())
    other = tmp_path / "policy.json"
    other.write_text(json.dumps(doc, indent=4, sort_keys=True))
    assert policy_sha256(POLICY) == policy_sha256(other)
    assert len(policy_sha256(POLICY)) == 64


@pytest.mark.parametrize(
    ("reason", "failure", "decision"),
    [
        ("unity_crash", 1, InfraDecision.RETRY),
        ("provider_outage", 2, InfraDecision.RETRY),
        ("suite_timeout", 3, InfraDecision.ATTENTION),
        ("harness_defect", 1, InfraDecision.ATTENTION),
        ("safety_violation", 1, InfraDecision.FUNCTIONAL_FINAL),
        ("model_refusal", 99, InfraDecision.FUNCTIONAL_FINAL),
    ],
)
def test_retry_attention_and_functional_decisions(
    reason: str, failure: int, decision: InfraDecision
) -> None:
    assert InfraPolicy.load().decide(reason, failures_including_current=failure) is decision


def test_retry_resumes_at_the_first_incomplete_step() -> None:
    assert InfraPolicy.resume_at(()) == "compile"
    assert InfraPolicy.resume_at(("compile", "plan")) == "execute"
    assert InfraPolicy.resume_at(EVALUATION_STEPS) == "complete"
    with pytest.raises(ValueError, match="prefix"):
        InfraPolicy.resume_at(("plan",))


def test_the_committed_watchdog_is_calibrated_and_matches_its_evidence() -> None:
    policy = InfraPolicy.load()
    watchdog = policy.require_calibrated()
    assert watchdog.complete
    assert watchdog.effective_load_s == 190.3
    assert watchdog.effective_job_timeout_s == 230.7
    assert watchdog.effective_suite_timeout_s == 240.0
    for path in watchdog.evidence:
        assert (ROOT / path.split("#")[0]).is_file(), path
    job = json.loads((ROOT / "artifacts" / "stage31-k2" / "watchdog.json").read_text())
    loads = json.loads((ROOT / "artifacts" / "stage31-k2" / "load-all-completed.json").read_text())
    # job: p99.9 of the healthy episode-profile runs x 1.5, rounded up to 0.1 s
    assert job["job_timeout"]["bound_s"] == watchdog.job_timeout_s
    assert job["job_timeout"]["samples"] < 1000  # so p99.9 is the sample maximum
    # load: 1.5 x the maximum of every completed load (11,958 since int 110), rounded up to 0.1 s
    assert loads["launches_with_load_s"] >= 11958
    assert math.ceil(loads["max_load_s"] * 1.5 * 10 - 1e-9) / 10 == watchdog.load_s
    assert loads["bound_if_all_completed_p99_9x1.5"] == watchdog.load_s
    # no completed load in the evidence is above the watchdog (none would have been killed)
    assert loads["max_load_s"] < watchdog.load_s
    # the per-launch suite timeout is the job timeout rounded up to 10 s and never shorter
    assert watchdog.suite_timeout_s == math.ceil(watchdog.job_timeout_s / 10) * 10
    assert watchdog.suite_timeout_s >= watchdog.job_timeout_s


def test_the_frozen_values_reach_the_unity_suite_command() -> None:
    from scenelab.stage31.execute import UnityV3Executor

    watchdog = InfraPolicy.load().require_calibrated()
    executor = UnityV3Executor(
        verifier=lambda **_: None,  # type: ignore[arg-type]
        load_watchdog_s=watchdog.effective_load_s,
        job_timeout_s=watchdog.effective_job_timeout_s,
        suite_timeout_s=watchdog.effective_suite_timeout_s,
    )
    assert (executor.load_watchdog_s, executor.job_timeout_s, executor.suite_timeout_s) == (
        190.3,
        230.7,
        240.0,
    )


def test_the_run_path_refuses_an_uncalibrated_watchdog(tmp_path: Path) -> None:
    doc = json.loads(POLICY.read_text())
    doc["watchdog"].update(
        load_s=None,
        job_timeout_s=None,
        suite_timeout_s=None,
        evidence=None,
        status="pending_k2",
    )
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(doc))
    with pytest.raises(InfraPolicyError, match="K2"):
        InfraPolicy.load(path).require_calibrated()


def test_a_provisional_watchdog_stops_hung_launches_but_is_never_calibrated(
    tmp_path: Path,
) -> None:
    doc = json.loads(POLICY.read_text())
    doc["watchdog"].update(
        load_s=120, job_timeout_s=None, suite_timeout_s=None, evidence=None, status="provisional"
    )
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(doc))
    policy = InfraPolicy.load(path)
    assert policy.watchdog.effective_load_s == 120
    assert policy.watchdog.effective_job_timeout_s is None
    assert not policy.watchdog.complete
    with pytest.raises(InfraPolicyError, match="K2"):
        policy.require_calibrated()
    doc["watchdog"]["job_timeout_s"] = 100.0
    path.write_text(json.dumps(doc))
    with pytest.raises(InfraPolicyError, match="provisional"):
        InfraPolicy.load(path)
    doc["watchdog"].update(load_s=None, job_timeout_s=None, status="pending_k2")
    path.write_text(json.dumps(doc))
    pending = InfraPolicy.load(path)
    assert pending.watchdog.effective_load_s is None


def test_an_editor_hang_under_the_load_watchdog_is_retried_not_an_attention_stop() -> None:
    """The suite reports a hung editor as infra_reason ``editor_hang``; the executor turns it into
    ``unity_crash``, which the policy retries (twice) before it raises ATTENTION."""
    policy = InfraPolicy.load()
    assert policy.decide("unity_crash", failures_including_current=1) is InfraDecision.RETRY
    assert policy.decide("unity_crash", failures_including_current=2) is InfraDecision.RETRY
    assert policy.decide("unity_crash", failures_including_current=3) is InfraDecision.ATTENTION
    assert policy.decide("harness_defect", failures_including_current=1) is InfraDecision.ATTENTION


def test_a_frozen_watchdog_requires_every_bound_and_its_evidence(tmp_path: Path) -> None:
    doc = json.loads(POLICY.read_text())
    path = tmp_path / "policy.json"
    for key, value in (
        ("load_s", None),
        ("job_timeout_s", None),
        ("suite_timeout_s", None),
        ("evidence", None),
        ("evidence", []),
    ):
        broken = json.loads(json.dumps(doc))
        broken["watchdog"][key] = value
        path.write_text(json.dumps(broken))
        with pytest.raises(InfraPolicyError, match=r"positive|evidence"):
            InfraPolicy.load(path)
    shorter = json.loads(json.dumps(doc))
    shorter["watchdog"]["suite_timeout_s"] = 100.0
    path.write_text(json.dumps(shorter))
    with pytest.raises(InfraPolicyError, match="suite timeout"):
        InfraPolicy.load(path)
    doc["watchdog"].update(load_s=10.0, job_timeout_s=20.0, suite_timeout_s=30.0)
    path.write_text(json.dumps(doc))
    assert InfraPolicy.load(path).require_calibrated().complete
