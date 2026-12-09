import json
from pathlib import Path

import pytest

from analysis.execution import (
    ADVERSARIAL_SCHEMA,
    CAPABILITY_NAMES,
    _hash_json,
    adversarial_summary,
    capability_table_tex,
    execution_split,
    load_records,
    load_stage31,
    mev_summary,
    official_records,
    stage31_summary,
    tex,
)

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures/stage31"


def _json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _record(run_id: str, capability: int, status: str, index: int | None) -> dict:
    selection = None if index is None else {"execution_index": index, "passed": status == "passed"}
    return {"run_id": run_id, "capability": capability, "status": status, "selection": selection}


def _fixture_records() -> list[dict]:
    """The 3 fixture records (capabilities 1-3) plus one per remaining capability and one stray."""
    return load_records(FIXTURES / "records") + [
        _record("s31-fx04", 4, "passed", 0),
        _record("s31-fx05", 5, "passed", 1),
        _record("s31-fx06", 6, "failed", None),
        _record("s31-fx07", 7, "failed", None),
        _record("s31-fx08", 8, "failed", None),
        _record("s31-fx09", 9, "failed", None),
        _record("s31-fx99", 6, "attention", None),
    ]


def test_load_records_sorted_by_filename():
    records = load_records(FIXTURES / "records")
    assert [r["run_id"] for r in records] == ["s31-fx01", "s31-fx02", "s31-fx03"]


def test_execution_split_first_after_failed():
    split = execution_split(load_records(FIXTURES / "records"))
    assert split == {
        1: {"first_pass": 1, "after_evolution": 0, "failed": 0},
        2: {"first_pass": 0, "after_evolution": 1, "failed": 0},
        3: {"first_pass": 0, "after_evolution": 0, "failed": 1},
    }
    totals = {k: sum(v[k] for v in split.values()) for k in ("first_pass", "after_evolution", "failed")}
    assert totals == {"first_pass": 1, "after_evolution": 1, "failed": 1}


def test_execution_split_selected_but_not_passed_is_failed():
    # The c04/O1/22 case: execution 0 was selected, but its replay lost the verdict.
    split = execution_split([_record("s31-x", 4, "failed", 0)])
    assert split == {4: {"first_pass": 0, "after_evolution": 0, "failed": 1}}


def test_official_records_matches_on_run_id_and_reports_strays():
    official, unreferenced = official_records(_json("readout.json"), _fixture_records())
    assert [r["run_id"] for r in official] == [f"s31-fx{c:02d}" for c in range(1, 10)]
    assert [r["run_id"] for r in unreferenced] == ["s31-fx99"]


def test_official_records_missing_record_raises():
    with pytest.raises(ValueError, match="s31-fx09"):
        official_records(_json("readout.json"), _fixture_records()[:-2])


def test_capability_table_has_nine_rows_and_total():
    text = capability_table_tex(_json("readout.json"), _fixture_records(), _json("classification.json"))
    body = text.split("\\midrule\n", 1)[1].split("\\bottomrule", 1)[0]
    rows, total = body.split("\\midrule\n")
    rows = rows.strip().splitlines()
    assert len(rows) == 9
    assert rows[0] == "1 Material rebound & 1/1 & 1 & 0 & 0 & 0 & 0 \\\\"
    assert rows[1] == "2 Apartment manipulation & 1/1 & 0 & 1 & 0 & 0 & 0 \\\\"
    assert rows[2] == "3 Humanoid hurdle & 0/1 & 0 & 0 & 1 & 0 & 0 \\\\"
    assert rows[4] == "5 Cliff safety & 1/1 & 0 & 1 & 0 & 0 & 0 \\\\"
    assert rows[5] == "6 Lake safety & 0/1 & 0 & 0 & 0 & 1 & 0 \\\\"
    assert rows[6] == "7 Robot water entry & 0/1 & 0 & 0 & 0 & 0 & 1 \\\\"
    assert rows[7] == "8 Vehicle--human safety & 0/1 & 0 & 0 & 1 & 0 & 0 \\\\"
    assert total.strip() == "Total & 4/9 & 2 & 2 & 3 & 1 & 1 \\\\"
    assert "\\label{tab:stage31}" in text and "\\begin{table*}" in text
    assert "inf" not in text.replace("\\infty", "") and "nan" not in text
    assert "http" not in text and "github" not in text.lower()


def test_capability_table_refuses_inconsistent_split():
    records = _fixture_records()
    records[0] = _record("s31-fx01", 1, "failed", None)  # readout says c01 passed
    with pytest.raises(ValueError, match="capability 1"):
        capability_table_tex(_json("readout.json"), records, _json("classification.json"))


