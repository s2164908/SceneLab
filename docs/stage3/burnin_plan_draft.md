# Study 1 burn-in: plan and dry run (DRAFT, 23 Oct 2026)

Lane C, an AI agent, at the manager's request, on main 7eefb32 (train (d)). This is S3-B18's "dry run on burn-in
ledgers" (07 §5.4, W5). The campaign harness (`scenelab campaign-v2`, `docs/stage3/campaign_v2.md`) builds the burn-in
schedule from what exists today and projects its cost. No launch was made and no model was called. The artifacts are
in `artifacts/burnin-dry-run-2026-10-23/` (`task_set.json`, `order.json`, `config.json`, `schedule.json`,
`projection.json`, and the Track R clean prompts in `prompts/`), produced by `scripts/burnin_dry_run.py`.

## In plain terms

- **What burn-in runs** (06 §8.4): 6 dev Track G blocks (3 per family) × MA, MA-static, S\*-struct and S\*, plus 2 of
  the 4 dev Track R variants × A, B×3 and MA-verdict. It never uses D11 or D12. The harness adds:
  - each Track R block's precompute;
  - the derived arms: MA-1shot and C1-exec-matched per Track G block, and B(k = 1) per Track R block.

  That is **46 slots: 30 runs, 14 derived arms and 2 precomputes.**
- **Cost at the smokes' measured times** (an in-loop job about 152 s; a replay call 85 s shared plus 67 s a seed):

  | Scenario | Jobs | Worker-hours | Hours holding the worker lock | Model spend |
  |---|---|---|---|---|
  | Typical execution counts | 326 | about 10 | about 14.5 | about US$3.3 |
  | Every run to its execution cap | 436 | about 15 | about 22 | about US$7.7 |

  Disk is 17–22 GB.
- **Re-runs are the large uncertainty.** A slot that fails for infrastructure runs again whole.
  - Editor hangs and the "Scripts have compiler errors" flake alone add about 5 re-runs (+2.2 h, 15 %). That is above
    07's +10 % allowance.
  - A provider outage at the smokes' one-in-80-calls rate adds about 9 more (+4.1 h). That rate rests on a single
    event: at 1 in 400 it would be 1.5 re-runs (+0.7 h).
- **Calendar:** with half the worker (the fair turns while another lane runs) burn-in takes about 1.8 days typical, or
  about 4 cap-bound including re-runs. With 90 % of the worker it takes about 1–2.3 days. 07 gives it W5 (apartment
  from Mon 30 Nov, yard from Thu 3 Dec), so it fits with room.
- **It cannot start yet.** The dev Track G GoalSpecs are not compiled, and the dev Track R ones are unreviewed drafts.
  The template-affecting operator decisions are open. The single agents and prevalence are finishing their smoke. The
  blockers are listed below.

## The burn-in campaign as built

**The task set (`task_set.json`).**
- **Track G:** RA's six dev prompts (DEV-AJ-1, DEV-AJ-2, DEV-AH-1, DEV-YJ-1, DEV-YH-1, DEV-YH-2, from revision
  dbe0821 of `ra/track-g-prompts-draft`, in main since train (d)), each `dev: true`. Their GoalSpecs and prompt files
  are placeholders (`PENDING/...`) until the dev GoalSpecs are compiled and signed. They carry no balance pair; pairs
  are for the 40 Track G prompts.
- **Track R:** the dev variants with fixtures and clean scenes: dev-d3-apartment (D3, LINT-spec), dev-d6-apartment
  (D6, LINT-geom) and dev-d10b-apartment (D10b, EMERGENT). There is no D7 fixture (05 §8.1 names D3, D6, D7 and D10b;
  dropping D7 is item 8 of the operator bundle, `operator_decisions_2026-10-23.md`).
  - The task set holds **D6 and D10b**, as a proposal. 06 §8.4 runs 2 of the dev variants, and with D7 dropped
    three remain. dev-D3 is not missing from an input: E2's compile r3 has it, and its clean scene is a valid root.
    It is left out for its class:
    - D3 is LINT-spec, which 05 §8.3's lintability stratum reports descriptively only (3 of the 16 tasks);
    - D10b is EMERGENT and D6 LINT-geom, the two analysed classes (6 and 5 tasks);
    - burn-in sets s, g, r, p01 and the caps, and these two put both analysed classes into it.

    Taking all three is a design judgment against 06's "2 of the 4". It adds one Track R block (5 slots: precompute,
    A, B×3, MA-verdict, B(k = 1)): typically 25 jobs, 1.1 lock-held hours and US$0.15 more (cap-bound 32 jobs, 1.5 h,
    US$0.39), and 0.1 to 0.3 calendar days.
  - Each task takes E2's compiled GoalSpec (`docs/stage3/tasks_e2/track_r_apartment_draft/compiled/dev-D*/goal.json`,
    compile r3: the clean scene is a valid root under it) and its clean prompt from that folder's
    `clean_prompts.json`, written to `prompts/` beside the artifacts. Both are drafts until the operator's review.
  - The yard's dev fixtures (dev-d2-yard, dev-d9-yard) are not dev Track R variants in 05 §8.1, so they are not used.
  - Nothing of D11 or D12 is in it.

