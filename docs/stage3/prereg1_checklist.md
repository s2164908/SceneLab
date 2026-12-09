# Prereg-1 freeze checklist (gate G3, Fri 11 Dec 2026)

Prereg-1 is an OSF registration, an anonymised deposit and a signed git tag, pushed before the first Study 1
outcome ([06 §8.1](06_evaluation_protocol.md#81-registrations-and-frozen-artefacts)). It cannot be signed until
every row below is done and the six leakage checks pass
([06 §8.3](06_evaluation_protocol.md#83-leakage-audit-as-a-gate)). This page lists what it freezes, where each
item comes from and who closes it. The lane names are those of DEC-30, and rater roles are agents first (DEC-31).
The ledger in [`../status.md`](../status.md) records each item when it closes. This page only points to it.

## 1. Frozen items

| # | Item frozen in Prereg-1 | Source in the plan | Owner | Artifact | Ready by |
|---|---|---|---|---|---|
| 1 | Hypotheses C1 (H-E) and C2 (H-O), null readings, SESOI and its justification, Holm and the gatekeeping order | 01; 06 §5 | E1; operator signs | Prereg text | W6 Thu |
| 2 | C1 status from burn-in s, g, r, p01, and projected power | 06 §5.2, §6.2; 07 §5.3 | E1 | Burn-in memo | Thu 10 Dec |
| 3 | Outcome code: DVC with obligations, DVC-heldout, DVC-all, Track R repair | 06 §4 | E1 (S3-B20) | `analyze_stage3()` hash; recompute-equality on burn-in (`scripts/recompute_equality.py`, built 25 Oct and identical on the three smokes, `artifacts/recompute-equality-r1/`; the burn-in run is W5) | Fri 11 Dec |
| 4 | Gate registry per family × robot (`test_profile`), capture profiles, shadow-branch outcome (OD-13), exposure decision | 05 §10; 06 §9.2 | E1 + E2 (S3-B12, S3-B31); operator for OD-13 | Registry hash; **decided 26 Oct:** bundle item 4 → DEC-56 (shadow rows D1, D16 and D17 validated in the yard; the apartment rows are not built), item 5 → DEC-57 (the required-view gate is RV-1 and RV-2, labels unchanged, no template fix), item 21 → DEC-59 (DM4a stays soft; R01 scored by DM4a's clean band, §4 RR5) | G2b, Wed 2 Dec |
| 5 | Per-gate acceptance results, with the number of violating clips per gate | 06 §9.2 | Rater session 1 (agents first) | `artifacts/stage3/raters/session1-*` | Thu 10 Dec |
| 6 | Replay and held-out jitter, in-loop seed policy | 06 §2, §7 | E1 (S3-B18) | Replay configs | W5 |
| 7 | Task hashes: Track G (post-hardening if run), Track R, prevalence arm; lintability labels after the defect-blind diff; held-out classes D11 and D12; block-order file | 05 §8 | RA and RB (agents first, S3-B39); E2 diff; operator signs the GoalSpecs | Task-set hashes | Fri 4 Dec (yard Track R) |
| 8 | `ConditionConfig` per cell, including the exact S\*-struct harness; caps, wall and timeout rule; stop and selection rules and `Q_det`; S\* variant and masking policy; design size with its evidence (OD-14) | 06 §2, §3; 07 §6.3 | E1 (S3-B14 to S3-B16); operator signs OD-14 | Cell configs | Thu 10 Dec |
| 9 | `models.lock` for stage 3 (model, served version, effort, output caps, locked prices; the 256k single-agent cap, DEC-32; Claude Haiku 5.5 for every role, DEC-43, which supersedes DEC-38's no-Anthropic rule) | 06 §8.1 | E1 (S3-B04, S3-B19, S3-B47) | Stage 3 models lock | W5 |
| 10 | Study 1 build tag; template, catalogue, snapshot and profile hashes; hardware and OS profile, including the Mon 4 Jan maintenance window | 06 §8.1; 07 §5.1 | E1 (S3-B21) + E2 (S3-B32) + ops | Signed tag | Fri 11 Dec |
| 11 | Lint suite and L-sim (offline study O7) | 06 §10 | E2 (S3-B36; written by an agent lane on E2's behalf) | Suite hash in `config/lint_suite_v1.lock.json` (`src/scenelab/eval_v2/lint.py`, `lsim.py`; frozen 22 Oct, before any fixture was opened) | Thu 10 Dec |
| 12 | FM and MAST codebook | 06 §12 | Manager draft ([`fm_mast_codebook.md`](fm_mast_codebook.md)); paper lane checks the MAST definitions | Codebook hash | W6 |
| 13 | Rater protocol, blinding rule | 06 §9 | [`agent_raters.md`](agent_raters.md) and the session instructions | Protocol hash | W6 |
| 14 | Run handling, deviation policy, fallbacks, size and cut ladders, kill criteria, minimum publishable result, extension order, burn-in boundary | 06 §8.2, §8.4; 07 §9, §10 | E1; operator signs | Prereg text | W6 Thu |

## 2. Leakage audit (all six must pass)

| # | Check | Owner | Backlog |
|---|---|---|---|
| L1 | L-gate: binary scan of every role prompt, few-shot block, motif default, exemplar, tool description and the S\* and S\*-struct system prompts against per-family defect and threshold constants (`scenelab lgate --v2`, `reports/lgate_v2.json`, `config/lgate_v2.json`) | Ops lane | S3-B02 (v1), S3-B17 (v2) |
| L2 | Differential canary (≥ 20 defective and clean spec pairs per role; fails if the study prompt raises accuracy by ≥ 10 pp): `scenelab.eval.canary`, `scripts/canary_v2.py` (27 library pairs, 5 out-of-library); the frozen run is on the frozen prompts | E1 | S3-B17 |
| L3 | Rubric-to-defect-class audit table, published with Prereg-1 ([draft](rubric_defect_audit.md), agent-prepared 21 Oct for the operator's review) | E1 | S3-B17 |
| L4 | Held-out classes D11 and D12 absent from dev and burn-in runs, prompts and rubrics | E1 + E2 | S3-B17, S3-B33 |
| L5 | Defect-blind Track R GoalSpecs reviewed by RB; E2's diff against the defect list; affected lintability labels re-derived | RB (agent first) + E2 | S3-B39 |
| L6 | "A sees nothing extra" regression test | E1 | S3-B16 |

## 3. Signatures and publication

| Step | Who | When |
|---|---|---|
| OD-14 design size, C1 status, S\* variant and masking, final caps | Operator | Thu 10 Dec |
| OD-15 sign Prereg-1 | Operator | Fri 11 Dec |
| OSF registration and anonymised deposit | Operator, from the E1 package | Fri 11 Dec |
| Signed Study 1 build tag pushed | E1, with the operator | Fri 11 Dec |

No confirmatory run starts before the registration is public (G3-slip rule, 07 §4.4).

## 4. Design judgments in the outcome code (item 3), for the operator to see before the freeze

The manager decided these on 23 Oct 2026, on lane A's proposal, where 06's text leaves the reading open
(`src/scenelab/eval_v2/analyze.py`, `eval_v2/design.py`). Prereg-1 freezes them with `analyze_stage3()`'s hash
unless the operator changes them.

- **The design size is a required argument** of `analyze_stage3()` (no default). It fixes which Track G cells
  carry DVC-heldout (06 §2.3): MA, MA-static, S\*-struct and S\* at S-plus and S-full; MA, MA-static and
  S\*-struct at S-mid, S-lean, S-min and S-min/FB5. A final record of a carrying cell must have it.
- **Study 2's organisations carry no DVC-heldout.** 06 defines it for "the selected candidate of each Track G cell"
  of Study 1.
- **First-pass k/n** (06 §4.3) is run-level: runs with at least one valid round-0 root over started runs, as
  stage 2's `first_pass_run_rate`. The root-level rate is reported beside it. Valid means every hard gate of the
  root's seed-0 in-loop report passed. Track R reports n/a: its round-0 root is the shared seeded defect.
- **The static–dynamic gap** (06 §4.3) is judged on the DVC replays 11, 22 and 33:
  - static means every hard `static` and `obligation_t0` gate passes on all three;
  - dynamic means some hard `dynamic` or `obligation_dynamic` gate fails on at least one.

  *Alternative reading, not chosen:* the static gates judged on the seed-0 in-loop report, the t = 0 evidence the
  cell saw. The gap is claimed only if its 95% Wilson lower bound is at least 0.10.
- **Table 1's column groups per family and track** take a block's family from the specs its runs stored, or from
  the task set's families for a block on which no run stored a spec (every root refused before execution).

- **Resolved findings** (the manager, 23 Oct; `contracts/v2/ledger.resolved`, `artifacts/stale-findings-r1/`): a blocking
  finding whose gate passes on the parent's report, as the cell sees it, is resolved for that parent. Like a stale finding,
  it leaves the live findings that feed evolution in every MA-family cell, Bx3, S\*-struct's roles and Study 2's debug
  children.
  - **Per parent:** it stays live for a parent where the gate fails, and the ledger and the record keep every finding.
  - **Shown:** the critic bundle marks resolved findings beside the stale ones.
  - **Recorded:** the run record carries the derived marker `resolved_findings`, which recompute checks.
  - **Neglect (H-N)** does not count a resolved finding.
  - **Unaffected:** advisory findings, findings naming no gate, and gates the cell does not see or that were not
    evaluated. MA-static does not resolve a dynamic finding; MA-verdict, which sees dynamic verdicts, does.
  - **Grounds:** a refine child is defined by its parent having no visible failure (03 §9.1), and the gate, not the critic,
    decides pass or fail (03 §6, 05 §10.2). 03 §8.4 itself marks findings stale only by their `depends_on` fragments.
  - **Evidence:** on the logged inputs, all six refine asks that Bx3's chain 1 had refused would have been shown no
    blocking finding.

- **C1's execution-matched sensitivity** (the manager, 23 Oct; `runs_v2/derived.py`, arm `C1-exec-matched`). 06 §3
  says "MA's ledger truncated at MA-static's execution count per block, MA's selection re-applied, post-hoc replays
  only where the selection changes". The readings:
  - **The cut, k:** MA-static's `budget.executions`, every in-loop job of the block's MA-static run, build failures
    included and replays excluded. MA keeps its candidates with execution index below k.
  - **One-sided:** where MA-static executed at least as many times as MA, MA is not truncated and keeps its own
    selection. The sensitivity reports how many blocks this is.
  - **MA's selection re-applied:** BTL refit on the ranker's recorded verdicts between two kept visible-valid
    candidates, whenever each was asked. A comparison of two kept candidates rests only on their own evidence, so a
    later-asked one is still MA's selection applied to the truncated ledger. With no verdict among them, their
    highest `Q_det`; with none visible-valid, the highest `Q_det` among the kept candidates. The run record now
    stores every verdict (`judgements`: the pair, the winner, the executions completed when it was asked, and its
    ranking call), and recompute refits every recorded ranking from them.
  - **Records written before the verdicts were stored** use the latest recorded ranking, restricted to the kept
    visible-valid candidates. This is an approximation, because a recorded order is BTL fitted over every
    candidate ranked then. The record's selection rule says which was used.
  - **Replays:** an unchanged selection reuses MA's own DVC replays and runs no job. A changed one is replayed on
    11, 22 and 33 only, which matches 06 §2.2's 1.5 jobs per block; no DVC-heldout. The campaign keeps 3 jobs as its
    projection's upper bound, and the ledger records the jobs actually run.
  - **Reported:** beside C1 as a sensitivity (Supp. 5), by C1's estimator (paired difference, Newcombe interval).
    The sign-test p-value is descriptive, with no Holm adjustment and no reading. A Track G block with MA and
    MA-static but no matched record is an error, as a block without a run is for C1.

- **The prevalence arm** (the manager, 23 Oct; `eval_v2/analyze.py`, `RunRecordV2.arm`). 06 §2.1 says "16 prompts
  written by RB without the hazard template | One MA-static root, one execution, 3 replays | Reported beside H-E", and
  06 §4.3 lists a "prevalence-arm gap rate". The readings:
  - **The marker is in the record:** `arm: "prevalence"`, set by the campaign's prevalence runner. Recompute checks the
    arm's shape: MA-static on Track G, one root executed at most once, no later round, ranking, verdict or finding, and
    the arm's selection rule and stop reason. A record with that rule or stop reason but no marker is refused.
  - **Kept out of Study 1:** prevalence records are checked like every record, then excluded from blocks, the
    contrasts, Table 1's cell rows, the sensitivities and the run metrics. They need the DVC replays only, never
    DVC-heldout.
  - **The rate:** the static–dynamic gap's flag (06 §4.3) on each prompt's one root, judged on the DVC replays 11, 22
    and 33 as Table 1's gap is. Its denominator is the roots with all three replays. It is reported as k/n with a
    Wilson 95% interval and no claim rule, since it is an estimate. Beside it go the prompts started, those with no
    root executed, those without three replays, and the roots static-valid on replay.
  - **Where it appears:** a `prevalence_arm` section, pooled and per family, with each prompt's flag. Table 1's gap
    column carries the pooled rate in MA-static's row and the family rate in MA-static's family/G groups. Every other
    row says "see MA-static's row".
  - **Count:** the arm is checked against 06's 16 prompts (8 per family) and reported, not refused. A prompt run
    twice is refused.
  - **Re-proposal of a root refused at plan time** (the manager's ruling, 23 Oct, after burn-in smoke 3, whose one
    prevalence root failed the pre-check and left the prompt with no root executed; lane C,
    `runs_v2/campaign_runners.prevalence_runner`, `PREVALENCE_ROOT_PROPOSALS`, `RunRecordV2.root_proposals`):
    - **What it does:** a root the validator or the pre-check rejects is proposed again, up to 3 proposals in all.
      Each re-proposal is shown every rejection so far (`refused_proposals`: the rejection's code, step, message and
      field errors), which is plan-time feedback, never motion-time. The one execution follows the first root that
      passes. A reply that holds no scene is a rejection too, within the same 3 proposals (`SPEC_INVALID` at step 3,
      its parse error shown to the next proposal as a validator code is; the manager, 23 Oct: otherwise a formatting
      slip costs the arm a prompt). The call cap ends the proposals at once. If all 3 are rejected, the prompt counts
      as started with no root executed, as before.
    - **Why:** the arm estimates the static–dynamic gap among static-valid roots. A plan-time rejection carries no
      motion information, so re-proposing leaves that contrast untouched, and it keeps the arm's n.
    - **The record:** `root_proposals` (1 to 3) beside the rejected proposals in `rejections`. Recompute checks at most
      3 proposals; with an accepted root, rejections = proposals − 1 and the root is the run's first and only
      execution; without one, rejections = proposals. A record written before has none and is not checked.
  - **Reading:** `load_records` reads only `run_record.json`, so a campaign's `runs/` loads as it is, with sidecars
    and job files beside the records.

- **Burn-in to C1 status and design size** (the manager, 23 Oct; `eval_v2/ladder.py`, `eval_v2/estimands.py`,
  `eval_v2/burnin.py`, `scripts/prereg1_burnin.py`). The design history's `ladder_v2.py` and `matrix_v2.py` (spine v2
  S10.4, printed inline, never repository files) are ported, and they reproduce 06 §2.3's demand table, 06 §2.4's worked
  cases and 07 §4.4's slip table. The readings:
  - **Only the job time is measured:** the pooled p50 of the burn-in's in-loop jobs (each completed run attempt's
    `job_seconds[:executions]`; precompute, derived and replay jobs excluded). The spine's other constants stay frozen:
    50 s per call, 55 s per S\*-family turn, 15 s per job, Track R × 0.75, and the per-cell job and slot counts. The
    measured call and turn medians are printed beside them and not used.
  - **u** is the union of the worker log's START-to-END intervals (every lane's jobs) inside the saturated window. The
    operators' excluded empty-queue time is taken out of both the busy and the window hours.
  - **The size subcommand is outcome-blind by construction.** It reads the burn-in ledger, the runs' call logs and the
    worker log, and never a run record (a test fails if it opens one).
  - **s** counts the executed round-0 roots: a refused root has no seed-0 episode, and an unbuilt root is not
    static-valid. Static means hard `static` and `obligation_t0` gates; dynamic means hard `dynamic` and
    `obligation_dynamic` gates.
  - **r as written is primary:** MA runs with any dynamically failing round-0 root. The gap-conditioned r (a root that is
    static-valid and dynamically failing) is reported beside it. **OP confirms the s, g, r and p01 definitions at
    OD-14** (06 §5.2).
  - **Power:** C1 at the projected Δ1 and at the Δ1 band from s's, g's and r's Wilson bounds. C2 on the grid {0.10,
    0.15, 0.20, 0.25}. Both are computed at the measured p01 (each contrast's own) and at {0.05, 0.10, 0.15}, by exact
    Holm, which treats the two tests as independent. C2 alone at 0.05 is given for a demoted C1. `stats.power_holm`
    takes an optional per-contrast p01, and its default is unchanged.

- **The other preregistered sensitivities** (the manager, 23 Oct; `eval_v2/analyze.py`,
  `eval_v2/threshold_sensitivity.py`, `scripts/stage3_threshold_sensitivity.py`; 06 §6.3). Each is reported under
  `sensitivities`, by C1's or C2's estimator, with descriptive p-values (no Holm, no reading).
  - **Cap-bound exclusion:** a run is cap-bound when a *resource* cap bound it (worker-seconds, wall, dollars, calls,
    turns). The 8 in-loop executions are the designed search horizon, and 03 §9.2 lists them apart from "any cap". The
    any-cap reading, executions included, is reported beside it. Each contrast drops the blocks where MA or its
    comparator is cap-bound, and the dropped blocks are listed.
  - **Thinking-token-matched C2:** both cells' anytime curves are read at T_b, the smaller of the two runs' totals on
    a block. The axis is output tokens, thinking included, because the provider reports no separate reasoning count;
    calls of unknown usage count 0 and are counted. The measure is the best-so-far candidate's in-loop visible
    validity for both cells, like with like (06 §10's label for a pick that was never replayed). The same measure at
    full budget is reported beside it. Run records now stamp each in-loop execution with the calls before it
    (`calls_before`).
  - **Thresholds varied:** every Study 1 run's DVC replays are re-verified from the stored evidence (no Unity)
    with the registry's thresholds overridden: all at ×0.5, all at ×1.5, the three 0.01 m penetration gates at
    0.005 m and at 0.02 m, and DM1a's presence at 0.5 and at 0.7. Only the `threshold` column varies; gate params,
    obligation tolerances and GoalSpec arrival deadlines stay. Re-verifying without an override must first reproduce
    every stored replay report exactly, or nothing is reported. While DM1a is unpromoted (soft), its variants cannot
    change DVC. **Which shadow band applies is for OP to confirm.** `verify_episode(thresholds=...)` and the
    executor's re-verify default to None, which leaves the study's verification byte-identical (tested).

- **H-E's estimands, reported before C1** (the manager, 23 Oct; `eval_v2/analyze.py`'s `h_e_estimands`, placed
  before `confirmatory`; 06 §4.3). The section holds the static–dynamic gap among MA-static's Track G winners, with
  its claim rule, and **MA's repair rate of dynamic failures**. The repair rate is 06 §5.2's r ("Share of MA runs with ≥
  1 dynamically failing round-0 root whose selected candidate is DVC-valid on replay"), computed by the same function
  as burn-in's r. It covers Study 1's Track G MA runs only: on Track R, MA's round-0 root is the shared seeded root. It
  is reported pooled and per family, with the gap-conditioned r (only runs whose root is static-valid and dynamically
  failing) beside it. The section also points to the prevalence-arm rate. OP confirms r's definition at OD-14.

- **Study 1's secondary estimates** (the manager, 23 Oct; `eval_v2/secondary.py`, the `secondary` section of
  `analyze_stage3()`; 06 §4.3, §5.5; 01's hypothesis rows). Every number is an estimate with a Wilson or Newcombe 95%
  interval and **no p-value** (06 §5.5).
  - **H-W:** the paired DVC difference S\*-struct minus S\* over the blocks both ran, pooled and by track.
  - **Denied repeats (FM9):** each run's `REPEAT` rejections. Per cell: the mean per run and the share of runs with at
    least one.
  - **`t_first`:** the earliest `t_first_s` of a failing hard dynamic gate or dynamic obligation. It is reported on the
    selected candidate's DVC replays (each run's earliest of the three) and on the round-0 roots' seed-0 in-loop
    reports, so refinement's shift can be read: median, and the share with a dynamic failure.
  - **IDR:** `verify_v2.idr` on each run's selected candidate against its root. It reads the record's
    `protected_ids`, which every result producer fills from the GoalSpec; a record without them is counted, not
    estimated. Reported per cell and track.
  - **H-S (Track R):** the final paired difference MA minus B×3 on DVC (Track R repair once its control bands
    exist). Beside it, anytime curves at k = 1 to 8 executions: best-so-far in-loop visible validity within the first k
    executions, the shared root included, with k-coverage and the paired difference among runs that reached k. Then
    B×k for k = 1 to 3 chains: the best representative of chains 1..k, read in-loop (06 §10), with B(k = 1)'s derived
    DVC beside k = 1.
  - **Conformance mismatches (FM11):** each child records its patch's `declared_events` (from the validated
    patch) and, for the MA family, its evolution's `predicted_gate`. MA's roles keep the last draft's prediction, and
    the scheduler stamps it, so ScenePatch and the tool descriptions are unchanged. Per cell, two shares are reported:
    children whose declared events differ from the DiffEngine's events recomputed from the parent's and child's specs
    (undeclared and overdeclared counted); and children whose predicted gate does not pass on their seed-0 in-loop
    report. A gate the report lacks counts as a miss; a `vision` prediction is counted apart. Cells that state no
    prediction report it as not applicable.
  - **H-R:** a step is an executed child. Its regressions are the hard gates that pass on its parent's seed-0
    in-loop report and fail on its own, and its depth is its generation from its root. Per cell and depth: steps,
    regressions, regressions per step, and the share of steps with one. For S\* and S\*-struct, a step counts as masked
    when a masking event hid its parent's evidence (an entry of the parent's candidate id) at a turn no later than the
    child's `calls_before`; it is unknown without a masking log. Run records now keep the single-context cells' masking
    events (`masking_events`; the campaign's single-context runner passes them).
  - **H-N, gate-based (primary, cell-uniform):**
    - **Eligible failure:** a failing hard gate the cell sees (`visible_report`), with pointer hints, on a candidate
      executed before the run's last cycle. A cycle is a round; S\* has no rounds, so for S\* it is an execution.
      The failure must not be resolved: its gate passes on none of the candidate's later-executed descendants.
    - **Neglected:** no candidate after it in the record changed a pointer equal to, under or containing one of its
      hints. The changed pointers are the DiffEngine's changed pointers of that candidate's own patch, recomputed
      from the parent's and child's specs. A match is a segment prefix in either direction (`blame.attribution_correct`):
      `/objects/cart_01/nav` matches `/objects/cart_01/nav/role`, but `/objects/cart_0` does not match
      `/objects/cart_01`.
    - **Reported:** per cell, the share of eligible failures neglected and the share of runs ending with one. For the
      single-context cells it is split by whether the failing candidate's evidence was masked. The ledger-based
      neglect stays beside it for the MA family.
  - **H-C:** on the easy Track G blocks, the cost ratios MA / S\*-struct are reported as the median of per-block
    ratios and as pooled sum / sum. Costs are tokens (in + out, from the call log) and in-loop worker-minutes. The
    paired MA minus S\*-struct DVC difference is reported beside them. The reading is a coordination tax when a pooled
    ratio is at least 2 and that difference's 95% interval reaches 0 or below (01).
  - **H-K:** MA minus S\*-struct in the strata above and below the moderator's threshold (exploratory, 06 §6.3).
  - **The easy-block rule and H-K's moderator: PROPOSED, operator decision at G3 (gap 6).** They are rule constants
    in `eval_v2/task_features.py`; if the operator changes them, only the constants move.
    `scripts/task_features.py` computes the features from each frozen Track G GoalSpec before any run. Prereg-1 hashes
    the output with the task set, and the rule's own hash is in it.
    - **Easy block:** at least 3 of 4 axes in the lowest bin:
      - movers ≤ 1 (the distinct OB-MOVE subject ids);
      - objects ≤ 13 (required entities of collection `objects`);
      - no shadow requirement (no OB-SHADOW obligation and no `shadow_visible` dynamic requirement);
      - no curb or ramp (no required feature whose id starts with `curb` or `ramp`). Thresholds don't count; any
        other feature is listed as unclassified for OP's sign-off.
    - **H-K's moderator:** Track G only. S\*-struct's first candidate is its first in-loop execution (exec_index 0),
      and visible-valid is the record's `eligible` flag. The rate is taken per family × robot stratum. A stratum is
      above when its rate exceeds 0.45; exactly 0.45 counts as below.

- **C2's status under a shortfall** (the manager, 23 Oct; lane A's review, N8; `eval_v2/confirmatory.py`). 07 §9.2:
  C2 is confirmatory at the freeze only if at least 40 complete Study 1 blocks exist, and otherwise "a confirmatory
  C1 is then tested alone at α = 0.05". The readings:
  - **Inputs:** `c2_status` is an input like `c1_status`, signed by OP, with no default.
  - **Testing:** with one test demoted, the survivor is tested alone at 0.05. With both demoted, nothing is tested.
  - **A demoted test** is an estimate with its 95% interval and no other reading. A demoted C2 never reads as
    equivalence, a coordination tax or a claim.
  - **Block counts:** 07 §9.2's minimums (24 Track G blocks for C1, 40 Study 1 blocks for C2) are reported beside the
    statuses (`status_thresholds`), not applied.

- **The family-2 gate** (the manager, 23 Oct; `eval_v2/confirmatory.py`). Both flags have no default, and the
  analysis records them (`family2_gate`):
  - `open_family2_on_c2_alone`;
  - `open_family2_on_c1_alone`, new, for the C2-demoted case.

  **Sources:**
  - 06 §5.4: "tested by Holm at α = 0.05 only if every confirmatory hypothesis has been rejected … After a C1
    demotion, Prereg-1 states whether the gate opens on C2 alone (recommended; familywise error stays controlled;
    design judgment)".
  - 07 §9.2: "The family-2 gate follows 06 §5.4".

  **The code** reads "rejected" as *confirmed*:
  - C1 rejects with MA ahead and the manipulation check passed;
  - C2 rejects with MA ahead and the same sign in both tracks.

  **PROPOSED, operator decision at Prereg-1:**
  - "Rejected" in 06 §5.4 means confirmed as above. A rejection that the readings table does not read as a
    confirmation cannot open a gate: MA-static ahead, a failed check, or tracks that disagree.
  - After a C1 demotion, the gate opens on C2's confirmation alone (06's recommendation).
  - After a C2 demotion under 07 §9.2, it opens on C1's confirmation alone. No document states this case. The
    reason is 06's: a single confirmatory test at the full α, gating a second family tested at α only if it is
    confirmed, keeps the familywise error at α (serial gatekeeping).

- **PC-R** (the manager, 23 Oct; lane A's review, D3 and N7; `confirmatory.positive_control`; 01's PC-R row:
  "MA vs MA-static; Track R LINT and EMERGENT tasks, VIS-0 tasks as negative controls | Track R repair | MA >
  MA-static on LINT and EMERGENT; ≈ on VIS-0").
  - **The decision (design judgment, lane A):** PC-R is positive when the exact two-sided sign test of MA vs MA-static
    on the LINT (geom and spec) and EMERGENT Track R blocks, pooled, rejects at α = 0.05 with MA ahead. Otherwise it
    fails, whether by no difference or by MA-static ahead.
  - **Outside both families:** it is a harness check, not a claim (06 §5.5). It takes no Holm step and no share of
    the confirmatory α, which is the 06 family structure.
  - **Four blocks or fewer:** with four or fewer LINT and EMERGENT blocks, PC-R is undecided and reads as "not run".
  - **VIS-0:** the two VIS-0 blocks are descriptive (06 §6.1). A VIS-0 block where the cells disagree is listed for
    the investigation 01 asks for, and it does not change the decision.
  - **Each class:** k/n per cell and the sign count at 5–7 blocks; descriptive at four or fewer.
  - **Computed, not entered:** `analyze_stage3()` computes PC-R. The `--pcr` flag is gone. A campaign with no MA-static
    run on Track R reports PC-R not run.
  - **Its outcome** is Track R repair when the control bands are given, else DVC, and it says which.

- **DVC-heldout, DVC-all and Track R repair as contrasts** (the manager, 23 Oct; lane A's review, N4–N6;
  `eval_v2/variants.py`).
  - **DVC-heldout:** C1, and C2's Track G part (DVC-heldout is a Track G outcome), by their estimators with
    descriptive p-values, overall and by component.
    - **A component is a set of held-out seeds, not a gate** (design judgment). 06 §4.2 says the variant shows
      "which 'defects' are specific to one controller", and only seed 66 swaps the controller. The components are
      `runs_v2.replay.dvc_heldout`'s:
      - overall (44, 55 and 66);
      - jitter only (44 and 55);
      - the controller swap (66, which also swaps the camera when DM1a is promoted).
    - A block valid on 44 and 55 but not on 66 fails only under the other controller.
    - No per-gate breakdown is reported.
    - Each carrying cell's k/n is given per component.
  - **DVC-all:** each run's stored DVC with rater session 1's demoted gates (an input, `demoted_gates`) required to
    pass again on its three DVC replays wherever they appear.
    - It reports C1, C2 and C2 by track, each cell's k/n, and the runs it flips.
    - It lists demoted ids that no report carries, and any demoted gate still hard in the reports.
    - Without the input it reports "not run".
  - **Track R repair:** the run's stored DVC, the detecting metric in its band on all three DVC replays, and the
    protected ids intact.
    - **Bands:** an input until G3 (`control_bands`: per Track R task, its detecting gate, its band or `null` for a
      binary gate, and its defect id).
    - **Intact:** the validator's step-6 locks from the root to the selection. Every protected id is present; a
      protected mover keeps its motion kind and physics role and is not newly navigation-ignored; a protected feature
      keeps its kind. The GoalSpec's feature ranges are not in the record; the validator enforces them on every
      patch.
    - **Reported** per cell, pooled and for D11, D12 and the dev-seen classes.
    - **Feeds** PC-R, H-T, H-S and H-G (05 §9.3). C2 stays on DVC (06 §5.1).
    - **H-G:** B(k = 1)'s derived pick is read the same way, on its own replays and from the Bx3 parent's root, against
      A's repair (`secondary.h_g`, a secondary estimate, 06 §5.5). 06 asks for no DVC reading of H-G, so DVC appears
      only before the bands exist, labelled as such. Table 1's B(k = 1) row keeps its DVC difference from MA (06 §13)
      and no longer carries a difference from A.
    - Without bands, all of them read DVC and say so.

- **Strata, continuous metrics and the paired Bayesian estimate** (the manager, 23 Oct; lane A's review, N1–N3;
  `eval_v2/strata.py`; 06 §6.1, §6.3).
  - **Strata** use 06 §6.1's methods by size:
    - 8 or more blocks: the paired difference with a whole-block bootstrap percentile 90% interval (10,000
      replicates, exploratory) and the sign count;
    - 5–7 blocks: k/n per cell and the sign count;
    - 4 or fewer: descriptive, with each block's pair.

    They cover:
    - C1 by family × robot;
    - C2 by family × track × robot, and on Track R by lintability class;
    - H-T by lintability class (06 §5.3), on Track R repair when the bands are given.

    Each stratum's sign is compared with the pooled one. A block's robot is read from its runs' stored specs, as
    H-K's strata are (Jackal if a spec places a Jackal prefab, else humanoid).
  - **Continuous metrics** (06 §6.1: cost, margins, `t_first`) compare every cell with MA over the blocks both ran.
    - **Tokens:** in + out.
    - **Worker-minutes:** as Table 1 reads them.
    - **US$.**
    - **Margin** (design judgment): the selected candidate's mean normalised soft margin on its three DVC replays,
      read from the full report. Each cell's in-loop `Q_det` sees only its own gates and is not comparable across
      cells.
    - **`t_first`:** over the blocks where both runs have a dynamic violation.

    Each metric gives the median paired difference, Cliff's δ between the cells' values, and the exact Wilcoxon
    signed-rank test (zeros dropped, ties at midranks, exact over the sign flips). All of them are descriptive.
  - **The paired Bayesian estimate** follows 06 §6.1, which fixes the prior: P(Δ > 0) under a Dirichlet(1, 1, 1, 1)
    posterior over the four paired outcomes, from 10,000 seeded draws. It is beside every secondary binary contrast
    (H-W, H-S, H-C, H-K) and the derived rows (H-I, H-G).

- **Power beside a null, and E3's code with behaviour unchanged** (the manager, 23 Oct; lane A's review, N9; gap 7's
  E3).
  - **Power beside a null** (06 §5.3): at S-lean, S-min or S-min/FB5, each confirmatory test that does not reject is
    printed beside its Prereg-1 projected power (`null_power`, with a reading line). The power is the burn-in memo's
    entry for the design's C1 n / C2 n, passed as `power_table` (the script reads `--burnin-memo`). Without it, the
    analysis says the table was not given.
  - **E3's code** (`eval_v2/stats.py`):
    - `newcombe10` is Newcombe's method 10 as published (φ's numerator max(AD − BC − N/2, 0) when AD > BC), tested on
      the published values.
    - The plan's interval is named for what it is, `newcombe_uncorrected_phi`.
    - The `newcombe` alias still points at it, so every output is unchanged.
  - **One switch point:** every contrast, secondary estimate and Table 1 difference takes its interval from
    `confirmatory.paired_interval`, and the output names it (`PAIRED_INTERVAL`, "pending operator bundle item 13").
    Item 13's decision is applied there: E2 or E3 changes those two lines, and E1 alone changes `contrast`'s 90% line.
- **Balance pairs in the Track G order** (RA's proposal in the prompt draft, adopted by the manager on 23 Oct; lane C,
  `runs_v2/campaign.build_order`, `CampaignTask.balance_pair`):
  - **What it does:** each family × robot stratum's ten prompts come in five pairs, one with the shadow requirement and
    one without. The order draws the pairs in a random order with seed 20261004, and each pair's two prompts in a
    random order, so pair k fills super-blocks 2k − 1 and 2k.
  - **Why:** every even prefix is exactly half shadow per stratum, 4 of 8 at S-full (05 §8.2) and 3 of 6 at S-min.
    A plain random order leaves the first 8 with 3, 4 or 5.
  - **Truncation:** a truncated campaign is analysed on the longest prefix of complete super-blocks (06 §7),
    **rounded down to an even number**, so every pair, and so the shadow balance, is whole
    (`campaign.analysable_super_blocks`, reported by `status`). It drops at most one super-block (4 blocks).
  - **Validation:** the order refuses an odd super-block cut, a stratum where only some prompts have pairs, and a pair
    without exactly two prompts. RA's other bins (objects, movers, the chase camera) are moderators, not pair-balanced.
- **The goal compiler's entity index** (the manager, 23 Oct, on the audit lane's proposal; `runs_v2/goal_compiler.py`,
  `prompts/v2/goal_compiler.md`; DEC-48). On Track R the v2 goal compiler sees the clean scene only through an
  allow-list (`ENTITY_INDEX_FIELDS`): entity ids by collection, each object's asset id, each robot's prefab, each
  room's floor polygon (the yard's ground rectangle), and the ids of openings, features, lights, zones and motifs.
  Every other field is dropped: widths, heights, poses, physics, navigation roles, motion, light values and robot
  parameters. A test plants a sentinel value in each and checks that none reaches the compiler.
  - **Grounds:** a defect-blind GoalSpec must name the scene's ids and place its regions in metres, and prose gives
    neither; a geometric or physical field could carry a defect's control value into the GoalSpec. E2's diff
    against the defect list (05 §8.4) is the backstop.
  - *Alternatives, not chosen:* no index (ids mapped by hand afterwards), or the whole scene (leaks every control
    value).
