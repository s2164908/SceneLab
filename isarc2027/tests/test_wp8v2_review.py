"""analysis/wp8v2_review.py: section ``wp8v2`` of review_v1.json, table R and the figures, from the committed import
``data/v4/wp8v2/rays_only`` and ``data/v4/wp8v2/declared_path`` (no /mnt/cold)."""

import json
import shutil
from pathlib import Path

import pytest

from analysis import wp8v2 as w
from analysis import wp8v2_review as rv
from analysis.manifest import add_entry
from tests.test_wp8v2 import FORBIDDEN

REPO = Path(__file__).resolve().parent.parent


RESTARTED = sorted(["wp8v2-coarse-dry-v09-t2220-s22-l1", "wp8v2-coarse-dry-v10-t2260-s22-l1",
                    "wp8v2-coarse-wet-v10-t2260-s22-l1", "wp8v2-refine-dry-v03-t2613-s77-s77-l1"])


def _dir_doc(directory):
    return json.loads((REPO / "data" / rv.DATA_DIR / directory / "measured.json").read_text(encoding="utf-8"))


def _measured():
    return rv.merge_measured(_dir_doc("rays_only"), _dir_doc("declared_path"))


@pytest.fixture(scope="module")
def doc():
    return rv.wp8v2_summary(REPO / "data")


def test_the_import_is_analysed_with_its_pins(doc):
    reg = doc["registration"]
    assert reg["registration_sha256"] == w.SPEC_SHA256 and reg["deviations_sha256"] == w.V2_DEVIATIONS_SHA256
    assert reg["deviations_through"] == "D9" and reg["export_sha256"] == rv.EXPORT_SHA256
    assert set(doc["import"]["files"]) == {f"{d}/{n}" for d, names in rv.DIRS.items() for n in names}
    assert doc["import"]["bytes"] < 1_000_000
    assert doc["import"]["dirs"] == {"rays_only": "data/v4/wp8v2/rays_only",
                                     "declared_path": "data/v4/wp8v2/declared_path"}
    a = doc["analysis"]
    assert a["counts"] == {"coarse": 76, "refine": 66, "reference": 24, "brake_cal": 12, "gate": 4}
    assert a["export"]["counts"]["runs"] == 182 and a["harness_failures"] == []
    assert a["controller"] == "rays_only" and a["grades_pending"] is False and doc["pending"] is None


SAFE_OR_MARGINAL = {  # A19: TTC*_safe (SAFE or SAFE_MARGINAL), primary reading, from eval_v4 v1.1's grades
    "dry/3": "(2.437, 2.957]", "dry/4": "(2.586, 3.036]", "dry/5": "(2.289, 2.679]", "dry/6": "(2.746, 3.106]",
    "dry/7": "(3.135, 3.475]", "dry/8": "(3.146, 3.480]", "dry/9": "> 3.630", "dry/10": "> 3.629",
    "wet/5": "(2.679, 3.079]", "wet/10": "> 3.629", "mud/5": "> 3.480", "mud/10": "> 3.629",
}


def test_grade_based_outputs_come_from_eval_v4(doc):
    """A19: every series fully graded; TTC*_safe (SAFE) is one-sided '> highest level' everywhere (no coarse run in a
    window is SAFE), the SAFE-or-MARGINAL version as pinned; contact-based outputs unchanged in kind."""
    a = doc["analysis"]
    assert a["partly_graded_series"] == [] and a["not_graded_series"] == [] and a["no_verdict_grade_runs"] == []
    for key, s in a["series"].items():
        assert s["status"] == "analysed" and not s["partly_graded"] and s["no_verdict"]["grade"] == 0
        b, g = s["boundaries"]["primary"], s["gaps"]["primary"]
        assert "pending" not in b["safe"] and "pending" not in g["safe"] and "pending" not in b["contact"]
        assert b["safe"]["kind"] == "above_highest" and g["safe"]["kind"] == "greater_than"
        assert b["safe_or_marginal"]["text"].startswith(SAFE_OR_MARGINAL[key.split("/", 1)[1]] + " s"), key
    fg = a["failures"]["grid"]
    assert fg["unsafe_part"] == "included" and len(fg["controller_failures"]) == 113
    assert sum(1 for r in fg["controller_failures"] if not r["contact"]) == 43
    assert all(r["grade"] == "UNSAFE" for r in fg["controller_failures"] if not r["contact"])
    assert len(a["failures"]["reference"]["controller_failures"]) == 10
    gi = doc["grades_import"]
    assert gi["counts_by_set"] == {
        "brake_cal": {"SAFE": 6, "SAFE_MARGINAL": 2, "UNSAFE": 4, "not_evaluable": 0},
        "coarse": {"SAFE": 0, "SAFE_MARGINAL": 16, "UNSAFE": 60, "not_evaluable": 0},
        "gate": {"SAFE": 0, "SAFE_MARGINAL": 1, "UNSAFE": 3, "not_evaluable": 0},
        "reference": {"SAFE": 0, "SAFE_MARGINAL": 9, "UNSAFE": 15, "not_evaluable": 0},
        "refine": {"SAFE": 0, "SAFE_MARGINAL": 11, "UNSAFE": 55, "not_evaluable": 0}}
    assert gi["not_evaluable"] == [] and gi["eval_s1_rule_code"] == "S1"


