"""The stage 3 campaign harness core (``runs_v2.campaign``) with fake runners: no Unity, no model."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from scenelab.contracts.v2.campaign import (
    INFRA_REASONS,
    MAX_INFRA_RERUNS,
    CampaignConfig,
    CampaignOrder,
    CampaignTask,
    OrderBlock,
    Slot,
    TaskSet,
    infra_policy,
    infra_policy_sha256,
)
from scenelab.runs_v2 import campaign as h
from scenelab.runs_v2.campaign_runners import CampaignRunners


def _task(task_id: str, track: str, family: str, robot: str, **kw: Any) -> CampaignTask:
    extra: dict[str, Any] = {"prompt": f"prompts/{task_id}.txt"}
    if track == "R":
        extra["seeded_root"] = f"fixtures/{task_id}.json"
    extra |= kw
    return CampaignTask(
        task_id=task_id,
        track=track,
        family=family,
        robot=robot,
        goal="g.json",
        catalogue="c.json",
        **extra,
    )  # type: ignore[arg-type]


def _tasks(dev: bool = False) -> TaskSet:
    tasks = []
    for family in ("apartment_v1", "street_yard_v1"):
        for robot in ("jackal", "humanoid"):
            for i in range(3):
                tasks.append(_task(f"g-{family[:3]}-{robot[:3]}-{i}", "G", family, robot, dev=dev))
        tasks.append(_task(f"r-{family[:3]}-0", "R", family, "jackal", dev=dev))
        tasks.append(_task(f"r-{family[:3]}-1", "R", family, "humanoid", dev=dev))
    tasks.append(_task("p-0", "P", "apartment_v1", "jackal", dev=dev))
    return TaskSet(tasks=tasks)


def _config(**kw: Any) -> CampaignConfig:
    data: dict[str, Any] = {
        "campaign_id": "s1-test",
        "mode": "campaign",
        "task_set": "tasks.json",
        "order": "order.json",
        "design_size": "S-full",
        "caps": {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0},
        "build_tag": "study1-prereg1",
    }
    data.update(kw)
    return CampaignConfig.model_validate(data)


# --- the frozen policy, order and schedule -----------------------------------------------------------------------
def test_the_infrastructure_policy_is_closed_and_hashed() -> None:
    policy = infra_policy()
    assert (
        policy["reasons"] == list(INFRA_REASONS)
        and policy["max_infra_reruns"] == MAX_INFRA_RERUNS == 2
    )
    assert infra_policy_sha256() == infra_policy_sha256() and len(infra_policy_sha256()) == 64
    assert "never re-run" in str(policy["rule"])


def test_the_order_is_06s_permuted_super_blocks_and_reproducible() -> None:
    tasks = _tasks().tasks
    first, again = h.build_order(tasks, seed=20261004), h.build_order(tasks, seed=20261004)
    assert first == again and first.sha256() == again.sha256()
    assert h.build_order(tasks, seed=7) != first
    g = [b for b in first.blocks if b.track == "G"]
    assert len(g) == 12  # 3 super-blocks x 4 strata
    for k in range(3):
        strata = {
            (b.task_id.split("-")[1], b.task_id.split("-")[2]) for b in g if b.super_block == k
        }
        assert len(strata) == 4  # one prompt from each family x robot stratum
    r = [b for b in first.blocks if b.track == "R"]
    assert (
        len(r) == 4 and len({b.task_id.split("-")[1] for b in r[:2]}) == 2
    )  # alternating families
    positions = [i for i, b in enumerate(first.blocks) if b.track == "R"]
    assert positions[0] > 0 and positions[-1] < len(first.blocks) - 1  # spread along the order
    assert first.blocks[-1].track == "P"
    assert sorted(g[0].cells) == sorted(h.TRACK_G_CELLS) and sorted(r[0].cells) == sorted(
        h.TRACK_R_CELLS
    )
    assert len({tuple(b.cells) for b in g}) > 1  # cell orders are drawn per block


def _paired_tasks(pairs: int = 5) -> list[CampaignTask]:
    """Ten Track G prompts per stratum in five balance pairs (``...-<pair>s`` with a shadow requirement, ``...-<pair>n``
    without), as RA's draft has them, plus a Track R task."""
    tasks = [
        _task(f"g-{family[:3]}-{robot[:3]}-{k}{kind}", "G", family, robot, balance_pair=k)
        for family in ("apartment_v1", "street_yard_v1")
        for robot in ("jackal", "humanoid")
        for k in range(1, pairs + 1)
        for kind in "sn"
    ]
    return [*tasks, _task("r-apa-0", "R", "apartment_v1", "jackal")]


def test_a_paired_order_keeps_every_even_prefix_half_shadow_per_stratum() -> None:
    tasks = _paired_tasks()
    order = h.build_order(tasks, seed=20261004)
    assert order == h.build_order(tasks, seed=20261004)  # one seeded draw, reproducible
    g = [b for b in order.blocks if b.track == "G"]
    strata = {(b.task_id.split("-")[1], b.task_id.split("-")[2]) for b in g}
    for family, robot in strata:
        seq = [
            b.task_id
            for b in sorted(g, key=lambda b: b.super_block or 0)
            if b.task_id.split("-")[1:3] == [family, robot]
        ]
        # pair k fills super-blocks 2k and 2k + 1, in either order
        assert all(seq[2 * k][:-1] == seq[2 * k + 1][:-1] for k in range(5))
        for n in (10, 8, 6, 4, 2):  # S-plus, S-full/mid/lean, S-min, and the shorter even prefixes
            assert sum(t.endswith("s") for t in seq[:n]) == n // 2
    unpaired = [t.model_copy(update={"balance_pair": None}) for t in tasks]
    assert (
        h.build_order(unpaired, seed=20261004) != order
    )  # the pairing changes the draw only when pairs exist
    assert h.build_order(_tasks().tasks, seed=20261004) == h.build_order(
        _tasks().tasks, seed=20261004
    )