- **Track R's binding after the compile** (the manager, 23 Oct, option (B); `bind_track_r`). The model's side is
  unchanged. Then, in code:
  - **OB-LIGHT:** each light the compiled GoalSpec fixes gets the clean scene's pose by id: the sun's azimuth and
    elevation, another light's position and rotation. Nothing else about lights is bound.
  - **OB-ROBOT:** the start region is a box of half-size 0.5 m round the clean spawn (`START_REGION_HALF_M`). The goal
    region is a box of half-size 0.25 m round the clean goal, DM3's arrival radius read from the registry
    (`GOAL_REGION_HALF_M`). The same rule holds for both robots and both families.
  - **Recorded:** each bound field is listed in the compile record with `bound_from: clean_reference`. RB's README
    says that these fields come from the reference scene, and that RB checks them only for plausibility against the
    prompt.
  - **Acceptance:** the RB package build is refused unless every clean scene is a valid root under its final
    GoalSpec: `validate_root` with the pre-check, `H.required_entities`, and the static OB-ROBOT and OB-LIGHT checks.
    All 11 apartment slots pass, and so do the 4 validation compiles.
  - **Grounds:** without the binding, the clean controls failed their own tasks in 11 of 11. The guessed sun was
    15–27° off against OB-LIGHT's 2° tolerance, and the regions missed the spawn or the goal in 7. A defect-blind
    compile cannot know a pose or a metre region; the clean scene does. No Track R library defect writes a light's
    pose, the sun's direction, a spawn or a goal (only calibration fixture CAL3 moves a spawn, and it has no
    GoalSpec review).
  - **Conventions given to the compiler:**
    - a carried load is the robot's payload, not an entity;
    - a light is never a protected id (the compile check refuses one);
    - an object the route must pass close to is at the relation convention table's close-pass distance,
      `CLOSE_PASS_M`: 0.68 m for the Jackal and 0.675 m for the humanoid (NavMesh clearance plus 0.25 m), **decided by
      DEC-58** (bundle item 19, 26 Oct); the humanoid's value follows r_h at G1b;
    - an outdoor Jackal trip is at most 20 m.
  - **The D3 pin:** `light_fixed` on the sun pins the control value (`attach_to: world`) of R09 and dev-D3. Under
    05 §8.4, R09's label was re-derived. It is **LINT-spec, before and after.** The seeded root still passes the
    shared t = 0 pre-check and `validate_root` under the final GoalSpec. The static OB-LIGHT check does not read
    `attach_to`. The lint suite's `LS.light_on_moving_body` is an error with or without the GoalSpec. So it is not
    VIS-0, and §8.3's lintability stratum and H-T are unchanged.

