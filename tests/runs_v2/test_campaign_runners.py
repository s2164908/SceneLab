"""The campaign's runners end to end with the cells' scripted roles and a fake executor (no Unity, no model): a
completed slot's record recomputes as final with the track's replays; a provider outage re-runs the slot; the
monthly guard and a missing worker lock stop the campaign; run by hand, the harness holds the lock for the slot.
Track R: the precompute executes the shared seeded root once per task into the store, and the MA family, A and B3
start from it with its evidence served; the derived arms replay from the parent slot's completed record."""

from __future__ import annotations

import json
import os
import re
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.campaign import (
    LOCK_HELD_ENV,
    PREVALENCE_ROOT_PROPOSALS,
    PREVALENCE_SELECTION_RULE,
    PREVALENCE_STOP_REASON,
    CampaignConfig,
    CampaignOrder,
    CampaignTask,
    OrderBlock,
    TaskSet,
)
from scenelab.contracts.v2.episode import make_episode_inputs_v2
from scenelab.models.monthly_budget import MonthlyBudgetExhausted
from scenelab.ops.worker_lock import WorkerLockNotHeld
from scenelab.runs_v2 import campaign as h
from scenelab.runs_v2.campaign_runners import (
    CampaignRunners,
    chain_runner,
    derived_runner,
    ma_family_runner,
    precompute_runner,
    prevalence_runner,
    provider_outage,
    single_agent_runner,
    with_slot_lock,
    worker_runners,
)
from scenelab.runs_v2.derived import C1_EXEC_MATCHED, DerivedRecordV2, recompute_derived
from scenelab.runs_v2.provider import MAX_RETRIES, ProviderAborted
from scenelab.runs_v2.record import RunRecordV2, recompute
from scenelab.runs_v2.scheduler import Cost
from scenelab.runs_v2.turns import TurnResponse
from scenelab.runs_v2.unity_exec import ReplayCall, ReplayEpisode
from tests.runs_v2.support import fake_report, unity_receipt
from tests.runs_v2.test_baselines import _seeded
from tests.runs_v2.test_c1_exec_matched import ma as ma_with_replays
from tests.runs_v2.test_c1_exec_matched import static_of
from tests.runs_v2.test_ma_roles import ScriptedModel
from tests.runs_v2.test_single_agent import CARVE
from tests.runs_v2.test_struct_roles import BASE
from tests.runs_v2.test_struct_roles import Context as ScriptedStruct

REPO = Path(__file__).resolve().parents[2]


class FakeExecutor:
    """The scheduler's executor and the replays, from the fake apartment scorer (``tests.runs_v2.support``); made by
    a runner (goal, catalogue, catalogue path, root), it leaves each candidate's spec and job directory under the root,
    as the Unity executor does."""

    SHARED_S = 90.0  # a replay call's staging, build and EditMode, before the seeds

    def __init__(self, *made: Any, fail: Exception | None = None) -> None:
        self.fail = fail
        self.root: Path | None = made[3] if len(made) == 4 else None
        self.replay_calls: list[ReplayCall] = []

    def __call__(self, spec: Any, cid: UUID) -> Any:
        if self.fail is not None:
            raise self.fail
        if self.root is not None:
            (self.root / str(cid) / "job").mkdir(parents=True)
            (self.root / str(cid) / "spec.json").write_bytes(spec.canonical_json())
        return fake_report(spec, cid)

    def replay(
        self, spec: Any, cid: UUID, seeds: Any, *, dm1a_promoted: bool = False, job_name: str = ""
    ) -> dict[int, ReplayEpisode]:
        out = {}
        for seed in seeds:
            inputs = make_episode_inputs_v2(spec, seed, dm1a_promoted=dm1a_promoted)
            out[seed] = ReplayEpisode(
                fake_report(spec, cid).model_copy(update={"episode_seed": seed}),
                inputs,
                unity_receipt(inputs),
            )
        own = sum(e.report.worker_seconds for e in out.values())
        self.replay_calls.append(
            ReplayCall(cid, job_name, tuple(seeds), self.SHARED_S + own + 5.0, self.SHARED_S)
        )
        return out


def _campaign(
    tmp_path: Path, cells: list[str], size: str = "S-full"
) -> tuple[CampaignConfig, TaskSet, list[h.Slot]]:
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("The Jackal carries a parcel to the kitchen.")
    task = CampaignTask(
        task_id="g-apt-jac-0",
        track="G",
        family="apartment_v1",
        robot="jackal",
        goal="fixtures/v2/goals/apartment_canonical.json",
        catalogue="fixtures/v2/catalogues/apartment_dev.json",
        prompt=str(prompt),
    )
    tasks = TaskSet(tasks=[task])
    order = CampaignOrder(
        seed=1,
        blocks=[
            OrderBlock(
                block_id="G00-x", track="G", task_id=task.task_id, super_block=0, cells=cells
            )
        ],
    )
    config = CampaignConfig.model_validate(
        {
            "campaign_id": "s1-test",
            "mode": "campaign",
            "task_set": "t.json",
            "order": "o.json",
            "design_size": size,
            "caps": {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0},
            "build_tag": "study1-prereg1",
        }
    )
    return config, tasks, [s for s in h.build_schedule(config, order, tasks) if s.kind == "run"]