def test_a_paired_order_refuses_odd_cuts_and_uneven_pairs() -> None:
    tasks = _paired_tasks()
    with pytest.raises(ValueError, match="even number of Track G super-blocks"):
        h.build_order(tasks, seed=1, track_g_super_blocks=7)
    assert {b.super_block for b in h.build_order(tasks, seed=1, track_g_super_blocks=8).blocks} >= {
        7
    }
    mixed = [tasks[0].model_copy(update={"balance_pair": None}), *tasks[1:]]
    with pytest.raises(ValueError, match="every Track G prompt of a stratum"):
        h.build_order(mixed, seed=1)
    triple = [
        *tasks[:2],
        tasks[2].model_copy(update={"balance_pair": 1}),
        *tasks[3:],
    ]  # pair 1 x 3, pair 2 x 1
    with pytest.raises(ValueError, match="exactly two prompts"):
        h.build_order(triple, seed=1)


def test_a_truncated_paired_campaign_is_analysed_on_an_even_prefix(tmp_path: Path) -> None:
    tasks = TaskSet(tasks=_paired_tasks())
    config = _config()
    slots = h.build_schedule(config, h.build_order(tasks.tasks, seed=1), tasks)
    ledger = h.CampaignLedger.open(tmp_path / "ledger.jsonl", h.ledger_header(config, {}, slots))
    done = [
        s
        for s in slots
        if s.study == "S1" and s.track == "G" and s.kind == "run" and (s.super_block or 0) < 7
    ]
    for slot in done:
        ledger.append({"type": "attempt", "slot": slot.key, "study": "S1", "status": "completed"})
    assert h.analysable_super_blocks(slots, ledger, paired=True) == (7, 6)
    assert h.analysable_super_blocks(slots, ledger) == (
        7,
        7,
    )  # an unpaired order keeps every complete one
    report = h.status(slots, ledger, paired=True)
    assert (report["complete_super_blocks"], report["analysable_super_blocks"]) == (7, 6)


def test_the_schedule_keeps_the_sizes_prefix_and_cells_and_adds_precompute_and_derived_slots() -> (
    None
):
    tasks = _tasks()
    order = h.build_order(tasks.tasks, seed=20261004)
    full = h.build_schedule(_config(), order, tasks)
    kinds = Counter((s.kind, s.track) for s in full)
    assert kinds[("run", "G")] == 12 * 4 and kinds[("run", "R")] == 4 * 7
    assert kinds[("precompute", "R")] == 4 and kinds[("prevalence", "P")] == 1
    arms = Counter(s.arm for s in full if s.kind == "derived")
    assert arms == {"MA-1shot": 12, "C1-exec-matched": 12, "B-k1": 4}
    # every derived slot comes after its block's runs, and a Track R block starts with its precompute
    keys = [s.key for s in full]
    for slot in full:
        if slot.parent:
            assert keys.index(slot.parent) < keys.index(slot.key)
    r_block = next(s.block_id for s in full if s.track == "R")
    assert next(s.kind for s in full if s.block_id == r_block) == "precompute"
    lean = h.build_schedule(_config(design_size="S-lean"), order, tasks)
    assert not any(s.cell == "S*" for s in lean if s.track == "G") and any(
        s.cell == "S*" for s in lean if s.track == "R"
    )
    smaller = h.build_order(tasks.tasks, seed=20261004, track_g_super_blocks=2)
    assert {
        s.super_block for s in h.build_schedule(_config(), smaller, tasks) if s.track == "G"
    } == {0, 1}
    assert h.projected_jobs(full) > 0


def test_burn_in_runs_dev_tasks_only_and_the_campaign_never_does() -> None:
    dev = _tasks(dev=True)
    order = h.build_order(dev.tasks, seed=1)
    burn_in = _config(mode="burn-in", design_size="burn-in", build_tag=None)
    assert h.build_schedule(burn_in, order, dev)
    with pytest.raises(ValueError, match="burn-in's, never the campaign's"):
        h.build_schedule(_config(), order, dev)
    real = _tasks()
    with pytest.raises(ValueError, match="development tasks only"):
        h.build_schedule(burn_in, h.build_order(real.tasks, seed=1), real)
    heldout = TaskSet(
        tasks=[
            *dev.tasks[:-1],
            _task("p-0", "P", "apartment_v1", "jackal", dev=True, heldout_class=True),
        ]
    )
    with pytest.raises(ValueError, match="held-out class"):
        h.build_schedule(burn_in, order, heldout)


def _uneven_dev_tasks() -> list[CampaignTask]:
    """RA's dev split (2/1/1/2 across the strata) and two dev Track R variants."""
    split = [
        ("apartment_v1", "jackal", 2),
        ("apartment_v1", "humanoid", 1),
        ("street_yard_v1", "jackal", 1),
        ("street_yard_v1", "humanoid", 2),
    ]
    tasks = [
        _task(f"dev-{family[:3]}-{robot[:3]}-{i}", "G", family, robot, dev=True)
        for family, robot, n in split
        for i in range(n)
    ]
    return [
        *tasks,
        _task("dev-d6", "R", "apartment_v1", "jackal", dev=True),
        _task("dev-d10b", "R", "apartment_v1", "jackal", dev=True),
    ]


def test_a_burn_in_order_keeps_every_dev_prompt_of_an_uneven_split() -> None:
    tasks = _uneven_dev_tasks()
    order = h.build_order(tasks, seed=20261004, burn_in=True)
    assert order == h.build_order(tasks, seed=20261004, burn_in=True)  # one seeded draw
    g = [b for b in order.blocks if b.track == "G"]
    assert sorted(b.task_id for b in g) == sorted(t.task_id for t in tasks if t.track == "G")
    by_super = Counter(b.super_block for b in g)
    assert by_super == {
        0: 4,
        1: 2,
    }  # every stratum in super-block 0; the two deeper strata again in 1
    for k in by_super:
        strata = [tuple(b.task_id.split("-")[1:3]) for b in g if b.super_block == k]
        assert len(strata) == len(set(strata))  # at most one prompt per stratum in a super-block
    assert [b.super_block for b in g] == sorted(b.super_block or 0 for b in g)
    assert all(sorted(b.cells) == sorted(h.TRACK_G_CELLS) for b in g)
    r = [b for b in order.blocks if b.track == "R"]
    assert len(r) == 2 and all(sorted(b.cells) == sorted(h.BURN_IN_R_CELLS) for b in r)
    # the campaign's rule keeps as many super-blocks as the smallest stratum: one of four prompts here
    assert len([b for b in h.build_order(tasks, seed=20261004).blocks if b.track == "G"]) == 4
    burn_in = _config(mode="burn-in", design_size="burn-in", build_tag=None)
    slots = h.build_schedule(burn_in, order, TaskSet(tasks=tasks))
    kinds = Counter(s.kind for s in slots)
    assert kinds == {"run": 6 * 4 + 2 * 3, "derived": 6 * 2 + 2, "precompute": 2}