- **RB's review of the apartment GoalSpecs** (the manager, 23 Oct; RB's verdicts at `rb/track-r-review-apartment`
  c6eae2e). Three compiler rules followed from it, and one rule for E2's clean prompts:
  - **Every place the prompt names is required**: each room, area, doorway, opening and window, even one named in
    passing. A deterministic post-check (`named_unrequired`) lists any the compile misses; it lists and never
    refuses.
  - **The minimal faithful reading:** a shadow requirement covers the subjects whose shadows the prompt names (the
    robot alone when it names none); the sun is fixed only when the prompt gives daylight; the robot's load is never an
    entity.
  - **OB-PROX's distance is never the model's.** It is 0 for a crossed feature and the conventions' value for an
    object the route passes; any other distance is refused. The value is DEC-58's (item 19, decided 26 Oct); only
    the humanoid's still follows r_h at G1b, so each compile record lists where that one is used (`placeholders`).
  - **Clean prompts name only movers that meet the route.** OB-MOVE requires a mover's swept box to come within the
    robot corridor, so a clean prompt that names a mover far from the route makes its own clean control fail its
    task. `scripts/stage3_clean_task_check.py` checks OB-MOVE and OB-PROX along the spec route (L-sim) and on recorded
    clean episodes. Six apartment prompts were changed on its evidence; R01's close pass waits for item 8.
  - *Not done:* widening an asset list to catalogue synonyms (RB's optional armchair point). The catalogue has no
    category or tag to write the rule from.
  - **Acceptance in motion** (the manager, 23 Oct): the RB package build also refuses a clean scene that does not do
    its own task in motion: a bound region not wholly in a room, an OB-MOVE or OB-PROX subject out of reach along the
    spec route, or an obligation failing on a recorded clean episode (`motion_problems`). A slot's `pending_in_motion`
    can waive a named obligation for a known open item; the waiver is recorded on E2's side (R01's close pass, items 8
    and 19, both now decided: DEC-51, DEC-58).
  - **Relation bounds from the relation convention table** (the manager, 23 Oct, option (a); lane A's
    `contracts/v2/relation_conventions.py`; **adopted as derived by DEC-58**, item 19, 26 Oct):
    - the reply names each relation's own words in the prompt (`relation_wordings`), and the system classifies them
      with the table and sets the bound;
    - a wording outside the table, or under its `not_relations` (rows, pairs, opposite, across, past, walls, windows,
      corners), a kind the wording does not give, or a bound the reply chose is refused;
    - a `near` with a robot subject takes at least the robot floor (0.30 m);
    - OB-PROX's close-pass distance is the same table's `CLOSE_PASS_M`, the single source of that number.
  - **Two more compiler rules** (the manager, 23 Oct, from the Track G diff): every light the prompt places at a
    stated place or aim is required and fixed by OB-LIGHT; a close pass is one OB-PROX over exactly the objects named,
    with `min_count` their number. Both are refused otherwise.

