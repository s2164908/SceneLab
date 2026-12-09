"""The authenticated run API owns validation and never allocates Unity work."""

import pytest
from fastapi.testclient import TestClient

from scenelab.contracts.runs import Caller

N8N = {"Authorization": "Bearer n8n-test-token-123456"}
OPERATOR = {"Authorization": "Bearer operator-test-token-123456"}
WORKER = {"Authorization": "Bearer worker-test-token-123456"}
CREATE = {**N8N, "Idempotency-Key": "create-run"}
REQUEST = {"prompt": "inspect a twenty metre pipe", "condition": "F", "seed": 11}


@pytest.fixture()
def client(run_repository):
    from scenelab.api.auth import TokenAuth
    from scenelab.main import create_app

    auth = TokenAuth(
        {
            "n8n-test-token-123456": Caller(caller_id="n8n-test", role="n8n"),
            "operator-test-token-123456": Caller(caller_id="operator-test", role="operator"),
            "worker-test-token-123456": Caller(caller_id="worker-test", role="worker"),
        }
    )
    with TestClient(create_app(repository=run_repository, auth=auth)) as app:
        yield app


def test_api_create_idempotency_and_conflict(client):
    first = client.post("/v1/runs", headers=CREATE, json=REQUEST)
    assert first.status_code == 202, first.text
    repeated = client.post("/v1/runs", headers=CREATE, json=REQUEST)
    assert repeated.json()["run_id"] == first.json()["run_id"]
    conflict = client.post("/v1/runs", headers=CREATE, json={**REQUEST, "seed": 22})
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    assert client.get(f"/v1/runs/{first.json()['run_id']}", headers=N8N).json()["revision"] == 1


@pytest.mark.parametrize("headers,code", [({}, 401), (WORKER, 403), (N8N, 422)])
def test_creation_requires_auth_role_and_idempotency(client, headers, code):
    assert client.post("/v1/runs", headers=headers, json=REQUEST).status_code == code


@pytest.mark.parametrize(
    "change",
    [
        {"seed": -1},
        {"budget": {"candidate_cap": 13}},
        {"callback_id": "unknown_callback"},
        {"is_test_fixture": True},
        {"command": "shell"},
    ],
)
def test_invalid_requests_create_no_run(client, run_repository, change):
    from sqlalchemy import func, select

    from scenelab.storage.models import RunRow

    response = client.post("/v1/runs", headers=CREATE, json={**REQUEST, **change})
    assert response.status_code in (403, 422)
    with run_repository.engine.connect() as tx:
        assert tx.scalar(select(func.count()).select_from(RunRow)) == 0


def test_strict_json_and_invalid_path_have_typed_errors(client):
    response = client.post(
        "/v1/runs",
        headers={**CREATE, "Content-Type": "application/json"},
        content='{"prompt":"a","prompt":"b","condition":"F","seed":11}',
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert client.get("/v1/runs/not-a-uuid", headers=N8N).status_code == 422


def test_cancellation_request_is_idempotent_and_nonterminal(client):
    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    headers = {**N8N, "Idempotency-Key": "cancel-1"}
    first = client.post(
        f"/v1/runs/{run_id}/cancel", headers=headers, json={"reason": "operator requested"}
    )
    assert first.status_code == 202
    assert first.json()["cancel_requested"] is True
    # T06 reconciles and terminates active processes; requesting does not claim it did so.
    assert first.json()["status"] == "CREATED"
    assert first.json()["revision"] == 2
    assert (
        client.post(
            f"/v1/runs/{run_id}/cancel", headers=headers, json={"reason": "operator requested"}
        ).json()["revision"]
        == 2
    )
    conflict = client.post(
        f"/v1/runs/{run_id}/cancel", headers=headers, json={"reason": "different"}
    )
    assert conflict.status_code == 409
    events = client.get(f"/v1/runs/{run_id}/events", headers=N8N).json()
    assert [e["type"] for e in events] == ["RUN_CREATED", "RUN_CANCEL_REQUESTED"]
    assert client.get(f"/v1/runs/{run_id}/candidates", headers=N8N).json() == []


def test_event_pagination_rejects_negative_cursor(client):
    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    assert client.get(f"/v1/runs/{run_id}/events?after_revision=-1", headers=N8N).status_code == 422
    assert len(client.get(f"/v1/runs/{run_id}/events?after_revision=0", headers=N8N).json()) == 1
    assert client.get(f"/v1/runs/{run_id}/events?after_revision=1", headers=N8N).json() == []


def test_other_caller_cannot_read_run(client, run_repository):
    from scenelab.contracts.runs import RunRequest

    run = run_repository.create_run(
        RunRequest(**REQUEST), Caller(caller_id="another-n8n", role="n8n"), "other"
    )
    assert client.get(f"/v1/runs/{run.run_id}", headers=N8N).status_code == 403
    assert client.get(f"/v1/runs/{run.run_id}", headers=OPERATOR).status_code == 200


def test_restart_application_reads_persisted_state(client, run_repository):
    from scenelab.api.auth import TokenAuth
    from scenelab.main import create_app

    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]
    with TestClient(
        create_app(
            repository=run_repository,
            auth=TokenAuth({"n8n-test-token-123456": Caller(caller_id="n8n-test", role="n8n")}),
        )
    ) as restarted:
        assert restarted.get(f"/v1/runs/{run_id}", headers=N8N).json()["revision"] == 1


def test_unexpected_storage_error_returns_sanitized_error_envelope(
    client, run_repository, monkeypatch
):
    run_id = client.post("/v1/runs", headers=CREATE, json=REQUEST).json()["run_id"]

    def unavailable(_run_id):
        raise RuntimeError("authorization=secret-123 database unavailable")

    monkeypatch.setattr(run_repository, "get_run", unavailable)
    with TestClient(client.app, raise_server_exceptions=False) as failing:
        response = failing.get(f"/v1/runs/{run_id}", headers=N8N)
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert response.json()["trace_id"]
    assert "secret-123" not in response.text


@pytest.mark.parametrize("prompt", ["bad\x00text", "bad\ud800text"])
def test_unstorable_json_text_is_rejected_before_database_write(client, run_repository, prompt):
    import json

    from sqlalchemy import func, select

    from scenelab.storage.models import RunRow

    response = client.post(
        "/v1/runs",
        headers={**CREATE, "Content-Type": "application/json"},
        content=json.dumps({**REQUEST, "prompt": prompt}, ensure_ascii=True),
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["detail"]["field"] == "prompt"
    with run_repository.engine.connect() as tx:
        assert tx.scalar(select(func.count()).select_from(RunRow)) == 0
