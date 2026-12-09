"""The campaign's Study 2 and Study 3b runners (Prereg-2's TODO in ``campaign_runners``), offline: a Study 2 run of an
organisation on an instance with the construction steps in its record, under Study 2's own wall; a Study 3b prompt
through an exemplar arm, its two root builds and their gate reports in a record that recomputes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.campaign import (
    STUDY2_WALL_FLOOR_S,
    CampaignConfig,
    CampaignOrder,
    CampaignTask,
    OrderBlock,
    TaskSet,
)
from scenelab.runs_v2 import campaign as h
from scenelab.runs_v2.campaign_runners import (
    CampaignRunners,
    study2_runner,
    study3b_runner,
    worker_runners,
)
from scenelab.runs_v2.record import RunRecordV2, recompute
from scenelab.runs_v2.study3b_record import STUDY3B_RECORD, Study3bRecordV2, recompute_study3b
from scenelab.templates_v2.pool import Pool, pool_path
from tests.runs_v2.test_campaign_runners import REPO, FakeExecutor, _go, _model
from tests.runs_v2.test_ma_roles import ScriptedModel
from tests.runs_v2.test_study2 import Q2Model


def _task(tmp_path: Path, task_id: str, *, dev: bool, n: int | None = 30) -> CampaignTask:
    prompt = tmp_path / f"{task_id}.txt"
    prompt.write_text(
        "Furnish the apartment's kitchen and hall; the Jackal carries a parcel through."
    )
    return CampaignTask(
        task_id=task_id,
        track="G",
        family="apartment_v1",
        robot="jackal",
        dev=dev,
        goal="fixtures/v2/goals/apartment_canonical.json",
        catalogue="fixtures/v2/catalogues/apartment_dev.json",
        prompt=str(prompt),
        root_seed="fixtures/v2/scenes/apartment_canonical.json" if n is not None else None,
        n_objects=n,
    )


def _config(mode: str = "campaign", **caps: Any) -> CampaignConfig:
    return CampaignConfig.model_validate(
        {
            "campaign_id": "s2-test",
            "mode": mode,
            "task_set": "t.json",
            "order": "o.json",
            "design_size": "burn-in" if mode == "burn-in" else "S-full",
            "caps": {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, **caps},
            "build_tag": "study2-prereg2" if mode == "campaign" else None,
            "prereg2_sha256": "a" * 64,
            "study2_from": "2026-12-01",  # _go's day is 14 Dec
        }
    )


@pytest.mark.parametrize(("mode", "wall"), [("campaign", 7200.0), ("burn-in", STUDY2_WALL_FLOOR_S)])
def test_a_study_2_run_keeps_its_construction_and_runs_under_study_2s_wall(
    tmp_path: Path, mode: str, wall: float
) -> None:
    task = _task(tmp_path, "q2-apt-n30-0", dev=mode == "burn-in")
    config = _config(mode, **({"study2_wall_s": 7200.0} if mode == "campaign" else {}))
    order = CampaignOrder(seed=1, blocks=h.study2_blocks([(task.task_id, ["Q2-Hy", "Q2-Hi"])]))
    tasks = TaskSet(tasks=[task])
    slots = h.build_schedule(config, order, tasks)
    assert [(s.study, s.cell) for s in slots] == [("S2", "Q2-Hy"), ("S2", "Q2-Hi")]
    raw = tmp_path / "raw"
    runner = study2_runner(
        config, tasks, REPO, raw, model_call=_model(Q2Model()), executor=FakeExecutor
    )
    runners = CampaignRunners(by_cell={"Q2-Hy": runner, "Q2-Hi": runner})
    summary, code, ledger = _go(config, slots, runners, raw)
    assert code == 0, summary
    for slot, org in zip(slots, ("Hy", "Hi"), strict=True):
        (row,) = ledger.attempts(slot.key)
        path = raw / row["record"]["path"]
        record = RunRecordV2.model_validate_json(path.read_bytes())
        assert record.cell == slot.cell and record.track == "G" and record.construction
        assert recompute(record, final=True, heldout=False) == []
        assert sorted(record.replays, key=int) == ["11", "22", "33"]  # the DVC seeds only
        sidecar = json.loads(path.with_name("sidecar.json").read_text())
        assert (sidecar["org"], sidecar["n_objects"], sidecar["vision"]) == (org, 30, False)
        assert sidecar["caps"]["in_loop_wall_s"] == wall
        assert row["study"] == "S2" and row["model_calls"] == len(record.calls) > 0


def _3b(tmp_path: Path, cells: list[str]) -> tuple[CampaignConfig, TaskSet, list[h.Slot]]:
    task = _task(tmp_path, "g-apt-jac-3b", dev=False, n=None)
    config = _config()
    order = CampaignOrder(
        seed=1,
        blocks=[
            OrderBlock(block_id="S3b-x", study="S3b", track="G", task_id=task.task_id, cells=cells)
        ],
    )
    tasks = TaskSet(tasks=[task])
    return config, tasks, h.build_schedule(config, order, tasks)


def test_a_study_3b_arm_builds_two_roots_once_each_and_its_record_recomputes(
    tmp_path: Path,
) -> None:
    config, tasks, slots = _3b(tmp_path, ["EX-none", "EX-ret"])
    assert h.projected_jobs(slots) == 2 * 2
    raw = tmp_path / "raw"
    pool = Pool.load(pool_path("apartment_v1", REPO))
    runner = study3b_runner(
        config,
        tasks,
        REPO,
        raw,
        model_call=_model(ScriptedModel()),
        executor=FakeExecutor,
        pools={"apartment_v1": pool},
    )
    summary, code, ledger = _go(
        config, slots, CampaignRunners(by_cell={"EX-none": runner, "EX-ret": runner}), raw
    )
    assert code == 0, summary
    for slot in slots:
        (row,) = ledger.attempts(slot.key)
        assert row["record"]["path"].endswith(STUDY3B_RECORD) and row["executions"] == 2
        record = Study3bRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes())
        assert record.arm == slot.cell and [b.executed for b in record.builds] == [True, True]
        assert all(b.report is not None and b.validator == "pass" for b in record.builds)
        assert recompute_study3b(record, pool=pool) == []
        shown = record.builds[0].exemplar_ids
        assert (shown == []) == (slot.cell == "EX-none")
        doc = record.model_dump(mode="json")
        doc["builds"][0]["static_valid"] = not doc["builds"][0]["static_valid"]
        assert any(
            "static validity" in p
            for p in recompute_study3b(Study3bRecordV2.model_validate(doc), pool=pool)
        )


def test_the_worker_has_a_runner_for_every_study_2_and_3b_cell(tmp_path: Path) -> None:
    _, tasks, slots = _3b(tmp_path, ["EX-none", "EX-rand", "EX-ret"])
    task = _task(tmp_path, "q2-apt-n5-0", dev=False, n=5)
    s2 = h.build_schedule(
        _config(study2_wall_s=7200.0),
        CampaignOrder(seed=1, blocks=h.study2_blocks([(task.task_id, list(h.STUDY2_CELLS))])),
        TaskSet(tasks=[task]),
    )
    runners = worker_runners(_config("burn-in"), tasks, REPO, tmp_path / "raw")
    assert all(runners.for_slot(s) is not None for s in [*slots, *s2])


def test_study_2s_wall_is_the_slowest_organisations_burn_in_p90_x_1_15_and_never_study_1s(
    tmp_path: Path,
) -> None:
    """06 §8.4: max(100 min, the slowest organisation's burn-in p90 x 1.15), from Study 2's runs only."""
    wall = h.study2_wall({"Q2-Hy": [3000.0, 4000.0, 5000.0, 7000.0], "Q2-Hi": [1000.0, 2000.0]})
    assert wall["run_wall_s_p90_by_org"] == {"Q2-Hi": 1900.0, "Q2-Hy": 6400.0}
    assert wall["study2_wall_s"] == round(6400.0 * 1.15, 1)
    assert h.study2_wall({"Q2-SC": [600.0]})["study2_wall_s"] == STUDY2_WALL_FLOOR_S
    assert h.study2_wall({})["study2_wall_s"] is None
    ledger = h.CampaignLedger.open(tmp_path / "ledger.jsonl", {"type": "header"})
    for study, cell, wall_s in (("S1", "MA", 1000.0), ("S2", "Q2-Hy", 9000.0)):
        ledger.append(
            {
                "type": "attempt",
                "slot": f"{study}/x/{cell}",
                "study": study,
                "kind": "run",
                "cell": cell,
                "status": "completed",
                "in_loop_wall_s": wall_s,
                "job_seconds": [150.0],
            }
        )
    timing = h.timing_report(ledger, [], free_bytes=10**12)
    assert timing["in_loop_wall_s"] == STUDY2_WALL_FLOOR_S  # Study 1's: its own runs only
    assert timing["run_wall_s_p99_by_cell"] == {"MA": 1000.0}
    assert timing["study2"]["study2_wall_s"] == round(9000.0 * 1.15, 1)
