# Prereg-1: Study 1 preregistration (draft text)

**Status.** A draft of the Prereg-1 document, written by lane B (an AI agent) on 23 Oct 2026, at the operator's request: "Yes: put a lane on drafting
the methods/system/validation sections and the Prereg-1 text now".

- **What defines it.** The document is the one that [06 §8](../06_evaluation_protocol.md#8-preregistration) and the
  [Prereg-1 checklist](../prereg1_checklist.md) define. Draft 3 follows the checklist in the 23 Oct train (d), `mgr/stage3-2026-10-23d`
  (PR #121, `b969557`), with lane A's `ws-g/prereg1-code-gaps` (`8a11c7d`: H-G on Track R repair, DVC-heldout's components); neither is in
  `main` yet.
- **Placeholders.** Values set at burn-in or at the freeze appear as **[G3: …]**. Operator decisions still open appear as **[OP: …]**, named after
  the readiness snapshot's §4 list. Nothing here guesses either.
- **Freezing.** The text freezes nothing; the operator signs it at G3 (OD-15, Fri 11 Dec 2026).
- **No outcomes.** No outcome of any run was read to write it.

Sources are cited per section; open questions are at the end.

**Draft 2 (23 Oct).** Lane A's review of draft 1 (`docs/stage3/prereg1/review_lane_a_2026-10-23.md` on `ws-g/prereg1-text-review` at
`741065e`) is applied: its D, M and O fixes as proposed, and its N1–N9 claims kept with a placeholder each, **[E1: code in progress, lane A]** or the G3 or operator
tag it gives. Finding ids are in brackets where a fix lands, for example (M1).

**Draft 3 (23 Oct).** Brought in line with the design judgments and decisions of 23 Oct (checklist §4 and §6 in train (d); operator bundle
items 5, 13, 16, 19 and 20). The code lane A wrote since draft 2 removes the N placeholders: PC-R is computed, `c2_status` and both family-2
flags are inputs, DVC-heldout, DVC-all and Track R repair are contrasts, strata, continuous metrics and the paired Bayesian estimate are
reported, and power is printed beside a null. Operator decisions stay placeholders, named by their bundle item.

**Draft 4 (23 Oct).** The operator's G1a and G2b answers of 23 Oct replace their placeholders: DEC-49 (every doorway a Jackal route uses is
1.2 m; bundle item 1), DEC-50 (the follower's step rule; item 2) and DEC-51 (D7 dropped, fallback FB11 triggered; item 8). DEC-52 (the Jackal
meshes' licence cited as published, item 3) changes no text here. Lane C's build watchdog (123 s) joins the two load bounds, and
`infra_policy_sha256` follows it (§5, §13).

**Draft 5 (25 Oct, lane B).** In step with `main` after the handoff train (PR #122, `a56747e3`): RR5's validation row
(`artifacts/apartment-validation-rr5/`) replaces its placeholder, and how R01 counts as detected is operator item 21, open until G3; the
confirmation batch after DEC-49 and DEC-50 (`artifacts/dec49-confirm-r1/`) replaces its placeholder, with the step rule's own test, which still
fails, named as open. `infra_policy_sha256` is unchanged (`277cf334…`, checked against `contracts.v2.campaign.infra_policy_sha256()` on
`a56747e3`). DEC-52 still changes no text here. DEC-54 (25 Oct, the step rule's swept circle) replaces the step rule's open test result
(§5) with the green standing suite.

**Draft 6 (26 Oct, lane B).** DEC-56 to DEC-59 (the operator's answers to items 4, 5, 19 and 21) replace their placeholders: the yard shadow
rows (§5), the required-view gate (§5, with CAL5 and the yard CAL4 run, `artifacts/dec57-confirm-r1/`), the close-pass distance and the
convention table (§3) and R01's scoring (§3).

---

## 1. Registration

| Field | Value |
|---|---|
| Title | **[G3: the paper title chosen from 08 §2]**, Study 1: why multi-agent |
| Registry | Open Science Framework (OSF) registration, with an anonymised deposit for double-anonymous review and a signed git tag (06 §8.1, KD11) |
| Registration id and public timestamp | **[G3: OSF id]**, **[G3: timestamp]**, which must precede the first confirmatory Study 1 run |
| Study 1 build tag | **[G3: signed tag and commit]** |
| Scope | Study 1 only. Studies 2 and 3 are preregistered in Prereg-2 (Fri 8 Jan 2027) |
| Signed by | The operator (OD-15) |

## 2. Questions and hypotheses

Study 1 separates two explanations of a multi-agent system's gains in building robot scenes in Unity. The first: a scene must be verified while
things move, not only at plan time. The second: separate agent contexts help even with identical tools, evidence and workflow.

**Confirmatory hypotheses.**

| Id | Hypothesis | Contrast and data | Null reading |
|---|---|---|---|
| **C1 = H-E** (evidence) | Motion-time evidence raises dynamic-valid completion on hazard-dense generation prompts | MA vs MA-static on DVC, all Track G blocks | §8's readings table |
| **C2 = H-O** (organisation) | Separate scoped contexts raise DVC over one context running the same workflow with the same tools and evidence | MA vs S\*-struct on DVC, all Study 1 blocks (Track G and Track R pooled) | §8's readings table |

C2's estimand is MA's advantage over the preregistered mixture of generation and repair tasks: 2:1 at S-full, S-mid and S-lean, 2.5:1 at S-plus,
1.5:1 at S-min. It is always also reported by track. Its comparator is S\*-struct rather than S\*, so C2 isolates separate scoped contexts. MA and
S\*-struct differ only in context separation and information scoping, plus critic concurrency, which affects wall clock only (KD3).

**Second family (serial gatekeeping).** Tested by Holm at α = 0.05 only if every confirmatory hypothesis is confirmed: C1 rejects with MA
ahead and the manipulation check passed, and C2 rejects with MA ahead and the same sign in both tracks (M1; `confirmatory.evaluate`). A C1
rejection with MA-static ahead or a failed check does not open it, nor does a C2 rejection whose tracks disagree:

- **H-T:** MA vs MA-verdict on the 14 Track R tasks not visible at t = 0.
- **H-SA:** MA vs S\* on every block where S\* ran.

Otherwise both are estimates, and any p-value is labelled descriptive. After a demotion the gate follows two flags that the analysis takes
with no default and records (`family2_gate`): `open_family2_on_c2_alone` (after a C1 demotion) and `open_family2_on_c1_alone` (after a C2
demotion). **[OP, item 20: the confirmed reading above, with the gate opening on C2's confirmation alone after a C1 demotion (06 §5.4's
recommendation) and on C1's confirmation alone after a C2 demotion (07 §9.2); a single confirmatory test at the full α gating a second family
keeps the familywise error at α. Or "rejected" read literally.]**

**Positive control (PC-R, 01).** MA vs MA-static on Track R repair, over the LINT and EMERGENT tasks, with the VIS-0 tasks as negative
controls. Expected: MA > MA-static on LINT and EMERGENT, and ≈ on VIS-0. It fails if there is no difference where one is expected, or a
difference on VIS-0. A failure is investigated and disclosed as a harness or agent defect. **The rule** (a design judgment, checklist §4;
`confirmatory.positive_control`; approved with item 16):
- PC-R is positive when the exact two-sided sign test of MA against MA-static, on the LINT (geom and spec) and EMERGENT Track R blocks pooled,
  rejects at α = 0.05 with MA ahead. Otherwise it fails, by no difference or by MA-static ahead.
- It is a harness check, not a claim (06 §5.5): it takes no Holm step and no share of the confirmatory α.
- With four or fewer LINT and EMERGENT blocks it is undecided and reads as "not run". A campaign with no MA-static run on Track R reports it
  not run.
- The two VIS-0 blocks are descriptive. A VIS-0 block where the cells disagree is listed for investigation and does not change the decision.
- Per class: k/n per cell and the sign count at 5–7 blocks, descriptive at four or fewer.
- `analyze_stage3()` computes it on Track R repair when the control bands are given, else on DVC, and says which.

**Secondary estimates** (intervals, no p-values, no significance language; 06 §5.5):

- **H-I:** MA vs MA-1shot.
- **H-W:** S\*-struct vs S\*.
- **H-L:** the frozen lint suite and L-sim's recall of dynamic failures.
- **H-S:** MA vs B×3 at matched executions.
- **H-G:** B(k = 1)'s derived pick against A, on Track R repair (`secondary.h_g`, 05 §9.3; lane A's `8a11c7d`): read on its own replays
  from the B×3 parent's root. DVC appears only before the bands exist, labelled as such. Table 1's B(k = 1) row keeps its DVC difference from MA
  and carries no difference from A.
- **H-R:** regressions per step.
- **H-N:** neglect.
- **H-C:** cost on easy blocks (§9's rule). The costs are tokens (in + out, from the call log) and in-loop worker-minutes; the MA / S\*-struct
  ratios are reported as the median of per-block ratios and as pooled sum / sum, with the paired ΔDVC beside them (its interval per item 13,
  §7). The reading is a coordination tax when a pooled ratio is ≥ 2 and ΔDVC's 95% interval reaches 0 or below (O3; checklist §4).
- **H-K:** Kim's moderator.
- Also: `t_first`, denied repeats, conformance mismatches, IDR, AC, CM1 and CM2.

**Model scope.** Every agent role runs Claude Haiku 5.5 (`claude-haiku-5-5`, effort high), with the served version recorded on every call
**[G3: the served version from `config/models.stage3.lock.json`]**. Claims are scoped to this model. **[OP: the claim wording under DEC-43, which
moved every role from DeepSeek-V4.1-Flash. 01's KD13 (OD-1) and 06's readings name DeepSeek; the amendment fixes the wording. Per HANDOFF §6
item 12, this preregistration names the change: stage 2 and the held-out pilot used DeepSeek-V4.1-Flash.]** A change of the served model during the
campaign is a stop-and-decide event for the operator (DEC-41; checklist §6 (j)).

*Sources: 01; [06 §5](../06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity); `eval_v2/confirmatory.py`; DEC-43.*

## 3. Design

**Tasks.**

- **Track G:** hazard-dense generation prompts. All 40 are written and signed before G3; the design size takes a prefix of them.
- **Track R:** 16 seeded-defect repair tasks (8 per family; 5 EMERGENT, 9 LINT, 2 VIS-0; 11 Jackal, 5 humanoid) after fallback FB11
  (below), plus the five reserves it did not use (RR1–RR4, RR7).
- **Prevalence arm:** 16 prompts written without the hazard template.

Every task's GoalSpec is frozen after review, and the operator signs every prompt and GoalSpec (DEC-48: agent sessions RA and RB draft, behind
the information walls of 05 §8.4).
- **Track R's compile** (checklist §4): the goal compiler sees the clean scene only through an entity index, an allow-list of ids, asset
  ids, prefabs and room floor polygons (`ENTITY_INDEX_FIELDS`); widths, heights, poses, physics, navigation roles, motion, light values and
  robot parameters are dropped, so no control value reaches the GoalSpec. E2's diff against the defect list is the backstop.
- **Track R's binding** after the compile, in code (`bind_track_r`): each light the GoalSpec fixes gets the clean scene's pose; the OB-ROBOT
  start region is a box of half-size 0.5 m round the clean spawn, and the goal region one of half-size 0.25 m (DM3's arrival radius) round the
  clean goal, for both robots and both families. Each bound field is recorded with `bound_from: clean_reference`. The RB package build is
  refused unless every clean scene is a valid root under its final GoalSpec (11 of 11 apartment slots pass). R09's and dev-D3's sun pin leaves
  both LINT-spec.
- **OB-PROX's close-pass distance** comes from one convention constant the compiler reads (DEC-58, 26 Oct, item 19: the convention table
  accepted as derived). Per robot it is the NavMesh clearance + 0.25 m: Jackal 0.68 m; humanoid r_h − 0.025 + 0.25 m, 0.675 m at the
  placeholder r_h, following r_h when G1b fixes it (`contracts/v2/relation_conventions.py` `CLOSE_PASS_M`;
  `artifacts/relation-conventions-r1/report.json`). The table's other conventions are the same derivation's: adjacent 0.30 m apartment /
  0.20 m yard (at least 0.30 m with a robot subject), near 0.50 m apartment / 0.85 m yard, facing within a 22.5° octant, `clear_path` the
  robot's clearance.
**[G3: task-set hashes; post-hardening if a hardening pass ran.]**
- **Fallback FB11, triggered before the freeze (DEC-51, 23 Oct; 05 §9.6).** D7's premise is not met on the avatar: its hairpin hand envelope
  equals the straight walk's (0.3504 m), so no turn sweeps the hands beyond r_h. D7 is dropped; R01 takes RR5 (indoor, humanoid, LINT-spec:
  the humanoid in the run-blend speed range past furniture at r_h + 0.05 m; its fixture is built for R01) and R02 takes RR6 (outdoor, Jackal,
  EMERGENT: wheel friction 0.1 on a 10° ramp, detected on 3 of 3 seeds under DEC-47, `artifacts/yard-validation-r4/`). Every EMERGENT task is
  then the Jackal's, and the larger EMERGENT × robot confound is reported (§9). RR5 is built and validated
  (`artifacts/apartment-validation-rr5/`, 23 Oct): the seeded root runs the avatar at 4.0 m/s (the midpoint of its run blend) against its
  control's 2.0 m/s; the control is clean on 3 of 3 seeds, but no hard gate fires on the seeded root (DM2b 0 of 3: the closest limb 0.177 m
  against 0.171 m; the frozen lint's `LS.speed_above_walk_clip` is a warning), and only the soft DM4a separates it (0.554 against 0.186 to
  0.196, 3 of 3). **R01's scoring (DEC-59, 26 Oct, item 21):** DM4a stays soft, and R01 counts as repaired only when DM4a returns to its
  clean band, as 06's Track R repair outcome already requires of the detecting metric; PC-R, H-T and H-S score R01 by it, and in C2 (on
  DVC) R01 carries no signal (`artifacts/dm4a-humanoid-controls-r1/`).

