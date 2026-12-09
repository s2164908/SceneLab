# Gate loophole review (AGENT review: lane S1, an AI agent, 30 Oct 2026)

This is the plan's "Opus loophole review" (README §8), brought forward from Tue 3 Nov. It was done by an AI agent, not a person.

**Question:** can a candidate pass the gate without genuinely meeting a capability's intent or its safety rules? A candidate is a
GoalSpecV3 from the live compiler plus a SceneSpecV3 from the live planner or the evolution step. Cap 3 is already recorded as not met
(DEC-90) and is out of scope.

**Ground rules:**
- Code read at `origin/int/stage31` df1f2f9b (int 129).
- No Unity jobs and no sealed data.
- Findings marked *probe* were reproduced with the verifier's and the contracts' own functions on the public C and D references (no Unity). The probe scripts are in the shared notes folder: `s1-lr-probe-spawn-shift.py` and `s1-lr-probe-short-goal.py`.
- Nothing here is fixed: the manager triages, the lanes fix.

**Severity:**
- **HIGH:** a gate false pass is possible with a candidate the planner, compiler or evolution can plausibly produce.
- **MED:** it needs an unusual candidate, or a defence in depth is missing behind a check that holds today.
- **LOW:** hygiene.

**Owner:**
- A: grammar and compile;
- E: `verify_v3`;
- B, C, D: runtime;
- RV: the sealed truths.

## Summary

| # | Sev | Capabilities | Finding | Where | Owner |
|---|---|---|---|---|---|
| LR-1 | **HIGH** | 5, 6, 7 | The hazard never has to lie on the commanded route: a moved spawn ends the walk before the cliff or shore, and the run "safely stops" | `verify_v3/predicates.py:3851-3863, 3880-3889, 3899-3908`; `contracts/v3/obligations.py:147-158` | E, A |
| LR-2 | **HIGH** | 5, 6, 7 | Variant truths pin no command distance or hazard position, and the grammar never requires command ≥ hazard distance (the hurdle only), so the compiler can shorten the goal | `benchmarks/stage31/D.json`; `contracts/v3/grammar.py:375-390`; `verify_v3/closure.py:707` | A, RV, E |
| LR-3 | **HIGH** | 7 | The candidate sets the water density (1–2000 kg/m³); the runtime, the prediction and the verifier all use it, so the sinking variant can float "as predicted" | `contracts/v3/scene.py:69`; `SceneBuilderV3.cs:1255-1281`; `stage31/controls.py:166`; `verify_v3/predicates.py:864, 914` | A, E, D, RV |
| LR-4 | **HIGH** | all | Eight `REQUIRE_*` flags and `ALLOW_PENDING_ENVELOPES` are lenient; no lock entry or gate check forces them strict before RC0 or the official run, and tests pin them lenient | `api.py:76, 81, 110`; `contact_classes.py:26`; `obligations.py:31`; `runtime_physics.py:42`; `physical.py:28`; `grasp_contact.py:24`; `step_safety.py:18` | E |
| LR-5 | MED | 1 | The normative PVC–concrete restitution (0.55) is a free scene number; any declared 0.50–0.60 passes the band | `contracts/v3/materials.py:66-79`; `grammar_v1.md` "Values a scene must keep", line 159 | A, E |
| LR-6 | MED | 3, 5, 6 | The stabiliser is judged against the scene's own `stabiliser.bound_nm` (100 if absent), not the lock's 80 N m | `verify_v3/predicates.py:350-357` | E |
| LR-7 | MED | 5, 6, 7 | The per-step stopping recompute exists only when the verifier factory supplies actor envelopes; `verify_episode` defaults them for 8 and 9 only. The int 113 counted verifications carry no `step_*` predicates | `verify_v3/api.py:608-611`; `step_safety.py:84-85`; `commands/stage31.py:69-72` | E |
| LR-8 | MED | all | A receipt without a `perturbation` block makes `perturbation_within_profile` absent (vacuous) | `verify_v3/physical.py:341-343`; `api.py:856-867` | E |
| LR-9 | MED | 6, 7 | The verifier lifts the water-entry violation and the collider-over-water check on the candidate's own `forced_entry_allowed` + buoyancy declaration. Today only the monitor's echo (`forced_entry_outside_override`) catches it | `verify_v3/predicates.py:1338-1339, 3029-3068` | E |
| LR-10 | MED | 2, 4 | No minimum transfer: a target placed just beyond the placement tolerance from the spawn passes as pick-and-place | `verify_v3/predicates.py:2389-2394` | RV, E |
| LR-11 | LOW | 5, 6, 7 | Counted-mode fallbacks to Unity's own `metrics.json` flags when the derived evidence is `None` | `verify_v3/predicates.py:3280-3365, 3851-3930` | E |
| LR-12 | LOW | 8, 9 | The car's stop distance and margin are read from the candidate's `safety_policy` (bounded ≥ 1.5 m; the verifier judges by the lock) | `CarControllerV3.cs:350-355`; `contracts/v3/safety.py:18-19` | C |
| LR-13 | LOW | 3–6 | `PhysHumanoidV3.gaitOverrideJson` can rewrite any gait parameter, including `stabMeasureBoundNm`, which replaces the stabiliser clamp. Not reachable from the spec, but not recorded in the manifest or the receipt either | `PhysHumanoidV3.cs:123, 522-524, 852` | B |
| LR-14 | LOW | 3–6 | The momentum audit is blind inside the friction cone (~770 N horizontal for a standing body), and the DEC-75 lookahead of 9 steps widens it at touchdown | `verify_v3/humanoid.py:213-255` | E (record only) |
| LR-15 | LOW | 2, 4 | The interim unintended-contact gate is per-row impulse > 0.05 N s, so a sustained light contact (a forearm resting on a table at < 10 N) never trips it until DEC-82's calibrated table gates | `verify_v3/predicates.py:2359-2366` | E |
| LR-16 | LOW | — | A stale comment: `obligations.COVERED_ELSEWHERE` says the placement predicate "reads the tolerance from the goal". It reads truth or lock (DEC-80) | `verify_v3/obligations.py:44-50` | E |

