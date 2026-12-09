"""Resolved findings (the manager's design judgment of 23 Oct): a blocking finding whose gate passes on the parent, as
the cell sees it, leaves the live findings that feed evolution, per parent, never erased; the record carries the
derived marker and recompute checks it; neglect does not count a resolved finding."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.ledger import LedgerFinding, dependencies, live_findings, resolved
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.record import RunRecordV2, load_record, recompute, resolved_by_candidate
from scenelab.runs_v2.visibility import passed_gates, visible_report
from tests.contracts_v2.conftest import load

ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"
B3_DEV = ARTIFACTS / "track-r-baselines-dev-r1" / "b3-d15-r1"
CHAIN_1_PARENT = uuid.UUID("aba8013f-0cab-4aa1-8f35-3a238b93a5db")
SPEC = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))


def _finding(gate: str, *, severity: str = "blocking", fid: str = "f") -> LedgerFinding:
    return LedgerFinding(
        finding_id=fid,
        candidate_id=uuid.uuid4(),
        gate=gate,
        depends_on=dependencies(SPEC, ["/robots/jackal_0"]),  # not stale for SPEC
        severity=severity,  # type: ignore[arg-type]
    )


def _report(passed: dict[str, bool | None]) -> GateReport:
    kinds = {"H.dyn_stuck": "dynamic", "H.dyn_arrival": "dynamic", "OB-PROX": "obligation_t0"}
    return GateReport(
        candidate_id=uuid.uuid4(),
        spec_sha256="0" * 64,
        episode_seed=0,
        built=True,
        worker_seconds=1.0,
        results=[
            GateResult(gate=g, kind=kinds.get(g, "static"), hard=True, passed=p)  # type: ignore[arg-type]
            for g, p in passed.items()
        ],
    )


def _logged_refine_asks() -> list[dict[str, Any]]:
    """The six refine asks of Bx3's chain 1 at its repaired parent, as io.jsonl recorded their live findings."""
    asks = []
    for line in (B3_DEV / "io.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("role") != "evolution":
            continue
        docs = []
        for block in row["blocks"]:
            try:
                docs.append(json.loads(block.get("text", "")))
            except (ValueError, AttributeError):
                continue
        asked = next(d for d in docs if isinstance(d, dict) and "kind" in d and "parent_id" in d)
        if asked["kind"] == "refine" and uuid.UUID(asked["parent_id"]) == CHAIN_1_PARENT:
            asks.append(next(d for d in docs if isinstance(d, dict) and "live_findings" in d))
    return asks


def test_chain_1s_refine_asks_replayed_through_the_rule_keep_only_advisory_findings() -> None:
    """Offline replay of the logged inputs: each of the six refine asks showed 7 live findings; the 4
    blocking ones (OB-PROX, stuck, arrival, tip-over) are resolved on the repaired parent, the 3 advisory
    ones (OB-SHADOW, DM1a, a telemetry note) are kept, and no blocking finding is left."""
    record = load_record(B3_DEV / "run_record.json")
    parent = next(c for c in record.candidates if c.candidate_id == CHAIN_1_PARENT)
    assert parent.report is not None
    passing = passed_gates(visible_report(parent.report, record.cell))
    asks = _logged_refine_asks()
    assert len(asks) == 6
    for shown in asks:
        # evolution is shown each finding with its claim; the ledger's fields are the finding
        findings = [
            LedgerFinding.model_validate({k: f[k] for k in LedgerFinding.model_fields if k in f})
            for f in shown["live_findings"]
        ]
        spec = SceneSpec.model_validate(record.specs[parent.spec_sha256])
        left = live_findings(findings, spec, passing)
        gone = sorted(f.gate for f in findings if f not in left)
        assert gone == ["H.dyn_arrival", "H.dyn_stuck", "H.dyn_tipover", "OB-PROX"]
        assert len(left) == 3 and all(f.severity == "advisory" for f in left)
    derived = resolved_by_candidate(record)[str(CHAIN_1_PARENT)]
    filed = {f.finding_id: f for f in record.findings}
    assert {filed[i].gate for i in derived} >= {
        "OB-PROX",
        "H.dyn_stuck",
        "H.dyn_arrival",
        "H.dyn_tipover",
    }
    assert all(filed[i].severity == "blocking" for i in derived)


def test_a_finding_is_resolved_for_one_parent_and_live_for_another() -> None:
    stuck = _finding("H.dyn_stuck")
    fixed = passed_gates(visible_report(_report({"H.dyn_stuck": True}), "MA"))
    still = passed_gates(visible_report(_report({"H.dyn_stuck": False}), "MA"))
    assert resolved(stuck, fixed) and not resolved(stuck, still)
    assert live_findings([stuck], SPEC, still) == [stuck]
    assert live_findings([stuck], SPEC, fixed) == []
    # advisory findings, findings naming no gate in the report, and unevaluated gates never resolve
    assert not resolved(_finding("H.dyn_stuck", severity="advisory"), fixed)
    assert not resolved(_finding("telemetry"), fixed)
    unevaluated = passed_gates(visible_report(_report({"H.dyn_stuck": None}), "MA"))
    assert not resolved(stuck, unevaluated)


def test_a_gate_the_cell_cannot_see_never_resolves() -> None:
    """MA-static sees t = 0 gates only, so a finding about a dynamic gate is not resolved for it even where
    the gate passes; MA-verdict sees dynamic verdicts (not values), so a passing verdict does resolve."""
    report = _report({"H.dyn_stuck": True, "OB-PROX": True})
    stuck, prox = _finding("H.dyn_stuck"), _finding("OB-PROX")
    static = passed_gates(visible_report(report, "MA-static"))
    assert not resolved(stuck, static) and resolved(prox, static)
    verdict = passed_gates(visible_report(report, "MA-verdict"))
    assert resolved(stuck, verdict)
    names = passed_gates(visible_report(report, "A"))
    assert names == frozenset() and not resolved(prox, names)


def test_the_record_carries_the_derived_marker_and_recompute_checks_it() -> None:
    from tests.runs_v2.test_record import ma_record

    rec = ma_record()
    assert rec.resolved_findings == resolved_by_candidate(rec) and rec.resolved_findings
    assert recompute(rec) == []
    forged = RunRecordV2.model_validate({**rec.model_dump(mode="json"), "resolved_findings": {}})
    assert any("resolved findings recompute" in p for p in recompute(forged))
    old = RunRecordV2.model_validate({**rec.model_dump(mode="json"), "resolved_findings": None})
    assert recompute(old) == []  # a record written before the rule carries no marker to check


def test_refine_asks_in_the_scripted_ma_run_see_no_blocking_finding_about_a_passing_gate() -> None:
    from tests.runs_v2.test_ma_roles import ScriptedModel, run

    model = ScriptedModel()
    scheduler, result = run(model)
    reports = {c.candidate_id: c.report for c in result.candidates}
    filed = {f.finding_id: f for fs in scheduler.roles.findings.values() for f in fs}
    for e in model.evolution_inputs:
        report = reports.get(uuid.UUID(e["parent"]))
        if report is None:
            continue
        passing = passed_gates(visible_report(report, "MA"))
        assert not any(resolved(filed[f], passing) for f in e["live"] if f in filed)


def test_the_critic_bundle_marks_resolved_findings() -> None:
    from scenelab.runs_v2.scheduler import Candidate
    from scenelab.runs_v2.single_agent import critic_bundle

    stuck, still_failing = _finding("H.dyn_stuck", fid="a"), _finding("OB-PROX", fid="b")
    cand = Candidate(
        candidate_id=uuid.uuid4(),
        parent_id=None,
        root_id=uuid.uuid4(),
        kind="root",
        round=0,
        spec=SPEC,
        spec_sha256=SPEC.sha256(),
        report=_report({"H.dyn_stuck": True, "OB-PROX": False}),
    )
    (first, *_) = critic_bundle(cand, "MA", findings=[stuck, still_failing])
    assert json.loads(first["text"])["resolved_findings"] == ["a"]
