"""S3-B14 (deterministic core): rounds, parents, debug and refine children, the debug cap, the stop
rule, selection on any cap and KD7 caps, with fake roles and a fake executor (no model, no Unity)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from itertools import count

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.scheduler import Candidate, RunScheduler
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import FakeRoles, fake_report

BASE = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
CAT = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
GOAL = GoalSpec.model_validate(load("goals/apartment_canonical.json"))


def scheduler(
    cell: str = "MA", *, worker_s: float = 120.0, timeout: float = 230.0, **roles_kw: object
) -> RunScheduler:
    ticks = count()
    budget = Budget(caps_for(cell, job_timeout_s=timeout), clock=lambda: float(next(ticks)))  # type: ignore[arg-type]
    return RunScheduler(
        cell=cell,  # type: ignore[arg-type]
        roles=FakeRoles(BASE, **roles_kw),  # type: ignore[arg-type]
        execute=lambda spec, cid: fake_report(spec, cid, worker_s=worker_s),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )


def test_a_track_g_run_repairs_the_dynamic_failure_and_selects_it() -> None:
    s = scheduler("MA")
    result = s.run()
    roots = [c for c in result.candidates if c.kind == "root"]
    assert len(roots) == 3 and all(c.executed for c in roots)
    # Every root fails the dynamic gate, so round 1's children are debug children.
    first = [c for c in result.candidates if c.round == 1]
    assert first and {c.kind for c in first} == {"debug"}
    assert result.selected is not None and result.selected.eligible()
    assert result.selected.spec.objects["cart_01"].nav.role == "obstacle_carving"
    assert result.selection_rule == "ranker winner among visible-valid"
    assert s.budget.executions <= 8
    assert result.stop_reason in (
        "visible-valid and no higher Q_det in the last round",
        "cap: executions",
        "cap: worker_seconds",
    )


def test_two_debug_descendants_per_root() -> None:
    s = scheduler("MA")
    result = s.run()
    per_root: dict[uuid.UUID, int] = {}
    for c in result.candidates:
        if c.kind == "debug":
            per_root[c.root_id] = per_root.get(c.root_id, 0) + 1
    assert per_root and max(per_root.values()) <= 2


def test_ma_static_cannot_see_the_failure() -> None:
    """The evidence ladder in one run: MA-static sees every root as visible-valid, refines without
    ever debugging, and selects a candidate that fails the dynamic gate DVC needs."""
    result = scheduler("MA-static").run()
    assert {c.kind for c in result.candidates} <= {"root", "refine"}
    assert result.selected is not None and result.selected.eligible()
    assert result.selected.report is not None and not result.selected.report.dvc_valid()


def test_executions_cap() -> None:
    result = scheduler("MA").run(max_rounds=50)
    assert result.budget.executions <= 8


def test_worker_seconds_bind_before_executions_when_jobs_are_slow() -> None:
    """A 230 s timeout reserves 245 s per job and caps the in-loop work at 8 x 245 = 1,960 s.  A job
    is admitted while a whole reservation still fits: after four 400 s jobs (1,600 s) a fifth fits
    (1,845 s), a sixth does not."""
    result = scheduler("MA", worker_s=400.0).run()
    assert result.binding_cap == "worker_seconds"
    assert result.budget.executions == 5
    assert result.selected is not None  # a capped run keeps its best candidate


def test_model_call_cap_binds_for_a() -> None:
    s = scheduler("A")
    assert s.budget.caps.model_calls == 8 and s.budget.caps.in_loop_executions == 3
    result = s.run()
    assert result.budget.executions <= 3
    assert result.binding_cap in ("executions", "model_calls")


def test_rejected_proposals_are_counted_and_never_executed() -> None:
    """Refine children that repeat their parent are REPEATs: denied, counted, not executed."""
    result = scheduler("MA-static", repeat_refine=True).run()
    assert result.rejections and {r.code.value for r in result.rejections} == {"REPEAT"}
    assert all(c.executed for c in result.candidates)


def test_track_r_shared_root_is_uncounted() -> None:
    seeded = BASE
    cid = uuid.uuid4()
    root = Candidate(
        cid, seeded, seeded.sha256(), cid, None, "root", 0, report=fake_report(seeded, cid)
    )
    s = scheduler("MA")
    result = s.run(seeded_root=root)
    assert result.candidates[0].shared_root
    executed_in_loop = sum(1 for c in result.candidates if c.executed and not c.shared_root)
    assert s.budget.executions == executed_in_loop
    assert result.selected is not None and result.selected is not result.candidates[0]


def test_caps_follow_kd7() -> None:
    caps = caps_for("MA", job_timeout_s=230.0)
    assert caps.worker_seconds == pytest.approx(2695.0)  # 06 §3: 11 x (230 + 15)
    assert caps.in_loop_wall_s == 100 * 60
    assert caps_for("MA", slowest_p99_s=7200.0).in_loop_wall_s == pytest.approx(8280.0)
    assert caps_for("S*").turns == 60 and caps_for("S*").model_calls is None
    assert caps_for("B3").model_calls == 18
    assert caps.usd == Decimal("10")


def test_every_round_is_critiqued_before_it_is_extended() -> None:
    """03 §9.1: execute, verify, critique, rank, then children; round 0 included."""
    s = scheduler("MA")
    s.run()
    calls = s.roles.calls  # type: ignore[attr-defined]
    assert calls[0] == "roots" and calls[1] == "critique"
    first_child = next(i for i, c in enumerate(calls) if c in ("debug", "refine"))
    assert "critique" in calls[:first_child]