def test_r220_main_reading_and_the_post_hoc_sensitivity_in_r2b(doc):
    """PM R220: D2 item 9 (coarse-only lower end) is the main reading, as at 4f278ea; R217's section 4.3 (c) version
    is a post-hoc sensitivity, differing in dry 3, 4, 5 (SAFE or MARGINAL, both window readings)."""
    a = doc["analysis"]
    assert a["safe_lower_differs_series"] == {k: ["nominal/safe_or_marginal", "primary/safe_or_marginal"]
                                              for k in ("rays_only/dry/3", "rays_only/dry/4", "rays_only/dry/5")}
    sens = {k: a["series"][k]["safe_lower_sensitivity"]["primary"]["safe_or_marginal"]["boundary"]["text"]
            for k in ("rays_only/dry/3", "rays_only/dry/5")}
    assert sens["rays_only/dry/3"].startswith("(2.610, 2.957] s") and sens["rays_only/dry/5"].startswith("(2.546, 2.679] s")
    d4 = a["series"]["rays_only/dry/4"]
    assert d4["boundaries"]["primary"]["safe_or_marginal"]["lower_run"] == "wp8v2-coarse-dry-v04-t2590-s22-l1"
    assert d4["safe_lower_sensitivity"]["primary"]["safe_or_marginal"]["boundary"]["lower_run"] == \
        "wp8v2-refine-dry-v04-t2590-s77-s77-l1"
    assert "lower_pool" not in d4["boundaries"]["primary"]["safe_or_marginal"]
    text = "\n".join(rv.wp8v2_tables_md(doc))
    assert ("### R2b. TTC*_safe lower end: post-hoc sensitivity (PM R217, withdrawn by R220; DEVIATIONS D2 item 9 is "
            "the main reading) (supplementary)") in text
    assert "This sensitivity, R217's reading, was added after the results were seen" in text
    assert "Not a test; it changes no conclusion of the main text." in text
    assert "Series where the two readings differ (3 of 12: dry 3 m/s, dry 4 m/s, dry 5 m/s)" in text
    assert ("- dry 3 m/s: primary SAFE or MARGINAL: interval and gap; nominal SAFE or MARGINAL: interval and gap"
            in text) and "- dry 6 m/s: same" in text
    assert "| dry 5 | primary | SAFE or MARGINAL | (2.289, 2.679] s (boundary level set 2.68 s) |" in text
    # every series x window reading x version is a row (48), the R217 lower-end run named
    rows = [line for line in text.split("### R2b.")[1].split("### R3.")[0].splitlines() if line.startswith("| ")]
    assert len(rows) == 1 + 48 and "`wp8v2-refine-dry-v05-t2550-s66-s66-l1`" in text
    e = a["series"]["rays_only/dry/5"]["safe_lower_sensitivity"]["nominal"]["safe_or_marginal"]
    assert (e["interval_differs"], e["gap_differs"], e["lower_run"]) == (True, True, "wp8v2-refine-dry-v05-t2550-s66-s66-l1")
    same = a["series"]["rays_only/dry/6"]["safe_lower_sensitivity"]["primary"]["safe"]
    assert (same["interval_differs"], same["gap_differs"], same["differs"]) == (False, False, False)


