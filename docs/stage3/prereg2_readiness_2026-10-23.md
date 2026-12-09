# Prereg-2 readiness: a dry run (snapshot, Fri 23 Oct 2026)

**Aimed at G3b, Fri 8 Jan 2027:** the second preregistration, covering Study 2 (organisations of the construction
agents, Q2-H1 to Q2-H5) and Study 3 (3a asset grounding, Q3-H1; 3b exemplar retrieval, Q3-H2). Lane A (an AI agent,
as E1) wrote it at the manager's request.

- **Read-only.** Nothing was fixed. Each item gives what 06 or 07 asks, what exists, and the gap or the decision.
- **The state read:** main at 7eefb32, plus lane A's `ws-g/deviation-analysis` (2698c58, with lane C's 4dd0f29f) and
  HANDOFF §6 and §7.

**Sources:**
- 06 §2.1, §3, §4.3, §8.1, §8.4, §11 and §13;
- 07: S3-B21, S3-B22, S3-B37, the Prereg-2 package, G3b, RK18;
- 01 and 04 §7 (Q2-H1 to Q2-H5, OC1 to OC5);
- 03 §4.5 and §7.4;
- `docs/stage3/study3/README.md` and `artifacts/study2-dry-runs-r1/`.

## 1. What Prereg-2 freezes (06 §8.1) and where each item stands

