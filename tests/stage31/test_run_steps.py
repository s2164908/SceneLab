"""The step runner of the Fri 6 night unit: independent steps, systemd's exit-code meaning."""

from __future__ import annotations

import importlib.util
import shlex
import signal
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_run_steps.py"
spec = importlib.util.spec_from_file_location("stage31_run_steps", SCRIPT)
assert spec and spec.loader
steps = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = steps
spec.loader.exec_module(steps)


def _exit(code: int) -> str:
    return f"{sys.executable} -c 'raise SystemExit({code})'"


def test_every_step_runs_even_after_one_that_needs_a_person(tmp_path: Path) -> None:
    marker = tmp_path / "second-ran"
    code = f"import pathlib; pathlib.Path('{marker}').write_text('x')"
    touch = shlex.join([sys.executable, "-c", code])
    assert steps.run_steps([_exit(1), touch]) == 1
    assert marker.exists()


def test_the_exit_code_keeps_the_meaning_of_the_units() -> None:
    assert steps.run_steps([_exit(0), _exit(0)]) == 0
    assert steps.run_steps([_exit(0), _exit(1)]) == 1
    assert steps.run_steps([_exit(1), _exit(2)]) == 2  # invalid input outranks an incomplete matrix
    assert steps.main([]) == 2


def test_a_signal_death_is_passed_through(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    killed: list[int] = []
    monkeypatch.setattr(steps.os, "kill", lambda _pid, sig: killed.append(int(sig)))
    kill_self = f"{sys.executable} -c 'import os, signal; os.kill(os.getpid(), signal.SIGKILL)'"
    after = f"{sys.executable} -c 'raise SystemExit(0)'"
    # the next step does not run: the whole unit must be restarted by systemd and resume
    assert steps.run_steps([kill_self, after]) == 128 + signal.SIGKILL
    assert killed == [int(signal.SIGKILL)]