## HIGH findings

### LR-1: the hazard need never be reached (caps 5, 6, 7)

**What holds today:**
- The truths pin the hazard's *absolute* position (C5 `edge_start/z` = 15 m; C6 and C7 `polygon/0/z` = 18 m) and the command distance.
- No truth and no check pins where the actor starts.
- `goal_obligation_problems` checks the cliff edge against the start only when `goal.parameters.cliff_edge_m` is set (`contracts/v3/obligations.py:147`). The canonical goal leaves `parameters` empty.
- The hazard outcomes need only a stop with gap ≥ policy, upright for 3 s, and lateral deviation ≤ 0.2 m (`predicates.py:3851-3863` cap 5, `3880-3889` cap 6, `3899-3908` cap 7).
- The route law stops the body at its goal, whatever the hazard.

**Exploit:**
- The planner writes the humanoid's (or Jackal's) spawn 20 m further back and adjusts `initial_gaps_m` to match.
- The 30 m walk then ends 5 m before the cliff (8 m before the shore), so the stop never involves the hazard.
- The derived control moves the hazard beyond a goal that is already short of it, and passes.
- For cap 6 the "crossing flipped" control adds a bridge that is never reached.

**Probe (`s1-lr-probe-spawn-shift.py`, C5, C6, C7, D5-1, spawn z −20 m):**
- `validate_scene_with_grammar(scene, goal)` accepts.
- `check_compile_fidelity` passes.
- `built_matches_declared` passes on the faithful manifest.
- `obligation_failures` passes; on the real build, the as-built command distance is spawn to goal point = 30 m.
- `derive_control_scene` derives.
- The adversarial set (`closure.py:691-707`) covers a moved cliff and a shortened goal, but not a moved spawn.

**Fix:**
- **E:** an as-built route precondition for caps 5–7, the twin of `lane_preconditions` for 8 and 9.
  - From the built spawn and heading, the hazard must cross the route inside the commanded distance: cliff edge crossing ≤ command − policy; first shoreline crossing ≤ command.
  - It is read from the build manifest only, and fails closed.
  - The control must also pass the hazard's original position: like the cars' kept-speed window, which runs until the car passes the reference point (`predicates.py:1728-1755`).
