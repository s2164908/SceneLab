"""A single-collider rigid body is built at the declared collider's size (lane C, 29 Oct)."""

from __future__ import annotations

from scenelab.verify_v3.physical import _collider_size_failures

SCENE = {
    "actors": [{"actor_id": "car", "actor_kind": "car"}],
    "bodies": [
        {
            "body_id": "pedestrian",
            "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}],
        },
        {"body_id": "car", "colliders": [{"kind": "box", "size_m": [1.8, 1.4, 4.2]}]},
        {
            "body_id": "pipe",
            "colliders": [
                {
                    "kind": "capsule",
                    "axis": "z",
                    "length_m": 2.0,
                    "radius_m": 0.06,
                    "size_m": [0.12, 0.12, 2.0],
                }
            ],
        },
        {"body_id": "humanoid", "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}]},
    ],
}


def _built() -> dict[str, dict]:
    return {
        "pedestrian": {
            "collider_type": "CapsuleCollider",
            "collider_axis": "y",
            "collider_length_m": 1.75,
            "collider_radius_m": 0.225,
            "articulation_links": 0,
        },
        "car": {
            "collider_type": "BoxCollider",
            "collider_size_m": [1.8, 1.0, 4.2],
            "articulation_links": 0,
        },
        "pipe": {
            "collider_type": "CapsuleCollider",
            "collider_axis": "x",
            "collider_length_m": 2.0,
            "collider_radius_m": 0.06,
            "articulation_links": 0,
        },
        "humanoid": {
            "collider_type": "CapsuleCollider",
            "collider_length_m": 0.34,
            "articulation_links": 15,
        },
    }


def test_the_declared_sizes_pass_and_the_wheeled_height_and_a_lying_axis_are_exempt() -> None:
    assert _collider_size_failures(SCENE, _built()) == []


def test_the_double_length_pedestrian_fails() -> None:
    built = _built()
    built["pedestrian"]["collider_length_m"] = 3.5
    assert _collider_size_failures(SCENE, built) == [
        "collider_size:pedestrian.collider_length_m:3.5!=1.75"
    ]


def test_radius_axis_and_kind_fail() -> None:
    built = _built()
    built["pedestrian"]["collider_radius_m"] = 0.3
    built["pedestrian"]["collider_axis"] = "x"
    failures = _collider_size_failures(SCENE, built)
    assert "collider_axis:pedestrian:x!=y" in failures
    assert any(f.startswith("collider_size:pedestrian.collider_radius_m") for f in failures)
    built = _built()
    built["pedestrian"]["collider_type"] = "BoxCollider"
    assert _collider_size_failures(SCENE, built) == [
        "collider_kind:pedestrian:BoxCollider!=CapsuleCollider"
    ]


def test_a_car_footprint_still_has_to_match() -> None:
    built = _built()
    built["car"]["collider_size_m"] = [1.8, 1.0, 5.0]
    assert _collider_size_failures(SCENE, built) == ["collider_size:car.size_m[2]:5.0!=4.2"]
    built["car"]["collider_size_m"] = None
    assert _collider_size_failures(SCENE, built) == ["collider_size:car:missing"]


def test_a_manifest_without_the_size_keys_fails_closed() -> None:
    built = _built()
    del built["pedestrian"]["collider_length_m"]
    assert _collider_size_failures(SCENE, built) == [
        "collider_size:pedestrian.collider_length_m:None!=1.75"
    ]


def test_an_articulated_or_absent_body_is_not_compared() -> None:
    built = _built()
    del built["pedestrian"]
    assert _collider_size_failures(SCENE, built) == []
