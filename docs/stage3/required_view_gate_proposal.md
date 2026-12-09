# The required-view gate: a rule and label set, calibrated on existing masks (proposal for operator item 5)

**Status: ADOPTED as DEC-57** (26 Oct 2026, the operator chose "Adopt, no fix"): RV-1 and RV-2 as below, the nine labels unchanged,
no template fix. The gate is enforced: the `ENFORCE_REQUIRED_VIEWS` switch is gone, `H.required_views`'s registry entry carries the
thresholds (share 0.25; `min_region_px` 200, `chase_min_robot_px` 1000, `chase_min_frames` 2) and `capture_frames` reads them from it.
The validation rows (CAL5 and the yard CAL4 run) and an offline re-check of every stored capture since r1 are in
[`artifacts/dec57-confirm-r1/`](../../artifacts/dec57-confirm-r1/) and
[`artifacts/required-view-calibration-r2/`](../../artifacts/required-view-calibration-r2/). The text below is the proposal as signed
(written 23 Oct).

**Originally:** a PROPOSAL for item 5 of `docs/stage3/operator_decisions_2026-10-23.md` (on `mgr/stage3-2026-10-23c`; G1c, Fri 20
Nov 2026), which "the manager drafts" for your sign-off. Lane B (an AI agent) wrote it on 23 Oct 2026 at the manager's
request, offline, from `main` at `d54566c`. No Unity job and no model call was made: every number comes from label masks
already on disk.

**Where it starts.** It builds on the S3-B30 lane's design note,
[`capture_label_masks.md`](capture_label_masks.md) §3, which proposed the region rule on one seed of three references. It
keeps that rule's shape, checks it on every mask that exists, and sets the thresholds from the evidence.

**What stays unchanged until you sign.** The code is in, behind a switch that is off: `ENFORCE_REQUIRED_VIEWS = False` in
`src/scenelab/verify_v2/capture_frames.py`. While it is off, `H.required_views` passes every capture, as it does today.

## 1. The rule

**Label set: the nine classes as implemented, unchanged** (`RULE["canonical"]["mask_labels"]`;
[`capture_label_masks.md`](capture_label_masks.md) §2).

| Value | Label |
|---|---|
| 0 | `none` |
| 1 | `robot` |
| 2 | `floor` |
| 3 | `wall` |
| 4 | `feature` |
| 5 | `mover` |
| 6 | `prop` |
| 7 | `object` |
| 8 | `other` |

Three of the plan's 12 values stay spare. The masks are per class, with no instance ids, so a per-entity rule (the GoalSpec's
required entities, or every OB subject, visible) is not possible with them. Section 5 sets out what one would cost.

**Views: every camera in the GoalSpec's `required_views`.** Today every fixture requires three views:
- the apartment: `room_fixed`, `doorway_fixed` and `chase`;
- the yard: `yard_fixed`, `gate_fixed` and `chase`.

**RV-1, a fixed camera** (static, read at t = 0 like the other static hard gates):
- The camera's aimed-at region is the start or goal region whose centre is nearer the point where the optical axis meets the
  floor. It comes from the GoalSpec and the logged matrices, never from the candidate.
- That region must project to at least **200 px** of the t = 0 canonical frame.
- At least **0.25** of those pixels must show floor or an occupant (`floor`, `feature`, `robot`, `mover`, `prop`).

**How occlusion counts.** A wall (`wall`) or a static object (`object`) in front of the region hides it, as does nothing
drawn (`none`). This is 05 §12.1's "a candidate whose walls occlude a required view fails the required-view mask gate by
design". The robot need not be in a fixed view, because a correct route may leave it.

**RV-2, the chase rig:** the robot shows at least **1,000 px** in at least **2 of the 3** canonical frames (t = 0, 10 and
20 s).
- The rig follows the robot, so its own region measures the rig, not the scene.
- The robot is what the rig exists to show.
- One frame may lose it to a tall static object between the rig and the robot.

**A missing frame or mask fails its view.** If the floor plane is behind the camera, the camera has no aimed-at region and
the view fails (§3 (d)).

**The rejected rule.** "The robot is visible in every required view at t = 0" fails every apartment and yard capture in the
evidence below:
- the robot shows 0 px at t = 0 in `doorway_fixed` on 118 of 118 apartment frames;
- and in `yard_fixed` on 57 of 57 yard frames.

## 2. Calibration (offline, existing masks only)

**What was read.** 256 captures with label masks, 2,304 canonical frames, by
[`scripts/required_view_calibration.py`](../../scripts/required_view_calibration.py). The rows are in
[`artifacts/required-view-calibration-r1/`](../../artifacts/required-view-calibration-r1/). The script reads each mask, pairs it
with its GoalSpec, and applies the implemented `required_views_verdict`, so the table below is the code's own verdict.

