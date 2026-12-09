"""S3-B35: the held-out dry run's references and its table, offline (no Unity).

The dry run names one reference per robot (07 row S3-B35): each must exist, validate, cite its catalogue's hash and carry
the robot it stands for; seed 66's inputs for each swap the controller. A root with no run is reported as not run, never
as a result.
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import make_episode_inputs_v2
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec

REPO = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(REPO / "scripts" / "stage3_heldout_dry_run.py"))


def test_one_reference_per_robot_each_consistent_with_its_catalogue() -> None:
    robots = set()
    for name, ref in SCRIPT["REFERENCES"].items():
        spec = SceneSpec.model_validate_json((REPO / ref["spec"]).read_bytes())
        GoalSpec.model_validate_json((REPO / ref["goal"]).read_bytes())
        catalogue = Catalogue.model_validate_json((REPO / ref["catalogue"]).read_bytes())
        assert spec.template_ref.catalogue_sha256 == catalogue.sha256(), name
        prefabs = {r.prefab_id for r in spec.robots.values()}
        assert len(prefabs) == 1, name
        robots |= prefabs
        inputs = make_episode_inputs_v2(spec, 66, dm1a_promoted=True)
        assert inputs.controller == "swapped" and inputs.heldout_camera
    assert robots == {"jackal_ab_v1", "humanoid_kin_v1"}


def test_a_root_with_no_run_is_reported_as_not_run(tmp_path: Path) -> None:
    out = tmp_path / "artifact"
    result = SCRIPT["table"](REPO, tmp_path / "runs", out)
    assert {r["error"] for r in result["references"].values()} == {"not run"}
    written = json.loads((out / "heldout_dry_run.json").read_text(encoding="utf-8"))
    assert written["heldout_config_sha256"] == result["heldout_config_sha256"]
