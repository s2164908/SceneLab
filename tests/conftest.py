"""Shared pytest fixtures.  Database/Redis/object-store fixtures are added in tests/fixtures_infra.py."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.contracts.scene import SceneSpec, validate_scene

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO


@pytest.fixture(autouse=True)
def _isolated_spend_ledger(tmp_path_factory: pytest.TempPathFactory, monkeypatch: Any) -> None:
    """No test writes to the machine's monthly spend ledger (DEC-43): every guard built from the
    environment gets a fresh file."""
    ledger = tmp_path_factory.mktemp("spend") / "api-spend.jsonl"
    monkeypatch.setenv("SCENELAB_SPEND_LEDGER", str(ledger))
    monkeypatch.delenv("SCENELAB_MONTHLY_BUDGET_USD", raising=False)


@pytest.fixture(autouse=True)
def _isolated_shader_cache_store(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: Any
) -> None:
    """No test reads or writes the worker's shader-cache store on /data (S3-B32): every suite run in a test gets an
    empty store of its own."""
    monkeypatch.setenv("SCENELAB_SHADER_CACHE_STORE", str(tmp_path_factory.mktemp("shader-cache")))


PRE_RC0_SWITCHES = (
    ("scenelab.verify_v3.runtime_physics", "REQUIRE_RUNTIME_PHYSICS_SETTINGS"),
    ("scenelab.verify_v3.grasp_contact", "REQUIRE_GRASP_SEPARATION"),
    ("scenelab.verify_v3.api", "REQUIRE_JOINT_TORQUE_LOG"),
    ("scenelab.verify_v3.api", "REQUIRE_PREROLL_IMPACT_METRIC"),
    ("scenelab.verify_v3.api", "REQUIRE_LIBRARY_CACHE_RECORD"),
    # the three RC1 switches (flipped 31 Oct): part materials, obligation coverage, calibrated unintended contact
    ("scenelab.verify_v3.physical", "REQUIRE_PART_MATERIALS"),
    ("scenelab.verify_v3.obligations", "REQUIRE_COVERAGE"),
    ("scenelab.verify_v3.contact_classes", "REQUIRE_CALIBRATED_UNINTENDED_CONTACT"),
)


@pytest.fixture()
def retained_pre_rc0(monkeypatch: Any) -> None:
    """Verify a bundle retained from before the RC0 records (runtime physics read-back, preroll impact metric,
    library-cache record, joint torque log, grasp separation; at RC1 also part materials, coverage and the calibrated
    unintended-contact gate) as it was verified then.  The lock now pins those eight
    switches strict (RC0 flip, 31 Oct): an old retained bundle lacks the records and would fail them by design, which
    is not what these tests are about.  The strict behaviour has its own tests (``once_required``, the pins)."""
    import importlib

    for module, flag in PRE_RC0_SWITCHES:
        monkeypatch.setattr(importlib.import_module(module), flag, False)


PRE_RC1_MOMENTUM = {
    "momentum_epsilon_vertical_ns": 0.30,
    "momentum_epsilon_horizontal_ns": 0.60,
    "momentum_cumulative_vertical_ns": 2.0,
    "momentum_cumulative_horizontal_ns": 400.0,
    "momentum_lookahead_rule": "steps",
    "momentum_slope_friction_allowance": False,
}


@pytest.fixture()
def pre_rc1_momentum(monkeypatch: Any) -> None:
    """The momentum bounds and the lookahead rule as they stood before the RC1 re-derivation (lock draft of 31 Oct).

    Many audit tests build their plans around the numbers 0.30 / 0.60 / 2.0 / 400, the fixed 9-step window and the slope allowance off; they
    state their own bounds here so that the lock can move to the derived values (tests/verify_v3/test_rc1_thresholds.py
    pins those) without every synthetic plan being rescaled."""
    from scenelab.stage31.lock import THRESHOLDS

    for key, value in PRE_RC1_MOMENTUM.items():
        monkeypatch.setitem(THRESHOLDS, key, value)


@pytest.fixture(scope="session")
def pipe20_raw() -> dict[str, Any]:
    return loads_strict((REPO / "fixtures" / "scenes" / "pipe20.json").read_text())


@pytest.fixture()
def raw_scene(pipe20_raw: dict[str, Any]) -> dict[str, Any]:
    """A fresh mutable copy of the canonical scene JSON."""
    return copy.deepcopy(pipe20_raw)


@pytest.fixture(scope="session")
def pipe20(pipe20_raw: dict[str, Any]) -> SceneSpec:
    return validate_scene(pipe20_raw)


pytest_plugins = ["tests.fixtures_infra", "tests.slow_marks"]
