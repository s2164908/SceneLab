"""S3-B19: the intent-drift rate (IDR) and the stage 3 model lock (DEC-36; withdrawn by DEC-38; every
stage 3 role on Claude Haiku 5.5 since DEC-43)."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from scripts.stage3_price_check import run_check

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.models.adapters import AnthropicAdapter, MockAdapter, ProviderRequest
from scenelab.models.monthly_budget import MonthlySpendGuard
from scenelab.models.stage3_lock import (
    Stage3Lock,
    call_cost_usd,
    image_tokens,
    load_stage3_lock,
    tier_for,
    worst_case_usd,
)
from scenelab.paths import config_dir
from scenelab.verify_v2.idr import intent_drift
from tests.contracts_v2.conftest import load

REPO = Path(__file__).resolve().parents[2]


def _apt() -> tuple[SceneSpec, GoalSpec]:
    return (
        SceneSpec.model_validate(load("scenes/apartment_canonical.json")),
        GoalSpec.model_validate(load("goals/apartment_canonical.json")),
    )


def _edit(spec: SceneSpec, change: Any) -> SceneSpec:
    doc = copy.deepcopy(spec.model_dump(mode="json"))
    change(doc)
    return SceneSpec.model_validate(doc)


# --- IDR -----------------------------------------------------------------------------------------
def test_idr_is_zero_for_the_root_itself() -> None:
    root, goal = _apt()
    d = intent_drift(root, root, goal)
    assert d.rate == 0.0 and d.fields_total > 0
    assert set(d.per_object) == {"cart_01"}  # jackal_0 and thr_kitchen are not objects


def test_idr_counts_protected_motion_nav_render_physics_fields() -> None:
    root, goal = _apt()
    carving = _edit(root, lambda d: d["objects"]["cart_01"]["nav"].update(role="obstacle_carving"))
    d = intent_drift(root, carving, goal)
    assert d.fields_changed == 1 and d.changed == ("/objects/cart_01/nav/role",)
    assert d.rate == pytest.approx(1 / d.fields_total)
    # Placement is not an intent field, and unprotected objects never count.
    moved = _edit(root, lambda d: d["objects"]["cart_01"]["transform"].update(yaw_deg=10.0))
    assert intent_drift(root, moved, goal).fields_changed == 0
    chair = _edit(root, lambda d: d["objects"]["chair_01"]["physics"].update(mass_kg=9.0))
    assert intent_drift(root, chair, goal).fields_changed == 0


def test_idr_counts_a_missing_protected_object_as_fully_drifted() -> None:
    root, goal = _apt()
    gone = _edit(root, lambda d: d["objects"].pop("cart_01"))
    d = intent_drift(root, gone, goal)
    assert d.missing_objects == ("cart_01",) and d.rate == 1.0


def test_idr_is_undefined_without_protected_objects() -> None:
    root, goal = _apt()
    no_objects = GoalSpec.model_validate(
        {
            **goal.model_dump(mode="json"),
            "protected_ids": ["jackal_0"],
            "protected_feature_ranges": {},
        }
    )
    assert intent_drift(root, root, no_objects).rate is None


# --- the stage 3 lock ----------------------------------------------------------------------------
def test_the_pilot_pinned_models_lock_is_untouched() -> None:
    """Stage 3's models go in their own locks: the pilot pins config/models.lock.json byte for byte,
    and the live pipeline lock of DEC-43 is a separate file."""
    pinned = json.loads((REPO / "benchmarks" / "heldout_v1.lock.json").read_text())
    from scenelab.models.registry import load_models_lock, pinned_models_lock_path

    expected = pinned["frozen_inputs"]["models_lock_sha256"]
    assert load_models_lock(pinned_models_lock_path()).table_sha256 == expected
    assert load_models_lock().table_sha256 != expected  # new runs record the live lock's hash
    assert sha256_hex((config_dir() / "models.stage3.lock.json").read_bytes()) != expected


def test_haiku_rates_and_tiers() -> None:
    """Claude Haiku 5.5's tiered rates (verified 2026-10-15, re-read 2026-10-21; DEC-43)."""
    lock = load_stage3_lock()
    m = lock.model("claude-haiku-5-5")
    assert lock.price_sources["anthropic"].verified_by_operator is True
    assert tier_for(m, 100_000).input == 0.10 and tier_for(m, 100_001).input == 0.50
    # 100k input + 1k output at the lower tier; one more prompt token moves every token up a tier.
    assert call_cost_usd(m, input_tokens=100_000, output_tokens=1_000) == Decimal("0.010500")
    assert call_cost_usd(m, input_tokens=100_001, output_tokens=1_000) == Decimal("0.052501")
    # Cache reads count toward the prompt length that picks the tier.
    assert (
        call_cost_usd(m, input_tokens=1_000, output_tokens=0, cache_read_tokens=99_999).compare(
            Decimal("0.001000")
        )
        > 0
    )
    # The worst case prices the prompt as a 5-minute cache write (0.125), the dearer prompt rate.
    assert worst_case_usd(m, prompt_tokens=200, max_output_tokens=256) == Decimal("0.000153")


