# Review of the Prereg-1 text, draft 1, against the code (lane A, 23 Oct 2026)

**What was reviewed.** Lane B's [`prereg1_text.md`](prereg1_text.md) at `547ee6e` on `ws-b/paper-drafts`
(4,761 words). The branch tip, `7df760f`, does not change it. Lane A (an AI agent) wrote this review at the manager's
request. The manager forwards it to lane B, and lane B's file is not edited here.

**Against what.**
- The analysis code at `52c5535` (`ws-g/equivalence-interval`, which carries `ws-g/secondary-estimates`):
  - `eval_v2`: `confirmatory`, `stats`, `estimands`, `burnin`, `ladder`, `design`, `secondary`, `task_features`,
    `threshold_sensitivity`, and `analyze`'s sensitivities;
  - `runs_v2/caps.py` and `context.py`, `runs_v2/replay.py`, and `eval/rater_stats.py`.
- [`prereg1_checklist.md`](../prereg1_checklist.md) §4–§6.
- [06](../06_evaluation_protocol.md) §2–§8, with 01's PC-R row, 05 §9.3 and 07 §9.2 and §10 where the text cites them.

**Scope.** I checked every statistic, interval, test, threshold, estimand, sensitivity, stratum, moderator, size rule,
stop rule and C1 status rule. I did not check:
- the gate list in §5 against the registry;
- §11's leakage states;
- §13's frozen items against checklist §1.

**How to read it.** Each finding gives the section, the text's words, what the code (or 06, the checklist) does, and the
fix I propose. The groups are:
- **D:** written as settled but should be an operator placeholder;
- **M:** mismatches;
- **N:** claims with no code behind them;
- **O:** omissions.

The most consequential come first in each group. I know the operator bundle's numbering only for item 13, so the
other decisions are named by what they decide.

---

## D. Written as settled; should be a placeholder for an operator decision

**D1. §7, "Effect size" and "Secondary binary contrasts"; §9's opening (the equivalence interval, item 13).**
- **The text:** "Paired risk difference Δ with a Newcombe 95% interval (method 10). [OP: the interval for C2's ±15-point
  equivalence reading. Newcombe's 90% interval is the planned one, but it collapses …]". It also has "Newcombe paired 95%
  interval" for the secondary contrasts, and in §9: "Each sensitivity is reported with C1's or C2's estimator".
- **The decision:** item 13's recommendation has two parts. E1 is Tango for the equivalence reading; E2 is Tango for
  every reported paired interval
  ([`equivalence_interval_proposal.md`](../equivalence_interval_proposal.md)). With E2, the 95% intervals in both rows,
  and in every sensitivity and secondary contrast, change too. Only the 90% reading carries a placeholder now.
- **New since the proposal:** the Tango cross-check found that `stats.newcombe` is not Newcombe's method 10 as published.
  It uses φ without Newcombe's correction, which replaces AD − BC by max(AD − BC − N/2, 0) when AD > BC.
  - On Fagerland et al.'s (2014) example it gives −0.502 to −0.036, where the published value is −0.507 to −0.026.
  - At table (1, 0, 0, 1) it gives zero width, where the published value is ±0.573.
  - The proposal's E3 says what follows (`ws-g/equivalence-interval` at `4c763d6`).
- **Fix:** write both rows as "Paired risk difference Δ with a 95% interval **[OP, item 13: Newcombe (06) or Tango (E2)]**;
  for C2's ±15-point reading, a 90% interval **[OP, item 13: Newcombe as in 06 or Tango as proposed (E1)]**". Drop
  "(method 10)", or write "**[OP, item 13 / E3: Newcombe's method 10 as published, or the plan's arithmetic without his
  correction to φ]**". In §9, write "C1's or C2's estimator (the exact sign test; the interval per item 13)".

**D2. §8, the two ±15 pp rows.**
- **The text:** "C2 rejects and its 90% interval lies inside ±15 pp" and "C2's 90% interval inside ±15 pp, no rejection".
- **The code:** `confirmatory._inside(c2.ci90)`, where `ci90 = newcombe(p, Z90)`. Both readings move with item 13.
- **Fix:** add "(the 90% interval per item 13, §7)" to both rows.

**D3. §2, PC-R: no decision rule exists.**
- **The text:** "PC-R: MA must repair seeded motion defects on Track R. A failure is investigated and disclosed as a
  harness or agent defect."
