"""DEC-104 (amended): the production counted path keeps every cache off, with or without an RC0 lock."""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.stage31 import demo_support, factory
from scenelab.stage31.infra_policy import InfraPolicy


class _Captured(Exception):
    pass


@pytest.mark.parametrize("lock_exists", [False, True])
def test_the_demo_support_executor_keeps_the_shader_cache_off(
    tmp_path: Path, monkeypatch, lock_exists: bool
) -> None:
    lock = tmp_path / "runtime.v3.lock.json"
    if lock_exists:
        lock.write_text("{}")
    monkeypatch.setattr(demo_support, "RUNTIME_V3_LOCK_PATH", lock)
    executor = demo_support.support_executor(InfraPolicy.load(), {}, capture=False)
    assert executor.shader_cache == "off"
    assert executor.library_cache == "off"
    assert (executor.runtime_v3_lock is not None) is lock_exists


@pytest.mark.parametrize("lock_exists", [False, True])
def test_the_pipeline_executor_keeps_the_shader_cache_off(
    tmp_path: Path, monkeypatch, lock_exists: bool
) -> None:
    lock = tmp_path / "runtime.v3.lock.json"
    if lock_exists:
        lock.write_text("{}")
    monkeypatch.setattr(factory, "RUNTIME_V3_LOCK_PATH", lock)
    seen: dict[str, object] = {}

    def capture(**kwargs: object) -> None:
        seen.update(kwargs)
        raise _Captured

    monkeypatch.setattr(factory, "UnityV3Executor", capture)
    with pytest.raises(_Captured):
        factory.build_pipeline(
            run_dir=tmp_path / "run",
            verifier=lambda **_: None,  # type: ignore[arg-type,return-value]
            configuration_id="haiku-benchmark-v1",
            budget_usd=2.0,
            policy=InfraPolicy.load(),
        )
    assert seen["shader_cache"] == "off"
    assert seen.get("library_cache", "off") == "off"