def test_a_burn_in_order_refuses_a_cut_and_a_campaign_task() -> None:
    tasks = _uneven_dev_tasks()
    with pytest.raises(ValueError, match="no super-block cut"):
        h.build_order(tasks, seed=1, burn_in=True, track_g_super_blocks=1)
    real = [tasks[0].model_copy(update={"dev": False}), *tasks[1:]]
    with pytest.raises(ValueError, match="development tasks only"):
        h.build_order(real, seed=1, burn_in=True)


def test_a_campaign_track_r_task_needs_its_frozen_prompt() -> None:
    def without_prompt(dev: bool) -> TaskSet:
        tasks = _tasks(dev=dev).tasks
        return TaskSet(
            tasks=[t.model_copy(update={"prompt": None}) if t.track == "R" else t for t in tasks]
        )

    campaign = without_prompt(dev=False)
    with pytest.raises(ValueError, match="needs its frozen prompt"):
        h.build_schedule(_config(), h.build_order(campaign.tasks, seed=1), campaign)
    burn_in = without_prompt(dev=True)  # burn-in: the dev runs' default prompt
    config = _config(mode="burn-in", design_size="burn-in", build_tag=None)
    assert h.build_schedule(config, h.build_order(burn_in.tasks, seed=1), burn_in)


def _with_instance(tasks: TaskSet) -> TaskSet:
    """The task set with its first Track G task made a Study 2 instance (a root seed and N, 06 §2.1)."""
    first = tasks.tasks[0].model_copy(update={"root_seed": "seed.json", "n_objects": 5})
    return TaskSet(tasks=[first, *tasks.tasks[1:]])


def test_study_2_slots_need_prereg2() -> None:
    tasks = _with_instance(_tasks())
    order = h.build_order(tasks.tasks, seed=1)
    s2 = order.model_copy(
        update={
            "blocks": [
                *order.blocks,
                OrderBlock(
                    block_id="S2-x",
                    study="S2",
                    track="G",
                    task_id=tasks.tasks[0].task_id,
                    cells=["Q2-Hy", "Q2-Hi"],
                ),
            ]
        }
    )
    with pytest.raises(ValueError, match="Prereg-2"):
        h.build_schedule(_config(), s2, tasks)
    after = {"prereg2_sha256": "a" * 64, "study2_from": "2027-01-11"}
    with pytest.raises(ValueError, match="the wall its burn-in set"):
        h.build_schedule(_config(**after), s2, tasks)
    walled = _config(
        **after, caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 7000.0}
    )
    slots = h.build_schedule(walled, s2, tasks)
    assert [s.cell for s in slots if s.study == "S2"] == ["Q2-Hy", "Q2-Hi"]


def _s2(cells: list[str], study: str = "S2", task: int = 0) -> Any:
    tasks = _with_instance(_tasks())
    block = OrderBlock(
        block_id="X-x", study=study, track="G", task_id=tasks.tasks[task].task_id, cells=cells
    )
    return CampaignOrder(seed=1, blocks=[block]), tasks


@pytest.mark.parametrize(
    ("study", "cells", "task", "update", "message"),
    [
        ("S3a", ["A1"], 0, {}, "Study 3a has no runner yet"),
        ("S2", ["Q2-Hy"], 1, {}, "root seed and N"),  # a Track G task that is no instance
        ("S2", ["MA"], 0, {}, "organisations"),
        ("S2", ["Q2-Hy"], 0, {"study2_from": None}, "study2_from"),
        ("S3b", ["MA"], 0, {}, "exemplar|arms"),
    ],
)  # fmt: skip
def test_study_2_3a_and_3b_blocks_are_checked(
    study: str, cells: list[str], task: int, update: dict[str, Any], message: str
) -> None:
    order, tasks = _s2(cells, study, task)
    config = _config(
        **{"prereg2_sha256": "a" * 64, "study2_from": "2027-01-11", **update},
        caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 7000.0},
    )
    with pytest.raises(ValueError, match=message):
        h.build_schedule(config, order, tasks)
    with pytest.raises(ValueError, match="Prereg-2"):  # before Prereg-2, every Study 2 and 3 block
        h.build_schedule(_config(), order, tasks)


def test_hi_obj_runs_at_n_5_only_and_burn_in_takes_the_configurations_slot_form() -> None:
    tasks = _with_instance(_tasks())
    n30 = TaskSet(tasks=[tasks.tasks[0].model_copy(update={"n_objects": 30}), *tasks.tasks[1:]])
    hi_obj = CampaignOrder(
        seed=1, blocks=h.study2_blocks([(tasks.tasks[0].task_id, ["Q2-Hi-obj"])])
    )
    walled = _config(
        prereg2_sha256="a" * 64,
        study2_from="2027-01-11",
        caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 7000.0},
    )
    assert len(h.build_schedule(walled, hi_obj, tasks)) == 1
    with pytest.raises(ValueError, match="N = 5 only"):
        h.build_schedule(walled, hi_obj, n30)
    # D10: four burn-in configurations, a dev instance each, one organisation each; no wall yet (burn-in sets it)
    dev = TaskSet(
        tasks=[
            t.model_copy(
                update={"dev": True, "root_seed": "seed.json", "n_objects": 5 + 25 * (i % 2)}
            )
            for i, t in enumerate(_tasks().tasks[:4])
        ]
    )
    configurations = [
        (t.task_id, [c])
        for t, c in zip(dev.tasks, ("Q2-SC", "Q2-Fn", "Q2-Hi", "Q2-Hy"), strict=True)
    ]
    burn_in = _config(
        mode="burn-in",
        design_size="burn-in",
        build_tag=None,
        prereg2_sha256="a" * 64,
        study2_from="2027-01-11",
    )
    slots = h.build_schedule(
        burn_in, CampaignOrder(seed=1, blocks=h.study2_blocks(configurations)), dev
    )
    assert [(s.study, s.cell) for s in slots] == [("S2", c) for _, (c,) in configurations]
    assert h.projected_jobs(slots) == 4 * h.STUDY2_JOBS_PER_RUN