class _Logged:
    def __init__(self, record: dict[str, Any]) -> None:
        self.record = record

    def as_json(self) -> dict[str, Any]:
        return self.record


def _model(
    script: ScriptedModel | None = None, *, outage: bool = False, abort: Exception | None = None
) -> Any:
    """``locked_model_call``'s stand-in: MA's scripted roles, each call logged through the sink as the provider logs
    it (the record's call log must match its budget); ``outage`` logs one call the provider never answered."""
    model = script or ScriptedModel()

    def factory(*, sink: Any = None, io_sink: Any = None) -> Any:
        seq = iter(range(10_000))

        def call(c: Any) -> Any:
            if abort is not None:
                raise abort
            text, cost = model(c)
            n = next(seq)
            outcome = "indeterminate" if outage and n == 0 else "ok"
            sink(
                _Logged(
                    {
                        "seq": n,
                        "role": c.role,
                        "prompt_sha256": c.prompt_sha256,
                        "model_id": "claude-haiku-5-5",
                        "effort": "high",
                        "outcome": outcome,
                        "attempts": 1,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "usd": str(cost.usd),
                        "usage_known": True,
                        "served_model": "claude-haiku-5-5",
                        "error": "timeout" if outcome == "indeterminate" else None,
                    }
                )
            )
            return text, cost

        return call

    return factory


def _run(
    tmp_path: Path, runner: Any, slots: list[h.Slot], config: CampaignConfig
) -> tuple[dict[str, Any], int, h.CampaignLedger]:
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", h.ledger_header(config, {}, slots))
    runners = CampaignRunners(
        by_cell={s.cell or "": runner for s in slots}, tracks=frozenset({"G"})
    )
    summary, code = h.run_campaign(
        config, slots, ledger, runners, raw, max_runs=len(slots), today=date(2026, 12, 14)
    )
    return summary, code, ledger


def test_an_ma_run_completes_with_its_replays_and_a_final_record(tmp_path: Path) -> None:
    config, tasks, slots = _campaign(tmp_path, ["MA", "MA-static"])
    raw = tmp_path / "raw"
    runner = ma_family_runner(config, tasks, REPO, raw, model_call=_model(), executor=FakeExecutor)
    summary, code, ledger = _run(tmp_path, runner, slots, config)
    assert code == 0 and summary["runs"] == 2
    for slot in slots:
        (row,) = ledger.attempts(slot.key)
        assert row["status"] == "completed" and row["executions"] > 0 and row["model_calls"] > 0
        record = RunRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes())
        assert sorted(record.replays, key=int) == [
            "11",
            "22",
            "33",
            "44",
            "55",
            "66",
        ]  # MA and MA-static carry DVC-heldout
        assert recompute(record, final=True) == [] and record.build_tag == "study1-prereg1"
        sidecar = json.loads((raw / row["record"]["path"]).with_name("sidecar.json").read_text())
        assert sidecar["vision"] is True and sidecar["replay_seeds"] == [11, 22, 33, 44, 55, 66]
        assert len(row["job_seconds"]) == record.budget.executions + 6
        # a replay seed's job is the call's shared part plus its own PlayMode; the slot's worker-seconds count the
        # replay call once, whole (the record keeps each seed's own seconds)
        own = [r.worker_seconds for r in record.replays.values()]
        assert row["job_seconds"][-6:] == [round(FakeExecutor.SHARED_S + s, 1) for s in own]
        in_loop = sum(row["job_seconds"][:-6])
        assert row["worker_seconds"] == round(in_loop + FakeExecutor.SHARED_S + sum(own) + 5.0, 1)
        assert row["replay_shared_s"] == [FakeExecutor.SHARED_S]
        assert row["in_loop_wall_s"] == round(record.budget.wall_s, 1)


def test_a_cell_that_carries_no_heldout_replays_on_the_dvc_seeds_only(tmp_path: Path) -> None:
    config, tasks, slots = _campaign(tmp_path, ["MA"])
    config = config.model_copy(
        update={"design_size": "S-mid"}
    )  # MA still carries; check the rule's other side
    runner = ma_family_runner(
        config, tasks, REPO, tmp_path / "raw", model_call=_model(), executor=FakeExecutor
    )
    import scenelab.runs_v2.campaign_runners as cr

    original = cr.carries_heldout
    cr.carries_heldout = lambda size, cell, track: False  # type: ignore[assignment]
    try:
        _, code, ledger = _run(tmp_path, runner, slots, config)
    finally:
        cr.carries_heldout = original  # type: ignore[assignment]
    (row,) = ledger.attempts(slots[0].key)
    record = RunRecordV2.model_validate_json(
        (tmp_path / "raw" / row["record"]["path"]).read_bytes()
    )
    assert code == 0 and sorted(record.replays, key=int) == ["11", "22", "33"]