def test_lists_for_pm_s1_and_grade_existing(doc):
    a = doc["analysis"]
    s1 = a["s1_crosscheck"]
    assert s1["rule_code"] == "S1" and s1["n_compared"] == 166 and s1["eval_v4_no_verdict"] == []
    assert [r["run_id"] for r in s1["driver_contact_eval_s1_pass"]] == ["wp8v2-coarse-dry-v09-t2530-s22-l1"]
    assert s1["driver_no_contact_eval_s1_fail"] == []
    # A19 round 3: Lane G's grade_existing.py now feeds the cross-check (hazard rows; the sweep runs, 166)
    assert a["grade_existing_crosscheck"] == {**a["grade_existing_crosscheck"], "available": True, "n_compared": 166,
                                              "differ": []}
    text = "\n".join(rv.wp8v2_tables_md(doc))
    assert "| Driver contact, eval_v4 S1 passes (D2 item 12; 166 sweep runs compared) | " \
           "`wp8v2-coarse-dry-v09-t2530-s22-l1` (UNSAFE; S2, S3, S5, S6, T1): contacts.jsonl car-pedestrian begin row " \
           "at t = 7.7 s with impulse 0 and separation 0.019 m; end at t = 7.96 s, impulse_total_ns 0, life 0.26 s; " \
           "eval_v4 S1: 0 contacts with impulse > 0, 0 telemetry overlap frames." in text
    assert list(doc["grades_import"]["s1_differences"]) == ["wp8v2-coarse-dry-v09-t2530-s22-l1"]
    assert ("| grade_existing.py vs eval_v4 (section 4.1) | 166 compared, the grade differs in 0; rule by rule, by "
            "source, in R″2 |") in text
    assert "| UNSAFE without contact (included in the first row) | 43 | 0 / 43 / 0 | 0 / 43 / 0 |" in text


def test_s1_reason_is_built_from_the_rows():
    d = {"begin": {"t": 1.5, "impulse": 0, "separation_m": 0.0306}, "end": None,
         "eval_v4_s1": {"impulse_contacts": 0, "overlap_frames": 2}}
    assert rv.s1_reason(d).startswith("contacts.jsonl car-pedestrian begin row at t = 1.5 s with impulse 0 and "
                                      "separation 0.031 m; eval_v4 S1: 0 contacts with impulse > 0, 2 telemetry")
    assert rv.s1_reason({**d, "begin": None}).startswith("contacts.jsonl has no car-pedestrian begin row")


def _graded_measured():
    docs = {c: json.loads((REPO / "data" / rel).read_text(encoding="utf-8")) for c, rel in rv.GRADES_FILES.items()}
    return _measured(), docs


def test_apply_grades_puts_eval_v4_into_the_rows_one_to_one():
    measured, docs = _graded_measured()
    out, info = rv.apply_grades(measured, docs)
    assert len(out["rows"]) == 182 and all(r["grade"] in w.GRADES for r in out["rows"])
    assert all(r["grade"] is None for r in measured["rows"])  # the argument is not changed
    row = next(r for r in out["rows"] if r["run_id"] == "wp8v2-coarse-dry-v09-t2530-s22-l1")
    assert row["grade_state"] == "graded" and "S1" not in row["failed_rules"] and set(row["t_rules"]) == {"T1", "T2", "T3"}
    assert sum(info["counts_by_set"][k]["UNSAFE"] for k in info["counts_by_set"]) == 137


def test_apply_grades_maps_a_grade_outside_the_three_to_not_evaluable():
    measured, docs = _graded_measured()
    run = docs["rays_only"]["runs"][5]
    run.update(grade="n/a", status="not_evaluable", reason="control episode not readable")
    out, info = rv.apply_grades(measured, docs)
    row = next(r for r in out["rows"] if r["run_id"] == run["run_id"])
    assert (row["grade"], row["grade_state"]) == ("not_evaluable", "not_evaluable")
    assert info["not_evaluable"] == [{"run_id": run["run_id"], "set": run["set"], "grade_eval_v4": "n/a",
                                      "status": "not_evaluable", "reason": "control episode not readable"}]


