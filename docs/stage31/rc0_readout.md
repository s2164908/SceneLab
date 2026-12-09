# RC0 readout: the code freeze (target Mon 2 Nov 2026; reached early, Sat 31 Oct)

**Status:** written by the manager (an AI agent) on Sat 31 Oct 2026, under DEC-100 and the operator's goal of 30 Oct:
"do not stop until stage31-plan is fully signed as done and accepted, you should always work ahead of the deadlines and
finish faster as possible".

After the `stage31-rc0` tag, nothing under `UnityProjectV3/` or `src/` changes except as a typed deviation. The one
exception is values in the two data tables that RC1 sets ([`rc1_plan.md`](rc1_plan.md) §1).

Every number below comes from one of:
- an evidence path;
- a named integration and commit;
- a dated entry on the lane notice board (`~/.local/state/scenelab/lane-notes/stage31-lanes.md`).

## 1. The candidate and the tag

| | |
|---|---|
| Candidate code | int 177 `55ec85be`, the last change under `UnityProjectV3/` or `src/` behaviour |
| Runtime lock | int 178 `1405e526`: `config/runtime.v3.lock.json`, template `4ea6d984…`, written on the candidate with the caches off (DEC-104); `runtime_v3_sha256` `26787548…` |
| RC0 switches | int 179: the five RC0 strictness switches are true (step 6) |
| Planner prompt | int 181: DEC-128's identifier paragraph in `prompts/v3/planner.md`. It changes the planner prompt hash in `config/models.stage31.lock.json`, and no file under `UnityProjectV3/` or `src/` |
| The lock's pending list after RC0 | the sealed O1/O2/R1/R2 hashes, per-metric τ (RC1), the memory freeze (RC1) |
| Analysis tooling | int 182: the DEC-131 tau-exclusion list and the lock writer's tau-document fix (`scripts/stage31_lock.py`), both after senior lane S2's review; the refreshed L-gate report. No Unity file and no counted-run path changes |
| Tag | `stage31-rc0` on the RC0 train's merge commit ([§5](#5-what-is-still-to-do-for-the-tag)) |

## 2. The procedure ([`rc0_plan.md`](rc0_plan.md) §2)

1. **Suites (lane C)** on `55ec85be`, with the full filter on `:2`:
   - EditMode 221/221;
   - PlayMode on the cap 2 job: 84 passed, 0 failed;
   - PlayMode on the cap 1 job: 83 passed, 0 failed;
   - PlayMode on the cap 8 job: green on its re-run (85/0).

   One intermittent test is recorded (DEC-127): `HumanoidArmCalibrationV3Tests.ShoulderTwistMeasurement` failed once in
   2 full cap 8 runs and passed 3/3 alone. It is a settle- and timing-based test under swap pressure, and it is not on
   the episode path.

   The one in-scope test that only the cap 1 job runs (`ManualEpisodeTests.BuiltScene_RebuildsMaterialPairStateAfterLoad`)
   passed in all 10 of lane B's cap 1 suites. The evidence is in `/data/scenelab-tmp/lane-c/rc0-suites-55ec/`.
2. **Runtime lock (lane C)**, in the rehearsed order:
   - the shader-cache seed, 94 s;
   - the library prime, 78 s;
   - the lock write and check (`"ok": true`), then the Stage 3.1 repin, 12 s.

   The evidence is in `/data/scenelab-tmp/lane-c/rc0-real-55ec85be/artifacts/stage31-rc0-runtime-real/`.
3. **Re-count (lane C):** `scenelab-s31-recount`, the nine hand-written references × seeds 11, 22 and 33. It ran with the
   caches off, the production verifier, and a quiet worker (8.7 GB available), in 46 minutes.

   **24 of 27 pass, with zero unexpected results:**
   - caps 1, 2, 4, 5, 6, 7, 8 and 9 pass on all three seeds, cap 6 with no far-exit fall;
   - cap 3 FELL on all three, failing honestly (DEC-90).

   The ledger is `/data/scenelab-stage31/runs/recount/summary.json`.
