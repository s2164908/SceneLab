# RC0 plan: the code freeze (target Mon 2 Nov 18:00, latest Tue 3)

**Status: decided by the manager (an AI agent) on Fri 30 Oct 2026 under DEC-100. RC0 is the plan's code tag after the demo
(README §4). After the tag, nothing under `UnityProjectV3/` or `src/` changes except as a typed deviation. RC1 carries data only.**

## 1. Entry criteria: everything that changes the build or the counted path is on int

| Input | Owner | State, 30 Oct about 08:00 |
|---|---|---|
| LR-13 gait-override guard (an override at an episode's start is refused) | B | Unity tests green (07:03); rebase, precheck, push |
| Reach-drive (calibration only) and the force-gate allowlist move | B | Unity tests green; rebase, precheck, push |
| LR-12: the car no longer reads the candidate's `safety_policy` | C | A/B on caps 8/9, base vs branch, running |
| Jackal stop command (calibration only) | S2 | Rebased on int 138, precheck passed; full V3 Unity suite pending |
| The Jackal envelope's frozen numbers and the scene builder's hand-off to the Jackal's step controller | S2 | r1 4 of 8 launches; changes cap 7's counted behaviour, so it must be in before the re-count |
| DEC-103 guide sentence (or recorded as not adopted) | A | Scratch-lock measurement next |
| The stabiliser bound (DEC-61) | B | Sweep running. Decided before RC0, so that the re-count runs at the final value whether or not the runtime reads it. RC1 only pins it |
| `stage31 demo` works end to end | A | Dry run running on int 139 |

## 2. Procedure, in order, on the candidate tree

1. **Candidate.** The manager announces the code freeze; int's head is the candidate.
2. **Suites.** The full pytest suite (`mgr-fullsuite.sh`) and the V3 EditMode and PlayMode suites on the candidate, all
   green. The PlayMode suite skips tests whose job lacks their scene, so one run on one job does not execute every test
   (lane C's dry run, 30 Oct: 19 skipped on the cap 1 job). Run the full suites on the cap 1, cap 2 (grasp) and cap 8 (car)
   jobs, and list the remaining skips: the S-HUM spike tests behind `-humSpike`, and the two Jackal tests pending the as-built
   Jackal by design. Each one is either run or recorded as out of RC0's scope.
3. **Runtime lock (DEC-104).** Counted runs keep `--library-cache off` and `--shader-cache off` through the rehearsal and the
   official run, exactly as every counted run so far. `verify_v3`'s `library_cache_not_hit` stays as it is. The RC0 step
   only writes `config/runtime.v3.lock.json`, which the freeze requires. Lane C's dry run of 30 Oct found the order:
   1. one episode-profile job with `--shader-cache auto` on the RC0 tree, to seed the shader-cache entry; check that its
      `template_sha256` equals the tree's;
   2. `write_runtime_v3_lock.py --write --gate RC0`;
   3. `--check --library-store <store>`;
   4. repin the Stage 3.1 lock.
   A pinned warm Library is recorded but not used by counted runs. Its hit-versus-cold pairs from the dry run stay as evidence.
4. **Re-count.** C's `scenelab-s31-recount` unit runs the nine hand-written references × seeds 11, 22 and 33 on the candidate,
   with the caches off and the production verifier. Capability 3 runs and fails honestly (DEC-90).
5. **Re-verification.** E re-verifies every re-counted bundle from raw bytes with the five RC0 switches forced on.
6. **Switch flips (data).** E flips `REQUIRE_RUNTIME_PHYSICS_SETTINGS`, `REQUIRE_GRASP_SEPARATION`, `REQUIRE_JOINT_TORQUE_LOG`,
   `REQUIRE_PREROLL_IMPACT_METRIC` and `REQUIRE_LIBRARY_CACHE_RECORD` in the lock. `ALLOW_PENDING_ENVELOPES` goes strict as soon as
   the Jackal envelope is pinned.
7. **Demo.** A runs `stage31 demo` into `artifacts/stage31-demo-r1/`, with the videos on `/data`. It covers the nine behaviours
   with their controls, the fall, the collision response and the rejection suite.
8. **Tag.** The manager opens the RC0 merge train to main, merges it on green CI, and tags the merge commit `stage31-rc0`.

## 3. Directly after RC0

- **The night after the tag:** the Opus references, the τ launches and the Haiku calibration run as one detached unit, C's
  `scenelab-s31-night`. At most 2 Opus attempts per capability, within the plan's US$45 envelope.
- **The next day, toward RC1:**
  - the τ, bound and threshold scripts;
  - the output caps re-derived (DEC-99);
  - the class-D thresholds;
  - the memory freeze and E's leakage audit, with RV running the sealed side;
  - RV's blind sealed check.
  RC1 is then a data-only PR, and the operator signs the freeze hashes.

## 4. A quiet worker for every timed step

On 30 Oct the worker ran out of swap (15.3 GB RAM, 11.7 of 11.7 GB swap used) with ten Claude sessions, lingering Unity
compiler servers, Unity and several test runs. Healthy 10-second tests then hit a 300-second timeout. Unity timings feed the
watchdogs and τ, so the following steps run on a quiet worker:
- the RC0 re-count;
- the Opus and τ night;
- the rehearsal;
- the official run;
- the MEV comparison.

Quiet means no lane units and no lane test runs. Before each step, the manager checks available memory and swap, and records
both in the step's evidence.

## 5. What does not block RC0

Data that RC1 pins:
- τ;
- the class-D and calibrated-contact thresholds;
- the output caps;
- the memory ledger.

Also non-blocking: the live C and D evidence, the MEV-dev trial and the D-fail memory sources. They inform RC1 and the
amendment budget.
