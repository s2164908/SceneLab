"""DEC-104: the RC0 re-count runs the counted gate path, with every cache off."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_reference_run.py"
spec = importlib.util.spec_from_file_location("stage31_reference_run", SCRIPT)
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)


class _Stop(Exception):
    pass


@pytest.mark.parametrize(
    ("extra", "expected"),
    [([], "off"), (["--shader-cache", "auto"], "auto")],
)
def test_the_reference_runner_builds_an_executor_with_the_requested_shader_cache(
    tmp_path: Path, monkeypatch, extra: list[str], expected: str
) -> None:  # type: ignore[no-untyped-def]
    seen: dict[str, object] = {}

    def fake_executor(**kwargs: object) -> None:
        seen.update(kwargs)
        raise _Stop

    monkeypatch.setattr(runner, "UnityV3Executor", fake_executor)
    argv = ["--task-id", "s31-c1", "--seed", "11", "--out", str(tmp_path), *extra]
    with pytest.raises(_Stop):
        runner.main(argv)
    assert seen["shader_cache"] == expected
    assert "library_cache" not in seen  # the executor default is off
