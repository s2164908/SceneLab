# Evidence index

Everything committed under `artifacts/` is sanitised evidence that was produced by the code in this
repository: receipts, manifests, logs, small JSON summaries and a few PNG frames. Raw frames (EXR),
per-job workspaces, artifact stores and the evidence inside exported bundles stay on the worker and are
git-ignored. [`../docs/status.md`](../docs/status.md) says what each piece of evidence establishes.

**Do not rename or move a directory.** The handoff records in `handoffs/` pin files by path and hash.
A newer run gets a new suffix (`-r2`, `-r3`) next to the old one; the old one stays as the "before".

## Stage 3.1

- [`stage31-s-step3-r1/`](stage31-s-step3-r1/README.md): exact 200 Hz manual stepping on the V3 foundation.
- [`stage31-s-reb-r1/`](stage31-s-reb-r1/README.md): ten PVC/concrete drops with pair-specific restitution 0.55 ± 0.02.
- [`stage31-arm-grasp-r1/`](stage31-arm-grasp-r1/README.md): the V3 Jackal arm, prismatic gripper and
  contact-gated FixedJoint lifecycle on real Unity; an integration check, not a capability gate.
- [`stage31-integration-r1/`](stage31-integration-r1/README.md): one fresh integration run over the
  physical humanoid, vehicle, arm/grasp, materials and safety seams; 34/34 EditMode and 7/7
  PlayMode, including five-launch S-CAR1 stopping checks.
- [`stage31-s-buoy-r1/`](stage31-s-buoy-r1/README.md): the density-500 box settles exactly half
  submerged in the real V3 water test; the Jackal comparison remains open.
- [`stage31-integration-r2/`](stage31-integration-r2/README.md): the final combined component run:
  37/37 EditMode and 8/8 PlayMode, including S-CAR1 and S-BUOY readings.
- [`stage31-safety-events-r1/`](stage31-safety-events-r1/README.md): per-frame built-scene safety
  decisions written through `EpisodeRunnerV3`; a component check, not a capability gate.
- [`stage31-integration-r3/`](stage31-integration-r3/README.md): the complete V3 component suite
  after scene-load serialization fixes; 40/40 EditMode and 10/10 PlayMode.
- [`stage31-capability-scenes-r1/`](stage31-capability-scenes-r1/README.md): build/run checks for
  representative generated capability-1 and capability-9 scenes; not physical pass claims.
- [`stage31-integration-r4/`](stage31-integration-r4/README.md): the suite after restoring every
  persistent runtime script identity: 42/42 EditMode and 10/10 PlayMode.
- [`stage31-cap1-e2e-r1/`](stage31-cap1-e2e-r1/README.md): a generated canonical capability-1 job
  re-verified from raw telemetry and contacts: restitution 0.550000 and apex 0.324214 m.
- [`stage31-cap5-control-r1/`](stage31-cap5-control-r1/README.md): same-launch capability-5 hazard
  and control execution; control evidence passes integrity but fails because gait moves only 0.034 m.
- [`stage31-vehicle-lane-corridor-r1/`](stage31-vehicle-lane-corridor-r1/README.md): real Unity
  42/42 EditMode and 2/2 CarSafety PlayMode checks; sidewalk actors no longer trigger a false car
  stop while in-lane S-CAR1 braking remains green. The lane-change error spike remains open.
- [`stage31-vehicle-lane-corridor-r2/`](stage31-vehicle-lane-corridor-r2/README.md): 42/42 EditMode
  and 3/3 CarSafety PlayMode checks; capability 9 now reports its constrained obstacle stop and its
  canonical obstruction lies beyond the provisional 9 m/s stopping envelope.
- [`stage31-vehicle-lane-physical-r5/`](stage31-vehicle-lane-physical-r5/README.md): 43/43 EditMode
  and 3/3 CarSafety PlayMode checks; the physical 3.5 m lane change reaches its target within
  0.15 m after fixing active-lane continuation and steering inversion.
- [`stage31-vehicle-lane-physical-r6/`](stage31-vehicle-lane-physical-r6/README.md): the measured
  repeat of that lane change: 0.011 m endpoint error against the 3.5 m target.
- [`stage31-cap8-e2e-r5/`](stage31-cap8-e2e-r5/README.md): canonical capability 8 hazard and
  control recomputed from raw evidence: 11.3326 m protected gap and a passing control.
- [`stage31-cap9-e2e-r4/`](stage31-cap9-e2e-r4/README.md): canonical capability 9 hazard and
  control: a 0.0104 m lane change, clear swept path and a passing 60 m control.
- [`stage31-cap2-bind-audit-r7/`](stage31-cap2-bind-audit-r7/README.md): a clean-clone
  scene-binding audit; every expected V3 runtime component loads, while the Jackal chassis
  instability is retained as a failing capability-2 diagnostic.
- [`stage31-cap7-e2e-r9/`](stage31-cap7-e2e-r9/README.md): canonical capability 7 refuses
  water with a 0.7711 m leading-edge gap and reaches the dry-route control goal.
- [`stage31-vehicle-lane-merged-r1/`](stage31-vehicle-lane-merged-r1/README.md): focused merged
  CarSafety PlayMode 4/4; lane-change start 0.000 m, end 3.511 m, target 3.500 m,
  error **0.011 m**.
| Directory | What it is | State |
|---|---|---|
| `stage31-s-step3-r1/` | three fresh live Unity V3 launches prove 4 × `Physics.Simulate(0.005)` per 0.02 s frame, exactly 6,000 episode steps, and identical placeholder telemetry | spike passed; not a capability or gate result |

## Runtime and the S0 gate (T00)

| Directory | What it is | State |
|---|---|---|
| `runtime-lock/` | the real probe behind the stage 1 Windows lock, now `config/runtime.windows-stage1.lock.json` | stage 1 |
| `runtime-lock-linux/` | the real Vulkan probe behind `config/runtime.lock.json` on the Linux worker (DEC-14) | **current** |
| `s0-smoke/` | the warm S0 run (70.2 s); `timing.json` carries both baselines | baseline for the M2 timing |
| `s0-smoke-cold/`, `s0-smoke-cold2/` | the first cold attempts, which did not pass (`valid=false`) | diagnostics |
| `s0-smoke-cold3/` | the passing cold run (149.984 s) | baseline for the M2 timing |
| `s0-smoke-r2/` | a re-run against the builder-v1 template pin | superseded |
| `s0-smoke-r3/` | the cold run on the builder-v2 template (156 s) | superseded (handoff H1a r4) |
| `s0-smoke-r4/` | the cold run after the Unity DTO test was made spec-agnostic and the lock regenerated | stage 1 Windows (handoff H1a r5) |
| `s0-smoke-linux/` | the cold S0 run on the Linux worker's Vulkan lock (111 s) | **current** (handoff H1a r6) |

