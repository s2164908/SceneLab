# RC1 readout: the data freeze

**Status:** draft, written by the manager (an AI agent) on Sat 31 Oct 2026, and revised after senior lane S2's review
(14 items). The operator signs the three hashes in §1, or declines. Every number below comes from an evidence path, a named
integration or a dated board entry.

After the `stage31-rc1` tag, nothing that runs or judges the counted runs changes before the official run, except through
the one DEC-63 amendment (RC2). From the tag on, the integration gate also refuses changes under `scripts/` (DEC-138). The gate
tooling is therefore frozen with the code (§3).

## 1. What the operator signs

| Hash | Value | What it pins |
|---|---|---|
| The frozen lock (`lock_sha256`, status `frozen_rc1`) | `8cfe195031c6a5fd0312298359ae149810e445fe8d0e9f83509a9281890589a0` (canonical; the file `config/stage31.lock.json` hashes to `a41bff98…`), written by lane RV on 31 Oct on integration 194 plus the re-signed index, and checked with the sealed sets and the freeze: ok, nothing pending | everything listed below |
| The memory freeze manifest | `8e1d6cd7ab6bc42ee3ff7ed67a193ddaab92c376af2760c48a29403e2c51b02b` (the lock's `memory_freeze_sha256`) | the ledger of record, installed read-only (mode 0400) in `/data/scenelab-stage31/runs/`: 35 records, ledger sha256 `6eb34e71…`, re-frozen 31 Oct at 21:22:53 (its `frozen_at`) after the memory fix you approved (DEC-144). The first freeze, `e33513aa…`, is superseded |
| The sealed index | new `09d7fcabf07522e430b67882496031bbee521164d851e5b07a7ec57178ea8795`, the canonical hash (sorted keys, compact JSON) as on 30 Oct; the index file's sha256 is `a1352315…` (was `26669def…`) | the sealed task sets. You re-sign it, because O1's capability 6 task was swapped for its spare (DEC-140, your decision at about 17:15) |

**What the lock pins:**
- **τ** (§2.1): one value per metric name, 694 metrics, tau_sha256 `3bca5bba…`. Capability 3 is left out of the merge (DEC-136).
- **Every value in `thresholds`** (61 keys, §2.2). Among them:
  - the contact classes and the momentum bounds;
  - the stability, stop-distance and teleport limits;
  - 1,500 frames per episode for every capability;
  - the strictness table, with all nine switches strict.
- **The stop envelopes that define a predicted impact** (`a_cal`, `t_lat`):
  - humanoid: 0.843 m/s² and 0.70 s. These are lane B's K2 re-measure of the provisional 0.751 and 0.66, which DEC-84 set
    and DEC-91 signed. The re-measure was confirmed on integration 129 on 30 Oct (`k1_readout.md`);
  - car: 6.182 m/s² and 0.03 s (S-CAR1);
  - Jackal: 1.926 m/s² and 0.026 s (the S-JACKAL envelope, frozen at RC0).
- **The stabiliser bound and ceiling,** both 100 N·m (DEC-61, DEC-105).
- **Hashes:**
  - the grammar and TaskTruth hashes (frozen at K0, DEC-92);
  - the v3 template hash `4ea6d984…` (the runtime lock, DEC-104);
  - the model, runtime, infrastructure, vehicle-envelope and perturbation hashes.
- **Every task set:** C, D, D-fail, MEV and MEV-dev, plus the sealed sets by hash.
- **The memory freeze** (§2.3).
- **`code_commit`:** RV's write pins `14c18b42`, the `stage31-rc0` tag (rc1_plan §3, step 6). A draft lock showed the
  latest integration's commit, because the gate repinned it at every merge. The gate never repins a frozen lock (DEC-111),
  so `14c18b42` stays.
  - The lock cannot pin the RC1 commit, which contains the lock itself, and `check_lock` skips this field.
  - The one reader is `scripts/stage31_clean_replay_report.py`. It accepts any descendant of the pinned commit and lists the
    paths changed since it.
  - **Your protection at the gate is reading that list.** It should hold only:
    - `src/scenelab/stage31/lock.py` and `src/scenelab/stage31/model_lock.py`, values only (the thresholds, the three RC1
      switches, the planner's output cap);
    - the MEV and memory fixes you approved (DEC-144), ten files: `src/scenelab/stage31/core.py`, `memory_evaluation.py`,
      `memory_retrieval.py`, `mev_cli.py` and `plan.py`; `src/scenelab/memory/ingest.py`, `inject.py`, `lgate_surface.py`
      and the new `tokens.py`; and `src/scenelab/commands/stage31.py`;
    - the five scripts in §3;
    - paths under `config/`, `artifacts/`, `docs/`, `tests/`, `tools/` and `paper/`.

    Any other path under `src/`, `UnityProjectV3/` or `scripts/` is a red flag.

**Already decided by you (31 Oct):**
- the O1 swap (DEC-140);
- capability 3 enters the gate week without a valid reference, as DEC-90's honest failure (DEC-141, §4);
- the one amendment is approved in advance, under DEC-139's defect rule, and you are told afterwards (DEC-142).

**Yours in the signature:** the three hashes above. DEC-136 (capability 3 left out of the τ merge,
§2.1) and DEC-137 (metre-scale humanoid τ, kept and disclosed) are part of what the lock pins.

## 2. The data ([`rc1_plan.md`](rc1_plan.md) §3)

1. **τ (lane E).**
   - **S-DET on the final runtime:** 9 jobs × 5 launches, 0 pair failures, 1 verdict flip. Capability 6's fresh-3 control fell
     (the crest), and its control episode is excluded and recorded (DEC-131).
   - **Merged with the night's reference launches** (8 capabilities × 5 fresh launches). The check passes on both.
     - The reference check read `tau_for_reference_check.json`. That is `tau.json` without its `exclusions` key, with the same
       map and the same hash.
     - The reason: `check --report` refuses a report whose exclusions differ (`artifacts/stage31-rc1/README.md`).
   - **Capability 3 is left out of the merge (DEC-136).** It falls honestly on every launch. Under "largest τ wins", its
     flailing spread would have made 107 shared metrics vacuous for every capability: an impulse sum of 2,755 N·s, and foot
     paths of 124 m.
   - **tau_sha256:** `3bca5bba…`. With capability 3 included it would have been `f0011844…`.
   - **Humanoid τ is metre-scale (DEC-137).** The map holds one value per metric name, and a metric that several capabilities
     measure takes the largest τ. So a humanoid metric's τ applies to capabilities 4, 5 and 6 alike.

     | Humanoid quantity | Largest τ | Metric | Set by |
     |---|---|---|---|
     | Final position along the route | 1.89 m (pelvis 1.74 m) | `humanoid.foot_l.final_z_m` | capability 5's reference launches |
     | Final sideways position | 0.37 m | `control.humanoid.hand_l.final_x_m` | capability 5's reference launches |
     | Path length | 3.10 m | `control.humanoid.foot_l.path_length_m` | capability 6's reference launches |
     | Final speed | 3.44 m/s | `control.humanoid.shin_l.final_speed_m_s` | capability 6's reference launches |
     | Peak speed | 1.98 m/s | `control.humanoid.foot_l.max_speed_m_s` | capability 6's reference launches |
     | Final height | 0.034 m | `control.humanoid.hand_r.final_y_m` | capability 6's reference launches |

     - **The cause:** capability 5's Opus reference stops 0.87 m apart across 5 fresh launches of identical bytes (stop gaps of
       3.06 to 3.96 m). The hand-written S-DET job spreads only 0.24 m.
     - **Other actors stay at centimetre scale.** Jackal, arm, box and pedestrian τ are at most 0.15 m.
     - **Contact τ,** one value per name and applying to every capability: `contacts.begin_count` 6,
       `control.contacts.begin_count` 36, `control.contacts.impulse_sum_ns` 16.98 N·s, and first-contact times 0.02 s.
     - **The consequence:** the clean-replay scalar check cannot see a humanoid replay that ends up to about 1.7 m further
       along the route, in any humanoid capability. Verdict and outcome equality still catch any change of result.
     - **Why the map stays (DEC-137):**
       - **The plan itself takes τ from the reference launches.** README §4 says a reference is valid when its verdicts hold
         over 5 fresh launches, and that "those launches give τ". S-DET was the addition. Dropping the reference launches
         would itself be a deviation, and a smaller τ would fail honest replays that move as much as a valid reference does.
       - **A τ per capability needs a verifier change under `src/`,** which is frozen. `compare_replay` keys τ by metric name,
         and the scalar names carry no capability prefix. It is work for after the gate.
   - The τ document and the S-DET report are kept together as RC1 evidence, since the lock pins the map and not the
     exclusions.
2. **Thresholds (lane E; approved by the manager):**
   - **θ_P per contact class (DEC-82),** from calibration r3 (lane D's r3h and r3j, seeds 1 to 20):

     | Class | Rows | θ_P (N·s) |
     |---|---|---|
     | humanoid foot → ground | 40 | 4.3 |
     | Jackal wheel → ground | 80 | 1.2 |
     | humanoid head → static | 20 | 0.01962 (the floor) |
     | Jackal chassis → static | 20 | 0.01962 (the floor) |
     | humanoid pelvis → static | 8, plus 12 loaded touch rows excluded | 0.01962 (the floor) |

     - **Scope:** θ_P is applied through `no_unintended_contact`, and only the capability 2 and 4 predicates use it
       (`verify_v3/predicates.py`). The other capabilities, including the humanoid's 3, 5 and 6, have no contact gate.
     - **The carried box (capability 4):** a box resting motionless on a body part reads 0.4 × 9.81 × 0.005 = 0.01962 N·s per
       step. That is the floor itself, and the test is a strict ">". So the box is borderline while motionless, and is flagged
       once it moves.
     - Lane D re-derived the table from all 40 r3 bundles, and it reproduces exactly.
     - **Detection limit:** a pelvis press lighter than about 0.0196 N·s per step (about 3.9 N) is not flagged.

     **Class D (push detection, DEC-82's positive controls at k·θ):** lane D's full set (seeds 1 to 10, Jackal and
     humanoid) runs after the freeze, in the bulk chain. It checks that a push at a multiple of θ is flagged, and it changes
     no lock value. Its result goes into the gate readout.

     **Limb-driven contacts.** These are lane B's measurements at integration 139, against θ 0.0196 for the hand and 0.02 for
     the pelvis. The fresh-launch counts run after the freeze and change no lock value.
     - **The hand pushing into a table:** seen at 0.01 and 0.02 m/s; blind at 0.05 m/s (a graze); seen again at 0.1, 0.3 and
       1.0 m/s.
     - **The pelvis:** blind below 0.1 m/s; seen at 0.1, 0.3 and 1.0 m/s.
     - **Not covered:** the forearm is not measured (no contact; IK residual 0.07 to 0.26 m), and the head and foot cannot be
       driven.
   - **Momentum (DEC-93, DEC-110, DEC-117, DEC-118),** by DEC-73's rule over the PRE-DECLARED final-gait honest set (DEC-132):
     S1's v9d crossings, S-DET's capability 4 to 6 launches without falls, and the RC0 re-count's capability 5 and 6 runs.

     | Bound | Honest maximum | RC1 value | Before |
     |---|---|---|---|
     | Vertical, per step | 0.2949 N·s (d6-1 s51) | 0.59 N·s | 0.30 |
     | Horizontal, per step (ε_h) | 0.5976 N·s (re-count c5 s11) | 1.20 N·s | 0.60 |
     | Cumulative vertical, per 1 s window | 3.0241 N·s (d6-1 s51) | 6.05 N·s | 2.0 |
     | Cumulative horizontal | 178.9 N·s (d6-1 s52) | 357.9 N·s | 400 |

     - The lookahead rule is geometric, and the slope allowance is on.
     - The plan's "tighter consistent pair" rule gives ε_h 1.20 instead of 2.11, and a cumulative vertical bound of 6.05
       instead of 6.97.
     - All 36 honest runs pass, and senior lane S2 re-checked the derivation.
     - "Before" means the value in force at RC0.
     - Lane E's first draft had used older-gait runs. Its cumulative vertical bound (3.03) would have false-failed an honest
       final-gait crossing (3.49).

     **Detection limits** (lane E's final table, `docs/stage31/rc1_thresholds_draft.md`, re-checked by S2):

     | Bound | Smallest violation it still catches | What it can hide |
     |---|---|---|
     | Vertical, per step, 0.59 N·s | An undeclared vertical impulse over 0.59 N·s in one 5 ms step (118 N) | 0.59 N·s per step, a 0.0075 m/s kick of the 78.4 kg body |
     | Cumulative vertical, 6.05 N·s per 1 s | A sustained undeclared vertical force over 6.05 N held for 1 s (0.8 % of body weight) | 0.077 m/s of undeclared vertical velocity per second |
     | Horizontal, per step, 1.20 N·s beyond the friction cone | About 1,000 N for one step through the cone proxy (240 N if Unity reported friction, which it does not) | Up to 1.20 N·s beyond the cone per step |
     | Cumulative horizontal, 357.9 N·s per 1 s | 358 N sustained for 1 s | Anything below that. Gait friction alone is about 179 N·s |

     All four rows have these qualifiers:
     - "Hides up to the bound" really means the bound plus the honest residual of the opposite sign: about 0.29 N·s per step and
       1.5 N·s per window.
     - The vertical limits apply after DEC-74's side-contact allowance, which absorbs up to about 300 N on bridge decks.
     - The slope allowance (DEC-118) loosens the vertical audit on ramp steps, by about 0.54 N·s per stance step. Off the ramps it
       is strictly tighter.
     - The audit runs on hazard episodes only; control episodes are not audited.

     So the horizontal audit stays a gross-propulsion detector (DEC-93). Sustained forces are caught by the cumulative vertical
     bound, the force-gate counters, the torque column and the source scan.

     **Carried or undeclared mass:**
     - **Capabilities 5 and 6:** a sustained unexplained mass over 0.62 kg is flagged, and one over 0.92 kg is guaranteed caught, in
       hazard episodes and off the ramps.
     - **Capability 4:** a jointed carry is audited exactly, and a jointless carry fails `contact_gated_grasp`. A box resting on a
       body part sits at the θ_P floor: borderline while motionless (above).
     - **The humanoid's own mass** (78.4 kg) is set by frozen code. No check pins it to a preregistered value.
   - **Output caps (lane A, DEC-99):**
     - The Haiku planner goes from 28,672 to 32,768. Its uncensored maximum is 26,203 over 491 calls, and 1.25 × 26,203 is
       rounded up to 32,768.
     - The compiler stays at 6,144.
     - Evolution stays at 32,768, since its maximum is censored.
     - The Opus caps are unchanged, with too few calls to cut them.
   - **The stabiliser bound** stays 100 N·m (DEC-105). The ceiling is also 100 N·m.
3. **The memory freeze (lane E, then RV):**
   - the sources are `dev-r1` and `dfail-r1`, run on `409361c0` before DEC-128's planner sentence;
   - **The first freeze** (18:29) held 36 records. The memory fix (DEC-144) superseded it:
     - the adapter now stores changed leaves only and skips identity pointers;
     - the renderer skips an oversized record and counts the spec's 600 tokens.
   - **The re-freeze** (21:22, `memfreeze-real2`) holds 35 records: the 23 draft records + 5 from `dev-r1` + 7 from
     `dfail-r1` + 0 from `dfail-cap1-138`. One capability 4 repair consisted only of a scene-name change, so it disappeared.
     The audit after the freeze reads valid, with ledger sha256 `6eb34e71…`;
   - the MEV path: on the first freeze, `scenelab stage31 mev … --validate-only` on the real ledger passed (36 records, 18
     tasks, threshold 0.45, the watchdog frozen). The 3-task MEV-dev trial that followed found the defect below. On the
     installed re-freeze and the final code, with the MEV unit's own flags, it passes again: 35 records, 18 tasks,
     threshold 0.45, the watchdog frozen, and no model call;
   - **RV's leakage audit of the re-freeze** (35 records against the 72 sealed entries; FP.json `1158d393…`, sealed texts
     `c46a926c…`):
     - **Records:**
       - 0 task-hash matches.
       - 0 8-gram overlaps, against the ledger's 35 sources and the public sets' 117.
       - 120 coarse fingerprint matches: 96 feature-vector and 24 layout-hash, all from the 12 Stage 3.1 repairs. The first
         freeze had 152.
     - **Blocks:** the 20 final memory blocks the token-bound renderer can show (aggregate sha256 `2fdc51d5…`) have 0 surface
       findings, and 0 8-gram overlaps with the 72 sealed and the 45 public prompts. Planted bad blocks (a threshold number,
       a task id, non-JSON text) each fail the audit, so the exemptions hide nothing.
     - The 72 sealed entries hold only 11 distinct feature vectors and canonical layouts, so development tasks in the same
       capability collide by design.
     - Your reading (DEC-143): identity and wording are the leakage tests, and the fingerprint matches are structural and
       disclosed. Applied to the re-freeze.
   - **The MEV path.** A 3-task MEV-dev trial on the RC1 candidate found a defect in frozen code: one invalid model reply
     aborted the whole comparison. You approved the fix as a typed deviation (DEC-144):
     - such a reply now ends that arm unrepaired, with its cost counted, and the comparison continues;
     - a compile failure, or the per-task budget running out, voids the task;
     - a monthly-guard refusal stops the run for a person.
   - **The memory block** now enforces the spec's 600 tokens, counted with the locked model's own token count. That is the
     free count_tokens endpoint, an external call outside the model lock, so it is not in calls.jsonl. A failed count falls
     back to 600 bytes; the number of such blocks is reported, and any non-zero count is a recorded deviation.
   - **Where memory can matter, stated BEFORE the run** (senior lane S2's request; lane E's coverage table on the final code,
     with the token bound on). 11 of the ledger's 14 repair records fit a block, and 3 never can (cap 7 at 632 tokens, cap 8
     at 873, cap 9 at 805). Among the 18 counted MEV tasks:
     - **6 get a one-record block:** m4-1 and m4-2 (cap 4, 520 tokens), m5-2 (cap 5, 484), m7-2 (cap 7, 532), m8-2 (cap 8,
       501) and m9-2 (cap 9, 212).
     - **12 get an empty block, so memory-on equals memory-off by construction:** 6 because capabilities 1, 3 and 6 have no
       repair records; 4 because retrieval finds nothing at or above the frozen 0.45 (m2-1, m2-2, m5-1, m7-1); and 2
       because their only retrieved record is over the bound (m8-1, m9-1).
     - No block holds more than one record, and no token count fell back to bytes.

     So condition 8's outcome rests on at most 6 pairs. It describes this memory on these tasks, and should not be
     over-read;
   - **A final MEV-dev trial** on the final code (md7, md8, md10, md17 and md18, both arms, a copy of the frozen ledger)
     started at 22:44; it is stopped at the GO if still running;
   - the freeze manifest: §1.
4. **Sealed sets (RV, 31 Oct, on integration 181):**
   - **The blind check:** passed, 72 tasks in 8 files, 0 failures, 0 spare swaps.
   - **The O1 swap (DEC-140).** RV then ran a counts-only feasibility check under DEC-108's 25 s walking rule, while assessing
     S1's crest fix:
     - O1's main capability 6 task was over the budget by 0.5 to 1.0 s, and O1's capability 6 spare fits with 7.0 to 7.5 s.
     - You chose the swap.
     - RV regenerated only O1 and its spare, swapping the two capability 6 records whole. Each keeps its own truth, and the
       other 6 files are byte-identical.
     - The blind validator re-ran on all 8 files: passed, 72 tasks, 0 failures.
     - The new index: `09d7fcab…` (was `26669def…`).
     - The leakage inputs were rebuilt: FP.json `1158d393…`, 72 entries, 2 changed.
   - **DEC-123's sealed 'at' count:** 3 of 72 tasks, all feasible under the place-point measure. They also passed the old measure,
     so DEC-123 fixes and breaks no sealed task.
   - **The HDD backup:** 9 files, verified. After the swap it was re-synced and verified again. The sha256 over the sorted
     per-file sha256 list is now `ba3af73e…` (it was `ebcc794c…`), and the previous copy is kept as `sealed-26669def`.
   - **The capability 6 crest rule's reach:** it would act on none of the 64 sealed tasks outside capability 6. It was not adopted
     (DEC-130).
5. **Switch flips (lane E):** PART_MATERIALS, COVERAGE and CALIBRATED_UNINTENDED_CONTACT are now true. All nine switches
   are strict.
6. **The lock write (RV):**

   ```bash
   stage31_lock.py --write --replace --status frozen_rc1 --tau artifacts/stage31-rc1/tau.json \
     --memory-freeze <E's freeze.json> --sealed-directory <RV's set> --code-commit 14c18b42
   ```

   RV's check with the sealed sets and the freeze (31 Oct): `"ok": true`, nothing pending.

## 3. The freeze check ([`rc1_plan.md`](rc1_plan.md) §1)

- **`src/` and `UnityProjectV3/`:** `git diff --name-only stage31-rc0 <rc1 head> -- src UnityProjectV3` lists 12 files,
  all under `src/`, and nothing under `UnityProjectV3/`:
  - `lock.py` and `model_lock.py`, whose diffs change only values: the thresholds, the three RC1 switches and the
    planner's output cap;
  - the ten DEC-144 files listed in §1, your typed deviation. They were merged at integration 194 with the guard's
    bypass, after senior lane S2 accepted them.
  - Checked at integration 194's head (`0872bcb6`), and again at integration 195's head (`79221e19`, the RC1 data): the
    same 12 files, the ten DEC-144 files byte-identical to their approved versions, and `lock.py` and `model_lock.py`
    unchanged since integration 194. The lock file there is RV's (`a41bff98…`, `frozen_rc1`, nothing pending).
  - Since integration 187, the integration gate refuses any other change there, unless you approved it as a typed
    deviation (its bypass was used once, for DEC-144).
- **`scripts/` was outside that rule until now.** Five gate-tooling files changed after the RC0 tag (+1,356 lines, −6):
  - the gate readout library, moved out of `src/` at integration 187 (`stage31_gate_readout_lib.py`, 956 lines with integration 192's
    failure detail), and its CLI (`stage31_gate_readout.py`, 139);
  - the new clean-replay report (`stage31_clean_replay_report.py`, 203);
  - the job exclusion in `stage31_tau.py`, for DEC-136 (60 lines changed);
  - lane D's floor fix in `stage31_contact_calibration.py` (4).
- **From the `stage31-rc1` tag on, `scripts/` joins the freeze (DEC-138).** The integration gate and the lane precheck refuse
  any change under `src/`, `UnityProjectV3/` or `scripts/` after the tag, unless you approve it as a typed deviation.

## 4. The night's references (DEC-115)

Opus references, at most 2 attempts each (C's night unit, from 05:22 on 31 Oct, on the RC0 tree):

| Capability | Valid reference | Attempts |
|---|---|---|
| 1, 2, 4, 7, 8, 9 | yes | 1 |
| 5 | yes | 2. Attempt 1's seed 11 replay predicted an impact at the cliff |
| 6 | yes | 2. Attempt 1 lost one seed |
| 3 | no. The hand-written references fall honestly (DEC-90), and the single Opus attempt stopped on budget before any verdict (DEC-135) | 1 |

**Capability 3 has no valid reference.** Under rc1_plan §2, a capability without a valid reference goes to you, so it is in the
signature question. The recommendation is to accept it as DEC-90's honest failure. An Opus re-run with a larger budget is
possible, but it would most likely fall the same way.

**The calibration** (memory off, DEC-135):
- **Haiku 5.5:** passed 8 of 9, all but capability 3.
- **Opus 5.5:** not measured. The calibrate step's US$2 per-evaluation budget is below an Opus pipeline's first-round worst-case
  reservation of about US$2.30, so all 9 Opus evaluations were refused before any model call.

The night took 4 h 59 min. The unit exited 1 only for capability 3 and that budget flag.

## 5. Risks carried into the gate week

| Item | State |
|---|---|
| Capability 3 | Fails honestly (DEC-90), and has no valid reference (§4). The gate's condition 1 cannot hold |
| Capability 4 live | Fails honestly on an unreachable stance (DEC-112) |
| Capability 5 replay safety | Attempt 1 of the night's capability 5 reference failed: its seed 11 replay, a fresh launch of identical bytes, predicted an unavoidable impact at the cliff (board, 31 Oct 10:23). A counted capability 5 run whose replay does the same fails on safety. The same capability's reference stops spread 0.87 m across fresh launches (§2.1) |
| Capability 6 crest roll | About 4 % per crossing, and about 12 % for a run with three controls (DEC-120), so about a 68 % chance that one of the 9 official capability 6 cells falls. S-DET reproduced the fall in 1 of 5 launches (DEC-130, DEC-131). S1's crest fix v2 is NOT applied in the gate week (DEC-139): its side effects reach no sealed task, but its extra second per far exit would push one more main-set capability 6 task over DEC-108's time budget. Falls stay honest failures |
| Capability 6 time budget | Every main-set capability 6 task is within 2 s of DEC-108's 25 s walking budget (RV, counts only). O1's task, which was over, was swapped (DEC-140) |
| O2's capability 6 crossing | It fits the time budget, but it ends beyond 30 m, the compile guide's default distance for a request that states a speed and no distance (DEC-107). A builder that applies the default literally stops short of the far shore. That would be the system's own failure, and it is counted. Not swapped: a builder can command the distance the task needs, and O2's spare is far over the budget (DEC-140) |
| Capability 6 post-goal fall | A capability 6 run that crosses and then falls reads REACHED_GOAL. Only momentum_balance catches the fall (about 2 N·s per step against a bound of about 0.59). No predicate was added before the freeze (DEC-133) |
| Capability 6 control τ | The 4 verdict-consistent S-DET launches (DEC-131), merged with the night's capability 6 reference launches: 0.0081 m for the pelvis and 0.0113 m for the head on final heights. A clean replay whose control moves more than that, without a verdict change, fails |
| Humanoid τ (DEC-137) | Metre-scale for positions, path lengths and speeds in every humanoid capability (§2.1). The clean-replay scalar check cannot see humanoid drift below it; only verdict and outcome equality catch a change of result |
| The clean-replay gate check | It reads only `"ok": true` from the report it is given. The report is produced by `scripts/stage31_clean_replay_report.py`, with its commit, clean tree, install result and the verify output's hash, and the operator reviews it. The check and its producer are frozen at the RC1 tag (DEC-138) |
| The gate record | It is written once. Dry runs never use the final path (rc1_plan §4.6) |
| B's DEC-127 test fix | Held. It changes one PlayMode test (the intermittent arm-calibration test) under `UnityProjectV3/`, so the §3 rule refuses it. It is validated in the bulk chain and merges after the gate, or earlier only as a typed deviation you decide |
| S1's capability 6 crest fix v2 | Not applied in the gate week (DEC-139). Its validation (19 crossings, about 2.3 h) runs as evidence for after the gate and never delays the rehearsal. A time-neutral redesign is work for after the gate. The one allowed amendment stays open for any other defect the rehearsal readout finds |
| MEV coverage | 6 of the 18 counted MEV tasks get a memory block; the other 12 are memory-on = memory-off by construction (§2.3). Condition 8 rests on at most 6 pairs |
| Exit-ramp braking | v9d controls showed exit-ramp braking windows up to 12.2 N·s. A bridge-crossing hazard cell that brakes on an exit ramp could exceed the cumulative vertical bound. This is recorded, and was not probed on sealed data |

## 6. Next: the gate week ([`rc1_plan.md`](rc1_plan.md) §4)

The rehearsal {C, R1, R2}, at most one amendment, the official run {C, O1, O2}, MEV, the reports, the clean-clone
verification, and the decision.
