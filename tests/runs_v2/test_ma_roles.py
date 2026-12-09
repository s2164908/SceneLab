"""S3-B14: the MA roles behind the scheduler, with a scripted model (no provider, no Unity): BTL,
critique to ledger findings (evidence-less findings demoted), stale findings withheld from
evolution, the model-call cap, malformed replies, and the v2 prompts."""

from __future__ import annotations

import base64
import json
import re
import uuid
from decimal import Decimal
from itertools import count
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.goal import CAMERAS_OF_FAMILY, GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import prompts_dir
from scenelab.runs_v2.btl import Judgement, both_orders, fit, order, plan_pairs
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import (
    SCENE_SCHEMA,
    STRATEGIES,
    MARoles,
    RoleCall,
    load_prompt,
    metric_vector,
    system_text,
)
from scenelab.runs_v2.scheduler import Candidate, Cost, RunScheduler
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_single_agent import FakeEvidence

BASE = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
CAT = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
GOAL = GoalSpec.model_validate(load("goals/apartment_canonical.json"))
PLANNER_BY_DIGEST = {load_prompt(f"planner_{s}")[1]: s for s in ("motif", "constraint", "coverage")}
PROMPTS = (
    "planner_motif",
    "planner_constraint",
    "planner_coverage",
    "functional_critic",
    "vision_critic",
    "evolution",
    "ranker",
    "goal_compiler",
)


# --- BTL ---------------------------------------------------------------------------------------------
def test_btl_orders_a_consistent_tournament() -> None:
    js = [
        Judgement("a", "b", "first"),
        Judgement("b", "a", "second"),
        Judgement("b", "c", "first"),
        Judgement("c", "b", "second"),
        Judgement("a", "c", "first"),
    ]
    assert order(["c", "b", "a"], js) == ["a", "b", "c"]
    s = fit(["a", "b", "c"], js)
    assert s["a"] > s["b"] > s["c"] and all(v > 0 for v in s.values())


def test_btl_position_bias_cancels_and_ties_keep_order() -> None:
    # A judge that always prefers the first shown: both orders give one win each, so a tie.
    js = [Judgement("x", "y", "first"), Judgement("y", "x", "first")]
    assert order(["y", "x"], js) == ["y", "x"]
    s = fit(["x", "y"], js)
    assert s["x"] == pytest.approx(s["y"])


def test_btl_stays_finite_for_a_clean_sweep() -> None:
    s = fit(["a", "b"], [Judgement("a", "b", "first"), Judgement("b", "a", "second")] * 5)
    assert 1 < s["a"] < 100 and s["b"] == pytest.approx(1 / s["a"])


def test_pair_planning() -> None:
    pairs = plan_pairs(["r1", "r2", "c1"], set(), 2)
    assert pairs == [("r2", "c1"), ("r1", "c1")]  # newest candidates first
    assert both_orders(pairs)[:2] == [("r2", "c1"), ("c1", "r2")]
    assert plan_pairs(["r1", "r2"], {frozenset(("r1", "r2"))}, 3) == []


# --- prompts ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", PROMPTS)
def test_v2_prompts_load_and_carry_no_defect_constants(name: str) -> None:
    text, digest = load_prompt(name)
    assert digest == load_prompt(name)[1] and "JSON" in text
    assert not re.search(r"\bD\d{1,2}[ab]?\b|\bR\d{2}\b|defect|seeded", text, re.IGNORECASE)
    assert not re.search(r"\d+\.\d+\s*(m|deg|°)", text)  # no thresholds or target values