def test_a_campaign_needs_its_build_tag() -> None:
    with pytest.raises(ValueError, match="build tag"):
        _config(build_tag=None)


# --- running ------------------------------------------------------------------------------------------------------
class Fake:
    """A runner that writes a run record and reports a budget; scripted failures by slot key and attempt."""

    def __init__(
        self,
        raw: Path,
        script: dict[str, list[Any]] | None = None,
        served: str = "claude-haiku-5-5",
    ) -> None:
        self.raw, self.script, self.served = raw, script or {}, served
        self.calls: list[str] = []

    def __call__(self, slot: Slot, run_dir: Path, run_id: UUID) -> h.SlotOutcome:
        self.calls.append(slot.key)
        planned = self.script.get(slot.key, [])
        action = planned.pop(0) if planned else None
        if isinstance(action, Exception):
            raise action
        (run_dir / "run_record.json").write_text(
            json.dumps({"run_id": str(run_id), "dvc": {"valid": True}})
        )
        return h.SlotOutcome(
            record=(run_dir / "run_record.json").relative_to(self.raw).as_posix(),
            worker_seconds=120.0,
            executions=8,
            model_calls=30,
            usd="0.12",
            job_seconds=[100.0, 110.0],
            binding_cap="executions" if slot.cell == "MA" else None,
            served_models=[action] if isinstance(action, str) else [self.served],
            # the record's in-loop wall: what the timing reads, never the slot's wall (lock waits, replays)
            in_loop_wall_s=(6000.0 if slot.cell == "MA" else 3000.0)
            if slot.kind == "run"
            else None,
        )


def _setup(
    tmp_path: Path, config: CampaignConfig | None = None, tasks: TaskSet | None = None
) -> tuple[CampaignConfig, list[Slot], h.CampaignLedger]:
    config = config or _config(expected_models=["claude-haiku-5-5"])
    tasks = tasks or _tasks()
    slots = h.build_schedule(
        config, h.build_order(tasks.tasks, seed=20261004, track_g_super_blocks=1), tasks
    )
    ledger = h.CampaignLedger.open(
        tmp_path / "raw" / "ledger.jsonl",
        h.ledger_header(config, {"order_sha256": "o" * 64}, slots),
    )
    return config, slots, ledger


def _runners(fake: Fake) -> CampaignRunners:
    every = dict.fromkeys(("A", "B3", "S*", "S*-struct", "MA", "MA-static", "MA-verdict"), fake)
    return CampaignRunners(
        by_kind={"precompute": fake, "prevalence": fake},
        by_cell=every,
        by_arm=dict.fromkeys(("MA-1shot", "C1-exec-matched", "B-k1"), fake),
    )


def _go(
    config: CampaignConfig,
    slots: list[Slot],
    ledger: h.CampaignLedger,
    fake: Fake,
    raw: Path,
    **kw: Any,
) -> tuple[dict[str, Any], int]:
    return h.run_campaign(
        config, slots, ledger, _runners(fake), raw, today=date(2026, 12, 14), **kw
    )