**The order (`order.json`, seed 20261004),** built by the harness: `scenelab campaign-v2 order --burn-in`
(`build_order(..., burn_in=True)`).
- The campaign's rule keeps as many super-blocks as the smallest family × robot stratum has prompts. RA's dev split is
  2/1/1/2 across the strata, so it would keep one super-block of four and drop two dev prompts.
- Burn-in is never reported, so its order keeps every dev prompt once:
  - super-blocks run as deep as the largest stratum: super-block 0 holds one prompt from each stratum, super-block 1
    the second prompt of the two strata that have one (DEV-AJ and DEV-YH);
  - the strata in a seeded order within each super-block, and each block's cells in a seeded order;
  - the two Track R blocks at evenly spaced positions, in burn-in's cells (A, B×3, MA-verdict).
- The order refuses a super-block cut and any task that is not a development task.
- 07 sequences the apartment first (from Mon 30 Nov) and the yard from Thu 3 Dec, and provisional s, g and r come from
  the apartment burn-in on Fri 4 Dec. The order interleaves the families. If that sequencing holds, burn-in runs as two
  campaigns, the apartment's (its three dev prompts and both Track R variants) and then the yard's, each ordered with
  `--burn-in`.

**The config (`config.json`).**
- `mode: burn-in`, `design_size: burn-in`, and `expected_models: ["claude-haiku-5-5"]`.
- The caps are the planning values, which burn-in itself replaces at G3:
  - the job timeout 230 s, used only to size the worker-second caps; burn-in enforces no job timeout, because it
    measures the jobs that set it;
  - the in-loop wall at its 100-minute floor.

**The schedule (`schedule.json`).** 46 slots, schedule sha256 `1d12800a…`. The harness's own `campaign-v2 schedule` on
`config.json` rebuilds the same hash.

| Slots | Kind | Cells or arms | Jobs per slot (typical / cap) |
|---|---|---|---|
| 24 | run, Track G | MA, MA-static, S\*-struct, S\* × 6 blocks | 10 / 14 (4 or 8 executions, then 6 replays: burn-in replays as S-full, so all four cells carry DVC-heldout) |
| 6 | run, Track R | A, B×3, MA-verdict × 2 blocks | A 4 / 6; B×3 10 / 11; MA-verdict 7 / 11 (3 DVC replays) |
| 12 | derived, Track G | MA-1shot and C1-exec-matched × 6 | 3 (C1 runs none when its selection is MA's own) |
| 2 | derived, Track R | B(k = 1) × 2 | 3 |
| 2 | precompute | each Track R block's seeded root | 1 |

The harness's own projection (`projected_jobs`, 06 §2.2's counts) is 436 jobs: the cap-bound case.

## Projection (`projection.json`)

**Inputs, all measured on 23 Oct:**
- **Job times:** an in-loop job 152 s (p50 of smokes 1 and 2; p99 172 s); a replay call's shared part 85 s and each
  seed's PlayMode 67 s (smoke 2's `replay_shared_s`); a precompute 175 s.