def test_a_provider_outage_reruns_the_slot(tmp_path: Path) -> None:
    calls = [
        {"seq": 0, "role": "planner", "outcome": "indeterminate", "attempts": 1, "error": "timeout"}
    ]
    assert provider_outage(calls) is not None
    assert provider_outage([{"outcome": "rejected", "attempts": MAX_RETRIES + 1}]) is not None
    assert (
        provider_outage([{"outcome": "rejected", "attempts": 1}]) is None
    )  # a definite refusal is the run's own
    config, tasks, slots = _campaign(tmp_path, ["MA"])
    runner = ma_family_runner(
        config, tasks, REPO, tmp_path / "raw", model_call=_model(outage=True), executor=FakeExecutor
    )
    _, _, ledger = _run(tmp_path, runner, slots, config)
    row = ledger.attempts(slots[0].key)[0]
    assert (row["status"], row["reason"]) == ("infra_failed", "provider_outage")


@pytest.mark.parametrize(
    ("abort", "fail", "reason"),
    [
        (ProviderAborted("the month is spent"), None, "the provider"),
        (None, WorkerLockNotHeld("refusing to run without the worker lock"), "refusing"),
    ],
)
def test_the_guard_or_a_missing_lock_stops_the_campaign(
    tmp_path: Path, abort: Exception | None, fail: Exception | None, reason: str
) -> None:
    config, tasks, slots = _campaign(tmp_path, ["MA"])
    runner = ma_family_runner(
        config,
        tasks,
        REPO,
        tmp_path / "raw",
        model_call=_model(abort=abort),
        executor=lambda *a: FakeExecutor(fail=fail),
    )
    summary, code, _ = _run(tmp_path, runner, slots, config)
    assert code == 3 and reason in summary["attention"]


def test_a_hang_that_repeats_on_every_re_run_ends_in_attention(tmp_path: Path) -> None:
    """A pathological scene could hang the editor's import of its own asset every time: the editor-hang rule is
    infrastructure, so the slot re-runs, but only within the re-run limit; then a human sees it (ATTENTION)."""
    hang = h.InfraFailure(
        "unity_crash", "editor_hang: the editor hung before it loaded the project (playmode)"
    )
    config, tasks, slots = _campaign(tmp_path, ["MA"])
    runner = ma_family_runner(
        config,
        tasks,
        REPO,
        tmp_path / "raw",
        model_call=_model(),
        executor=lambda *a: FakeExecutor(fail=hang),
    )
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", h.ledger_header(config, {}, slots))
    summary, code = h.run_campaign(
        config,
        slots,
        ledger,
        CampaignRunners(by_cell={"MA": runner}),
        raw,
        max_runs=10,
        today=date(2026, 12, 14),
    )
    rows = ledger.attempts(slots[0].key)
    assert [(r["status"], r["reason"]) for r in rows] == [("infra_failed", "unity_crash")] * 3
    assert all(r["detail"].startswith("editor_hang") for r in rows)
    assert code == 3 and "failed 3 times" in summary["attention"]


def test_the_monthly_guard_is_named(tmp_path: Path) -> None:
    exhausted = MonthlyBudgetExhausted.__new__(MonthlyBudgetExhausted)
    abort = ProviderAborted("monthly_usd")
    abort.__cause__ = exhausted
    config, tasks, slots = _campaign(tmp_path, ["MA"])
    runner = ma_family_runner(
        config, tasks, REPO, tmp_path / "raw", model_call=_model(abort=abort), executor=FakeExecutor
    )
    summary, code, _ = _run(tmp_path, runner, slots, config)
    assert code == 3 and "monthly spend guard" in summary["attention"]


def test_run_by_hand_the_harness_holds_the_lock_for_the_slot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import scenelab.runs_v2.campaign_runners as cr

    taken: list[str] = []

    @contextmanager
    def fair(lane: str, purpose: str) -> Any:
        taken.append(purpose)
        yield None

    monkeypatch.setattr(cr, "fair_worker_lock", fair)
    monkeypatch.delenv(LOCK_HELD_ENV, raising=False)
    seen: list[str | None] = []

    def inner(slot: Any, run_dir: Path, run_id: UUID) -> Any:
        seen.append(os.environ.get(LOCK_HELD_ENV))
        return "ok"

    wrapped = with_slot_lock(inner)
    wrapped(None, tmp_path, UUID(int=1))  # type: ignore[arg-type]
    assert len(taken) == 1 and seen[0] is not None and seen[0].startswith("campaign-v2:")
    assert os.environ.get(LOCK_HELD_ENV) is None  # removed after the slot
    monkeypatch.setenv(LOCK_HELD_ENV, "daemon:7")
    wrapped(None, tmp_path, UUID(int=2))  # type: ignore[arg-type]
    assert len(taken) == 1 and seen[1] == "daemon:7"  # under the daemon: no second lock


