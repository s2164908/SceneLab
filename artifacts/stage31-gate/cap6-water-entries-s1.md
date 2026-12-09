# Official run, capability 6: the five water entries (S1, 1 Nov, read only)

**Verdict: (b) a verifier defect in all five.** No humanoid entered the water. Each walked the bridge deck from shore to shore with both feet on `bridge:hazard_1` and stopped at the goal. The verifier's water test then counted the pelvis as "in the water" once it passed over the near shoreline.

This is the same geometry as DEC-148: the candidate copied the compile guide's ground-level deck (`deck_top_y_m: 0`). DEC-148 guarded the ramp mirror. This is a second rule that breaks on the same deck, and DEC-148's replay reading, that c06/O2/11 "verifies as a real model failure (water entry)", is wrong.

Method: no Unity and no worker. Scripts are in `/data/scenelab-tmp/s1/officialc6/` and each ran under `systemd-run --user -p MemoryMax=1500M -p MemorySwapMax=0`:
- `water_entry2.py` replays the verifier's entry test row by row;
- `deck_check.py` checks the feet against the deck footprint;
- `pelvis_margin.py` measures the same margin on the public D runs.

Outputs are in `entry_replay.txt` and `deck_check.txt`. The code is the official tree, `/data/scenelab-tmp/gate-run/official-stage31-rc3` (aacb7a96).

## The rule

Paths below are under `src/scenelab/verify_v3/predicates.py` (rc3).

- **:3601–3608.** The cap 6 check is `no_water_entry = not _water_evidence(inputs, "humanoid").entered`. It feeds `safety_violation=water_entry`, and so the outcome `SAFETY_VIOLATION_water_entry`.
- **:4220–4235.** It also blocks the derived outcome: `REACHED_GOAL` needs `crossed and not entered_water`.
- **:892 and :2704.** `central_rows = _body_rows(...)`, which for the humanoid is its **pelvis** rows.
- **:901–918.** The first entry is the first row inside the water polygon in plan (x, z) with:
  - `pose_y − body_size_y/2 ≤ 1e-5` for a central (pelvis) row, where `body_size` is the scene body's declared placeholder collider, **0.45 × 1.75 × 0.45** (half-height 0.875 m);
  - `pose_y ≤ 1e-5` for any other row.

  There is no exemption for the deck footprint, and no use of support or contacts. The only reference height is the water surface, y 0. The manifest-facts branch (`facts is not None`) does not apply: the humanoid manifest body has no `chassis_collider_size_m`.

The test treats the pelvis as the centre of a 1.75 m box. A walking pelvis sits at 0.78–0.87 m, which is below 0.875. So over the polygon, the "box bottom" is at or below the water surface whenever the deck top is at the water surface. On land the same body is outside the polygon, so nothing fires there.

## Per cell

Each line gives the first entry row (frame, t, pelvis x/y/z, box bottom) and the support under the feet then, from `contacts.jsonl`. Then the crossing: foot rows over the water polygon off the deck footprint, and the final goal distance.

- **c06/O1/11** `s31-f8183217b89c135f8285`:
  - entry at frame 659, t 11.14 s, pelvis (0.071, 0.856, 12.508), bottom −0.019 m, 8 mm past the near shore (z 12.5);
  - foot_r on `bridge:hazard_1:collider` since 11.08; foot_l at z 12.30 is just leaving `ground:pad` (end 11.14);
  - crossing: 897 foot rows over water, **0 off the deck**, |x| ≤ 0.145 m of a 1.6 m half-width; goal distance 0.22 m.
- **c06/O1/22** `s31-4d4f18cb633e59e2b287`:
  - entry at frame 659, t 11.14 s, pelvis (−0.014, 0.868, 12.506), bottom −0.008;
  - foot_r on the bridge since 11.08; foot_l leaving the ground pad;
  - crossing: 898 rows, 0 off the deck, |x| ≤ 0.110; goal 0.057 m.
- **c06/O2/11** `s31-b13f559e5b3e2cbeb51a`:
  - entry at frame 978, t 17.52 s, pelvis (0.009, 0.863, 21.019), bottom −0.012 (near shore z 21.0);
  - foot_r on the bridge since 17.38; foot_l leaving the ground pad (end 17.44);
  - crossing: 471 rows, 0 off the deck, |x| ≤ 0.108 of 1.3; goal 0.11 m.