@pytest.mark.parametrize(("edit", "message"), [
    (lambda d: d["rays_only"]["runs"].pop(3), "no eval_v4 grade in the import"),
    (lambda d: d["declared_path"]["runs"].append({**d["declared_path"]["runs"][0], "run_id": "x-s11-l1"}),
     "graded runs that are not exported runs: \\['x-s11-l1'\\]"),
    (lambda d: d["rays_only"]["runs"][0].update(evidence="/elsewhere"), "the graded run is"),
    (lambda d: d["rays_only"]["runs"][0].update(set="refine"), "the graded run is"),
    (lambda d: d["declared_path"]["runs"].append(d["rays_only"]["runs"][0]), "twice"),
    (lambda d: d["rays_only"].update(arm="control"), "not rays_only / v2 / hazard"),
])
def test_apply_grades_refuses(edit, message):
    measured, docs = _graded_measured()
    edit(docs)
    with pytest.raises(rv.Wp8v2ReviewError, match=message):
        rv.apply_grades(measured, docs)


def test_a_partly_graded_series_stays_pending_through_the_reader(monkeypatch):
    real = rv.apply_grades

    def partly(measured, docs, grade_existing=None):
        out, info = real(measured, docs, grade_existing)
        for r in out["rows"]:
            if r["run_id"].startswith("wp8v2-coarse-dry-v05-t2290"):  # one coarse run of dry 5 m/s without a grade
                r.update(grade=None, grade_state="absent", failed_rules=[], t_rules=None)
        return out, info

    monkeypatch.setattr(rv, "apply_grades", partly)
    a = rv.wp8v2_summary(REPO / "data")["analysis"]
    assert a["partly_graded_series"] == ["rays_only/dry/5"] and not a["grades_pending"]
    s = a["series"]["rays_only/dry/5"]
    assert s["boundaries"]["primary"]["safe"]["pending"].startswith("partly graded")
    assert "pending" not in a["series"]["rays_only/dry/6"]["boundaries"]["primary"]["safe"]
    assert "pending" not in s["boundaries"]["primary"]["contact"]


def test_without_the_grade_files_everything_graded_stays_pending(tmp_path):
    data = _tmp_data(tmp_path)
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    for rel in rv.GRADES_FILES.values():
        del manifest["files"][f"data/{rel}"]
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    doc = rv.wp8v2_summary(data)
    a = doc["analysis"]
    assert doc["pending"] == w.PENDING_TEXT and a["grades_pending"] and doc["grades_import"] is None
    assert a["failures"]["grid"]["unsafe_part"]["pending"] == w.PENDING_TEXT
    assert all("pending" in s["boundaries"]["primary"]["safe"] for s in a["series"].values())
    assert "pending" in "\n".join(rv.wp8v2_tables_md(doc))


def test_d6_replication_is_clean_and_the_lists_are_reported(doc):
    d6 = doc["analysis"]["stop_gap_d6"]
    rep = d6["replication"]
    assert rep["clean"] and rep["over_tolerance"] == [] and rep["null_mismatch"] == []
    assert rep["n_compared"] == 125 and rep["max_abs_diff_m"] == 0.0
    assert d6["n_runs"] == 170 and d6["over_0_01_m"] == [] and d6["one_null"] == []
    assert sum(1 for r in d6["per_run"] if r["set"] == "gate") == 4  # 166 sweep + 4 gate
    assert d6["max_abs_diff_0_1_minus_0_05_m"] == 0.002201  # rounded to 6 places in the result
    assert sorted(r["run_id"] for r in d6["restarted"]) == RESTARTED
    assert {r["run_id"]: r["max_speed_after_m_s"] for r in d6["restarted"]} == {
        "wp8v2-coarse-dry-v09-t2220-s22-l1": 0.127463, "wp8v2-coarse-dry-v10-t2260-s22-l1": 0.102462,
        "wp8v2-coarse-wet-v10-t2260-s22-l1": 0.165816, "wp8v2-refine-dry-v03-t2613-s77-s77-l1": 0.130982}
    # the references show A's 0.1 m/s value with C's 0.05 m/s value alongside
    for r in doc["analysis"]["references"]:
        assert r["stop_front_gap_held"] is None
        assert (r["stop_front_gap_m"] is None) == (r["stop_front_gap_0_05_c_m"] is None)