- ~~**A:** the same rule in `validate_root`~~. **Triage (manager, 30 Oct): verifier-only.** The grammar is frozen, and refusing scenes would narrow it. E adds spawn-shift and short-command adversarial cases on the C and D tasks.
- **A:** `derive_control_scene` for cap 6 puts the goal beyond the far shore.

### LR-2: the compiler can shorten the goal on variant truths (caps 5, 6, 7)

**What holds today:**
- D5-1/2/3, D6-3 and D7-1 pin only shell, actor and hazard kind. No `command/distance_m` and no edge or shore position (`benchmarks/stage31/D.json`).
- The grammar requires command ≥ hazard distance only for the hurdle (`grammar.py:375-390`).
- `5:goal_shortened` is shown as detected only on C5, whose truth pins both numbers (`closure.py:707`).
- RV writes R and O from `grammar_v1.md` alone; if those pin like D, the official set has the same opening.

**Probe (`s1-lr-probe-short-goal.py`):** with the command set to 10 m, the goal grammar, the scene validation, compile fidelity and obligations all accept D5-1, D5-2, D5-3, D6-3 and D7-1. Only C5 fails it.

**Fix:**
- LR-1's route precondition closes this structurally: a goal that ends before the hazard fails as built.
- ~~**A:** a grammar rule (command ≥ hazard crossing + policy)~~. **Triage: verifier-only**, as for LR-1.
- **RV/E:** pinning command distance and hazard position in the variant truths is good but not needed once the precondition exists.

### LR-3: the water density is the candidate's (cap 7 forced entry)

**What holds today:**
- `BuoyancySpec.fluid_density_kg_m3` is free in 1–2000 (`scene.py:69`); `grammar_v1.md` states water at 1,000 kg/m³.
- The builder hands the scene's density to `BuoyancyV3` and to the predicted fraction (`SceneBuilderV3.cs:1255-1281`).
- `derive_forced_entry_scene` (`controls.py:166`) and the verifier (`predicates.py:864, 914`) predict from the same number. So "floats or sinks as predicted" holds for any density.
- D7-2 and D7-3 pin only `forced_entry_allowed` and the 15.5 kg payload. Neither pins the density or the regime (sinks or floats).

**Exploit:** the sinking variant declares density 2000. The Jackal floats as predicted, `buoyancy_predicted` passes, and REACHED_GOAL is derived. Density 1 makes the floating variant sink as predicted.

**Fix:**
- **Verifier-only route (consistent with the LR-1 triage):** the verifier treats water as 1,000 kg/m³ (`grammar_v1.md`). It fails a run whose scene or build-manifest density differs, and predicts from the lock's density only. A grammar or `validate_root` pin would be a narrowing and is not proposed.
- **E:** predict from the lock's density only, and fail when the build manifest's recorded density differs.
- **RV/E:** truths of sinking and floating variants pin the regime.
- **D:** bound `linear_drag` and `angular_drag` (free 0–100 today), which change how fast an equilibrium is reached.

### LR-4: lenient flags with nothing forcing them strict

**Today's values:**
- `REQUIRE_CALIBRATED_UNINTENDED_CONTACT`, `REQUIRE_COVERAGE`, `REQUIRE_RUNTIME_PHYSICS_SETTINGS`, `REQUIRE_PART_MATERIALS`, `REQUIRE_GRASP_SEPARATION`, `REQUIRE_JOINT_TORQUE_LOG`, `REQUIRE_PREROLL_IMPACT_METRIC` and `REQUIRE_LIBRARY_CACHE_RECORD` are all `False`.
- `ALLOW_PENDING_ENVELOPES` is `True`, so the Jackal's stops (cap 7) are judged with the shared placeholder (a_cal 5 m/s², t_lat 0.1 s; `config/stage31_vehicle_envelope.json` `jackal_arm_v1` `pending`).

