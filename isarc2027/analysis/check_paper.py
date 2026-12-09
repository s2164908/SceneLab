"""Submission checks for the double-blind paper: page limit, anonymity scan and PDF title.

Run after compiling the paper; it must return 0 before submission:

    python -m analysis.check_paper --pdf <build dir>/main.pdf \
        --denylist paper/anonymity_denylist.txt --max-pages 8 --final

``--tex-dir`` defaults to ``overleaf/``, the folder holding the paper's only .tex file (R32).

``--final`` is for the pre-submission check (Task 15). Without it (drafts) the
checks above are unchanged and a clean draft returns 0. With it, these are also
reported as problems (exit 1), for every ``*.tex`` file under ``--tex-dir``:

- a ``\\PH{`` placeholder call remaining in the source: ``\\PH``, optional
  whitespace (newlines included), then ``{`` (reported once per line as
  ``path:LINE: placeholder \\PH{ remains``, LINE being the line of ``\\PH``);
- an inclusion of the placeholder macro file ``placeholders`` / ``placeholders.tex``
  (spaces inside the braces allowed; reported as ``path: includes placeholders.tex``):
  ``\\input{..}``, ``\\include{..}``, bare ``\\input placeholders``,
  ``\\usepackage[..]{..}`` / ``\\RequirePackage{..}`` (also in a package list), and the
  ``import`` package's ``\\import{dir}{..}``, ``\\subimport``, ``\\inputfrom`` and
  ``\\includefrom`` (``sub`` and starred forms too).

Both are matched even inside TeX comments, to be conservative. The macro's own
definition is not flagged: a ``\\PH`` directly after ``\\newcommand``,
``\\renewcommand``, ``\\providecommand``, ``\\DeclareRobustCommand`` (starred, with
or without ``{``) or ``\\def`` / ``\\gdef`` / ``\\edef`` / ``\\xdef``.

Denylist file format (UTF-8 text, one rule per line):

- Blank lines and lines whose first non-space character is ``#`` are ignored.
- A line starting with ``re:`` is a Python regular expression (the rest of the
  line, leading/trailing whitespace stripped), matched with ``re.IGNORECASE``;
  used e.g. for e-mail rules. An invalid regex raises ``ValueError`` naming the
  line number; it is never silently skipped.
- A line starting with ``pdf:`` is a literal phrase (the rest of the line,
  stripped; it must not be empty, else ``ValueError`` naming the line number) that
  is checked only where the paper is typeset: the PDF's extracted text and its
  metadata, not the ``*.tex``/``*.bib`` sources. Used for a word that may appear in
  macro names, comments and generated notes but must not be printed (R323: the
  system name).
- Any other line is a literal phrase (stripped), matched case-insensitively as a
  substring.
- Matching is whitespace-insensitive: runs of whitespace (spaces, tabs,
  newlines) in the scanned text and inside literal phrases are collapsed to one
  space first, so a name broken across a TeX/PDF line ("Xaviel\\nZorvath") is
  still found. Regexes are matched against the same collapsed text.
- Before collapsing, all scanned text (sources, PDF text, metadata) is
  NFKC-normalised, so ligature glyphs (e.g. U+FB01 "fi") match plain letters.
- TeX sources only, before that: ``~`` becomes a space and the backslash of
  ``\\_ \\& \\% \\# \\$`` is dropped, so ``Xaviel~Zorvath`` and
  ``SceneLab\\_Prototype`` are found.
- A ``re:`` rule that can match the empty string (including a bare ``re:``)
  raises ``ValueError`` naming the line number, since it would match everywhere.

Scanned: every ``*.tex`` and ``*.bib`` file under ``--tex-dir`` (recursively),
the PDF's extracted text, and the PDF metadata fields Author, Creator, Title,
Subject and Keywords (``pdf:`` rules: only the PDF text and metadata, not the
sources). The PDF text is scanned twice: as extracted, and with words hyphenated
across a line break joined again (``Scene-`` / ``Lab`` becomes ``SceneLab``).

Space-free pass (R327): pypdf often drops the spaces between typeset words
("UniversityofQorrin"), so a multi-word literal rule could miss a printed name.
Each literal rule (plain or ``pdf:``) whose phrase contains whitespace is
therefore also matched with all whitespace removed from both sides: the phrase
(``Xaviel Zorvath`` becomes ``XavielZorvath``) against the PDF text with every
whitespace character, line breaks included, and the invisible characters U+00AD
(soft hyphen), U+200B-U+200D, U+2060 and U+FEFF removed after NFKC normalisation,
case-insensitively. This is done for both PDF text variants above (as extracted
and de-hyphenated). It is in addition to the normal matching, so it can only add
findings, and a hit is reported exactly like a normal hit of that rule in the PDF
text (``<pdf> text: "Xaviel Zorvath"``). Not affected: single-word literal rules,
``re:`` rules, the ``*.tex``/``*.bib`` sources and the PDF metadata (metadata
strings are stored as written by hyperref, not rebuilt from glyph positions, so
their spaces are not lost).

PDF title (R93): the PDF metadata Title must equal the text of ``\\title{..}`` in
the ``*.tex`` sources, so that a stale ``pdftitle`` in ``\\hypersetup`` is caught.
``\\title`` is found outside TeX comments (``\\titlepage``, ``\\subtitle`` etc. are
not it; an optional ``[..]`` short title is skipped) and its balanced argument is
turned into text: ``\\thanks{..}`` is dropped, ``\\texorpdfstring{..}{..}`` gives its
second argument, ``\\\\``, ``\\newline`` and control spaces (``\\ \\, \\; \\: \\!``)
become a space, ``\\-`` is dropped, the TeX escapes above are undone, other command
names are dropped (their arguments kept) and braces removed. Other markup (math,
accents, ``\\LaTeX``) is not converted, so such a title is reported as differing;
give it a ``\\texorpdfstring``. Both sides are NFKC-normalised, whitespace is
collapsed and the ends are stripped before an exact comparison. Reported: a PDF
without a Title, a different Title, more than one distinct ``\\title``, an
unclosed ``\\title`` argument and a ``\\title`` whose argument cannot be read.
Sources without ``\\title`` are not checked.
"""