# --- a scripted MA -------------------------------------------------------------------------------------
class ScriptedModel:
    """Plays every MA role.  Planners return the canonical apartment at three exposures; the
    functional critic reports the stuck robot with evidence (and one claim without); evolution
    makes the cart carve when debugging and halves the exposure when refining; the ranker prefers
    the smaller exposure."""

    def __init__(self, *, bad_planner: bool = False) -> None:
        self.calls: list[RoleCall] = []
        self.bad_planner = bad_planner
        self.evolution_inputs: list[dict[str, Any]] = []

    def _blocks(self, call: RoleCall) -> list[dict[str, Any]]:
        out = []
        for b in call.blocks:
            if b["type"] == "text" and b["text"].startswith("{"):
                out.append(json.loads(b["text"]))
        return out

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        self.calls.append(call)
        cost = Cost(calls=1, usd=Decimal("0.001"))
        blocks = self._blocks(call)
        if call.role == "planner":
            if self.bad_planner:
                return "not json", cost
            strategy = PLANNER_BY_DIGEST[call.prompt_sha256]
            scene = BASE.model_dump(mode="json")
            scene["lighting"]["exposure"]["fixed_ev"] = {
                "motif": 1.5,
                "constraint": 1.0,
                "coverage": 2.0,
            }[strategy]
            return json.dumps({"strategy": strategy, "rationale": "r", "scene": scene}), cost
        if call.role == "functional_critic":
            info = next(b for b in blocks if "gate_report" in b)
            failed = [
                g["gate"]
                for g in info["gate_report"]["gates"]
                if g["hard"] and g["passed"] is False
            ]
            findings = []
            if "H.dyn_stuck" in failed:
                findings.append(
                    {
                        "finding_id": "f1",
                        "gate": "H.dyn_stuck",
                        "claim": "the cart parks across the hall",
                        "severity": "blocking",
                        "evidence_ids": ["gate:H.dyn_stuck"],
                        "pointer_hints": ["/objects/cart_01/nav/role"],
                        "t_first_s": 6.2,
                        "depends_on": ["/objects/cart_01/nav"],
                    }
                )
                findings.append(
                    {
                        "finding_id": "f2",
                        "gate": "H.dyn_stuck",
                        "claim": "uncited guess",
                        "severity": "blocking",
                        "depends_on": ["/robots/jackal_0"],
                    }
                )
            return json.dumps(
                {
                    "candidate_id": info["candidate_id"],
                    "findings": findings,
                    "evidence_sufficiency": "sufficient",
                }
            ), cost
        if call.role == "vision_critic":
            cid = next(b["candidate_id"] for b in blocks if "candidate_id" in b)
            return json.dumps(
                {"candidate_id": cid, "findings": [], "evidence_sufficiency": "sufficient"}
            ), cost
        if call.role == "evolution":
            parent = next(b for b in blocks if "parent_spec" in b)
            live = next(b for b in blocks if "live_findings" in b)["live_findings"]
            allow = next(b for b in blocks if "pointer_allowlist" in b)["pointer_allowlist"]
            self.evolution_inputs.append(
                {
                    "parent": parent["parent_id"],
                    "kind": parent["kind"],
                    "live": [f["finding_id"] for f in live],
                    "claims": [f.get("claim") for f in live],
                    "allowlist": allow,
                }
            )
            if parent["kind"] == "debug":
                ops = [
                    {
                        "op": "replace",
                        "path": "/objects/cart_01/nav/role",
                        "value": "obstacle_carving",
                    }
                ]
                events = ["NAV_ROLE_CHANGED"]
            else:
                ev = parent["parent_spec"]["lighting"]["exposure"]["fixed_ev"]
                ops = [
                    {
                        "op": "replace",
                        "path": "/lighting/exposure/fixed_ev",
                        "value": round(ev / 2, 3),
                    }
                ]
                events = ["LIGHT_CHANGED"]
            return json.dumps(
                {
                    "parent_id": parent["parent_id"],
                    "kind": parent["kind"],
                    "hypothesis": "h",
                    "ops": ops,
                    "declared_events": events,
                }
            ), cost
        if call.role == "ranker":
            return json.dumps({"winner": "first", "reason": "shown first"}), cost
        raise AssertionError(call.role)


def run(model: ScriptedModel, cell: str = "MA") -> tuple[RunScheduler, Any]:
    ticks = count()
    budget = Budget(caps_for(cell), clock=lambda: float(next(ticks)))  # type: ignore[arg-type]
    roles = MARoles(
        call=model,
        task_prompt="The Jackal carries a parcel to the kitchen.",
        goal=GOAL,
        catalogue=CAT,
        cell=cell,
        budget=budget,
        evidence=FakeEvidence(),
    )  # type: ignore[arg-type]
    s = RunScheduler(
        cell=cell,
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )  # type: ignore[arg-type]
    return s, s.run()


