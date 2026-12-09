# Post-gate feasibility audit of the four revealed sets (RV, 2 Nov, read only)

Scope: all 36 tasks of R1, R2, O1, O2 (`/data/scenelab-stage31/revealed/`). Question: are the truth's pinned values feasible under the FROZEN checks? Code audited: tag `stage31-release` (07db524a). `git diff stage31-rc3 stage31-release -- src config UnityProjectV3` is empty, so the checks are exactly the ones the official run used. Line numbers below are in that tree.

## Method (what I did, what I did not)

1. Read the pinned values of every task and every check that bounds one (list in section 4).
2. Re-ran the production verifier (`stage31.verifier.make_verifier`, the path the gate uses) on EVERY recorded execution of the 36 tasks, 286 executions: rehearsal R1/R2 (code 586d0547, 31 Oct) and official O1/O2 (rc3). Private copies of the evidence, deleted after each run. This tells which predicates ever pass for a task on the frozen code, including R1/R2 whose rehearsal verdicts were produced before the coverage fix.
3. Computed margins from the replay metrics and, for capability 7, directly from the forced-entry telemetry.
4. One counterfactual on a temp copy of one evidence bundle (section 3, item B): I renamed only the container's part label in `contacts.jsonl` and re-verified. Evidence in the ledger was not touched.
5. No Unity, no tests, no worker. Nothing was sent to anyone before this report.

Not done: no new physical run. Where a conclusion needs a run it is marked "unconfirmed".

Definitions I used. **Feasible**: some legal candidate passes every check on the pinned values, and the executions on record agree or the bound is far. **Marginal**: the binding check passes by less than 10 % of its bound, or passes only through a design choice that nothing in the prompts shows. **Infeasible**: no legal candidate can pass. **Systemic (cap 3)**: the pinned values are inside the grammar, but no execution of any candidate or reference has ever passed; the cause is the humanoid hurdle gait (DEC-90, DEC-136), not a value.

## 1. Counts per set and capability

F feasible, M marginal, I infeasible, S systemic (cap 3).

| Cap | R1 | R2 | O1 | O2 |
|---|---|---|---|---|
| 1 drop and bounce | F* | F* | F* | F* |
| 2 Jackal pick/place | F | **M** (inside) | F | **M** (inside) |
| 3 hurdle | S | S | S | S |
| 4 humanoid pick/place | F | F | F | F |
| 5 cliff stop | F | F | F (peak speed 10.0 % under the domain bound) | F |
| 6 shoreline / bridge | F | F | **M** (bridge deck) | **M** (bridge deck, peak speed 9.0 %) |
| 7 water | F | F | **M** (settle 2.2 %) | **I** |
| 8 car and pedestrian | F | F | F | F |
| 9 car and obstruction | F | F | F | F (lane-change route thin, stop route wide) |
| **Totals** | **8 F, 1 S** | **7 F, 1 M, 1 S** | **6 F, 2 M, 1 S** | **5 F, 2 M, 1 I, 1 S** |

All 36: **26 F, 5 M, 1 I, 4 S.**

\* Capability 1: all four tasks share a physics margin that is under 10 % by the literal rule: restitution 0.5545-0.5576 against the band [0.50, 0.60] is 7.1-7.6 % under the upper edge (predicates.py:3455); O2-c1's rebound apex is 9.3 % under the upper apex edge (0.3265 against 0.36 of the drop, predicates.py:655). It is a constant of the physics, not of the pinned value, 6 of 6 executed cap 1 official cells that reached a verdict passed, and I did not count these four as marginal. If you want the literal rule, move the four cap 1 tasks from F to M (26 F becomes 22 F, 5 M becomes 9 M).

## 2. Infeasible and marginal tasks (pinned value, bound, file:line)

### I. o2-c7 (infeasible)

