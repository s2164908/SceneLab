from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.cli import main
from scenelab.commands.stage31 import _read_memory_block
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.memory.inject import MAX_BLOCK_BYTES
from scenelab.stage31.task_sets import TaskSet, TaskSpec


def _task(capability: int, kind: str) -> TaskSpec:
    prompt = f"Canonical task {capability} ({kind})."
    task_id = f"c{capability}-{kind}"
    row = ROW_BY_NUMBER[capability]
    outcome = sorted(row.hazard_outcomes)[0]
    sealed = kind in {"O1", "O2", "R1", "R2"}
    return TaskSpec(
        task_id=task_id,
        capability=capability,
        task_kind=kind,  # type: ignore[arg-type]
        prompt=prompt,
        truth=TaskTruthV3(
            truth_id=f"truth-{task_id}",
            task_id=task_id,
            set_id=kind,  # type: ignore[arg-type]
            capability=capability,
            prompt_sha256=sha256_hex(prompt.encode()),
            required_elements=[
                {
                    "element_id": "capability",
                    "kind": "capability",
                    "value": capability,
                    "pointer": "/capability",
                }
            ],
            expected_outcome=outcome,
            control_outcome=expected_control_outcome(capability, outcome),
            hazard_outcomes=sorted(row.hazard_outcomes),
            sealed=sealed,
        ),
    )


def _write_set(root: Path, kind: str) -> Path:
    task_set = TaskSet(
        set_id=kind,
        tasks=[_task(capability, kind) for capability in range(1, 10)],
        sealed=kind in {"O1", "O2", "R1", "R2"},
    )
    path = root / f"{kind}.json"
    path.write_text(json.dumps(task_set.model_dump(mode="json")))
    return path


def test_stage31_benchmark_validate_only_covers_all_81_cells(tmp_path: Path, capsys) -> None:
    paths = [_write_set(tmp_path, kind) for kind in ("C", "O1", "O2")]
    command = ["stage31", "benchmark", "--out", str(tmp_path / "out"), "--budget-usd", "2"]
    for path in paths:
        command += ["--tasks", str(path)]
    command.append("--validate-only")
    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["cells"] == 81
    assert output["matrix"] == "official"
    assert output["watchdog"] == "frozen"


def test_stage31_demo_validate_only_uses_canonical_tasks(tmp_path: Path, capsys) -> None:
    c_path = _write_set(tmp_path, "C")
    command = [
        "stage31",
        "demo",
        "--tasks",
        str(c_path),
        "--out",
        str(tmp_path / "demo"),
        "--budget-usd",
        "2",
        "--validate-only",
    ]
    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["action"] == "demo"
    assert output["tasks"] == 9
    assert output["configurations"] == ["haiku-benchmark-v1"]


def test_rendered_memory_is_limited_by_its_utf8_byte_contract(tmp_path: Path) -> None:
    valid = tmp_path / "valid.txt"
    valid.write_text("x" * MAX_BLOCK_BYTES, encoding="utf-8")
    assert _read_memory_block(valid) == "x" * MAX_BLOCK_BYTES

    oversized = tmp_path / "oversized.txt"
    oversized.write_text("x" * (MAX_BLOCK_BYTES + 1), encoding="utf-8")
    with pytest.raises(ValueError, match="UTF-8 bytes"):
        _read_memory_block(oversized)

    invalid = tmp_path / "invalid.txt"
    invalid.write_bytes(b"\xff")
    with pytest.raises(ValueError, match="valid UTF-8"):
        _read_memory_block(invalid)


def test_stage31_mev_validate_only_covers_the_paired_protocol(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    memory = tmp_path / "memory.txt"
    memory.write_text("typed memory experience\n", encoding="utf-8")
    command = [
        "stage31",
        "mev",
        "--tasks",
        str(Path("benchmarks/stage31/MEV.json").resolve()),
        "--out",
        str(tmp_path / "mev"),
        "--budget-usd",
        "2",
        "--memory-block",
        str(memory),
        "--validate-only",
    ]

    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["action"] == "mev"
    assert output["tasks"] == 18
    assert output["seed"] == 11


def _provider_and_unity_tripwires(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Make every route to a provider call or a Unity launch record itself instead of running."""
    calls: list[str] = []

    def tripwire(name: str):
        def _raise(*args: object, **kwargs: object) -> None:
            calls.append(name)
            raise AssertionError(f"--validate-only reached {name}")

        return _raise

    from scenelab.models import adapters
    from scenelab.stage31 import demo_support, factory

    monkeypatch.setattr(adapters.AnthropicAdapter, "_get_client", tripwire("provider client"))
    monkeypatch.setattr(factory, "build_pipeline", tripwire("build_pipeline"))
    monkeypatch.setattr(demo_support, "run_supporting_demos", tripwire("run_supporting_demos"))
    return calls


@pytest.mark.parametrize(
    "action, extra",
    [
        ("benchmark", []),
        ("rehearse", []),
        ("reference", ["--capability", "1", "--attempts", "1"]),
        ("calibrate", []),
        ("demo", []),
        ("demo", ["--supporting-only"]),
    ],
)
def test_validate_only_makes_no_provider_call_and_launches_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    extra: list[str],
) -> None:
    """Every subcommand that accepts the flag validates and returns before a provider call or a Unity run."""
    calls = _provider_and_unity_tripwires(monkeypatch)
    command = ["stage31", action, "--out", str(tmp_path / "out"), "--budget-usd", "2"]
    for kind in ("C", "R1", "R2") if action == "rehearse" else ("C", "O1", "O2"):
        command += ["--tasks", str(_write_set(tmp_path, kind))]
    assert main([*command, *extra, "--validate-only"]) == 0
    assert calls == []
    # K2 (int 132): the infra policy is frozen.
    assert json.loads(capsys.readouterr().out)["watchdog"] == "frozen"
    assert not (tmp_path / "out").exists()


def test_mev_validate_only_makes_no_provider_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _provider_and_unity_tripwires(monkeypatch)
    memory = tmp_path / "memory.txt"
    memory.write_text("typed memory experience\n", encoding="utf-8")
    assert (
        main(
            [
                "stage31",
                "mev",
                "--tasks",
                str(Path("benchmarks/stage31/MEV.json").resolve()),
                "--out",
                str(tmp_path / "mev"),
                "--budget-usd",
                "2",
                "--memory-block",
                str(memory),
                "--validate-only",
            ]
        )
        == 0
    )
    assert calls == []
    capsys.readouterr()