def test_an_ma_run_with_scripted_roles_repairs_and_selects() -> None:
    model = ScriptedModel()
    s, result = run(model)
    roles: MARoles = s.roles  # type: ignore[assignment]
    assert (
        result.selected is not None
        and result.selected.spec.objects["cart_01"].nav.role == "obstacle_carving"
    )
    assert s.budget.model_calls <= 45
    # The critics' findings reached the ledger; the uncited one was demoted to advisory.
    severities = {
        f.finding_id.split("-")[-1]: f.severity for fs in roles.findings.values() for f in fs
    }
    assert severities["f1"] == "blocking" and severities["f2"] == "advisory"
    # Each role saw only its own prompt (separate contexts): every call names its role prompt.
    assert {c.role for c in model.calls} == {
        "planner",
        "functional_critic",
        "vision_critic",
        "evolution",
        "ranker",
    }


def test_the_shared_preamble_explains_every_obligation_kind() -> None:
    """Dev runs 7b and 9: roles saw ``{"id": "OB-MOVE", ...}`` with no meaning and planned movers
    that never met the robot's corridor.  Every cell reads one constant-free sentence per kind."""
    import typing

    from scenelab.contracts.v2 import goal

    union = typing.get_args(goal.Obligation)[0]
    kinds = {typing.get_args(c.model_fields["id"].annotation)[0] for c in typing.get_args(union)}
    assert len(kinds) == 5
    shared = (prompts_dir() / "v2" / "_shared.md").read_text(encoding="utf-8")
    assert kinds == set(re.findall(r"OB-[A-Z]+", shared))
    # Dev runs 7b, 9 and 11: five of nine planner roots named a zone after its room.
    assert "shares one namespace" in " ".join(shared.split())


def _schema_after(system: str, heading: str) -> dict[str, Any]:
    tail = system.split(heading, 1)[1]
    return json.loads(tail.split("\nJSON schema of", 1)[0])


def test_planners_and_evolution_are_shown_scene_spec_v2s_schema() -> None:
    """03 §6 role table: planners write a SceneSpec v2 from the motif schemas, evolution writes values
    the schema bounds.  Both are shown SceneSpec v2's schema (dev run r4: planners shown only
    ``scene: object`` wrote scenes the validator refused); the other roles are not."""
    model = ScriptedModel()
    run(model)
    scene = SceneSpec.model_json_schema()
    planners = [c for c in model.calls if c.role == "planner"]
    assert len(planners) == 3
    for call in planners:
        told = _schema_after(call.system, "JSON schema of the reply:\n")
        assert told["properties"]["scene"] == {"$ref": "#/$defs/SceneSpec"}
        assert {"RowMotif", "AgainstWallMotif", "TileGridMotif"} <= set(told["$defs"])
    evolution = [c for c in model.calls if c.role == "evolution"]
    assert evolution
    for call in evolution:
        heading = "JSON schema of a scene (SceneSpec v2); every value a patch writes must fit it:\n"
        assert json.loads(call.system.split(heading, 1)[1]) == scene
    others = [c for c in model.calls if c.role not in ("planner", "evolution")]
    assert others and not any("SceneSpec v2); every value" in c.system for c in others)
    assert not any('"$defs/SceneSpec"' in c.system for c in others)


def test_a_planner_scene_the_schema_refuses_is_a_typed_rejection() -> None:
    """FM4's spec-invalid rate counts refused roots: a scene that fails SceneSpec v2 reaches the
    shared validator and comes back ``SPEC_INVALID`` naming the field, not a role failure."""
    scripted = ScriptedModel()

    def model(call: RoleCall) -> tuple[str, Cost]:
        raw, cost = scripted(call)
        if call.role == "planner" and PLANNER_BY_DIGEST[call.prompt_sha256] == "motif":
            reply = json.loads(raw)
            del reply["scene"]["shell"]
            raw = json.dumps(reply)
        return raw, cost

    s, result = run(model)  # type: ignore[arg-type]
    refused = [r for r in result.rejections if r.step == "3"]
    assert len(refused) == 1 and refused[0].code == "SPEC_INVALID"
    assert any(e.pointer.startswith("/shell") for e in refused[0].field_errors)
    assert not any("planner" in f for f in s.roles.failures)
    assert sum(c.kind == "root" for c in result.candidates) == 2


