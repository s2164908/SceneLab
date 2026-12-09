"""``scenelab model-canary``: never reports success without a live answer."""

from __future__ import annotations

import json

from scenelab import cli


def test_blocked_without_a_verified_price_table(tmp_path, monkeypatch):
    from scenelab.commands import models as models_command
    from scenelab.models.registry import load_models_lock

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    real = load_models_lock()
    unverified = real.model_copy(
        update={
            "price_source": real.price_source.model_copy(update={"verified_by_operator": False})
        }
    )
    monkeypatch.setattr(models_command, "load_models_lock", lambda: unverified)
    assert cli.main(["model-canary", "--out", str(tmp_path)]) == cli.EXIT_FAILURE
    report = json.loads((tmp_path / "canary.json").read_text())
    assert report["status"] == "blocked" and report["provider"] == "anthropic"
    assert (
        report["price_table_verified_by_operator"] is False
        and len(report["price_table_sha256"]) == 64
    )
    assert "sk-" not in json.dumps(report)


def test_live_canary_fails_without_a_credential_and_leaks_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert cli.main(["model-canary", "--out", str(tmp_path)]) == cli.EXIT_FAILURE
    report = json.loads((tmp_path / "canary.json").read_text())
    assert report["status"] == "failed"
    assert report["checks"]["text"]["status"] in ("blocked", "failed")
    assert "sk-" not in json.dumps(report)


def test_mock_mode_exercises_the_plumbing_and_is_labelled(tmp_path):
    assert cli.main(["model-canary", "--mock", "--out", str(tmp_path)]) == cli.EXIT_OK
    report = json.loads((tmp_path / "canary.json").read_text())
    assert report["status"] == "mock_only" and report["provider"] == "mock"
    assert report["checks"]["text"]["status"] == "passed"
    assert report["checks"]["vision"]["status"] == "not_run"  # no real frames were supplied
    assert report["ledger"][0]["status"] == "SUCCEEDED" and report["spent_usd"] > 0


def test_mock_vision_canary_uses_supplied_frames(tmp_path):
    from tests.agents.conftest import png_bytes

    frames = tmp_path / "evidence" / "frames"
    frames.mkdir(parents=True)
    (frames / "chase_t0.png").write_bytes(png_bytes())
    (frames / "chase_t0_mask.png").write_bytes(png_bytes())  # masks are never sent to a model
    out = tmp_path / "out"
    assert (
        cli.main(
            [
                "model-canary",
                "--mock",
                "--out",
                str(out),
                "--evidence-dir",
                str(tmp_path / "evidence"),
            ]
        )
        == 0
    )
    report = json.loads((out / "canary.json").read_text())
    assert report["checks"]["vision"]["status"] == "passed" and len(report["ledger"]) == 2


def test_invalid_budget_is_rejected(tmp_path):
    assert (
        cli.main(["model-canary", "--budget-usd", "0", "--out", str(tmp_path)]) == cli.EXIT_INVALID
    )
