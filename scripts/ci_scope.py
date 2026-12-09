"""Decide how much of the standing checks a pull request needs: the full suite, or the docs fast path.

The required job "Standing checks (Linux)" always runs (DEC-12 requires it by name); this script only
decides what it runs.  A pull request takes the **docs fast path** when every changed file is a
document or committed evidence that no code reads:

* each path is under ``docs/`` or ``artifacts/``, or is a Markdown file at the repository root, and is
  not under ``docs/stage3/assets/`` (asset records and manifests that scripts read and hash);
* no changed file is named by the code: the file's name (for ``docs/``) or its evidence directory (the
  first component under ``artifacts/``) appears in no module under ``src/`` or ``scripts/`` other than
  the release machinery (``RELEASE_CODE``), whose inputs ``verify-release`` and the release tests
  check on every run anyway.

Anything else (source, tests, workflows, configuration, fixtures, a deleted or renamed file outside
those trees, an unreadable diff) is the **full** path.  On the fast path the job keeps ruff,
``export-schemas --check`` and ``verify-release``, and runs the test modules of ``CORE_TESTS`` plus
every test module that names a changed file or evidence directory; a support module that names one
sends the pull request to the full path, since the tests that import it cannot be listed safely.

    uv run --frozen python scripts/ci_scope.py --base <sha> --head HEAD [--github-output FILE]

It prints ``scope=docs`` or ``scope=full`` and, for docs, ``tests=<modules>``; with
``--github-output`` it appends the same lines to that file (the step's outputs).  It never fails
open: any error prints ``scope=full``.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Final

REPO: Final = Path(__file__).resolve().parents[1]
CORE_TESTS: Final = (
    "tests/test_ci_scope.py",
    "tests/test_ci_workflow.py",
    "tests/test_determinism.py",
    "tests/test_docs_integrity.py",
    "tests/eval/test_release.py",
)
RELEASE_CODE: Final = frozenset(
    {
        "scripts/make_release_manifest.py",
        "src/scenelab/commands/verify_release.py",
        "src/scenelab/eval/release.py",
        "src/scenelab/eval/release_assets.py",
        "scripts/ci_scope.py",  # this script names files to decide, it reads none of them
    }
)
MACHINE_READ_DOCS: Final = ("docs/stage3/assets/",)
# The root README.md is read only by the release machinery and the docs-integrity test, which always
# run; any other README is named with its folder ("stage3/README.md"), since a bare "README.md" in code
# is usually a file the code writes.
GENERIC_NAMES: Final = frozenset({"README.md"})


@dataclass(frozen=True)
class Scope:
    scope: str  # "docs" or "full"
    reason: str
    tests: tuple[str, ...] = field(default_factory=tuple)

    def lines(self) -> list[str]:
        out = [f"scope={self.scope}", f"reason={self.reason}"]
        if self.scope == "docs":
            out.append("tests=" + " ".join(self.tests))
        return out


def is_doc_or_evidence(path: str) -> bool:
    p = PurePosixPath(path)
    if any(path.startswith(prefix) for prefix in MACHINE_READ_DOCS):
        return False
    if p.parts[0] in ("docs", "artifacts") and len(p.parts) > 1:
        return True
    return len(p.parts) == 1 and p.suffix == ".md"


def token(path: str) -> str | None:
    """What code or a test would name to read this file: its evidence directory under
    ``artifacts/`` (``artifacts/<dir>/...``), otherwise its file name (a generic name with its folder;
    None for the root README)."""
    p = PurePosixPath(path)
    if p.parts[0] == "artifacts":
        return p.parts[1]
    if p.name in GENERIC_NAMES:
        return None if len(p.parts) == 1 else f"{p.parts[-2]}/{p.name}"
    return p.name


def _python_files(root: Path, subdirs: Iterable[str]) -> list[Path]:
    return sorted(f for d in subdirs for f in (root / d).rglob("*.py") if f.is_file())


def decide(changed: Sequence[str], root: Path = REPO) -> Scope:
    if not changed:
        return Scope("full", "no changed files were listed")
    outside = [p for p in changed if not is_doc_or_evidence(p)]
    if outside:
        return Scope(
            "full", f"{len(outside)} changed file(s) outside docs and evidence: {outside[0]}"
        )
    tokens = sorted({t for t in (token(p) for p in changed) if t is not None})
    for code in _python_files(root, ("src", "scripts")):
        rel = code.relative_to(root).as_posix()
        if rel in RELEASE_CODE:
            continue
        text = code.read_text(encoding="utf-8", errors="replace")
        hit = next((t for t in tokens if t in text), None)
        if hit is not None:
            return Scope("full", f"{rel} reads {hit!r}")
    selected = set(CORE_TESTS)
    for test in _python_files(root, ("tests",)):
        text = test.read_text(encoding="utf-8", errors="replace")
        hit = next((t for t in tokens if t in text), None)
        if hit is None:
            continue
        rel = test.relative_to(root).as_posix()
        if not test.name.startswith("test_"):
            return Scope("full", f"the support module {rel} reads {hit!r}")
        selected.add(rel)
    present = tuple(sorted(t for t in selected if (root / t).is_file()))
    return Scope(
        "docs", f"{len(changed)} document or evidence file(s), no code reads them", present
    )


def changed_files(base: str, head: str, root: Path = REPO) -> list[str]:
    """Every path the pull request adds, modifies, deletes or renames (both names of a rename)."""
    out = subprocess.run(
        ["git", "diff", "--name-status", "--no-renames", base, head],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted({line.split("\t", 1)[1] for line in out.splitlines() if "\t" in line})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="", help="the pull request's base commit (empty: full)")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--github-output", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        scope = (
            decide(changed_files(args.base, args.head))
            if args.base
            else Scope("full", "no base commit (a manual run)")
        )
    except Exception as exc:  # never fail open: an error means the full suite
        scope = Scope("full", f"the scope could not be decided ({type(exc).__name__})")
    lines = scope.lines()
    print("\n".join(lines))
    if args.github_output is not None:
        with args.github_output.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
