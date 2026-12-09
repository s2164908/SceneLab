# Analysis dry run on the real campaign-v2 smokes (r1, 23 Oct 2026)

**Dev data, never reported.** Lane A (an AI agent) ran `analyze_stage3()` end to end on the campaign-v2 ledgers and
records that exist, at the manager's request. This is S3-B20's "recompute-equality on burn-in data", done early. It
used no model and no Unity; everything ran offline from the stored records and evidence.

## What ran

| Smoke | Raw directory | Run records | Derived | Deviations |
|---|---|---|---|---|
| 1 | `/data/scenelab-evidence/stage3-burnin-smoke-2026-10-23/raw` | 1 (MA, Track G) | MA-1shot | none |
| 2 | `/data/scenelab-evidence/stage3-burnin-smoke2-2026-10-23/raw` | 3 (MA, A, B×3; Track R) | B(k = 1) | none |
| 3 | `/data/scenelab-evidence/stage3-burnin-smoke3-2026-10-23/raw` | **none yet** | | |

Smoke 3 had no run record at the time: its one S\* slot failed its first attempt (`the EditMode launch exited 1`), and
attempt 2 was in progress. Re-run the dry run on it when lane C's single-agent chunk lands.

**Commands** (design size assumed S-full, since burn-in has none):
- `scripts/analyze_stage3.py` itself, with `--ledger`;
- `scripts/stage3_threshold_sensitivity.py` on each smoke (`thresholds-smoke*.json`);
- `scripts/analysis_dryrun.py --raw RAW --manifest fixtures/v2/defects/manifest.json --threshold-sensitivity …`
  (`smoke.json`, `smoke2.json`).

The dry-run script runs the full analysis, then every section on its own with the inputs the analysis would give it.
It classes each section as computed, not run (with its reason), refused (with its message) or crashed, and it flags
computed sections whose counts are all zero.

## Results

- **Recompute-equality holds on every record.** The 4 run records and 2 derived records (MA-1shot, B(k = 1)) all
  recompute equal.
- **Threshold self-check:** it reproduced all 12 stored DVC replay reports exactly without an override. No variant
  flips any run's DVC.
- **The full analysis refuses both smokes, as it should.** A smoke is partial: smoke 1 has one cell, and smoke 2 has
  Track R only. The confirmatory contrasts refuse a block without both runs (06 §4.1: every started run is in the
  denominator).
  - Smoke 1: `C1: MA-static has no DVC for blocks ['dev-apartment-canonical-g']`.
  - Smoke 2: `C1: no Track G block to test`.
- **Every section** either computes, says "not run" with its reason, or refuses with a message naming what is missing.
  None crashes. Every empty section now says why.

| Section | Smoke 1 | Smoke 2 |
|---|---|---|
| confirmatory, table1, null_power | refused / not run: needs the confirmatory result | same |
| prevalence_arm | not run: no prevalence-arm record | same |
| h_e_estimands | computed | computed (0 runs; rates null) |
| pc_r | computed: not run, no MA-static on Track R | same |
| track_r_repair | not run: needs the control bands | same |
| derived rows | computed (MA-1shot) | computed (B(k = 1)) |
| c1_execution_matched | refused: no C1-exec-matched record | not run: no Track G block |
| cap_bound_exclusion, thresholds | refused: missing comparator | refused: missing comparator |
| dvc_heldout | refused: no MA-static | not run: no Track G block |
| c2_token_matched | not run: no block with both runs | same |
| dvc_all | not run: needs rater session 1's demotions | same |
| h_w, h_s, h_g | computed, with "no block where both ran" | h_w the same; h_s and h_g computed |
| conformance | computed, noted: no child records its events or a prediction | same |
| h_c / h_k | not run: needs task features / no S\*-struct stratum | same |
| t_first, idr, h_r, h_n, denied repeats | computed | computed |
| strata, continuous_metrics, run_metrics | computed | computed |
| study_versions | computed: S1 v1, no deviation | same |

## Findings, and what was fixed (lane A's code, on `ws-g/deviation-analysis`)

1. **A crash, not a refusal.**
   - On smoke 2 (Track R only), `confirmatory.contrast` raised `KeyError: 'MA-static'`. A cell absent everywhere and an
     empty block list reached a dictionary lookup.
   - Now an absent cell over no blocks is an empty contrast, and `evaluate` refuses a missing track by name
     (`C1: no Track G block to test`).
2. **A crash in the strata.** `strata._by_key` read a comparator's outcome on a block where it had none. The full
   analysis never got there, because C1 and C2 refuse first. A block without both runs is now left out of the strata.
3. **A silent failure in gap 8's version handling.**
   - A deviation names the schedule's block ids (`G00-dev-apartment`, a slot key's middle part), while records carry
     task ids (`dev-apartment-canonical-g`). So an `exclude` reopening would never have matched a record.
   - The analysis now maps each slot's block to its task from the `slot.json` beside each record
     (`versions.block_tasks`). A test covers it.
