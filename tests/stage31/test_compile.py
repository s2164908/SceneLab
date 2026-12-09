from __future__ import annotations

import json
from collections import deque
from decimal import Decimal

import pytest

from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.paths import repo_root
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import GoalCompiler, SampleRejections, field_wise_majority
from scenelab.stage31.core import CompileError, ModelRefusal, Task


def _task() -> Task:
    return Task(
        task_id="c1-c",
        capability=1,
        task_kind="C",
        prompt="Drop a PVC ball on concrete.",
        truth={"capability": 1},
        expected_outcome="REACHED_GOAL",
    )


def test_field_wise_majority_recurses_and_keeps_lists_atomic() -> None:
    samples = [
        {"header": {"a": 1, "b": 2}, "parts": [1, 2]},
        {"header": {"a": 1, "b": 3}, "parts": [1, 2]},
        {"header": {"a": 4, "b": 2}, "parts": [1, 3]},
    ]
    merged, ties = field_wise_majority(samples)
    assert merged == {"header": {"a": 1, "b": 2}, "parts": [1, 2]}
    assert ties == ()


def test_three_way_tie_is_a_compile_failure() -> None:
    samples = [
        {"value": 3},
        {"value": 1},
        {"value": 2},
    ]
    with pytest.raises(Exception, match="no strict majority"):
        field_wise_majority(samples)


def test_compiler_takes_three_samples_and_repairs_one_invalid_sample() -> None:
    replies = deque(
        [
            '{"capability": 1, "height": 1.0}',
            '{"capability": 1, "height": 1.0}',
            '{"capability": 1, "height": 0.9, "bad": true}',
            '{"capability": 1, "height": 1.0}',
        ]
    )

    def call(_role_call):
        return replies.popleft(), Cost(calls=1, usd=Decimal("0.01"))

    def validate(value):
        if "bad" in value:
            raise ValueError("unknown field bad")
        return value

    result = GoalCompiler(
        call=call,
        validator=validate,
        reply_schema={"type": "object"},
        max_output_tokens=100,
    ).compile(_task())
    assert result.goal == {
        "capability": 1,
        "goal_id": "c1-c",
        "height": 1.0,
        "prompt_sha256": _task().prompt_sha256,
        "source_wordings": {"task": "Drop a PVC ball on concrete."},
    }
    assert result.cost.calls == 4
    assert [sample.attempts for sample in result.samples] == [1, 1, 2]


def test_compiler_refuses_a_model_refusal_without_retrying() -> None:
    calls = 0

    def call(_role_call):
        nonlocal calls
        calls += 1
        return "", Cost(calls=1)

    with pytest.raises(ModelRefusal):
        GoalCompiler(
            call=call,
            validator=lambda value: value,
            max_output_tokens=100,
        ).compile(_task())
    assert calls == 1


def test_compiler_preserves_a_typed_unsupported_capability_rejection() -> None:
    def call(_role_call):
        return '{"capability": 1}', Cost(calls=1)

    def reject(_value):
        raise CapabilityRejection(
            kind="actor",
            value="side_grasper_v1",
            pointer="/actors/0/actor_type",
            supported=("pvc_ball_v1",),
        )

    with pytest.raises(CapabilityRejection):
        GoalCompiler(
            call=call,
            validator=reject,
            max_output_tokens=100,
        ).compile(_task())


def test_compiler_fails_when_two_samples_never_validate() -> None:
    replies = deque(
        [
            "{}",
            "{}",
            '{"ok": true}',
            "{}",
            "{}",
        ]
    )

    def call(_role_call):
        return replies.popleft(), Cost(calls=1)

    def validate(value):
        if not value.get("ok"):
            raise ValueError("ok required")
        return value

    with pytest.raises(Exception, match="1/3"):
        GoalCompiler(
            call=call,
            validator=validate,
            max_output_tokens=100,
        ).compile(_task())


