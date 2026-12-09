"""S3-B08 acceptance: SceneSpec v2 / GoalSpec v2 round-trip (``test_scenespec_v2_roundtrip``).

The canonical fixtures are the contract the C# DTO (S3-B23) round-trips; here they must survive
Python parse and dump byte-for-byte in canonical JSON, validate against the exported JSON Schemas,
and stay in step with their generator and the committed schema files.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from scripts.make_v2_fixtures import build

from scenelab.contracts.common import canonical_json_bytes, loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.schema_export import (
    TOP_LEVEL_CONTRACTS,
    check_schemas_v2_current,
    schema_for,
)
from scenelab.contracts.v2.validate import parse_spec, validate_root
from tests.contracts_v2.conftest import CATALOGUE_OF, FAMILIES, load

REPO = Path(__file__).resolve().parents[2]
CASES = [
    *(("SceneSpec", f"scenes/{f}_canonical.json") for f in FAMILIES),
    *(("GoalSpec", f"goals/{f}_canonical.json") for f in FAMILIES),
    *(("Catalogue", f"catalogues/{CATALOGUE_OF[f]}.json") for f in FAMILIES),
    ("ScenePatch", "patches/apartment_carving.json"),
]


@pytest.mark.parametrize(("contract", "rel"), CASES)
def test_scenespec_v2_roundtrip(contract: str, rel: str) -> None:
    raw = load(rel)
    model = TOP_LEVEL_CONTRACTS[contract].model_validate(raw)
    dumped = model.model_dump(mode="json")
    # Every field is present in the fixture (nulls included), so the round trip is exact.
    assert canonical_json_bytes(dumped) == canonical_json_bytes(raw)
    again = type(model).model_validate(loads_strict(canonical_json_bytes(dumped)))
    assert again == model
    assert again.model_dump(mode="json") == dumped


@pytest.mark.parametrize(("contract", "rel"), CASES)
def test_fixtures_validate_against_the_exported_json_schema(contract: str, rel: str) -> None:
    schema = json.loads((REPO / "schemas" / "v2" / f"{contract}.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(load(rel))


def test_committed_schemas_and_fixtures_are_current() -> None:
    assert check_schemas_v2_current() == []
    stale = [str(p) for p, data in build().items() if p.read_bytes() != data]
    assert stale == []


@pytest.mark.parametrize("family", FAMILIES)
def test_canonical_scenes_are_valid_roots(family: str) -> None:
    catalogue = Catalogue.model_validate(load(f"catalogues/{CATALOGUE_OF[family]}.json"))
    goal = GoalSpec.model_validate(load(f"goals/{family}_canonical.json"))
    child = validate_root(load(f"scenes/{family}_canonical.json"), catalogue=catalogue, goal=goal)
    assert child.spec_sha256 == child.spec.sha256()
    assert child.parent_id is None


def test_the_fixtures_cover_every_variant(apt: SceneSpec, yard: SceneSpec) -> None:
    """The DTO round-trips every union member: so must the canonical pair."""
    specs = (apt, yard)
    shells = {s.shell.kind for s in specs}
    features = {f.kind for s in specs for f in getattr(s.shell, "features", {}).values()}
    motifs = {m.motif for s in specs for m in s.motifs.values()}
    motions = {o.motion.kind for s in specs for o in s.objects.values()}
    supports = {o.support.kind for s in specs for o in s.objects.values()}
    prefabs = {r.prefab_id for s in specs for r in s.robots.values()}
    lights = {lt.type for s in specs for lt in s.lighting.lights.values()}
    assert shells == {"room", "yard"}  # pipe is FB10-only
    assert features == {"threshold", "curb", "ramp"}
    assert motifs == {"Row", "AgainstWall", "TileGrid"}
    assert motions == {"none", "scripted_path", "hinge"}
    assert supports == {"floor", "instance", "wall"}
    assert prefabs == {"jackal_ab_v1", "humanoid_kin_v1"}
    assert lights == {"point", "spot"}


def test_v1_schemas_are_untouched() -> None:
    """Stage 3 adds schemas/v2; the frozen v1 set the pilot pins is byte-identical."""
    from scenelab.contracts.schema_export import check_schemas_current

    assert check_schemas_current() == []


def test_schema_ids_name_v2() -> None:
    for name, model in TOP_LEVEL_CONTRACTS.items():
        assert schema_for(model)["$id"].endswith(f"/schemas/v2/{model.__name__}.json"), name


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("objects", "cart_01", "transform", "uniform_scale"), 1.5),
        (("objects", "cart_01", "physics", "mass_kg"), float("nan")),
        (("robots", "jackal_0", "params", "wheel_friction"), 2.0),
        (("robots", "jackal_0", "params", "base_offset_m"), 0.0),
        (("lighting", "urp", "shadow_distance_m"), 2.0),
        (("lighting", "urp", "cascade_count"), 5),
        (("lighting", "sun", "azimuth_deg"), 360.0),
        (("objects", "cart_01", "motion", "kind"), "none"),
        (("objects", "table_01", "nav", "role"), "obstacle_dynamic"),
        (("shell", "kind"), "yard"),
        (("family",), "street_yard_v1"),
        (("seed",), -1),
        (("objects", "cart_01", "unknown_field"), 1),
    ],
)
def test_bounds_and_types_are_refused(
    apt_doc: dict[str, Any], path: tuple[str, ...], value: Any
) -> None:
    from scenelab.contracts.v2.errors import PatchRejectedError, V2ErrorCode

    node = apt_doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(PatchRejectedError) as info:
        parse_spec(apt_doc)
    assert info.value.v2_code is V2ErrorCode.SPEC_INVALID
    assert info.value.step == "3"


def test_goalspec_rules(apt_goal: GoalSpec) -> None:
    raw = apt_goal.model_dump(mode="json")
    bad_profile = {**raw, "test_profile": "yard/jackal"}
    with pytest.raises(ValueError, match="test_profile"):
        GoalSpec.model_validate(bad_profile)
    two_robots = {**raw, "obligations": [*raw["obligations"], raw["obligations"][-1]]}
    with pytest.raises(ValueError, match="exactly one OB-ROBOT"):
        GoalSpec.model_validate(two_robots)
    bad_view = {**raw, "required_views": ["yard_fixed"]}
    with pytest.raises(ValueError, match="not a apartment_v1 camera"):
        GoalSpec.model_validate(bad_view)


# --- property tests ----------------------------------------------------------------------------
finite = st.floats(allow_nan=False, allow_infinity=False, width=64)


@settings(
    max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    scale=st.floats(min_value=0.8, max_value=1.25),
    yaw=st.floats(min_value=-360, max_value=360),
    az=st.floats(min_value=0, max_value=359.999),
    ev=st.floats(min_value=-4, max_value=4),
    friction=st.floats(min_value=0.1, max_value=1.5),
)
def test_property_valid_values_round_trip_exactly(
    apt_doc: dict[str, Any], scale: float, yaw: float, az: float, ev: float, friction: float
) -> None:
    apt_doc["objects"]["chair_01"]["transform"]["uniform_scale"] = scale
    apt_doc["objects"]["chair_01"]["transform"]["yaw_deg"] = yaw
    apt_doc["lighting"]["sun"]["azimuth_deg"] = az
    apt_doc["lighting"]["exposure"]["fixed_ev"] = ev
    apt_doc["robots"]["jackal_0"]["params"]["wheel_friction"] = friction
    spec = SceneSpec.model_validate(apt_doc)
    text = canonical_json_bytes(spec)
    back = SceneSpec.model_validate(loads_strict(text))
    assert back == spec
    assert back.sha256() == spec.sha256()
    assert canonical_json_bytes(back) == text


@settings(
    max_examples=120, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    path=st.sampled_from(
        [
            ("objects", "chair_01", "transform", "uniform_scale"),
            ("objects", "chair_01", "physics", "mass_kg"),
            ("lighting", "urp", "shadow_distance_m"),
            ("lighting", "sun", "elevation_deg"),
            ("robots", "jackal_0", "max_speed_m_s"),
            ("robots", "jackal_0", "payload", "com_height_m"),
            ("shell", "features", "thr_kitchen", "height_m"),
        ]
    ),
    value=st.one_of(
        finite, st.just(float("inf")), st.just(float("nan")), st.text(max_size=4), st.none()
    ),
)
def test_property_any_value_is_accepted_or_refused_as_spec_invalid(
    apt_doc: dict[str, Any], path: tuple[str, ...], value: Any
) -> None:
    """No input crashes the parser: it either parses (and round-trips) or is SPEC_INVALID."""
    from scenelab.contracts.v2.errors import PatchRejectedError, V2ErrorCode

    node = apt_doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    try:
        spec = parse_spec(apt_doc)
    except PatchRejectedError as exc:
        assert exc.v2_code is V2ErrorCode.SPEC_INVALID
        assert exc.field_errors
        return
    assert SceneSpec.model_validate(loads_strict(canonical_json_bytes(spec))) == spec


def test_patch_model_rules() -> None:
    base = {"parent_id": "0f1e2d3c-4b5a-4968-8776-655443322110"}
    with pytest.raises(ValueError):
        ScenePatch.model_validate({**base, "ops": []})
    with pytest.raises(ValueError, match="declared_events"):
        ScenePatch.model_validate(
            {
                **base,
                "declared_events": ["LIGHT_CHANGED", "LIGHT_CHANGED"],
                "ops": [{"op": "remove", "path": "/lighting/lights/lamp_hall"}],
            }
        )
    with pytest.raises(ValueError, match="non-finite"):
        ScenePatch.model_validate(
            {
                **base,
                "ops": [
                    {"op": "replace", "path": "/lighting/exposure/fixed_ev", "value": float("nan")}
                ],
            }
        )
