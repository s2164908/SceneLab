# The SceneLab Stage 3.1 paper (LaTeX)

> **Layout in this repository.** Each document is one self-contained `main.tex` in its own folder, ready to upload to Overleaf as is: `overleaf/` (the paper, with `references.bib` and `references_extra.bib`) and `overleaf-supplement/` (the supplement). The section, table and supplement files named below were inlined into those two files; the text is unchanged. This Stage 3.1 draft was superseded by the ISARC 2027 paper in `isarc2027/overleaf/main.tex`.

**EDITABLE DRAFT until the operator's final confirmation; nothing here is frozen.** Retargeted on 31 Oct 2026 (the manager's request, an AI agent, lane A drafting)
from the retired Stage 3 study paper to the Stage 3.1 benchmark, for **ISARC 2027** (Odense, 28 Jun to 1 Jul 2027). The benchmark design is frozen at the
`stage31-rc0` tag, so the method sections are drafted now from the repository's documents. Results are placeholders until the gate (planned Tue 10 Nov 2026).

- **Venue facts (iaarc.org/isarc-2027, read 31 Oct 2026).** Full paper due **10 Dec 2026**; reviews 1 Feb 2027; notification 14 Mar 2027. Page limit **8 pages including
  references** at submission and 10 at camera-ready. **Double-blind**: no names, affiliations, acknowledgements, funding, logos or identifying links (no GitHub, no
  institute pages) before acceptance; neutral wording for self-citation; individual robot names hidden unless widespread (Jackal and Unity are fine). A preprint is allowed.
- **Rules kept from the earlier draft.** One LaTeX draft; every section title present; `\placeholder{}` for unfinished work; never marked final without the operator's yes;
  no invented numbers (each number cites its source in a `%` comment); lengths ignored for now.

## The outline (proposed 31 Oct 2026, for the manager and the operator)

| # | Section (file) | What it holds | State |
|---|---|---|---|
| Abstract | `00_abstract` | The benchmark, the grammar, the verifier, the protocol; results as placeholders | drafted, 2 placeholders |
| 1 | Introduction (`01_introduction`) | The construction motivation, the plan-time versus run-time gap, four design choices | drafted; construction mapping is a placeholder |
| 2 | Related Work (`02_related_work`) | Scene generation and its checks; scene sources; cost-controlled agent evaluation | drafted from the retired section; construction-automation work is a placeholder (no entries in the bibliography yet) |
| 3 | The Benchmark (`03_benchmark`) | Nine capabilities (Table I), the closed grammar, what the model decides, task truth, public versus sealed sets and the firewall | drafted from `grammar_v1`, plan sections 2 and 4 |
| 4 | Verification (`04_verification`) | Raw-byte recomputation, safety violation and predicted impact, the physics-driven audits and the momentum audit, unintended contact and the per-class threshold, determinism and tau, the strictness switches and the loophole review | drafted; the numbers RC1 sets are `\provisional`/placeholders |
| 5 | The Pipeline (`05_pipeline`) | Compile (3 samples), plan, execute (K=4), evolve, final selection, replay; Haiku as the subject and Opus for references; memory | drafted from the plan, `memory_v1` |
| 6 | The Protocol (`06_protocol`) | Code and data freezes, rehearsal, official run, one amendment, the memory comparison (MEV), the ten gate conditions | drafted from `gate_v1`, `memory_v1`, plan sections 4 and 5 |
| 7 | Results (`07_results`) | Development evidence (provisional); official run, replay, memory comparison, cost | placeholders only, except the labelled development evidence |
| 8 | Discussion (`08_discussion`) | The next stage's recursive memory as a direction (DEC-145; Reflexion, ExpeL, Voyager, STOP, ADAS), no result | drafted |
| 9 | Limitations (`09_limitations`) | The honest failure (capability 3), known physical failure rates, declared idealisations, detection limits, determinism, what the agents did | drafted from DEC-90, 95, 96, 112, 120 and the readouts |
| 10 | Conclusion (`10_conclusion`) | Design sentences final; results and future work placeholders | drafted |
| Statements | `11_statements` | AI-use disclosure, availability, acknowledgements (after acceptance) | placeholders |
| Supplement | `supplement.tex`, `supp/` | S1 grammar tables, S2 seeded failure classes, S3 decision register | stubs with placeholders |

