"""The Opus night (DEC-114): caps by expected cheapness, cap 3 last with one attempt, a per-attempt spend guard."""

from __future__ import annotations

import importlib.util
import shlex
import sys
from decimal import Decimal
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "install_stage31_units.py"
spec = importlib.util.spec_from_file_location("install_stage31_units_night", SCRIPT)
assert spec and spec.loader
units = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = units
spec.loader.exec_module(units)


def _night_steps() -> list[list[str]]:
    night = next(p for p in units.PHASES if p.action == "night")
    text = units.render(
        night,
        checkout=Path("/work/run"),
        uv="/bin/uv",
        env_file=Path("/home/x/.env"),
        runs=Path("/data/runs"),
        sealed=Path("/data/sealed"),
    )
    line = next(row for row in text.splitlines() if row.startswith("ExecStart="))
    arguments = shlex.split(line.removeprefix("ExecStart="))
    steps = arguments[arguments.index("scripts/stage31_run_steps.py") + 1 :]
    return [shlex.split(step) for step in steps]


def _values(command: list[str], flag: str) -> list[str]:
    return [command[i + 1] for i, word in enumerate(command) if word == flag]


def test_the_night_runs_eight_caps_with_two_attempts_then_cap_three_once_then_the_calibration() -> (
    None
):
    steps = _night_steps()
    assert [s[s.index("stage31") + 1] for s in steps] == ["reference", "reference", "calibrate"]
    first, cap3, calibrate = steps
    assert _values(first, "--attempts") == ["2"]
    assert "3" not in _values(first, "--capability")
    assert sorted(_values(first, "--capability")) == ["1", "2", "4", "5", "6", "7", "8", "9"]
    assert _values(cap3, "--capability") == ["3"] and _values(cap3, "--attempts") == ["1"]
    assert _values(first, "--out") == ["/data/runs/reference"]
    assert _values(cap3, "--out") == [
        "/data/runs/reference-cap3"
    ]  # the ledger header freezes `attempts`
    assert "--attempts" not in calibrate


def test_the_cheaper_caps_come_first_by_the_live_haiku_cost_with_the_failing_ones_after() -> None:
    first = _night_steps()[0]
    assert _values(first, "--capability") == ["1", "8", "9", "2", "4", "5", "6", "7"]


def test_every_opus_step_carries_the_six_dollar_attempt_guard_over_the_five_dollar_evaluation_cap() -> (
    None
):
    first, cap3, _calibrate = _night_steps()
    for step in (first, cap3):
        assert _values(step, "--attempt-guard-usd") == ["6"]
        assert _values(step, "--budget-usd") == ["5"]


def test_the_standalone_reference_unit_is_unchanged() -> None:
    reference = next(p for p in units.PHASES if p.action == "reference")
    assert reference.extra == ("--attempts 2",)


def test_attempts_are_ordered_like_the_capability_flags_and_unlisted_order_is_kept() -> None:
    from scenelab.commands.stage31 import _order_by_capability

    class T:
        def __init__(self, capability: int) -> None:
            self.capability = capability

    tasks = [T(c) for c in (1, 2, 4, 8, 9)]
    assert [t.capability for t in _order_by_capability(tasks, [8, 1, 9, 2, 4])] == [8, 1, 9, 2, 4]
    assert [t.capability for t in _order_by_capability(tasks, [])] == [1, 2, 4, 8, 9]


def test_an_evaluation_gets_what_is_left_of_the_attempt_guard() -> None:
    from scenelab.commands.stage31 import _evaluation_budget

    assert _evaluation_budget(5.0, None, Decimal("3")) == 5.0
    assert _evaluation_budget(5.0, 6.0, Decimal("0")) == 5.0
    assert _evaluation_budget(5.0, 6.0, Decimal("3.5")) == 2.5
    assert _evaluation_budget(5.0, 6.0, Decimal("6")) == 0.0


def test_a_reference_attempt_stops_at_the_guard_and_is_recorded_as_failed(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """Two evaluations of 0.7 reach a 1.0 guard: the third seed is never run and no validation happens."""
    import json
    from types import SimpleNamespace

    from scenelab.cli import main
    from scenelab.stage31 import factory, records, reference

    budgets: list[float] = []

    class Runner:
        executor = object()

        def evaluate(self, task, seed, *, evidence_root, run_id):
            return SimpleNamespace(
                status="failed",
                reason="stub",
                cost=SimpleNamespace(usd=Decimal("0.7")),
                selection=None,
            )

    def build_pipeline(**kwargs):
        budgets.append(kwargs["budget_usd"])
        return SimpleNamespace(runner=Runner())

    def no_validation(**_kwargs):
        raise AssertionError("an attempt stopped by the guard must not be validated")

    monkeypatch.setattr(factory, "build_pipeline", build_pipeline)
    monkeypatch.setattr(records, "run_record", lambda *_a, **_k: {"stub": True})
    monkeypatch.setattr(records, "write_once", lambda *_a, **_k: "0" * 64)
    monkeypatch.setattr(reference, "validate_reference", no_validation)
    out = tmp_path / "ref"
    code = main(
        [
            "stage31", "reference", "--tasks", str(Path("benchmarks/stage31/C.json").resolve()),
            "--out", str(out), "--budget-usd", "5", "--capability", "1", "--attempts", "1",
            "--attempt-guard-usd", "1",
        ]
    )  # fmt: skip
    capsys.readouterr()
    assert code != 0
    assert len(budgets) == 2
    assert budgets[0] == 1.0 and abs(budgets[1] - 0.3) < 1e-9
    rows = [json.loads(line) for line in (out / "ledger.jsonl").read_text().splitlines()]
    guard_rows = [r for r in rows if r.get("reason") == "attempt_guard_exceeded"]
    assert len(guard_rows) == 1 and guard_rows[0]["spent_usd"] == "1.4"
    assert rows[0]["frozen"]["attempt_guard_usd"] == 1.0
