"""The T19 evaluation controls: A-F flags, matched randomised schedule, resumable ledger, metrics.

Everything here is offline except the last tests, which run the real pipeline against disposable
PostgreSQL with the simulated executor. Nothing in this module is evidence about a real A/B result.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from scenelab import cli
from scenelab.agents.goal_compiler import CompiledGoal, reference_goal
from scenelab.contracts.agents import SearchResult
from scenelab.contracts.goals import Question
from scenelab.contracts.runs import BudgetLimits
from scenelab.eval.conditions import EQUAL_PROFILE, ConditionConfig, all_conditions
from scenelab.eval.harness import (
    ENGINEERING_SUITE,
    EVALUATION_SEED,
    GENERATION_SEEDS,
    HELDOUT_SUITE,
    BenchmarkCase,
    LedgerMismatch,
    PipelineRunner,
    RunLedger,
    SuiteError,
    build_schedule,
    load_suite,
    run_benchmark,
)
from scenelab.eval.metrics import (
    condition_metrics,
    encode_raw,
    paired_differences,
    recompute_from_raw,
    summarize_results,
)
from scenelab.eval.mvp import MVP_DEFECTS, CaseResult
from scenelab.eval.offline_model import OfflineDefectModel
from scenelab.eval.report import estimate_pilot_capacity, verify_report, write_report
from scenelab.orchestration.replay import FINAL_SEEDS

REPO = Path(__file__).resolve().parents[2]
GOAL_PROMPT = json.loads((REPO / "fixtures" / "goals" / "pipe20.json").read_text("utf-8"))["prompt"]


def _result(
    case_id: str = "eng-geometry-short-pipe",
    *,
    condition: str = "A",
    seed: int = 11,
    status: str = "FAILED",
    accepted: bool = False,
    repaired: bool = False,
    defect_id: str = "geometry_short_pipe",
    defect_class: str = "geometry",
    before: float | None = 18.0,
    after: float | None = None,
    **extra: Any,
) -> CaseResult:
    return CaseResult(
        defect_id=defect_id,
        defect_class=defect_class,
        condition=condition,
        seed=seed,
        run_id=uuid.uuid4(),
        status=status,
        accepted=accepted,
        repaired=repaired,
        designated_metric="pipe_length_m",
        before_value=before,
        after_value=after,
        target_value=20.0,
        case_id=case_id,
        **extra,
    )


# --- A-F flags and the shared profile -------------------------------------------------------- #
@pytest.mark.parametrize(
    ("name", "flags"),
    [
        # compile repair, rich feedback, vision trajectories, branching, search, ensemble
        ("A", (True, False, 0, False, False, False)),
        ("B", (True, True, 0, False, False, False)),
        ("C", (True, True, 1, False, False, False)),
        ("D", (True, True, 1, True, False, False)),
        ("E", (True, True, 1, True, True, False)),
        ("F", (True, True, 3, True, True, True)),
    ],
)
def test_condition_flags_match_the_plan_section_six_table(name, flags):  # type: ignore[no-untyped-def]
    config = ConditionConfig.for_condition(name)
    assert config.condition == name
    assert (
        config.compile_repair,
        config.rich_execution_feedback,
        config.vision_trajectories,
        config.branching_tournament,
        config.targeted_search,
        config.ensemble_meta_review,
    ) == flags


def test_every_condition_shares_one_resource_and_acceptance_profile():
    profiles = [ConditionConfig.for_condition(name).profile for name in all_conditions()]
    assert all(profile == profiles[0] for profile in profiles)
    limits = BudgetLimits()
    assert EQUAL_PROFILE["candidate_cap"] == limits.candidate_cap
    assert EQUAL_PROFILE["exploration_rounds"] == limits.exploration_rounds
    assert EQUAL_PROFILE["wall_time_s"] == limits.wall_time_s
    assert EQUAL_PROFILE["inference_usd"] == limits.inference_usd
    assert EQUAL_PROFILE["unity_worker_s"] == limits.unity_worker_s
    assert EQUAL_PROFILE["generation_concurrency"] == 1
    assert tuple(EQUAL_PROFILE["final_replay_seeds"]) == FINAL_SEEDS  # type: ignore[arg-type]


def test_a_condition_profile_cannot_be_altered_through_another_condition():
    config = ConditionConfig.for_condition("A")
    config.profile["candidate_cap"] = 99
    assert (
        ConditionConfig.for_condition("B").profile["candidate_cap"]
        == EQUAL_PROFILE["candidate_cap"]
    )


def test_the_final_assessor_is_hidden_from_a_and_b_generation_only():
    hidden = {
        name: ConditionConfig.for_condition(name).final_assessor_hidden_from_generation
        for name in all_conditions()
    }
    assert hidden == {"A": True, "B": True, "C": False, "D": False, "E": False, "F": False}


# --- frozen suites ------------------------------------------------------------------------- #
def test_engineering_suite_has_the_four_documented_fixtures():
    suite = load_suite(ENGINEERING_SUITE)
    assert [case.kind for case in suite.cases] == ["clean", "defect", "defect", "defect"]
    assert {case.defect_id for case in suite.cases if case.defect_id} == set(MVP_DEFECTS)
    assert all(case.split == "engineering" for case in suite.cases)
    # All four share the same prompt; only the hidden initial-spec label differs.
    assert {case.prompt for case in suite.cases} == {GOAL_PROMPT}


def test_defect_labels_and_answers_never_appear_in_any_prompt():
    leaks = [
        *MVP_DEFECTS,
        "short_pipe",
        "no_entry",
        "short_route",
        "entry proxy",
        "entry-proxy",
        "waypoint",
        "18 m",
        "18 metres",
        "z18",
        "seeded",
        "defect",
    ]
    for path in (ENGINEERING_SUITE, HELDOUT_SUITE):
        for case in load_suite(path).cases:
            lowered = case.prompt.lower()
            assert [word for word in leaks if word.lower() in lowered] == [], case.case_id


def test_heldout_suite_is_ten_unused_prompts_of_the_same_task_family():
    suite = load_suite(HELDOUT_SUITE)
    assert [case.case_id for case in suite.cases] == [f"heldout-{n:02d}" for n in range(1, 11)]
    assert all(case.kind == "heldout" and case.defect_id is None for case in suite.cases)
    prompts = [case.prompt for case in suite.cases]
    assert len(set(prompts)) == 10
    engineering = {case.prompt for case in load_suite(ENGINEERING_SUITE).cases}
    assert not set(prompts) & engineering
    for prompt in engineering:
        assert all(prompt not in text and text not in prompt for text in prompts)
    required = {
        "the 20 m physical target": r"\b20 ?(m|metres?|meters?)\b",
        "a 1 m inner radius": r"\b1 ?(m|metre|meter)\b.{0,12}\binner radius|\binner radius (of )?1\b",
        "a dark metallic interior": r"(?=.*\bdark\b)(?=.*\bmetal)",
        "weak robot lights": r"\b(weak|faint)\b.{0,20}\bheadlights?\b",
        "a bright exterior": r"\b(bright|sunlit|sunny|daylit|daylight)\b",
        "no wall contact": r"\b(without|never|no|not|must not)\b.{0,40}\b(touch|contact|scrap)",
        "5 cm clearance": r"\b5 ?cm\b",
        "autonomous motion": r"\b(autonomous|by itself|on its own|unaided|no human control|drives itself)",
        "three views": r"\b(three|3)\b.{0,40}\b(views?|cameras?)\b|\b(chase)\b",
        "Unity URP": r"\bURP\b|Universal Render Pipeline",
    }
    for case in suite.cases:
        missing = [
            label
            for label, pattern in required.items()
            if not re.search(pattern, case.prompt, re.IGNORECASE | re.DOTALL)
        ]
        assert missing == [], f"{case.case_id} lost: {missing}"


def test_suite_hashes_pin_the_exact_bytes():
    suite = load_suite(HELDOUT_SUITE)
    import hashlib

    assert suite.sha256 == hashlib.sha256(HELDOUT_SUITE.read_bytes()).hexdigest()
    assert load_suite(ENGINEERING_SUITE).sha256 != suite.sha256


def test_the_preregistered_fallback_is_the_first_five_prompts():
    suite = load_suite(HELDOUT_SUITE)
    fallback = suite.fallback()
    assert [case.case_id for case in fallback.cases] == [f"heldout-{n:02d}" for n in range(1, 6)]
    assert fallback.sha256 != suite.sha256


def test_a_malformed_suite_is_refused(tmp_path):  # type: ignore[no-untyped-def]
    good = {
        "case_id": "x",
        "defect_id": None,
        "fixture": "pipe20",
        "kind": "heldout",
        "prompt": "p",
        "split": "heldout",
    }
    cases = {
        "duplicate id": [good, good],
        "defect label on a held-out case": [{**good, "defect_id": "geometry_short_pipe"}],
        "unknown defect": [{**good, "kind": "defect", "split": "engineering", "defect_id": "nope"}],
        "empty prompt": [{**good, "prompt": ""}],
        "extra field": [{**good, "answer": "20"}],
    }
    for label, rows in cases.items():
        path = tmp_path / "bad.jsonl"
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        with pytest.raises(SuiteError):
            load_suite(path)
        assert label


# --- schedule ------------------------------------------------------------------------------- #
def test_engineering_ab_schedule_has_exactly_24_slots():
    suite = load_suite(ENGINEERING_SUITE)
    schedule = build_schedule(suite, ["A", "B"])
    assert len(schedule) == 24 == 4 * 3 * 2
    assert len({slot.key for slot in schedule}) == 24
    assert {slot.seed for slot in schedule} == set(GENERATION_SEEDS) == {11, 22, 33}


def test_heldout_schedule_is_180_slots_with_a_frozen_90_slot_fallback():
    suite = load_suite(HELDOUT_SUITE)
    conditions = all_conditions()
    assert len(build_schedule(suite, conditions)) == 10 * 3 * 6 == 180
    assert len(build_schedule(suite.fallback(), conditions)) == 5 * 3 * 6 == 90


def test_matched_blocks_hold_every_condition_once_with_the_same_seed():
    suite = load_suite(ENGINEERING_SUITE)
    schedule = build_schedule(suite, ["A", "B"])
    blocks: dict[int, list[Any]] = {}
    for slot in schedule:
        blocks.setdefault(slot.block, []).append(slot)
    assert len(blocks) == 12
    for slots in blocks.values():
        assert sorted(slot.condition for slot in slots) == ["A", "B"]
        assert len({(slot.case_id, slot.seed) for slot in slots}) == 1
        assert [slot.position for slot in slots] == [0, 1]


def test_condition_order_is_randomised_but_reproducible():
    suite = load_suite(ENGINEERING_SUITE)
    first = build_schedule(suite, ["A", "B"])
    assert first == build_schedule(suite, ["A", "B"])
    assert first == build_schedule(suite, ["B", "A"]), "the listed order must not matter"
    first_conditions = {slot.condition for slot in first if slot.position == 0}
    assert first_conditions == {"A", "B"}, "both orders occur across the 12 matched blocks"
    other = build_schedule(suite, ["A", "B"], evaluation_seed=EVALUATION_SEED + 1)
    assert [slot.key for slot in other] != [slot.key for slot in first]
    assert sorted(slot.key for slot in other) == sorted(slot.key for slot in first)


def test_replicates_select_the_leading_generation_seeds():
    suite = load_suite(ENGINEERING_SUITE)
    assert {slot.seed for slot in build_schedule(suite, ["A"], replicates=1)} == {11}
    with pytest.raises(ValueError, match="replicates"):
        build_schedule(suite, ["A"], replicates=4)


# --- resumable ledger -------------------------------------------------------------------------- #
def _runner(calls: list[str], *, crash_on: str | None = None):  # type: ignore[no-untyped-def]
    def run(case: BenchmarkCase, slot: Any) -> CaseResult:
        calls.append(slot.key)
        if crash_on is not None and slot.key == crash_on:
            raise RuntimeError("the worker disappeared")
        accepted = slot.condition == "B"
        return _result(
            case.case_id,
            condition=slot.condition,
            seed=slot.seed,
            status="ACCEPTED" if accepted else "FAILED",
            accepted=accepted,
        )

    return run


def test_every_slot_is_recorded_including_a_crashed_one(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    schedule = build_schedule(suite, ["A", "B"])
    crash = schedule[5].key
    calls: list[str] = []
    outcome = run_benchmark(
        suite,
        ["A", "B"],
        3,
        runner=_runner(calls, crash_on=crash),
        ledger_path=tmp_path / "l.jsonl",
    )
    assert outcome.complete and len(outcome.results) == 24 and len(calls) == 24
    crashed = [result for result in outcome.results if result.error]
    assert [result.status for result in crashed] == ["ERROR"]
    assert "RuntimeError: the worker disappeared" in (crashed[0].error or "")
    assert not crashed[0].accepted


def test_a_stopped_benchmark_resumes_without_repeating_finished_slots(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "l.jsonl"
    calls: list[str] = []
    first = run_benchmark(
        suite, ["A", "B"], 3, runner=_runner(calls), ledger_path=ledger, max_runs=10
    )
    assert not first.complete and len(first.results) == 10 and len(first.remaining) == 14
    second = run_benchmark(suite, ["A", "B"], 3, runner=_runner(calls), ledger_path=ledger)
    assert second.complete and len(second.results) == 24
    assert len(calls) == 24 and len(set(calls)) == 24, "no slot ran twice"
    third_calls: list[str] = []
    third = run_benchmark(suite, ["A", "B"], 3, runner=_runner(third_calls), ledger_path=ledger)
    assert third.complete and third_calls == []


def test_a_ledger_belonging_to_another_configuration_is_refused(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "l.jsonl"
    run_benchmark(suite, ["A", "B"], 1, runner=_runner([]), ledger_path=ledger)
    with pytest.raises(LedgerMismatch):
        run_benchmark(suite, ["A", "B", "C"], 1, runner=_runner([]), ledger_path=ledger)
    with pytest.raises(LedgerMismatch):
        run_benchmark(
            suite, ["A", "B"], 1, runner=_runner([]), ledger_path=ledger, evaluation_seed=1
        )


def test_a_ledger_records_its_search_setup_and_refuses_a_change_of_it(tmp_path):  # type: ignore[no-untyped-def]
    """Without search the header is the one it always was, so a paused ledger such as
    engineering-v1-df resumes unchanged. Switching search on or off, or changing its setup, inside
    one ledger would change E's and F's treatment between slots, so it is refused (WS3 #5)."""
    suite = load_suite(ENGINEERING_SUITE)
    plain, searched = tmp_path / "plain.jsonl", tmp_path / "searched.jsonl"
    setup = {
        "query": "model",
        "template_sha256": "a" * 64,
        "domains": ["docs.unity3d.com"],
        "max_results": 3,
    }
    first = run_benchmark(suite, ["D", "F"], 1, runner=_runner([]), ledger_path=plain, max_runs=1)
    assert "search" not in first.header
    with pytest.raises(LedgerMismatch, match="search"):
        run_benchmark(suite, ["D", "F"], 1, runner=_runner([]), ledger_path=plain, search=setup)
    second = run_benchmark(
        suite, ["D", "F"], 1, runner=_runner([]), ledger_path=searched, search=setup, max_runs=1
    )
    assert second.header["search"] == setup
    resumed = run_benchmark(
        suite, ["D", "F"], 1, runner=_runner([]), ledger_path=searched, search=setup
    )
    assert resumed.complete
    with pytest.raises(LedgerMismatch, match="search"):
        run_benchmark(suite, ["D", "F"], 1, runner=_runner([]), ledger_path=searched)
    changed = {**setup, "template_sha256": "b" * 64}
    with pytest.raises(LedgerMismatch, match="search"):
        run_benchmark(
            suite, ["D", "F"], 1, runner=_runner([]), ledger_path=searched, search=changed
        )


@pytest.mark.parametrize(
    "changed_endpoint", [None, "http://127.0.0.1:9999", "http://127.0.0.1:8888/other"]
)
def test_changed_effective_discovery_refuses_search_enabled_resume(  # type: ignore[no-untyped-def]
    tmp_path, monkeypatch, changed_endpoint
):
    """A resumed campaign must not change discovery service, even with identical query settings."""
    import httpx

    from scenelab.agents.search import HttpSearchFetcher, SearchAgent

    monkeypatch.delenv("SCENELAB_SEARXNG_URL", raising=False)
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "searched.jsonl"
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(202))) as client:
        original = SearchAgent(
            None, HttpSearchFetcher(client=client, searxng_url="http://127.0.0.1:8888")
        )
        same = SearchAgent(
            None, HttpSearchFetcher(client=client, searxng_url="http://127.0.0.1:8888/")
        )
        changed = SearchAgent(None, HttpSearchFetcher(client=client, searxng_url=changed_endpoint))
        run_benchmark(
            suite,
            ["E", "F"],
            1,
            runner=_runner([]),
            ledger_path=ledger,
            search=original.frozen_inputs(),
            max_runs=1,
        )
        # Normalizing the same endpoint is not a treatment change.
        resumed = run_benchmark(
            suite,
            ["E", "F"],
            1,
            runner=_runner([]),
            ledger_path=ledger,
            search=same.frozen_inputs(),
            max_runs=1,
        )
        assert len(resumed.results) == 2
        with pytest.raises(LedgerMismatch, match="search"):
            run_benchmark(
                suite,
                ["E", "F"],
                1,
                runner=_runner([]),
                ledger_path=ledger,
                search=changed.frozen_inputs(),
            )