- **01:** PC-R is a contrast: "MA vs MA-static; Track R LINT and EMERGENT tasks, VIS-0 tasks as negative controls |
  Track R repair | MA > MA-static on LINT and EMERGENT; ≈ on VIS-0 | No difference where expected, or a difference on
  VIS-0".
- **The code:** no code computes PC-R. `analyze_stage3()` takes `pcr_positive` as an input (`True`, `False` or `None`),
  and nothing says what "no difference" or "≈" means: an estimate's sign, an interval, or a test. The C1-null readings
  turn on it.
- **Fix:** restate 01's definition. Add **[OP/manager: PC-R's decision rule (the estimator and what counts as "a
  difference"); not yet in the code]** (see also N7).

**D4. §4, the Tokens row against the masking placeholder.**
- **The text:** the Tokens row states the masking policy as settled: "old tool outputs and images masked
  deterministically, oldest first, above 200k tokens; nothing model-summarised (OD-17, DEC-32)". Two paragraphs later:
  "The S\* variant and masking policy are set at burn-in [OP at OD-14 …]".
- **06 §8.4:** burn-in may set "the masking policy (masking only on context overflow unless burn-in shows that is
  worse)".
- **The code:** the 200k/256k values are defaults in `runs_v2/context.py`.
- **Fix:** in the Tokens row, keep "≤ 256k input tokens per request (OD-17)". Mark the rest "masking policy **[OP at
  OD-14; default: …]**".

**D5. §5 and §12, the infrastructure policy departs from 06 §4.1 without saying so.**
- **The text:** "at most 2 automatic re-runs; a third failure is an ATTENTION stop", with the reasons `unity_crash` …
  `harness_defect`.
- **06 §4.1:** infrastructure failures (`UNITY_LICENSE_ERROR`, `WORKER_LOST`, `ARTIFACT_STORE_UNAVAILABLE`) "are re-run
  once with both attempts logged".
- **The text follows checklist §6 (e)**, a manager decision the operator is to see. Written as settled, the departure
  from 06 is invisible.
- **Fix:** add "(checklist §6 (e), which supersedes 06 §4.1's 're-run once'; the operator sees it with the §4–§6
  design judgments)".

---

## M. Mismatches with the code, the checklist or 06

**M1. §2, the family-2 gate.**
- **The text:** "Tested by Holm at α = 0.05 only if every confirmatory hypothesis rejected".
- **The code** (`confirmatory.evaluate`): the family opens only when each confirmatory hypothesis is *confirmed*:
  - C1 rejects under Holm with MA ahead **and** the manipulation check passed;
  - **and** C2 rejects with MA ahead **and** the same sign in Track G and Track R.

  A C1 rejection with MA-static ahead, or with a failed check, does not open it. Neither does a C2 rejection whose
  tracks disagree. After a C1 demotion it opens on C2's claim alone, if the operator says so.
- **Fix:** "only if every confirmatory hypothesis is confirmed: C1 rejects with MA ahead and the manipulation check
  passed, and C2 rejects with MA ahead and the same sign in both tracks".

**M2. §6 rule 1 and §8: a C1 rejection with the check failed.**
- **The text:** "If it fails, a C1 null reads 'inconclusive'".
- **The code:** it also reads a C1 *rejection* with MA ahead and a failed check as "inconclusive, no evidence claim".
  This follows 06 §5.1's claim rule, "Rejects under Holm with the manipulation check passed".
- **Fix:** rule 1: "If it fails, C1 makes no evidence claim: a null or a rejection reads 'inconclusive'". Add the row
  to §8's table.

**M3. §8, the readings table, against the code's readings.**
- **The gap:** `evaluate` emits two readings the table lacks:
  - "C1 rejects with MA ahead but the manipulation check failed: inconclusive" (M2);
  - "C1 null, check passed, PC-R not run: inconclusive; neither 'static evidence suffices' nor a defect is claimed".
  The second is a design judgment in the code that 06 does not state.
- **Fix:** add both rows. Mark the second **[manager: confirm]**.

**M4. §3, the capacity clamp.**
- **The text:** "C is clamped between 285 and 390 worker-hours".
- **The code** (`ladder.capacity`, 07 §6.3): each week is clamped (normal [45, 60] h, holiday [30, 45] h) and the weeks
  are summed. 285–390 h is the on-time window W7–W13 only. 07 §4.4's slip windows give 240–330 h (W8–W13) and 180–240 h
  (W10–W13). 06 §2.4 has the same simplification.