from __future__ import annotations

import argparse
import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path

from pypdf import PdfReader

METADATA_FIELDS = ("/Author", "/Creator", "/Title", "/Subject", "/Keywords")
SOURCE_SUFFIXES = (".tex", ".bib")
DEFAULT_TEX_DIR = Path(__file__).resolve().parent.parent / "overleaf"

_WS = re.compile(r"\s+")
_TEX_ESCAPED = re.compile(r"\\([_&%#$])")


# A hyphen at a line break between two letters, as TeX hyphenation leaves it in the PDF text.
_LINE_HYPHEN = re.compile(r"(?<=[^\W\d_])-[ \t]*\r?\n\s*(?=[^\W\d_])")


def _dehyphenate(text: str) -> str:
    """Join words hyphenated across a line break ("Scene-\\nLab" -> "SceneLab")."""
    return _LINE_HYPHEN.sub("", text)


def _collapse(text: str) -> str:
    return _WS.sub(" ", unicodedata.normalize("NFKC", text))


# A \PH call: \PH, optional whitespace (newlines included), then "{".
_PH_CALL = re.compile(r"\\PH\s*\{")
# Text right before \PH that makes it the macro's definition, not a call (searched in a short window).
_PH_DEFINITION = re.compile(
    r"(?:\\(?:re)?newcommand|\\providecommand|\\DeclareRobustCommand)\*?\s*\{?\s*\Z|\\[gex]?def\s*\Z"
)
_DEFINITION_WINDOW = 64
_PLACEHOLDER_FILE = r"placeholders(?:\.tex)?"
_PLACEHOLDER_INCLUDE = re.compile(
    # \input{..}, \include{..}, \usepackage[..]{..}, \RequirePackage{..}; spaces inside braces allowed
    r"\\(?:input|include|usepackage|RequirePackage)\s*(?:\[[^\]]*\]\s*)?\{[^}]*"
    + _PLACEHOLDER_FILE
    + r"\s*\}"
    # import package: \import{dir}{file}, \subimport, \inputfrom, \includefrom (and sub*, starred)
    + r"|\\(?:sub)?(?:import|inputfrom|includefrom)\*?\s*\{[^}]*\}\s*\{[^}]*"
    + _PLACEHOLDER_FILE
    + r"\s*\}"
    # bare \input file
    + r"|\\input\s+[^\s{}%]*"
    + _PLACEHOLDER_FILE
    + r"(?![\w.\-/])"
)


