# Paper outline (standalone, for discussion before the rewrite)

`overleaf/outline.tex` is a 7-page standalone outline of the paper (title options, storyline, RQ1-RQ3 with current
numbers, section and page plan, figures and tables, literature groups, questions). It is one self-contained file:
the number macros, the red `\PH{Name}` marks and Figure 1 (TikZ) are defined or drawn inside it. The number values
are frozen at the values of `dist/outline-overleaf-v2.zip` (2026-11-03); edit them in `outline.tex` if a value must change.

The folder `paper/outline/overleaf/` is the upload unit and holds exactly two files, `outline.tex` and `references.bib`.
Upload its contents to Overleaf, set the main document to `outline.tex` and the compiler to pdfLaTeX; BibTeX runs
automatically (style unsrtnat). Expect 7 pages and no Overfull box warnings.

Check (stdlib only; needs `tectonic` on PATH or in `~/.local/bin`):

    python3 paper/outline/build_outline.py           # copy the folder to paper/outline/build/overleaf/ and compile-check it
    python3 paper/outline/build_outline.py --check   # same check (accepted so old command lines still work)

The check fails on a failed compile, undefined references or citations, an overfull hbox above 1 pt, a page count other
than 7, any file in the folder besides `outline.tex` and `references.bib`, an `\input`, `\include` or `\includegraphics`
in `outline.tex`, or a non-ASCII byte. Build output goes to `paper/outline/build/` (git-ignored).

v1 (`dist/outline-overleaf-v1.zip`) is the version given to the user on 2026-11-02 and is kept unchanged; v2 changes the adversarial-case wording (outline.tex lines 135 and 215), carries the macros newly added to `paper/tables/numbers.tex`, and picks up the Task 18 changes to `fig1_architecture.tex` and the `references.bib` comment. Both zips stay unchanged as delivered versions, and no further zip is made.