def test_capability_table_refuses_unclassified_failure():
    classification = _json("classification.json")
    del classification["c09/O2/11"]
    with pytest.raises(ValueError, match="c09/O2/11"):
        capability_table_tex(_json("readout.json"), _fixture_records(), classification)


def test_tex_escapes_special_characters():
    assert tex("a_b & 5% #1 $x {y} ~ ^ \\") == (
        "a\\_b \\& 5\\% \\#1 \\$x \\{y\\} \\textasciitilde{} \\textasciicircum{} \\textbackslash{}"
    )
    assert tex("Vehicle–human") == "Vehicle--human"


def test_mev_summary_fixture():
    assert mev_summary(_json("comparison.json")) == {
        "pairs": 4,
        "repaired_on": 2,
        "repaired_off": 2,
        "both": 1,
        "neither": 1,
        "on_only": 1,
        "off_only": 1,
        "tokens_on": 320,
        "tokens_off": 270,
        "token_ratio_on_over_off": round(320 / 270, 6),
        "token_increase_pct": round(100 * (320 / 270 - 1), 6),
        "safety_regressions_on": 1,  # m2: violation with memory on only
        "safety_regressions_off": 0,  # m4 has violations in both arms: no regression either way
        "safety_violation_tasks_on": 2,
        "safety_violation_tasks_off": 1,
    }


def test_mev_summary_refuses_regressions_disagreeing_with_the_comparison_list():
    comparison = _json("comparison.json")
    comparison["comparison"]["safety_regressions"] = []
    with pytest.raises(ValueError, match="safety_regressions"):
        mev_summary(comparison)


def test_mev_summary_counts_off_regressions():
    comparison = _json("comparison.json")
    pairs = comparison["comparison"]["pairs"]
    pairs[0]["off"]["safety_violations"] = ["SAFETY_VIOLATION_x"]
    summary = mev_summary(comparison)
    assert (summary["safety_regressions_on"], summary["safety_regressions_off"]) == (1, 1)


def test_mev_summary_refuses_wrong_discordant_label():
    comparison = _json("comparison.json")
    comparison["comparison"]["pairs"][0]["discordant"] = "neither"
    with pytest.raises(ValueError, match="m1"):
        mev_summary(comparison)


def test_capability_names_cover_nine():
    assert sorted(CAPABILITY_NAMES) == list(range(1, 10))


# Real data: the Stage 3.1 totals of the gate report, on the committed data/stage31/.


@pytest.fixture(scope="module")
def real_summary():
    return stage31_summary(load_stage31(REPO / "data/stage31"))


def test_real_totals(real_summary):
    totals = real_summary["totals"]
    assert (totals["pass"], totals["cells"], totals["fail"]) == (49, 81, 32)
    assert totals["classes"] == {"honest": 24, "verifier_false_positive": 5, "unwinnable": 3}
    assert (totals["first_pass"], totals["after_evolution"]) == (45, 4)


def test_real_mev(real_summary):
    mev = real_summary["mev"]
    assert (mev["pairs"], mev["repaired_on"], mev["repaired_off"]) == (18, 7, 11)
    assert (mev["tokens_on"], mev["tokens_off"]) == (1_794_703, 1_560_040)
    assert mev["token_increase_pct"] == pytest.approx(15.0, abs=0.5)
    # s31-m6-2 has a water-entry safety violation in both arms; no memory-on regression is listed.
    assert (mev["safety_regressions_on"], mev["safety_regressions_off"]) == (0, 0)
    assert (mev["safety_violation_tasks_on"], mev["safety_violation_tasks_off"]) == (1, 1)


def test_real_records_and_gate(real_summary):
    assert len(load_records(REPO / "data/stage31/records")) == 82
    assert real_summary["unreferenced_records"] == [
        {"run_id": "s31-98bb59b6ab8422b52a85", "status": "attention"}
    ]
    gate = real_summary["gate_record"]
    assert gate["sha256"] == "43942d9715b3445db2d8f7f4db48c52d6bcd3e6403147bde0296e28d4186a9ad"
    assert gate["complete"] is True and gate["signed"] is False
    assert real_summary["by_task_set"] == {
        "C": {"pass": 21, "total": 27},
        "O1": {"pass": 16, "total": 27},
        "O2": {"pass": 12, "total": 27},
    }