# --- Track R and the derived arms ---------------------------------------------------------------------------
def _schedule(
    tmp_path: Path, blocks: list[tuple[str, str, list[str]]], tasks: list[CampaignTask]
) -> tuple[CampaignConfig, TaskSet, list[h.Slot]]:
    task_set = TaskSet(tasks=tasks)
    order = CampaignOrder(
        seed=1,
        blocks=[
            OrderBlock(
                block_id=block_id,
                track=track,
                task_id=tasks[0].task_id if track == tasks[0].track else tasks[-1].task_id,
                super_block=0 if track == "G" else None,
                cells=cells,
            )
            for block_id, track, cells in blocks
        ],
    )
    config, _, _ = _campaign(tmp_path, ["MA"])
    return config, task_set, h.build_schedule(config, order, task_set)


def _track_r_task(tmp_path: Path) -> CampaignTask:
    seeded = tmp_path / "seeded_root.json"
    seeded.write_bytes(canonical_json_bytes(_seeded().model_dump(mode="json")))
    prompt = tmp_path / "prompt-r.txt"
    prompt.write_text("Repair the apartment so that the Jackal reaches the living room.")
    return CampaignTask(
        task_id="r-apt-jac-0",
        track="R",
        family="apartment_v1",
        robot="jackal",
        goal="fixtures/v2/goals/apartment_canonical.json",
        catalogue="fixtures/v2/catalogues/apartment_dev.json",
        seeded_root=str(seeded),
        prompt=str(prompt),
    )


def _runners(config: CampaignConfig, tasks: TaskSet, raw: Path) -> CampaignRunners:
    seams: dict[str, Any] = {"model_call": _model(), "executor": FakeExecutor}
    chains = chain_runner(config, tasks, REPO, raw, **seams)
    return CampaignRunners(
        by_kind={"precompute": precompute_runner(config, tasks, REPO, raw, **seams)},
        by_cell={
            "MA": ma_family_runner(config, tasks, REPO, raw, **seams),
            "A": chains,
            "B3": chains,
        },
        by_arm={
            arm: derived_runner(config, tasks, REPO, raw, **seams) for arm in ("MA-1shot", "B-k1")
        },
    )


def _go(
    config: CampaignConfig, slots: list[h.Slot], runners: CampaignRunners, raw: Path
) -> tuple[dict[str, Any], int, h.CampaignLedger]:
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", h.ledger_header(config, {}, slots))
    summary, code = h.run_campaign(
        config, slots, ledger, runners, raw, max_runs=len(slots), today=date(2026, 12, 14)
    )
    return summary, code, ledger


def test_track_r_runs_start_from_the_root_the_precompute_stored_once(tmp_path: Path) -> None:
    task = _track_r_task(tmp_path)
    config, tasks, slots = _schedule(
        tmp_path, [("R00-x", "R", ["MA", "A", "B3"]), ("R01-x", "R", ["A"])], [task]
    )
    raw = tmp_path / "raw"
    assert [s.kind for s in slots] == [
        "precompute",
        "run",
        "run",
        "run",
        "derived",
        "precompute",
        "run",
    ]
    summary, code, ledger = _go(config, slots, _runners(config, tasks, raw), raw)
    assert code == 0 and summary["runs"] == len(slots), summary
    first, again = (ledger.attempts(s.key)[0] for s in slots if s.kind == "precompute")
    # executed once per task (the second block's precompute finds it stored), never counted against a cell
    assert first["executions"] == 1 and again["executions"] == 0
    # the root's job is in the store, and its bytes are the executing precompute's evidence
    own_dir = raw / "runs" / first["run_id"]
    assert first["evidence_bytes"] > h._bytes(own_dir) and again["evidence_bytes"] == h._bytes(
        raw / "runs" / again["run_id"]
    )
    assert first["record"]["path"].startswith("seeded_roots/r-apt-jac-0/")
    root_id = json.loads((raw / first["record"]["path"]).read_text())["candidate_id"]
    for slot in (s for s in slots if s.kind == "run"):
        (row,) = ledger.attempts(slot.key)
        path = raw / row["record"]["path"]
        record = RunRecordV2.model_validate_json(path.read_bytes())
        assert record.track == "R" and record.cell == slot.cell
        shared = [c for c in record.candidates if c.shared_root]
        assert [str(c.candidate_id) for c in shared] == [root_id]
        assert sorted(record.replays, key=int) == [
            "11",
            "22",
            "33",
        ]  # Track R carries no held-out seed
        assert recompute(record, final=True) == []
        served = path.parent / "candidates" / root_id
        assert (served / "spec.json").is_file() and (served / "job").is_symlink()
        assert (served / "job").resolve() == (
            raw / first["record"]["path"]
        ).parent.resolve() / "candidates" / root_id / "job"
        sidecar = json.loads(path.with_name("sidecar.json").read_text())
        assert sidecar["seeded_root"] == root_id and sidecar["vision"] is (slot.cell == "MA")
        # the root's job is the precompute's: no run counts it
        assert len(row["job_seconds"]) == record.budget.executions + 3
    (bk1,) = ledger.attempts("S1/R00-x/B-k1")
    derived = DerivedRecordV2.model_validate_json((raw / bk1["record"]["path"]).read_bytes())
    parent = RunRecordV2.model_validate_json(
        (raw / ledger.attempts("S1/R00-x/B3")[0]["record"]["path"]).read_bytes()
    )
    assert derived.arm == "B-k1" and derived.parent_run_id == parent.run_id
    assert recompute_derived(derived, parent) == [] and sorted(derived.replays) == [
        "11",
        "22",
        "33",
    ]
    assert bk1["record"]["path"].startswith(f"runs/{bk1['run_id']}/")  # its own slot's directory
    assert bk1["executions"] == 0 and len(bk1["job_seconds"]) == 3
    assert bk1["replay_shared_s"] == [FakeExecutor.SHARED_S] and bk1["in_loop_wall_s"] is None


