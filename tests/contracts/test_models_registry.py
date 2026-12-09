"""T01: locked model/price registry (the live lock of DEC-43 and the pilot's pinned lock)."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.models.registry import (
    ModelsLock,
    load_models_lock,
    models_lock_path,
    pinned_models_lock_path,
    usd,
)


@pytest.fixture(scope="module")
def lock() -> ModelsLock:
    return load_models_lock()


def test_lock_loads_with_every_role_on_an_approved_model(lock):
    assert {r.value for r in AgentRole} == set(lock.roles)
    for cfg in lock.roles.values():
        assert lock.model(cfg.model_id).approved
    assert lock.price_source.url.startswith("https://")
    assert len(lock.table_sha256) == 64


def test_table_hash_ignores_notes_but_tracks_rates(lock, tmp_path):
    base = json.loads(models_lock_path().read_text())
    notes_changed = {**base, "notes": ["different prose"]}
    p1 = tmp_path / "a.json"
    p1.write_text(json.dumps(notes_changed))
    assert load_models_lock(p1).table_sha256 == lock.table_sha256
    rates_changed = json.loads(json.dumps(base))
    rates_changed["models"][0]["input_usd_per_mtok"] = 4.01
    p2 = tmp_path / "b.json"
    p2.write_text(json.dumps(rates_changed))
    assert load_models_lock(p2).table_sha256 != lock.table_sha256


def test_verified_price_table_unblocks_live_calls_and_unverified_still_blocks(lock):
    assert lock.price_source.verified_by_operator is True  # the operator-verified Haiku rates
    lock.assert_live_ready()
    unverified = lock.model_copy(
        update={
            "price_source": lock.price_source.model_copy(update={"verified_by_operator": False})
        }
    )
    with pytest.raises(SceneLabError) as exc:
        unverified.assert_live_ready()
    assert exc.value.code == ErrorCode.POLICY_DENIED


def test_model_outside_the_approved_ids_is_denied(lock):
    for bad in (
        "gpt-4o",
        "claude-opus-5-5-20260401",
        "claude-fable-5-1",
        "deepseek-flash",  # retired by DEC-43
    ):  # unknown / dated / not approved
        with pytest.raises(SceneLabError) as exc:
            lock.approved_model(bad)
        assert exc.value.code == ErrorCode.POLICY_DENIED
    assert lock.approved_model("claude-opus-5-5").output_usd_per_mtok == 20.0
    assert lock.approved_model("claude-haiku-5-5").output_usd_per_mtok == 0.5


def test_every_live_role_runs_on_claude_haiku_and_the_pinned_lock_keeps_deepseek(lock):
    """DEC-43: the live lock puts every role on Claude Haiku 5.5; the pilot's pinned lock still
    loads, with every role on deepseek-flash, so its records stay checkable."""
    assert lock.table_id == "models_v2"
    assert {cfg.model_id for cfg in lock.roles.values()} == {"claude-haiku-5-5"}
    assert {cfg.effort for cfg in lock.roles.values()} == {"high"}
    assert all(cfg.temperature is None for cfg in lock.roles.values())
    pinned = load_models_lock(pinned_models_lock_path())
    assert pinned.table_id == "models_v1"
    assert {cfg.model_id for cfg in pinned.roles.values()} == {"deepseek-flash"}
    assert pinned.approved_model("deepseek-flash").output_usd_per_mtok == 1.2


def test_a_prompt_over_the_long_context_threshold_pays_the_long_rates_for_every_token(lock):
    # 100,000 in + 1,000 out at 0.10 / 0.50; one more prompt token moves both to 0.50 / 2.50.
    assert lock.cost_usd("claude-haiku-5-5", 100_000, 1_000) == Decimal("0.010500")
    assert lock.cost_usd("claude-haiku-5-5", 100_001, 1_000) == Decimal("0.052501")
    # A model without the tier keeps one rate however long the prompt.
    assert lock.cost_usd("claude-sonnet-5-5", 200_000, 0) == Decimal("0.400000")


def test_role_configuration_is_validated(tmp_path):
    base = json.loads(models_lock_path().read_text())
    cases = {
        "temperature on a model that rejects it": (
            "roles",
            "planner",
            {
                "model_id": "claude-opus-5-5",
                "effort": "low",
                "temperature": 0.2,
                "max_input_tokens": 1000,
            },
        ),
        "unapproved model": (
            "roles",
            "planner",
            {
                "model_id": "claude-fable-5-1",
                "effort": "low",
                "temperature": None,
                "max_input_tokens": 1000,
            },
        ),
        "unknown model": (
            "roles",
            "planner",
            {"model_id": "nope", "effort": "low", "temperature": None, "max_input_tokens": 1000},
        ),
    }
    for label, (section, role, value) in cases.items():
        broken = json.loads(json.dumps(base))
        broken[section][role] = value
        with pytest.raises(ValidationError):
            ModelsLock.model_validate(broken)
        _ = label
    missing = json.loads(json.dumps(base))
    del missing["roles"]["ranker"]
    with pytest.raises(ValidationError):
        ModelsLock.model_validate(missing)


def test_image_and_text_bounds_are_conservative_and_reject_unsupported_inputs(lock):
    assert lock.image_tokens_upper_bound(1280, 720) == 1659  # ceil(921600/750*1.35)
    with pytest.raises(SceneLabError):
        lock.image_tokens_upper_bound(4000, 3000)  # beyond the locked billing rule
    with pytest.raises(SceneLabError):
        lock.image_tokens_upper_bound(0, 720)
    assert lock.text_tokens_upper_bound("a" * 1000) == 675  # 1000 bytes / 2.0 * 1.35


def test_cost_arithmetic_is_exact_decimal_and_rounds_up(lock):
    assert lock.cost_usd("claude-opus-5-5", 1_000_000, 1_000_000) == Decimal("24.000000")
    assert lock.cost_usd("claude-sonnet-5-5", 1, 1) == Decimal("0.000012")
    assert usd(0.1) + usd(0.2) == Decimal("0.300000")
    assert usd("0.0000011") == Decimal("0.000002")  # never under-count a reservation