def test_the_ledger_header_pins_the_prompts_and_the_visual_gate(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    """A campaign records every prompt's hash and the V that judges it; a resume under another
    evolution prompt or another V is refused instead of silently mixing treatments (DEC-9, DEC-16)."""
    from scenelab.agents import visual_gate
    from scenelab.agents.prompts import load_prompt_template
    from scenelab.eval.harness import frozen_inputs
    from scenelab.eval.pipeline_support import simulation_policy
    from scenelab.orchestration.pipeline import (
        UNCALIBRATED_CALIBRATION_SHA256,
        UNCALIBRATED_RUBRIC_SHA256,
    )
    from scenelab.policy import load_policy

    # DEC-44: with the live critic on Claude Haiku 5.5 a real campaign records visual-gate-v2...
    live = frozen_inputs(policy=load_policy())
    assert (live["visual_gate_rubric_sha256"], live["visual_gate_calibration_sha256"]) == (
        visual_gate.FROZEN_V2_RUBRIC_SHA256,
        visual_gate.FROZEN_V2_CALIBRATION_SHA256,
    )
    # ...and with V1's own critic, V1.
    monkeypatch.setattr(visual_gate, "critic_is_vs", lambda: True)
    real = frozen_inputs(policy=load_policy())
    assert real["prompt_templates_sha256"]["evolution"] == load_prompt_template("evolution").sha256
    assert (real["visual_gate_rubric_sha256"], real["visual_gate_calibration_sha256"]) == (
        visual_gate.FROZEN_RUBRIC_SHA256,
        visual_gate.FROZEN_CALIBRATION_SHA256,
    )
    rehearsal = frozen_inputs(policy=simulation_policy())
    assert (
        rehearsal["visual_gate_rubric_sha256"],
        rehearsal["visual_gate_calibration_sha256"],
    ) == (
        UNCALIBRATED_RUBRIC_SHA256,
        UNCALIBRATED_CALIBRATION_SHA256,
    )
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "pinned.jsonl"
    run_benchmark(suite, ["D"], 1, runner=_runner([]), ledger_path=ledger, frozen=real, max_runs=1)
    other_prompt = {
        **real,
        "prompt_templates_sha256": {**real["prompt_templates_sha256"], "evolution": "0" * 64},
    }
    with pytest.raises(LedgerMismatch):
        run_benchmark(suite, ["D"], 1, runner=_runner([]), ledger_path=ledger, frozen=other_prompt)
    with pytest.raises(LedgerMismatch):
        run_benchmark(suite, ["D"], 1, runner=_runner([]), ledger_path=ledger, frozen=rehearsal)


def test_a_torn_final_line_is_dropped_and_the_slot_reruns(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "l.jsonl"
    run_benchmark(suite, ["A"], 1, runner=_runner([]), ledger_path=ledger, max_runs=3)
    with ledger.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write('{"type": "slot", "slot": {"case_id": "eng-')  # killed mid-write
    calls: list[str] = []
    outcome = run_benchmark(suite, ["A"], 1, runner=_runner(calls), ledger_path=ledger)
    assert outcome.complete and len(outcome.results) == 4 and len(calls) == 1
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert all(json.loads(line) for line in lines), "the torn line is gone"


def test_a_corrupt_line_in_the_middle_is_fatal(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "l.jsonl"
    run_benchmark(suite, ["A"], 1, runner=_runner([]), ledger_path=ledger)
    lines = ledger.read_text(encoding="utf-8").splitlines()
    lines[2] = "{not json"
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        RunLedger.open(ledger, header={"type": "header"})


# --- metrics --------------------------------------------------------------------------------- #
def test_denominators_keep_failures_errors_and_budget_stops():
    clean = _result(
        "eng-clean-reference",
        status="ACCEPTED",
        accepted=True,
        defect_id="clean_reference",
        defect_class="none",
        before=20.0,
    )
    results = [
        clean,
        _result(status="FAILED"),
        _result(status="STOPPED_BUDGET"),
        _result(status="ERROR", error="RuntimeError: boom"),
    ]
    (row,) = condition_metrics(results)
    assert (row.started, row.accepted, row.failed, row.budget_stopped, row.errors) == (
        4,
        1,
        2,
        1,
        1,
    )
    assert row.autonomous_acceptance_rate == 0.25


def test_repair_efficacy_counts_non_repairs_and_excludes_clean_cases():
    clean = _result(
        "eng-clean-reference",
        status="ACCEPTED",
        accepted=True,
        defect_id="clean_reference",
        defect_class="none",
        before=20.0,
    )
    results = [
        clean,
        _result(condition="B", status="ACCEPTED", accepted=True, repaired=True, after=20.0),
        _result(condition="B", seed=22, status="FAILED", before=18.0, after=None),
        _result(
            "eng-motion-short-route",
            condition="B",
            status="ACCEPTED",
            accepted=True,
            repaired=True,
            defect_id="motion_short_route",
            defect_class="motion",
            before=18.0,
            after=21.0,
        ),
    ]
    rows = {row.condition: row for row in condition_metrics(results)}
    assert rows["B"].started == 3 and rows["B"].defect_started == 3
    assert rows["B"].repaired == 2 and rows["B"].repair_efficacy == pytest.approx(2 / 3)
    assert rows["A"].defect_started == 0 and rows["A"].repair_efficacy == 0.0
    assert rows["B"].repair_deltas == {
        "geometry_short_pipe": [2.0],
        "motion_short_route": [3.0],
    }


def test_first_pass_hard_success_reports_run_and_per_candidate_rates():
    results = [
        _result(condition="D", initial_candidates=3, initial_hard_pass=1),
        _result(condition="D", seed=22, initial_candidates=3, initial_hard_pass=0),
        _result(condition="A", initial_candidates=1, initial_hard_pass=1),
    ]
    rows = {row.condition: row for row in condition_metrics(results)}
    assert rows["D"].first_pass_hard_success == 1
    assert rows["D"].first_pass_run_rate == pytest.approx(1 / 2)
    assert rows["D"].first_pass_candidate_rate == pytest.approx(1 / 6)
    assert rows["A"].first_pass_run_rate == 1.0 and rows["A"].first_pass_candidate_rate == 1.0


def test_cost_and_time_include_failed_runs_and_never_reward_omitted_usage():
    results = [
        _result(
            condition="A",
            status="ACCEPTED",
            accepted=True,
            inference_usd=0.10,
            worker_seconds=120.0,
        ),
        _result(condition="A", seed=22, inference_usd=0.40, worker_seconds=240.0),
        _result(condition="A", seed=33, status="ERROR", error="x", inference_usd=0.05),
    ]
    (row,) = condition_metrics(results)
    assert row.inference_usd == pytest.approx(0.55)
    assert row.worker_seconds == pytest.approx(360.0)
    assert row.usd_per_accepted == pytest.approx(0.55), (
        "the failed spend is charged to the accepted run"
    )
    assert row.worker_minutes_per_accepted == pytest.approx(6.0)
    none_accepted = condition_metrics([_result(inference_usd=0.2)])[0]
    assert none_accepted.usd_per_accepted is None


def test_paired_differences_use_matched_blocks_and_report_unmatched_ones():
    results = []
    for seed in (11, 22, 33):
        results.append(_result(condition="A", seed=seed))
        results.append(
            _result(condition="B", seed=seed, status="ACCEPTED", accepted=True, repaired=True)
        )
    results.append(
        _result("eng-lighting-no-entry", condition="A", seed=11, defect_class="lighting")
    )
    paired = paired_differences(results, control="A", treatment="B")
    assert paired.blocks == 3 and paired.unmatched_blocks == 1
    assert paired.accepted_delta == pytest.approx(1.0)
    assert paired.repaired_delta == pytest.approx(1.0)
    assert [block["seed"] for block in paired.per_block] == [11, 22, 33]


def test_summary_is_recomputable_from_the_raw_records():
    results = [
        _result(condition="A", inference_usd=0.1, worker_seconds=100.0, initial_candidates=1),
        _result(condition="B", status="ACCEPTED", accepted=True, repaired=True, after=20.0),
        _result(condition="B", seed=22, status="STOPPED_BUDGET"),
    ]
    summary = summarize_results(results)
    again = summarize_results([CaseResult.from_dict(row) for row in encode_raw(results)])
    assert summary.as_dict() == again.as_dict()
    assert [row.as_dict() for row in recompute_from_raw(encode_raw(results))] == [
        row.as_dict() for row in summary.conditions
    ]
    assert summary.runs == 3
    assert [pair.treatment for pair in summary.paired] == ["B"]


def test_reports_are_written_and_verified_against_the_ledger(tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE)
    ledger = tmp_path / "ledger.jsonl"
    outcome = run_benchmark(suite, ["A", "B"], 3, runner=_runner([]), ledger_path=ledger)
    out = tmp_path / "report"
    write_report(out, outcome, suite=suite)
    assert {path.name for path in out.iterdir()} >= {"runs.csv", "summary.json", "summary.md"}
    report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert report["runs"] == 24 and report["simulated"] is False
    assert report["v_calibrated"] is False and "uncalibrated" in report["note"]
    assert [row["condition"] for row in report["conditions"]] == ["A", "B"]
    assert verify_report(out, ledger) == []
    # A hand-edited summary no longer matches the raw ledger.
    report["conditions"][0]["accepted"] = 12
    (out / "summary.json").write_text(json.dumps(report), encoding="utf-8")
    assert verify_report(out, ledger)


# --- admission ------------------------------------------------------------------------------ #
def _timed(seconds: list[float]) -> list[CaseResult]:
    return [_result(seed=11 + index, worker_seconds=value) for index, value in enumerate(seconds)]


def test_p90_is_nearest_rank_over_every_run_including_failures():
    report = estimate_pilot_capacity(_timed([float(n) for n in range(1, 11)]), 1000.0)
    assert report.p90_worker_s == 9.0


def test_admission_selects_the_full_schedule_when_p90_demand_fits():
    # 180 runs x 100 s x 1.2 = 21,600 s = 6 h
    report = estimate_pilot_capacity(_timed([100.0] * 10), 8.0)
    assert report.decision == "full"
    assert report.runs == 180 and report.demand_worker_hours == pytest.approx(6.0)
    assert len(report.prompt_ids) == 10 and report.conditions == tuple("ABCDEF")
    assert report.model_envelope_usd == 1800.0


def test_a_shortfall_selects_the_preregistered_five_prompt_set_never_a_condition_subset():
    report = estimate_pilot_capacity(_timed([100.0] * 10), 4.0)
    assert report.decision == "fallback_five_prompts"
    assert report.runs == 90 and report.demand_worker_hours == pytest.approx(3.0)
    assert report.prompt_ids == tuple(f"heldout-{n:02d}" for n in range(1, 6))
    assert report.conditions == tuple("ABCDEF")
    assert report.model_envelope_usd == 900.0


def test_admission_is_refused_when_even_the_fallback_does_not_fit():
    report = estimate_pilot_capacity(_timed([100.0] * 10), 1.0)
    assert report.decision == "not_admitted" and report.runs == 0
    assert "90-run" in report.reason


def test_admission_needs_measured_worker_time():
    report = estimate_pilot_capacity(_timed([0.0] * 5), 100.0)
    assert report.decision == "not_admitted"
    assert "measured worker time" in report.reason
    assert estimate_pilot_capacity([], 100.0).decision == "not_admitted"


# --- the real pipeline, offline ------------------------------------------------------------------ #
def test_offline_ab_benchmark_runs_matched_blocks_and_keeps_every_outcome(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    suite = load_suite(ENGINEERING_SUITE).select(["eng-clean-reference", "eng-geometry-short-pipe"])
    runner = PipelineRunner(db_engine, OfflineDefectModel(), workspace_root=tmp_path / "ws")
    ledger = tmp_path / "ledger.jsonl"
    outcome = run_benchmark(suite, ["A", "B"], 1, runner=runner, ledger_path=ledger)
    assert outcome.complete and len(outcome.results) == 4
    by_key = {(r.case_id, r.condition): r for r in outcome.results}
    assert by_key[("eng-clean-reference", "A")].accepted
    assert by_key[("eng-clean-reference", "B")].accepted
    geometry_a = by_key[("eng-geometry-short-pipe", "A")]
    geometry_b = by_key[("eng-geometry-short-pipe", "B")]
    assert not geometry_a.accepted and geometry_a.status == "FAILED" and geometry_a.children == 0
    assert geometry_b.accepted and geometry_b.repaired and geometry_b.children == 1
    assert geometry_b.after_value == pytest.approx(20.0, abs=1e-3)
    for result in outcome.results:
        assert result.simulated and result.wall_seconds > 0 and result.worker_seconds > 0
        assert not result.v_calibrated, "V is uncalibrated until T11 freezes it"
        assert result.initial_candidates == 1 and result.candidates >= 1
    # The initial scene is identical across the matched conditions.
    assert geometry_a.before_value == geometry_b.before_value
    summary = summarize_results(outcome.results)
    rows = {row.condition: row for row in summary.conditions}
    assert (rows["A"].accepted, rows["B"].accepted) == (1, 2)
    assert summary.paired[0].accepted_delta == pytest.approx(0.5)


class _RecordingSearch:
    """A search port that records each question it is asked and answers with one cited source."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    def resolve(self, question: Any, context: Any) -> list[SearchResult]:
        del context
        self.questions.append(question.question_id)
        return [
            SearchResult(
                question_id=question.question_id,
                url="https://docs.unity3d.com/Manual/urp.html",
                title="URP manual",
                retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
                content_sha256="a" * 64,
                excerpt="Use the camera's targetTexture.",
                publisher="docs.unity3d.com",
                citation_id="docs_unity3d_com_aaaaaaaa",
            )
        ]


class _GoalWithQuestion:
    """The reference goal plus one concrete clarification question, standing in for a goal that
    raises one; the engineering suite's own goal raises none."""

    def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> CompiledGoal:
        base = reference_goal(
            prompt,
            fixture_id,
            reason="benchmark search test goal",
            idempotency_key=context.idempotency_key,
        )
        question = Question(
            question_id="q_urp_capture",
            text="Which URP API captures a camera frame to a texture?",
            kind="clarification",
        )
        goal = base.goal.model_copy(update={"uncertainties": [*base.goal.uncertainties, question]})
        return CompiledGoal(goal=goal, provenance=base.provenance)


def test_on_the_engineering_suite_e_and_f_never_reach_search(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    """The benchmark compiles the deterministic reference goal, whose uncertainties are all
    assumptions, so E and F have no clarification question to search, port or no port. The seven
    recorded D/F slots show the same (exploration, no search step). A guard of the finding that
    docs/benchmark.md records, not a fix."""
    search = _RecordingSearch()
    suite = load_suite(ENGINEERING_SUITE).select(["eng-clean-reference"])
    runner = PipelineRunner(
        db_engine, OfflineDefectModel(), workspace_root=tmp_path / "ws", search=search
    )
    outcome = run_benchmark(suite, ["E", "F"], 1, runner=runner, ledger_path=tmp_path / "l.jsonl")
    assert outcome.complete and len(outcome.results) == 2
    for result in outcome.results:
        assert any(step.startswith("explore") for step in result.steps), "exploration ran"
        assert not any(step.startswith("search") for step in result.steps), result.steps
    assert search.questions == []


@pytest.mark.parametrize("searched_condition", ["E", "F"])
def test_the_benchmark_hands_its_search_port_to_each_slot_and_only_e_f_use_it(  # type: ignore[no-untyped-def]
    db_engine, tmp_path, monkeypatch, searched_condition
):
    """Given a goal that raises a clarification question, an E slot searches it once through the
    benchmark's port and a D slot never does (roadmap WS3 #5)."""
    monkeypatch.setattr("scenelab.eval.pipeline_support.reference_goal_stub", _GoalWithQuestion)
    search = _RecordingSearch()
    suite = load_suite(ENGINEERING_SUITE).select(["eng-clean-reference"])
    runner = PipelineRunner(
        db_engine, OfflineDefectModel(), workspace_root=tmp_path / "ws", search=search
    )
    outcome = run_benchmark(
        suite, ["D", searched_condition], 1, runner=runner, ledger_path=tmp_path / "l.jsonl"
    )
    by_condition = {result.condition: result for result in outcome.results}
    assert search.questions == ["q_urp_capture"], "E searched once and D never did"
    assert "search:q_urp_capture:1" in by_condition[searched_condition].steps
    assert not any(step.startswith("search") for step in by_condition["D"].steps)


def test_benchmark_cli_search_is_frozen_in_the_ledger_header(db_engine, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    """``--search`` builds the port ``scenelab run --search`` builds and records its setup, so the
    ledger cannot be continued without it. Condition A never searches: nothing reaches a network."""
    monkeypatch.delenv("SCENELAB_SEARXNG_URL", raising=False)
    out = tmp_path / "out"
    argv = [
        "benchmark",
        "--suite",
        str(ENGINEERING_SUITE),
        "--cases",
        "eng-clean-reference",
        "--conditions",
        "A",
        "--replicates",
        "1",
        "--out",
        str(out),
        "--database-url",
        db_engine.test_database_url,
    ]
    assert cli.main([*argv, "--search"]) == 0
    header = json.loads((out / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[0])
    allowlist = yaml.safe_load((REPO / "config" / "search_domains.yaml").read_text("utf-8"))
    assert header["search"] == {
        "query": "question",
        "domains": allowlist["domains"],
        "max_results": allowlist.get("max_results", 3),
        "discovery": {"backend": "duckduckgo"},
    }
    assert cli.main(argv) == 2, "the same ledger without search is refused"


def test_benchmark_cli_resume_refuses_search_switched_on_or_another_discovery_service(  # type: ignore[no-untyped-def]
    db_engine, tmp_path, monkeypatch
):
    """Rerunning the command is how a campaign resumes, so the rerun must not change the search
    treatment: a ledger begun without ``--search`` cannot continue with it, and a searched ledger
    cannot continue once ``SCENELAB_SEARXNG_URL`` (the worker's SearXNG, DEC-18) names another
    service or none. Condition A never searches, so nothing reaches a network."""
    monkeypatch.delenv("SCENELAB_SEARXNG_URL", raising=False)

    def argv(out: str) -> list[str]:
        return [
            "benchmark",
            "--suite",
            str(ENGINEERING_SUITE),
            "--cases",
            "eng-clean-reference",
            "--conditions",
            "A",
            "--replicates",
            "1",
            "--out",
            str(tmp_path / out),
            "--database-url",
            db_engine.test_database_url,
        ]

    assert cli.main(argv("plain")) == 0
    assert cli.main([*argv("plain"), "--search"]) == 2, "search switched on at a resume"
    monkeypatch.setenv("SCENELAB_SEARXNG_URL", "http://127.0.0.1:8888")
    assert cli.main([*argv("searched"), "--search"]) == 0
    header = json.loads((tmp_path / "searched" / "ledger.jsonl").read_text("utf-8").splitlines()[0])
    assert header["search"]["discovery"]["backend"] == "searxng+duckduckgo"
    assert "127.0.0.1" not in json.dumps(header), "the endpoint is kept as a hash only"
    assert cli.main([*argv("searched"), "--search"]) == 0, "the same setup resumes"
    monkeypatch.setenv("SCENELAB_SEARXNG_URL", "http://127.0.0.1:9999")
    assert cli.main([*argv("searched"), "--search"]) == 2, "another SearXNG"
    monkeypatch.delenv("SCENELAB_SEARXNG_URL")
    assert cli.main([*argv("searched"), "--search"]) == 2, "SearXNG gone"


def test_benchmark_cli_runs_a_resumable_offline_slice(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    out = tmp_path / "out"
    argv = [
        "benchmark",
        "--suite",
        str(ENGINEERING_SUITE),
        "--cases",
        "eng-clean-reference",
        "--conditions",
        "A,B",
        "--replicates",
        "1",
        "--out",
        str(out),
        "--database-url",
        db_engine.test_database_url,
    ]
    assert cli.main(argv) == 0
    report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert report["runs"] == 2 and report["simulated"] is True
    assert "not a real" in report["note"]
    assert verify_report(out, out / "ledger.jsonl") == []
    first_lines = (out / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert cli.main(argv) == 0
    assert (out / "ledger.jsonl").read_text(encoding="utf-8").splitlines() == first_lines


def test_benchmark_cli_writes_a_schedule_without_running_anything(tmp_path):  # type: ignore[no-untyped-def]
    out = tmp_path / "out"
    code = cli.main(
        [
            "benchmark",
            "--suite",
            str(HELDOUT_SUITE),
            "--conditions",
            "A,B,C,D,E,F",
            "--schedule-only",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    schedule = json.loads((out / "schedule.json").read_text(encoding="utf-8"))
    assert len(schedule["slots"]) == 180 and schedule["evaluation_seed"] == EVALUATION_SEED
    assert schedule["suite_sha256"] == load_suite(HELDOUT_SUITE).sha256


def test_benchmark_cli_refuses_to_execute_the_heldout_suite(tmp_path):  # type: ignore[no-untyped-def]
    code = cli.main(
        ["benchmark", "--suite", str(HELDOUT_SUITE), "--conditions", "A,B", "--out", str(tmp_path)]
    )
    assert code == 2