**Cells.** Each block runs every cell of its track once:

- **Track G:** MA, MA-static, S\*-struct and S\*.
- **Track R:** A, B×3, S\*, S\*-struct, MA, MA-static and MA-verdict.

Replay-only arms add no model calls: MA-1shot (Track G), B(k = 1) (Track R), DVC-heldout on the carrying Track G cells, and C1's execution-matched
sensitivity. The prevalence arm runs one MA-static root with one execution and three replays per prompt, outside the blocks.

**Design size** (KD10, outcome-blind; 06 §2.3–2.4). The size is the largest design in the table below whose demand at the burn-in p50 job time,
with 10% added for infrastructure re-runs, is at most 0.8 × the measured capacity C (M5; `ladder.demand`). C sums the weekly capacities, each
clamped (normal weeks 45–60 h, holiday weeks 30–45 h): 285–390 h over W7–W13, and under 07 §4.4's slip rules the shorter windows, 240–330 h
over W8–W13 and 180–240 h over W10–W13 (M4; `ladder.capacity`, 07 §6.3). It uses timing and capacity only. If no rung fits 0.8 × C, 07
§4.4's no-fit rule applies: S-min/FB5 in the stratified order to the end of W13, truncated by KC5's balanced prefix, with confirmatory status by
§6's shortfall rule (O9; `ladder.NO_FIT`).
**[G3: burn-in p50 job time, C, the duty factor u, and the chosen size, OD-14.]**

