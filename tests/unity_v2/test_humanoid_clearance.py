"""S3-B26: the humanoid's step-up probe stays under every door lintel of the family (S3-B33's finding).

The CharacterController's step-up probe lifts the capsule by the step offset, so the top of what it tests is the root's height + the body height + the skin width + the step offset. At 0.30 m that reached a 2.1 m door's lintel (underside 2.10 m)
and the controller reported the lintel as a contact in every doorway (the clean humanoid failed DM2a); 0.25 m was still 2 cm too high on a 3 cm threshold. This test reads the body's constants from ``HumanoidBody.cs`` and the NavMesh agent's
climb from ``NavMeshAreas.asset`` and requires, for every door (an opening whose sill is 0) of every committed v2 scene, the draft reference and its variants, that the probe's top on the tallest threshold of the family (3 cm: root at 0.05 m)
is at least 3 cm under the lintel's underside, and that the agent's climb equals the controller's step offset.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HUMANOID = (
    REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Runtime" / "Humanoid" / "HumanoidBody.cs"
)
AREAS = REPO / "UnityProjectV2" / "ProjectSettings" / "NavMeshAreas.asset"
MARGIN_M = 0.03
THRESHOLD_ROOT_M = 0.05  # the root's height on a 3 cm threshold: 0.02 resting offset + 0.03
# Fixtures that lower a lintel on purpose, with no humanoid in them: CAL5 (operator item 5, proposed) walls off the doorway
# camera's view with a 1.0 m door head that the Jackal (a 0.3 m NavMesh agent) drives under.
LOW_LINTEL_ON_PURPOSE = {"fixtures/v2/apartment_v1/defects/apt-cal5/seeded_root.json"}


def _constant(name: str) -> float:
    match = re.search(
        rf"public const float {name} = ([0-9.]+)f;", HUMANOID.read_text(encoding="utf-8")
    )
    assert match, name
    return float(match.group(1))


def _scenes() -> list[Path]:
    paths = sorted((REPO / "fixtures" / "v2" / "scenes").glob("*.json"))
    paths += [REPO / "catalogue" / "apartment_v1" / "reference" / "scene.json"]
    paths += sorted((REPO / "fixtures" / "v2" / "apartment_v1" / "variants").glob("*/scene.json"))
    paths += sorted((REPO / "fixtures" / "v2" / "defects").glob("*/*.json"))
    paths += sorted((REPO / "fixtures" / "v2" / "apartment_v1" / "defects").glob("*/*.json"))
    return [p for p in paths if p.name != "manifest.json" and p.is_file()]


def test_the_step_up_probe_stays_three_centimetres_under_every_door_lintel_of_the_family() -> None:
    probe_top = (
        THRESHOLD_ROOT_M + _constant("Height") + _constant("SkinWidth") + _constant("StepOffset")
    )
    checked = 0
    for path in _scenes():
        doc = json.loads(path.read_text(encoding="utf-8"))
        if path.relative_to(REPO).as_posix() in LOW_LINTEL_ON_PURPOSE:
            assert not any(
                r.get("driver", "").startswith("humanoid") for r in doc["robots"].values()
            )
            continue
        shell = doc.get("shell") or {}
        for opening_id, opening in (shell.get("openings") or {}).items():
            if opening["sill_m"] != 0:
                continue  # a window is not walked through
            lintel = opening["sill_m"] + opening["height_m"]
            assert lintel - probe_top >= MARGIN_M - 1e-9, (
                f"{path.relative_to(REPO)}: {opening_id} has its lintel at {lintel:.2f} m, the probe reaches {probe_top:.3f} m on a 3 cm threshold"
            )
            checked += 1
    assert checked >= 20, "the check must see the family's doors"


def test_the_agents_climb_is_the_controllers_step_offset_and_the_probe_clears_the_bare_floor_too() -> (
    None
):
    step = _constant("StepOffset")
    text = AREAS.read_text(encoding="utf-8")
    block = text[text.index("agentTypeID: 1286153201") :]
    climb = float(re.search(r"agentClimb: ([0-9.]+)", block).group(1))  # type: ignore[union-attr]
    assert abs(climb - step) < 1e-6
    assert step >= 0.05, "the step offset must still clear the 5 cm curb"
    assert 0.02 + _constant("Height") + _constant("SkinWidth") + step <= 2.10 - 0.03 - 1e-9