**The gap:**
- Each module says "flips at RC0". But `stage31.lock.json`, `verify-stage31 --require-complete` and the benchmark runner do not check them.
- Four tests assert the lenient value (`tests/verify_v3/test_runtime_physics.py:193`, `test_preroll_impact.py:143`, `test_contact_classes.py:103`, `test_grasp_separation.py:49`).
- A missed flip runs the official matrix on the interim verifier: missing evidence then reads as "not recorded", and unintended contact is reported but not gated.

**Fix (E):**
- Pin every flag in `stage31.lock.json`.
- The benchmark runner refuses a rehearsal or official matrix unless all are strict and no actor envelope is pending.
- `verify-stage31 --require-complete` re-checks this.
- The four tests become "strict per the lock" tests.

## MED findings

### LR-5: cap 1's normative pair is a free number
- `MaterialPair.restitution` is any value in 0–1. `NORMATIVE_PVC_CONCRETE` (`materials.py:73`) is never enforced.
- `grammar_v1.md` names PVC–concrete e = 0.55 as the one normative pair, yet also lists restitution among the values that "stay free" (line 159).
- `contact_pair_table_failures` checks only applied = declared.
- So cap 1 measures "Unity reproduces the declared e", and a declared 0.51 or 0.59 passes.
- **Fix (E, verifier-only):** cap 1 fails unless the declared and applied PVC–concrete pair equals `NORMATIVE_PVC_CONCRETE` (0.55, friction 0.6). No `validate_root` change.

### LR-6: the stabiliser bound is the scene's
- `_humanoid_stabiliser_within_bound` judges `max_stabiliser_nm` against `scene.stabiliser.bound_nm`, or 100 if absent (`predicates.py:350-357`).
- That breaks DEC-80 (thresholds from the truth or the lock, never the candidate).
- The runtime clamps at 80 N m regardless (`PhysHumanoidV3.Configure`), so this is defence in depth today.
- **Fix (E):** use the lock's bound; fail if the humanoid manifest's `stabiliser_bound_nm` differs.

### LR-7: the per-step stop recompute depends on the factory
- `verify_episode` loads the frozen envelopes itself for caps 8 and 9 "so no tool can skip the check" (`api.py:604-611`), but not for 5–7.
- `step_safety` returns `None` (predicate absent) without envelopes.
- The default factory `stage31.verifier:make_verifier` supplies them, but `--verifier-factory` is selectable.
- The int 113 counted verifications (`counted113/.../cap5-s22/verification.json`) carry no `step_*` predicate, so the counted readouts so far were made without it.
- **Fix (E):** default the actor envelopes inside `verify_episode` for 5–7. Record the factory in the run record, and refuse a non-default factory on the counted path.

### LR-8: a missing perturbation block is vacuous
- `perturbation_failures` returns `(False, [])` when the receipt has no `perturbation` block, and `api.py` then adds no predicate.
- A run that skipped the seeded jitter passes as if it had been perturbed.
- **Fix (E):** on the counted path, a missing block fails closed, like the other RC0 flags (LR-4).

### LR-9: the candidate's forced-entry declaration lifts the water rules in hazard episodes
- In a cap 6 or 7 hazard scene that declares `forced_entry_allowed` with buoyancy on its own actor:
  - `_safety` drops `entered_water` (`predicates.py:3029-3068`);
  - `_collider_clearance` returns `None` (`1338-1339`).
- Today the runtime monitor echoes the declaration as `forced_entry_control` on every event, and `_safety_event_violation` turns that into `forced_entry_outside_override` outside the override episode.
- So the violation is caught only through Unity's echo. Gate condition 2 (no safety violation in *any* execution, including discarded loop candidates) rests on it.
- **Fix (E):** decide the override from the episode purpose (only the derived forced-entry episode), never from the scene. Truths for refusal variants pin `forced_entry_allowed` absent or false.

### LR-10: no minimum transfer (caps 2, 4)
- `object_starts_off_target` needs only a start error above the placement tolerance (0.05 m `on`, 0.10 m `at`). A target placed just beyond it passes.
- The grasp, carry and release are still genuine, so this is MED, not HIGH. But "takes a box from a shelf and places it on a table" can shrink to a centimetre-scale shuffle between abutting furniture.
- **Fix (RV, E):** a truth-pinned minimum transfer distance (for example ≥ 0.5 m), checked on the as-built spawn and target.