- **Fix:** "C sums the weekly capacities, each clamped (normal weeks 45–60 h, holiday weeks 30–45 h): 285–390 h over
  W7–W13; the slip rules' shorter windows by 07 §4.4".

**M5. §3, "(+10%)".**
- **The text:** "demand at the burn-in p50 job time (+10%)", copied from 06 §2.4. It reads as a job time raised by 10%.
- **The code** (`ladder.demand`): the job time is used as measured. The +10% multiplies Study 1's and Study 2's demand,
  as the allowance for infrastructure re-runs.
- **Fix:** "whose demand at the burn-in p50 job time, with 10% added for infrastructure re-runs, is at most 0.8 × C".

**M6. §6, status changes from shortfalls.**
- **The text:** "C1 becomes estimation-only below 24 Track G blocks, and C2 below 40 Study 1 blocks".
- **07 §9.2:**
  - C1 also needs ≥ 40 complete Study 1 blocks under FB6 or the no-fit rule;
  - when C2 becomes an estimate, "a confirmatory C1 is then tested alone at α = 0.05";
  - under KC5 a surviving test is "printed beside its Prereg-1 projected power" (06 §5.2).
- **Fix:** state 07 §9.2's table in full (see N8 for the code).

**M7. §9, C1 execution-matched: the selection fallback.**
- **The text:** "BTL is refit on the ranker's recorded verdicts among the kept visible-valid candidates; with none,
  the highest Q_det".
- **The code** (checklist §4) has two fallbacks:
  - with no verdict among the kept visible-valid candidates, their highest `Q_det`;
  - with none visible-valid, the highest `Q_det` of all kept candidates.
- **Also missing:**
  - an unchanged selection reuses MA's own replays;
  - there is no DVC-heldout;
  - the one-sided blocks are counted;
  - records written before the verdicts were stored use the latest recorded ranking, as an approximation.
- **Fix:** spell out both fallbacks and add the four points in one sentence each.

**M8. §7, "Newcombe … (method 10)".** See D1: the code's interval is not the published method 10.

---

## N. Claims with no code behind them (`analyze_stage3()` at `52c5535`)

**N1. §7, the paired Bayesian estimate.**
- **The text:** "paired Bayesian estimate with a Dirichlet(1, 1, 1, 1) posterior …, P(Δ > 0) from 10,000 draws".
- **The code:** `stats.bayes_p_positive` exists, seeded with 10,000 draws, but nothing calls it. `secondary` reports
  Newcombe or Wilson intervals only.
- **Fix:** either wire it into `secondary` and the derived rows (code; lane A can), or drop the clause from 06 §6.1 and
  the text. The manager decides which.

**N2. §7's strata rows and §9's "Strata".**
- **The text:** "≥ 8 blocks: whole-block bootstrap … 90%"; "5–7: k/n per cell and the sign count"; "≤ 4: descriptive";
  §9: "family × track × robot and lintability class, with sign checks".
- **The code:** there is no strata section. `stats.bootstrap_delta` has no caller, and no code applies the size rules or
  the sign-consistency checks. What exists:
  - Table 1's column groups per family × track, each with every cell's paired difference from MA and a Newcombe 95%
    interval at any group size;
  - H-K's family × robot strata;
  - the lintability class, used only to drop VIS-0 from H-T.

  Nothing is computed by robot or by lintability class, and no stratum is reduced to k/n, a sign count or a
  description by its size.
- **Fix:** code, a strata section with the size rules (lane A can). Until then the text marks it **[E1: strata analysis
  to be implemented before the freeze]**.

**N3. §7, "Continuous metrics: Cliff's δ; Wilcoxon signed-rank on block-paired differences".**
- **The code:** `stats.cliffs_delta` has no caller, and the repository has no Wilcoxon test. `secondary` reports medians,
  per-block ratios and shares.
- **Fix:** as N2: implement (cost, margins, `t_first`; 06 §6.1), or mark **[E1]**.

**N4. DVC-heldout as a contrast.**
- **The text:**
  - §8: "C1 rejects for MA … on DVC and DVC-heldout";
  - §5: "Reported overall and by component, on the carrying cells";
  - §9 lists DVC-heldout among the sensitivities "reported with C1's or C2's estimator".
- **The code:** Table 1 gives each carrying cell's DVC-heldout as k and n, with no interval, although `analyze.py`'s
  docstring says Wilson. There is no C1 or C2 contrast on DVC-heldout, and no breakdown by component (seed 66's reference
  controller against 44 and 55, or by gate).