def test_prompts_are_json_data_and_schema_is_in_the_system_text() -> None:
    seen = []

    def call(role_call):
        seen.append(role_call)
        return json.dumps({"capability": 1}), Cost(calls=1)

    GoalCompiler(
        call=call,
        validator=lambda value: value,
        reply_schema={"type": "object", "title": "Goal"},
        max_output_tokens=100,
    ).compile(_task())
    assert json.loads(seen[0].blocks[0]["text"]) == {"task_prompt": "Drop a PVC ball on concrete."}
    assert '"title":"Goal"' in seen[0].system


def test_normalise_goal_orders_set_like_lists_canonically() -> None:
    from scenelab.stage31.compile import normalise_goal

    reply = {
        "actors": [
            {"actor_id": "pedestrian", "actions": ["walk", "stop"]},
            {"actor_id": "car", "actions": ["drive", "brake"]},
        ],
        "hazards": [
            {"kind": "protected_actor", "actor_id": "pedestrian"},
            {"kind": "obstruction", "object_id": "obstruction"},
        ],
        "protected_actor_ids": ["pedestrian", "pedestrian"],
    }
    flipped = {**reply, "hazards": list(reversed(reply["hazards"]))}
    first = normalise_goal(json.loads(json.dumps(reply)))
    second = normalise_goal(json.loads(json.dumps(flipped)))
    assert first == second
    assert [a["actor_id"] for a in first["actors"]] == ["car", "pedestrian"]
    assert first["hazards"][0]["kind"] == "obstruction"
    assert first["actors"][1]["actions"] == ["stop", "walk"]
    assert first["protected_actor_ids"] == ["pedestrian"]


def test_normalise_goal_leaves_malformed_rows_for_the_validator() -> None:
    from scenelab.stage31.compile import normalise_goal

    reply = {"actors": ["car"], "hazards": 3}
    assert normalise_goal(dict(reply)) == reply


def test_compiler_prompt_carries_the_rendered_grammar_and_tracks_the_tables() -> None:
    from scenelab.contracts.v3.grammar import HAZARDS_BY_CAPABILITY
    from scenelab.stage31.compile_guide import render_compile_guide
    from scenelab.stage31.prompts import load_prompt

    text, digest = load_prompt("compiler")
    guide = render_compile_guide()
    assert guide in text
    assert len(digest) == 64
    for number, hazards in HAZARDS_BY_CAPABILITY.items():
        assert f"capability {number} (" in guide
        for hazard in hazards:
            assert hazard in guide
    for code in ("SAFE_STOP_CLIFF", "REFUSED_WATER_ENTRY", "AVOIDED_SWEPT_CLEAR"):
        assert code in guide


def test_the_compile_guide_names_the_container_convention() -> None:
    """Lane C's open container (cap 2 `inside`): a live compile must produce the target `container`."""
    from pathlib import Path

    from scenelab.paths import repo_root
    from scenelab.stage31.compile_guide import render_compile_guide
    from scenelab.stage31.prompts import load_prompt
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    guide = render_compile_guide()
    assert "Container convention" in guide
    assert "target is exactly `container`" in guide
    for wall in ("container_wall_n", "container_wall_s", "container_wall_e", "container_wall_w"):
        assert wall in guide
    assert guide in load_prompt("compiler")[0]
    # The convention is what the reference goal of an `inside` task states.
    task_set = load_task_set(Path(repo_root() / "benchmarks" / "stage31" / "D.json"))
    inside = [
        spec.to_task()
        for spec in task_set.tasks
        if spec.capability == 2
        and any(
            item.get("kind") == "relation" and item.get("value") == "inside"
            for item in spec.to_task().truth["required_elements"]
        )
    ]
    assert inside
    for task in inside:
        goal = build_reference(task)["goal"]
        assert [target["target_id"] for target in goal["targets"]] == ["container"]
        assert [row["target_id"] for row in goal["interactions"]] == ["container"]


