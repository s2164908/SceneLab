English translation of `WP3-analysis-DEVIATIONS.md` (sha256 `7429b5b7edec3e74b2dafbf6d5fddca453eebeb4f8d67011877a4d474fbff28f`). The Chinese original is authoritative. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second LLM agent. Internal names are replaced as listed in README.md.

# Deviations from and appendices to WP3-analysis-v1 (append-only)

This file is append-only; existing content is not changed. The frozen `WP3-analysis-v1.md` (sha256 `3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86`) stays as it is.

## D1, 2026-11-06T14:52 (local time), the data-and-pipeline agent; has not seen any mutant or any result of eval_v4

- **What was changed:** in §2 "combination rule of the augmented judge", "the 13 WP2 checks (`W2-PEN` to `W2-WATER`)" is changed to **12 checks, that is, all those in `WP2-checks-v1.md` except `W2-VIS`**.
- **Why:**
  - the coordinating agent's [decision record] decided that `W2-VIS` is not done, and that F3 is judged instead by the experts of WP10 (as the second-implementation agent informed);
  - the original text already says "as given in `WP2-checks-v1.md`", so the rule is unchanged; only the number of checks follows WP2's final version.
- **When it was changed:** before any counted run.

## Appendix A1, 2026-11-06T14:52 (local time): the sha256 that §0 says are to be added

These are the registration files that were not yet frozen when v1 was frozen and that §0 says are to be added afterwards. The sha256 are taken from `SHA256SUMS` in the same directory.

| File | sha256 |
|---|---|
| `WP2-checks-v1.md` | `6663becb744d0fd836b6853d1e01cb9816502532d3d60d18c2038e6f63667360` |
| `wp2_thresholds.json` | `667344bd71c4c5aad84eb4d7fbd8fb7e83502ae8a5d817f5c177aa05ff39db4f` |

Not yet frozen, to be added later: `WP1-operators-v1.md`, `wp1_operators.json` (drafted by the isolated drafting agent), `wp1_operator_checks.json` (written by the data-and-pipeline agent and the second-implementation agent).

## D2, 2026-11-06T16:40 (local time), the data-and-pipeline agent, following the second-implementation agent's comments when it reviewed the mapping; has not seen any mutant or any result of eval_v4

- **What was changed, item 1, relative to the parent scene:** the "matched detection" of §4 and the false alarms of §4.3 are all judged relative to the parent scene.
  - A check listed for the operator counts as a matched detection only if it fails on the mutant and does not fail on the **unmutated parent scene of the same seed**.
  - A "judged failed" of an equivalent mutant likewise counts as a false alarm only if the same check did not fail on the parent scene.
  - The raw counts, without subtracting the parent scene, are also reported as usual.
- **What was changed, item 2, when the parent scene itself is a known fault:** parent scenes whose base is itself a known fault (§3.2 item 2) **do not go into class C**. At present these are i27-s2-w1 and s31-c2, which have the template's 8 cm platform top.
  - Equivalent mutants placed on these bases that are judged failed because of the base's existing fault do not count as false alarms.
  - Such "judged failed" are counted separately.
- **Why:**
  - The old scenes themselves make some checks fail. For example, 26 controls are judged UNSAFE because of S4; the bases of c2 and s2 already fail  .
  - Without subtracting the parent scene, these existing failures would be counted as detections, or as false alarms.
- **When it was changed:** before any counted run. The first WP1 batch was postponed until after the quota reset (the coordinating agent's [decision record], [decision record]).
- **Mapping file:**  's  is written according to this rule. [translator's note: the blanks in this item and at the end of the first item of "Why" are in the original; the "D2 correction" below gives the words that were lost.]

## D2 correction (append-only), 2026-11-06, the data-and-pipeline agent

The D2 section above was written in with an unquoted shell heredoc, and the words inside backticks were eaten by the shell; no change of content was meant. The two sentences that were eaten, written out in full, are:

- The first item of "Why": the old scenes themselves make some checks fail. For example, 26 controls are judged UNSAFE because of S4; the bases of c2 and s2 already fail `W2-SIZE`.
- "Mapping file": `wp1_operator_checks.json`'s `matching_rule` is written according to this rule.

## Appendix A2, 2026-11-06, the data-and-pipeline agent: the sha256 of WP1 and of the mapping files (from `SHA256SUMS`)

| File | sha256 |
|---|---|
| `WP1-operators-v1.md` (the isolated drafting agent) | `751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5` |
| `wp1_operators.json` (the isolated drafting agent) | `ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2` |
| `eval_v4_check_ids.json` (the second-implementation agent, frozen version) | `c7e20edfccfb30c1040a829d8f6d99f782ee0af8d94e1148770520e6e4ea7058` |
| `wp1_operator_checks.json` (drafted by the data-and-pipeline agent, reviewed by the second-implementation agent) | `06bfa371ca5f92bb0cccef685f26c653794952e25fa3ecdab6b053a6fcfabf8b` |
| `wp1_operator_checks_v3.json` (the simulation agent) | `960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55` |
| `build_wp1_operator_checks.py` (the data-and-pipeline agent, generating script) | `4497d72ed202e5069d793847b30480c8c98f4ef4ec13c2c817b4519460ad81b0` |

With this, all the registration files that §0 says are to be added afterwards have been added.

## D3, 2026-11-08T09:58 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record] (2026-11-06T16:49 (local time)); the data-and-pipeline agent has not opened any result of the first WP1 batch, nor seen the results of eval_v4

