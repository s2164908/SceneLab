# Run-profile search under the total joint limits: spec (lane B, an AI agent's plan, 29 Oct 2026)

Status: **prepared, not started.** The manager holds the search until the operator's K0 decision (18:00); go/no-go for the
result is at K1 (Mon 2 Nov). Branch `s31-b/joint-torque-cap` (8eaceed7+).

## Question

S-HUM2 (run at >= 3.1 m/s averaged over 1 s) was met with the old gait only because the stance hip asked for 317-322 N m
(limit 260). With the total torque clamped (hip 247.4 [norm cap, pitch axis] / knee 240 / ankle 160, stabiliser clamp 80),
0 of 48 cases stayed upright (6 profiles x 8 seeds, `artifacts/stage31-hum-torquecap-run9`; all fell in the acceleration,
z58 at 2.6 s / 5.4 m). Does **any** run profile of this gait hold >= 3.1 m/s inside the limits?

## What is searched

The 18 gait parameters of the earlier run search (`ApplyRunProfile` in `HumanoidGaitV3.cs`): footMaxM, swingTimeS, minStepS,
apexFraction, kneePushNm, stanceKneeKp, stanceKneeDeg, thrustMaxNm, ankleThrustMaxNm, speedRampMps2, swingHipKp, swingHipKd,
clearanceM, footSpeedGainS, thrustGainNmPerMps, speedIntegralGain, speedIntegralMaxNm, pushoffNm, around the z58 values (+/- 50 %,
swingTimeS 0.14-0.40 s), plus the commanded speed (3.1-3.5) and the acceleration ramp. The joint limits themselves are not
searched. Structured relaxations tried first (each 8 seeds on z58): (a) `hipNormCap` off (pitch axis to 260): already queued;
(b) commanded 3.1 m/s instead of 3.4; (c) swingTimeS 0.20 / 0.30 s (a longer swing lowers the peak hip demand).

## Stages (each is one sweep launch on the worker; a sweep case takes about 0.3 s of wall time, so the whole search is minutes
of worker time plus a Unity start-up per stage)

1. Screen: 600 random profiles x 1 seed, 16 s, 90 m route, clamp 80, jitter 3. Keep: upright, steady speed >= 3.1 m/s over 25-50 m.
2. Confirm: the best 30 survivors x 8 jittered seeds (as run9). Keep: 8/8 upright, steady >= 3.1, lateral drift <= 0.25 m.
3. Final: the best 3 x 24 seeds. Report speed, tilt, stabiliser peak, flight time, and the logged total torques
   (`joint_torque_nm` maxima, which are <= the limits by construction, and the pre-clamp excess).

## Stop rule

* Success (go): a profile with 24/24 upright at >= 3.1 m/s and no stabiliser above 80 N m. It then replaces z58 in `ApplyRunProfile`,
  and caps 3 (run-up) and S-HUM2 are rerun on it.
* No-go: stage 1 finds no survivor in 600 samples, or no stage-2 profile reaches 8/8 after two re-centred rounds of 600
  (1200 + 60 x 8 cases). Report "S-HUM2 not reachable with this gait under the preregistered limits" and the best partial
  result (longest upright distance, highest speed).
* Budget: under one hour of worker time in total; nights have first claim, so it runs after 19:00 unless told otherwise.

## What it does not change

The preregistered limits, the stabiliser clamp (80 N m), the body, and the verifier. A profile found here is a gait change only.