def test_image_tokens_follow_the_patch_rule() -> None:
    m = load_stage3_lock().model("claude-haiku-5-5")
    assert image_tokens(m, 1280, 720) == 46 * 26 == 1196
    assert image_tokens(m, 1920, 1080) == 2691  # Anthropic's vision guide, high-resolution tier
    assert image_tokens(m, 3840, 2160) == 4784
    assert image_tokens(m, 200, 200) == 64


def test_only_the_single_agent_cells_reach_the_long_context_tier() -> None:
    """The judge and annotator stay in Claude Haiku 5.5's cheaper tier; S* and S*-struct keep their
    256k input cap (OD-17, DEC-32), so a request over 100k pays the long-context rates (DEC-43)."""
    lock = load_stage3_lock()
    long_tier = set()
    for name, role in lock.roles.items():
        first = lock.model(role.model_id).tiers[0].max_prompt_tokens
        if first is not None and role.max_input_tokens > first:
            long_tier.add(name)
    assert long_tier == {"single_agent", "single_agent_struct"}


def test_lock_rules() -> None:
    raw = json.loads((config_dir() / "models.stage3.lock.json").read_text())
    bad = copy.deepcopy(raw)
    bad["models"][0]["tiers"].reverse()
    with pytest.raises(ValueError, match="unbounded"):
        Stage3Lock.model_validate(bad)
    bad = copy.deepcopy(raw)
    bad["roles"]["offline_judge"]["model_id"] = "claude-unknown"
    with pytest.raises(ValueError, match="unknown model"):
        Stage3Lock.model_validate(bad)


def test_every_stage_3_role_runs_on_claude_haiku() -> None:
    """DEC-43: every stage 3 role runs on Claude Haiku 5.5, DeepSeek's entry is unapproved (kept as
    the record of the pilot's rates), and a role that names an unapproved model is refused by the
    lock itself."""
    lock = load_stage3_lock()
    assert "DEC-43" in lock.decisions
    assert lock.model("deepseek-flash").approved is False
    assert {n: r.model_id for n, r in lock.roles.items()} == {
        "offline_judge": "claude-haiku-5-5",
        "fm_annotator": "claude-haiku-5-5",
        "single_agent": "claude-haiku-5-5",
        "single_agent_struct": "claude-haiku-5-5",
        "asset_scout": "claude-haiku-5-5",  # Study 3a's three arms (S3-B37)
        "asset_surveyor": "claude-haiku-5-5",
    }
    raw = json.loads((config_dir() / "models.stage3.lock.json").read_text())
    raw["roles"]["fm_annotator"]["model_id"] = "deepseek-flash"
    with pytest.raises(ValueError, match="unapproved model"):
        Stage3Lock.model_validate(raw)


def test_the_two_locks_name_the_same_model_for_the_pipeline_and_stage_3() -> None:
    """The live pipeline lock (conditions A and B) and the stage 3 roles use one model at one set of
    rates, so a cross-cell comparison is never a comparison of models."""
    from scenelab.models.registry import load_models_lock

    v2 = load_models_lock()
    s3 = load_stage3_lock().model("claude-haiku-5-5")
    assert {cfg.model_id for cfg in v2.roles.values()} == {"claude-haiku-5-5"}
    entry = v2.model("claude-haiku-5-5")
    assert entry.long_context is not None
    assert (entry.input_usd_per_mtok, entry.output_usd_per_mtok) == (
        s3.tiers[0].input,
        s3.tiers[0].output,
    )
    assert entry.long_context.above_prompt_tokens == s3.tiers[0].max_prompt_tokens
    assert (entry.long_context.input_usd_per_mtok, entry.long_context.output_usd_per_mtok) == (
        s3.tiers[1].input,
        s3.tiers[1].output,
    )


