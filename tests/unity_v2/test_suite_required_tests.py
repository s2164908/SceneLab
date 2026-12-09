"""The suite's required named tests (``scripts/unity_v2_suite.py``) all exist in the template's C# and are the template's whole named set.

The suite refuses a run in which a required test did not execute (``check_suite``), so a name that is misspelt, renamed or deleted in C# would make every job fail
late, on the worker; this catches it in CI. The other direction: a ``[Test]`` or ``[UnityTest]`` of the EditMode and PlayMode assemblies that is not required is
reported, so a new named test is not forgotten (the diagnostics and spike assemblies are not part of the standing suite).
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[2]
TESTS = REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Tests"


def _suite() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "unity_v2_suite", REPO / "scripts" / "unity_v2_suite.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _tests(folder: str) -> set[str]:
    """``Class.Method`` of every [Test] and [UnityTest] under Tests/<folder> (parameterised cases by their method)."""
    found: set[str] = set()
    for path in sorted((TESTS / folder).glob("*.cs")):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(
            r"public\s+sealed\s+class\s+(\w+)|public\s+abstract\s+class\s+(\w+)", text
        ):
            cls = match.group(1) or match.group(2)
            start = match.end()
            nxt = re.search(r"\n    public\s+(?:sealed\s+|abstract\s+)?class\s+", text[start:])
            body = text[start : start + nxt.start()] if nxt else text[start:]
            for method in re.finditer(
                r"\[(?:Test|UnityTest|TestCase[^\]]*)\][^{;]*?public\s+(?:void|IEnumerator)\s+(\w+)\s*\(",
                body,
                re.S,
            ):
                found.add(f"{cls}.{method.group(1)}")
    return found


def test_every_required_editmode_test_exists() -> None:
    suite = _suite()
    present = _tests("EditMode")
    missing = [name for name in suite.REQUIRED_TESTS if name not in present]
    assert missing == [], f"required EditMode tests that no C# test has: {missing}"


def test_every_required_playmode_test_exists() -> None:
    suite = _suite()
    present = _tests("PlayMode")
    missing = [name for name in suite.PLAYMODE_REQUIRED_TESTS if name not in present]
    assert missing == [], f"required PlayMode tests that no C# test has: {missing}"


def test_every_editmode_and_playmode_test_is_required_or_a_parameterised_case() -> None:
    """A new named test joins the required lists (the standing suite then insists on it)."""
    suite = _suite()
    required = set(suite.REQUIRED_TESTS) | set(suite.PLAYMODE_REQUIRED_TESTS)
    present = _tests("EditMode") | _tests("PlayMode")
    optional = sorted(name for name in present if name not in required)
    # a [TestCase] method runs once per case under a name with its arguments, which check_suite's suffix match cannot name
    allowed = {"SceneSpecV2DtoTests.Json_WritesFloatsAsPythonRepr"}
    assert sorted(set(optional) - allowed) == [], (
        f"tests the suite does not require: {sorted(set(optional) - allowed)}"
    )
