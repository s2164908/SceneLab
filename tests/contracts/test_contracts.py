"""T01 contract tests: limits, finiteness, mutation policy, determinism and schema round-trips."""

from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Any
from uuid import uuid4

import jsonschema
import pytest
from pydantic import ValidationError

from scenelab.contracts.agents import (
    AgentRole,
    ComparisonRecord,
    Critique,
    CritiqueDraft,
    Finding,
    MetaReviewDecision,
    MutationProposal,
    RankingDecision,
    demote_evidence_free_findings,
    validate_agent_output,
)
from scenelab.contracts.common import (
    canonical_json_bytes,
    loads_model_output,
    loads_strict,
    loc_to_field,
)
from scenelab.contracts.episode import (
    EPISODE_V1,
    EPISODE_V1_SHA256,
    EpisodeProtocol,
    make_episode_inputs,
)
from scenelab.contracts.errors import (
    ErrorCode,
    ModelSchemaInvalidError,
    PolicyDeniedError,
    SceneLabError,
    SpecInvalidError,
)
from scenelab.contracts.goals import (
    HARD_GATES,
    Constraint,
    HardGateMetric,
    SourceSpan,
    compile_goal_contract,
    fixture_prompt,
    gate_satisfied,
)
from scenelab.contracts.runs import (
    CANDIDATE_TRANSITIONS,
    RUN_TRANSITIONS,
    TERMINAL_RUN_STATUSES,
    BudgetLimits,
    CandidateStatus,
    RunRequest,
    RunStatus,
)
from scenelab.contracts.scene import (
    ALLOWED_PATCH_PATHS,
    ScenePatch,
    SceneSpec,
    apply_scene_patch,
    centreline_length_m,
    validate_scene,
)
from scenelab.contracts.schema_export import TOP_LEVEL_CONTRACTS, check_schemas_current, schema_for


def _set(path: list[str | int], value: Any):
    def mutate(d: dict[str, Any]) -> None:
        node: Any = d
        for part in path[:-1]:
            node = node[part]
        node[path[-1]] = value

    return mutate


# --- plan test: T01 test_scene_limits_reject_excess_and_nonfinite ------------------------------
@pytest.mark.parametrize(
    ("label", "mutate", "expected_field"),
    [
        ("radial_segments=65", _set(["pipe", "radial_segments"], 65), "pipe.radial_segments"),
        ("axial_segments=257", _set(["pipe", "axial_segments"], 257), "pipe.axial_segments"),
        (
            "129 centreline points",
            _set(["pipe", "centreline"], [{"x": 0, "y": 0, "z": i * 0.5} for i in range(129)]),
            "pipe.centreline",
        ),
        ("NaN position", _set(["robot", "spawn", "x"], float("nan")), "robot.spawn.x"),
        (
            "inf waypoint",
            _set(["robot", "waypoints", 1, "z"], float("inf")),
            "robot.waypoints[1].z",
        ),
        ("unsupported pipeline", _set(["render_pipeline"], "HDRP"), "render_pipeline"),
        ("unknown component field", _set(["robot", "rocket_engine"], 1), "robot.rocket_engine"),
        ("unknown top-level field", _set(["physics_override"], {}), "physics_override"),
        ("radius too small", _set(["pipe", "inner_radius_m"], 0.4), "pipe.inner_radius_m"),
        ("speed too high", _set(["robot", "max_speed_m_s"], 2.0), "robot.max_speed_m_s"),
        (
            "light too bright",
            _set(["lighting", "entry_proxy_intensity"], 5001),
            "lighting.entry_proxy_intensity",
        ),
        ("auto exposure on", _set(["lighting", "auto_exposure"], True), "lighting.auto_exposure"),
        (
            "coordinate out of range",
            _set(["pipe", "centreline", 1, "z"], 100.5),
            "pipe.centreline[1].z",
        ),
        ("unknown material", _set(["pipe", "material_id"], "gold_v9"), "pipe.material_id"),
        (
            "hallucinated asset",
            _set(["environment", "owned_asset_ids"], ["spaceship_v1"]),
            "environment.owned_asset_ids[0]",
        ),
        (
            "bool coerced from string",
            _set(["lighting", "entry_proxy_enabled"], "true"),
            "lighting.entry_proxy_enabled",
        ),
        (
            "number coerced from string",
            _set(["pipe", "inner_radius_m"], "1.0"),
            "pipe.inner_radius_m",
        ),
        ("bad slug", _set(["scene_id"], "Has Spaces!"), "scene_id"),
        ("negative seed", _set(["seed"], -1), "seed"),
        (
            "wrong capture times",
            _set(["cameras", 0, "capture_times_s"], [0, 5, 20]),
            "cameras[0].capture_times_s",
        ),
        ("wrong resolution", _set(["cameras", 1, "width"], 1920), "cameras[1].width"),
    ],
)
def test_scene_limits_reject_excess_and_nonfinite(raw_scene, label, mutate, expected_field):
    mutate(raw_scene)
    with pytest.raises(SpecInvalidError) as exc:
        validate_scene(raw_scene)
    assert expected_field in exc.value.fields, f"{label}: got {exc.value.fields}"
    assert exc.value.code == ErrorCode.SPEC_INVALID
    first = exc.value.field_errors[0]
    assert (first.field and first.pointer.startswith("/")) or first.field == "$"


