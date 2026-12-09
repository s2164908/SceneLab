"""The Unity suites must pass for any valid spec, not only for the canonical fixture.

The first live run with the planner failed every initial scene in EditMode: the DTO round-trip test
asserted the fixture's own scene id and segment counts (``pipe20_reference``, 32, 80) against whatever
spec the job supplied, so a scene that differed only in its id could never pass, and the repair loop
could not fix it because the scene id is immutable.  The tests may encode requirements of the prompt
(a 20 m pipe, a robot that reaches the goal in 30 s) and values of the spec under test, never values
of the fixture.
"""

from __future__ import annotations

from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / "UnityProject" / "Assets" / "SceneLab" / "Tests"


def test_no_unity_test_names_the_canonical_fixture():
    offenders = [
        f"{path.name}: {needle}"
        for path in sorted(TESTS.rglob("*.cs"))
        for needle in ("pipe20_reference", "pipe20")
        if needle in path.read_text(encoding="utf-8")
    ]
    assert offenders == [], f"a Unity test is tied to the canonical fixture: {offenders}"


def test_the_dto_round_trip_test_asserts_no_value_of_the_fixture():
    source = (TESTS / "EditMode" / "SceneBuilderTests.cs").read_text(encoding="utf-8")
    body = source[source.index("SceneSpecDto_RoundTrips_CanonicalFixture") :]
    for forbidden in ("pipe20_reference", "AreEqual(32,", "AreEqual(80,"):
        assert forbidden not in body, f"the round-trip test asserts a fixture value: {forbidden}"
