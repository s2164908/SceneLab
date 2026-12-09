"""S3-B17: L-gate v2, the leakage scan of stage 3's surfaces (03 §10, 06 §8.3 item 1)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scenelab.eval import lgate_v2
from scenelab.eval.lgate import Surface, scan_surface
from scenelab.paths import repo_root
from scenelab.runs_v2.ma_roles import SHOWN_REPLY

REPO = repo_root()


def test_the_committed_report_is_current_and_passes() -> None:
    report = lgate_v2.build_report()
    committed = json.loads((REPO / lgate_v2.REPORT_PATH).read_text(encoding="utf-8"))
    assert committed == report, "run: scenelab lgate --v2"
    assert report["verdict"] == "pass" and not report["failing_hits"]


def test_every_text_a_stage3_role_reads_is_a_surface() -> None:
    names = {s.surface.source for s in lgate_v2.collect_sources(REPO)}
    for model in SHOWN_REPLY.values():
        assert f"schema:reply:{model.__name__}" in names
    assert {"schema:SceneSpec", "single_agent:tools", "harness:instructions"} <= names
    assert {"single_agent:pinned_facts:S*", "single_agent:pinned_facts:S*-struct"} <= names
    prompts = {p.relative_to(REPO).as_posix() for p in (REPO / "prompts" / "v2").glob("*.md")}
    assert "prompts/v2/single_agent.md" in prompts and prompts <= names
    catalogues = (REPO / "fixtures" / "v2" / "catalogues").glob("*.json")
    assert {p.relative_to(REPO).as_posix() for p in catalogues} <= names


def test_both_stage3_families_have_defect_and_threshold_constants() -> None:
    constants = lgate_v2.all_constants(REPO)
    for family in lgate_v2.FAMILY_PROFILES:
        kinds = {c.kind for c in constants if c.family == family}
        assert kinds == {"defect", "threshold"}, family
    names = {c.name for c in constants}
    assert "dev-d15-apartment/shell/openings/door_kitchen/width_m=defect" in names
    assert "H.dyn_stuck.threshold" in names and "V2/luminance/exit_mid_min" in names
    # The library's values, held-out classes included (D12b's 0.12 m threshold never appears).
    assert {"library:D15=defect", "library:D12b=defect", "library:D2=defect"} <= names


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for rel in ("prompts/v2", "fixtures/v2/defects", "fixtures/v2/catalogues"):
        shutil.copytree(REPO / rel, root / rel)
    for rel in ("config/visual_gate_v2.json", "config/lgate_v2.json"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, root / rel)
    (root / "benchmarks").mkdir()
    shutil.copy(REPO / "benchmarks/heldout_v1.lock.json", root / "benchmarks/heldout_v1.lock.json")
    return root


def test_a_planted_threshold_in_a_role_prompt_fails_the_gate(tmp_path: Path) -> None:
    root = _root(tmp_path)
    assert lgate_v2.scan(root).passed
    ranker = root / "prompts/v2/ranker.md"
    ranker.write_text(ranker.read_text() + "\nA robot still for 3.0 s is stuck.\n")
    result = lgate_v2.scan(root)
    assert not result.passed
    assert any(
        h.surface == "prompts/v2/ranker.md" and h.constant == "H.dyn_stuck.threshold"
        for h in result.failing
    )


def test_a_planted_defect_value_in_a_catalogue_default_fails_only_its_family(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    path = root / "fixtures/v2/catalogues/apartment_dev.json"
    catalogue = json.loads(path.read_text())
    asset = next(iter(catalogue["assets"].values()))
    asset["default_render"]["note"] = "a door 0.4 m wide"  # D15's narrowed door, as a default
    path.write_text(json.dumps(catalogue))
    failing = lgate_v2.scan(root).failing
    assert failing and {h.family for h in failing} == {"apartment_v1"}
    assert any(h.constant.startswith("dev-d15-apartment") for h in failing)


def test_bounds_measurements_and_caps_are_listed_not_hits() -> None:
    stripped, bounds = lgate_v2.split_schema(
        {"properties": {"t": {"maximum": 3.0, "default": 3.0, "description": "x"}}}
    )
    assert bounds == [("/properties/t/maximum", 3.0)]
    assert stripped == {"properties": {"t": {"default": 3.0, "description": "x"}}}
    kept, measured = lgate_v2.split_catalogue(
        {"schema_version": "2.0", "assets": {"a": {"size_m": {"x": 0.4}, "note": "0.4"}}}
    )
    assert measured == [("/assets/a/size_m/x", 0.4)] and kept == {"assets": {"a": {"note": "0.4"}}}
    report = lgate_v2.build_report()
    assert {x["rule"] for x in report["listed"]} == {"schema_bound", "catalogue_value", "cell_cap"}


def test_plan_references_and_regular_expressions_are_not_quantities() -> None:
    stripped, _ = lgate_v2.split_schema(
        {
            "description": "Invalidation events (03 §8.3), Study 2 Hi, S3-B09.",
            "patternProperties": {"^c[0-9]{2}_[0-9]{2}$": {"type": "object"}},
            "properties": {"id": {"pattern": "^[a-z]{3}$"}},
        }
    )
    text = lgate_v2.schema_text(stripped)
    stuck = [c for c in lgate_v2.all_constants(REPO) if c.name == "H.dyn_stuck.threshold"]
    hits = scan_surface(Surface("tool_description", "t", ("*",), text), stuck)
    assert hits == [] and "<ref>" in text and "{2}" not in text and "{3}" not in text


def test_v2_exemptions_are_match_scoped_and_live(tmp_path: Path) -> None:
    root = _root(tmp_path)
    config = json.loads((root / "config/lgate_v2.json").read_text())
    config["exemptions"].append(
        {
            "id": "whole-prompt",
            "surface": "prompts/v2/ranker.md",
            "family": "apartment_v1",
            "scope": "surface",
            "reason": "r",
        }
    )
    (root / "config/lgate_v2.json").write_text(json.dumps(config))
    result = lgate_v2.scan(root)
    assert any(i.startswith("whole-prompt") for i in result.invalid_exemptions)
    assert "whole-prompt" in result.stale_exemptions and not result.passed


def test_held_out_classes_appear_in_no_prompt_rubric_or_dev_run(tmp_path: Path) -> None:
    """Prereg-1 check L4: D11 and D12 never reach a prompt, a rubric or a dev run."""
    assert lgate_v2.held_out_check(REPO) == []
    root = _root(tmp_path)
    (root / "artifacts" / "stage3-dev-runs-x" / "run").mkdir(parents=True)
    (root / "artifacts" / "stage3-dev-runs-x" / "run" / "summary.json").write_text(
        json.dumps({"task_id": "validation-d12b-apartment"})
    )
    ranker = root / "prompts/v2/ranker.md"
    ranker.write_text(ranker.read_text() + "\nWatch for a curb above the wheel limit.\n")
    problems = lgate_v2.held_out_check(root)
    assert any("names held-out D12a" in p for p in problems)
    assert any("ran validation task" in p for p in problems)
