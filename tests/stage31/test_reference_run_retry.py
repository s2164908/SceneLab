"""``scripts/stage31_reference_run.py``: one automatic re-run after a retryable infrastructure failure."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.stage31.execute import InfraExecutionError

REPO = Path(__file__).resolve().parents[2]


def _module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "stage31_reference_run", REPO / "scripts" / "stage31_reference_run.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class _Executor:
    def __init__(self, failures: list[InfraExecutionError]) -> None:
        self.failures = failures
        self.calls = 0

    def execute(self, **kwargs: Any) -> str:
        self.calls += 1
        evidence = Path(kwargs["evidence_dir"])
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / f"call{self.calls}.txt").write_text("x")
        if self.failures:
            raise self.failures.pop(0)
        return "execution"


def test_an_editor_hang_is_retried_once_and_the_first_evidence_is_kept(tmp_path: Path) -> None:
    run = _module()
    executor = _Executor([InfraExecutionError("unity_crash", "editor_hang: playmode")])
    evidence = tmp_path / "s31-c6-s11"
    execution, retried = run.execute_with_one_retry(executor, evidence_dir=str(evidence))
    assert execution == "execution"
    assert executor.calls == 2
    assert len(retried) == 1 and "editor_hang" in retried[0]
    assert (tmp_path / "s31-c6-s11-attempt1-unity_crash" / "call1.txt").is_file()
    assert (evidence / "call2.txt").is_file() and not (evidence / "call1.txt").exists()


def test_a_second_failure_and_other_reasons_propagate(tmp_path: Path) -> None:
    run = _module()
    twice = _Executor(
        [InfraExecutionError("suite_timeout", "a"), InfraExecutionError("suite_timeout", "b")]
    )
    with pytest.raises(InfraExecutionError):
        run.execute_with_one_retry(twice, evidence_dir=str(tmp_path / "a"))
    assert twice.calls == 2
    defect = _Executor([InfraExecutionError("harness_defect", "c")])
    with pytest.raises(InfraExecutionError):
        run.execute_with_one_retry(defect, evidence_dir=str(tmp_path / "b"))
    assert defect.calls == 1


def test_an_earlier_runs_evidence_is_set_aside_not_mixed_in(tmp_path: Path) -> None:
    module = _module()
    evidence = tmp_path / "s31-c9-s33"
    assert module.set_aside_stale_evidence(evidence) is None  # nothing there
    evidence.mkdir()
    assert module.set_aside_stale_evidence(evidence) is None  # empty
    (evidence / "episode_receipt.json").write_text("{}")
    moved = module.set_aside_stale_evidence(evidence)
    assert moved is not None and moved.name.startswith("s31-c9-s33-stale-")
    assert not evidence.exists()
    assert (moved / "episode_receipt.json").read_text() == "{}"
    # a second leftover with the same timestamp does not collide
    evidence.mkdir()
    (evidence / "x").write_text("y")
    again = module.set_aside_stale_evidence(evidence)
    assert again is not None and again != moved