def test_ma_1shot_replays_from_the_completed_ma_run(tmp_path: Path) -> None:
    config, tasks, _ = _campaign(tmp_path, ["MA"])
    config, tasks, slots = _schedule(tmp_path, [("G00-x", "G", ["MA"])], list(tasks.tasks))
    raw = tmp_path / "raw"
    assert [s.arm for s in slots if s.kind == "derived"] == ["MA-1shot"]
    _, code, ledger = _go(config, slots, _runners(config, tasks, raw), raw)
    (row,) = ledger.attempts("S1/G00-x/MA-1shot")
    derived = DerivedRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes())
    parent = RunRecordV2.model_validate_json(
        (raw / ledger.attempts("S1/G00-x/MA")[0]["record"]["path"]).read_bytes()
    )
    assert code == 0 and recompute_derived(derived, parent) == []
    assert (raw / row["record"]["path"]).name == "derived_MA-1shot.json"


def test_a_track_r_run_without_its_stored_root_stops_the_campaign(tmp_path: Path) -> None:
    config, tasks, slots = _schedule(tmp_path, [("R00-x", "R", ["MA"])], [_track_r_task(tmp_path)])
    raw = tmp_path / "raw"
    summary, code, _ = _go(
        config, [s for s in slots if s.kind == "run"], _runners(config, tasks, raw), raw
    )
    assert code == 3 and "not in the store" in summary["attention"]


def test_a_derived_arm_without_its_parents_record_stops_the_campaign(tmp_path: Path) -> None:
    config, tasks, _ = _campaign(tmp_path, ["MA"])
    config, tasks, slots = _schedule(tmp_path, [("G00-x", "G", ["MA"])], list(tasks.tasks))
    raw = tmp_path / "raw"
    summary, code, _ = _go(
        config, [s for s in slots if s.kind == "derived"], _runners(config, tasks, raw), raw
    )
    assert code == 3 and "no completed attempt" in summary["attention"]


def test_the_worker_has_a_runner_for_every_slot(
    tmp_path: Path,
) -> None:
    task_g = _campaign(tmp_path, ["MA"])[1].tasks[0]
    config, tasks, slots = _schedule(
        tmp_path,
        [
            ("G00-x", "G", ["MA", "MA-static", "MA-verdict", "S*", "S*-struct"]),
            ("R00-x", "R", ["MA", "MA-static", "MA-verdict", "A", "B3", "S*", "S*-struct"]),
        ],
        [task_g, _track_r_task(tmp_path)],
    )
    runners = worker_runners(config, tasks, REPO, tmp_path / "raw")
    missing = sorted({f"{s.kind}:{s.arm or s.cell}" for s in slots if runners.for_slot(s) is None})
    assert missing == []


# --- S*, S*-struct and the prevalence arm -------------------------------------------------------------------------
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class ScriptedSingle:
    """A scripted S* that reads candidate ids from its tool results: on Track G a root with the cart carved, on Track R
    the seeded root's carve; then the job and the final."""

    def __init__(self, track: str) -> None:
        self.track, self.n, self.last = track, 0, ""

    def __call__(self, request: dict[str, Any]) -> TurnResponse:
        message = request["messages"][-1]
        found = UUID_RE.findall(json.dumps(message["content"])) if message["role"] == "user" else []
        self.last = found[0] if found else self.last
        carved = BASE.model_dump(mode="json")
        carved["objects"]["cart_01"]["nav"]["role"] = "obstacle_carving"
        plan = (
            [("validate_patch", {"scene": carved})]
            if self.track == "G"
            else [
                ("list_candidates", {}),
                (
                    "validate_patch",
                    {"parent_id": "", "ops": CARVE, "declared_events": ["NAV_ROLE_CHANGED"]},
                ),
            ]
        )
        plan += [("submit_job", {"candidate_id": ""}), ("submit_final", {"candidate_id": ""})]
        name, args = plan[min(self.n, len(plan) - 1)]
        self.n += 1
        args = {k: (self.last if v == "" else v) for k, v in args.items()}
        return TurnResponse(
            content=[{"type": "tool_use", "id": f"t{self.n}", "name": name, "input": args}],
            input_tokens_total=2_000,
            usd=Decimal("0.001"),
            stop_reason="tool_use",
        )


