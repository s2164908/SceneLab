"""T01: fakes implement the declared ports, wrap fixtures, and their typed outputs round-trip."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    InvocationContext,
    ModelPort,
    ModelQuote,
    ModelResponse,
    VerifiedFrame,
)
from scenelab.contracts.common import loads_strict, sha256_hex
from scenelab.contracts.errors import (
    ErrorCode,
    PolicyDeniedError,
    ResultConflictError,
    SceneLabError,
    StaleLeaseError,
)
from scenelab.contracts.evidence import (
    FRAME_IDS,
    EvidenceManifest,
    FixtureEnvelope,
    reject_fixture_wrapper,
)
from scenelab.contracts.ports import (
    CriticPort,
    DeliveryReceipt,
    EligibleCandidate,
    ExecutionResult,
    JobRepositoryPort,
    RankingPort,
    ResultPort,
    UnityRunnerPort,
)
from scenelab.contracts.runs import BudgetUsage, CapUsage, JobStatus, RunResult, RunStatus
from tests.fakes import FIXTURE_VERSION, FakeClock, wrap_fixture
from tests.fakes.builders import det_uuid, make_job, make_manifest, make_snapshot
from tests.fakes.critics import FakeCriticPort
from tests.fakes.execution import FakeUnityRunner
from tests.fakes.leases import FakeJobRepository
from tests.fakes.models import FakeModelPort
from tests.fakes.ranking import FakeRankingPort
from tests.fakes.results import FakeResultPort


def _ctx(role: AgentRole = AgentRole.VISION_CRITIC, **kw) -> InvocationContext:
    return InvocationContext(
        run_id=kw.pop("run_id", uuid4()),
        agent_role=role,
        idempotency_key="k1",
        policy_version="policy_v1",
        max_output_tokens=2048,
        deadline_at=datetime(2026, 10, 4, 13, 0, tzinfo=UTC),
        **kw,
    )


def test_fakes_satisfy_declared_ports():
    assert isinstance(FakeModelPort(), ModelPort)
    assert isinstance(FakeCriticPort(), CriticPort)
    assert isinstance(FakeRankingPort(), RankingPort)
    assert isinstance(FakeResultPort(), ResultPort)
    assert isinstance(FakeUnityRunner(), UnityRunnerPort)
    assert isinstance(FakeJobRepository(), JobRepositoryPort)


def test_fake_model_port_scripts_records_and_quotes():
    port = FakeModelPort()
    port.script(AgentRole.PLANNER, {"a": 1}).always(
        AgentRole.RANKER, {"winner": "tie", "reason": "r"}
    )
    resp = port.generate_text(AgentRole.PLANNER, {"x": 1}, _ctx(AgentRole.PLANNER))
    assert isinstance(resp, ModelResponse) and resp.output == {"a": 1}
    assert (
        port.generate_text(AgentRole.RANKER, {}, _ctx(AgentRole.RANKER)).output["winner"] == "tie"
    )
    assert (
        port.generate_text(AgentRole.RANKER, {}, _ctx(AgentRole.RANKER)).output["winner"] == "tie"
    )
    with pytest.raises(AssertionError):  # an unscripted role is a test bug, never a silent default
        port.generate_text(AgentRole.META_REVIEW, {}, _ctx(AgentRole.META_REVIEW))
    quote = port.quote_call(AgentRole.PLANNER, {}, _ctx(AgentRole.PLANNER))
    assert isinstance(quote, ModelQuote) and quote.cost_upper_bound_usd >= port.cost_usd
    assert [c.kind for c in port.calls].count("quote") == 1
    assert len(port.calls_for(AgentRole.RANKER)) == 2


def test_verified_frames_refuse_wrong_bytes():
    data = b"\x89PNG..."
    ok = VerifiedFrame("chase@t0", "chase", 0.0, data, sha256_hex(data))
    port = FakeModelPort().always(AgentRole.VISION_CRITIC, {})
    port.generate_vision(AgentRole.VISION_CRITIC, {}, [ok], _ctx())
    assert port.calls[0].frame_ids == ("chase@t0",)
    with pytest.raises(ValueError):
        VerifiedFrame("chase@t0", "chase", 0.0, data, sha256_hex(b"other"))
    with pytest.raises(ValueError):
        VerifiedFrame("chase@t5", "chase", 5.0, data, sha256_hex(data))


def test_fixture_envelopes_are_marked_and_rejected_by_production(pipe20):
    manifest, _ = make_manifest(pipe20)
    env = wrap_fixture("manifest", manifest)
    assert env.is_test_fixture is True and env.fixture_id.startswith(FIXTURE_VERSION)
    with pytest.raises(PolicyDeniedError):
        reject_fixture_wrapper(env.model_dump(mode="json"))
    reject_fixture_wrapper(
        manifest.model_dump(mode="json")
    )  # an unwrapped production payload passes
    # the enclosed typed output keeps the production schema: it round-trips unchanged
    again = EvidenceManifest.model_validate(
        FixtureEnvelope.model_validate(env.model_dump(mode="json")).payload
    )
    assert again == manifest and again.sha256() == manifest.sha256()


def test_enclosed_fixture_outputs_round_trip(pipe20):
    manifest, _ = make_manifest(pipe20)
    critic = FakeCriticPort().inspect(None, manifest, _ctx())  # type: ignore[arg-type]
    assert Critique.model_validate(loads_strict(critic.canonical_json())) == critic
    cands = [EligibleCandidate(uuid4(), "a" * 64, uuid4(), s) for s in (0.2, 0.9, 0.9)]
    decision = FakeRankingPort().rank_round(cands, 1, _ctx(AgentRole.RANKER))
    assert decision.winner_id == decision.ordered_candidate_ids[0]
    assert type(decision).model_validate(decision.to_jsonable()) == decision
    tie_break = sorted([cands[1].candidate_id, cands[2].candidate_id], key=str)
    assert decision.ordered_candidate_ids[:2] == tie_break  # equal scores fall back to candidate id
    results = FakeResultPort(fail_times=1)
    rid = uuid4()
    usage = BudgetUsage(
        candidates=CapUsage(cap=12),
        inference_usd=CapUsage(cap=10),
        unity_worker_s=CapUsage(cap=2700),
        wall_time_s=CapUsage(cap=3600),
        exploration_rounds=CapUsage(cap=3),
    )
    results.add_result(
        RunResult(run_id=rid, status=RunStatus.FAILED, accepted=False, budget_usage=usage)
    )
    assert results.finalize_result(rid).accepted is False
    assert results.dispatch_terminal_callback(rid, "cb", 5).status == "failed"
    receipt = results.dispatch_terminal_callback(rid, "cb", 5)
    assert (
        receipt.status == "delivered"
        and DeliveryReceipt.model_validate(receipt.to_jsonable()) == receipt
    )
    with pytest.raises(SceneLabError):
        results.finalize_result(uuid4())


def test_fake_manifest_is_structurally_valid_and_complete(pipe20):
    manifest, blobs = make_manifest(pipe20)
    assert [f.frame_id for f in manifest.frames] == list(FRAME_IDS)
    assert len(manifest.artifacts) == 6 + 27
    assert set(blobs) == {a.artifact_id for a in manifest.artifacts}
    assert manifest.hardware_profile.simulated is True  # never confusable with real evidence
    with pytest.raises(Exception):  # the contract itself refuses an eight-frame manifest
        EvidenceManifest.model_validate(
            {
                **manifest.model_dump(mode="json"),
                "frames": manifest.model_dump(mode="json")["frames"][:8],
            }
        )


def test_manifest_contract_rejects_dangling_and_mistyped_artifact_references(pipe20):
    manifest, _ = make_manifest(pipe20)
    data = manifest.model_dump(mode="json")
    dangling = {
        **data,
        "artifacts": [
            a for a in data["artifacts"] if a["artifact_id"] != data["telemetry_artifact_id"]
        ],
    }
    with pytest.raises(Exception, match="telemetry_artifact_id"):
        EvidenceManifest.model_validate(dangling)
    mistyped = {**data, "editor_log_artifact_id": data["telemetry_artifact_id"]}
    with pytest.raises(Exception):
        EvidenceManifest.model_validate(mistyped)


def test_execution_result_carries_exactly_one_outcome(pipe20):
    manifest, blobs = make_manifest(pipe20)
    assert ExecutionResult(manifest=manifest, error=None, artifacts=blobs).manifest is manifest
    with pytest.raises(ValueError):
        ExecutionResult(manifest=None, error=None)


# --- FakeJobRepository documents (does not prove) the T05 semantics ---------------------------------------
def test_fake_job_repository_models_fencing(pipe20):
    clock = FakeClock()
    repo = FakeJobRepository(clock)
    job = make_job(pipe20)
    repo.add_job(job, make_snapshot(pipe20, job))
    lease1 = repo.claim_job(job.job_id, "w1", "claim-a")
    assert lease1.fencing_token == 1
    assert repo.claim_job(job.job_id, "w1", "claim-a").fencing_token == 1  # same claim, same lease
    with pytest.raises(SceneLabError) as exc:
        repo.claim_job(job.job_id, "w2", "claim-b")
    assert exc.value.code == "JOB_NOT_READY"
    clock.advance(31)
    assert repo.expire_leases() == [job.job_id]
    lease2 = repo.claim_job(job.job_id, "w2", "claim-b")
    assert (lease2.attempt, lease2.fencing_token) == (2, 2)
    manifest_late, _ = make_manifest(pipe20, job=job, attempt=1, fencing_token=1)
    with pytest.raises(StaleLeaseError):  # the old worker's late result must not commit
        repo.commit_result(job.job_id, 1, 1, manifest_late)
    manifest_ok, _ = make_manifest(pipe20, job=job, attempt=2, fencing_token=2)
    view = repo.commit_result(job.job_id, 2, 2, manifest_ok)
    assert view.status == JobStatus.SUCCEEDED and view.manifest_sha256 == manifest_ok.sha256()
    assert repo.commit_result(job.job_id, 2, 2, manifest_ok).manifest_sha256 == view.manifest_sha256
    with pytest.raises(ResultConflictError):
        repo.commit_result(job.job_id, 2, 2, manifest_late)
    with pytest.raises(StaleLeaseError):
        repo.commit_result(job.job_id, 1, 1, manifest_late)


def test_fake_job_repository_limits_infrastructure_retries(pipe20):
    clock = FakeClock()
    repo = FakeJobRepository(clock)
    job = make_job(pipe20)
    repo.add_job(job, make_snapshot(pipe20, job))
    for expected_status in (JobStatus.READY, JobStatus.FAILED):
        repo.claim_job(job.job_id, "w", f"c{expected_status}")
        clock.advance(31)
        repo.expire_leases()
        assert repo.status(job.job_id) == expected_status
    assert ErrorCode.WORKER_LOST.value  # typed failure code exists for the reaped attempt
    _ = timedelta, det_uuid