def test_s_star_is_pinned_the_facts_ma_roles_get() -> None:
    """03 §6.2: the cells differ in context separation, not in information.  S*'s pinned facts are
    the planners' task, GoalSpec and catalogue view, evolution's allowlist and the scene schema."""
    from scripts.stage3_dev_run import pinned_facts

    model = ScriptedModel()
    run(model)
    facts = pinned_facts("The Jackal carries a parcel to the kitchen.", GOAL, CAT, {})
    planner = model._blocks(next(c for c in model.calls if c.role == "planner"))
    for key, name in (("task", "task"), ("goal_spec", "goal_spec"), ("catalogue", "catalogue")):
        assert next(b for b in planner if key in b)[key] == facts[name], key
    assert model.evolution_inputs[0]["allowlist"] == facts["pointer_allowlist"]
    assert facts["scene_schema"] == json.loads(SCENE_SCHEMA)


def test_dev_run_summaries_count_rejections_by_code() -> None:
    from scripts.stage3_dev_run import rejection_codes

    from scenelab.contracts.v2.errors import PatchRejection

    bounds = PatchRejection.model_validate(
        {
            "code": "SPEC_INVALID",
            "step": "3",
            "message": "m",
            "field_errors": [{"field": "a", "pointer": "/a", "code": "too_big", "message": "m"}],
        }
    )
    access = PatchRejection(code="ACCESS_DENIED", step="1", message="m", field_errors=[])
    assert rejection_codes([bounds, access, bounds]) == {
        "ACCESS_DENIED": 1,
        "SPEC_INVALID:too_big": 2,
    }


def test_stale_findings_never_reach_evolution() -> None:
    """After the cart carves, the DM3 finding that depended on its nav role is stale for the child:
    a refine child of the repaired candidate is proposed without it."""
    model = ScriptedModel()
    run(model)
    # 03 §7.4: evolution receives the pointer allowlist the write map enforces (Study 1: every class).
    assert all("/objects/{id}/motion" in e["allowlist"] for e in model.evolution_inputs)
    refine = [e for e in model.evolution_inputs if e["kind"] == "refine"]
    assert refine, "the repaired candidate was refined"
    assert all(not any(f.endswith("-f1") for f in e["live"]) for e in refine)
    debug = [e for e in model.evolution_inputs if e["kind"] == "debug"]
    assert any(any(f.endswith("-f1") for f in e["live"]) for e in debug)
    # Each debug child here extends a root: it sees that root's findings, never another root's.
    assert len({e["parent"] for e in debug}) > 1
    assert all(f.startswith(e["parent"][:8]) for e in debug for f in e["live"])


def test_a_fenced_reply_is_parsed_like_stage_2() -> None:
    def fenced(call: RoleCall) -> tuple[str, Cost]:
        body = json.dumps(
            {"candidate_id": str(cid), "findings": [], "evidence_sufficiency": "sufficient"}
        )
        return "Here is my critique.\n```json\n" + body + "\n```", Cost(calls=1)

    ticks = count()
    budget = Budget(caps_for("MA"), clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=fenced,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="MA",
        budget=budget,
        vision=False,
    )
    cid = uuid.uuid4()
    roles.critique(
        [Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid))]
    )
    assert not roles.failures and roles.parent_of == {cid: None}


def test_malformed_replies_are_recorded_not_fatal() -> None:
    s, result = run(ScriptedModel(bad_planner=True))
    roles: MARoles = s.roles  # type: ignore[assignment]
    assert result.selected is None and result.stop_reason in (
        "nothing executable",
        "no candidate",
        "round limit",
    )
    assert roles.failures and all(f.startswith("planner") for f in roles.failures)


def test_the_model_call_cap_is_never_exceeded() -> None:
    model = ScriptedModel()
    ticks = count()
    caps = caps_for("A")  # 8 model calls
    budget = Budget(caps, clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=model,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="A",
        budget=budget,
        evidence=FakeEvidence(),
    )
    s = RunScheduler(
        cell="A",
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )
    s.run()
    assert len(model.calls) <= 8 and budget.model_calls <= 8