def test_judge_and_annotator_roles_fit_the_model() -> None:
    """Reasoning is billed as output, so the roles keep the single-agent output room."""
    lock = load_stage3_lock()
    for name in ("offline_judge", "fm_annotator"):
        role = lock.roles[name]
        assert role.effort in ("low", "medium", "high", "xhigh", "max"), name
        assert role.max_output_tokens == 16384, name  # thinking counts toward it (DEC-43)
        assert role.max_input_tokens <= lock.model(role.model_id).context_tokens, name


# --- the adapter and the price check -------------------------------------------------------------
def test_haiku_requests_carry_effort_and_no_sampling_parameters() -> None:
    """Claude Haiku 5.5 rejects non-default sampling parameters and thinking budgets; the project
    adapter sends neither unless a role sets one, and puts effort in output_config."""
    sent: dict[str, Any] = {}

    class FakeMessages:
        def create(self, **kwargs: Any) -> Any:
            sent.update(kwargs)
            from types import SimpleNamespace

            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="OK")],
                usage=SimpleNamespace(input_tokens=20, output_tokens=5),
                id="msg_1",
                stop_reason="end_turn",
                model="claude-haiku-5-5",
            )

    from types import SimpleNamespace

    adapter = AnthropicAdapter(client=SimpleNamespace(messages=FakeMessages()))
    adapter.complete(
        ProviderRequest(model_id="claude-haiku-5-5", system="s", user_text="u", effort="medium")
    )
    assert sent["output_config"] == {"effort": "medium"}
    assert "temperature" not in sent and "thinking" not in sent and "top_p" not in sent


def test_price_check_is_blocked_until_the_rates_are_verified() -> None:
    raw = json.loads((config_dir() / "models.stage3.lock.json").read_text())
    raw["price_sources"]["anthropic"]["verified_by_operator"] = False
    lock = Stage3Lock.model_validate(raw)
    report = run_check(
        lock, "offline_judge", Decimal("0.01"), MockAdapter().default(MockAdapter.ok("OK"))
    )
    assert report["status"] == "blocked" and "operator-verified" in report["reason"]


def test_price_check_passes_on_a_verified_lock() -> None:
    lock = load_stage3_lock()
    adapter = MockAdapter().default(MockAdapter.ok("OK", input_tokens=20, output_tokens=40))
    report = run_check(lock, "offline_judge", Decimal("0.01"), adapter)
    assert report["status"] == "passed"
    assert Decimal(report["cost_usd"]) == Decimal("0.000022")  # 20 in at 0.10, 40 out at 0.50
    assert adapter.requests[0].model_id == "claude-haiku-5-5"
    assert adapter.requests[0].effort == "high"
    too_small = run_check(lock, "offline_judge", Decimal("0.0001"), adapter)
    assert too_small["status"] == "blocked"


def test_price_check_is_blocked_without_the_anthropic_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-not-for-anthropic")
    report = run_check(load_stage3_lock(), "fm_annotator", Decimal("0.01"), None)
    assert report["status"] == "blocked" and "ANTHROPIC_API_KEY" in report["reason"]


def test_price_check_passes_the_monthly_guard(tmp_path: Path) -> None:
    lock = load_stage3_lock()
    adapter = MockAdapter().default(MockAdapter.ok("OK", input_tokens=20, output_tokens=40))
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("100"))
    report = run_check(lock, "offline_judge", Decimal("0.01"), adapter, guard)
    assert report["status"] == "passed" and guard.month_to_date() == Decimal("0.000022")
    full = MonthlySpendGuard(tmp_path / "full.jsonl", Decimal("0.0001"))
    blocked = run_check(lock, "offline_judge", Decimal("0.01"), adapter, full)
    assert blocked["status"] == "blocked" and "monthly API budget" in blocked["reason"]
    assert len(adapter.requests) == 1  # the blocked check sent nothing


def test_a_single_context_turn_has_the_planners_output_room() -> None:
    """Any S* or S*-struct turn may write a whole root, so its output cap is MA's largest, the
    planner's (dev run r7: planners at 16,384 were cut off while thinking)."""
    from scenelab.runs_v2.ma_roles import ROLE_LIMITS

    lock = load_stage3_lock()
    top = max(cap for _, cap in ROLE_LIMITS.values())
    assert ROLE_LIMITS["planner"][1] == top == 32768
    for name in ("single_agent", "single_agent_struct"):
        assert lock.roles[name].max_output_tokens == top, name