def find_placeholder_problems(sources: Sequence[Path]) -> list[str]:
    """Findings for ``--final``: remaining ``\\PH{`` calls and includes of placeholders.tex."""
    problems: list[str] = []
    for source in sources:
        if Path(source).suffix != ".tex":
            continue
        text = Path(source).read_text(encoding="utf-8", errors="replace")
        lines = sorted(
            {
                text.count("\n", 0, match.start()) + 1
                for match in _PH_CALL.finditer(text)
                if not _PH_DEFINITION.search(
                    text, max(0, match.start() - _DEFINITION_WINDOW), match.start()
                )
            }
        )
        problems.extend(f"{source}:{lineno}: placeholder \\PH{{ remains" for lineno in lines)
        if _PLACEHOLDER_INCLUDE.search(text):
            problems.append(f"{source}: includes placeholders.tex")
    return problems


def _untex(text: str) -> str:
    """Undo TeX escapes that would hide a token: ``~`` and ``\\_ \\& \\% \\# \\$``."""
    return _TEX_ESCAPED.sub(r"\1", text.replace("~", " "))


# \title itself (not \titlepage, \subtitle), an optional [short title], then the opening brace.
_TITLE_CMD = re.compile(r"\\title(?![A-Za-z@])\s*(?:\[[^\]]*\]\s*)?\{")
_THANKS_CMD = re.compile(r"\\thanks\s*\{")
_TEXORPDF_CMD = re.compile(r"\\texorpdfstring\s*\{")
_TITLE_TOKEN = re.compile(r"\\title(?![A-Za-z@])")
# A % preceded by an even number of backslashes starts a comment.
_TEX_COMMENT = re.compile(r"((?:^|[^\\])(?:\\\\)*)%.*")
# Line breaks and control spaces become a space; a discretionary hyphen is dropped.
_TEX_SPACE = re.compile(r"\\\\(?:\[[^\]]*\])?|\\newline(?![A-Za-z@])|\\[ ,;:!]")
_TEX_HYPHEN = re.compile(r"\\-")
_TEX_COMMAND = re.compile(r"\\[A-Za-z@]+\*?")


def _strip_tex_comments(text: str) -> str:
    return "\n".join(_TEX_COMMENT.sub(r"\1", line) for line in text.split("\n"))


def _braced(text: str, start: int) -> str | None:
    """Text from ``start`` (just after a ``{``) to its matching ``}``; None if unclosed."""
    depth = 1
    i = start
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:i]
        i += 1
    return None


def _title_text(tex: str) -> str:
    """Plain text of a \\title argument (see module docstring)."""
    while (match := _THANKS_CMD.search(tex)) is not None:
        body = _braced(tex, match.end())
        end = len(tex) if body is None else match.end() + len(body) + 1
        tex = tex[: match.start()] + tex[end:]
    # \texorpdfstring{TeX}{PDF}: the PDF metadata gets the second argument.
    while (match := _TEXORPDF_CMD.search(tex)) is not None:
        first = _braced(tex, match.end())
        second_open = None if first is None else re.match(r"\s*\{", tex[match.end() + len(first) + 1 :])
        if second_open is None:
            break
        start = match.end() + len(first) + 1 + second_open.end()
        second = _braced(tex, start)
        if second is None:
            break
        tex = tex[: match.start()] + second + tex[start + len(second) + 1 :]
    tex = _TEX_HYPHEN.sub("", _TEX_SPACE.sub(" ", tex))
    tex = _TEX_COMMAND.sub("", _untex(tex))
    return _collapse(tex.replace("{", "").replace("}", "")).strip()


