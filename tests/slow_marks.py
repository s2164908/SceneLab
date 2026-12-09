"""Apply the measured slow marker without excluding any test from the full run."""

from __future__ import annotations

from pathlib import Path

import pytest

SLOW_TESTS_FILE = Path(__file__).with_name("slow_tests.txt")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    names = {
        line.strip()
        for line in SLOW_TESTS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    for item in items:
        if item.nodeid.split("[", 1)[0] in names:
            item.add_marker(pytest.mark.slow)