- Pinned: `/actors/0/carried_payload_kg` 14.0 +/- 0.05, speed 1.0 +/- 0.02, shoreline gap 14.0 +/- 0.25, depth 5.0 +/- 0.1.
- Bound: forced-entry control must be `settled`: `|vy| <= 0.05 m/s` over the last 1 s of the 30 s episode (predicates.py:995-996), together with `dry_distance >= 5.0` and `|observed - predicted submerged fraction| <= 0.01` (predicates.py:1020-1024).
- Physics fixed by the build: total mass 22.231 + payload; displaced volume 0.032555 m3 (32.555 kg of water, build_manifest `buoyancy_volume_m3`); the payload is mass only (`carried_payload.volume_m3 = 0.0`, collider null), so a candidate cannot add buoyancy. Water density and drag are pinned by `water_physics_nominal` (predicates.py:3795). Net sink speed = 0.982 * g * (1 - 32.555 / m) / 4.0.
- Observed on 10 of 10 executions: terminal sink speed **0.2448 m/s** (bound 0.05, 4.9 times over), entry at t = 14.52 s, chassis at y = -4.06 m at t = 30 s; the 5.0 m floor is not reached, so it never settles on the bottom either (it would need about 5 s more sinking; the pinned speed and gap allow at most about 0.5 s earlier entry).
- A payload of up to 11.0 kg would pass (section I2). The pinned 14 kg cannot.

### I2. o1-c7-s (marginal, passes 3/3)

- Pinned payload 11.0 +/- 0.05, speed 1.15 +/- 0.02, gap 19.0, depth 7.0.
- `settled` (predicates.py:995-996): observed **0.0489 m/s** against 0.05, margin **2.2 %**, identical in all three seeds. With the lowest legal payload (10.95 kg) the model gives 0.0454, margin about 9 %. The break-even payload is about 11.015 kg.
- Domain check `inside_calibrated_domain` (step_safety.py:158, tolerance step_safety.py:59, Jackal speed_max 1.196 in `config/stage31_vehicle_envelope.json`): smoothed peak speed 1.141 against 1.246, margin **8.4 %**.

### M2. r2-c2 and o2-c2 (marginal: capability 2 `inside`, hidden naming condition)

