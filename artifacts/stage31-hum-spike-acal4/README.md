# Humanoid stopping envelope calibration (lane B, an AI agent), 28 Oct 2026

`Shum1_Sweep` (fast loop, `-nographics`, ManualStepClock, stabiliser clamped at 80 N m, 3x spawn jitter + random pre-roll): the humanoid walks at a commanded 1.2 or 1.5 m/s (steady 1.10 / 1.41 m/s at the trigger), at 14 m a zero speed is commanded, and the distance until the forward speed is below 0.1 m/s is recorded (24 seeds per cell, brake ramp = the commanded deceleration the gait tracks).

| brake ramp | speed | falls | stop travel mean / max | latency mean / max (speed 3 % down) |
|---|---|---|---|---|
| 1.0 | 1.10 / 1.41 | 0 / 0 | 0.99 / 1.07, 1.24 / 1.41 m | 0.45 / 0.58, 0.19 / 0.46 s |
| 1.5 | 1.10 / 1.41 | 0 / 0 | 0.90 / 0.97, 1.06 / 1.20 m | 0.42 / 0.56, 0.16 / 0.42 s |
| **2.0** | 1.10 / 1.41 | 0 / 0 | 0.83 / 0.89, 0.93 / 1.10 m | 0.39 / 0.44, 0.14 / 0.30 s |
| 2.5 | 1.10 / 1.41 | 0 / 1 | 0.75 / 0.82, 0.81 / 0.98 m | 0.38 / 0.40, 0.13 / 0.30 s |

An instantaneous stop command (acal3: no ramp) made 3 of 24 runs fall from 1.2 m/s and 7 of 24 from 1.5 m/s, so the gait tracks a commanded deceleration (ramp 2.0 m/s^2). The frozen envelope: **a_cal = 1.0 m/s^2, t_lat = 0.4 s** (v t + v^2/(2a) = 1.05 m at 1.1 m/s and 1.55 m at 1.41 m/s against a worst measured 0.89 m and 1.10 m). Spike evidence, not a verdict.
