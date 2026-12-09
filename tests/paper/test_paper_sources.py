"""The paper's LaTeX sources stay consistent without a TeX installation (paper/; scripts/check_paper_tex.py).

The checker covers brace and environment balance, inputs, ``\\ref`` and ``\\cite`` keys, and that every placeholder is listed in
``paper/README.md``. The bibliography must also be the one ``scripts/paper_refs_to_bib.py`` generates from ``docs/stage3/09_references.md``.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_paper_sources_check_clean(capsys: pytest.CaptureFixture[str]) -> None:
    # the source checks only: compiling (where tectonic exists) is the checker's own run, too slow for the suite
    assert _script("check_paper_tex").main(["--no-compile"]) == 0, capsys.readouterr().err


def test_the_bibliography_is_generated_from_09() -> None:
    assert _script("paper_refs_to_bib").main(["--check"]) == 0


def test_a_placeholder_missing_from_the_readme_is_caught(tmp_path: Path) -> None:
    checker = _script("check_paper_tex")
    found = checker.markers(REPO / "paper" / "overleaf" / "main.tex")
    assert found, "the abstract carries placeholders"
    table = checker.readme_table(found[1:])
    assert checker.normalise(found[0].text) not in checker.normalise(table)


def test_the_compile_log_reader_flags_what_breaks_the_build() -> None:
    checker = _script("check_paper_tex")
    log = (
        "Overfull \\hbox (137.27405pt too wide) in paragraph at lines 5--20\n"
        "Overfull \\hbox (1.5pt too wide) in paragraph at lines 7--7\n"
        "LaTeX Warning: Citation `nobody2026' on page 3 undefined on input line 12.\n"
        "! Undefined control sequence.\n"
        "Output written on main.xdv (11 pages, 1 bytes).\n"
    )
    found = checker.log_problems("main.tex", log, "(There were 2 error messages)")
    assert "main.tex: TeX error: Undefined control sequence." in found
    assert "main.tex: undefined reference or citation 'nobody2026'" in found
    assert any("overfull box of 137.3 pt" in f for f in found)
    assert not any("1.5 pt" in f for f in found)  # within the 2 pt limit
    assert "main.tex: BibTeX reported 2 error(s)" in found
    assert checker.PAGES.search(log).group(1) == "11"
