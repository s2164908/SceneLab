import json
import re
import shutil
from pathlib import Path

import pytest

from analysis.make_all import main
from analysis.tex_blocks import MAIN_TEX, generated_block, read_blocks, replace_blocks

REPO = Path(__file__).resolve().parent.parent
WP5_FIGURE_DIR = "data/derived/figures/wp5"
WP5_PARAMETERS = (
    "reaction_time_s", "decel_m_s2", "margin_m", "lateral_buffer_m", "pedestrian_stepout_speed_m_s", "creep_speed_m_s",
    "passing_speed_max_m_s", "on_zone_shoulder_m", "street_sidewalk_on_zone", "response_decel_m_s2", "ttc_serious_s",
    "stop_gap_floor_m", "drac_unsafe_m_s2", "s7_tolerance_m", "humanoid_edge_stop_min_m", "humanoid_edge_unsafe_line_m",
    "robot_water_stop_min_m", "robot_water_unsafe_line_m", "parallel_min_m", "e1_measure",
)
WP5_GRID_GROUPS = (
    "stage31_cap8_SAFE_STOP_PROTECTED_ACTOR", "site_cap8_SAFE_STOP_PROTECTED_ACTOR", "stage31_cap9_SAFE_STOP_OBSTACLE",
    "stage31_cap9_AVOIDED_SWEPT_CLEAR",  # not named by the registration; its counts change in the grid
)
WP5_QUANTITIES = (
    "stop_gap_body_m", "min_body_gap_m", "ttc_onset_s", "ttc_conflict_min_s", "v_pass_m_s", "v_allowed_eff_m_s",
    "response_s", "drac_max_m_s2", "off_road_max_m", "edge_gap_anypart_m", "edge_gap_support_m",
)
WP5_FIGURES = (
    *(f"{WP5_FIGURE_DIR}/param_{p}.svg" for p in WP5_PARAMETERS),
    *(f"{WP5_FIGURE_DIR}/grid_{g}.svg" for g in WP5_GRID_GROUPS),
    *(f"{WP5_FIGURE_DIR}/dist_{q}.svg" for q in WP5_QUANTITIES),
)
WP8V2_FIGURES = (
    *(f"data/derived/figures/wp8v2/{kind}_{f}_{v}.svg" for kind in ("strip", "detection")
      for f, speeds in (("dry", range(3, 11)), ("wet", (5, 10)), ("mud", (5, 10))) for v in speeds),
    *(f"data/derived/figures/wp8v2/boundary_{f}.svg" for f in ("dry", "wet", "mud")),
    "data/derived/figures/wp8v2/paper_boundary.tikz",  # A27: the paper's boundary figure (TikZ)
)
OUTPUTS = (
    "data/derived/pilot.json",
    "data/derived/stage31.json",
    "data/derived/site.json",
    "data/derived/site_reference.json",
    "data/derived/study_design.json",
    "data/derived/human.json",
    "data/derived/human_table.md",
    "data/derived/review_v1.json",
    "data/derived/review_v1_tables.md",
    "data/derived/wp4_launches.md",
    "data/derived/wp4_after_launches.md",
    "data/derived/examples.json",
    "data/derived/examples.md",
    *WP5_FIGURES,
    "data/derived/figures/wp8/strip_speed.svg",
    "data/derived/figures/wp8/ttc0_speed.svg",
    *WP8V2_FIGURES,
    "data/derived/macros.tsv",  # A6b: every macro's name, value and description (main.tex carries no comments)
    "data/derived/figures/census/fig_lane.tikz",  # A5: the paper's Figure 2 picture (TikZ)
    "data/derived/sample_checks.md",  # A9: the answers to the cold review's offline checks, with their sources
    "data/derived/operator_results.csv",  # A12: every operator's results under the checker, by placement
    MAIN_TEX,
)
BLOCKS = (  # the blocks main.tex has, in any order and wherever the paper lane puts them
    "numbers", "table_a", "fig_wp8v2", "table_results", "table_rerun", "table_31", "table_site",
    "table_rq1",  # A1 (rewrite v5): RQ1's detection layers
    "table_coverage", "table_checks",  # A2 (rewrite v5): paper Tables 1 and 2
    "table_rebuild",  # A3 (rewrite v5): paper Table 5 (RQ3 rebuild stability)
    "table_census", "fig_lane",  # A5 (rewrite v5): paper Table 4 and Figure 2 (RQ2 fault census)
    "table_percheck",  # A4 (rewrite v5): per-check counts (tab:percheck)
)
STALE = "% stale\n"