def test_a_critique_for_another_candidate_is_ignored() -> None:
    """A reply about a different candidate id is dropped, not filed against this one."""

    def reply(call: RoleCall) -> tuple[str, Cost]:
        other = {
            "finding_id": "f9",
            "gate": "H.dyn_stuck",
            "claim": "c",
            "severity": "blocking",
            "evidence_ids": ["gate:H.dyn_stuck"],
            "depends_on": ["/objects/cart_01"],
        }
        return json.dumps(
            {
                "candidate_id": str(uuid.uuid4()),
                "findings": [other],
                "evidence_sufficiency": "sufficient",
            }
        ), Cost(calls=1)

    ticks = count()
    budget = Budget(caps_for("MA"), clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=reply,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="MA",
        budget=budget,
        evidence=FakeEvidence(),
    )
    cid = uuid.uuid4()
    cand = Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid))
    cost = roles.critique([cand])
    assert roles.findings == {} and cost.calls == 2  # functional and vision critic both asked


# --- review hardening: what each cell's roles may see, ids, claims and the ranker ------------------------
def _roles(
    call: Any, cell: str = "MA", *, evidence: Any = None, vision: bool = False, model_calls: int = 0
) -> MARoles:
    ticks = count()
    budget = Budget(caps_for(cell), clock=lambda: float(next(ticks)))  # type: ignore[arg-type]
    if model_calls:
        budget.record_calls(model_calls, Decimal("0"))
    return MARoles(
        call=call,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell=cell,  # type: ignore[arg-type]
        budget=budget,
        evidence=evidence if evidence is not None else FakeEvidence(),
        vision=vision,
    )


def _candidate(**kw: Any) -> Candidate:
    cid = uuid.uuid4()
    return Candidate(
        cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid), **kw
    )


class Recorder:
    """A model that answers every critic with no findings and records the calls it was given."""

    def __init__(self, ids: dict[str, list[str]] | None = None) -> None:
        self.calls: list[RoleCall] = []
        self.ids = ids or {}

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        self.calls.append(call)
        cid = next(
            json.loads(b["text"])["candidate_id"]
            for b in call.blocks
            if b["type"] == "text" and b["text"].startswith("{") and "candidate_id" in b["text"]
        )
        findings = [
            {
                "finding_id": fid,
                "gate": "H.dyn_stuck",
                "claim": f"{call.role} claim",
                "severity": "blocking",
                "evidence_ids": ["gate:H.dyn_stuck"],
                "depends_on": ["/objects/cart_01/nav"],
            }
            for fid in self.ids.get(call.role, [])
        ]
        body = {"candidate_id": cid, "findings": findings, "evidence_sufficiency": "sufficient"}
        return json.dumps(body), Cost(calls=1)

    def texts(self, role: str) -> str:
        return " ".join(
            b["text"] for c in self.calls if c.role == role for b in c.blocks if b["type"] == "text"
        )


def test_only_a_full_visibility_cell_gets_the_telemetry_summary() -> None:
    """The summary covers the whole episode; MA-verdict and MA-static must never receive it (C1)."""
    for cell, expect in (("MA", True), ("MA-verdict", False)):
        rec = Recorder()
        _roles(rec, cell).critique([_candidate()])
        calls = [c for c in rec.calls if c.role == "functional_critic"]
        assert len(calls) == 1, cell
        assert ("telemetry_summary" in rec.texts("functional_critic")) is expect, cell


def test_the_functional_critic_is_not_called_when_every_visible_gate_passes() -> None:
    """03 §6: no call when all gates pass.  MA-static sees no dynamic gate, so the stuck robot
    is invisible to it and its candidate passes; MA sees the failure and is critiqued."""
    static, full = Recorder(), Recorder()
    _roles(static, "MA-static").critique([_candidate()])
    _roles(full, "MA").critique([_candidate()])
    assert not [c for c in static.calls if c.role == "functional_critic"]
    assert len([c for c in full.calls if c.role == "functional_critic"]) == 1


@pytest.mark.parametrize(
    ("label", "static", "verdict", "full"),
    [
        ("chase_t0", True, True, True),
        ("chase_t10", False, False, True),
        ("overview", False, False, True),  # no time in the label: hidden from restricted cells
        ("kitchen_top_t0_probe_a", True, False, True),  # the t = 0 probe: static only
        ("kitchen_top_t12_probe_b", False, False, True),
    ],
)
def test_frame_labels_are_filtered_by_cell_and_fail_closed(
    label: str, static: bool, verdict: bool, full: bool
) -> None:
    from scenelab.runs_v2.ma_roles import _frame_allowed

    assert _frame_allowed("MA-static", label) is static
    assert _frame_allowed("MA-verdict", label) is verdict
    assert _frame_allowed("MA", label) is full