def test_d6_max_difference_unrounded_from_the_import():
    measured = _measured()
    d6 = w.stop_gap_checks(measured["rows"])  # unrounded, on the import's rows
    assert d6["max_abs_diff_0_1_minus_0_05_m"] == pytest.approx(0.0022009696171991777, abs=1e-15)
    assert d6["replication"]["max_abs_diff_m"] == 0.0 and d6["replication"]["n_both_null"] == 57
    assert sorted(r["run_id"] for r in d6["restarted"]) == RESTARTED
    # the 45 sweep / gate runs without a value have no stop_latched at all (the other 12 are brake calibration)
    no_value = [r for r in measured["rows"] if r.get("m") is not None and r["m"]["stop_gap"]["main"]["gap_m"] is None]
    assert len(no_value) == 45 and all(r["m"]["latch_t_s"] is None for r in no_value)


def test_merge_puts_the_two_directories_back_in_export_order():
    measured = _measured()
    sets = [r["set"] for r in measured["rows"]]
    assert sets[:5] == ["gate"] * 4 + ["brake_cal"] and sets.count("brake_cal") == 12 and len(sets) == 182
    assert [c["run_id"] for c in measured["calibration_runs"]] == [r["run_id"] for r in measured["rows"]
                                                                   if r["set"] == "brake_cal"]
    rays, declared = (_dir_doc(d) for d in ("rays_only", "declared_path"))
    with pytest.raises(rv.Wp8v2ReviewError, match="another controller"):
        rv.merge_measured(declared, rays)
    with pytest.raises(rv.Wp8v2ReviewError, match="exactly once"):
        rv.merge_measured(rays, {**declared, "rows": declared["rows"][1:], "export_index": declared["export_index"][1:]})
    with pytest.raises(rv.Wp8v2ReviewError, match="same export"):
        rv.merge_measured(rays, {**declared, "pins": {**declared["pins"], "tool_head": "x"}})


def test_lane_c_summary_items_all_agree(doc):
    cc = doc["c_crosscheck"]
    assert len(cc["items"]) == 10 and cc["disagreements"] == []
    assert [r["run_id"] for r in cc["infra_retries"]] == ["wp8v2-coarse-dry-v04-t2150-s22-l1"]


def test_table_r_has_the_sections_and_notes(doc):
    text = "\n".join(rv.wp8v2_tables_md(doc))
    assert text.lstrip().startswith("## R. WP8-sweep-v2")
    for head in ("### R1.", "### R2.", "### R3.", "### R4.", "### R5.", "### R6.", "### R7."):
        assert head in text
    assert "about 0.016 s late (DEVIATIONS D6)" in text and "0.1 m/s (A, DEVIATIONS D6)" in text
    assert "alongside (R4; the D6 checks in R6)" in text and "of 170 (166 sweep + 4 gate;" in text
    assert "`data/v4/wp8v2/declared_path` (brake calibration" in text
    assert "D1-D9 (prefix sha256 ed8fa8a4" in text and "### R8." in text and "eval_v4 v1.1 + converter d8e0234" in text
    assert "安全" not in text
    lowered = text.lower()
    for word in FORBIDDEN:
        assert word not in lowered, word
    assert "起步之前没有对行人作出反应" in text


def test_table_rows_have_as_many_cells_as_their_header(doc):
    lines = rv.wp8v2_tables_md(doc)
    width = None
    for line in lines:
        if not line.startswith("|"):
            width = None
            continue
        cells = line.count("|") - 1
        if width is None:
            width = cells
        assert cells == width, line[:120]


def test_figures_are_the_section_4_6_set_and_deterministic(doc):
    figs = rv.wp8v2_figures(doc)
    assert len(figs) == 27 and all(k.startswith(rv.FIGURE_DIR + "/") for k in figs)
    assert figs == rv.wp8v2_figures(rv.wp8v2_summary(REPO / "data"))
    assert "brake_front_gap_m takes the same onset" in figs[f"{rv.FIGURE_DIR}/strip_dry_5.svg"]


def _tmp_data(tmp_path):
    data = tmp_path / "data"
    for rel in (rv.DATA_DIR, "v4/wp8_frozen", "safety_v1", "v4/wp8_eval_v4"):
        shutil.copytree(REPO / "data" / rel, data / rel)
    shutil.copy(REPO / "data/MANIFEST.json", data / "MANIFEST.json")
    return data


