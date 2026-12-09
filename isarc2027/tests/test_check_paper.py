"""Tests for analysis.check_paper: page count, anonymity scan and PDF title."""

import re
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from analysis.check_paper import (
    METADATA_FIELDS,
    _dehyphenate,
    _load_rules,
    find_identifying_tokens,
    find_title_problems,
    main,
    page_count,
)

DENYLIST = """\
# Anonymity denylist (mirrors the paper team's real one)

Yvaro Zenthic
Xaviel Zorvath
Zenthic, Y
Zorvath, X
University of Qorrin
UQZR
Qorrin.edu
s2164908
yzen0000
SceneLab_Prototype
SceneLab_ISARC2027
github.com/s2164908
pdf:SceneLab
re:[a-z0-9._%+-]+@(?:[a-z0-9-]+\\.)*qorrin\\.edu\\.au
"""


def make_pdf(path: Path, pages: int = 1, metadata: dict[str, str] | None = None) -> Path:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    if metadata:
        writer.add_metadata(metadata)
    with open(path, "wb") as f:
        writer.write(f)
    return path


@pytest.fixture
def denylist(tmp_path: Path) -> Path:
    path = tmp_path / "denylist.txt"
    path.write_text(DENYLIST, encoding="utf-8")
    return path


@pytest.fixture
def clean_pdf(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "clean.pdf")


def write_tex(tmp_path: Path, text: str, name: str = "main.tex") -> Path:
    tex_dir = tmp_path / "paper"
    tex_dir.mkdir(exist_ok=True)
    path = tex_dir / name
    path.write_text(text, encoding="utf-8")
    return path


def test_denylisted_token_in_pdf_metadata_is_found(tmp_path, denylist):
    pdf = make_pdf(tmp_path / "a.pdf", metadata={"/Author": "s2164908"})
    findings = find_identifying_tokens([], pdf, denylist)
    assert len(findings) == 1
    assert "metadata /Author" in findings[0]
    assert "s2164908" in findings[0]


def test_other_metadata_fields_are_scanned(tmp_path, denylist):
    pdf = make_pdf(
        tmp_path / "a.pdf",
        metadata={"/Creator": "UQZR LaTeX", "/Title": "by Xaviel Zorvath", "/Keywords": "yzen0000"},
    )
    findings = find_identifying_tokens([], pdf, denylist)
    assert any("metadata /Creator" in f for f in findings)
    assert any("metadata /Title" in f for f in findings)
    assert any("metadata /Keywords" in f for f in findings)