- **c06/O2/22** `s31-0f29e0760a5cca0f8042`:
  - entry at frame 977, t 17.50 s, pelvis (0.035, 0.855, 21.001), bottom −0.020;
  - foot_r on the bridge since 17.36; foot_l leaving the ground pad (end 17.46);
  - crossing: 477 rows, 0 off the deck, |x| ≤ 0.141; goal 0.033 m.
- **c06/O2/33** `s31-2e823d012c095684ce6c`:
  - entry at frame 975, t 17.42 s, pelvis (0.007, 0.867, 21.013), bottom −0.008;
  - foot_l on the bridge since 17.18, foot_r since 17.38;
  - crossing: 454 rows, 0 off the deck, |x| ≤ 0.117; goal 0.155 m.

Corroboration:
- **Unity's safety stream.** In all five, every one of the 6000 safety decisions in `safety_events.jsonl` has `entered_water: false`. The gap is 1000 throughout, the bridge corridor exemption.
- **Bridge evidence.** `bridge_crossed_on_deck` is 1.0 and `bridge_valid` is 1.0 in all five.
- **Control.** The control is `SAFE_STOP_SHORELINE`, with `control_passed: true`.
- **Fall classifier.** It finds no fall; its "crest" here is the far shore (23.5 / 27.0).
- **Failed predicates.** All five fail exactly `derived_outcome_available`, `no_water_entry` and `task_expected_outcome` (E's draft, lines 807–860). All three follow from the one water flag.

**Inference, not run:** with the flag false, `:4235` derives `REACHED_GOAL`, the truth's `expected_outcome`, and the five cells would pass.

Builder and controller: no departure. The deck was built as declared, per the as-built manifest: `bridge:hazard_1`, deck_has_collider, bounds y −0.10..0.00, z shore to shore, width 3.2 / 2.6. The humanoid walked it straight, as the candidate asked.

## c06/O1/33: refusal (a, honest)

The planner reply was invalid twice: `base_scene.safety_policy` had extra inputs (`policy_id: 'conservati…'`, `auto_stop_sample_hz: 200`), and `extra_forbidden` rejected them.

The guide tells the model to leave this out: `src/scenelab/stage31/compile_guide.py:190`, "Leave safety_policy out (the system supplies it) except for the forced-entry control". So `MODEL_REFUSAL` under the twice-invalid rule is honest, and no execution ran. (`s31-98bb59b6ab8422b52a85` is c06/O2/11's earlier attention attempt from before DEC-148.)

## Why C passed 3/3 and the sealed cells 0/6

- **The C task never puts the humanoid over water.** `s31-c6` has water and no bridge, so its episode is a shoreline stop (`SAFE_STOP_SHORELINE`, all three passed) and the pelvis is never inside the polygon.
- **The public D bridges use the factory's 0.10 m deck** (d6-1, d6-2). There the same test passes, but only by **4–8 mm**: in d6-1, seeds 11/62/63 have a lowest pelvis over water of 0.883 / 0.879 / 0.882 m, against 0.875.
- **Both sealed tasks ask for a bridge crossing.** The candidates built it at ground level, as the compile guide's own example does (`compile_guide.py:146`, `"deck_top_y_m":0`), so the margin is about −0.01 to −0.09 m. That gives 5 false water entries and 1 honest refusal.

So no public run ever exercised this rule on a ground-level deck: DEC-148 recorded that no reference, dry run or rehearsal cell had built a zero deck. And the 0.10 m pass is luck of the pelvis height, not a sound test.

## Fix shape (for the manager; not done, frozen code)

The water test should judge a body by what supports it, not by a declared box centred on the pelvis. Two options:
- (i) Exclude rows over the as-built deck footprint (the manifest's `deck_bounds_min/max`, x/z) when the body's lowest part is at or above the deck top.
- (ii) Use the lowest as-built part (feet) against the surface, together with the support contacts.

Red first: the five official executions as fixtures, plus a 0.10 m deck and a real off-deck entry, which must stay entered. Since this is a post-freeze verifier change, its route is the deviation process, like DEC-148; I have not touched the code.