CAMERAS = sorted(CAMERAS_OF_FAMILY[GOAL.family])


class GridEvidence(FakeEvidence):
    """The real capture's canonical frames: every family camera at t = 0, 10 and 20 s, listed time
    first and filtered as ``RunEvidence.frames`` lists and filters them.  A frame's bytes name its
    candidate, camera and time, so a test can tell whose frame reached a request.  (The one-camera
    ``FakeEvidence`` let a cut to the first three frames pass as "t = 0, 10 and 20 s".)"""

    def frames(
        self, cid: uuid.UUID, cameras: Any, times: Any
    ) -> list[tuple[str, bytes, dict[str, Any]]]:
        return [
            (f"{cam}_t{t:g}", f"{cid}|{cam}|{t:g}".encode(), {"camera": cam, "t_s": t})
            for t in (0.0, 10.0, 20.0)
            for cam in CAMERAS
            if (cameras is None or cam in cameras) and (times is None or t in times)
        ]


def _grid_labels(times: tuple[float, ...]) -> list[str]:
    return [f"{cam}_t{t:g}" for t in times for cam in CAMERAS]


def test_the_vision_critic_and_ranker_see_only_their_cells_frames() -> None:
    from scenelab.runs_v2.ma_roles import _frame_meta

    assert len(CAMERAS) == 3
    cand = _candidate()
    for cell, times in (("MA", (0.0, 10.0, 20.0)), ("MA-verdict", (0.0,)), ("MA-static", (0.0,))):
        roles = _roles(Recorder(), cell, evidence=GridEvidence())
        frames = roles._ranker_frames(cand.candidate_id)
        # The fixed set: every camera at every time the cell sees (9 in MA, 3 at t = 0 otherwise).
        assert [label for label, _, _ in frames] == _grid_labels(times), cell
        if cell != "MA":
            assert all(_frame_meta(label)[0] == 0.0 for label, _, _ in frames), cell
    for cell, n_images in (("MA", 9), ("MA-verdict", 3)):
        rec = Recorder()
        _roles(rec, cell, evidence=GridEvidence(), vision=True).critique([_candidate()])
        vision = [c for c in rec.calls if c.role == "vision_critic"]
        assert len(vision) == 1 and sum(b["type"] == "image" for b in vision[0].blocks) == n_images


def test_canonical_frame_set_is_the_capture_profiles() -> None:
    from scenelab.contracts.v2.capture import capture_profile
    from scenelab.runs_v2.ma_roles import canonical_times

    canonical = capture_profile(GOAL).canonical
    assert canonical_times() == tuple(canonical.times_s) == (0.0, 10.0, 20.0)
    assert sorted(canonical.cameras) == CAMERAS


def _ranked_report(cid: uuid.UUID, parent: uuid.UUID) -> GateReport:
    """Every hard gate passes; a soft dynamic gate fails at 12.5 s; the subjects, hints and evidence
    ids name the parent, as a child's report may."""
    return GateReport(
        candidate_id=cid,
        spec_sha256=BASE.sha256(),
        episode_seed=0,
        built=True,
        worker_seconds=120.0,
        results=[
            GateResult(
                gate="H.static_penetration",
                kind="static",
                hard=True,
                passed=True,
                value=0.0,
                threshold=0.01,
                unit="m",
                soft_margin=1.0,
            ),
            GateResult(gate="OB-ROBOT", kind="obligation_t0", hard=True, passed=True),
            GateResult(
                gate="H.dyn_arrival",
                kind="dynamic",
                hard=True,
                passed=True,
                value=6.44,
                threshold=30.0,
                unit="s",
                soft_margin=0.7853333333333333,
                subject_ids=["jackal_0"],
                evidence_ids=[f"frame:{parent}:chase_t10"],
            ),
            GateResult(
                gate="H.dyn_shadow_ghost",
                kind="dynamic",
                hard=False,
                passed=False,
                value=0.031234,
                threshold=0.02,
                unit="ratio",
                soft_margin=-0.5617,
                t_first_s=12.5,
                pointer_hints=["/lighting/sun"],
                evidence_ids=[f"telemetry:{parent}"],
            ),
            GateResult(gate="OB-MOVE", kind="obligation_dynamic", hard=True, passed=True),
        ],
    )