def test_the_compile_guide_names_the_at_relation_target_and_stated_distance() -> None:
    from scenelab.stage31.compile_guide import render_compile_guide

    guide = render_compile_guide()
    assert "Relation at:" in guide
    assert "never an id you invent for the mark" in guide
    assert "tolerance_m (0.10)" in guide


def test_provider_outage_is_not_a_model_refusal() -> None:
    from types import SimpleNamespace

    from scenelab.stage31.core import Stage31InfraFailure
    from scenelab.stage31.model_io import ProviderOutcomeCall

    class Provider:
        def __init__(self, outcome: str) -> None:
            self.outcome = outcome
            self.records: list[SimpleNamespace] = []

        def __call__(self, call: object) -> tuple[str, Cost]:
            self.records.append(SimpleNamespace(outcome=self.outcome, error="Connection error."))
            return "", Cost(calls=1)

    for outcome in ("indeterminate", "rejected"):
        with pytest.raises(Stage31InfraFailure) as excinfo:
            ProviderOutcomeCall(Provider(outcome))(object())  # type: ignore[arg-type]
        assert excinfo.value.reason == "provider_outage"
    refused = ProviderOutcomeCall(Provider("refused"))(object())  # type: ignore[arg-type]
    assert refused[0] == ""
    ok = ProviderOutcomeCall(Provider("ok"))(object())  # type: ignore[arg-type]
    assert ok[0] == ""  # an empty ok reply is the compiler's refusal to judge, not an outage


def _numbers(text: str) -> set[float]:
    import re

    return {float(token) for token in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])", text)}


def _task_values() -> set[float]:
    """Numeric leaves of the C and D reference goals, apart from the system-filled safety policy."""
    from pathlib import Path

    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    values: set[float] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                if key not in {"safety_policy", "source_wordings", "prompt_sha256", "goal_id"}:
                    walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            values.add(float(node))

    root = Path(__file__).resolve().parents[2] / "benchmarks" / "stage31"
    for name in ("C.json", "D.json"):
        for task in load_task_set(root / name).tasks:
            walk(build_reference(task.to_task())["goal"])
    return values


def test_no_c_or_d_task_value_appears_in_a_rendered_prompt() -> None:
    """The prompt holds the grammar and neutral conventions, never a canonical task's numbers."""
    from scenelab.contracts.v3.grammar import snapshot
    from scenelab.stage31.prompts import ROLE_PROMPTS, load_prompt

    allowed = _numbers(json.dumps(snapshot()))
    leaked: dict[str, list[float]] = {}
    for role in ROLE_PROMPTS:
        text, _ = load_prompt(role)
        found = sorted(
            value
            for value in _numbers(text)
            if value in _task_values()
            and value not in allowed
            and not (value.is_integer() and 0 <= value <= 9)
        )
        if found:
            leaked[role] = found
    assert leaked == {}


def test_the_compile_guide_places_a_fast_cars_crossing_before_its_route_end_braking() -> None:
    from scenelab.stage31.compile_guide import CONVENTIONS, render_compile_guide

    guide = render_compile_guide()
    assert (
        "A protected crossing the request gives no z for sits at z = 45 for car speeds below 11 m/s"
        in guide
    )
    assert "at z = 40 at 11 m/s and above" in guide
    assert "before it brakes for the end of the route" in guide
    assert CONVENTIONS["crossing_z_fast_m"] < CONVENTIONS["crossing_z_m"]
    # 12 m/s needs about 12 m to stop: the crossing is passed before the braking for the end of the route
    # starts, on the guide's own default 55 m route
    assert CONVENTIONS["crossing_z_fast_m"] + 12.0 < CONVENTIONS["car_distance_m"]


def _scripted(replies: list[str]):
    queue = deque(replies)
    feedback: list[str | None] = []

    def call(role_call):
        feedback.append(
            next((b["text"] for b in role_call.blocks if "validation_error" in b["text"]), None)
        )
        return queue.popleft(), Cost(calls=1, usd=Decimal("0.01"))

    def validate(value):
        if value.get("action") == "speed_fraction_min_0.9":
            raise CapabilityRejection(
                kind="action",
                value="speed_fraction_min_0.9",
                pointer="/actors/0/actions/3",
                supported=("brake", "drive", "lane_change"),
            )
        return value

    return call, validate, feedback, queue