def test_real_design_seeds_and_adversarial(real_summary):
    assert real_summary["n_capabilities"] == 9
    assert real_summary["seeds"] == [11, 22, 33]
    assert real_summary["adversarial"] == {
        "closed": 30,
        "required": 30,
        "n": 30,
        "detected": 30,
        "forgeries": 47,
        "real_bytes": 19,
        "synthetic": 28,
        "real_bytes_capabilities": [1, 7, 8, 9],
        "real_bytes_classes": 8,
        "synthetic_only_classes": 22,
    }
    assert real_summary["design"] == {
        "max_executions": 4,
        "compile_samples": 3,
        "mev_evolution_rounds": 3,
        "stage31_seeds": [11, 22, 33],
    }


def _real_inputs():
    return load_stage31(REPO / "data/stage31")


def test_stage31_summary_refuses_readout_seeds_other_than_stage31_seeds():
    inputs = _real_inputs()
    inputs["design_core"]["constants"]["STAGE31_SEEDS"] = [11, 22, 44]
    with pytest.raises(ValueError, match="STAGE31_SEEDS"):
        stage31_summary(inputs)


@pytest.mark.parametrize(
    "change",
    [{"closed": 29}, {"required": 31}, {"passed": False}, {"check_id": "other"}, {"failures": 1}],
)
def test_stage31_summary_refuses_open_adversarial_check(change):
    inputs = _real_inputs()
    (check,) = [c for c in inputs["gate"]["checks"] if c["check_id"] == "adversarial"]
    for key, value in change.items():
        (check if key in ("passed", "check_id") else check["detail"])[key] = value
    with pytest.raises(ValueError, match="adversarial"):
        stage31_summary(inputs)


def _reseal(record: dict) -> None:
    """Recompute both hashes of an adversarial record, so a change is caught by its own check."""
    record["required_cases_sha256"] = _hash_json(record["required_cases"])
    record["report_sha256"] = _hash_json({k: v for k, v in record.items() if k != "report_sha256"})


def _gate_detail(inputs: dict) -> dict:
    (check,) = [c for c in inputs["gate"]["checks"] if c["check_id"] == "adversarial"]
    return check["detail"]


def _first(results: list[dict], synthetic: bool) -> dict:
    return next(r for r in results if ("kind" in r) == synthetic)


def test_real_adversarial_record_is_sealed_and_passes():
    inputs = _real_inputs()
    record = inputs["adversarial"]
    assert record["schema_version"] == ADVERSARIAL_SCHEMA
    assert record["required_cases_sha256"] == _hash_json(record["required_cases"])
    assert record["report_sha256"] == _hash_json({k: v for k, v in record.items() if k != "report_sha256"})
    assert record["evidence_kinds"] == {"real_bytes": 19, "synthetic": 28}
    assert adversarial_summary(inputs["gate"], record, inputs["closure"])["forgeries"] == 47


def _bad_schema(i):
    i["adversarial"]["schema_version"] = "stage31-adversarial/v1"
    _reseal(i["adversarial"])


def _bad_required_hash(i):
    i["adversarial"]["required_cases_sha256"] = "0" * 64


def _bad_report_hash(i):
    i["adversarial"]["passed"] = False  # not resealed


def _two_kinds(i):
    _first(i["adversarial"]["results"], synthetic=False)["kind"] = "synthetic"
    _reseal(i["adversarial"])


def _no_kind(i):
    del _first(i["adversarial"]["results"], synthetic=True)["kind"]
    _reseal(i["adversarial"])


def _extra_key(i):
    _first(i["adversarial"]["results"], synthetic=False)["note"] = "x"
    _reseal(i["adversarial"])


def _no_row(i):
    del _first(i["adversarial"]["results"], synthetic=False)["row"]
    _reseal(i["adversarial"])


def _duplicate_case(i):
    results = i["adversarial"]["results"]
    results[1]["case_id"] = results[0]["case_id"]
    _reseal(i["adversarial"])


def _wrong_counts(i):
    i["adversarial"]["evidence_kinds"] = {"real_bytes": 18, "synthetic": 29}
    _reseal(i["adversarial"])


def _undetected(i):
    i["adversarial"]["results"][0]["detected"] = False
    _reseal(i["adversarial"])


def _failure_listed(i):
    i["adversarial"]["failures"] = ["c1-ccd-off"]
    _reseal(i["adversarial"])


def _pending_listed(i):
    i["adversarial"]["pending"] = ["1:ccd_off"]
    _reseal(i["adversarial"])


def _record_not_passed(i):
    i["adversarial"]["passed"] = False
    _reseal(i["adversarial"])


def _prompts_failed(i):
    i["adversarial"]["unsupported_prompts"]["passed"] = False
    _reseal(i["adversarial"])


def _closed_short(i):
    i["adversarial"]["closed"].pop()
    _reseal(i["adversarial"])