def _children(n: int) -> tuple[uuid.UUID, list[Candidate]]:
    """``n`` refine children of one root, in round 1."""
    parent = uuid.uuid4()
    kids = []
    for _ in range(n):
        cid = uuid.uuid4()
        kids.append(
            Candidate(
                cid,
                BASE,
                BASE.sha256(),
                parent,
                parent,
                "refine",
                1,
                report=_ranked_report(cid, parent),
            )
        )
    return parent, kids


def _rank_calls(cell: str, cands: list[Candidate]) -> list[RoleCall]:
    calls: list[RoleCall] = []

    def judge(call: RoleCall) -> tuple[str, Cost]:
        calls.append(call)
        return json.dumps({"winner": "tie", "reason": "r"}), Cost(calls=1)

    _roles(judge, cell, evidence=GridEvidence()).rank(cands)
    return calls


def _sides(call: RoleCall) -> dict[str, dict[str, Any]]:
    """A ranker request read back: per side, its id, metric vector and (label, bytes) frames."""
    sides: dict[str, dict[str, Any]] = {}
    side: dict[str, Any] = {}
    label = None
    for block in call.blocks[2:]:  # after the task and the GoalSpec
        if block["type"] == "image":
            data = base64.standard_b64decode(block["source"]["data"])
            side["frames"].append((label, data))
            continue
        text = block["text"]
        if text.startswith("Image: "):
            name, label = text[len("Image: ") :].split(" ", 1)
            assert name == side["name"]
            continue
        body = json.loads(text)
        if "metric_vector" in body:
            side["metrics"] = body["metric_vector"]
        else:
            ((name, cid),) = body.items()
            side = sides[name] = {"name": name, "id": cid, "frames": []}
    return sides


def test_the_ranker_compares_every_canonical_frame_and_a_metric_vector() -> None:
    _, (a, b) = _children(2)
    calls = _rank_calls("MA", [a, b])
    assert len(calls) == 2  # one pair, both orders
    by_id = {str(c.candidate_id): c for c in (a, b)}
    for call in calls:
        assert call.role == "ranker"
        sides = _sides(call)
        assert list(sides) == ["first", "second"]
        for side in sides.values():
            cand = by_id[side["id"]]
            # 3 cameras x 3 times, in a fixed order, each the candidate's own frame.
            assert [label for label, _ in side["frames"]] == _grid_labels((0.0, 10.0, 20.0))
            assert all(data.startswith(side["id"].encode()) for _, data in side["frames"])
            assert cand.report is not None
            assert side["metrics"] == metric_vector(cand.report, "MA")
        assert sum(b["type"] == "image" for b in call.blocks) == 18
    vec = metric_vector(a.report, "MA")  # type: ignore[arg-type]
    assert vec["q_det"] == {"hard_gates_passed": 4, "mean_soft_margin": 0.4079}
    assert [g["gate"] for g in vec["gates"]] == [
        "H.dyn_arrival",
        "H.dyn_shadow_ghost",
        "H.static_penetration",
        "OB-MOVE",
        "OB-ROBOT",
    ]
    assert vec["gates"][1] == {
        "gate": "H.dyn_shadow_ghost",
        "kind": "dynamic",
        "hard": False,
        "passed": False,
        "value": 0.03123,
        "unit": "ratio",
        "soft_margin": -0.5617,
        "t_first_s": 12.5,
    }


@pytest.mark.parametrize("cell", ["MA-static", "MA-verdict"])
def test_restricted_rankers_get_t0_frames_and_static_metrics_only(cell: str) -> None:
    """03 §10.1 applied to the metric vector as to the frames: MA-static sees nothing of dynamic
    gates or obligations; MA-verdict sees their names and verdicts, never a value, margin or
    t_first."""
    _, (a, b) = _children(2)
    calls = _rank_calls(cell, [a, b])
    assert len(calls) == 2
    for call in calls:
        for side in _sides(call).values():
            assert [label for label, _ in side["frames"]] == _grid_labels((0.0,))
            gates = side["metrics"]["gates"]
            dynamic = [g for g in gates if g["kind"] in ("dynamic", "obligation_dynamic")]
            numbers = [g for g in gates if {"value", "soft_margin", "t_first_s"} & set(g)]
            assert numbers and all(g["kind"] in ("static", "obligation_t0") for g in numbers)
            if cell == "MA-static":
                assert not dynamic
                assert side["metrics"]["q_det"] == {"hard_gates_passed": 2, "mean_soft_margin": 1}
            else:
                assert {g["gate"] for g in dynamic} == {
                    "H.dyn_arrival",
                    "H.dyn_shadow_ghost",
                    "OB-MOVE",
                }
                assert all(set(g) == {"gate", "kind", "hard", "passed"} for g in dynamic)
                assert side["metrics"]["q_det"] == {"hard_gates_passed": 4, "mean_soft_margin": 1}