4. **A mislabelled "not applicable".**
   - Conformance said "MA states no predicted gate" on records written before `predicted_gate` existed. The MA family
     does state predictions.
   - It now says "not run: no child records a predicted gate (N children; a record written before 23 Oct carries
     none)". Events with nothing declared carry the same note. Cells that state no prediction keep "n/a".
5. **Silent empties are now labelled:**
   - a paired estimate over no block ("no block where both ran");
   - a contrast row over no block ("no block to compare": its 0 and p = 1 describe nothing);
   - the prevalence arm with no record;
   - H-K with no stratum;
   - the C1 execution-matched and DVC-heldout sections with no Track G block.

## For other lanes

- **Lane C, the records' newer fields.** The smoke records predate the 23 Oct fields, so these are all None:
  `protected_ids`, `declared_events`, `predicted_gate`, `masking_events` and `judgements`.
  - In the analysis: IDR is undefined, conformance is "not run", and Track R repair would refuse a run without
    protected ids.
  - The current runners fill them (`campaign_runners.py` sets `protected_ids`). Smoke 3's records will be the first
    that should carry them, so check them when it lands.
- **Lane C, slot versions.** The smoke 1 and 2 `slot.json` files predate `study_version`, and the analysis reads them as
  version 1, as designed. Smoke 3's `slot.json` carries it.
- **Lane C, the deviation dry run.** It should warn when a bump would split an in-progress block: the manager's
  judgment (a). The note is `lane-a-note-for-lane-c-deviation-split-warning.md` in the shared notes folder.
- **None for lane B.**

## Addendum: smoke 3 (23 Oct, evening)

**What ran.** `/data/scenelab-evidence/stage3-burnin-smoke3-2026-10-23/raw` holds three records, the first that carry
the 23 Oct fields:
- S\*-struct (Track G);
- S\* (Track G), whose first attempt was a `unity_crash`;
- the prevalence arm's MA-static root (`P00`).

Two dry runs were made on `ws-g/deviation-analysis`, with lane C's `lane-c/campaign-v2` (4dd0f29f) merged in for the
`root_proposals` field and S\*'s `calls_before` stamp:
- `smoke3.json`: the records as smoke 3 wrote them;
- `smoke3-with-fixture.json`: S\*'s record replaced by lane C's stamped fixture
  (`tests/eval_v2/data/smoke3_s_star_run_record.json`, rebuilt from the run's io log).

**Results.**
- **Recompute-equality** holds on all three records, and on the fixture.
- **Threshold self-check:** it reproduced 6 stored replay reports exactly (`thresholds-smoke3.json`). No variant flips a
  run.
- **The full analysis refuses smoke 3 at C1** (`MA has no DVC`): there is no MA run, as expected for a partial smoke.
- **No section crashes.**

| Check | Smoke 3 as written | With the stamped S\* fixture |
|---|---|---|
| **IDR** | computes: 0.0 for S\* and S\*-struct, none undefined (both records keep `protected_ids`) | same |
| **Conformance (events)** | computes: S\* 2 of 2 children mismatched, S\*-struct 2 of 3 (see below) | same |
| **Conformance (predicted gate)** | n/a for S\* and S\*-struct, correctly: neither cell states one | same |
| **H-R masking split** | S\*-struct: 3 steps, all **unmasked** (no masking event). S\*: 2 steps, all **unknown** (no `calls_before`) | S\*: 2 steps, **unmasked** |
| **S\*'s token axis** (`_token_ready`) | S\*-struct ready (5 of 5 executions stamped). **S\* not ready** (0 of 4) | **S\* ready** (4 of 4) |
| **Prevalence arm** | computes: 1 prompt started, no root executed (its root failed the pre-check), `root_proposals` not recorded (the record predates the field) | same |
| **Token-matched C2** | not run: no MA run on the block | same |

**Conformance's mismatches are the agents', not the code's.** Four children declared one event and made another.
- S\* twice declared `ROBOT_PARAMS_CHANGED`, and S\*-struct twice `PLACEMENT_CHANGED`.
- In all four, the DiffEngine computed `MOTION_CHANGED` from the specs.
- One S\*-struct child declared it correctly.

This is FM11's measure doing its job (dev data, never reported).

**Fixed on the way (lane A):**
- **The prevalence arm reports `root_proposals`:** per prompt, and pooled as prompts by 1, 2 or 3 proposals, or "not
  recorded". This follows the manager's ruling after smoke 3. The rate and its n are unchanged.
- **Two empties that were silent now say why:**
  - the continuous metrics with no MA run, or no other cell on an MA block;
  - a derived row with no parent run.

Smokes 1 and 2 were re-run with these labels (`smoke.json`, `smoke2.json`).

**Still for later:**
- **The first record carrying `root_proposals`** comes with the next prevalence run. Until then the count is tested on
  synthetic records only (`tests/eval_v2/test_prevalence_arm.py`).
- **S\*'s stamp comes in with lane C's fix.** A campaign record will carry it once that runner change (534718de) is on
  the worker.
