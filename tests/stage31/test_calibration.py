from __future__ import annotations

import json

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.calibration import (
    CALIBRATION_SCHEMA,
    CalibrationError,
    actor_deceleration,
    build_k2_calibration,
    freeze_infra_policy_document,
    nearest_rank,
    timeout_bound,
)
from scenelab.stage31.infra_policy import POLICY_PATH


def test_nearest_rank_does_not_interpolate() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert nearest_rank(values, 50) == 3.0
    assert nearest_rank(values, 99.9) == 5.0


def test_timeout_is_p99_9_times_1_5_rounded_up_to_a_tenth() -> None:
    bound = timeout_bound([10.0, 20.0, 12.0, 11.0])
    assert bound.samples == 4
    assert bound.p99_9_s == 20.0
    assert bound.bound_s == 30.0
    assert timeout_bound([10.01]).bound_s == 15.1


def test_actor_deceleration_uses_the_conservative_fifth_percentile() -> None:
    trials = [5.0, 4.8, 4.5, 3.9, 3.7]
    assert actor_deceleration(trials) == 3.7


def test_k2_facts_are_canonical_and_apply_without_changing_fixed_policy() -> None:
    facts = build_k2_calibration(
        load_times_s=[10.0, 20.0],
        job_times_s=[100.0, 120.0],
        trials_by_actor={"car": [5.0, 4.0, 3.5]},
    )
    assert facts["schema"] == CALIBRATION_SCHEMA
    assert json.loads(json.dumps(facts, sort_keys=True)) == facts

    policy = json.loads((repo_root() / POLICY_PATH).read_text())
    frozen = freeze_infra_policy_document(policy, facts)
    assert frozen["watchdog"] == {
        "status": "frozen",
        "rule": "p99.9 x 1.5",
        "load_s": 30.0,
        "job_timeout_s": 180.0,
        "suite_timeout_s": 180.0,
        "evidence": ["K2 calibration"],
    }
    assert frozen["retryable_reasons"] == policy["retryable_reasons"]
    # K2 (30 Oct): frozen from the runs since int 110.
    assert policy["watchdog"]["status"] == "frozen"

    policy["retryable_reasons"] = ["safety_violation"]
    with pytest.raises(ValueError, match="retryable reasons"):
        freeze_infra_policy_document(policy, facts)


@pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), "1", True])
def test_calibration_rejects_non_physical_samples(value: object) -> None:
    with pytest.raises(CalibrationError):
        nearest_rank([value], 99.9)  # type: ignore[list-item]


def test_output_cap_is_the_dec99_headroom_over_the_largest_reply_and_flags_small_samples() -> None:
    from scenelab.stage31.calibration import output_cap_proposal

    proposal = output_cap_proposal(
        {"compiler": [2000, 2500, 4128], "planner": list(range(1000, 11000, 10))}
    )
    compiler = proposal["roles"]["compiler"]  # type: ignore[index]
    assert compiler["p99_9"] == 4128 and compiler["p99_9_cap"] == 5120
    assert compiler["proposed_cap"] == 6144  # DEC-99: 1.25 x 4128 = 5160 -> the next 1024
    assert compiler["p99_9_is_sample_max"] is True
    planner = proposal["roles"]["planner"]  # type: ignore[index]
    assert planner["samples"] == 1000 and planner["p99_9_is_sample_max"] is False
    assert planner["p99_9"] == 10990 and planner["p99_9_cap"] == 11264
    assert planner["proposed_cap"] == 14336  # 1.25 x 10990 = 13737.5 -> 14336


def test_output_cap_flags_a_role_with_truncated_calls() -> None:
    from scenelab.stage31.calibration import output_cap_proposal

    proposal = output_cap_proposal({"planner": [100, 16384]}, truncated_by_role={"planner": 1})
    assert proposal["roles"]["planner"]["needs_attention"] is True  # type: ignore[index]


