# The spec-apply audit on real Unity (r1, 22 Oct 2026)

**Why it was run.** A DTO round trip proves that the template read a spec's bytes, not that it built them. On 22 Oct two inputs
were found ignored while the round trip passed: EpisodeInputsV2's perturbations (fixed in PR #108) and `/lighting/urp` (fixed in
PR #109). This audit lists every field of SceneSpec v2, GoalSpec v2 and EpisodeInputsV2 that could change what Unity builds or
simulates, in `docs/unity_io_contract_v2.md` §17, and adds tests that read each applied value back from the built or running scene.
It found a third field applied wrongly: `payload.com_height_m` set the chassis's centre of mass, not the loaded robot's. That is
fixed here on the manager's decision of 22 Oct. The Python-side findings (`H.goal_relations`, the per-robot arrival deadline, the
Jackal's speed cap) landed in PR #112.

**What was run.** The audit lane (an AI agent, E2's Unity work) ran this on the Linux worker on 22 Oct 2026, 14:19 to 15:17 AEDT:

* Unity 6000.3.25f1 on Vulkan, RTX 3060 Laptop, under the worker lock, yielding to queued lanes first.
* The detached run worktree `~/Dev/projects/SceneLab-runs/spec-apply-run` at `97e08db`, on top of `main` a17ff4f.
* Job scripts in `~/.local/state/scenelab/lane-notes/e2-jobs/`: `s3-spec-apply-r1.sh` and `s3-spec-apply-com-r1.sh` (unit
  `s3-spec-apply-r2`), and the two diagnoses, `s3-spec-apply-diag-r1.sh` and `-r2.sh`.

The first launch, at `557ed03`, did not compile: `Vector2 * double` in `SpecApplicationTests`. The `apt-ref` run at `477e316` then
passed. Every run below is at `97e08db`.

## The read-back suites (`readback/`)

Each run is `scripts/unity_v2_suite.py`:

* the Build;
* EditMode, where the seven `SpecApplicationTests` and `JackalTests.Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight` are
  required tests;
* one fresh PlayMode launch per seed, with the whole EpisodeInputsV2 (`--episode-inputs v2`).

The specs were picked so that every field family in §17 is built at least once:

* rooms, openings and windows, thresholds and ramps; the yard's ground, tiles and curbs;
* motifs, hinged and scripted movers, dynamic props, baked models, owned shapes and placeholders;
* both robots (A02 staged for the humanoid), a light attached to a Jackal, and payloads at 0.15, 0.3 and 0.6 m.

| Run | Spec | EditMode | PlayMode (seeds) |
|---|---|---|---|
| `apt-ref` | the reference apartment (Jackal) | 59 of 59 | passed (11, 22) |
| `apt-humanoid` | the apartment's humanoid variant, A02 staged | 59 of 59 | **21 of 22** (33): `Episode_ReplaysAreIdentical` failed; this failure exists on `main` without this work (below) |
| `yard-ref` | the reference yard (Jackal) | 59 of 59 | passed (22) |
| `apt-canonical` | the canonical apartment, development catalogue | 59 of 59 | passed (22) |
| `apt-headlamp` | the canonical apartment with a spot on the Jackal | 59 of 59 | passed (11) |
| `yard-canonical` | the canonical street yard, humanoid, A02 staged | 59 of 59 | passed (11) |
| `apt-d10a` | D10a's seeded root (payload centre of mass 0.6 m) | 59 of 59 | not run (EditMode only) |

`readback/spawn_check.txt` (`scripts/spawn_check.py`) gives, per run and seed:

* the first pre-roll row against Python's `effective_spawn`: 0.000 to 0.019 mm and at most 0.017 degrees, under the tightened test's
  2 mm and 0.1 degrees. Seed 11 draws 4.8 mm and 0.36 degrees, so the old 0.02 m and 1 degree could not tell it from no perturbation;
* the light gain;
* the receipt's `urp`: 25 m and 2 cascades for the apartment specs, 40 m and 4 for the yard ones, the spec's values in every case
  (the pipeline asset's own value is 50 m and 4). `Episode_AppliesTheEpisodeInputs` reads the same values from the current pipeline
  at t = 0 and t = 30 s, and the template's asset is current and unedited after each run.

## The loaded centre of mass, re-run (`com_rerun/`)

**The fix.** Before it, the template put the chassis's own centre of mass at `payload.com_height_m`. The four wheel bodies then held
the loaded robot's centre of mass 0.5 to 4.7 cm lower:

| `com_height_m` | the loaded robot's, before the fix |
|---|---|
| 0.30 m | 0.281 m |
| 0.15 m | 0.145 m |
| 0.60 m (D10a) | 0.553 m |

Now the chassis takes the height that puts the mass-weighted mean of every body there.

**The re-runs.** The runs the fix can move were re-run with the validation's own protocol (`scripts/stage3_apartment_validation.py
run`, nominal seeds 11, 22, 33). E1's episode check (`scripts/unity_v2_episode_check.py`) ran on each seed, and
`scripts/com_compare.py` compared each outcome with the committed earlier run (`artifacts/apartment-validation-r2/`,
`artifacts/yard-validation-r1/`). **All 18 of 18 seeds keep their outcome** (`com_rerun/compare.json`):

| Run | Before | After |
|---|---|---|
| apartment D10a seeded (0.6 m) | tips over at 3.6 s; arrival, stuck and tip-over fail | tips over at 3.58 s; the same three fail |
| apartment D10a control (0.15 m) | clean, arrival 7.08 s, tilt 11.15 degrees | clean, arrival 7.08 s, tilt 11.11 degrees |
| apartment `var-ramp20` (0.3 m) | tips over at 5.8 s (known) | tips over at 5.6 s |
| yard D10a seeded (0.6 m) | tips over at 3.32 s; also OB-MOVE | tips over at 3.38 s; the same four fail |
| yard `var-ramp20` (D10a's control, 0.15 m) | clean, arrival 23.18 to 23.22 s | clean, arrival 23.16 to 23.22 s |
| yard reference (0.15 m) | clean, arrival 24.88 to 24.92 s | clean, arrival 24.92 s |

`H.goal_relations` (PR #112) passes on all 18 episodes.

**Older-template evidence.** Every Jackal run before the fix ran with its loaded centre of mass 0.5 to 4.7 cm below the spec's value.
That covers T4 and T5, the apartment validations r1 and r2 and the yard validation r1. The registry rows are re-validated with
perturbations before G1c in any case.

## A failure that is not this audit's (`diagnosis/`)

**Since resolved** (22 Oct, `artifacts/humanoid-replay-diag-r1/`): the humanoid replays bit for bit; a scene-wide telemetry column carried a dynamic prop's settling into its hash. The record below is kept as it was found.

On the apartment's humanoid variant, `Episode_ReplaysAreIdentical` fails: `hum_0`'s telemetry hash differs between replays in one
editor session. Seed 33 was run four times (`diagnosis/humanoid_replays.json`):

* this audit's commit, whole EpisodeInputsV2: failed, twice (run 2 against run 1, then run 3 against run 1);
* `main` a17ff4f, whole EpisodeInputsV2: failed;
* `main` a17ff4f, seed-only inputs: failed.

So it exists on `main` without this work and without perturbations. The canonical yard's A02 humanoid passes the same test. As far as
the records show, the full PlayMode suite had not been run on this variant before: the validations run one mirror test, and S3-B35's
post-merge suite ran on the Jackal apartment. Reported to the manager and not fixed here. All 21 other tests of those launches pass,
this audit's among them.

## Files

* `readback/<run>/`: `summary.json` and `editmode.xml`, and per seed `playmode.xml`, `episode_inputs.json`,
  `episode_inputs_applied.json` and `episode_receipt.json`.
* `readback/spawn_check.txt`.
* `com_rerun/<family>/<run>/`: `summary.json`, and per seed `episode_check.json`; `com_rerun/compare.json`.
* `diagnosis/`: the three diagnosis launches' `playmode.xml` and `humanoid_replays.json`.
* `scripts/spawn_check.py` and `scripts/com_compare.py`.

The full run directories (telemetry, traces, captures) stay in the run worktree, `var/unity-v2/spec-apply-r2/`,
`spec-apply-com-r1/`, `spec-apply-diag-r1/` and, in `spec-apply-main`, `spec-apply-diag-r2/`.
