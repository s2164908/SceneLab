"""L-gate v1 (S3-B02): the prompt-leakage constant scan and the DEC-9 prompt-hash check.

The repository-level tests are the gate itself: every surface a role reads (role prompts, few-shot blocks,
motif defaults, exemplars, tool descriptions) carries no family constant outside a reviewed exemption, and
every role prompt still hashes to the post-A3-003 value in the ``engineering-v1-df-r2`` ledger header. The
synthetic-repository tests show that the scan catches a planted constant on each kind of surface.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from scenelab.eval import lgate

REPO = Path(__file__).resolve().parents[2]
RESULT = lgate.scan(REPO)


@pytest.mark.parametrize("surface", RESULT.surfaces, ids=lambda s: s.source)
def test_lgate_constant_scan(surface: lgate.Surface) -> None:
    """No family constant on this surface, except under a reviewed exemption."""
    violations = RESULT.violations(surface.source)
    assert not violations, "\n".join(
        f"{h.constant}={h.constant_value:g} ({h.how} {h.matched!r}): ...{h.context}..."
        for h in violations
    )


def test_lgate_scans_every_kind_of_surface_that_exists() -> None:
    kinds = {s.kind for s in RESULT.surfaces}
    assert {"role_prompt", "few_shot", "tool_description"} <= kinds
    roles = {s.source for s in RESULT.surfaces if s.kind == "role_prompt"}
    assert {f"prompts/{name}.md" for name in lgate.df_r2_prompt_hashes(REPO)} <= roles
    gateway = {s.source for s in RESULT.surfaces if s.source.startswith("gateway:output_schema:")}
    assert len(gateway) == 9  # one output schema per model role


def test_lgate_exemptions_are_live_and_valid() -> None:
    assert RESULT.stale_exemptions == []
    assert RESULT.invalid_exemptions == []
    assert RESULT.passed


def test_every_role_prompt_hash_equals_the_df_r2_ledger_header() -> None:
    check = lgate.prompt_hash_check()
    assert check["all_equal"], [row for row in check["templates"] if not row["equal"]]
    assert {row["template"] for row in check["templates"]} == {
        "evolution",
        "functional_critic",
        "goal_compiler",
        "implementation",
        "meta_review",
        "ranker",
        "scene_planner",
        "search_query",
        "vision_critic",
    }


def test_the_evolution_prompt_is_the_post_a3_003_prompt() -> None:
    """DEC-9: the prompt that ran df-r2 is not the one that held the seeded defects' targets."""
    dec9 = lgate.load_config(REPO)["dec9"]
    now = lgate.df_r2_prompt_hashes(REPO)["evolution"]
    from scenelab.agents.prompts import load_prompt_template

    assert load_prompt_template("evolution").sha256 == now
    assert now != dec9["evolution_sha256_before_a3_003"]


def test_the_committed_report_is_current() -> None:
    """``reports/lgate_v1.json`` is rebuilt by ``scenelab lgate`` whenever a surface changes."""
    committed = json.loads((REPO / lgate.REPORT_PATH).read_text(encoding="utf-8"))
    assert committed == lgate.build_report(REPO), "stale report: run `scenelab lgate`"
    assert committed["verdict"] == "pass"


def test_every_motif_few_shot_and_exemplar_file_is_a_scanned_surface() -> None:
    """A motif default, few-shot or exemplar file outside the configured globs would go unscanned."""
    sources = {s.source for s in RESULT.surfaces}
    name = re.compile(r"motif|few_?shot|exemplar", re.IGNORECASE)
    missing = []
    for top in ("config", "catalogues", "prompts", "exemplars"):
        for path in sorted((REPO / top).rglob("*")) if (REPO / top).is_dir() else []:
            rel = path.relative_to(REPO).as_posix()
            config = lgate.CONFIG_PATH.as_posix()
            if path.is_file() and name.search(rel) and rel != config and rel not in sources:
                missing.append(rel)
    assert not missing, f"add these to config/lgate_v1.json surfaces: {missing}"


