English translation of `WP3-analysis-v1.md` (sha256 `3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86`). The Chinese original is authoritative. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second LLM agent. Internal names are replaced as listed in README.md.

# WP3 analysis plan registration v1: misses and false alarms of the judges (confusion matrix)

- Version: v1.
- Drafted by: the data-and-pipeline agent, 2026-11-06T13:47 (local time) (`date`). Dispatched by the coordinating agent, [decision record].
- Reviewed by: the second-implementation agent, 2026-11-06; its 9 comments have been merged into §2, §3.2, §3.3, §3.4, §4, §5. The coordinating agent looked at it on 2026-11-06 ([decision record]) and changed §0 and §4.2: the WP1 operators are drafted by the isolated drafting agent, and the mapping of operators to check items is put in a separate file.
- Freeze: this file is frozen, and no longer changed, after its sha256 has been computed, recorded in `SHA256SUMS`, `chmod a-w` applied and it has been reported to the coordinating agent. A change means writing a separate `WP3-analysis-v2.md`, with the deviation recorded in `WP3-analysis-DEVIATIONS.md` in the same directory (append-only), stating whether the change was made before or after seeing which data.

## 0. Files cited (sha256)

| File | sha256 |
|---|---|
| `<agent folder>/review-2026-11-06/IMPROVEMENT-PLAN-2026-11-06.md` (WP1, WP3) | `4570ae9720974fa8fa4ad45485175ccb27ec4041bb3ebdf53ef8a5ba80bfea50` |
| `<agent folder>/review-2026-11-06/EXEC-PLAN-v4.md` (§2.1, §5) | `3620e50075235e4bb4943e6a5ef5538e22ea30517a508ec3bbab62be54669653` |
| new repository `data/derived/review_v1.json` (commit `9c25700`) | `88ff68d206b43da7df189691f10b2813890d64a4679e723efedf63c876b5780d` |
| new repository `data/site/laydown_platforms.json` | `a200ad18ccaebb495338334df6a9f715885602edf5545d736d4df8ad49f90643` |
| new repository `data/stage31/classification.json` | `2443dc951b327f772221cb324cb9f8f79dea277b1b5d4093f1bfdf828335e05e` |
| new repository `data/stage31/safety_margins.json` | `f02d32318eba238dbe337b71948996a71650d460f2f6dd2e16e3f3c1f127ee10` |
| new repository `data/site/safety_margins.json` | `d6297102579ab515c4b493afb9b221332c5d2ea21bd729f4e79df8a99a1d78db` |
| `v4/registration/WP4-before.md` (the retry and majority rules are taken from it) | `61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70` |