def test_limit_errors_report_observed_and_limit(raw_scene):
    raw_scene["pipe"]["radial_segments"] = 65
    with pytest.raises(SpecInvalidError) as exc:
        validate_scene(raw_scene)
    err = exc.value.field_errors[0]
    assert (err.field, err.observed, err.limit) == ("pipe.radial_segments", 65, 64)
    envelope = exc.value.to_envelope("trace-1")
    assert envelope.code == "SPEC_INVALID"
    assert envelope.detail.field == "pipe.radial_segments"
    assert envelope.detail.limit == 64


def test_nan_error_is_serialisable_and_names_field(raw_scene):
    raw_scene["robot"]["spawn"]["x"] = float("nan")
    with pytest.raises(SpecInvalidError) as exc:
        validate_scene(raw_scene)
    envelope = exc.value.to_envelope("t")
    json.dumps(envelope.model_dump(mode="json"), allow_nan=False)  # must not contain NaN
    assert envelope.detail.field == "robot.spawn.x"


def test_strict_loader_rejects_nan_and_duplicate_keys():
    with pytest.raises(ValueError):
        loads_strict('{"x": NaN}')
    with pytest.raises(ValueError):
        loads_strict('{"x": 1, "x": 2}')


def test_model_reply_loader_tolerates_identical_duplicates_only():
    # A repeated identical key is formatting noise from a model reply; conflicting values are not.
    assert loads_model_output('{"decision": "pass", "decision": "pass"}') == {"decision": "pass"}
    with pytest.raises(ValueError):
        loads_model_output('{"decision": "pass", "decision": "fail"}')
    with pytest.raises(ValueError):
        loads_model_output('{"x": NaN}')


def test_degenerate_segments_and_camera_set_are_rejected(raw_scene):
    bad = copy.deepcopy(raw_scene)
    bad["pipe"]["centreline"] = [{"x": 0, "y": 0, "z": 0}, {"x": 0, "y": 0, "z": 0}]
    with pytest.raises(SpecInvalidError) as exc:
        validate_scene(bad)
    assert "pipe.centreline" in exc.value.fields
    dup = copy.deepcopy(raw_scene)
    dup["cameras"][2] = copy.deepcopy(dup["cameras"][0])
    with pytest.raises(SpecInvalidError) as exc2:
        validate_scene(dup)
    assert "cameras" in exc2.value.fields


def test_camera_order_is_normalised(raw_scene, pipe20):
    raw_scene["cameras"].reverse()
    assert validate_scene(raw_scene).sha256() == pipe20.sha256()


def test_canonical_fixture_round_trips_without_lost_fields(pipe20_raw, pipe20):
    assert pipe20.model_dump(mode="json") == pipe20_raw
    assert centreline_length_m(pipe20) == pytest.approx(20.0)
    schema = schema_for(SceneSpec)
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(pipe20_raw, schema, cls=jsonschema.Draft202012Validator)
    # and the model re-validates its own canonical JSON byte-for-byte
    again = SceneSpec.from_json(pipe20.canonical_json())
    assert again == pipe20
    assert again.canonical_json() == pipe20.canonical_json()


def test_scene_hash_is_stable_and_sensitive(pipe20, raw_scene):
    assert pipe20.sha256() == validate_scene(raw_scene).sha256()
    raw_scene["lighting"]["entry_proxy_intensity"] = 0
    assert validate_scene(raw_scene).sha256() != pipe20.sha256()


