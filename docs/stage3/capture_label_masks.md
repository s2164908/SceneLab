# Canonical label masks and the required-view rule (S3-B30 design note, for the operator at G1c)

Written 22 Oct 2026 by the S3-B30 lane (an AI agent). Status: **proposal**. **Superseded in part (23 Oct):** the rule's thresholds, calibrated on every
existing mask, and its implementation behind a switch are in [`required_view_gate_proposal.md`](required_view_gate_proposal.md)
(operator item 5). The label set below is implemented and
measured. The `H.required_views` and `H.exposure_window` rules are design judgment for you to decide when the capture
profile is reviewed (G1c, HANDOFF §6 item 13 (d)). Until you decide, `H.required_views` is not measured (the verifier
passes it as before) and `H.exposure_window` stays soft. The measurements in §4 are reported only, never gated.

## 1. What the plan fixes and what it leaves open

05 §12.1 says each canonical frame is a triplet: a PNG, a linear EXR written with ZIP compression, and a label mask of
at most 12 labels. It names a "required-view mask gate" ("a candidate whose walls occlude a required view fails the
required-view mask gate by design"). 05 §11.3 computes `H.exposure_window` from "the median linear luminance of the EXR
inside each required-view region". The plan does not say:

- which labels the mask has;
- what a "required-view region" is;
- what makes a required view pass.

The obvious rule, "the robot is visible in each required view at t = 0", fails at once on the reference apartment.
`doorway_fixed` stands at the start region's edge and faces the goal, so the robot at its spawn is behind it.

## 2. The label set (implemented)

The values are in the capture profile (`RULE["canonical"]["mask_labels"]`, hashed into `rule_sha256`). Unity reads them
from `in/capture_profile.json` and lists them in `frames.json`. The class of each renderer comes from the builder's own
markers (`EpisodeCapture.LabelClass`), not from names:

| Value | Label | What it covers |
|---|---|---|
| 0 | `none` | nothing drawn (sky, background) |
| 1 | `robot` | every renderer under a robot entity |
| 2 | `floor` | the shell's walkable surfaces: room floors, the yard's ground slab and its tiles (shell, Support layer) |
| 3 | `wall` | the shell's walls (shell, Shell layer) |
| 4 | `feature` | thresholds, curbs, ramps (`/shell/features`) |
| 5 | `mover` | spec objects and motif members whose physics role is `kinematic_mover` (doors, carts, pedestrians) |
| 6 | `prop` | physics role `dynamic_prop` |
| 7 | `object` | physics role `static` (furniture, vehicles, plants, street furniture) |
| 8 | `other` | anything else; a built scene should have none (the EditMode test `CaptureLabelTests` fails if a drawn renderer is `other`) |

Nine labels, three spare under the plan's 12. A finer split is possible without a new mechanism: obligation subjects,
or the goal and start regions as floor sub-labels. I left it out. Region membership is computed exactly from
geometry (§3), and per-entity masks would need instance ids rather than classes.

**How Unity draws it.** Each canonical frame gets two extra unlit renders of the same view. Every renderer's materials
are swapped for an unlit colour carrying three bits of its label value, one bit per channel, so only exact 0 and 1
cross the colour path. Fog and shadows are off. The depth test leaves each pixel to the first surface the camera sees.
The two passes give six bits, which is enough for 12 labels. The costs and approximations:

- **Cost:** 18 extra renders per episode.
- **Foliage:** alpha-clipped foliage is labelled by its whole quads.
- **Shadows-only renderers:** a shadows-only renderer draws nothing, as in the beauty frame. The D17 ghost is one.
- **Format:** the mask is an 8-bit grayscale PNG (`_mask.png`) with the same orientation as the frame's PNG.

**The EXR and the PNG.** One HDR beauty render gives both. The EXR is the linear radiance times 2^EV, where EV is the
spec's `/lighting/exposure/fixed_ev`; the builder had deferred applying it at capture to S3-B30. The EXR is half
float, ZIP-compressed. The PNG is the same pixels clamped and sRGB-encoded, so the PNG and the EXR always agree. Before
this change the PNG came from a separate LDR render without the exposure. URP's HDR buffer is the pipeline asset's
32-bit one (R11G11B10, about 1.6% relative precision), which is enough for EV windows.

## 3. The required-view proposal

**The aimed-at region of a view.** Each camera's region is a floor rectangle, given by the GoalSpec and the logged
matrices, never by the candidate:

- **A fixed camera:** the start or goal region whose centre is nearer the point where its optical axis meets the floor.
  The profile aims `doorway_fixed`, `room_fixed` and `yard_fixed` at the goal region, and `gate_fixed` at the start
  region.
- **The chase rig:** the 2 x 2 m square around its aim point, 1 m ahead of the robot.

The region is projected into each canonical frame. Within it, these are counted:

- `seen_share`: the share of its pixels that the mask shows as floor or an occupant (`floor`, `feature`, `robot`,
  `mover`, `prop`);
- `wall_share`: the share hidden by `wall`.

Also recorded: the robot's pixel count in the whole frame, and the EXR's median luminance over the region's floor
pixels.

**Proposed `H.required_views` rule** (design judgment; thresholds to set at burn-in from the clean references and Track
R controls, like a control band):

- **Every fixed required view, at t = 0:** the aimed-at region projects to at least 200 pixels of the frame (DM1a's
  pixel floor) and its `seen_share` is at least 0.5. This is a static gate, read at t = 0 like the other static gates.
  It tests what 05 says the gate is for, walls or furniture hiding the requested view, and does not depend on where
  the robot happens to be.
- **The chase rig, if required:** the robot shows at least 200 pixels in at least two of the three canonical frames.
  The rig moves with the robot, so its t = 0 view is the profile's placement at the spawn, not the candidate's scene.

**Reported, not gated:** each view's robot pixels at the three canonical times, and its `wall_share`. They are useful
to the critic and to the profile's review, but a fixed-camera rule on the robot would punish a correct scene whose route
leaves a view.

**Proposed region for `H.exposure_window`.** The same aimed-at region's floor pixels, at each canonical time. The
window is per family and per view, as 05 §11.3 proposes. CAL4 (+3.5 EV) and its control set k at G2a and G2b.

**Rejected alternatives:**

- "Robot visible at t = 0 in every required view": `doorway_fixed` faces away from the spawn.
- "Robot visible at every canonical time": a route may leave a fixed view on purpose.
- "Share of the frame that is wall": it penalises a camera that legitimately frames a corridor.

## 4. Measured on the references (r1, 22 Oct; `artifacts/s3b30-capture-rest-r1/`)

Seed 11 (the other seeds give the same). Region px is the aimed-at region's pixels in the frame; `seen_share` and
`wall_share` are at t = 0; robot px is the robot's pixels at t = 0, 10 and 20 s.

| Scene | View | Region | Region px | seen_share | wall_share | robot px |
|---|---|---|---|---|---|---|
| reference yard (Jackal) | yard_fixed | goal | 6,421 | 1.0 | 0 | 0 / 1 / 899 |
| reference yard | gate_fixed | start | 1,254 | 1.0 | 0 | 308 / 866 / 9,486 |
| reference yard | chase | 2 x 2 m | 52,122 | 1.0 | 0 | 5,244 / 5,733 / 4,897 |
| canonical yard (A02) | yard_fixed | goal | 3,231 | 1.0 | 0 | 0 / 3,307 / 3,192 |
| canonical yard | gate_fixed | start | 642 | 1.0 | 0 | 1,965 / 0 / 0 |
| canonical yard | chase | 2 x 2 m | 51,590 | 0.997 | 0 | 28,453 / 28,399 / 28,275 |
| reference apartment (Jackal) | room_fixed | goal | 652,146 | 1.0 | 0 | 0 / 118,491 / 117,375 |
| reference apartment | doorway_fixed | goal | 5,984 | 0.5 | 0.5 | 0 / 1,257 / 1,255 |
| reference apartment | chase | 2 x 2 m | 51,559 | 0.076 | 0.924 | 0 / 5,282 / 5,331 |

What the table says:

- **The obvious rule fails:** "robot visible in every required view at t = 0" fails in 4 of the 9 views, all on
  correct scenes.
- **The proposed rule** passes both yards. In the reference apartment, `room_fixed` passes, `doorway_fixed` passes
  exactly at the threshold (the jamb hides half of its region: a placement fix is better than a lower threshold), and
  the chase rig's robot shows in two of three frames, so it passes.
- **After r3 to r5** (the corrected `room_fixed`, the Jackal's fixed visuals; reference apartment, seed 11):
  - `room_fixed`'s region is 66,111 px, all seen;
  - `doorway_fixed` is unchanged (0.5);
  - the chase rig is the operator's high, steep rig (r5; the evidence README has its frames).
- **A pixel floor of 2,000 (my first draft) would fail the clean yards:** `gate_fixed`'s start region is only 642 and
  1,254 pixels at about 12 m.
- **Exposure:** the floor medians of the region (`floor_median_luminance` in the evidence) vary by view and time
  between 0.02 and 0.51. The t = 0 medians of the first-rendered camera (`yard_fixed`, `room_fixed`) were too dark in
  r1 (0.039 and 0.022) because the session's first render came out untextured. The capture now renders each camera
  once before its first kept shot, and r2 reads 0.240 and 0.131.

## 5. What is yours to decide (G1c)

1. **The label set (§2):** keep the nine classes, or add obligation-subject or region sub-labels.
2. **The rule (§3):** the aimed-at region definition and the rule's two thresholds, or another rule. Then
   `H.required_views` is measured and gated: the verifier's `required_views_ok` comes from `view_regions` instead of
   `True`.
3. **The exposure region:** the same region for `H.exposure_window`, with k calibrated on CAL4.
4. **The profile's own defects, found in the frames:**
   - `doorway_fixed` is half-blocked by a jamb in the reference apartment (`seen_share` exactly 0.5);
   - the chase rig stands outside the hall wall at the spawn (92% of its region is wall at t = 0);
   - stream B in the reference yard sees the Jackal only from t = 11 s.

   These are placement-rule questions for the same review. **Decided (operator, 22 Oct): chase rig (a), high and
   steep, GoalSpec-only; §12.1 kept** (`docs/unity_io_contract_v2.md` §15). The manager approved `room_fixed`'s
   corrected aim as a rule-bug fix.
