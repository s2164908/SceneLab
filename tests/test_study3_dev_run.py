"""The Study 3 dev script's US$ cap (scripts/study3_dev_run.py): every live run carries ``--budget-usd``; 3a asks no
proposal once its calls have spent it, 3b runs under MA-static's caps with the US$ cap lowered to it.  The arms are a
stand-in: no model call, no network."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from scripts import study3_dev_run as dev

from scenelab.runs_v2.caps import caps_for
from scenelab.runs_v2.study3a import ProposalRecord


@pytest.mark.parametrize(
    "argv",
    [
        ["3a", "--needs", "n.json", "--out", "o"],
        ["3b", "--family", "street_yard_v1", "--task-id", "dev-x", "--out", "o"],
        ["3a", "--needs", "n.json", "--out", "o", "--budget-usd", "0"],
        ["3a", "--needs", "n.json", "--out", "o", "--budget-usd", "nan"],
    ],
)
def test_a_run_without_a_positive_budget_is_refused(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        dev.main(argv)
    assert exc.value.code == 2


def test_3b_runs_under_ma_statics_caps_with_the_runs_us_cap() -> None:
    capped = dev._capped(Decimal("0.25"))
    caps = caps_for("MA-static")
    assert capped.usd == Decimal("0.25") and capped.in_loop_executions == caps.in_loop_executions
    assert dev._capped(Decimal("1000")).usd == caps.usd  # never above the cell's own cap


def test_3a_asks_no_proposal_once_the_cap_is_spent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"

    class Stand:
        asked = 0

        def answer(self, need: Any, arm: Any) -> ProposalRecord:
            Stand.asked += 1
            with (out / "calls.jsonl").open("a") as fh:
                fh.write(
                    json.dumps(
                        {
                            "usd": "0.04",
                            "input_tokens": 1,
                            "output_tokens": 1,
                            "outcome": "ok",
                            "stop_reason": "end_turn",
                        }
                    )
                    + "\n"
                )
            return ProposalRecord(
                proposal_id=str(uuid.uuid4()),
                need_id=need.need_id,
                family=need.family,
                arm=arm,
                model_id="stand-in",
                prompt_sha256={},
                outcome="ok",
                reply=None,
                final=None,
                usd="0.04",
            )

    monkeypatch.setattr(dev, "Study3aArms", lambda **kw: Stand())
    monkeypatch.setattr(dev, "locked_model_call", lambda *a, **kw: None)
    monkeypatch.setattr(dev, "ProviderTurnModel", lambda *a, **kw: None)
    monkeypatch.setattr(dev.MonthlySpendGuard, "from_env", classmethod(lambda cls: None))
    needs = dev.REPO / "docs" / "stage3" / "study3" / "dev_needs_3a.json"
    code = dev.main(["3a", "--needs", str(needs), "--out", str(out), "--budget-usd", "0.10"])
    summary = json.loads((out / "summary.json").read_text())
    assert code == 1 and Stand.asked == 3  # 0.00, 0.04, 0.08 started; 0.12 >= 0.10 stops
    assert summary["budget_usd"] == "0.10" and "cap binds" in summary["aborted"]
    assert len(summary["proposals"]) == 3