GOOD = '{"capability": 8, "action": "drive"}'
BAD = '{"capability": 8, "action": "speed_fraction_min_0.9"}'


def test_one_rejecting_sample_gets_its_repair_turn_and_the_compile_goes_on() -> None:
    """DEC-101: the live d8-3 triple: one sample invented an action; the other two were fine."""
    call, validate, feedback, queue = _scripted([BAD, GOOD, GOOD, GOOD])  # sample 0 repaired
    result = GoalCompiler(call=call, validator=validate, max_output_tokens=100).compile(_task())
    assert result.goal["action"] == "drive" and len(result.samples) == 3
    assert [s.valid for s in result.samples] == [True, True, True]
    assert result.samples[0].attempts == 2
    # the repair turn named the rejected value and the supported values
    assert feedback[0] is None and feedback[1] is not None
    assert "speed_fraction_min_0.9" in feedback[1] and "lane_change" in feedback[1]
    assert "/actors/0/actions/3" in feedback[1]
    assert not queue


def test_one_sample_that_still_rejects_after_repair_is_a_compile_error_not_unsupported() -> None:
    call, validate, _feedback, _queue = _scripted([BAD, BAD, GOOD, GOOD])
    with pytest.raises(CompileError, match=r"only 2/3 compile samples were valid") as raised:
        GoalCompiler(call=call, validator=validate, max_output_tokens=100).compile(_task())
    assert not isinstance(raised.value, CapabilityRejection)


def test_two_samples_that_still_reject_after_repair_make_the_compile_unsupported() -> None:
    call, validate, _feedback, queue = _scripted([BAD, BAD, GOOD, BAD, BAD])
    with pytest.raises(SampleRejections) as raised:
        GoalCompiler(call=call, validator=validate, max_output_tokens=100).compile(_task())
    error = raised.value
    assert isinstance(error, CapabilityRejection)
    # the first rejecting sample's fields, and every rejecting sample recorded
    assert (error.kind, error.value, error.pointer) == (
        "action",
        "speed_fraction_min_0.9",
        "/actors/0/actions/3",
    )
    assert error.supported == ("brake", "drive", "lane_change")
    assert [row["sample"] for row in error.rejections] == [0, 2]
    assert "2 of 3 samples rejected after repair" in str(error)
    assert not queue


def test_three_rejecting_samples_are_unsupported_and_all_recorded() -> None:
    call, validate, _feedback, queue = _scripted([BAD] * 6)
    with pytest.raises(SampleRejections) as raised:
        GoalCompiler(call=call, validator=validate, max_output_tokens=100).compile(_task())
    assert [row["sample"] for row in raised.value.rejections] == [0, 1, 2]
    assert not queue


def test_the_compile_guides_default_walk_fits_the_episode_and_equals_the_references() -> None:
    """Caps 5-7, DEC-107: with nothing stated the guide's command is the reference factory's (30 m at 1.2 m/s), and a
    walk of that length ends inside the 30 s episode with time to stop. Live C on int 139 planned 30 m at 1.0 m/s from
    the old default (35 m / 1.0 m/s) and every control ran out of episode 2.1-2.4 m short of the goal."""
    from scenelab.stage31.compile_guide import CONVENTIONS, render_compile_guide
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    episode_s = 30.0
    assert (
        CONVENTIONS["straight_distance_m"] / CONVENTIONS["walk_speed_m_s"]
        <= CONVENTIONS["episode_walk_s"]
    )
    assert CONVENTIONS["episode_walk_s"] <= episode_s - 4.0  # the start and the stop at the goal
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json")
    for spec in task_set.tasks:
        if spec.capability in {5, 6, 7}:
            command = build_reference(spec.to_task())["goal"]["command"]
            assert command["speed_m_s"] == CONVENTIONS["walk_speed_m_s"], spec.task_id
            assert command["distance_m"] == CONVENTIONS["straight_distance_m"], spec.task_id
    guide = render_compile_guide()
    assert "Every episode lasts 30 s, so the command must finish within\n  25 s" in guide
    assert "with a distance but no speed, speed_m_s = the larger of 1.2 and distance / 25" in guide
    assert "with a speed but no distance, distance_m = the smaller of 30 and\n  25 x speed" in guide
    assert "with both, as the request states" in guide