- **Per-prefab speed caps** (the manager, 23 Oct, DEC-51's option (a); `contracts/v2/scene.py`). Flagged for the
  operator under item 16: it changes every cell's action space for the humanoid.
  - The schema's `max_speed_m_s` bound is now the fastest prefab's cap, and each prefab's cap is in
    `SPEED_CAP_OF_PREFAB`: the Jackal 1.0 m/s (its follower, as before), the humanoid 6.0 m/s. A spec above its prefab's
    cap is SPEC_INVALID (`speed_above_controller_cap`), as before.
  - **The humanoid's cap:** `HumanoidDriver` drives at the spec's speed with no clamp, and A02's blend tree ("Idle Walk Run
    Blend", the T8 record) has its walk clip at 2.0 m/s and its run clip at 6.0 m/s. So the cap is the run clip's
    threshold, where no clip matches a faster speed. A test keeps it equal to the T8 record. A02 has no sprint
    constant in the template's C#, and adding one would have changed the template hash.
  - **Grounds:** the plan's RR5 (05 §9.5) and the frozen lint's speed-versus-clip rule (above `walk_clip_m_s` = 2.0)
    both assume a humanoid can be specced in the run-blend range. Only the schema's blanket `le=2.0` forbade it, so that
    lint rule could never fire.
  - **Unchanged:** `lint_suite_v1`'s hash (L-sim keeps no humanoid cap and simulates the spec's speed, as Unity does).
    Its drift check warns on `contracts/v2/scene.py`, which had already changed since the 22 Oct freeze, as had seven
    other dependency files and the capture rule.
