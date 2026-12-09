# Track G prompt draft: E2's constant check and E1's hazard and feasibility review (23 Oct 2026)

Lane C, an AI agent, did both checks of 07 S3-B39 on RA's draft (`ra/track-g-prompts-draft` at 7e321da). It did so as
the checker, who may read the defect library, the fixtures and the gate registry; RA saw none of them. The draft is
`docs/stage3/tasks/track_g_prompts_draft.md` and `track_g_template_records.json` (40 Track G prompts and 6 dev
prompts). The system it was checked against is main at d54566c (PR #120, DEC-47 included).

**This file names defect classes, defect values and gate thresholds. It is for the manager and the operator, never
for RA.** The manager relays the fixes to RA without these details.

## In plain terms

- **The prompt texts are clean.** None carries a number, a unit, a defect description, an asset-source, tutorial or
  template name, an id, or internal vocabulary. RA's firewall held.
- **The record numbers are clean except one.** That one is the close-pass limit: "the route passes within 0.5 m of
  two objects" (05 §8.2). Since DEC-46 raised the Jackal's navigation radius to 0.455 m, the NavMesh keeps the
  robot's centre at least 0.43 m from any baked object, and OB-PROX measures from that centre. A clean task
  therefore has a 7 cm band to hit, twice per prompt; for the humanoid's placeholder radius it is 7.5 cm. That makes
  every clean Track G task borderline on a hard obligation. The fix is a choice for the operator (F1).
- **Every prompt stages hazards that a motion-time obligation measures:** a crossing mover (OB-MOVE) and a close pass
  (OB-PROX), plus ramps, curbs and shadows where present. Coverage passes.
- **Feasibility has three real problems:**
  - the close-pass band (F1);
  - **ramps "between levels" cannot be built**, because both shells are a single floor and a ramp is a free-standing
    wedge. This affects 13 prompts, outdoor ones included, not just the 5 indoor ones RA listed (F2);
  - **doors and gates timed "just as it arrives"**, which invite a stop of 3 s or more, and that fails the hard
    `H.dyn_stuck` (F3).
- **Two smaller items:** the 30 s arrival deadline constrains the long outdoor Jackal routes (F4), and two dev prompts
  stage a held-out class's situation (F5).
- **RA's six open points all have technical answers** (table below). Only points 3 and 5 leave the operator a real
  choice.
- **RA's super-block pairing fits** 06 §7 and the order builder. It needs one field and about ten lines of code, and
  it makes the balanced-prefix rule exact for shadow at every design size.

## How it was checked

- **`scripts/check_track_g_constants.py`** (new, rerunnable on any revision): `uv run --frozen python
  scripts/check_track_g_constants.py --json OUT`. Its output on 7e321da: 46 records, 152 constants, 0 failures, 258
  record-number findings, all reviewed below.
  - **Prompt text:** digits and unit words; asset-source, kit, tutorial and template names (Kenney, the four kits,
    Starter Assets, Asset Store, Poly Haven, Quaternius, Synty, Mixamo, Sketchfab, ambientCG, Unity, URP,
    UnityProjectV2, the family ids); internal vocabulary and codes (GoalSpec, obligation, fixture, defect, NavMesh,
    carving, friction, threshold, payload, DM*, OB-*, D-numbers); catalogue and record ids; and every defect library
    description verbatim, the held-out D11 and D12 first (06 L4).
  - **Record numbers:** every numeric leaf against the leakage gate's per-family constants (`lgate_v2.all_constants`:
    the defect library and fixture values, the test-profile thresholds and parameters, the obligation tolerances,
    visual gate v2) plus each robot's NavMesh clearance (radius less the voxel). The comparison is unit for unit,
    flagged at equality or within 10 %.
  - **Catalogue:** every asset exists, and each mover's physics role is compared with the asset's default.
  - **Mechanical feasibility lists:** the close-pass band, ramps whose wording implies levels, door-only movers, cars
    as movers, payload with curb or ramp, outdoor spot lights, and dev prompts with a curb crossing or a planter on
    the route.