| Size | Track G × cells | Study 1 runs | C1 n / C2 n | DVC-heldout cells |
|---|---|---|---|---|
| S-plus | 40 × 4 | 272 | 40 / 56 | MA, MA-static, S\*-struct, S\* |
| S-full | 32 × 4 | 240 | 32 / 48 | MA, MA-static, S\*-struct, S\* |
| S-mid | 32 × 4 | 240 | 32 / 48 | MA, MA-static, S\*-struct |
| S-lean | 32 × 3 (no S\*) | 208 | 32 / 48 | MA, MA-static, S\*-struct |
| S-min | 24 × 3 | 184 | 24 / 40 | MA, MA-static, S\*-struct |
| S-min/FB5 | As S-min, 6 + 3 executions per cell | 184 | 24 / 40 | MA, MA-static, S\*-struct |

The design size is a required argument of `analyze_stage3()`, which fixes the cells that carry DVC-heldout (checklist §4).

**Order and blinding** (06 §7).

- **The Track G order:** permuted super-blocks drawn with seed 20261004. Each super-block holds one prompt from each family × robot stratum. The
  chosen size takes the first super-blocks.
- **Balance pairs** (checklist §4; `runs_v2/campaign.build_order`): each stratum's ten prompts come in five pairs, one with the shadow
  requirement and one without. The order draws the pairs, and each pair's two prompts, in random order with the same seed, so pair k fills
  super-blocks 2k − 1 and 2k and every even prefix is exactly half shadow per stratum (4 of 8 at S-full). The order refuses an odd super-block
  cut, a stratum where only some prompts have pairs, and a pair without exactly two prompts.
