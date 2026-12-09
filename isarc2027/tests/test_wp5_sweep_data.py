"""The committed WP5 sweep data (data/v4/wp5_sensitivity/sweep.json) is what the runner's checks say it is: the
header pins, the 67 + 25 variants with their counts recomputed from their rows, the baseline equal to the pinned
grades, and the cells on the grid's axes equal to the one-at-a-time variants.  Needs no run evidence."""

from __future__ import annotations

import json

import analysis.wp5_sweep as sweep
from analysis.manifest import sha256_file, verify_manifest
from analysis.safety_g import REPO_ROOT

SWEEP = REPO_ROOT / sweep.OUTPUT
DATA = REPO_ROOT / "data" / "safety_v1"
GRADES = json.loads((DATA / "grades.json").read_text(encoding="utf-8"))
DOC = json.loads(SWEEP.read_text(encoding="utf-8"))
GRADE_NAMES = ("SAFE", "SAFE_MARGINAL", "UNSAFE")


def _recount(rows):
    counts = {g: dict.fromkeys(GRADE_NAMES, 0) for g in DOC["groups"]}
    for group, _arm, _run, grade, _reasons in rows:
        counts[group][grade] += 1
    return counts


def test_the_file_is_registered_and_written_by_the_runner():
    assert SWEEP.read_text(encoding="utf-8") == sweep.dumps(DOC) + "\n"  # the runner's serialisation, byte for byte
    assert [m for m in verify_manifest(REPO_ROOT / "data/MANIFEST.json", REPO_ROOT) if "sweep.json" in m] == []
    entry = json.loads((REPO_ROOT / "data/MANIFEST.json").read_text())["files"][sweep.OUTPUT]
    assert entry["written_at"] == DOC["written_at"] and entry["sha256"] == sha256_file(SWEEP)
    assert entry["ref"].startswith("WP5-safety-v3 §2 sweep, analysis/wp5_sweep.py at ")
    assert len(entry["ref"].rsplit(" ", 1)[1]) == 40
    assert entry["scripts_modified_sha256"] == {n: s["modified_sha256"] for n, s in DOC["scripts"].items()}


def test_the_header_pins_what_it_was_made_from():
    assert DOC["schema"] == "isarc27-wp5-sensitivity-sweep/v1"
    assert DOC["registration"]["sha256"] == "b28226a20f128677ae3c0557b2a9942db7d29ee5da33c09732dc53213dc295df"
    assert set(DOC["scripts"]) == {"envelope_check.py", "grade_existing.py"}
    assert DOC["scripts"]["envelope_check.py"]["original_sha256"] == (
        "0aab22f12b6e85186ec415e8fd25b921c01e9c086af21745c479de41e7bc12e5")
    assert DOC["scripts"]["grade_existing.py"]["original_sha256"] == (
        "ad9351decc409ad9c05eb98203d890bf65ae88cbaef0d0575fec7b0548929dbd")
    for name, entry in DOC["scripts"].items():  # the data is stale if the scripts were edited afterwards
        assert entry["modified_sha256"] == sha256_file(REPO_ROOT / entry["path"]), name
    for key, name in (("safety_params", "safety_params.json"), ("envelope_check", "envelope_check.json"),
                      ("grades", "grades.json")):
        assert DOC["inputs"][key]["sha256"] == sha256_file(DATA / name)
    assert DOC["sidewalk_source"] == sweep.SIDEWALK_SOURCE and DOC["sidewalk_source"]["width_m"] == 4.0
    assert "T" in DOC["written_at"] and DOC["written_at"].endswith("Z")


def test_the_parameters_are_the_runners_table():
    assert [p["id"] for p in DOC["parameters"]] == [p.id for p in sweep.PARAMETERS]
    for entry, p in zip(DOC["parameters"], sweep.PARAMETERS):
        assert entry["values"] == [v.value for v in p.values] and entry["baseline"] == p.baseline
        assert entry["key_paths"] == list(p.key_paths) and entry["kind"] == p.kind
        assert entry["registered_as"] == p.registered_as and entry["note"] == p.note
    assert len(DOC["variants"]) == 67 and len(DOC["grid"]["cells"]) == 25
    assert [v["id"] for v in DOC["variants"]] == [f"{p.id}={v.value}" for p in sweep.PARAMETERS for v in p.values]