# --- the scanner on a synthetic repository --------------------------------------------------------- #
def _repo(
    tmp_path: Path, *, prompt: str, exemptions: list[dict[str, object]] | None = None
) -> Path:
    root = tmp_path / "repo"
    for rel in (
        "fixtures/defects",
        "fixtures/scenes",
        "config/visual_gate_v1.json",
    ):
        src = REPO / rel
        dst = root / rel
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    config = lgate.load_config(REPO)
    config["exemptions"] = exemptions or []
    (root / "config" / "lgate_v1.json").write_text(json.dumps(config), encoding="utf-8")
    (root / "prompts").mkdir()
    (root / "prompts" / "role.md").write_text(prompt, encoding="utf-8")
    lock = {"frozen_inputs": {"prompt_templates_sha256": {}}}
    (root / "benchmarks").mkdir()
    (root / "benchmarks" / "heldout_v1.lock.json").write_text(json.dumps(lock), encoding="utf-8")
    return root


def _hits(root: Path) -> list[lgate.Hit]:
    return lgate.scan(root, gateway=False).hits


def test_a_clean_prompt_has_no_hit(tmp_path: Path) -> None:
    text = "Rate each frame 1-5. Write UTF-8 text. Frame chase@t20 of manifest8, schema v1.2.3."
    assert _hits(_repo(tmp_path, prompt=text)) == []


@pytest.mark.parametrize(
    ("text", "constant"),
    [
        ("End the route at z = 21.0.", "motion_short_route/robot/waypoints/1/z=canonical"),
        (
            "Set the entry proxy to 800.",
            "lighting_no_entry/lighting/entry_proxy_intensity=canonical",
        ),
        ("Keep 5 cm of clearance.", "gate.min_envelope_clearance_m.target"),
        ("Aim with yaw about 184-186.", "camera_framed_out/cameras/2/pose/yaw_deg=canonical"),
        ("A pitch of -6 crops it.", "camera_framed_out/cameras/2/pose/pitch_deg=defect"),
        ("Near over mid must reach 1.5.", "V/luminance/near_mid_min"),
        ("Budget 10,000 bytes and 18 m.", "geometry_short_pipe/pipe/centreline/1/z=defect"),
    ],
)
def test_a_planted_constant_in_a_role_prompt_is_caught(
    tmp_path: Path, text: str, constant: str
) -> None:
    hits = _hits(_repo(tmp_path, prompt=text))
    assert constant in {h.constant for h in hits}
    assert all(h.exemption is None for h in hits)


def test_planted_constants_on_every_other_kind_of_surface_are_caught(tmp_path: Path) -> None:
    root = _repo(tmp_path, prompt='Example:\n```json\n{"z": 20.5}\n```\n')
    (root / "prompts" / "few_shot").mkdir()
    (root / "prompts" / "few_shot" / "repair.json").write_text('{"end_z": 21}', encoding="utf-8")
    (root / "config" / "motifs").mkdir()
    (root / "config" / "motifs" / "row.json").write_text('{"length_m": 20.0}', encoding="utf-8")
    (root / "prompts" / "tools").mkdir()
    (root / "prompts" / "tools" / "move_camera.json").write_text(
        '{"description": "pitch about 8 down"}', encoding="utf-8"
    )
    (root / "exemplars").mkdir()
    (root / "exemplars" / "e1.json").write_text('{"intensity": 800}', encoding="utf-8")
    result = lgate.scan(root, gateway=False)
    caught = {(s.kind, s.source) for s in result.surfaces if result.violations(s.source)}
    assert caught == {
        ("role_prompt", "prompts/role.md"),
        ("few_shot", "prompts/role.md#fence-1"),
        ("few_shot", "prompts/few_shot/repair.json"),
        ("motif_default", "config/motifs/row.json"),
        ("tool_description", "prompts/tools/move_camera.json"),
        ("exemplar", "exemplars/e1.json"),
    }
    assert not result.passed