- **RR5** (DEC-51; `fixtures/v2/apartment_v1/defects/apt-rr5`, variant `humanoid_pass`):
  - **The scene:** the humanoid variant, with the armchair 0.4504 m from the walker's living-room run (r_h + 0.05 m,
    with r_h = A02's measured walk envelope 0.3504 m + 0.05 m, 05 §5.2; the template's NavMesh radius is the 0.45 m
    placeholder until G1b).
  - **The defect:** `max_speed_m_s` 4.0 against the walk clip's 2.0. 4.0 is the midpoint of A02's run blend, 2 m/s
    inside it on either side, fixed by that rule before any run.
  - **The library:** its own entry, since no library entry has its mechanism (D8's blend-pinned speed is Unity-side). Its
    control is written as the reference's own speed, because the number 2.0 is the frozen lint's template value and must
    not be a library value.
  - **The lint:** it flags the seeded root as `LS.speed_above_walk_clip`, a LINT-spec rule at severity "warning". The
    preregistered "caught" reading (any error) does not count a warning.
  - **Its Track R scoring (bundle item 21, decided 26 Oct: DEC-59).** DM4a stays soft, and R01 counts as repaired
    only when DM4a (`H.dyn_foot_skating`) is back inside its clean band on all three DVC replays (06 §4.2 as written).
    So PC-R, H-T and H-S score R01, no gate changes, and in C2 (on DVC) R01 carries no signal.
    - **The band must be numeric.** DM4a's soft limit (0.10) lies below the clean humanoid controls (0.19 to 0.23,
      `artifacts/dm4a-humanoid-controls-r1/`), so its pass flag would never call a clean repair repaired.
      `eval_v2.variants` refuses an RR5 band entry that names another gate or gives no band. The library still lists
      RR5's metric as DM2b, so the band builder must name DM4a.