- **Fix:** code: add a C1 and C2 contrast on DVC-heldout to `sensitivities` and a by-component table; define
  "component" first. 06 does not say whether it means the seeds or the gates (manager).

**N5. DVC-all (§5, §9).**
- **The code:** not computed. Table 1's note says it "needs the per-gate acceptance rule's demotions (06 §9.2, rater
  session 1)".
- **Fix:** keep the text, and add **[G3: computed after rater session 1's demotions; analyze_stage3 takes them as an
  input]**. The code is a small addition (lane A).

**N6. Track R repair (§5).**
- **The code:** `runs_v2.replay.track_r_repair` exists, but `analyze_stage3()` reads DVC for every Track R comparison
  (H-T, H-S, H-G, C2's Track R part) "until the control bands exist". Track R repair is not reported, nor split by
  D11 and D12 or by dev-seen class.
- **06 §4.2:** Track R repair is the outcome of PC-R, H-T, H-S and H-G.
- **Fix:** the text says so, and adds **[G3: bands per task; E1: analyze_stage3 reads Track R repair for PC-R, H-T, H-S
  and H-G]**. That wiring is a code gap.

**N7. PC-R.** No computation (D3).

**N8. C2 demoted with C1 confirmatory.**
- **07 §9.2:** "a confirmatory C1 is then tested alone at α = 0.05".
- **The code:** `confirmatory.evaluate` takes `c1_status` only, so with C2 below its block threshold it still runs Holm
  on both.
- **Fix:** code: a `c2_status` input (lane A can). The text states the rule (M6).

**N9. §8, "Any null at S-lean, S-min or S-min/FB5 | Printed beside its projected power".**
- **The code:** `analyze_stage3()` never receives the burn-in projections, so nothing prints them beside a null.
- **Fix:** either pass the burn-in memo's power table in (code), or say the projected power comes from the frozen
  burn-in memo (item 2).

---

## O. Omissions

**O1. §10, rater acceptance.**
- **Missing:**
  - a gate with fewer than 5 violating clips is kept and flagged "acceptance not tested", never demoted
    (06 §9.2; `rater_stats.MIN_VIOLATING`);
  - "unsure" counts as not marked;
  - recall is on the consensus of the two raters, with the third breaking ties (`rater_stats.consensus`; under
    DEC-31 these are agent raters).

  The first changes which gates DVC keeps.

**O2. §7 and §10, session 2.**
- **06 §6.1:** "Human pairwise preferences: BTL strengths with a 10,000-permutation test" (§9.4).
- **The code:** `rater_stats.bradley_terry` and `cell_permutation_test` implement it.
- **Fix:** include it, labelled agent-rated under DEC-31, or say it is outside Prereg-1.

**O3. §2 and §9, H-C.**
- **The gap:** only the name is given.
- **Checklist §4:**
  - the costs are tokens (in + out, from the call log) and in-loop worker-minutes;
  - the ratios MA / S\*-struct are reported as the median of per-block ratios and as pooled sum / sum;
  - the paired ΔDVC is reported beside them;
  - the reading is a coordination tax when a pooled ratio is ≥ 2 and ΔDVC's 95% interval reaches 0 or below.
- **Fix:** add these; ΔDVC's interval follows item 13.

**O4. §9, the moderators.**
- **The gap:** the PROPOSED rule is partly stated.
- **Missing:**
  - H-K is Track G only;
  - the first candidate is the first in-loop execution (exec_index 0);
  - visible-valid is the record's `eligible` flag;
  - exactly 0.45 counts as below;
  - "curb or ramp" means a required feature whose id starts with `curb` or `ramp`, thresholds do not count, and other
    features are listed as unclassified for the operator's sign-off.
- **Fix:** add them, or name the rule's hash in `scripts/task_features.py`'s output. Either way the operator signs
  exactly what the code computes.

**O5. §9, the thresholds sensitivity.**
- **The text:** "all thresholds at ×0.5 and at ×1.5".
- **The code:** only the registry's `threshold` column varies. Gate params, obligation tolerances and GoalSpec arrival
  deadlines stay, and while DM1a is soft its variants cannot change DVC (checklist §4).
- **Why it matters:** without this, "all thresholds" reads as including the 30 s arrival and the 3 s stuck limits.
- **Fix:** add the sentence.

**O6. §9, the other sensitivities.**
- **Token-matched C2:** calls of unknown usage count 0 and are counted; the same measure at full budget is reported
  beside it.
- **Cap-bound exclusion:** the dropped blocks are listed.

**O7. §4, the stop rule.**
- **The text:** gives the MA-family and S\* rules only.
- **Checklist §5:**
  - A stops at its first visible-valid candidate;
  - each B×3 chain stops by 03 §9.2's rule read per chain, at its 3/3/2 cap, its call share (6, 6, 4 and 2 spare,
    serial) or any cap;
  - the two-debug-descendants rule does not bind A's or B×3's chains.