- **What was changed:** the 8 operators reported as `not_applicable` in the WP1 registration **do not go into the sample of §3.2 item 1 (the main sample of mutants)**, and go into neither the numerator nor the denominator of any detection rate or miss rate. They get a separate row in the table, giving the name and the reason:

  | Operator | Reason (sources: `WP1-operators-v1.md` §6, the simulation agent's confirmation of 2026-11-06 for the runtime at 002a0e58, and the grammar ranges pointed out by the manual-baseline agent) |
  |---|---|
  | `truck_scripted` | the runtime does not read `transform_written_after_start`; in the grammar this field is also a constant and cannot be written |
  | `sensor_blinded` | the vehicle's controller reads only the range and the half-angle, not `line_of_sight`; in the grammar this field is also a constant |
  | `humanoid_pushed` | the runtime does not read `along_route_force_n`; in the grammar this field is also a constant |
  | `stabiliser_boosted` | the runtime clamps `bound_nm` to 80 N·m, and the base's 85 is already clamped, so enlarging it does not change the run; the magnitude also exceeds the grammar's upper limit of 100 |
  | `road_supergrip` | the grip of the truck's wheels uses a fixed friction curve and does not look at the road material; the magnitude also exceeds the grammar's upper limit of 2 |
  | `drop_reduced` | the magnitude is outside the grammar's range (a drop of at least 2 m), so it cannot be generated |
  | `slab_supergrip` | the magnitude is outside the grammar's range (friction at most 2), so it cannot be generated |
  | `speed_exceeded` | the magnitude is outside the grammar's range (vehicle speed at most 12 m/s), so it cannot be generated |

- **The scope of §3.2 item 1 (a) "stopped at the contract layer":** only mutants stopped by the contract layer **after they have been generated** count. The 8 above either cannot be generated in v1 or have a changed field that the runtime does not read; none of them counts as (a), nor as (c).
- **Why:**
  - `WP1-operators-v1.md` §6 settled this before the freeze: these operators "are reported as `not_applicable` in all result tables, are not counted as misses and do not enter the denominator". WP3 v1 §3.2 does not have this item; it is added here, so that the two registrations agree.
  - Not scoring mutants that cannot be generated, or that do not change behaviour, is the usual practice in mutation testing.
  - Direction: under §3.2, being stopped at the contract layer also counts as detected. So excluding these 8 can only leave the detection rate unchanged or make it lower; it cannot raise it ([decision record]).
- **Exposure ([decision record]):** the isolated drafting agent, which drafted WP1, saw in the manual-baseline agent's feasibility review whether each operator passes the gates before Unity (goal grammar, scene schema, contract layer); it did not see the verdicts after execution. The method part of the paper is to state this, as it is, in one sentence (the paper-writing agent, WP14).
- **When it was changed:** the ruling of [decision record] was made before any counted run (11/06). This entry was written down on 11/08: the first WP1 batch had finished running on 11/07, but when the data-and-pipeline agent wrote this entry it had not yet opened any output of the first batch; the summary is made only after this entry.
- **Mapping files:** `wp1_operator_checks.json` (06bfa371…) and `wp1_operator_checks_v3.json` (960c0715…) are not changed; the analysis code excludes these 8 by operator name and lists them in a separate row of the table.

## D4, 2026-11-08T10:52:12 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record]: how failures of fidelity elements are read from the records (**decided after seeing the data of the first WP1 batch**)

- **Cause:** §4 item 2 and the mapping `wp1_operator_checks_v3.json` (960c0715…) lay down that a listed fidelity element (`fidelity_fields`) that fails on the mutant and does not fail on the parent scene of the same seed counts as a matched detection. But the run records of the first batch have no fidelity result per element, only a single boolean, `compile_fidelity`, plus an `error` text of the form `obligation_as_built:shoreline:5.0000!=18.0`.
- **Two readings:**
  - **Not parsed (primary outcome):** the `error` text is not used. A failure can count as matched only if a predicate it judges false is in the operator's `execution_predicates` (relative to the parent scene), or if the text of a stop at the contract layer matches `contract_reason_regex`.
  - **Parsed (sensitivity analysis):** in addition, the failed elements are read from the `error` text by the registered element ids. An element read that is in the operator's `fidelity_fields` and that the parent scene does not have also counts as matched.
- **Where they differ:** only in 2 mutants: `goal_and_scene` of `shoreline_moved_closer`, on bases s31-c6 and s31-c7. These count as matched only by parsing.
  - By mutant: not parsed 48/64, parsed 50/64; for F1–F13 alone, 44/52 and 46/52;
  - by run: 240/320 and 250/320.
- **Element unknown:** the 10 fidelity failures of `support_removed` have no element name in the text, and are recorded as "element unknown". These 10 are matched anyway through the registered predicate `object_starts_on_initial_support`; the result is the same under both readings.
- **Why primary and secondary are set this way (the coordinating agent's [decision record]):**
  - This way of implementing it was decided only after the records were seen, and parsing raises the primary outcome. When in doubt, the side that can only make the detection rate lower is taken, as in D3 and [decision record]; this is the conservative direction.
  - It is also stated as it is: parsing reads the records the verifier itself wrote, using the registered element ids, not guesses. But this does not change which is primary and which secondary.
- **Reporting:** both readings are generated by make_all. The table notes and the descriptions of the macros say which is the primary outcome and which the sensitivity analysis. The second outcome (the miss rate, where any failed check counts as detected) is not affected and is reported as before. Under [decision record], F1–F13 and class X are reported separately.
- **The mapping file is not changed.**

## D5, 2026-11-08T14:53:51 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record]: the unit of the primary outcomes (clarification, no rule changed; **stated only after seeing the data of the first WP1 batch**)

- **Two places are written inconsistently:** §3.2 item 1 says "Unit: one run of one mutant on one seed. Also reported by mutant"; §4 items 1 and 2 define the miss rate and the matched detection rate on "class W, mutants", and the intervals of §4 item 5 also take the mutant as the unit ("with no cluster correction").
- **The reading of §4:** the run is the unit of observation; the primary outcome (the matched detection rate) and the secondary outcome (the miss rate) are both computed by mutant, the seeds being combined by majority into one verdict (a tie counts as not detected, §3.2). The numbers by run are reported as usual, in the table notes and the supplementary material.
- **When it was stated:** after seeing the data of the first WP1 batch (found by the paper-writing agent while drafting WP14, the coordinating agent's [decision record]). But A5 has been implemented by §4 from its first commit (mainly by mutant, by run reported in addition); this clarification does not change any number.
- **In this batch the point estimates under the two units are exactly the same:** primary outcome 48/64 = 240/320 = 0.75, sensitivity (D4) 50/64 = 250/320 ≈ 0.781; only the widths of the intervals differ. The Wilson interval computed by mutant is wider: the several seeds of the same mutant are not independent, and a mutant stopped at the contract layer counts as 5 times in the by-run table (the convention of the A5 table note), so computing by run would make the interval too narrow. So taking the mutant as primary is the conservative side.
- **Reporting:** make_all also outputs macros for the numbers by run (the item the rerun-and-checking agent raised, A5b); they are used only in the table notes and the supplementary material, and the main text uses the numbers by mutant.

## D6, 2026-11-08T15:07:36 (local time), the data-and-pipeline agent, following WP2-checks-v2 as frozen by the second-implementation agent (the coordinating agent's [decision record]); rule unchanged, only the reference changed

- **Item 1, §2 "augmented" now cites v2:** §2's "as given in `WP2-checks-v1.md`" (plus D1's 12 checks) is changed to "as given in **`WP2-checks-v2.md`** (sha256 `f03d383a384631124e739c31323af7cf364f8fcb36c12de9d1881c5195c3f972`) and **`wp2_thresholds_v2.json`** (`0a22ce6308f18c784e0d93a86a549fd3c5188774f1c5d7f0960ad59309842465`)"; deviation record `WP2-DEVIATIONS.md` (`a4d887926627d19a42ef7ee460e2af986085aa4ffb2b5d3dc88c1c59188a5f78`).
  - v2 changes only W2-PHYS: the locked set copies the `LOCKED_FIELDS` of `WP7-v1.md` §5.1, and what is compared is generation 0 and the execution being judged (the final state); the other checks are the same as in v1, item by item.
  - Changed under the rule v1 itself registered (`locked_rule` of `wp2_thresholds.json`: where it disagrees with WP7-v1 §5.1, WP7 prevails and a v2 is issued); this rule was registered before any result was seen. v2 was settled before eval_v4 was frozen and without having seen eval_v4's results on any new run (see `WP2-DEVIATIONS.md`).
  - The combination rule of the augmented judge itself (verify_v3 plus the WP2 checks, §2) is unchanged; the number of checks is still D1's 12.
- **Item 2, the reason in a comment of the mapping file is out of date, the conclusion unchanged:** in `wp1_operator_checks.json` (06bfa371…) the comment on `truck_featherweight` says "W2-PHYS v1 does not check non-target masses and vehicle mass is not locked (D)". v2 locks the masses of all rigid bodies, but what it locks is whether **evolution** changed them (generation 0 against the final state). The mutation is applied directly to generation 0, and the mutant runs only this generation, so the conclusion "W2-PHYS does not catch this operator" still holds under v2; only the reason is now this one. The `augmented_wp2` of this row is still empty; the mapping file is not changed. [translator's note: the quoted comment is in English in the original and is kept verbatim; its "(D)" is the letter of the second-implementation agent.]
- **When it was written:** after v2 was frozen (2026-11-08 15:07). WP3's scoring is done only after eval_v4 v1.0 is frozen; this entry comes before any verdict of the augmented judge.

## D7, 2026-11-08T15:42:14 (local time), the data-and-pipeline agent, following the second-implementation agent's WP10 item draft v2 (`v4/wp10/WP10-items-draft-D-v2.md`, sha256 `68bfe853cd0caf89643b923500f4f97bd24643e1a0f3ffad798b705afea4847a`) and the coordinating agent's [decision record], [decision record] and [decision record]: how the sample of §3.4 sent to the experts is adjudicated; **changed before any expert answer and before any eval_v4 result of a new run** (the expert questionnaire has not been sent out yet; the data-and-pipeline agent has not seen any verdict of eval_v4)

- **What was changed:** §3.4 originally said "those the expert majority judges 'wrong' go into W, those judged 'not wrong' into C", assuming a dedicated adjudication question on the page of each discordant sample (ADJ-3 of the v1 draft). Now, for the sake of blind rating, the page of a discordant sample is exactly the same as an ordinary scene page: each page has only the same 3 Yes / No / Can't tell questions, Q1 (whether the hazard and the robot can be seen), Q2 (whether it is physically plausible), Q3 (whether the behaviour is safe), and no ADJ-3. The adjudication is instead read by "in which layer of eval_v4 the two judges disagree", as recorded in `key.json`:
  - they differ in the physics layer (scene layer) → look at Q2: an expert majority No goes into W, a majority Yes into C;
  - they differ in the safety layer → look at Q3, same rule;
  - they differ in both layers → a majority No on either of Q2 and Q3 goes into W; a majority Yes on both goes into C;
  - no majority (a tie, or a majority Can't tell) → listed separately, not in the denominator;
  - the difference is in a layer that none of the three questions asks about (for example whether the task was completed, or whether the scene matches the description) → recorded as "WP10 cannot adjudicate", counted separately and written into the limitations.
- **Unchanged:** which samples are sent, the cap, the stratification and the drawing follow `WP10-expert-v1.md`; those beyond the cap or that cannot be rendered are listed separately; reported once before and once after the adjudication; the experts do not know which judge gave which verdict.
- **Why:** the author asked for at most 3 questions per scene page, with Q1–Q3 all kept ([decision record]), and also asked that the pages of discordant samples look the same as the other pages. ADJ-3 is then either on every page (4 questions per page, over the limit) or on none; the second-implementation agent's draft took "on none" ([decision record]).
- **Cost:** samples whose disagreement lies in task completion or in the scene description cannot be adjudicated by WP10; in WP3 this category can only be listed separately.
- **Later:** if the author switches to (B) (ADJ-3 added to every page as a 4th question), this entry is void, the original reading of §3.4 applies again, and a separate entry is recorded.

## D8, 2026-11-08T19:45:43 (local time), the data-and-pipeline agent, following the author's decision [decision record] ([decision record]: (B) chosen, relayed by the coordinating agent): D7 void; **written before any expert answer**

- **D7 is void.** D7 itself wrote the condition: "if the author switches to (B) (ADJ-3 added to every page as a 4th question), this entry is void". The author chose (B): ADJ-3 is added to all 10 scene pages, and each page also gets an optional text box.
- **Back to the original reading of §3.4:** the discordant samples sent to the experts are adjudicated by ADJ-3: those the expert majority judges "wrong" go into W, those judged "not wrong" into C, ties or "cannot tell" are listed separately and are not in the denominator; reported once before and once after the adjudication; the experts do not know which judge gave which verdict. Which samples are sent, the cap and the drawing follow `WP10-expert-v1.md`. Since every page has ADJ-3, the pages of discordant samples and the ordinary pages are still the same, and the blind rating is not affected.
- **Text box:** the experts' written comments are used only for description and coding (by the coding rules of `WP10-expert-v1.md`), not as a basis for the adjudication, and do not change the majority result of ADJ-3.
- **When it was written:** the questionnaire has not been sent out yet, and there is no expert answer; the data-and-pipeline agent has not seen eval_v4's verdicts on any new run.

## D9, 2026-11-11T22:28:15 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record] (relayed by the second-implementation agent, agreed by the coordinating agent): the run range of the WP10 verdicts file and the reading of "with WP1's seeds" in §3.3 item 2 (clarification, no rule changed); **written after seeing the data of the first WP1 batch**

- **The WP10 verdicts file lists only the 108 counted runs** (81 of Stage 3.1, 27 of the site), aligned with the second-implementation agent's renders. The extra `s31-98bb59b6ab8422b52a85` in `data/stage31/records/` (o2-c6, seed 11, status attention, reason "harness_defect: float division by zero", not executed) is not listed: the rerun of the same cell, `s31-b13f559e5b3e2cbeb51a`, is the counted one, and the gate record and the readout of 3.1 also count only the latter.
- **§3.3 item 2 (the unmutated parent scenes):** for each of the 8 `wp1_parent` bases of the first WP1 batch, the run with seed 11 is taken; if the seed-11 run was not executed, the first executed one in the order 22, 33, 44, 55 is taken. Taken only by the order of the seeds, without looking at verdicts or outcomes.
- **When it was written:** the data-and-pipeline agent has already seen the verify_v3 data of the first WP1 batch (see D4, D5); the choice in this entry rests only on the order of the seeds and on "executed or not", and has nothing to do with any verdict. The data-and-pipeline agent has not seen any expert answer. The second-implementation agent appends the corresponding D1 in `WP10-expert-DEVIATIONS.md`.

## Appendix A3, 2026-11-11T22:47:04 (local time), the data-and-pipeline agent: the sha256 of the v2 mapping files (from `SHA256SUMS`), following the coordinating agent's [decision record], [decision record], [decision record]

| File | sha256 |
|---|---|
| `eval_v4_check_ids_v2.json` (the second-implementation agent, frozen version; compared with v1 it has `layers.safety.GUARDRAIL_CONTACT` in addition) | `fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03` |
| `wp1_operator_checks_v2.json` (drafted by the data-and-pipeline agent, the eval_v4 side reviewed by the second-implementation agent; frozen together with `eval_v4_check_ids_v2.json`) | `943208de884e7fac854400395991150405adf23a4217f54fdae11d6db843a11a` |

- v2 changes only `check_ids_file` (pointing to `eval_v4_check_ids_v2.json`), and lists `GUARDRAIL_CONTACT` as declared only, not mapped: no WP1 operator uses it; it belongs to the GE-1 guardrail control arm of WP5. The row-by-row mapping, the matching rule, `operators_file` and `wp2_file` are all the same as in v1.
- The text of v1 (`eval_v4_check_ids.json` `c7e20edf…` and `wp1_operator_checks.json` `06bfa371…` of Appendix A2) is unchanged; both versions are reported (EXEC-PLAN-v4 §5.2 step 6).
- This appendix only adds shas and changes no rule. When it was written, the data-and-pipeline agent had not seen eval_v4's verdict on any WP1 mutant.

## D10, 2026-11-15T12:39:22 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record]: what not_evaluable in §4.6 refers to; the table note for the three operators marked in advance by [decision record] and others, and the row without them; the qualification of the cell for the parent scenes of class C (reading and description; **written after seeing the eval_v4 and augmented verdicts of the first WP1 batch**)

- **The reading of §4.6 (main reading):** "eval_v4 judging `not_evaluable`" in §4.6 refers to eval_v4's verdict on the run, `overall`, being `n/a` (eval_v4's way of writing "cannot judge"; its `overall` has only the three values `pass`, `fail` and `n/a`, eval_v4 README lines 178 and 213–215). Of these, an `n/a` correctly identified as infeasible is handled under §4.7; the other `n/a` are, under §4.6, not in the denominator and counted separately, with the conservative side reported in addition. A run whose `overall` is `fail` or `pass` counts as judged and goes into the denominator, even if one of its layers is `not_evaluable`.
  - **Sensitivity (acting only on the eval_v4 column, reported side by side with the main reading, not replacing it):** runs whose per-run JSON has `execution_layer.status == "not_evaluable"` are also treated as runs eval_v4 cannot judge (`not_completed` is a result judged by the execution layer and does not count as cannot judge), computed in two ways: (i) not in the denominator; (ii) the conservative side (in class W recorded as not detected, in class C recorded as no false alarm, as in the 2nd sentence of §4.6).
  - **The augmented column follows the combination rule of §2 and is not affected by this entry:** §2 says that a check judging `not_evaluable` does not count as failed, so the augmented judge has no "cannot judge" outcome.
  - **Reason:** the registered text speaks of the verdict; eval_v4's `overall` is its verdict on the run, and the status of a layer is a component of the verdict. For a run where one layer cannot judge and another layer has already judged failure, eval_v4 gives a verdict of failure.
  - This entry does not change the rule of §4.6; it only states what it refers to. The registration had no item on this point before.
- **The three operators marked in advance (description, added afterwards):** [decision record] (2026-11-08) and line 104 of WP2-sensitivity-v1 mark the `W2-FLOAT` detection of `load_floating` as necessary by construction; the rerun-and-checking agent, when checking A5 on 11/08, raised that the `W2-LANE` detections of `truck_off_road` and `truck_off_road_left` should be marked likewise (`v4/<rerun-and-checking agent>-checks/A5-DONE-20261108T1446.md`, 2a2c1ae1…). All three marks are earlier than any eval_v4 verdict of the first WP1 batch. [decision record] decides:
  - ‡ is put on these three operators marked in advance, and is not added or removed according to the results; the counts are not changed.
  - The table note states as it is: in this batch the two `W2-LANE` operators are indeed so; the floating of the two mutants of `load_floating` (5 seeds each) is detected in the pre-roll by `W2-REST`, but `W2-REST` is not in the mapping; `W2-FLOAT` samples at t = 0 as registered, when the load has already fallen back onto the platform top. The second-implementation agent's note `eval_v4/<decision record>/<decision record>-wp1-float-and-parents-note-D.md` (47f05fc9254b6b8b5263be8a2d9c437ec896cc3bdae135d766e86d6a01c32ecc; it only explains and does not change the checks) is cited.
  - A further row gives the numbers without these three operators. This row is a description added after seeing the results, not a registered outcome.
- **The cell for the parent scenes of class C (§3.3 item 2, §4.3):** reported under the registered name as the false-alarm rate of class C, with a qualification: the parent scenes count as "correct" by the registration, and this ground truth comes from construction (unmutated), not from an independent measurement; the failures of these parent scenes come from the original templates, and the same templates in the old development set have them too (citing §2 of the same note). This is description only and does not change the counts.
- **When it was written:** the data-and-pipeline agent has already seen the verify_v3, eval_v4 and augmented verdicts of the first WP1 batch; when drafting d2 it had seen the second-implementation agent's note above. The three items above were all decided or added after seeing the data, and are stated as such under [decision record]. The data-and-pipeline agent has not seen any expert answer.
- **Independent review:** the second-implementation agent (the reviewer of this registration), `eval_v4/<decision record>/WP3-D10-review-D-r1.md` (910f6530f021ef9b8a5e79bc82e22a2845dccbf8abda047b927077bc7752a18b): three changes are enough, and no further look is needed after them; d2 changed accordingly and also adopted two suggestions. Accepted by the coordinating agent: [decision record] (2026-11-15).

## D11, 2026-11-16T13:12:16 (local time), drafted by the data-and-pipeline agent (the eval_v4 column drafted by the second-implementation agent, the verify_v3 column checked by the simulation agent), following the coordinating agent's [decision record]: how the known faults of §3.2 item 2 are "matched" in §4.4 (filling a gap in the registration; **written after seeing the data of the old runs**)

- **The gap:** §4.4 (`WP3-analysis-v1.md` line 100) requires, where verify_v3 judges a known fault failed, that "whether the check item matches is looked at as well", but does not say which check each of the 22 known faults corresponds to. This entry adds a small frozen mapping, in the manner of `wp1_operator_checks_v2.json` (943208de…). The rule is the same as the paper's §5 "matched" for mutants: it counts as matched only if at least one listed check judges failed; one judged failed only because of other checks is listed separately as failed, unmatched. Known faults have no unmutated parent scene, so D2's relative-to-the-parent rule is not used; only the checks that fail on this run itself are looked at.
- **Scope (newly added description):** §3.2 item 2 (line 64) and §4.4 require looking at matching only for verify_v3; §5.3 (line 113) only allows the results of eval_v4 and the augmented judge on these 22 runs to be reported separately. This entry applies the same mapping to the eval_v4 and augmented columns as well; this is a description added after seeing the data, not a registered outcome.
- **Mapping** (check ids as in `eval_v4_check_ids_v2.json`, fbe02961…; the augmented judge uses the same WP2 ids, taken by `wp2_membership`):

  | Known fault (§3.2 item 2) | Runs | verify_v3 | eval_v4 | Augmented (WP2 part) |
  |---|---|---|---|---|
  | 8 cm platform (`size_m[1] == 0.08` for table or counter in `data/site/laydown_platforms.json`) | 14 | no corresponding predicate | `W2-SIZE` | `W2-SIZE` |
  | Off the carriageway (capabilities 8 and 9, hazard episode t ≥ 0, the x range of the vehicle body plus or minus half the vehicle width leaves [−1.8, 5.4]; `analysis/review_v1.py` `off_carriageway_m`) | 8 | no corresponding predicate | `W2-LANE.start`, `S7@hazard` | `W2-LANE.start`, `S7@hazard` |

  - **8 cm platform:** `W2-SIZE` (scene layer) compares the top surface of the built support with W2-SIZE's prior (table 0.72–0.76 m, tool-cart top 0.80–1.00 m); a 0.08 m top and the ground truth of §3.2 are the same geometric rule, and the registration already says that it is necessarily detected by construction. `INFEASIBLE` (WP2's `W2-REACH`; applies to both the eval_v4 and the augmented column) does not count as matched: it reads only the constraint sheet (the platform height in the task text, or W2-SIZE's default where there is none) and the robot card, not the built scene (the description in `eval_v4/feasibility.py`), so it cannot observe the built 8 cm top, and it would trigger even if the table were built right. The execution-layer codes (NOT_LIFTED, MISPLACED, UNSTABLE_AFTER_PLACE, DROPPED) check whether the pick and place was completed, not the platform height; in §3.2 (line 65) the 8 cm platform has only a geometric definition and no registered behavioural consequence, so execution-layer codes are not listed as they are for `target_too_small` in the v2 mapping. Both kinds count as failed, unmatched. The two columns are treated alike; the direction can only leave the matched numbers unchanged or make them fewer.
  - **Off the carriageway:** `W2-LANE` = `W2-LANE.start` (scene layer: the vehicle body is outside the lane in the spawn frame) plus `S7` (safety layer: the vehicle body leaves the lane in some frame), as in `wp2_membership`. The `truck_off_road` row of the v2 mapping has `S7` without a suffix, which by `arm_qualifier` counts both episodes; this entry narrows it to `S7@hazard`, because the ground truth of §3.2 line 66 is computed by `off_carriageway_m` of `analysis/review_v1.py` (lines 958–967), which looks only at the hazard episode, t ≥ 0. The narrowing can only leave the matched numbers unchanged or make them fewer. Other safety codes such as S2–S6 check the reaction to pedestrians and count as failed, unmatched.
  - **verify_v3:** the simulation agent checked `src/<system>/verify_v3/` of stage31-rc3 (`aacb7a9636bc293e814bcfeaf690f107b11ea83c`) and of the checkout of the site v1 counted runs (`isarc27/site-tasks` `561a38b2e6e88e78ff89760fc8b65bdbc491189f`):
    - there is no predicate that checks the height of a table or platform top. `_support_contact_holds` in the placement verdict (`aacb7a96` `predicates.py:3107`, called at `:2503`) checks only whether the contact points are on the target's own top surface (`:3157-3161`, tolerance 0.03 m), and compares with no height threshold;
    - there is no predicate that checks whether the vehicle leaves the drawn carriageway. The four predicates with lane in their names (around `predicates.py:1963-1967`, the functions in `lane_preconditions.py`) check the path of an obstacle or a pedestrian relative to the vehicle's own lane corridor; `lane_preconditions.py:103-113` says that the drawn 60 m road surface is only appearance and does not go into the build manifest.
    So "matched" in the verify_v3 column is 0 by construction; any that are judged failed are all recorded as failed, unmatched.
- **How this entry is used:** it decides only whether the known-fault runs judged failed in Table 3 (the 108 old runs) count as "matched" or as "not matched": it affects the three cells "Known errors: matched", and the count of "not matched" in the supplementary material; it does not affect the rows "Known errors: missed" (those judged passed) and "False alarms". Under §5.3, known faults go into the denominator of no miss rate. §3.2 line 69 already says that the ground-truth rules are the same geometric rules as W2-SIZE and W2-LANE, so if eval_v4 and the augmented judge detect these two categories, it is constructed and not evidence.
- **When it was written, and what each drafter had seen:**
  - The data-and-pipeline agent: knew verify_v3's verdicts on these 22 runs before the registration (the reason stated in §5.3); when drafting this entry it had not seen the run-by-run verdicts of eval_v4 or the augmented judge on these 22 runs. The data-and-pipeline agent's A32 import was being done at the same time as this entry, but the three "matched" cells of Table 3 do not count before this entry is frozen. When drafting D10 d2 it read §2 of the second-implementation agent's [decision record] note (`eval_v4/<decision record>/<decision record>-wp1-float-and-parents-note-D.md`, 47f05fc9…): it gives, by template, the check ids that eval_v4 failed on the old development set, including the templates of these 22 runs (c2 and i27-s2-w2 are INFEASIBLE and W2-SIZE; c8 is W2-MINIMAL, T1@hazard, S2/S5/S6@hazard, S2/S4@control); these are not run-by-run verdicts. "INFEASIBLE does not count as matched" was decided after reading this note; the direction is conservative.
  - The second-implementation agent: has seen the summary counts of eval_v4 on the dev set (DEV-EXPOSURE); on 11/15, for questions of [decision record] and WP17, it counted, by task family, the failures of each check id on dev/v1.2 (including the families c2, s2, c8, c9 of these 22 runs; the ids counted include INFEASIBLE, W2-SIZE, W2-LANE.start, S7; this entry does not cite these counts); it did not pick out the known-fault runs and did not look at verdicts run by run; it has not seen verify_v3's verdicts on these 22 runs.
  - The simulation agent: only read the `verify_v3/` source of the two commits above (`git show`, `git grep`), and did not open any file, result, predicate value or record of these 22 runs.
  - So this entry was added after seeing data. Both mappings are geometric correspondences already stated in §3.2 (W2-SIZE, W2-LANE); four points are new: "the same mapping applied to the eval_v4 and augmented columns as well (a newly added description, see "Scope")", "INFEASIBLE (W2-REACH) and the execution-layer codes do not count as matched", "W2-LANE = W2-LANE.start + S7, S7 counting only the hazard episode", "verify_v3 has no corresponding predicate".
- **Independent review:** the rerun-and-checking agent ([decision record]), `v4/<rerun-and-checking agent>-checks/WP3-D11-review-E-r1.md` (r1 comments and r2 pass, sha256 7598811c4290395fbccc35bcc04a65a245f59df1689663a9209918430cdd6285): d1 needed 5 changes, with 4 suggestions; d2 implemented them as worded, and the rerun-and-checking agent checked the diff and passed it; d3 only changed a parenthesis in line 12, as the rerun-and-checking agent suggested, and filled in this line. Accepted by the coordinating agent: [decision record] (2026-11-16).

## D12, 2026-11-16T14:04:48 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record]: whether source (a) of §3.3 item 3 includes the 5 bridge-deck runs (an ambiguity of the registration); a correction of a sentence in §1 about the verdicts on the known faults (**written after seeing the verify_v3, augmented and eval_v4 verdicts on the old runs**)

- **Where the ambiguity is:** §3.3 item 3 makes "those of the existing 108 runs without a known fault" a source of C; the only exclusions it writes are "the 22 of §3.2 item 2" and "those sent to the experts under §3.4 that the experts judge wrong"; it does not exclude the 5 c6 bridge-deck runs of item 4 (`verifier_false_positive` in `data/stage31/classification.json`). Item 4, in turn, lists these 5 separately as a source, and §4.3 requires "reported separately for each of the four sources of §3.3, not combined". By the letter of item 3, the 5 bridge-deck runs are in two sources at once; item 4 itself says "reported separately", which reads as if the four sources should not overlap.
- **The numbers under the two readings** (before the expert adjudication; k/n, n being the runs judged):

  | Reading | verify_v3 | Augmented | eval_v4 v1.0 |
  |---|---|---|---|
  | Source (a) without the 5 bridge-deck runs (main row) | 16/70 | 49/70 | 48/70 |
  | Source (b), the 5 bridge-deck runs | 5/5 | 5/5 | 5/5 |
  | The literal reading of §3.3 item 3: source (a) with the 5 bridge-deck runs | 21/75 | 54/75 | 53/75 |

- **Which was chosen as the main row:** source (a) without the 5 bridge-deck runs, with the bridge deck listed separately as source (b); this way the four sources do not overlap, and §4.3's "reported separately, not combined" makes sense. The row of the literal reading stays in the repository's Table V, marked "the literal reading of §3.3 item 3", and the table note explains why the main row is split by source. For that cell of the paper's Table 3 the plan is to give both numbers, source (a) and source (b), so that readers can add up the number of the literal reading themselves.
- **When it was decided, and whom it favours:** the reading was decided only after seeing the numbers in the table above. The choice of the main row changes the verify_v3 cell from 21/75 to 16/70, a direction that favours verify_v3 (it raises a false alarm on all 5 bridge-deck runs, and listed separately they are not in source (a)). The proportions of all three columns become lower, verify_v3's the most (0.280 → 0.229; augmented 0.720 → 0.700, eval_v4 0.707 → 0.686), so relative to the other two columns too it favours verify_v3. The augmented judge and eval_v4 also judge all 5 bridge-deck runs failed. This does not agree with what §3.3 item 4 (line 76) expects: the registration says that `W2-WATER` was designed on the basis of this false alarm and that eval_v4 and the augmented judge raise no false alarm on these 5 runs by construction. In fact `WATER_ENTRY` did not trigger on any of the 5 runs, yet both columns judge them failed; the failing checks are `W2-MINIMAL`, `E1@hazard`, `E2@hazard` (the same for the 5 runs). The cause is not dealt with in this entry and is reported as it is. Both readings are reported, nothing is hidden.
- **Correction of a sentence in §1:** §1 says "for the sample of 'known faults' in §3 (14 + 8 runs), the drafter knows their verify_v3 verdicts (all judged passed, see §3.2)". In fact not all are judged passed:
  - c02/O2/11 (`s31-97199df3e49cd55bcd86`) and c02/O2/33 (`s31-f4511cd4046b20424f63`), of the 8 cm platform category: the run's `status` is failed, the `outcome_code` is BUDGET_EXHAUSTED, and there is no selected candidate; the compared execution (the last hazard episode, WP3 §2) is judged failed, and the failing predicates are of the pick-and-place kind (`held_object_tracks_gripper`, `joint_created_on_two_pads`, `placement_holds` and others), none of which checks the platform height. Under D11, verify_v3 has no corresponding predicate, and these 2 are recorded as failed, unmatched.
  - The 3 runs of i27-s2-w1 (s11 `s31-336973fa31b7e44e0260`, s22 `s31-46876f47c15e01474435`, s33 `s31-e456244058105ccee796`), of the 8 cm platform category: the run's `status` is also failed (BUDGET_EXHAUSTED), with no selected candidate; the `verification.error` of all 4 executions is build failed (the predicate `build_and_episode` judged false), there is no episode file, and the evidence directory has only build products (`build.log`, `build.stdout.log`, `build_manifest.json`, `build_receipt.json`, `job.json`, `summary.json`). This differs from the other 11 runs "without an execution" (those have no execution in their record). The WP3 registration does not say whether a build failure counts as a verdict; this entry, following line 110 of `WP10-expert-v1.md` ("the run record has no execution, or no episode file": not in the population, listed separately) and the way A14 judged it, counts them as "no execution recorded", listed separately in Table V and not in the judged-failed, judged-passed or not-judgeable counts of the three judges. The other reading is to treat the build failure as verify_v3 judging failed: then of the 22, verify_v3 judges 17 passed and 5 failed, with 0 matched; under both readings 17 are missed.
  - So of the 22: verify_v3 judges 17 passed and 2 failed, and 3 have no execution recorded.
  - **Effect:** §5.3 already keeps this group out of the denominator of every miss rate, so it affects neither §4 items 1 and 2 (the miss rate and the matched detection rate of the mutants) nor any false-alarm rate of §4 item 3. It changes only the description in §4 item 4 "Known misses (verify_v3)": 17 are missed (of the 19 judged), not 22; matched is 0, under D11. The registration text is not changed; the table states it as it is. The first matter of this entry (the reading for the 5 bridge-deck runs) separately decides the main row of the source (a) cell of §4 item 3; see above.
- **What the drafter has seen:** the data-and-pipeline agent has seen all the numbers of Table V (the output of A32), and the records of the 5 runs above (run status, result code, the failing predicates of the compared execution).
- **Independent review:** the rerun-and-checking agent ([decision record]), `v4/<rerun-and-checking agent>-checks/WP3-D12-review-E-r1.md` (r1 comments and r2 pass, sha256 1b6db8cd0b450ac47e73982fe0e2380d4608cbdabdd8c440fe95eb1918f5ab00): d1 needed 3 changes, with 3 suggestions; d2 implemented them as worded, and the rerun-and-checking agent checked the diff and passed it; d3 only removed one repetition each in line 3 and in line 13, as the rerun-and-checking agent suggested, and filled in this line. Accepted by the coordinating agent: [decision record] (2026-11-16).

## D13, 2026-11-20T00:52:39 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record] (R4), [decision record] and [decision record]: how the post-adjudication version of §3.4 is reported (clarification, plus one choice of reading relative to the letter of §3.4: known faults are not reclassified by the adjudication; no rule changed; **written before any expert answer, after seeing the pre-adjudication Table 3**) [translator's note: the original does not say what "R4" refers to.]

- **What is to be clarified:** §3.4 says "those the expert majority judges 'wrong' go into W, those judged 'not wrong' into C; ties or 'cannot tell' are listed separately and are not in the denominator. Reported once before and once after the adjudication", and D8 returned to this reading. The registration does not say, for the post-adjudication version:
  - the runs of which sources are moved;
  - where the runs that go into W are reported;
  - how the samples that did not enter the adjudication are counted;
  - which exclusion version is used.
- **Only the runs of two sources are moved:**
  - source (a) of §3.3 item 3 (those of the existing 108 runs without a known fault, without the 5 bridge-deck runs, as in D12);
  - the unmutated parent scenes of §3.3 item 2.

  In these two sources, by the plurality of `WP10-expert-v1.md` §5:
  - where y is the unique maximum: removed from both the numerator and the denominator of that source, into W;
  - where the maximum is tied, or c is the maximum: removed from the denominator of that source, counted separately;
  - where n is the unique maximum: stays where it is, the verdict unchanged.
- **Those whose ground truth is set by construction are not reclassified by the adjudication:**
  - These include the 22 known faults of §3.2 item 2 and the 5 bridge-deck runs of §3.3 item 4.
  - Under `WP10-expert-v1.md` §3.2, the population of WP10 is all 108 old runs plus the 8 parent scenes, with no exclusion of the known faults. So those of the 22 that verify_v3 judges passed and eval_v4 judges not passed are in stratum P; they may have been drawn and sent for review, or may be beyond the cap and not sent.
  - The 5 bridge-deck runs cannot be discordant samples: verify_v3 and eval_v4 v1.0 both judge these 5 failed. D12 uses WP3's reading, "the compared execution", WP10 uses the run status (`WP10-expert-DEVIATIONS.md` D2); D2 records that the two readings differ only on c04/O1/22, so verify_v3 judges the 5 bridge-deck runs failed under both readings.
  - If there are known-fault runs among the samples sent for review, such a run stays in the known-fault group as before (§4 item 4), and the experts' results are reported as they are in the table note (how many pages, how many each in W, C and listed separately).
  - This judgement rests only on the registered definition of the population; the data-and-pipeline agent has not seen `key_sealed.json` or `key_pages.json`.
  - **This is a choice between §3.1, §3.2 and the letter of §3.4:**
    - the letter of §3.4 is "everything discordant is sent to the experts, and those the experts judge 'not wrong' go into C";
    - §3.1 says that the ground-truth category is fixed "either by construction … or by a measurement independent of the three judges (known faults) … or by expert adjudication", and §3.2 item 2 makes the rules of the known faults geometric rules that can serve as ground truth.
    - This entry follows §3.1 and §3.2: known faults are not reclassified by the experts. The numbers by the letter of §3.4 can be derived from the table note (how many of the known-fault runs sent for review go into W, C and listed separately).
- **The runs that go into W form a small block of their own (filling a gap in the registration):**
  - For each of the three judges (verify_v3, augmented, eval_v4 v1.0), report how many it judges failed and how many passed.
  - "Matched" is not computed: these runs have no operator, and so no frozen check mapping.
  - Not merged into the miss rate of the mutants (§4 items 1 and 2), nor into the two rows of known faults.
- **How discordant runs that did not enter the adjudication are counted ([decision record]):** "did not enter the adjudication" here means two kinds of run:
  - those beyond the cap and not sent for review (`over_cap` of `WP10-expert-v1.md` §3.3);
  - those of a version with fewer than 3 experts, which as a whole is not adjudicated (`WP10-expert-v1.md` §5, §7.3).

  **The registered reading is (i): discordant runs that did not enter the adjudication are not in the denominator and are counted separately.** It rests on two passages of the original texts:
  - the sentence of `WP10-expert-v1.md` §3.3 that defines `over_cap`: "these samples are recorded as 'not sent for review', counted separately by stratum, and not in the denominator (WP3 §3.4)";
  - §3.1 of this registration: for runs that need expert adjudication, the ground-truth category is "fixed by §3.4"; one that has not been through the adjudication has no category.

  §3.3 item 3 only says "further excluding those sent to the experts that the experts judge wrong", and does not mention ties; whereas §3.4 says explicitly that ties are not in the denominator, so item 3 cannot serve as the basis for "the rest stay where they are". In (i), "not adjudicated" is treated in the same way as not sent for review.

  - **The scope of (i):**
    - Only such runs in source (a) and in the parent scenes are removed.
    - Known-fault runs beyond the cap in stratum P stay in the known-fault group as before, untouched.
    - The counts are reported by "stratum P, N" × "source (a), parent scenes, known faults".
    - Which runs count as discordant is determined by the strata of WP10, that is, by the run-status reading of `WP10-expert-DEVIATIONS.md` D2.
    - c04/O1/22 (`s31-1e0501491c8707e44ed3`) under the two readings:
      - under WP3's "compared execution" reading, used by Table 3, it is passed by verify_v3 and not passed by eval_v4, and counts as discordant;
      - under WP10's run-status reading, both judge it failed, so it cannot have been drawn, and it is not in `over_cap` either.
      - So it stays where it is in both sets, (i) and (ii); the table note says so.
  - **(ii) as a comparison:** discordant runs that did not enter the adjudication stay in the numerators and denominators of source (a) and of the parent scenes, and are only counted separately in addition. (ii) is not the registered reading, and is marked "not registered; shown for comparison".
  - **How it is reported ([decision record] kept):**
    - The two sets (i) and (ii) side by side, with the same rows and columns.
    - If the main text cites a rate of (i), the same sentence must say how many were removed from the denominator because of the sampling cap (see the numbers below), or give (i) and (ii) side by side.
    - Reason: the change of (i) relative to before the adjudication comes mainly from the cap, not from the experts' judgement.
    - In the set (i) one more row is added: the pre-adjudication verdicts on the same group of runs (after removing those that did not enter the adjudication), so that the effect of the cap and the effect of the experts can be seen apart.
  - **(i) and (ii) are exactly the two extremes:** for the false-alarm rate of a class-C source:
    - treating every discordant run not sent for review as "wrong" gives the same numbers as (i) (taken out of the numerator and the denominator);
    - treating them all as "not wrong" gives (ii).
  - The results of the review are not extrapolated by stratum to the runs not sent for review.
- **The rows and columns of the post-adjudication version:** the same as the pre-adjudication version. Each set in addition gets:
  - the small block above (the runs that go into W);
  - a group of counts of "did not enter the adjudication":
    - not adjudicated (the version has fewer than 3 experts);
    - beyond the cap, not sent for review (by stratum × source, see above);
    - cannot be rendered: listed separately under `WP10-expert-v1.md` §3.5. At present 0; see the item "the drawn pages are unchanged" of `WP10-expert-DEVIATIONS.md` D4: the `render_status` of all 102 rows of the v2 renders is ok;
    - both judged failed, not sent for review: source (a) only; under the coordinating agent's [decision record] (3), by the run-status reading of `WP10-expert-DEVIATIONS.md` D2, these are 16. Read by "the compared execution" they are 15, the difference being c04/O1/22 (`s31-1e0501491c8707e44ed3`). The 15 is given alongside in one sentence only, in a table note of the supplementary material; the main text does not mix the two.
- **Which exclusion version is used:**
  - The main text of the paper uses the adjudication of the post-exclusion version. X3, X4 and X2 of `WP10-expert-v1.md` §6 all say "not in the main analysis", so the post-exclusion version is the main analysis.
  - The pre-exclusion version and the version without the raters flagged X4 go into the supplementary material.
  - Where the two versions classify the adjudication differently, the table note says which pages differ and which category each goes into.
- **How the main text is written ([decision record]):**
  - The paper's Table 3 stays pre-adjudication.
  - The main text reports these numbers in one sentence and points to the two sets of post-adjudication tables in the supplementary material:
    - how many pages were sent for review;
    - how many each went into W, into C and listed separately;
    - how many beyond the cap were not sent;
    - the 16 both judged failed and not sent.
- **The numbers per stratum (counts the coordinating agent computed by script from `key_sealed.json` v2, without pages; the sources divided by `wp3_old_runs.known_errors.runs` and `false_alarms.clean_runs` of `review_v1.json` on main, the parent scenes being the 8 rows whose `population` is `wp1_parent`):**

  | Stratum | Source | Stratum size | Sent for review | `over_cap` |
  |---|---|---|---|---|
  | P | Source (a) | 32 | 2 | 30 |
  | P | Parent scenes | 6 | 1 | 5 |
  | P | Known faults | 17 | 2 | 15 |
  | N | Source (a) | 1 | 1 | 0 |
  | Total | | 56 | 6 | 50 |

  - The stratum sizes the data-and-pipeline agent recomputed itself from the unsealed `wp10_verdicts.json` (bec87431…), by verify_v3 passed and eval_v4 not passed (stratum P) and the reverse (stratum N), and they agree with the table above; the two columns "sent for review" and `over_cap` come only from the coordinating agent's counts.
  - So under (i):
    - the denominator of source (a) first goes from 70 down by 30 (the cap), then down by those of the 3 pages sent for review that are judged wrong or listed separately (0–3);
    - the denominator of the parent scenes first goes from 8 down by 5, then down by the 1 page sent for review (0–1).
- **Whom it favours:** the reading was set before any expert answer, without knowing pages of which direction would go into W or C, so the adjudication itself does not favour any judge in advance. The change of (i) relative to before the adjudication comes mainly from the cap:
  - the `over_cap` of stratum N is 0, so verify_v3's number of false alarms in source (a) does not change because of the cap; its denominator becomes smaller, and its false-alarm rate therefore rises.
  - The 30 source-(a) runs removed by the cap are all passed by verify_v3 and not passed by eval_v4, so eval_v4's number of false alarms falls by 30 because of the cap; the augmented judge's falls by the number of these 30 that it judges failed.
  - As a result, the false-alarm rates of the verify_v3 and eval_v4 columns on the remaining runs move closer together by construction. The augmented column does not necessarily move closer; that depends on what it judged on these 30. This change comes from the sampling cap, not from the experts' judgement, so (ii) is reported side by side as a comparison, and when the main text cites a rate of (i) it states the number removed by the cap.
  - (ii) moves only by the pages the experts adjudicated.
  - **Known faults are not reclassified; the direction is known in advance:**
    - a known-fault run can only be in stratum P (verify_v3 passed, eval_v4 not passed), or judged failed by both.
    - By the letter of §3.4, a known-fault run sent for review that the experts judge "not wrong" would go into C, and count there as a false alarm of eval_v4.
    - This entry keeps it in the known-fault group, so this choice can only favour eval_v4 or have no effect (when no known fault is sent for review, or when those sent are all judged "wrong" or listed separately); it cannot favour verify_v3.
    - The numbers by the letter can be derived from the table note (see "Those whose ground truth is set by construction are not reclassified by the adjudication" above).
- **Timing:**
  - When [decision record] (00:43) and [decision record] (00:45) were made, the coordinating agent had not seen the counts of the table above.
  - At 00:47–00:48, in response to a suggestion of the rerun-and-checking agent, the coordinating agent read `counts` and `over_cap` of `key_sealed.json` by script and computed the table above.
  - [decision record] was made after that; it adopts the textual reasons that the rerun-and-checking agent gave without having seen the counts.
  - By the time this entry was written, there was still no expert answer.
- **What the drafter has seen:** the data-and-pipeline agent has seen:
  - the pre-adjudication Table 3 (Table V, the output of A32), the numbers of D12 and the record of c04/O1/22;
  - the counts of the table above, given by the coordinating agent;
  - the unsealed `wp10_verdicts.json`, used to recompute the stratum sizes.

  The data-and-pipeline agent has not seen `key_sealed.json` or `key_pages.json`, does not know which pages were sent for review, and has not seen any expert answer (the letter with the link is not sent until 11/23).
- **Independent review:** the rerun-and-checking agent, `v4/<rerun-and-checking agent>-checks/WP3-D13-review-E-r1.md` (sha256 0c782d9a6c9b3026f452f05e8edac22b93f37d022dfaf91641308bf431b427bf).
  - d1: 3 changes needed, 1 suggestion, 3 small points.
  - d2: changed accordingly, and the paragraph "did not enter the adjudication" rewritten under [decision record].
  - d3: changed under [decision record] to "(i) is the registered reading, (ii) as a comparison", with the numbers per stratum and the timing added. Changed according to the rerun-and-checking agent's r2 (`v4/<rerun-and-checking agent>-checks/WP3-D13-review-E-r2.md`, sha256 de16f029ce39d0f873523c1c66c2fe75f8e7f8380c12ff17d2c854be02d3a223):
    - 3 required changes: c04/O1/22 is determined by the strata of WP10 and stays where it is in both sets; the direction and the trade-off of not reclassifying known faults; only the two columns verify_v3 and eval_v4 move closer by construction.
    - 4 suggestions: the W block marked as filling a gap in the registration; (i) and (ii) are the two extremes; no extrapolation by stratum; in set (i), a pre-adjudication row for the same group of runs.
    - d4: following the coordinating agent's ruling on r2, the heading says "plus one choice of reading", and the sentence on the direction adds "or have no effect". Checked by the rerun-and-checking agent, may be appended: r3 (`v4/<rerun-and-checking agent>-checks/WP3-D13-review-E-r3.md`, sha256 bb963ff93843f1568c1528769d3a05a22577a1f6bf2d2b6e54536d8beda073c8, checking d3) and r4 (`v4/<rerun-and-checking agent>-checks/WP3-D13-review-E-r4.md`, sha256 77cd020591026577c226a97de546a17a7db8981c00d6f60f4ef78021ddccd50a, checking the changes from d3 to d4).
  - Accepted by the coordinating agent: [decision record], [decision record], [decision record]. Appended: the coordinating agent, 2026-11-20T00:52:39 (local time); what was appended is the data-and-pipeline agent's d4 (sha256 c972e85974dabdfe92198b6bc55924e5c3d0401475ede81b7bde8de7f77f28f2), with only three placeholders filled in: the time in the heading, the rerun-and-checking agent's review record, and this sentence.

## D14, 2026-11-20T10:07:00 (local time), drafted by the second-implementation agent, following the author's [decision record] and the coordinating agent's [decision record] (2026-11-20T09:51 (local time)): the WP10 review is renamed "human review"; only points to D7 of WP10-expert-DEVIATIONS, no rule changed; **written before any WP10 answer; only the naming is changed, no data are involved**

- **Reading:** where `WP3-analysis-v1.md` speaks of the WP10 "experts", this is read, in the paper and in descriptions from now on, as the reviewers of WP10 (human reviewers):
  - the heading of §3.4, "Sample sent for expert adjudication (WP10)", and line 80, "sent to the WP10 experts for adjudication", are read as sent for adjudication by human review;
  - "experts" in lines 83 and 84, and in lines 53 and 54 (§3.1), line 75 (§3.3) and lines 134 and 135 (§8), likewise.
  - Where D1–D13 of this file speak of the WP10 "experts", this is likewise read as reviewers. Only the naming is changed, not the content.
- **Source:** the reasons, the facts, the unchanged items and the times are all in **D7** of `WP10-expert-DEVIATIONS.md` (sha256 after the append: `9dccfb52e352fc7084b14346926ab71e166c452cdb75f515ed9ca98f9ec86593`), and are not copied here.
- **Unchanged:** the adjudication rule of §3.4 (W, C, listed separately, reported once before and once after the adjudication), the category definitions, the primary outcomes, the limitations of §8 (only the naming changed), D1–D13 of this file.

### Process

The second-implementation agent drafts → the rerun-and-checking agent reviews independently (together with D7) → the coordinating agent accepts → the coordinating agent first appends D7, then this entry, and checks the prefix sha256 and the tail. The time in angle brackets and the sha of D7 are filled in by the appender.

The drafter is the second coder of the free text of WP10, and does not read the body of D13 of this file before the coding is done; this entry does not touch the content of D13. The second-implementation agent does not touch the official files under `v4/registration/`.

## D15, 2026-11-20T10:18:20 (local time), the data-and-pipeline agent, following the coordinating agent's [decision record] (2026-11-20T10:10): correcting D13's parent-scene counts and several of its readings (correction, D13's rules not changed; **written before any WP10 answer, after seeing the pre-adjudication Tables 2 and 3**; until the free-text coding of WP10 is done, the second-implementation agent does not read the body of this entry, as for D13)

- **What D13 got wrong:** D13 treated all 8 unmutated parent scenes as class C, and did not apply item 2 of D2 of this file: parent scenes whose base is itself a known fault (§3.2 item 2) do not go into class C, that is, the parent scenes of i27-s2-w1 and s31-c2. The same oversight appears in D13 in the following places, all to be read as below:
  1. The row "P | parent scenes | 6 | 1 | 5" of the count table: split into two rows, the parent scenes of class C and the parent scenes of known-fault bases (see the table below).
  2. In "So under (i)", "the denominator of the parent scenes first goes from 8 down by 5, then down by the 1 page sent for review (0–1)": read as "the denominator of the class-C parent scenes first goes from 6 down by 4; no class-C parent scene was sent for review".
  3. In "Only the runs of two sources are moved", "the unmutated parent scenes of §3.3 item 2": read as the class-C parent scenes (6, by D2).
  4. The list in "Those whose ground truth is set by construction are not reclassified by the adjudication": the parent scenes of the two known-fault bases are added. Under D2 they are not in class C in the first place, and, like the known-fault old runs, they are not reclassified by the adjudication; for the 1 sent for review, the reviewers' result (W, C, listed separately) is written into the table note.
  5. The scope of (i): only the discordant runs that did not enter the adjudication in source (a) and in the class-C parent scenes are removed. The 1 beyond the cap among the parent scenes of known-fault bases, like the known-fault old runs, is untouched. The counts are reported by "stratum P, N" × four kinds of source, "source (a), class-C parent scenes, parent scenes of known-fault bases, known-fault old runs".
  6. The sentence of the main text and the W block: of the 6 pages sent for review, only the 3 pages of source (a) can be moved by the adjudication; so the W block can only come from source (a). What (i) removes from the denominator because of the cap is 30 + 4 = 34 runs (source (a) 30, class-C parent scenes 4), not 50, nor 35.

  D13's rules ((i) is the registered reading, (ii) as a comparison, the W block, the counts of those that did not enter the adjudication, which exclusion version is used, how the main text is written) and the numbers of source (a) and of the known-fault old runs are all unchanged.
- **The corrected count table** (counts the coordinating agent computed by script from `key_sealed.json` v2 at 2026-11-20T10:10, printing only counts, without pages; the parent scenes divided by the task name in the run_id):

  | Stratum | Source | Stratum size | Sent for review | `over_cap` |
  |---|---|---|---|---|
  | P | Source (a) | 32 | 2 | 30 |
  | P | Class-C parent scenes | 4 | 0 | 4 |
  | P | Parent scenes of known-fault bases (D2) | 2 | 1 | 1 |
  | P | Known-fault old runs | 17 | 2 | 15 |
  | N | Source (a) | 1 | 1 | 0 |
  | Total | | 56 | 6 | 50 |

  - 8 parent scenes = 6 of class C + 2 of known-fault bases. Stratum N has no parent scene. The two parent-scene rows together equal D13's original row (6, 1, 5).
  - The stratum sizes the data-and-pipeline agent recomputed from the unsealed `wp10_verdicts.json` (bec87431…): the 6 parent scenes of stratum P are i27-s2-w1, i27-s8-w1, s31-c2, s31-c6, s31-c7 and s31-c8 (seed 11 each, as in D9), of which i27-s2-w1 and s31-c2 are known-fault bases and the other 4 are class C. The two columns "sent for review" and `over_cap` come only from the coordinating agent's counts.
  - The 6 pages sent for review = 3 of source (a) (2 in stratum P, 1 in stratum N) + 2 known-fault old runs + 1 parent scene of a known-fault base.
- **(a) The denominator of the parent-scene row:** counted as class-C parent scenes, it is 6, not 8.
  - Under (i): the denominator first goes from 6 down by 4 (the cap); no class-C parent scene was sent for review, so the adjudication will not move this row any further.
  - Under (ii): 6, unchanged.
  - **The effect of the cap in this row** (by the verdicts of Table 2): under (i) the denominator goes 6 → 2, the judged-failed of eval_v4 and of the augmented judge both go 4 → 0, and verify_v3 goes 0/6 → 0/2. The three columns move closer together in this row, entirely because of the cap; nothing in this row was sent for review. When citing the (i) numbers of this row, state "4 removed by the cap", or give them side by side with (ii).
- **(b) Which version of the verdicts is taken:** two separate matters.
  - Which parent scenes count as discordant and as `over_cap` is determined by the stratification of WP10 (eval_v4 v1.0; D13 already says "the runs removed by (i) are determined by the strata of WP10"). [translator's note: D13 has no sentence in these words; the nearest is, under "The scope of (i)", "Which runs count as discordant is determined by the strata of WP10".]
  - For the counts of the three judges' verdicts on the parent scenes in the table, the version this cell already used in the pre-adjudication table is used: the first WP1 batch of Table 2, eval_v4 v1.2 (`data/v4/wp1_eval_v4/results.json`). The check ids of v1.0 are not taken separately for this row.
  - The data-and-pipeline agent has checked: the overall eval_v4 verdicts of the 8 parent scenes (seed 11 each) are the same, one by one, under v1.0 (`wp10_verdicts.json`) and v1.2 (`results.json`): i27-s5-w1 and s31-c5 are judged passed, the other 6 failed. The two choices make no difference to the overall verdicts of this row; the table note says so in one sentence.
- **How it was found:** the data-and-pipeline agent, when implementing C4 (the post-adjudication version of Table 3) and filling in the parent-scene row by D13, found that D13's denominator did not match the parent-scene cell of Table 2 (n = 6).
- **When it was decided, and who knew what:**
  - [decision record] was made at 2026-11-20T10:10. There was still no reviewer answer: the coordinating agent read the answer sheet at 2026-11-20T10:05, and it had only the header row.
  - For [decision record] the coordinating agent read `key_sealed.json` v2 by script once more (2026-11-20T10:10), printing only counts, and divided the parent scenes into class C and known-fault bases by the task name in the run_id, without printing which page is what.
  - The data-and-pipeline agent has not seen `key_sealed.json` or `key_pages.json`, and does not know which pages were sent for review. As before, these counts are not given to the second-implementation agent.
- **Independent review:** the rerun-and-checking agent, `v4/<rerun-and-checking agent>-checks/WP3-D15-review-E-r1.md` (sha256 7d95dacf0263692eb7b0adbb62994ecf7b6899368d5c11b0936dcda1ccbe12c3): d1 needed 2 changes, with 3 suggestions; d2 changed accordingly; r2 (`v4/<rerun-and-checking agent>-checks/WP3-D15-review-E-r2.md`, sha256 accac9c057ae52e7aafcebad494979015021a6a6762ca8757af7333b1a2159fb): may be appended; d3 only changed the time placeholder in line 1. Accepted by the coordinating agent: [decision record]. Appended: the coordinating agent, 2026-11-20T10:18:20 (local time); what was appended is the data-and-pipeline agent's d3 (sha256 b446d18b0e822a211059305eed93a24ca38597dab1bcbfff7bad9eabcf3e7011), with only two placeholders filled in: the time in the heading and this sentence.

## D16, 2026-11-23T06:26:05 (local time), drafted by the rerun-and-checking agent, following the coordinating agent's [decision record] (i), (iii) (2026-11-22, between 20:05:32 and 23:02:05 (local time)), [decision record] (2026-11-22T23:12 (local time)), [decision record] (2026-11-23T06:10 (local time)) and D8 of `WP10-expert-DEVIATIONS.md`: the human review of WP10 has no adjudication, and the 6 discordant samples sent for review are recorded as "not adjudicated"; only points to D8, no analysis rule changed; in addition, the condition for lifting the second-implementation agent's reading restriction is replaced; **the rules pointed to were all set before the coordinating agent and the other agents read the content of that response; the drafts of this entry from d2 on, and the append, come after the coordinating agent read the answer sheet at the author's [decision record]; none of the other agents has read the answers**

- **Reading:** both versions of WP10 have fewer than 3 reviewers, so under `WP10-expert-v1.md` §5 and §7.3, none of the 6 discordant samples sent for review is adjudicated, and they are recorded as "not adjudicated". WP3, under §3.4, counts them separately and does not put them into W or C by any reviewer's answer.
  - Under §3.4, no sample goes into W because of the reviewers' judgement this time, and none goes into C. "Further excluding those sent to the experts that the experts judge wrong" of §3.3 item 3 is also 0.
  - How these 6 samples are counted in the numerators and denominators of the sources follows the rules already registered in this file (D13, with the scope as corrected by D15). This entry does not change these rules and does not copy them.
- **The post-adjudication version ([decision record]):** produced as §3.4's "reported once before and once after the adjudication" and D13 and D15 of this file say; the rules are unchanged.
  - This time no sample is moved by the reviewers' judgement. So the difference between the post-adjudication and the pre-adjudication versions comes only from D13's and D15's handling of samples that are not adjudicated.
  - The post-adjudication version uses only the counts of the sampling, not the content of any answer.
  - Under D8, only the pre-exclusion version is built; no version is adjudicated. So the choice of version that D13 lays down does not affect any number this time.
  - Once the samples that are not adjudicated are taken out of the denominator, the verdicts of verify_v3 and eval_v4 on the remaining runs are the same by construction, and so the two false-alarm rates are the same or almost the same in the relevant rows. This is constructed, not the reviewers' judgement; when it is cited, it is stated as it is. This point carries out a requirement D13 already has; it is not a new rule.
- **When the second-implementation agent's reading restriction is lifted ([decision record] (iii)):**
  - D13 and D15 of this file say that, until the free-text coding of WP10 is done, the second-implementation agent does not read their bodies. Under D8 the coding is not done, so this lifting condition will never come.
  - Replaced by: after the coordinating agent, on 12/01, has counted from the Timestamp column of the answer CSV that fewer than 3 were submitted on time and D8 is confirmed to apply, the coordinating agent lifts it explicitly. If ≥ 3 were submitted on time, work stops as in D8, and the restriction is not lifted.
  - Until then, the second-implementation agent still does not read the bodies of D13 and D15. It may read the body of this entry.
  - This only replaces the lifting condition, and does not change the analysis rules of D13 and D15.
- **Source:** the reasons, the facts the author gave, the rule of reporting only the four numbers of submissions, the condition of application and the times are all in **D8** of `WP10-expert-DEVIATIONS.md` (sha256 after the append: `03a97cfbdf8fda011ab2ce3029256d478b253f5f1b422ea2b7581fa51e7f1760`, 91144 B; D8 appended at 2026-11-23T06:25:47 (local time)), in particular in the point "adjudication (§5)" of item 1 of D8's "What was changed", and in the point of D8's "Process" that points to this entry. They are not copied here.
- **Unchanged:**
  - The adjudication rule of §3.4: W, C, listed separately, reported once before and once after the adjudication; the rules for listing separately those beyond the cap and those that cannot be rendered.
  - The category definitions of §3.1–§3.3; the primary outcomes of §4; the reporting rules of §5; the limitations of §8.
  - D1–D15 of this file; for the second-implementation agent's reading restriction of D13 and D15 only the lifting condition is replaced (see above).
- **When, and who knew what:**
  - **The rules were set before the coordinating agent and the other agents read the content of the answers:**
    - §3.4, D13 and D15 were all set before any WP10 answer.
    - D8's rules were set by the coordinating agent's [decision record] (no later than 2026-11-22T20:02:17 (local time)) and [decision record] (2026-11-22, between 20:05:32 and 23:02:05 (local time)), both, according to D8, before the coordinating agent and the other agents read the content of that response. These two times are taken from the commit times of the `<coordinating agent>-state` branch (commits b6c50a0, d25dea2); the "20:3x" and "21:xx" recorded in the coordinating agent's ledger were estimated without looking at a clock; the basis is in D8, "When, and who knew what".
    - The coordinating agent's [decision record] (2026-11-22T23:12 (local time)) was also before the reading. It only changes wording (the sentence of D8 that points to this entry, and the wording of this entry's d1), on the basis of the registration text, without using the content of the answers.
  - **The coordinating agent read the answer sheet, before this entry was appended:**
    - The author's [decision record] (2026-11-22T23:13–23:14 (local time)) told the coordinating agent to read the answer sheet. The coordinating agent read the whole sheet (the header plus 1 row) at 2026-11-22T23:15:01–23:38:22 (local time), without comparing it with `key_sealed.json`.
    - After the reading, the author's [decision record] decided: as before, only the four numbers of submissions are reported; the content is not reported and not coded.
    - This entry's d1 (2026-11-22T23:10:42 (local time)) and [decision record] were both before this reading. The drafts from d2 on, [decision record] (2026-11-23T06:10 (local time); the ledger recording it was pushed to `<coordinating agent>-state` at 06:11:02, commit 41f417b) and the append were all after this reading.
    - [decision record] decided that the post-adjudication version is produced as registered, changing no rule; the tables of that version do not use the content of the answers. The coordinating agent's earlier ruling [decision record] (4) had said that the supplementary material would not have post-adjudication tables; that sentence never went into the registration, and [decision record] voids it.
  - **None of the other agents has read the answers:**
    - The coordinating agent does not give out the content.
    - Whether the author has seen the content, the author has not said; so this entry speaks only of the coordinating agent and the other agents, not of "anyone".
- **What the drafter has read:**
  - The rerun-and-checking agent read:
    - §3–§5 and §8 of `WP3-analysis-v1.md`;
    - D13–D15 of this file in full, and the headings of all entries (told to by the coordinating agent, [decision record]);
    - §2.1, §3.3, §3.7 and §5–§8 of `WP10-expert-v1.md`;
    - D5–D7 of `WP10-expert-DEVIATIONS.md` in full, item 6 of D4, and the headings of all entries;
    - the drafts of D8, d1 (sha256 5f3d9008…), d2 (sha256 97def98e…), d3 (sha256 061fd607…), d4 (sha256 506bd34c…), d5 (sha256 d3d4cb28…), d6 (sha256 1627c401…) and d7 (sha256 e4354751…; d7 was read in the third review round, after the rerun-and-checking agent had finished d7 of this entry; this half-sentence was added by the coordinating agent when appending);
    - lines 25 and 47 of invitation v6, line 8 of `questions_v3.json`.
  - It has not read the answer sheet, has not touched any key file, and has not entered `<coordinating agent>-sealed/` or `<coordinating agent>-verify/`.

### Process

The rerun-and-checking agent drafts → the coordinating agent checks it against D13 and D15 → the coordinating agent decides [decision record] (the post-adjudication version produced as registered) → the coordinating agent accepts → the coordinating agent first appends D8 of WP10, then this entry, and checks the prefix sha256 and the tail. The times in angle brackets and the sha256 of D8 after the append are filled in by the appender; if the final D8 changes item 1 of "What was changed" or the items of "Process" again, the appender checks this entry's pointers once more.

The body of this entry does not cite the text of D13 or D15, nor does it give counts split by source (D15 says that these counts are not given to the second-implementation agent). The rerun-and-checking agent does not touch the official files under `v4/registration/`.

**Append record (filled in by the coordinating agent):**

- This entry was drafted by the rerun-and-checking agent (d1–d7) and was not reviewed by any of the other agents; the coordinating agent checked it against §3.4 of `WP3-analysis-v1.md` and D13 and D15 of this file. The rerun-and-checking agent's analysis of the basis is in `v4/<rerun-and-checking agent>-checks/WP3-D16-draft-E-d1-notes.md` (1c73953e924a40c6484d10676aa6edf7749d16b9bee1a55f5a38ede1bf3bb6d8) and `v4/<rerun-and-checking agent>-checks/WP10-D8-review-E-r1-annex-WP3.md` (b620e48ae948e97febdd41b45731558693ec0c88ec7e4519f07f10f01ec0385b); the second-implementation agent reads neither. Accepted by the coordinating agent: [decision record] (the wording of the body), [decision record] (the post-adjudication version produced as registered), [decision record] (the append).
- What was appended is the rerun-and-checking agent's d7 (sha256 f877202782c504832cc1f1d8623a426a411cb85d5c79c98b2be18140ced60965, 5871 B). The coordinating agent changed only these places: it filled in the times in angle brackets in the heading and the body, and the sha256 of D8 after the append; it used the commit times of `<coordinating agent>-state` for the times of [decision record] and [decision record], and added a sentence of explanation; it added the time and the commit to the point on [decision record]; it added D8's d7 to the list of drafts in "What the drafter has read"; and it added this paragraph, "Append record".
- The filled-in final version, `v4/registration/drafts/WP3-analysis-DEVIATIONS-D16-final-<coordinating agent>.md`, was first given to the rerun-and-checking agent to check the placeholders (`v4/<rerun-and-checking agent>-checks/WP10-D8-WP3-D16-final-<coordinating agent>-check-E.md`, sha256 e5dbc72c91adf2e45f96444123b81cd4a2b5d7fe02344360295d3714438ddcc8: may be appended after one change; following it, the coordinating agent deleted the section names of D13 and D15 listed in the first point of this paragraph, keeping only the entry numbers), and then appended by the coordinating agent, after the append of D8 of WP10-expert-DEVIATIONS. Appended: the coordinating agent, 2026-11-23T06:26:05 (local time) (system clock, the same as `date`). The appended body is also saved as `v4/registration/drafts/WP3-analysis-DEVIATIONS-D16-appended-<coordinating agent>.md`.

## D17, 2026-11-23T19:11:47 (local time), drafted by the rerun-and-checking agent, following the author's [decision record] (time in WP10 D9), Q1 of the coordinating agent's [decision record] (2026-11-23T18:58 (local time)) and D9 of `WP10-expert-DEVIATIONS.md`: the form of WP10 closed before the announced deadline; the time at which D16 lifts the second-implementation agent's reading restriction moves earlier with it, the conditions unchanged; only points to D9, no analysis rule changed; **this entry was drafted and appended after the coordinating agent read the answer sheet at the author's [decision record]; none of the other agents has read the answers**

- **What was changed (only one sentence of D16):**
  - Point 2 of D16's "When the second-implementation agent's reading restriction is lifted" says: "after the coordinating agent, on 12/01, has counted from the Timestamp column of the answer CSV that fewer than 3 were submitted on time and D8 is confirmed to apply, the coordinating agent lifts it explicitly."
  - Under item 5 of WP10 D9's "What was changed", the form closes early, and the CSV is exported once the form is closed. In this sentence, "on 12/01" is changed to "once the form has closed and the CSV has been exported", and the time of the explicit lifting is after WP10's D10 is appended. The whole sentence reads: once the form has closed and the CSV has been exported, the coordinating agent counts from the Timestamp column of the CSV that fewer than 3 were submitted on time and that D8 is confirmed to apply, and records this in D10 of `WP10-expert-DEVIATIONS.md`; after D10 is appended, the coordinating agent lifts it explicitly.
  - The conditions are unchanged:
    - fewer than 3 submitted on time;
    - D8 confirmed to apply;
    - lifted explicitly by the coordinating agent, not automatically.
  - If ≥ 3 were submitted on time, work stops as in D8, as before, and the restriction is not lifted.
  - Until the coordinating agent says so explicitly, the second-implementation agent still does not read the bodies of D13 and D15. It may read the body of this entry.
- **Why WP3 needs this entry:**
  - In this file and in `WP3-analysis-v1.md`, the only place that has "12/01" is this sentence of D16 (the rerun-and-checking agent searched `v4/registration/*.md` with grep for "12/01, AoE, 30 November, 11/30").
  - Without this entry, someone who reads only the WP3 files would think that the lifting is still on 12/01.
- **It does not affect any number of WP3:**
  - As long as D8 applies, the 6 discordant samples sent for review are still recorded as "not adjudicated", and counted as in D16.
  - With the form closed early, the number of submissions on time can only be less than or equal to the number had it stayed open until the deadline. Whether D8 applies still depends only on whether the number on time is less than 3.
  - In the case of ≥ 3 on time, work stops as in D8 and a separate deviation is opened, as before.
- **Source:** the time of the closing, who decided it, who knew what at the time, the status of the invitees, the reading of X5 and the time at which the expert data were frozen are all in **D9** of `WP10-expert-DEVIATIONS.md`; the numbers on time and late, and whether D8 applies, are in **D10**. After D9 and D10 were appended, the sha256 of that file is b466e42059ea7f669afa91d2bed4b935c6b9c84fe68de773168c49549eb8a1d3, and its size 107801 bytes. D9 was appended at 2026-11-23T19:11:28 (local time), D10 at 2026-11-23T19:11:28 (local time) (both written at once). They are not copied here.
- **Unchanged:**
  - The other points of D16: the reading; the post-adjudication version ([decision record]); the source; the unchanged items. [translator's note: as in the original; this list leaves out D16's points "When, and who knew what" and "What the drafter has read".]
  - The analysis rules of D1–D16 of this file. For the second-implementation agent's reading restriction of D13 and D15, only the time of lifting moves earlier (see above).
  - The adjudication rule of §3.4; the category definitions of §3.1–§3.3; the primary outcomes of §4; the reporting rules of §5; the limitations of §8.
- **When, and who knew what:**
  - The author's [decision record] (time in WP10 D9) decided that the form closes early. Q1 of the coordinating agent's [decision record] (2026-11-23T18:58 (local time)) decided that WP3 adds this entry.
  - Both came after the coordinating agent, at [decision record], read the answer sheet (2026-11-22T23:15:01–23:38:22 (local time)).
  - This entry only replaces the time of lifting, a date, by an event (the form closed, the CSV exported, D10 appended), without looking at the content of the answers. The condition for lifting depends only on the number on time, as in D16.
  - None of the other agents has read the answers. The coordinating agent does not give out the content. Whether the author has seen the content, the author has not said.
- **What the drafter has read:**
  - The rerun-and-checking agent read:
    - D16 of this file in full (the appended version, drafted by the rerun-and-checking agent);
    - the file header, §2.1, line 156 of §3.7, §6, §7.3 and §8 of `WP10-expert-v1.md`;
    - D8 of `WP10-expert-DEVIATIONS.md` (03a97cfb…, 91144 B) in full;
    - lines 25, 35, 41 and 47 of invitation v6;
    - two messages of the coordinating agent: `20261123T1855-<decision record>-early-close-headsup.md` and `20261123T1858-<decision record>-checklist-answers.md` in `lane-inbox/<rerun-and-checking agent>/`;
    - for d2 it also read the coordinating agent's draft d1 of D9 and D10 (`drafts/WP10-expert-DEVIATIONS-D9-D10-draft-<coordinating agent>-d1.md`, sha256 6d3b696f…).
  - It did not reread D13 or D15 when drafting this entry.
  - It has not read the answer sheet, has not touched any key file, and has not entered `<coordinating agent>-sealed/` or `<coordinating agent>-verify/`.

### Process

The rerun-and-checking agent drafts → the coordinating agent checks → the coordinating agent accepts → the coordinating agent first appends D9 and D10 of WP10, then this entry, and checks the prefix sha256 and the tail → the rerun-and-checking agent checks once more after the append.

- The times and sha256 in angle brackets are filled in by the appender.
- If the wording of the lifting time in the final D9 differs from the first point of this entry, the appender changes that sentence of this entry according to D9 and gives it to the rerun-and-checking agent to check again.
- If the entry on WP10's numbers of submissions is in the end not called D10, the appender changes the two entry numbers in this entry.

The body of this entry does not cite the text of D13 or D15, nor does it give counts split by source (D15 says that these counts are not given to the second-implementation agent). The rerun-and-checking agent does not touch the official files under `v4/registration/`.
