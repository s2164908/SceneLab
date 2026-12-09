"""Equal caps per cell (key decision KD7; 03 §9.4; 06 §3) and the run's budget accounting.

Every cell runs under the same execution, worker-second, wall and dollar caps, with model-call caps
per cell; the first cap to bind ends the run, and its name is recorded.  Each job reserves
``timeout + 15`` worker-seconds before launch.  The job timeout and the in-loop wall come from
burn-in (06 §3; final values by 10 Dec, DEC-32), so they are inputs here, with the plan's planning
values as defaults.  Dollars are priced from ``usage`` at locked rates, so time of day cannot change
cost.  Deterministic; no model.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Literal

from scenelab.runs_v2.visibility import CellId

CapName = Literal["executions", "worker_seconds", "wall", "usd", "model_calls", "turns"]

PLANNING_TIMEOUT_S: Final = 230.0  # 06 §3: 2,695 worker-seconds at a 230 s timeout
MIN_IN_LOOP_WALL_S: Final = 100 * 60.0
JOB_OVERHEAD_S: Final = 15.0
IN_LOOP_EXECUTIONS: Final = 8
REPLAY_EXECUTIONS: Final = 3
DEBUG_DESCENDANTS_PER_ROOT: Final = 2  # Stage 2 policy, retained (03 §9.1)
USD_CAP: Final = Decimal("10")

MODEL_CALL_CAPS: Final[dict[str, int | None]] = {
    "MA": 45,
    "MA-static": 45,
    "MA-verdict": 45,
    "B3": 18,
    "A": 8,
    "S*": None,  # turn cap instead
    "S*-struct": None,
    # Study 2 caps construction per root and child and in tokens instead (03 §4.5, study2.py);
    # the shared functional critic and ranker are bounded by the executions.
    **dict.fromkeys(("Q2-SC", "Q2-Fn", "Q2-Hi", "Q2-Hi-obj", "Q2-Hy", "Q2-Hy-inv"), None),
}
TURN_CAPS: Final[dict[str, int | None]] = {"S*": 60, "S*-struct": 60}
EXECUTION_CAPS: Final[dict[str, int]] = {"A": 3}  # Bx3 chains: 3/3/2 = 8 in all
B3_CHAIN_EXECUTIONS: Final[tuple[int, int, int]] = (3, 3, 2)


@dataclass(frozen=True)
class CellCaps:
    cell: CellId
    in_loop_executions: int
    replay_executions: int
    job_timeout_s: float
    in_loop_wall_s: float
    usd: Decimal
    model_calls: int | None
    turns: int | None
    debug_descendants_per_root: int = DEBUG_DESCENDANTS_PER_ROOT

    @property
    def job_reservation_s(self) -> float:
        return self.job_timeout_s + JOB_OVERHEAD_S

    @property
    def in_loop_worker_seconds(self) -> float:
        return IN_LOOP_EXECUTIONS * self.job_reservation_s

    @property
    def replay_worker_seconds(self) -> float:
        return self.replay_executions * self.job_reservation_s

    @property
    def worker_seconds(self) -> float:
        """The run's whole worker-second cap: 8 in-loop + 3 replay reservations (2,695 s at a 230 s
        timeout)."""
        return self.in_loop_worker_seconds + self.replay_worker_seconds


def caps_for(
    cell: CellId,
    *,
    job_timeout_s: float = PLANNING_TIMEOUT_S,
    slowest_p99_s: float | None = None,
) -> CellCaps:
    """KD7 caps for one cell.  ``slowest_p99_s`` is the slowest cell's burn-in p99 run wall; the
    in-loop wall is ``max(100 min, p99 x 1.15)``."""
    wall = (
        MIN_IN_LOOP_WALL_S
        if slowest_p99_s is None
        else max(MIN_IN_LOOP_WALL_S, slowest_p99_s * 1.15)
    )
    return CellCaps(
        cell=cell,
        in_loop_executions=EXECUTION_CAPS.get(cell, IN_LOOP_EXECUTIONS),
        replay_executions=REPLAY_EXECUTIONS,
        job_timeout_s=job_timeout_s,
        in_loop_wall_s=wall,
        usd=USD_CAP,
        model_calls=MODEL_CALL_CAPS[cell],
        turns=TURN_CAPS.get(cell),
    )


@dataclass
class Budget:
    """In-loop spending for one run; replays are reserved outside it."""

    caps: CellCaps
    clock: Callable[[], float] = time.monotonic
    executions: int = 0
    worker_seconds: float = 0.0
    model_calls: int = 0
    turns: int = 0
    usd: Decimal = Decimal("0")
    started: float = field(default=0.0)
    binding: CapName | None = None

    def __post_init__(self) -> None:
        self.started = self.clock()

    def _bind(self, cap: CapName) -> CapName:
        if self.binding is None:
            self.binding = cap
        return cap

    def wall_s(self) -> float:
        return self.clock() - self.started

    def execution_blocked(self) -> CapName | None:
        """The cap that forbids one more in-loop execution, or None."""
        c = self.caps
        if self.executions >= c.in_loop_executions:
            return self._bind("executions")
        if self.worker_seconds + c.job_reservation_s > c.in_loop_worker_seconds + 1e-9:
            return self._bind("worker_seconds")
        return self._common()

    def call_blocked(self, calls: int = 1) -> CapName | None:
        c = self.caps
        if c.model_calls is not None and self.model_calls + calls > c.model_calls:
            return self._bind("model_calls")
        if c.turns is not None and self.turns + calls > c.turns:
            return self._bind("turns")
        return self._common()

    def _common(self) -> CapName | None:
        if self.wall_s() >= self.caps.in_loop_wall_s:
            return self._bind("wall")
        if self.usd >= self.caps.usd:
            return self._bind("usd")
        return None

    def record_execution(self, worker_seconds: float) -> None:
        """Book one in-loop job at the worker-seconds it used; the next job is admitted only if a
        whole reservation (timeout + 15 s) still fits under the cap."""
        self.executions += 1
        self.worker_seconds += worker_seconds

    def record_calls(self, calls: int, usd: Decimal, *, turns: int = 0) -> None:
        self.model_calls += calls
        self.turns += turns
        self.usd += usd