def test_a_changed_import_file_is_refused(tmp_path):
    data = _tmp_data(tmp_path)
    assert rv.wp8v2_summary(data)["c_crosscheck"]["disagreements"] == []
    path = data / rv.DATA_DIR / "rays_only/grid.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(rv.Wp8v2ReviewError, match="MANIFEST"):
        rv.wp8v2_summary(data)
    add_entry(data / "MANIFEST.json", path, repo="r", ref="f", original_path="/o")  # the MANIFEST follows the copy
    with pytest.raises(rv.Wp8v2ReviewError, match="not the file measured.json was made with"):
        rv.wp8v2_summary(data)


def test_measured_pins_are_checked(tmp_path):
    data = _tmp_data(tmp_path)
    for d in rv.DIRS:  # both directories carry the same pins (checked by merge_measured)
        path = data / rv.DATA_DIR / d / "measured.json"
        measured = json.loads(path.read_text(encoding="utf-8"))
        measured["pins"]["deviations_sha256"] = "0" * 64
        path.write_text(json.dumps(measured), encoding="utf-8")
        add_entry(data / "MANIFEST.json", path, repo="r", ref="f", original_path="/o")
    with pytest.raises(rv.Wp8v2ReviewError, match="pins"):
        rv.wp8v2_summary(data)


def test_c_crosscheck_lists_a_disagreement(doc):
    measured = _measured()
    cal = json.loads((REPO / "data" / rv.DATA_DIR / "declared_path/calibration.json").read_text(encoding="utf-8"))
    measured["runner"] = [r for r in measured["runner"] if r["attempts"] == 1]
    cc = rv.c_crosscheck(doc["analysis"], measured, cal)
    assert [x["item"].split(" (")[0] for x in cc["disagreements"]] == ["runner-internal infra retries"]


# ---------- A17 rounds 3-4: the wording limitation (Lane G via PM, PM's widened reading) ----------

PM_NOTE = ('all items use the base wording "…at 10 m/s…"; for every commanded speed other than 10 m/s the wording\'s '
           "speed does not match; the speed in the wording is nominal only and every verdict uses the commanded speed "
           "from job.json")
COUNTS = ("In this sweep 135 of 182 runs do not match (3-9 m/s, including the 5 m/s wet and mud series and the brake "
          "calibration); only the 47 runs at 10 m/s match.")


def test_the_wording_note_is_pm_s_sentence_with_the_counts_everywhere(doc):
    from tests.test_wp8v2 import _texts

    assert w.WORDING_NOTE == PM_NOTE  # copied as given
    wl = doc["wording_limitation"]
    assert wl["text"] == PM_NOTE and wl["counts_text"] == COUNTS and wl["source"] == "Lane G via PM, as revised by PM"
    assert wl["pm_text"] == ("照你的改法，用扩大后的说法。G 的原话「v03、v05、v07」只对 F-PX1 准（4 个 item 里 v10 相符），"
                             "对 WP8-v2 不准。")
    c = wl["counts"]
    assert (c["n_runs"], c["n_mismatch"], c["n_match"]) == (182, 135, 47)
    assert c["mismatch_speeds_m_s"] == [3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0] and c["match_speeds_m_s"] == [10.0]
    assert c["wording_speeds_m_s"] == [10.0] and len(c["wordings_sha256"]) == 1 and c["mismatch_brake_cal"] == 6
    table = "\n".join(rv.wp8v2_tables_md(doc))
    notes = next(line for line in table.splitlines() if line.startswith("Table notes (all of R)"))
    assert PM_NOTE in notes and COUNTS in notes and "(Lane G via PM, as revised by PM)" in notes
    assert "v03, v05 and v07" not in table
    figs = rv.wp8v2_figures(doc)
    for kind in ("strip", "detection", "boundary"):
        mine = {k: v for k, v in figs.items() if k.rsplit("/", 1)[1].startswith(kind + "_")}
        assert mine, kind
        for name, svg in mine.items():
            text = _texts(svg)
            assert PM_NOTE in text and COUNTS in text, name