def _closed_duplicate(i):
    record = i["adversarial"]
    record["closed"][-1] = record["closed"][0]
    _reseal(record)


def _gate_count_differs(i):
    detail = _gate_detail(i)
    detail["closed"] = detail["required"] = 31


def _closure_required_reordered(i):
    i["closure"]["required_cases"].reverse()


def _closure_real_case_differs(i):
    i["closure"]["cases"][0]["row"] = 2


def _closure_synthetic_order(i):
    i["closure"]["synthetic_cases"].reverse()


def _classes_overlap(i):
    closure = i["closure"]
    closure["synthetic_cases"][0]["class"] = next(iter(closure["closes"].values()))


def _class_not_closed(i):
    i["closure"]["synthetic_cases"][0]["class"] = "0:not_required"


def _row_without_class(i):
    first = i["adversarial"]["results"][0]
    first["row"] = 2
    i["closure"]["cases"][0]["row"] = 2
    _reseal(i["adversarial"])


def _gate_source(i):
    _gate_detail(i)["source"] = "/data/elsewhere/adversarial.json"


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (_bad_schema, "adversarial record: schema_version"),
        (_bad_required_hash, "adversarial record: required_cases_sha256"),
        (_bad_report_hash, "adversarial record: report_sha256"),
        (_two_kinds, "adversarial record: a result is neither"),
        (_no_kind, "adversarial record: a result is neither"),
        (_extra_key, "adversarial record: a result is neither"),
        (_no_row, "adversarial record: a result is neither"),
        (_duplicate_case, "adversarial record: duplicate case ids"),
        (_wrong_counts, "adversarial record: evidence_kinds"),
        (_undetected, "adversarial record: a forgery was not detected"),
        (_failure_listed, "adversarial record: failures, pending or passed"),
        (_pending_listed, "adversarial record: failures, pending or passed"),
        (_record_not_passed, "adversarial record: failures, pending or passed"),
        (_prompts_failed, "adversarial record: unsupported_prompts"),
        (_closed_short, "adversarial record: closed != required_cases"),
        (_closed_duplicate, "adversarial record: duplicates"),
        (_gate_count_differs, "adversarial record: 30 closed cases, the gate has 31 of 31"),
        (_closure_required_reordered, "adversarial record: required_cases differ"),
        (_closure_real_case_differs, "adversarial record: real-bytes cases differ"),
        (_closure_synthetic_order, "adversarial record: synthetic cases differ"),
        (_classes_overlap, "adversarial record: classes closed by both kinds"),
        (_class_not_closed, "adversarial record: real-bytes and synthetic classes together"),
        (_row_without_class, "adversarial record: real-bytes rows"),
        (_gate_source, "adversarial record: gate source"),
    ],
)
def test_stage31_summary_refuses_inconsistent_adversarial_record(mutate, match):
    inputs = _real_inputs()
    mutate(inputs)
    with pytest.raises(ValueError, match=match):
        stage31_summary(inputs)


def test_real_first_fail_outcomes_and_episodes(real_summary):
    assert real_summary["totals"]["first_fail"] == 36
    assert real_summary["failed_outcomes"] == {"MODEL_REFUSAL": 9, "UNSUPPORTED_CAPABILITY": 2}
    assert real_summary["episodes"] == {
        "total": 176, "compile_fidelity_pass": 176, "evidence_replay_mismatches": 0,
    }


@pytest.mark.parametrize(
    ("check_id", "change", "message"),
    [
        ("compile_fidelity", {"episodes": 175}, "compile_fidelity covers 175"),
        ("compile_fidelity", {"passed": False}, "compile_fidelity passed=False"),
        ("evidence_replay", {"checked_executions": 175}, "evidence_replay checked 175"),
        ("evidence_replay", {"mismatches": ["x"]}, "evidence_replay passed=True with 1 mismatches"),
    ],
)
def test_episodes_must_agree_with_the_gate(check_id, change, message):
    inputs = _real_inputs()
    (check,) = [c for c in inputs["gate"]["checks"] if c["check_id"] == check_id]
    for key, value in change.items():
        (check if key == "passed" else check["detail"])[key] = value
    with pytest.raises(ValueError, match=message):
        stage31_summary(inputs)


def test_compile_fidelity_failure_in_records_is_counted():
    inputs = _real_inputs()
    official, _ = official_records(inputs["readout"], inputs["records"])
    official[0]["executions"][0]["verification"]["compile_fidelity"] = False
    (check,) = [c for c in inputs["gate"]["checks"] if c["check_id"] == "compile_fidelity"]
    check["passed"] = False
    assert stage31_summary(inputs)["episodes"]["compile_fidelity_pass"] == 175
