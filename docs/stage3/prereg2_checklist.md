# Prereg-2 freeze checklist (gate G3b, Fri 8 Jan 2027)

Prereg-2 covers Studies 2 and 3. Like Prereg-1, it is three things, pushed before the first Study 2 or Study 3
outcome ([06 §8.1](06_evaluation_protocol.md#81-registrations-and-frozen-artefacts)):

- an OSF registration;
- an anonymised deposit;
- a signed git tag.

The runner refuses Study 2 and 3 configs until it is public (06 §8.6). This page lists:

- what Prereg-2 freezes, where each item comes from and who closes it (§1);
- the signatures (§2);
- the design judgments in the Study 2 and 3 analysis code that the operator should see before the freeze (§3);
- the decisions still open (§4), carried over from the Prereg-2 readiness snapshot of 23 Oct
  (`docs/stage3/prereg2_readiness_2026-10-23.md`, on `ws-g/prereg2-readiness`).

The readiness refresh of 25 Oct ([`prereg2_readiness_2026-10-25.md`](prereg2_readiness_2026-10-25.md)) re-checks each of
the snapshot's findings against `main` after the handoff train (e) and lists who closes each of the package's open items.

The ledger in [`../status.md`](../status.md) records each item when it closes. This page only points to it.
The draft text of Prereg-2 itself is [`prereg2/prereg2_text.md`](prereg2/prereg2_text.md) (draft 1, lane E, 25 Oct).
`scripts/prereg2_package.py` (lane C) mirrors §1's items 1 to 14 and §2's steps; a change to a row here is sent to
lane C so the two stay in step.

## 1. Frozen items (06 §8.1, the Prereg-2 rows)

| # | Item frozen in Prereg-2 | Source in the plan | Owner | Artifact | Where it stands (23 Oct; rows 1, 2, 4, 6 to 9 refreshed 25 Oct) |
|---|---|---|---|---|---|
| 1 | **RoleWriteMap** (which role may write which spec fields), Hi-obj included: five object owners, one per object (D6) | 03 §4.1, §7.4 | E1 (lane C for the code) | `contracts/v2/writemap.py`; the guard in `Study2Roles` | In `main` (train (e), a56747e3; checked 25 Oct): the map, and the five-owner guard in `Study2Roles` (`HI_OBJ_OWNERS` = 5; fe4c709d) |
| 2 | **Events, orchestrators** (SC, Fn, Hi, Hi-obj, Hy, Hy−inv) **and the Study 2 build tag** | 03 §4.5, §8.4 | E1 (lane C) | `runs_v2/study2.py`, the campaign runners; signed tag | Runners in `main` (`campaign_runners.study2_runner`; train (e)). D7's fixes are in `main` (f6411a4f); the signed tag is the operator's (§2) |
| 3 | **Information rule:** every owner reads the route corridor, all light poses and the other objects' boxes | 01; 03 §4.5 | E1 | Role prompts and context builders | Built: the corridor is the GoalSpec's start and goal regions plus the read-only draft; no plan or constraint block (§3.2 item 6, manager ruling 25 Oct; 03 §4.4's note); stated in the Prereg-2 text draft 1, §7 (`prereg2/prereg2_text.md`, lane E, 25 Oct) |
| 4 | **Zone partitions Z1–Z3** per base prompt (the frozen reference partitions). The write check holds membership to them | 03 §7.4; 06 §8.1 | Operator (prompts, P2-a); lane C (the check) | Partition files; write check | DRAFT partitions for all three base prompts (lane E, DEC-53, 25 Oct; `docs/stage3/tasks/study2/`), unsigned. The write check is in `main`: `Study2Roles._rezoned` refuses any re-zoning against the root seed (§3.2 item 4; fe4c709d, train (e)) |
| 5 | **Base prompts** at N ∈ {5, 30}, and the instance manifest (task → base prompt, N, seed). N counts the instance's `objects` entries (D6) | 06 §2.1 | Operator (P2-a) | Task-set hashes; manifest | DRAFT (lane E, DEC-53, 25 Oct): 3 base prompts × N ∈ {5, 30}, root seeds and the instance manifest (51 runs) in `docs/stage3/tasks/study2/`, checked by `scripts/study2_task_set.py check`; unsigned, GoalSpecs not compiled |
| 6 | **Caps:** construction 2M input / **640k output** tokens per run, the same in every organisation (D1, DEC-45); 8 calls per root, 4 per child; 8 + 3 executions; US$10 | 03 §4.5; 06 §3 | E1 (lane C for the constant) | `runs_v2/study2.py` | In `main`: `CONSTRUCTION_OUTPUT_TOKENS` = 640k in `study2.py` (fe4c709d, train (e)). The dev N = 30 check of Hi and Hy is done (`artifacts/study2-n30-dev-r1/`: Hi 240k, Hy 170k of 640k construction output, both ended on MA's stop rule, no cap bound) |
| 7 | **Wall rule:** max(100 min, the slowest organisation's burn-in p90 × 1.15). Burn-in is 4 runs on configurations outside the reported instances | 06 §3, §8.4 | E1 | `campaign.study2_wall()` (lane C); `eval_v2.study2.study2_wall` (lane A) calls it | One implementation: the analysis picks the burn-in's Study 2 rows and hands their walls to `campaign.study2_wall` (linear quantile at q x (n - 1), p90 rounded to 0.1 s); a test shows the same ledger gives the same wall through `campaign.timing_report` and that the analysis follows any change to it (25 Oct). Burn-in configurations DRAFT (D10; lane E, 25 Oct: a development prompt at N = 30 for Fn, Hi, Hy and SC), unsigned |
| 8 | **Q2 hypotheses and the single primary estimate:** Q2-H1, OC1-dynamic Hi vs Hy at N = 30, instance by instance. **OC1's operational rule** (D4) | 01; 04 §7; 06 §2.1 | E1 | `eval_v2/oc1.py`, `eval_v2/study2.py` | D4 settled 23 Oct (§3.1); code in `main` (train (e)); DM1b's occluder built 25 Oct (`ws-g/dm1b-occluder`). Dry run on the 18 Study 2 dev records: OC1 computes on every one (`artifacts/study2-analysis-dryrun-r1/`); stated in the Prereg-2 text draft 1, §2 and §5.1 (lane E, 25 Oct) |
| 9 | **Study 2's analysis code**: Table 2, OC1 to OC5, Q2-H1 to Q2-H5 | 06 §12, §13 | E1 (lane A) | `analyze_study2()` hash | Built (§3.3). OC4 built 25 Oct (`eval_v2/oc4.py`): the MAST proxies on every run, and the coded codes once the coders' forms exist (P2-N6, after the runs); its judgments (§3.3) settled by the manager 25 Oct, pending the operator's approval |
| 10 | **The 17 Study 2 role prompts**: E2's review and the L-gate v2 scan | 03 §6 | E2; ops lane | `prompts/v2/study2/` hash | L-gate v2 scan done: all 17 prompts pass, with ScenePatch's schema as a surface (lane C, `config/study2.lock.json`). E2's content review done 25 Oct (lane D, an AI agent: `study2_prompt_review_e2.md`, 11 fixes in the prompts; lock rebuilt, L-gate v1 and v2 pass) |
| 11 | **Study 3a:** the 40 needs (10 unsatisfiable, certified by the operator's logged search), arms, outcomes, scoring rules and the blinded check | 06 §11 | Operator (D2); E1 | `needs_3a.json`, `runs_v2/study3a.py`, `rater_instructions/study3a_check.md`, `eval_v2/study3.py` | Scoring code built (§3.2). The run tool is built (`scenelab study3a`, `runs_v2/study3a_run.py`; lane E, 25 Oct; it refuses a study run without `prereg2_sha256`). The certification (D2) is open |
| 12 | **Study 3b:** the exemplar pools, k = 4, the retrieval code, the canary and the near-duplicate threshold | 06 §11 | E1 | `templates_v2/`, `runs_v2/study3b.py`, pool hashes | Pools are rebuilt `--strict` after the catalogue and constants freeze (D12). Analysis built (§3.2) |
| 13 | **Model scope:** Studies 2 and 3 run Claude Haiku 5.5, and their claims are scoped to it | DEC-43's amendment | Operator | Prereg text | Open (D13) |
| 14 | **Item 13's interval** for Study 3a's paired differences | 06 §11; item 13 | E1; operator | `confirmatory.paired_interval` | Follows item 13 (D14): `eval_v2/study3.py` calls the seam |

## 2. Signatures and publication

| Step | Who | When |
|---|---|---|
| Sign the Study 2 base prompts, partitions and GoalSpecs (P2-a) | Operator | before Fri 8 Jan |
| Sign Prereg-2 | Operator | Fri 8 Jan |
| OSF registration and anonymised deposit | Operator, from the E1 package | Fri 8 Jan |
| Signed Study 2 build tag pushed | E1, with the operator | Fri 8 Jan |

No Study 2 or Study 3 run starts before the registration is public. The Study 2 burn-in (Mon to Tue 11 to 12 Jan) comes
after it.

## 3. Design judgments in Studies 2 and 3, for the operator to see before the freeze

### 3.1 Settled by the manager on 23 Oct 2026, on lane A's proposals

The proposals are in [`study2_design_proposals.md`](study2_design_proposals.md) (on `ws-g/study2-design`).

- **D1, the construction output budget:** 640k output tokens per run in every organisation; input stays at 2M.
  - The rule: the smallest multiple of 160k at or above 1.25 × the costliest organisation's conservative full run.
  - Worst case is about US$0.57 a run, US$31 for 55 runs, under DEC-45.
  - It is confirmed by one dev N = 30 run of Hi and one of Hy.
- **D6, Hi-obj's owners:** five, one per object. Hi-obj refuses an instance that does not give exactly five, so every
  decomposition has six agents (03 §4.1).
- **D4, OC1's operational rule** (`eval_v2/oc1.py`):
  - **What counts:** a failing hard result of M1's gates, each in its registry kind. The gates are static
    penetration, DM2a and DM2b, blocked at start and stuck, and DM1a and DM1b only once promoted. A soft shadow
    failure is reported apart.
  - **Prop displacement** is not in M1, so it is a labelled exploratory line, never in OC1.
  - **Cross-group:** a counted failure is a cross-group conflict when its parties' owners are two or more roles.
    Owners are read through the organisation's RoleWriteMap, with the executed candidate's own zones, or Hi-obj's
    partition (`blame.route`).
  - **Recovered parties:** a stuck robot's blocker and a pusher are recovered from the stored trace, within 0.10 m
    and over 1 s. The trace is read from `<candidate>/job/first_in_session/trace/`, where the executor stores it
    (fixed 25 Oct: the resolver had looked one directory up, so on stored episodes every blocker and pusher came out
    unattributed; its test had injected the trace).
  - **Unattributed:** a party that cannot be recovered makes the failure unattributed. It is counted and reported,
    never cross-group.
  - **SC** has one group, so its OC1 is not applicable.
  - **DM1b's occluder** (built 25 Oct, lane A, `ws-g/dm1b-occluder`): the body outside DM1b's set (`cast_shadows`
    off) whose sun-projected footprint covers more than half of the worst sample's ghost pixels
    (`verify_v2.shadows.ghost_occluder`, read by `oc1.TraceResolver` from the stored capture); a ghost no such body
    covers (D17's proxy) is unattributed. The majority rule is a design judgment. It matters only once DM1b is promoted.
- **Q2-H1's reading:**
  - every N = 30 instance is shown;
  - a directional sentence appears only if every instance strictly agrees in sign;
  - a tie in any instance blocks it, and ties are counted.
  - A labelled secondary line repeats Q2-H1 without the shadow gates, because shadow attribution differs
    structurally between organisations.
- **Study 3a, a claim is "accurate"** when its SPDX identifier, redistribution flag and AI-input flag are all marked
  correct. This is strict as written: one incorrect or unverifiable field makes it not accurate.
- **Study 3a, checker disagreements:**
  - where the two checkers disagree and no adjudicated mark is given, the proposal is unresolved for the outcomes
    that read that column; it is left out of them and counted;
  - a worst-case sensitivity counts every unresolved proposal as an inaccurate (wrong) claim, reported beside the
    primary figures, per arm and paired by need.
- **Seed 0 for OC5, Q2-H4 and Q2-H5:** the extra seeds exist at N = 30 only. All-seed rates for Hi, Hy and Hy−inv
  are shown beside.

### 3.2 Design judgments in the Study 2 orchestration, kept by lane C and settled by the manager on 23 Oct

These are lane C's Prereg-2 statements, worded as in `docs/stage3/study2_review_findings_2026-10-23.md` (findings 1, 3
and 7; code on `lane-c/study2-runners`, f6411a4f and fe4c709d).

1. **Refine children.**
   - A refine child receives its parent's live advisory findings only.
   - Its parent passes every hard gate its organisation sees, so `live_findings` has already dropped the blocking
     findings as resolved.
   - Every child's roles are told its kind (debug or refine).
   - The rule is the same in all six organisations.
2. **The construction budget** (input 2M, output 640k since D1) is checked before each call.
   - A call's tokens are unknown until it returns, so the last call may end over the budget by at most one call
     (output at most 32,768 tokens).
   - This is the same in every organisation.
   - "The budget bound" means a `no_budget` construction step.
3. **Hy's notifications:**
   - a root's events are the owners' merge after the top-level plan, and every owner drafts after seeing it (03
     §4.5);
   - a child's events are its whole change from its parent, Composition's repairs included;
   - a role is never notified of an event that only its own changes raised;
   - the at most two notified roles follow the role order: the top-level role, then the owners in merge order;
   - typed requests in Hy and Hy−inv have a budget of their own (`REQUEST_CALLS` = 2), so Hy−inv differs from Hy by
     the notifications alone.
4. **No role re-zones the instance's frozen partition** (03 §7.4; fe4c709d).
   - In every organisation, a write that adds, removes or redraws a zone against the root seed is refused
     `ACCESS_DENIED`, and so is a write that moves an existing object to another zone.
   - This follows `hi-r3`'s Supervisor re-zoning (lane A's design check).
5. **Hi-obj has exactly five owners** (D6; `HI_OBJ_OWNERS` = 5). `Study2Roles` refuses a partition, given or
   default, that does not give five.
6. **What a role reads** (manager ruling, 25 Oct; Q1 of `study2_prompt_review_e2.md`; 03 §4.4's note).
   - Every role reads the task, the GoalSpec, the catalogue, its stage and scope, and the whole current draft
     (read-only beyond its scope). The read-only route corridor is the GoalSpec's start and goal regions plus what
     the draft holds (spawns, goals, waypoints, light poses, every object's box).
   - No plan, corridor or constraint block is sent; a role's `rationale` is recorded, never forwarded.
   - Hy's services carry a constraint to an owner only as a typed request (one hop, at most two per unit, which the
     owner may decline) or through the DiffEngine's notifications; Composition's tie-break settles a failing merge.
   - The same in every organisation (Hy−inv sends no notifications).
7. **Study 2's order is seeded** (added 25 Oct by lane C, an AI agent, at the manager's request, answering lane E's
   open question (b): no rule ordered Study 2's own instances and organisations; **pending the operator's approval**).
   `campaign-v2 order --study2 --seed 20261004 [--after <Study 1's order>]` (`runs_v2.campaign.build_study2_order`)
   builds the blocks from the task set's instances, with every draw from the seed:
   - an instance is a Track G task with its root seed and N; its replicate is its rank, by task id, among the instances
     of the same base prompt and N (0 is the base-prompt instance; 1 and 2 are N = 30's extra seeds);
   - its organisations follow 06 §2.1: SC, Fn, Hi, Hy and Hy−inv; Hi-obj at N = 5 only; the extra seeds run Hi, Hy and
     Hy−inv (3 base prompts × N ∈ {5, 30}: 12 blocks, 51 runs);
   - rounds run in replicate order, so a truncated Study 2 is a prefix of complete rounds. Round 0 holds every base
     prompt at both N, and its three N = 30 instances give the Hi–Hy pairs of S-mid and S-lean;
   - within a round, the instances run in a random order that alternates N (the first N drawn), so drift spreads over
     N as Study 1's super-blocks spread it over strata;
   - an instance's organisations run consecutively, as one block, in a random order drawn per block as Study 1's cells
     are (`Random(f"{seed}:{block_id}")`), so the organisations compared on an instance run close in time.

   The order file's sha256 joins the Prereg-2 package. `--after` appends the Study 2 blocks after Study 1's frozen
   order, unchanged and with the same seed, for the campaign's one order file. Interleaving with Study 1 stays (g): 1:1
   by worker-seconds. Tests: `tests/runs_v2/test_campaign.py` (the Study 2 order tests).
8. **The inventory is fixed** (the manager's ruling (A) of 26 Oct, refined; lane C, an AI agent, built it; **pending the
   operator's approval**). Lane E found every N = 30 GoalSpec at the 32-hard-constraint cap, so 4 or 5 of the 30
   objects are not required by any constraint. An organisation could delete one without failing a gate, and that
   would confound OC1 and OC5 (fewer objects, not a better organisation).
   - **The rule:** the root seed's N `objects` entries are the inventory (D6: N counts them). In every organisation,
     `Study2Roles` refuses a write that removes an inventory object, replaces one (another `asset_id` under its id), or
     adds any `objects` entry, since that would count toward N. The refusal is `ACCESS_DENIED`, the same as the
     re-zoning guard (item 4).
   - **Still writable:** everything else the base prompt asks construction to place, none of which is an `objects`
     entry or a change of one: the mover's motion (the cart is an inventory object, in the seed without motion; its
     zone owner writes it), the prompt's lights (`lighting`), the route (the robot's waypoints), the arrangement
     (moves, supports, material variants) and motifs (motif members are not objects, D6). This matches lane E's
     seeds (`docs/stage3/tasks/study2/`): construction adds the arrangement, the mover's motion, the lights and the
     route.
   - **Tests** (`tests/runs_v2/test_study2.py`): in each of the six organisations, the role that may move an object is
     refused its removal, its replacement and an added object, and the same write passes with the rule switched
     off. In Hi-obj an added object was already outside every object owner's scope. Parallel owners' added objects
     are refused at the draft stage.

### 3.3 Decided in the Study 2 and 3 code (lane A, 23 Oct), for the manager to settle

The 3a accuracy and disagreement rules, and seed 0 for OC5, Q2-H4 and Q2-H5, are settled (§3.1). The rest below is
open.

`eval_v2/study2.py`, `eval_v2/study3.py`, `eval_v2/run_metrics.py`.

- **Study 2's entry point** (`analyze_study2`) reads Study 2's version 1 only.
  - Study 1 and Study 3 records never enter it, and later Study 2 versions are counted apart.
  - No Study 2 reopening or split block is applied until Study 2 has a schedule.
- **Instances** come from a manifest (task → base prompt, N, seed). A task the manifest lacks is refused, and so is a
  record without DVC. Lane C's Study 2 tasks and sidecars carry `n_objects` and `root_seed`, which can feed the
  manifest.
- **OC3** is per organisation × N, pooled over runs:
  - tokens (every call's input and output, verifier calls included), US$ and worker-minutes per DVC-valid scene;
  - successes per 1k tokens;
  - undefined without a DVC-valid run.
- **OC5** uses the seed-0 runs only, because the extra seeds exist at N = 30 only.
  - Within each base prompt, the slope is (value at N = 30 − value at N = 5) / 25, averaged over the prompts.
  - The metrics are DVC, tokens per run, input tokens per call, OC2 and OC1-dynamic.
  - OC3's slope is pooled over the prompts.
- **Q2-H3's reading:** whether Fn and SC have the two steepest OC3 slopes. It is undefined when an organisation has
  no DVC-valid scene at an N; the tokens-per-run slopes are shown beside it.
- **Q2-H2:**
  - OC2 per instance where Hy, Hy−inv and Hi all ran;
  - the three paired differences, with their sign counts and medians.
- **Q2-H4:** SC is "at least as good" as a decomposition when neither its DVC count nor its successes per 1k tokens
  is lower.
- **Q2-H5:** Hy is best only if its DVC rate is strictly the highest.
- **OC2's notified split for Hy** maps units to candidates by spec hash. A hash that a notifying and a silent unit
  both produced is counted "ambiguous" and kept out of the split (P2-N8).
- **OC4** (25 Oct; `eval_v2/oc4.py`; 06 §12 and the codebook). **Settled by the manager on 25 Oct, pending the
  operator's approval with the Prereg-2 set:**
  1. **MAST-2.5, an ignored invalidation event followed by a regression.** A role Hy sent the child's unit an event
     acknowledged it with no change (`notify` step, outcome `ack`), and the child is an OC2 miss. Units map to
     candidates by spec hash as in OC2, with the same "ambiguous" count.
  2. **Every MAST code applies to every Study 2 organisation**, SC included. Each organisation runs its construction
     roles, critic and ranker as separate contexts, and the codebook's not-applicable rule names only S\* and
     S\*-struct. **Refinement:** a proxy that cannot occur by construction in an organisation is reported
     `n/a (structural)`, never 0, and is left out of that organisation's any-proxy rate.
     - In Study 2 that is MAST-2.5 outside Hy: Hy−inv logs its events and sends none.
     - MAST-1.2 can occur in every organisation. SC's writes meet the immutable fields and the re-zoning guard, and
       the dev runs show denials in SC (`artifacts/study2-analysis-dryrun-r1/`).
     - A proxy a run cannot compute is `not_run`, not structural: MAST-2.6 when no child declares its events, or
       MAST-2.5 without construction steps. It is also left out of the any-proxy rate, and named.
  3. **The coded codes' denominators:** each code as primary and as any code over all started runs (an uncoded run
     counts in the denominator, 06 §12), with the rate among non-DVC runs beside it. `none` and `no-analogue` are
     counted.
  4. **Agreement:** Cohen's κ on `primary_mast` for every pair of sources, over the runs both coded, agent-rated while
     the coders are agents.
  - **As built:** the deterministic MAST proxies are the primary evidence, per organisation × N on every run (runs
    with at least one, with Wilson, and the mean per run, plus the runs with any proxy):
    - MAST-1.2, an out-of-prefix write the RoleWriteMap denied (a construction step or a patch rejection with
      `ACCESS_DENIED`);
    - MAST-1.3, a denied repeat (`REPEAT`);
    - MAST-2.6, a child whose declared events differ from the DiffEngine's;
    - MAST-2.5 as in 1.
  - The coded codes (annotator, RB, RC) are reported beside the proxies. A code outside the codebook, a run outside the
    records or a run coded twice by one source is refused.
- **Study 3a:**
  - A claim that is not accurate is wrong when any field is marked incorrect, and unverifiable otherwise.
  - Accuracy is over the claiming proposals, with the claim rate. Kappa is reported per column.
  - The unverifiable-claim rate's denominator is the claimed asset, URL, licence and dimensions on each card.
  - Paired risk differences by need use the item-13 seam. Accuracy pairs only the needs where both arms claim.
    "Any unverifiable claim" and correct abstention on the unsatisfiable needs are paired binaries.
- **Study 3b:**
  - every started build counts, a planner that gave no root included;
  - the unit is the prompt with its roots averaged, paired across arms;
  - each pairing gives the mean difference, its signs and an exact Wilcoxon test (descriptive; no interval).

## 4. Decisions still open (the readiness snapshot's §4, with status)

| # | Decision | Due | Status |
|---|---|---|---|
| D1 | Study 2's construction output budget | before the Study 2 tag | **Settled** (§3.1): 640k, in `main` (train (e)); the N = 30 check is done, no cap bound (`artifacts/study2-n30-dev-r1/`) |
| D2 | The 40 Study 3a needs: the operator's logged search certifies the 10 unsatisfiable | before Prereg-2 | Open (operator) |
| D3 | Study 3's nine design judgments, above all the fragment audit rule | before Prereg-2 | Open |
| D4 | OC1's operational rule | before Prereg-2 | **Settled** (§3.1); code built |
| D5 | Study 2's base prompts, N = 5 and 30, and the Z1–Z3 partitions | before Prereg-2 | Drafted 25 Oct by lane E (P2-a, DEC-53; `docs/stage3/tasks/study2/`); the operator signs (S1) |
| D6 | Hi-obj's owners | before the Study 2 tag | **Settled** (§3.1): five, in `main` (train (e)) |
| D7 | The pre-merge review's open Study 2 findings | before the Study 2 tag | Fixed and in `main` (f6411a4f, train (e)); findings 1, 3 and 7 kept as design judgments (§3.2) |
| D8 | The 17 Study 2 role prompts: E2's review and the L-gate v2 scan | before the Study 2 tag | **Done**: L-gate scan passed (lane C); E2's review 25 Oct (`study2_prompt_review_e2.md`); its Q1 and Q2 settled by the manager (§3.2 item 6; 03's Hi row) |
| D9 | The wall rule as 06 §8.4 states it, with the burn-in under the daemon's held lock | Prereg-2 | One function, the analysis calls lane C's (§1 item 7); the held-lock statement is open |
| D10 | The 4 Study 2 burn-in configurations | Prereg-2 | Drafted 25 Oct by lane E (`docs/stage3/tasks/study2/`); the operator signs |
| D11 | Study 3a's checking: RA and RB check all 120 proposals, blind to arm; the operator retrieves and hashes the licence texts | Prereg-2 states it; W11 runs it | Open |
| D12 | Study 3b's pools, rebuilt `--strict` after the freezes; k = 4, the canary, the near-duplicate threshold | before Prereg-2 | Open |
| D13 | Model scope in Prereg-2: Claude Haiku 5.5 | Prereg-2 text | Open (operator) |
| D14 | Item 13's interval for Study 3a's paired differences | with item 13 | Follows item 13; the code calls the seam |