**What happened to Studies 1 and 2.** Both are **dropped from the paper** (DEC-60 retired the studies). Their sections (`05_study1`, `06_study2`), the Stage 3 abstract, introduction, system, benchmark,
limitations, conclusion and statements, Supp. 1 to 13, Figs. 1 to 4 and Tables 1 and 2 are kept, unbuilt, in `retired/` so the text and the `%` source comments can be mined (for example the
related-work paragraphs or the Unity-version notes). Nothing in `retired/` is part of the build or the placeholder checks. A short appendix on the earlier engineering stages is possible if the
operator wants one; it is not in the outline.

## Review of e0417ba7 (S2, 31 Oct) and what was applied

All 17 fixes are in (`s31-a/paper-isarc-fixes`): the momentum-audit claim is torque-only within the friction cone and hazard-episode only, all RC1 momentum items are provisional, the
impulse gate is stated for capabilities 2 and 4 only, detection power is stated as measured for no class, tau is described as the merge of the nine hand-written references' five launches
and the eight valid Opus references' launches (capability 6's control episode excluded, capability 3 left out; DEC-131, DEC-136), the agent labels are explicit, the loophole review is
"sixteen findings, four high", DEC-133's post-goal fall and DEC-95/DEC-106/DEC-120 are in Limitations, Fig. 2 is re-scoped (the Opus calibration arm was not measured), the Intro examples are
possibilities with a placeholder for evidence, and the r3 thresholds are named in the comment. **One disagreement kept visible:** the review (and plan README line 327) says MEV-dev has 6 tasks;
`benchmarks/stage31/MEV-dev.json` has 18 (two per capability, as `memory_v1.md` says), so the paper says 18.

## Results tables (generated, not typed)

`paper/tools/results_tables.py` (31 Oct; under `paper/`, not `scripts/`, so it is not frozen by DEC-138) writes the results tables from the gate-week outputs, with no model and no worker:
the cell grid (capability x task set x seed: pass or fail and the outcome), the failure table with its classes, the gate checks and the MEV comparison. Inputs: E's `readout.json`, optionally
E's confirmed classes (`--classes`), the `stage31-gate/v1` record and the MEV `comparison.json`. Every table row is followed by a `%` comment naming the evidence path of each cell, a missing cell is
`\tbd`, and an incomplete comparison is a placeholder. The generated files are not `\input` by the paper until the real outputs exist. Dry-run on E's reference readout:

```bash
python3 paper/tools/results_tables.py --readout /data/scenelab-tmp/lane-e/rehdry/out/readout.json --out-dir /tmp/paper-tables   # a dry run; at gate time write into paper/tables/
```

## Open items (the manager and the operator)

1. **Template.** ISARC publishes its own Word and LaTeX templates (`ISARC_LaTeX_Paper_Template.zip` on the Author instructions page). This draft still uses IEEEtran conference, which builds
   here. Switching is a change of document class, the preamble and the author block. Downloading the template needs a go-ahead (a file from the internet); until then lengths are ignored.
2. **Page budget.** 8 pages with references. The current text compiles to 6 pages with placeholders still open, so the cut is certain: Section 4 and the supplement carry the detail to trim.
3. **Construction framing.** The mapping of the nine capabilities to site tasks is the operator's call (Intro, Abstract, Conclusion placeholders). The text claims simulation semantics only.
4. **Related work.** Section 2 was rewritten on 31 Oct with 32 references verified on a publisher, DOI or arXiv page. They live in `references_extra.bib` (keys `r-*`, each with a confidence comment and a DOI or arXiv id); `references.bib` stays generated from `docs/stage3/09_references.md` and its unverified entries are not cited. The published versions are cited (31 Oct): venue, pages and DOI come from the publisher, proceedings or Crossref record, named in each entry's comment; the few entries with no DOI or pages (ICLR, CVPR 2026) say why.
5. **Disclosure.** The AI-use statement and the data-availability wording (no identifying link) wait for the operator and ISARC's ethics statement.
6. **Anonymity check before submission.** The sealed-set author, reviews and replays are labelled as AI agents; no repository link, run path or account name may appear.