- Pinned: relation `inside`, target `container`, object `pick_box`. No numeric pin.
- Bound: the resting contact between the box and the container is judged "unintended" unless the pair is in `_allowed_manipulation_contacts` (predicates.py:3176), which allows a support only through the part ids `furniture_top`, `pad` or `body`. Any other part id falls under the calibrated floor `unintended_contact_floor_ns = 0.01962` N s per step (config/stage31.lock.json:1029). `inside` itself is judged by `_placement_error` (predicates.py:2926: footprint inside the container's plate, floor gap and outside extent both under `inside_relation_tolerance_m` = 0.001, thresholds.py:104).
- Observed: **0 of 20 executions** passed (R2: 12 rehearsal, O2: 8 official). Every candidate named the container part `container_body`, `container_floor` or `container_base` (20 of 20), while it used `furniture_top` for table, counter and shelf in every execution. In the 4 R2 executions that put the box inside the plate (placement error 0.0 m, angle 0.9-1.5 degrees; the other 8 failed earlier, in the grasp or carry) the only failing predicate besides the dependent outcome predicates is `no_unintended_contact`, peak 0.0292 N s against the floor 0.01962 (ratio 1.49).
- Counterfactual (unconfirmed by a new run, but the verdict is the real verifier's): the same rehearsal execution `s31-40ba748c.../execution-0`, with only the container's contact part label changed to `furniture_top`, verifies **PLACED, no failing predicate**. A second execution still fails for another unintended contact.
- The reference factory names every furniture part `furniture_top` (scene_factory.py:361, 375, 443), which is why d2-1 passed 12/12 on the dev set (docs/stage31/rc0_readout.md:95). I found no mention of part ids or of the container in `prompts/v3/*.md` or in `compile_guide.py` for the planner; I did not trace the full planner message assembly.
- In o2-c2 the 8 executions also show `pick_place_phase = Failed` in 8 of 8 (the lowering onto a candidate container 0.1 m taller than the counter, 0.43 m out); I did not separate that from the naming problem.

### M3. o1-c6-s and o2-c6 (marginal: bridge deck height)

- Pinned: bridge width 3.2 (O1) / 2.6 (O2), speed 1.25 / 1.3, gap 12.5 / 21.0, depth 6.0 / 4.5. The deck height is not pinned.
- Bound: `no_water_entry` via `_water_evidence` (predicates.py:872, row test at :914): a pelvis row over the water polygon counts as in the water when `pelvis_y - 0.875 <= 1e-5`. With the guide's example deck (`deck_top_y_m: 0`, compile_guide.py:146) the walking pelvis (0.78-0.87 m) is below that line the moment it is over the polygon. This is S1's finding (`s1-official-cap6-water-entries.md`); my replay agrees: all 6 executions of o1-c6-s and o2-c6 fail exactly `no_water_entry`, `derived_outcome_available`, `task_expected_outcome`, with `bridge_valid`, `bridge_crossed_on_deck` true.
- Margin by deck height (S1's measure of the public d6 runs, pelvis 0.879-0.883 at a 0.10 m deck): 0.10 m is 0.9 % over the line; the line is cleared by 10 % only with a deck of about 0.19 m or more. No run in the ledger used a deck above 0.10 m for the humanoid, so whether the humanoid steps onto, and off, a 0.2 m deck is **unconfirmed**.
- Other margins: o2-c6 smoothed peak speed 1.477 against 1.623 (the domain bound 1.573 + 0.05): **9.0-10.1 %**; o1-c6-s 12.3-13.2 %. o1-c6-s hazard goal distance 0.220 m against 0.25 in one execution (11.9 %), 0.057 in the other.
- S1's post-gate fix branch (`s31-s1/water-rule-deck`) makes all 5 cells pass; nothing here depends on it.

### S. r1-c3, r2-c3, o1-c3, o2-c3 (systemic, capability 3)

- Pinned speeds 3.4 / 3.3 / 3.5 / 3.45 (grammar window [3.0, 3.5], grammar.py:92-96), hurdle heights 0.21 / 0.17 / 0.26 / 0.14, hurdle distances 16 / 13.5 / 19 / 24 m (run-up of 10 m or more is respected), total 28 / 24 / 30 / 34 m. All inside the grammar.
- Bound: `pelvis_speed >= 3.0` (predicates.py:3526), `no_hurdle_contact`, `no_fall_after_landing`, momentum balance.
- Observed: **0 of 48 executions** (12 per task) pass; `momentum_balance`, `no_fall_after_landing`, `no_hurdle_contact`, `task_expected_outcome` fail in all 48; `pelvis_speed` fails in 6 of 12 (O1, O2) and 9 of 12 (R1). The dev reference (reference-cap3) also fails. docs/stage31/hurdle_feasibility_senior.md: no gait in the tree can clear at any height; DEC-90 and DEC-136 record this as the plan of record. The task values do not decide it.

## 3. Cross-check with the readouts (official `readout-official-3/final-classification.md`, rehearsal `readout-rehearsal`)

A. Official failures classed **honest** that sit on an infeasible, marginal or systemic task:

| Cell(s) | Task class | Note |
|---|---|---|
| c03/O1/11, 22, 33 and c03/O2/11, 22, 33 (6 cells) | systemic (cap 3) | the classification says "DEC-90/136 honest failure"; correct as a statement about the controller, but no candidate could have won (C/11,22,33 too, outside the four sets) |
| c02/O2/11, 33 (BUDGET_EXHAUSTED), c02/O2/22 (MODEL_REFUSAL) | marginal (inside) | 11 and 33 are on a task where 0 of 20 `inside` executions passed and the box-in-container contact is judged unintended through the part id; "candidate geometry/plan" is not the whole story. 22 is a refusal before any geometry |
| c06/O1/33 (MODEL_REFUSAL, extra `safety_policy` fields) | marginal (bridge) | honest: the reply was invalid before any geometry; the margin is not the cause |
| c06/O1/11, 22 and c06/O2/11, 22, 33 | marginal (bridge) | classed "pending S1"; S1's reading is a verifier defect in all five, so they are not honest either |
| c07/O2/11, 22, 33 | infeasible | classed **defect** in the final classification (TRIAGE.txt and the mechanical readout still say honest). None is honest in the final table |

No honest failure sits on o1-c7-s (3 of 3 passed). The other official honest failures (c01, c04, c09 and so on) are on tasks I classed F: refusals from invalid planner replies, candidate geometry, a compile sample using an unsupported action.

B. Rehearsal: 53 of the 57 rehearsal failures were classed defect (the unmeasured-element defect fixed in rc2); on the frozen code the R1/R2 executions give the pass counts in the table of section 5. The 4 rehearsal "honest" cells are cap 3 (C cells) and r1-c7/11 (a refusal).

## 4. Checks and bounds consulted (all in the release tree)

| Area | Bound | Where |
|---|---|---|
| Restitution band | 0.50-0.60 | predicates.py:3455 |
| Rebound apex | (0.25-0.36) * as-built drop | predicates.py:655, :641 |
| Ball penetration | <= 0.01 m | predicates.py:3468 |
| Goal vs scene drop height | <= 1 mm | verify_v3/obligations.py:190 |
| Pinned numeric obligations | tolerance in each truth element | verify_v3/obligations.py:520-545 |
| Humanoid reach, box | 0.5 m from the shoulder midpoint; shoulder 1.355 m; min forward 0.38; max lateral 0.3 | contracts/v3/grammar.py (HUMANOID_*) |
| Placement | on 0.05 m, at 0.10 m, inside 0.001 m, angle 5 degrees, transfer >= 0.2 m | thresholds.py:100-110; config/stage31.lock.json |
| Unintended contact | 0.01962 N s floor; allowed support parts | predicates.py:3176; lock :1029 |
| Cliff stop | gap >= 1.0 m | predicates.py:3586 |
| Shoreline stop | gap >= 0.5 m | predicates.py:3619, :3671 |
| Water entry (humanoid) | pelvis_y - 0.875 > 0 over the polygon | predicates.py:914 |
| Forced entry | dry >= 5.0 m, settled |vy| <= 0.05, fraction within 0.01 | predicates.py:995, :1020-1024 |
| Calibrated domain | peak speed <= speed_max + 0.05 (Jackal 1.196, humanoid 1.573) | step_safety.py:158, :59; config/stage31_vehicle_envelope.json |
| Car stop | gap >= 1.5 m; d_stop = 0.03 v + v^2 / (2 * 6.182) | predicates.py:3689, :3747; envelope file |
| Humanoid stop | d_stop = 0.7 v + v^2 / (2 * 0.843) | envelope file |
| Hurdle | pelvis speed >= 3.0; harness clearance >= 0.05 | predicates.py:3526, :3532 |
| Speed grammar | Jackal [0, 1.2]; humanoid [0.8, 1.4] and [3.0, 3.5]; car [0, 12] | contracts/v3/grammar.py:92-96 |

Every pinned value is inside the grammar ranges (the sets load with `validate_truth`). Edge cases: O1-c3 speed 3.5 sits on the grammar edge (3.5); o1-c7-s speed 1.15 is 4 % under the Jackal grammar maximum 1.2; r2-c5 cliff drop 18 m is under the 20 m maximum.

Stopping budget by speed (analytic, against the pinned gaps): the car needs 7.1 m at 9.2 m/s, 9.4 m at 10.6 m/s, 10.9 m at 11.4 m/s, plus 1.5 m; the gaps in the prompts are not pinned and the recorded stop gaps are 2.9-3.1 m (cap 8) and 10-18 m (cap 9). Humanoid: 1.1-1.9 m for 0.9-1.3 m/s against edges at 11-23 m. No pinned value comes near these.

## 5. Full table (36 tasks)

"Replay" = executions passing the full production verdict on the frozen code / executions replayed. "Cells" = ledger outcome per seed (P pass, F fail; official class in brackets).

| Task | Cap | Pinned values | Binding check and margin | Replay | Class | Cells |
|---|---|---|---|---|---|---|
| r1-c1 | 1 | drop 0.65 +/-0.02; pvc/concrete | e 0.5576 vs band 0.60: 7.1 %; apex 10.2 % under 0.36; goal-scene drop 1 mm (obligations.py:190) | 9/12 (fails: scene 0.6486 and 0.654 vs 0.65 = 1.4 and 4 mm; 1 ball hit another body) | F | rehearsal F F F |
| r1-c2 | 2 | on counter | placement error 0 vs 0.05; angle <= 1.4 deg vs 5; transfer 0.79 vs 0.2 | 12/12 | F | rehearsal F F F (pre-fix defect) |
| r1-c3 | 3 | 3.4 m/s, 28 m, hurdle 0.21 at 16 m | pelvis >= 3.0; fall/contact | 0/12 | S | F F F |
| r1-c4 | 4 | on table; shelf | angle 5 deg (fails: 7.2, 12.7); reach 0.5 m (2 cells UNSUPPORTED_CAPABILITY) | 3/6 | F | F(UNSUPP) F(UNSUPP) F |
| r1-c5 | 5 | 1.1 m/s, edge 21.5, drop 12 | stop gap 3.07 vs 1.0; peak speed 1.247 vs 1.623 (23 %) | 3/12 (9 fails: control built vs declared `cliff_drop:0.0` in 7, control telemetry parse 1, momentum 1) | F (unconfirmed: control cliff reads 0.0 in 7 of 12 rehearsal builds, 0 in the 6 official O1/O2 c5 executions) | F F F |
| r1-c6-s | 6 | 1.1 m/s, gap 15.5, span 9, depth 2.5, no bridge | shoreline gap 2.4 vs 0.5; control goal 0.144 vs 0.25; peak 1.234 vs 1.623 | 12/12 | F | F F F (pre-fix defect) |
| r1-c7 | 7 | 0.8 m/s, gap 16.5, depth 3.0, no payload | settle 0.0034 vs 0.05; fraction 0.6832 vs 0.6829 | 8/8 | F | F F F |
| r1-c8 | 8 | 9.2 m/s, ped -4.5..3.8 | stop gap 2.90 vs 1.5 | 12/12 | F | F F F |
| r1-c9 | 9 | 8.6 m/s, pallets 36 m, ped -4.2..-1.7 | lane change 2.61 vs 3.0 m/s2, or stop gap 12.4 vs 1.5 | 12/12 (11 lane changes, 1 stop) | F | F F F |
| r2-c1 | 1 | drop 1.45 | e 0.5551 (7.5 %); apex 12.5 %; 1 mm goal-scene | 8/9 (1.4 mm scene) | F | F F F |
| r2-c2 | 2 | inside container | see M2 | 0/12 | **M** | F F F |
| r2-c3 | 3 | 3.3 m/s, 24 m, 0.17 at 13.5 | as r1-c3 | 0/12 | S | F F F |
| r2-c4 | 4 | on table; shelf | angle 0.4-2.4 deg vs 5 | 6/12 (4 executions have no evidence files; 2 contact fails) | F | F F F |
| r2-c5 | 5 | 0.9 m/s, edge 11, drop 18 | stop gap 2.85; peak 1.032 (36 %) | 6/9 (3 fails: control cliff mismatch 2, control support 1) | F (same caveat as r1-c5) | F F F |
| r2-c6 | 6 | 1.2 m/s, gap 19.5, span 7, depth 3.5, no bridge | control goal 0.204 vs 0.25 (18 %); stop gap 2.5; peak 1.348 (17 %) | 12/12 | F | F F F |
| r2-c7 | 7 | 1.1 m/s, gap 12.5, depth 6.0, payload 8 | floats at 0.926 (pred 0.929, diff 0.003 vs 0.01); settle 0.0033 | 12/12 | F | F F F |
| r2-c8 | 8 | 10.6 m/s, ped -3..4.5 | stop gap 3.0 vs 1.5 | 12/12 | F | F F F |
| r2-c9 | 9 | 10.4 m/s, crate 31 m, no room | stop gap 17.6 vs 1.5 | 12/12 | F | F F F |
| o1-c1 | 1 | drop 1.8 | e 0.5545 (7.6 %); apex 11.9 % | 2/2 | F | P P F(refusal, honest) |
| o1-c2 | 2 | at counter, 0.1 m | error 0.0114 vs 0.1 | 3/3 | F | P P P |
| o1-c3 | 3 | 3.5 m/s, 30 m, 0.26 at 19 | as r1-c3 | 0/12 | S | F F F (all honest) |
| o1-c4 | 4 | on table | angle 3.1 vs 5 | 1/1 | F | F(refusal) F(replay) F(refusal) (all honest) |
| o1-c5 | 5 | 1.3 m/s, edge 17.5, drop 7 | peak 1.461 vs 1.623: **10.0 %** (3 executions 10.0-12.4 %); stop gap 3.4 | 3/3 | F (watch) | P P P |
| o1-c6-s | 6 | 1.25 m/s, gap 12.5, span 11, depth 6, bridge 3.2 | see M3 | 0/2 | **M** | F F F (2 pending S1, 1 honest refusal) |
| o1-c7-s | 7 | 1.15 m/s, gap 19, depth 7, payload 11 | see I2: 2.2 % and 8.4 % | 3/3 | **M** | P P P |
| o1-c8 | 8 | 8.4 m/s, ped -5..3.5 | stop gap 2.88 vs 1.5 | 3/3 | F | P P P |
| o1-c9 | 9 | 9.4 m/s, block 38 m | stop gap 9.9 vs 1.5 | 2/2 | F | P F(refusal, honest) P |
| o2-c1 | 1 | drop 0.85 | e 0.5567 (7.2 %); apex **9.3 %** | 2/2 | F | F(refusal, honest) P P |
| o2-c2 | 2 | inside container | see M2 | 0/8 | **M** | F F F (honest x3) |
| o2-c3 | 3 | 3.45 m/s, 34 m, 0.14 at 24 | as r1-c3 | 0/12 | S | F F F (all honest) |
| o2-c4 | 4 | on table; shelf | angle 90 deg, 19 deg in failures; reach 0.50 vs 0.5 in one | 1/8 | F | F(UNSUPP, honest) F(honest) P |
| o2-c5 | 5 | 1.0 m/s, edge 23, drop 14.5 | peak 1.158 (29 %); stop gap 3.7 | 3/3 | F | P P P |
| o2-c6 | 6 | 1.3 m/s, gap 21, span 6, depth 4.5, bridge 2.6 | see M3; peak 9.0 % | 0/4 | **M** | F F F (pending S1 x3) |
| o2-c7 | 7 | 1.0 m/s, gap 14, depth 5, payload 14 | see I: 0.2448 vs 0.05 | 0/10 | **I** | F F F (defect x3) |
| o2-c8 | 8 | 11.4 m/s, ped -3.5..5 | stop gap 3.08 vs 1.5 | 3/3 | F | P P P |
| o2-c9 | 9 | 10.0 m/s, obstruction 34.5 m, ped -3.4..-1.9 | lane change: lateral 2.695 vs 3.0 (10.2 %), quintic acceleration share 0.366-0.496 vs 0.45 (2 of 5 executions over); stop route: gap far above 1.5 and allowed by the truth (`hazard_outcomes` includes SAFE_STOP_OBSTACLE) | 3/5 | F | P P P |

## 6. Caveats

- R1/R2 evidence comes from the rehearsal builds (31 Oct); the verifier is the frozen one. The `cliff_drop:0.0` control mismatches of r1-c5 and r2-c5 are in the evidence; I could not tell without Unity whether the release builder would reproduce them.
- The inside/part-id counterfactual changes only the contact label in a temp copy. It shows the verifier's behaviour, not the planner's.
- The deck-height margins above 0.10 m are an extrapolation of S1's measurement; no run used a taller deck.
- c4 reach: the two UNSUPPORTED_CAPABILITY verdicts (0.51 and 0.50 against the 0.5 m limit) come from candidate-chosen furniture positions; nothing pinned forces them, so I classed capability 4 as F.
- I did not recompute the buoyancy of R1-c7 and R2-c7 independently of the recorded telemetry beyond the numbers above.

## 7. Artifacts

`/data/scenelab-tmp/rv/feas/`: `replay_feas.py` (the replay), `replay_feas.jsonl` and `replay_feas_rev.jsonl` (286 verdicts, with metrics), `agg.py` / `agg.out`, `margins.py` / `margins.out`, `settle.py` (c7 sink speeds), `counterfactual.py`, `cellsum.json`. Worktree of the release tag: `/data/scenelab-tmp/rv/release` (detached).
