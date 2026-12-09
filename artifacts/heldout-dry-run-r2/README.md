# S3-B35: the held-out dry run on real Unity (r2)

**What was run.** The S3-B35 lane (an AI agent) ran this on the Linux worker on **2026-10-22, 10:41 to 11:16 AEDT**, under
the worker lock:

* Unity 6000.3.25f1 on Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU.
* Commit `0d58cf1` of `claude/s3b35-controller-swap-a639d6`, in a detached run worktree.
* Driver: `scripts/stage3_heldout_dry_run.py run` (job script `e2-jobs/s3-b35-dry.sh`, unit `s3-b35-dry3`).

**Acceptance.** The plan's acceptance for S3-B35 (07, row S3-B35) is a dry run of seed 66 on one reference per robot. The run
covers all three DVC-heldout seeds (44, 55, 66) on three references:

| Reference | Spec | Robot |
|---|---|---|
| `apartment-jackal` | `catalogue/apartment_v1/reference/` | Jackal |
| `apartment-humanoid` | `fixtures/v2/apartment_v1/variants/humanoid/` | humanoid, A02 staged (20 files, hash record checked, tree `0fca9537…`) |
| `yard-jackal` | `catalogue/street_yard_v1/reference/` | Jackal |

**How each run went.** One reference is one `scripts/unity_v2_suite.py` call with `--episode-inputs v2 --dm1a-promoted`:

