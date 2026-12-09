# Agent raters: how stage 3 does its human roles with AI agents first

The operator decided on 2026-10-15 that AI agents do every human role of the stage 3 plan first, under the
plan's fallback FB12, and that human raters are the one step left (DEC-31 in [`../status.md`](../status.md)).
FB12 ([00 §6.3](00_stage2_reconciliation.md#63-fallback-fb12-new-human-roles-done-by-agents)) says what must
hold. This page says how it is done, so that every agent-rated result can be audited and later repeated by
people with the same packages. It extends stage 2's practice for X1 (DEC-17): separate Claude sessions that
see only a blinded package, with a transcript audit (`artifacts/vision-calibration-linux/ratings/`).

Nothing here changes a threshold, a gate, a test or a preregistered analysis. Where this page makes a
choice the plan leaves open, it says "design judgment".

## 1. Roles and the items each covers

| Role | Plan items done by agents | Package the session receives | What it never sees |
|---|---|---|---|
| RA (Track G author; rater A) | Track G prompts (S3-B39); the conditional hardening pass (W6); rater session 1 and session 2 (S3-B40); Study 3a checking | The prompt-writing brief, or one rating package | System code, fixtures, the defect list, cells, other raters' forms |
| RB (defect-blind reviewer; rater B) | Track R GoalSpec review and prevalence prompts (S3-B39); rater sessions 1 and 2; Study 3a checking; FM/MAST double-coding | One review, rating or coding package | The defect list and fixtures (until its GoalSpec diff is filed), cells, other raters' forms |
| RC (backup rater; second coder) | Tie-breaks in session 1; FM/MAST double-coding | The same package as the coder it pairs with | As RB |
| RP (replayer) | The clean-clone replay of at least one bundle per cell (W13) | A fresh clone of `main` and the operator guide | Nothing hidden; it must not use the build lanes' worktrees or notes |
| Internal reviewer | The full-draft review against [08 §12](08_paper_plan.md#12-internal-review-checklist) (W16), with the operator | The draft and the checklist | The build lanes' notes |

The operator's own items (decisions, asset admission, GoalSpec sign-off, preregistration signatures) stay
with the operator. Agents may draft them, but they count only when the operator signs.

## 2. Models and independence

- **Model family.** Every rater, coder, author and reviewer session is a Claude Code session on a Claude model
  (no API key involved). Since DEC-43 (2026-10-21) every stage 3 run role, the offline judge and the FM/MAST
  pre-annotator run on Claude Haiku 5.5, so no rater session uses Claude Haiku 5.5. Design judgment: RA runs on
  Claude Opus 5.5 and RB on Claude Sonnet 5.5, so the two raters of a consensus differ in model as well as in
  context, and both differ in model from the run roles. RC runs on Claude Opus 5.5 in a fresh session. Each
  session records its exact model id.
- **Same-family marking.** Since DEC-43 the raters (Claude Opus and Sonnet) and the run roles, the judge and the
  pre-annotator (Claude Haiku 5.5) are one family, so every agreement statistic between a rater and a model
  role is marked "same-family (Claude)" wherever it is reported, and the offline judge's and pre-annotator's
  agreement with the run roles is marked "same model (Claude Haiku 5.5)". Under DEC-38 (until 2026-10-21) the
  run roles were DeepSeek and the raters a different family (FB12); results rated then keep that reading.
- **Fresh context.** The manager starts each session fresh, never as a fork of a session that has seen the
  system. Its working directory is a new directory outside the repository that holds only its package,
  under `/data/scenelab-raters/<role>-<item>-<date>/`. Its brief tells it to read nothing outside that
  directory and not to search the web, except where its package says it may (Study 3a checking reads only
  the licence texts the operator retrieved and hashed, which are in the package).
- **One package, one session.** A session that has rated or coded one package is not reused for a package
  whose answers it could infer (for example, it never codes runs it rated). RA, the Track G author, never
  runs agents and never rates its own prompts' outcomes in a way that reveals the cell.
- **No cross-talk.** Rater sessions are never given each other's names, and the manager never relays one
  rater's answers to another. Consensus, tie-breaks and statistics are computed by code from the filed forms.

## 3. Packages

Each package is built by code (`scripts/rater_package.py`, over `scenelab.eval.rater_package`) from the frozen artefacts, hashed, and listed in a package manifest
(`package_manifest.json`: every file with its sha256, the item ids, the instructions' hash, and the seed of
the randomised order). The answer key and the item-to-cell mapping stay out of the package, in the
evaluation store.

- **Blinding.** Items carry neutral ids; cell, condition, order and family-level labels that would reveal
  the cell are removed; role names in timelines are replaced by neutral labels (06 §12); item order is
  randomised per rater with a recorded seed.
- **Clips become frame strips (design judgment).** The plan's raters watch 10 s clips. An agent rater
  reads images, so each clip is rendered as a fixed frame strip: 20 frames at 2 frames per second over the
  same 10 s window the clip rule selects (06 §9.2: a random window containing `t_first` for defects, and the
  same start-time distribution for controls and winners), with each frame's time stamped on it, plus one
  contact sheet of the strip. Every clip in a session uses the same rule, so the strip does not reveal which
  items are defective. Because an event shorter than 0.5 s can fall between frames, the per-gate acceptance
  test is reported with the frame rate beside it, and a gate whose violations are mostly shorter than one
  frame interval is flagged "acceptance limited by frame rate", not demoted for that reason alone.
- **Forms.** Each package carries a machine-readable form (CSV or JSON with a fixed schema: item id, the
  rater categories of 06 §9.2 mapped one to one to gates, the cited frames, a confidence, a free comment),
  as stage 2's `ratings/*.csv` did.
- **Instructions.** The instructions are the ones a human rater would receive for the same session (06 §9,
  §11 and §12; the FM/MAST codebook frozen in Prereg-1), unchanged except for the line that says the items
  are frame strips. Human raters later receive the same packages with the clips.

## 4. Running a session

1. The manager builds the package, records its manifest hash, and starts the session fresh in the
   package directory with a brief that names the role, the instructions file, the form and the rule
   "read only this directory".
2. The session files its form in the package directory and ends.
3. The manager exports the session's transcript, stores it with the form, and audits it: the transcript must
   show no read outside the package and no web access the package did not allow. A violation voids the
   form; the item set is re-rated by a new session with a new package order, and the deviation is logged.
4. Code computes consensus, ties (RC), recall with Wilson intervals, metric–rater κ, Krippendorff's α,
   Cohen's κ for coding, BTL strengths and the permutation test exactly as the plan defines them
   (`scenelab.eval.rater_stats`; its α reproduces Krippendorff's published worked example). The
   transcript screen is `scripts/rater_package.py audit`; the session 1 clip instructions are
   [`rater_instructions/session1_clips.md`](rater_instructions/session1_clips.md).

Records go under `artifacts/stage3/raters/<role>-<item>-<date>/`: the package manifest, the brief, the filed
form, the transcript audit summary and the computed statistics. Frames and clips stay in the evidence store.

## 5. Labels and claims

- Every metric-validity, calibration, preference, agreement and coding result produced this way is labelled
  **agent-rated (FB12)** in the ledger, the reports, every table and figure caption, and the paper's
  limitations, as DEC-25 labels V. No such result is ever called human-rated or human-calibrated.
- Per-gate thresholds stay as planned: rater recall ≥ 0.8 and metric–rater κ ≥ 0.6; Krippendorff's α ≥ 0.80
  reliable and 0.667 to 0.80 tentative.
- No confirmatory test changes: DVC is computed by code and is rater-free. A gate demoted by agent ratings is
  demoted before Prereg-1 exactly as a human rating would demote it.
- The vision critic is "calibrated" only against the agent raters' band, and is described that way.

## 6. The step left for people

When the operator books human raters (OD-7) and has the ethics answer (OD-6):

- They rate the same packages, in clip form, under the same instructions. The human results are reported
  beside the agent-rated ones, with human–agent agreement; where they disagree on a per-gate acceptance, the
  human result decides from then on, by a dated deviation, and no Prereg-1 result is rewritten.
- RA and RB also do S3-B44 (b), the stage 2 pipe calibration session, and RP may replay the stage 2
  reference, S3-B44 (a). These remove the release's `human_calibration` and `colleague_replay` markers only
  by an operator decision.
- A human Track G author is not needed after the fact: the agent-written prompts stay the frozen task set,
  and their provenance stays recorded as an agent's.