# --- plan test: T01 test_mutation_cannot_change_policy_or_parent ---------------------------------
def test_mutation_cannot_change_policy_or_parent(pipe20):
    parent_hash = pipe20.sha256()
    for pointer in (
        "/policy",
        "/scene_id",
        "/pipe/nope",
        "/seed",
        "/units",
        "/render_pipeline",
        "/extension",
        "/schema_version",
    ):
        with pytest.raises(PolicyDeniedError) as exc:
            apply_scene_patch(pipe20, [ScenePatch(op="replace", json_pointer=pointer, value=1)])
        assert exc.value.code == ErrorCode.POLICY_DENIED, pointer
        assert exc.value.field == pointer
    # a valid child patch leaves the parent (and its hash) untouched
    child = apply_scene_patch(
        pipe20, [ScenePatch(op="replace", json_pointer="/pipe/centreline/1/z", value=18)]
    )
    assert pipe20.sha256() == parent_hash
    assert centreline_length_m(pipe20) == pytest.approx(20.0)
    assert centreline_length_m(child) == pytest.approx(18.0)
    assert child.sha256() != parent_hash
    assert child.scene_id == pipe20.scene_id and child.seed == pipe20.seed


def test_patch_application_rules(pipe20):
    # array add / remove
    grown = apply_scene_patch(
        pipe20,
        [ScenePatch(op="add", json_pointer="/robot/waypoints/-", value={"x": 0, "y": 0, "z": 22})],
    )
    assert len(grown.robot.waypoints) == 3
    shrunk = apply_scene_patch(grown, [ScenePatch(op="remove", json_pointer="/robot/waypoints/2")])
    assert shrunk.sha256() == pipe20.sha256()
    # explicit null is a real value for follow_target
    unfollow = apply_scene_patch(
        pipe20, [ScenePatch(op="replace", json_pointer="/cameras/0/follow_target", value=None)]
    )
    assert unfollow.cameras[0].follow_target is None
    # patches are structurally validated after application
    with pytest.raises(SpecInvalidError) as exc:
        apply_scene_patch(
            pipe20, [ScenePatch(op="replace", json_pointer="/pipe/radial_segments", value=999)]
        )
    assert "pipe.radial_segments" in exc.value.fields
    with pytest.raises(SpecInvalidError):
        apply_scene_patch(
            pipe20, [ScenePatch(op="replace", json_pointer="/pipe/centreline/9/x", value=1.0)]
        )
    with pytest.raises(SpecInvalidError):  # add is only valid on array elements
        apply_scene_patch(
            pipe20, [ScenePatch(op="add", json_pointer="/pipe/inner_radius_m", value=1.0)]
        )
    with pytest.raises(SpecInvalidError):  # '-' only with add
        apply_scene_patch(pipe20, [ScenePatch(op="remove", json_pointer="/robot/waypoints/-")])
    with pytest.raises(ValidationError):  # replace needs a value
        ScenePatch(op="replace", json_pointer="/pipe/inner_radius_m")
    with pytest.raises(ValidationError):  # non-finite patch values never reach the document
        ScenePatch(op="replace", json_pointer="/pipe/inner_radius_m", value=float("nan"))
    with pytest.raises(ValidationError):
        ScenePatch(op="remove", json_pointer="/robot/waypoints/0", value=1)


def test_patch_allowlist_excludes_identity_and_policy_fields():
    assert not any(
        p.startswith(
            ("/scene_id", "/seed", "/units", "/render_pipeline", "/extension", "/schema_version")
        )
        for p in ALLOWED_PATCH_PATHS
    )
    assert "/pipe/centreline/*/z" in ALLOWED_PATCH_PATHS
    assert "/robot/prefab_id" not in ALLOWED_PATCH_PATHS
    assert "/lighting/auto_exposure" not in ALLOWED_PATCH_PATHS