## Build

**Current size (compiled 26 Oct 2026, after lane B's DEC-54 to DEC-59 text):** the main text is **11 pages** against the 8-page limit
(lengths are ignored for now: the operator, 23 Oct), and the supplement is 9 pages.

**Engines.** Both build, with Times either way (`fonts.tex`):
- **pdfLaTeX** (Overleaf, PaperCept): T1 and newtx. This branch is not verified here: the worker has no pdfLaTeX.
- **XeTeX** (tectonic on the worker): fontspec with TeX Gyre Termes, named by file, and newtxmath. IEEEtran's `ptm` has no
  XeTeX font. `pdffonts` shows only TeX Gyre Termes and NewTX fonts. The four "Font shape `TU/ptm/...` undefined" warnings
  come from the class file itself, before `fonts.tex` loads, and change nothing.

Packages: IEEEtran, draftwatermark, cleveref, booktabs, multirow, xcolor, hyperref, cite, iftex, newtx (newtxtext and
newtxmath), fontspec under XeTeX, and TikZ/PGF with its standard libraries positioning, arrows.meta, fit and backgrounds.

**On the worker,** tectonic 0.17.0 is user-local at `~/.local/bin/tectonic`. It runs BibTeX itself. **Build in a scratch copy,
never inside the repository** (`paper/.gitignore` keeps outputs out of git if you do):

```bash
cp -r paper /tmp/paper-build && cd /tmp/paper-build && ~/.local/bin/tectonic -X compile main.tex --keep-logs
```

**With TeX Live:**

```bash
cd paper && latexmk -pdf main.tex
```

**The checks:**

```bash
python3 scripts/check_paper_tex.py
```

The source checks cover:
- brace and environment balance;
- inputs;
- `\ref` and `\cite` keys;
- every placeholder listed below.

`--update-readme` regenerates the table at the end of this file.

If tectonic is on PATH or at `~/.local/bin/tectonic`, the checker also compiles both documents in a temporary directory. It
fails on:
- a TeX error;
- an undefined reference or citation;
- a BibTeX error;
- an overfull box wider than 2 pt.

It prints the page counts. Without TeX the compile is skipped and said so; `--no-compile` skips it on purpose (the test suite
does). **Compile before every push.**

The bibliography is generated from [`docs/stage3/09_references.md`](../docs/stage3/09_references.md); hand-written entries go in
`references_extra.bib`:

```bash
python3 scripts/paper_refs_to_bib.py
```

## Layout (Stage 3.1)

| Path | What |
|---|---|
| `main.tex` | The paper: IEEEtran conference for now, ISARC 2027 (see Open items) |
| `sections/` | One file per section: `00_abstract` to `10_conclusion`, then `11_statements`; `tables/results_*.tex` are stubs that `paper/tools/results_tables.py` overwrites at gate time |
| `supplement.tex`, `supp/` | Supp. S1 to S3 (stubs) |
| `retired/` | The Stage 3 study paper, unbuilt: sections, supplement, figures, tables. Kept for provenance (DEC-60) |
| `macros.tex` | `\placeholder`, `\phval`, `\provisional`, `\tbd`, the DRAFT watermark, and the cell names |
| `references.bib` | Generated from 09 (157 entries: 29 @article or @inproceedings, the rest @misc); `references_extra.bib` holds the anonymised prior-work entry |

## Placeholder legend

| Macro | Renders as | Use |
|---|---|---|
| `\placeholder{what it waits for; owner; gate or date}` | A red-framed yellow box, a paragraph of its own, starting "PLACEHOLDER:" | Anything not written yet: a result, a figure with data, an operator decision |
| `\phval{short text}` | A small framed tag inline, `[short text]` | A value inside a sentence, a caption or a table row (for example the abstract's `[N_G]`) |
| `\provisional{text}` | Blue text with a superscript "prov" | Exists but may change: validation numbers before the G2a/G2b freeze, gate counts before Prereg-1, the model pending DEC-43's amendment |
| `\tbd` | A small red "tbd" | A table cell; the table's `\placeholder` in the section says what the whole table waits for |

## Retired Stage 3 drafting choices (23 Oct; kept for provenance, about the files in `retired/`)

1. **Sections as files.** Each section and supplement part is its own file, so owners can edit in parallel.
2. **Two placeholder macros.** `\placeholder` is a box and cannot sit inside a sentence, a caption or a table cell, so `\phval` serves there.
   Table cells use `\tbd`, with one `\placeholder` per table, to keep the index readable.
3. **Table 1's layout.** 06 §13 asks for column groups per family and track. Eleven columns times four groups do not fit a double column, so the
   rows are grouped by track, and DVC is split by family (apartment, yard, pooled). The full splits are Table S1 (Supp. 2). See the comment at
   the top of `tables/table1_main_results.tex`.
4. **The supplement as a separate document** (`supplement.tex`, onecolumn IEEEtran). The main text refers to it as "Supp. N" in plain text,
   without cross-document references.
5. **The bibliography is generated** from 09 rather than typed, so 09 stays the single source. Each entry holds what 09 records; the cited
   works whose venue 09 gives are `@article` or `@inproceedings` (the generator's `VENUES` map, the manager, 23 Oct), and software, datasets,
   web pages and preprints stay `@misc`. 09's open checks ("to verify", "†") are carried into the entry's note.
6. **Sources as comments.** The Markdown drafts' source tables become `%` comments beside each claim (the manager's choice of form). Each
   section's departures from the plan are a comment block at the top of the section.
7. **Lengths.** No length markers (the operator, 23 Oct: "ignore lengthes for now"). Each section keeps its 08 §6 budget as one comment under
   its heading, for the later cut.
8. **The pre-written framings** of 08 §7 sit in comments beside the result placeholders, so the final story can be chosen from the frozen output.
9. **The friction history goes in Supp. 4**, not Supp. 12 (the manager offered either). It is about metric validity (RR6's premise), not about
   the earlier stages; §4 and §7 point there.
10. **"The earlier stages".** The DEC-9 memo calls the first engineering A/B "stage 1's"; 01 and 08 call it "Stage 2's". The text says "the
    earlier stages" until one name is fixed, and Supp. 12 keeps 08 §5's title.
11. **Provisional tables.** Supp. 4's validation table and Supp. 12's pilot table carry `\provisional` in their captions rather than on every
    cell; each cell's source is in the comment under the table.
12. **The Study 1 section** keeps 08 §6's title, "Study 1", with two subsections, Setup and Results; Study 2's caps use the code's values
    (2M in, 320k out, DEC-45) where `study2.py`'s docstring still says 500k and 80k.
13. **The Markdown drafts** that preceded this tree (`docs/stage3/paper/`: §3, §4, the §5 methods half, the statements) were deleted
    on the manager's decision (23 Oct); the comments here cite them by commit (008dcba, 3c02bdf, 5c68d9e, 3490832), so `git show` recovers
    them. The Prereg-1 text stays Markdown in `docs/stage3/prereg1/`.
14. **Fig. 1 is double column** (`figure*`), as 08 §5 lays it out: the loop, the contexts and the evidence strip do not fit one column at a
    legible size. It is TikZ at absolute coordinates with every node named and fixed text widths, so its extents (about 17.1 × 8.1 cm, inside
    `\textwidth`) do not depend on compilation; it has not been compiled yet. The old placeholder is behind `\iffalse … \else`: change
    `\iffalse` to `\iftrue` to switch back.
15. **Fig. 2 is a layout skeleton** in TikZ (single column, about 8.6 × 6.3 cm): the two tasks' frame strips, the sun-rotation panel with
    LPI's 0.5° line and the DM2b panel with its 0.01 m line, on the 30 s episode's time axis. It holds no data: frames, curves and both
    first-violation markers wait for the frozen bundles (`\phval` tags), and the double-column shadow variant is not drawn. Switching back is
    the same one edit as Fig. 1.
16. **`\phval` does not break** (it is a framed box), so a tag stays a few words; its rule goes in a `\placeholder` beside it
    (the abstract's shadow clause, 23 Oct).
17. **The operator's 23 Oct answers (DEC-49 to DEC-52) are applied** (lane B, 23 Oct): 1.2 m doorways on Jackal routes (§3, Supp. 4); the
    follower's step rule (§3, §4's limits, §7, Supp. 4); D7 dropped under FB11, R01 → RR5 and R02 → RR6 (§4, Supp. 1 to 4, Figs. 2 and 4); the
    Jackal meshes' licence cited as published, with no confirmation from Clearpath claimed (§7, the statements, Supp. 13). Fig. 2's R01 panel
    now shows RR5's task; its frame times (≈ 13.8 s was D7's hairpin) wait for RR5's bundles. The same answers are in the Prereg-1 text (draft 4).

## Retired Stage 3 questions for the manager (23 Oct; superseded by the open items above)

None block the draft; each has a placeholder.

1. **The section title "Study 1".** 08 §6 lists "5 Study 1". A reader-facing title ("Study 1: Why Multi-Agent?") reads better. Recommended:
   keep 08's title until the story is chosen at G7.
2. **Limitations covers every row of 06 §15** (08 §12 requires it) at about 1,000 words, against 08 §6's 450. Recommended: keep all rows now,
   cut at the length pass with the operator.
3. **The Supp. 8 title** says "human BTL", but the raters are agents (DEC-31). Recommended: keep 08 §5's title until the human closure is
   decided (OD-7), then retitle.

## Placeholders

Generated by `python3 scripts/check_paper_tex.py --update-readme`; the check fails if a placeholder in the sources is missing here.

<!-- placeholders:start -->
| # | Kind | File | Line | What it waits for (text as written) |
|---|---|---|---|---|
| 1 | placeholder | `sections/00_abstract.tex` | 13 | the headline results sentence(s): official pass count out of 81 and the per-capability pattern, the honest failure on capability 3, the memory comparison, and the cost; the gate record exists (49 of 81, nothing signed, accepted as the end of Stage 3.1); waits for the owner's framing and the post-gate re-audit; owner A, OP |
| 2 | placeholder | `sections/00_abstract.tex` | 14 | the construction-automation sentence (edge protection, water and trench hazards, vehicle--worker safety, material handling) and the one-sentence statement of the simulation-only claim; OP to choose the framing; before submission, 10 Dec 2026 |
| 3 | placeholder | `sections/01_introduction.tex` | 27 | the contributions paragraph in final form and the one-paragraph summary of results; waits for the gate (planned Tue 10 Nov 2026); owner A, OP |
| 4 | placeholder | `sections/01_introduction.tex` | 28 | the construction-site motivation made specific: which of the nine capabilities maps to which site task (edge protection, water hazards, vehicle--worker separation, material handling), with the references that justify the mapping; OP decides the framing, A drafts; before submission, 10 Dec 2026 |
| 5 | placeholder | `sections/02_related_work.tex` | 30 | the novelty sentence, written against this verified related work; OP approves; before submission |
| 6 | placeholder | `sections/03_benchmark.tex` | 55 | the counts of feasibility checks and swaps as reported by the sealed-set author (DEC-108 swapped two tasks); numbers only, no content; owner RV, A; with the RC1 readout |
| 7 | placeholder | `sections/03_benchmark.tex` | 57 | Fig.~1, the system overview: grammar, compile, plan, execute, verify, evolve, with the firewall around the sealed sets; a TikZ drawing from the frozen design; owner A; before submission |
| 8 | placeholder | `sections/04_verification.tex` | 27 | the momentum audit's final bounds (per-step and cumulative, horizontal and vertical), the look-ahead rule, the slope switch, the honest set they come from and the stated detection limit; owner E; RC1 readout |
| 9 | placeholder | `sections/04_verification.tex` | 72 | Table~III: $\tau$ per metric and capability, and the reference launches behind it (including the excluded control episode for capability~6 and the omitted capability~3); owner E; RC1 readout |
| 10 | placeholder | `sections/04_verification.tex` | 82 | the list of adversarial case families (without the fixtures' details) and the number closed at the gate; owner E; gate week |
| 11 | placeholder | `sections/05_pipeline.tex` | 22 | the model-lock table: roles, effort setting, caps, per-run budget and the prompt hashes' summary; owner A; RC1 freeze |
| 12 | placeholder | `sections/05_pipeline.tex` | 33 | the freeze manifest hash, the number of records by source, and the leakage audit's counts; owner E, RV; RC1 readout |
| 13 | placeholder | `sections/06_protocol.tex` | 33 | the gate record's field list and the signed gate identifier; owner E; planned Tue 10 Nov 2026 |
| 14 | placeholder | `sections/07_results.tex` | 26 | the rehearsal's per-capability counts and cost, if the owner wants them in the paper; owner A, E |
| 15 | placeholder | `sections/07_results.tex` | 40 | the wording of the headline result sentence for the abstract and introduction (the owner's framing); the post-gate re-audit has run (\cref{sec:reaudit}) and does not change the 49 of 81; owner OP, A |
| 16 | placeholder | `sections/07_results.tex` | 41 | Fig.~2: per-capability result and cost (tokens and dollars) of the Opus reference runs against the Haiku calibration run. The Opus calibration arm itself was not measured: its per-evaluation budget was below one pipeline's first-round reservation, so every evaluation was refused before a model call; measuring it would cost roughly US\$10 to 15, and whether to do so after the gate is the operator's call; owner A, OP |
| 17 | placeholder | `sections/07_results.tex` | 47 | the largest observed spread per metric across repeated launches, against $\tau$; owner E; from the readout |
| 18 | placeholder | `sections/07_results.tex` | 59 | the top-1 retrieval similarity of each official task against the ledger and the owner's reading of the learning condition (whether the memory comparison should be re-run with a ledger that covers more tasks); owner E, OP |
| 19 | placeholder | `sections/07_results.tex` | 66 | the reading of the freeze condition (one amendment plus the owner's typed deviation, two post-freeze code changes read strictly), as the owner wants it worded; owner OP |
| 20 | placeholder | `sections/07_results.tex` | 88 | the model cost of the rehearsal and of the memory comparison separately, and the worker hours; owner A, E; from the spend log and the unit logs |
| 21 | placeholder | `sections/09_limitations.tex` | 8 | the capability~3 evidence in two sentences with the figure that shows the speed reached against the requirement; owner B, A; before submission |
| 22 | placeholder | `sections/09_limitations.tex` | 45 | limitations that only the data can add (for example, capabilities whose pass rate depends on one variant, compile ambiguities that decided a result); owner A, E; after the gate |
| 23 | placeholder | `sections/10_conclusion.tex` | 7 | two sentences of results and one of consequence for construction-site simulation (what a pass does and does not mean); waits for the gate and the operator's framing; owner A, OP; before submission |
| 24 | placeholder | `sections/10_conclusion.tex` | 10 | future work in two sentences: the capabilities left unmet, the contact classes not yet measured, and a second subject model; OP; before submission |
| 25 | placeholder | `sections/11_statements.tex` | 4 | use of language-model assistance: the benchmark's tasks, sealed sets, reviews, analyses and this manuscript were produced with language-model agents under human sign-off; the exact disclosure wording follows ISARC's publication-ethics statement, which the operator reads before submission; OP; before submission, 10 Dec 2026 |
| 26 | placeholder | `sections/11_statements.tex` | 5 | data and code availability without an identifying link (ISARC bans links that reveal identity before acceptance): what is released, in which form, and when; OP; before submission |
| 27 | placeholder | `sections/11_statements.tex` | 6 | acknowledgements, funding and the author block, restored only after acceptance (ISARC double-blind rule); OP; after acceptance (notification planned 14 Mar 2027) |
| 28 | placeholder | `supp/supp01.tex` | 6 | the actor, hazard and range tables of the grammar, typeset from docs/stage31/grammar\_v1.md without change; owner A; before submission |
| 29 | placeholder | `supp/supp01.tex` | 7 | the reach rule for capability~4 (one stance, within reach of both hands) with its derivation; owner A; before submission |
| 30 | placeholder | `supp/supp02.tex` | 8 | Table~S1: the 18 memory-comparison tasks with their class and the development instances of the same class, from the public task sets; owner E; before submission |
| 31 | placeholder | `supp/supp03.tex` | 5 | Table~S2: the decision register, one line per decision relevant to a result (number, date, who decided: an AI agent or the operator, what changed, which results it touches); owner A; before submission |
| 32 | placeholder | `supp/supp03.tex` | 6 | the list of typed deviations raised during the gate, if any, with the infrastructure retries; owner A; after the gate |
<!-- placeholders:end -->