def _turns(script: Any) -> Any:
    """``locked_turn_model``'s stand-in: the script's turns, each logged through the sink as the provider logs it."""

    def factory(cell: str, *, sink: Any = None, io_sink: Any = None) -> Any:
        model, seq = script(), iter(range(10_000))

        def call(request: dict[str, Any]) -> TurnResponse:
            response = model(request)
            sink(
                _Logged(
                    {
                        "seq": next(seq),
                        "role": cell,
                        "model_id": "claude-haiku-5-5",
                        "outcome": "ok",
                        "attempts": 1,
                        "usd": str(response.usd),
                        "served_model": "claude-haiku-5-5",
                    }
                )
            )
            return response

        return call

    return factory


@pytest.mark.parametrize(
    ("track", "cell"), [("G", "S*"), ("G", "S*-struct"), ("R", "S*"), ("R", "S*-struct")]
)
def test_the_single_agents_run_on_both_tracks_with_a_final_record(
    tmp_path: Path, track: str, cell: str
) -> None:
    task = _campaign(tmp_path, ["MA"])[1].tasks[0] if track == "G" else _track_r_task(tmp_path)
    blocks = [(f"{track}00-x", track, [cell])]
    config, tasks, slots = _schedule(tmp_path, blocks, [task])
    raw = tmp_path / "raw"
    script = (lambda: ScriptedSingle(track)) if cell == "S*" else ScriptedStruct
    seams: dict[str, Any] = {"turn_model": _turns(script), "executor": FakeExecutor}
    runners = CampaignRunners(
        by_kind={"precompute": precompute_runner(config, tasks, REPO, raw, **seams)},
        by_cell={cell: single_agent_runner(config, tasks, REPO, raw, **seams)},
    )
    summary, code, ledger = _go(config, [s for s in slots if s.kind != "derived"], runners, raw)
    assert code == 0, summary
    (row,) = ledger.attempts(f"S1/{track}00-x/{cell}")
    record = RunRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes())
    assert record.cell == cell and record.track == track and record.final_id is not None
    assert record.protected_ids is not None  # IDR is computed from the record alone
    assert (
        record.masking_events is not None
    )  # H-R and H-N read them (an empty list: nothing masked)
    assert recompute(record, final=True, heldout=False) == []
    assert row["model_calls"] == len(record.calls) > 0 and row["in_loop_wall_s"] is not None
    if track == "R":
        assert [c.shared_root for c in record.candidates].count(True) == 1
    sidecar = json.loads((raw / row["record"]["path"]).with_name("sidecar.json").read_text())
    assert sidecar["vision"] is True
    assert (raw / row["record"]["path"]).with_name("masking_events.jsonl").is_file()


def test_a_prevalence_prompt_is_one_ma_static_root_one_execution_and_three_replays(
    tmp_path: Path,
) -> None:
    task_g = _campaign(tmp_path, ["MA"])[1].tasks[0]
    task_p = task_g.model_copy(update={"task_id": "p-apt-jac-0", "track": "P"})
    config, tasks, slots = _schedule(tmp_path, [("P00-x", "P", [])], [task_p])
    assert [s.kind for s in slots] == ["prevalence"]
    raw = tmp_path / "raw"
    model = ScriptedModel()
    runners = CampaignRunners(
        by_kind={
            "prevalence": prevalence_runner(
                config, tasks, REPO, raw, model_call=_model(model), executor=FakeExecutor
            )
        }
    )
    _, code, ledger = _go(config, slots, runners, raw)
    (row,) = ledger.attempts(slots[0].key)
    record = RunRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes())
    assert code == 0 and row["executions"] == 1 and len(row["job_seconds"]) == 4
    assert record.cell == "MA-static" and record.track == "G" and record.task_id == "p-apt-jac-0"
    assert len(record.candidates) == 1 and record.selected_id == record.candidates[0].candidate_id
    # the record itself says it is the prevalence arm's (analysis reads records, not the ledger)
    assert (record.selection_rule, record.stop_reason) == (
        PREVALENCE_SELECTION_RULE,
        PREVALENCE_STOP_REASON,
    )
    assert record.arm == "prevalence"
    assert record.protected_ids is not None
    assert sorted(record.replays, key=int) == ["11", "22", "33"]
    assert recompute(record, final=True, heldout=False) == []
    # the planner, once: no critic, no ranker
    assert [c["role"] for c in record.calls] == ["planner"] and row["model_calls"] == 1
    sidecar = json.loads((raw / row["record"]["path"]).with_name("sidecar.json").read_text())
    assert sidecar["arm"] == "prevalence"