# --- episode protocol ------------------------------------------------------------------------------
def test_episode_inputs_are_deterministic_and_bounded(pipe20):
    a = make_episode_inputs(pipe20, EPISODE_V1, 11)
    b = make_episode_inputs(pipe20, EPISODE_V1, 11)
    assert a.canonical_json() == b.canonical_json()  # byte-identical on repeat calls
    assert a.protocol_sha256 == EPISODE_V1_SHA256
    seeds = [make_episode_inputs(pipe20, EPISODE_V1, s) for s in (11, 22, 33)]
    assert len({e.canonical_json() for e in seeds}) == 3  # distinct recorded inputs per seed
    for e in seeds:
        assert -0.05 <= e.lateral_x_offset_m <= 0.05
        assert -2 <= e.heading_yaw_offset_deg <= 2
        assert 0.95 <= e.lamp_gain <= 1.05
        # y, z, pitch, roll and the goal geometry stay unchanged
        spawn = pipe20.robot.spawn
        assert (e.effective_robot_pose.y, e.effective_robot_pose.z) == (spawn.y, spawn.z)
        assert e.effective_robot_pose.x == pytest.approx(spawn.x + e.lateral_x_offset_m)
        assert e.effective_lamp_intensity == pytest.approx(
            pipe20.robot.headlight_intensity * e.lamp_gain
        )


def test_episode_draw_order_is_x_then_yaw_then_gain(pipe20):
    import random

    rng = random.Random(11)
    x, yaw, gain = rng.uniform(-0.05, 0.05), rng.uniform(-2, 2), rng.uniform(0.95, 1.05)
    e = make_episode_inputs(pipe20, EPISODE_V1, 11)
    assert (e.lateral_x_offset_m, e.heading_yaw_offset_deg, e.lamp_gain) == (x, yaw, gain)


def test_episode_inputs_do_not_mutate_the_candidate(pipe20):
    before = pipe20.sha256()
    make_episode_inputs(pipe20, EPISODE_V1, 22)
    assert pipe20.sha256() == before


def test_episode_protocol_is_locked():
    with pytest.raises(ValidationError):
        EpisodeProtocol(lateral_x_range_m=[-0.5, 0.5])
    with pytest.raises(ValidationError):
        EpisodeProtocol(rng="numpy_pcg64")


# --- goals and hard gates ----------------------------------------------------------------------------
def test_goal_fixture_yields_every_hard_constraint_and_view():
    prompt = fixture_prompt("pipe20")
    goal = compile_goal_contract(prompt, "pipe20")
    assert {c.metric for c in goal.hard_constraints} == set(HardGateMetric)
    assert goal.required_views == ["chase", "interior_fixed", "exterior_fixed"]
    for c in goal.hard_constraints:
        span = prompt[c.source_span.start : c.source_span.end]
        assert span, c.constraint_id
        assert HARD_GATES[c.metric].operator == c.operator
    length = goal.constraint(HardGateMetric.PIPE_LENGTH_M)
    assert prompt[length.source_span.start : length.source_span.end] == "20 metres long"
    assert compile_goal_contract(prompt, "pipe20") == goal  # deterministic


def test_goal_mapper_keeps_unsupported_requests_as_deferred_scope():
    goal = compile_goal_contract(
        "Make a pipe with a robot and publish odometry over ROS2 with HDRP.", "pipe20"
    )
    kinds = {q.question_id: q.kind for q in goal.uncertainties}
    assert kinds["q_ros_deferred"] == "deferred_scope"
    assert kinds["q_hdrp_deferred"] == "deferred_scope"
    assert kinds["q_assumed_hard_gates"] == "assumption"


def test_goal_mapper_refuses_without_fixture_and_unknown_fixture():
    with pytest.raises(SceneLabError) as exc:
        compile_goal_contract("anything", None)
    assert exc.value.code == ErrorCode.POLICY_DENIED
    with pytest.raises(SpecInvalidError):
        compile_goal_contract("anything", "does_not_exist")
    with pytest.raises(SceneLabError):
        compile_goal_contract("anything", "../etc/passwd")


def test_constraints_must_match_global_hard_gates():
    with pytest.raises(ValidationError):  # an agent cannot loosen a gate
        Constraint(
            constraint_id="c1",
            metric=HardGateMetric.WALL_CONTACT_COUNT,
            operator="lte",
            target=5,
            tolerance=0,
            unit="count",
            source_span=SourceSpan(start=0, end=1),
        )


def test_gate_satisfied_semantics():
    g = HARD_GATES
    assert gate_satisfied(g[HardGateMetric.PIPE_LENGTH_M], 20.05)
    assert not gate_satisfied(g[HardGateMetric.PIPE_LENGTH_M], 20.0501)
    assert gate_satisfied(g[HardGateMetric.ROBOT_MAX_Z_M], 20.5)
    assert not gate_satisfied(g[HardGateMetric.ROBOT_MAX_Z_M], 20.49)
    assert gate_satisfied(g[HardGateMetric.MAX_WALL_PENETRATION_M], 0.01)
    assert not gate_satisfied(g[HardGateMetric.MIN_ENVELOPE_CLEARANCE_M], 0.049)
    for metric in HardGateMetric:  # a missing or non-finite observation never passes
        assert not gate_satisfied(g[metric], None)
        assert not gate_satisfied(g[metric], float("nan"))


