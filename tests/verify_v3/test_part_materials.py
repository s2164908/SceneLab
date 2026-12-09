"""DEC-80 cap 1: each contacting part carries, as built, its declared material; the ball's CCD is on."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3 import physical
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.closure import failed_predicate, load_task
from scenelab.verify_v3.mutations import Bundle, Case, baseline, edit_jsonl, manifest_body, run_case
from scenelab.verify_v3.physical import built_matches_declared, contact_part_material_failures

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")

SCENE = {
    "capability": 1,
    "materials": {
        "pvc": {
            "bounciness": 0.55,
            "dynamic_friction": 0.4,
            "static_friction": 0.5,
            "bounce_combine": "average",
            "friction_combine": "average",
        },
        "concrete": {
            "bounciness": 0.0,
            "dynamic_friction": 0.7,
            "static_friction": 0.8,
            "bounce_combine": "average",
            "friction_combine": "average",
        },
    },
    "part_materials": [{"body_id": "pvc_ball_v1", "part_id": "ball", "material_id": "pvc"}],
}


def _part(part_id: str, material: str, index: int = 0, collider_type: str = "BoxCollider") -> dict:
    """One row of the build manifest's per-collider ``parts`` list (lane A's record plus DEC-80)."""
    return {
        "actor_id": "x",
        "part_id": part_id,
        "part_attributed": True,
        "collider_index": index,
        "collider_path": ".",
        "collider_type": collider_type,
        "provides_contacts": True,
        "material_id": material,
        "physic_material": dict(SCENE["materials"][material]),
    }


def _manifest() -> dict:
    return {
        "bodies": [
            {"id": "pvc_ball_v1", "parts": [_part("ball", "pvc")]},
            {"id": "ground", "parts": [_part("pad", "concrete")]},
        ]
    }


SIDES = {("pvc_ball_v1", "ball", "pvc"), ("ground", "pad", "concrete")}


def test_a_faithful_build_passes() -> None:
    assert contact_part_material_failures(SCENE, _manifest(), SIDES) == ([], [])


def test_a_contact_label_that_differs_from_the_declared_part_material_fails() -> None:
    sides = {("pvc_ball_v1", "ball", "concrete"), ("ground", "pad", "concrete")}
    failures, _ = contact_part_material_failures(SCENE, _manifest(), sides)
    assert any(item.startswith("contact_material:pvc_ball_v1/ball") for item in failures)


def test_a_collider_built_with_another_material_than_declared_fails() -> None:
    manifest = _manifest()
    manifest["bodies"][0]["parts"][0]["material_id"] = "concrete"
    failures, _ = contact_part_material_failures(SCENE, manifest, SIDES)
    assert any(item.startswith("built_part_material:pvc_ball_v1/ball") for item in failures)


def test_a_physic_material_that_differs_from_the_declared_table_fails() -> None:
    manifest = _manifest()
    manifest["bodies"][0]["parts"][0]["physic_material"]["bounciness"] = 0.9
    failures, _ = contact_part_material_failures(SCENE, manifest, SIDES)
    assert failures == ["part_physic_material:pvc_ball_v1/ball#0.bounciness"]


def test_a_missing_physic_material_fails() -> None:
    manifest = _manifest()
    del manifest["bodies"][1]["parts"][0]["physic_material"]
    failures, _ = contact_part_material_failures(SCENE, manifest, SIDES)
    assert failures == ["part_physic_material_missing:ground/pad#0"]


def test_a_contact_on_a_part_the_build_does_not_list_fails() -> None:
    sides = SIDES | {("pvc_ball_v1", "ghost", "pvc")}
    failures, _ = contact_part_material_failures(SCENE, _manifest(), sides)
    assert failures == ["part_not_built:pvc_ball_v1/ghost"]


def test_a_manifest_without_the_export_is_reported_until_rc0(monkeypatch) -> None:
    assert contact_part_material_failures(SCENE, {"bodies": []}, SIDES) == (
        [],
        ["parts_as_built_missing"],
    )
    monkeypatch.setattr(physical, "REQUIRE_PART_MATERIALS", True)
    failures, _ = contact_part_material_failures(SCENE, {"bodies": []}, SIDES)
    assert failures == ["parts_as_built_missing"]


def test_two_colliders_of_one_part_are_keyed_by_their_collider_index() -> None:
    manifest = _manifest()
    second = _part("ball", "pvc", index=3)
    second["physic_material"]["dynamic_friction"] = 0.9
    manifest["bodies"][0]["parts"].append(second)
    failures, _ = contact_part_material_failures(SCENE, manifest, SIDES)
    assert failures == ["part_physic_material:pvc_ball_v1/ball#3.dynamic_friction"]


def test_a_wheel_collider_row_is_not_read_as_a_physical_material() -> None:
    manifest = _manifest()
    wheel = _part("wheel_rf", "pvc", index=4, collider_type="WheelCollider")
    wheel["material_id"] = "rubber"
    del wheel["physic_material"]
    manifest["bodies"].append({"id": "jackal", "parts": [wheel]})
    sides = SIDES | {("jackal", "wheel_rf", "rubber")}
    failures, _ = contact_part_material_failures(SCENE, manifest, sides)
    assert failures == ["part_not_built:jackal/wheel_rf"]


def test_a_manifest_with_only_the_geometry_rows_is_reported_until_rc0() -> None:
    geometry_only = {
        "bodies": [
            {"id": "pvc_ball_v1", "parts": [{"part_id": "ball", "collider_type": "SphereCollider"}]}
        ]
    }
    assert contact_part_material_failures(SCENE, geometry_only, SIDES) == (
        [],
        ["parts_as_built_missing"],
    )


def test_the_overlap_reader_still_fails_closed_on_an_unattributed_collider() -> None:
    from scenelab.verify_v3.overlap import manifest_parts

    row = {
        "part_id": "Cube",
        "part_attributed": False,
        "collider_type": "BoxCollider",
        "size_m": [1.0, 1.0, 1.0],
        "offset_m": [0.0, 0.0, 0.0],
        "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
    }
    _, failures = manifest_parts({"bodies": [{"id": "car", "parts": [row]}]}, "car")
    assert failures == ["collider_without_part_id:car"]
    attributed = dict(row, part_attributed=True)
    shapes, failures = manifest_parts({"bodies": [{"id": "car", "parts": [attributed]}]}, "car")
    assert not failures and len(shapes) == 1


def _declared_scene(detection: str) -> dict:
    return {
        "capability": 1,
        "materials": {},
        "part_collisions": [
            {
                "body_id": "pvc_ball_v1",
                "detection": detection,
                "material_id": "pvc",
                "part_id": "ball",
                "provides_contacts": True,
            }
        ],
    }


@pytest.mark.parametrize("detection", ["Discrete", "Continuous", "ContinuousSpeculative"])
def test_a_ball_declared_and_built_without_continuous_dynamic_ccd_fails(detection: str) -> None:
    manifest = {
        "bodies": [
            {
                "id": "pvc_ball_v1",
                "collision_detection": detection,
                "provides_contacts": True,
                "material_id": "pvc",
            }
        ],
        "materials": {"materials": []},
    }
    failures, _ = built_matches_declared(_declared_scene(detection), manifest)
    assert f"ball_ccd_not_ContinuousDynamic:pvc_ball_v1:{detection}" in failures


def test_a_ball_built_continuous_dynamic_passes_the_ccd_rule() -> None:
    manifest = {
        "bodies": [
            {
                "id": "pvc_ball_v1",
                "collision_detection": "ContinuousDynamic",
                "provides_contacts": True,
                "material_id": "pvc",
            }
        ],
        "materials": {"materials": []},
    }
    failures, _ = built_matches_declared(_declared_scene("ContinuousDynamic"), manifest)
    assert not [item for item in failures if item.startswith("ball_ccd")]


# ----------------------------------------------------------- on a real retained bundle

ARTIFACT = repo_root() / "artifacts" / "stage31-cap1-release-seed11-r1"


def _export_parts(bundle: Bundle) -> None:
    """The per-collider rows a current build writes, derived faithfully from the contact stream."""
    seen: dict[tuple[str, str], str] = {}
    for line in bundle.path("contacts.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("type") != "contact":
            continue
        for side in ("a", "b"):
            seen[(row[f"actor_{side}"], row[f"part_{side}"])] = row[f"material_{side}"]
    for body in bundle.manifest["bodies"]:
        rows = []
        for index, ((actor, part), label) in enumerate(sorted(seen.items())):
            if actor != body["id"]:
                continue
            row = _part(part, label, index)
            row["physic_material"] = dict(bundle.scene["materials"][label])
            rows.append(row)
        body["parts"] = rows


def _skip_without_artifact() -> Path:
    if not (ARTIFACT / "job.json").is_file():
        pytest.skip("retained artifact cap1-release-seed11-r1 is not in this checkout")
    return ARTIFACT


def _run(mutate) -> object:
    source = _skip_without_artifact()
    task = load_task("s31-c1")

    def both(bundle: Bundle) -> None:
        _export_parts(bundle)
        mutate(bundle)

    return run_case(Case("t", 1, "t", both), source, task, verify_episode)


def test_the_retained_bundle_passes_with_a_faithful_part_export() -> None:
    verdict = _run(lambda bundle: None)
    assert verdict.passed, failed_predicate(verdict)


def test_a_ball_collider_with_the_wrong_physic_material_fails_contact_attribution() -> None:
    def mutate(bundle: Bundle) -> None:
        manifest_body(bundle, "pvc_ball_v1")["parts"][0]["physic_material"]["bounciness"] = 0.9

    verdict = _run(mutate)
    assert not verdict.passed
    assert verdict.predicates["contact_attribution"] is False


def test_a_contact_stream_that_relabels_the_ball_fails_contact_attribution() -> None:
    def mutate(bundle: Bundle) -> None:
        def edit(rows: list[dict]) -> None:
            for row in rows:
                if row.get("type") != "contact":
                    continue
                for side in ("a", "b"):
                    if row[f"actor_{side}"] == "pvc_ball_v1":
                        row[f"material_{side}"] = "steel"

        edit_jsonl(bundle, "contacts.jsonl", edit)

    verdict = _run(mutate)
    assert not verdict.passed
    assert verdict.predicates["contact_attribution"] is False


def test_a_scene_that_declares_and_builds_the_ball_discrete_fails() -> None:
    def mutate(bundle: Bundle) -> None:
        for row in bundle.scene["part_collisions"]:
            if row["body_id"] == "pvc_ball_v1":
                row["detection"] = "Discrete"
        manifest_body(bundle, "pvc_ball_v1")["collision_detection"] = "Discrete"

    verdict = _run(mutate)
    assert not verdict.passed
    assert verdict.predicates["built_matches_declared"] is False


def test_the_retained_bundle_unchanged_still_passes_without_the_export() -> None:
    source = _skip_without_artifact()
    verdict = baseline(source, load_task("s31-c1"), verify_episode)
    assert verdict.passed, failed_predicate(verdict)


# ------------------------------------------------- cap 7: the submerged-fraction tolerance (DEC-80)

CAP7 = repo_root() / "artifacts" / "stage31-cap7-seed11-int21"


def _cap7_verdict(tolerance: float | None):
    from dataclasses import replace

    if not (CAP7 / "job.json").is_file():
        pytest.skip("retained artifact cap7-seed11-int21 is not in this checkout")
    task = load_task("s31-c7")
    if tolerance is not None:
        truth = json.loads(json.dumps(task.truth))
        truth["tolerances"]["submerged_fraction"] = tolerance
        task = replace(task, truth=truth)
    return baseline(CAP7, task, verify_episode)


def test_the_counted_forced_entry_passes_with_the_truth_tolerance_of_one_percent() -> None:
    verdict = _cap7_verdict(None)
    # This retained bundle (int 21) logged the shared default envelope (a_cal 5, t_lat 0.1). Since S-JACKAL froze the
    # Jackal's own envelope its safety rows no longer match it, which is the only failure until lane C's cap 7 re-count
    # on the new build; the forced-entry predicates this test is about are unaffected.
    failed = sorted(key for key, value in verdict.predicates.items() if value is False)
    assert failed == ["controller_uses_frozen_envelope"], failed
    gap = abs(
        verdict.metrics["forced_entry_observed_submerged_fraction"]
        - verdict.metrics["forced_entry_predicted_submerged_fraction"]
    )
    assert gap <= 0.01


def test_a_tighter_truth_tolerance_than_the_measured_gap_fails_the_forced_entry() -> None:
    verdict = _cap7_verdict(0.001)
    assert not verdict.passed
    assert verdict.predicates["forced_entry_buoyancy_predicted"] is False