- **Fix:** add a line on each.

**O8. §6, power.**
- **The text:** power "for C1 at the projected Δ1".
- **The code** (`estimands.c1_status`) also gives:
  - power at the Δ1 band (the product of s's, g's and r's Wilson bounds);
  - C2 alone at α = 0.05 for a demoted C1.

  Holm's power treats C1 and C2 as independent, an approximation 06 §6.2 states. The status rule uses point estimates.
- **Fix:** add these.

**O9. §3, the size rule.** The no-fit rule is missing: "if no rung fits 0.8 C, 07 §4.4's no-fit rule (S-min/FB5 in
the stratified order to the end of W13, truncated by KC5's balanced prefix)" (`ladder.NO_FIT`).

**O10. §12, the minimum publishable result.** Only 07 §10 (b) is given. Parts (a) and (c)–(e) are missing:
validation tables, matched-cap ledgers, Study 2's minimum and a worked-example bundle.

**O11. §5, Track R repair.** 06 §4.2 reports it separately for D11, D12 "and for dev-seen classes"; the text drops the
last.

---

## Checked and consistent

- **Tests and splits:**
  - the exact two-sided sign test;
  - Holm at 0.025 then 0.05;
  - Wilson for proportions;
  - both detectable-split lists, recomputed with `stats.detectable_split`;
  - C2's same-sign rule;
  - SESOI ±15 pp;
  - C2's mixture ratios (2:1, 2.5:1, 1.5:1).
- **Readings:** the readings table against 06 §5.3 row by row, apart from M2, M3 and D2.
- **Size table:** the Study 1 runs (272, 240, 240, 208, 184, 184), C1 n / C2 n and the DVC-heldout cells per size
  (`ladder.SIZES`, `design.HELDOUT_CELLS`). S-min/FB5 has 6 + 3 executions.
- **C1's status:** s, g, r and p01 as defined (`estimands`), the gap-conditioned r beside r, g ≥ 0.20, Δ1 ≥ 0.20, and
  the hardening window and demotion.
- **H-E's estimands:**
  - the gap on the DVC replays, with a Wilson lower bound ≥ 0.10;
  - r primary;
  - the prevalence rate as Wilson k/n, pooled and per family.
- **Secondary estimates:** H-I, H-W, H-L, H-S, H-G, H-R, H-N (gate-based primary), `t_first`, denied repeats,
  conformance, IDR, AC, CM1 and CM2 exist as described. First-pass is run-level with the root rate beside it, and n/a on
  Track R.
- **Caps** (`runs_v2/caps.py`, `context.py`): 8 + 3 executions, A ≤ 3, B×3 3/3/2, US$10, calls 45 / 18 / 8, 60 turns,
  256k / 200k tokens, and 2,695 s at a 230 s timeout. The selection rules match 06 §3.
- **Sensitivities:** C1 execution-matched (the cut, one-sidedness, the replays), the token-matched axis and measure, the
  cap-bound resource caps with any-cap beside them, the threshold variants, and the recompute-equality precondition.
- **The moderators' constants:** 1 mover, ≤ 13 objects, no shadow, no curb or ramp, 3 of 4; the 0.45 cut.
- **Thresholds and protocol:** rater acceptance at 0.8 and 0.6; L2's ≥ 20 pairs and 10-point lift; the burn-in
  boundary; the interim; the block order and seed; `infra_policy_sha256`.

## Code-side notes for the manager (not lane B's fixes)

- `confirmatory.py`'s C1 reading already prints "(with Claude Haiku 5.5)". If the DEC-43 wording (D1–D4) changes, so
  must the string.
- `analyze_stage3(open_family2_on_c2_alone=True)` is a default. The operator's family-2 decision should be passed
  explicitly and recorded.
- The code gaps above, which lane A can take if assigned: N1, N2, N3, N4, N5, N6 (wiring), N8, and E3 if the operator
  keeps Newcombe.
