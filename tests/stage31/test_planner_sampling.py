"""RC1 planner output-cap sampling (a development script: planning step only, no Unity)."""

from __future__ import annotations

import importlib.util
import sys

from scenelab.paths import repo_root


def _module():
    spec = importlib.util.spec_from_file_location(
        "stage31_planner_sampling", repo_root() / "scripts" / "stage31_planner_sampling.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_sample_spans_every_c_and_d_prompt_and_one_d_fail_prompt_per_capability() -> None:
    tasks = _module().select_tasks()
    ids = [task.task_id for task in tasks]
    assert len(ids) == len(set(ids)) == 9 + 27 + 9
    assert sum(1 for task in tasks if task.task_id.startswith("s31-df")) == 9
    assert {task.capability for task in tasks if task.task_id.startswith("s31-df")} == set(
        range(1, 10)
    )


def test_calls_are_shared_out_evenly_with_the_remainder_on_the_first_tasks() -> None:
    shares = _module().call_shares(45, 150)
    assert (
        sum(shares) == 150 and max(shares) - min(shares) == 1 and shares[0] == 4 and shares[-1] == 3
    )


def test_the_planner_cap_is_raised_in_a_copy_of_the_configuration_only() -> None:
    from scenelab.stage31.model_lock import load_model_lock

    configuration = load_model_lock().require_operator_verified("haiku-benchmark-v1")
    locked = configuration.roles["planner"].max_output_tokens
    raised = _module().with_planner_cap(configuration, locked + 4096)
    assert raised.roles["planner"].max_output_tokens == locked + 4096
    assert configuration.roles["planner"].max_output_tokens == locked
    assert raised.roles["compiler"] == configuration.roles["compiler"]