def find_title_problems(sources: Sequence[Path], pdf: Path) -> list[str]:
    """Findings when the PDF metadata Title differs from the sources' \\title; [] means it matches."""
    titles: list[str] = []
    problems: list[str] = []
    for source in sources:
        if Path(source).suffix != ".tex":
            continue
        text = _strip_tex_comments(Path(source).read_text(encoding="utf-8", errors="replace"))
        found = 0
        for match in _TITLE_CMD.finditer(text):
            found += 1
            body = _braced(text, match.end())
            if body is None:
                problems.append(f"{source}: \\title argument is not closed")
            else:
                titles.append(_title_text(body))
        if len(_TITLE_TOKEN.findall(text)) > found:
            problems.append(f"{source}: a \\title whose argument cannot be read")
    distinct = list(dict.fromkeys(titles))
    if problems or not distinct:
        return problems
    if len(distinct) > 1:
        return ["more than one \\title in the sources: " + ", ".join(repr(t) for t in distinct)]
    expected = distinct[0]
    value = (PdfReader(pdf).metadata or {}).get("/Title")
    actual = "" if value is None else _collapse(str(value)).strip()
    if not actual:
        return [f"{pdf}: PDF metadata has no Title (\\title is {expected!r})"]
    if actual != expected:
        return [f"{pdf}: PDF metadata Title {actual!r} differs from \\title {expected!r}"]
    return []


def page_count(pdf: Path) -> int:
    return len(PdfReader(pdf).pages)


def _load_rules(denylist: Path) -> list[tuple[str, re.Pattern[str], bool]]:
    """Return (label, compiled pattern, pdf_only) per rule; label is the finding's rule text."""
    rules: list[tuple[str, re.Pattern[str], bool]] = []
    text = Path(denylist).read_text(encoding="utf-8")
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("re:"):
            pattern = line[3:].strip()
            try:
                compiled = re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"{denylist}: line {lineno}: invalid regex {pattern!r}: {exc}") from exc
            if compiled.search("") is not None:
                raise ValueError(
                    f"{denylist}: line {lineno}: regex {pattern!r} can match the empty string"
                )
            rules.append((f"re:{pattern}", compiled, False))
        elif line.startswith("pdf:"):
            phrase = _collapse(line[4:].strip())
            if not phrase:
                raise ValueError(f"{denylist}: line {lineno}: empty pdf: phrase")
            rules.append((f'pdf:"{phrase}"', re.compile(re.escape(phrase), re.IGNORECASE), True))
        else:
            phrase = _collapse(line)
            rules.append((f'"{phrase}"', re.compile(re.escape(phrase), re.IGNORECASE), False))
    return rules


def _scan(text: str, where: str, rules: list[tuple[str, re.Pattern[str], bool]]) -> set[str]:
    collapsed = _collapse(text)
    found: set[str] = set()
    for label, compiled, _pdf_only in rules:
        match = compiled.search(collapsed)
        if match is None:
            continue
        if label.startswith("re:"):
            found.add(f'{where}: {label} matched "{match.group(0)}"')
        else:
            found.add(f"{where}: {label}")
    return found


_LITERAL_LABEL = re.compile(r'(pdf:)?"(.*)"', re.DOTALL)
# Characters that are not whitespace but can sit invisibly between typeset words.
_INVISIBLE = re.compile("[\u00ad\u200b-\u200d\u2060\ufeff]")


def _space_free_rules(
    rules: list[tuple[str, re.Pattern[str], bool]],
) -> list[tuple[str, re.Pattern[str], bool]]:
    """Literal rules whose phrase has whitespace, as patterns for the phrase with it removed."""
    space_free: list[tuple[str, re.Pattern[str], bool]] = []
    for label, _pattern, pdf_only in rules:
        if label.startswith("re:"):
            continue
        # Literal labels are '"phrase"' or 'pdf:"phrase"' (see _load_rules); the phrase is collapsed.
        match = _LITERAL_LABEL.fullmatch(label)
        if match is None or bool(match.group(1)) != pdf_only:
            raise ValueError(f"unexpected literal rule label {label!r}")
        phrase = match.group(2)
        if _WS.search(phrase) is None:
            continue
        squeezed = _WS.sub("", phrase)
        space_free.append((label, re.compile(re.escape(squeezed), re.IGNORECASE), pdf_only))
    return space_free


