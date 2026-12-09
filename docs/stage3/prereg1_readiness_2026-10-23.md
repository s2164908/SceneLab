# Prereg-1 readiness: a dry run (snapshot, Fri 23 Oct 2026)

Lane A (an AI agent) ran this read-only check at the manager's request. It made no model calls and ran nothing on Unity.
It is a dated snapshot, not a ledger: [`prereg1_checklist.md`](prereg1_checklist.md) and [`../status.md`](../status.md)
stay the record.

**Base:** `6434973`, which is main `d54566c` (PR #120) plus the prevalence-arm branch `4184ff1` (`ws-g/prevalence-arm`,
built on lane C's `a0600de`).

**Package:** `uv run --frozen python scripts/prereg1_package.py --out <scratch>/manifest.json`, written to the session's
scratch directory and not committed. Its verdict: **8 of 20 ready**. The 12 not ready are items 1, 2, 3, 4, 5, 7, 8, 10
and 14, and L2, L3 and L5. The script's ready flag is coarse; the tables below refine it.

**Section number:** the preregistration contents are 06 §8, not §11; 06 §11 is the Study 3 protocol, which belongs to
Prereg-2. The gap list in section 3 checks against 06 §8 and 07's G3 chain (07 §5.3, the S3-B17 to S3-B21 rows).

**States used below:**

- **ready:** exists, hashed, and needs nothing before G3.
- **ready, burn-in sets values:** the code or text exists, and burn-in (W5 to W6) fills in values the plan allows it to set (06 §8.4).
- **blocked on X.**
- **operator decision pending.**

## 1. Frozen items (checklist §1)

| # | Item | State today | What produces it | Evidence path |
|---|---|---|---|---|
| 1 | Hypotheses C1 and C2, readings, SESOI, Holm, gatekeeping | **Blocked** on the prereg text (E1, W6 Thu) and the operator's signature. The code is ready. The text must also be updated for the model scope (gap 1) and the equivalence interval (gap 7) | `eval_v2/confirmatory.py`; 01, 06 §5 | `src/scenelab/eval_v2/confirmatory.py`, `docs/stage3/06_evaluation_protocol.md` |
| 2 | C1 status from burn-in s, g, r, p01 and projected power | **Blocked** on burn-in (provisional Fri 4 Dec, final Thu 10 Dec). No code yet turns burn-in records into s, g, r and p01 (gap 2) | Burn-in memo; `eval_v2/stats.py` (`power_single`, `power_holm`) | none yet |
| 3 | Outcome code (`analyze_stage3()`) | **Ready, burn-in sets values.** DVC, DVC-heldout, the derived arms, C1 execution-matched and the prevalence arm are built and tested. Recompute-equality on burn-in is still to run. DVC-all waits for rater session 1's demotions, and Track R repair for the burn-in control bands (DVC is used until then). Several preregistered analyses are missing (gaps 3 to 6) | `eval_v2/analyze.py`, `confirmatory.py`, `stats.py`, `run_metrics.py`, `runs_v2/record.py`, `contracts/v2/episode.py` | the six files the package hashes |
| 4 | Gate registry per family × robot, capture profiles, shadow branch (OD-13), exposure decision | **Operator decisions pending** (G1a to G2b): door width, the threshold flip, indoor shadows, the required-view mask gate, DM6, the humanoid at the curbs, OD-13 and exposure (section 4). Each can change a gate, a threshold or the template | `verify_v2/registry.py`, `obligations.py`, `verifier.py`, `config/visual_gate_v2.json` | as hashed |
| 5 | Per-gate acceptance with violating clips per gate | **Blocked** on rater session 1 (Wed 9 Dec; agent raters, DEC-31). The tooling is ready | `scripts/rater_package.py`, `eval/rater_stats.py` | none yet |
| 6 | Replay and held-out jitter, in-loop seed policy | **Ready.** DEC-39's τ may move at burn-in through its fallback chain | `config/heldout_replay_v1.json`, `runs_v2/heldout.py`, `replay.py`, `contracts/v2/episode.py` | as hashed |
| 7 | Task hashes, lintability labels, held-out classes, block order | **Blocked** on S3-B39: the Track G prompts (RA), the Track R review and prevalence prompts (RB), E2's diff, and OP signing the GoalSpecs. There is no task-set file yet. D7's drop and the reserve chain (HANDOFF item 10) change the Track R list | `scenelab campaign-v2 order` (the block order); `fixtures/v2/` | none yet |
| 8 | Cell configs, caps, wall and timeout rule, stop and selection, Q_det, S\* variant and masking, design size | **Ready, burn-in sets values:** the caps, timeout and wall (`campaign.timing_report`), the S\* variant and masking, and OD-14. No code computes the design size (gap 2) | `runs_v2/caps.py`, `scheduler.py`, `single_agent.py`, `baselines.py`, `campaign.py` | the 17 files the package hashes |
| 9 | Stage 3 models lock | **Ready** (Claude Haiku 5.5, DEC-43; output caps 16,384; the US$100-a-month guard). A served-model change is the operator's stop-and-decide | `config/models.v2.lock.json` | as hashed |
| 10 | Build tag, template, catalogue, snapshot and profile hashes, hardware/OS | **Blocked** until G3: the signed tag and `config/runtime.v2.lock.json`, which `campaign-v2` writes at G3. The CI byte-identity check is written | `scripts/study_shared_modules.py`; `workers/runtime_v2.py` | none yet |
| 11 | Lint suite and L-sim (O7) | **Ready.** Frozen 22 Oct; the lock now records the capture rule it reads (`dependencies.capture_rule_sha256`), so a capture-rule fix shows as drift | `config/lint_suite_v1.lock.json` | as hashed |
| 12 | FM and MAST codebook | **Ready** as the manager's draft. The paper lane's MAST check is not recorded in the ledger | `docs/stage3/fm_mast_codebook.md` | as hashed |
| 13 | Rater protocol, blinding rule | **Ready.** `analyze_stage3.py` refuses to run without `--after-freeze` | `docs/stage3/agent_raters.md`, `rater_instructions/` | as hashed |
| 14 | Run handling, deviations, fallbacks, ladders, kill criteria, burn-in boundary | **Blocked** on the prereg text (E1, W6 Thu) and the operator's signature. Run handling exists as `campaign_v2.md` and the infrastructure policy (checklist §6 (e)). There is no deviation mechanism (gap 8) | `docs/stage3/campaign_v2.md`; 06 §8.2 and §8.4; 07 §9 and §10 | — |

## 2. Leakage checks, signatures and the design judgments (checklist §2 to §6)

| # | Check | State today | Evidence |
|---|---|---|---|
| L1 | L-gate v2 | **Ready**, pass with 0 violations on the 23 Oct prompts. It re-runs at every prompt-hash change | `reports/lgate_v2.json`, `config/lgate_v2.json` |
| L2 | Differential canary | **Blocked** on the frozen run on the frozen prompts. **Operator decision pending** on the threshold: run-to-run spread reached 9 pp (dev runs 2 and 3) and 11.1 pp (dev runs 3 and 4) against the 10 pp threshold | `artifacts/canary-v2-dev1/` to `dev4/`; HANDOFF §7 |
| L3 | Rubric-to-defect-class audit | **Operator decision pending** (review of the draft) | `docs/stage3/rubric_defect_audit.md` |
| L4 | Held-out classes absent | **Ready**, pass (`lgate_v2.held_out_check`). Burn-in refuses D11 and D12 (`campaign._check_mode`) | `src/scenelab/eval/lgate_v2.py` |
| L5 | Defect-blind Track R GoalSpecs | **Blocked** on S3-B39 (RB, agent first) and E2's diff | none yet |
| L6 | A sees nothing extra | **Ready** | `tests/runs_v2/test_visibility.py` |

**Signatures (§3).** None is due before Thu 10 Dec:

- OD-14 (with the C1 status, the S\* variant and masking, and the final caps under OD-2) on Thu 10 Dec;
- OD-15 (the operator signs) on Fri 11 Dec;
- the OSF registration and the anonymised deposit on Fri 11 Dec;
- the signed Study 1 tag on Fri 11 Dec.

All four wait on the rows above.

**Design judgments (§4 to §6).** Each was decided by the manager on 23 Oct, and Prereg-1 freezes it unless the operator
changes it. So each one is **ready, operator to see before the freeze**. The exceptions:

| Section | Judgments | State, where it differs |
|---|---|---|
| §4 outcome code | Design size required; Study 2 has no DVC-heldout; first-pass k/n; the static–dynamic gap; column groups; resolved findings; C1 execution-matched; the prevalence arm | The prevalence-arm bullet is ready once `4184ff1` is in the train |
| §5 Track R baselines | A's debugging stage; chain stops; the two-debug rule unbound; serial chains and call shares; refused proposals; representatives; B(k = 1)'s replays; Bx3 sees no frame | — |
| §6 campaign harness | (a) to (l), and (m) to (q) | (m)'s timeout value comes from burn-in (p99 × 1.15). (p) describes the prevalence marker as the rule and stop reason only, so after `4184ff1` it should name `RunRecordV2.arm` (lane C's text) |