* Build and EditMode run once.
* Then each seed gets one fresh PlayMode launch. Its `in/episode.json` is the whole `EpisodeInputsV2` from
  `make_episode_inputs_v2` (held-out jitter, seed 66's controller swap, the held-out camera).
* The launch runs the one test `EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs`. Its episode is the session's first,
  the one a job keeps.

**DM1a in this run.** DM1a is not promoted. The dry run counts it as promoted only so that the held-out camera is exercised;
DM1a and DM1b stay soft gates.

**Camera seeds.** The run predates the manager's reading of 05 §13 (HANDOFF §7, 22 Oct): the held-out camera is for seed 66
only, and seeds 44 and 55 are jitter only. `make_episode_inputs_v2` gave every held-out seed the camera when this ran, so
seeds 44 and 55 recorded it too (their `episode_inputs.json` says `heldout_camera: true`). The camera renders by request
and advances no physics step, so their telemetry and gates are the jitter-only replays they now are. The code now sets
the camera for seed 66 only (`HELDOUT_CAMERA_SEEDS`).

## Result

The suite passed on every launch: build, EditMode, and the PlayMode test on 9 of 9 launches. **DVC-heldout is 1 on every
reference, overall and by component** (`replay.dvc_heldout`: seeds 44 and 55 jitter only, seed 66 the controller swap). E1's
episode check (`scripts/unity_v2_episode_check.py`) found no hard gate failure in any of the 9 episodes.

| Reference | Seed | Controller | Arrival (s) | Final distance (m) | Max tilt (deg) | Longest spell below 0.05 m/s away from the goal (`H.dyn_stuck`, s) | Hard failures |
|---|---|---|---|---|---|---|---|
| apartment-jackal | 44 | reference | 7.60 | 0.055 | 10.65 | 0.06 | none |
| apartment-jackal | 55 | reference | 7.06 | 0.054 | 9.44 | 0.06 | none |
| apartment-jackal | **66** | **swapped** | 7.96 | 0.125 | 9.40 | 0.06 | none |
| apartment-humanoid | 44 | reference | 2.94 | 0.095 | n/a | 0.02 | none |
| apartment-humanoid | 55 | reference | 2.94 | 0.095 | n/a | 0.02 | none |
| apartment-humanoid | **66** | **swapped** | 2.94 | 0.096 | n/a | 0.02 | none |
| yard-jackal | 44 | reference | 24.88 | 0.057 | 11.67 | 0.84 | none |
| yard-jackal | 55 | reference | 24.94 | 0.056 | 11.84 | 0.80 | none |
| yard-jackal | **66** | **swapped** | 23.44 | 0.133 | 11.71 | 0.06 | none |

**The swapped Jackal behaves differently from the follower, as intended.** It steers continuously by the NavMeshAgent's
desired velocity instead of stopping to rotate at each vertex:

* In the yard it arrives 1.4 to 1.5 s sooner, and its longest slow spell is 0.06 s. The follower's is 0.8 s, spent turning
  in place at the curb waypoints.
* In the apartment it is 0.4 to 0.9 s slower through the doorway.
* It ends 0.13 m from the goal: the agent brakes towards its 0.10 m stopping distance, and the arrival rule is 0.15 m.
* Neither reference has an obstacle that local avoidance would react to, so seed 66 here measures the steering change,
  not avoidance.

**The swapped Jackal keeps the scene's speed limit and turned in place nowhere** (from the telemetry in the run worktree).
Speeds count rows above 0.05 m/s. An in-place turn is a row under 0.05 m/s turning faster than 20 degrees a second.

* **Yard (the spec's 0.7 m/s, set for the 5 cm curbs):** seed 66 drives at a median 0.68 m/s, 95th percentile 0.703 m/s.
  * Every seed, the reference follower's 44 and 55 included, peaks briefly at 0.81 to 0.84 m/s as the chassis drops off a
    curb (t about 3.4 s and 21 to 22.5 s). This is above the spec's 0.7 m/s, so it matters for any gate on measured speed.
  * **The overshoot is gravity and pitch on the drop, not the commanded speed.**
    * Each peak lasts 2 to 4 rows (0.04 to 0.08 s). It falls exactly while the chassis tips from level (0 to 1 degree) to
      about 11 degrees, the angle at which the wheelbase straddles the 5 cm edge, and the root drops about 2 cm.
    * Seed 44 at the first curb: 0.742, 0.793, 0.829 m/s at t = 3.36, 3.40, 3.44 s while the tilt goes 1.4, 5.3, 10.3
      degrees and the root falls 0.109, 0.103, 0.093 m. At the second curb: 0.774, 0.814 m/s at t = 22.46, 22.50 s.
    * Outside those windows the speed is 0.69 to 0.71 m/s, and the median tilt while driving is 0.1 degrees.
    * Telemetry has no commanded-speed column. Both controllers' speed targets are `min(..., SpeedLimitMS)`, approached with
      `MoveTowards`, so the command never exceeds 0.7 m/s.
    * A gate on measured speed should read a short window or exclude support transitions; this one does not decide that.
  * Seed 66 tilts at most 11.7 degrees, like the follower; no flip.
  * The follower turned in place at the two curb waypoints, (5.9, 8.0) for 0.8 to 0.9 s and (10.0, 14.0) for 0.7 to 0.8 s.
    The swapped controller never turned in place.
* **Apartment (0.8 m/s):** seed 66's median is 0.75 m/s and its 95th percentile 0.815 m/s.
  * No seed turned in place anywhere, so none on the 3 cm living-room threshold.
  * The known flip there (a replan turning the Jackal in place on the threshold, HANDOFF §7) did not occur under either
    controller.

The speed limit is the one both controllers read (`JackalDriver.SpeedLimitMS`: the spec's `max_speed_m_s` capped at
1.0 m/s). The PlayMode test `HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives` checks it on a 0.7 m/s spec: the 95th
percentile is 0.702 m/s and it arrives (`../jackal-swap-r1/`).

**The humanoid's swap changes nothing measurable on this route.** The two fields are high-quality avoidance and a 0.5 s
replan. The clear 5.5 m route has no agent or obstacle within reach, so arrival is 2.94 s on all three seeds. The test
confirms the two fields were set (`episode_inputs_applied.json`: `humanoid_navmesh_cc_v1/swapped`).

**What the template applied** (`episode_receipt.json` → `episode_inputs`; `episode_inputs_applied.json`):

* the robot's offsets;
* every light of the spec times the gain: 4 lights in the apartment, the sun in the yard; gains 1.0724, 0.9300 and 0.9492
  for seeds 44, 55 and 66;
* every mover's schedule offset: 2 movers in the apartment, the pedestrian in the yard;
* the controller of each robot.

The receipt reported no problem. The dry-run table checks each spawn independently, from telemetry (`spawn_check` in
`heldout_dry_run.json`): every first pre-roll row stands within **0.23 mm and 0.002 degrees** of Python's
`effective_spawn` for the Jackal (lateral offsets up to 0.17 m, yaw up to 9 degrees) and exactly on it for the humanoid.
`Episode_AppliesTheEpisodeInputs` asserts the same with 0.02 m and 1 degree, plus the light intensities, the mover offsets
and the controller fields.

**The held-out camera** (`frames.json` of seed 66; `probe_b_vs_heldout_t10.png`, stream B's probe on the left and the
held-out camera's on the right at t = 10 s) recorded 31 samples (`probe_heldout`) in every launch. No canonical frame was
added (9 + 9 canonical, 61 stream-A and 31 stream-B samples, as before). DM1a and DM1b read its samples with the other probes:

| Reference | DM1a on the held-out camera (seeds 44 / 55 / 66) | DM1a on stream B's camera | DM1b, every camera |
|---|---|---|---|
| apartment-jackal | unmeasured (the Jackal is in the walls' shadow on every sample, as in S3-B30) | unmeasured | 0.0 |
| apartment-humanoid | 0.761 / 0.766 / 0.768 (1 measured sample each) | unmeasured / 0.666 / 0.666 | 0.0 |
| yard-jackal | 0.475 / 0.576 / 0.506 (5 / 5 / 1 measured) | 0.448 / 0.576 / 0.510 | 0.0 |

The yard's DM1a values sit below the plan's 0.6, on the held-out camera as on `yard_fixed` and `chase`. This is the same
open calibration as in S3-B30 and S3-B34 (the catalogue's caster box over-covers the body's shadow), not a new finding.

**Finding for the capture profile's review (G1c, G2b): the plan's mirror puts the held-out camera close to stream B's camera.**
The held-out camera is stream B's camera mirrored about the start-goal axis (05 §12.1), and both placement rules stand that
camera near the axis:

* `doorway_fixed` stands at the start-region boundary point nearest the goal centre.
* `yard_fixed` stands at the midpoint of the start region's far edge.

So the mirror moves the camera only a little: 0.43 m and 5.5 degrees of heading from `doorway_fixed` on the apartment
references, 0.89 m and 3.6 degrees from `yard_fixed` on the reference yard. The probe sheets show nearly the same view. As
placed today, the held-out camera tests the shadow gate from a slightly shifted viewpoint, not from another side. If the
operator wants an independent view, the rule needs another anchor, such as a mirror about the axis through the goal region
perpendicular to the route, or a fixed lateral offset. That rule change is the profile review's to make, not S3-B35's: the
rule's constants are hashed into `rule_sha256`.

## r1 (set aside)

* **What ran.** At commit `102d865` (10:31 to 10:35), only `apartment-jackal`, under `var/unity-v2/heldout-r1/` in the run
  worktree.
* **Outcome.** Same result: DVC-valid on 3 of 3 seeds, the test passed.
* **Why it is set aside.** Its receipt's `position_after` read the Jackal's chassis transform right after
  `ArticulationBody.TeleportRoot`, which updates that transform only at the next physics step. So the receipt showed the
  nominal spawn, while the telemetry showed the moved one (within 0.1 mm of `effective_spawn`).
* **The fix.** Commit `0d58cf1` records `position_target`, and the table checks every spawn from telemetry.
* **The unrun units.** The humanoid and yard runs of r1 were stopped before they queued (unit `s3-b35-dry2`, by its exact
  name) and run here.

## Files

* `heldout_dry_run.json`: everything above, per reference and seed:
  * suite result and seconds;
  * controller, gain and applied record;
  * `spawn_check` and frame counts by kind;
  * DM1a and DM1b per camera;
  * hard failures, DVC-valid and robot summaries;
  * DVC-heldout overall and by component;
  * the hash of `config/heldout_replay_v1.json`.
* `<reference>/summary.json`: the suite's summary (template hash, staging, stages, the `episode_inputs` form).
* `<reference>/seed_<n>/`:
  * `episode_inputs.json` (the bytes Unity read);
  * `episode_inputs_applied.json` and `episode_receipt.json` (what it applied);
  * `episode_check.json` (E1's verifier).
* Seed 66 also has `frames.json` and `probe_b_vs_heldout_t10.png`.
* Telemetry, traces, probe PNGs and Unity logs stay in the run worktree
  (`~/Dev/projects/SceneLab-runs/s3b35-run/var/unity-v2/heldout-r2/`).

Rebuild the table from the run directories with:

```bash
uv run --frozen python scripts/stage3_heldout_dry_run.py table --root <run root> --out artifacts/heldout-dry-run-r2
```
