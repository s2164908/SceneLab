# Why the apartment humanoid's replays "differed", and the fix (22 Oct 2026)

**Why it was run.** In the spec-apply audit (`artifacts/spec-apply-audit-r1/`), PlayMode `Episode_ReplaysAreIdentical` failed on the
apartment's humanoid variant (A02 staged). It failed in 4 of 4 launches at seed 33, on `main` a17ff4f too, and with seed-only inputs.
HANDOFF §7 and the plan assume that a kinematic robot replays bit for bit, so the manager asked for the cause. The audit lane (an AI
agent) diagnosed it on the Linux worker, 22 Oct 2026, 15:25 to 15:54 AEDT:

* Unity 6000.3.25f1 on Vulkan, under the worker lock.
* The run worktree `~/Dev/projects/SceneLab-runs/replay-diag-run`.
* Job scripts `e2-jobs/s3-replay-diag-r1.sh` and `-r2.sh`.

## Diagnosis (`r1/`, at 2d56aa9 on main)

`SCENELAB_REPLAY_DUMP=1` makes the test write each of its three runs before comparing them. It is a diagnosis switch in
`ValidationHooks`, off in every job. The runs were the humanoid variant at seed 33 with the whole EpisodeInputsV2: (full) the whole
PlayMode assembly, and (only) the replay test alone. `scripts/replay_diff.py` diffs the dumps:

* **The humanoid is bit-identical.** Every one of its own telemetry cells matches in all three runs, and so do `navtrace.jsonl` and
  `lights.jsonl`. That covers pose, path, contacts, feet, pelvis, toes and `anim_speed`.
* **One column differs: `prop_max_pen_m`.** It is scene-wide: the deepest penetration of any mover or dynamic prop, written into every
  robot's file. It differs on 7 rows, all in pre-roll steps −100 to −91, by at most 2e-6 m.
* **The source is a dynamic prop settling.** `objects.jsonl` differs only at the first sample (t = −2.0) of six dynamic props, each
  taking one of two states per scene load: `floor_lamp_01` 0.11 mm, `coat_rack_01` 5 µm, the rest a few µm. Every later sample is
  identical.
* **The session's history doesn't matter.** The replay test alone fails the same way.

**Fresh launches** (`r1/fresh_launches.txt`): in the archived `var-humanoid` validation runs, the only column that ever differs between
seeds (fresh launches of identical nominal inputs) is `prop_max_pen_m`, from row 0. So the line in
`artifacts/apartment-validation-r2/determinism.md` reading "`var-humanoid` / `apt-d9-seeded`: NO, first divergent step 0, 2 of 3
first-step states" **is this artefact, not humanoid nondeterminism**. E1's `compare_replays` hashed that column. r2's files are a frozen
record and are left as they were.

**The usual suspects, against the data:**
* Animator mode (Fixed) and root motion (off): the feet, toe and `anim_speed` cells are identical.
* `CharacterController.Move` against the cart, and the agent's timing: pose, contacts and path are identical.
* `Time.deltaTime`: the humanoid's code reads only the fixed step.
* Entity insertion order: the builder iterates in code point order.
* Not the cause, but a latent risk (contract §8, for the G1c freeze): no script execution order is pinned between `HumanoidDriver`,
  `MoverPlayback` and the step counter.

**Why the yard's A02 passes:** the canonical street yard has no dynamic prop. The apartment has six. The Jackal apartment hides the
artefact because its replays are compared by outcome, not by hash.

## The fix (the manager's decisions, 22 Oct)

* **The determinism hash is the robot's own state.** `TelemetryTable.DeterminismSha256` empties `prop_max_pen_m` as it empties
  `metric_us`. `Episode_ReplaysAreIdentical` bounds the column apart at 1e-4 m and reports it (`prop_max_pen_max_difference_m`), and E1's
  `compare_replays` does the same (`SCENE_COLUMNS`, `scene_columns_within_bound`). The receipts' determinism hashes change once.
* **The first object sample has its own bound.** At t = −2.0 the bound is 1 mm, about 9 times the largest difference seen (0.11 mm, the
  floor lamp), set before the burn-in and revisited there; it is reported apart. Every later sample keeps 1e-4 m and 0.01°.
* **No gate reads a pre-roll object sample.** `tests/verify_v2/test_gates_ignore_the_pre_roll_object_samples.py` pins it. That test
  found that OB-MOVE and OB-PROX also read the pre-roll: a pre-roll sample on the route flipped both from fail to pass. **They now read
  the episode's samples only (t ≥ 0).**
* **Offline re-check of that correction** (`scripts/obligation_recheck.py`, `obligation_recheck.json`): 248 OB-MOVE and OB-PROX results
  on 124 recorded episodes, with **0 verdict flips and 0 value changes**. The episodes are the apartment validation r2 and yard validation
  r1 judged runs from their archived run directories, plus the spec-apply audit's re-runs and read-back runs. No value changes because a
  mover is frozen at its t = 0 pose through the pre-roll.

## Verification on real Unity (`r2/`, `r3/`)

* **`r2/`, at 6e1892d (the hash fix only).** The humanoid's telemetry is now identical in both replay pairs (prop column 2e-6 m). The test
  still failed, one assertion later, on the first object sample: 1.1e-4 m against the then 1e-4 m bound. That failure is what led to the
  first-sample bound. `apt-ref` (Jackal, seed 22) passed 22 of 22.
* **`r3/`, at a5c701b (both Unity-side fixes; the obligations change is Python only), the full PlayMode assembly:**

| Run | PlayMode | Telemetry, run 2 and run 3 against run 1 | First object sample | Later samples | `prop_max_pen_m` |
|---|---|---|---|---|---|
| apartment humanoid variant, seed 33, whole EpisodeInputsV2 | **22 of 22** (failed 4 of 4 before) | identical, identical | 0.11 mm | 0.0 | 2e-6 m |
| reference apartment (Jackal), seed 22 | 22 of 22 | outcome-compared (physics-driven) | 0.054 mm | 0.0 | 1e-6 m |

* **`r4/`, at 8126c64 (this branch merged with `main` ec65435, which brought PR #114's read-back tests and the tightened
  `Episode_AppliesTheEpisodeInputs`):** one launch each with EditMode and the full PlayMode assembly, so both tests are proved
  together. The apartment humanoid variant at seed 33 and `apt-ref` at seed 22 each pass EditMode 59 of 59 and PlayMode 22 of 22.

The Python half (`compare_replays` and the obligations) is pinned by `tests/verify_v2/test_defects.py`,
`tests/verify_v2/test_gates_ignore_the_pre_roll_object_samples.py` and, for the C# hash through the offline tool,
`tests/unity_v2/test_telemetry_v2.py::test_determinism_hash_leaves_out_the_scene_wide_prop_column_and_keeps_the_robots`.

## Files

* `r1/`: the two diagnosis launches' dump diffs and `playmode.xml`; `fresh_launches.txt`; `compare_replays_now.txt` (the corrected
  `compare_replays` on the archived launches: identical, the scene column within bound).
* `r2/`, `r3/`: per run, `playmode.xml`, `replays.json` and the dump diff; `r4/`: per run, the suite's `summary.json`, `playmode.xml` and `replays.json`.
* `obligation_recheck.json`.
* `scripts/replay_diff.py` and `scripts/obligation_recheck.py`.

The dumps themselves stay in the run worktree (`var/unity-v2/replay-diag-r{1,2,3,4}/`).
