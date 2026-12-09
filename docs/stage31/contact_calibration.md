# Unintended-contact calibration protocol (DEC-82)

**Status: APPROVED (manager, 29 Oct 2026, commit e42139e0) with the decisions in §6. Written by lane E (an AI agent), 29 Oct 2026, with lane D for the logger part.** Nothing is measured until lane D's logger change is integrated and lane E has reviewed it.

## Why

The plan says "no unintended contact", with the impulse threshold "set at calibration" (README line 163, `gate_v1.md` line 69). The 0.05 N·s in `SafetyPolicy` is an engineering default. No run measured it, and today it cannot fire: every `begin` row of an episode contact reads `impulse = 0.0` (only the t = 0 `at_start` rows carry impulses). Honest counted runs contain contacts outside the plan's allowed kinds (cap 4: pelvis × table at 0.6 s and 2.62 s, forearm × box; cap 2: right pad × counter). Until a calibrated threshold exists the result is **unproven** for caps 2 and 4.

**Fixed (DEC-82 1):** the allowed kinds are the plan's: foot–floor, hand or pad–object, object–support, wheel–ground. The calibration does not add pairs to make honest runs pass. A contact outside those kinds that exceeds the threshold is unintended, and the behaviour is fixed, not the list.

## 1. The quantities (lane D adds them to the logger)

For every contact (a pair of parts, from `begin` to `end`) the `end` row carries, from the solver's own normal impulses per 5 ms physics step:

| field | meaning |
|---|---|
| `impulse_peak_ns` | the largest per-step normal impulse over the contact's life |
| `impulse_total_ns` | the sum of the per-step normal impulses over its life |
| `life_steps`, `life_s` | number of physics steps and seconds the contact existed |
| `first_impulse_t` | time of the first step with a normal impulse above 1e-6 N·s (null if none): the lag between `begin` and the first impulse |

Per step the quantity is `|Collision.impulse · contact normal|` (lane D): for rigid-body pairs friction is projected out, for ArticulationBody links Unity reports the normal impulse only (DEC-73), and a multi-point pair uses one normal. Only the episode clock counts (t > 0); pre-roll history is not accumulated. A contact still open at the end of the run gets one closing row, event `persist` with `at_episode_end: true` and the same fields at the last step. `ContactStream` puts every non-`at_start` row in `contacts`, so the reader filters on `event`.

