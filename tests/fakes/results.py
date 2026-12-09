"""``FakeResultPort``: records terminal callback deliveries; can fail N times before succeeding."""

from __future__ import annotations

from uuid import UUID, uuid4

from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.ports import DeliveryReceipt
from scenelab.contracts.runs import RunResult


class FakeResultPort:
    def __init__(self, *, fail_times: int = 0) -> None:
        self.results: dict[UUID, RunResult] = {}
        self.deliveries: list[DeliveryReceipt] = []
        self.fail_times = fail_times
        self.attempts = 0

    def add_result(self, result: RunResult) -> None:
        self.results[result.run_id] = result

    def finalize_result(self, run_id: UUID) -> RunResult:
        try:
            return self.results[run_id]
        except KeyError:
            raise SceneLabError(
                "run has no result", code="RESULT_NOT_READY", run_id=run_id
            ) from None

    def dispatch_terminal_callback(
        self, run_id: UUID, callback_id: str, revision: int
    ) -> DeliveryReceipt:
        self.attempts += 1
        if self.attempts <= self.fail_times:
            receipt = DeliveryReceipt(
                delivery_id=uuid4(),
                run_id=run_id,
                callback_id=callback_id,
                terminal_revision=revision,
                status="failed",
                attempts=self.attempts,
            )
        else:
            receipt = DeliveryReceipt(
                delivery_id=uuid4(),
                run_id=run_id,
                callback_id=callback_id,
                terminal_revision=revision,
                status="delivered",
                attempts=self.attempts,
            )
        self.deliveries.append(receipt)
        return receipt