# --- runs, states, budgets -----------------------------------------------------------------------------
def test_run_request_bounds_and_budget_ceiling():
    ok = RunRequest(prompt="x", condition="F", seed=11)
    assert ok.budget.candidate_cap == 12 and ok.budget.inference_usd == 10.0
    for bad in (
        {"prompt": "", "condition": "A", "seed": 1},
        {"prompt": "x" * 8001, "condition": "A", "seed": 1},
        {"prompt": "x", "condition": "G", "seed": 1},
        {"prompt": "x", "condition": "A", "seed": -3},
        {"prompt": "x", "condition": "A", "seed": 1, "callback_id": "https://evil.example/hook"},
        {"prompt": "x", "condition": "A", "seed": 1, "extra": 1},
    ):
        with pytest.raises(ValidationError):
            RunRequest(**bad)
    lowered = BudgetLimits(candidate_cap=6, inference_usd=2.5)
    assert lowered.exceeded_by(BudgetLimits()) == []
    assert BudgetLimits(candidate_cap=20).exceeded_by(BudgetLimits()) == ["candidate_cap"]


def test_state_tables_are_closed():
    assert all(not RUN_TRANSITIONS[s] for s in TERMINAL_RUN_STATUSES)
    assert RunStatus.ACCEPTED in RUN_TRANSITIONS[RunStatus.REPLAYING]
    assert RunStatus.ACCEPTED not in RUN_TRANSITIONS[RunStatus.EXPLORING]  # replay is mandatory
    assert CandidateStatus.RANKED not in CANDIDATE_TRANSITIONS[CandidateStatus.INELIGIBLE]
    assert CANDIDATE_TRANSITIONS[CandidateStatus.DISCARDED] == frozenset()


# --- agents ------------------------------------------------------------------------------------------------
def test_validate_agent_output_dispatch(pipe20_raw):
    spec = validate_agent_output(AgentRole.PLANNER, pipe20_raw)
    assert isinstance(spec, SceneSpec)
    bad_scene = copy.deepcopy(pipe20_raw)
    bad_scene["environment"]["owned_asset_ids"] = ["hallucinated_asset"]
    with pytest.raises(SpecInvalidError):  # planner failures are SPEC_INVALID
        validate_agent_output(AgentRole.PLANNER, bad_scene)
    draft = validate_agent_output(
        AgentRole.VISION_CRITIC,
        {
            "candidate_id": str(uuid4()),
            "evidence_manifest_sha256": "a" * 64,
            "scores": {"prompt_adherence": 4},
            "evidence_sufficiency": "high",
            "decision": "pass",
        },
    )
    assert isinstance(draft, CritiqueDraft)
    with pytest.raises(ModelSchemaInvalidError) as exc:
        validate_agent_output(AgentRole.VISION_CRITIC, {"decision": "pass", "scores": {"vibes": 9}})
    assert exc.value.code == ErrorCode.MODEL_SCHEMA_INVALID
    assert exc.value.field_errors


def test_critique_scores_are_ordinal_and_known(pipe20):
    base = dict(
        critic_id="vision-1",
        candidate_id=uuid4(),
        evidence_manifest_sha256="b" * 64,
        prompt_template_sha256="c" * 64,
        evidence_sufficiency="medium",
        decision="pass",
    )
    assert Critique(**base, scores={"composition": 5}).scores == {"composition": 5}
    for scores in (
        {"composition": 6},
        {"composition": 0},
        {"unknown_axis": 3},
        {"composition": 2.5},
    ):
        with pytest.raises(ValidationError):
            Critique(**base, scores=scores)


def test_evidence_free_claims_become_uncertainty():
    findings = [
        Finding(finding_id="f1", severity="blocking", claim="wall clipped", confidence="high"),
        Finding(
            finding_id="f2",
            severity="blocking",
            claim="length is 18 m",
            confidence="high",
            evidence_refs=["metric:pipe_length_m"],
        ),
        Finding(finding_id="f3", severity="minor", claim="looks dull", confidence="low"),
    ]
    kept, uncertain = demote_evidence_free_findings(findings)
    assert [f.finding_id for f in kept] == ["f2", "f3"]
    assert len(uncertain) == 1 and "f1" in uncertain[0]


