"""The Jackal's speed cap is one number in three places (the spec-apply audit, 22 Oct).

The validator refuses a spec above a prefab's controller cap (``SPEED_CAP_OF_PREFAB``, bounds step 5), Unity's follower caps
the speed at ``JackalBody.MaxSpeedMS`` (``JackalDriver``), and L-sim simulates the same cap (``KINEMATICS``, frozen in
lint_suite_v1, so it keeps its own literal). This test requires the three to agree, and every committed spec to respect the cap.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.scene import DRIVERS_OF_PREFAB, SPEED_CAP_OF_PREFAB
from scenelab.eval_v2.lsim import KINEMATICS

REPO = Path(__file__).resolve().parents[2]
JACKAL = REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Runtime" / "Jackal" / "JackalBody.cs"


def test_the_validator_unity_and_lsim_share_one_jackal_speed_cap() -> None:
    match = re.search(
        r"public const float MaxSpeedMS = ([0-9.]+)f;", JACKAL.read_text(encoding="utf-8")
    )
    assert match, "JackalBody.MaxSpeedMS not found"
    unity = float(match.group(1))
    assert SPEED_CAP_OF_PREFAB["jackal_ab_v1"] == unity
    assert KINEMATICS["jackal_ab_v1"].speed_cap_m_s == unity
    # the humanoid's driver plays the spec's speed unclamped, so L-sim (frozen) keeps no cap for it either
    assert KINEMATICS["humanoid_kin_v1"].speed_cap_m_s is None
    assert set(SPEED_CAP_OF_PREFAB) <= set(DRIVERS_OF_PREFAB)


def test_the_humanoids_cap_is_its_run_clip_and_its_walk_clip_the_lints() -> None:
    """DEC-51 (23 Oct): the humanoid's cap is A02's run clip threshold, the lint's walk clip its walk threshold, both
    as the T8 record read them from Starter Assets' "Idle Walk Run Blend"; the schema's bound is the fastest cap."""
    from scenelab.contracts.v2.scene import MAX_SPEED_M_S, RobotSpec
    from scenelab.eval_v2.lint import TEMPLATE

    record = (REPO / "docs/stage3/assets/t8_starter_assets_licence_record.md").read_text(
        encoding="utf-8"
    )
    walk = re.search(r"`Locomotion--Walk_N` ([0-9.]+)", record)
    run = re.search(r"`Locomotion--Run_N` ([0-9.]+)", record)
    assert walk and run, "the T8 record's blend thresholds"
    assert SPEED_CAP_OF_PREFAB["humanoid_kin_v1"] == float(run.group(1))
    assert TEMPLATE["humanoid_kin_v1"]["walk_clip_m_s"] == float(walk.group(1))
    assert max(SPEED_CAP_OF_PREFAB.values()) == MAX_SPEED_M_S
    assert RobotSpec.model_json_schema()["properties"]["max_speed_m_s"]["maximum"] == MAX_SPEED_M_S


def _robots(doc: Any, where: str) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    if isinstance(doc, dict):
        if "prefab_id" in doc and "max_speed_m_s" in doc:
            out.append((where, doc))
        for key, value in doc.items():
            out += _robots(value, f"{where}/{key}")
    elif isinstance(doc, list):
        for i, value in enumerate(doc):
            out += _robots(value, f"{where}/{i}")
    return out


def test_no_committed_spec_asks_a_robot_for_more_than_its_controller_cap() -> None:
    checked = 0
    for root in ("fixtures", "catalogue"):
        for path in sorted((REPO / root).rglob("*.json")):
            for where, robot in _robots(json.loads(path.read_text(encoding="utf-8")), ""):
                cap = SPEED_CAP_OF_PREFAB.get(robot["prefab_id"])
                if cap is not None:
                    assert robot["max_speed_m_s"] <= cap, f"{path.relative_to(REPO)}{where}"
                    checked += 1
    assert checked >= 50, "the check must see the families' Jackal specs"