def test_wording_counts_come_from_the_import_and_need_one_record_per_run():
    measured = _measured()
    assert rv.wording_counts(measured)["n_mismatch"] == 135
    changed = json.loads(json.dumps(measured))
    for x in changed["wording"]:
        x["wording_speed_m_s"] = x["command_speed_m_s"]  # a wording that names each run's own speed
    c = rv.wording_counts(changed)
    assert (c["n_mismatch"], c["n_match"]) == (0, 182)
    assert rv.wording_count_text(c) == "In this sweep all 182 runs' wording matches the commanded speed."
    with pytest.raises(rv.Wp8v2ReviewError, match="one per run"):
        rv.wording_counts({**measured, "wording": measured["wording"][1:]})


def test_d7_main_count_is_38_with_its_split(doc):
    g = doc["analysis"]["failures"]["grid"]
    assert g["ray_miss_contacts"] == 38
    assert {c: v["n"] for c, v in g["ray_miss_split"].items()} == {
        "no_hit": 31, "hit_after_contact": 7, "same_frame": 0, "hit_before_contact": 34}
    assert "wp8v2-refine-dry-v03-t2613-s77-s77-l1" in g["ray_miss_split"]["hit_after_contact"]["runs"]
    assert "wp8v2-refine-dry-v03-t2613-s77-s77-l1" in g["ray_miss_contact_runs"]
    table = "\n".join(rv.wp8v2_tables_md(doc))
    assert "| 38 = 31 with no in-corridor hit in the whole episode + 7 first hit after the contact; same frame" in table
    row = next(line for line in table.splitlines() if line.startswith("| `wp8v2-refine-dry-v03-t2613-s77-s77-l1`"))
    assert "接触之后才第一次命中 (counted)" in row



def test_d6_restart_detail_is_pinned():
    measured = _measured()
    detail = {x["run_id"]: x for x in measured["rebound"]}
    assert sorted(detail) == RESTARTED
    want = {  # run: (from the stop row, while >= 0.1, rows >= 0.1, span) in mm / s
        "wp8v2-coarse-dry-v09-t2220-s22-l1": (3.40, 0.79, 6, 0.10),
        "wp8v2-coarse-dry-v10-t2260-s22-l1": (4.67, 0.43, 1, 0.00),
        "wp8v2-coarse-wet-v10-t2260-s22-l1": (16.98, 3.46, 12, 0.22),
        "wp8v2-refine-dry-v03-t2613-s77-s77-l1": (1.76, 1.38, 8, 0.14),
    }
    for rid, (stop_mm, above_mm, rows, span) in want.items():
        m, t = detail[rid]["motion"], detail[rid]["torque"]
        assert m["max_planar_from_stop_mm"] == pytest.approx(stop_mm, abs=0.005), rid
        assert m["max_planar_above_mm"] == pytest.approx(above_mm, abs=0.005), rid
        assert m["above"]["rows"] == rows and m["above"]["span_s"] == pytest.approx(span, abs=1e-9), rid
        assert m["max_route_forward_mm"] <= 1e-9 and m["max_route_forward_to_end_mm"] <= 1e-9, rid
        for part in ("interval", "to_end"):
            assert t[part]["motor_max_abs_nm"] == 0 and t[part]["brake_min_nm"] == 767.8125, rid
        assert detail[rid]["latch_cleared_t_s"] == [] and detail[rid]["latch_cleared_in_interval"] == []


GIVEN_NOTE = (  # the controller's text, as given, with the two filled numbers
    "In four runs, all with car–pedestrian contact, the logged chassis speed rose above 0.1 m/s again after the car had "
    "stopped (peak 0.10–0.17 m/s, for at most 0.22 s). This was body roll of the stopped car on its suspension, set off "
    "by the scripted pedestrian capsule, which keeps walking its path after contact and pressed against, then slid off, "
    "the front of the car. The logged speed is that of the chassis centre of mass, about 0.55–0.8 m above the roll "
    "axis; within these intervals the car's position moved by at most 3.5 mm, and from the stop to the end of these "
    "intervals by at most 17.0 mm, almost all of it sideways as the pedestrian pressed against the car; the car never "
    "moved forward along the route. The stop latch was never released, motor torque stayed at zero and full brake "
    "torque (per frame) was applied to the end of the episode. Stop-based measures, taken at the first stop, are "
    "unaffected.")