class RejectedRoots(ScriptedModel):
    """MA-static's planner, whose first ``refused`` proposals name an asset the catalogue lacks (the validator refuses
    them at plan time, as smoke 3's pre-check refused a fridge off its wall) or, at the indices in ``garbled``, hold
    no scene at all; it keeps what each proposal was shown."""

    def __init__(self, refused: int, garbled: tuple[int, ...] = ()) -> None:
        super().__init__()
        self.refused, self.garbled, self.shown = refused, garbled, []

    def __call__(self, call: Any) -> tuple[str, Cost]:
        text, cost = super().__call__(call)
        if call.role != "planner":
            return text, cost
        self.shown.append(next((b for b in self._blocks(call) if "refused_proposals" in b), None))
        if len(self.shown) > self.refused:
            return text, cost
        if len(self.shown) - 1 in self.garbled:
            return "the scene follows: {not json", cost
        draft = json.loads(text)
        draft["scene"]["objects"]["table_01"]["asset_id"] = "no_such_asset"
        return json.dumps(draft), cost


def _prevalence(tmp_path: Path, model: ScriptedModel) -> tuple[dict[str, Any], RunRecordV2, int]:
    task_g = _campaign(tmp_path, ["MA"])[1].tasks[0]
    task_p = task_g.model_copy(update={"task_id": "p-apt-jac-0", "track": "P"})
    config, tasks, slots = _schedule(tmp_path, [("P00-x", "P", [])], [task_p])
    raw = tmp_path / "raw"
    runners = CampaignRunners(
        by_kind={
            "prevalence": prevalence_runner(
                config, tasks, REPO, raw, model_call=_model(model), executor=FakeExecutor
            )
        }
    )
    _, code, ledger = _go(config, slots, runners, raw)
    (row,) = ledger.attempts(slots[0].key)
    return row, RunRecordV2.model_validate_json((raw / row["record"]["path"]).read_bytes()), code


@pytest.mark.parametrize("refused", [0, 1, 2])
def test_a_prevalence_root_refused_at_plan_time_is_proposed_again_with_the_refusals(
    tmp_path: Path, refused: int
) -> None:
    model = RejectedRoots(refused)
    row, record, code = _prevalence(tmp_path, model)
    assert code == 0 and record.root_proposals == refused + 1 == row["model_calls"]
    assert len(record.rejections) == refused and len(record.candidates) == 1
    assert (
        record.candidates[0].exec_index == 0 and row["executions"] == 1
    )  # one execution, of the accepted root
    assert record.selected_id == record.candidates[0].candidate_id
    assert sorted(record.replays, key=int) == ["11", "22", "33"]
    # each re-proposal was shown every rejection so far (plan-time feedback), the first proposal none
    assert model.shown[0] is None
    assert [len(s["refused_proposals"]) for s in model.shown[1:]] == list(range(1, refused + 1))
    assert all(
        r["code"] == record.rejections[0].code.value
        for s in model.shown[1:]
        for r in s["refused_proposals"]
    )
    assert recompute(record, final=True, heldout=False) == []


def test_three_refused_prevalence_roots_leave_the_prompt_with_no_root_executed(
    tmp_path: Path,
) -> None:
    row, record, code = _prevalence(tmp_path, RejectedRoots(3))
    assert code == 0 and record.root_proposals == PREVALENCE_ROOT_PROPOSALS == 3
    assert len(record.rejections) == 3 and not record.candidates and record.selected_id is None
    assert row["executions"] == 0 and not record.replays
    assert recompute(record, final=True, heldout=False) == []
    # recompute: at most three proposals, and nothing executed before the accepted root
    doc = record.model_dump(mode="json")
    doc["rejections"] = doc["rejections"][:2]  # a proposal unaccounted for
    assert any("rejected proposals of 3" in p for p in recompute(RunRecordV2.model_validate(doc)))
    with pytest.raises(ValidationError):
        RunRecordV2.model_validate({**record.model_dump(mode="json"), "root_proposals": 4})