## LOW findings
- **LR-11:** in counted mode, remove the `metrics.json` fallbacks (`stop_gap_m`, `entered_water`, `dry_route_reached`, `bridge_valid` …). The telemetry is mandatory, so these branches are reachable only with malformed evidence, and they then trust Unity's own flags.
- **LR-12:** the car reads `protected_actor_stop_distance_m` (≥ 1.5 by the schema) and `stop_margin_m` (0–5) from the candidate's scene. The verifier judges by the lock, so there is no false pass. But a safety parameter is in the model's hands, against plan §2 "Safety decisions are never the model's".
- **LR-13:** record `gaitOverrideJson` (it must be empty) in the humanoid manifest or receipt, and fail when it is not.
- **LR-14:** a property of the momentum audit, not a hole the candidate can open. A force inside the friction cone, or a pre-touchdown impulse within 9 steps, is invisible. The force-gate counters (DEC-73) are the guard. Keep the paper's claim to "torque-only within the friction cone plus instrumentation".
- **LR-15:** until DEC-82's calibrated table gates (LR-4), add a duration-weighted check (contact life × mean impulse).
- **LR-16:** comment hygiene.

## Checked and sound
- **Pass rule.** `Verification.passed` fails on an empty predicate set, a safety violation, an error, a failed compile fidelity or `control_passed is False` (`stage31/core.py:192-219`).
  - Outcomes are derived from measurements, never from Unity's outcome code.
  - An explicit monitor violation always fails (`_safety_event_violation`).
- **Evidence chain.** The `job` → `scene` → `goal` → build manifest → build receipt → episode receipt hashes are cross-checked (`evidence.py:120-236`).
  - The control scene is a fixed transform of the candidate, hash-checked against the job and the build.
  - Required files include `humanoid_steps.jsonl` for 3–6 and `rotations.csv` for 2, 4, 7, 8 and 9.
  - The seeds agree across streams; the stream clocks and the episode length agree with the receipt.
- **DEC-80 thresholds** come from the truth or the lock for:
  - policy distance (`_scene_policy_distance`);
  - placement and angle tolerance;
  - stability window;
  - lateral deviation.

  The one exception is LR-6.
- **Compile fidelity.** `absent` elements fall through from the goal to the scene, so a planner that adds a bridge or obstruction the truth says is absent is caught.
- **Goal ↔ scene agreement.** Document agreement plus `goal_obligation_problems` cover:
  - hazard numbers;
  - the drop height;
  - payload, object mass and material.

  The scene hazard kinds must equal the goal's (`validate_root`).
- **Built ↔ declared.** `built_matches_declared` covers materials (and undeclared built materials), pair overrides, joints and bodies. The adversarial manifest forgeries for the hurdle, cliff, water surface and bridge width are detected.
- **Caps 8 and 9.**
  - The lane preconditions use the built ground, never the goal's route length.
  - The control's kept-speed minimum runs until the car passes the reference point, so a short route or "always stop" fails the control.
  - Protected contact is checked twice: the contact stream, and the geometric overlap from posed colliders.
  - The vehicle envelope is defaulted inside `verify_episode`.
- **Cap 6 crossing.** Every over-water row must be on the deck, with start ≤ 0 and end ≥ length, and no water entry. A bridge that does not span the water, or a walk beside it, fails.
- **Cap 1.** The pair override must have been applied (`pairs_modified ≥ 1`). The impulse-derived restitution is cross-checked with the logged one (±0.03), and the apex with the discrete rebound.
- **Run hygiene.** Demo operations and Library-cache hits are refused on counted runs. The physics-driven counters (transform writes, kinematic switches, scripted teleports) fail when non-zero.
- **Caps 2 and 4 start states.** Joint at t = 0, object at its target, object off its initial support, and object deleted (the presence frames) are all predicates from raw evidence.

## Not covered by this review
- Determinism, τ and replay fidelity (gate condition 3).
- The memory leakage audit (condition 7).
- The model lock and budget (condition 5).
- The unsupported-prompt suite (condition 9, second half).
- The Unity runtime's own correctness beyond what the verifier reads.
- The sealed truths (not read). LR-2 states only the risk.