| Source | Captures |
|---|---|
| Apartment r3 (`apt-val-r3`, perturbed seeds 11, 22, 33) | 69 |
| Apartment r4 (`apt-val-r4`, the DEC-47 template), read at 12:00 on 23 Oct while r4 runs | 49 |
| Yard r2 | 30 |
| Yard r3 | 27 |
| The two burn-in smokes (`/data/scenelab-evidence/stage3-burnin-smoke*-2026-10-23`) and lane A's dev replays (`var/stage3-dev`): real model-built candidates and their replays | 81 |

**Excluded.** Six yard r3 captures are left out: `var-gate.rev1-fence-at-z10.5` and `yard-rr1-seeded.rev1-…`, set-aside
fixture revisions with no current plan entry (`unpaired.txt`). r4's yard rows had not started at 12:00.

**The rule's verdict, by role:**

| Family, role | Pass | Fail |
|---|---|---|
| Apartment: reference, variant references, controls | 48 | 0 |
| Apartment: seeded | 58 | **12** |
| Yard: reference, variant references, controls | 30 | 0 |
| Yard: seeded | 27 | 0 |
| Candidates' first jobs | 29 | **5** |
| Candidates' replays | 47 | 0 |

**Every failure is a required view walled off:**
- **The 12 seeded fails** are CAL1 and D15 in both rounds, 3 seeds each. Both narrow `door_living` to 0.40 m, and
  `doorway_fixed`'s goal region is then hidden entirely: seen 0.000, wall 1.000. That is exactly the occlusion the gate
  exists for.
- **The 5 candidate fails** are model-built apartments whose doorway view is walled off (seen 0.000). Three have a 0.40 m
  kitchen door.
- **All 5 already fail other hard gates** (`H.dyn_blocked_at_start`, `H.dyn_arrival`, and in three of them OB-PROX), so in
  this evidence the gate adds a correct failure and changes no DVC verdict.

**Distributions and margins.** Clean is the reference, variant-reference and control roles. The rule's thresholds are in bold.

| View | Clean minimum | Lowest failing | Threshold and margin |
|---|---|---|---|
| `doorway_fixed`, seen share at t = 0 | 0.500, on every clean apartment run (the jamb, §3 (a)) | 0.000 (CAL1, D15, 5 candidates) | **0.25**, halfway: 0.25 each side |
| `room_fixed`, seen share at t = 0 | 1.000 | none | 0.25: margin 0.75 |
| `yard_fixed`, seen share at t = 0 | 0.882 (`var-gate` and RR1, whose gate fence is a static `object` in the goal region) | none | 0.25: margin 0.63 |
| `gate_fixed`, seen share at t = 0 | 1.000 | none | 0.25: margin 0.75 |
| Aimed-at region's pixels, every fixed view at t = 0 | 1,254 (`gate_fixed`'s start region at about 12 m) | none | **200**: 6.3× below |
| Chase: second-largest robot count of the three frames, all 256 captures | 3,117 (`var-store_route` r3: hidden at t = 0, seen at 10 and 20 s) | none | **1,000**: 3.1× below |

Two notes on the thresholds:
- The chase floor is 5× the 200 px pixel floor of DM1a. The lowest robot count in any chase frame that shows the robot is
  3,117 px.
- The S3-B30 note's 0.5 for the seen share would leave the clean `doorway_fixed` exactly at its threshold, with no margin.
  0.25 keeps a margin both ways until the jamb is fixed (§3 (a)).

**What the evidence lacks.**
- **No seeded defect targets a view on purpose.** CAL1 and D15 narrow a door for other gates, and fail this one only because
  the door also frames the view.
- **I recommend a seeded view defect for the validation matrix at G1c.** An object cannot do it: every fixed camera looks
  along the route, so an object that hides a region also stands on the route. The prepared fixture is **CAL5**, which lowers
  `door_living`'s head from 2.1 m to 1.0 m, one field. The camera's rays cross the doorway at 1.2–1.3 m, and the Jackal's
  NavMesh agent is 0.3 m tall, so the view is walled off and the route is not. Its clean control is the reference. It is on
  `ws-b/item5-template-fixes` (`docs/stage3/item5_template_fixes.md` §4), and it is a new Unity run, so it is not run here.
- **The yard has no failing case.**

## 3. The known problems