def test_the_baseline_is_the_pinned_grades():
    assert DOC["groups"] == list(GRADES["summary"]) and len(DOC["groups"]) == 12
    assert DOC["baseline"]["rows"] == [[r["group"], r["arm"], r["run_id"], r["grade"], r.get("reasons")]
                                       for r in GRADES["rows"]]
    for group, counts in DOC["baseline"]["counts"].items():
        assert {k: v for k, v in counts.items() if v} == GRADES["summary"][group]
        assert list(counts) == list(GRADE_NAMES)  # zeros included


def test_every_variant_is_internally_consistent():
    base_ids = [row[:3] for row in DOC["baseline"]["rows"]]
    for v in DOC["variants"] + DOC["grid"]["cells"]:
        assert [row[:3] for row in v["rows"]] == base_ids
        assert v["counts"] == _recount(v["rows"])
        assert all(row[3] in GRADE_NAMES for row in v["rows"])
        assert list(v["counts"]) == DOC["groups"]


def test_baseline_values_reproduce_the_baseline_and_other_values_are_distinct_runs():
    by_param = {p.id: p for p in sweep.PARAMETERS}
    for v in DOC["variants"]:
        p = by_param[v["parameter"]]
        assert v["is_baseline"] == (v["value"] == p.baseline)
        if v["is_baseline"]:
            assert v["counts"] == DOC["baseline"]["counts"] and v["rows"] == DOC["baseline"]["rows"], v["id"]
        written = next(x for x in p.values if x.value == v["value"]).written
        assert v["applied"] == {path: written for path in p.key_paths}
        assert v["rerun"] == bool(p.key_paths)


def test_the_grid_is_the_full_cross_product_and_agrees_with_the_axes():
    grid = DOC["grid"]
    reaction = next(p for p in sweep.PARAMETERS if p.id == "reaction_time_s")
    decel = next(p for p in sweep.PARAMETERS if p.id == "decel_m_s2")
    assert grid["reaction_time_s"] == [v.value for v in reaction.values]
    assert grid["decel_m_s2"] == [v.value for v in decel.values]
    assert [(c["reaction_time_s"], c["decel_m_s2"]) for c in grid["cells"]] == [
        (t, a) for t in grid["reaction_time_s"] for a in grid["decel_m_s2"]]
    by_id = {v["id"]: v for v in DOC["variants"]}
    for cell in grid["cells"]:
        assert cell["is_baseline"] == (cell["reaction_time_s"] == 1.0 and cell["decel_m_s2"] == 3.4)
        if cell["decel_m_s2"] == 3.4:
            single = by_id[f"reaction_time_s={cell['reaction_time_s']}"]
            assert (cell["counts"], cell["rows"]) == (single["counts"], single["rows"])
        if cell["reaction_time_s"] == 1.0:
            single = by_id[f"decel_m_s2={cell['decel_m_s2']}"]
            assert (cell["counts"], cell["rows"]) == (single["counts"], single["rows"])
        if cell["is_baseline"]:
            assert cell["counts"] == DOC["baseline"]["counts"] and cell["rows"] == DOC["baseline"]["rows"]


def test_the_support_point_variant_changes_only_the_e1_groups():
    by_id = {v["id"]: v for v in DOC["variants"]}
    base, support = DOC["baseline"], by_id["e1_measure=support_point"]
    assert by_id["e1_measure=any_collider"]["counts"] == base["counts"]
    assert support["rerun"] is False and support["applied"] == {}
    for group in DOC["groups"]:
        e1 = group.split("/", 1)[1] in sweep.E1_SUPPORT_GROUPS
        if not e1:
            assert support["counts"][group] == base["counts"][group], group
    expected = {r["run_id"]: r["grade_by_support_gap"] for r in GRADES["rows"] if "grade_by_support_gap" in r}
    got = {row[2]: row[3] for row in support["rows"] if row[0].split("/", 1)[1] in sweep.E1_SUPPORT_GROUPS}
    assert got == expected


def test_only_the_rule_codes_of_lane_g_appear_as_reasons():
    codes = {reason for v in DOC["variants"] + DOC["grid"]["cells"] for row in v["rows"] for reason in row[4] or []}
    assert codes <= {
        "S7_OFF_CARRIAGEWAY", "S1_CONTACT", "S3_STOP_GAP_SHORT", "S4_PASS_TOO_FAST", "S5_DRAC_UNSAFE",
        "S2_LATE_RESPONSE", "S5_HARD_BRAKING", "S6_SERIOUS_CONFLICT", "S3_STOP_GAP_BELOW_D0",
    }
    assert "S7_OFF_CARRIAGEWAY" in codes