def test_the_restart_note_is_written_with_the_numbers_from_the_import(doc):
    rd = doc["d6_restart_detail"]
    c = rd["computed"]
    assert (c["runs"], c["peak_range_m_s"], c["max_span_s"]) == (4, [0.1, 0.17], 0.22)
    assert (c["max_moved_mm_during"], c["max_moved_mm_from_stop"]) == (3.5, 17.0)
    assert c["max_moved_from_stop_run"] == "wp8v2-coarse-wet-v10-t2260-s22-l1"
    assert c["sideways_share_at_max_from_stop"] >= 0.9  # "almost all of it sideways"
    assert {k: rd["note"][k] for k in ("text", "note_written", "source")} == {
        "text": GIVEN_NOTE, "note_written": True,
        "source": "Lane G REVIEW 2026-11-12T07:35, finalised by Lane A (both displacement definitions); lever-arm "
                  "range widened by Lane A after review"}
    assert rd["note"]["brake_torque_resolution"].startswith("per frame:")
    assert "not recomputed" in rd["note"]["not_checked_by_code"]
    assert c["all_with_contact"] is True and c["sideways_share_min"] >= 0.9 and len(c["sideways_share_per_run"]) == 4
    table = "\n".join(rv.wp8v2_tables_md(doc))
    assert "Table note: " + GIVEN_NOTE in table
    assert "(a) Moved during the interval with speed >= 0.1 m/s (mm)" in table
    assert "(b) Moved from the stop row to the end of that interval (mm)" in table
    row = next(line for line in table.splitlines() if line.startswith("| `wp8v2-coarse-wet-v10-t2260-s22-l1` | 8.64"))
    assert "| 3.46 | 16.98 | 16.92 |" in row


def test_the_restart_note_is_refused_when_a_claim_fails(doc):
    measured = _measured()
    analysis = doc["analysis"]
    assert rv.restart_detail(analysis, measured)["note"]["text"] == GIVEN_NOTE
    for change, field in ((lambda m: m["above"].update(peak_m_s=0.2), "peak_range_m_s"),
                          (lambda m: m.update(lateral_share_at_max_from_stop=0.5), "sideways"),
                          (lambda m: m.update(max_route_forward_to_end_mm=0.4), "never_forward")):
        bad = json.loads(json.dumps(measured))
        wet = next(x for x in bad["rebound"] if x["run_id"] == "wp8v2-coarse-wet-v10-t2260-s22-l1")
        change(wet["motion"])
        with pytest.raises(rv.Wp8v2ReviewError, match=field):
            rv.restart_detail(analysis, bad)
    # a different maximum is filled in, not hard-coded
    moved = json.loads(json.dumps(measured))
    wet = next(x for x in moved["rebound"] if x["run_id"] == "wp8v2-coarse-wet-v10-t2260-s22-l1")
    wet["motion"]["max_planar_from_stop_mm"] = 12.34
    wet["motion"]["max_planar_above_mm"] = 2.06
    text = rv.restart_detail(analysis, moved)["note"]["text"]
    assert "at most 2.1 mm, and from the stop to the end of these intervals by at most 12.3 mm" in text



def test_the_restart_note_checks_every_run_for_contact_and_sideways_share(doc):
    measured = _measured()
    analysis = doc["analysis"]
    # a run that is not the widest one, with a small sideways share: refused (B1: every run, not the widest only)
    bad = json.loads(json.dumps(measured))
    dry = next(x for x in bad["rebound"] if x["run_id"] == "wp8v2-coarse-dry-v09-t2220-s22-l1")
    dry["motion"]["lateral_share_at_max_from_stop"] = 0.85
    with pytest.raises(rv.Wp8v2ReviewError, match="sideways_share wp8v2-coarse-dry-v09-t2220-s22-l1"):
        rv.restart_detail(analysis, bad)
    # a restarted run without a contact: refused ("all with car-pedestrian contact")
    no_contact = json.loads(json.dumps(analysis))
    for r in no_contact["runs"]:
        if r["run_id"] == "wp8v2-refine-dry-v03-t2613-s77-s77-l1":
            r["contact"] = False
    with pytest.raises(rv.Wp8v2ReviewError, match="all_with_contact"):
        rv.restart_detail(no_contact, measured)


def test_the_r3_d7_paragraph_names_the_deviation_once(doc):
    table = "\n".join(rv.wp8v2_tables_md(doc))
    line = next(x for x in table.splitlines() if x.startswith("Contact with no in-corridor ray hit before the first"))
    assert line.count("DEVIATIONS D7") == 1