## 5. Design judgments in the Track R baselines A and Bx3, for the operator to see before the freeze

The manager decided these on 23 Oct 2026, on the audit lane's plan, where 01, 03 and 06 leave the reading open
(`src/scenelab/runs_v2/baselines.py`, `runs_v2/chains.py`, `runs_v2/track_r.py`; contract §18). Prereg-1 freezes them
with the build tag unless the operator changes them.

- **A on Track R** is UniGen's debugging stage only: the shared seeded root and the builder carry UniGen's planning,
  generation and automation. Evolution-only steps on MA's evolution prompt, shown the failed gates' names, the compile
  and import errors and A's own earlier attempts in place of findings; no critic, no new prompt.
- **A Bx3 chain stops** by 03 §9.2's rule read per chain (a visible-valid candidate and no higher `Q_det` in the last
  step), at its 3/3/2 execution cap, its call share or any cap; **A stops** at its first visible-valid candidate.
- **The two-debug-descendants-per-root rule** (03 §9.1) does not bind A's or Bx3's chains.
- **Bx3's chains run serially** (1, 2, 3) with call shares 6, 6 and 4 plus 2 spare, first come, so a cap truncates only
  later chains and chain 1 (B(k = 1)) is never cut. Each chain's spend is recorded.
- **A refused proposal** costs its call, not an execution; the chain re-asks with the refusal shown while its share lasts.
- **A chain's representative** is its best candidate by visible gates, then `Q_det`, ties to the earlier, the seeded root
  if it executed nothing; Bx3 takes the best representative (06 §3).