def test_watchdog_samples_use_healthy_runs_only(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from scenelab.stage31.calibration import BUNDLE_DIR_KEY, timeout_bound, watchdog_samples
    from scenelab.stage31.playmode_results import EPISODE_TEST

    def bundle(name: str, result: str) -> str:
        directory = tmp_path / name
        directory.mkdir()
        (directory / "playmode-results.xml").write_text(
            f'<test-run><test-case name="x" fullname="{EPISODE_TEST}" result="{result}"/></test-run>'
        )
        return str(directory)

    ok = {
        BUNDLE_DIR_KEY: bundle("ok", "Passed"),
        "wall_s": 150.0,
        "stages": [{"timed_out": False, "load_s": 9.5}, {"timed_out": False}],
    }
    stopped = {
        BUNDLE_DIR_KEY: bundle("stopped", "Passed"),
        "wall_s": 999.0,
        "stages": [{"timed_out": True, "load_s": 80.0}],
    }
    failed = {
        BUNDLE_DIR_KEY: bundle("failed", "Failed"),
        "wall_s": 20.0,
        "stages": [{"timed_out": False, "load_s": 1.0}],
    }
    samples = watchdog_samples([ok, stopped, failed])
    assert samples == {
        "job_times_s": [150.0],
        "load_times_s": [9.5],
        "unhealthy_runs_skipped": 2,
        "unchecked_runs": 0,
        "refused_bundles": [],
        "stages_without_load_s": 1,
    }
    assert timeout_bound(samples["job_times_s"]).bound_s == 225.0  # type: ignore[arg-type]


def test_output_cap_collection_reads_only_stage31_pipeline_logs_of_the_named_model(
    tmp_path,
) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "stage31_derive_output_caps", repo_root() / "scripts" / "stage31_derive_output_caps.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def log(directory, rows, *, pipeline: bool) -> None:
        directory.mkdir(parents=True)
        (directory / "calls.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        if pipeline:
            (directory / "cap-state.json").write_text("{}", encoding="utf-8")

    def call(role, tokens, model="claude-haiku-5-5", **extra):
        return {
            "role": role,
            "model_id": model,
            "output_tokens": tokens,
            "outcome": "ok",
            "usage_known": True,
            **extra,
        }

    log(
        tmp_path / "run" / "pipeline",
        [
            call("planner", 9000),
            call("planner", 0),  # no size to fit a cap to
            call("planner", 7000, model="claude-opus-5-5"),
            call("zone_owner_1", 5000),  # a stage 3 role
            call("compiler", 800, stop_reason="max_tokens"),
        ],
        pipeline=True,
    )
    log(tmp_path / "stage3" / "calls", [call("planner", 32768)], pipeline=False)
    samples, truncated, skipped = module.collect([tmp_path], "claude-haiku-5-5")
    assert samples == {"planner": [9000], "compiler": [800]}
    assert truncated == {"compiler": 1}
    assert skipped == {
        "other_pipeline_logs": 1,
        "zero_output_calls": 1,
        "other_model_calls": 1,
        "other_role_calls": 1,
    }


def test_the_model_lock_carries_the_dec99_output_caps() -> None:
    """DEC-99 (provisional until RC1): 1.25 x the largest reply observed from Haiku, in whole 1024s.

    Evolution is censored (two replies were cut off at the old 16384 cap): the planner's starting cap
    stands in until RC1 re-derives it from calls made under the raised cap.  The planner's largest reply is
    26203 tokens, the largest of 491 uncensored Haiku planner calls, measured under a raised 32768
    development cap (RC1 step 2, ``artifacts/stage31-rc1``): DEC-119's 22309 was the largest of 189, and the
    earlier 14515 was censored by the 18432 cap.
    """
    from scenelab.stage31.model_lock import load_model_lock

    observed = {"compiler": 4128, "planner": 26203}
    lock = load_model_lock()
    haiku = lock.configuration("haiku-benchmark-v1").roles
    opus = lock.configuration("opus-reference-v1").roles
    starts = {"compiler": 16384, "planner": 32768, "evolution": 16384}
    for role, largest in observed.items():
        cap = haiku[role].max_output_tokens
        assert cap % 1024 == 0 and cap >= 1.25 * largest and cap - 1024 < 1.25 * largest
        assert opus[role].max_output_tokens == max(starts[role], cap)
    assert haiku["evolution"].max_output_tokens == 32768
    assert opus["evolution"].max_output_tokens == 32768
