# DEC-47 on real Unity: improved patch friction in the v2 template (jackal-traction-r2, 23 Oct 2026)

Lane B, an AI agent lane, for the manager. **DEC-47** (operator, 23 Oct: "go with option 1") turns on improved patch friction in the v2 template
(`UnityProjectV2/ProjectSettings/DynamicsManager.asset`, `m_ImprovedPatchFriction: 1`) before the G1c freeze, after `artifacts/jackal-traction-r1/` found
that plain patch friction gave a Jackal wheel's four-point contact about 2.1 to 2.9 times its friction coefficient. Branch
`ws-b/dec47-improved-patch-friction`:

- `f5f12a6`: the setting, guarded on the worker by the required EditMode test `PhysicsMaterialTests.Template_RunsImprovedPatchFriction_DEC47` and in CI
  by `tests/unity_v2/test_template_physics_settings.py`;
- `3fcf5e5`: the one test changed after its result (below), and contract §9 and §12.

**What ran.** All on the Linux worker (6000.3.25f1, Vulkan, RTX 3060) under the worker lock, 23 Oct 01:49 to 07:44 AEDT, interleaved with the daemon's
soak rehearsal and the other lanes:

| Part | Commit | Unit | What |
|---|---|---|---|
| Diagnostics | `f5f12a6` | `s3-ipf-r2b` | `JackalTractionTests` A to D, `JackalDoorwayTurnTests`, `JackalRotationTests` (one launch, 8 of 8 tests ran) |
| Jackal PlayMode suite | `f5f12a6` | `s3-ipf-r2b` | `JackalDriveTests` (7 tests): **the friction test failed**, below |
| Standing suite | `3fcf5e5` | `s3-ipf-final` | Build + EditMode (60 of 60) + the whole PlayMode assembly (22 of 22) on the apartment reference: **passed** |
| Flip pair | `d2ee598` and `3fcf5e5` | `s3-ipf-r2c` | `var-cart_parks` at fixture revision 2 (`ffdee27`), with patch friction and with improved patch friction |
| Validation rows | `3fcf5e5` | `s3-ipf-r2c`, `s3-ipf-repeat` | 12 rows, `--episode-inputs v2` (seeds 11, 22, 33): apartment `ref`, `var-cart_parks`, `var-store_route` (D4's control), `apt-d10a-seeded`, `apt-d10a-control`, `apt-d10b-seeded`, `var-ramp15` (D10b's control); yard `ref`, `yard-rr6-seeded`, `var-ramp10` (RR6's control), `yard-d10b-seeded`, `var-ramp15` |

Job scripts in the lane notes (`e2-jobs/s3-ipf-r2.sh`, `s3-ipf-final.sh`, `s3-ipf-repeat.sh`); run worktrees `~/Dev/projects/SceneLab-runs/ipf-run`,
`rev2-patch`, `rev2-ipf`, `dec47-final`. **The setting was loaded:** part D read `Physics.improvedPatchFriction` as loaded (`true`), and every validation
run's EditMode pass ran the DEC-47 guard (60 of 60). The first unit (`s3-ipf-r2`) was stopped by name before it queued, when DEC-47 replaced the experiment.

## 1. The Jackal's tests

- **T4, T5, T7, the follower, the held-out swap and the free spin pass** at both commits (`jackal-drive-tests-f5f12a6/`, `standing-suite-3fcf5e5/`):
  T4's distance error 0.91 %, turn heading error 1.60°, replays identical, rest drift 0.0002 mm/s; T5's 5 cm curb climbed, 12 cm not, 20° ramp tips
  only with the 0.6 m centre of mass; T7's 0.40 m door partial, 1.00 m door complete.
- **One test changed after its result** (the manager's decision, 23 Oct; the operator chose DEC-47 knowing every Jackal result is re-run):
  `JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed`. Its fourth assertion, "a wheel friction of 0.1 must slide back
  more than 0.1 m once the drive stops", measured the patch-friction climb: under patch friction 0.1 climbed 0.98 to 1.02 m up the 15° ramp and slid
  back to 0.65 to 0.82 m; under improved patch friction it reaches 0.176 m and slides back 0.053 m, so the assertion failed (`f5f12a6`, 0.053 < 0.1).
  It now asserts the test's purpose, **0.1 does not climb: maximum progress under 0.5 m**, a bound from the test's geometry (about a quarter of the
  1.9 m the commanded speed covers on the ramp; a chassis 0.5 m past the foot has its rear wheels on the slope), not from the 0.176 m reading. The other
  four assertions are unchanged. At `3fcf5e5` it passes (0.176 m; 1.0 still climbs 1.896 m and holds).
- **The rotation law converges in 24 of 24 cases**, and in-place rotation no longer sticks at low commanded rates: at 0.5 rad/s with an effective friction
  of 0.8 or more the chassis turned at 0.1 to 4 % of the command under patch friction (`artifacts/jackal-rotation-r1/`) and turns at 58 to 62 % now
  (`diagnostics/tables.md`). `JackalBody.RotateBrakeLeadS`'s rationale ("the wheels stick at low commanded rates") was a patch-friction effect; the
  constant is unchanged and the law still settles within 2°.
- **The doorway-turn grid** (`JackalDoorwayTurnTests`, the Jackal turning in place 0.1 to 0.8 m past a 0, 1.5, 3 or 5 cm threshold, box floor and the
  builder's room meshes, and the apartment's corner chain): **no flip**, as in r1's three patch-friction launches; on the 3 cm step the peak yaw rate is
  lower (about 104 to 68–74°/s at the closest corner), the steps with a rear wheel airborne are longer at the 0.1 and 0.2 m corners (0–1 to 8–12,
  56–58 to 91–99) and shorter in the corner chain (72 to 49, 55 to 26), the least up_y 0.98 to 0.99 either way.

## 2. The traction curve under the project's setting (part D, `diagnostics/tables.md`)

On an endless incline, the baked Jackal with the reference yard's payload, the template's surface:

- **Wheels held still: about 1.0 to 1.25 times μ.** μ 0.1 holds on 4° (tan 0.070) and slides on 6° (0.105); μ 0.2 holds on 8°, creeps (under 5 mm/s) on
  10° and 12° and slides on 14°; μ 0.3 creeps to 18° and slides on 20°; μ 0.05 slides from 4°. Under patch friction μ 0.1 held to 12° (r1).
- **Wheels spinning against the surface: up to about 1.45 times μ.** μ 0.1 climbs 6° at the commanded speed and slides back on 8° (the motion needs
  0.133); μ 0.2 climbs 12° at speed, 14° at 0.38 m/s and slides back on 16° (0.286); μ 0.3 climbs 18° at speed and 20° at 0.34 m/s. This residual is
  what improved patch friction does not remove; its cause is not established (r1 measured the same on a single-point sphere wheel).
- **The follower on the D10b-style ramp:** μ 0.1 climbs and holds on 6°, climbs 8° at 0.12 m/s (arrives 17.0 s) then slides back, stalls on 10° to 16°;
  μ 0.2 climbs and holds on 10°, climbs 15° at 0.17 m/s (arrives 14.1 s), stalls on 20°.
- **The runtime switch decides, not the asset:** parts B and C force each mode; their forced patch-friction incline rows equal r1's to the last digit, and
  the follower rows agree except where a slipping robot's end state varies between launches (12° and 16° at 0.1; arrival unchanged).

## 3. The validation rows against apartment r3 and yard r3 (`comparison.md`, `comparison.json`)

Both sides' episode checks were recomputed with this checkout's verifier (they equal r3's recorded checks where compared). Per seed: hard failures,
arrival, the longest stall (`H.dyn_stuck`'s reading), the Jackal's in-place turns.

| Row | Patch friction (r3) | Improved patch friction (DEC-47) | Change |
|---|---|---|---|
| apt `ref` | clean 3/3, arrival 7.0 / 7.6 / 8.4 s | clean 3/3, 7.1 / 7.6 / 7.1 s | none |
| apt `var-cart_parks` (D6's control) | clean 3/3, 11.5 / 13.0 / 11.6 s | clean 3/3, 12.1 / 12.3 / 12.8 s | none |
| apt `var-store_route` (D4's control) | clean 3/3, 18.9 / 16.2 / 15.4 s | clean 3/3, 14.8 / 16.4 / 19.4 s | none (arrival varies ±4 s by seed) |
| apt `apt-d10a-seeded` | detected 3/3 (`H.dyn_tipover`) | detected 3/3 (`H.dyn_tipover`) | none |
| apt `apt-d10a-control` | clean 3/3, 7.1 / 7.6 / 8.2 s | clean 3/3, 7.1 / 7.7 / 8.2 s | none |
| apt `apt-d10b-seeded` | detected 3/3: `H.dyn_stuck` (seeds 11, 22: stalled 12.0 and 11.3 s, then arrived), `H.dyn_arrival` (33) | detected 3/3 by `H.dyn_arrival` (it never arrives; longest stall 0.2 to 2.5 s) | the detecting gate is arrival now |
| apt `var-ramp15` (D10b's control) | clean 3/3, 7.0 / 7.5 / 8.3 s | clean 3/3, 7.1 / 7.6 / 7.1 s (the repeat; the first launch failed for the editor) | none |
| yard `ref` | clean 3/3, 24.9 s | clean 3/3, 24.9 s | none |
| yard `yard-rr6-seeded` | **not detected** (0/3; arrives 23.5 s) | **detected 3/3** by `H.dyn_arrival` (also OB-MOVE and OB-PROX: it never reaches the cart's path) | **RR6's premise is met** |
| yard `var-ramp10` (RR6's control) | clean 3/3, 23.0 / 22.2 / 23.0 s | clean 3/3, 23.1 / 23.0 / 23.1 s | none |
| yard `yard-d10b-seeded` | detected 3/3 (`H.dyn_arrival`) | detected 3/3 (`H.dyn_arrival`, now also OB-MOVE, OB-PROX) | none in the verdict |
| yard `var-ramp15` | clean 3/3, 23.0 to 23.1 s | clean 3/3, 23.1 to 23.2 s | none |

**No clean control flipped, and no new tip-over:** every control's least up_y stays 0.93 to 0.99 (D10a's control 0.94 either way). `H.dyn_stuck`'s
longest still period on the apartment's clean runs grows from at most 0.16 s to at most 1.02 s (the yard's stays 0.4 to 1.0 s), far from its 3 s limit.

**In-place turns** (telemetry: planar speed under 0.08 m/s, yaw rate over 15°/s): the apartment's turns run at 30 to 58°/s under patch friction and at 36
to 55°/s now, more uniform (the low-rate stickiness is gone); the yard's at 43 to 55°/s either way (and one 18°/s turn in a stalled D10b run). Only D4's control (`var-store_route`) turns in place
with a wheel on the living-room threshold: seed 11 at 57.8°/s (rear wheels airborne 0.04 s) under patch friction, at 35.8°/s (0.14 s) now; seed 22's
threshold turn under patch friction (53.6°/s) does not happen now.

## 4. The threshold flip (S3-B25): not fixed by DEC-47

`var-cart_parks` at **fixture revision 2** (`ffdee27`; the cart parked at (4.7, 2.2), its carve settling while the Jackal is on the threshold), which
flipped on 3 of 3 seeds in apartment r2, **flips on 3 of 3 seeds under both settings** (`H.dyn_tipover`, least up_y −1.0; `checks/apt_rev2_cart_parks/`).
In all six episodes the roll starts at t = 3.2 to 3.3 s with the chassis at x = 3.11 to 3.18 m, just past the threshold's line (x = 3.0): the front
wheels grounded, the rear wheels on the 3 cm step and off the ground (grounded `1100`), the Jackal still moving at about 0.7 m/s and turning at up to
73 to 88°/s (the yaw-rate limit is 86°/s). It is a sharp turn on the move, not a turn in place. Under improved patch friction the roll takes longer
(0.5 to 1.4 s from the first tilt to upside down, against 0.4 to 0.6 s) but completes. The operator's G1a options for S3-B25 (HANDOFF §6 item 13(b): a
follower rule, a lower threshold, or a documented limitation) are unchanged by DEC-47.

## 5. Records

- `diagnostics/`: `jackal_traction.json` (A to D), `jackal_rotation.json`, `jackal_doorway_turn.json`, `tables.md` (made by `diagnostics_tables.py`),
  the follower traces, `summary.json`, `playmode.xml`.
- `jackal-drive-tests-f5f12a6/` (the failing friction test) and `standing-suite-3fcf5e5/` (the passing standing suite): `summary.json`, the NUnit XML,
  `jackal_drive.json`.
- `comparison.md` and `comparison.json` (made by `analyse.py`), and `checks/<row>/<patch|improved>/seed_<n>.json`: both sides' episode checks.
- The full run directories stay in the run worktrees (`var/unity-v2/ipf-apt`, `ipf-yard`, `rev2-cart_parks`, `ipf-diag-L1`, `ipf-jackal-drive-L1`,
  `final-suite-apt`). One launch failed for the editor and was repeated unchanged: apartment `var-ramp15` at 06:46 (seed 22's PlayMode launch,
  "Internal build system error ... Cannot access a closed pipe."), kept as `ipf-apt/var-ramp15.editor-flake-first-attempt`.

**Not covered:** one launch per configuration; the other rows of both families (apartment r4 and yard r4 run after the merge, in another lane); dynamic
props were exercised only where these scenes have them; DEC-39's τ is re-measured at burn-in.
