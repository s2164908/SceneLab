"""The Track R baselines A and Bx3 (``runs_v2.baselines``, ``runs_v2.chains``, ``runs_v2.track_r``; S3-B16), offline:
scripted models and the fake executor, no provider and no Unity."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.baselines import BChainRoles, ChainRunner, NamesRoles
from scenelab.runs_v2.caps import Budget, CellCaps, caps_for
from scenelab.runs_v2.ma_roles import MARoles, RoleCall
from scenelab.runs_v2.record import recompute, record_of
from scenelab.runs_v2.scheduler import Candidate, Cost
from scenelab.runs_v2.single_agent import critic_bundle
from scenelab.runs_v2.track_r import (
    SeededRootMismatch,
    load_seeded_root,
    precompute_seeded_root,
)
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_ma_roles import ScriptedModel
from tests.runs_v2.test_single_agent import FakeEvidence

BASE = SceneSpec.model_validate(
    load("scenes/apartment_canonical.json")
)  # the cart does not carve: stuck
CAT = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
GOAL = GoalSpec.model_validate(load("goals/apartment_canonical.json"))
TASK = "The Jackal carries a parcel to the kitchen."


def _seeded(ev: float = 1.0) -> SceneSpec:
    """The canonical apartment as a seeded root: the cart does not carve (stuck), and the exposure leaves the
    scripted refine step something to improve."""
    doc = BASE.model_dump(mode="json")
    doc["lighting"]["exposure"]["fixed_ev"] = ev
    return SceneSpec.model_validate(doc)


def _root() -> Candidate:
    spec = _seeded()
    cid = uuid.uuid4()
    return Candidate(cid, spec, spec.sha256(), cid, None, "root", 0, report=fake_report(spec, cid))


def _budget(cell: str, caps: CellCaps | None = None, clock: Any = None) -> Budget:
    ticks = count()
    return Budget(
        caps or caps_for(cell),  # type: ignore[arg-type]
        clock=clock or (lambda: float(next(ticks))),
    )


def _b3(model: Any, budget: Budget | None = None) -> tuple[ChainRunner, list[MARoles]]:
    budget = budget or _budget("B3")
    made: list[MARoles] = []

    def chain(k: int) -> BChainRoles:
        roles = MARoles(
            call=model,
            task_prompt=TASK,
            goal=GOAL,
            catalogue=CAT,
            cell="B3",
            budget=budget,
            evidence=FakeEvidence(),  # type: ignore[arg-type]
            vision=False,
        )
        made.append(roles)
        return BChainRoles(roles)

    runner = ChainRunner(
        cell="B3",
        chain_roles=chain,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )
    return runner, made


def _a(model: Any, budget: Budget | None = None) -> tuple[ChainRunner, list[NamesRoles]]:
    budget = budget or _budget("A")
    made: list[NamesRoles] = []

    def chain(k: int) -> NamesRoles:
        roles = NamesRoles(
            call=model,
            task_prompt=TASK,
            goal=GOAL,
            catalogue=CAT,
            cell="A",
            budget=budget,
            vision=False,
        )
        made.append(roles)
        return roles

    runner = ChainRunner(
        cell="A",
        chain_roles=chain,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )
    return runner, made


def _blocks(call: RoleCall) -> list[dict[str, Any]]:
    return [
        json.loads(b["text"])
        for b in call.blocks
        if b["type"] == "text" and b["text"].startswith("{")
    ]


# --- Bx3 ------------------------------------------------------------------------------------------------
def test_b3_runs_three_independent_chains_of_3_3_and_2_and_selects_the_best() -> None:
    model = ScriptedModel()
    runner, made = _b3(model)
    result = runner.run(seeded_root=_root())
    assert len(made) == 3 and len({id(r) for r in made}) == 3  # one context set per chain
    per_chain = {k: [c for c in result.candidates if c.chain == k] for k in (1, 2, 3)}
    assert [len(per_chain[k]) for k in (1, 2, 3)] == [3, 3, 2]
    assert result.budget.executions == 8 and result.budget.model_calls <= 18
    # each chain repairs from the root (a debug child), then refines; no chain reads another's findings
    for k, cands in per_chain.items():
        assert cands[0].parent_id == result.candidates[0].candidate_id and cands[0].kind == "debug"
        assert all(c.kind == "refine" for c in cands[1:])
        own = {result.candidates[0].candidate_id, *(c.candidate_id for c in cands)}
        assert set(made[k - 1].findings) <= own
    # the debug-descendant cap (2 per root) does not bind: three chains, three debug children of one root
    assert sum(1 for c in result.candidates if c.kind == "debug") == 3
    assert set(result.chain_selected) == {1, 2, 3}
    assert result.selected is not None and result.selected.chain in (1, 2, 3)
    assert {k: s["stop"] for k, s in result.chain_spend.items()} == {
        1: "chain cap",
        2: "chain cap",
        3: "chain cap",
    }
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    assert record.chain_selected["1"] == result.chain_selected[1]
    assert record.chain_spend["3"].executions == 2
    assert recompute(record) == []
    assert record.protected_ids is not None  # IDR from the record alone


def test_b3_critic_sees_values_but_no_frame() -> None:
    """Bx3's functional critic gets the gate values and the telemetry summary but no image, whatever the evidence
    serves (01's "no vision"; 04's "Static values only, no frames")."""
    cand = _root()
    blocks = critic_bundle(cand, "B3", evidence=FakeEvidence())  # type: ignore[arg-type]
    assert not any(b["type"] == "image" for b in blocks)
    texts = " ".join(b["text"] for b in blocks if b["type"] == "text")
    assert '"value": 7.4' in texts and "telemetry_summary" in texts and "Image:" not in texts
    ma = critic_bundle(cand, "MA", evidence=FakeEvidence())  # type: ignore[arg-type]
    assert any(b["type"] == "image" for b in ma)  # the same evidence does carry frames for MA


def test_a_refused_proposal_costs_a_call_not_an_execution_and_the_share_bounds_the_reask() -> None:
    """Chain 1 proposes only what the validator refuses: it spends its 6 calls and the 2 spare re-asking, and never
    executes; chain 2 then runs on its own share; nothing exceeds 18."""
    base = ScriptedModel()
    seen: list[str] = []

    def model(call: RoleCall) -> tuple[str, Cost]:
        if call.role == "evolution":
            parent = next(b for b in _blocks(call) if "parent_spec" in b)
            seen.append(json.dumps(_blocks(call)))
            if len([s for s in seen]) <= 7:  # chain 1's evolution calls: all refused
                return json.dumps(
                    {
                        "parent_id": parent["parent_id"],
                        "kind": parent["kind"],
                        "hypothesis": "h",
                        "ops": [{"op": "replace", "path": "/schema_version", "value": "9.9"}],
                    }
                ), Cost(calls=1, usd=Decimal("0.001"))
        return base(call)

    runner, _ = _b3(model)
    result = runner.run(seeded_root=_root())
    spend = result.chain_spend
    assert spend[1]["executions"] == 0 and spend[1]["model_calls"] == 8  # 6 + the 2 spare
    assert spend[1]["stop"] == "call share"
    assert "refused_proposals" in seen[1]  # the re-ask shows the refusal
    assert (
        result.chain_selected[1] == result.candidates[0].candidate_id
    )  # nothing executed: the root
    assert spend[2]["executions"] == 3
    assert result.budget.model_calls <= 18 and len(result.rejections) == 7
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    assert recompute(record) == []


def test_a_run_level_cap_cuts_only_the_later_chains() -> None:
    """The wall binds during chain 2: chain 1 is whole, chain 3 never starts, and the selection is among the chains
    that ran."""
    ticks = count()
    calls: list[float] = []

    def clock() -> float:
        t = float(next(ticks))
        calls.append(t)
        return t

    caps = caps_for("B3")
    budget = Budget(caps, clock=clock)
    runner, _ = _b3(ScriptedModel(), budget)
    # bind the wall once chain 1 is done: every clock read is one tick
    runner.budget.caps = CellCaps(**{**vars(caps), "in_loop_wall_s": 14.0})
    result = runner.run(seeded_root=_root())
    assert result.chain_spend[1]["executions"] == 3
    assert result.binding_cap == "wall" and 3 not in result.chain_spend
    assert result.stop_reason == "cap: wall"
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    assert recompute(record) == []


# --- A --------------------------------------------------------------------------------------------------
def test_a_sees_only_the_failed_gate_names_and_its_own_attempts() -> None:
    model = ScriptedModel()
    runner, made = _a(model)
    result = runner.run(seeded_root=_root())
    evo = [c for c in model.calls if c.role == "evolution"]
    assert [c.role for c in model.calls] == ["evolution"]  # no critic in A
    blocks = _blocks(evo[0])
    shown = next(b for b in blocks if "failed_gates" in b)
    assert shown["failed_gates"] == {
        "built": True,
        "compile_errors": [],
        "failed_gate_names": ["H.dyn_stuck"],
    }
    assert shown["live_findings"] == [] and shown["earlier_attempts"] == []
    assert not any(b["type"] == "image" for b in evo[0].blocks)
    for b in blocks:
        assert "gate_report" not in b and "telemetry_summary" not in b
    text = json.dumps([b for b in blocks if "pointer_allowlist" not in b])
    for leaked in ("7.4", "6.2", "/objects/cart_01/motion", "frame:", "t_first_s", "uncited guess"):
        assert leaked not in text, leaked
    # A stops at its first visible-valid candidate and selects it
    assert result.budget.executions == 1 and result.chain_spend[1]["stop"] == "visible-valid"
    assert result.selected is not None and result.selected.chain == 1 and result.selected.eligible()
    assert made[0].attempts[0]["result"]["failed_gate_names"] == []
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    assert record.chain_selected == {} and recompute(record) == []


def test_a_executes_at_most_three_and_keeps_its_last_candidate_when_none_is_valid() -> None:
    """A's debugger never fixes the cart (it only touches the exposure): 3 executions, then its last candidate."""

    def model(call: RoleCall) -> tuple[str, Cost]:
        parent = next(b for b in _blocks(call) if "parent_spec" in b)
        ev = parent["parent_spec"]["lighting"]["exposure"]["fixed_ev"]
        return json.dumps(
            {
                "parent_id": parent["parent_id"],
                "kind": parent["kind"],
                "hypothesis": "h",
                "ops": [
                    {"op": "replace", "path": "/lighting/exposure/fixed_ev", "value": ev + 0.5}
                ],
                "declared_events": ["LIGHT_CHANGED"],
            }
        ), Cost(calls=1)

    runner, made = _a(model)
    result = runner.run(seeded_root=_root())
    chain = [c for c in result.candidates if c.chain == 1]
    assert len(chain) == 3 and all(c.kind == "debug" for c in chain)  # no debug-descendant cap
    assert result.chain_spend[1]["stop"] == "chain cap" and result.budget.model_calls == 3
    assert result.selected is chain[-1]
    assert result.selection_rule == "last candidate (none visible-valid)"
    # each step was shown its earlier attempts with the names they produced
    assert [a["result"]["failed_gate_names"] for a in made[0].attempts] == [["H.dyn_stuck"]] * 3
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    assert recompute(record) == []


