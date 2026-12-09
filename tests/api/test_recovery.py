"""Operator recovery and diagnostics use existing authentication and typed errors."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from scenelab.orchestration.scheduler import Scheduler
from tests.api import test_runs
from tests.api.test_runs import CREATE, N8N, OPERATOR, REQUEST, WORKER

client = test_runs.client


@pytest.mark.parametrize("headers,status", [({}, 401), (N8N, 403), (WORKER, 403)])
@pytest.mark.parametrize(
    "path,method",
    [
        ("/v1/runs/{run_id}/recover", "post"),
        ("/v1/workers/one/capabilities", "get"),
        ("/v1/workers/isolation?workers=one,two", "get"),
    ],
)
def test_recovery_routes_require_operator(client, headers, status, path, method):
    response = getattr(client, method)(path.format(run_id=uuid4()), headers=headers)
    assert response.status_code == status


def test_operator_recovery_is_idempotent_and_handles_missing_run(client):
    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    first = client.post(f"/v1/runs/{run_id}/recover", headers=OPERATOR)
    assert first.status_code == 200, first.text
    assert first.json()["run_id"] == run_id
    second = client.post(f"/v1/runs/{run_id}/recover", headers=OPERATOR)
    assert second.json()["events_applied"] == 0
    missing = client.post(f"/v1/runs/{uuid4()}/recover", headers=OPERATOR)
    assert missing.status_code == 404 and missing.json()["code"] == "NOT_FOUND"


def test_http_recovery_refuses_another_owner(client, db_engine):
    from datetime import UTC, datetime
    from uuid import UUID

    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    assert Scheduler(db_engine, owner_id="other-owner")._acquire_lease(
        UUID(run_id), datetime.now(UTC)
    )
    response = client.post(f"/v1/runs/{run_id}/recover", headers=OPERATOR)
    assert response.status_code == 409 and response.json()["code"] == "STALE_LEASE"


def test_http_recovery_refuses_a_run_while_its_driver_runs_a_job(
    client, db_engine, run_repository, tmp_path
):
    """X4: while ``scenelab run`` drives a run, the operator route cannot recover it."""
    from tests.orchestration.test_pipeline import _create_run
    from tests.orchestration.test_run_ownership import _DuringJob, _pipeline

    run = _create_run(run_repository)
    probe = _DuringJob(lambda job: client.post(f"/v1/runs/{job.run_id}/recover", headers=OPERATOR))
    summary = _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    response = probe.outcome
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "STALE_LEASE"
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_http_recovery_leaves_the_run_free_for_a_fresh_owner(client, db_engine):
    """``scenelab run --resume`` starts with a fresh recovery owner, possibly right after this."""
    from uuid import UUID

    from scenelab.orchestration.recovery import RecoveryManager

    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    assert client.post(f"/v1/runs/{run_id}/recover", headers=OPERATOR).status_code == 200
    summary = RecoveryManager(db_engine).recover_run(UUID(run_id))
    assert summary.run_id == UUID(run_id) and not summary.terminal


def test_operator_worker_diagnostics_do_not_overclaim(client, db_engine):
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('one', '{}'::jsonb, true, '{}'::jsonb)"
            )
        )
    capability = client.get("/v1/workers/one/capabilities", headers=OPERATOR)
    assert capability.status_code == 200 and capability.json()["enabled"]
    missing = client.get("/v1/workers/absent/capabilities", headers=OPERATOR)
    assert missing.status_code == 404
    isolation = client.get("/v1/workers/isolation?workers=one,one", headers=OPERATOR)
    assert isolation.status_code == 200
    assert isolation.json()["workers"] == ["one"]
    assert isolation.json()["incomplete"] and not isolation.json()["parallel_execution_eligible"]