def test_mutation_proposal_requires_a_change_and_known_metric():
    base = dict(
        parent_candidate_id=uuid4(),
        kind="debug",
        hypothesis="h",
        reason="r",
        predicted_metric="pipe_length_m",
    )
    patch = ScenePatch(op="replace", json_pointer="/pipe/centreline/1/z", value=20)
    assert MutationProposal(**base, patches=[patch]).patches
    with pytest.raises(ValidationError):
        MutationProposal(**base)  # a no-op proposal
    with pytest.raises(ValidationError):
        MutationProposal(**{**base, "predicted_metric": "vibes"}, patches=[patch])
    with pytest.raises(ValidationError):
        MutationProposal(**base, patches=[patch] * 17)


def test_ranking_decision_never_orders_ineligible_candidates():
    a, b, c = uuid4(), uuid4(), uuid4()
    ok = RankingDecision(
        round=1,
        eligible_candidate_ids=[a, b],
        hard_gate_report_ids=[uuid4()],
        numeric_scores={str(a): 0.9, str(b): 0.5},
        ordered_candidate_ids=[a, b],
        winner_id=a,
    )
    assert ok.winner_id == a
    with pytest.raises(ValidationError):  # a failed-gate candidate cannot be ranked
        RankingDecision(
            round=1,
            eligible_candidate_ids=[a],
            hard_gate_report_ids=[],
            numeric_scores={},
            ordered_candidate_ids=[a, c],
            winner_id=a,
        )
    with pytest.raises(ValidationError):
        RankingDecision(
            round=1,
            eligible_candidate_ids=[a, b],
            hard_gate_report_ids=[],
            numeric_scores={},
            ordered_candidate_ids=[b, a],
            winner_id=a,
        )


def test_comparison_record_terminal_rules():
    a, b = uuid4(), uuid4()
    base = dict(
        comparison_id=uuid4(),
        left_id=a,
        right_id=b,
        left_manifest_sha256="1" * 64,
        right_manifest_sha256="2" * 64,
        presentation_order="left_first",
        reason="r",
        invocation_id=uuid4(),
    )
    assert ComparisonRecord(**base, status="decided", winner_id=a).winner_id == a
    assert ComparisonRecord(**base, status="tie").winner_id is None
    with pytest.raises(ValidationError):
        ComparisonRecord(**base, status="tie", winner_id=a)
    with pytest.raises(ValidationError):
        ComparisonRecord(**base, status="decided", winner_id=uuid4())


def test_meta_review_cannot_express_a_budget_increase():
    fields = set(MetaReviewDecision.model_fields)
    assert not {"budget", "budget_increase", "limits", "approve", "approval"} & fields
    with pytest.raises(ValidationError):
        MetaReviewDecision(
            run_id=uuid4(), round=1, action="continue", reason="r", budget={"inference_usd": 100}
        )


# --- generic strictness -------------------------------------------------------------------------------------
def test_naive_timestamps_are_rejected_and_utc_is_normalised():
    from scenelab.contracts.agents import ModelQuote

    base = dict(
        model_id="m",
        input_tokens_upper_bound=1,
        max_output_tokens=1,
        cost_upper_bound_usd=0.1,
        price_table_sha256="d" * 64,
    )
    with pytest.raises(ValidationError):
        ModelQuote(**base, expires_at="2026-10-04T10:00:00")
    q = ModelQuote(**base, expires_at="2026-10-04T21:00:00+11:00")
    assert q.expires_at == datetime.fromisoformat("2026-10-04T10:00:00+00:00")
    assert q.to_jsonable()["expires_at"].endswith("Z")


def test_every_published_schema_is_current_and_valid_draft_2020_12():
    assert check_schemas_current() == []
    for model in TOP_LEVEL_CONTRACTS.values():
        jsonschema.Draft202012Validator.check_schema(schema_for(model))


def test_loc_to_field_formats_indices():
    assert loc_to_field(("pipe", "centreline", 128, "x")) == "pipe.centreline[128].x"
    assert loc_to_field(()) == "$"


def test_canonical_json_is_order_independent_and_rejects_nan():
    assert canonical_json_bytes({"b": 1, "a": [1, 2]}) == canonical_json_bytes(
        {"a": [1, 2], "b": 1}
    )
    with pytest.raises(ValueError):
        canonical_json_bytes({"x": float("nan")})
