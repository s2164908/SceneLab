"""DB-backed callback deliveries and the authoritative result endpoint (plan T15/T16)."""

from __future__ import annotations

import dataclasses
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from scenelab.callbacks import (
    CallbackDispatcher,
    CallbackRegistry,
    CallbackTarget,
    DbDeliveryStore,
)
from scenelab.contracts.runs import (
    BudgetLimits,
    BudgetUsage,
    Caller,
    CallerRole,
    CapUsage,
    RunRequest,
    RunResult,
    RunStatus,
)
from scenelab.storage.models import CallbackDeliveryRow, RunRow
from tests.trace_support import trace_file

SECRET = "test-callback-secret-value"
N8N = {"Authorization": "Bearer n8n-test-token-123456"}


def _run(run_repository, key: str = "delivery-1"):  # type: ignore[no-untyped-def]
    return run_repository.create_run(
        RunRequest(
            prompt="delivery test",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=BudgetLimits(),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        key,
    )


def _failed_result(run_id) -> RunResult:  # type: ignore[no-untyped-def]
    def cap(value: float) -> CapUsage:
        return CapUsage(cap=value)

    return RunResult(
        run_id=run_id,
        status=RunStatus.FAILED,
        accepted=False,
        best_effort_candidate_id=None,
        budget_usage=BudgetUsage(
            candidates=cap(12),
            inference_usd=cap(10),
            unity_worker_s=cap(2700),
            wall_time_s=cap(3600),
            exploration_rounds=cap(3),
        ),
        terminal_reason="test terminal",
    )


class _Results:
    def __init__(self, result: RunResult) -> None:
        self.result = result
        self.calls = 0

    def finalize_result(self, run_id):  # type: ignore[no-untyped-def]
        self.calls += 1
        return self.result

    def dispatch_terminal_callback(self, run_id, callback_id, revision):  # type: ignore[no-untyped-def]
        raise AssertionError("the dispatcher must not recurse")


def test_db_delivery_store_is_unique_and_durable(db_engine, run_repository):
    run = _run(run_repository)
    store = DbDeliveryStore(db_engine)
    first = store.get_or_create(run.run_id, "n8n_terminal", 5)
    again = store.get_or_create(run.run_id, "n8n_terminal", 5)
    assert first.delivery_id == again.delivery_id
    store.save(dataclasses.replace(first, status="delivered", attempts=1, result_sha256="a" * 64))
    reread = store.get_or_create(run.run_id, "n8n_terminal", 5)
    assert reread.status == "delivered" and reread.attempts == 1
    with db_engine.connect() as connection:
        count = connection.scalar(select(func.count()).select_from(CallbackDeliveryRow))
        digest = connection.execute(select(CallbackDeliveryRow.result_sha256)).scalar_one()
    assert count == 1 and digest == "a" * 64


def test_terminal_dispatch_persists_through_the_database(db_engine, run_repository, tmp_path):
    run = _run(run_repository, "delivery-2")
    posted: list[tuple[str, dict[str, str], bytes]] = []

    def post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> int:
        posted.append((url, dict(headers), body))
        return 204

    dispatcher = CallbackDispatcher(
        CallbackRegistry(
            {
                "n8n_terminal": CallbackTarget(
                    callback_id="n8n_terminal",
                    url="https://n8n.example.com/webhook/terminal",
                    secret_env="SCENELAB_CALLBACK_SECRET_N8N",
                )
            }
        ),
        DbDeliveryStore(db_engine),
        _Results(_failed_result(run.run_id)),
        api_base_url="http://127.0.0.1:8000/",
        post=post,
        sleep=lambda _seconds: None,
        environ={"SCENELAB_CALLBACK_SECRET_N8N": SECRET},
    )
    receipt = dispatcher.dispatch(run.run_id, "n8n_terminal", 3)
    assert receipt.status == "delivered" and receipt.attempts == 1
    assert len(posted) == 1
    assert posted[0][0] == "https://n8n.example.com/webhook/terminal"
    payload = json.loads(posted[0][2])
    assert payload["result_url"].endswith(f"/v1/runs/{run.run_id}/result")
    assert SECRET not in posted[0][2].decode()
    with db_engine.connect() as connection:
        status = connection.execute(
            select(CallbackDeliveryRow.status).where(CallbackDeliveryRow.run_id == run.run_id)
        ).scalar_one_or_none()
    assert status == "delivered"
    trace_path = trace_file("callbacks/delivery-trace.json", tmp_path)
    trace_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "deliveries": [
                    {
                        "callback_id": receipt.callback_id,
                        "status": receipt.status,
                        "attempts": receipt.attempts,
                        "url": posted[0][0],
                        "header_names": sorted(posted[0][1].keys()),
                        "result_url": json.loads(posted[0][2])["result_url"],
                        "secret_in_body": SECRET in posted[0][2].decode(),
                    }
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        newline="\n",
        encoding="utf-8",
    )


def test_result_endpoint_returns_the_authoritative_result(run_repository, db_engine):
    from scenelab.api.auth import TokenAuth
    from scenelab.main import create_app

    run = _run(run_repository, "delivery-3")
    auth = TokenAuth(
        {
            "n8n-test-token-123456": Caller(caller_id="n8n", role="n8n"),
        }
    )
    with TestClient(create_app(repository=run_repository, auth=auth)) as client:
        missing = client.get(f"/v1/runs/{run.run_id}/result", headers=N8N)
        assert missing.status_code == 409
        assert missing.json()["code"] == "RESULT_NOT_READY"
        with db_engine.begin() as connection:
            connection.execute(
                RunRow.__table__.update()
                .where(RunRow.id == run.run_id)
                .values(result_json=_failed_result(run.run_id).model_dump(mode="json"))
            )
        found = client.get(f"/v1/runs/{run.run_id}/result", headers=N8N)
        assert found.status_code == 200
        assert found.json()["status"] == "FAILED" and found.json()["accepted"] is False


_ = uuid
