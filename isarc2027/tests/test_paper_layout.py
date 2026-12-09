"""The paper's layout on GitHub (R32): one overleaf/main.tex plus what it needs, uploadable to Overleaf as is."""

import re
import subprocess
from pathlib import Path, PurePosixPath

from analysis.tex_blocks import MAIN_TEX

REPO = Path(__file__).resolve().parent.parent
# Every LaTeX file-inclusion command, \includegraphics excepted (letters may not follow the name).
_INCLUSION = re.compile(
    r"\\(?:input|include|import|subimport|inputfrom|subinputfrom|includefrom|subincludefrom|InputIfFileExists)"
    r"(?![A-Za-z])"
)
OVERLEAF_SUFFIXES = {".tex", ".sty", ".bib", ".png", ".jpg", ".jpeg"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
_GRAPHICS = re.compile(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
# Fig. 2 passes its panel files through its own macro: \figtwopanel[corner]{file}{label}.
_PANEL = re.compile(r"\\figtwopanel\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")


def _repo_files() -> list[PurePosixPath]:
    """Tracked files plus untracked ones not ignored: what a commit of the working tree would push."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, check=True, capture_output=True,
    ).stdout.decode("utf-8")
    return [PurePosixPath(p) for p in out.split("\0") if p and (REPO / p).exists()]


def test_main_tex_includes_no_other_file():
    text = (REPO / MAIN_TEX).read_text(encoding="utf-8")
    assert _INCLUSION.findall(text) == []


def test_main_tex_is_ascii():
    # Overleaf compiles with pdfLaTeX by default.
    raw = (REPO / MAIN_TEX).read_bytes()
    assert [i for i, b in enumerate(raw) if b > 127] == []


def test_no_latex_sources_outside_overleaf():
    allowed = {PurePosixPath(MAIN_TEX), PurePosixPath("overleaf/ISARC.sty"), PurePosixPath("docs/source/proposal.tex")}
    stray = [
        p for p in _repo_files()
        if p.suffix.lower() in {".tex", ".sty", ".cls"} and p not in allowed and p.parts[:2] != ("paper", "outline")
    ]
    assert stray == []


def test_overleaf_folder_is_flat_and_holds_only_what_the_build_needs():
    files = [p for p in _repo_files() if p.parts[0] == "overleaf"]
    assert [p for p in files if len(p.parts) != 2] == []
    assert [p.name for p in files if p.suffix not in OVERLEAF_SUFFIXES] == []
    assert [p.name for p in files if p.suffix.lower() == ".tex"] == ["main.tex"]


def test_every_image_is_a_bare_file_name_in_overleaf_and_every_image_there_is_used():
    text = (REPO / MAIN_TEX).read_text(encoding="utf-8")
    graphics = _GRAPHICS.findall(text)  # may be empty: the figures can all be TikZ
    assert all(g == "#2" for g in graphics if g.startswith("#"))
    used = [g for g in graphics if not g.startswith("#")] + _PANEL.findall(text)
    assert [u for u in used if "/" in u or not (REPO / "overleaf" / u).is_file()] == []
    images = {p.name for p in _repo_files() if p.parts[0] == "overleaf" and p.suffix.lower() in IMAGE_SUFFIXES}
    assert images == set(used)