def _scan_space_free(
    text: str, where: str, space_free: list[tuple[str, re.Pattern[str], bool]]
) -> set[str]:
    """The space-free pass (module docstring): all whitespace removed from the text."""
    squeezed = _INVISIBLE.sub("", _WS.sub("", _collapse(text)))
    return {f"{where}: {label}" for label, compiled, _ in space_free if compiled.search(squeezed)}


def find_identifying_tokens(sources: Sequence[Path], pdf: Path, denylist: Path) -> list[str]:
    """Sorted, de-duplicated findings (see module docstring); [] means clean."""
    rules = _load_rules(denylist)
    source_rules = [rule for rule in rules if not rule[2]]
    findings: set[str] = set()
    for source in sources:
        text = Path(source).read_text(encoding="utf-8", errors="replace")
        findings |= _scan(_untex(text), str(source), source_rules)
    reader = PdfReader(pdf)
    pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    space_free = _space_free_rules(rules)
    for variant in (pdf_text, _dehyphenate(pdf_text)):
        findings |= _scan(variant, f"{pdf} text", rules)
        findings |= _scan_space_free(variant, f"{pdf} text", space_free)
    metadata = reader.metadata or {}
    for field in METADATA_FIELDS:
        value = metadata.get(field)
        if value is not None:
            findings |= _scan(str(value), f"{pdf} metadata {field}", rules)
    return sorted(findings)


# Public names (PM R332) for other scanners that must match exactly like this one (e.g. the
# anonymous-export scan). Thin wrappers: same behaviour as the private helpers, which stay.
# A rule is (label, compiled pattern, pdf_only); label is the rule text at the start of a
# finding ('"phrase"', 'pdf:"phrase"' or 're:<pattern>').
Rule = tuple[str, re.Pattern[str], bool]


def load_rules(denylist: Path) -> list[Rule]:
    """Parse a denylist file (format in the module docstring) into rules.

    Raises ValueError naming the line for a bad rule (and OSError/UnicodeDecodeError if the file
    cannot be read).
    """
    return _load_rules(denylist)


def scan_text(text: str, where: str, rules: Sequence[Rule]) -> set[str]:
    """The set of findings for the rules that match ``collapse(text)``; empty set if none.

    A literal rule gives '<where>: <label>' (e.g. '<where>: "Xaviel Zorvath"'); a ``re:`` rule
    gives '<where>: re:<pattern> matched "<matched text>"'. Every rule given is applied, pdf-only
    ones included; for source text pass ``[r for r in rules if not r[2]]``, as
    ``find_identifying_tokens`` does. It does not untex (call ``untex(text)`` first for TeX or
    .bib source), de-hyphenate, or run the PDF space-free pass.
    """
    return _scan(text, where, list(rules))


def collapse(text: str) -> str:
    """NFKC-normalise and collapse runs of whitespace to one space, as before every match."""
    return _collapse(text)


def untex(text: str) -> str:
    """TeX source to scannable text: ``~`` becomes a space and ``\\_ \\& \\% \\# \\$`` lose the backslash."""
    return _untex(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--tex-dir", type=Path, default=DEFAULT_TEX_DIR)
    parser.add_argument("--denylist", type=Path, required=True)
    parser.add_argument("--max-pages", type=int, default=8)
    parser.add_argument(
        "--final",
        action="store_true",
        help="pre-submission mode: also fail on any remaining \\PH{ placeholder in the *.tex "
        "sources and on any inclusion of placeholders.tex (\\input, \\include, \\usepackage, \\import, ...)",
    )
    args = parser.parse_args(argv)

    sources = sorted(
        p for p in args.tex_dir.rglob("*") if p.is_file() and p.suffix in SOURCE_SUFFIXES
    )
    problems = find_identifying_tokens(sources, args.pdf, args.denylist)
    problems.extend(find_title_problems(sources, args.pdf))
    pages = page_count(args.pdf)
    if pages > args.max_pages:
        problems.append(f"page count {pages} exceeds {args.max_pages}")
    if args.final:
        problems.extend(find_placeholder_problems(sources))
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
