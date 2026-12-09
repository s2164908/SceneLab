"""OC4, Study 2's MAST codes (06 §12; the codebook): the deterministic proxies per run and per organisation x N, and
the coded codes per source beside them, with their kappa."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.eval_v2.oc4 import coded, proxies, proxies_pooled, read_codes
from scenelab.eval_v2.run_metrics import oc2, patches
from scenelab.eval_v2.study2 import NO_CODES, Instance, analyze_study2
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_study2 import PROMPTS, manifest, record
from tests.runs_v2.test_record import edit, ma_record


def _rejection(code: str) -> dict[str, Any]:
    return {"code": code, "step": "1", "message": "refused", "field_errors": []}


def _step(unit: str, stage: str, outcome: str, **kw: Any) -> dict[str, Any]:
    return {"unit": unit, "stage": stage, "role": "zone_owner_1", "outcome": outcome} | kw


def test_denied_writes_and_repeats_count_from_construction_and_rejections() -> None:
    """MAST-1.2: out-of-prefix writes the write map denied, in construction or at the patch check; MAST-1.3: denied
    repeats.  A construction step refused for another reason counts for neither."""
    rec = edit(
        ma_record(),
        cell="Q2-Fn",
        construction=[
            _step("root-0", "draft", "access_denied", codes=["ACCESS_DENIED"]),
            _step("root-0", "draft", "invalid", codes=["ACCESS_DENIED", "SPEC_INVALID"]),
            _step("root-0", "merge", "conflict", codes=["DANGLING_REFERENCE"]),
            _step("root-0", "draft", "patch"),
        ],
        rejections=[_rejection("ACCESS_DENIED"), _rejection("REPEAT"), _rejection("REPEAT"), _rejection("PRECHECK_FAIL")],
    )  # fmt: skip
    row = proxies(rec)
    assert row["MAST-1.2"] == 3 and row["MAST-1.3"] == 2
    assert row["MAST-2.5"] == {
        "n/a (structural)": "no invalidation events are sent (only Hy notifies; Hy-inv logs them)"
    }


def test_a_child_whose_declared_events_differ_from_the_diffengines_is_a_reasoning_action_mismatch() -> (
    None
):
    rec = ma_record()
    assert proxies(rec)["MAST-2.6"] == 0  # the scripted children declare their true events
    doc = rec.model_dump(mode="json")
    child = next(c for c in doc["candidates"] if c["declared_events"])
    child["declared_events"] = ["LIGHT_CHANGED", "NAV_ROLE_CHANGED"]
    assert proxies(RunRecordV2.model_validate(doc))["MAST-2.6"] == 1
    for c in doc["candidates"]:
        c["declared_events"] = None
    assert proxies(RunRecordV2.model_validate(doc))["MAST-2.6"] == {
        "not_run": "no child declares its events"
    }


def _hy_with_misses() -> tuple[RunRecordV2, str]:
    """An Hy record whose every child fails a hard gate its parent passed (a twin of OB-ROBOT), and one eligible
    child's spec hash."""
    doc = ma_record().model_dump(mode="json")
    for c in doc["candidates"]:
        for g in list((c["report"] or {}).get("results", [])):
            if g["gate"] == "OB-ROBOT":
                c["report"]["results"].append(
                    dict(g, gate="OB-ROBOT_1", passed=c["parent_id"] is None)
                )
    rec = RunRecordV2.model_validate(doc | {"cell": "Q2-Hy"})
    eligible = {
        p.candidate_id for p in patches(rec) if p.events and p.parent_gates and p.child_gates
    }
    child = next(c for c in rec.candidates if c.candidate_id in eligible)
    assert str(child.candidate_id) in {cid for cid, _ in oc2(rec).missed_gates}
    return rec, child.spec_sha256


def test_an_ignored_invalidation_event_followed_by_a_regression_is_mast_2_5() -> None:
    """Hy sent the child's unit an event, the notified role acknowledged it with no change, and the child regressed."""
    rec, spec = _hy_with_misses()
    ignored = [
        _step("child-a-0", "notify", "ack"),
        _step("child-a-0", "result", "proposed", spec_sha256=spec),
    ]
    row = proxies(edit(rec, construction=ignored))
    assert row["MAST-2.5"] == 1 and row["MAST-2.5 ambiguous"] == 0
    acted = [
        _step("child-a-0", "notify", "patch"),
        _step("child-a-0", "result", "proposed", spec_sha256=spec),
    ]
    assert proxies(edit(rec, construction=acted))["MAST-2.5"] == 0
    # a silent unit produced the same spec: which unit made the child is unknown
    shared = [*ignored, _step("child-b-0", "result", "proposed", spec_sha256=spec)]
    row = proxies(edit(rec, construction=shared))
    assert row["MAST-2.5"] == 0 and row["MAST-2.5 ambiguous"] == 1
    assert proxies(rec)["MAST-2.5"] == {"not_run": "the record carries no construction steps"}