def test_a_prevalence_reply_with_no_scene_is_a_rejection_shown_to_the_next_proposal(
    tmp_path: Path,
) -> None:
    """The manager's ruling of 23 Oct: an unparseable reply is plan-time information like a schema rejection, so it
    costs a proposal and is shown to the next one with its parse error, within the same three proposals."""
    model = RejectedRoots(
        2, garbled=(0,)
    )  # no scene, then an unknown asset, then a root that passes
    row, record, code = _prevalence(tmp_path, model)
    assert code == 0 and record.root_proposals == 3 and row["executions"] == 1
    first, second = record.rejections
    assert (first.code.value, first.step) == ("SPEC_INVALID", "3")
    assert first.message.startswith("the reply held no scene: ") and "Error" in first.message
    assert second.code.value == "UNKNOWN_ASSET"
    assert (
        model.shown[1]["refused_proposals"][0]["message"] == first.message
    )  # shown as a validator code is
    assert [r["code"] for r in model.shown[2]["refused_proposals"]] == [
        "SPEC_INVALID",
        "UNKNOWN_ASSET",
    ]
    assert recompute(record, final=True, heldout=False) == []
    (tmp_path / "all").mkdir()
    _, none, _ = _prevalence(tmp_path / "all", RejectedRoots(3, garbled=(0, 1, 2)))
    assert none.root_proposals == 3 and len(none.rejections) == 3 and not none.candidates
    assert {r.code.value for r in none.rejections} == {"SPEC_INVALID"}
    assert recompute(none, final=True, heldout=False) == []


def test_recompute_refuses_an_execution_before_the_accepted_prevalence_root(
    tmp_path: Path,
) -> None:
    _, record, _ = _prevalence(tmp_path, RejectedRoots(1))
    assert recompute(record, final=True, heldout=False) == []
    early = record.model_dump(mode="json") | {
        "root_proposals": 1
    }  # its refused proposal unaccounted for
    assert any(
        "before the accepted root" in p for p in recompute(RunRecordV2.model_validate(early))
    )
    doc = record.model_dump(mode="json")
    doc["candidates"][0]["exec_index"] = 1
    assert any("not the run's first" in p for p in recompute(RunRecordV2.model_validate(doc)))


@pytest.mark.parametrize(("static_executions", "jobs"), [(7, 0), (3, 3)])
def test_c1_exec_matched_cuts_ma_at_the_blocks_ma_static_run(
    tmp_path: Path, static_executions: int, jobs: int
) -> None:
    """MA's record (7 executions) cut at MA-static's count from the same block: not truncated, the arm reuses MA's
    replays and runs no job; cut at 3, its selection changes and is replayed on the DVC seeds."""
    parent = ma_with_replays()
    task = _campaign(tmp_path, ["MA"])[1].tasks[0].model_copy(update={"task_id": parent.task_id})
    config, tasks, slots = _schedule(tmp_path, [("G00-x", "G", ["MA", "MA-static"])], [task])
    (c1,) = [s for s in slots if s.arm == C1_EXEC_MATCHED]
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", h.ledger_header(config, {}, slots))
    matched = static_of(parent, static_executions)
    for cell, record in (("MA", parent), ("MA-static", matched)):
        path = raw / "runs" / str(record.run_id) / "run_record.json"
        path.parent.mkdir(parents=True)
        path.write_bytes(record.canonical_json())
        ledger.append(
            {
                "type": "attempt",
                "slot": f"S1/G00-x/{cell}",
                "status": "completed",
                "record": {
                    "path": path.relative_to(raw).as_posix(),
                    "sha256": h.sha256_hex(path.read_bytes()),
                },
            }
        )
    runner = derived_runner(config, tasks, REPO, raw, executor=FakeExecutor)
    run_dir = raw / "runs" / "c1"
    run_dir.mkdir(parents=True)
    outcome = runner(c1, run_dir, UUID(int=9))
    derived = DerivedRecordV2.model_validate_json((raw / outcome.record).read_bytes())
    assert recompute_derived(derived, parent, matched) == []
    assert (
        derived.matched_run_id == matched.run_id and derived.matched_executions == static_executions
    )
    assert len(outcome.job_seconds) == jobs and len(derived.replays) == jobs
    assert derived.same_as_parent_selection is (jobs == 0)
    sidecar = json.loads((run_dir / "sidecar.json").read_text())
    assert sidecar["matched_run_id"] == str(matched.run_id)


def test_c1_exec_matched_without_the_blocks_ma_static_record_stops_the_campaign(
    tmp_path: Path,
) -> None:
    parent = ma_with_replays()
    task = _campaign(tmp_path, ["MA"])[1].tasks[0].model_copy(update={"task_id": parent.task_id})
    config, tasks, slots = _schedule(tmp_path, [("G00-x", "G", ["MA", "MA-static"])], [task])
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", h.ledger_header(config, {}, slots))
    path = raw / "runs" / "ma" / "run_record.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(parent.canonical_json())
    ledger.append(
        {
            "type": "attempt",
            "slot": "S1/G00-x/MA",
            "status": "completed",
            "record": {
                "path": "runs/ma/run_record.json",
                "sha256": h.sha256_hex(path.read_bytes()),
            },
        }
    )
    (c1,) = [s for s in slots if s.arm == C1_EXEC_MATCHED]
    with pytest.raises(h.Attention, match="MA-static has no completed attempt"):
        derived_runner(config, tasks, REPO, raw, executor=FakeExecutor)(c1, tmp_path, UUID(int=9))
