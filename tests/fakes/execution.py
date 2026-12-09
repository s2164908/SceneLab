"""``FakeUnityRunner``: returns scripted ``ExecutionResult`` objects and records every lease.

A spec-aware *simulated* executor (analytic telemetry + synthetic frames) is added by the
evidence work (``scenelab.workers.simulated``); this base fake only replays results it is given.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable

from scenelab.contracts.ports import ExecutionResult
from scenelab.contracts.runs import JobLease

Scripted = ExecutionResult | Exception | Callable[[JobLease], ExecutionResult]


class FakeUnityRunner:
    def __init__(self) -> None:
        self.leases: list[JobLease] = []
        self._queue: deque[Scripted] = deque()
        self._default: Scripted | None = None

    def script(self, *results: Scripted) -> FakeUnityRunner:
        self._queue.extend(results)
        return self

    def default(self, result: Scripted) -> FakeUnityRunner:
        self._default = result
        return self

    def run(self, lease: JobLease) -> ExecutionResult:
        self.leases.append(lease)
        item = self._queue.popleft() if self._queue else self._default
        if item is None:
            raise AssertionError("FakeUnityRunner has no scripted result")
        if isinstance(item, Exception):
            raise item
        return item(lease) if callable(item) else item