| Frozen item | Exists | State |
|---|---|---|
| **Study 2: RoleWriteMap**, Hi-obj's included | `runs_v2/study2.py`, `contracts/v2` write maps | Built, verified offline and by one dry run per organisation (21 Oct). Hi-obj makes one owner per *seed* object, 6 for the apartment, where 03 says N = 5 (§4, D6) |
| Events | the DiffEngine's typed events | Built; shared with Study 1 and frozen by its lock at G3 |
| Orchestrators and build tag | SC, Fn, Hi, Hi-obj, Hy, Hy−inv | Built. **No Study 2 tag yet.** The shared-module byte-identity check (`scripts/study_shared_modules.py`, in CI) re-verifies Study 1's lock at G3b |
| Information rule | 03 §4.4: every role reads the whole draft, the route corridor, light poses and the other objects' boxes | In code. The pre-merge review's open findings touch it (§4, D7) |
| Zone partitions Z1–Z3 | 05 §8: "reference partitions into zones Z1–Z3" per base prompt | **Missing.** There are no Study 2 base prompts and no partitions (§3) |
| Wall rule | 06 §8.4: max(100 min, the slowest organisation's burn-in p90 × 1.15) | **No code** computes it (§2, P2-N7) |
| Q2 hypotheses, single primary estimate | 01, 04 §7, 06 §2.1: OC1-dynamic, Hi vs Hy at N = 30, instance by instance | **No code, no operational OC1** (§2, P2-N1; §4, D4) |
| **Study 3a:** needs, arms, outcomes, scoring rules, blinded check | `docs/stage3/study3/needs_3a.json` (40, DRAFT); `runs_v2/study3a.py`; `blind_cards` | Arms and the blinded-card package are built, and a dev run was made (US$0.033). The 10 unsatisfiable needs await the operator's logged search. **No scoring code** (P3-N1) |
| **Study 3b:** pools, k, retrieval code, canary | `exemplars/study3b/*.json`, `templates_v2/`, `runs_v2/study3b.py`, `config/study3.lock.json` | Built. The pools are drafts until the catalogue and constants freeze, rebuilt `--strict` then. 7 of 7 smoke builds pass. **No analysis** (P3-N2) |
| **Package** (07): runner refuses Study 2/3 configs before Prereg-2 | `campaign.build_schedule` refuses an S2 or S3b block without `prereg2_sha256` | The schedule refuses, but the **Study 2 and 3b runners are TODO(Prereg-2)** (`campaign_runners.py`, §3). No Study 3a run tool exists outside the dev script, and it has no refusal. **No Prereg-2 checklist and no package manifest** (`prereg1_package.py` covers Prereg-1 only) |

## 2. Code gaps in the analysis (`analyze_stage3` and around it)

Today the analysis computes Study 1. For Study 2 it gives each run's OC2, AC and CM1–CM2 (`run_metrics`), and nothing
organisation-level. For Study 3 it gives nothing.

**Study 2:**
- **P2-N1. OC1 and Q2-H1** (the single primary estimate) are not computed.
  - OC1 is "cross-group conflicts, static vs dynamic" (04 §7). The design note's M1 lists four criteria:
    - penetration > 0.01 m at t = 0;
    - robot–prop contact;
    - a blocked route;
    - a shadow failure whose occluder belongs to another group.
  - The note itself says attribution "is inference and needs an inspector extension".
  - Q2-H1 is OC1-dynamic for Hi vs Hy at N = 30, shown instance by instance (9 pairs at S-full and S-plus, 3 at S-mid
    and S-lean, 2 at S-min), with a directional sentence only if every instance agrees in sign.
  - Needs: a frozen rule (D4), then code that attributes each conflicting subject to its owning role through the
    RoleWriteMap and the zones.
- **P2-N2. OC3** (cost per DVC-valid scene; successes per 1k tokens) per organisation × N: not computed.
- **P2-N3. OC5** (slopes with N, 5 against 30) and **Q2-H3**: not computed.
- **P2-N4. Q2-H2, Q2-H4 and Q2-H5** (sign counts and paired differences: OC2 for Hy against Hy−inv and Hi; SC against
  every decomposition at N = 5; Hy best at N = 30): not computed.
- **P2-N5. Table 2** (06 §13: OC1 static and dynamic by organisation × N with every instance; OC2; OC3; AC; CM1–CM2):
  not built.
  - **Lane A's own bug, for the fix pass:** `versions.primary_records` takes version 1 of *every* study, so a Study 2
    record would enter Study 1's primary analysis and its Table 1 as a cell row.
  - The primary set must be Study 1 version 1. Study 2 needs its own entry point.
- **P2-N6. OC4** (MAST codes): needs the coded inputs (the FM and MAST codebook; agent coders under DEC-31). No code
  joins the codes to the runs.
- **P2-N7. The Study 2 wall rule** from its burn-in: no code. The campaign's timing report gives job p50/p90/p99, but
  not the per-organisation run-wall p90 the rule needs.
- **P2-N8. OC2 for Hy** classifies notified children by spec hash, which is ambiguous when two units produce one spec
  (HANDOFF §7).

**Study 3:**
- **P3-N1. 3a scoring:** none. 06 §11 asks for:
  - licence-claim accuracy (primary) over the proposals that claim, with each arm's claim rate;
  - the unverifiable-claim rate;
  - abstention correctness on the 10 unsatisfiable needs;
  - each against the checkers' verdicts joined back through `blind_cards`' key: paired risk differences with Newcombe
    95% intervals, the unit being the need.
- **P3-N2. 3b analysis:** none. Needed: first-pass static and dynamic validity per root build, the unit being the
  prompt with its roots averaged, paired across arms; the contamination canary; the near-duplicate rate.
  `runs_v2/study3b.py` writes the per-root build records these would read.
- **P3-N3. Item 13 applies here too.** 06 §11 names Newcombe for 3a. Item 13 (E1 to E3) settles that seam,
  `confirmatory.paired_interval`; Prereg-2 should state which interval Study 3a uses.

## 3. Harness, task set and burn-in

- **H1. Runners.** `campaign_runners.py` has no Study 2 and no 3b runner (TODO(Prereg-2)), and the harness refuses a
  schedule while a runner is missing. So neither Study 2's burn-in nor its campaign slots can run. Study 2 interleaving
  (`study2_from`, 1:1 by worker-seconds) and the Prereg-2 refusal are built and tested.
- **H2. Study 2's task set is missing.**
  - 06 asks for 3 base prompts × N ∈ {5, 30} objects on `apartment_v1` with the Jackal, each with its reference
    partition into zones Z1–Z3.
  - Nothing is in the repository: no prompts, no partitions, no task records. The dry runs used the dev apartment
    prompt.
  - Whether the apartment holds N = 30 catalogue objects with a working route is untested.
  - Who writes them (05 §8; E2 writes the role prompts) needs naming.
- **H3. Study 2's burn-in** (06 §8.4; 07 S3-B22): 4 runs, Mon to Tue 11 to 12 Jan, after Prereg-2, "on configurations
  outside the reported base-prompt instances". It sets only the wall and harness fixes, and its acceptance is Tue
  12 Jan. It needs:
  - the 4 configurations, which are not defined (D10);
  - the Study 2 runner (H1);
  - burn-in mode with `prereg2_sha256` set (schedule-side, supported);
  - the wall computation (P2-N7).
  - **A risk:** the r3 dry run `fn-r3` hit the 100-minute wall after waiting 88 minutes for the worker lock. The
    campaign daemon holds the lock per slot, so the burn-in should run under the daemon, or its wall reads lock waits.
- **H4. Study 3a's run tool.** 3a is model calls only, in W11, outside the campaign. Only `scripts/study3_dev_run.py`
  exists. A run tool that refuses before Prereg-2, logs all 120 proposals and writes the blinded package is still to
  build.
- **H5. 3b in the campaign:** 144 builds (72 at S-mid and below), W12 to W13, after Study 1. It needs the 3b runner
  (H1) and the size-dependent build count in the schedule.

## 4. Decisions still open (for the operator or the manager)

| # | Decision | Due | Notes |
|---|---|---|---|
| D1 | **Study 2's construction output budget.** At 320k under DEC-45, Hi bound it in round 2 (`hi-r3`: 338k, so its next round got no construction budget), and Hi-obj ended just past it (333k) | before the Study 2 tag | Raise it again, the same in every organisation, or keep it and report Hi as cap-bound. The budget is in the frozen caps. The manager may raise caps under DEC-45 within the US$100/month guard |
| D2 | **The 40 Study 3a needs:** the operator's logged search of the Tier-1 sources certifies which 10 are unsatisfiable (HANDOFF item 14(b)) | before Prereg-2 | 10 are marked as candidates in `needs_3a.json` |
| D3 | **Study 3's nine design judgments** (`study3/README.md`), above all the **fragment audit rule** (no. 3): geometry and catalogue defaults are listed per constant, and only opening widths and the light rig are scanned. Also `exemplar_pools` in `config/lgate_v2.json`, false until the freeze | before Prereg-2 | HANDOFF item 14(c) |
| D4 | **OC1's operational rule:** which gate failures count as conflicts, static against dynamic, and how a conflict is attributed to two groups (owning roles through the RoleWriteMap and zones). Also how M1's shadow-occluder test is done without an inspector extension | before Prereg-2 | The primary estimate rests on it (P2-N1) |
| D5 | **Study 2's base prompts, N = 5 and 30, and the Z1–Z3 partitions:** who writes them, the N = 30 feasibility check, signatures and hashes | before Prereg-2 | H2 |
| D6 | **Hi-obj's owners:** one per seed object (6 in the apartment), or 03's N = 5 | before the Study 2 tag | HANDOFF §7 |
| D7 | **The pre-merge review's open Study 2 findings** (HANDOFF §7), to fix or state in Prereg-2. The last one confounds Hy against Hy−inv, the contrast of Q2-H2. | before the Study 2 tag | See the list below |
| D8 | **The 17 Study 2 role prompts** (`prompts/v2/study2/`, drafted by the manager on E2's behalf): E2's review and the L-gate v2 scan | before the Study 2 tag | Like Study 1's prompts |
| D9 | **The wall rule as 06 §8.4 states it,** and that the burn-in runs under the daemon's held lock | Prereg-2 | H3 |
| D10 | **The 4 Study 2 burn-in configurations** "outside the reported base-prompt instances" | Prereg-2 | H3 |
| D11 | **Study 3a's checking:** RA and RB check all 120 proposals, blind to arm (agent lanes under DEC-31). The operator retrieves and hashes the licence texts (about 10 h) | Prereg-2 states it; W11 runs it | The model scope follows DEC-43's amendment wording |
| D12 | **Study 3b's pools:** rebuilt `--strict` after the catalogue (G1c, G2b) and constants (Prereg-1) freeze. k = 4, the canary ("FloorPlan1", "small_house") and the near-duplicate threshold (0.1) confirmed | before Prereg-2 | README items 5, 8, 9 |
| D13 | **Model scope in Prereg-2:** Studies 2 and 3 run Claude Haiku 5.5, and the claims are scoped to it (DEC-43's amendment applied to Prereg-2) | Prereg-2 text | As Prereg-1's D1 to D4 |
| D14 | **Item 13's interval for Study 3a's paired differences** (P3-N3) | with item 13 | |

**D7's open findings, from HANDOFF §7:**
- the refine child gets only advisory findings;
- the organisations are not told that a child is a refine;
- `_can_call`'s loose comparison against the cap;
- `RunScheduler.roots` defaults to 3;
- nothing checks that the caps' cell is the organisation's;
- Hy and Hy−inv spend the event budget on draft-stage requests;
- notifications go in role order and never exclude the sender;
- no SceneSpec or ScenePatch schema is sent to the roles;
- the catalogue block omits `physics_materials` and `tiles`;
- the evolution prompt promises a pointer allowlist `child()` never sends;
- **the snapshot is taken after the top-level plan,** so Composition's own repairs notify nobody. This is the one that
  confounds Hy against Hy−inv.

## 5. The gaps that matter most

1. **Study 2's primary estimate has no rule and no code.** OC1's operational definition (D4) and its computation
   (P2-N1) are both missing, and Q2-H1 rests on them.
2. **Study 2 and 3b cannot run in the campaign.** Both runners are TODO(Prereg-2), so the 4-run burn-in on 11 to
   12 Jan (H3) cannot happen. Neither can the slots (H1) or the wall rule (P2-N7). Study 3a also lacks a run tool (H4).
3. **Study 2's task set does not exist.** That covers the 3 base prompts × N ∈ {5, 30}, the Z1–Z3 partitions and the 4
   burn-in configurations (H2, D5, D10). N = 30 feasibility is untested.
4. **The Study 2 and 3 analysis is absent:**
   - OC3, OC5, Q2-H2 to Q2-H5 and Table 2;
   - 3a scoring and 3b analysis;
   - lane A's partition bug, which would mix Study 2 records into Study 1's primary analysis (P2-N2 to P2-N5, P3-N1,
     P3-N2).
5. **Open decisions block the Study 2 tag and Prereg-2:**
   - the construction budget that Hi binds (D1);
   - the needs certification (D2);
   - Study 3's nine judgments, the fragment audit rule above all (D3);
   - Hi-obj's owners (D6);
   - the review's Study 2 findings, the Hy against Hy−inv snapshot confound among them (D7).

There is also no Prereg-2 checklist or package manifest yet. Prereg-1's (`prereg1_checklist.md`,
`scripts/prereg1_package.py`) are the template.