Registrations this file cites that are not frozen yet: `WP1-operators-v1.md` and `wp1_operators.json` ([decision record]: drafted by the isolated drafting agent, reviewed by the site-safety agent, placements set by the simulation agent); `wp1_operator_checks.json` (written by the data-and-pipeline agent and the second-implementation agent, see §4.2); `WP2-checks-v1.md` (drafted by the second-implementation agent). At the freeze their sha256 are added to the v1 appendix of §0. If they are not frozen by then, WP3 cannot start counting. [translator's note: this file has no appendix; the original does not say where the "v1 appendix of §0" is.]

## 1. Data the drafter has already seen

- Seen: the existing 108 counted runs (81 of Stage 3.1, 27 of the site), including all their verify_v3 verdicts, predicates, metrics and telemetry summaries (`review_v1.json`, `safety_margins.json`); the results of the second-implementation agent's blind review B1; the site-safety agent's `grades.json`; all the pilot data.
- Not seen: any mutant, or the results of mutant runs (none exist yet); the output of eval_v4 and of the new WP2 checks on any run (none exists yet); any answer of the WP10 experts.
- Therefore: for the sample of "known faults" in §3 (14 + 8 runs), the drafter knows their verify_v3 verdicts (all judged passed, see §3.2). This group is used only to report verify_v3's known misses, not to estimate the miss rate (§5.3).

## 2. The question to answer

Is the scene of a passing run actually right? For each judge, two things are measured:

- **Miss:** the scene is wrong, and the judge still judges it passed;
- **False alarm:** the scene is not wrong and the robot behaves correctly too, but the judge judges it failed.

There are three judges, reported separately, not combined:

1. **verify_v3**: the existing, frozen verifier.
2. **Augmented**: verify_v3 plus the new WP2 checks. Under item 4 of [decision record] of EXEC-PLAN-v4, these new checks are put into eval_v4, and their code is frozen by the source sha of `eval-v4-v1.0`.
3. **eval_v4**: the independent checker implemented clean-room by the second-implementation agent, frozen at `eval-v4-v1.0`.

- **Combination rule of the augmented judge (fixed):** the augmented judge judges passed if and only if verify_v3 judges passed and none of the 13 WP2 checks (`W2-PEN` to `W2-WATER`, as given in `WP2-checks-v1.md`) judges failed. A check that judges `not_evaluable` does not count as failed.
- **Independence:** the WP2 part of the augmented judge and eval_v4 are the same code (`eval-v4-v1.0`), so the "augmented" and "eval_v4" groups are not independent of each other. The only two truly independent implementations are verify_v3 and the execution layer and safety layer of eval_v4.
- **Unit of comparison:** for each run only one execution is compared: the selected execution; where none was selected, the last hazard execution. The judge's verdict on this one execution is used, not the run's `status`. Run-level result codes such as `BUDGET_EXHAUSTED` are not verdicts.
  - Example: Stage 3.1 is 50 passed and 23 failed by execution (and 8 have no execution), 49 / 32 by run. The selected execution of c04/O1/22 is judged PLACED, but the run is failed.

This is a descriptive measurement; it does not test pre-specified hypotheses. §6 has one paired comparison, which is descriptive only: a p value is reported, but no conclusion is drawn from it.

## 3. Samples and ground truth

### 3.1 Principles

- The ground truth must not come from the judge being evaluated (A9). The ground truth of each category below is fixed either by construction (mutants), or by a measurement independent of the three judges (known faults), or by expert adjudication (WP10). [translator's note: the original does not say what "A9" refers to; it is not a section of this file.]
- A run's "ground-truth category" must be fixed before the verdict of the judge being evaluated on it is seen. Mutants by construction; known faults by the rules of §3.2; those that need expert adjudication by §3.4.

### 3.2 Category W: the scene is wrong

1. **Mutants (the main sample):** all the mutants registered in WP1 under the two placements, scene only and goal plus scene, except the equivalent mutants.
   - Unit: one run of one mutant on one seed. Also reported by mutant: the seeds of the same mutant are combined by majority into one verdict (a tie counts as not detected); the majority rule and the retry rule for harness failures both follow `WP4-before.md`.
   - Each mutant carries its operator id and its placement. "Detected" follows WP1's definition and is reported in three kinds:
     - (a) stopped at the contract layer (not executed);
     - (b) judged failed after execution;
     - (c) not detected (judged passed).
2. **Known faults (only verify_v3's known misses are reported; not in the denominator of the miss rate):**
   - **8 cm platform:** runs that have an execution and whose built scene has a table or counter top 0.08 m high. Rule: `size_m[1] == 0.08` for `table` or `counter` in `data/site/laydown_platforms.json`, merged by run. Counted by this rule, the existing data have 14 runs: 8 of c02, plus 3 of W1 and 3 of W2 of i27-s2.
   - **Off the carriageway:** runs of capabilities 8 and 9 in which the vehicle body leaves the drawn carriageway in any frame. Rule: x ∈ [−1.8, 5.4], the vehicle width taken from the scene, computed as the off-carriageway computation of `review_v1.py`. The existing data have 8 runs.
   - These two rules use only geometric quantities, not the output of any judge, so they can serve as ground truth.
   - The definition of off the carriageway: if any part of the vehicle body's outline leaves the lane in some frame, it counts as off. The vehicle width is taken from the collider size in the scene. This is the same quantity as the second-implementation agent's `W2-LANE` (`off_road_max = 0` in every frame). Where the two differ in algorithm, this item prevails, and the second-implementation agent lists the differences in its development-set report.
   - **Necessarily detected by construction:** these two ground-truth rules are the same geometric rules as WP2's `W2-SIZE` (table height 0.72–0.76 m) and `W2-LANE` (x ∈ [−1.8, 5.4]). So the detections of eval_v4 and of the augmented judge on these 22 runs are constructed and are not evidence. [translator's note: as in the original; the 8 cm rule (a top 0.08 m high) and `W2-SIZE` (a table height of 0.72–0.76 m) are called the same geometric rule, though their stated values are not the same.]

### 3.3 Category C: scene and behaviour are both right

1. **Equivalent mutants:** the mutants in WP1 that change only decoration, not task-relevant geometry or physics (the main sample).
2. **Unmutated parent scenes:** the base scene of each mutant, run once each in the same batch of runs (with WP1's seeds).
3. **Those of the existing 108 runs without a known fault:** excluding the 22 of §3.2 item 2, and further excluding those sent to the experts under §3.4 that the experts judge wrong. This group can only be called "no fault found", not "confirmed correct", and is reported as such.
4. **The 5 c6 bridge-deck runs:** the 5 runs marked `verifier_false_positive` in `data/stage31/classification.json`, that is c06's O1/11, O1/22, O2/11, O2/22, O2/33. They belong to C, are known false alarms of verify_v3, and are reported separately. This classification was set by the manual review of Stage 3.1, not by verify_v3 itself. `W2-WATER` was designed on the basis of this false alarm, so the fact that eval_v4 and the augmented judge do not raise a false alarm on these 5 runs is likewise constructed and is not evidence.

### 3.4 Sample sent for expert adjudication (WP10)

- Among the existing 108 runs and all the unmutated parent scenes, every run on which the verdicts of verify_v3 and eval_v4 disagree is sent to the WP10 experts for adjudication.
- **How many are sent and how they are drawn is as given in `WP10-expert-v1.md`.** The second-implementation agent sets the cap in that registration, stratifies by the direction "which judges passed, which judges failed", and draws within a stratum by a hash ordering with a seed fixed in advance.
- Those beyond the cap and not sent, and those that cannot be rendered, are all counted separately and are not in the denominator.
- Those the expert majority judges "wrong" go into W, those judged "not wrong" into C; ties or "cannot tell" are listed separately and are not in the denominator. Reported once before and once after the adjudication.
- The experts do not know which judge gave which verdict (as in WP10's registration).

## 4. Primary outcomes (one set per judge)

1. **Miss rate (class W, mutants):** the proportion of mutants judged passed among all mutants. Also reported:
   - the miss rate by operator and by placement;
   - the counts of the three kinds: stopped at the contract layer, judged failed after execution, not detected.
2. **Matched detection rate (class W, mutants):** the proportion judged failed where the failing check item belongs to the operator's "matched checks". Which checks count as matched is listed in the separate `wp1_operator_checks.json`; see "The mapping must be frozen first" below.
   - Judged failed, but with a check item that does not match, counts as a "failure not matched" and is counted separately. This is so that "failed for another reason" is not counted as a detection.
   - This item is the primary outcome; the complement of the previous item (the "miss rate") is a secondary outcome. [translator's note: as in the original: §4 is headed "Primary outcomes" and lists the miss rate as its item 1, while this sentence calls the complement of the miss rate a secondary outcome; §7 also says that the definitions of the primary outcomes go into `analysis/prereg.py`.]
   - **The mapping must be frozen first ([decision record]):** which check items each operator matches is not put into `wp1_operators.json`, which the isolated drafting agent drafts, but into a separate file, `v4/registration/wp1_operator_checks.json`. This way the isolated drafting agent need not know which checks there are when drafting the operators.
     - this file is written by the data-and-pipeline agent and the second-implementation agent together, after the isolated drafting agent's operators are frozen;
     - the check ids of eval_v4 and WP2 are taken from the second-implementation agent's `v4/registration/eval_v4_check_ids.json` (its sha256 when this file is frozen is `0364aebbb25143fba37eea8254f3ba82e6f27ec8fb9699121ccb8d4f80bd691d`);
     - the predicate names of the verify_v3 column are filled in by the simulation agent.
     This mapping must be frozen together with WP1, before any mutant run.
3. **False-alarm rate (class C):** the proportion judged failed, reported separately for each of the four sources of §3.3, not combined.
4. **Known misses (verify_v3):** of the 22 runs of §3.2 item 2, how many are judged passed and how many failed. For those judged failed, whether the check item matches is looked at as well.
5. **Intervals:** every proportion is given a 95% Wilson interval (`analysis/stats.py: wilson_interval`). For what is reported by mutant, the unit is the mutant, with no cluster correction; this is stated as it is.
6. **eval_v4 judging `not_evaluable`:**
   - not in the denominator in the main analysis; counted separately.
   - a sensitivity analysis on the conservative side is also reported: in class W counted as not detected, in class C counted as no false alarm. [translator's note: as in the original; it does not say for which quantity this side is conservative: in class W it lowers the detection rate, in class C it lowers the false-alarm rate.]
7. **`INFEASIBLE_FOR_ROBOT`:**
   - what eval_v4 judges infeasible counts as detected in class W, but it has to match (a check item belonging to the operator); in class C it counts as a false alarm.
   - where the pipeline itself reports INFEASIBLE and eval_v4 also judges infeasible, it is listed separately.

## 5. Reporting rules

1. Each of the three judges gets one 2×2 matrix: ground truth (W, C) by verdict (passed, failed). Mutants stopped at the contract layer get a separate cell in the W row.
2. Every proportion is written as k/n plus a Wilson interval, not only as a percentage.
3. The known-fault group (§3.2 item 2) is **not in the denominator of the miss rate**; only verify_v3's verdicts on it are reported separately. Reason: before the registration the drafter already knew verify_v3's verdicts on these 22 runs; putting them in the denominator would bias the estimate. The verdicts of eval_v4 and of the augmented judge did not exist yet at the registration; their results on these 22 runs can be reported separately, likewise not in the denominator. But these are necessarily detected by construction (§3.2) and are not evidence.
4. **Selection bias:** verify_v3 is used both to select candidates and to report verdicts. But in the existing data only 4 runs that passed after evolution involve "selection" (`evolution` in `review_v1.json`); the other 66 passes are all the first candidate. The main text says this, without exaggerating it or ignoring it.
5. **WP4's flips:** if WP4 finds that some candidate's verdict flips between rebuilds, then the runs that use it (in C or in W) take the archived verdict of the time they were counted. The flip rate is cited from WP4, not recomputed here.

## 6. Secondary analyses (descriptive)

1. **verify_v3 versus augmented (paired):** on the same set of mutants, compare the two's "matched detections". With an exact McNemar test (`analysis/stats.py: exact_mcnemar`); b, c and p are reported, as description only.
2. The miss rate **grouped by failure class (F1–F13) and by site rule**, grouped as registered in WP1.
3. **Before and after exclusion:** if there are runs with a harness failure that exceeded the retry limit and have no verdict, report the two sets of numbers, before and after excluding them. Before the exclusion, runs without a verdict are counted as not detected, as the conservative side.

## 7. Code and freeze

- The computation goes in the new repository's `analysis/` and is generated by `make_all`. Proportions and intervals use the existing `analysis/stats.py`; new things are only added, nothing is changed.
- The constants of this plan, including the 8 cm and carriageway rules, the category names and the definitions of the primary outcomes, are written into `analysis/prereg.py`, which is tagged before the first counted mutant run (the name to be decided by the coordinating agent, e.g. `prereg-v4`).
- When data go into `data/`, they are registered in the MANIFEST with their provenance (the sha256 of the mutation list, eval_v4's tag and source sha).
- At the evidence freeze on 11/25, the sha256 of this file and of `SHA256SUMS` are registered in the MANIFEST.

## 8. Limitations to write into the paper

- "No fault found" in class C is not the same as "correct". The false-alarm rate of this part is estimated within what is known.
- The mutants cover only the registered operators; the miss rate cannot be extended to other kinds of fault.
- If the experts are few, the conclusions of the adjudication can only be written as description.
- The checks of eval_v4 and of the augmented judge were written after the 108 old runs had been seen (the second-implementation agent used them only as a development set). So their performance on these 108 runs does not count as independent evidence; independent evidence comes only from the mutants and the experts.