## 3. Gaps: what 06 §8 and 07 require that neither the checklist nor the code covers

1. **The model scope in the frozen text still says DeepSeek-V4.1-Flash.** 01 (KD13, model scope, claim wording) and 06
   (the model-scope paragraph before §0, §5.3's readings, §15's threats) name DeepSeek, but DEC-43 moved every role to Claude Haiku 5.5.
   - Item 1 freezes those readings, and 01's KD13 rests on OD-1.
   - HANDOFF item 12 also says Prereg-1 must name the model change against stage 2 and the pilot.
   - The checklist has no row for this. Item 9 freezes the lock, not the claim text.
2. **No code produces burn-in's s, g, r, p01, projected Δ1 and power, or the design size.**
   - 07 §5.3 needs provisional s, g and r on Fri 4 Dec (the hardening rule: Δ1 < 0.20) and the size rule (KD10: the largest
     design with demand ≤ 0.8 × C at the burn-in p50) on Thu 10 Dec.
   - `stats.py` has the power functions. The `ladder_v2.py` that 07 cites is not in the repository. `campaign.timing_report`
     gives the caps and disk use, not C, the duty factor u, or the demand table.
3. **Preregistered sensitivities missing from the outcome code** (06 §6.3): thinking-token-matched C2, cap-bound
   exclusion, and thresholds at ±50% with the penetration and shadow ranges.
   - Only C1 execution-matched and C2 by track exist.
   - DVC-all is a placeholder until session 1, which is expected.