- **The rest was read against the code as built:**
  - `verify_v2/obligations.py` (how OB-MOVE and OB-PROX measure);
  - `verify_v2/verifier.py` (DM3 stuck and arrival);
  - `verify_v2/registry.py`;
  - `contracts/v2/scene.py` (shells, features, movers, lights);
  - `UnityProjectV2/.../FeatureMeshes.cs` (what a ramp is);
  - both catalogues and reference scenes;
  - `runs_v2/campaign.build_order` and 06 §7.

## Record-number findings (258, all reviewed)

| Hits | Record value | Constant it meets | Same quantity? | Verdict |
|---|---|---|---|---|
| 46 | `route_proximity.max_distance_m` 0.5 m | `H.dyn_blocked_at_start.radius_jackal_m` 0.455 m (within 10 %), and the clearance 0.43 m it implies | **Yes:** both are distances from the robot's centre to an object | **F1** |
| 72 × 2 + 44 | 72 `near` relations at 1.0 m ("beside", "next to") | D15 and CAL1 control door width 1.00 m; the dev-d15 fixture's door width | No: a placement distance against an opening width | Fine. The leakage gate never scans GoalSpec numbers, and nothing here borders a gate |
| 3 × 3 | three lamp heights of 1.1 m | the same door widths (within 10 %) | No: a lamp height against a door width | Fine |
| 4 | sun elevations 42°, 46°, 48° and one azimuth of 45° | `H.dyn_tipover` 45° | No: a sun angle against robot tilt | Fine |
| 2 | sun elevation 2° (G-YH-04) and one azimuth of 2° | `OB_LIGHT_ANGLE_TOL_DEG` 2° | No: a pose against a pose tolerance | Fine. A 2° sun leaves the OB-LIGHT check unchanged |

No light height, sun angle or other relation distance meets a defect value or a gate threshold. No record states a
payload, curb height, ramp slope, door width or wheel parameter.

## Findings

Each finding gives the prompt ids, what is wrong, and the fix proposed: a change for RA, or a choice for the operator.

### F1: the close-pass limit leaves a 7 cm band (all 46 prompts): operator choice, then one value

**What OB-PROX measures.** It takes the distance from each named object's footprint to the robot's executed path,
which is the path of its centre, and needs at least two of them within `max_distance_m` (`obligations.ob_prox`).

**What the NavMesh allows.** The baked NavMesh keeps that centre at least radius − voxel from every baked object:
0.455 − 0.025 = **0.43 m** for the Jackal (DEC-46), and 0.425 m for the humanoid's placeholder r_h of 0.45 m.

**The result.** A clean pass must thread a band 0.07 m wide (Jackal) or 0.075 m wide (humanoid), next to each of two
objects. A "squeeze between X and Y" needs the gap between their footprints in [0.86, 1.00] m for the Jackal. Nothing
in the GoalSpec places the objects that precisely, so the agents must find a 7 cm window: the clean task is
borderline on a hard obligation in every prompt.

**Why it shrank.** 05 §8.2's 0.5 m predates DEC-46. With the old 0.36 m radius the band was 0.165 m. If G1b fixes
r_h at 0.525 m or more, the humanoid's band closes entirely.

**Fix (operator).** Keep the wording ("squeezes past", "close by") and change the number in one place, 05 §8.2 and
RA's convention table:
- **Recommended:** a per-robot limit of **clearance + 0.25 m**: 0.68 m for the Jackal, and r_h − 0.025 + 0.25 m for
  the humanoid (0.675 m at the placeholder).
- **Alternative:** a single **0.75 m** for both robots, as long as r_h stays at 0.5 m or below.

Either way, the records keep their subjects and only `max_distance_m` changes. RA needs no defect detail: "the
close-pass distance is set by E1".

**Decided: DEC-58 (the operator, 26 Oct 2026) took the recommended limit.** The relation convention table's
`CLOSE_PASS_M` is the clearance + 0.25 m: 0.68 m for the Jackal and 0.675 m for the humanoid, whose value follows r_h at
G1b. `scripts/check_track_g_constants.py` now sets `CLOSE_PASS_LIMIT_M` from that table (lane A, at the manager's
request).

