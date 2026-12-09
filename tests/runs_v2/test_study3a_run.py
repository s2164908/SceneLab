"""Study 3a's run tool offline (``runs_v2.study3a_run``, ``scenelab study3a``; readiness H4): the Prereg-2 refusal and
the study's other refusals, the seeded order, a resumable ledger (chunks, an interrupted proposal asked again, a
changed input as ATTENTION), the budget, the blinded package with its key apart, and an outcome-free status.  The
arms are a stand-in: no model call, no network."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from scenelab.contracts.v2.study3 import AssetNeed
from scenelab.paths import repo_root
from scenelab.runs_v2 import study3a_run as s3a
from scenelab.runs_v2.provider import ProviderAborted
from scenelab.runs_v2.study3a import ARMS, ProposalRecord

REPO = repo_root()
P2 = "a" * 64


def _config(**over: Any) -> s3a.Study3aConfig:
    base: dict[str, Any] = {
        "run_id": "dev-3a-test",
        "mode": "dev",
        "needs": s3a.DEV_NEEDS_REL,
        "order_seed": 7,
        "blind_seed": 11,
    }
    return s3a.Study3aConfig.model_validate({**base, **over})


def _study(**over: Any) -> dict[str, Any]:
    return {
        "run_id": "study3a",
        "mode": "study",
        "needs": s3a.NEEDS_REL,
        "order_seed": 1,
        "blind_seed": 2,
        "build_tag": "prereg2-v1",
        "prereg2_sha256": P2,
        **over,
    }


class Stand:
    """The arms as a stand-in: each answer logs one call of ``usd`` to the run's call log."""

    def __init__(self, raw: Path, usd: str = "0.01", fail_at: int | None = None) -> None:
        self.raw, self.usd, self.fail_at, self.asked = raw, usd, fail_at, 0

    def answer(self, need: AssetNeed, arm: Any) -> ProposalRecord:
        self.asked += 1
        with (self.raw / "calls.jsonl").open("a") as fh:
            fh.write(json.dumps({"usd": self.usd}) + "\n")
        if self.fail_at == self.asked:
            raise RuntimeError("the process died mid-proposal")
        return ProposalRecord(
            proposal_id=str(uuid.uuid4()),
            need_id=need.need_id,
            family=need.family,
            arm=arm,
            model_id="stand-in",
            prompt_sha256={},
            outcome="ok",
            reply={"need_id": need.need_id, "drafts": [], "abstain": "none fits"},
            final={"need_id": need.need_id, "drafts": [], "abstain": "none fits"},
            usd=self.usd,
        )


def _chunk(
    raw: Path, stand: Stand, config: s3a.Study3aConfig | None = None, **kw: Any
) -> tuple[dict[str, Any], int]:
    config = config or _config()
    needs = s3a.load_needs(REPO, config)
    plan = s3a.schedule(needs, config.arms, config.order_seed)
    header = s3a.header_of(REPO, config, plan, {"model_id": "stand-in"})
    kw.setdefault("budget_usd", Decimal("1"))
    return s3a.run_chunk(config, needs, raw, header, lambda: stand, **kw)


# --- refusals -------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("over", "words"),
    [
        ({"prereg2_sha256": None}, "Prereg-2 is public"),
        ({"build_tag": None}, "build tag"),
        ({"needs": s3a.DEV_NEEDS_REL}, "study needs"),
        ({"arms": ["cite", "grounded"]}, "every arm"),
        ({"prereg2_sha256": "not-a-hash"}, "prereg2_sha256"),
    ],
)
def test_a_study_config_is_refused_without_prereg2_and_its_other_inputs(
    over: dict[str, Any], words: str
) -> None:
    with pytest.raises(ValidationError, match=words):
        s3a.Study3aConfig.model_validate(_study(**over))
    assert s3a.Study3aConfig.model_validate(_study()).mode == "study"