**Why `begin` rows read 0 (lane D's reading, to be confirmed by a box-drop PlayMode test):** `begin` comes from `OnCollisionEnter`, the step the pair is created, before the solver has applied an impulse; the `at_start` rows come from the first `OnCollisionStay` and carry real impulses (wheels 0.15–0.46, feet 5.6–5.8 N·s). `begin` cannot carry the first step's impulse without moving `first_contact_t` for every consumer, so `first_impulse_t` on the `end` row gives the lag.

**Physical scale:** a body at rest on a support receives `m g dt` per step, which is 0.0196 N·s for the 0.4 kg box at 5 ms. `impulse_peak_ns` of a resting contact is that, and `impulse_total_ns` grows with the duration. So the **peak** is the primary quantity (it does not depend on how long the contact lasts), and the **total** is secondary (it catches a long, gentle push that never peaks). The default 0.05 N·s is 2.6 m g dt of the box.

## 2. The calibration set (not the counted runs)

A dedicated set, so that honest incidental contacts cannot set their own threshold. It is run in the real episode pipeline (same bodies, materials, step and solver as counted runs), as a small purpose-built scene per actor family, with a seeded perturbation of the start poses (n = 20 per condition):

| class | what is touched | purpose |
|---|---|---|
| A. declared resting | the box on the table, shelf and counter for 5 s; wheels on the ground; feet on the floor | the floor of the scale: peak ≈ m g dt, total ≈ m g t |
| B. near-touch | links held within the contact offset (0.01 m) of a surface without touching, 5 s | solver noise and speculative contacts: what a "contact" with no load reads |
| C. grazing, zero load | the Jackal pad, the humanoid pelvis, forearm and hand each brought to a surface and box at 0.01, 0.02 and 0.05 m/s and held 1 s | incidental contact that a careful controller would still make |
| D. deliberate pushes | the same links pushing the box and striking the table and counter at 0.1, 0.3, 1.0 m/s | detection power: how large an undeclared contact the threshold sees |

Each contact is recorded with its pair, its peak and its total.

**What the real pipeline can do now (lane D):** A and B are straightforward for rigid bodies (a box held or kinematic until t = 0, then dynamic, 2–8 mm above a surface) and for the Jackal (arm hold pose; the gap is read back from telemetry); the humanoid's near-touch is best effort and needs lane B. C and D are realistic for the Jackal base and pad (drive and arm servo; the achieved closing speed is read from telemetry and reported, not assumed). **The humanoid pelvis, forearm and hand at 0.01–0.05 m/s are not available** (no controller moves a link at a set small speed), and strikes at 0.3–1.0 m/s need a joint drive from lane B. So for the humanoid the detection statement is a stated limit unless lane B provides a driven reach. Jobs are packed (several separate objects per episode, no resets): about 90–130 s per job on a free host, about 60 episodes for n = 20 over three families and four conditions. **Start with n = 10** and extend to n = 20 only for the conditions near the threshold. Class A rests for **5 s after settling** per run, which covers the longest stability window we verify (2 s) with margin (manager, 29 Oct); the total is reported per second.

**Realised scenes for classes A and B, and what changed (lane D, 29 Oct, DEC-82).** Generator `scripts/stage31_calibration_jobs.py`, runner `scripts/stage31_run_calibration.py`; normal jobs through `unity_v3_suite.py`, `purpose: calibration`, capability 3 (no manipulation driver; only the actor is jittered), actor idle (Jackal on its held arm pose, humanoid in stand mode, command speed -1), seeds 1..10, 30 s episodes, cache off.

* **Boxes are not measured per step.** Dynamic props sleep in the built episode scene (the builder's `sleepThreshold = 0` is not serialized; measured: the loaded scene has threshold 0.005 and the box is asleep after 2 s, `BuiltScene_DynamicPropsSleepInTheLoadedScene`), and a sleeping body raises no contact callbacks. A box at rest therefore has its t = 0 `at_start` row (impulse 0.01962 N·s = 0.4 kg · g · dt, the floor) and nothing more until touched. The class A floor for boxes is that analytic value; the counted verifier is not blind by this, since an untouched sleeping box has no contact to be unintended and a touch wakes it.
* **Class A measured:** the Jackal's four wheels on the ground and the humanoid's two feet on the floor (articulations never sleep), per step for 30 s.
* **Class B measured on awake bodies with an exact vertical gap** (a vertical gap is immune to the actor's horizontal jitter, which would otherwise move a side probe by up to 5 cm): a static plate 2 -> 13.7 mm (seeds 1..10) under the Jackal chassis; a static plate above the standing humanoid's head at 4 -> 15.7 mm over its settled top (the first, 1.7 mm plate was pinned by the head's 1 degree tilt and read 0.9 N·s per step, so it is not a no-load pair; the gap actually seen is in the rows' `separation_m`). A pair inside the 0.01 m contact offset with no load reads a per-step peak of exactly 0 (trial: Jackal chassis x plate at 2 mm, 6000 steps, peak 0; humanoid head x plate at 9.4 mm, 6000 steps, peak 0).
* **Not measured now:** the humanoid pelvis, hands and forearms near furniture (class B) and all of C and D for the humanoid (waiting for lane B's driven reach), the Jackal pad C and D (needs the arm servo).

## 3. The rule

**One global threshold would be blind.** Feet on the floor read 5.6–5.8 N·s per step (85 kg actor); the box on its support reads 0.0196. A global threshold set by the heaviest resting contact (about 12 N·s) would never see a box- or pad-level contact, including the pelvis × table ones. The noise ceiling and the threshold are therefore **per contact class**, with a contact class = (actor family, the moving part group, the kind of the other body: object / static support):

* the families are Jackal arm (pads and links, base) and humanoid (feet, hands, forearms, pelvis, other links); the other body is the pick object or a static body;
* the **floor is the same for every class**: `m_light g dt` with `m_light` = 0.4 kg, the lightest manipulable object in the benchmark (0.0196 N·s at 5 ms). It is deliberately not the link's own mass: a pelvis-mass floor (about 0.5 N·s, about 100 N) would let the humanoid lean on furniture unseen (manager, 29 Oct).

**Per class `c`:**
* **Noise ceiling** `N_P(c)` = the largest `impulse_peak_ns` over classes A and B (declared resting and near-touch) of that contact class, over all repeats. `N_T(c)` = the largest `impulse_total_ns / life_s` over class B, **reported only**.
* **Threshold** `θ_P(c) = max(2 × N_P(c), 0.0196 N·s)`, rounded up to two significant figures. `θ_P` is the only pass/fail threshold. The total is reported with a reference `2 × N_T(c)` per second but never fails a run. The factor 2 (accepted by the manager, 29 Oct) and the floor are fixed here, before any measurement.
* **A contact class with no calibrated threshold** (not measured): the strictest threshold of its actor family applies, and the run lists the class in `uncalibrated_contact_classes`. The threshold is not borrowed from a heavier class.
* **Detection check** (reported, not tuned): for each class with class-D data, the median peak of the push at **each of 0.1, 0.3 and 1.0 m/s** is reported against `θ_P(c)` (manager, 29 Oct: the statement is for all three speeds, not only 0.3), and the speeds at which the median stays below the threshold are the stated blind spot. If it does not, or the class has no class-D data (the humanoid), the report states the limit for the K0 bar, like G18.
* **Where it lives:** a table in the lock `THRESHOLDS` (`unintended_contact_impulse_ns` by class, plus the per-second total), frozen at RC1. The truth's `contact_impulse_ns` still wins where a truth has the key (caps 8 and 9).
* **Never from a counted run.** If a counted run shows a contact above the threshold that the calibration set did not produce, the run fails; the threshold is not raised.

**The reader (lane E, `scripts/stage31_contact_calibration.py`, 29 Oct).** It takes calibration bundles, keeps the `end` rows and the closing `persist` rows with life fields (one per pair: the two orderings of a pair are one contact), names the class as `family/part-group->kind` (the part group is the part name's group: wheel, foot, jackal chassis, arm link, pad, head, pelvis, ...; the kind is `ground` for the floor, `static` for support-like roles such as furniture, else `object`: a foot on the floor and a foot on furniture are different classes, DEC-82 §1 allowed only the former as a resting contact) and sorts each row into one of three: **A** a resting contact of an allowed kind (wheel or foot on the ground); **B** any other contact whose realised `separation_m` is at least 0.1 mm (`TOUCH_SEPARATION_M`), a pair inside the 0.01 m offset that does not touch; **touch** `separation_m` below 0.1 mm, a loaded contact (the 1.7 mm head plate that the head's tilt pinned reads 0.9 N·s, separation -0.07 mm; in calib r1 a pelvis on a shelf read 1e-6 m and 2.9 N·s per step for 30 s, which a "> 0" rule binned as noise). Touch rows are listed with their peak and left out of N_P: they are contacts, not noise. N_P is the largest per-step peak over A and B rows, theta_P = ceil_2sf(max(2 N_P, 0.0196)), N_T (largest total per second) is reported only, and a class with no A or B row has no theta_P and is listed as unmeasured. A bundle whose contact stream does not parse is listed, not skipped silently. The detection statement reads "not measured" while there is no class D bundle. First trial (D's r0 bundles): Jackal wheel 0.49, humanoid foot 2.69 N·s per step, chassis and pelvis plates 0 (theta_P at the floor).

## 4. A contact between noise and threshold

An undeclared contact with `N_P < peak ≤ θ_P` (above the noise, below the threshold) does not fail the run. It is **reported**: `incidental_contacts` lists its pair, peak and total in the verification metrics, and the readout counts them per capability. A run with an undeclared contact whose peak exceeds `θ_P` fails `no_unintended_contact`. A contact outside the allowed kinds whose `end` row is missing (the logger did not close it) fails closed.

## 5. Who does what

* Lane D: the logger fields and the `begin` explanation (item 1), the calibration scenes and the runs (item 2), after approval.
* Lane E: `scripts/stage31_contact_calibration.py` (computes `N_P`, `N_T`, `θ`, the detection check and a report with every contact), the verifier change (read the `end` rows; fail closed without them, behind a flag until RC0), tests.
* Manager: approves this page before any run, and the resulting threshold at RC1.

## 6. Decisions (manager, 29 Oct, on e42139e0)

1. **Pass/fail is the per-step peak only, `θ_P(c)`.** The life total and the per-second rate are reported (metrics and readout), never a criterion; `θ_T` is dropped. The plan says "an impulse above the threshold", and a sustained load shows up per step as F·dt.
2. **Factor 2 over the noise ceiling: accepted.**
3. **Class D is detection-only: accepted;** the detection statement is reported at 0.1, 0.3 and 1.0 m/s.
4. **Per-class thresholds (actor family × part group × object or static): accepted, with a common floor `0.4 kg · g · dt = 0.0196 N·s` for every class,** not the link's own mass.
5. **Humanoid classes C and D:** lane B is asked for a driven-reach scene after hur19 (due K1, Mon 2 Nov). Until then the humanoid's detection power is a stated limit in the readout. Humanoid classes A and B (resting, near-touch) go ahead with lane D's means.
6. **n = 10 first, extended to 20 for every class whose `θ_P` is set by noise** (`2 × N_P` above the floor). This rule is fixed now.
7. **Class A: 5 s of rest per run after settling** (covers the longest stability window we verify, 2 s, with margin).
8. Lane D may start the logger code now. Nothing is measured until the logger change is integrated and lane E has reviewed it.