- **The Track R blocks** are placed by the same seed at evenly spaced positions, alternating families. Cells within a block run consecutively, in a
  random order. **[G3: the order file's hash.]**
- **A truncated campaign** is analysed on the longest prefix of complete super-blocks with their Track R share, **rounded down to an even
  number** so every balance pair is whole (`campaign.analysable_super_blocks`; it drops at most one super-block, 4 blocks).
- **Blinding:** per-cell outcomes stay hidden from everyone until the ledger freeze. `analyze_stage3()` refuses per-cell output without its
  after-freeze flag.
- **One interim,** at at least 50% of Study 1 blocks (G4), for harness sanity only, with no efficacy or futility stopping.

*Sources: [05 §8–9](../05_environments_assets_and_benchmarks.md#8-task-and-prompt-sets); [06 §2, §7](../06_evaluation_protocol.md#2-experimental-matrix-run-counts-and-worker-hours);
`eval_v2/design.py`, `ladder.py` (lane A).*

## 4. Budgets, stop and selection rules

Every cell runs under equal caps, and the first cap to bind ends the run (KD7; 06 §3; `runs_v2/caps.py`; `config/models.stage3.lock.json`).

| Unit | Study 1 |
|---|---|
| Executions | ≤ 8 in-loop + 3 replays. A ≤ 3; B×3's chains ≤ 3/3/2. The Track R seeded root is shared and uncounted |
| Job timeout | Burn-in p99 × 1.15 **[G3: value]**, enforced per job (checklist §6 (m)) |
| Unity worker-seconds | 11 × (timeout + 15 s) **[G3: value; 2,695 s at a 230 s timeout]** |
| In-loop wall | max(100 min, slowest cell's burn-in p99 × 1.15) **[G3: value]**; replays outside |
| US$ (locked peak rates) | ≤ 10 per run |
| Model calls | MA family ≤ 45; B×3 ≤ 18; A ≤ 8; S\* and S\*-struct 60 turns |
| Tokens | Reported, not capped. S\* and S\*-struct ≤ 256k input tokens per request (OD-17); masking policy **[OP at OD-14; default: old tool outputs and images masked deterministically, oldest first, above 200k tokens, nothing model-summarised (OD-17, DEC-32; `runs_v2/context.py`)]** (D4) |

The budget reading is: **matched on executions, worker-seconds and wall clock; tokens and dollars reported**.

**Stop rule** (03 §9.2). A run stops at the first of: 8 in-loop executions; any cap; or a visible-valid candidate exists and the last round
produced no higher Q_det. S\* stops at an accepted `submit_final` or the turn cap. A stops at its first visible-valid candidate. Each B×3 chain stops by 03 §9.2's rule
read per chain, at its 3/3/2 execution cap, its call share (6, 6 and 4, with 2 spare, serial) or any cap. The two-debug-descendants rule does
not bind A's or B×3's chains (O7; checklist §5). Q_det is lexicographic: visible hard gates and obligations
passed, then the mean normalised soft-metric margin. Each cell's visible gates are those its information filter shows, enforced in code
(`runs_v2/visibility.py`).

**Selection** (03 §9.3; KD2). Selection also applies when a cap binds:

- **MA family:** the BTL winner among visible-valid candidates, else the highest Q_det.
- **B×3:** the best chain representative by visible gates, then Q_det.
- **S\*:** the accepted `submit_final`, else the last declared `best_so_far`.
- **S\*-struct:** the accepted `submit_final`, else the highest Q_det.
- **A:** the last visible-valid candidate, else the last candidate.

A capped run is replayed like any other and scores DVC = 0 only if nothing was built.

**The S\* variant and masking policy** are set at burn-in **[OP at OD-14: the variant, native tools or JSON actions, and the masking policy]**. The
final caps follow OD-2 **[OP at OD-14]**.

## 5. Outcomes

**Primary: DVC** (06 §4.1). The selected candidate is replayed in fresh workspaces on seeds 11, 22 and 33, with perturbations fixed before burn-in:
spawn ±0.05 m and ±3°, light gain ±5%, mover start ±0.25 s. Every gate is recomputed from each replay's bytes. DVC = 1 only if, on all three:

1. every static hard gate passes, `H.required_views` included (DEC-57, 26 Oct, item 5): RV-1, each required fixed camera's aimed-at region
   at least 200 px and at least 0.25 of it seen at t = 0, walls, static objects and "none" hiding it; RV-2, the robot at least 1,000 px in
   2 of the 3 chase-rig canonical frames; the nine mask labels unchanged; no template fix (`required_view_gate_proposal.md`; the thresholds
   are the gate's registry entry). The validation matrix gains the seeded view fixture CAL5 and the yard CAL4 run
   (`artifacts/dec57-confirm-r1/`);
2. every dynamic hard gate passes: DM2a, DM2b, DM3 (blocked at t = 0, stuck, arrival), DM4b, DM5, LPI and prop displacement. DM1a and DM1b count
   only if promoted;
3. every scenario obligation holds: OB-MOVE, OB-PROX, OB-LIGHT, OB-ROBOT, and OB-SHADOW only if DM1a is promoted.

The gates and thresholds are the `test_profile` registry per family × robot **[G3: registry hash]**. **[OP at G2b, OD-13: the shadow branch,
whether DM1a is promoted.]** **[OP at G2a/G2b: the exposure decision for `H.exposure_window`.]** Two template inputs were decided at G1a:

- **The door width (DEC-49, 23 Oct).** Every doorway a Jackal route uses is 1.2 m (at the 0.455 m radius a 1.0 m doorway kept about two
  voxels of corridor and was cut depending on where its jambs fell). The narrow-door rows' clean controls follow (D15 and CAL1 at 1.2 m; the
  seeded 0.40 m is unchanged), and the affected validation rows are re-run.
- **The Jackal's threshold flip (DEC-50, 23 Oct).** The reference follower never turns in place while a wheel is on a threshold or a curb: it
  drives straight off the step first (at 0.3 m/s, at most 0.6 m). A reference-controller change after T4, so T4, T5, T7 and the follower tests
  are re-run on it, with a new test of the rule, and the Jackal rows it can touch run as a confirmation on seeds 11, 22 and 33 before the G1c
  freeze. The confirmation batch (`artifacts/dec49-confirm-r1/`, 23 Oct) re-ran 20 apartment and 9 yard rows: every seeded row is detected and
  every clean control is clean on 3 of 3 in both families, the same verdicts as r4; no clean row tips (least up_y 0.935); the doorway camera's
  required-view share at t = 0 is 0.937 on every seed. On that commit the rule's own test failed: the creep stopped once every wheel was
  clear, and the turn swept a rear wheel back to the band's edge (`artifacts/steprule-diag-r1/`). **DEC-54 (25 Oct)** implements the rule
  with the turn's swept wheel circle: the Jackal creeps, within the same 0.3 m/s and 0.6 m, until the circle its wheels sweep in the turn
  (about 0.229 m plus the band) clears every step, then turns without re-checking. On it the standing suite is green (EditMode 60 of 60,
  PlayMode 23 of 23), and the 6 rows the rule engaged keep their verdicts on 3 of 3 seeds (`artifacts/dec54-confirm-r1/`).

Several registry inputs are still open; each can change a gate, a threshold or the template, and the registry hash comes after them:

- **Indoor shadows (DEC-56, 26 Oct, item 4):** D1, D16 and D17 are validated in the yard; the apartment rows are not built (DM1a measures
  nothing in the reference apartment; in the yard D16, D1 and D17 separate on 3 of 3 seeds, `artifacts/yard-validation-r4/`,
  `artifacts/capture-rows-r1/`).
- **[OP at G1c: whether to un-defer DM6.]**
- **[OP at G2b: the humanoid at the yard's curbs, by foot IK or a DM4b step rule.]**

**Denominator:** all started runs. Infrastructure failures follow the preregistered policy:

- **Reasons:** `unity_crash`, `suite_timeout`, `worker_fault`, `display_unavailable`, `provider_outage` and `harness_defect`.
- **Re-runs:** at most 2 automatic re-runs; a third failure is an ATTENTION stop. This follows checklist §6 (e), which supersedes 06 §4.1's
  "re-run once"; the operator sees it with the §4–§6 design judgments (D5).
- **Complete runs:** a run that ends by a cap, a failing gate or with nothing built is complete and never re-run.
- **Editor hangs** (checklist §6 (r)): a launch stopped before its editor loaded the project is `unity_crash`, since the candidate's work had
  not begun. Stopped means by the job timeout, the backstop or the load watchdog. The watchdog has three bounds, each p99.9 × 1.5 of a
  measured time: a test launch not loaded by EditMode 215 s or PlayMode 90 s (launch to load, over 1,350 healthy launches), and a build
  launch whose log still ends on its start-up step at 123 s (the build's whole time, over 564 healthy builds; a build past that step runs
  on). Before load is read from that launch's own log only; a build, which has no load marker, counts as stalled at its start-up step. It
  goes through the re-run limit, so a hang that repeats ends in ATTENTION. A launch past the per-launch backstop is `suite_timeout`.
- **Manual edits:** any manual edit disqualifies a run.
- **Hash:** `infra_policy_sha256` = `277cf33444e425110c76fef5a2469fdd836f16f208dd3392489d176c585c33e7` (checklist §6 (e), since the build
  watchdog, `lane-c/campaign-v2` `be48ddc7`, 23 Oct; it was `141e2501…` since rule (r), and `9c052dcf…` before).

**Preregistered variants** (06 §4.2):

| Outcome | Definition |
|---|---|
| **DVC-heldout** | Seeds 44, 55 and 66: spawn ±0.2 m and ±10°, light gain ±10%, mover start ±1.0 s. Seed 66 swaps in a reference controller with obstacle avoidance. C1, and C2's Track G part, by their estimators with descriptive p-values, on the carrying cells (§3), overall and by component. **A component is a set of held-out seeds, not a gate** (design judgment; lane A's `8a11c7d`): overall (44, 55, 66), jitter only (44, 55) and the controller swap (66, which also swaps the camera if DM1a is promoted). A block valid on 44 and 55 but not on 66 fails only under the other controller. No per-gate breakdown. Each carrying cell's k/n per component (`eval_v2/variants.py`) |
| **DVC-all** | Each run's stored DVC with rater session 1's demoted gates required to pass again on its three DVC replays. C1, C2 and C2 by track, each cell's k/n, and the runs it flips; demoted ids no report carries are listed. Without the input it reports "not run". **[G3: rater session 1's demotions, `analyze_stage3()`'s `demoted_gates`]** |
| **Track R repair** | DVC, **and** the defect's detecting metric back inside its clean-control band on all replays, **and** `protected_ids` intact. Bands are [min − τ, max + τ] of the metric on the clean control over seeds 11, 22, 33, τ being its burn-in determinism tolerance **[G3: bands per task]**. Reported separately for the held-out classes D11 and D12 and for the dev-seen classes (O11; 06 §4.2). Intact means the validator's step-6 locks hold from the root to the selection: every protected id present; a protected mover keeps its motion kind and physics role and is not newly navigation-ignored; a protected feature keeps its kind. Reported per cell, pooled and for D11, D12 and the dev-seen classes. It feeds PC-R, H-T, H-S and H-G; C2 stays on DVC (06 §5.1). Without bands, all of them read DVC and say so (`eval_v2/variants.py`) |

**Secondary outcomes** are listed in 06 §4.3 and computed by `analyze_stage3()` (checklist §4). Among them:

- **First-pass validity:** run-level, with the root-level rate beside it; n/a on Track R.
- **`t_first`:** on the DVC replays and on the round-0 roots.
- **H-R's regressions per step** and **H-N's gate-based neglect,** both conditional on context masking.
- **IDR, conformance mismatches, AC, CM1 and CM2, cost by type, and the cap-, wall- and turn-bound rates.**

*Sources: [06 §4](../06_evaluation_protocol.md#4-outcomes); [05 §10–11](../05_environments_assets_and_benchmarks.md#10-hard-gates-obligations-and-soft-metrics-per-family);
`verify_v2/registry.py`; `eval_v2/analyze.py`, `secondary.py`.*

## 6. C1's status, decided before the data

Burn-in on dev tasks estimates four quantities, each with a Wilson interval (06 §5.2; `eval_v2/estimands.py`, `burnin.py`). **[OP at OD-14:
confirm the definitions of s, g, r and p01.]**

| Quantity | Definition | Value |
|---|---|---|
| **s** | Share of MA-static's executed round-0 roots that pass every hard static gate and t = 0 obligation on the seed-0 in-loop episode | **[G3]** |
| **g** | Share of those static-valid roots that fail at least one hard dynamic gate or dynamic obligation on the same episode | **[G3]** |
| **r** | Share of MA runs with at least one dynamically failing round-0 root whose selected candidate is DVC-valid on replay. The gap-conditioned r is reported beside it | **[G3]** |
| **p01** | Per contrast, the share of dev Track G blocks where MA has DVC = 0 and the comparator DVC = 1 | **[G3]** |

**Rules:**

1. **Manipulation check:** it passes if g ≥ 0.20. If it fails, C1 makes no evidence claim: a null or a rejection reads "inconclusive" (M2;
   06 §5.1's claim rule).
2. **Status:** C1 stays confirmatory only if Δ1 = s · g · r ≥ 0.20.
3. **Hardening:** below 0.20, one hardening pass of the Track G template runs on the dev and confirmatory prompts (Mon 7 to Wed 9 Dec), re-checked
   with planner-only builds. If Δ1 still fails, or the pass cannot be re-signed in time, C1 becomes estimation-only and C2 is tested alone at
   α = 0.05.

The pre-hardening g is reported. **[G3: C1's status, projected Δ1 with its band, and power.]** Power is projected by exact Holm at the measured p01
and at p01 ∈ {0.05, 0.10, 0.15}: for C1 at the projected Δ1 and at the Δ1 band (the product of s's, g's and r's Wilson bounds); for C2 on the grid
{0.10, 0.15, 0.20, 0.25}; and for C2 alone at α = 0.05 should C1 be demoted (O8; `estimands.c1_status`). Holm's power treats C1 and C2 as
independent, an approximation 06 §6.2 states. The status rule uses point estimates.

**Status changes** come only from engineering or capacity triggers, never from outcomes. One rule applies to every fallback (FB3, FB6, the no-fit
rule) and to the KC5 prefix (M6; 07 §9.2):

| Test | Confirmatory at the freeze only if | Otherwise |
|---|---|---|
| C1 | Its status rule passed at OD-14, **and** at least 24 complete Track G blocks exist, **and**, under FB6 or the no-fit rule, at least 40 complete Study 1 blocks exist | Reported as an estimate with its 95% interval; C2 is tested alone at α = 0.05 |
| C2 | At least 40 complete Study 1 blocks exist | Reported as an estimate with its 95% interval; a confirmatory C1 is then tested alone at α = 0.05 |

Under KC5 a test that stays confirmatory runs on the preregistered balanced prefix, at the preregistered α, and is printed beside its
Prereg-1 projected power (06 §5.2). `c2_status` is an input like `c1_status`, signed by OP, with no default (checklist §4):
- with one test demoted, the survivor is tested alone at 0.05; with both demoted, nothing is tested;
- a demoted test is an estimate with its 95% interval and no other reading: a demoted C2 never reads as equivalence, a coordination tax or a
  claim;
- 07 §9.2's minimums (24 Track G blocks for C1, 40 Study 1 blocks for C2) are reported beside the statuses (`status_thresholds`), not
  applied by the code.

## 7. Statistical analysis

**Unit:** the task block. Each run gives one binary DVC per cell; the three replay seeds are part of that value's definition, not the sample. All
analyses use paired block differences, and no hierarchical model is fitted.

| Quantity | Method |
|---|---|
| C1, C2, an opened family 2 | Exact two-sided sign test on discordant blocks (= exact McNemar); Holm at familywise α = 0.05: the smaller p against 0.025, then the larger against 0.05 |
| Effect size | Paired risk difference Δ with a 95% interval, and a 90% interval for C2's ±15-point reading **[OP, item 13: E1 + E2, Tango's (1998) score interval for the equivalence reading and for every paired interval (the bundle's recommendation: false equivalence 0.004–0.049, attainment at Δ = 0 falling from 0.90 / 0.57 / 0.28 to 0.79 / 0.46 / 0.21 at n = 48); or Newcombe as in 06, and then E3: Newcombe's method 10 as published (`newcombe10`), or the plan's arithmetic labelled as such (`newcombe_uncorrected_phi`)]**. Every contrast, secondary estimate and Table 1 difference takes its interval from one switch point, `confirmatory.paired_interval`, and the output names it (`PAIRED_INTERVAL`) (D1, M8; `equivalence_interval_proposal.md`, `ws-g/equivalence-interval` `4c763d6`) |
| Proportions | Wilson 95% intervals |
| Secondary binary contrasts | Paired 95% interval (per item 13); paired Bayesian estimate with a Dirichlet(1, 1, 1, 1) posterior over the four paired outcomes, P(Δ > 0) from 10,000 seeded draws, beside every secondary binary contrast (H-W, H-S, H-C, H-K) and the derived rows (H-I, H-G) (06 §6.1) |
| Strata of ≥ 8 blocks | The paired difference with a whole-block bootstrap percentile 90% interval (10,000 replicates, exploratory) and the sign count (`eval_v2/strata.py`) |
| Strata of 5–7 blocks | k/n per cell and the sign count |
| Strata of ≤ 4 blocks | Descriptive, with each block's pair |
| Continuous metrics | Every cell against MA over the blocks both ran: tokens (in + out), worker-minutes, US$, the margin and `t_first` (over blocks where both runs have a dynamic violation). The **margin** (design judgment) is the selected candidate's mean normalised soft margin on its three DVC replays, from the full report, since each cell's in-loop `Q_det` sees only its own gates. Each gives the median paired difference, Cliff's δ and the exact Wilcoxon signed-rank test (zeros dropped, ties at midranks), all descriptive (06 §6.1) |
| Agreement | Cohen's κ; Krippendorff's α |
| Pairwise preferences (rater session 2) | BTL strengths with a 10,000-permutation test (06 §6.1, §9.4; `rater_stats.bradley_terry`, `cell_permutation_test`), labelled agent-rated under DEC-31 (O2) |

**C2's same-sign rule.** C2 is claimed only if it rejects under Holm **and** its estimate has the same sign in Track G and Track R. SESOI ±15
percentage points: the smallest difference resolvable at n = 48, and the smallest DVC gain that would justify keeping a multi-context orchestration.

**Exact detectable splits** (favoured : unfavoured discordant blocks):

- **Holm step 1** (p < 0.025) needs 7:0, 9:1, 11:2, 13:3, 15:4, 17:5, 18:6 or 20:7.
- **Holm step 2** (p < 0.05) needs 6:0, 8:1, 10:2, 12:3, 13:4, 15:5, 17:6 or 18:7.

**H-E's estimands, reported before C1** (checklist §4).

- **The static–dynamic gap among MA-static's Track G winners**, judged on the DVC replays. A winner counts if it passes every hard static and
  t = 0 obligation gate on all three replays and fails some hard dynamic gate or obligation on at least one. It carries a Wilson 95% interval and
  is claimed only if the lower bound is ≥ 0.10.
- **MA's repair rate of dynamic failures** (r), with the gap-conditioned r beside it.
- **The prevalence arm's gap rate** (k/n, Wilson), pooled and per family.

## 8. Preregistered readings

Each result maps to a preregistered story in 08 §7 (06 §5.3). **[OP: the model clause in each reading, "with Claude Haiku 5.5", pending the DEC-43
amendment; 06 says "with DeepSeek-V4.1-Flash".]**

| Result | Reading |
|---|---|
| C1 rejects for MA, check passed | "Motion-time evidence is needed for hazard-dense robot prompts", on DVC and DVC-heldout, with the execution-matched sensitivity beside it |
| C1 rejects with MA-static ahead | No evidence claim; investigated as a possible harness defect with PC-R |
| C1 null, check passed, PC-R positive | "Static evidence suffices for these prompts" |
| C1 null, check passed, PC-R fails | Harness or agent defect, investigated and disclosed; no "static evidence suffices" |
| C1 rejects with MA ahead, check failed | Inconclusive; no evidence claim (M2, M3) |
| C1 null, check failed | Inconclusive |
| C1 null, check passed, PC-R not run | Inconclusive; neither "static evidence suffices" nor a defect is claimed **[manager: confirm; a design judgment in the code that 06 does not state]** (M3) |
| C1 demoted before the data | Estimate and 95% interval only; C2 tested alone at α = 0.05; family 2 per item 20 |
| C2 demoted (fewer than 40 Study 1 blocks, 07 §9.2) | Estimate and 95% interval only, never equivalence, a coordination tax or a claim; a confirmatory C1 tested alone at α = 0.05; family 2 per item 20 |
| C2 rejects, same sign in both tracks | "Context separation adds Δ" (a joint effect of separate critique, evolution and ranking contexts; no single role credited) |
| C2 rejects and its 90% interval (per item 13, §7) lies inside ±15 pp | "A positive organisational effect smaller than 15 pp" |
| C2 rejects, tracks disagree | No C2 claim; both estimates reported |
| C2's 90% interval (per item 13, §7) inside ±15 pp, no rejection | "No organisational effect of 15 pp or more" (never "not agents") |
| S\*-struct > MA, two-sided exact test rejects at C2's Holm level | "Coordination tax" |
| Family 2 opened and H-T rejects / H-SA rejects | "Time-resolved evidence beats verdicts" / "MA beats a free single agent with the same tools" |
| Family 2 not opened | H-T and H-SA as estimates; H-T read by lintability class |
| Any null at S-lean, S-min or S-min/FB5 | Printed beside its projected power (`null_power`, with a reading line): the burn-in memo's entry for the design's C1 n / C2 n, passed as `power_table` (§13 item 2); without it the analysis says the table was not given |
| Otherwise | "Inconclusive / no large effect"; estimate and 95% interval |

## 9. Sensitivities, strata and moderators

Each sensitivity is reported with C1's or C2's estimator (the exact sign test; the interval per item 13, §7), with descriptive p-values and no Holm adjustment or reading. The definitions below are
the manager's of 23 Oct, on lane A's proposal (checklist §4), and Prereg-1 freezes them with `analyze_stage3()`'s hash unless the operator changes
them.

- **DVC-heldout** (§5).
- **DVC-all** (§5).
- **C2 by track.**
- **C1 execution-matched:**
  - MA's run is truncated at MA-static's in-loop execution count on the same block (build failures included, replays excluded).
  - It is one-sided: no truncation where MA-static ran at least as many executions.
  - MA's selection is re-applied: BTL is refit on the ranker's recorded verdicts among the kept visible-valid candidates. With no verdict among
    them, their highest Q_det; with none visible-valid, the highest Q_det of all kept candidates (M7).
  - The truncated selection is replayed on seeds 11, 22 and 33 only where it changes; an unchanged selection reuses MA's own replays.
  - There is no DVC-heldout for this sensitivity.
  - The one-sided blocks, where no truncation applies, are counted.
  - Records written before the verdicts were stored use the latest recorded ranking, as an approximation.
- **C2 thinking-token-matched:** both cells' anytime curves are read at the smaller of the two runs' output tokens, thinking included (the
  provider reports no separate reasoning count). The measure is the best-so-far candidate's in-loop visible validity. Calls of unknown usage count 0 and are counted; the same measure
  at full budget is reported beside it (O6).
- **Cap-bound exclusion:** blocks where a resource cap (worker-seconds, wall, dollars, calls, turns) bound MA or its comparator are dropped. The
  any-cap reading, the execution cap included, is reported beside it, and the dropped blocks are listed (O6).
- **Thresholds:** every replay is re-verified from stored evidence:
  - all thresholds at ×0.5 and at ×1.5;
  - the three 0.01 m penetration gates at 0.005 m and at 0.02 m;
  - DM1a's presence at 0.5 and at 0.7 **[OP: which shadow-presence band applies]**.

  Only the registry's `threshold` column varies; gate parameters, obligation tolerances and GoalSpec arrival deadlines (the 30 s arrival, the
  3 s stuck limit) stay, and while DM1a is soft its variants cannot change DVC (O5; checklist §4). The re-verification without an override
  must first reproduce every stored report exactly.

**Strata** (`eval_v2/strata.py`; §7's methods by stratum size): C1 by family × robot; C2 by family × track × robot, and on Track R by
lintability class; H-T by lintability class (06 §5.3), on Track R repair when the bands are given. Each stratum's sign is compared with the
pooled one. A block's robot is read from its runs' stored specs. The EMERGENT × robot confound is stated; after FB11 (§3) every EMERGENT task is
the Jackal's, so the EMERGENT stratum is a Jackal stratum and says nothing about the humanoid.

**Moderators.** Both are **[OP at G3: the easy-block rule and the moderator, proposed in `eval_v2/task_features.py`]**; if they change, only the
constants move.

- **The easy block (H-C):** a Track G block in the lowest bin on at least three of four axes, computed from the frozen GoalSpecs before any run
  **[G3: the features file's hash]**:
  - at most 1 mover;
  - at most 13 objects;
  - no shadow requirement;
  - no curb or ramp: no required feature whose id starts with `curb` or `ramp`. Thresholds do not count, and other features are listed as
    unclassified for the operator's sign-off (O4).
- **H-K's moderator:** on Track G only, S\*-struct's first-candidate visible-valid rate per family × robot stratum, compared above and below
  0.45. The first candidate is the first in-loop execution (`exec_index` 0), visible-valid is the record's `eligible` flag, and exactly 0.45
  counts as below (O4). It is measured after treatment, so H-K is exploratory.

## 10. Instrument validity

- **Fixtures.** Each gate in DVC was validated on seeded defects and one-field clean controls × 3 perturbed seeds × both families: 100% recall and
  0 false positives. **[G3: the validation tables' hashes, apartment r4 and yard r4 on the DEC-47 template.]**
- **Rater acceptance.** In rater session 1, a hard dynamic gate stays in DVC only if raters recall at least 80% of its violations and metric–rater
  Cohen's κ is at least 0.6. Otherwise it is demoted, and DVC-all is reported beside DVC. A gate with fewer than 5 violating clips is kept and flagged
  "acceptance not tested", never demoted (06 §9.2; `rater_stats.MIN_VIOLATING`). "Unsure" counts as not marked. Recall is on the consensus of
  the two raters, with the third breaking ties (`rater_stats.consensus`) (O1). **[G3: per-gate results and the number of violating clips per
  gate.]**
- **Raters.** They are AI agents (DEC-31), and every rater-dependent result is labelled agent-rated.
- **Gates raters cannot see.** LPI, OB-LIGHT, OB-PROX and OB-ROBOT are validated by fixtures only.
- **The visual assessor V2** is descriptive only, never in DVC (DEC-44).

## 11. Leakage audit

Prereg-1 cannot be signed until all six checks pass (06 §8.3).

| # | Check | State on 23 Oct (readiness snapshot) | At G3 |
|---|---|---|---|
| L1 | L-gate v2 scan of every prompt, few-shot block, motif default, exemplar and tool description | Pass, 0 violations on the 23 Oct prompts | **[G3: report hash on the frozen prompts]** |
| L2 | Differential canary, ≥ 20 pairs per role, fails at a ≥ 10-point lift | Dev runs pass; run-to-run spread 9 and 11.1 points | **[OP: the threshold under the measured spread]**; **[G3: frozen run]** |
| L3 | Rubric-to-defect-class audit table | Draft for the operator | **[OP: review]** |
| L4 | Held-out classes D11 and D12 absent from dev and burn-in | Pass | **[G3]** |
| L5 | Defect-blind Track R GoalSpecs and E2's diff | Not yet (S3-B39) | **[G3]** |
| L6 | "A sees nothing extra" regression test | Pass | **[G3]** |

## 12. Fallbacks, kill criteria and deviations

Every fallback has an engineering or capacity trigger, never an outcome trigger, and never drops only an expensive or unsuccessful condition. The
triggers and their effects are those of 06 §8.2 and 07 §9–§10, frozen by reference:

- the fallbacks FB1 to FB12, of which FB11 triggered before the freeze (DEC-51; §3);
- the kill criteria KC1 to KC5;
- the minimum publishable result (07 §10; O10): (a) at least one new family's references pass every hard gate and obligation on the locked
  worker, with DM2, DM3 and LPI validated (100% recall, 0 false positives × 3 seeds); (b) at least 24 complete Study 1 blocks, at least 12 of
  them on Track G with MA, MA-static and S\*-struct, and Track R blocks with all 7 cells; (c) matched-cap ledgers; (d) Study 2 with at least 2
  base prompts × N ∈ {5, 30} for SC, Hi and Hy; (e) one worked-example bundle verifying offline;
- the extension order EXT-0 to EXT-8, with EXT-6 retired;
- the size and cut ladders.

**[G3: their hashes, with the text of 07 §9–§10 as frozen.]**

**Burn-in boundary** (06 §8.4). Burn-in uses dev tasks only and never D11 or D12: 6 dev Track G blocks × 4 cells, and 2 dev Track R variants × A,
B×3 and MA-verdict. It may set only:

- the timing, caps, timeout and wall;
- s, g, r and p01;
- the S\* variant and the masking policy;
- the design size;
- harness fixes.

Nothing is tuned on outcomes after Prereg-1.

**Deviations and study versions** (06 §8.4; checklist §6 (s); `contracts/v2/deviation.py`, filed with `scenelab campaign-v2 deviation`).
- **The record:** any change after the freeze is a typed `Deviation` filed into the campaign ledger, never edited or removed. It names its
  kind, its decision (a DEC or OD), its study, its header changes, the blocks it reopens and its evidence.
- **Kinds that bump the study version:** model_drift, harness_change, runtime_change, task_change, catalogue_change, cap_change and
  protocol_change. A bumping deviation names every input it changes, from the ledger's effective value to what the current inputs produce.
- **Logged events,** which bump nothing: unblinding, replay_failure, infrastructure_event and leakage. Leakage stops the campaign; its fix is
  filed as its own bumping kind.
- **The effective header:** the ledger resumes under the original header plus the filed changes. A changed input that no deviation names is
  still ATTENTION. Every attempt row, and each record's `slot.json`, carries `study_version`; the re-run count is per version. Burn-in files no
  deviation.
- **Every bump splits the analysis** (06's "reported separately", read as written). A pooled sensitivity is allowed only where Prereg-1 names
  one; this text names none.
- **The primary analysis is version 1.** A deviation that reopens completed blocks sets `v1_disposition` when it is filed, before any re-run
  result exists: "keep" leaves a reopened block's version 1 outcome in the version 1 analysis (a model drift that does not invalidate what
  ran); "exclude" takes it out (leakage, or a harness bug that affects outcomes). The re-run is always reported under the new version.
- **No catalogue change enters Study 1** after the freeze (05 §6): `catalogue_change` is valid for Studies 2 and 3 only.
- `deviation_policy_sha256` pins the kinds, the bumping set and the rule **[G3: its value]**.

## 13. Frozen items

| # | Item | Hash or artifact |
|---|---|---|
| 1 | This text: hypotheses, readings, SESOI, Holm and gatekeeping | **[G3: this document's hash]** |
| 2 | C1's status from burn-in, with s, g, r, p01 and projected power | **[G3: burn-in memo hash]** |
| 3 | Outcome code: DVC with obligations, DVC-heldout, DVC-all, Track R repair | **[G3: `analyze_stage3()` hash; recompute-equality on burn-in]** |
| 4 | Gate registry per family × robot, capture profiles, shadow branch, exposure decision | **[G3: registry hash; capture `rule_sha256`]** |
| 5 | Per-gate acceptance results with the violating clips per gate | **[G3: `artifacts/stage3/raters/session1-*`]** |
| 6 | Replay and held-out jitter; in-loop seed policy | **[G3: `config/heldout_replay_v1.json` hash]** |
| 7 | Task hashes, lintability labels, held-out classes, block order | **[G3: task-set and order-file hashes]** |
| 8 | Cell configs, caps, wall and timeout rule, stop and selection, Q_det, S\* variant and masking, design size | **[G3: config hashes; OD-14]** |
| 9 | Stage 3 models lock: model, served version, effort, output caps, prices | **[G3: `config/models.stage3.lock.json` hash]** |
| 10 | Study 1 build tag; template, catalogue, snapshot and profile hashes; hardware and OS | **[G3: signed tag; `config/runtime.v2.lock.json`]** |
| 11 | Lint suite and L-sim (O7) | `config/lint_suite_v1.lock.json` (frozen 22 Oct, before any fixture was opened); **[G3: its hash and the capture-rule dependency]** |
| 12 | FM and MAST codebook | **[G3: `fm_mast_codebook.md` hash]** |
| 13 | Rater protocol and blinding rule | **[G3: `agent_raters.md` and instruction hashes]** |
| 14 | Run handling, deviations, fallbacks, ladders, kill criteria, MPR, burn-in boundary | **[G3: this text and `campaign_v2.md`; `infra_policy_sha256` (§5; `277cf334…` since the build watchdog) and `deviation_policy_sha256` (§12)]** |
| 15 | The Track G order with its balance pairs; the Track R entity index and binding rule | **[G3: the order file's hash; `bind_track_r` and `ENTITY_INDEX_FIELDS` in `analyze_stage3()`'s and the compiler's hashes]** |

## 14. Decisions this text depends on

**Pending operator decisions** (readiness snapshot §4; each is a placeholder above):

- **G1c:** DM6.
- **G2b:** the humanoid at the curbs; OD-13 and the exposure decision.
- **Before G3:**
  - the shadow-presence band;
  - L2's threshold;
  - L3's review;
  - the model wording under DEC-43;
  - the equivalence interval (item 13: E1, E2, E3);
  - the family-2 gate (item 20);
  - the design judgments of checklist §4–§6, with PC-R's rule, the binding, the balance pairs, the editor-hang rule and the study-version
    rules (item 16: see them, change any);
  - OD-14 and OD-15.

**Already decided, not blocking:**

- DEC-49: every doorway a Jackal route uses is 1.2 m (G1a).
- DEC-50: the follower's step rule (G1a), implemented as DEC-54 (25 Oct): the turn's swept wheel circle.
- DEC-51: D7 dropped, FB11 triggered (R01 → RR5, R02 → RR6).
- DEC-52: the Jackal meshes' licence cited as published, with no confirmation from Clearpath claimed.
- DEC-56: the shadow rows D1, D16 and D17 in the yard (item 4).
- DEC-57: the required-view gate, RV-1 and RV-2, labels unchanged, no template fix (item 5).
- DEC-58: the convention table as derived, with the close-pass distance (item 19).
- DEC-59: R01 scored with DM4a soft (item 21).
- DEC-47: improved patch friction.
- The chase rig (a).
- DEC-44: visual gate v2.
- DEC-46: the Jackal's radius.
- DEC-45: G0 and Study 2's construction budget, which is Prereg-2's.

---

## Open questions

1. **Readings by reference or in full.** The readings table is copied from 06 §5.3 with the model clause removed. Should Prereg-1 restate every
   reading in full (as here) or freeze 06 §5.3 by reference?
2. **The fallback text.** It is frozen by reference to 06 §8.2 and 07 §9–§10. An OSF registration may need the full text attached; the deposit
   can carry the two files.
3. **The equivalence interval** (§7) and **family 2 after a demotion** (§2) are statistical choices the operator makes. Both are written so that
   the planned option stands if the operator confirms it.
4. **Lane A's branch.** The definitions in §5–§9 follow lane A's unmerged `ws-g/secondary-estimates`. A changed design judgment there changes this
   text.
5. **The burn-in memo** (item 2) has no template yet. Should it be a section of this document or a separate frozen file?
