# Humanoid goal stop and route steering (lane B, 29 Oct; with S1's analysis)

Generic walking behaviour of `PhysHumanoidV3` / `HumanoidGaitV3`. Nothing here reads a task's hazard or tolerance value, and no torque or range limit changes (all joint torque stays inside `CapTotal`). The 30 s episode and the 0.25 m goal tolerance are the task's and are fixed.

## Why

In the counted int 113 runs the cap 5 seed 22 control ended 0.266 m from the goal (tolerance 0.25) without falling. S1's analysis (`docs/stage31/cap5_control_arrival.md`, `cap5_stop_recoil.md` on `claude/s31-s1-3056dc`): the route stop was not latched, so after the body rocked back a few centimetres walking restarted and the second stop came too late; after latching, the walk's last swing landed beyond the capture point and the body recoiled backwards (0.12 to 0.34 m) before the stand took over; and the heading was never corrected, so a heading bias became a lateral offset (0.17 m).

## What changed

1. **Latched route stop.** Once the remaining route distance is at most `GoalStopSettleM` = 0.03 m (with `RouteStopBiasM` = 0.05 m as before), the stop stays commanded for the rest of the episode. The approach profile (braking profile at the envelope's a_cal, `BrakeDecelMps2`, creep floor 0.25 m/s) is unchanged. The first design here added a latency lead (v t_lat) to the trigger; it stopped short (cap 5 seed 11 ended 0.383 m away) because 0.66 s is the cliff envelope's bound, not the expected travel of a stop at the goal, and was dropped (`artifacts/stage31-goalstop-ablation-latency`).
2. **Bounded cross-track steering.** The heading is the base heading rotated by `-RouteSteerGainRadPerM * (offset to the right of the start-to-goal line)`, gain 0.2 rad/m, limited to +-`RouteSteerMaxRad` = 0.05 rad (2.9 deg), slewed at most `RouteSteerRateRadPerS` = 0.15 rad/s, and held (not released) in the last `RouteSteerHoldRemainingM` = 1.5 m so it cannot fight the stop. Not used for capabilities 3 and 4. Route distance and the audit's `distance_m` are measured along the base heading.
3. **Capture-point foot re-aim while braking to a stop.** At a zero (ramped) command, after the body has walked (forward speed above 0.3 m/s since the last stand), the swing foot is re-aimed every step so its centre lands under the live capture point (`standFootCentreM`, the stand's own reference). No new constant. It does not apply when starting from rest: applied there too it changed every later step of the walk and one bridge control (cap 6 seed 33) fell (`artifacts/stage31-goalstop4-unconditional-partial`).

`humanoid_manifest.json` records `route_steer` and `goal_stop`. With `SCENELAB_GAIT_TRACE=1` (development only; the verifier accepts a fixed set of `humanoid_steps` columns) a separate `humanoid_gait_trace.jsonl` carries the foot target, capture-point offset, gait mode and step count.

## Evidence (development, not counted; `artifacts/stage31-goalstop5`, tree HEAD a4366840)

Fourteen full launches (hazard + control): cap 5 seeds 11, 22, 33, 41 to 44 and the new 51, 52; cap 6 seeds 11, 22, 33 and the new 51, 52 (seeds 41 to 44 and 51, 52 were chosen before the run). All 14 pass, no falls, no restart after the first stop, hazard clearances 0.41 to 1.27 m. Control goal distance 0.030 to 0.140 m (cap 5; lateral 0.007 to 0.080 m) and 0.053 to 0.204 m (cap 6). The cap 5 end position spread against the goal is -0.136 to +0.089 m (before: -0.40 to +0.14 m). The three cap 6 controls with the latest stops (seeds 11, 51, 52) are still creeping at 0.05 to 0.1 m/s at 30 s.

## Limits stated plainly

- **Small samples.** Fourteen development launches (nine cap 5, five cap 6), one run each: they show the law does what it was designed to do on these seeds, not a pass rate. The counted runs are separate and done after the last change, on int.
- **Single-seed sensitivity.** A change to the first steps (the unconditional foot re-aim) moved one trajectory enough to turn a passing bridge control (cap 6 seed 33) into a fall at the bridge's far end. A small change to the walk can change one seed's outcome; the law is not a guarantee for any single seed.
- **Cap 6 arrives late off the bridge.** The bridge's step-down limit (0.5 m/s) means the stop is commanded at 27.5 to 28.6 s, and the stand is entered at 28.4 to 28.9 s. Seeds 11, 51 and 52 never reach a 1 s standstill before 30 s (still creeping at 0.05 to 0.1 m/s at 30 s, 0.067 to 0.104 m past the goal along the route, inside the tolerance). The episode length is fixed, so cap 6 has less than two seconds of margin to stand still; cap 5 stands still 1.4 to 2.4 s before the end.
- **Thin margin.** Cap 6 seed 33's control ended 0.204 m from the goal (tolerance 0.25), the thinnest in the set.
- **Capture-point window.** The capture point to ankle offset at the end of the walk was -0.039 to +0.072 m; two cap 6 seeds (11, 33) are just outside S1's -0.03 to +0.10 m window and one cap 5 seed (51) is on its edge.