def test_chunks_resume_slot_by_slot_and_the_ledger_holds_no_outcome(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    fake = Fake(raw)
    summary, code = _go(config, slots, ledger, fake, raw, max_runs=2)
    assert code == 1 and summary["runs"] == 2 and summary["remaining"] == len(slots) - 2
    assert set(summary) <= {
        "campaign_id",
        "mode",
        "runs",
        "infra_failed",
        "scheduled",
        "completed",
        "remaining",
    }
    reopened = h.CampaignLedger.open(raw / "ledger.jsonl", ledger.header)  # the next chunk resumes
    summary, code = _go(config, slots, reopened, fake, raw, max_runs=10_000)
    assert code == 0 and summary["remaining"] == 0
    assert fake.calls == [s.key for s in slots]  # each slot once, in schedule order
    for row in reopened.records:
        assert set(row) <= {*h.ROW_FIELDS, "at"}, row
        assert "dvc" not in json.dumps(row)
        if row["status"] == "completed":
            record = raw / row["record"]["path"]
            assert record.is_file() and row["record"]["sha256"] == h.sha256_hex(record.read_bytes())


def test_a_ledger_refuses_other_inputs(tmp_path: Path) -> None:
    _, _, ledger = _setup(tmp_path)
    with pytest.raises(h.LedgerMismatch, match="other inputs"):
        h.CampaignLedger.open(ledger.path, {**ledger.header, "frozen": {"order_sha256": "x" * 64}})


def test_infrastructure_failures_rerun_twice_then_raise_attention(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    first = slots[0].key
    fake = Fake(raw, {first: [h.InfraFailure("unity_crash", "no summary")] * 3})
    summary, code = _go(config, slots, ledger, fake, raw, max_runs=1)
    assert code == 1 and summary["infra_failed"] == 1 and summary["runs"] == 0
    aborted = list((raw / "aborted").iterdir())
    assert (
        len(aborted) == 1 and not (raw / "runs" / aborted[0].name).exists()
    )  # evidence kept beside the ledger
    _go(config, slots, ledger, fake, raw, max_runs=1)  # the same slot again: second failure
    summary, code = _go(config, slots, ledger, fake, raw, max_runs=1)  # third failure
    assert code == 3 and "failed 3 times" in summary["attention"] and (raw / "ATTENTION").is_file()
    assert fake.calls == [first] * 3
    summary, code = _go(
        config, slots, ledger, Fake(raw), raw, max_runs=1
    )  # nothing runs until the operator acts
    assert code == 3 and "earlier ATTENTION" in summary["attention"]


def test_a_failure_that_succeeds_on_rerun_completes_the_slot(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    fake = Fake(raw, {slots[0].key: [h.InfraFailure("display_unavailable")]})
    _go(config, slots, ledger, fake, raw, max_runs=2)
    assert [r["status"] for r in ledger.attempts(slots[0].key)] == ["infra_failed", "completed"]
    assert [r["attempt"] for r in ledger.attempts(slots[0].key)] == [1, 2]


def test_an_unlisted_reason_or_a_missing_record_is_a_harness_defect(tmp_path: Path) -> None:
    assert h.InfraFailure("cosmic_ray").reason == "harness_defect"
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"

    def no_record(slot: Slot, run_dir: Path, run_id: UUID) -> h.SlotOutcome:
        return h.SlotOutcome(
            record="runs/nowhere.json", worker_seconds=1, executions=1, model_calls=0, usd="0"
        )

    h.run_campaign(
        config,
        slots,
        ledger,
        CampaignRunners(by_kind={"precompute": no_record}, by_cell={}, by_arm={}),
        raw,
        max_runs=1,
        today=date(2026, 12, 14),
    )
    (row,) = ledger.attempts(slots[0].key)
    assert (row["status"], row["reason"]) == ("infra_failed", "harness_defect")


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (
            lambda: h.Attention("suite exit 3: the pinned shader cache is damaged"),
            "pinned shader cache",
        ),
        (
            lambda: h.Attention("the monthly spend guard refused a call (monthly_usd)"),
            "monthly_usd",
        ),
    ],
)
def test_a_runners_attention_stops_the_campaign(tmp_path: Path, make: Any, reason: str) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    summary, code = _go(config, slots, ledger, Fake(raw, {slots[0].key: [make()]}), raw, max_runs=5)
    assert code == 3 and reason in summary["attention"]
    statuses = [r.get("status") for r in ledger.records]
    assert statuses.count("attention") == 1 and "completed" not in statuses


def test_a_failed_pre_check_raises_attention_before_any_run(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    fake = Fake(raw)
    summary, code = _go(
        config, slots, ledger, fake, raw, max_runs=5, checks=[h.budget_check(lambda: 4.2, 10.0)]
    )
    assert code == 3 and "US$4.20 left" in summary["attention"] and fake.calls == []
    assert (
        h.disk_check(tmp_path, floor_bytes=10**18)() is not None
        and h.disk_check(tmp_path, floor_bytes=1)() is None
    )


def test_a_change_of_the_served_model_raises_attention_after_recording_the_run(
    tmp_path: Path,
) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    summary, code = _go(
        config,
        slots,
        ledger,
        Fake(raw, {slots[0].key: ["claude-haiku-5-5-20270101"]}),
        raw,
        max_runs=5,
    )
    assert code == 3 and "claude-haiku-5-5-20270101" in summary["attention"]
    assert ledger.completed(slots[0].key)


def test_study_2_interleaves_by_worker_seconds_from_its_date_and_3b_waits_for_study_1(
    tmp_path: Path,
) -> None:
    tasks = _with_instance(_tasks())
    order = h.build_order(tasks.tasks, seed=20261004, track_g_super_blocks=1)
    t0 = tasks.tasks[0].task_id
    blocks = [
        *order.blocks,
        OrderBlock(
            block_id="S2-a", study="S2", track="G", task_id=t0, cells=["Q2-Hy", "Q2-Hi", "Q2-Fn"]
        ),
        OrderBlock(block_id="S3b-a", study="S3b", track="G", task_id=t0, cells=["EX-none"]),
    ]
    config = _config(
        prereg2_sha256="a" * 64,
        study2_from="2027-01-11",
        caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 7000.0},
    )
    slots = h.build_schedule(config, order.model_copy(update={"blocks": blocks}), tasks)
    ledger = h.CampaignLedger.open(tmp_path / "l.jsonl", h.ledger_header(config, {}, slots))
    before = h.next_slot(slots, ledger, config, date(2027, 1, 10))
    assert before is not None and before.study == "S1"
    ledger.append(
        {
            "type": "attempt",
            "slot": before.key,
            "study": "S1",
            "status": "completed",
            "worker_seconds": 500.0,
        }
    )
    after = h.next_slot(slots, ledger, config, date(2027, 1, 11))
    assert after is not None and after.study == "S2"  # Study 2 has had less of the worker
    ledger.append(
        {
            "type": "attempt",
            "slot": after.key,
            "study": "S2",
            "status": "completed",
            "worker_seconds": 900.0,
        }
    )
    nxt = h.next_slot(slots, ledger, config, date(2027, 1, 12))
    assert nxt is not None and nxt.study == "S1"
    for slot in slots:  # Study 1 and 2 complete: only now Study 3b
        if slot.study in ("S1", "S2") and not ledger.completed(slot.key):
            ledger.append(
                {
                    "type": "attempt",
                    "slot": slot.key,
                    "study": slot.study,
                    "status": "completed",
                    "worker_seconds": 1.0,
                }
            )
    last = h.next_slot(slots, ledger, config, date(2027, 1, 20))
    assert last is not None and last.study == "S3b"


# --- outcome-free reports ------------------------------------------------------------------------------------------
def test_status_and_timing_show_no_outcome_and_project_the_disk(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    _go(config, slots, ledger, Fake(raw), raw, max_runs=10_000)
    status = h.status(slots, ledger)
    assert status["remaining"] == 0 and 0 < status["cap_bound_rate"] < 1
    ma_runs = sum(1 for s in slots if s.kind == "run" and s.cell == "MA")
    assert status["job_seconds_by_cell"]["MA"] == {"p50": 105.0, "p99": 110.0, "jobs": 2 * ma_runs}
    assert "dvc" not in json.dumps(status)
    report = h.timing_report(ledger, slots, free_bytes=10**15)
    assert report["job_timeout_s"] == round(report["job_seconds"]["p99"] * 1.15, 1)
    assert report["run_wall_s_p99_by_cell"]["MA"] == 6000.0  # the in-loop wall, not the slot's
    assert report["in_loop_wall_s"] == 6900.0 and report["disk"]["shortfall"] is False
    from scenelab.contracts.v2.campaign import DISK_FLOOR_BYTES

    tight = h.timing_report(ledger, slots, free_bytes=DISK_FLOOR_BYTES + 1000)
    assert tight["disk"]["shortfall"] is True  # the operator sees it at W5, not at W9


# --- the command --------------------------------------------------------------------------------------------------
def _cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    from scenelab.cli import main

    code = main(["campaign-v2", *args])
    return code, json.loads(capsys.readouterr().out)


def test_the_command_orders_schedules_reports_and_refuses_runs_without_runners(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    tasks_path, order_path = tmp_path / "tasks.json", tmp_path / "order.json"
    tasks_path.write_text(_tasks().model_dump_json())
    code, out = _cli(
        ["order", "--task-set", str(tasks_path), "--write", str(order_path), "--super-blocks", "1"],
        capsys,
    )
    assert code == 0 and out["blocks"] > 0 and order_path.is_file()
    dev_path, burn_in_path = tmp_path / "dev.json", tmp_path / "burn-in-order.json"
    dev_path.write_text(TaskSet(tasks=_uneven_dev_tasks()).model_dump_json())
    code, out = _cli(
        ["order", "--task-set", str(dev_path), "--write", str(burn_in_path), "--burn-in"], capsys
    )
    assert code == 0 and out["blocks"] == 6 + 2
    code, out = _cli(
        ["order", "--task-set", str(tasks_path), "--write", str(burn_in_path), "--burn-in"], capsys
    )
    assert code == 2 and "development tasks only" in out["error"]
    config_path = tmp_path / "campaign.json"
    config_path.write_text(
        _config(task_set=str(tasks_path), order=str(order_path)).model_dump_json()
    )
    raw = tmp_path / "raw"
    code, out = _cli(["schedule", "--config", str(config_path), "--out", str(raw)], capsys)
    assert code == 0 and out["scheduled"] == len(json.loads((raw / "schedule.json").read_text()))
    # every Study 1 slot has its runner since 23 Oct; a worker without the derived arms' stands for a missing one
    import scenelab.runs_v2.campaign_runners as cr

    real = cr.worker_runners

    def without_derived(*args: Any) -> Any:
        runners = real(*args)
        runners.by_arm = {}
        return runners

    monkeypatch.setattr(cr, "worker_runners", without_derived)
    code, out = _cli(["run", "--config", str(config_path), "--out", str(raw)], capsys)
    assert code == 2 and "no runner yet" in out["error"] and "derived:MA-1shot" in out["error"]
    assert (
        not (raw / "ledger.jsonl").exists() and not (raw / "ATTENTION").exists()
    )  # refused before the ledger
    code, out = _cli(["status", "--config", str(config_path), "--out", str(raw)], capsys)
    assert code == 0 and out["completed"] == 0 and out["remaining"] == out["scheduled"]


def test_an_attempt_interrupted_before_its_row_is_a_worker_fault_and_reruns(tmp_path: Path) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw = tmp_path / "raw"
    orphan = raw / "runs" / "00000000-0000-4000-8000-000000000001"
    orphan.mkdir(parents=True)
    (orphan / "slot.json").write_text(json.dumps({"slot": slots[0].key, "attempt": 1}))
    fake = Fake(raw)
    summary, _ = _go(config, slots, ledger, fake, raw, max_runs=1)
    assert (
        summary["infra_failed"] == 1
        and (raw / "aborted" / orphan.name).is_dir()
        and not orphan.exists()
    )
    first, second = ledger.attempts(slots[0].key)
    assert (first["status"], first["reason"]) == ("infra_failed", "worker_fault")
    assert second["status"] == "completed" and fake.calls == [slots[0].key]


# --- the owner lock (X4 under the v2 harness, S3-B07) -------------------------------------------------------------
def _tree(directory: Path) -> dict[str, bytes]:
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.name != h.OWNER_LOCK
    }


@pytest.mark.skipif(sys.platform == "win32", reason="the owner lock is a flock (the Linux worker)")
def test_a_second_run_on_an_owned_campaign_is_refused_and_touches_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import scenelab.commands.campaign_v2 as command
    import scenelab.runs_v2.campaign_runners as cr

    tasks_path, order_path = tmp_path / "tasks.json", tmp_path / "order.json"
    tasks_path.write_text(_tasks().model_dump_json())
    _cli(
        ["order", "--task-set", str(tasks_path), "--write", str(order_path), "--super-blocks", "1"],
        capsys,
    )
    config_path = tmp_path / "campaign.json"
    config_path.write_text(
        _config(task_set=str(tasks_path), order=str(order_path)).model_dump_json()
    )
    raw = tmp_path / "raw"
    fake = Fake(raw)
    monkeypatch.setattr(cr, "worker_runners", lambda *args: _runners(fake))
    monkeypatch.setattr(command, "_checks", lambda *args: [])
    run = ["run", "--config", str(config_path), "--out", str(raw), "--max-runs", "1"]
    code, out = _cli(run, capsys)
    assert code == 1 and out["runs"] == 1
    # a chunk is mid-slot: its attempt has a run directory and no ledger row yet, and its process owns the campaign
    _cli(["schedule", "--config", str(config_path), "--out", str(tmp_path / "s")], capsys)
    slot = Slot.model_validate(json.loads((tmp_path / "s" / "schedule.json").read_text())[-1])
    live = raw / "runs" / "00000000-0000-4000-8000-00000000000a"
    live.mkdir()
    (live / "slot.json").write_text(json.dumps({"slot": slot.key, "attempt": 1}))
    before = _tree(raw)
    with h.campaign_owner(raw):
        assert f"pid={os.getpid()}" in (raw / h.OWNER_LOCK).read_text()
        code, out = _cli(run, capsys)
        assert code == 2 and "owned by another campaign-v2 run" in out["error"]
        assert f"pid={os.getpid()}" in out["error"]  # the refusal names the holder
        with pytest.raises(h.CampaignBusy), h.campaign_owner(raw):
            pass
    assert _tree(raw) == before  # the live run stays in runs/, nothing in aborted/, no row
    assert live.is_dir() and not (raw / "aborted").exists() and len(fake.calls) == 1
    # the owner is gone (the kernel released its flock): the next run recovers what it left and proceeds
    code, out = _cli(run, capsys)
    assert code == 1 and out["infra_failed"] == 1 and out["runs"] == 1
    assert (raw / "aborted" / live.name).is_dir() and not live.exists() and len(fake.calls) == 2


# --- the Unity workspaces a failed or dead attempt leaves (the S3-B07 probe's finding, 25 Oct) --------------------
def _dead_pid() -> int:
    import subprocess

    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def _workspace(root: Path, name: str, attempt: str | None, pid: int) -> Path:
    workspace = root / name
    (workspace / "out").mkdir(parents=True)
    (workspace / "Logs").mkdir()
    (workspace / "Assets").mkdir()
    (workspace / "Assets" / "big.asset").write_bytes(
        b"x" * 1000
    )  # scratch, not evidence: not copied
    (workspace / "out" / "editor.log").write_text("Unity Editor version: 6000.3.25f1\n")
    (workspace / "out" / "build.process.log").write_text("")
    (workspace / "Logs" / "AssetImportWorker0.log").write_text("import\n")
    marker = {"schema_version": "1.0", "owner": "scenelab", "workspace_id": name, "state": "active",
              "pid": pid, "job_id": None, "updated_at": "2026-10-25T07:36:04+00:00"}  # fmt: skip
    if attempt is not None:
        marker["attempt"] = attempt
    (workspace / ".scenelab-workspace.json").write_text(json.dumps(marker))
    return workspace


def test_a_dead_attempts_workspaces_are_reclaimed_into_its_evidence_and_others_are_left(
    tmp_path: Path,
) -> None:
    config, slots, ledger = _setup(tmp_path)
    raw, ws = tmp_path / "raw", tmp_path / "var" / "ws"
    orphan = raw / "runs" / "00000000-0000-4000-8000-000000000001"
    orphan.mkdir(parents=True)
    (orphan / "slot.json").write_text(json.dumps({"slot": slots[0].key, "attempt": 1}))
    dead = _workspace(ws, "438c7a5c", orphan.name, _dead_pid())
    alive = _workspace(ws, "aaaaaaaa", orphan.name, os.getpid())  # its writer still runs
    other = _workspace(ws, "bbbbbbbb", "00000000-0000-4000-8000-000000000002", _dead_pid())
    unmarked = _workspace(ws, "cccccccc", None, _dead_pid())  # a job outside any campaign attempt
    summary, _ = h.run_campaign(config, slots, ledger, _runners(Fake(raw)), raw, max_runs=0,
                                today=date(2026, 12, 14), workspaces=ws)  # fmt: skip
    assert summary["infra_failed"] == 1
    kept = raw / "aborted" / orphan.name / "workspaces" / dead.name
    assert not dead.exists() and alive.is_dir() and other.is_dir() and unmarked.is_dir()
    assert sorted(p.relative_to(kept).as_posix() for p in kept.rglob("*") if p.is_file()) == [
        ".scenelab-workspace.json",
        "Logs/AssetImportWorker0.log",
        "out/build.process.log",
        "out/editor.log",
    ]
    assert (kept / "out" / "editor.log").read_text().startswith("Unity Editor version")
    (row,) = ledger.attempts(slots[0].key)
    assert (row["reason"], row["workspaces_reclaimed"], row["workspaces_kept"]) == (
        "worker_fault",
        [dead.name],
        [alive.name],
    )
    assert row["evidence_bytes"] == h._bytes(
        raw / "aborted" / orphan.name
    )  # the copied logs counted


def test_the_harness_names_the_attempt_to_its_jobs_and_reclaims_a_failed_attempts_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.contracts.v2.campaign import ATTEMPT_ENV
    from scenelab.workers.unity_cli import write_workspace_state

    config, slots, ledger = _setup(tmp_path)
    raw, ws = tmp_path / "raw", tmp_path / "var" / "ws"
    seen: list[str | None] = []

    def failing(slot: Slot, run_dir: Path, run_id: UUID) -> h.SlotOutcome:
        seen.append(os.environ.get(ATTEMPT_ENV))
        marked = ws / "11111111"
        marked.mkdir(parents=True)
        write_workspace_state(marked, state="active")  # what prepare_workspace writes
        assert json.loads((marked / ".scenelab-workspace.json").read_text())["attempt"] == str(
            run_id
        )
        _workspace(ws, "22222222", str(run_id), _dead_pid())  # the suite's, its process gone
        raise h.InfraFailure("suite_timeout", "stopped")

    monkeypatch.delenv(ATTEMPT_ENV, raising=False)
    fake = Fake(raw)
    runners = _runners(fake)
    runners.by_kind = {**runners.by_kind, "precompute": failing}
    runners.by_cell = dict.fromkeys(runners.by_cell, failing)
    h.run_campaign(config, slots, ledger, runners, raw, max_runs=1, today=date(2026, 12, 14),
                   workspaces=ws)  # fmt: skip
    (row,) = [r for r in ledger.records if r.get("type") == "attempt"]
    assert seen == [row["run_id"]] and ATTEMPT_ENV not in os.environ  # set for the runner only
    assert row["workspaces_reclaimed"] == ["22222222"]
    assert row["workspaces_kept"] == ["11111111"]  # written by this (live) process
    assert (
        raw / "aborted" / row["run_id"] / "workspaces" / "22222222" / "out" / "editor.log"
    ).is_file()


def test_a_workspace_outside_a_campaign_attempt_has_no_attempt_in_its_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.contracts.v2.campaign import ATTEMPT_ENV
    from scenelab.workers.unity_cli import write_workspace_state

    monkeypatch.delenv(ATTEMPT_ENV, raising=False)
    write_workspace_state(tmp_path, state="active")
    assert "attempt" not in json.loads((tmp_path / ".scenelab-workspace.json").read_text())


# --- Study 2's seeded order (Prereg-2; prereg2_checklist §3.2, pending the operator) -----------------------------
def _study2_tasks() -> TaskSet:
    """06 §2.1: 3 base prompts x N in {5, 30}, with two extra root seeds at N = 30 (12 instances, 51 runs)."""
    tasks = list(_tasks().tasks)  # Study 1's tasks: no root seed, never Study 2 instances
    for p in range(3):
        for n, seeds in ((5, 1), (30, 3)):
            for k in range(seeds):
                tasks.append(
                    _task(f"s2-p{p}-n{n}-s{k}", "G", "apartment_v1", "jackal", prompt=f"prompts/base{p}.txt",
                          root_seed=f"seeds/p{p}-s{k}.json", n_objects=n)
                )  # fmt: skip
    return TaskSet(tasks=tasks)


def test_study2_runs_in_rounds_of_replicates_with_n_alternating_and_seeded_organisations() -> None:
    tasks = _study2_tasks()
    blocks = h.build_study2_order(tasks.tasks, seed=20261004)
    by_id = {t.task_id: t for t in tasks.tasks}
    assert len(blocks) == 12 and sum(len(b.cells) for b in blocks) == 51  # 06 §2.1's 51 runs
    assert all(b.study == "S2" and b.track == "G" for b in blocks)
    replicates = [int(b.block_id.split("-")[1][1:]) for b in blocks]
    assert replicates == [0] * 6 + [1] * 3 + [2] * 3  # complete rounds first: any prefix keeps them
    first_round = [by_id[b.task_id].n_objects for b in blocks[:6]]
    assert all(a != b for a, b in pairwise(first_round))  # N alternates
    assert {(by_id[b.task_id].prompt, by_id[b.task_id].n_objects) for b in blocks[:6]} == {
        (f"prompts/base{p}.txt", n) for p in range(3) for n in (5, 30)
    }
    for block in blocks:
        n, rep = by_id[block.task_id].n_objects, replicates[blocks.index(block)]
        expected = (
            set(h.STUDY2_CELLS) - ({"Q2-Hi-obj"} if n == 30 else set())
            if rep == 0
            else set(h.STUDY2_EXTRA_SEED_CELLS)
        )
        assert set(block.cells) == expected and len(block.cells) == len(expected)
    # the base-prompt instance is the first seed by task id; the organisations in the per-block seeded order
    assert {b.task_id for b in blocks[:6]} == {
        f"s2-p{p}-n{n}-s0" for p in range(3) for n in (5, 30)
    }
    import random

    for block in blocks:
        cells = list(h.study2_cells(by_id[block.task_id].n_objects or 0, int(block.block_id[4])))
        random.Random(f"20261004:{block.block_id}").shuffle(cells)
        assert block.cells == cells
    assert h.build_study2_order(tasks.tasks, seed=20261004) == blocks  # reproducible from the seed
    assert h.build_study2_order(tasks.tasks, seed=7) != blocks
    # round 0 alone holds the three N = 30 Hi-Hy pairs of S-mid and S-lean (06 §2.1)
    pairs = [b for b in blocks[:6] if by_id[b.task_id].n_objects == 30]
    assert len(pairs) == 3 and all({"Q2-Hi", "Q2-Hy"} <= set(b.cells) for b in pairs)
    config = _config(
        prereg2_sha256="a" * 64,
        study2_from="2027-01-11",
        caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 7000.0},
    )
    slots = h.build_schedule(config, CampaignOrder(seed=20261004, blocks=blocks), tasks)
    assert len(slots) == 51 and [s.cell for s in slots[: len(blocks[0].cells)]] == blocks[0].cells


def test_study2_extra_seeds_are_at_n_30_only_and_an_order_needs_an_instance() -> None:
    tasks = _study2_tasks()
    extra_at_5 = _task("s2-p0-n5-s1", "G", "apartment_v1", "jackal", prompt="prompts/base0.txt",
                       root_seed="seeds/x.json", n_objects=5)  # fmt: skip
    with pytest.raises(ValueError, match="N = 30 only"):
        h.build_study2_order([*tasks.tasks, extra_at_5], seed=1)
    with pytest.raises(ValueError, match="no Study 2 instance"):
        h.build_study2_order(_tasks().tasks, seed=1)


def test_the_command_writes_study2_after_study1s_order_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks_path, s1_path, both = (
        tmp_path / "tasks.json",
        tmp_path / "s1.json",
        tmp_path / "both.json",
    )
    tasks_path.write_text(_study2_tasks().model_dump_json())
    s1_tasks = tmp_path / "s1-tasks.json"
    s1_tasks.write_text(_tasks().model_dump_json())
    _cli(
        ["order", "--task-set", str(s1_tasks), "--write", str(s1_path), "--super-blocks", "1"],
        capsys,
    )
    code, out = _cli(
        [
            "order",
            "--task-set",
            str(tasks_path),
            "--study2",
            "--after",
            str(s1_path),
            "--write",
            str(both),
        ],
        capsys,
    )
    s1 = CampaignOrder.model_validate_json(s1_path.read_bytes())
    combined = CampaignOrder.model_validate_json(both.read_bytes())
    assert code == 0 and out["study2_blocks"] == 12 and out["study2_runs"] == 51
    assert combined.blocks[: len(s1.blocks)] == s1.blocks and combined.seed == s1.seed
    assert combined.blocks[len(s1.blocks) :] == h.build_study2_order(
        _study2_tasks().tasks, seed=20261004
    )
    code, out = _cli(
        [
            "order",
            "--task-set",
            str(tasks_path),
            "--study2",
            "--after",
            str(both),
            "--write",
            str(tmp_path / "x"),
        ],
        capsys,
    )
    assert code == 2 and "already holds Study 2" in out["error"]
    code, out = _cli(
        ["order", "--task-set", str(tasks_path), "--study2", "--seed", "5", "--after", str(s1_path),
         "--write", str(tmp_path / "x")],
        capsys,
    )  # fmt: skip
    assert code == 2 and "seed" in out["error"]
    code, out = _cli(
        [
            "order",
            "--task-set",
            str(tasks_path),
            "--study2",
            "--burn-in",
            "--write",
            str(tmp_path / "x"),
        ],
        capsys,
    )
    assert code == 2 and "--burn-in" in out["error"]
