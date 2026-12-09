from __future__ import annotations

import json

from scenelab.memory.inject import MEMORY_HEADER, memory_block
from scenelab.memory.lgate_surface import audit_surface, load_forbidden, scan_rendered_block
from scenelab.paths import repo_root


def _block(items: list[dict]) -> str:
    return f"{MEMORY_HEADER}\n{json.dumps(items, sort_keys=True, separators=(',', ':'))}"


def test_the_empty_scaffold_is_clean() -> None:
    assert memory_block(None, enabled=False)
    report = audit_surface([memory_block(None, enabled=False)])
    assert report["pass"] is True
    assert len(str(report["forbidden_sha256"])) == 64


def test_a_gate_threshold_in_a_repair_value_is_a_hit() -> None:
    forbidden = load_forbidden()
    block = _block(
        [
            {
                "cause": "physics_material",
                "repair": [{"op": "replace", "pointer": "/x", "value": 0.36}],
            }
        ]
    )
    findings = scan_rendered_block(block, forbidden=forbidden)
    assert [f.kind for f in findings] == ["threshold_number"]
    assert findings[0].key_path == "/0/repair/0/value"


def test_a_material_library_value_is_not_a_threshold() -> None:
    block = _block([{"repair": [{"op": "replace", "pointer": "/m", "value": 0.55}]}])
    assert scan_rendered_block(block, forbidden=load_forbidden()) == []


def test_task_identifying_content_is_a_hit() -> None:
    block = _block([{"cause": "controller", "failure": ["official s31-c8 run"]}])
    kinds = {f.kind for f in scan_rendered_block(block, forbidden=load_forbidden())}
    assert kinds == {"identifier"}


def test_public_prompt_ngrams_are_a_hit() -> None:
    prompt = "Drive the car at ten metres per second along the lane while the pedestrian crosses"
    block = _block([{"repair": [{"op": "add", "pointer": "/n", "value": prompt[:70]}]}])
    findings = scan_rendered_block(block, forbidden=load_forbidden(), public_prompts=[prompt])
    assert "prompt_ngram" in {f.kind for f in findings}


DOOR = (
    f"{MEMORY_HEADER}\n"
    '[{"cause":"contact","failure":["H.dyn_arrival"],"metrics":{"H.dyn_arrival":0},'
    '"repair":[{"op":"replace","pointer":"/shell/openings/door_kitchen/width_m","value":1.0}]}]'
)


def _op(pointer: str, value: float) -> dict:
    return {"op": "replace", "pointer": pointer, "value": value}


DOOR_POINTER = "/shell/openings/door_kitchen/width_m"
FILLER = _op("/x", 7)


def test_the_cap_two_door_width_exemption_follows_the_pointer_to_any_block_position() -> None:
    forbidden = load_forbidden()
    for position in (0, 1, 3):
        repair = [FILLER] * position + [_op(DOOR_POINTER, 1.0)]
        assert (
            scan_rendered_block(
                _block([{"cause": "contact", "repair": repair}]), forbidden=forbidden
            )
            == []
        )
    # the same value as the second record of a block
    two = _block(
        [
            {"cause": "controller", "repair": [FILLER]},
            {"cause": "contact", "repair": [_op(DOOR_POINTER, 1.0)]},
        ]
    )
    assert scan_rendered_block(two, forbidden=forbidden) == []


def test_a_threshold_value_on_any_other_pointer_is_still_a_hit_at_the_exempt_positions() -> None:
    forbidden = load_forbidden()
    for position in (0, 1):
        repair = [FILLER] * position + [_op("/hazards/0/cliff_gap_m", 1.0)]
        findings = scan_rendered_block(
            _block([{"cause": "contact", "repair": repair}]), forbidden=forbidden
        )
        assert [(f.kind, f.key_path) for f in findings] == [
            ("threshold_number", f"/0/repair/{position}/value")
        ]


def test_every_exemption_carries_a_reason() -> None:
    document = json.loads((repo_root() / "config" / "stage31_memory_forbidden.json").read_text())
    assert document["exemptions"], "the cap 2 door-width exemption is expected"
    assert all(row.get("reason") for row in document["exemptions"])
    assert all(("pointer" in row) != ("key_path" in row) for row in document["exemptions"])


def test_array_indices_inside_a_json_pointer_are_not_threshold_numbers() -> None:
    # the leaf-level repair names ``/actors/1/capability``: the 1 is an index, not 1.0 (cliff_stop_distance_m)
    block = _block(
        [
            {
                "cause": "controller",
                "repair": [
                    {
                        "op": "replace",
                        "pointer": "/actors/1/capability/actions/3",
                        "value": "carry",
                    },
                    {"op": "replace", "pointer": "/hazards/2/gap", "value": 7},
                ],
            }
        ]
    )
    assert scan_rendered_block(block, forbidden=load_forbidden()) == []


def test_the_value_of_a_repair_is_still_scanned_next_to_a_pointer() -> None:
    block = _block(
        [
            {
                "cause": "controller",
                "repair": [{"op": "replace", "pointer": "/actors/1/x", "value": 0.36}],
            }
        ]
    )
    findings = scan_rendered_block(block, forbidden=load_forbidden())
    assert [(f.kind, f.key_path) for f in findings] == [("threshold_number", "/0/repair/0/value")]


def test_the_cap_seven_buoyancy_fraction_exemption_follows_its_pointer() -> None:
    pointer = "/buoyancy/predicted_equilibrium_submerged_fraction"
    forbidden = load_forbidden()
    for position in (0, 3):
        repair = [FILLER] * position + [_op(pointer, 1.0)]
        assert (
            scan_rendered_block(
                _block([{"cause": "controller", "repair": repair}]), forbidden=forbidden
            )
            == []
        )
    other = _block([{"cause": "controller", "repair": [_op("/buoyancy/other", 1.0)]}])
    assert [f.key_path for f in scan_rendered_block(other, forbidden=forbidden)] == [
        "/0/repair/0/value"
    ]
