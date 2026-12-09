"""Persistence boundaries against a real disposable PostgreSQL database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from scenelab.contracts.common import hash_json
from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.runs import Caller, RunRequest

CALLER = Caller(caller_id="test-n8n", role="n8n")


def request(**overrides):
    return RunRequest.model_validate(
        {"prompt": "inspect pipe", "condition": "F", "seed": 11, **overrides}
    )


def test_creation_idempotency_and_conflict(run_repository, db_engine):
    from scenelab.storage.models import EventRow, OutboxRow, RunRow

    first = run_repository.create_run(request(), CALLER, "create-1")
    assert run_repository.create_run(request(), CALLER, "create-1").run_id == first.run_id
    with pytest.raises(SceneLabError) as exc:
        run_repository.create_run(request(prompt="different"), CALLER, "create-1")
    assert exc.value.code == "IDEMPOTENCY_CONFLICT"
    with db_engine.connect() as tx:
        for table in [RunRow, EventRow, OutboxRow]:
            assert tx.scalar(select(func.count()).select_from(table)) == 1
    assert first.revision == 1
    assert first.budget_usage.candidates.spent == 0


def test_run_view_reports_spend_from_the_ledger_and_the_jobs(run_repository, pipe20):
    """The run row's own spend counters are never written, so the view reads the records that hold
    the spend (the X5 rehearsal found them at zero for a real run that spent US$0.023)."""
    from scenelab.storage.models import InvocationRow, JobRow

    run = run_repository.create_run(request(), CALLER, "spend-view")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "spend")
        for key, status, reserved, actual in [
            ("settled", "SUCCEEDED", "0.10", "0.023"),
            ("failed", "FAILED", "0.05", "0.05"),
            ("lost", "INDETERMINATE", "0.02", "0.02"),
            ("held", "SENT", "0.04", "0"),
            ("queued", "RESERVED", "0.01", "0"),
        ]:
            tx.add(
                InvocationRow(
                    run_id=run.run_id,
                    candidate_id=candidate.candidate_id,
                    role="vision",
                    input_hash="0" * 64,
                    idempotency_key=key,
                    model_id="test",
                    prompt_hash="0" * 64,
                    status=status,
                    reserved_usd=reserved,
                    actual_usd=actual,
                )
            )
        for seed, status, timeout in [
            (11, "SUCCEEDED", 180),
            (22, "CANCELLED", 150),
            (33, "READY", 200),
        ]:
            tx.add(
                JobRow(
                    run_id=run.run_id,
                    candidate_id=candidate.candidate_id,
                    candidate_snapshot_sha256="0" * 64,
                    kind="final_replay",
                    seed=seed,
                    timeout_s=timeout,
                    status=status,
                )
            )
    usage = run_repository.get_run(run.run_id).budget_usage
    assert usage.inference_usd.spent == pytest.approx(0.093)
    assert usage.inference_usd.reserved == pytest.approx(0.05)
    assert usage.unity_worker_s.spent == 330
    assert usage.unity_worker_s.reserved == 200


def test_concurrent_create_returns_one_run(run_repository):
    barrier = Barrier(2)

    def create():
        barrier.wait()
        return run_repository.create_run(request(), CALLER, "concurrent-create").run_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert len(set(executor.map(lambda _: create(), range(2)))) == 1


def test_rollback_leaves_no_candidate_event_or_outbox_orphan(run_repository, db_engine, pipe20):
    from scenelab.storage.models import CandidateRow, EventRow, OutboxRow

    run = run_repository.create_run(request(), CALLER, "rollback")
    with pytest.raises(RuntimeError, match="abort"), run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "candidate-1")
        raise RuntimeError("abort")
    assert run_repository.get_run(run.run_id).revision == 1
    with db_engine.connect() as tx:
        assert tx.scalar(select(func.count()).select_from(CandidateRow)) == 0
        assert tx.scalar(select(func.count()).select_from(EventRow)) == 1
        assert tx.scalar(select(func.count()).select_from(OutboxRow)) == 1


@pytest.mark.parametrize(
    "field", ["spec_json", "spec_hash", "parent_id", "root_id", "extension_hash", "mutation_json"]
)
def test_candidate_snapshot_immutable_in_database(run_repository, db_engine, pipe20, field):
    from scenelab.storage.models import CandidateRow

    run = run_repository.create_run(request(), CALLER, "immutable")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(
            tx, run.run_id, None, pipe20, None, "candidate-1"
        )
    values = {
        "spec_json": {},
        "spec_hash": "0" * 64,
        "parent_id": uuid4(),
        "root_id": uuid4(),
        "extension_hash": "1" * 64,
        "mutation_json": {"reason": "changed"},
    }
    with pytest.raises(DBAPIError, match="immutable"), db_engine.begin() as tx:
        tx.execute(
            update(CandidateRow)
            .where(CandidateRow.id == candidate.candidate_id)
            .values(**{field: values[field]})
        )
    assert run_repository.list_candidates(run.run_id)[0].spec_sha256 == pipe20.sha256()


def test_concurrent_revision_updates_accept_only_one(run_repository):
    run = run_repository.create_run(request(), CALLER, "revision-race")
    barrier = Barrier(2)

    def append():
        barrier.wait()
        try:
            with run_repository.transaction() as tx:
                event = run_repository.append_event(
                    tx, run.run_id, 1, EventType.TASK_CREATED, {"task_id": str(uuid4())}
                )
                return event.revision
        except SceneLabError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: append(), range(2)))
    assert outcomes.count(2) == 1
    assert outcomes.count("REVISION_CONFLICT") == 1
    assert run_repository.get_run(run.run_id).revision == 2


def test_candidate_allocation_is_idempotent_and_enforces_cap(run_repository, pipe20):
    run = run_repository.create_run(request(budget={"candidate_cap": 1}), CALLER, "cap")
    with run_repository.transaction() as tx:
        first = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    with run_repository.transaction() as tx:
        repeated = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    assert repeated.candidate_id == first.candidate_id
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c2")
    assert exc.value.code == "BUDGET_EXHAUSTED"
    assert run_repository.get_run(run.run_id).candidate_count == 1
    assert run_repository.get_run(run.run_id).budget_usage.candidates.spent == 1


def test_event_read_redacts_credentials_and_hashes_visible_payload(run_repository):
    run = run_repository.create_run(request(), CALLER, "redact")
    with run_repository.transaction() as tx:
        run_repository.append_event(
            tx,
            run.run_id,
            1,
            EventType.TASK_FAILED,
            {
                "authorization": "Bearer secret-token-123",
                "nested": {"password": "sensitive123"},
                "diagnostic": "api_key=abcdefghi",
            },
        )
    event = run_repository.list_events(run.run_id, 1)[0]
    assert "secret-token" not in event.model_dump_json()
    assert "sensitive123" not in event.model_dump_json()
    assert "abcdefghi" not in event.model_dump_json()
    assert event.payload_hash == hash_json(event.payload)


def test_migration_and_restart_preserve_run_graph(run_repository, db_engine, pipe20):
    from scenelab.storage.repository import RunRepository

    run = run_repository.create_run(request(), CALLER, "restart")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    db_engine.dispose()
    restarted = RunRepository(db_engine)
    assert restarted.get_run(run.run_id).revision == 2
    assert restarted.list_candidates(run.run_id)[0] == candidate
    assert [e.revision for e in restarted.list_events(run.run_id)] == [1, 2]
    with db_engine.connect() as tx:
        assert (
            tx.scalar(text("SELECT version_num FROM alembic_version"))
            == "0005_run_artifact_store_root"
        )


def test_outbox_retries_preserve_event_identity(run_repository, db_engine):
    from scenelab.storage.models import OutboxRow
    from scenelab.storage.outbox import OutboxPublisher

    run_repository.create_run(request(), CALLER, "outbox")
    deliveries = []

    def uncertain_send(topic, payload):
        deliveries.append((topic, payload["event_id"]))
        if len(deliveries) == 1:
            raise RuntimeError("authorization=secret-token-123 response lost")

    publisher = OutboxPublisher(run_repository.sessions, uncertain_send)
    assert publisher.publish_batch() == 0
    with db_engine.connect() as tx:
        saved = tx.execute(
            select(OutboxRow.attempts, OutboxRow.last_error, OutboxRow.published_at)
        ).one()
        assert saved.attempts == 1
        assert "secret-token" not in saved.last_error
        assert saved.published_at is None
    assert publisher.publish_batch() == 1
    assert publisher.publish_batch() == 0
    assert len(deliveries) == 2
    assert deliveries[0] == deliveries[1]


def test_event_stream_is_capped_and_append_only(run_repository, db_engine):
    from sqlalchemy import delete

    from scenelab.storage.models import EventRow

    run = run_repository.create_run(request(), CALLER, "pagination")
    with run_repository.transaction() as tx:
        for revision in range(1, 105):
            run_repository.append_event(
                tx, run.run_id, revision, EventType.TASK_CREATED, {"sequence": revision}
            )
    first = run_repository.list_events(run.run_id)
    assert len(first) == 100
    assert [e.revision for e in run_repository.list_events(run.run_id, 100)] == [
        101,
        102,
        103,
        104,
        105,
    ]
    with pytest.raises(DBAPIError, match="immutable"), db_engine.begin() as tx:
        tx.execute(delete(EventRow).where(EventRow.id == first[0].event_id))


def test_child_snapshot_matches_mutation_and_keeps_root(run_repository, pipe20):
    from scenelab.contracts.agents import MutationProposal
    from scenelab.contracts.scene import apply_scene_patch

    run = run_repository.create_run(request(), CALLER, "child")
    with run_repository.transaction() as tx:
        root = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "root")
    parent_id = root.candidate_id
    for i in range(2):
        proposal = MutationProposal(
            parent_candidate_id=parent_id,
            kind="debug",
            hypothesis="Restore route",
            predicted_metric="robot_max_z_m",
            patches=[{"op": "replace", "json_pointer": "/robot/max_speed_m_s", "value": 0.8}],
            reason="motion repair",
        )
        child_spec = apply_scene_patch(pipe20, proposal.patches)
        with run_repository.transaction() as tx:
            child = run_repository.create_candidate(
                tx, run.run_id, parent_id, child_spec, proposal, f"debug-{i}"
            )
        assert child.root_id == root.candidate_id
        assert child.parent_id == parent_id
        parent_id = child.candidate_id
    proposal = proposal.model_copy(update={"parent_candidate_id": parent_id})
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, parent_id, child_spec, proposal, "debug-3")
    assert exc.value.code == "BUDGET_EXHAUSTED"
    assert run_repository.get_run(run.run_id).candidate_count == 3


def test_terminal_or_cancel_pending_run_denies_new_candidates(run_repository, pipe20):
    from scenelab.contracts.runs import RunStatus

    run = run_repository.create_run(request(), CALLER, "terminal")
    with run_repository.transaction() as tx:
        run_repository.transition_run(
            tx, run.run_id, 1, RunStatus.FAILED, reason="operator fixture"
        )
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    assert exc.value.code == "ILLEGAL_TRANSITION"
    assert (
        run_repository.request_cancel(run.run_id, CALLER, "cancel", "already failed").status
        == RunStatus.FAILED
    )


def test_candidate_deletion_cannot_remove_snapshot(run_repository, db_engine, pipe20):
    from sqlalchemy import delete

    from scenelab.storage.models import CandidateRow

    run = run_repository.create_run(request(), CALLER, "delete")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    with pytest.raises(DBAPIError, match="immutable"), db_engine.begin() as tx:
        tx.execute(delete(CandidateRow).where(CandidateRow.id == candidate.candidate_id))


def test_expired_run_denies_candidate_allocation(run_repository, db_engine, pipe20):
    from scenelab.storage.models import RunRow

    run = run_repository.create_run(request(), CALLER, "expired")
    with db_engine.begin() as tx:
        tx.execute(
            update(RunRow)
            .where(RunRow.id == run.run_id)
            .values(deadline_at=func.clock_timestamp() - text("interval '1 second'"))
        )
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "c1")
    assert exc.value.code == "BUDGET_EXHAUSTED"
    assert exc.value.field == "wall_time_s"
    assert run_repository.get_run(run.run_id).candidate_count == 0


@pytest.mark.parametrize(
    "target", ["winner", "task", "artifact", "invocation", "critique", "ranking"]
)
def test_database_rejects_cross_run_attribution(run_repository, db_engine, pipe20, target):
    from sqlalchemy.orm import Session

    from scenelab.storage.models import (
        ArtifactRow,
        CritiqueRow,
        InvocationRow,
        RankingRow,
        RunRow,
        TaskRow,
    )

    a = run_repository.create_run(request(), CALLER, "run-a")
    b = run_repository.create_run(request(), CALLER, "run-b")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, b.run_id, None, pipe20, None, "b-candidate")
        invocation = InvocationRow(
            id=uuid4(),
            run_id=b.run_id,
            candidate_id=candidate.candidate_id,
            role="vision",
            input_hash="0" * 64,
            idempotency_key="b-invocation",
            model_id="test",
            prompt_hash="0" * 64,
            reserved_usd=0,
        )
        tx.add(invocation)
        tx.flush()
        invocation_id = invocation.id
    with pytest.raises(DBAPIError), Session(db_engine) as tx, tx.begin():
        if target == "winner":
            tx.execute(
                update(RunRow).where(RunRow.id == a.run_id).values(winner_id=candidate.candidate_id)
            )
        elif target == "task":
            tx.add(
                TaskRow(
                    run_id=a.run_id,
                    candidate_id=candidate.candidate_id,
                    role="vision",
                    kind="critic",
                    input_hash="0" * 64,
                    idempotency_key="a-task",
                )
            )
        elif target == "artifact":
            tx.add(
                ArtifactRow(
                    run_id=a.run_id,
                    candidate_id=candidate.candidate_id,
                    content_hash="0" * 64,
                    storage_key="sha256/test",
                    size=1,
                    kind="extension_source",
                    logical_name="extension.cs",
                    mime_type="text/plain",
                )
            )
        elif target == "invocation":
            tx.add(
                InvocationRow(
                    run_id=a.run_id,
                    candidate_id=candidate.candidate_id,
                    role="vision",
                    input_hash="0" * 64,
                    idempotency_key="a-invocation",
                    model_id="test",
                    prompt_hash="0" * 64,
                    reserved_usd=0,
                )
            )
        elif target == "critique":
            tx.add(
                CritiqueRow(
                    run_id=a.run_id,
                    candidate_id=candidate.candidate_id,
                    invocation_id=invocation_id,
                    output_json={},
                    input_hash="0" * 64,
                    evidence_hash="0" * 64,
                    policy_version="policy_v1",
                )
            )
        else:
            tx.add(
                RankingRow(
                    run_id=a.run_id,
                    invocation_id=invocation_id,
                    output_json={},
                    input_hash="0" * 64,
                    evidence_hashes=[],
                    policy_version="policy_v1",
                    model_ids=[],
                )
            )
        tx.flush()


@pytest.mark.parametrize("change", ["budget", "callback"])
def test_creation_idempotency_survives_operator_policy_change(run_repository, change):
    from scenelab.callbacks import CallbackRegistry
    from scenelab.storage.repository import RunRepository

    body = request(callback_id="n8n_terminal")
    first = run_repository.create_run(body, CALLER, "policy-change")
    policy = run_repository.policy
    if change == "budget":
        policy = policy.model_copy(
            update={"budget_ceiling": policy.budget_ceiling.model_copy(update={"candidate_cap": 1})}
        )
    restarted = RunRepository(
        run_repository.engine,
        policy=policy,
        callbacks=CallbackRegistry({}) if change == "callback" else run_repository.callbacks,
    )
    assert restarted.create_run(body, CALLER, "policy-change").run_id == first.run_id
    with pytest.raises(SceneLabError) as exc:
        restarted.create_run(
            request(prompt="other", callback_id="n8n_terminal"), CALLER, "policy-change"
        )
    assert exc.value.code == "IDEMPOTENCY_CONFLICT"


def test_unstorable_mutation_text_is_rejected_before_snapshot_write(run_repository, pipe20):
    from scenelab.contracts.agents import MutationProposal
    from scenelab.contracts.scene import apply_scene_patch

    run = run_repository.create_run(request(), CALLER, "mutation-text")
    with run_repository.transaction() as tx:
        root = run_repository.create_candidate(tx, run.run_id, None, pipe20, None, "root")
    proposal = MutationProposal(
        parent_candidate_id=root.candidate_id,
        kind="debug",
        hypothesis="bad\x00hypothesis",
        predicted_metric="robot_max_z_m",
        patches=[{"op": "replace", "json_pointer": "/robot/max_speed_m_s", "value": 0.8}],
        reason="repair",
    )
    child_spec = apply_scene_patch(pipe20, proposal.patches)
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.create_candidate(
            tx, run.run_id, root.candidate_id, child_spec, proposal, "bad-child"
        )
    assert exc.value.code == "VALIDATION_ERROR"
    assert exc.value.field == "mutation.hypothesis"
    assert run_repository.get_run(run.run_id).candidate_count == 1


def test_invalid_terminal_reason_rolls_back_state_event_and_outbox(run_repository):
    from scenelab.contracts.runs import RunStatus

    run = run_repository.create_run(request(), CALLER, "terminal-text")
    with pytest.raises(SceneLabError) as exc, run_repository.transaction() as tx:
        run_repository.transition_run(tx, run.run_id, 1, RunStatus.FAILED, reason="bad\x00reason")
    assert exc.value.code == "VALIDATION_ERROR"
    assert exc.value.field == "terminal_reason"
    after = run_repository.get_run(run.run_id)
    assert after.status == "CREATED" and after.revision == 1
    assert len(run_repository.list_events(run.run_id)) == 1
