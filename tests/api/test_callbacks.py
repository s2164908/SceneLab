"""T15: terminal callbacks — registry, signing, retries and 'a callback failure never downgrades a result'."""

from __future__ import annotations

from uuid import uuid4

import pytest

from scenelab.callbacks import (
    DELIVERY_HEADER,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    CallbackDispatcher,
    CallbackPayload,
    CallbackRegistry,
    CallbackTarget,
    InMemoryDeliveryStore,
    sign_message,
    signing_string,
    verify_signature,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.runs import BudgetUsage, CapUsage, RunResult, RunStatus
from tests.fakes.results import FakeResultPort

CLOCK = 1_790_000_000.0
SECRET = "test-callback-secret-value"
ENV = {"SCENELAB_CALLBACK_SECRET_N8N": SECRET}
TARGET = CallbackTarget(
    callback_id="n8n_terminal",
    url="http://127.0.0.1:5678/webhook/scenelab-terminal",
    secret_env="SCENELAB_CALLBACK_SECRET_N8N",
)


def usage() -> BudgetUsage:
    return BudgetUsage(
        candidates=CapUsage(cap=12),
        inference_usd=CapUsage(cap=10.0),
        unity_worker_s=CapUsage(cap=2700),
        wall_time_s=CapUsage(cap=3600),
        exploration_rounds=CapUsage(cap=3),
    )


def result(run_id, status=RunStatus.ACCEPTED, **kw) -> RunResult:
    accepted = status == RunStatus.ACCEPTED
    extra = (
        {"selected_candidate_id": uuid4(), "accepted_manifest_sha256": "c" * 64} if accepted else {}
    )
    return RunResult(
        run_id=run_id, status=status, accepted=accepted, budget_usage=usage(), **extra, **kw
    )


class Receiver:
    """Stands in for n8n: verifies the signature and presents each delivery exactly once."""

    def __init__(self, secret=SECRET, fail_first=0, status=204):
        self.secret, self.fail_first, self.status = secret, fail_first, status
        self.requests: list[tuple[str, dict, bytes]] = []
        self.presented: set[str] = set()
        self.rejected = 0

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, dict(headers), body))
        if len(self.requests) <= self.fail_first:
            raise ConnectionError("connection refused")
        payload = CallbackPayload.model_validate_json(body)
        message = signing_string(payload, int(headers[TIMESTAMP_HEADER]))
        if not verify_signature(
            self.secret.encode(),
            message,
            int(headers[TIMESTAMP_HEADER]),
            headers[SIGNATURE_HEADER],
            now=CLOCK,
        ):
            self.rejected += 1
            return 401
        self.presented.add(headers[DELIVERY_HEADER])
        return self.status


def dispatcher(results, receiver, *, env=ENV, store=None, sleeps=None, registry=None):
    return CallbackDispatcher(
        registry or CallbackRegistry({"n8n_terminal": TARGET}),
        store or InMemoryDeliveryStore(),
        results,
        api_base_url="http://127.0.0.1:8000/",
        post=receiver,
        sleep=(sleeps.append if sleeps is not None else (lambda s: None)),
        clock=lambda: CLOCK,
        environ=env,
    )