- **Lock-held time per worker time:**
  - 1.55 for the model-driven cells (the model's turns between executions; smokes: MA 1.54 to 1.67);
  - 1.15 for A and B×3 (A 1.11, B×3 1.19);
  - 1.05 for the replay-only slots (B(k = 1) 1.05).
- **Typical execution counts:** MA-family and single-agent cells 4 (MA ran 4 and 3), A 1, B×3 7. Caps are 06 §3's.
- **Calls:** typically MA-family 15 (13 and 16), A 2 (1), B×3 10 (10), S\* and S\*-struct 30 (S\* made 27 before its
  hang). Caps are 06 §3's: 45, 8, 18 and 60 turns.
- **Price:** US$0.0055 per call (US$0.227 over 67 calls in smoke 2).
- **Disk:** 51 MB per job (smoke 2).
- **Infrastructure rates:**
  - an editor hang in 0.22 % of test launches over the week, 0.5 % since 22 Oct 12:00 (lane C's scan);
  - the compiler-errors flake in 0.39 % of launches (7 of 1,808 stage 3 launches);
  - a provider outage in 1 of 80 calls across both smokes. This rests on one event; its 95 % interval runs from about
    0.03 % to 7 %.

| | Typical | Cap-bound |
|---|---|---|
| Slots | 46 | 46 |
| Jobs | 326 | 436 |
| Worker-hours | 10.0 | 14.6 |
| Lock-held hours | 14.5 | 21.6 |
| Model calls / US$ | 594 / 3.3 | 1,402 / 7.7 |
| Disk | 16.6 GB | 22.2 GB |
| Expected re-runs (hang 0.22 % / 0.5 %) | 13.6 / 15.6 | 35.5 / 39.9 |
| Extra lock-held hours from re-runs | 6.1 / 7.0 | 25.1 / 28.1 |
| Calendar days at 50 % / 90 % of the worker (with re-runs) | 1.8 / 1.0 | 4.1 / 2.3 |

**Re-runs by cause** (typical case, hang 0.5 %):

| Cause | Expected re-runs | Extra lock-held hours |
|---|---|---|
| Unity only (hang + flake) | 5.4 | 2.2 (15 % of 14.5 h) |
| Provider outage at 1 in 80 calls | 8.7 | 4.1 (28 %) |
| Provider outage at 1 in 400 calls | 1.5 | 0.7 (5 %) |
| All (hang 0.5 %, flake, outage 1 in 80) | 15.6 | 7.0 (48 %) |

A slot's chance of needing a re-run is highest for the single agents (0.41 typical: about 30 calls and 30 launches) and
the MA family (0.29); A and the replay-only slots sit at 0.04–0.08.

**What this means for the size rule** (07 §6.3, KD10: the largest design whose demand "including the +10 % re-run
allowance" fits 0.8 × C):
- The Unity causes alone already exceed +10 %.
- The provider-outage rule, which re-runs the whole slot on a single indeterminate call, could triple the allowance if
  the smokes' rate held.
- Burn-in measures both:
  - the integrity report's v2 section counts infrastructure failures by reason and editor hangs per attempt;
  - the burn-in ledger gives the outage rate per call.

  G3 should set the allowance from those counts, not from +10 %.

## What blocks the start

1. **The dev Track G GoalSpecs.** They are compiled from RA's DEV records by the audit lane's v2 goal compiler (being
   fixed), then the operator signs them with the dev prompts. Bundle item 19, the close-pass limit (F1 of the Track G
   checks), must be decided first: the compiled OB-PROX needs it. Bundle item 10 (who writes the task sets) covers
   RA's drafting of the dev prompts.
2. **The two dev Track R variants.** Choose 2 of D3, D6 and D10b (the task set proposes D6 and D10b, the analysed
   lintability classes; above), or all three as a design judgment; D7 has no fixture and its drop is bundle item 8.
   Their seeded roots exist (`fixtures/v2/defects/`); their compiled GoalSpecs and
   clean prompts are E2's drafts (compile r3) and wait for the operator's review.
3. **Operator decisions that change the template or the gates** (the operator bundle of 23 Oct; HANDOFF §6). These
   should come before burn-in: burn-in sets the timing, the caps and the shader-cache entries G3's lock pins, and a
   later template change repeats them.
   - door width 1.2 m on Jackal doorways (bundle item 1);
   - the Jackal's threshold flip (item 2);
   - indoor shadows, or moving D1 and D16 to the yard (item 4);
   - the required-view gate: RV-1, RV-2, CAL5 and the yard's CAL4 run (item 5; no template fix: every bound task's
     `doorway_fixed` reads 0.512 against RV-1's 0.25);
   - un-deferring DM6 (item 6);
   - the humanoid at curbs (item 7);
   - r_h at G1b.
4. **The owed smoke.** S\*, S\*-struct and prevalence had not completed a smoke (smoke 2's S\* hit an editor hang and
   then a provider outage; S\*-struct and prevalence were cut by the chunk cap). Smoke 3 runs those three slots on main
   7eefb32, which has lane A's `masking_events` change to the single-agent runners (started 23 Oct 15:43, on the
   manager's go).
5. **The burn-in order:** the harness builds it (`campaign-v2 order --burn-in`), so burn-in starts from its task set
   and one command. Only the apartment-first question above is open.
6. **Caps and the timeout.** Nothing is left unset that burn-in needs:
   - the job timeout and the in-loop wall are burn-in's outputs;
   - the US$10 run cap and the per-cell call and turn caps are set;
   - burn-in sets the S\* variant and masking policy (06 §8.4); it runs the current native-tool S\* with masking only
     on overflow.

   The config's `expected_models` makes a served-model change ATTENTION during burn-in too.
7. **Running it.** A daemon campaign file for the v2 harness (`"harness": "v2"`, display `:2`), or chunks by hand,
   on the manager's go. Burn-in shares the worker by fair turns with whatever else runs.
8. **Not in this plan:** the other W5 pre-campaign items, which are separate jobs and not campaign slots: the
   determinism replays (05 §13), validation and calibration captures, and the DEC-9 re-run if still owed.

## Reproducing the dry run

```bash
git show 7eefb32:docs/stage3/tasks/track_g_template_records.json > /tmp/records.json
uv run --frozen python scripts/burnin_dry_run.py --records /tmp/records.json --out artifacts/burnin-dry-run-2026-10-23
uv run --frozen scenelab campaign-v2 order --task-set artifacts/burnin-dry-run-2026-10-23/task_set.json --burn-in --write /tmp/order.json
uv run --frozen scenelab campaign-v2 schedule --config artifacts/burnin-dry-run-2026-10-23/config.json --out /tmp/burnin-raw
```

The script takes its order from the harness, so the second command writes a byte-identical `order.json` (sha256
`9e3f9b5e…`), and the third rebuilds the same schedule and writes nothing else. Re-run the script
on the signed dev records once they exist; the projection's inputs are constants at its top.
