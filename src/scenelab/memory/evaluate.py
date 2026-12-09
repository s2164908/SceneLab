"""The paired MEV memory comparison and its three non-causal pass conditions."""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints

from scenelab.contracts.common import ContractModel, StrictBool, StrictInt

TaskId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]


class ArmObservation(ContractModel):
    task_id: TaskId
    repaired: StrictBool
    safety_violations: Annotated[tuple[str, ...], Field(default_factory=tuple)]
    total_tokens: Annotated[StrictInt, Field(ge=0)]


class PairOutcome(ContractModel):
    task_id: TaskId
    on: ArmObservation
    off: ArmObservation
    discordant: Literal["on_only", "off_only", "neither", "both"]


class MemoryComparison(ContractModel):
    pairs: tuple[PairOutcome, ...]
    repairs_on: StrictInt
    repairs_off: StrictInt
    safety_regressions: tuple[TaskId, ...]
    tokens_on: StrictInt
    tokens_off: StrictInt
    pass_repairs: StrictBool
    pass_safety: StrictBool
    pass_tokens: StrictBool
    passed: StrictBool
    # Tasks whose frozen baseline did not fail when the comparison ran: reported, never dropped.
    void_tasks: tuple[TaskId, ...] = ()


DEFAULT_TASK_TOTAL: Final = 18


def evaluate_comparison(
    on: tuple[ArmObservation, ...],
    off: tuple[ArmObservation, ...],
    *,
    require_all_tasks: bool = False,
    void_task_ids: tuple[str, ...] = (),
) -> MemoryComparison:
    on_by = {item.task_id: item for item in on}
    off_by = {item.task_id: item for item in off}
    if len(on_by) != len(on) or len(off_by) != len(off):
        raise ValueError("task ids must be unique within each arm")
    if set(on_by) != set(off_by):
        raise ValueError("both arms must observe the same task ids")
    if len(set(void_task_ids)) != len(void_task_ids) or set(void_task_ids) & set(on_by):
        raise ValueError("a void task is listed twice or also observed")
    if require_all_tasks and len(on_by) + len(void_task_ids) != DEFAULT_TASK_TOTAL:
        raise ValueError(f"the final comparison needs {DEFAULT_TASK_TOTAL} tasks, observed or void")
    pairs: list[PairOutcome] = []
    for task_id in sorted(on_by):
        a, b = on_by[task_id], off_by[task_id]
        discordant: Literal["on_only", "off_only", "neither", "both"]
        if a.repaired and not b.repaired:
            discordant = "on_only"
        elif b.repaired and not a.repaired:
            discordant = "off_only"
        elif a.repaired and b.repaired:
            discordant = "both"
        else:
            discordant = "neither"
        pairs.append(PairOutcome(task_id=task_id, on=a, off=b, discordant=discordant))
    repairs_on = sum(1 for item in on if item.repaired)
    repairs_off = sum(1 for item in off if item.repaired)
    negative = sum(1 for item in on if item.safety_violations)
    positive = sum(1 for item in off if item.safety_violations)
    regressions = tuple(
        item.task_id
        for item in on
        if item.safety_violations and not off_by[item.task_id].safety_violations
    )
    tokens_on = sum(item.total_tokens for item in on)
    tokens_off = sum(item.total_tokens for item in off)
    pass_repairs = repairs_on > repairs_off
    pass_safety = negative <= positive and not regressions
    pass_tokens = tokens_on <= tokens_off
    return MemoryComparison(
        pairs=tuple(pairs),
        repairs_on=repairs_on,
        repairs_off=repairs_off,
        safety_regressions=regressions,
        tokens_on=tokens_on,
        tokens_off=tokens_off,
        pass_repairs=pass_repairs,
        pass_safety=pass_safety,
        pass_tokens=pass_tokens,
        passed=pass_repairs and pass_safety and pass_tokens,
        void_tasks=tuple(sorted(void_task_ids)),
    )
