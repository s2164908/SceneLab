#!/usr/bin/env python3
"""Check the self-contained paper outline in the Overleaf folder paper/outline/overleaf/.

    python3 paper/outline/build_outline.py          # compile-check the folder
    python3 paper/outline/build_outline.py --check  # same (kept so old command lines still work)

The folder paper/outline/overleaf/ is the upload unit: it holds exactly outline.tex and references.bib.
The check copies it into paper/outline/build/overleaf/ (emptied first), compiles outline.tex there with
tectonic and fails if the compile fails, if the log reports undefined references or citations, if an
overfull hbox exceeds 1pt, if the PDF does not have 7 pages, if the folder holds anything other than
outline.tex and references.bib, if outline.tex contains \\input, \\include or \\includegraphics, or if
either file has a non-ASCII byte. No zip is written. Standard library only.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

OUTLINE_DIR = Path(__file__).resolve().parent
PAPER_DIR = OUTLINE_DIR.parent
REPO_DIR = PAPER_DIR.parent
SOURCE_DIR = OUTLINE_DIR / "overleaf"
BUILD_DIR = OUTLINE_DIR / "build" / "overleaf"

EXPECTED_FILES = {"outline.tex", "references.bib"}
EXPECTED_PAGES = 7
MAX_OVERFULL_PT = 1.0
FORBIDDEN = re.compile(r"\\(?:input|include|includegraphics|InputIfFileExists)(?![A-Za-z])")


def find_tectonic() -> str:
    found = shutil.which("tectonic")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "tectonic"
    if local.exists():
        return str(local)
    raise SystemExit("error: tectonic not found on PATH or in ~/.local/bin")


def check_sources() -> list[str]:
    """Static checks on the folder contents; return a list of problems."""
    problems: list[str] = []
    if not SOURCE_DIR.is_dir():
        return [f"{SOURCE_DIR.relative_to(REPO_DIR)} does not exist"]
    present = {p.name for p in SOURCE_DIR.iterdir()}
    for name in sorted(present - EXPECTED_FILES):
        problems.append(f"unexpected file in the Overleaf folder: {name}")
    for name in sorted(EXPECTED_FILES - present):
        problems.append(f"missing file in the Overleaf folder: {name}")
    for name in sorted(present & EXPECTED_FILES):
        data = (SOURCE_DIR / name).read_bytes()
        if any(b > 0x7F for b in data):
            problems.append(f"non-ASCII byte in {name}")
    tex = SOURCE_DIR / "outline.tex"
    if tex.exists():
        for number, line in enumerate(tex.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if FORBIDDEN.search(line):
                problems.append(f"outline.tex line {number}: \\input, \\include or \\includegraphics is not allowed")
    return problems


def page_count(pdf: Path) -> int | None:
    """Number of pages of pdf via pdfinfo, or by counting page objects if pdfinfo is missing."""
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        out = subprocess.run([pdfinfo, str(pdf)], capture_output=True, text=True).stdout
        match = re.search(r"^Pages:\s+(\d+)", out, re.MULTILINE)
        return int(match.group(1)) if match else None
    data = pdf.read_bytes()
    return len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", data)) or None


def compile_check(build_dir: Path) -> list[str]:
    """Copy the folder to build_dir, compile with tectonic, scan the log; return a list of problems."""
    if build_dir.exists():
        shutil.rmtree(build_dir)
    shutil.copytree(SOURCE_DIR, build_dir)
    result = subprocess.run(
        [find_tectonic(), "--keep-logs", "outline.tex"],
        cwd=build_dir,
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    if result.returncode != 0:
        sys.stdout.write(output)
        return [f"tectonic exited with {result.returncode}"]
    log_path = build_dir / "outline.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    text = output + "\n" + log
    problems: list[str] = []
    undefined = re.compile(
        r"(?:Reference|Citation)\s+`[^']*'\s+(?:on page \d+ )?undefined"
        r"|There were undefined (?:references|citations)"
        r"|Warning--I didn't find a database entry"
    )
    for match in undefined.finditer(text):
        problems.append(match.group(0))
    for match in re.finditer(r"Overfull \\hbox \(([\d.]+)pt too wide\)[^\n]*", text):
        if float(match.group(1)) > MAX_OVERFULL_PT:
            problems.append(match.group(0))
    pdf = build_dir / "outline.pdf"
    if not pdf.exists():
        problems.append("outline.pdf was not produced")
    else:
        pages = page_count(pdf)
        if pages != EXPECTED_PAGES:
            problems.append(f"outline.pdf has {pages} pages, expected {EXPECTED_PAGES}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="same check as without the flag (accepted for old command lines)")
    parser.parse_args(argv)

    problems = check_sources()
    if not problems:
        problems = compile_check(BUILD_DIR)
    if problems:
        for problem in sorted(set(problems)):
            print(f"error: {problem}")
        return 1
    print(
        f"ok: {SOURCE_DIR.relative_to(REPO_DIR)} holds only outline.tex and references.bib, no \\input/\\include/"
        f"\\includegraphics, ASCII only; compiled to {EXPECTED_PAGES} pages with no undefined references or "
        f"citations and no overfull hbox > {MAX_OVERFULL_PT}pt"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
