"""What S* and S*-struct are told once, up front (03 §6.2): the facts MA's roles get, so that the cells differ in
context separation, not in information. Shared by the dev runs (``scripts/stage3_dev_run.py``) and the campaign's
single-agent runner (``runs_v2.campaign_runners``)."""

from __future__ import annotations

from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import WRITE_MAPS, pointer_allowlist


def catalogue_view(catalogue: Catalogue) -> dict[str, Any]:
    """The catalogue as MA's planners see it (``MARoles.roots``)."""
    return {
        "assets": {
            k: {"size_m": a.size_m.model_dump(), "material_variants": a.material_variants}
            for k, a in catalogue.assets.items()
        },
        "physics_materials": sorted(catalogue.physics_materials),
        "tiles": catalogue.tiles,
        "catalogue_sha256": catalogue.sha256(),
    }


def pinned_facts(
    prompt: str, goal: GoalSpec, catalogue: Catalogue, caps: dict[str, Any]
) -> dict[str, Any]:
    """The task and GoalSpec every role gets, the planners' catalogue view, the allowlist evolution gets, SceneSpec
    v2's schema (planners and evolution, ``ma_roles.SCENE_SCHEMA``), and the caps."""
    return {
        "task": prompt,
        "goal_spec": goal.model_dump(mode="json"),
        "catalogue": catalogue_view(catalogue),
        "caps": caps,
        "pointer_allowlist": pointer_allowlist(WRITE_MAPS["all"].roles["all"]),
        "scene_schema": SceneSpec.model_json_schema(),
    }
