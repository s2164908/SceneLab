"""The specification and operator documents must not silently lose characters.

``plan.md`` once lost every ASCII hyphen-minus in a single commit (about 1,200 of them: ``--check``
became a space, ``2026-10-05`` became ``2026 10 05``, ``- item`` list markers became indentation), and
two further commits built on the damaged copy before it was noticed. A hyphen-density floor and a few
telltale patterns catch that class of corruption cheaply.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DOCS = [REPO / "plan.md", REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]
# Healthy documents here sit at 5-11 hyphens per 1,000 characters; the damaged plan.md was at 0.4.
MIN_HYPHENS_PER_1000_CHARS = 2.5


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_document_has_not_lost_its_hyphens(path: Path):
    text = path.read_text(encoding="utf-8")
    density = 1000.0 * text.count("-") / max(1, len(text))
    assert density >= MIN_HYPHENS_PER_1000_CHARS, (
        f"{path.name} has {density:.2f} hyphens per 1,000 characters; a writer stripped them "
        "(restore from the last good revision: git log -p --follow " + path.name + ")"
    )


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_document_has_no_telltale_stripped_hyphen_patterns(path: Path):
    text = path.read_text(encoding="utf-8")
    patterns = {
        "an ISO date with spaces instead of hyphens": r"\b20\d{2} \d{2} \d{2}\b",
        "a stripped command flag (`uv run  frozen`)": r"uv run {2,}\w",
        "a stripped `--check`/`-q` flag after a command": r"(?:format|schemas|tests)   ?check\b|tests  q\b",
        "a checkbox list item that lost its marker": r"(?m)^ {2,}\[[ x]\] ",
    }
    for label, pattern in patterns.items():
        match = re.search(pattern, text)
        assert match is None, f"{path.name} contains {label}: {match.group(0)!r}"


def test_plan_markdown_lists_survive():
    """Every task checkbox in section 5 is a real list item."""
    text = (REPO / "plan.md").read_text(encoding="utf-8")
    assert len(re.findall(r"(?m)^- \[[ x]\] ", text)) >= 100
