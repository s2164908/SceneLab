# Prereg-2: Studies 2 and 3 preregistration (draft text)

**Status.** A first draft of the Prereg-2 document, written by lane E (an AI agent) on Sun 25 Oct 2026 at the manager's request (queue item 5:
"the Prereg-2 text draft, package items 3 and 8; Prereg-1's text as the template"). It is an EDITABLE DRAFT.

- **What defines it.** The document is the one that [06 §8](../06_evaluation_protocol.md#8-preregistration) and the
  [Prereg-2 checklist](../prereg2_checklist.md) define. It follows `main` at a56747e3 (the handoff train (e), PR #122) and lane E's branches
  `ws-g/prereg2-readiness-1025` (the readiness refresh, DEC-53), `ws-g/study3a-run-tool` (Study 3a's run tool) and
  `ws-g/study2-task-set-draft` (Study 2's task set, DRAFT); none of the three is in `main` yet.
- **Placeholders.** A value set at the Study 2 burn-in or at the freeze appears as **[G3b: …]**. An operator decision still open appears as
  **[OP: …]**, named after the operator bundle (`operator_decisions_2026-10-23.md`: P2-b to P2-e, items 11 and 13). Work not yet done by an
  agent lane appears as **[E1: …]** or **[E2: …]**. Nothing here guesses any of them.
- **Freezing.** The text freezes nothing. The operator signs it at G3b (Fri 8 Jan 2027).
- **No outcomes.** No Study 2 or Study 3 outcome exists, and none was read to write it. The dev runs it cites are plumbing evidence.

Sources are cited per section; open questions are at the end. The structure mirrors Prereg-1's draft (`../prereg1/prereg1_text.md`) so the two
read alike.

---

## 1. Registration

| Field | Value |
|---|---|
| Title | **[G3b: the paper title, as Prereg-1's]**, Studies 2 and 3: how to organise the construction agents, and what grounding and exemplars buy |
| Registry | Open Science Framework (OSF) registration, with an anonymised deposit and a signed git tag (06 §8.1, KD11) |
| Registration id and public timestamp | **[G3b: OSF id]**, **[G3b: timestamp]**, which must precede the first Study 2 or Study 3 run, the Study 2 burn-in included |
| Study 2 build tag | **[G3b: signed tag and commit]** |
| Scope | Studies 2, 3a and 3b. Study 1 is preregistered in Prereg-1 (Fri 11 Dec 2026), and nothing here changes it |
| Signed by | The operator |

**The runner refuses** every Study 2 and Study 3 configuration until this registration is public (07's Prereg-2 package; 06 §8.1): the campaign schedule
refuses a Study 2 or 3b block without `prereg2_sha256` (`runs_v2/campaign.build_schedule`), and `scenelab study3a` refuses a study run without
it, off its build tag or on a dirty tree (`runs_v2/study3a_run.py`). **[G3b: `prereg2_sha256`, this document's registered hash.]**

## 2. Questions and hypotheses

Both studies are **descriptive** (01; 06 §2.1). No hypothesis here is tested for significance, none takes a share of Prereg-1's α, and no
result here can change a Study 1 reading.

**Study 2** asks how the construction agents should be organised: by function, by object group, one per object, along Unity's state ownership
(the hybrid), or not at all (one context). It holds verification, budgets and information equal, so only who writes what, in which order, and
who is told of a change differ (04 §7; 03 §4.5).

| Id | Status | Hypothesis | Contrast and data | Outcome | Null reading |
|---|---|---|---|---|---|
| **Q2-H1** | **The single primary estimate**, descriptive | At N = 30, dynamic cross-group conflicts are higher by object group than in the hybrid (Hi > Hy); static conflicts Hi ≈ Hy ≤ Fn | Hi vs Hy at N = 30, instance by instance | OC1-dynamic | OC1-dynamic Hi = Hy at N = 30 |
| Q2-H2 | Descriptive | Invalidation misses Hy < Hy−inv ≈ Hi | Hy, Hy−inv and Hi, per instance | OC2 | OC2 equal across the three: "drop the notification bus" |
| Q2-H3 | Descriptive | Tokens per DVC-valid scene rise fastest with N under Fn and SC | Every organisation, N = 5 against 30 | OC3, OC5 | Equal cost slopes: "organisation does not change scaling cost" |
| Q2-H4 | Descriptive (negative) | At N = 5, SC is at least as good as every decomposition, Hi-obj included | SC against each, at N = 5 | DVC, OC3 | At least one decomposition beats SC: "decomposition pays at small N" |
| Q2-H5 | Exploratory | Hy is best at N = 30 | Every organisation at N = 30 | DVC, OC1 to OC3 | Hy is not best: "no case for the hybrid" |

**Q2-H1's reading** (checklist §3.1, settled 23 Oct): every N = 30 instance is shown, with d = OC1-dynamic(Hi) − OC1-dynamic(Hy). A
directional sentence ("Hi had more dynamic cross-group conflicts than Hy") is written only if every instance strictly agrees in sign; a tie in
any instance blocks it, and ties are counted. A labelled secondary line repeats Q2-H1 without the shadow gates, because shadow attribution
differs structurally between organisations. The instance count follows the design size (§3): 9 at S-full and S-plus, 3 at S-mid and S-lean,
2 at S-min.

**Study 3** asks what grounding and exemplars buy, apart from organisation.

| Id | Status | Hypothesis | Contrast and data | Outcome | Null reading |
|---|---|---|---|---|---|
| **Q3-H1** | Study 3a, descriptive | An ungrounded model told to cite makes more wrong licence claims and more unverifiable asset claims than the grounded Asset Scout with the Asset Surveyor | `cite` against `grounded` (and `none`), paired by need, on 40 needs | Licence-claim accuracy (primary), the unverifiable-claim rate, abstention on the unsatisfiable needs | No difference: "grounding buys nothing measurable here" |
| **Q3-H2** | Study 3b, descriptive | Retrieved exemplars (EX-ret) raise first-pass static validity over none (EX-none); random exemplars (EX-rand) do not; dynamic validity is unchanged | EX-none, EX-rand, EX-ret; Track G prompts × 2 roots, paired by prompt | First-pass static and dynamic validity | EX-ret first-pass static validity no higher than EX-none's |

Robin's 0% against 44.5% hallucinated references is an analogy, not a prior effect size (06 §11).

**Model scope.** Every Study 2 and Study 3 role runs Claude Haiku 5.5 (`claude-haiku-5-5`, effort high), with the served version recorded on
every call **[G3b: the served version from `config/models.v2.lock.json`]**. Claims are scoped to this model. **[OP, P2-e: the claim wording under
DEC-43's amendment, as item 11 does for Prereg-1.]** A change of the served model during the studies is a stop-and-decide event (DEC-41).

*Sources: 01 (Q2-H1 to Q3-H2); 04 §7; 06 §2.1, §11; checklist §3.1; `eval_v2/study2.py`, `eval_v2/study3.py`.*

## 3. Design

### 3.1 Study 2

**Instances** (06 §2.1; 05 §8.1): `apartment_v1` with the Jackal; 3 base prompts × N ∈ {5, 30} objects, each with its reference partition into
three zone groups Z1–Z3. N counts the instance's `objects` entries; motif members are not objects (D6). **[G3b: the task set's hashes, signed
by the operator (S1). The draft is lane E's under DEC-53 (`docs/stage3/tasks/study2/`, on `ws-g/study2-task-set-draft`).]**

- **The root seed** of an instance is the same bytes in every organisation (03 §4.5). In the draft it holds the reference shell with its fitted
  kitchen units, the frozen partition, the Jackal at its start with waypoints through the doors, the sun and no prompt-placed lights, and the N
  objects staged in their own rooms by a written rule. Construction does what the prompt asks: the arrangement, a mover crossing the robot's
  way, the lights and the route.
- **The partition** is frozen per instance: no role re-zones it, in any organisation (03 §7.4; `Study2Roles._rezoned` refuses, as
  `ACCESS_DENIED`, a write that adds, removes or redraws a zone against the root seed or moves an object to another zone).
- **The GoalSpecs** are compiled from the base prompts with each seed's entity index and signed with them **[E1: the compile; OP: the
  signature, S1]**. The start and goal regions are the prompt's rooms (the draft's convention).

**Organisations** (six agents in every decomposition, 03 §4.1; the write maps of 03 §7.4, `contracts/v2/writemap.py`):

| Organisation | Roles | Protocol |
|---|---|---|
| SC | One construction context, writes everything | Drafts, runs the shared pre-check, self-revises within the call cap |
| Fn | Layout, Placement, Motion, Physics, Lighting, Camera | Fixed blackboard order; pre-check after Placement and after Motion, a failure back to the owning role (≤ 2 bounces); a typed request reaches an earlier role once |
| Hi | Supervisor; zone owners Z1–Z3; robot owner; lights owner | Supervisor plans; owners draft in parallel from one snapshot; union merge; ≤ 1 Supervisor review |
| Hi-obj (N = 5 only) | Supervisor (shell, robot, lights, navigation); five object owners | As Hi; exactly five owners, one per object, or the run is refused (D6) |
| Hy | Composition; lighting service; robot owner; zone owners Z1–Z3 | Composition plans; owners and services draft in parallel; union merge; the DiffEngine's events notify at most two roles (≤ 2 event calls) |
| Hy−inv | As Hy | As Hy, with the events computed and logged but never sent |

Held for every organisation: the goal compiler, the spec and the pre-check; verification by the deterministic gates, the motion-time
functional critic and the ranker, with no vision critic (03 §4.4); two roots and at most six children per run; the caps of §4.

**Runs** (06 §2.1; 04 §7), by design size (the size Prereg-1 fixes at G3, OD-14):

| Size | Base prompts | Core runs (all organisations, Hi-obj at N = 5) | Extra seeds (Hi, Hy, Hy−inv at N = 30) | Study 2 runs | Q2-H1 instances |
|---|---|---|---|---|---|
| S-plus, S-full | 3 | 33 | 2 per instance (18) | 51 | 9 |
| S-mid, S-lean | 3 | 33 | none | 33 | 3 |
| S-min | 2 | 22 | none | 22 | 2 |

A seed is a replicate of the same instance: the same root seed, prompt and GoalSpec. **Never cut** (06 §2.4): SC, Hi and Hy at N ∈ {5, 30} on at
least 2 base prompts. Outdoor and humanoid replication is extension EXT-1. **[G3b: the run list, from the instance manifest and the design
size.]**

**Order** (06 §7; `campaign_v2.md`): Study 2 slots join the campaign from Mon 11 Jan (`study2_from`), after this registration, and are interleaved
1:1 with Study 1 by worker-seconds, Study 1 first on a tie. **[E1: the order of instances and organisations within Study 2: lane E's draft has
none; a seeded order like Study 1's is proposed (open question 2).]**

### 3.2 Study 3a: asset grounding

Model calls only, in W11 (from Mon 11 Jan), outside the campaign (06 §11; S3-B37).

- **Needs:** 40 `AssetNeed`s, 20 per family, spanning furniture, props, vehicles, robots, materials and characters
  (`docs/stage3/study3/needs_3a.json`, DRAFT). 10 are unsatisfiable from Tier-1 sources. **[OP, P2-b: the logged search that certifies which
  10; the draft marks 10 candidates.]**
- **Arms**, on the same model, settings and need text: **none** (tools off, no citation instruction; scored on its spontaneous claims);
  **cite** (tools off, told to give URL, SPDX identifier, redistribution and AI-input flags, and dimensions: Robin's ablation); **grounded**
  (the Asset Scout with read-only source tools on an allowlist, then the Asset Surveyor in its own context; never the Unity Asset Store).
- **The grounded arm's final proposal** (design judgment, `study3/README.md` item 1): confirmed drafts as the Scout wrote them, corrected drafts
  with the Surveyor's values, rejected drafts dropped; with none left it abstains. If the survey fails, the Scout's drafts stand and the record
  says so.
- **The run:** `scenelab study3a run` on the study needs in every arm, 120 proposals, every one logged (`ProposalRecord`). **The order**
  (design judgment): the needs in a seeded random order, each need's arms in a seeded random order, one after the other, so a source that
  changes during the run changes a need's arms alike. **[G3b: `order_seed`, `blind_seed`, the run config's hash.]**
- **Checking** (06 §11): the blinded package (one card per proposal, a seeded random order, the arm and everything that names it removed, the
  key apart) goes to two checkers, RA and RB, who check all 120 proposals against licence texts retrieved and hashed before the checking.
  Under DEC-31 the checkers are AI agent sessions and every result is labelled agent-checked. **[OP, P2-d: who retrieves and hashes the
  licence texts (about 10 h), the operator or a delegated lane.]** The form is `rater_instructions/study3a_check.md`.

### 3.3 Study 3b: exemplar retrieval

First-pass builds in the campaign, W12–W13, after Study 1 completes (06 §11).

- **Prompts:** 24 Track G prompts (12 at S-mid and below) × 3 arms × 2 roots = 144 builds (72). **[E1: which 24 (12) of Prereg-1's Track G
  prompts: no rule is written yet; the first super-blocks of Prereg-1's order are proposed (open question 3).]**
- **Arms:** **EX-none** (schema, catalogue and motif schemas: Study 1's planner request byte for byte); **EX-rand** (k = 4 fragments drawn from
  the family's pool, seeded by the task id); **EX-ret** (the k = 4 nearest fragments by room-type Jaccard, then floor area, most similar last).
  The query is derived by code from the frozen GoalSpec. Exemplars reach the planners only, labelled by letter. Both roots of an arm see the same
  exemplars.
- **Builds:** MA's planners, two roots per arm (motif-grounded and constraint-decomposition), the shared validator, one execution per valid
  root, no repair, under MA-static's caps (`runs_v2/study3b.py`, `campaign_runners.study3b_runner`).
- **Pools** (`exemplars/study3b/`): `apartment_v1` from ProcTHOR-10K's validation houses with 2 or 3 rooms (289 fragments) and the AWS Small
  House's light rig; `street_yard_v1` from 60 owned seeded layouts. Both are drafts pinned to draft catalogues. **[G3b: the pools rebuilt with
  `scripts/study3_pools.py check --strict` after the catalogue (G2a) and constants (Prereg-1) freeze, and their hashes (D12).]**
- **The fragment audit** (design judgment, the point to review, `study3/README.md` item 3): geometry and catalogue defaults are listed per
  constant, and only the values a template sets by choice (opening widths, the light rig) are scanned; a fragment carries no threshold, curb,
  ramp, motion, sun or robot. **[OP, P2-c: approve the audit rule and Study 3's eight other design judgments as written, or change any.]**

*Sources: 03 §4, §7.4, §11, §12; 04 §7; 05 §8.1; 06 §2.1, §7, §11; `study3/README.md`; `docs/stage3/tasks/study2/README.md` (lane E's draft).*

## 4. Budgets, stop and selection rules

**Study 2** runs at equal caps, and the first cap to bind ends the run (06 §3; `runs_v2/study2.py`, `runs_v2/caps.py`).

| Unit | Study 2 |
|---|---|
| Executions | ≤ 8 in-loop + 3 replays |
| Job timeout | Prereg-1's (burn-in p99 × 1.15) |
| Unity worker-seconds | Prereg-1's: 11 × (timeout + 15 s) |
| In-loop wall | max(100 min, the slowest organisation's Study 2 burn-in p90 × 1.15) **[G3b: the rule; 12 Jan: its value]**; replays outside |
| US$ (locked peak rates) | ≤ 10 per run |
| Construction calls | 8 per root, 4 per child |
| Construction tokens | ≤ 2M input and ≤ 640k output per run, the same in every organisation (D1, settled 23 Oct under DEC-45: the smallest multiple of 160k at or above 1.25 × the costliest organisation's conservative full run; a dev N = 30 run of Hi and of Hy ended on MA's stop rule with no cap bound) |
| Verification calls | As Study 1's MA family, bounded by the executions |
| Concurrency | 2 |

The budget reading is: **matched on executions, worker-seconds and wall clock, and on construction calls and tokens; other tokens and dollars
reported**.

**The construction budget** (checklist §3.2 item 2) is checked before each call. A call's tokens are known only when it returns, so the last
call may end over the budget by at most one call (output at most 32,768 tokens), the same in every organisation. "The budget bound" means a
`no_budget` construction step.

**Stop and selection** are Study 1's MA family's (03 §9.2–§9.3): a run stops at 8 in-loop executions, any cap, or when a visible-valid candidate
exists and the last round produced no higher Q_det; it selects the ranker's winner among visible-valid candidates, else the highest Q_det. A
capped run keeps its best candidate and is replayed on the DVC seeds (11, 22, 33); DVC = 0 only if nothing was built.

**Study 3a:** the same model and settings in every arm (the lock's `asset_scout` and `asset_surveyor` roles). Turn caps (design judgment): 12 for
the Scout and 10 for the Surveyor; a turn whose prompt used more than 80% of the role's input cap is the last. The run carries a US$ cap
(`--budget-usd`), checked before each proposal; a binding cap stops the run as ATTENTION and is raised under DEC-45, which changes no frozen input.

**Study 3b:** one execution per valid root, no repair, under MA-static's caps (06 §3: "one execution per root, no repair").

*Sources: 06 §3; checklist §3.1–§3.2; `study2_design_proposals.md` (D1); `artifacts/study2-n30-dev-r1/`.*

## 5. Outcomes

### 5.1 Study 2

| Outcome | Definition | Code |
|---|---|---|
| **DVC** | As Prereg-1's primary outcome: the selected candidate replayed on seeds 11, 22 and 33, every hard gate and obligation passing on all three | `runs_v2/record.py`; Prereg-1 §5 |
| **OC1** (static and dynamic) | Cross-group conflicts by D4's rule (below), per executed candidate with a built gate report | `eval_v2/oc1.py` |
| **OC2** | The invalidation-miss rate: among children with at least one true event, the share that fail a hard gate the parent passed, in a domain the patch did not touch. For Hy, split by whether the child's construction sent notifications; a spec hash that a notifying and a silent unit both produced is counted ambiguous and kept out of the split (P2-N8) | `eval_v2/run_metrics.py` |
| **OC3** | Per organisation × N, pooled over runs: tokens (every call's input and output, verifier calls included), US$ and worker-minutes per DVC-valid scene; successes per 1k tokens; undefined without a DVC-valid run | `eval_v2/study2.py` |
| **OC4** | MAST codes per run (FM-2.1 to 2.6, FM-1.2, 1.3, 1.5, 3.2, 3.3), coded by agent coders under DEC-31 from the FM and MAST codebook | **[E1: no code joins the codes to the runs yet (P2-N6)]** |
| **OC5** | Slopes from N = 5 to N = 30 within each base prompt, on the seed-0 runs, of DVC, tokens per run, input tokens per call, OC2 and OC1-dynamic, averaged over the prompts; OC3's slope pooled over the prompts | `eval_v2/study2.py` |
| AC, CM1, CM2 | As Prereg-1's (03 §4.4) | `eval_v2/run_metrics.py` |

**OC1's operational rule (D4, settled 23 Oct).**

- **What counts:** a failing hard result of M1's gates, each in its registry kind: static penetration, DM2a and DM2b, blocked at start and stuck,
  and DM1a and DM1b only once promoted. A soft shadow failure is reported apart.
- **Prop displacement** is not in M1: a labelled exploratory line, never in OC1.
- **Cross-group:** a counted failure is a cross-group conflict when its parties' owners are two or more roles, read through the organisation's
  RoleWriteMap with the executed candidate's own zones, or Hi-obj's partition.
- **Recovered parties:** a stuck robot's blocker and a pusher are recovered from the stored trace, within 0.10 m and over 1 s.
- **Unattributed:** a party that cannot be recovered makes the failure unattributed: counted and reported, never cross-group. DM1b's occluder is
  not recovered yet **[E1: from the sun-projected footprints of the bodies outside DM1b's set]**, so a DM1b failure is unattributed until it is;
  this matters only if DM1b is promoted (Prereg-1).
- **SC** has one group, so its OC1 is not applicable.

### 5.2 Study 3a

Each checker's marks (one row per card) are joined back to proposals and arms through the blinding key, and each proposal to its need
(`eval_v2/study3.py`).

- **Marks:** where the two checkers agree, their mark; where they disagree, the adjudicated mark if one is given, else the column is unresolved
  for that proposal and every outcome that reads it leaves the proposal out, counted (settled 23 Oct). Cohen's κ is reported per column.
- **(1) Licence-claim accuracy (primary):** over the proposals that claim a licence, with each arm's claim rate, so `none` is scored on its
  spontaneous claims. A claim is **accurate** when its SPDX identifier, redistribution flag and AI-input flag are all marked correct (strict as
  written: one incorrect or unverifiable field makes it not accurate; settled 23 Oct), **wrong** when any is marked incorrect, and
  **unverifiable** otherwise.
- **(2) The unverifiable-claim rate:** the checkers' unverifiable count over the claimed assets, URLs, licences and dimensions on each card,
  pooled.
- **(3) Abstention correctness** on the 10 unsatisfiable needs, with false abstentions on the 30 satisfiable ones.
- **Worst-case sensitivity:** every unresolved proposal counted as an inaccurate (wrong) claim, beside the primary figures, per arm and paired by
  need.

### 5.3 Study 3b

Per root build (`runs_v2/study3b_record.py`, recomputed from the stored gate reports): first-pass **static validity** (every static hard gate)
and **dynamic validity** (every hard gate and obligation on the one execution); every started build counts, a planner that gave no root
included. Also: the contamination canary's hits ("FloorPlan1", "small_house" in a planner's raw reply) and the near-duplicate rate against the
pool (layout distance at most 0.1: half asset-multiset distance, half room-area difference; design judgment).

*Sources: 04 §7; 06 §4, §11, §12; checklist §3.1, §3.3; `eval_v2/`.*

## 6. Statistical analysis

Everything here is an estimate, shown instance by instance or prompt by prompt; no p-value is a test of a preregistered hypothesis, and any
p-value printed is labelled descriptive (06 §5.5).

**Study 2** (`eval_v2/study2.analyze_study2`), on Study 2's version 1 records only: Study 1 and Study 3 records never enter it, later Study 2
versions are counted apart, and every record must be final and recompute. Instances come from the frozen manifest (task → base prompt, N, seed);
a task the manifest lacks is refused.

| Quantity | Method (design judgments of checklist §3.3, for the manager to settle) |
|---|---|
| Q2-H1 | Per N = 30 instance, d = OC1-dynamic(Hi) − OC1-dynamic(Hy); every instance shown; the directional rule of §2; the no-shadow secondary line |
| Q2-H2 | OC2 per instance where Hy, Hy−inv and Hi all ran; the three paired differences, their sign counts and medians |
| Q2-H3 | Whether Fn and SC have the two steepest OC3 slopes; undefined when an organisation has no DVC-valid scene at an N, with the tokens-per-run slopes beside it |
| Q2-H4 | At N = 5, SC against each decomposition: DVC per prompt (better, tie, worse), DVC rates and successes per 1k tokens. SC is "at least as good" as a decomposition when neither its DVC count nor its successes per 1k tokens is lower |
| Q2-H5 | At N = 30 on the seed-0 runs, each organisation's DVC, OC2 and OC3; Hy is "best" only if its DVC rate is strictly the highest. Hi, Hy and Hy−inv also over all their seeds |
| Rates | Wilson 95% intervals |

**Seed 0 for OC5, Q2-H4 and Q2-H5** (settled 23 Oct): the extra seeds exist at N = 30 only, so the slopes and the N = 5 comparison use seed 0;
all-seed rates for Hi, Hy and Hy−inv are shown beside them.

**Study 3a** (`eval_v2/study3.score_3a`): unit = need, paired across arms (`cite` against `grounded`, `none` against `grounded`, `cite` against
`none`). Paired risk differences with 95% intervals from Prereg-1's switch point `confirmatory.paired_interval` (06 §11 names Newcombe's).
**[OP, item 13 (D14): the interval Study 3a uses follows item 13's decision for Prereg-1; the output names it.]** Accuracy pairs only the needs
where both arms claim; "any wrong claim", "any unverifiable claim" and correct abstention pair every need with a resolved mark.

**Study 3b** (`eval_v2/study3.analyze_3b`): unit = prompt, its roots averaged, paired across arms (EX-ret against EX-none, EX-rand against
EX-none, EX-ret against EX-rand). Each pairing gives the mean of the per-prompt differences, their signs and an exact Wilcoxon signed-rank test,
descriptive, with no interval.

**Readings** (01's outcome table; 08 §7): Q2-H1's sentence only under §2's rule, else "no consistent direction across the N instances"; Q3-H1 is
an exploratory estimate in the supplement; Q3-H2 is read on the signs and the mean differences. **[OP, P2-e: the model clause, "with Claude
Haiku 5.5", in each reading.]**

*Sources: 06 §5.5, §6.1, §11, §13; checklist §3.1, §3.3; `eval_v2/study2.py`, `eval_v2/study3.py`.*

## 7. Design judgments in the Study 2 orchestration

Lane C's statements (checklist §3.2; `study2_review_findings_2026-10-23.md`), settled by the manager on 23 Oct, stated here as frozen:

1. **Refine children.** A refine child receives its parent's live advisory findings only (its parent passes every hard gate its organisation
   sees, so the blocking findings are already resolved). Every child's roles are told its kind (debug or refine). The rule is the same in all six
   organisations.
2. **The construction budget** is checked before each call (§4).
3. **Hy's notifications:** a root's events are the owners' merge after the top-level plan, and every owner drafts after seeing that plan (03
   §4.5); a child's events are its whole change from its parent, Composition's repairs included; a role is never notified of an event that only
   its own changes raised; the at most two notified roles follow the role order (the top-level role, then the owners in merge order). Typed
   requests in Hy and Hy−inv have a budget of their own (`REQUEST_CALLS` = 2), so Hy−inv differs from Hy by the notifications alone.
4. **No role re-zones the instance's frozen partition** (§3.1).
5. **Hi-obj has exactly five owners** (D6).

Also frozen from 03 §4.5: **the information rule** (every owner reads, read-only, the route corridor, all light poses and every other object's
box; 01, 03 §4.4); **two roots and at most six children per run**; **the event message** an Hy role receives (event type, spec pointer, before
and after fragment hashes, source role and candidate id); notifications fire after the merge of each root or child and before its Unity job.

**The 17 role prompts** (`prompts/v2/study2/`) pass L-gate v2 with ScenePatch's schema as a surface (`config/study2.lock.json`). **[E2: the content
review (D8).]**

*Sources: 03 §4.4–§4.5, §7.4; checklist §3.2; `runs_v2/study2.py`.*

## 8. Leakage, blinding and checking

- **L-gate v2** scans every Study 2 and Study 3 surface (role prompts, the Study 3 prompts, tool descriptions, reply schemas) against the
  families' constants: verdict pass (package L1, `reports/lgate_v2.json`). It is re-run at every prompt-hash change, and the frozen run goes into
  this registration **[G3b: its hash]**.
- **The exemplar pools in the L-gate:** `config/lgate_v2.json`'s `exemplar_pools` is false until the freeze, so a constant another lane adds
  before Prereg-1 cannot fail its gate through a draft pool; it is set true at the freeze **[G3b: L2]**.
- **The contamination canary** (05 §8.4) is scanned on every Study 3b planner reply. **[E1: the active probe 05 §8.4 also names ("a probe
  asks agents to reproduce 'FloorPlan1' and 'small_house' by name") is not built; open question 4.]**
- **Study 2's task set** was drafted without any Study 2 outcome (DEC-53), and its prompts pass the Track G checker's text rules: no measure,
  source or internal word, code, id or defect description.
- **Blinding:** Study 2's per-organisation outcomes stay hidden until the ledger freeze, as Study 1's (06 §7). Study 3a's checkers see the cards
  only, never the key, the arm or the record.

## 9. Burn-in, the wall and deviations

**Study 2 burn-in** (06 §8.4): 4 runs on Mon–Tue 11–12 Jan, after this registration, on configurations outside the reported base-prompt
instances. It may set only the Study 2 wall, by the rule of §4, and harness fixes; it is never reported. **The configurations** (D10; lane E's
draft): a development base prompt at N = 30, run once each by Fn, Hi, Hy and SC, the organisations whose in-loop wall the plan expects to be
longest. **[OP: the configurations' signature with the task set (S1).]** Burn-in's own rules apply: development tasks only.

**The wall** (`campaign.study2_wall`, `eval_v2.study2.study2_wall`; both compute the same rule, quantile (linear at q × (n − 1)) and rounding,
pinned by a test): max(100 min, the slowest organisation's p90 in-loop wall × 1.15), over the burn-in's completed Study 2 run attempts. The
in-loop wall is the record's budget, so the replays and any lock wait outside the run are outside it. **[E1, D9: whether the burn-in runs under
the daemon's held lock; it should, since a run made by hand waited 88 minutes for the lock in the dry runs (`fn-r3`).]** **[12 Jan: the
value.]**

**Deviations and study versions** are Prereg-1's (§12 there; `contracts/v2/deviation.py`): any change after the freeze is a typed `Deviation`,
a bumping kind starts a new study version, and Study 2's version 1 is the primary analysis. `catalogue_change` is valid for Studies 2 and 3 only
(05 §6). **[G3b: `deviation_policy_sha256`, as frozen in Prereg-1.]**

**Fallbacks** are Prereg-1's (06 §8.2, 07 §9–§10), frozen by reference; the minimum publishable result needs Study 2 with at least 2 base prompts
× N ∈ {5, 30} for SC, Hi and Hy (07 §10 (d)).

## 10. Frozen items

The package (`scripts/prereg2_package.py`) lists every item with its files' hashes; `--check` fails on a stale lock or report.

| # | Item | Hash or artifact |
|---|---|---|
| 1 | RoleWriteMap, Hi-obj included | `contracts/v2/writemap.py`; **[G3b: hash]** |
| 2 | Events, orchestrators and the Study 2 build tag | `runs_v2/study2.py`, the campaign runners; **[G3b: signed tag]** |
| 3 | The information rule | §7 of this text; the role prompts' and context builders' hashes **[G3b]** |
| 4 | Zone partitions Z1–Z3 | **[G3b: the signed partitions' hashes (S1)]** |
| 5 | Base prompts at N ∈ {5, 30} and the instance manifest | **[G3b: the signed task set's hashes (S1)]** |
| 6 | Caps (D1) | `runs_v2/study2.py`, `runs_v2/caps.py`, `config/study2.lock.json` |
| 7 | The wall rule and the burn-in's configurations | §9; **[12 Jan: the wall's value, recorded after the freeze by the frozen rule]** |
| 8 | Q2 hypotheses, the single primary estimate and OC1's rule | §2, §5.1 of this text; `eval_v2/oc1.py` |
| 9 | Study 2's analysis code | `analyze_study2()` **[G3b: hash]**; **[E1: OC4 (P2-N6)]** |
| 10 | The 17 Study 2 role prompts | `prompts/v2/study2/`, `config/study2.lock.json`; **[E2: D8]** |
| 11 | Study 3a: needs, arms, outcomes, scoring, the blinded check, the run tool | `needs_3a.json` **[OP, P2-b]**, `runs_v2/study3a.py`, `runs_v2/study3a_run.py`, `eval_v2/study3.py`, `study3a_check.md`, `config/study3.lock.json` |
| 12 | Study 3b: pools, k, retrieval, canary, near-duplicate threshold | `templates_v2/`, `runs_v2/study3b.py`, `config/study3.lock.json` **[G3b: the strict rebuild (D12)]** |
| 13 | Model scope | §2 **[OP, P2-e]** |
| 14 | Study 3a's interval | **[OP, item 13 (D14)]** |
| L1–L3 | L-gate v2 over Studies 2 and 3; the pools in the L-gate; the Study 2 lock | `reports/lgate_v2.json`, `config/lgate_v2.json`, `config/study2.lock.json` |

## 11. Decisions this text depends on

**Pending operator decisions** (each is a placeholder above):

- P2-b: the logged search certifying Study 3a's 10 unsatisfiable needs.
- P2-c: Study 3's fragment-audit rule and its eight other design judgments.
- P2-d: who retrieves and hashes Study 3a's licence texts.
- P2-e: the model scope's wording, with item 11.
- Item 13: the paired interval, which Study 3a's differences take.
- S1: the signatures on Study 2's base prompts, partitions, GoalSpecs and burn-in configurations.
- OD-14 (at G3): the design size, which fixes Study 2's runs and Study 3b's prompts.

**Pending agent work:** the GoalSpecs' compile (E1), D8 (E2's prompt review), OC4's join (E1), DM1b's occluder (E1), D9's held-lock wording
(E1), the Study 3b prompt rule and the canary probe (E1), the strict pool rebuild (E1, after the freezes).

**Already decided, not blocking:** DEC-43 (Claude Haiku 5.5 for every role), DEC-45 (run caps raised within US$100 a month), D1 (640k), D4 (OC1's
rule), D6 (five owners), D7 (the pre-merge review's fixes; findings 1, 3 and 7 kept as §7's design judgments), DEC-48 and DEC-53 (agents draft the
task sets, the operator signs).

---

## Open questions

1. **The design judgments of checklist §3.3** (Study 2's entry point, OC3's pooling, OC5's slope, Q2-H2 to Q2-H5's readings, Study 3a's
   denominators, Study 3b's unit) are written into §6 as the code has them; the manager has not yet settled them. A change there changes §6.
2. **Study 2's order.** The campaign interleaves Study 2 with Study 1 but no rule orders Study 2's own instances and organisations. A seeded
   order like Study 1's (instances as blocks, organisations in a random order within each, seed 20261004) is the obvious candidate; it needs an
   owner (lane C's harness) and a line here.
3. **Study 3b's prompts.** 06 says 24 Track G prompts (12 at S-mid and below) without saying which. Taking the first six (three) super-blocks of
   Prereg-1's Track G order keeps family × robot balance; it needs a rule and a generator before the freeze.
4. **The canary probe.** 05 §8.4 names an active probe; only the passive scan of planner replies is built. Either build the probe (a
   development-only call per family, scored by similarity) or state here that the canary is the passive scan.
5. **Readings by reference or in full**, as Prereg-1's open question 1: this draft states Q2-H1's rule in full and the other readings by
   reference to 01.