def test_a_dev_run_reads_dev_needs_only_and_a_study_run_never_does() -> None:
    assert len(s3a.load_needs(REPO, _config())) == 4
    with pytest.raises(ValueError, match="development needs only"):
        s3a.load_needs(REPO, _config(needs=s3a.NEEDS_REL))
    study = s3a.Study3aConfig.model_validate(_study())
    assert len(s3a.load_needs(REPO, study)) == 40


def test_the_lock_section_is_the_committed_lock_and_a_changed_prompt_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    committed = json.loads((REPO / s3a.LOCK_REL).read_text())["study3a"]
    assert s3a.lock_section(REPO) == committed and s3a.lock_refusals(REPO) == []
    from scenelab.runs_v2 import study3a

    real = study3a.load_study3_prompt
    monkeypatch.setattr(
        study3a,
        "load_study3_prompt",
        lambda name: (real(name)[0], "f" * 64 if name == "asset_cite" else real(name)[1]),
    )
    assert s3a.lock_refusals(REPO) == [
        f"{s3a.LOCK_REL}: study3a.prompts_sha256 differs from the files"
    ]


# --- the order ------------------------------------------------------------------------------------------
def test_the_order_is_seeded_complete_and_keeps_a_needs_arms_together() -> None:
    needs = s3a.load_needs(REPO, _config())
    plan = s3a.schedule(needs, list(ARMS), 7)
    assert plan == s3a.schedule(needs, list(ARMS), 7)
    assert sorted(plan) == sorted((n.need_id, a) for n in needs for a in ARMS)
    for i in range(0, len(plan), 3):  # each need's arms one after the other
        assert len({need for need, _ in plan[i : i + 3]}) == 1
    orders = {tuple(s3a.schedule(needs, list(ARMS), seed)) for seed in range(8)}
    assert len(orders) > 1
    one_arm = s3a.schedule(needs, ["cite"], 7)
    assert sorted(one_arm) == sorted((n.need_id, "cite") for n in needs)


