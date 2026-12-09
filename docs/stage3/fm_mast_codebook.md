# Failure-coding codebook (FM and MAST)

**Status: draft, to be frozen in Prereg-1 (Fri 11 Dec 2026).** This is the codebook that
[06 §12](06_evaluation_protocol.md#12-failure-coding-per-run-fm-and-mast) and
[04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy) say is frozen in Prereg-1.
The DeepSeek annotator (DEC-38), the coders RB and RC, and the deterministic proxies all use it. RB and RC are
agent sessions first, under DEC-31 ([`agent_raters.md`](agent_raters.md)), so every κ from them is labelled
agent-rated. The FM codes, the crosswalk and the proxies come from 04 §4. The MAST names, categories and shares
come from Cemri et al. (2025), arXiv 2503.13657v3 (26 Oct 2025), Section 4 and Appendix A. The one-line MAST
definitions below are this codebook's operationalisation for SceneLab, not quotations; the paper lane checked
them against v3 on 2026-10-15 and its corrections are applied.

## 1. What is coded

- **Runs.** Every run that does not reach DVC, plus a random 20% of DVC-valid runs, drawn with seed 20261004
  (06 §12).
- **Material.** One cell-agnostic timeline per run: candidate → evidence → patch, in order. Role names are
  replaced by neutral labels (`agent-1`, `agent-2` and so on), the cell is removed, and the timeline is cut to
  at most 100k tokens. A coder never sees which cell the run came from. Codes that cannot apply to a
  single-context cell are set to "not applicable" at analysis, never by the coder.
- **Package.** Each coder receives a package built by `scripts/rater_package.py`, with one item per run
  (`item.md` holding the timeline) and the form below.

## 2. The form

| Column | Content |
|---|---|
| `primary_fm` | One of FM1 to FM12, or `none` for a DVC-valid run with no process failure |
| `secondary_fm` | Other FM codes present, separated by semicolons, or empty |
| `primary_mast` | One MAST code (for example `MAST-3.2`), `none`, or `no-analogue` (FM3 or FM6 under their rules) |
| `secondary_mast` | Other MAST codes present, separated by semicolons, or empty |
| `evidence_steps` | The timeline step numbers that justify the primary codes, separated by semicolons |
| `confidence` | `1` (guessing), `2` (fairly sure) or `3` (certain) |
| `comment` | One or two sentences explaining the primary codes |

## 3. The primary code when modes co-occur

The primary FM code is the mode that explains the **first DVC gate the selected candidate fails on replay seed
11**. Static gates come first, then dynamic gates in order of `t_first`. The coder judges it from the
deterministic proxies and the blame-map pointer shown in the timeline (04 §4, proposed rule). Every other mode
present goes in `secondary_fm`. The primary MAST code is the crosswalk of the primary FM code (section 5),
unless a rule below says otherwise. For a DVC-valid run with no failed gate, the primary code is the earliest
process failure in the timeline, or `none`.

## 4. FM codes

Each entry says when to use the code, when not to, and what in the timeline shows it.

| Code | Use when | Do not use when | Evidence in the timeline |
|---|---|---|---|
| **FM1** Unverified self-assessment | An agent states that a check passes or a problem is fixed, and the next measured evidence shows that check failing | The claim was correct, or the agent hedged and asked for evidence | The claim, then the measured gate value that contradicts it |
| **FM2** Text-blind defect | The failure is visible only in frames (exposure, framing, the robot out of view) and the agents treated the numeric evidence as sufficient | A numeric gate also caught it | The frame or vision finding, and the agents' reliance on numbers |
| **FM3** Static reasoning about dynamics | The candidate was valid at t = 0 and failed once things moved (collision, stall, shadow change, prop pushed), and the agents reasoned only about the static layout | The run had motion-time evidence of the failure and ignored it: use FM8 for neglect | A static pass, then a dynamic gate failure with its `t_first` |
| **FM4** API, asset or licence hallucination | A patch uses a pointer outside the agent's write map, an invented catalogue id, or a false licence claim | The pointer exists but the value was wrong: use FM11 or FM5 | The denied patch or the invalid id |
| **FM5** Constraint forgetting and regression | A child fails a gate or relation that its parent passed, because a patch undid an earlier requirement | The gate was never passed | The parent's pass, the child's fail and the patch between them |
| **FM6** Mode collapse | The roots or exploration children are near-duplicates (same layout, small parameter changes) and none explored the failing aspect | The roots differ materially | The root specs side by side |
| **FM7** Selection failure or judge bias | The selection picked a candidate a gate fails over an eligible valid one, or a preference flipped when the order was reversed | No valid alternative existed | The ranking and the eligible candidates |
| **FM8** Neglect | A failure visible in the evidence at least one cycle before the end was never targeted by a later patch | The failure first appeared in the last cycle | The finding and the patches that followed it |
| **FM9** Degeneration of thought | The same patch, or a rewording of it, is proposed again after it was denied or failed | The repeat changes the value or the target | The denied repeats |
| **FM10** Context overflow | A later decision ignores a requirement stated earlier, and the context was masked or truncated at that point | No masking event exists at that step: use FM5 | The masking event and the forgotten requirement |
| **FM11** Reasoning–action mismatch | The stated hypothesis names one change and the patch makes another, or the declared events differ from the computed ones | The hypothesis was wrong but the patch matched it | The hypothesis text and the patch pointer |
| **FM12** Information isolation | An agent lacked an input another agent had (a frame label, a constraint, an invalidation event), and the failure follows from that gap | Every input was present | The missing input and the later failure |

**Conditional rules (frozen in Prereg-1; 04 §4).**

- **FM3.** Code `MAST-3.2` only if the cell's visible evidence contained the dynamic failure and the run ended
  without targeting it. Otherwise code `no-analogue` and note "evidence-limited" in `comment`.
- **FM6.** Code `MAST-1.3` only if the roots are near-duplicates. Otherwise code `no-analogue`.

## 5. MAST codes and the crosswalk

| MAST code | Name | Share in MAST v3 | Operationalised for SceneLab | Closest FM codes | Deterministic proxy |
|---|---|---|---|---|---|
| MAST-1.1 | Disobey task specification | 11.8% | A run's actions or output break a stated requirement or constraint of the prompt or GoalSpec (for example a requested element dropped or changed, or a stated relation ignored) | (none; also checked by IDR); FM4 under its rule | Obligation or relation failed |
| MAST-1.2 | Disobey role specification | 1.5% | An agent acts outside its role, or does another role's work: an out-of-prefix or off-allowlist patch | FM4 under its rule | Denied out-of-prefix patch |
| MAST-1.3 | Step repetition | 15.7% | A step already completed is done again without new information, adding delay or error | FM9; FM6 under its rule | Denied repeat |
| MAST-1.4 | Loss of conversation history | 2.8% | Recent context is dropped (for example by truncation or masking) and the agent works from an earlier state, so something settled since then is undone | FM5, FM10 | Regression |
| MAST-1.5 | Unaware of termination conditions | 12.4% | An agent keeps working after the run's end conditions are met (for example it keeps patching, or does not submit, once a visible-valid candidate exists) until the stop rule or a cap ends the run | (none) | Run ended by a cap although a visible-valid candidate existed earlier with no later gain |
| MAST-2.1 | Conversation reset | 2.2% | An exchange between agents restarts unexpectedly and loses its progress | (multi-context only) | none |
| MAST-2.2 | Fail to ask for clarification | 6.8% | Given unclear or incomplete input, an agent does not ask for what is missing and acts on an assumption that turns out wrong | (multi-context only) | none |
| MAST-2.3 | Task derailment | 7.4% | An agent drifts from the run's objective (the prompt and the gates that fail) into unrelated or unproductive work | (none) | Patches unrelated to the blamed pointer |
| MAST-2.4 | Information withholding | 0.85% | An agent holds information another needed and does not pass it | FM12 | Role input missing in the contract audit |
| MAST-2.5 | Ignored other agent's input | 1.9% | An agent receives an input (an event, a finding) and acts as if it had not, or gives it too little weight | FM12 | Ignored invalidation event followed by a regression |
| MAST-2.6 | Reasoning–action mismatch | 13.2% | The action contradicts the stated reasoning | FM11 | Conformance mismatch |
| MAST-3.1 | Premature termination | 6.2% | The run ends before its objective is met while a visible failure was never targeted (neglect) | FM8 | Neglect |
| MAST-3.2 | No or incomplete verification | 8.2% | A candidate is claimed, passed or submitted without checking the evidence that bears on it, or after checking only part of it (for example `submit_final` with a failing gate's report never read, or numbers checked while the frames were ignored) | FM1, FM2; FM3 under its rule | `submit_final` or a critic pass on a visible failure, where the timeline shows the failing evidence was not read |
| MAST-3.3 | Incorrect verification | 9.1% | A check is made but reaches the wrong verdict, or misses what the evidence in front of it shows (for example a critic reads a failing gate's values and passes the candidate, or a preference flips when the order is reversed) | FM7; FM1 when the failing evidence was read | Order-flipped preference; a critic pass on a visible failure whose evidence the critic received |

The shares are shares of all coded failures in MAST's 1,642 annotated traces (v3, Section 4), not shares of
traces.

**Coding rules.**

- **3.2 or 3.3.** A pass on a visible failure is MAST-3.3 if the failing evidence is in that agent's timeline
  before the pass, otherwise MAST-3.2. In MA the critics are pushed the evidence, so their wrong passes will
  mostly be 3.3; S\* can show either.
- **FM4.** FM4 maps to MAST-1.2 only for a patch outside the agent's write map. An invented catalogue id or a false
  licence claim maps to `no-analogue` (MAST has no hallucination mode), or to MAST-1.1 when it breaks a stated
  requirement.
- **FM8.** Neglect is the premature side of stopping, so it maps to MAST-3.1 only. MAST-1.5 is carrying on past
  the end; under the deterministic stop rule it is mostly blocked by construction in MA, while S\* can still show
  it (no `submit_final` before the turn cap).

**Applicability.** Coders apply every code to every run. At analysis, MAST-2.1, 2.2, 2.4 and 2.5, and FM12, are
set to "not applicable" for single-context cells (S\* and S\*-struct), so the coders stay blind to cell. MAST-2.3
and 2.6 describe one agent's behaviour and stay applicable to every cell, so derailment in S\*-struct is counted
as it is in MA.

## 6. Agreement and reporting

- RB and RC double-code the same 20% of coded runs. Cohen's κ is reported for `primary_fm` and `primary_mast`,
  computed by `scenelab.eval.rater_stats.cohen_kappa`, and labelled agent-rated while RB and RC are agents.
- The annotator is `deepseek-flash`, the same model as the run roles (DEC-38), so its agreement with the coders
  is reported as same-family with the run roles; the coders are Claude Code sessions, never DeepSeek (DEC-31).
- Per-cell rates use all started runs as the denominator, with the rate among non-DVC runs beside it (06 §12).
- The deterministic proxies are the primary evidence. Coder and annotator codes are reported beside them, never
  in place of them.
