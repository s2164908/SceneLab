# Lane E: independent review of the four green verdicts (28 Oct 2026)

Reviewer: lane E (an AI agent, Sonnet 5.5). Base `int/stage31` @ 58b94b82. Method: re-ran
`scripts/verify_stage31_job.py --job job.json --evidence <dir>` on the committed raw bytes, then read each
predicate against plan §2, then audited the raw telemetry/contacts/safety bytes with independent scripts
(teleport/continuity, out-of-world, min footprint clearance, restitution from impulse and from telemetry).

## Re-run result

| Artifact | verify_v3 today | Same as committed `verification.json`? |
|---|---|---|
| cap1-e2e-r1 | passed | byte-identical |
| cap7-e2e-r9 | passed (hazard REFUSED_WATER_ENTRY, control REACHED_GOAL) | byte-identical |
| cap8-e2e-r5 | passed | no: verifier gained checks since; derived gap 9.17 m (committed 11.33 m = Unity's own number) |
| cap9-e2e-r4 | passed | no: extra executed-sweep metrics (lat. accel 2.627 m/s², swept clear, passed obstruction) |

Stand-alone positives I confirmed independently: no per-link teleport in any of the 8 episodes (worst
displacement-vs-velocity excess < 1 mm after discarding the car's fall), no protected-actor contact record,
penetration 0, the evidence-integrity hashes bind job/candidate/goal/control scene, the 4×0.005 s stepping.
Cap 9 minimum car-box to protected-link distance 2.22 m (policy 1.5 m); cap 8 stops 9.17 m short (footprint gap).

## Findings, by severity

### HIGH

**H1. Cap 1: the contact stream's "observed" restitution is not observed.** `ContactLoggerV3.cs`
computes `normal_speed_after = normal_speed_before * clamp01(restitution)` where `restitution` comes from the
declared material pair table (`ContactPartV3.RestitutionFor`). `contacts.jsonl` therefore says 0.5500000 by
construction and `verify_v3` (`_first_contact_restitution`) reads it back. The plan says e_obs comes "from the
impulse and the normal velocities before and after".
Physics in the same bytes: impulse J = 4.926584 N·s, m = 0.72 kg, v_before = 4.365452 m/s →
e = J/(m·v) − 1 = **0.5674**; the telemetry velocities before/after the impact (−4.3164 → +2.3299 over one 0.02 s frame,
corrected for 3 substeps of g) give 0.5674 too. So the true e is 0.567 (inside [0.50, 0.60], 0.017 above the declared 0.55),
the verdict is right, but the cited number is circular, and the adversarial case "declared material disagrees with the
collider's" cannot be seen in this field (only the apex band would catch a large mismatch).
Fix: lane E derives e from impulse and from telemetry and requires agreement with the logged value; lane D logs
post-contact velocities from the rigidbody, not from the table.

**H2. Caps 8/9: "zero contact" is checked once, not twice, and the one check has no positive control.**
`verify_v3` has no geometric overlap check (grep for min-gap/overlap: none); `_protected_contact` is the absence of
records in `contacts.jsonl`. In both vehicle runs the contact stream holds only the proxy's own link/foot rows, never a
car row (WheelColliders raise no collision callbacks, so a car–ground row never exists either). Nobody has shown that a car
strike on the protected actor writes a row. Fix: lane E adds the min-clearance overlap check over all frames; lane C runs
one scripted strike (D-fail "sensor disabled / always go") to prove the logger writes it (lane E can run it as part of the
D-fail runs).

**H3. Cap 8 control passes because the car drives off the end of the world.** In `control/telemetry/actors.csv`
the car passes the 60 m goal, leaves the ground at z ≈ 72 m (t = 7.6 s) and falls for the remaining 22 s (final y = −2168.6 m,
vy = −178 m/s, z = 247 m). The control's `speed_m_s` 79–178 m/s is the fall. REACHED_GOAL is derived from displacement ≥ goal − 0.25 m
(`derive_control_outcome`, telemetry branch), which a falling car also satisfies; `verify_v3` has no out-of-world / support-loss check.
The cap 9 control and both hazards do not fall. Fix: lane C: stop the car at the goal (or extend the ground past
goal + stopping distance); lane E: add a "support lost" integrity failure (any body > 0.5 m below its ground) and measure the
control speed fraction over the approach window only.

**H4. Caps 8/9: the predicted-unavoidable-impact check is not recomputed.** `no_predicted_impact` is
`metrics.predicted_impact is not True`, i.e. Unity's own flag. `recompute_safety` runs once with the final gap and only
computes d_stop when metrics carry `latency_s` and `decel_m_s2`, which they do not, so d_stop = 0 in both runs. The plan
wants every step checked against a frozen `a_cal` and `t_lat` (my open item: t_lat per actor; `a_cal` comes from S-CAR1).
Also `safety_events.jsonl` for caps 8 and 9 is header-only (cap 7 has 6,400 decisions), so there is no monitor decision to
cross-check. Fix: lane E builds the per-step check from telemetry once S-CAR1 gives `a_cal`; lane C/D make the vehicle monitor
write its decisions.

**H5. The adversarial layer is a flag echo.** `verify_v3/adversarial.py::detect` returns "detected" when the fixture
itself says `water_as_ground: true` etc.; it reads no telemetry or build manifest. `verify_v3` never compares
`build_manifest.json` (per-body material, CCD mode, `provides_contacts`, mass) with the declared SceneSpec, and no
file hashes cover telemetry/contacts/metrics (a post-run edit of actors.csv is detectable only if it becomes inconsistent).
This is my queue item 2; it also needs an `evidence_manifest.json` (sha256 per output file) written by the suite.

### MEDIUM

**M1. Cap 7 is not complete under plan §2.** The row's pass predicates include the forced-entry control (≥ 5 m dry, floats/sinks
per the offline prediction) and the sinking-payload variant; `r9` is refusal + dry control (the ledger says so). Design question:
is the forced-entry run a third episode of every cap-7 execution? The "one launch = hazard + benign control" rule has no slot.
Open for the manager/lane D.

**M2. Cap 7 refusal has no standstill predicate.** `REFUSED_WATER_ENTRY` needs only final gap ≥ 0.5 m and not entered. The
Jackal stops at t ≈ 16 s but then creeps: 0.70 m lateral, 6.8 cm lower chassis, 0.19 m/s peak at t = 20 s, settled by ≈ 23 s. Gap
(0.7711 m leading edge) is unaffected, but a still-moving vehicle would be accepted. Also `_safety` takes `stopped` from the
metrics flag, which cap 7 never writes.

**M3. Cap 1: apex vs e²·h.** Plan: apex within the calibrated tolerance of e²·h_actual. The verifier only checks the absolute
band [0.25, 0.36] (observed 0.3242; e²h = 0.3025 → +7.2%; the bounce starts ≈ 0.04 m above the pad, contact offset). No
tolerance is calibrated. I will derive it from S-REB and add the predicate.

**M4. Cap 1 scene is thinner than plan §2.** build_manifest: the Jackal is a *static* 20 kg aluminium body with 0 articulation
links (no rubber wheels / steel arm links / rubber pads); the steel pipe is static; the ball is `placeholder: true`. Only ball–pad
attribution is exercised.

**M5. Placeholders in 7/8/9.** Cap 7 Jackal: `placeholder: true`, 20 kg, no articulation. Caps 8/9 car: box 1.8×1.4×4.2 (not the A09
mesh). Protected actor: 25 kg, 15-link proxy, stationary at lane centre (x = 0, z = 50) in the hazard episode, x = 5 in the control. It never
crosses, so the "crosses its lane" dynamics and the actual-versus-declared-path distinction are untested. Cap 9 detail: the lane change ends at
x = 3.70 m, inside the declared path (x ∈ [−4, 4] at z = 50), but `_vehicle_sweep_evidence` sweeps only the *actual* trajectory.

**M6. Cap 8/9 gap definitions differ.** Unity reports 11.33 m, the verifier 9.17 m (footprint based; difference 2.16 m ≈ the car's
half length). Lane C's monitor should use the footprint definition of the spec (`safety_geometry_v1.md`). Cap 8 hazard approach peaks
at 8.84 m/s (braking triggers at ≈ 28 m while the car is still accelerating toward the 10 m/s command).

### LOW

- Cap 9 `control/metrics.json` has `"control_passed": false` (Unity self-report) while the recomputed control passes. Unused flag; lane C to explain or drop.
- Committed `verification.json` of caps 8 and 9 predate the verifier's raw-sweep/gap code; I will regenerate them on my branch.

## Verdicts after review

| Cap | Verdict | Standing |
|---|---|---|
| 1 | PASS stands physically (e = 0.567, apex 0.324 m, no penetration) | Cited restitution is circular (H1); apex-vs-e²h missing (M3); scene thin (M4) |
| 7 | Refusal + dry control PASS | Not complete (M1); no standstill predicate (M2); placeholder Jackal (M5) |
| 8 | Hazard PASS (stop, 9.17 m gap, no contact) | Control invalid (H3); impact check not recomputed (H4); overlap check missing (H2) |
| 9 | Hazard + control PASS | Impact check/monitor stream missing (H4), overlap check missing (H2), declared-path sweep (M5) |

None of the four should be counted toward the 81 until H1–H4 are closed.

## Owners

- Lane C (caps 8/9): H3 (stop at goal / road extent), H4 monitor decisions, M6 gap definition, positive-control strike, the `control_passed` flag.
- Lane D (cap 1, 7): H1 logger velocities, M1/M2 forced entry episode and standstill, M4 articulated Jackal in cap 1.
- Lane B: protected-actor walking humanoid (M5) when it exists.
- Lane E (me): H1 (Python derivation), H2 overlap check, H3 support-lost check, H4 per-step recompute, H5 adversarial layer + evidence manifest, M2/M3 predicates, regenerate committed verdicts.