@pytest.mark.parametrize("cell", ["MA", "MA-static", "MA-verdict"])
def test_the_ranker_request_carries_no_lineage_cell_or_strategy(cell: str) -> None:
    """03 §6: the ranker never sees lineage, cell or strategy.  The children's reports name their
    parent (evidence ids); none of it may reach the request."""
    parent, (a, b) = _children(2)
    calls = _rank_calls(cell, [a, b])
    assert calls
    allowed_rows = {"gate", "kind", "hard", "passed", "value", "unit", "soft_margin", "t_first_s"}
    for call in calls:
        assert call.system == system_text("ranker", "ranker")[0]  # the same text in every cell
        texts = [b["text"] for b in call.blocks[2:] if b["type"] == "text"]
        images = [
            base64.standard_b64decode(b["source"]["data"]).decode()
            for b in call.blocks
            if b["type"] == "image"
        ]
        joined = " ".join(texts + images)
        for leak in (
            str(parent),
            str(parent)[:8],
            BASE.sha256(),
            f'"{cell}"',
            "parent",
            "root",
            "refine",
            "debug",
            "lineage",
            "strategy",
            "round",
            "visibility",
            "cell",
            "jackal_0",
            "/lighting/sun",
            *STRATEGIES,
        ):
            assert leak not in joined, (cell, leak)
        for side in _sides(call).values():
            assert set(side["metrics"]) == {"q_det", "gates"}
            assert all(set(g) <= allowed_rows for g in side["metrics"]["gates"])


def test_finding_ids_stay_unique_when_both_critics_use_the_same_local_id() -> None:
    rec = Recorder({"functional_critic": ["f1"], "vision_critic": ["f1"]})
    roles = _roles(rec, "MA", vision=True)
    cand = _candidate()
    roles.critique([cand])
    ids = [f.finding_id for f in roles.findings[cand.candidate_id]]
    assert len(ids) == 2 and len(set(ids)) == 2
    assert {i.split("-")[1] for i in ids} == {"fc", "vc"}


def test_evolution_is_shown_what_each_live_finding_claimed() -> None:
    model = ScriptedModel()
    run(model)
    debug = [e for e in model.evolution_inputs if e["kind"] == "debug"]
    assert debug and any("the cart parks across the hall" in e["claims"] for e in debug)


def test_the_ranker_asks_both_orders_or_neither() -> None:
    cap = caps_for("MA").model_calls
    assert cap is not None
    a, b = _candidate(), _candidate()
    rec = Recorder()
    # One call left: the old code asked one order and counted the pair as judged for good.
    _roles(rec, "MA", model_calls=cap - 1).rank([a, b])
    assert not rec.calls
    two = _roles(
        lambda c: (json.dumps({"winner": "first", "reason": "r"}), Cost(calls=1)),
        "MA",
        model_calls=cap - 2,
    )
    two.rank([a, b])
    assert len(two.judgements) == 2
    assert {(j.first, j.second) for j in two.judgements} == {
        (a.candidate_id, b.candidate_id),
        (b.candidate_id, a.candidate_id),
    }


def test_a_pair_with_one_order_judged_is_asked_again() -> None:
    a, b = _candidate(), _candidate()
    roles = _roles(lambda c: (json.dumps({"winner": "first", "reason": "r"}), Cost(calls=1)), "MA")
    roles.judgements.append(Judgement(a.candidate_id, b.candidate_id, "first"))  # a lone verdict
    roles.rank([a, b])
    orders = {(j.first, j.second) for j in roles.judgements}
    assert (b.candidate_id, a.candidate_id) in orders  # the missing order was asked