def test_the_proxies_pool_per_group_over_the_runs_that_compute_them() -> None:
    rows = [
        {"MAST-1.2": 2, "MAST-1.3": 0, "MAST-2.6": {"not_run": "x"}, "MAST-2.5": 1, "MAST-2.5 ambiguous": 1},
        {"MAST-1.2": 0, "MAST-1.3": 0, "MAST-2.6": 1, "MAST-2.5": 0, "MAST-2.5 ambiguous": 0},
    ]  # fmt: skip
    out = proxies_pooled(rows)
    assert out["MAST-1.2"]["runs_with_one"] | {"wilson95": None} == {
        "k": 1,
        "n": 2,
        "rate": 0.5,
        "wilson95": None,
    }
    assert out["MAST-1.2"]["mean_per_run"] == 1.0 and out["MAST-1.3"]["runs_with_one"]["k"] == 0
    assert out["MAST-2.6"]["runs_with_one"]["n"] == 1
    assert out["MAST-2.5"]["ambiguous"] == 1
    assert proxies_pooled([{"MAST-2.5": {"n/a (structural)": "y"}}])["MAST-2.5"] == {
        "n/a (structural)": "y"
    }
    assert proxies_pooled([{"MAST-2.6": {"not_run": "z"}}])["MAST-2.6"] == {"not_computed": ["z"]}
    # any proxy: run 1 has hits (1.2, 2.5) and run 2 one (2.6); 2.6 is not computed on run 1 and left out there
    assert out["any_proxy"] == {
        "runs_with_one": {"k": 2, "n": 2, "rate": 1.0},
        "left_out": ["MAST-2.6"],
    }
    fn = proxies_pooled(
        [{"MAST-1.2": 0, "MAST-1.3": 0, "MAST-2.6": 0, "MAST-2.5": {"n/a (structural)": "y"}}]
    )
    assert fn["MAST-2.5"] == {"n/a (structural)": "y"}  # never 0
    assert fn["any_proxy"]["runs_with_one"]["k"] == 0 and fn["any_proxy"]["left_out"] == [
        "MAST-2.5"
    ]


def _form(*rows: tuple[str, str, str]) -> list[dict[str, str]]:
    return [
        {"key": k, "primary_mast": p, "secondary_mast": s, "item_id": f"i{n}"}
        for n, (k, p, s) in enumerate(rows)
    ]


def test_coded_codes_are_rates_over_all_started_runs_with_the_non_dvc_rate_and_kappa_beside_them() -> (
    None
):
    runs = [
        ("r1", "Hy N=5", False),
        ("r2", "Hy N=5", False),
        ("r3", "Hy N=5", True),
        ("r4", "Hi N=5", False),
    ]
    ids = {r for r, _, _ in runs}
    rb = read_codes(_form(("r1", "MAST-3.3", "MAST-1.3; MAST-2.6"), ("r2", "MAST-3.3", ""), ("r4", "MAST-2.5", "")), "RB", ids)  # fmt: skip
    rc = read_codes(
        _form(("r1", "MAST-3.3", ""), ("r2", "MAST-3.2", ""), ("r3", "none", "")), "RC", ids
    )
    out = coded(runs, {"RB": rb, "RC": rc})
    hy = out["by_source"]["RB"]["Hy N=5"]
    assert hy["started"] == 3 and hy["non_dvc"] == 2 and hy["coded"] == 2
    assert hy["MAST-3.3"]["primary"] == {"k": 2, "n": 3, "rate": 2 / 3}
    assert hy["MAST-3.3"]["primary_among_non_dvc"] == {"k": 2, "n": 2, "rate": 1.0}
    assert hy["MAST-1.3"]["primary"]["k"] == 0 and hy["MAST-1.3"]["any"]["k"] == 1
    assert out["by_source"]["RC"]["Hy N=5"]["none"]["primary"]["k"] == 1
    assert out["agreement"]["RB vs RC"]["runs"] == 2  # r1 and r2: both coded
    assert out["agreement"]["RB vs RC"]["kappa_primary_mast"] is not None
    assert out["label"].startswith("agent-rated")


@pytest.mark.parametrize(
    ("row", "match"),
    [
        (("r9", "MAST-1.1", ""), "not a Study 2 run"),
        (("r1", "MAST-4.1", ""), "not a MAST code"),
        (("r1", "MAST-1.1", "FM3"), "not a MAST code"),
        (("r1", "", ""), "not a MAST code"),
    ],
)
def test_a_code_outside_the_codebook_or_a_run_outside_the_records_is_refused(
    row: Any, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        read_codes(_form(row), "RB", {"r1"})
    with pytest.raises(ValueError, match="coded twice"):
        read_codes(_form(("r1", "none", ""), ("r1", "none", "")), "RB", {"r1"})


def test_analyze_study2_reports_oc4s_proxies_per_organisation_and_n_and_its_codes_when_given() -> (
    None
):
    recs = [
        record(org, Instance(p, n), dvc=False)
        for org in ("Hi", "Hy")
        for p in PROMPTS
        for n in (5, 30)
    ]
    out = analyze_study2(recs, manifest(recs))
    assert set(out["oc4"]["proxies"]) == {"Hi N=5", "Hi N=30", "Hy N=5", "Hy N=30"}
    assert out["oc4"]["proxies"]["Hi N=5"]["MAST-1.2"]["runs_with_one"]["n"] == 3
    assert out["oc4"]["coded"] == {"not_run": NO_CODES}
    form = _form(*((str(r.run_id), "MAST-3.1", "") for r in recs))
    coded_out = analyze_study2(recs, manifest(recs), mast_codes={"annotator": form})["oc4"]["coded"]
    assert coded_out["by_source"]["annotator"]["Hy N=30"]["MAST-3.1"]["primary"] == {
        "k": 3,
        "n": 3,
        "rate": 1.0,
    }