def test_destination_must_be_registered_and_urls_are_vetted():
    registry = CallbackRegistry.load()
    assert registry.ids() == ["n8n_terminal"]
    with pytest.raises(SceneLabError) as exc:
        registry.require("https://evil.example/hook")
    assert exc.value.code == ErrorCode.POLICY_DENIED and exc.value.field == "callback_id"
    results = FakeResultPort()
    with pytest.raises(SceneLabError):
        dispatcher(results, Receiver()).dispatch(uuid4(), "not_registered", 3)
    for bad in (
        "ftp://x.example/h",
        "http://remote.example/h",
        "https://user:pw@x.example/h",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            CallbackRegistry(
                {"x": CallbackTarget(callback_id="x", url=bad, secret_env="SOME_SECRET")}
            )
    CallbackRegistry(
        {
            "ok": CallbackTarget(
                callback_id="ok", url="https://n8n.example.com/webhook/x", secret_env="SOME_SECRET"
            )
        }
    )


def test_signature_covers_every_signed_field_and_rejects_replays():
    run_id, did = uuid4(), uuid4()
    payload = CallbackPayload(
        delivery_id=did,
        run_id=run_id,
        status=RunStatus.ACCEPTED,
        terminal_revision=9,
        result_url="http://x/y",
        manifest_sha256="d" * 64,
        budget_usage=usage(),
    )
    ts = 1_790_000_000
    sig = sign_message(SECRET.encode(), signing_string(payload, ts))
    assert verify_signature(SECRET.encode(), signing_string(payload, ts), ts, sig, now=ts + 10)
    for changed in (
        payload.model_copy(update={"status": RunStatus.FAILED}),
        payload.model_copy(update={"terminal_revision": 10}),
        payload.model_copy(update={"run_id": uuid4()}),
        payload.model_copy(update={"delivery_id": uuid4()}),
        payload.model_copy(update={"manifest_sha256": "e" * 64}),
        payload.model_copy(update={"manifest_sha256": None}),
    ):
        assert not verify_signature(SECRET.encode(), signing_string(changed, ts), ts, sig, now=ts)
    assert not verify_signature(
        b"other-secret", signing_string(payload, ts), ts, sig, now=ts
    )  # wrong secret
    assert not verify_signature(
        SECRET.encode(), signing_string(payload, ts), ts, sig, now=ts + 301
    )  # stale
    assert not verify_signature(
        SECRET.encode(), signing_string(payload, ts + 1), ts + 1, sig, now=ts + 1
    )  # re-timestamped


def test_duplicated_delivery_has_one_terminal_presentation():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    receiver = Receiver()
    d = dispatcher(results, receiver)
    first = d.dispatch(run_id, "n8n_terminal", 7)
    again = [d.dispatch(run_id, "n8n_terminal", 7) for _ in range(3)]
    assert first.status == "delivered" and all(r.delivery_id == first.delivery_id for r in again)
    assert len(receiver.requests) == 1 and receiver.presented == {str(first.delivery_id)}
    # a different terminal revision is a different delivery
    assert d.dispatch(run_id, "n8n_terminal", 8).delivery_id != first.delivery_id


def test_invalid_signature_is_rejected_by_the_receiver():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    receiver = Receiver(secret="a-different-secret")
    receipt = dispatcher(results, receiver).dispatch(run_id, "n8n_terminal", 2)
    assert receipt.status == "failed" and receiver.rejected == 4 and receiver.presented == set()


def test_failed_delivery_retries_at_5_30_120_seconds_then_reports_failure():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    sleeps: list[float] = []
    receiver = Receiver(fail_first=10)
    store = InMemoryDeliveryStore()
    receipt = dispatcher(results, receiver, store=store, sleeps=sleeps).dispatch(
        run_id, "n8n_terminal", 4
    )
    assert sleeps == [5, 30, 120] and receipt.status == "failed" and receipt.attempts == 4
    assert store.get_or_create(run_id, "n8n_terminal", 4).last_error.startswith("ConnectionError")


def test_delivery_succeeds_on_a_retry():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    sleeps: list[float] = []
    receipt = dispatcher(results, Receiver(fail_first=2), sleeps=sleeps).dispatch(
        run_id, "n8n_terminal", 4
    )
    assert receipt.status == "delivered" and receipt.attempts == 3 and sleeps == [5, 30]


def test_accepted_result_survives_callback_failure_and_delivery_is_retryable_later():
    run_id = uuid4()
    results = FakeResultPort()
    accepted = result(run_id)
    results.add_result(accepted)
    receiver = Receiver(fail_first=4)
    d = dispatcher(results, receiver)
    assert d.dispatch(run_id, "n8n_terminal", 6).status == "failed"
    still = results.finalize_result(run_id)  # the run outcome is untouched by the failed delivery
    assert still.accepted is True and still.status == RunStatus.ACCEPTED and still == accepted
    retried = d.retry_failed(run_id, "n8n_terminal", 6)
    assert retried.status == "delivered" and retried.attempts == 5


def test_a_missing_secret_fails_without_sending():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    receiver = Receiver()
    receipt = dispatcher(results, receiver, env={}).dispatch(run_id, "n8n_terminal", 1)
    assert receipt.status == "failed" and receiver.requests == []


def test_redirects_and_server_errors_are_failures_not_deliveries():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id))
    for status in (301, 302, 500, 404):
        receipt = dispatcher(
            results, Receiver(status=status), store=InMemoryDeliveryStore()
        ).dispatch(run_id, "n8n_terminal", 1)
        assert receipt.status == "failed", status


def test_cancelled_run_delivers_its_terminal_status_and_payload_has_no_extra_authority():
    run_id = uuid4()
    results = FakeResultPort()
    results.add_result(result(run_id, RunStatus.CANCELLED, terminal_reason="cancelled by operator"))
    receiver = Receiver()
    receipt = dispatcher(results, receiver).dispatch(run_id, "n8n_terminal", 5)
    assert receipt.status == "delivered"
    payload = CallbackPayload.model_validate_json(receiver.requests[0][2])
    assert payload.status == RunStatus.CANCELLED and payload.manifest_sha256 is None
    assert payload.result_url == f"http://127.0.0.1:8000/v1/runs/{run_id}/result"
    assert set(payload.model_dump()) == {
        "delivery_id",
        "run_id",
        "status",
        "terminal_revision",
        "result_url",
        "manifest_sha256",
        "budget_usage",
        "terminal_reason",
    }
    assert SECRET not in receiver.requests[0][2].decode()  # the secret never travels in the body
    assert SECRET not in "".join(receiver.requests[0][1].values())  # nor in the headers