- **B(k = 1)'s replays** come from lane A's derived arm when chain 1's representative differs from Bx3's selection.
- **Bx3 sees no frame** (S3-B16's filter): values and verdicts in full, no frame of any stream (01: "no vision"; 04's
  evidence table).

## 6. Design judgments in the campaign harness, for the operator to see before the freeze

**The campaign harness** (`scenelab campaign-v2`; the manager decided these on 23 Oct, on lane C's proposal; the
contract is [`campaign_v2.md`](campaign_v2.md)). Prereg-1 freezes them unless the operator changes them:

- (a) a separate `campaign-v2` command; stage 2's `scenelab benchmark` is unchanged.
- (b) the ledger is operational only; outcomes live only in the run records, read by `analyze_stage3()` after the
  unblinding flag.
- (c) one slot = one run plus its replays; derived arms in their own slots after the parent block; Track R's shared
  root as a block slot; one slot per daemon chunk.
- (d) the daemon holds the worker lock per slot (`SCENELAB_WORKER_LOCK_HELD`); the executor refuses a held-lock mode
  without it.
- **(e) the infrastructure policy, preregistered:**
  - reasons `unity_crash`, `suite_timeout`, `worker_fault`, `display_unavailable`, `provider_outage`,
    `harness_defect`;
  - at most 2 automatic re-runs; the third failure is ATTENTION;
  - a run that ends by a cap, with failing gates or with nothing built is complete and never re-run;
  - `infra_policy_sha256` = `277cf33444e425110c76fef5a2469fdd836f16f208dd3392489d176c585c33e7` (since 23 Oct, rule (r) and the build watchdog; was `141e2501…`, before that `9c052dcf…`).
- (f) a pre-slot spend check (at least a run's US$10 left this month); any monthly-guard refusal is ATTENTION.
- (g) Study 2 interleaved 1:1 by the ledger's worker-seconds, Study 1 on a tie (06 names no mechanism).
- (h) Study 1 runs only from the Prereg-1 tag on a clean tree, checked every chunk.
- (i) a size change is downward only, by the capacity rule.
- (j) a served-model change is ATTENTION (DEC-41).
- (k) raw evidence on `/data`; ATTENTION below 50 GB free; burn-in's timing report projects the campaign's disk need.
- (l) every candidate's job directory is kept.

**Decided since, by the manager on 23 Oct** (on lane C's reports; Prereg-1 freezes them too):

- (m) **the job timeout** (06 §3, burn-in p99 × 1.15) is enforced per job, its launches summed (each replay seed a job
  of its own); a job over it is the candidate's outcome, an unbuilt report whose compile error starts `job_timeout`,
  counted against the cell's executions and worker-seconds, unless infrastructure is evident in the same job (a Unity
  crash before the timeout, the display unavailable); the suite's per-launch timeout stays a backstop; a suite call
  past its jobs' timeouts plus 300 s is `suite_timeout`; burn-in enforces none.
- (n) a campaign task without its frozen prompt is a schedule error (exit 2); only burn-in falls back to the dev
  runs' default prompt for a Track R task without one.
- (o) **vision:** the MA family runs its vision critic, in the campaign and in burn-in; **S\*-struct's critique reads
  frames as MA's vision critic does** (03 §6.2: the cells differ in context separation, not in information); S\* sees
  frames through its `view_frames` tool; A and B×3 have none.
- (p) **the prevalence arm's records** are MA-static Track G records of their `P` tasks, one root (up to 3 proposals
  when the validator or the pre-check rejects one; §4, the prevalence arm), one execution, three replays, marked in the record by `PREVALENCE_SELECTION_RULE` and `PREVALENCE_STOP_REASON`
  (`contracts.v2.campaign`), by the sidecar's `arm` and by the ledger's slot kind; analysis keeps them out of
  MA-static's Table 1 runs and computes the prevalence-arm rate from them.
- (q) the ledger's accounting (burn-in smoke, 23 Oct): a replay seed's job is its shared staging, build and EditMode
  plus its own PlayMode (the quantity the job timeout applies to); worker-seconds count each replay call once and
  whole; the timing's walls are the records' in-loop walls; an executed precompute counts its store bytes.
- (r) **an editor hang before load is infrastructure** (smoke 2, 23 Oct). A launch the suite stopped before its editor
  loaded the project is `unity_crash`, since the candidate's work had not begun. Stopped means stopped by the job
  timeout, the backstop or the load watchdog. Before load means, from that launch's own log only: a test launch never
  logged "[Project] Loading completed"; a build launch stalled at its start-up step. A log that cannot be read leaves
  the job as before. The rule applies to build, EditMode and PlayMode launches alike.
  - It goes through the re-run limit, so a hang that repeats on every re-run of a slot ends in ATTENTION, never in
    infrastructure for ever (a pathological scene could hang its own asset import).
  - The load watchdog stops a test launch that has not loaded by p99.9 × 1.5 of the measured load time: EditMode
    215 s, PlayMode 90 s, over the week's 1,350 healthy stage 3 test launches.
  - **The build watchdog** (the manager's option A, 23 Oct, after r4's build hang waited 15 minutes for the
    backstop). A build prints no load marker, and Unity's log has no per-line times, so the bound is on the build
    launch's whole time: p99.9 × 1.5 over the 564 healthy builds of 16 to 23 Oct (p50 61.6 s, p99 73.1 s, p99.9
    81.8 s, the largest), so **123 s**. Past it, a build whose log still ends on its start-up "Unloading N Unused
    Serialized files" is stopped as an editor hang. A build whose log has moved past that line runs on to its job
    timeout or backstop. The distribution and the derivation are in the policy record (`load_watchdog_derivation`)
    and `artifacts/editor-hangs-r1/`.
  - A launch past the suite's per-launch backstop is `suite_timeout`, with its summary and logs kept and its
    workspace removed.
  - The integrity report counts the hangs per attempt. The infrastructure policy's text, the watchdog bounds and
    their derivation changed its hash, as expected before the freeze.