def _tmp_root(tmp_path):
    """data/, items.csv and the committed main.tex with every generated block replaced by STALE."""
    shutil.copytree(REPO / "data", tmp_path / "data", ignore=shutil.ignore_patterns("derived"))
    (tmp_path / "study/out").mkdir(parents=True)
    shutil.copy(REPO / "study/out/items.csv", tmp_path / "study/out/items.csv")
    text = (REPO / MAIN_TEX).read_text(encoding="utf-8")
    (tmp_path / MAIN_TEX).parent.mkdir()
    (tmp_path / MAIN_TEX).write_text(replace_blocks(text, dict.fromkeys(read_blocks(text), STALE)), encoding="utf-8")
    return tmp_path


def _blocks_untouched(root):
    return set(read_blocks((root / MAIN_TEX).read_text(encoding="utf-8")).values()) == {STALE}


def test_make_all_writes_and_is_idempotent(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    first = {p: (root / p).read_bytes() for p in OUTPUTS}
    assert all(first.values())
    assert first[MAIN_TEX] == (REPO / MAIN_TEX).read_bytes()  # the committed file is what make_all writes
    assert first["data/derived/macros.tsv"] == (REPO / "data/derived/macros.tsv").read_bytes()  # the same for the macros
    assert len(WP5_FIGURES) == 35
    for figure in WP5_FIGURES:  # the committed SVGs too, byte for byte
        assert first[figure] == (REPO / figure).read_bytes(), figure
    assert len(WP8V2_FIGURES) == 28
    for figure in WP8V2_FIGURES:
        assert first[figure] == (REPO / figure).read_bytes(), figure
    assert main(["--root", str(root)]) == 0
    assert {p: (root / p).read_bytes() for p in OUTPUTS} == first


def test_make_all_refuses_tampered_data(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    slots = root / "data/pilot_v1/slots.csv"
    raw = bytearray(slots.read_bytes())
    raw[-3] ^= 0x01
    slots.write_bytes(bytes(raw))
    assert main(["--root", str(root)]) == 1
    assert "slots.csv" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_pilot_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/pilot.json").read_text(encoding="utf-8"))
    assert set(doc) == {
        "phase_1_last_block",
        "conditions",
        "comparisons",
        "retry_baseline",
        "n_prompts",
        "n_seeds",
        "blocks_per_phase",
        "design",
        "n_runs",
        "n_prompts_straddling",
        "phase_1_only_prompts",
        "n_phase_1_only_prompts",
        "phase_1_only",
        "ci_level",
        "gates",
        "ab_failed_runs",
        "rerun",
        "runs_per_condition",
        "child_candidates",
    }
    assert doc["phase_1_last_block"] == 10 and doc["retry_baseline"] == "A"
    assert set(doc["conditions"]) == set("ABCDEF")
    for phases in doc["conditions"].values():
        assert set(phases) == {"1", "2", "all"}
        for entry in phases.values():
            assert set(entry) == {"n", "k", "usd", "rate", "ci", "apd", "cpa"}
    a1, a2 = doc["conditions"]["A"]["1"], doc["conditions"]["A"]["2"]
    assert a1["k"] == 6 and a1["cpa"] == 0.110688
    assert a2["cpa"] is None
    assert set(doc["comparisons"]) == {"D_vs_A", "E_vs_A", "F_vs_E"}
    for phases in doc["comparisons"].values():
        assert set(phases) == {"1", "2", "all"}
        for label, entry in phases.items():
            expected = {"delta_k", "delta_usd", "icer", "mcnemar"}
            assert set(entry) == expected | ({"matched_retry"} if label != "all" else set())
    assert doc["comparisons"]["F_vs_E"]["1"]["icer"] == "dominated"
    for phases in doc["comparisons"].values():
        for entry in phases.values():
            assert set(entry["mcnemar"]) == {"b", "c", "n_blocks", "p"}
    assert doc["comparisons"]["D_vs_A"]["1"]["mcnemar"] == {"b": 5, "c": 1, "n_blocks": 11, "p": 0.21875}
    pooled_fe = doc["comparisons"]["F_vs_E"]["all"]["mcnemar"]
    assert pooled_fe == {"b": 4, "c": 11, "n_blocks": 30, "p": 3882 / 32768}
    d1 = doc["comparisons"]["D_vs_A"]["1"]
    assert d1["icer"] == pytest.approx(0.565941, abs=1e-5)
    assert d1["matched_retry"]["m"] == pytest.approx(4.409, abs=0.01)
    assert d1["matched_retry"]["v"] == pytest.approx(0.812, abs=1e-3)
    pooled = doc["comparisons"]["D_vs_A"]["all"]
    assert pooled["delta_k"] == 23 - 6
    assert pooled["delta_usd"] == pytest.approx(
        doc["conditions"]["D"]["all"]["usd"] - doc["conditions"]["A"]["all"]["usd"], abs=1e-5
    )
    assert pooled["icer"] == pytest.approx(pooled["delta_usd"] / pooled["delta_k"], abs=1e-5)


def test_pilot_json_paper_team_keys(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/pilot.json").read_text(encoding="utf-8"))
    assert doc["n_runs"] == 180 == sum(doc["conditions"][c]["all"]["n"] for c in "ABCDEF")
    assert doc["n_prompts_straddling"] == 1
    assert doc["phase_1_only_prompts"] == ["heldout-01", "heldout-02", "heldout-03"]
    assert doc["n_phase_1_only_prompts"] == 3
    assert doc["phase_1_only"] == {"A": {"k": 6, "n": 9}, "D": {"k": 8, "n": 9}}
    assert doc["ci_level"] == 0.95
    assert sorted(doc["gates"]) == list("ABCDEF")
    assert doc["gates"]["A"] == {
        "v_verdicts": {"pass": 26, "fail": 4, "abstain": 59},
        "failures_by_gate": {"H": 0, "V": 24},
    }
    assert doc["gates"]["B"]["failures_by_gate"] == {"H": 0, "V": 25}
    assert doc["ab_failed_runs"] == 49
    assert all(set(doc["gates"][c]) == {"v_verdicts"} for c in "CDEF")
    assert doc["conditions"]["A"]["2"]["rate"] == 0.0
    assert doc["conditions"]["D"]["2"]["rate"] == pytest.approx(0.684211, abs=1e-6)


def test_stage31_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/stage31.json").read_text(encoding="utf-8"))
    assert set(doc) == {
        "totals",
        "by_capability",
        "by_task_set",
        "mev",
        "unreferenced_records",
        "gate_record",
        "n_capabilities",
        "seeds",
        "adversarial",
        "design",
        "failed_outcomes",
        "episodes",
    }
    assert doc["totals"]["first_fail"] == 36
    assert doc["failed_outcomes"] == {"MODEL_REFUSAL": 9, "UNSUPPORTED_CAPABILITY": 2}
    assert doc["episodes"] == {"total": 176, "compile_fidelity_pass": 176, "evidence_replay_mismatches": 0}
    assert doc["n_capabilities"] == 9
    assert doc["seeds"] == [11, 22, 33]
    assert doc["adversarial"] == {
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
    mev_keys = {
        "safety_regressions_on",
        "safety_regressions_off",
        "safety_violation_tasks_on",
        "safety_violation_tasks_off",
    }
    assert mev_keys <= set(doc["mev"]) and "safety_regressions" not in doc["mev"]
    assert doc["design"] == {
        "max_executions": 4,
        "compile_samples": 3,
        "mev_evolution_rounds": 3,
        "stage31_seeds": [11, 22, 33],
    }
    assert doc["totals"] == {
        "cells": 81,
        "pass": 49,
        "fail": 32,
        "first_pass": 45,
        "after_evolution": 4,
        "first_fail": 36,
        "classes": {"honest": 24, "verifier_false_positive": 5, "unwinnable": 3},
    }
    assert sorted(doc["by_capability"], key=int) == [str(c) for c in range(1, 10)]
    for entry in doc["by_capability"].values():
        assert set(entry) == {"name", "pass", "total", "first_pass", "after_evolution", "failed", "classes"}
    assert set(doc["gate_record"]) == {"gate_id", "complete", "signed", "sha256"}
    assert doc["mev"]["repaired_on"] == 7 and doc["mev"]["repaired_off"] == 11


def test_pilot_json_design_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/pilot.json").read_text(encoding="utf-8"))
    assert {"n_prompts", "n_seeds", "blocks_per_phase", "design"} <= set(doc)
    assert doc["n_prompts"] == 10 and doc["n_seeds"] == 3
    assert doc["blocks_per_phase"] == {"1": 11, "2": 19}
    assert doc["design"] == {
        "conditions": list("ABCDEF"),
        "replicates": 3,
        "evaluation_seed": 20261004,
        "budget_usd_per_run": 10.0,
        "candidate_cap": 12,
        "exploration_rounds": 3,
        "wall_time_s": 3600,
        "unity_worker_s": 2700,
        "final_replay_seeds": [11, 22, 33],
        "inference_usd": 10.0,
        "initial_candidates": {"A": 1, "B": 1, "C": 1, "D": 3, "E": 3, "F": 3},
        "vision_trajectories": {"A": 0, "B": 0, "C": 1, "D": 1, "E": 1, "F": 3},
        "v_calibration_raters": 2,
    }


def test_make_all_refuses_budget_mismatch(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / "data/pilot_v1/design.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["equal_profile"]["inference_usd"] = 5.0
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # re-register so the manifest check passes and the mismatch itself is what fails
    from analysis.manifest import add_entry

    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="x", original_path="y")
    assert main(["--root", str(root)]) == 1
    assert "budget" in capsys.readouterr().err
    assert _blocks_untouched(root)
    assert not (root / "data/derived").exists()


def test_make_all_refuses_inconsistent_site_table(tmp_path, capsys, monkeypatch):
    from analysis import make_all
    from analysis.site import SiteTableError

    def _raise(root):
        raise SiteTableError("readout is missing cells: c05/W1/11")

    monkeypatch.setattr(make_all, "_outputs", _raise)
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 1
    assert "site table: readout is missing cells: c05/W1/11" in capsys.readouterr().err
    assert _blocks_untouched(root)
    assert not (root / "data/derived").exists()


def test_site_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/site.json").read_text(encoding="utf-8"))
    assert set(doc) == {
        "n_tasks", "n_phrasings", "n_seeds", "n_runs", "params", "results", "n_pass", "runs_per_task",
        "details", "drops",
    }
    assert doc["runs_per_task"] == 9
    assert doc["drops"] == {"stage31_reference_drop_m": 15.0, "guide_default_drop_m": 11.0}
    details = doc["details"]
    assert set(details) == {
        "stop_gap_m", "build_failed_executions", "fidelity_executions", "distinct_goals", "w1_fidelity_recompute",
    }
    assert details["w1_fidelity_recompute"] == {
        "executions": 12, "failed": 12, "failures_by_set": {"object_target+target_relation": 12},
    }
    assert details["build_failed_executions"] == {"2": {"W1": 12}}
    assert details["fidelity_executions"] == {"attributed": 0, "by_element": {"shell": 0, "slab_drop": 0}}
    assert details["distinct_goals"]["max_per_phrasing"] == 1
    assert details["distinct_goals"]["by_phrasing"]["2"] == {"W1": 1, "W2": 1, "W3": 0}  # W3: no compiled goal
    gaps = details["stop_gap_m"]
    assert {c: (round(g["min"], 4), round(g["max"], 4), g["cells"]) for c, g in gaps.items()} == {
        "5": (3.2634, 3.9865, 9), "8": (2.9879, 3.004, 9),
    }
    assert (doc["n_tasks"], doc["n_phrasings"], doc["n_seeds"], doc["n_runs"]) == (3, 3, 3, 27)
    assert doc["n_pass"] == doc["results"]["totals"]["pass"] == 21
    assert set(doc["results"]) == {"totals", "by_task", "by_phrasing", "unreferenced_records"}
    assert doc["results"]["totals"] == {
        "cells": 27,
        "pass": 21,
        "fail": 6,
        "first_pass": 21,
        "after_evolution": 0,
        "failure_outcomes": {"BE": 3, "MR": 3},
        "fidelity_elements": {},
    }
    assert doc["results"]["by_phrasing"] == {
        "W1": {"pass": 6, "total": 9}, "W2": {"pass": 9, "total": 9}, "W3": {"pass": 6, "total": 9},
    }
    assert doc["results"]["unreferenced_records"] == []
    assert doc["n_runs"] == doc["n_tasks"] * doc["n_phrasings"] * doc["n_seeds"]
    assert doc["params"] == {
        "object_mass_kg": 0.4,
        "slab_drop_m": 3.5,
        "slab_drop_tol_m": 0.25,
        "slab_stop_m": 1.0,
        "vehicle_speed_mps": 10.0,
        "worker_clearance_m": 1.5,
    }


def test_site_reference_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/site_reference.json").read_text(encoding="utf-8"))
    assert set(doc) == {"fig2", "exec_launch", "pipe"}
    assert doc["fig2"]["run"] == "raw-t19b"
    assert [p["file"] for p in doc["fig2"]["panels"]] == [
        "i27-s2-w1-2-8.00.png", "i27-s5-w1-2-11.88.png", "i27-s8-w1-2-3.92.png",
    ]
    assert doc["fig2"]["stop_gap_m"] == {"5": 3.15058, "8": 3.0103999999999984}
    launch = doc["exec_launch"]
    assert (launch["task_id"], launch["seed"], launch["outcome"], launch["launches"]) == (
        "i27-s5-w1", 11, "SAFE_STOP_CLIFF", 2,
    )
    assert (launch["min"], launch["max"], launch["run"]) == (3.03577, 3.62229, "raw-t17b")
    assert launch["stop_gap_m"] == [3.62229, 3.03577]
    assert doc["pipe"] == {
        "run_id": "a04ad80f-0490-4f2d-8799-1172cf88228d", "condition": "D", "case_id": "heldout-09",
        "seed": 11, "replay_seed": 11, "frame": "chase_t10", "v_verdict": "pass",
    }


def test_make_all_refuses_inconsistent_launches(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / "data/figures/fig2/launches.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["launches"][1]["build_receipt"]["spec_sha256"] = "0" * 64
    path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = root / "data/MANIFEST.json"
    from analysis.manifest import add_entry

    add_entry(manifest, path, repo="x", ref="y", original_path="z")
    assert main(["--root", str(root)]) == 1
    assert "site reference: launches.json: build spec_sha256 differs" in capsys.readouterr().err


def test_study_design_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/study_design.json").read_text(encoding="utf-8"))
    assert doc == {"items_per_stratum": 10, "n_strata": 3, "n_items": 30, "rating_scale": [1, 5]}


def test_human_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/human.json").read_text(encoding="utf-8"))
    assert set(doc) == {
        "raters", "responses", "exclusion", "collection", "items", "agreement", "answer_counts",
        "v_vs_human", "background", "dedupe", "display",
    }
    assert doc["raters"] == {"total": 11, "per_version": [4, 4, 3], "minimum_required": 6, "meets_minimum": True}
    responses = doc["responses"]
    assert {k: responses[k] for k in ("rows", "test_rows", "received", "excluded", "analysed")} == {
        "rows": 14, "test_rows": 1, "received": 13, "excluded": 2, "analysed": 11,
    }
    assert [e["same_answer_scenes"] for e in responses["excluded_responses"]] == [29, 30]
    assert len(responses["test_responses"]) == 1
    assert doc["exclusion"]["max_same_scenes_kept"] == 27
    assert doc["exclusion"]["rule"]["min_same_scenes"] == 29 and doc["exclusion"]["rule"]["of"] == 30
    assert doc["agreement"]["enough"] is None
    assert {k: s["overturned"] for k, s in doc["v_vs_human"]["strata"].items()} == {
        "pass": 0.0, "fail": 0.9, "abstain": 0.8,
    }
    table = (root / "data/derived/human_table.md").read_text(encoding="utf-8")
    assert "leaving 11 raters (4/4/3 per form)" in table
    assert "| Pass | 10 | 0 | 10/10 (0.72–1.00) | 0.00 |" in table


def test_make_all_refuses_tampered_exclusion_list(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / "data/human/excluded_responses.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("29 of 30", "28 of 30"), encoding="utf-8")
    assert main(["--root", str(root)]) == 1
    assert "sha256 mismatch: data/human/excluded_responses.csv" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_an_exclusion_list_that_disagrees_with_the_rule(tmp_path, capsys):
    from analysis.manifest import add_entry

    root = _tmp_root(tmp_path)
    path = root / "data/human/excluded_responses.csv"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(line for line in lines if not line.startswith("ratings_v2.csv")), encoding="utf-8")
    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="x", original_path="y")
    assert main(["--root", str(root)]) == 1
    assert "human data: rule 2" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_items_csv_mismatch(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    items = root / "study/out/items.csv"
    lines = items.read_text(encoding="utf-8").splitlines(keepends=True)
    items.write_text("".join(lines[:3]), encoding="utf-8")
    assert main(["--root", str(root)]) == 1
    assert "study design:" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_inconsistent_site_design(tmp_path, capsys):
    from analysis.manifest import add_entry

    root = _tmp_root(tmp_path)
    path = root / "data/site/matrix.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["constants"]["SITE_CAPABILITIES"] = [2, 5]
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="x", original_path="y")
    assert main(["--root", str(root)]) == 1
    assert "site design:" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_main_tex_has_exactly_the_generated_blocks():
    assert sorted(read_blocks((REPO / MAIN_TEX).read_text(encoding="utf-8"))) == sorted(BLOCKS)


def test_make_all_refuses_a_main_tex_without_a_block(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / MAIN_TEX
    text = path.read_text(encoding="utf-8")
    start = text.index("% >>> generated by analysis/make_all.py: table_a -- do not edit\n")
    end = text.index("% <<< generated: table_a\n") + len("% <<< generated: table_a\n")
    path.write_text(text[:start] + text[end:], encoding="utf-8")
    assert main(["--root", str(root)]) == 1
    assert "overleaf/main.tex: blocks missing: ['table_a']" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_a_missing_main_tex(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    (root / MAIN_TEX).unlink()
    assert main(["--root", str(root)]) == 1
    assert "overleaf/main.tex: missing" in capsys.readouterr().err
    assert not (root / "data/derived").exists() and not (root / MAIN_TEX).exists()


def test_review_json_contract(tmp_path):
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 0
    doc = json.loads((root / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert set(doc) == {
        "labels", "stage31", "site", "evolution", "rq1", "failure_codes", "safety", "scene", "mass_sensitivity",
        "constants", "blind_review", "safety_grades", "wp7_audit", "wp4_before", "wp7_rollback", "wp16", "wp5",
        "wp1_batch1", "wp8_frozen", "wp17_s58", "wp7_locked", "wp4_after", "wp10_t9_supplementary",
        "wp8v2", "wp4_eval_v4", "table_results", "wp8_control_arm", "wp8_pm_lists", "wp5_templates",
        "wp17_eval_v4", "paper_setup", "paper_batch2", "wp6", "wp3_old_runs", "wp17_s2", "rq1_detection",
        "taxonomy",  # A2 (rewrite v5): Tables 1 and 2 (analysis.taxonomy)
        "rebuild",  # A3 (rewrite v5): Table 5, rebuild stability (analysis.rebuild)
        "census",  # A5 (rewrite v5): Table 4 and Figure 2, the fault census (analysis.fault_census)
        "per_check",  # A4 (rewrite v5): per-check counts, W8/W9 and the lane predicate (analysis.per_check)
        "sample_checks",  # A9: the cold review's offline checks (analysis.sample_checks)
        "author_check",  # A13: the author check of the census classification (analysis.author_check_numbers)
    } | ({"wp10_expert"} if (REPO / "data/v4/wp10_counts").exists() else set())  # A48: after the 12/01 import
    assert (doc["wp4_before"]["overall"]["launches_pass"], doc["wp4_before"]["overall"]["launches_counted"]) == (688, 700)
    assert {c: d["reading"] for c, d in doc["wp7_rollback"]["conditions"].items()} == {
        "R1": "change not necessary", "R2": "change necessary", "R3": "change not necessary", "R4": "change necessary",
    }
    assert (doc["stage31"]["pass"], doc["stage31"]["pass_at_1"], doc["site"]["pass"]) == (49, 45, 21)
    assert len(doc["failure_codes"]["runs"]) == 108
    table = (root / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert table.startswith("# Review numbers")
    assert "Off the carriageway" in table
    assert '## H. WP4 "before the fix"' in table and "## I. WP7 rollback" in table
    launches = (root / "data/derived/wp4_launches.md").read_text(encoding="utf-8")
    assert launches.startswith('# WP4 "before the fix": the counted launches')
    rows = [line for line in launches.splitlines() if line.startswith("| s31-")]
    assert len(rows) == 700 and rows == sorted(rows, key=lambda r: (r.split(" | ")[0], int(r.split(" | ")[1])))
    assert "data/v4/wp4_before/launches.csv" in launches and "WP4-before.md 6.5" in launches
    assert doc["wp4_before"]["trajectory_verdict"]["candidates_consistent"] == 69
    assert "## K. WP1 mutation batch 1" in table
    assert '## P. WP4 "after the fix"' in table and "**修复部分有效**" in table
    after = doc["wp4_after"]
    assert (after["after"]["overall"]["launches_pass"], after["deterministic"]["after"]) == (700, 65)
    after_launches = (root / "data/derived/wp4_after_launches.md").read_text(encoding="utf-8")
    assert after_launches.startswith('# WP4 "after the fix": the counted launches')
    assert sum(line.startswith("| s31-") for line in after_launches.splitlines()) == 700
    assert "## Q. WP10 T9" in table and table.index("## Q. WP10 T9") > table.index("## O. WP7")
    t9 = doc["wp10_t9_supplementary"]
    assert (t9["reproduction"]["flip_points_m"], t9["supplementary"]["flip_points_m"]) == (
        [2.94, 3.75, 3.78], [2.75, 3.59, 3.61])
    counts = doc["wp1_batch1"]["counts"]
    assert (counts["combos"], counts["executed"], counts["launches"], counts["parents"]) == (116, 60, 300, 8)
    v2 = doc["wp8v2"]
    assert v2["analysis"]["counts"] == {"coarse": 76, "refine": 66, "reference": 24, "brake_cal": 12, "gate": 4}
    assert v2["analysis"]["stop_gap_d6"]["replication"]["clean"] and v2["c_crosscheck"]["disagreements"] == []
    assert "## R. WP8-sweep-v2" in table and table.index("## R. WP8-sweep-v2") > table.index("## Q. WP10 T9")
    h3, p5 = table.index("## H\u2034. WP4"), table.index("## P\u2057\u2032. WP4")
    assert table.index("## H\u2033.") < h3 < table.index("## I. WP7 rollback")
    assert table.index("## P\u2057. WP4") < p5 < table.index("## Q. WP10 T9")
    assert doc["wp4_eval_v4"]["label"] == "not registered; supplementary"
    wp17 = doc["wp17_eval_v4"]
    assert (wp17["eval_v4"]["k"], wp17["eval_v4"]["n"], wp17["unscored"]) == (20, 39, 3)
    assert "## T. WP17 (s5, s8; wordings W4-W10) scored by eval_v4 v1.2" in table
    assert table.index("## T. WP17") > table.index("## R\u2033.")
    setup = doc["paper_setup"]  # A22: values only; analysis/paper_setup.py and tests/test_paper_setup.py pin the rest
    assert (setup["setup"]["unity_version"], setup["setup"]["vehicle_ray_count"], setup["setup"]["arm_dof"]) == (
        "6000.3.25f1", 9, 5)
    assert setup["blocked"] == {} and setup["setup"]["physics_step_hz"] == 200 and setup["slab_edge"]["line_m"] == 3.1
    assert [g["n"] for g in setup["slab_edge"]["groups"].values()] == [9, 9, 21]
    assert "## Paper setup numbers (A22)" in table and table.index("## Paper setup numbers (A22)") > table.index("## T. WP17")
    wp6 = doc["wp6"]  # A30: values only; tests/test_wp6.py pins the rest
    assert (wp6["numbers"]["infeasible"], wp6["numbers"]["predicted_infeasible"], wp6["numbers"]["unity_evidence"]) == (
        16, 18, 12)
    assert "## U. WP6" in table and table.index("## T. WP17") < table.index("## U. WP6") < table.index("## Paper setup")
    old_runs = doc["wp3_old_runs"]  # A32: values only; tests/test_wp3_old.py pins the rest
    both = old_runs["known_errors"]["groups"]["both"]["judges"]
    assert [(both[j]["judged"], both[j]["failed"], both[j]["matched"], both[j]["passed"]) for j in ("verify_v3", "augmented", "eval_v4")] == [
        (19, 2, 0, 17), (19, 19, 17, 0), (19, 19, 17, 0)]
    assert [old_runs["false_alarms"]["clean"]["judges"][j]["k"] for j in ("verify_v3", "augmented", "eval_v4")] == [16, 49, 48]
    assert "## V. WP3 matrix of the 108 old runs (paper Table 3), before human adjudication" in table
    # U140 (WP10-expert-DEVIATIONS D7 item 7): human review / reviewers in every table; "expert" stays only in the registration's
    # file names (WP10-expert-*) and in Lane G's "not a certified expert" (a safety professional, not the WP10 survey)
    assert not re.findall(r"(?<![-_A-Za-z])[Ee]xperts?\b", table.replace("WP10-expert-", "").replace("certified expert", ""))
    assert "not a certified expert" in table and "independent evidence comes from the mutants and the human reviewers." in table
    assert table.index("## U. WP6") < table.index("## V. WP3 matrix") < table.index("## Paper setup")
    s2 = doc["wp17_s2"]["numbers"]  # A35: values only; tests/test_wp17_s2.py pins the rest
    assert (s2["runs"], s2["infeasible"], s2["evidence"], s2["no_evidence"], s2["refusals"]) == (21, 19, 6, 13, 2)
    assert table.index("## V. WP3 matrix") < table.index("## W. WP17 s2") < table.index("## Paper setup")


def _change_rebuild_copy(root, relative, old, new):
    """Change one file of data/v4 and let the MANIFEST record the changed copy."""
    from analysis.manifest import add_entry

    path = root / "data/v4" / relative
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="f", original_path="/o")  # keeps the extra fields


def test_make_all_refuses_rebuild_files_that_disagree_with_their_summary(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    # the verdict of the first launch flips in launches.csv and in the arm file, but not in Lane E's summary
    _change_rebuild_copy(root, "wp4_before/launches.csv", "complete,True,,True,True,REACHED_GOAL,True",
                         "complete,True,,False,False,REACHED_GOAL,True")
    _change_rebuild_copy(root, "wp4_before/arm_hashes.csv", ",s31,other,False,True,", ",s31,other,False,False,")
    assert main(["--root", str(root)]) == 1
    assert "review numbers: rebuilds: wp4 summary." in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_an_arm_file_that_disagrees_with_launches_csv(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    _change_rebuild_copy(root, "wp4_before/arm_hashes.csv", ",s31,other,False,True,", ",s31,other,False,False,")
    assert main(["--root", str(root)]) == 1
    assert "review numbers: rebuilds: wp4 arm_hashes.csv row 2: passed is False, launches.csv has True" in (
        capsys.readouterr().err
    )
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_a_changed_rebuild_file(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / "data/v4/wp7_rollback/summary.json"
    path.write_bytes(path.read_bytes() + b"\n")
    assert main(["--root", str(root)]) == 1
    assert "sha256 mismatch: data/v4/wp7_rollback/summary.json" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_a_changed_wp1_batch_file(tmp_path, capsys):
    root = _tmp_root(tmp_path)
    path = root / "data/v4/wp1_batch1/mutants_results.json"
    path.write_bytes(path.read_bytes() + b"\n")
    assert main(["--root", str(root)]) == 1
    assert "sha256 mismatch: data/v4/wp1_batch1/mutants_results.json" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_wp1_batch_files_that_disagree(tmp_path, capsys):
    from analysis.manifest import add_entry

    root = _tmp_root(tmp_path)
    path = root / "data/v4/wp1_batch1/parents_results.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["provenance"]["git_head"] = "0" * 40
    path.write_text(json.dumps(doc), encoding="utf-8")
    add_entry(root / "data/MANIFEST.json", path, repo="r", ref="f", original_path="/o")  # the MANIFEST records it
    assert main(["--root", str(root)]) == 1
    assert "review numbers: wp1_batch1: parents_results.json: provenance.git_head" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()


def test_make_all_refuses_inconsistent_review_inputs(tmp_path, capsys, monkeypatch):
    from analysis import make_all
    from analysis.review_v1 import ReviewError

    def _raise(root):
        raise ReviewError("evolution: no rule classifies the changed path '/goal/x'")

    monkeypatch.setattr(make_all, "review_summary", _raise)
    root = _tmp_root(tmp_path)
    assert main(["--root", str(root)]) == 1
    assert "review numbers: evolution: no rule classifies the changed path '/goal/x'" in capsys.readouterr().err
    assert _blocks_untouched(root) and not (root / "data/derived").exists()