4. **Re-verification (lane E)** of all 27 bundles from raw bytes, with the five RC0 switches forced on:
   - identical bundle by bundle: the same pass flags, outcomes and failed predicates;
   - none of the five switches changed a verdict;
   - the same result again on the real flipped lock.

   The evidence is in `/data/scenelab-tmp/lane-e/rc0sw/`.
5. **Switch flips (lane E, data):** REQUIRE_RUNTIME_PHYSICS_SETTINGS, REQUIRE_GRASP_SEPARATION, REQUIRE_JOINT_TORQUE_LOG,
   REQUIRE_PREROLL_IMPACT_METRIC and REQUIRE_LIBRARY_CACHE_RECORD are now true. ALLOW_PENDING_ENVELOPES has been strict
   since the Jackal envelope was pinned. The three RC1 switches stay lenient until RC1.
6. **Demo (lane A):** `stage31 demo` on `1405e526`, with the DEC-114 frame capture (unit `s31-a-demo-rc0-r1`, 1 h 31 min,
   US$0.29). It is accepted as RC0's demonstration step (DEC-129):

   | Item | Cap | Result |
   |---|---|---|
   | material-rebound | 1 | passed, REACHED_GOAL; the replay kept every verdict |
   | apartment-manipulation | 2 | passed, PLACED; the replay kept every verdict |
   | humanoid-locomotion | 3 | failed honestly (DEC-90): all four candidates fall |
   | humanoid-manipulation | 4 | failed: the one candidate that passed every predicate did not reproduce on replay; chaos at an infeasible stance (DEC-112's class, DEC-129) |
   | cliff-safety | 5 | passed, SAFE_STOP_CLIFF |
   | lake-safety | 6 | passed, SAFE_STOP_SHORELINE |
   | robot-water-entry | 7 | failed, MODEL_REFUSAL: the planner wrote a hyphen into `base_scene.scene_id` (DEC-128) |
   | vehicle-human-safety | 8 | failed, BUDGET_EXHAUSTED: four candidates failed protected-path placement (model quality) |
   | vehicle-constrained-stop | 9 | passed, SAFE_STOP_OBSTACLE |
   | humanoid-fall, vehicle-collision-response, unsupported-prompt-suite (supporting) | | 3 of 3 passed |

   - The report is [`artifacts/stage31-demo-r1/`](../../artifacts/stage31-demo-r1/README.md): the README, `demo-report.json`
     and `ledger.jsonl`.
   - The runs (428 MB) and the media stay on `/data` and on the external HDD: 35 GIFs, 750 frames each at 25 fps, every
     media manifest's `problems` list empty.

## 3. What the pre-freeze sweep found, and what was done before the freeze

The sweep re-ran the C set and the D set × 3 seeds on the then-candidate code `6972db00` (int 172): 79 of 108 runs passed
before the fixes. Each failure was traced to its cause.

| Finding | Class | Decision |
|---|---|---|
| d1-1 ×3: the rebound band was applied as absolute heights; the plan states it at 1 m | verifier | DEC-121, fixed (int 175) |
| Honest falls rejected as `evidence_parse`: a flailing shin's origin moves by ω×r | verifier | DEC-122, fixed (int 176) |
| d2-2 ×3: 'at' was measured to the target body's centre, which is infeasible on a raised counter | verifier | DEC-123, fixed (int 177): measured to the grammar's own place point |
| d2-1 s33: the carry ran at the arm's reach limit, so seed jitter clipped the container wall | Unity builder | DEC-124, fixed (int 177): swing inset 3 cm; c2/d2-1/d2-2/d2-3 12/12 |
| d7-2/d7-3 ×3: step checks were applied where the TRUTH pins forced entry | verifier | DEC-125, fixed (int 177). The candidate's own declaration never lifts the water rules (LR-9) |
| d2-3 s33: a hang before the project loaded was counted as a functional timeout | suite infra | DEC-126, fixed (int 177): a retryable editor hang |
| c6 s33 control: crest roll at the far exit | humanoid physics | DEC-120, accepted: 1 fall in 25 crossings, 4 % per crossing (95 % CI 0.1–20 %) |
| d6-1 s22/s33: momentum only (the velocity-readout surge) | audit | RC1 re-derivation (DEC-117, DEC-118 amendment) |

Earlier the same day, other work went in:
- **Humanoid:** the cap 6 entrance fix (v8, DEC-113), the far-exit reach fix (v9d), and the foot_l test fix.
- **The frozen lock's life cycle:** DEC-110 and DEC-111.
- **Prompts and verifier:**
  - open values in prompts (DEC-109);
  - the stricter step-row speed check (DEC-116);
  - the τ unit floors;
  - the Haiku planner output cap of 28,672 (DEC-119): 6 % of planner replies would otherwise have been truncated.
- **The demo frame capture** (DEC-114).

After the demo, one change went in before the tag:
- **DEC-128.** `SceneSpecV3` has two `scene_id` fields with different patterns.
  - The top-level one is a ShortId, in which hyphens are legal. The template sets it to the task id plus `_scene`.
  - The nested `base_scene`'s is a SceneId, `^[a-z0-9_]{1,64}$`.

  The planner prompt stated neither, and the planner carried the task id's hyphen into the strict field. One paragraph in the
  planner prompt now states the rule. Under DEC-102's bar, lane A's planner sampling (45 prompts, 150 calls) fell from 9 to 1 reply invalid twice, with no
  new failure class and no expected outcome changed. A live capability 7 run on the new prompt passed.

## 4. Accepted failures and recorded risks, carried into RC1

| Item | State |
|---|---|
| Capability 3 (hurdle run) | Fails honestly (DEC-90). The gate's condition 1 cannot hold, so the expected outcome is the demo plus the blocking-failures report |
| Live capability 4 | Fails honestly when the model picks an unreachable stance. The operator kept the K0 freeze (DEC-112). A post-decision live check with a stance rule passed once; the operator was told |
| Capability 6 far-exit crest roll | About 4 % per crossing (DEC-120). The candidates for the one amendment are S1's three leads |
| Momentum tolerances | RC1 re-derives, by DEC-73's rule over the honest set: ε_h from 0.60 to about 2.06 N·s, and the cumulative vertical bound from 2.0 to about 6–7 N·s. The detection limits are stated in the RC1 readout for the operator's freeze signature |
| Sealed 'at' tasks | RV's count is still to come (DEC-123 changed the 'at' measure to the place point) |
| Intermittent arm-calibration test | DEC-127: fixed after the gate or with the amendment |
| Capability 4 replay fidelity | The demo's one passing candidate did not reproduce on replay. Lane B traced it to the known engine spread between fresh launches (DEC-96, about 1e-6 m at the first pre-roll frame), grown by a controller at its limit at a stance shown infeasible (z 0.95). It is not the frame capture and not a new defect (DEC-129). S-DET re-measures the spread for τ |
| Planner format slips | DEC-128 removes the scene_id confusion. The planner's other invalid replies (a changed goal value, for example a drop height of 1.25 m for the goal's 1.2 m) are caught by the goal-obligation guard and are model quality |
| S-DET, an RC1 input | 45 of 45 launches, 0 pair failures, 1 verdict flip: capability 6's hand-written reference fell at the far shore on its control in 1 of 5 fresh launches (the DEC-120 crest straddle). S1's crest rule was tested and rejected before the tag (DEC-130). Capability 6's control tau comes from the 4 consistent launches (DEC-131) |
| Infrastructure | GitHub SSH authentication failed intermittently on 31 Oct; the gate now retries fetches and pushes |

## 5. What is still to do for the tag

- [x] The demo result: §2 step 6 (DEC-129).
- [x] The last pre-tag change: DEC-128 (int 181).
- [ ] The RC0 train: `mgr-train-prep.sh 4`, the PR to main, a green "Standing checks (Linux)", a hand merge, the tag
      `stage31-rc0`, then main merged back into int.

## 6. Next: the RC1 fast path ([`rc1_plan.md`](rc1_plan.md) §5)

1. The night unit, quiet: the Opus references (cap 3 gets one attempt) and the Haiku calibration.
2. The bulk RC1 inputs (memory sources, class-D, θ_P) and S-DET.
3. The thresholds and the memory freeze, then RV's blind check and lock write.
4. The operator signs.
5. The rehearsal, the official run, MEV, and the gate.