HUMANOID_WALK = (0.8, 1.4)
JACKAL = (0.0, 1.2)


@pytest.mark.parametrize(
    ("speed", "distance", "speed_range", "expected"),
    [
        # neither stated: the references' command
        (None, None, HUMANOID_WALK, (1.2, 30.0)),
        (None, None, JACKAL, (1.2, 30.0)),
        # a distance, no speed: fast enough to cover it in 25 s, within the actor's range
        (None, 20.0, HUMANOID_WALK, (1.2, 20.0)),
        (None, 32.5, HUMANOID_WALK, (1.3, 32.5)),
        (None, 50.0, HUMANOID_WALK, (1.4, 50.0)),
        (None, 40.0, JACKAL, (1.2, 40.0)),
        # a speed, no distance: short enough to cover at that speed in 25 s
        (0.8, None, HUMANOID_WALK, (0.8, 20.0)),
        (1.0, None, HUMANOID_WALK, (1.0, 25.0)),
        (1.35, None, HUMANOID_WALK, (1.35, 30.0)),
        # both stated: the request rules, no clamp
        (1.0, 30.0, HUMANOID_WALK, (1.0, 30.0)),
        (0.8, 40.0, HUMANOID_WALK, (0.8, 40.0)),
    ],
)
def test_the_caps_5_to_7_default_command_is_coverable_within_the_episode_both_ways(
    speed, distance, speed_range, expected
) -> None:
    from scenelab.stage31.compile_guide import CONVENTIONS, default_walk_command

    got = default_walk_command(speed, distance, speed_range)
    assert got == pytest.approx(expected)
    if speed is None or distance is None:
        # coverable within 25 s, unless the stated distance is beyond the actor even at its top speed
        fits = got[1] / got[0] <= CONVENTIONS["episode_walk_s"] + 1e-9
        assert fits or got[0] == speed_range[1]


def test_the_compile_guide_names_the_open_value_defaults_the_references_use() -> None:
    """DEC-109: a value the structure requires and the request does not state takes a default the guide lists, and
    every default is the reference factory's: a 0.25 m hurdle (reference_factory.py, scene_factory.py), the water's near
    shore from a stated dry-ground distance (the shoreline pin), never the command.  The reference's 3.2 m/s run speed is
    not listed: it is a canonical C task's number (the leakage test)."""
    from scenelab.stage31.compile_guide import CONVENTIONS, render_compile_guide
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    d_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "D.json")
    spec = next(
        s for s in d_set.tasks if s.task_id == "s31-d3-3"
    )  # states neither a speed nor a height
    goal = build_reference(spec.to_task())["goal"]
    assert "hurdle_run_speed_m_s" not in CONVENTIONS
    assert goal["parameters"]["hurdle_height_m"] == CONVENTIONS["hurdle_height_m"] == 0.25
    guide = render_compile_guide()
    assert "takes the default written here" in guide
    # a required value with no default listed (the cap 3 run speed) is left out, not chosen: with the general rule
    # alone, d3-3's three samples split 1.2 / 3.0 / omitted (6 of 10 compiles had no strict majority)
    assert "where none is written (the cap 3 run speed), leave the field out" in guide.replace(
        "\n  ", " "
    )
    assert '"height_m": <from the request, else 0.25>' in guide
    assert "dry ground" in guide and "near shore" in guide
