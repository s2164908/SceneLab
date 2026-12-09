"""Study 2's analysis (P2-N2 to P2-N5, P2-N7): its own entry point, OC3, OC5, Q2-H1 to Q2-H5, Table 2 and the wall."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.eval_v2.study2 import (
    OC1_PENDING,
    Instance,
    Run,
    analyze_study2,
    oc3,
    oc5,
    q2_h1_reading,
    q2_h2,
    q2_h3,
    q2_h4,
    q2_h5,
    study2_wall,
)
from scenelab.runs_v2 import campaign as harness
from tests.eval_v2.test_analyze import BASE_G, campaign
from tests.runs_v2.test_record import edit

PROMPTS = ("p1", "p2", "p3")


def make_run(
    org: str,
    inst: Instance,
    dvc: int,
    tokens: int = 10_000,
    oc2: tuple[int, int] = (0, 0),
) -> Run:
    misses, children = oc2
    return Run(
        org=org,
        instance=inst,
        task_id=f"q2-{inst.prompt}-n{inst.n}-s{inst.seed}",
        run_id=str(uuid.uuid4()),
        dvc=dvc,
        input_tokens=tokens // 2,
        output_tokens=tokens - tokens // 2,
        construction_tokens=tokens,
        calls=10,
        usd=tokens / 1e6,
        worker_seconds=600.0,
        wall_s=1800.0,
        metrics={
            "oc2": {
                "rate": misses / children if children else None,
                "children": children,
                "misses": misses,
                "unjudged": 0,
            },
            "ac": {"share": None, "judged": 0, "correct": 0},
            "coupling": {"cm1": None, "cm2": None, "n_cm1": 0, "n_cm2": 0},
        },
    )


def record(org: str, inst: Instance, dvc: bool, tokens: int = 10_000) -> Any:
    return edit(
        BASE_G,
        run_id=str(uuid.uuid4()),
        cell=f"Q2-{org}",
        task_id=f"q2-{inst.prompt}-n{inst.n}-s{inst.seed}",
        dvc={"valid": dvc, "per_seed": {"11": dvc, "22": dvc, "33": dvc}},
        dvc_heldout=None,
        calls=[
            {"role": "planner", "input_tokens": tokens // 2, "output_tokens": tokens - tokens // 2}
        ],
    )


def manifest(records: list[Any]) -> dict[str, Instance]:
    out = {}
    for r in records:
        _, p, n, s = r.task_id.split("-")
        out[r.task_id] = Instance(p, int(n[1:]), int(s[1:]))
    return out


def test_study_2_reads_its_own_version_1_only_and_builds_table_2() -> None:
    q2 = [
        record(org, Instance(p, n), dvc=(org == "Hy"))
        for org in ("SC", "Fn", "Hi", "Hy", "Hy-inv")
        for p in PROMPTS
        for n in (5, 30)
    ]
    q2 += [record("Hi-obj", Instance(p, 5), dvc=False) for p in PROMPTS]
    q2 += [
        record(o, Instance(p, 30, s), dvc=True)
        for o in ("Hi", "Hy", "Hy-inv")
        for p in PROMPTS
        for s in (1, 2)
    ]
    later = edit(q2[0], run_id=str(uuid.uuid4()))
    study1 = campaign()
    versions = {str(r.run_id): ("S1", 1) for r in study1} | {str(later.run_id): ("S2", 2)}
    # Study 2 records without a slot record are version 1 of Study 2 (their Q2 cell places them)
    out = analyze_study2(study1 + q2 + [later], manifest(q2), study_versions=versions)
    assert out["records"] == len(q2) == 51
    assert out["later_versions"] == {"S2 v2": 1}
    t2 = out["table2"]
    assert list(t2) == [
        "SC N=5", "SC N=30", "Fn N=5", "Fn N=30", "Hi N=5", "Hi N=30", "Hi-obj N=5",
        "Hy N=5", "Hy N=30", "Hy-inv N=5", "Hy-inv N=30",
    ]  # fmt: skip
    assert t2["Hy N=30"]["runs"] == 9 and t2["Hy N=30"]["dvc"]["k"] == 9
    assert t2["Hi N=30"]["dvc"]["k"] == 6  # the extra seeds pass, seed 0 does not
    assert len(t2["SC N=5"]["instances"]) == 3
    assert t2["SC N=5"]["oc1"] == {"static": OC1_PENDING, "dynamic": OC1_PENDING}
    assert t2["SC N=5"]["oc3"]["per_valid"].startswith("no DVC-valid scene")
    assert out["oc1"] == {"not_run": OC1_PENDING} and "not_run" in out["oc4"]["coded"]
    assert set(out["oc4"]["proxies"]) == set(t2)  # the proxies on every run, per organisation x N
    assert out["q2_h1"]["not_run"] == OC1_PENDING and len(out["q2_h1"]["pairs"]) == 9
    assert out["q2_h5"]["hy_best_on_dvc"] is True
    assert "not_run" in out["wall"]


def test_study_2_refuses_a_task_missing_from_the_manifest_and_a_record_without_dvc() -> None:
    runs = [record("SC", Instance("p1", 5), True), record("Fn", Instance("p2", 5), True)]
    with pytest.raises(ValueError, match="not in the instance manifest"):
        analyze_study2(runs, manifest(runs[:1]))
    no_dvc = edit(runs[0], dvc=None)
    with pytest.raises(ValueError, match="no DVC"):
        analyze_study2([no_dvc], manifest(runs))
    assert analyze_study2(runs, None)["not_run"].startswith("needs the Study 2 instance manifest")


def test_oc3_is_cost_per_dvc_valid_scene_and_undefined_without_one() -> None:
    inst = Instance("p1", 5)
    out = oc3([make_run("SC", inst, 1, 20_000), make_run("SC", inst, 0, 30_000)])
    assert out["tokens_per_valid"] == 50_000 and out["successes_per_1k_tokens"] == 1 / 50
    assert "per_valid" in oc3([make_run("SC", inst, 0)])


def test_oc5_slopes_within_prompts_on_seed_0_and_q2_h3_reads_the_oc3_slopes() -> None:
    runs = []
    growth = {
        "SC": 4,
        "Fn": 5,
        "Hi": 1,
        "Hy": 2,
        "Hy-inv": 3,
    }  # tokens at N = 30 = growth x tokens at N = 5
    for org, g in growth.items():
        for p in PROMPTS:
            runs.append(make_run(org, Instance(p, 5), 1, 10_000))
            runs.append(make_run(org, Instance(p, 30), 1, 10_000 * g))
            if org == "Hi":  # an extra seed at N = 30 never enters the slopes
                runs.append(make_run(org, Instance(p, 30, 1), 0, 1_000_000))
    runs += [make_run("Hi-obj", Instance(p, 5), 1) for p in PROMPTS]
    slopes = oc5(runs)
    assert "not_run" in slopes["Hi-obj"]
    assert slopes["Fn"]["mean"]["tokens"] == pytest.approx((50_000 - 10_000) / 25)
    assert slopes["Hi"]["oc3_tokens_per_valid"] == pytest.approx(0.0)
    h3 = q2_h3(slopes)
    assert h3["steepest_first"][:2] == ["Fn", "SC"] and h3["fn_and_sc_steepest"] is True


def test_q2_h3_is_undefined_when_an_organisation_has_no_valid_scene_at_an_n() -> None:
    runs = [
        make_run(o, Instance("p1", n), 0 if (o == "Hy" and n == 30) else 1)
        for o in ("SC", "Fn", "Hy")
        for n in (5, 30)
    ]
    h3 = q2_h3(oc5(runs))
    assert h3["fn_and_sc_steepest"] is None and "Hy" in h3["undefined"]


def test_q2_h2_pairs_oc2_per_instance_and_counts_signs() -> None:
    runs = []
    for p in PROMPTS:
        inst = Instance(p, 30)
        runs += [
            make_run("Hy", inst, 1, oc2=(0, 4)),
            make_run("Hy-inv", inst, 1, oc2=(2, 4)),
            make_run("Hi", inst, 1, oc2=(2, 4) if p != "p3" else (1, 4)),
        ]
    runs.append(
        make_run("Hy", Instance("p1", 5), 1, oc2=(0, 0))
    )  # Hy alone: not an instance of the trio
    out = q2_h2(runs)
    assert len(out["instances"]) == 3
    assert out["signs"]["Hy - Hy-inv"] == {"negative": 3, "zero": 0, "positive": 0}
    assert out["signs"]["Hy-inv - Hi"] == {"negative": 0, "zero": 2, "positive": 1}


def test_q2_h4_compares_sc_with_every_decomposition_at_n_5() -> None:
    runs = [make_run("SC", Instance(p, 5), 1) for p in PROMPTS]
    for org in ("Fn", "Hi", "Hi-obj", "Hy", "Hy-inv"):
        runs += [
            make_run(org, Instance(p, 5), int(org == "Hy" and p == "p1"), 10_000) for p in PROMPTS
        ]
    out = q2_h4(runs)
    assert out["sc_at_least_as_good_as_every_decomposition"] is True
    assert out["decompositions"]["Hy"]["per_prompt"] == {"sc_better": 2, "tie": 1, "sc_worse": 0}
    runs.append(make_run("Hy", Instance("p1", 30), 1))  # N = 30 never enters Q2-H4
    assert q2_h4(runs)["decompositions"]["Hy"]["prompts"] == list(PROMPTS)
    beaten = [r for r in runs if r.org != "Fn"] + [
        make_run("Fn", Instance(p, 5), 1, 5_000) for p in PROMPTS
    ]
    assert q2_h4(beaten)["decompositions"]["Fn"]["sc_at_least_as_good"] is False


def test_q2_h5_needs_hy_strictly_best_at_n_30() -> None:
    runs = [
        make_run(o, Instance(p, 30), int(o in ("Hy", "Hi")))
        for o in ("SC", "Fn", "Hi", "Hy", "Hy-inv")
        for p in PROMPTS
    ]
    assert q2_h5(runs)["hy_best_on_dvc"] is False  # tied with Hi
    runs = [r for r in runs if not (r.org == "Hi" and r.instance.prompt == "p1")] + [
        make_run("Hi", Instance("p1", 30), 0)
    ]
    assert q2_h5(runs)["hy_best_on_dvc"] is True


def test_q2_h1_reading_needs_every_instance_to_agree_and_a_zero_blocks_it() -> None:
    assert q2_h1_reading({"a": 0.2, "b": 0.1})["directional"] == "Hi > Hy in every instance"
    assert q2_h1_reading({"a": -0.2, "b": -0.1})["directional"] == "Hi < Hy in every instance"
    blocked = q2_h1_reading({"a": 0.2, "b": 0.0})
    assert blocked["directional"] is None and blocked["signs"]["zero"] == 1


def test_the_study_2_wall_is_the_slowest_organisations_p90_times_1_15_with_a_100_minute_floor() -> (
    None
):
    def row(cell: str, wall: float, **kw: Any) -> dict[str, Any]:
        return {
            "type": "attempt",
            "status": "completed",
            "kind": "run",
            "cell": cell,
            "in_loop_wall_s": wall,
        } | kw

    rows = [row("Q2-Hi", 5000.0), row("Q2-Hy", 6000.0), row("Q2-Fn", 4000.0), row("MA", 9000.0)]
    rows.append(row("Q2-Hy", 9999.0, status="failed"))
    out = study2_wall(rows)
    assert out["slowest"] == "Hy" and out["in_loop_wall_s"] == 6900.0
    assert study2_wall([row("Q2-SC", 1000.0)])["in_loop_wall_s"] == 6000.0
    assert "not_run" in study2_wall([row("MA", 1000.0)])


def test_the_wall_is_campaign_study2_walls_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """D9: one wall.  The analysis hands the burn-in's Study 2 walls, per cell, to ``campaign.study2_wall`` (the rule the
    harness sets ``caps.study2_wall_s`` from) and only renames its cells to organisations: the same ledger gives the
    same wall through ``campaign.timing_report``, and a changed ``campaign.study2_wall`` changes this one."""

    def row(cell: str, wall: float) -> dict[str, Any]:
        return {"type": "attempt", "status": "completed", "kind": "run", "cell": cell, "study": "S2",
                "slot": f"S2/x/{cell}", "in_loop_wall_s": wall, "job_seconds": [150.0]}  # fmt: skip

    walls = {"Q2-Hi": [5210.37, 6118.91, 5987.04], "Q2-Hy": [6400.06, 5000.0], "Q2-Fn": [7001.13]}
    rows = [row(c, w) for c, ws in walls.items() for w in ws]
    out = study2_wall(rows)
    timing = harness.timing_report(
        harness.CampaignLedger(Path("unused"), {}, rows), [], free_bytes=10**12
    )
    assert out["in_loop_wall_s"] == timing["study2"]["study2_wall_s"] == round(7001.1 * 1.15, 1)
    assert out["p90_wall_s"] == {
        c.removeprefix("Q2-"): v for c, v in timing["study2"]["run_wall_s_p90_by_org"].items()
    }
    assert out["p90_wall_s"]["Hy"] == 6260.1 and out["slowest"] == "Fn"

    seen: list[dict[str, list[float]]] = []

    def stand_in(walls_by_cell: dict[str, list[float]]) -> dict[str, Any]:
        seen.append(walls_by_cell)
        return {
            "run_wall_s_p90_by_org": {"Q2-Hi": 1.0},
            "runs_by_org": {"Q2-Hi": 3},
            "rule": "r",
            "study2_wall_s": 42.0,
        }

    monkeypatch.setattr(harness, "study2_wall", stand_in)
    assert study2_wall(rows) == {"runs": {"Hi": 3}, "p90_wall_s": {"Hi": 1.0}, "slowest": "Hi", "in_loop_wall_s": 42.0,
                                 "rule": "r"}  # fmt: skip
    assert seen == [{c: ws for c, ws in walls.items()}]
