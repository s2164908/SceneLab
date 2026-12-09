"""The prevalence arm in ``analyze_stage3()`` (06 §2.1, §4.3; the manager's design judgments of 23 Oct): records marked
``arm: "prevalence"`` stay out of every Study 1 computation, and the prevalence-arm rate (the gap's flag on each
prompt's one root, on the DVC replays) sits beside MA-static's gap; ``load_records`` reads a campaign's raw layout."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.campaign import PREVALENCE_SELECTION_RULE, PREVALENCE_STOP_REASON
from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.eval_v2.analyze import analyze_stage3, final_check, load_records, prevalence_arm
from scenelab.runs_v2.record import RunRecordV2, recompute, with_replays, write_record
from tests.eval_v2.test_analyze import GATES, LINT, NO_CHECK, c1, campaign
from tests.runs_v2.test_record import ma_record, replayed

BASE = ma_record(
    "G"
)  # candidate 0: a root whose cart blocks the robot; candidate 3: the carving repair


def prevalence(
    task_id: str, *, gap: bool = True, static_fail: bool = False, refused: bool = False
) -> RunRecordV2:
    """A prevalence record as the runner writes it: one MA-static root executed once (a spec that gets stuck, or
    one that passes), replayed on the DVC seeds; ``static_fail`` fails a static gate on seed 11; ``refused``: the
    root was refused before execution."""
    doc: dict[str, Any] = BASE.model_dump(mode="json")
    one = dict(doc["candidates"][0 if gap else 3])
    one.update(kind="root", parent_id=None, root_id=one["candidate_id"], round=0, exec_index=0)
    doc.update(
        run_id=str(uuid.uuid4()),
        cell="MA-static",
        task_id=task_id,
        candidates=[] if refused else [one],
        specs={} if refused else {one["spec_sha256"]: doc["specs"][one["spec_sha256"]]},
        rankings=[],
        first_rank=None,
        judgements=None,
        findings=[],
        rejections=[],
        resolved_findings={},
        selected_id=None if refused else one["candidate_id"],
        selection_rule=PREVALENCE_SELECTION_RULE,
        stop_reason=PREVALENCE_STOP_REASON,
        rounds=0,
        budget={**doc["budget"], "executions": 0 if refused else 1},
        arm="prevalence",
    )
    rec = RunRecordV2.model_validate(doc)
    if refused:
        return with_replays(rec, {})
    rec = replayed(rec, DVC_SEEDS)
    if static_fail:
        doc = rec.model_dump(mode="json")
        static = next(
            g for g in doc["replays"]["11"]["results"] if g["kind"] == "static" and g["hard"]
        )
        static["passed"] = False
        rec = RunRecordV2.model_validate(doc)
    return rec


ARM = [
    prevalence("p-apt-0"),
    prevalence("p-apt-1"),
    prevalence("p-apt-2", gap=False),
    prevalence("p-apt-3", static_fail=True),
    prevalence("p-yard-0", refused=True),
]
FAMILIES = {"p-yard-0": "street_yard_v1"}  # a refused root stored no spec: the task set places it


def analysis(records: list[RunRecordV2], **kw: Any) -> dict[str, Any]:
    study1 = [r for r in records if r.arm is None]
    return analyze_stage3(
        records,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        **GATES,
        derived=c1(study1),
        block_family=FAMILIES,
        **NO_CHECK,
        **kw,
    )


def test_the_rate_is_the_gaps_flag_on_each_root_with_its_counts_pooled_and_per_family() -> None:
    out = analysis(campaign() + ARM)["prevalence_arm"]
    pooled = out["pooled"]
    assert (pooled["started"], pooled["no_root_executed"], pooled["without_three_dvc_replays"]) == (
        5,
        1,
        1,
    )
    assert (
        pooled["static_valid"] == 3
    )  # the two stuck roots and the passing one; not the static failure
    assert (pooled["rate"]["k"], pooled["rate"]["n"]) == (2, 4)
    lo, hi = pooled["rate"]["wilson95"]
    assert 0 < lo < 0.5 < hi < 1 and "claimed" not in pooled
    apt, yard = out["families"]["apartment_v1"], out["families"]["street_yard_v1"]
    assert (apt["started"], apt["rate"]["k"], apt["rate"]["n"]) == (4, 2, 4)
    assert (yard["started"], yard["no_root_executed"], yard["rate"]["n"]) == (1, 1, 0)
    flags = {p["task_id"]: p["gap"] for p in out["prompts"]}
    assert flags == {
        "p-apt-0": True,
        "p-apt-1": True,
        "p-apt-2": False,
        "p-apt-3": False,
        "p-yard-0": None,
    }
    assert out["expected"] == {"prompts": 16, "per_family": 8} and out["count_matches"] is False


def test_table1s_gap_column_carries_it_in_ma_statics_row_and_family_groups_only() -> None:
    out = analysis(campaign() + ARM)
    rows = {r["cell"]: r for r in out["table1"]}
    rate = out["prevalence_arm"]["pooled"]["rate"]
    assert rows["MA-static"]["static_dynamic_gap"]["prevalence_arm_rate"] == rate
    group = rows["MA-static"]["groups"]["apartment_v1/G"]["static_dynamic_gap"]
    assert group["prevalence_arm_rate"] == out["prevalence_arm"]["families"]["apartment_v1"]["rate"]
    for cell, row in rows.items():
        if cell != "MA-static":
            assert row["static_dynamic_gap"]["prevalence_arm_rate"].startswith(
                "see MA-static's row"
            )


def test_prevalence_records_change_nothing_in_study_1() -> None:
    def study1(out: dict[str, Any]) -> dict[str, Any]:
        rows = json.loads(json.dumps(out["table1"]))
        for row in rows:
            for column in [row, *row.get("groups", {}).values()]:
                column.get("static_dynamic_gap", {}).pop("prevalence_arm_rate", None)
        return {
            "table1": rows,
            **{
                k: out[k]
                for k in (
                    "records",
                    "blocks",
                    "confirmatory",
                    "sensitivities",
                    "run_metrics",
                    "binding_caps",
                )
            },
        }

    runs = campaign()
    without, with_arm = analysis(runs), analysis(runs + ARM)
    assert study1(json.loads(json.dumps(with_arm, default=str))) == study1(
        json.loads(json.dumps(without, default=str))
    )
    static = next(r for r in with_arm["table1"] if r["cell"] == "MA-static")
    assert static["dvc"]["n"] == 6 and with_arm["prevalence_records"] == 5
    assert without["prevalence_arm"]["pooled"]["started"] == 0


def test_a_prompt_run_twice_is_refused_and_a_full_arm_matches_06s_count() -> None:
    with pytest.raises(ValueError, match="two runs of"):
        prevalence_arm([prevalence("p-apt-0"), prevalence("p-apt-0")])
    full = [prevalence(f"p-apt-{i}") for i in range(8)] + [
        prevalence(f"p-yard-{i}", refused=True) for i in range(8)
    ]
    out = prevalence_arm(full, {f"p-yard-{i}": "street_yard_v1" for i in range(8)})
    assert out["count_matches"] is True and out["pooled"]["started"] == 16


def test_an_unmarked_prevalence_record_would_be_an_ma_static_block_and_is_refused() -> None:
    unmarked = prevalence("p-apt-0").model_copy(update={"arm": None})
    assert any("without its arm marker" in p for p in recompute(unmarked))
    with pytest.raises(ValueError, match="MA has no DVC for blocks"):
        analysis([*campaign(), unmarked])


def test_recompute_checks_the_arms_shape() -> None:
    def arm_problems(r: RunRecordV2) -> list[str]:
        return [p for p in recompute(r) if "prevalence" in p]

    assert arm_problems(prevalence("p-apt-0")) == []
    assert arm_problems(prevalence("p-yard-0", refused=True)) == []
    two = BASE.model_copy(
        update={
            "cell": "MA-static",
            "arm": "prevalence",
            "selection_rule": PREVALENCE_SELECTION_RULE,
            "stop_reason": PREVALENCE_STOP_REASON,
        }
    )
    assert any("one root, executed at most once" in p for p in arm_problems(two))
    assert any("no ranking, verdict or finding" in p for p in arm_problems(two))
    wrong_cell = prevalence("p-apt-0").model_copy(update={"cell": "MA"})
    assert any("MA-static on Track G" in p for p in arm_problems(wrong_cell))
    plain_rule = prevalence("p-apt-0").model_copy(update={"stop_reason": "round limit"})
    assert any("without the arm's selection rule" in p for p in arm_problems(plain_rule))


def test_a_final_prevalence_record_needs_the_dvc_replays_only() -> None:
    """MA-static carries DVC-heldout at every size, its prevalence runs do not (06 §2.1: 3 replays)."""
    rec = prevalence("p-apt-0")
    assert not any("held-out" in p or "heldout" in p for p in final_check("S-full")(rec))


def test_load_records_reads_the_raw_layout(tmp_path: Path) -> None:
    """A campaign's runs/<run_id>/ holds the record, its sidecar and the jobs; only the records load."""
    runs = tmp_path / "runs"
    recs = [prevalence("p-apt-0"), campaign()[0]]
    for rec in recs:
        run_dir = runs / str(rec.run_id)
        (run_dir / "candidates" / "c").mkdir(parents=True)
        write_record(run_dir / "run_record.json", rec)
        (run_dir / "sidecar.json").write_text(json.dumps({"arm": rec.arm}), encoding="utf-8")
        (run_dir / "candidates" / "c" / "spec.json").write_text("{}", encoding="utf-8")
        (run_dir / "candidates" / "c" / "gate_report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "schedule.json").write_text("{}", encoding="utf-8")
    loaded = load_records(tmp_path)
    assert sorted(str(r.run_id) for r in loaded) == sorted(str(r.run_id) for r in recs)
    assert {r.arm for r in loaded} == {"prevalence", None}


def test_the_root_proposals_are_counted_per_prompt_and_pooled() -> None:
    """The manager's ruling after smoke 3: a root refused at plan time is proposed again, up to 3 proposals; the arm
    reports how many each prompt took, and a record written before the field says nothing."""
    from tests.runs_v2.test_record import edit

    records = [
        edit(prevalence("p-apt-1"), root_proposals=2),
        edit(
            prevalence("p-apt-2", refused=True), root_proposals=3
        ),  # all 3 rejected: no root executed
        prevalence("p-apt-3"),
    ]
    out = prevalence_arm(records)
    assert [p["root_proposals"] for p in out["prompts"]] == [2, 3, None]
    assert out["pooled"]["root_proposals"] == {"1": 0, "2": 1, "3": 1, "not_recorded": 1}
    assert out["pooled"]["no_root_executed"] == 1 and out["pooled"]["started"] == 3
