# Capability 3 hurdle: fallback table for the operator (lane B, an AI agent's analysis, 29 Oct 2026)

Evidence: the full evidence (series CSVs, traces, `results.xml`) is on branch `s31-b/torque-gait` at commit `3b0b0bdb` (pushed, not
merged: it carries 20 MB of CSVs and spike-only runtime knobs). This branch (`s31-b/hurdle-docs`) carries this document and the
per-series summaries only: `artifacts/stage31-hum-spike-{hur1..hur18,run8,run9,fresh1..5}/shum1_summary.json` (hur16 compacted to the
columns used here, 145 KB; hur17 and hur18 are the clamp-80 run-profile controls; the full file is on `s31-b/torque-gait`).

S-HUM2 (runs at >= 3.1 m/s averaged over 1 s) **was met under the 80 N m clamp**, with the stabiliser saturated: run profile `z58`,
`artifacts/stage31-hum-spike-run8` (160 cases) and `-run9` (8 jittered seeds 1001-1008), no measurement mode; steady 3.4015-3.4047 m/s
over 25-50 m, 0 falls, tilt <= 5.8 deg, stabiliser max = p99 = p99.9 = 80.0 N m, flight 0.02-0.08 s. Every hurdle number below is separate
from that and is for the hurdle only.

Status: the humanoid does not clear the 0.25 m hurdle (S-HUM3 not met). Data below is from the hurdle searches
`artifacts/stage31-hum-spike-hur1` to `-hur13` (hur13 re-ran three near misses with time series), and from the three
measured series of 29 Oct (hur14 lift tracking at 0.25 m, hur16 lower heights, 5 fresh launches), see "Measured series, 29 Oct".
The operator needs to decide by Sat 31 Oct 12:00.

## What was run

Every attempt is a run at 3.3-3.5 m/s over a 0.25 m high, 0.30 m deep hurdle at z = 12 m (the canonical job puts it at
5 m, which is too short a run-up for the 3.0 m/s average over the 1.0 s before take-off; hurdle moved to 12 m in the
harness only). One seed (101) with jittered starts; each attempt is one launch of the sweep harness.

| Method | Searches | Crossing attempts | Falls (during or after) | Touches the hurdle | Clean clears (no touch, no fall, clearance >= 0.05 m) |
|---|---|---|---|---|---|
| Hurdle jump (squat, push, tucked flight) | hur1-hur3 | 271 | 254 | 271 | 0 |
| Hurdle stepping (foot placed before/after the hurdle, lift over it, stride equalising, swing shaping) | hur4-hur12 | 728 | 697 | 727 | 0 |
| Total | | 999 | 951 | 998 | 0 |

The stepping cases include re-runs of the best cases with series (hur6, hur8, hur10: 9 cases). Best measured
clearance: stepping -0.0015 m (hur5, foot in contact), jump -0.099 m. Speed before take-off was 2.2-3.5 m/s (most
>= 3.0 m/s; the speed before take-off, measured over the second before the swing that goes over the hurdle, is not what fails).

Important: all of these runs were measurement runs with the pelvis stabiliser allowed up to 400 N m (the sweep's
`stabMeasureBoundNm`), which is more authority than the clamp of 80 N m or the DEC-61 ceiling of 100 N m. The lowest peak
stabiliser torque in any crossing attempt was 249 N m (99th percentile 191 N m); no attempt stayed at or below 100 N m.

Where it fails (hur5-hur13 traces): a foot (or a shin) touches the front edge or the top of the hurdle during the swing that
goes over it (link recorded in the `hurdle_link` column), then the body falls forward. In the hur13 near misses
(clearance -0.008 to -0.016 m) the sole of the swing foot reaches only about 0.26 m above the ground at the hurdle, against
the 0.30 m needed, and the body has slowed from 3.4 to about 2.5 m/s; the stabiliser demand is pitch
torque (steady running at 3.4 m/s alone asks for about 70 N m mean and 99 N m peak of pitch torque and 10 N m of roll).
Near the hurdle it rises to 300-400 N m of pitch.

## Measured series, 29 Oct (hur14, hur16, fresh1-5)

All on the sweep harness (hurdle at z = 12 m, 0.30 m deep). "Clean clear" = no hurdle contact, no fall, no fall after landing,
sole clearance over the hurdle >= 0.05 m. "Clearance" is the lowest sole height above the hurdle top while a foot is within the
hurdle's depth span. "Fall after landing" is set by a tilt above 45 deg after landing or by any non-foot, non-hand body part
touching the ground (the flag is sticky, so a scuffed knee or toe sets it; it is set in all 10 no-touch cases at 0.05 m below).