- (s) **deviations and study versions** (06 §8.4; the plan was lane C's, the rulings the manager's, 23 Oct;
  `contracts/v2/deviation.py`, `scenelab campaign-v2 deviation`).
  - **The record:** any change after the freeze is a typed `Deviation` filed into the campaign ledger, never edited
    or removed. It names its kind, its decision (a DEC or OD), its study, its header changes, the blocks it reopens
    and its evidence.
  - **Kinds that bump the study version:** model_drift, harness_change, runtime_change, task_change,
    catalogue_change, cap_change and protocol_change. A bumping deviation must name every input it changes: each
    "from" is the ledger's effective value, each "to" what the current inputs produce.
  - **Logged events,** which bump nothing: unblinding, replay_failure, infrastructure_event and leakage. Leakage
    stops the campaign; its fix is filed as its own bumping kind.
  - **The effective header:** the ledger resumes under the original header plus the filed changes. A changed input
    that no deviation names is still ATTENTION.
  - **Study versions:** every attempt row, and the `slot.json` beside each record, carries `study_version`. The
    re-run count is per version. Burn-in files no deviation.
  - **Every bump splits the analysis** (06's "reported separately", read as written). A pooled sensitivity is
    allowed only where Prereg-1 names one: deciding after the fact which changes "cannot affect outcomes" would be a
    forking path.
  - **The primary analysis is version 1.** A deviation that reopens completed blocks sets `v1_disposition` when it
    is filed, before any re-run result exists:
    - "keep" leaves a reopened block's version 1 outcome in the version 1 analysis (a model drift that does not
      invalidate what ran);
    - "exclude" takes it out (leakage, or a harness bug that affects outcomes);
    - the re-run is always reported under the new version.
  - **A catalogue admission never enters Study 1** after the freeze (05 §6): `catalogue_change` is valid for Studies
    2 and 3 only, and is refused for S1.
  - `deviation_policy_sha256` pins the kinds, the bumping set and the rule for Prereg-1.
  - **The analysis side** (lane A, 23 Oct; `eval_v2/versions.py`, `analyze_stage3(study_versions=…, deviations=…,
    pooled_versions=…)`):
    - **Grouping:** records are grouped by (study, study version), each from the `slot.json` beside the record. A
      record without one is version 1. A derived record follows its parent run.
    - **Study 1's version 1 is primary:** every existing section, Table 1 and the tests read Study 1's version 1.
      A Study 2 or Study 3 record never enters them, at any version; they are counted apart (`other_studies`). A reopened block's
      version 1 outcome stays or leaves by its deviation's `v1_disposition`; if any reopening says exclude, every
      cell's version 1 run of the block leaves.
    - **Later versions** get their own tables: each cell's DVC k/n, and C1, C2 and C2 by track as estimates over the
      blocks that version ran, with descriptive p-values.
    - **Pooling:** a pooled sensitivity runs only for a pair in `pooled_versions` (Prereg-1's, empty by default).
      `pool_versions` refuses any other pair.
    - **The deviation log for Supp. 1:** each entry gives the id, filing time, decision, kind, study, description, header
      changes, reopened blocks, disposition and the version it created.
    - **Design judgments (lane A, for the manager):**
      - A block whose cells ran under different versions without a reopening is complete in no version. This happens
        when a bump falls between two of its slots. It is left out of each version and listed under `split_blocks`;
        a version is never completed from another.
      - In a pooled sensitivity, a block run under both versions takes the later version's runs: the re-run
        supersedes.

## 7. Design judgments in the cells' role texts, for the operator to see before the freeze

- **No Study 1 cell is shown ScenePatch v2's op schema; the validator's typed rejections teach it** (the manager,
  23 Oct, on lane A's check of lane C's finding 9, `docs/stage3/study2_review_findings_2026-10-23.md`).
  - **Exposure is equal across the cells that write patches.** Every one is shown the same paragraph naming the op
    kinds and SceneSpec v2's schema:
    - MA's evolution: `prompts/v2/evolution.md` and `ma_roles.SHOWN_SCENE_SCHEMA`. It is shared by MA, MA-static
      and MA-verdict, and Track R's A and B×3 reuse it (`runs_v2/baselines.py`);
    - S\* and S\*-struct: `prompts/v2/single_agent.md`, whose evolution section holds the same paragraph word for
      word, and SceneSpec's schema in the pinned facts. Their `validate_patch` tool types `ops` only as an array of
      objects.
  - **Not shown it:**
    - `EvolutionDraft.ops` is untyped, so its reply schema carries no op shapes;
    - MA's planners and MA-1shot write whole roots, not patches.
  - **The rejection data:** the dev runs from SceneSpec's schema onward (`artifacts/stage3-dev-runs-r1/`, runs 6b
    to 15), the Track R baseline dev runs and smokes 1 to 3, in run records and summaries.
    - No refusal was an op-shape one: no step-2 `ACCESS_DENIED` and no op `SPEC_INVALID`.
    - The refusals were pre-check failures, repeats, and `ID_COLLISION` from a zone named after its room. The last
      was fixed by the shared preamble's namespace rule after run 12.
    - Role failures were roots that did not parse (planners) and evolution replies naming another parent or kind
      (MA 2, B×3 4), none a malformed op.
  - The early `SPEC_INVALID` runs predate SceneSpec's schema in the roles' texts:
    - MA-static's three hinge-keyframe refusals (run 3);
    - S\*'s 24 refused patches (run 5);
    - S\*'s 8 refused roots (run 10, root form).

## 8. Triggered fallbacks (for Prereg-1 and Supp. 1)

Every fallback that triggered before the freeze, with its trigger. 07 §9 lists the fallbacks, and 05 §9.6 gives the
substitution rules.

- **FB11, humanoid EMERGENT** (05 §9.6). Decided 23 Oct 2026 (DEC-51; operator item 8).
  - **The trigger:** D7 must force DM2b on every string-pulled dev path while its control keeps a 0.05 m margin. On A02 the
    180 degree hairpin's lateral hand envelope equals the straight walk's (0.3504 m, `a02_hairpin`), so the premise (a
    turn sweeps 0.05 to 0.10 m beyond r_h) is not met. That is an engineering trigger, not an outcome one.
  - **The effect:** D7 is dropped (`verify_v2/defects.py` DROPPED). R01 → RR5 (indoor humanoid, LINT-spec), R02 → RR6
    (outdoor Jackal, EMERGENT; detected on 3 of 3 seeds in r4).
  - **Track R:** 5 EMERGENT, 9 LINT, 2 VIS-0; 11 Jackal, 5 humanoid (05 §9.4's dated note).
  - **Reported:** the larger EMERGENT × robot confound, since no humanoid task is EMERGENT now.