**Re-run on 26 Oct** (`track_g_template_records.json` as on `main`, 46 records, 160 constants):
- 0 failures and 121 record-number findings for review, the same as before;
- the OB-PROX window is **0.25 m for every record and both robots**, where the limit was unset before;
- no constant lies within 10 % of 0.68 or 0.675 m;
- the records keep "set by E1".

### F2: ramps "between levels" cannot be built (13 prompts): operator choice, then RA rewords

**As built:**
- Both shells are a single floor. `RoomShellSpec` has rooms with a polygon and a height, and no floor level;
  `YardShellSpec` is "a flat tile grid with owned curbs and ramps".
- A ramp is a free-standing wedge rising from 0 to depth × tan(slope), with a vertical back face
  (`FeatureMeshes.Ramp`).
- A curb is a box strip on the same floor.
- So "down the short ramp into the sunken lounge", "up the ramp onto the raised terrace" or "into the lower yard"
  describes a scene that cannot be built. A robot that drives up the wedge and on would leave it over a drop.

**Affected** (the script's `ramp_implies_levels`): G-AJ-03, G-AJ-07, G-AJ-09, G-AH-05, G-AH-08, DEV-AJ-2 (RA's point
4) and also the yard prompts G-YJ-02, G-YJ-04, G-YJ-06, G-YJ-07, G-YH-05, G-YH-08 and DEV-YH-2. G-YJ-09 ("up the ramp
at the corner") reads as a crossing and is fine.

**Options (operator):**
- **(a) Recommended, a hump.** A ramp is crossed as a wedge, two opposed ramps or a ramp followed by level floor,
  with no change of level. RA rewords to "over a short ramp" and drops "sunken", "raised", "lower" and "landing". The
  OB-PROX ramp crossing stays measurable (the path crosses the ramp's footprint). The prompts keep their curb-or-ramp
  flags.
- **(b) Level floors**, with the ramps dropped. Five apartment prompts lose their flag; the yard Jackal prompts that
  have only a ramp (G-YJ-02, G-YJ-06) then need a curb instead to keep "a curb or ramp in every outdoor Jackal
  prompt".
- **(c) Build floor levels** in both shells: a contract field, the builder and the NavMesh bake, before G1c. That is
  engineering work outside S3-B39, and I don't recommend it for W4.

**Related, harmless.** "Down the curb … up the far curb" is likewise a crossing of a curb strip on one level (the yard
reference's curb is a 0.3 m deep box). The wording is acceptable: a curb strip is still a step to climb.

### F3: doors and gates timed "just as it arrives" invite a stop of 3 s or more: RA changes the wording

**The rule.** `H.dyn_stuck` (DM3, hard) fails any run of 3 s or more below 0.05 m/s outside the goal radius
(`verifier._stuck`). A closed door or gate carves the NavMesh, so a robot that reaches it before it opens stops; if
the wait reaches 3 s, the clean task fails a hard gate.

**Affected:**
- G-AJ-01 (the study door "just as the robot arrives");
- G-AJ-07, G-AJ-10 and DEV-AJ-2 (a door the robot starts behind, opening "as the robot leaves" or "as the robot sets
  off");
- G-AH-01, G-AH-02 and G-AH-10 (a door opening "in front of it" or "as it approaches");
- G-AH-09 (the door "just as it arrives");
- G-YJ-07 and G-YJ-10 (a sliding gate opening "as it climbs the ramp" or "in front of the robot");
- G-YH-06 and G-YH-09 (gates "as it approaches").

G-YH-08's gate "rolls open across its route" gives no timing; it is fine if E1 opens it early.

**Fix (RA):** word the opening ahead of the robot, for example "the study door swings open ahead of it as it crosses
the living room", so that E1 and the agents time the keyframes with margin.

**Fix (E1):** keep every mover's crossing from stopping the robot for 3 s, and keep doors open early.

Closing doors ("swings shut behind it": G-AJ-04, G-AJ-10, G-AH-08) are fine.

### F4: the 30 s arrival deadline and the long outdoor Jackal routes: a note for E1 (no change)

**The constraints.**
- `H.dyn_arrival` (hard) needs the goal within 30 s, and the episode is 30 s.
- The Jackal is capped at 1.0 m/s (`SPEED_CAP_OF_PREFAB`; the references run it at 0.7 and 0.8) and stops to rotate
  at turns.
- The humanoid's controller walks at up to 1.2 m/s.
- The yard reference is 16 × 24 m; the apartment reference is 8 × 6 m.

**Why it matters.** Multi-segment outdoor Jackal routes (G-YJ-01, G-YJ-04, G-YJ-05, G-YJ-07, G-YJ-08, G-YJ-10 and
DEV-YJ-1: curb, crossing, curb, plus a car crossing) need a laid-out route of at most about 20 m to arrive with margin.
That is feasible, but it is E1's layout constraint when compiling the GoalSpec's start and goal regions. No prompt
needs to change. Indoor routes are within budget.

### F5: two dev prompts stage a held-out class's situation: operator choice

06 §8.4 and L4: burn-in "never" uses D11 or D12. Neither dev prompt names a held-out defect, and the scan finds no
description of one. But two stage the held-out situations:
- **DEV-YJ-1:** the Jackal crosses two curbs. D12a is curb height against the wheel limit.
- **DEV-YJ-1 and DEV-YH-2:** a planter box named as a close pass on the route. D11 is an unbaked planter near a
  turn.

The heights and nav roles are template standard and correct, so this is not leakage by the gate's definition. Still,
burn-in would tune behaviour on exactly these situations, and it is "never reported".

**Options (operator):**
- **(a) Recommended:** RA replaces the curb crossing in DEV-YJ-1 with a ramp, and the planter close pass in both
  prompts with another object (a bench, a bollard). This needs no defect detail: "use a ramp and a different object
  in the dev prompts".
- **(b) Accept as is.** Track G prompts may stage curbs and planters (05 requires curbs in the yard), and the held-out
  discipline is about the defects, not the situations.

## RA's six open points (05-based questions), answered against the code

| RA point | Technical answer | Decision left |
|---|---|---|
| 2. Can scripted cars be kinematic movers when the catalogue default is `static`? | **Yes.** `ObjectSpec` allows any asset to take `physics.role: kinematic_mover` with `scripted_path` motion. The only rule is that motion requires that role; no catalogue rule ties the role to the asset. The mover should also take `nav.role: obstacle_carving`, as carts and gates do, and E1's compile sets both. Cars are 1.6 to 1.8 m wide and 3.1 to 3.9 m long, so their crossing must not stop the robot for 3 s (F3). | None |
| 3. Are outdoor floodlights in the yard catalogue? | **They don't need to be.** Lights are not catalogue objects: a floodlight is a `LightSpec` of type `spot` with a pose (`attach_to: world`), valid in either family (up to the spec's light limit). The four prompts (G-YJ-06, G-YJ-10, G-YH-04, G-YH-09) compile as written. | None |
| 4. Does the apartment support indoor ramps between floor levels? | **No, and neither does the yard** (F2). | Operator: F2 (a), (b) or (c) |
| 1. Do doors as the only crossing mover meet OB-MOVE? | **Yes.** OB-MOVE takes any object with motion kind other than `none` (a hinge counts) whose swept footprint comes within the robot's corridor half-width of the executed path at some time. A door leaf on the route's doorway does that as the robot passes. G-AJ-10 and G-AH-09 compile as written, though G-AH-09's "just as it arrives" falls under F3. | None (F3 wording) |
| 5. Do the payload-with-curb or payload-with-ramp pairings risk the leakage audit? | **Not as built.** The leakage gate scans role prompts, schemas and catalogues, not task prompts or GoalSpecs, and its held-out check (L4) looks for D11 and D12, whereas a payload on a ramp is D10a and D10b, both dev-seen. The prompts state no mass, height or slope. Caveat for E1: when OB-ROBOT fixes a payload, its CoM height must not take D10a's values (defect 0.60 m, control 0.15 m) or anything within 10 % of them. Choose one below the control's (for example 0.10 m), never between the two: a higher CoM moves the clean task toward tipping on the ramp. | None for RA; a value rule for E1 |
| 7. The numbers RA chose without the registry | **Checked** (table above). All are clear except the close-pass 0.5 m (F1). Lamp heights, sun angles and relation distances border no gate or defect value. | Operator: F1 |

**RA's other review points:**
- **Lamp-only scenes (RA 6).** These are fine. No hard gate reads luminance; the exposure window is soft and
  promotable, and if it is ever promoted, the night scenes need a check against its window.
- **The relation on the robot (RA 8),** `near(jackal, fridge_01)` in G-AJ-05. It is harmless: it restates the start
  region and is measured at t = 0. Deleting it costs nothing.

## RA's super-block pairing (draft point 9): it fits, with one field and a stated rule

**Today (06 §7, `campaign.build_order`).**
- Each family × robot stratum's 10 prompts are shuffled with seed 20261004.
- Super-block k takes the k-th prompt of each stratum.
- S-plus keeps 10 super-blocks, S-full, S-mid and S-lean 8, and S-min 6.
- Shadow balance in a prefix is then left to chance: the first 8 of a stratum hold 3, 4 or 5 shadow prompts. 05 §8.2
  asks for 4 of 8 at S-full.

**RA's proposal.** Pair k (one shadow prompt, one not) goes into super-blocks 2k − 1 and 2k in random order, with the
pairs themselves in random order. It is still a seeded random order; only the draw is restricted.

**What it gives.** Every prefix of an even number of super-blocks holds exactly half shadow prompts per stratum:
5 of 10 at S-plus, 4 of 8 at S-full, S-mid and S-lean, and 3 of 6 at S-min. The size ladder only uses even prefixes
(10, 8, 6), so 05 §8.2's balance holds at every design size by construction.

**What it changes:**
- **Code.** `CampaignTask` gains `balance_pair: int | None` (from RA's records), and `build_order` shuffles the pairs,
  then the two prompts within each pair, instead of shuffling the stratum. That is about ten lines and a test. The
  order file stays a single seeded draw, and its hash is frozen in Prereg-1 as before.
- **The balanced-prefix rule for a truncated campaign.** 06 §7 reads: "a truncated campaign is analysed on the longest
  prefix of complete super-blocks". With pairs, an odd prefix is off by one shadow prompt per stratum. Either state
  "rounded down to an even number of super-blocks" (it drops at most one super-block, 4 blocks, at analysis), or
  accept the ±1. **I recommend the even rounding**, stated in Prereg-1, so the shadow moderator is never confounded
  with truncation.
- **What it doesn't balance.** RA's other bins (objects 8–13 against 14–20, movers 1 against 2 or more, the chase
  camera) are not pair-balanced, so a dropped pair can move them by one. They are moderators, not design balance,
  which 05 §8.3 accepts.

**Decision for the operator:** adopt the pairing (recommended) and the even-prefix rule. If adopted, lane C makes the
`build_order` change on request.

## What RA receives (no defect detail), if the operator adopts the recommendations

1. **The close-pass distance** is E1's to set; keep the wording and leave `max_distance_m` to the convention table
   (F1).
2. **Ramps:** replace "sunken", "raised", "lower", "landing" and "into/onto the … level" wording with crossings
   ("over a short ramp", "up and over the ramp"). The prompts listed under F2 (F2).
3. **Doors and gates:** word openings as happening ahead of the robot, not "just as it arrives" or "in front of it".
   The prompts listed under F3 (F3).
4. **Dev prompts:** in DEV-YJ-1 use a ramp instead of the two curbs, and in DEV-YJ-1 and DEV-YH-2 replace the
   planter box on the route with another object (F5, if the operator picks option (a)).
5. **Optional:** delete the relation on the robot in G-AJ-05.

After RA's revision, rerun the script and the draft's own self-check, then E1 compiles.