4. **An H-E estimand is missing:** "MA's repair rate of dynamic failures", which 06 §4.3 reports before C1, is not
   computed anywhere.
5. **Secondary estimates without code** (06 §4.3, §5.5): H-W, H-S (anytime curves at matched executions, Fig. 3), H-R,
   H-C, H-K, `t_first`, denied repeats, conformance mismatches, and IDR.
   - IDR exists per patch in `verify_v2/idr.py` but not in the analysis.
   - H-I, H-G, H-N, AC, CM1, CM2 and OC2 exist.
   - Item 3 hashes `analyze_stage3()`, so whatever is missing at G3 is unfrozen by construction.
6. **The easy-block rule for H-C and the H-K moderator** (06 §6.3: "fixed from the frozen task features before any run …
   final rule in Prereg-1") have no checklist row.
7. **The interval for the null and equivalence reading.** Newcombe's interval collapses under near-perfect concordance,
   and HANDOFF §7's pre-merge review asks Prereg-1 to choose the interval. The checklist has no row for it.
8. **No `Deviation` record exists** (06 §8.4: "any later change is a typed `Deviation` that creates a new study version").
   The deviation policy is a text item (14), but nothing in the code records a deviation or a new study version.

## 4. Operator decisions before Prereg-1 can freeze (HANDOFF item numbers)

| Decision | HANDOFF | Due | Feeds |
|---|---|---|---|
| Door width: 1.2 m on every Jackal doorway, as the manager recommends | §6 items 9 and 13(a) | G1a, Fri 6 Nov | 4, 7 (layout and catalogue hashes) |
| The Jackal's threshold flip: a follower rule, a lower threshold, or a documented limitation (the D6 revision-2 flip persists under DEC-47) | §6 item 13(b); §7 | G1a or G1c | 4, 7 |
| Indoor shadows: a route through a sun patch, or D1 and D16 to the yard | §6 item 13(c) | G1c, Fri 20 Nov | 4, 7 |
| The required-view mask gate and the label set (capture profile) | §6 item 13(d) | G1c | 4 |
| Un-defer DM6 (wheel slip)? It needs per-wheel ω in telemetry v2 before the G1c freeze | §6 item 16 | G1c | 4 |
| The humanoid at the yard's curbs: foot IK (recommended) or a DM4b step rule; the 2 cm static foot limit | §6 item 15(a) | G2b, Wed 2 Dec | 4, 7 |
| Drop D7 (FB11), and the reserve chain (RR6 now detects under DEC-47, item 15(b)) | §6 item 10 | G2b | 7 |
| OD-13 shadow branch and the exposure decision | checklist item 4; 07 G2b | G2b | 4 |
| Which shadow-presence band applies (06 §6.3: "to verify with OP") | 06 §6.3 | before G3 | 3 |
| L2's threshold under the measured spread: more pairs, repeated runs, or a spread-based threshold | §7 (canary entries) | before the frozen L2 run | L2 |
| L3: review the rubric-to-defect-class audit | checklist L3 | before G3 | L3 |
| Model scope and claim wording under DEC-43 (OD-1, KD13); naming the model change | §6 item 12 | Prereg text, W6 | 1, 9 |
| The equivalence interval | §7 (pre-merge review) | Prereg text, W6 | 1 |
| The §4 to §6 design judgments: see them, change any | checklist §4 to §6 | before G3 | 3, 8 |
| OD-14 design size, C1 status, S\* variant and masking, final caps (OD-2); OD-15 sign | checklist §3 | Thu 10 and Fri 11 Dec | all |

Already decided, and not blocking: DEC-47 (improved patch friction, item 15(b)); the chase rig (a) (item 13); visual gate
v2 (S3-B48, DEC-44); the DEC-9 re-run (S3-B41). Item 14 (the exemplar downloads) is for Prereg-2.