## Reference scene and captured execution (T03, T04)

| Directory | What it is | State |
|---|---|---|
| `reference-build/` | builder v1: the build and its suites (10/10 EditMode, 6/6 PlayMode) | superseded |
| `reference-build-r2/` | builder v2: 14/14 EditMode and 7/7 PlayMode | superseded |
| `reference-build-r3/` | the same suites with the spec-agnostic DTO round-trip test (template `057f24d7`) | stage 1 Windows |
| `reference-build-linux/` | the same suites on the Linux worker: 14/14 EditMode and 7/7 PlayMode | **current** (handoff H1a r6) |
| `execution-reference/` | builder-v1 capture of the reference; V was unmeasurable on it | the "before" |
| `execution-reference-r2/` | builder-v2 capture with `numeric_metrics.json` and `exposure_check.json` | superseded by `-r3` for the framing measurement |
| `execution-reference-r3/` | the reference re-captured after the framing measurement landed: 14/14 hard gates, luminance unchanged (exit/mid 102.7, near/mid 67.7) and `framing_ok=1.0` | stage 1 Windows (handoff H2a r3) |
| `execution-reference-linux/` | the reference captured on the Linux worker: 14/14 hard gates, the same luminance and framing as `-r3` (exit median 0.24127 against 0.24120) | **current** (handoff H2a r4) |
| `execution-lighting-defect/` | builder-v2 capture of the real `lighting_no_entry` defect | stage 1 Windows (pinned by H2a r2 only) |
| `execution-framing-defect/` | real capture of the seeded `camera_framed_out` defect (the F winner's crooked exterior camera): the mouth and robot are clipped at the bottom edge (86 robot border pixels, 138 opening border pixels) while every hard gate still passes | stage 1 Windows (handoff H2a r3); the "before" of the r7 repair |
| `execution-framing-defect-linux/` | the same seeded `camera_framed_out` defect captured on the Linux worker: 14/14 hard gates, 86 robot and 138 pipe-mouth border pixels | **current** (handoff H2a r4) |
| `handoffs/` | H1a (S0), H1b (contracts, fixtures, locks) and H2a (execution) records; the highest `-rN` of each is current | see names |

## Backend, scheduler and recovery traces

`callbacks/`, `leases/`, `scheduler/`, `recovery/` and `isolation/` hold the traces the plan asks for
(T05, T06, T15, T17). Tests write them to a scratch directory; refresh the committed copies on purpose
with `SCENELAB_WRITE_TRACES=1` (see [`../docs/dev_conventions.md`](../docs/dev_conventions.md)).
`callbacks/n8n-mock-run.json` records the 2026-10-06 imported-workflow mock loop (workflow id,
credential shape without secrets, run, delivery row and n8n execution trail); `n8n-mock-run/` and
`n8n-mock-run-r2/` hold that loop's simulated run summaries.
`callbacks/n8n-unity-run.json` records the same loop on the real Unity executor (RTX 3060, four
jobs, offline critic model, US$0, an ACCEPTED pipeline outcome with `v_calibrated=false` and a
verified bundle); `n8n-unity-run/run.json` is that run's summary.
`recovery/real-worker-loss-2026-10-06.json` records the real-host T17 demonstration: the worker was
killed mid-reference-job, the editor died with it, recovery reaped the leased job (attempt 2,
fencing token bumped) and the resumed run completed on the real editor; `7f08bf3d-recovered.json`
is the typed recovery summary and `t17-recovery/run.json` the resumed run's summary.

| Directory | What it is | State |
|---|---|---|
| `contracts/`, `persistence/`, `migration/` | T01 and T02 test output and hashes; `migration/` verifies the original macOS source host |
| `model-canary/` | the live text canary and the vision transport probe (T08) |
| `model-canary/linux-r1/` | the plan's T08 canary on the Linux worker's reference frames (2026-10-14): text and vision passed on `deepseek-flash`, US$0.00075 | passed (WS1 item 10) |
| `model-canary/live-canary-r2/` | the live text canary re-run on 2026-10-06 with the project's `.env` credentials | passed, US$0.000216 |
| `deepseek-probes-r1/` | stage 3 S3-B04: the DeepSeek API probes DP1 to DP6 on `deepseek-flash` (2026-10-15, `scripts/deepseek_probes.py`): `probes.json` (32 calls) and `dp3-long-reasoning.json` (4 calls); read in [`../reports/deepseek_probes.md`](../reports/deepseek_probes.md) | answered, US$0.0418 |
| `stage3-price-check-r1/` | stage 3 S3-B19 (DEC-38): the one locked-price call on `deepseek-flash` for the role `offline_judge` (2026-10-15, `scripts/stage3_price_check.py`): `price_check.json` | passed, US$0.000028 |
| `planning/` | the live planner calibration (DEC-3), the role calibration for evolution, ranker and meta-review, and a planned scene (T07, T13) |
| `search-canary/` | a live cited search (T12) |
| `search-canary/r2/` | the 2026-10-06 re-run: DuckDuckGo's HTML endpoint answered `202` with no links (rate-limited), so the canary reported `unavailable`; the optional SearXNG discovery transport addresses this | diagnostic |
| `search-canary/r3/`, `r4/`, `r5/` | three further re-runs on 2026-10-06 (11:02, 12:30 and 17:45 UTC; the questions "Unity URP camera target texture render" and "...capture"): all `unavailable`, no allowlisted source retrievable | diagnostic |
| `search-canary/r6/` | the re-run at 21:00 UTC on 2026-10-06 (08:00 local on 2026-10-07): **passed**, three attributable docs.unity3d.com sources with content hashes; the first successful retrieval since the original canary | passed; a later E run (`run-r3-E-search/`) still found search unavailable |
| `search-canary/linux-r1/` | the deterministic canary on the Linux worker through SearXNG (2026-10-14): HTTP 200, 20 links, three docs.unity3d.com sources | passed (DEC-18) |
| `search-canary/linux-live-r1/` | the live canary: the locked search role wrote "URP camera capture frame render texture"; US$0.000417 on ledger run `3deed812` | passed (DEC-18) |

## Seeded-defect repair (T18)

Each run directory holds `mvp-demo.json`; a later one also holds `analysis.json` produced by
`scenelab bundle-summary` from the run's verified bundle. The bundles themselves stay on the worker.

| Directory | What it is | State |
|---|---|---|
| `mvp-demo/` | the first real geometry run, on builder v1 | superseded |
| `mvp-demo-offline/` | the offline mechanism demo against the simulated executor; all three classes accepted | simulated, never a research result |
| `mvp-demo-r2-geometry/` | real geometry repair on builder v2, critic given anonymous frames and no prompt | real, V did not pass |
| `mvp-demo-r3-geometry/` | the same with labelled frames and the prompt supplied | real, V did not pass |
| `mvp-demo-r4/` | all three classes with the final critic input (geometry repaired, lighting not triggered, motion truncated) | real, V did not pass |
| `mvp-demo-r5-F-lighting/` | condition F with exploration, tournament and meta-review: lighting repaired (near/mid 1.0 to 89.6) | real, V did not pass |
| `mvp-demo-r6-F-motion/` | condition F after the evolution recalibration: motion repaired (18.0 to 21.0 m) by a debug child, a refine child ranked above it; US$0.12, 28 minutes | real, V did not pass |
| `mvp-demo-r7-F-framing/` | real repair of the seeded exterior framing defect (the F winner's crooked camera): the measured `framing_ok` went 0.0 → 1.0 on every refined child and replay (0 robot border pixels, opening fully inside), triggered by the cited framing findings (the evolution prompt already states the baseline height, yaw and pitch, so this is not a discovery of the target pose; see the ledger, T18); 27 live calls, US$0.169, 28 minutes, verified bundle; V abstained on all three replays | real, terminal FAILED (uncalibrated V) |
| `mvp-demo-r8-F-repeats/` | real repeats of the lighting and motion defects in one command: lighting `near_mid_ratio` 1.0 → 100.0 (US$0.175, 30 minutes, 27 calls) and motion `robot_max_z_m` 18.0 → 21.0 m through a debug child (US$0.104, 22 minutes, 17 calls), each with a verified bundle; V abstained on all replays, so the runs are terminal FAILED | real, no acceptance (uncalibrated V) |
| `vision-calibration/` | the twelve stage 1 calibration captures (T11, Windows): `captures.json`, `manifests/`, `answer-key.json` and the critic-only `report.json` and `report-repeat.json`; the frames, the store and the rating package were lost with the Windows worker | stage 1 record; superseded by `vision-calibration-linux/` |
| `vision-calibration-linux/` | the twelve calibration scenes captured again on the Linux worker (DEC-14, 2026-10-14): `captures.json`, `manifests/`, `answer-key.json`; `ratings/` (the two DEC-17 agent raters' CSVs and the transcript audit) and `report.json` (the live critic, the ratings and V under each rule; US$0.148426); the frames, the store and the blinded rating package stay on the worker | real; **V was frozen against `report.json` (X1, DEC-19)**: agent ratings, not human ones |
| `run-r1-D/` | the first real prompt run (`scenelab run`, condition D, live planner, one exploration round): three planner scenes, two rankings, four children, the winner replayed; US$0.19, 51 minutes | real, V did not pass |
| `run-r2-F/` | completed, resumed real prompt run with condition F and search enabled: five candidates, eight successful Unity jobs, 34 live calls, US$0.289047, a verified bundle; retrieval was unavailable | real, terminal FAILED; H passed on all three seeds, V fail/abstain/abstain |
| `run-r3-E-search/` | completed real prompt run with condition E and `--search` (2026-10-07, about 08:00 to 08:34 local; only `run.json` is committed): three planner scenes, three refinement children, six candidates, nine Unity jobs, 26 live calls, US$0.153939, 33.5 minutes, a verified bundle. The retrieval step ended `SEARCH_UNAVAILABLE`, so the bundle holds no retrieved content; V abstained on all three replays | real, terminal FAILED (uncalibrated V); retrieval unavailable again |
| `run-r4-E-search/` | the real condition-E run `e274770e` with `--search` on the Linux worker (created 2026-10-14 12:10, stopped at the handover, resumed at 12:56; `run.json` and `search-tasks.json` are committed, the bundle and its evidence stay on the worker): six candidates, six Unity jobs, 15 model calls, US$0.141047; the search and retrieval tasks `SUCCEEDED` with three cited docs.unity3d.com sources (weakly relevant) | real; **X3**: a verified bundle carries retrieved, cited content; the run itself ended `STOPPED_BUDGET` on its wall-time cap, nothing accepted |
| `ws2-real-checks/worker-loss/` | WS2 item 9 on the Linux worker (2026-10-14): the driver killed mid-job, the guard stopping the editor, `recover-run` snapshots and the resumed run; `check.json`, `recovered.json` and the run's `run.json` | real; ACCEPTED, `source_dirty=false` |
| `ws2-real-checks/restart-before-commit/` | WS2 item 8 / T05: the driver died between upload and commit; recovery and resume committed attempt 2 once | real; ACCEPTED |
| `ws2-real-checks/cancel/` | WS2 item 5 / T04: an API cancel while the editor ran; the editor stopped 4.9 s later | real; CANCELLED, logs kept |
| `ws2-real-checks/redis-restart/` | WS2 item 7 / T06: a real run while Redis was flushed and restarted, with the watchdog cycling beside it; `check.json`, `run.json`, `watchdog.log` | real; ACCEPTED with one event stream; Redis held no hints (the watchdog leaves a driver-owned run alone) |
| `t09-defect-repair-B/` | T09's standalone step (2026-10-14): the plan's two-defect condition-B repair with live models under the frozen V; `mvp-demo.json` is committed, the bundles, store and workspaces stay on the worker | real; geometry ACCEPTED, motion FAILED on its seed-22 replay; US$0.0648 |
| `callbacks/n8n-linux-branches/` | T15 / WS2 item 6 on the Linux worker (2026-10-14, DEC-20): four n8n-entered runs, driven offline, whose callbacks took the accepted, stopped, cancelled and failed branches live; the failed case before and after A2-013 | live n8n, simulated runs (no spend) |
| `callbacks/n8n-docker-smoke.json` | T15 (2026-10-14 13:40Z): one simulated run through the operator's own n8n container (`compose.n8n.yaml`) and API after the workflow was published: webhook 202, run ACCEPTED, the signed callback verified and took `PresentArtifacts` (n8n execution 4) | simulated (mechanism only); the operator's setup works end to end |
| `x2-repairs-r1/` | X2 (2026-10-14): the three MVP seeded-defect repairs under condition F with live models, A3-003's prompt and the frozen V; `mvp-demo.json` is committed, the bundles, store and workspaces stay on the worker | real; **geometry and motion ACCEPTED** under the frozen V, lighting FAILED (V abstained on one replay); the geometry bundle is the release asset `x2-geometry-short-pipe.tar.gz` of `demonstrations-v1` |
| `ai-visual-review-2026-10-06/` | user-requested review by this Codex session's vision capabilities: 12 calibration scenes and all three latest F replays, original frame hashes, labelled contact sheets, JSON and written assessment; `framing-repair-review.md` adds the follow-up review of the r7 framing repair | AI engineering review; four references pass, eight defects and latest F fail (cropped exterior), and the repaired r7 exterior passes; zero human raters, no historical status rewrite |

The frozen visual gate is uncalibrated, so no real run is a calibrated acceptance (see
[`../docs/unity_io_contract.md`](../docs/unity_io_contract.md) section 5, calibration amendment 2).

## Evaluation (T19)

| Directory | What it is | State |
|---|---|---|
| `engineering-v1/` | the real 24-slot engineering A/B: conditions A and B, live DeepSeek V4 Flash, real Unity jobs, resumable ledger, `summary.json`/`summary.md`/`runs.csv`, and the two admission estimates `admission-40h.json` and `admission-168h.json` | **current**; 24/24 recorded, no errors, no acceptances (V uncalibrated); the report's "repaired" column is 0/9 for both conditions by definition (see `docs/benchmark.md`) |
| `engineering-v1-df/` | the same suite for conditions D and F (ledger and two logs; the workspaces stay local): **7 of 24 slots** recorded (three D, four F; six clean-reference and one geometry slot) between 05:09 and 07:42 local on 2026-10-07, US$0.908, 2.2 worker-hours, none accepted | real but **partial and closed** (DEC-16): never resumed, since its header pins the Windows lock; not a comparison; the D/F comparison runs as `engineering-v1-df-r2/` |
| `engineering-v1-df-r2/` | the D/F engineering comparison (DEC-16): 24 slots, conditions D and F, live models and real Unity jobs on the Linux worker, judged by the frozen V; the ledger, `runs.csv`, `summary.json`, `summary.md` and the command's log (`benchmark.log`); the workspaces stay on the worker | **current**; 24/24 recorded, no errors; D accepted 11/12, F 10/12; US$3.07 |
| `engineering-v1-ab-dec9-r1/` | the DEC-9 clean re-run (S3-B41, DEC-29): A and B on the geometry and motion defects × seeds 11, 22, 33 (12 slots) from the tag `v0.1.0-research-prototype` on the Linux worker, post-A3-003 evolution prompt, frozen V; the ledger, `runs.csv`, `summary.json`, `summary.md`, `benchmark.log` and `memo.md`; the workspaces stay on the worker (mirrored to `/data/scenelab-evidence/dec9-rerun-r1/`) | **current**; 12/12, no errors; target reached through a debug child B 6/6, A 0/6, every B run ACCEPTED; US$0.2131; agent-calibrated (DEC-25) |
| `engineering-v1-offline/` | the same 24-slot schedule against the simulated executor | simulated, marks the harness mechanics only |
| `pilot-v1/` | the held-out A-F pilot (S3-B42, DEC-24): the tag `pilot-v1`, the admission record `admission.json` fixed before any held-out outcome, the booked hours `booking.json`, and `README.md` (how it runs and what it may read); the raw ledger, workspaces and store stay on the worker's `/data` disk (DEC-34) | admission **full, 180 runs** (54.35 of 623.93 worker-hours); runs not yet recorded; every result agent-calibrated (DEC-25) |
| `release-v1.json` | the assembled T20 release manifest (real A/B plus the offline demo); it pins document hashes, so rebuild it with `scripts/make_release_manifest.py` after any edit to `README.md`, `plan.md` or `docs/{status,operator_guide,limitations,benchmark,unity_io_contract}.md` | `scenelab verify-release` passes with five listed incomplete markers |
| `audit-2026-10-07/` | the hand-over audit: what was re-verified against the ledger's claims, how, and what was corrected | see its `report.md` |
| `x5-rehearsal-2026-10-14/` | an AI agent's rehearsal of the colleague replay (DEC-22) from a clean clone of `main`: its notes, raw logs, and what happened to each of the 20 gaps it found | accepted as X5 on 2026-10-15 (DEC-23), as an agent's replay, not a person's; its run was ACCEPTED (`v_calibrated=true`) and verified; the clone and its bundle were deleted once the notes were committed |
| `mirror-restore-2026-10-15/` | S3-B11 (stage 3 ops lane, an AI agent): the first full mirror of the worker's evidence to `/data` (44 GB from four sources and a `pg_dump`, 57 s) and an incremental `scenelab mirror run`; then `scenelab mirror restore-test` restored the accepted X2 geometry bundle `bba897c7` from the mirror byte for byte and `verify-bundle` passed on the copy with its raw evidence | real; the mirror and the restored copy stay on `/data` (same machine: RK13 partly open) |

## Stage 3 Unity builder (WS-A, WS-B)

| Directory | What it is | State |
|---|---|---|
| `scenespec-v2-dto/` | S3-B23's first real run (r1, commit `fb1322b`): the v2 builder (`UnityProjectV2/`) and its EditMode suite on both canonical v2 fixtures: per fixture `summary.json`, `build_receipt.json`, `build_phases.json`, `hierarchy.json`, `dto_roundtrip_report.json`, `editmode.xml` | real; **did not pass** (21 of 24: Mono overflow handling and a test defect); superseded |
| `scenespec-v2-dto-r2/` | S3-B23's acceptance run (r2, commit `21f00f7`), the same files | real; **passed**: `SceneSpecV2Dto_RoundTrips_CanonicalFixture` and 24 of 24 EditMode tests on both fixtures, the DTO byte-identical to each spec |
| `tp1-snapshot-check-r1/` | S3-B03, E2's half, the W0 warm-Library snapshot check for `UnityProjectV2/`: `summary.json` | real; Library 1.75 GB in 28,394 files, copy 4.5 to 6.2 s (target ≤ 10 s, met; the copy ran from the page cache, so a cold copy is still to be timed), the copy equal to the source |
| `tp1-snapshot-check-r2/` | S3-B03, E2's half, the Library copy again with the source's page cache dropped before each copy (`--cold`): `summary.json` | real; five cold copies take 9.4 to 12.4 s (the best inside the 10 s target, the slowest not, so `within_target` is false), against 4.5 to 6.2 s from the page cache; the pilot was running on the same disk |
| `tp1-pipe-jobs-r1/` | S3-B03, the ops half: ten warm pipe jobs with `-timestamps` on the Linux worker under one lock hold (commit `62d577e`, unit `s3-ops-tp1-r1`, 2026-10-16 14:16 to 14:38) after one discarded warm-up job: `timing.json` per job (phases, launch segments from the editor logs, bytes, GPU and load samples), `summary.json`, `memo.md` (the TP1 memo), `e2-log-reading.md` (the E2 lane's reading of the editor logs) | real; **acceptance met**: named phases explain 100% of job wall (coarse) and 94.5% at the lowest job (fine, from the editor's own timestamped logs), against the 90% threshold; jobs average 117.7 s of worker wall (sd 1.5 s), against the plan's reference of about 116 s; the raw logs (2.8 GB) stay on the worker in `/data/scenelab-evidence/tp1-pipe-r1/` |
| `s-probe-w0/` | S3-B30 W0 half, spike S-PROBE, first run (commit `e9ce4dd`): `s_probe.json`, `summary.json`, two probe images | real; Question 1 answered (casters render under an empty filter); footprint columns invalid (stale `Collider.bounds`); superseded |
| `s-probe-w0-r2/` | S-PROBE second run (commit `8f4f0db`): `s_probe.json`, `summary.json`, three probe images | real; Question 1 again; footprint columns still invalid (`Camera.WorldToScreenPoint` used the wrong pixel rect, cause in the README); superseded |
| `s-probe-w0-r3/` | S-PROBE third run (commit `5e48654`): `s_probe.json`, `summary.json`, four probe images | real; **both questions answered**: casters render under an empty filter; the footprint is measurable (200 px) to 3.5 m (Jackal-sized caster, chase), 5 m (doorway), 12 m (yard); the shadow is gone past the 50 m shadow distance |
| `s-urp-r1/` | S3-B24, spike S-URP, first series (commit `62ebdb2`): `summary.json` of 22 launches and two launch reports | real; template hash unchanged after every launch; two 5 m launches flagged by an over-strict effect check; superseded |
| `s-urp-r2/` | S-URP series r2 (commit `cd8c266`): `summary.json` and one `s_urp.json` per launch (22) | real; **passed**: both routes (an in-memory clone of the pipeline asset, and set-and-restore) leave the template hash unchanged over ten launches each, apply the requested shadow distance and cascades, restore the original state, and move where a shadow is drawn |
| `s-step-r2/` | S3-B24, spike S-STEP, run r2 (commit `cd8c266`): `s_step.json`, `summary.json` | real; **incomplete** (the wait-loop row failed to write): one physics step per frame in 1,600 of 1,600 frames for plain, rendering and stalled frames; superseded by r3 |
| `s-step-r3/` | S-STEP run r3 (commit `ff0a3c2`): `s_step.json`, `summary.json` | real; **passed**: `Time.captureDeltaTime = fixedDeltaTime` gives exactly one physics step per frame in 1,600 of 1,600 frames for plain, rendering and stalled frames and for the `WaitForFixedUpdate` loop; a time scale of 0.5 breaks it |
| `humanoid-placeholder-r3/` | S3-B26's third real run (commit `4253581`): the humanoid placeholder's PlayMode suite on the `street_yard` fixture: `summary.json`, `build_receipt.json`, `build_phases.json`, `hierarchy.json`, `dto_roundtrip_report.json`, `editmode.xml`, `playmode.xml`, `humanoid_placeholder.json` | real; **did not pass** (PlayMode 3 of 4: no complete path through the 1.0 m doorway); EditMode 26 of 26; superseded |
| `humanoid-a03-qualification-r2/` | S3-B26: the CC0 humanoid fallback A03 (KayKit Rogue) qualified under Unity: `cc0_fallback_qualification.json`, `summary.json` | real; **qualified** (`Avatar.isHuman`, 12 capsules bound, looping in-place walk clips); its walk envelope gives `r_h` 0.567 m at the template height |
| `humanoid-a03-turns-r4/` | S3-B26 T9 diagnostic: A03 walking through the humanoid driver on a straight route and 45 and 90 degree turns, three clips: `a03_turns.json`, `table.md`, `summary.json`, `playmode.xml`, `README.md` | real; **passed** (an agent measurement): r_h 0.594 m (`Walking_A`), 0.566 m (`Walking_B`), 0.579 m (`Walking_C`); turns do not widen the envelope; the earlier runs measured the bind pose (Animator culling) |
| `humanoid-a02-prep-r1/` | S3-B26 T9, A02 preparation: the radius measurement with an asset switch (`AvatarTurnTests`) and `scripts/unity_v2_playmode.py --stage` (Tier 2 bytes copied into the disposable workspace against a hash record), a dry run on a STAND-IN built from A03's files (`standin-dry-r2/`: A03's mesh and clip, not A02) and the A03 regression (`a03-regress-r1/`), `README.md` with the real run's command | real; **passed**; **not an A02 measurement** (the operator's files are pending); the refactored A03 test reproduces `humanoid-a03-turns-r4/` exactly |
| `humanoid-a02-turns-r1/` | S3-B26 (T9): the radius of Unity Starter Assets (A02, Tier 2, bytes outside git) on straight and 45 and 90 degree routes at 1.8 m, from the operator's staged files with their hash record checked: `summary.json` (staged tree hash), `a02_turns.json` (the test's report: the armature found, both blend trees, the walk clip, the speed), the first failed attempt (`first-attempt-failed/`), `README.md` | real; **passed**: r_h 0.4004 m on all three routes (`Walk_N` at 2.0 m/s), a 1.0 m door by the rule |
| `humanoid-a02-skating-r1/` | S3-B26 (T9): the foot-skating ratio (DM4a) of A02 (Tier 2, bytes outside git) and of the CC0 fallback A03 on a straight walk through the driver, under every reading of the definition: `foot_skating.json`, per avatar `summary.json`, the Unity-side `*_skating.json`, the radius test again, and the per-step foot traces (`*_skating_<clip>.csv`), `README.md` | real; **A02 `Walk_N` 14.13 percent under DM4a's adopted definition (steady steps; DEC-42, corrected 20 Oct: the 10 percent limit is not met, recorded, not a stop)** and 8.48 percent under the whole-walk minimum it was first accepted under (11 to 16 percent under other readings); A03 55 to 71 percent; r_h unchanged |
| `a02-build-r1/` | S3-B26 (S3-B33): A02 (Tier 2, bytes outside git) as the humanoid's body in a build (staged per job against the hash record, the placeholder where the bytes are absent) and the humanoid's step offset 0.30 to 0.20 m: every run in order (the first runs failed on unreceived animation events and on replays that differed by up to 4 mm until the Animator rebind; the 0.25 m correction left a 7-step contact on the 3 cm threshold: kept), the final verification (yard suite 19 of 19, r_h 0.4004 m and skating 8.48 percent unchanged, the clean humanoid on the draft apartment clean on 3 seeds with bit-identical replays, D9 detected 3 of 3), `README.md` | real; replays identical with A02 in an episode; step offset 0.20 m |
| `apartment-validation-r1/` | S3-B33: the apartment's seeded-defect fixtures, clean controls, calibration fixtures and determinism replays on real Unity (E1's injector and verifier as they are, the draft reference apartment and six documented variants; humanoid rows on A02): `validation_apartment.json` (the table), `results.md`, `determinism.md` (replays and first-step states), `set_aside_runs.md` (every run of an earlier fixture version or a failed launch with its gates and cause), `runs/` (compact evidence per run), `a02_hairpin/` (D7's premise), `d4_doorway_flip.json`, `toe_writer/` (the telemetry writer of the toe columns, verified), `README.md` | real; CAL1, CAL2, CAL3, D15, D6, D10a, D10b, D9 detected 3 of 3 with clean controls; D4 control NOT clean (five revisions); D5, D8, D7 as in the README; capture-based rows wait for S3-B30 |
| `apartment-validation-r2/` | S3-B33 at the Jackal's 0.455 m radius (DEC-46): the same table, determinism and set-aside appendix as r1, with D4's control at fixture revision 9 and D6's at revision 3, `runs/` (compact evidence), `README.md` (the radius's consequences: 1.0 m doors, the threshold flip) | real; every registry-gate defect detected 3 of 3 with clean controls, D4 included, D3 and D14 by LPI; D16 and CAL4 not evaluated |
| `apartment-validation-r1/jackal_tracking/` | S3-B33 / S3-B25: the Jackal's tracking error against the plan it steers by over 43 recorded runs, and the NavMesh-radius margin it leaves at doorways (for the G1a/G1b radius decision) |
| `apartment-validation-r1/doorway_flip_repeats/` | S3-B33 / S3-B25: repeats of the D4 control at the living-room doorway's 3 cm threshold (rear-wheel lift, one tip-over in five) against a 2 mm variant |
| `jackal-import-r4/` | S3-B25 T1 to T3: the offline import and bake of the A01 Jackal (`summary.json`, `jackal_import.json`, `jackal_probe.json`) | real; **passed**: two bakes identical after normalisation, equal to the committed assets (18 files); footprint 0.4156 x 0.4569 m, navigation radius 0.36 m |
| `jackal-r4/` | S3-B25's acceptance run on the Jackal head (`24d5fa8`): `apartment/` (suite summary, `jackal_drive.json` for T4, T5, T7, the free spin and the doorway follower, `replays.json`, `episode/`, `episode_check.json`), `README.md` | real; **passed**: EditMode 31 of 31, PlayMode 11 of 11; T4 turn error 1.94 degrees; the episode passes E1's verifier but for `OB-MOVE` |
| `jackal-drive-r2/` | the run before the rotation fix (commit `c154699`): `jackal_drive.json`, `summary.json`, `playmode.xml` | real; T4 failed (turn 45 degrees off) and the doorway follower never arrived; superseded by `jackal-r4/` |
| `jackal-rotation-r1/` | S3-B25 diagnostic: 50 configurations of an in-place rotation (friction, commanded rate, drive, start, solver iterations): `jackal_rotation.json`, `summary.json`, `playmode.xml` | real; **answered**: the wheels stick at low commanded yaw rates (0.5 rad/s: 0.5 degrees in 3 s at an effective friction of 0.8 or more; 1.5 rad/s: 30 to 60 percent of the command) |
| `jackal-rotation-law-r1/` | S3-B25: the follower's rotation law in closed loop over 24 friction and turn configurations: `jackal_rotation.json`, `summary.json`, `playmode.xml` | real; **passed**: every configuration settles with a final error of at most 2.0 degrees |
| `jackal-reproducibility-r1/` | the Jackal across fresh launches of identical bytes: six launches' receipts and Jackal telemetry, `launch_compare_*.json`, `reproducibility.json`, `README.md` | real; **not reproducible**: up to 2.0 cm and 2.6 degrees between two launches of identical bytes in the apartment; Enhanced Determinism does not fix it |
| `movers-r4/` | S3-B29 first part, mover playback: the acceptance run on the movers head (`049303c`), per fixture the suite summary, `movers.json`, `jackal_drive.json`, `replays.json`, `episode/`, `episode_check.json`, `README.md` | real; **passed**: EditMode 31 of 31, PlayMode 12 of 12 on both fixtures; movers follow their keyframes within 3e-6 m; E1's verifier reads both episodes with no hard failure |
| `jackal-solver-r1/` | the Jackal's solver iteration counts as a lever on its reproducibility (4, 60, 150 and 400, apartment, fresh launches of the trial branch `ws-b/jackal-solver`, never merged and kept as the tag `archive/ws-b/jackal-solver`): `solver_trials.json` (every pair with the per-column maxima and the first divergent step), `gate_spread_solver*.json`, `runs/*/summary.json`, `README.md` | real; **a lever, not a fix**: at 150 five launches differ by at most 24 mm and 3.6 degrees (20: up to 67 mm and 5.7 degrees), at 400 three by at most 7.6 mm and 1.1 degrees; T4 breaks below 60 |
| `jackal-solver-r2/` | the follow-up PR's evidence at its final project head (`dacae65`): the Jackal at 150 solver iterations (five fresh launches of the apartment, ten pairs: `tau.json`, `gate_spread.json`) and the two review fixes (the hinged mover's obstacle on its leaf, a light attached to a Jackal under its chassis) with their PlayMode tests on the apartment, the headlamp apartment and the yard (`runs/`, `headlamp/lights.jsonl`, `README.md`) | real; **passed**: Build, EditMode 33 of 33 and PlayMode 14 of 14 in all seven launches; planar tau at most 43 mm and 3.4 degrees, pre-roll 0.04 mm, no gate outcome flip |
| `apartment-reference-r1/` | S3-B28: the draft reference apartment on the baked catalogue at the merged head (main `309d8b5` plus the bake): at door 1.0 m (`door_1p0/`) and 1.3 m (`door_1p3/`) the suite summary, build receipt and phases, `hierarchy.json`, E1's `episode_check.json`, `motifs.json` (hashes and the parity with Python), replays and movers; the dev fixtures' regression summaries (`dev-apartment-r2/`, `dev-yard-r2/`); `results.json`, `README.md` | real; **passed**: Build, EditMode 36 of 36 and PlayMode 14 of 14 at both widths, no E1 hard failure, 13 of 13 motif members exact |
| `apartment-static-gates-r1/` | S3-B28 slice 2: the builder's static gates (`StaticGates`, a C# port of the Python pre-check) on the built bodies against `precheck_errors`: seven Build and EditMode launches (the draft reference apartment at door 1.0 m and 1.3 m, both dev fixtures, three seeded defect specs), `results.json`, per run `static_gates.json` and the build records, `README.md` | real; **passed**: Unity and Python agree in all seven, no placement mismatch, the reference apartment has no static finding at either door width |
| `robot-params-r1/` | S3-B29 remainder: the template floor's physics material, catalogue physics materials, material variants and the friction ramp on the draft reference apartment and both dev fixtures (Build, EditMode and PlayMode, three launches at project commit `95766c0`): per launch the suite summary, build records, E1's `episode_check.json`, replays, movers and `jackal_drive.json` (the friction ramp), the dev apartment's Jackal against the five 0.6-floor launches (`jackal_vs_0_6_floor.json`), `results.json`, `README.md` | real; **passed**: EditMode 43 of 43 and PlayMode 16 of 16 in all three, no E1 hard failure; the 0.8 floor moves the Jackal inside the scatter of fresh launches; the yard humanoid is identical but for wall-clock timing |
| `named-tests-r1/` | S3-B31: the seven named EditMode tests (`NamedGateTests`), the C# profile registry and the PlayMode gate mirrors on the draft reference apartment and both dev fixtures (Build, EditMode and PlayMode, three launches at project commit `78ae4ba`): per launch the suite record, build records, `episode_check.json` with the mirror comparison, `unity_gates.json`, the test XML, `results.json`, the first run and the test defect it found (`first-run/`), `README.md` | real; **passed**: EditMode 50 of 50, PlayMode 17 of 17, no E1 hard failure, no mirror-versus-Python disagreement |
| `humanoid-doorway-sweep-r1/` | S3-B26's diagnostic: 120 variants of the doorway scene (door width, voxel size, lintel, jamb thickness, bake settings), the NavMesh strip across the door plane, path status and a driver walk for each: `doorway_sweep.json`, two triangle dumps, `playmode.xml`, `summary.json` | real; **answered**: the bake used agent radius 0.5 m instead of r_h (`NavMesh.CreateSettings()` copies never reach a `NavMeshSurface`), so a 1.0 m door had a 0 m corridor; the plan's door rule holds |
| `humanoid-doorway-sweep-r2/` | S3-B26's sweep again on the registered humanoid agent type (112 variants): `doorway_sweep.json`, a triangle dump, `playmode.xml`, `summary.json` | real; the rule door (a 0.10 m corridor) is open at every voxel from 0.0125 to 0.05 m, with margin 0.145 m and no penetration |
| `humanoid-placeholder-r4/` | S3-B26's acceptance run (r4, commit `8428c51`): per fixture (`street_yard`, `apartment`) `summary.json`, `build_receipt.json`, `build_phases.json`, `hierarchy.json`, `dto_roundtrip_report.json`, `editmode.xml`; for street_yard also `playmode.xml`, `humanoid_placeholder.json` | real; **passed**: EditMode 27 of 27 on both fixtures, PlayMode 4 of 4 (doorway 239 steps, margin 0.145 m, replays identical), `ProjectSettings` unchanged |
| `capture-rows-r1/` | S3-B33's capture-based rows (lane D, 25 Oct): CAL4 in both families and the yard's D1 and D17 on perturbed seeds, against lane B's DEC-49/50 `ref` runs: `validation_{apartment,yard}.json`, `results.md`, compact `runs/` | real Unity (template 387673dd); detecting gates soft or uncalibrated, so the rows are recorded, not counted |
| `obprox-close-pass-recheck-r1/` | OB-PROX's built fixtures against DEC-58's close pass (lane D, 26 Oct), offline on the DEC-49/50 clean episodes: `obprox_distances.json`, `obprox_recheck.py`; no verdict flips | real episodes, offline reading |
| `telemetry-v2-r3/` | S3-B27's first acceptance runs and launch-determinism series (commit `20687c4`, 2026-10-16; three launches): per fixture the suite summary, build and EditMode evidence, `replays.json`, `episode/` (`episode_receipt.json`, `telemetry/<robot>.csv`, `trace/`) and `episode_check.json` (E1's `verify_episode`), `launch_compare_apartment.json`, and the quantified in-session difference (`apartment_in_session_difference/`); `README.md` says what each shows | real; EditMode 27 of 27 and PlayMode 6 of 6 except one replay assertion (apartment launch 1, changed afterwards); two fresh launches' first runs are identical; later runs in one launch differ only at the first object sample, by 1.0e-6 m and 4.6e-5 degrees (chair); the final head's run is `telemetry-v2-r4/` |
| `telemetry-v2-r4/` | S3-B27's acceptance run (r4, commit `402c987`, 2026-10-16): per fixture (`street_yard`, `apartment`) `summary.json`, `build_receipt.json`, `build_phases.json`, `dto_roundtrip_report.json`, `editmode.xml`, `playmode.xml`, `replays.json`, `episode/` (`episode_receipt.json`, `telemetry/<robot>.csv`, `trace/`), `episode_check.json` (E1's `verify_episode`), and `launch_compare_*.json` (the first runs against r3's and against a second launch of the same bytes, `launch2_*`) | real; **passed**: EditMode 27 of 27 and PlayMode 6 of 6 on both fixtures with the final replay assertion, 1,601 rows a robot at one physics step each, E1's readers accept the files; the yard humanoid arrives at 9.52 s and every gate passes but `OB-MOVE` |
| `determinism-trial-r1/` | the Enhanced Determinism trial on the S3-B27 bytes (402c987 plus `m_EnableEnhancedDeterminism: 1`; the plan lists it as template-owned and the template has it off): per run `summary.json`, `replays.json`, `playmode.xml`, `first_in_session/episode_receipt.json`; `compare_*.json` | real; three launches pass; **the setting does not remove the last-digit difference of settling props** (it changes which of the two states a project's bytes take) |
| `study2-analysis-dryrun-r1/` | Study 2's per-run analysis on the 18 committed Study 2 dev run records (`scripts/study2_analysis_dryrun.py`): per record recompute-equality, OC1 (D4), OC2 and OC4's MAST proxies, `report.json`, `README.md` | offline, dev data, never reported; recompute-equality holds on 18 of 18; OC1 and OC4 compute on every record (no hard M1 failure to attribute); `analyze_study2()` refuses them as not final (no DVC replays) |
| `recompute-equality-r1/` | 06 §14's recompute-equality of `analyze_stage3()` on the three campaign-v2 smokes (`scripts/recompute_equality.py`): the whole analysis and every section, the derived rows included, regenerated twice in fresh processes under two hash seeds and compared byte for byte; `report.json`, `README.md` | offline, dev data, never reported; **identical** on all three smokes; the derived rows' replay verdicts are taken as stored (not re-verified) |
| `derived-selfcheck-r1/` | the threshold self-check extended to the derived arms' stored replays (MA-1shot, B(k = 1)), re-verified from their own job directories on the three smokes: `thresholds-smoke*.json`, `README.md` | offline, dev data, never reported; **reproduced**: 3 + 9 + 6 run replay reports and 3 + 3 derived ones; the variant outcomes are unchanged from `analysis-dryrun-r1` |
| `x11-restore-r1/` | the worker's `:2` display restored after the maintenance of 25 Oct (lane C, an AI agent; new `scenelab-x11`: no log file, no VNC port): `summary.json` (display checks, `verify_runtime`, one Unity smoke under the lock), `README.md` | real; `:2` answers with the cookie only; runtime lock valid; build ok, EditMode 60 of 60, PlayMode 22 of 23 (the known DEC-50 step-rule test), 180 frames rendered |
| `x4-probe-direct-r2/` | S3-B07's X4 probe on the v2 harness, direct form (lane C, an AI agent; 25 Oct, `probe_x4_kill_restart.py --direct` at 1db9e6eb, four precompute-only dev Track R slots): `check.json`, `ledger_rows.json` (outcome-free fields), `README.md` | real Unity, US$0; **P1 and P2 pass**, P3 (the daemon kill) not run: it is the 4 Nov rehearsal's |
| `capture-profile-review-r1/` | S3-B30's capture-profile review before G1c (lane D, 25 Oct), offline on lane B's DEC-49/50 clean runs (template 387673dd…, as `main`): `review.json` (per frame label and wall shares, robot pixels, required-view measurements), `scripts/review.py`, three JPEG figures | real frames, offline reading; no Unity launch |
| `study2-seed-feasibility-r1/` | Study 2's seven DRAFT root seeds (DEC-53) executed once each under their compiled GoalSpecs on the real Unity worker (lane E, 25 Oct 19:46–20:22, commit `e1485e3a`, `scripts/study2_seed_feasibility.py`, the fair worker lock; no model call): `feasibility.json` (every gate's verdict per seed), `suite_summaries.json` | every seed built and the Jackal has a path at t = 0 (`H.dyn_blocked_at_start` passes) and arrives; the hard failures are the expected ones of a staged seed (relations, the prompt's lights, OB-LIGHT, OB-MOVE, OB-PROX); every suite also fails the known standing PlayMode test `StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst` (HANDOFF §0), seed-independent |
| `x4-probe-direct-r3/` | S3-B07's X4 probe, direct form, with the workspace reclaim (lane C, an AI agent; 26 Oct 09:00, at f31e4d2f): `check.json`, `ledger_rows.json` (outcome-free fields, the killed attempt's aborted files, the reclaimed workspace's marker), `README.md` | real Unity, US$0; **P1 and P2 pass**, P3 not run (4 Nov rehearsal); the killed attempt's workspace reclaimed into `aborted/`, `var/ws` empty after |

## Not committed

* `*/workspaces/`, `*/store/`, `*/bundles/`, `*/bundle/` and every `*.exr`: raw evidence, kept on the
  worker.
* At the stage 2 close (2026-10-15) the agent lanes' worktrees were removed. The raw evidence of the real
  runs made in them was moved into the operator's main checkout at the same paths:
  - `run-r4-E-search/`;
  - `ws2-real-checks/*/`;
  - `t09-defect-repair-B/`;
  - `engineering-v1-df-r2/`;
  - one kept Unity workspace, now in `var/ws/`.

  Those runs record their store under the removed worktree, so give `verify-result` and `export-bundle`
  the moved store, for example `--store artifacts/t09-defect-repair-B/store`. `verify-bundle --dir` on a
  moved bundle needs nothing else.
* `execution-reference-r2-attempt1-shader-race/`: the first builder-v2 capture, discarded because the
  editor compiled shader variants asynchronously and the first frame contained garbage (the verifier
  rejected it; the fix is `m_AsyncShaderCompilation: 0`). It exists only on the worker as a diagnostic.
* `run-r1-D-attempt1-dto-test/`: the first real prompt run, aborted after three straight failures
  because a Unity test asserted the fixture's own values (fixed; see `docs/status.md`). Its evidence
  exists only on the worker.
* The raw workspaces, stores and bundles of every run above, including `run-r3-E-search/` and
  `engineering-v1-df/` (about 9.4 GiB between those two). `scenelab verify-bundle --dir
  <run>/bundles/<run id>` re-checks a bundle from those local bytes; the 16 bundles on this worker
  (every real run that exported one, plus the simulated n8n loops with `--allow-simulated`) were
  re-verified on 2026-10-07.
