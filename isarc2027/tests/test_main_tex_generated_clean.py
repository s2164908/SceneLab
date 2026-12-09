"""A6b: the generated blocks of overleaf/main.tex carry no internal words and no LaTeX comments.

Every block (in the body or parked after \\end{document}, in any order) is checked as it is committed. The macros'
descriptions live in data/derived/macros.tsv, one row per \\newcommand of the numbers block, from the same run."""

import re
from pathlib import Path

import pytest

from analysis import paper_numbers
from analysis.paper_numbers import HEADER, MACROS_TSV, MACROS_TSV_HEADER, Number, macros_tsv, numbers_tex
from analysis.tex_blocks import MAIN_TEX, read_blocks

REPO = Path(__file__).resolve().parent.parent
# internal usage no generated block may contain (PM rulings of A6b: item 4 and the follow-up): a lane's name ("Lane E",
# "lane-a"), a PM decision ("PM R248", "U41", "R105", "Q3") and a machine path. Usage, not the word: a macro name such
# as \WpSeventeenEvalEightOffLane (off the lane; an identifier, A6b item 3) is fine
INTERNAL = {
    "Lane <X>": re.compile(r"\bLane [A-Z]\b"),
    "lane-<x>": re.compile(r"\blane-[a-z]\b"),
    "PM R": re.compile(r"PM R"),
    "decision number": re.compile(r"\b[URQ]\d+\b"),
    "/mnt/": re.compile(r"/mnt/"),
    "/home/": re.compile(r"/home/"),
    "/data/": re.compile(r"/data/"),
    "SceneLab": re.compile(r"SceneLab", re.I),
}
_MACRO = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}")


def _blocks() -> dict[str, str]:
    return read_blocks((REPO / MAIN_TEX).read_text(encoding="utf-8"))


def comment_start(line: str) -> int:
    """Index of the ``%`` that starts the line's LaTeX comment (one not escaped by an odd run of backslashes); -1."""
    for match in re.finditer("%", line):
        backslashes = len(line[: match.start()]) - len(line[: match.start()].rstrip("\\"))
        if backslashes % 2 == 0:
            return match.start()
    return -1


@pytest.mark.parametrize(
    ("line", "index"),
    [("a % b", 2), ("90\\% done", -1), ("\\\\% c", 2), ("x\\%y%z", 4), ("%", 0), ("\\newcommand{\\A}{1}", -1)],
)
def test_comment_start(line, index):
    assert comment_start(line) == index


@pytest.mark.parametrize(
    ("text", "word"),
    [("Lane E's runs", "Lane <X>"), ("branch lane-a", "lane-<x>"), ("PM R248", "PM R"), ("(U41)", "decision number"),
     ("R105,", "decision number"), ("Q3", "decision number"), ("/mnt/cold/x", "/mnt/"), ("/home/x", "/home/")],
)
def test_the_patterns_catch_internal_usage(text, word):
    assert INTERNAL[word].search(text)


@pytest.mark.parametrize("text", ["\\WpSeventeenEvalEightOffLane", "RQ1", "F13", "the lane edge", "heldout-01", "W2-VIS"])
def test_the_patterns_leave_paper_words(text):
    assert not [word for word, pattern in INTERNAL.items() if pattern.search(text)]


def test_the_committed_main_tex_has_the_generated_blocks():
    assert "numbers" in _blocks() and len(_blocks()) >= 2


@pytest.mark.parametrize("word", sorted(INTERNAL))
def test_no_generated_block_has_an_internal_word(word):
    hits = {name: INTERNAL[word].findall(body) for name, body in _blocks().items()}
    assert {name: found for name, found in hits.items() if found} == {}


def test_no_generated_block_has_a_comment_but_the_numbers_header():
    """The marker lines are outside the block text (tex_blocks); the only comment left is the numbers block's header
    as its first line."""
    found = []
    for name, body in _blocks().items():
        for number, line in enumerate(body.splitlines(), 1):
            if comment_start(line) >= 0 and not (name == "numbers" and number == 1 and line == HEADER):
                found.append((name, number, line[:80]))
    assert found == []
    assert _blocks()["numbers"].splitlines()[0] == HEADER


def test_the_numbers_block_is_header_and_bare_macros():
    lines = _blocks()["numbers"].splitlines()
    assert lines[0] == HEADER and all(_MACRO.fullmatch(line) for line in lines[1:])


def test_macros_tsv_has_one_row_per_macro_with_its_value():
    rows = [line.split("\t") for line in (REPO / MACROS_TSV).read_text(encoding="utf-8").splitlines()]
    assert tuple(rows[0]) == MACROS_TSV_HEADER and all(len(row) == 3 for row in rows)
    macros = [_MACRO.fullmatch(line).groups() for line in _blocks()["numbers"].splitlines()[1:]]
    assert sum(body.count("\\newcommand") for body in _blocks().values()) == len(macros) == len(rows) - 1
    assert [(name, value) for name, value, _ in rows[1:]] == macros  # same names, values and order
    assert all(description for _, _, description in rows[1:])


def test_numbers_tex_writes_no_meaning_and_macros_tsv_does():
    numbers = (
        Number("AlphaCount", "x.json", ("n",), "int", 0, "WP3 count (PM R1; Lane E)"),
        Number("BetaShare", "x.json", ("p",), "pct", 1, ""),
    )
    derived = {"x.json": {"n": 12345, "p": 50}}
    assert numbers_tex(derived, numbers) == (
        f"{HEADER}\n\\newcommand{{\\AlphaCount}}{{12\\,345}}\n\\newcommand{{\\BetaShare}}{{50.0\\%}}\n"
    )
    assert macros_tsv(derived, numbers) == (
        "name\tvalue\tdescription\nAlphaCount\t12\\,345\tWP3 count (PM R1; Lane E)\nBetaShare\t50.0\\%\t\n"
    )


def test_a_tab_in_a_meaning_is_refused():
    numbers = (Number("AlphaCount", "x.json", ("n",), "int", 0, "a\tb"),)
    with pytest.raises(paper_numbers.PaperNumberError, match="tab"):
        macros_tsv({"x.json": {"n": 1}}, numbers)
