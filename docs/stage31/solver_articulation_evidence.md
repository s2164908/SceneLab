# S-REB, second clause: the solver choice against the articulations (lane D, 29 Oct 2026)

S-REB (README, spike table) has two parts: restitution 0.55 ± 0.02 in 10 of 10 drops, and "the solver choice is
checked against the articulations". The first part has its artifact (`artifacts/stage31-s-reb-r1`). This note is the
artifact for the second: what the project runs under, and which articulation runs pass under it.

## What the project uses (from the committed settings)

| Setting | Value | Where |
|---|---|---|
| Solver type | **PGS** (`m_SolverType: 0`; 1 would be TGS) | `UnityProjectV3/ProjectSettings/DynamicsManager.asset` |
| Default solver iterations / velocity iterations | 6 / 1 in the asset; **8 / 2 while an episode runs** (`ManualStepClock` sets them and restores the asset values afterwards) | `DynamicsManager.asset`; `Runtime/Step/ManualStepClock.cs` |
| Humanoid pelvis (articulation root) | `solverIterations` 32, `solverVelocityIterations` 8 | `Runtime/Humanoid/PhysHumanoidV3.cs` (the root's setting applies to the whole articulation) |
| Held object during a grasp | 60 / 20, restored on release | `Runtime/Grasp/ContactGatedGraspV3.cs` |
| Friction | patch friction (`m_FrictionType: 0`), improved patch friction on; contacts generation 1 (persistent manifold); enhanced determinism off | `DynamicsManager.asset` |
| Stepping | `Physics.simulationMode = Script`, four `Physics.Simulate(0.005)` per 0.02 s frame | `ManualStepClock` |

The runtime lock pins Unity 6000.3.25f1 (the version every artifact below ran on).

## Articulation runs under that solver

All of these ran with the settings above (PGS), so each is a run of an articulation under the chosen solver. Verdicts
marked "verified" are `verify_stage31_job` passes I ran myself on the integrated tree; the others are the owning lane's
own report, and their artifacts are the evidence.

| Articulation | Run | Artifact | Result |
|---|---|---|---|
| Wheeled Jackal + 5-DoF arm (ArticulationBody, 22 kg) | counted cap 7, seeds 11/22/33, three episodes each | `artifacts/stage31-cap7-seed{11,22,33}-int21` | verified, all pass |
| Jackal + arm | S-ARM1, 10 trials (seeds 11 to 20) and 3 fresh launches | `artifacts/stage31-sarm1-r3` (`s_arm1.json`) | lane C's report; the verdict is lane E's DEC-70 verifier |
| 15-link humanoid (ArticulationBody, pure joint torque) | S-HUM1 with jitter (12 of 12 in the fast loop) | `artifacts/stage31-hum-spike-r37` | lane B's report |
| Humanoid | caps 5 and 6, counted seeds | `artifacts/stage31-hum-cap5-{p11,p22,q11,q22,q33}`, `artifacts/stage31-hum-cap6-{p11,q11,q22,q33}` | cap 5 p11 and p22 verified; cap 6 p11 verified after the bridge-corridor fix (`artifacts/stage31-cap6-bridge-safety-r1`), q-chain is lane B's |
| Humanoid, whole V3 suite | full EditMode and PlayMode suite | `artifacts/stage31-hum-suite-ba1686bf` | lane B's suite run, exit code 0 |

The solver parameters differ by articulation (the humanoid's root takes 32/8; the Jackal chassis and arm take the
episode default 8/2); the runs above are the evidence that each setting holds.

## What this does and does not show

* It shows that **every articulation we ship runs and passes its spike and its counted capabilities under PGS** with
  these iteration counts, and that the contact-modify pair table works under PGS (S-REB, e = 0.55618 on all ten drops).
* It does **not** show that PGS beats TGS for the articulations: no run has put the same articulation under TGS and
  compared. The Stage 2 `artifacts/jackal-solver-r1` and `-r2` are a different rig (V2, no arm) and are not evidence here.

## If one short run is wanted

A single comparison would close it: the S-HUM1 stop spike (a few upright stops of the humanoid) and one S-ARM1 trial
with the workspace's `DynamicsManager.asset` set to `m_SolverType: 1` (TGS), in a disposable workspace, against the same two under PGS. Pass criterion:
stop distance and held error each within their spike bounds under both, so the choice is not fragile to the solver. I
estimate 25 to 30 minutes of worker time in two launches. I have not run it; the worker is busy.