**(a) `doorway_fixed` half blocked by a jamb.** Every clean apartment run reads exactly 0.500: the camera stands at the
start region's edge nearest the goal and looks at the goal centre through `door_living`, whose jamb fills half the region.
- **Not a camera-rule fix.** 05 §12.1 forbids poses from candidate geometry, and in Track G the door is the candidate's.
- **The cause, from geometry.** The camera stands on z = 1.5 and looks at the goal centre on z = 1.5. Its sight line runs exactly
  along `door_living`'s lower jamb (the door spans z 1.5–2.5, centred on the route at z = 2.0).
- **No fix needed (decided with the manager, 23 Oct).** It costs margin, not validity: RV-1 is static and deterministic, and
  0.5 passes its 0.25 threshold. What matters is RV-1 on the GoalSpecs the tasks run with, and Track R's are bound
  deterministically (operator item 16: the OB-ROBOT start region a 0.5 m half-size box round the clean spawn, the goal region a
  0.25 m box round the clean goal).
- **Prediction on all of them** (`scripts/doorway_view_check.py`, on `ws-b/item5-template-fixes`):
  - on the 11 bound apartment Track R GoalSpecs (R01, R03, R09, R11, R12, R14, R15, R16, dev-D3, dev-D6, dev-D10b) and every
    reference variant: `doorway_fixed` 0.512 (1.000 on R11 and the store routes), `room_fixed` 1.000, and the held-out camera
    0.512 or 1.000;
  - every task clears 0.4.
- **Withdrawn:** a goal-region shift first prepared for this. The binding would overwrite it, and an off-centre goal region
  would change what OB-ROBOT asks.
- **If margin is wanted later:** item 1's 1.2 m doorway alone gives 0.939.
- **No exemption is needed.** The 0.25 threshold passes the half-blocked view and fails the walled one; it stays at 0.25
  while the jamb stands.

**(b) The Jackal's fenders: NOT a defect (corrected 23 Oct).** This draft first said the fenders still render as slanted
plates, citing the yard r2 reference (seed 22, `gate_fixed` at 20 s, a low side view). That was wrong. The slant is the real
fender geometry, rendered correctly:
- **The mesh's own shape.** Clearpath's `jackal-fender.stl` (`jackal_description`, the admitted copy under
  `/data/scenelab-assets/admitted/clearpath-jackal/`) is a band 0.097–0.15 m high, x 0–0.255 m, y ±0.215 m in the ROS frame.
  Its area-weighted face normals are (0, 0, ±1) for the flat top and bottom, and (±0.7, 0, ±0.7): 45° faces at the band's
  ends, sloping down. The rear fender is the same mesh yawed by π. Those 45° ends are what the side view shows.
- **The prefab matches the URDF.** `scripts/unity_v2_jackal_visual_fix.py --check` reports 0 mismatches. The import defect
  that HANDOFF §6 item 13(d) describes (quarter-turns on the fender visuals that belong to no URDF visual) was fixed by
  `0d29c713` on 22 Oct and merged in #113.
- **The cited run already had the fix.** Yard r2 and apartment r3 ran at `7cc47dc`, which contains it. The A01 assets are
  byte-identical from `7cc47dc` to `d54566c`.

No template change is needed, and nothing in the gate depends on it.