def test_a_match_exemption_covers_only_the_hits_inside_its_text(tmp_path: Path) -> None:
    rule = {
        "id": "count",
        "surface": "prompts/role.md",
        "family": "pipe_v1",
        "scope": "match",
        "match": "Write 2-8 terms",
        "category": "unrelated_quantity",
        "reason": "a word count",
    }
    root = _repo(tmp_path, prompt="Write 2-8 terms. Tilt the camera 8 degrees.", exemptions=[rule])
    result = lgate.scan(root, gateway=False)
    assert [h.exemption for h in result.hits] == ["count", None]
    assert not result.passed


def test_a_stale_exemption_fails_the_gate(tmp_path: Path) -> None:
    rule = {
        "id": "gone",
        "surface": "prompts/role.md",
        "family": "pipe_v1",
        "scope": "match",
        "match": "nothing here",
        "category": "unrelated_quantity",
        "reason": "stale",
    }
    result = lgate.scan(_repo(tmp_path, prompt="Clean text.", exemptions=[rule]), gateway=False)
    assert result.stale_exemptions == ["gone"]
    assert not result.passed


def test_a_surface_exemption_is_refused_off_a_pinned_stage2_prompt(tmp_path: Path) -> None:
    """A whole-surface exemption cannot cover a stage 3 prompt or a stage 3 family."""
    rule = {
        "id": "blanket",
        "surface": "prompts/role.md",
        "family": "pipe_v1",
        "scope": "surface",
        "category": "stage2_pinned_planner_defaults",
        "reason": "would hide everything",
    }
    root = _repo(tmp_path, prompt="Route ends at 21.", exemptions=[rule])
    result = lgate.scan(root, gateway=False)
    assert any("not a prompt pinned by" in m for m in result.invalid_exemptions)
    assert not result.passed

    config = json.loads((root / "config" / "lgate_v1.json").read_text(encoding="utf-8"))
    config["families"]["pipe_v1"]["stage2_family"] = False
    (root / "config" / "lgate_v1.json").write_text(json.dumps(config), encoding="utf-8")
    result = lgate.scan(root, gateway=False)
    assert any("only allowed for a stage 2 family" in m for m in result.invalid_exemptions)


def test_the_prompt_hash_check_reports_a_changed_prompt(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "prompts").mkdir(parents=True)
    ledger = root / lgate.DF_R2_LEDGER
    ledger.parent.mkdir(parents=True)
    header = {"type": "header", "frozen": {"prompt_templates_sha256": {"evolution": "0" * 64}}}
    ledger.write_text(json.dumps(header) + "\n", encoding="utf-8")
    (root / "prompts" / "evolution.md").write_text("edited\n", encoding="utf-8")
    (root / "prompts" / "new_role.md").write_text("stage 3\n", encoding="utf-8")
    check = lgate.prompt_hash_check(root)
    assert not check["all_equal"]
    assert check["not_in_df_r2_header"] == ["new_role"]


def test_a_family_catalogue_is_scanned_against_its_own_family_only(tmp_path: Path) -> None:
    root = _repo(tmp_path, prompt="Clean text.")
    (root / "fixtures" / "v2" / "catalogues").mkdir(parents=True)
    pipe = {"family": "pipe_v1", "default_intensity": 800}
    flat = {"family": "apartment_v1", "default_intensity": 800}
    (root / "fixtures" / "v2" / "catalogues" / "pipe.json").write_text(json.dumps(pipe))
    (root / "fixtures" / "v2" / "catalogues" / "flat.json").write_text(json.dumps(flat))
    result = lgate.scan(root, gateway=False)
    by_source = {s.source: s.family for s in result.surfaces if s.kind == "motif_default"}
    assert by_source == {
        "fixtures/v2/catalogues/flat.json": "apartment_v1",
        "fixtures/v2/catalogues/pipe.json": "pipe_v1",
    }
    assert {h.surface for h in result.violations()} == {"fixtures/v2/catalogues/pipe.json"}
