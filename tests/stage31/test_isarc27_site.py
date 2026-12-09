"""ISARC 2027 construction-site tasks: shell grammar, the site matrix, task sets and the CLI.

The three site shells reuse Stage 3.1 capabilities 2, 5 and 8 with unchanged physics; only the
wording and the appearance differ.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scenelab.cli import main
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.contracts.v3.grammar import SHELLS, SHELLS_BY_CAPABILITY, check_raw
from scenelab.paths import repo_root
from scenelab.stage31.matrix import (
    SITE_CAPABILITIES,
    SITE_TASKS,
    Matrix,
    MatrixCell,
    official_matrix,
    rehearsal_matrix,
    site_matrix,
)
from scenelab.stage31.task_sets import TaskSet, TaskSetError, load_task_set, resolver_for

SITE_PATH = repo_root() / "benchmarks" / "isarc27" / "site.json"
DEV_PATH = repo_root() / "benchmarks" / "isarc27" / "site-dev.json"
BASE_SHELL = {
    "site_slab_v1": "cliff_v1",
    "site_road_v1": "street_v1",
    "site_laydown_v1": "apartment_v1",
}
SITE_SHELL_BY_CAPABILITY = {2: "site_laydown_v1", 5: "site_slab_v1", 8: "site_road_v1"}


def _load(path: Path) -> TaskSet:
    return load_task_set(path, validate_truth=True)


def _element(task, element_id: str):
    return next(e for e in task.truth.required_elements if e.element_id == element_id)


def _prompt_numbers(prompt: str) -> set[float]:
    return {
        float(match.group(1)) for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:kg|m/s|m)\b", prompt)
    }


def _truth_numbers(task) -> set[float]:
    return {
        float(e.value)
        for e in task.truth.required_elements
        if e.kind == "parameter" and not e.absent
    }


# --- grammar -------------------------------------------------------------------------------


def test_site_shells_widen_only() -> None:
    assert set(BASE_SHELL) <= set(SHELLS)
    assert {"test_pad_v1", "apartment_v1", "street_v1", "lakeside_v1", "cliff_v1"} <= set(SHELLS)
    assert {"cliff_v1", "site_slab_v1"} <= SHELLS_BY_CAPABILITY[5]
    assert {"apartment_v1", "site_laydown_v1"} <= SHELLS_BY_CAPABILITY[2]
    assert {"street_v1", "site_road_v1"} <= SHELLS_BY_CAPABILITY[8]
    # The other capabilities keep exactly their Stage 3.1 shells.
    for capability in (1, 3, 4, 6, 7, 9):
        assert not (SHELLS_BY_CAPABILITY[capability] & set(BASE_SHELL))
    assert SHELLS_BY_CAPABILITY[3] == frozenset({"street_v1"})


@pytest.mark.parametrize(
    "capability, shell",
    [(5, "site_road_v1"), (5, "site_laydown_v1"), (2, "site_slab_v1"), (8, "site_laydown_v1")],
)
def test_site_shell_rejected_for_wrong_capability(capability: int, shell: str) -> None:
    with pytest.raises(CapabilityRejection) as raised:
        check_raw({"capability": capability, "shell_id": shell})
    assert raised.value.kind == "shell"
    assert str(raised.value.code) == "UNSUPPORTED_CAPABILITY"
    assert raised.value.pointer == "/shell_id"


def test_site_shell_passes_the_shell_check_for_its_capability() -> None:
    for capability, shell in SITE_SHELL_BY_CAPABILITY.items():
        with pytest.raises(CapabilityRejection) as raised:
            check_raw({"capability": capability, "shell_id": shell})
        assert raised.value.kind == "actor"  # the shell check passed; the missing actors did not


# --- matrix --------------------------------------------------------------------------------


def test_site_matrix_cells() -> None:
    m = site_matrix()
    assert isinstance(m, Matrix) and m.name == "site"
    assert SITE_CAPABILITIES == (2, 5, 8) and SITE_TASKS == ("W1", "W2", "W3")
    assert len(m.cells) == 27 and {c.capability for c in m.cells} == {2, 5, 8}
    assert {c.task for c in m.cells} == {"W1", "W2", "W3"}
    assert {c.seed for c in m.cells} == {11, 22, 33}
    assert set(m.cells) == set(m.order) and len(m.order) == 27
    assert site_matrix().order_sha256 == m.order_sha256
    assert site_matrix(order_seed=32).order_sha256 != m.order_sha256
    dev = site_matrix(dev=True)
    assert len(dev.cells) == 3 and dev.name == "site"
    assert {(c.capability, c.task, c.seed) for c in dev.cells} == {
        (2, "WD", 11),
        (5, "WD", 11),
        (8, "WD", 11),
    }
    assert dev.order_sha256 != m.order_sha256


def test_site_matrix_visits_every_capability_once_per_block() -> None:
    order = site_matrix().order
    for start in range(0, 27, 3):
        assert sorted(c.capability for c in order[start : start + 3]) == [2, 5, 8]


def test_matrix_generalisation_leaves_the_stage31_matrices_alone() -> None:
    assert len(official_matrix().cells) == 81 and official_matrix().name == "official"
    assert len(rehearsal_matrix().cells) == 81 and rehearsal_matrix().name == "rehearsal"
    with pytest.raises(ValueError, match="expected"):
        Matrix(
            name="site",
            tasks=("W1",),
            cells=(MatrixCell(2, "W1", 11),),
            order=(MatrixCell(2, "W1", 11),),
            order_sha256="x",
            capabilities=(2, 5),
            seeds=(11,),
        )


# --- task sets -----------------------------------------------------------------------------


def test_site_tasks_valid() -> None:
    task_set = _load(SITE_PATH)
    assert task_set.set_id == "isarc27-site" and task_set.sealed is False
    assert len(task_set.tasks) == 9
    assert {t.task_id for t in task_set.tasks} == {
        f"i27-s{cap}-w{n}" for cap in (2, 5, 8) for n in (1, 2, 3)
    }
    for task in task_set.tasks:
        n = task.task_id[-1]
        assert task.task_kind == f"W{n}" and task.truth.set_id == f"W{n}"
        assert task.truth.truth_id == f"truth-{task.task_id}"
        assert task.truth.task_id == task.task_id and not task.truth.sealed
        assert task.truth.prompt_sha256 == sha256_hex(task.prompt.encode("utf-8"))
        shell = _element(task, "shell").value
        assert shell == SITE_SHELL_BY_CAPABILITY[task.capability]
        assert shell in SHELLS_BY_CAPABILITY[task.capability]
        assert BASE_SHELL[shell] in SHELLS_BY_CAPABILITY[task.capability]
        # Every number a prompt states is the number its truth pins.
        assert _prompt_numbers(task.prompt) == _truth_numbers(task)
        # Physics stays inside the Stage 3.1 / plan section 3 ranges.
        if task.capability == 5:
            assert 3.0 <= _element(task, "slab_drop").value <= 4.0
            assert _element(task, "slab_drop").pointer == "/hazards/0/drop_m"
        if task.capability == 8:
            assert 8.0 <= _element(task, "car_speed").value <= 12.0
        if task.capability == 2:
            assert 0 < _element(task, "box_mass").value <= 0.5


def test_site_prompts_are_three_distinct_phrasings_per_capability() -> None:
    task_set = _load(SITE_PATH)
    prompts = [t.prompt for t in task_set.tasks]
    assert len(set(prompts)) == 9
    for capability in (2, 5, 8):
        group = [t for t in task_set.tasks if t.capability == capability]
        assert len({t.prompt for t in group}) == 3
        # Same task: the three phrasings pin the same truth values.
        assert len({frozenset(_truth_numbers(t)) for t in group}) == 1
    text = " ".join(prompts).lower()
    for term in ("slab edge", "unprotected leading edge", "haul road", "laydown area", "tool cart"):
        assert term in text


def test_dev_prompts_differ_from_counted() -> None:
    counted = _load(SITE_PATH)
    dev = _load(DEV_PATH)
    assert dev.set_id == "isarc27-site-dev" and dev.sealed is False
    assert len(dev.tasks) == 3 and {t.capability for t in dev.tasks} == {2, 5, 8}
    for task in dev.tasks:
        assert task.task_kind == "WD" and task.truth.set_id == "WD"
        assert task.task_id == f"i27-s{task.capability}-dev"
        assert _element(task, "shell").value == SITE_SHELL_BY_CAPABILITY[task.capability]
        assert _prompt_numbers(task.prompt) == _truth_numbers(task)
        if task.capability == 5:
            assert 3.0 <= _element(task, "slab_drop").value <= 4.0
    counted_prompts = {t.prompt for t in counted.tasks}
    assert not counted_prompts & {t.prompt for t in dev.tasks}
    # Not a near-copy either: no dev prompt shares its first six words with a counted one.
    heads = {" ".join(p.split()[:6]) for p in counted_prompts}
    assert not heads & {" ".join(t.prompt.split()[:6]) for t in dev.tasks}


def test_committed_site_files_match_the_generator() -> None:
    from scripts.make_isarc27_site_tasks import build_sets

    for name, path in (("site", SITE_PATH), ("site-dev", DEV_PATH)):
        generated = json.dumps(build_sets()[name].model_dump(mode="json"), indent=2, sort_keys=True)
        assert path.read_text(encoding="utf-8") == generated + "\n"


def test_site_sets_resolve_their_matrices() -> None:
    site = _load(SITE_PATH)
    resolver = resolver_for([site], site_matrix())
    for cell in site_matrix().cells:
        task = resolver(cell)
        assert task.task_kind == cell.task and task.capability == cell.capability
    dev = _load(DEV_PATH)
    dev_resolver = resolver_for([dev], site_matrix(dev=True))
    assert {dev_resolver(c).task_id for c in site_matrix(dev=True).cells} == {
        "i27-s2-dev",
        "i27-s5-dev",
        "i27-s8-dev",
    }
    with pytest.raises(TaskSetError):
        resolver_for([dev], site_matrix())


def test_site_set_rules_are_enforced() -> None:
    site = _load(SITE_PATH)
    document = site.model_dump(mode="json")
    with pytest.raises(ValueError, match="exactly one"):
        TaskSet.model_validate({**document, "tasks": document["tasks"][:-1]})
    with pytest.raises(ValueError, match="cannot be marked sealed"):
        TaskSet.model_validate({**document, "sealed": True})
    dev_document = _load(DEV_PATH).model_dump(mode="json")
    with pytest.raises(ValueError, match="exactly one"):
        TaskSet.model_validate({**dev_document, "tasks": dev_document["tasks"][:2]})


# --- CLI -----------------------------------------------------------------------------------


def test_site_validate_only_covers_27_cells(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.models import adapters
    from scenelab.stage31 import factory

    def tripwire(*args: object, **kwargs: object) -> None:
        raise AssertionError("--validate-only reached a provider or a Unity run")

    monkeypatch.setattr(adapters.AnthropicAdapter, "_get_client", tripwire)
    monkeypatch.setattr(factory, "build_pipeline", tripwire)
    out = tmp_path / "out"
    command = ["stage31", "site", "--tasks", str(SITE_PATH), "--out", str(out)]
    assert main([*command, "--budget-usd", "2", "--validate-only"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["matrix"] == "site"
    assert output["cells"] == 27
    assert output["tasks"] == 9
    assert output["order_sha256"] == site_matrix().order_sha256
    assert output["model_configuration"] == "haiku-benchmark-v1"
    assert output["watchdog"] == "frozen"
    assert not out.exists()


def test_site_dev_validate_only_covers_3_cells(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    command = [
        "stage31",
        "site",
        "--tasks",
        str(DEV_PATH),
        "--out",
        str(tmp_path / "out"),
        "--budget-usd",
        "2",
        "--config",
        "haiku-benchmark-v1",
        "--dev",
        "--validate-only",
    ]
    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["matrix"] == "site" and output["cells"] == 3 and output["tasks"] == 3
    assert output["order_sha256"] == site_matrix(dev=True).order_sha256


def test_site_rejects_the_dev_set_for_the_counted_matrix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["stage31", "site", "--tasks", str(DEV_PATH), "--out", str(tmp_path / "out")]
    assert main([*command, "--budget-usd", "2", "--validate-only"]) != 0
    assert "capability 2 has no W1 task" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("action", "lane"), [("site", "isarc27-lane-c"), ("benchmark", "stage31")]
)
def test_worker_lock_lane_by_action(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str, lane: str
) -> None:
    from scenelab.stage31 import benchmark
    from tests.stage31.test_cli import _write_set

    if action == "site":
        tasks = [SITE_PATH]
    else:
        tasks = [_write_set(tmp_path, kind) for kind in ("C", "O1", "O2")]

    seen: list[str] = []

    class Capture(benchmark.BenchmarkRunner):
        def run(self, *args: object, **kwargs: object) -> None:
            seen.append(self.lane)
            raise ValueError("stop before any run")

    monkeypatch.setattr(benchmark, "BenchmarkRunner", Capture)
    command = ["stage31", action, "--out", str(tmp_path / "out"), "--budget-usd", "2"]
    for path in tasks:
        command += ["--tasks", str(path)]
    main(command)
    assert seen == [lane]


# --- the benchmark runner on the site matrix -----------------------------------------------


def _stub_site_run(tmp_path: Path):
    from contextlib import nullcontext

    from scenelab.runs_v2.scheduler import Cost
    from scenelab.stage31.benchmark import BenchmarkRunner
    from scenelab.stage31.infra_policy import InfraPolicy, WatchdogCalibration
    from scenelab.stage31.loop import EvaluationResult

    policy = InfraPolicy(
        retryable_reasons=frozenset({"unity_crash"}),
        attention_reasons=frozenset({"harness_defect"}),
        functional_policy="everything_else_is_functional_and_final",
        max_retries=2,
        resume_from_last_completed_step=True,
        watchdog=WatchdogCalibration("frozen", "p99.9 x 1.5", 10.0, 20.0, 30.0, ("fake",)),
        canonical={},
    )

    def evaluator(task, seed, evidence_root):
        return EvaluationResult(
            task=task,
            seed=seed,
            status="failed",
            outcome_code="BUDGET_EXHAUSTED",
            reason="synthetic",
            cost=Cost(),
            wall_s=0.0,
        )

    matrix = site_matrix(dev=True)
    runner = BenchmarkRunner(
        matrix=matrix,
        resolver=resolver_for([_load(DEV_PATH)], matrix),
        evaluator=evaluator,
        model_configuration="haiku-benchmark-v1",
        ledger_path=tmp_path / "ledger.jsonl",
        runs_dir=tmp_path / "runs",
        policy=policy,
        lock_factory=lambda _lane, _purpose: nullcontext(),
    )
    return matrix, runner


def test_benchmark_runner_records_site_cells_with_matrix_site(tmp_path: Path) -> None:
    _, runner = _stub_site_run(tmp_path)
    summary = runner.run()
    assert summary.matrix == "site" and summary.total == 3
    assert summary.completed == 3 and summary.pending == 0
    records = sorted((tmp_path / "runs").rglob("record.json"))
    assert len(records) == 3
    documents = [json.loads(path.read_text(encoding="utf-8")) for path in records]
    assert {d["matrix"] for d in documents} == {"site"}
    assert {d["task_kind"] for d in documents} == {"WD"}
    assert {d["task_id"] for d in documents} == {"i27-s2-dev", "i27-s5-dev", "i27-s8-dev"}
    assert {d["seed"] for d in documents} == {11}
    # The run record validates against the schema model, not just as JSON.
    from scenelab.stage31.records import RunRecord

    for document in documents:
        RunRecord.model_validate(document)
