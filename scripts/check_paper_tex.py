"""Check the stage 3 paper's LaTeX sources, and compile them where TeX is available (paper/; lane B, 23 Oct 2026).

The source checks need no TeX and catch what would break the build or hide an unfinished part:

* braces balanced in every file (escaped ``\\{`` and ``\\}`` and comments ignored), and ``\\begin``/``\\end`` paired;
* every ``\\input``/``\\include`` target exists;
* every ``\\ref``-family key has a ``\\label`` in the same document (main.tex or supplement.tex, with what they input);
* every ``\\cite`` key exists in ``paper/overleaf/references.bib`` or ``paper/overleaf/references_extra.bib``;
* every ``\\placeholder{...}`` and ``\\phval{...}`` is listed in ``paper/README.md``, in the block between the
  ``<!-- placeholders:start -->`` and ``<!-- placeholders:end -->`` markers, which ``--update-readme`` regenerates.

If ``tectonic`` is on PATH (or at ``~/.local/bin/tectonic``, the worker's user-local install), both documents are also
compiled in a temporary copy of ``paper/``, never inside the repository, and the build fails on a TeX error, an undefined
reference or citation, a BibTeX error, or an overfull box wider than 2 pt. Without TeX the compile step is skipped and
said so; ``--no-compile`` skips it on purpose.

    python3 scripts/check_paper_tex.py                  # check (and compile if TeX is there); exit 1 on any problem
    python3 scripts/check_paper_tex.py --update-readme  # rewrite the README's placeholder table, then check
    python3 scripts/check_paper_tex.py --no-compile     # the source checks only
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

PAPER = Path(__file__).resolve().parents[1] / "paper"
DOCUMENTS = ("overleaf/main.tex", "overleaf-supplement/main.tex")
BIBS = ("overleaf/references.bib", "overleaf/references_extra.bib")
README = PAPER / "README.md"
START, END = "<!-- placeholders:start -->", "<!-- placeholders:end -->"
REF = re.compile(r"\\(?:ref|cref|Cref|eqref|autoref|pageref|nameref)\*?\{([^}]*)\}")
CITE = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}")
LABEL = re.compile(r"\\label\{([^}]*)\}")
INPUT = re.compile(r"\\(?:input|include)\{([^}]*)\}")
BEGIN_END = re.compile(r"\\(begin|end)\{([^}]*)\}")
BIBKEY = re.compile(r"^@\w+\{([^,\s]+),", re.M)
MARKERS = ("placeholder", "phval")
OVERFULL_PT = 2.0  # the manager's limit, 23 Oct
OVERFULL = re.compile(r"^Overfull \\[hv]box \((\d+(?:\.\d+)?)pt too (?:wide|high)\) (.*)$", re.M)
UNDEFINED = re.compile(r"LaTeX Warning: (?:Reference|Citation) `([^']+)' on page \S+ undefined")
TEX_ERROR = re.compile(r"^! (.*)$", re.M)
PAGES = re.compile(r"Output written on \S+ \((\d+) pages?")


@dataclass(frozen=True)
class Marker:
    kind: str
    file: str
    line: int
    text: str


def strip_comments(text: str) -> str:
    """Drop % comments (an unescaped % to the end of the line), keeping line numbers."""
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in text.split("\n"))


def balanced_argument(text: str, start: int) -> tuple[str, int] | None:
    """The brace-balanced argument that opens at ``text[start] == '{'``, and the index after it."""
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    i = start
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    return None


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def resolve(base: Path, name: str) -> Path:
    path = base / name
    return path if path.suffix else path.with_suffix(".tex")


def document_files(root: Path) -> list[Path]:
    """The document and every file it inputs, recursively, in order."""
    seen: list[Path] = []

    def walk(path: Path) -> None:
        if path in seen or not path.is_file():
            return
        seen.append(path)
        for name in INPUT.findall(strip_comments(path.read_text(encoding="utf-8"))):
            walk(resolve(PAPER, name))

    walk(root)
    return seen


def check_file(path: Path, problems: list[str]) -> None:
    rel = path.relative_to(PAPER)
    text = strip_comments(path.read_text(encoding="utf-8"))
    depth = 0
    for n, line in enumerate(text.split("\n"), 1):
        cleaned = re.sub(r"\\[{}]", "", line.replace("\\\\", ""))
        for c in cleaned:
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth < 0:
                    problems.append(f"{rel}:{n}: unmatched closing brace")
                    depth = 0
    if depth:
        problems.append(f"{rel}: {depth} unclosed brace(s) at the end of the file")
    stack: list[tuple[str, int]] = []
    for n, line in enumerate(text.split("\n"), 1):
        for kind, env in BEGIN_END.findall(line):
            if kind == "begin":
                stack.append((env, n))
            elif not stack or stack[-1][0] != env:
                problems.append(f"{rel}:{n}: \\end{{{env}}} without a matching \\begin")
            else:
                stack.pop()
    for env, n in stack:
        problems.append(f"{rel}:{n}: \\begin{{{env}}} never ended")
    for name in INPUT.findall(text):
        if not resolve(PAPER, name).is_file():
            problems.append(f"{rel}: \\input{{{name}}} has no file")


def markers(path: Path) -> list[Marker]:
    rel = str(path.relative_to(PAPER))
    text = strip_comments(path.read_text(encoding="utf-8"))
    found: list[Marker] = []
    for kind in MARKERS:
        for m in re.finditer(r"\\" + kind + r"(?![a-zA-Z])", text):
            arg = balanced_argument(text, m.end())
            if arg is None:
                continue
            line = text.count("\n", 0, m.start()) + 1
            found.append(Marker(kind, rel, line, normalise(arg[0])))
    return sorted(found, key=lambda x: (x.file, x.line))


def readme_table(found: list[Marker]) -> str:
    rows = [
        "| # | Kind | File | Line | What it waits for (text as written) |",
        "|---|---|---|---|---|",
    ]
    for i, m in enumerate(found, 1):
        rows.append(f"| {i} | {m.kind} | `{m.file}` | {m.line} | {m.text.replace('|', '/')} |")
    return "\n".join(rows)


def tectonic() -> str | None:
    found = shutil.which("tectonic")
    local = Path.home() / ".local" / "bin" / "tectonic"
    return found or (str(local) if local.is_file() else None)


def log_problems(doc: str, log: str, blg: str = "") -> list[str]:
    """What a compile's log (and BibTeX's) says is wrong: TeX errors, undefined references or citations, BibTeX
    errors, and overfull boxes wider than ``OVERFULL_PT``."""
    out = [f"{doc}: TeX error: {m}" for m in TEX_ERROR.findall(log)]
    out += [
        f"{doc}: undefined reference or citation {k!r}" for k in sorted(set(UNDEFINED.findall(log)))
    ]
    out += [
        f"{doc}: overfull box of {float(pt):.1f} pt {where.strip()}"
        for pt, where in OVERFULL.findall(log)
        if float(pt) > OVERFULL_PT
    ]
    errors = re.search(r"\(There (?:was|were) (\d+) error messages?\)", blg)
    if errors:
        out.append(f"{doc}: BibTeX reported {errors.group(1)} error(s)")
    return out


def compile_documents(problems: list[str]) -> dict[str, int] | None:
    """Compile every document in a temporary copy of paper/; return the page counts, or None without TeX."""
    exe = tectonic()
    if exe is None:
        return None
    pages: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="paper-build-") as tmp:
        work = Path(tmp) / "paper"
        shutil.copytree(PAPER, work)
        for doc in DOCUMENTS:
            run = subprocess.run(
                [exe, "-X", "compile", doc, "--keep-logs"],
                cwd=work,
                capture_output=True,
                text=True,
                check=False,
            )
            stem = Path(doc).stem
            log_path, blg_path = work / f"{stem}.log", work / f"{stem}.blg"
            log = (
                log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
            )
            blg = (
                blg_path.read_text(encoding="utf-8", errors="replace") if blg_path.is_file() else ""
            )
            if run.returncode != 0:
                tail = (run.stderr or run.stdout).strip().splitlines()[-3:]
                problems.append(f"{doc}: tectonic failed ({run.returncode}): {' / '.join(tail)}")
            problems.extend(log_problems(doc, log, blg))
            found = PAGES.search(log)
            if found:
                pages[doc] = int(found.group(1))
    return pages


def main(argv: list[str]) -> int:
    problems: list[str] = []
    keys: set[str] = set()
    for bib in BIBS:
        path = PAPER / bib
        if path.is_file():
            keys.update(BIBKEY.findall(path.read_text(encoding="utf-8")))
        else:
            problems.append(f"missing {bib}")
    every: list[Path] = []
    for doc in DOCUMENTS:
        files = document_files(PAPER / doc)
        if not files:
            problems.append(f"missing {doc}")
            continue
        labels: set[str] = set()
        for f in files:
            if f not in every:
                every.append(f)
            check_file(f, problems)
            labels.update(LABEL.findall(strip_comments(f.read_text(encoding="utf-8"))))
        for f in files:
            text = strip_comments(f.read_text(encoding="utf-8"))
            for group in REF.findall(text):
                for key in (k.strip() for k in group.split(",")):
                    if key and key not in labels:
                        problems.append(
                            f"{f.relative_to(PAPER)}: \\ref to {key!r}, which {doc} never labels"
                        )
            for group in CITE.findall(text):
                for key in (k.strip() for k in group.split(",")):
                    if key and key not in keys:
                        problems.append(
                            f"{f.relative_to(PAPER)}: \\cite of {key!r}, which no .bib holds"
                        )
    found = [m for f in every for m in markers(f)]
    if "--update-readme" in argv:
        text = README.read_text(encoding="utf-8")
        if START not in text or END not in text:
            problems.append("README.md lacks the placeholder markers")
        else:
            head, rest = text.split(START, 1)
            _, tail = rest.split(END, 1)
            README.write_text(
                f"{head}{START}\n{readme_table(found)}\n{END}{tail}", encoding="utf-8"
            )
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""
    block = readme.split(START, 1)[1].split(END, 1)[0] if START in readme and END in readme else ""
    listed = normalise(block)
    for m in found:
        if normalise(m.text.replace("|", "/")) not in listed:
            problems.append(f"{m.file}:{m.line}: \\{m.kind} not listed in README.md: {m.text[:80]}")
    built = "compile skipped (--no-compile)"
    if "--no-compile" not in argv:
        pages = compile_documents(problems)
        built = (
            "compile skipped (no tectonic)"
            if pages is None
            else "compiled: " + ", ".join(f"{d} {n} pages" for d, n in pages.items())
        )
    for p in problems:
        print(p, file=sys.stderr)
    print(
        f"{len(every)} files, {len(found)} placeholders, {len(keys)} bib keys; {built}; {len(problems)} problem(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
