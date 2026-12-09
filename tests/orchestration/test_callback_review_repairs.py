"""A2 resubmission: terminal callbacks keep the imported n8n protocol."""

from __future__ import annotations

import dataclasses
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import select, update

from scenelab import callbacks, cli
from scenelab.callbacks import DbDeliveryStore
from scenelab.contracts.errors import ErrorCode
from scenelab.storage.models import CallbackDeliveryRow, RunRow
from tests.orchestration.test_replay import _env


def _terminal(db_engine, run_repository, tmp_path):
    *_, coordinator, _store = env = _env(
        db_engine, run_repository, tmp_path, callback_id="n8n_terminal"
    )
    run = env[1]
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="CANCELLED"))
    return run, coordinator


def _dispatcher(monkeypatch, *, posts, sleeps, response=503):
    original = callbacks.CallbackDispatcher

    def make(*args, **kwargs):
        def post(*_args):
            posts.append(_args)
            return response.pop(0) if isinstance(response, list) else response

        return original(*args, post=post, sleep=sleeps.append, **kwargs)

    monkeypatch.setattr(callbacks, "CallbackDispatcher", make)
    monkeypatch.setenv("SCENELAB_API_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("SCENELAB_CALLBACK_SECRET_N8N", "offline-callback-test-secret")


def test_finalization_attempts_delivery_without_retry_sleeps(
    db_engine, run_repository, tmp_path, monkeypatch, caplog
):
    run, coordinator = _terminal(db_engine, run_repository, tmp_path)
    posts, sleeps = [], []
    _dispatcher(monkeypatch, posts=posts, sleeps=sleeps)
    result = coordinator.finalize_result(run.run_id)
    assert result.status.value == "CANCELLED"
    assert len(posts) == 1
    assert sleeps == []
    # Nothing retries it automatically, so the one failed attempt must say how to retry it.
    assert f"scenelab watchdog --retry-callback {run.run_id}" in caplog.text
    with coordinator.sessions() as tx:
        delivery = tx.scalar(
            select(CallbackDeliveryRow).where(CallbackDeliveryRow.run_id == run.run_id)
        )
        assert delivery.status == "failed" and delivery.attempts == 1


def test_missing_api_base_warns_and_records_retryable_delivery(
    db_engine, run_repository, tmp_path, monkeypatch, caplog
):
    run, coordinator = _terminal(db_engine, run_repository, tmp_path)
    monkeypatch.delenv("SCENELAB_API_BASE_URL", raising=False)
    result = coordinator.finalize_result(run.run_id)
    assert result.status.value == "CANCELLED"
    assert "SCENELAB_API_BASE_URL" in caplog.text
    with coordinator.sessions() as tx:
        delivery = tx.scalar(
            select(CallbackDeliveryRow).where(CallbackDeliveryRow.run_id == run.run_id)
        )
        assert delivery.status == "failed" and delivery.attempts == 0


def test_watchdog_command_retries_failed_delivery_without_receiver_ack(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    run, coordinator = _terminal(db_engine, run_repository, tmp_path)
    monkeypatch.delenv("SCENELAB_API_BASE_URL", raising=False)
    result = coordinator.finalize_result(run.run_id)
    store = DbDeliveryStore(db_engine)
    with coordinator.sessions() as tx:
        revision = tx.get(RunRow, run.run_id).revision
    initial = store.get_or_create(run.run_id, "n8n_terminal", revision)
    store.save(dataclasses.replace(initial, status="failed", attempts=1, last_error="HTTP 503"))
    posts, sleeps = [], []
    _dispatcher(monkeypatch, posts=posts, sleeps=sleeps, response=204)
    from scenelab.commands import watchdog

    monkeypatch.setattr(watchdog, "create_database_engine", lambda _url: db_engine)
    assert (
        cli.main(
            ["watchdog", "--database-url", "offline-test", "--retry-callback", str(run.run_id)]
        )
        == cli.EXIT_OK
    )
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "delivered" and receipt["delivery_id"] == str(initial.delivery_id)
    assert len(posts) == 1 and sleeps == []
    with coordinator.sessions() as tx:
        assert tx.get(RunRow, run.run_id).result_json == result.model_dump(mode="json")
    # Already-delivered callbacks are idempotent and never sent again.
    assert (
        cli.main(
            ["watchdog", "--database-url", "offline-test", "--retry-callback", str(run.run_id)]
        )
        == cli.EXIT_OK
    )
    assert len(posts) == 1


def test_cancelled_worker_reservation_remains_in_budget(db_engine, run_repository, tmp_path):
    _spec, run, candidate, jobs, coordinator, _store = _env(db_engine, run_repository, tmp_path)
    created = coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    job = created[0]
    lease = jobs.claim_job(job.job_id, "unity-01", "cancelled-budget")
    jobs.fail_job(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, error_code=ErrorCode.CANCELLED
    )
    usage = coordinator.budget_usage(run.run_id).unity_worker_s
    assert usage.spent == job.timeout_s
    assert usage.reserved == sum(other.timeout_s for other in created[1:])


def test_watchdog_retry_schedule_is_outside_finalization(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    run, coordinator = _terminal(db_engine, run_repository, tmp_path)
    monkeypatch.delenv("SCENELAB_API_BASE_URL", raising=False)
    result = coordinator.finalize_result(run.run_id)
    posts, sleeps = [], []
    _dispatcher(monkeypatch, posts=posts, sleeps=sleeps, response=[503, 503, 503, 204])
    from scenelab.commands import watchdog

    monkeypatch.setattr(watchdog, "create_database_engine", lambda _url: db_engine)
    assert (
        cli.main(
            ["watchdog", "--database-url", "offline-test", "--retry-callback", str(run.run_id)]
        )
        == cli.EXIT_OK
    )
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "delivered" and receipt["attempts"] == 4
    assert sleeps == [5, 30, 120]
    assert coordinator.finalize_result(run.run_id) == result
    assert len(posts) == 4


@pytest.mark.parametrize("backend", ["memory", "postgres"])
def test_older_callback_failure_cannot_overwrite_successful_retry(
    db_engine, run_repository, tmp_path, monkeypatch, backend
):
    run, coordinator = _terminal(db_engine, run_repository, tmp_path)
    monkeypatch.delenv("SCENELAB_API_BASE_URL", raising=False)
    coordinator.finalize_result(run.run_id)
    with coordinator.sessions() as tx:
        revision = tx.get(RunRow, run.run_id).revision
    store = (
        DbDeliveryStore(db_engine) if backend == "postgres" else callbacks.InMemoryDeliveryStore()
    )
    initial = store.get_or_create(run.run_id, "n8n_terminal", revision)
    started, finish = Event(), Event()

    def older_post(*_args):
        started.set()
        assert finish.wait(10)
        return 503

    def make(post):
        return callbacks.CallbackDispatcher(
            callbacks.CallbackRegistry.load(),
            store,
            coordinator,
            api_base_url="http://127.0.0.1:8000",
            post=post,
            retry_delays_s=(),
            environ={"SCENELAB_CALLBACK_SECRET_N8N": "offline-test-secret"},
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        older = pool.submit(make(older_post).dispatch, run.run_id, "n8n_terminal", revision)
        try:
            assert started.wait(10)
            newer = make(lambda *_args: 204).retry_failed(run.run_id, "n8n_terminal", revision)
            assert newer.status == "delivered"
        finally:
            finish.set()
        receipt = older.result(timeout=10)
    stored = store.get_or_create(run.run_id, "n8n_terminal", revision)
    assert receipt.status == stored.status == "delivered"
    assert stored.delivery_id == initial.delivery_id
    assert stored.last_error is None