**hur14: swing-leg lift tracking at 0.25 m, 150 cases** (`artifacts/stage31-hum-spike-hur14`; random search over hurdleFloorMarginM,
hurdleDwell, hurdleLeadM, hurdleMarginM, hurdleLiftExtraM, swing hip/knee gains and swing time; measurement mode 400 N m).
89 never reached the hurdle (the changed swing gains broke the run before it); 61 reached it, 61 touched it; 0 clean clears.
Best clearance +0.104 m (case s13: the foot cleared but `shin_r` hit the hurdle and the body fell, tilt 45 deg).

**hur15** (200 cases, `artifacts/stage31-hum-spike-hur15`) is not used: its gaits were the 8 best of hur14 by clearance and 7 of the 8
never reached the hurdle. It found 0 clean clears and is superseded by hur16.

**hur16: heights 0.05-0.25 m, 356 cases** (`artifacts/stage31-hum-spike-hur16`): the 7 best gaits (hur12's r41, r79, r136, r80, r146,
r127 and hur14's s13) x heights {0.05, 0.10, 0.15, 0.20, 0.25} x seeds 101-105 = 35 cases per height and mode, in two modes, plus
3 no-hurdle controls per mode.

| Height | Mode | Cases | Clean clears | Touch the hurdle | `fell` | Fall after landing (flag) | No touch and no tilt-fall | Best clearance (m) |
|---|---|---|---|---|---|---|---|---|
| 0.05 | measurement 400 | 35 | 0 | 25 | 5 | 30 | 10 | +0.041 |
| 0.10 | measurement 400 | 35 | 0 | 34 | 10 | 30 | 1 | -0.002 |
| 0.15 | measurement 400 | 35 | 0 | 35 | 30 | 30 | 0 | -0.007 |
| 0.20 | measurement 400 | 35 | 0 | 35 | 29 | 30 | 0 | -0.007 |
| 0.25 | measurement 400 | 35 | 0 | 35 | 34 | 29 | 0 | +0.130 (shin hit) |
| 0.05 | clamp 80 | 35 | 0 | 5 | 35 | 31 | 0 | +0.091 (fell) |
| 0.10 | clamp 80 | 35 | 0 | 9 | 35 | 28 | 0 | +0.031 (fell) |
| 0.15 | clamp 80 | 35 | 0 | 15 | 35 | 30 | 0 | 0.000 |
| 0.20 | clamp 80 | 35 | 0 | 15 | 35 | 27 | 0 | 0.000 |
| 0.25 | clamp 80 | 35 | 0 | 15 | 35 | 31 | 0 | 0.000 |

(Clearance 0.000 means the foot never reached the hurdle span: the body fell first.) Controls without a hurdle: measurement mode 3 of 3
upright for 30 m (stabiliser peak 157-160 N m, p99 115-119); clamp 80 3 of 3 fell after 17.8 m (tilt 47 deg), which is the route-end stop of the 30 m route (see hur18), not the run.

**hur17: the same hurdle gaits on the S-HUM2 run-profile base at clamp 80, 109 cases** (`artifacts/stage31-hum-spike-hur17`): the 7
gaits x 5 heights x seeds 101-103 (105 cases) + 3 no-hurdle controls + 1 pure `z58` control. Clamp 80 throughout (stabiliser max
80.0 in every case). 0 clean clears at any height. Per height (21 cases): 18 reach the hurdle; touches 3 / 5 / 9 / 9 / 9 at
0.05 / 0.10 / 0.15 / 0.20 / 0.25 m; all 21 fall at every height (at 0.25 m the body falls at 11.3-12.2 m, at the hurdle, before or at the swing
over it, so those falls are not the route end); best sole clearance +0.088 m (0.05 m) and +0.031 m (0.10 m), both in cases that fell.
The no-hurdle controls and the pure `z58` control fell at 17.8 m (tilt 47 deg) in this harness (route 30 m, speed 3.34, jitter 1);
see hur18.

**hur18: pure `z58` run (the S-HUM2 gait) through the same harness, 9 cases** (`artifacts/stage31-hum-spike-hur18`), clamp 80, no hurdle,
speed 3.4, jitter 3, seeds 1001-1003, route 90 / 60 / 30 m: on the 90 m and 60 m routes 3 of 3 upright at 3.405 m/s (tilt 5.8 deg,
stabiliser 80.0); on the 30 m route 3 of 3 fall at 26-27 m (tilt 46 deg). So the run itself holds at clamp 80; what falls is the
**route-end stop from 3.4 m/s at clamp 80** (in measurement mode, 400 N m, the same stop stays upright). The no-hurdle control falls of
hur16/hur17 at 17.8 m are this stop, not the run. Consequence to check (not measured here): a cap 3 job whose run ends in a stop within
2 s of the landing would see this fall (landing at about 13 m on a 20 m run).

**fresh1-5: 5 fresh single-case launches** (`artifacts/stage31-hum-spike-fresh1..5`, one Unity launch each, seeds 201-205): r146 at 0.05 m,
measurement mode. 5 of 5 cross without a touch and without a tilt fall (clearance 0.0373-0.0400 m, below the 0.05 m rule; stabiliser
peak 230-273 N m; speed before take-off 3.39 m/s; flight 0.38-0.50 s; fall-after-landing flag true in all 5).
These are not clean clears and do not meet S-HUM3; they are the closest measured result (the highest height with any crossing without a touch).

## Options

| Option | Result | Basis |
|---|---|---|
| (a) The current hurdle (0.25 m), stabiliser clamp 80 N m | No clean clear in 999 + 150 (hur14) + 35 + 35 (hur16, 0.25 m) attempts. Best clearance -0.0015 m (stepping) in the 999; hur14's best sole clearance +0.104 m touched with the shin and fell. | Measured at 400 N m available. hur16 also ran 0.25 m at clamp 80 (35 cases): 35 falls, 15 touches, 0 clean. |
| (b) Same, clamp raised to the DEC-61 ceiling of 100 N m | Expected no change: the same 999 attempts, with up to 400 N m available, gave no clean clear. The constraint that fails is where the foot goes, not the torque ceiling. | Measured at 400 N m; the 100 N m figure is extrapolated. Raising the clamp is not a fix. |
| (c) Lower hurdle (height < 0.25 m) | **Measured (hur16, 29 Oct), no height gives a clean clear.** Measurement mode (stabiliser up to 400 N m): 0.05 m: 10 of 35 cases cross without touching or tilt-falling, with margins of only 0.031-0.041 m (below the 0.05 m rule); 0.10 m: 1 of 35 without a touch (margin -0.006 m); 0.15, 0.20, 0.25 m: every case touches. Clamp 80: every case falls at every height. 5 fresh launches at 0.05 m (r146, seeds 201-205): 5 of 5 cross without a touch or a tilt fall, margin 0.037-0.040 m, stabiliser 230-273 N m, `fall_after_landing` true in all 5 (a non-foot part touched the ground after landing). | Measured; the gaits are the best 0.25 m gaits, not re-tuned per height. The clamp-80 rows come from default-run-profile hurdle gaits; see the clamp-80 caveat below. |
| (d) A gait change worth a day | See below. No change has a measured chance. | Judgement. |

## (d) Gait changes still worth a day (each is about a day, none has a measured success rate)

1. A real flight phase over the hurdle: the jump search got the feet up but the flight was short (about 0.05-0.3 s) because
   the stance leg is a straight column and the vertical push is limited by the knee 240 / ankle 160 N m limits. Needs a
   run-up-specific squat and push, and a landing posture. Highest potential, lowest confidence.
2. A lower approach speed of 3.0-3.1 m/s (still meets the speed rule), which should lower the take-off and landing
   disturbance; not measured.
3. Using the arms (shoulder pitch) as a counter-swing to cut the pitch torque the stabiliser carries near the hurdle.
   Small expected gain: the arms are a small part of the body mass.
4. Tracking: the swing foot reaches only about 0.26 m of the 0.30 m wanted. Stiffer or earlier swing-leg lift (higher
   swing-leg gains within the torque limits) would be the first change, and it is cheap to try.

Recommendation: unless the operator wants to spend the day, accept cap 3 as not met with this negative result, or
amend the hurdle height (option c) after one cheap measurement sweep.

## Evidence

`artifacts/stage31-hum-spike-hur{5..13}` (summaries `shum1_summary.json`, series CSVs for the re-run cases).
hur1-hur4 are on the lane notes only. Search ranges are in the lane notes `sweeps/hur*.json`.