def test_a_refused_proposal_reaches_a_as_its_earlier_attempt() -> None:
    answers = iter(
        [
            [{"op": "replace", "path": "/schema_version", "value": "9.9"}],
            [{"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}],
        ]
    )
    shown: list[list[dict[str, Any]]] = []

    def model(call: RoleCall) -> tuple[str, Cost]:
        blocks = _blocks(call)
        parent = next(b for b in blocks if "parent_spec" in b)
        shown.append(next(b for b in blocks if "failed_gates" in b)["earlier_attempts"])
        return json.dumps(
            {
                "parent_id": parent["parent_id"],
                "kind": parent["kind"],
                "hypothesis": "h",
                "ops": next(answers),
            }
        ), Cost(calls=1)

    runner, _ = _a(model)
    result = runner.run(seeded_root=_root())
    assert result.budget.executions == 1 and result.budget.model_calls == 2
    assert shown[0] == [] and "refused" in shown[1][0] and shown[1][0]["refused"]["code"]
    assert len(result.rejections) == 1


# --- the record's recompute ----------------------------------------------------------------------------
def test_recompute_catches_a_candidate_outside_its_chain_and_a_wrong_representative() -> None:
    runner, _ = _b3(ScriptedModel())
    result = runner.run(seeded_root=_root())
    record = record_of(result, run_id=uuid.uuid4(), track="R", task_id="dev-d6")
    chain2 = [c for c in record.candidates if c.chain == 2]
    bad = record.model_copy(
        update={
            "candidates": [
                c.model_copy(update={"chain": 1}) if c.candidate_id == chain2[1].candidate_id else c
                for c in record.candidates
            ]
        }
    )
    assert any("outside chain" in p for p in recompute(bad))
    other = record.model_copy(
        update={"chain_selected": {**record.chain_selected, "1": chain2[0].candidate_id}}
    )
    assert any("chain 1's representative" in p for p in recompute(other))


# --- the shared seeded root ----------------------------------------------------------------------------
def test_the_seeded_root_is_executed_once_per_task_and_refused_for_another_template(
    tmp_path: Path,
) -> None:
    runs: list[uuid.UUID] = []

    def execute(spec: SceneSpec, cid: uuid.UUID) -> Any:
        runs.append(cid)
        return fake_report(spec, cid)

    first, executed = precompute_seeded_root(
        tmp_path, "dev-d6", BASE, execute, template_sha256="a" * 64
    )
    again, executed_again = precompute_seeded_root(
        tmp_path, "dev-d6", BASE, execute, template_sha256="a" * 64
    )
    assert executed and not executed_again and len(runs) == 1
    assert (
        again.candidate_id == first.candidate_id and again.shared_root and again.exec_index is None
    )
    assert again.report == first.report
    with pytest.raises(SeededRootMismatch):
        load_seeded_root(tmp_path, "dev-d6", BASE, template_sha256="b" * 64)
    # another task's spec has its own entry
    other = BASE.model_copy(update={"seed": BASE.seed + 1})
    assert load_seeded_root(tmp_path, "dev-d6", other, template_sha256="a" * 64) is None