# --- the ledger -----------------------------------------------------------------------------------------
def test_chunks_resume_and_the_last_writes_the_package_with_the_key_apart(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    stand = Stand(raw)
    summary, code = _chunk(raw, stand, max_proposals=5)
    assert code == s3a.EXIT_REMAINING and summary["done"] == 5 and summary["left"] == 7
    assert not (raw / "package").exists()
    summary, code = _chunk(raw, stand)
    assert code == s3a.EXIT_COMPLETE and summary["done"] == 12 and summary["package"] is True
    assert stand.asked == 12  # nothing asked twice
    records = [json.loads(x) for x in (raw / "proposals.jsonl").read_text().splitlines()]
    assert len({(r["need_id"], r["arm"]) for r in records}) == 12
    cards = [json.loads(x) for x in (raw / "package" / "cards.jsonl").read_text().splitlines()]
    key = json.loads((raw / "key" / "key.json").read_text())
    assert len(cards) == 12 and set(key) == {c["card_id"] for c in cards}
    assert not any("arm" in c or "proposal_id" in c for c in cards)
    assert sorted(p.name for p in (raw / "package").iterdir()) == ["cards.jsonl"]
    summary, code = _chunk(raw, Stand(raw))  # a complete run asks nothing more
    assert code == s3a.EXIT_COMPLETE and summary["asked"] == 0


def test_a_proposal_a_dead_process_left_is_logged_interrupted_and_asked_again(
    tmp_path: Path,
) -> None:
    raw = tmp_path / "raw"
    with pytest.raises(RuntimeError, match="died"):
        _chunk(raw, Stand(raw, fail_at=3))
    summary, code = _chunk(raw, Stand(raw))
    assert code == s3a.EXIT_COMPLETE and summary["interrupted"] == 1 and summary["done"] == 12
    assert summary["spent_usd"] == "0.13"  # the interrupted proposal's call still counts
    _chunk(raw, Stand(raw))  # logged once, not again on every chunk
    rows = [json.loads(x) for x in (raw / "ledger.jsonl").read_text().splitlines()]
    assert sum(r["type"] == "interrupted" for r in rows) == 1


def test_a_changed_frozen_input_is_attention(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _chunk(raw, Stand(raw), max_proposals=1)
    summary, code = _chunk(raw, Stand(raw), config=_config(blind_seed=12))
    assert code == s3a.EXIT_ATTENTION and "config" in summary["attention"]


def test_the_budget_binds_before_a_proposal_could_pass_it(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    summary, code = _chunk(raw, Stand(raw, usd="0.10"), budget_usd=Decimal("0.45"))
    assert code == s3a.EXIT_ATTENTION and "budget binds" in summary["attention"]
    assert Decimal(summary["spent_usd"]) <= Decimal("0.45") and summary["done"] == 4
    summary, code = _chunk(raw, Stand(raw, usd="0.10"), budget_usd=Decimal("2"))  # raised: DEC-45
    assert code == s3a.EXIT_COMPLETE and summary["done"] == 12


def test_a_provider_stop_is_attention_and_logged(tmp_path: Path) -> None:
    raw = tmp_path / "raw"

    class Aborting(Stand):
        def answer(self, need: AssetNeed, arm: Any) -> ProposalRecord:
            raise ProviderAborted("the month's API budget cannot take the next call")

    summary, code = _chunk(raw, Aborting(raw))
    assert code == s3a.EXIT_ATTENTION and "provider stopped" in summary["attention"]
    rows = [json.loads(x) for x in (raw / "ledger.jsonl").read_text().splitlines()]
    assert rows[-1]["type"] == "stop"


def test_status_is_outcome_free(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _chunk(raw, Stand(raw), max_proposals=4)
    config = _config()
    plan = s3a.schedule(s3a.load_needs(REPO, config), config.arms, config.order_seed)
    status = s3a.status_of(raw, plan)
    assert status["done"] == 4 and status["left"] == 8
    assert not {"abstain", "outcome", "arm", "reply", "final"} & set(json.dumps(status).split('"'))


# --- the command ----------------------------------------------------------------------------------------
def _cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    from scenelab.cli import main

    code = main(["study3a", *args])
    return code, json.loads(capsys.readouterr().out)


def test_the_command_refuses_a_study_run_before_prereg2_and_touches_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps(_study(prereg2_sha256=None)))
    raw = tmp_path / "raw"
    code, out = _cli(["run", "--config", str(cfg), "--out", str(raw), "--budget-usd", "5"], capsys)
    assert code == 2 and "Prereg-2 is public" in out["error"] and not raw.exists()
    cfg.write_text(json.dumps(_study(build_tag="no-such-tag")))
    code, out = _cli(["run", "--config", str(cfg), "--out", str(raw), "--budget-usd", "5"], capsys)
    assert code == 2 and any("build tag" in r for r in out["refusals"]) and not raw.exists()


def test_the_command_schedules_needs_a_budget_and_runs_dev_chunks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.commands import study3a as command

    cfg = tmp_path / "c.json"
    cfg.write_text(_config().model_dump_json())
    code, out = _cli(["schedule", "--config", str(cfg)], capsys)
    assert code == 0 and out["proposals"] == 12 and len(out["order"]) == 12
    raw = tmp_path / "raw"
    code, out = _cli(["run", "--config", str(cfg), "--out", str(raw)], capsys)
    assert code == 2 and "--budget-usd" in out["error"]
    monkeypatch.setattr(command, "live_arms", lambda r: Stand(r))
    code, out = _cli(
        [
            "run",
            "--config",
            str(cfg),
            "--out",
            str(raw),
            "--budget-usd",
            "1",
            "--max-proposals",
            "2",
        ],
        capsys,
    )
    assert code == 1 and out["done"] == 2
    code, out = _cli(["status", "--config", str(cfg), "--out", str(raw)], capsys)
    assert code == 0 and out["left"] == 10
