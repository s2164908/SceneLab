# The relation convention table (operator bundle item 19; proposed 23 Oct 2026, ADOPTED 26 Oct as DEC-58)

**Adopted as derived (DEC-58, the operator, 26 Oct 2026).** The table is the one relation convention, and wordings it
does not support are refused. The close pass is the NavMesh clearance + 0.25 m: 0.68 m for the Jackal and 0.675 m for
the humanoid. The humanoid's value follows r_h when the navigation radius is fixed at G1b. This supersedes 05 §8.2's
0.5 m close pass. Track G compiles 46 of 46 with the table. The record of the proposal follows, as it was put to the
operator.
**Adopted (DEC-58, 26 Oct 2026):** the operator accepted the table as derived, with unsupported wordings refused and
the close-pass distance (0.68 m Jackal, 0.675 m humanoid, the humanoid's following r_h at G1b). It is the one
relation convention; the goal compiler applies it (`contracts/v2/relation_conventions.py`, `STATUS` ADOPTED). The text
below is the proposal as the operator approved it.

**For the operator, with item 19's close-pass distance.** This is a proposal. Nothing uses the table until the operator
approves it.
- **Who wrote it:** lane A (an AI agent, as E1) drafted it at the manager's request.
- **The code:** a constant, `contracts/v2/relation_conventions.py`, marked PROPOSED, and unused (a test keeps it so).
- **Wiring:** after approval the audit lane wires it into the goal compiler.
- **The checks:** `scripts/relation_conventions_check.py` (offline: no model, no Unity, no compile) writes
  `artifacts/relation-conventions-r1/report.json`.

## Why

- **Relations were lost.** Compiling RA's 46 Track G prompts lost 83 % of their relations (the audit lane, 23 Oct).
- **The cause.** The GoalSpec contract requires `max_distance_m` on `near` and `max_angle_deg` on `facing`. The prompts
  state no number, and the compiler must not invent one.
- **The manager's choice:** a system table that gives each everyday wording one bound, by a written rule. RA's own
  numbers would make the relations diff non-independent, so they serve only as a check afterwards.

## The rules

Each bound comes from what `H.goal_relations` measures (`verify_v2/relations.py`) and from the catalogue's object sizes.

- **`near` measures the gap,** the smallest planar distance between two footprints, so object sizes are already
  taken out.
  - **Adjacent wordings** ("beside", "next to", "in front of", "around"…): *no floor-standing object fits between
    them.* The bound is the narrowest side of the family's narrowest floor-standing object.
  - **Near wordings** ("near", "close to"…): *no typical floor-standing object fits between.* The bound is the median
    of the narrowest sides of the family's floor-standing objects, buildings and vehicles aside.
  - **Two vehicles side by side:** *no vehicle fits between.* The bound is the narrowest vehicle's width.
  - **Two vehicles nose to tail:** the bound is the shortest vehicle's length.
  - *Floor-standing* means an asset that blocks the NavMesh (`obstacle_static`) and is not a mover.
- **`facing` measures the angle** between a's forward axis and the direction to b's centre. The rule: *b's centre
  lies in a's forward octant* of the 8-point compass, so 22.5°.
- **`on` and `between`** take no bound. The gate's own rules decide them: support within 0.01 m; the segment test.
- **`clear_path`** takes the robot's own NavMesh clearance (radius less one voxel).
- **A robot as a subject.** A relation is measured at t = 0, so it can only place the robot's spawn. The robot cannot
  stand closer to an obstacle than its NavMesh clearance less its nearer half-extent. The largest such gap, over both
  robots and any heading, is 0.275 m (the humanoid facing it). Rounded up, a robot subject takes at least 0.30 m.
  Where the robot goes or stops is OB-ROBOT's goal region, never a relation.
- **Resolution and leakage.**
  - A distance is rounded down to the 0.05 m grid that `clear_path` already uses. Rounding down keeps "nothing fits
    between" true.
  - A bound within 10 % of a defect library or fixture value of the same unit steps down one cell until it is not.
    The list is lane C's `check_track_g_constants.py`.
  - A hit on a gate parameter is reported for review, not moved.

## The table

Each wording maps to one bound per family; the compiler knows the task's family.

| Class | Wordings | Kind | Apartment | Yard | Derivation |
|---|---|---|---|---|---|
| support | on, on top (of), stands / sits / rests / lies on, resting on, on it, stack of, stacked, one on the other, pile of, piled, in a planter, in each; **with / carries** when one subject is a tabletop prop smaller than the other | `on` | none | none | the gate's support rule |
| between | between | `between` | none | none | the gate's segment rule |
| facing | faces, face, facing, turned towards / toward, looks / looking at, pointing at | `facing` | 22.5° | 22.5° | forward octant |
| adjacent | beside, next to, by, at the side of, against, up against, pulled up to, at each end of, at the end of, at its (foot), side by side, alongside, along, line the sides of, on one side of, on the other, on either side of, flanked by, under, below, above, in front of, behind, around; **with / carries** otherwise | `near` | **0.30 m** | **0.20 m** | floor lamp's 0.304 m; bollard's 0.20 m |
| near | near, close to, nearby, together, just past, outside | `near` | **0.50 m** | **0.85 m** | medians 0.605 and 0.858 m (the apartment's 0.60 is D10a's defect value, so it steps to 0.50) |
| vehicles side by side | parked side by side / alongside / next to / beside (two vehicles) | `near` | none | **1.55 m** | hatchback's width, 1.56 m |
| vehicles nose to tail | nose to tail, bumper to bumper (two vehicles) | `near` | none | **3.05 m** | sedan's length, 3.06 m |
| robot subject | any `near` wording with a robot subject (its spawn) | `near` | ≥ 0.30 m | ≥ 0.30 m | NavMesh floor 0.275 m, rounded up |
| clear path | clear path, clear way, kept clear, room to pass | `clear_path` | Jackal 0.43 m, humanoid 0.425 m | same | the robot's clearance |
| **close pass** (item 19, OB-PROX) | the route passes close to an object | OB-PROX `max_distance_m` | Jackal **0.68 m**, humanoid **0.675 m** | same | clearance + 0.25 m |

**Wordings that never compile to a relation.** The compiler refuses these. It never invents a relation for them.

| Wording | Why |
|---|---|
| in a row, a row of, parked in a row, line(s) the | A row is alignment and spacing, the scene's choice (a Row motif). `H.goal_relations` measures neither. |
| pair of | A count, not a placement. |
| opposite | Two `facing` relations when both face each other; otherwise a placement the gate cannot read. |
| across | Spanning, not a gap. |
| stopping next to, stops by | Where the robot stops is OB-ROBOT's goal region. |
| past | The route passing an object is OB-PROX. |
| near the window, by the wall, along one wall, in the corner | A window, wall or corner is not a relation subject (`goal.RELATION_SUBJECTS`). |

A vehicle class applies only when both subjects are vehicles; otherwise "parked next to the curb" is adjacent.

## Checks

**1. Derivation.** `derive()` recomputes every bound from the catalogues, the registry and the constants. The test holds
the table equal to it, so a catalogue change fails a test rather than drifting.

**2. Feasibility against the NavMesh clearance** (Jackal 0.43 m, humanoid 0.425 m):
- **Robot subjects:** the yard's adjacent bound, 0.20 m, is below the robot floor (0.275 m). A robot subject therefore
  takes 0.30 m in both families. No other bound is below it.
- **Passing between:** an adjacent or near pair leaves no Jackal passage between the two objects (0.86 m). The one
  exception is the yard's near bound, 0.85 m, which equals the humanoid's passage of 0.85 m. A humanoid could just pass
  between two "near" yard objects at the limit.
- **The close-pass window:** the robot can come no closer than its clearance, and must come within the close pass:
  0.43–0.68 m for the Jackal and 0.425–0.675 m for the humanoid.

**3. Leakage** (lane C's constants, unit for unit, within 10 %):
- **Gate parameters:**
  - The adjacent and robot-subject 0.30 m equals the Jackal's NavMesh agent *height* (0.3 m), a vertical quantity.
  - The apartment's near 0.50 m lies within 10 % of the Jackal's NavMesh radius, 0.455 m.
  - Neither is a defect value, and neither puts a clean task at a gate's edge. Both are for review.
- **One defect value was avoided:** the apartment's near median, 0.60 m, is D10a's defect payload height, so it stepped
  down to 0.50 m.
- **`clear_path` and D15:** 0.43 m and 0.425 m are the clearances themselves, and lie within 10 % of D15 and CAL1's
  defect door width of 0.4 m. A door width is a passage, while the clearance is the robot's half-width: D15 blocks the
  robot because 0.4 < 2 × 0.43. No prompt uses a clear path, and the compiler should emit one only on explicit wording.
- **For comparison, RA's "beside" 1.0 m** equals D15 and CAL1's *control* door width, 1.0 m. Lane C's checker flags it
  too.

**4. Clean reference scenes**, measured statically from the spec and catalogue:
- **Their own relations all hold.** The apartment reference and its seven variants have mug on table and television on
  cabinet. The dev canonical apartment also has its `near(chair_01, table_01)`, with a gap of 0.025 m against its
  1.0 m, and it passes the table's 0.30 m too.
- **Arrangements in the hand-built references that a wording describes** (lane A's reading; the references were not
  built against these relations):
  - **Apartment, every adjacency holds:**
    - coffee table in front of the sofa, 0.10 m;
    - armchair beside the coffee table, 0.22 m;
    - chairs around the kitchen table, 0.25 m;
    - lamp beside the shelves, 0.05 m;
    - the cabinet run, 0 m.
  - **Apartment, `on` and `facing`:** both `on` relations hold. The armchair faces the television at 0° and the sofa
    the coffee table at 9.7°. **The sofa is 47.9° off the television,** so "the sofa faces the television" would fail
    in that layout.
  - **Yard:** crates side by side at 0.14 m and a bollard beside the house at 0.15 m hold. **The SUV is 0.24 m from the
    house**, which fails the yard's 0.20 m.
  - **Yard rows:** the bollards stand 1.30 m apart and the cones 0.43 m. As `near` with the yard's 0.85 m, the bollard
    row would fail, which is the evidence for refusing rows rather than bounding them.

**5. Recovery (dry, no compile): 153 of RA's 173 relations, 88.4 %**, against about 17 % that survived the compile.
- **`on`:** 39 of 39.
- **`facing`:** 8 of 8.
- **`between`:** 4 of 4.
- **`near`:** 102 of 122.
  - Refused by the table, 14: rows 8 (in a row, parked in a row, line the), pairs 4, "across" 1, "by the wall" 1.
  - No wording, 6: "stop sign and a traffic cone mark the crossing", "gate in the fence" twice, "construction barrier
    and a cone", "two logs laid out as seats", "planter box, a stop sign". A listing places nothing.

**RA's numbers, as a check only.** The table is tighter than RA's:
- adjacent: RA 1.0–1.5 m (apartment) and 1.0–3.0 m (yard), against 0.30 and 0.20 m;
- yard near: RA 1.0–2.0 m, against 0.85 m;
- vehicles: RA 3.0 and 5.0 m, against 1.55 and 3.05 m;
- facing: RA 25°, against 22.5°.

The hand-built references side with the table: every naturally adjacent apartment pair is at most 0.25 m apart.

**6. Inventory.**
- **Use:** 60 of the table's 83 wordings, refused ones included, occur in RA's 46 prompts or the 16 prevalence prompts
  (`report.json`'s `inventory`).
- **The prevalence prompts** use on, with, along, by, around, beside, next to, against, outside, under, carries,
  stacked, between, behind and at the end of. They also use refused wordings: across, along one wall, by the wall, in
  the corner, opposite and "stopping next to" (a goal).

## For the operator (item 19)

1. **The rules and table as derived** (recommended). The compiler maps a wording to its class and bound. A wording that
   is not in the table, or is refused, compiles to no relation; nothing is invented. That is the audit note's option
   (a), with the system's table, not RA's.
2. **Alternative: one adjacent bound for both families, 0.30 m.**
   - *For:* simpler; it needs no robot exception; and the yard reference's SUV–house (0.24 m) passes.
   - *Against:* a 0.20 m bollard then fits between two "adjacent" yard objects.
3. **Rows: refused** (recommended), or `near` with the near bound. The yard reference's bollard row would fail the
   latter.
4. **The humanoid's close pass.** Checklist §4 (DEC-48) says 0.65 m. The registry's clearance gives 0.425 + 0.25 =
   **0.675 m**; the Jackal's 0.43 + 0.25 = 0.68 m agrees. Which holds?
5. **Not in this proposal:** the compile itself. RB's review of the relations reads the compiled GoalSpecs as usual.