def test_author_name_in_tex_is_found(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "\\author{Xaviel Zorvath}\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert findings == [f'{tex}: "Xaviel Zorvath"']


def test_author_name_split_across_newline_is_found(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "\\author{Xaviel\n   Zorvath}\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert findings == [f'{tex}: "Xaviel Zorvath"']


def test_github_link_in_tex_is_found(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "\\url{https://github.com/s2164908/x}\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert any('"github.com/s2164908"' in f for f in findings)
    assert all(f.startswith(f"{tex}: ") for f in findings)


def test_matching_is_case_insensitive(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "University OF qorrin\n")
    assert find_identifying_tokens([tex], clean_pdf, denylist) == [f'{tex}: "University of Qorrin"']


def test_email_regex_rule_matches(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "Contact: someone@uni.qorrin.edu.au\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert any(
        "re:" in f and "qorrin" in f and '"someone@uni.qorrin.edu.au"' in f for f in findings
    )


def test_system_name_in_sources_is_clean_but_prototype_is_found(tmp_path, denylist, clean_pdf):
    ok = write_tex(tmp_path, "SceneLab generates scenes.\n", "ok.tex")
    assert find_identifying_tokens([ok], clean_pdf, denylist) == []
    bad = write_tex(tmp_path, "See SceneLab_Prototype.\n", "bad.tex")
    assert find_identifying_tokens([bad], clean_pdf, denylist) == [f'{bad}: "SceneLab_Prototype"']


def test_comments_and_blank_lines_in_denylist_are_ignored(tmp_path, clean_pdf):
    deny = tmp_path / "d.txt"
    deny.write_text("# secret\n\n   \n  # also comment\nreal\n", encoding="utf-8")
    tex = write_tex(tmp_path, "secret also comment real\n")
    assert find_identifying_tokens([tex], clean_pdf, deny) == [f'{tex}: "real"']


def test_invalid_regex_raises_value_error_with_line_number(tmp_path, clean_pdf):
    deny = tmp_path / "d.txt"
    deny.write_text("# c\nfine\nre:(unclosed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 3"):
        find_identifying_tokens([], clean_pdf, deny)


def test_findings_are_sorted_and_deduplicated(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "s2164908 s2164908 yzen0000\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert findings == sorted(set(findings))
    assert len(findings) == 2


def test_page_count(tmp_path):
    assert page_count(make_pdf(tmp_path / "p.pdf", pages=3)) == 3


def _cli(tmp_path: Path, pdf: Path, denylist: Path, *extra: str) -> int:
    return main(
        ["--pdf", str(pdf), "--tex-dir", str(tmp_path / "paper"),
         "--denylist", str(denylist), *extra]
    )


def test_page_limit(tmp_path, denylist, capsys):
    write_tex(tmp_path, "clean\n")
    assert _cli(tmp_path, make_pdf(tmp_path / "eight.pdf", pages=8), denylist, "--max-pages", "8") == 0
    assert _cli(tmp_path, make_pdf(tmp_path / "nine.pdf", pages=9), denylist, "--max-pages", "8") == 1
    assert "page count 9 exceeds 8" in capsys.readouterr().out


def test_default_max_pages_is_eight(tmp_path, denylist):
    write_tex(tmp_path, "clean\n")
    assert _cli(tmp_path, make_pdf(tmp_path / "nine.pdf", pages=9), denylist) == 1
    assert _cli(tmp_path, make_pdf(tmp_path / "eight.pdf", pages=8), denylist) == 0


def test_clean_files_pass(tmp_path, denylist, clean_pdf, capsys):
    tex = write_tex(tmp_path, "\\section{Intro}\nSceneLab is anonymous.\n")
    assert find_identifying_tokens([tex], clean_pdf, denylist) == []
    assert _cli(tmp_path, clean_pdf, denylist) == 0
    assert capsys.readouterr().out == ""


def test_cli_scans_tex_and_bib_recursively_and_reports(tmp_path, denylist, clean_pdf, capsys):
    write_tex(tmp_path, "clean\n")
    sub = tmp_path / "paper" / "sections"
    sub.mkdir()
    (sub / "01.tex").write_text("by Yvaro Zenthic", encoding="utf-8")
    (tmp_path / "paper" / "refs.bib").write_text("note = {UQZR}", encoding="utf-8")
    (tmp_path / "paper" / "notes.md").write_text("Xaviel Zorvath", encoding="utf-8")
    assert _cli(tmp_path, clean_pdf, denylist) == 1
    out = capsys.readouterr().out
    assert "01.tex" in out and "Yvaro Zenthic" in out
    assert "refs.bib" in out and "UQZR" in out
    assert "notes.md" not in out


def test_tex_escapes_do_not_hide_tokens(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "\\author{Xaviel~Zorvath} See SceneLab\\_Prototype.\n")
    findings = find_identifying_tokens([tex], clean_pdf, denylist)
    assert findings == [f'{tex}: "SceneLab_Prototype"', f'{tex}: "Xaviel Zorvath"']


def test_ligature_glyphs_are_normalised(tmp_path, clean_pdf):
    deny = tmp_path / "d.txt"
    deny.write_text("first office\n", encoding="utf-8")
    tex = write_tex(tmp_path, "\ufb01rst o\ufb03ce\n")
    assert find_identifying_tokens([tex], clean_pdf, deny) == [f'{tex}: "first office"']


def make_text_pdf(path: Path, text: str) -> Path:
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    # Each "\n" in text starts a new text line on the page.
    shown = " 0 -14 Td ".join(f"({line}) Tj" for line in text.split("\n"))
    stream.set_data(f"BT /F1 12 Tf 72 720 Td {shown} ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def test_denylisted_token_in_pdf_body_text_is_found(tmp_path, denylist):
    pdf = make_text_pdf(tmp_path / "t.pdf", "Written by s2164908 here")
    assert find_identifying_tokens([], pdf, denylist) == [f'{pdf} text: "s2164908"']


def test_clean_pdf_body_text_passes(tmp_path, denylist):
    pdf = make_text_pdf(tmp_path / "t.pdf", "The system is anonymous")
    assert find_identifying_tokens([], pdf, denylist) == []


def test_pdf_rule_finds_the_system_name_in_pdf_text_case_insensitively(tmp_path, denylist):
    # R323: the system name must not be typeset.
    pdf = make_text_pdf(tmp_path / "t.pdf", "3 SCENELAB and more")
    assert find_identifying_tokens([], pdf, denylist) == [f'{pdf} text: pdf:"SceneLab"']


@pytest.mark.parametrize("field", METADATA_FIELDS)
def test_pdf_rule_finds_the_system_name_in_every_metadata_field(tmp_path, denylist, field):
    pdf = make_pdf(tmp_path / "a.pdf", metadata={field: "SceneLab scenes"})
    assert find_identifying_tokens([], pdf, denylist) == [f'{pdf} metadata {field}: pdf:"SceneLab"']


def test_dehyphenate_joins_words_split_at_a_line_break():
    assert _dehyphenate("Scene-\nLab and Scene-  \n  Lab") == "SceneLab and SceneLab"
    assert _dehyphenate("well-known, 3-\n4, x-\n") == "well-known, 3-\n4, x-\n"


def test_system_name_hyphenated_across_pdf_lines_is_found(tmp_path, denylist):
    pdf = make_text_pdf(tmp_path / "t.pdf", "In Scene-\nLab here")
    assert find_identifying_tokens([], pdf, denylist) == [f'{pdf} text: pdf:"SceneLab"']


# R327: pypdf may drop the spaces between typeset words; multi-word literal rules are also
# matched space-free against the PDF text.
@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("byXavielZorvathhere", '"Xaviel Zorvath"'),
        ("attheUniversityofQorrin.", '"University of Qorrin"'),
        ("YVAROZENTHIC", '"Yvaro Zenthic"'),
        ("seeZenthic,Y.2025", '"Zenthic, Y"'),
        # across a PDF text line break, and hyphenated across one
        ("Universityof\nQorrin", '"University of Qorrin"'),
        ("Univer-\nsityofQorrin", '"University of Qorrin"'),
    ],
)
def test_multi_word_rule_matches_pdf_text_with_swallowed_spaces(tmp_path, denylist, text, label):
    pdf = make_text_pdf(tmp_path / "t.pdf", text)
    assert find_identifying_tokens([], pdf, denylist) == [f"{pdf} text: {label}"]


def test_multi_word_pdf_rule_matches_space_free(tmp_path):
    deny = tmp_path / "d.txt"
    deny.write_text("pdf:Scene  Lab\tPro\n", encoding="utf-8")
    pdf = make_text_pdf(tmp_path / "t.pdf", "theSCENELABPROsystem")
    assert find_identifying_tokens([], pdf, deny) == [f'{pdf} text: pdf:"Scene Lab Pro"']


def test_space_free_hit_and_normal_hit_give_one_finding(tmp_path, denylist):
    pdf = make_text_pdf(tmp_path / "t.pdf", "Xaviel Zorvath and XavielZorvath")
    assert find_identifying_tokens([], pdf, denylist) == [f'{pdf} text: "Xaviel Zorvath"']


def test_single_word_and_regex_rules_are_not_matched_space_free(tmp_path):
    deny = tmp_path / "d.txt"
    deny.write_text("s2164908\npdf:SceneLab\nre:ab+c\nre:foo bar\n", encoding="utf-8")
    pdf = make_text_pdf(tmp_path / "t.pdf", "s216 4908, Scene Lab, ab bc, foobar")
    assert find_identifying_tokens([], pdf, deny) == []


def test_sources_and_metadata_are_not_matched_space_free(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "XavielZorvath at the UniversityofQorrin\n")
    bib = write_tex(tmp_path, "@misc{a, author={YvaroZenthic}}\n", "refs.bib")
    assert find_identifying_tokens([tex, bib], clean_pdf, denylist) == []
    pdf = make_pdf(tmp_path / "m.pdf", metadata={"/Author": "XavielZorvath"})
    assert find_identifying_tokens([], pdf, denylist) == []


REPO = Path(__file__).resolve().parent.parent
REAL_DENYLIST = REPO / "paper" / "anonymity_denylist.txt"


def test_the_real_denylist_catches_names_typeset_without_spaces(tmp_path):
    # R327: the space-free pass, plus the single-word fallback "Xaviel".
    pdf = make_text_pdf(tmp_path / "t.pdf", "byXavielZorvathhere\nUniversityofQorrin")
    assert find_identifying_tokens([], pdf, REAL_DENYLIST) == sorted(
        [
            f'{pdf} text: "Xaviel Zorvath"',
            f'{pdf} text: "Xaviel"',
            f'{pdf} text: "University of Qorrin"',
        ]
    )
    tex = write_tex(tmp_path, "\\author{Xaviel}\n")
    assert find_identifying_tokens([tex], make_pdf(tmp_path / "b.pdf"), REAL_DENYLIST) == [
        f'{tex}: "Xaviel"'
    ]


def test_the_real_denylist_blocks_the_typeset_system_name_and_the_paper_sources_pass(tmp_path):
    # R323: the repository denylist must keep a pdf-only rule for the system name, and the
    # paper's sources (comments, macro names) must still scan clean under the source rules.
    rules = _load_rules(REPO / "paper" / "anonymity_denylist.txt")
    assert any(pdf_only and pattern.search("in scenelab") for _, pattern, pdf_only in rules)
    sources = sorted(
        p for p in (REPO / "overleaf").rglob("*") if p.is_file() and p.suffix in (".tex", ".bib")
    )
    assert REPO / "overleaf" / "main.tex" in sources
    blank = make_pdf(tmp_path / "blank.pdf")
    assert find_identifying_tokens(sources, blank, REPO / "paper" / "anonymity_denylist.txt") == []


def test_pdf_rule_does_not_scan_tex_or_bib_sources(tmp_path, denylist, clean_pdf):
    tex = write_tex(tmp_path, "% /mnt/cold/scenelab-isarc27/x\n\\newcommand{\\X}{1}% SceneLab note\n")
    bib = write_tex(tmp_path, "@misc{a, note={SceneLab}}\n", "refs.bib")
    assert find_identifying_tokens([tex, bib], clean_pdf, denylist) == []


def test_pdf_rule_other_rules_still_scan_sources(tmp_path, denylist):
    tex = write_tex(tmp_path, "SceneLab by Xaviel Zorvath\n")
    pdf = make_text_pdf(tmp_path / "t.pdf", "SceneLab")
    assert find_identifying_tokens([tex], pdf, denylist) == sorted(
        [f'{tex}: "Xaviel Zorvath"', f'{pdf} text: pdf:"SceneLab"']
    )


@pytest.mark.parametrize("rule", ["pdf:", "pdf:   "])
def test_empty_pdf_rule_is_rejected_with_line_number(tmp_path, clean_pdf, rule):
    deny = tmp_path / "d.txt"
    deny.write_text(f"# c\n{rule}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        find_identifying_tokens([], clean_pdf, deny)


@pytest.mark.parametrize("rule", ["re:", "re:   ", "re:a*", "re:(?:x)?"])
def test_regex_matching_empty_string_is_rejected(tmp_path, clean_pdf, rule):
    deny = tmp_path / "d.txt"
    deny.write_text(f"fine\n{rule}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        find_identifying_tokens([], clean_pdf, deny)


def test_final_flag_flags_remaining_placeholder(tmp_path, denylist, clean_pdf, capsys):
    write_tex(tmp_path, "Intro.\nWe ran \\PH{n_runs} runs.\n")
    assert _cli(tmp_path, clean_pdf, denylist) == 0  # draft: placeholders allowed
    assert capsys.readouterr().out == ""
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 1
    out = capsys.readouterr().out
    assert "main.tex:2: placeholder \\PH{ remains" in out


def test_final_flag_flags_placeholders_include(tmp_path, denylist, clean_pdf, capsys):
    for line in (
        "\\input{placeholders}",
        "\\input{placeholders.tex}",
        "\\input {sections/placeholders}",
        "\\include{placeholders}",
    ):
        write_tex(tmp_path, f"\\documentclass{{article}}\n{line}\n")
        assert _cli(tmp_path, clean_pdf, denylist) == 0, line
        capsys.readouterr()
        assert _cli(tmp_path, clean_pdf, denylist, "--final") == 1, line
        assert "main.tex: includes placeholders.tex" in capsys.readouterr().out


def test_final_flag_passes_clean_final_paper(tmp_path, denylist, clean_pdf, capsys):
    write_tex(tmp_path, "\\input{sections/intro}\nWe ran 30 runs.\n")
    (tmp_path / "paper" / "sections").mkdir()
    (tmp_path / "paper" / "sections" / "intro.tex").write_text("Intro text.\n", encoding="utf-8")
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 0
    assert capsys.readouterr().out == ""


def test_final_flag_still_reports_anonymity_findings(tmp_path, denylist, clean_pdf, capsys):
    write_tex(tmp_path, "\\author{Xaviel Zorvath}\n")
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 1
    assert "Xaviel Zorvath" in capsys.readouterr().out


def test_final_does_not_flag_the_macro_definition_itself(tmp_path, denylist, clean_pdf):
    write_tex(tmp_path, "\\newcommand{\\PH}[1]{#1}\n", "placeholders.tex")
    write_tex(tmp_path, "clean\n")
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 0


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("We ran \\PH {n_runs} runs.\n", 1),
        ("We ran \\PH\t{n_runs} runs.\n", 1),
        ("Intro.\nWe ran \\PH\n  {n_runs} runs.\n", 2),
        ("\\newcommand{\\PH}[1]{#1}\nWe ran \\PH{n} runs.\n", 2),
        ("\\newcommand{\\PH}[1]{#1} \\PH{n}\n", 1),
    ],
)
def test_final_flags_placeholder_with_whitespace_before_brace(
    tmp_path, denylist, clean_pdf, capsys, text, line
):
    write_tex(tmp_path, text)
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 1
    assert f"main.tex:{line}: placeholder \\PH{{ remains" in capsys.readouterr().out


@pytest.mark.parametrize(
    "definition",
    [
        "\\newcommand{\\PH}[1]{\\textcolor{red}{#1}}",
        "\\providecommand{\\PH}[1]{#1}",
        "\\renewcommand{\\PH}[1]{#1}",
        "\\newcommand\\PH[1]{#1}",
        "\\newcommand*{\\PH}[1]{#1}",
        "\\newcommand\\PH{x}",
        "\\def\\PH#1{#1}",
        "\\def\\PH{x}",
        "\\def\\PH {x}",
        "\\gdef\\PH{x}",
    ],
)
def test_final_does_not_flag_placeholder_definitions(tmp_path, denylist, clean_pdf, definition):
    write_tex(tmp_path, definition + "\n", "placeholders.tex")
    write_tex(tmp_path, "clean\n")
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 0


@pytest.mark.parametrize(
    "line",
    [
        "\\usepackage{placeholders}",
        "\\usepackage[draft]{placeholders}",
        "\\usepackage{xcolor,placeholders}",
        "\\import{sections/}{placeholders}",
        "\\import{./}{placeholders.tex}",
        "\\subimport{../}{placeholders}",
        "\\subimport*{x/}{placeholders}",
        "\\inputfrom{x/}{placeholders}",
        "\\input placeholders",
        "\\input placeholders.tex",
        "\\input sections/placeholders",
        "\\input placeholders % trailing comment",
        "\\input{placeholders }",
        "\\input{ placeholders.tex }",
        "\\input {placeholders\n}",
    ],
)
def test_final_flags_more_placeholder_include_forms(tmp_path, denylist, clean_pdf, capsys, line):
    write_tex(tmp_path, f"\\documentclass{{article}}\n{line}\n")
    assert _cli(tmp_path, clean_pdf, denylist) == 0, line
    capsys.readouterr()
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 1, line
    assert "main.tex: includes placeholders.tex" in capsys.readouterr().out


@pytest.mark.parametrize(
    "line",
    [
        "\\input{numbers}",
        "\\input{placeholders_old}",
        "\\input placeholdersX",
        "\\input placeholders.texx",
        "\\usepackage{xcolor}",
        "\\import{sections/}{intro}",
        "\\includegraphics{placeholders.png}",
    ],
)
def test_final_does_not_flag_other_includes(tmp_path, denylist, clean_pdf, line):
    write_tex(tmp_path, f"\\documentclass{{article}}\n{line}\n")
    assert _cli(tmp_path, clean_pdf, denylist, "--final") == 0, line


def test_tex_dir_defaults_to_the_overleaf_folder(tmp_path, monkeypatch, clean_pdf, capsys):
    # The repo's own sources are scanned when --tex-dir is left out (R32); a rule that only they contain proves it.
    from analysis import check_paper

    rule = tmp_path / "only_main_tex.txt"
    rule.write_text("Seeded Faults, Observed Faults and Rebuild Stability\n", encoding="utf-8")
    assert check_paper.DEFAULT_TEX_DIR == Path(check_paper.__file__).resolve().parent.parent / "overleaf"
    assert main(["--pdf", str(clean_pdf), "--denylist", str(rule)]) == 1
    assert '/main.tex: "Seeded Faults, Observed Faults and Rebuild Stability"' in capsys.readouterr().out


TITLE = "LLM-Generated Scenes: A Study of Physics \\& Verification"


def test_pdf_title_must_equal_tex_title(tmp_path, denylist, capsys):
    write_tex(tmp_path, f"\\title{{{TITLE}}}\n")
    good = make_pdf(tmp_path / "good.pdf", metadata={"/Title": "LLM-Generated Scenes: A Study of Physics & Verification"})
    assert find_title_problems([tmp_path / "paper" / "main.tex"], good) == []
    assert _cli(tmp_path, good, denylist) == 0
    old = make_pdf(tmp_path / "old.pdf", metadata={"/Title": "Grounded Feedback, Not More Agents"})
    assert _cli(tmp_path, old, denylist) == 1
    out = capsys.readouterr().out
    assert "PDF metadata Title" in out and "Grounded Feedback, Not More Agents" in out
    assert "LLM-Generated Scenes: A Study of Physics & Verification" in out


def test_missing_pdf_title_is_reported_when_tex_has_a_title(tmp_path, denylist, clean_pdf, capsys):
    write_tex(tmp_path, f"\\title{{{TITLE}}}\n")
    assert _cli(tmp_path, clean_pdf, denylist) == 1
    assert "PDF metadata has no Title" in capsys.readouterr().out


def test_no_tex_title_means_no_title_check(tmp_path, clean_pdf):
    tex = write_tex(tmp_path, "\\section{Intro}\n% \\title{Commented out}\n")
    assert find_title_problems([tex], clean_pdf) == []


@pytest.mark.parametrize(
    ("tex_title", "pdf_title"),
    [
        ("Robot Scenes\\\\ for Construction", "Robot Scenes for Construction"),
        ("Robot~Scenes for\nConstruction", "Robot Scenes for Construction"),
        ("Robot \\emph{Scenes} for {Construction}", "Robot Scenes for Construction"),
        ("Robot Scenes\\thanks{Funded by {X}.} for Construction", "Robot Scenes for Construction"),
        ("Robot Scenes for Construction", "  Robot  Scenes for\tConstruction "),
        ("Robot Scenes 100\\% \\_ \\#1", "Robot Scenes 100% _ #1"),
        ("Of\uFB01ce Scenes", "Office Scenes"),
        ("Robot Scenes % a comment with a brace {\nfor Construction", "Robot Scenes for Construction"),
        ("Robot Scenes\\\\% break, then a comment {\nfor Construction", "Robot Scenes for Construction"),
        ("Robot Scenes\\newline for Construction", "Robot Scenes for Construction"),
        ("Methods vs.\\ Baselines\\,and Robot\\-Scenes", "Methods vs. Baselines and RobotScenes"),
        ("\\texorpdfstring{$\\alpha$}{alpha}-Scenes for {Construction}", "alpha-Scenes for Construction"),
    ],
)
def test_tex_markup_is_removed_before_comparing(tmp_path, tex_title, pdf_title):
    tex = write_tex(tmp_path, f"\\title{{{tex_title}}}\n")
    pdf = make_pdf(tmp_path / "t.pdf", metadata={"/Title": pdf_title})
    assert find_title_problems([tex], pdf) == []


def test_title_comparison_ignores_commented_titles_and_other_commands(tmp_path):
    tex = write_tex(
        tmp_path,
        "% \\title{Old Title}\n\\titlepage\n\\title{New Title}\n\\subtitle{Not this}\n",
    )
    assert find_title_problems([tex], make_pdf(tmp_path / "n.pdf", metadata={"/Title": "New Title"})) == []
    assert find_title_problems([tex], make_pdf(tmp_path / "o.pdf", metadata={"/Title": "Old Title"})) != []


def test_short_title_is_skipped(tmp_path):
    tex = write_tex(tmp_path, "\\title[Short]{Robot Scenes for Construction}\n")
    pdf = make_pdf(tmp_path / "t.pdf", metadata={"/Title": "Robot Scenes for Construction"})
    assert find_title_problems([tex], pdf) == []


def test_unclosed_or_unreadable_title_is_reported(tmp_path, clean_pdf):
    unclosed = write_tex(tmp_path, "\\title{Robot Scenes\n", name="unclosed.tex")
    assert find_title_problems([unclosed], clean_pdf) == [f"{unclosed}: \\title argument is not closed"]
    unread = write_tex(tmp_path, "\\title Robot Scenes\n", name="unread.tex")
    assert find_title_problems([unread], clean_pdf) == [f"{unread}: a \\title whose argument cannot be read"]


def test_identical_titles_in_two_files_count_once(tmp_path):
    write_tex(tmp_path, "\\title{One}\n", name="a.tex")
    write_tex(tmp_path, "\\title{ One }\n", name="b.tex")
    pdf = make_pdf(tmp_path / "t.pdf", metadata={"/Title": "One"})
    assert find_title_problems(sorted((tmp_path / "paper").glob("*.tex")), pdf) == []


def test_two_different_tex_titles_are_reported(tmp_path):
    write_tex(tmp_path, "\\title{One}\n", name="a.tex")
    write_tex(tmp_path, "\\title{Two}\n", name="b.tex")
    pdf = make_pdf(tmp_path / "t.pdf", metadata={"/Title": "One"})
    problems = find_title_problems(sorted((tmp_path / "paper").glob("*.tex")), pdf)
    assert problems == ["more than one \\title in the sources: 'One', 'Two'"]


def test_invisible_characters_between_words_are_removed_in_the_space_free_pass(denylist):
    import analysis.check_paper as cp

    hits = cp._scan_space_free(
        "University\u200bof\u00adQorrin", "p text", cp._space_free_rules(cp._load_rules(denylist))
    )
    assert hits == {'p text: "University of Qorrin"'}


def test_space_free_rules_reject_an_unexpected_label():
    import analysis.check_paper as cp

    with pytest.raises(ValueError, match="unexpected literal rule label"):
        cp._space_free_rules([("Xaviel Zorvath", re.compile("x"), False)])


def test_public_names_have_stable_signatures_and_shapes(tmp_path, denylist):
    # PM R332: other scanners (A38, anonymous export) use these public names, not the private ones.
    import inspect

    import analysis.check_paper as cp

    sig = {name: str(inspect.signature(getattr(cp, name))) for name in
           ("load_rules", "scan_text", "collapse", "untex")}
    assert sig == {
        "load_rules": "(denylist: 'Path') -> 'list[Rule]'",
        "scan_text": "(text: 'str', where: 'str', rules: 'Sequence[Rule]') -> 'set[str]'",
        "collapse": "(text: 'str') -> 'str'",
        "untex": "(text: 'str') -> 'str'",
    }
    rules = cp.load_rules(denylist)
    assert rules == cp._load_rules(denylist)
    assert all(
        isinstance(label, str) and isinstance(pattern, re.Pattern) and isinstance(pdf_only, bool)
        for label, pattern, pdf_only in rules
    )
    assert any(pdf_only for _, _, pdf_only in rules)
    hits = cp.scan_text("by Xaviel\n  Zorvath, see SceneLab", "here", rules)
    assert isinstance(hits, set)
    assert hits == {'here: "Xaviel Zorvath"', 'here: pdf:"SceneLab"'}
    regex_hits = cp.scan_text("mail a.b@uni.qorrin.edu.au", "m", rules)
    assert 'm: "Qorrin.edu"' in regex_hits  # the literal rule; the re: rule's finding is below
    (regex_hit,) = [hit for hit in regex_hits if hit.startswith("m: re:")]
    assert regex_hit.endswith(' matched "a.b@uni.qorrin.edu.au"')
    source_rules = [rule for rule in rules if not rule[2]]
    assert cp.scan_text("SceneLab", "src", tuple(source_rules)) == set()
    assert cp.collapse("a \t\n b\ufb01") == "a bfi"
    assert cp.untex("Xaviel~Zorvath and SceneLab\\_Prototype 50\\%") == "Xaviel Zorvath and SceneLab_Prototype 50%"
    assert cp.untex(r"x\_y") == cp._untex(r"x\_y")
