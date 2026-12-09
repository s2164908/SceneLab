# Cap 6 seed 11 is not byte-identical run to run (30 Oct 2026, lane D, an AI agent)

Question (manager, from lane B): the same clean tree, the gate path, cap 6 seed 11 twice gives step logs that differ from line 1. Cause and fix?

## Two causes

**1. Fixed: the settle frames after a scene load stepped physics in real time.** The episode test loads the built scene and waits five frames before `EpisodeRunnerV3.Run`, which takes the clock (Script mode) only at its start. The project's `m_AutoSimulation: 1` ran FixedUpdate physics during those frames, a number of steps that depends on wall-clock frame timing. The pose the perturbation and the pre-roll start from therefore differed from launch to launch: the receipt's `perturbation.entities.humanoid.position` read y 0.874087 / 0.874089 (cap 6 s11, two runs of one tree) and 0.872289 / 0.868457 (cap 5, different launches), x differing at 1e-5 to 1e-4 m, instead of the nominal 0.875 + draw. `ManualEpisodeTests` now sets `Physics.simulationMode = Script` before every scene load (`FreezePhysicsBeforeLoad`, restored in teardown). Measured: cap 6 and cap 5 seed 11, two runs each, the start position is the nominal 0.875 and identical in all runs (hazard and control).

**2. Not fixable by a flag: PhysX articulation results differ between fresh launches of identical bytes.** After the fix the first pre-roll frame still differs at 1e-6 (angular velocities of the arm links), the step logs differ from line 1, and the difference grows. The same finding was made for the Jackal in the v2 phase (S3-B25, `docs/status.md`: "the engine's first step after the articulation is created is random ... None of the levers tried removes it"). A probe (`DeterminismProbeV3Tests.Probe_ArticulationStateAfterLoad`, not in any gate filter) loads the built cap 6 scene several times in one launch and hashes every articulation body's position, rotation and velocities after 1, 4 and 40 steps:

* within one launch, 6 loads (async), 6 loads (sync): identical hashes in every load;
* across fresh launches of the same bytes: 9 distinct step-1 states in 14 launches (`f74b9b4e`, `b9abdff4`, `1f3d5774`, `8310f482`, `b501a59c` x4, `c6ce27ba` x2, `21b3c9e3`, `153e09ff`, `769877c9`), so a finite set that recurs; with the same step-1 state two launches can still differ at step 4 (`b501a59c` in base 4 and arena 4);
* levers tried in this session, none removes it: `m_EnableEnhancedDeterminism: 1` (cap 6 hazard episode byte-identical in one pair, the control and cap 5 not: chance), one core (`taskset -c 5`), `MALLOC_ARENA_MAX=1`, explicit joint-state writes before the first step (changes the state, not the variance); loading synchronously instead of asynchronously changes nothing. Tried in the v2 phase: `-job-worker-count 1`, ASLR off, a frozen chassis.

## What this means

* Replays inside one launch are exact; fresh launches of the same bytes agree to about 1e-6 at the start and diverge as the contacts amplify it. The humanoid episodes are reproducible by outcome and within a spread, not byte for byte.
* S-DET should be judged on the spread of the gate quantities across launches (it reports it), not on file bytes. The paper wording follows DEC-39: identical within a launch, within tau across fresh launches for an articulation body.
* The cheap lever that shrank the Jackal's spread was more solver iterations (150/150). The humanoid runs 32/8; a spread-versus-iterations measurement is the next step if a tighter tau is wanted.

Data: `artifacts/stage31-det-c6-{a,b}`, `-det-fix-*`, `-det-enh-*`, `-probe*` in the lane's worktree (not committed; the hashes above are copied from them).
