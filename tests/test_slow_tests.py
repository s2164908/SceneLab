"""Timing-based subsets must retain every case and mark parametrized functions together."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


def test_timing_list_keeps_any_slow_parameter_and_ignores_skips(tmp_path: Path):
    from scripts.list_slow_tests import slow_test_names

    report = tmp_path / "junit.xml"
    report.write_text(
        "<testsuites><testsuite>"
        '<testcase classname="tests.agents.test_search" name="test_query[fast]" time="0.1"/>'
        '<testcase classname="tests.agents.test_search" name="test_query[slow]" time="2.0"/>'
        '<testcase classname="tests.test_example.Example" name="test_case" time="3.0"/>'
        '<testcase classname="tests.test_example" name="test_skip" time="5.0"><skipped/></testcase>'
        '<testcase classname="tests.test_example" name="test_fast" time="1.999"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    assert slow_test_names(report, minimum_seconds=2.0) == [
        "tests/agents/test_search.py::test_query",
        "tests/test_example.py::Example::test_case",
    ]


@pytest.mark.parametrize("minimum_seconds", [0, -1, float("nan"), float("inf")])
def test_timing_list_rejects_invalid_cutoffs(tmp_path: Path, minimum_seconds: float):
    from scripts.list_slow_tests import slow_test_names

    report = tmp_path / "junit.xml"
    report.write_text("<testsuites/>", encoding="utf-8")
    with pytest.raises(ValueError, match="positive finite"):
        slow_test_names(report, minimum_seconds=minimum_seconds)


def test_subsets_cover_every_case_and_keep_existing_slow_markers(pytester):
    plugin = Path(__file__).with_name("slow_marks.py")
    pytester.makeconftest(
        "from pathlib import Path\n"
        "import importlib.util\n"
        f"spec = importlib.util.spec_from_file_location('slow_marks', {str(plugin)!r})\n"
        "marks = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(marks)\n"
        "marks.SLOW_TESTS_FILE = Path(__file__).with_name('slow_tests.txt')\n"
        "pytest_collection_modifyitems = marks.pytest_collection_modifyitems\n"
    )
    pytester.makefile(".txt", slow_tests="# timing report\ntest_example.py::test_timed\n")
    pytester.makepyfile(
        test_example="""
import pytest

def test_fast():
    pass

@pytest.mark.parametrize('case', [1, 2])
def test_timed(case):
    pass

@pytest.mark.slow
def test_already_marked():
    pass
"""
    )
    pytester.makeini("[pytest]\nmarkers = slow: measured slow tests\n")
    fast = pytester.runpytest("-q", "-m", "not slow")
    fast.assert_outcomes(passed=1, deselected=3)
    slow = pytester.runpytest("-q", "-m", "slow")
    slow.assert_outcomes(passed=3, deselected=1)
    full = pytester.runpytest("-q")
    full.assert_outcomes(passed=4)