**(c) The chase rig at about 75° pitch** (operator option (a), placed from the GoalSpec, about 3.4 m up). Measured: 73.1–74.8° over 552 chase frames.
The rig sees over the walls, and in every clean capture it shows the robot in at least two frames.
- **Two consequences:**
  - In the store-route variant (D4's control) and D4 itself, a static object hides the robot from above at the spawn
    (0 px at t = 0; 3,117–7,634 px at 10 and 20 s). This is why RV-2 asks for 2 of 3 frames, not t = 0.
  - The rig's own 2 × 2 m square is often half furniture or wall at 10 and 20 s (seen share down to 0.26), so RV-2 does not
    gate on it.
- **No template change is proposed.**

**(d) A bug fixed with this proposal.** In CAL3 (spawn interpenetration) the Jackal is ejected through the floor and the chase
rig follows it: the eye is at y = −15.8 m at t = 0 and −591 m at 10 s. `_aim_point` returned a "hit" behind such a camera.
- It now returns none when the floor plane is behind the camera, and a test covers it.
- The only effect today is on report-only output: `view_regions` gives that frame no region instead of a 0 px one.

## 4. `H.exposure_window` (CAL4) under the rule

**It becomes computable.**
- **The statistic:** the median linear luminance (05 §11.3) of the EXR over the aimed-at region's `floor` and `feature`
  pixels, at each canonical time.
- **Why not floor only:** in five apartment runs (`var-ramp15`, `var-ramp20`, D10a and its control, D10b) `doorway_fixed`'s
  visible half is the ramp, a `feature`, so a floor-only statistic has no pixels in any of their 18 frames (2 rounds × 3 seeds
  × 3 times).

**Calibration on the same captures.** EV is log2 of the frame's statistic over the controls' median for the same family,
view and time. "Controls" here means every validation run except CAL4: the clean roles and the exposure-neutral seeded
defects.

| Family | Controls' spread | CAL4 (+3.5 EV fixture) |
|---|---|---|
| Apartment, all three views × three times | −1.88 to +2.04 EV (widest: `room_fixed` at 20 s, `doorway_fixed` at 10 s) | +3.27 to +3.51 EV |
| Yard, all three views × three times | −1.74 to +1.19 EV | no CAL4 fixture |

**Proposed window: ±2.6 EV around each family × view × time median** of the clean references and Track R controls. In the
apartment it separates CAL4 with at least 0.67 EV to spare and keeps every control inside with at least 0.56 EV to spare.

**What it then needs:**
1. Your choice of window: the statistic, the medians per family × view × time, and k = 2.6.
2. **A yard CAL4 fixture and run** for G2b. The yard's controls sit inside ±2.6 EV with 0.86 EV to spare, but nothing
   seeded fails there, so the yard gate stays soft until it exists. That is a new Unity run.
3. r4's numbers, as for every other row. Re-run the script when r4 lands (§6).
4. An implementation. Nothing in the code computes the window yet: `required_views_verdict` reports the statistic per fixed
   view (`surface_median_luminance`), and the gate stays soft as the registry has it.

## 5. Per-entity visibility, if you want it

"The GoalSpec's required entities or OB subjects are visible" needs an instance-level mask. The cheapest form fits in the 12
values:
- **The change:** a tenth label, `subject`, drawn for the GoalSpec's OB subjects. It is a template change in
  `EpisodeCapture.LabelClass` and the profile's `mask_labels`, so `rule_sha256` changes.
- **Its calibration:** new Unity runs on the references and controls.

**Not recommended for this freeze.** OB-MOVE and OB-PROX are already checked from telemetry and traces, and OB-SHADOW by
DM1a. A subject hidden in a canonical frame is not a validity failure in itself.

## 6. Code (implemented, off)

**`src/scenelab/verify_v2/capture_frames.py`:**

| Name | What |
|---|---|
| `RequiredViewRule` | The thresholds, defaulting to this proposal's |
| `REQUIRED_VIEW_RULE_V1` | The default rule |
| `required_views_verdict(capture, goal, rule)` | Per view: the measures, pass or fail, and a reason |
| `required_views_ok(capture, goal)` | `H.required_views`'s value: True while `ENFORCE_REQUIRED_VIEWS` is off |
| `_region_measures` | The region measure, now shared with `view_regions` |
| `_aim_point` | Fixed as in §3 (d) |

**The rest:**
- **`runs_v2/unity_exec.py`** passes `required_views_ok(...)` where it passed `True`, so nothing changes while the switch is
  off.
- **Tests** in `tests/verify_v2/test_capture_frames.py`:
  - the switch is off;
  - a walled view fails and a seen one passes;
  - the jamb's half view passes at 0.25 and fails at 0.6;
  - a missing frame fails;
  - the chase 2-of-3 rule;
  - the camera below the floor.

**To enforce after your sign-off:**
1. Set `ENFORCE_REQUIRED_VIEWS = True`.
2. Leave the registry as it is: `H.required_views` is already a hard static gate, and the blame map routes it to `VIEWS`.
3. Note the rule in the Prereg-1 frozen items (the capture profile and the registry hash).

**To re-run the calibration** when r4 lands (about 1 min):

```bash
R=~/Dev/projects/SceneLab-runs
uv run --frozen python scripts/required_view_calibration.py --fixtures $R/reval-run --out artifacts/required-view-calibration-r2 \
  $R/reval-run/var/unity-v2/apt-val-r4 $R/reval-run/var/unity-v2/yard-val-r4
```

## 7. What is yours to decide (item 5, G1c)

1. **The rule:** RV-1 (region at least 200 px, seen share at least 0.25 at t = 0) and RV-2 (robot at least 1,000 px in 2 of 3
   chase frames).
2. **The label set:** keep the nine classes, with no per-entity label (§5).
3. **The doorway jamb:** no template fix; every bound task clears 0.4 (§3 (a)).
4. **The Jackal's fender visuals:** none needed (§3 (b), corrected).
5. **The exposure window:** the floor-and-feature statistic and ±2.6 EV per family × view × time. Hard in the apartment if
   r4 confirms it; soft in the yard until a yard CAL4 exists (§4).
6. **A seeded view defect** for the validation matrix: CAL5, prepared (§2), plus the yard CAL4 run (§4). Both are on
   `ws-b/item5-template-fixes`, with the run plan that verifies them after r4 and the flip runs.
