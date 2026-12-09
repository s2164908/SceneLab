# Study 2 design proposals: D4, D1 and D6 (lane A, 23 Oct 2026)

**Status: PROPOSED.** These are for the manager to settle or send to the operator. The decision codes are the Prereg-2
readiness snapshot's (`docs/stage3/prereg2_readiness_2026-10-23.md` §4).

Every number below comes from the Study 2 dev runs (`artifacts/study2-dry-runs-r1/`, r1 to r5). It is recomputed by
`scripts/study2_design_check.py` into `artifacts/study2-design-r1/report.json`. This is development data and is never
reported.

| | Decision | Recommendation |
|---|---|---|
| **D4** | OC1's operational rule | A failure of one of M1's gates is a **cross-group conflict when the bodies it names (its parties) are owned by two or more roles**. Ownership is read through the organisation's RoleWriteMap, with zone or object resolution (`blame.route`). The gate's registry kind decides static or dynamic. M1's shadow test needs **no inspector extension**: DM1a names its caster, and DM1b's occluder comes from the sun-projected footprints `verify_v2/shadows.py` already draws. Q2-H1 is also reported without shadow failures (§1.6) |
| **D1** | Construction output budget | **640k output tokens per run in every organisation**, with input staying at 2M. The rule: the smallest multiple of 160k at or above 1.25 × the costliest organisation's conservative full run. Confirm it with one N = 30 dev run of Hi and of Hy before the Study 2 tag. Worst case is US$0.57 a run, **about US$31 for Study 2's 55 runs** (US$23 at today's 320k) |
| **D6** | Hi-obj's owners | **Five owners (03's N = 5), one per object.** The reason is that every decomposition has six agents. N counts the instance's `objects` entries, and Hi-obj refuses an instance that does not give exactly five owners. The dev seed's six owners came from the dev seed (6 objects), not from the design |

## 1. D4: OC1's operational rule

OC1 is "cross-group conflicts, static vs dynamic" (04 §7). It is Study 2's single primary estimate, through Q2-H1:
OC1-dynamic, Hi vs Hy at N = 30, instance by instance, with a directional sentence only if every instance agrees in
sign. The design note's M1 (`research/notes/gap_org_structures.md` §4) names four conflicts:

- (a) penetration over 0.01 m at t = 0;
- (b) robot–prop contact;
- (c) a blocked route;
- (d) a shadow failure whose `Physics.Linecast` occluder belongs to another group.

The note says attribution "needs an inspector extension". The rule below makes each part operational on the
records the verifier already writes.

### 1.1 Which failures count

A failing result (`passed` false) of the gates below counts. It must also be hard: DM1a and DM1b are soft until
promoted (05 §9.6), and count only once promoted. The kind is the registry's (`verify_v2/registry.py`):

| M1 | Gate | Kind | Parties (the bodies the failure names) | Where the parties come from |
|---|---|---|---|---|
| (a) | `H.static_penetration` | static | The deepest overlapping pair | Not in the gate result. Recomputed as `precheck.deepest_overlap(spec, catalogue, spawns)` from the stored spec and episode inputs (Python, deterministic). When the pre-roll's measured depth exceeds the box overlap, the pair is unknown: **unattributed** |
| (b) | `H.dyn_robot_penetration` (DM2a) | dynamic | The robot and the body it touched | Recorded: the telemetry's `worst_pair_id` (`"ownerId\|otherId"`, spec entity ids), already in `subject_ids` |
| (b) | `H.dyn_limb_penetration` (DM2b) | dynamic | As DM2a | Humanoid only; not in Study 2 (Jackal) |
| (b′) | `H.dyn_prop_displacement` | dynamic | The displaced prop and its pusher | The prop is recorded. The pusher is recomputed from the trace: the moving body (the robot, or an object with motion) nearest the prop's footprint over [t_first − 1 s, t_first], within 0.10 m. If there is none, **unattributed**. **Not in M1's list; proposed**, because DM2a sees only the robot's own contacts, and a mover pushing a prop shows only here |
| (c) | `H.dyn_blocked_at_start` | dynamic (measured at t = 0) | The robot and the nearest body, or the robot and the narrow openings | Recorded: `subject_ids` [robot, nearest object], or the openings' pointer hints when the path is incomplete |
| (c) | `H.dyn_stuck` | dynamic | The robot and its blocker | The robot is recorded. The blocker is recomputed from the trace: the body (object, motif member, shell feature or wall) nearest the robot's footprint at the last trace sample at or before t_first, within 0.10 m. If there is none, **unattributed** |
| (d) | `H.dyn_shadow_presence` (DM1a) | dynamic, soft until promoted | The caster whose shadow is missing, and the light (the sun, 05 §11.1) | Recorded: DM1a's failing casters are the gate's `subject_ids` |
| (d) | `H.dyn_shadow_ghost` (DM1b) | dynamic, soft until promoted | The occluder that casts the ghost, and the light | Recomputed (§1.4) |

**Left out, with the reason:**

- `H.dyn_arrival`: a consequence with one party. A blocked route shows in `stuck` or `blocked_at_start`.
- M1's "longer than 1.25 × the empty-room path": no gate computes it, and it would need a second NavMesh bake of an
  emptied scene, a worker extension. The DM3 gates are what DVC uses.
- `H.support` and `H.goal_relations`: two-body static checks that M1 does not list. They can be added as an option.
- The obligations: an unmet scenario requirement, not a conflict between bodies. OB-SHADOW's failure is DM1a's,
  counted once.
- `H.dyn_tipover`, `H.dyn_light_pose`: one party each.
- The build and evidence gates.

**Thresholds are design judgments,** frozen with the rule: the 0.10 m nearness and the 1 s window.

### 1.2 Attribution: two groups through the RoleWriteMap and the zones

Each party maps to one pointer, the state that places it. **Its owner is the role `blame.route` sends that pointer
to** under the organisation's `RoleWriteMap`. This is the router every organisation already uses for findings
(03 §8.5). Zone-scoped classes resolve through `objects[k].zone_id` → `zones[z].owner_role`, and object-scoped
classes through Hi-obj's partition.

| Party | Pointer | Owner (Fn / Hi / Hi-obj / Hy) |
|---|---|---|
| Object k, static failure; or dynamic when k does not move | `/objects/k/transform` | placement / zone owner of k / owner of k / zone owner of k |
| Object k that moves, dynamic failure | `/objects/k/motion` | motion / zone owner / owner of k / zone owner |
| A motif member | `/motifs/m/params` | layout / supervisor / supervisor / composition |
| The robot (body) | `/robots/r/waypoints` | motion / robot owner / supervisor / robot owner |
| A caster's shadow (DM1a, DM1b): object k, or the robot | `/objects/k/render/cast_shadows`, `/robots/r/render` | lighting / zone owner of k (robot: robot owner) / owner of k (robot: supervisor) / lighting service |
| The light | `/lighting/sun`, `/lighting/lights/l` | lighting / lights owner / supervisor / lighting service |
| A shell feature, opening or room | `/shell/features/f`, … | layout / supervisor / supervisor / composition |

**The rule:** a counted failure is a **cross-group conflict when its parties' owners are two or more distinct roles.**

- A party no role writes (template-owned, or unknown) has no owner and adds no group.
- **SC has one group, so its OC1 is "n/a", not 0.** Table 2 shows SC's eligible-failure rate instead (§1.5).
- Hy−inv has Hy's write map, so it attributes as Hy.
- **Ownership is read in the executed candidate's own spec**, i.e. its zones as built. Owners wrote under those
  zones: a root's owners draft from the plan's zones, a child's from its parent's. In `hi-r3` the Supervisor replaced
  the seed's three zones with four (`zn_core`, `zn_east`, `zn_north`, `zn_west_back`), the last two both
  `zone_owner_3`, and attribution follows them. 03 §7.4 says Study 2's membership "comes from each prompt's frozen
  reference partition", but the write check does not hold the Supervisor to it. That is a separate question for the
  Study 2 lane (§1.7).

### 1.3 Static and dynamic

The gate's registry kind decides: `static` and `obligation_t0` count as static, `dynamic` and `obligation_dynamic` as
dynamic. One rule, with no gate reclassified by hand.

- `H.dyn_blocked_at_start` is dynamic in the registry, although it is measured on the t = 0 NavMesh path. Moving it
  to static would be a deliberate exception; I would keep the registry's kind.

### 1.4 M1's shadow occluder without an inspector extension

- **DM1a (a missing shadow):** DM1a measures each required caster over its own sun-projected core footprint, so the
  caster is the "occluder" by construction and is already the gate's subject. Nothing new is needed.
- **DM1b (a ghost shadow):** the occluder is unknown. A ghost pixel is shadowed support outside every footprint of
  the bodies whose `cast_shadows` is on (plus the walls). For that pixel, `Physics.Linecast` toward the sun returns
  the first collider on the ray. **Projected onto the floor, that is the body whose sun-projected footprint contains
  the pixel.** `shadows.py` already draws these footprints with the sample's camera matrices.
  - The proposal: draw the footprints of the bodies left out of the set too, i.e. those with `cast_shadows` off. The
    occluder of a ghost sample is the body whose footprint covers most of its ghost pixels. If none covers them,
    the ghost is **unattributed**.
  - This is Python on the stored capture, with DM1a's approximations (boxes, not meshes; the floor plane y = 0). It
    needs no Unity change.
- **The minimal extension, if the manager prefers measured occluders:** `EpisodeCapture.cs` logs, per ghost sample, a
  `Physics.Linecast` toward the sun from a grid of ghost pixels' floor points, with the hit collider's
  `SceneEntity.entityId`. That is a capture change, and the worker would have to be re-validated. I don't recommend
  it before the tag.

### 1.5 Counts, rates and Q2-H1

- **Denominator:** a run's executed candidates with a built gate report (in-loop executions at the nominal seed;
  replays are left out). Unbuilt candidates have no gates and are counted apart.
- **Per candidate:** the number of cross-group conflicts, at most one per gate. A gate reports its first or worst
  failure, so counts are lower bounds and say so.
- **OC1-static (run):** the share of executed candidates with at least one static cross-group conflict.
  **OC1-dynamic** is the same for dynamic. Each is reported with its counts.
- **Q2-H1:** for each N = 30 instance, d = OC1-dynamic(Hi) − OC1-dynamic(Hy). There are 9 instances at S-full and
  S-plus, 3 at S-mid and S-lean, 2 at S-min, and every one is shown. **The directional sentence needs every d to share
  one sign; a d of 0 has no sign, so one tie blocks it** (a design judgment).
- **Also reported, so a difference can be read as failures or as attribution:**
  - the eligible-failure rate in any grouping (the same gates, cross-group or not);
  - the unattributed count;
  - unpromoted shadow failures, as their own line.

### 1.6 Worked examples on the dev runs

**The dev runs have no conflicts.** All 16 runs (r1 to r5) have 55 executed candidates, all built:

- Not one counted gate failed.
- DM1a and DM1b were not evaluated on any candidate (`passed` null): there was no capture before `sc-r5`, and in
  `sc-r5` the Jackal was unmeasured.
- So OC1-static = OC1-dynamic = 0 in every run (SC: n/a).
- The seed is a valid scene, so this shows the rule has nothing to count, not that the organisations avoid conflicts.

The examples below therefore **construct the failures and attribute them through each organisation's real ownership:
the selected spec of its latest run** (`sc-r5`, `fn-r4`, `hi-r3`, `hi-obj-r3`, `hy-r3`, `hy-inv-r3`).

- In five organisations the zones are the seed's: `z_hall` holds `cart_01` (mover) and `shelf_01`; `z_kitchen`
  holds `chair_01`, `mug_01` and `table_01`; `z_store` holds `door_01`. Their owners are zone owners 1 to 3.
- Hi's are its Supervisor's: `zn_core` (zone owner 1) holds the cart and shelf; `zn_east` (zone owner 2) holds the
  chair, mug and table; `zn_west_back` (zone owner 3) holds the door.
- Hi-obj's default partition is `cart_01` → object_owner_1, … `table_01` → object_owner_6.
- **X** marks a cross-group conflict, with its owners. Hy−inv attributes as Hy in every row.

| # | Failure (constructed) | Fn | Hi | Hi-obj | Hy |
|---|---|---|---|---|---|
| E1 | DM2a: Jackal hits the cart (mover) | – (motion) | **X** robot owner, zone 1 | **X** supervisor, owner 1 | **X** robot owner, zone 1 |
| E2 | DM2a: Jackal hits the chair | **X** motion, placement | **X** robot owner, zone 2 | **X** supervisor, owner 2 | **X** robot owner, zone 2 |
| E3 | Static: chair overlaps table (same zone) | – (placement) | – (zone 2) | **X** owners 2, 6 | – (zone 2) |
| E4 | Static: shelf overlaps cart (same zone) | – (placement) | – (zone 1) | **X** owners 1, 5 | – (zone 1) |
| E5 | Static: table overlaps a kitchen-units motif member | **X** layout, placement | **X** supervisor, zone 2 | **X** supervisor, owner 6 | **X** composition, zone 2 |
| E6 | Static: Jackal's spawn overlaps the shelf | **X** motion, placement | **X** robot owner, zone 1 | **X** supervisor, owner 5 | **X** robot owner, zone 1 |
| E7 | Prop displacement: the cart pushes the chair | **X** motion, placement | **X** zones 1, 2 | **X** owners 1, 2 | **X** zones 1, 2 |
| E8 | Blocked at start: the door leaf on the path | – (motion) | **X** robot owner, zone 3 | **X** supervisor, owner 3 | **X** robot owner, zone 3 |
| E9 | Blocked at start: path incomplete at `door_store` | **X** layout, motion | **X** supervisor, robot owner | – (supervisor) | **X** composition, robot owner |
| E10 | Stuck behind the cart | – (motion) | **X** robot owner, zone 1 | **X** supervisor, owner 1 | **X** robot owner, zone 1 |
| E11 | Stuck on the kitchen threshold | **X** layout, motion | **X** supervisor, robot owner | – (supervisor) | **X** composition, robot owner |
| E12 | DM1a (promoted): the cart's shadow missing | – (lighting) | **X** lights owner, zone 1 | **X** supervisor, owner 1 | – (lighting service) |
| E13 | DM1a (promoted): the Jackal's shadow missing | – (lighting) | **X** lights owner, robot owner | – (supervisor) | – (lighting service) |
| E14 | DM1b (promoted): ghost cast by the shelf | – (lighting) | **X** lights owner, zone 1 | **X** supervisor, owner 5 | – (lighting service) |

**What the examples show:**

- **Hi and Hy attribute every body conflict the same way (E1 to E11).** Their write maps differ only in who holds
  object shadow flags and robot render. So for collisions, routes and penetration, a Hi − Hy difference in OC1 is a
  difference in how often the failures happen, which is what Q2-H1 asks.
- **Shadows are where the rule itself separates them (E12 to E14).**
  - In Hy (and Fn) one role holds both the shadow flags and the lights, so a shadow failure is never cross-group.
  - In Hi the caster's flags sit with a zone owner (or the robot owner) and the light with the lights owner, so it
    always is.
  - That is the design's point (global state has no owner in Hi), but it means a promoted DM1 adds to Hi's OC1-dynamic
    by construction. **I recommend Q2-H1's table also show OC1-dynamic without the shadow rows**, so a reader can see
    whether Hi > Hy holds on bodies alone.
- **Fn:**
  - the robot and the movers are all Motion's, so E1, E8 and E10 are within one group;
  - two props are both Placement's (E3, E4).
  - Fn's static conflicts are therefore placement against layout or the robot's spawn (E5, E6). 01's static
    expectation "Hi ≈ Hy ≤ Fn" has to come from those, not from prop–prop overlaps.
- **Hi-obj:** every object–object conflict is cross-group (E3, E4). Its Supervisor holds the robot, the lights, the
  shell and navigation, so robot–shell (E9, E11) and the robot's own shadow (E13) are within one group.
- **SC:** never cross-group (n/a).

### 1.7 For the manager

- **Settle:**
  - the gate list (with or without (b′) prop displacement);
  - the two thresholds (0.10 m, 1 s);
  - one tie blocks the directional sentence;
  - Q2-H1's no-shadow line.
- **Code once settled (P2-N1):**
  - The OC1 computation in `eval_v2`, reading the records, specs and traces.
  - Optionally, the verifier writes `deepest_overlap`'s pair into `H.static_penetration`'s `subject_ids` (Python, one
    line; it changes failing reports' subjects, not verdicts). That is better done before the Study 2 tag.
  - I have not started the OC1 code.
- **Separate question, for the Study 2 lane:** may the Supervisor (Hi) or Composition (Hy) re-zone away from the
  frozen reference partition, as `hi-r3`'s did? The write check allows it today.

**Alternative considered: route the failure's pointer hints.** A failure would be cross-group when `blame.route` sends
its hints to two or more roles. This is rejected for three reasons:

- the verifier's hints are empty for DM2a, `stuck`, prop displacement and static penetration;
- hints name a repair, not the parties;
- it cannot express M1's occluder.

## 2. D1: the construction output budget

**What bound.** At 320k output tokens (DEC-45), `hi-r3` bound in round 2 (338k) and `hi-obj-r3` ended just past
the cap (333k). The other r3 runs ended on MA's stop rule below it.

**Output per construction unit** (thousands of tokens; a unit is a root or a child, all of its calls). The dev runs
have about 6 objects:

| Run | Roots | Children | Total out | Max input of one call | US$ |
|---|---|---|---|---|---|
| `sc-r3`, `sc-r5` | 18.3, 17.0; 15.4, 19.4 | 12–66 (12 children) | 212, 208 | 19.8k | 0.13, 0.14 |
| `fn-r4` | 47.8, 45.3 | 9.4, 8.2, 10.6 | 121 | 19.9k | 0.09 |
| `hi-r3` | 65.1, 50.2 | 40.3, 48.4, 42.4, 35.2, 17.9, 38.5 | 338 (bound) | 19.9k | 0.23 |
| `hi-obj-r3` | 57.7, 50.4 | 56.3, 31.0, 29.7, 60.3, 47.2 | 333 | 19.7k | 0.22 |
| `hy-r3` | 38.6, 41.9 | 24.8, 22.1, 27.2, 15.8, 24.2, 25.1 | 220 | 20.4k | 0.17 |
| `hy-inv-r3` | 34.8, 40.3 | 21.4, 16.2, 12.5 | 125 | 19.8k | 0.10 |

**A full run** is 2 roots and at most 6 children: 8 in-loop executions, 03 §4.5. That bounds what a run can spend.

| | SC | Fn | Hi | Hi-obj | Hy | Hy−inv |
|---|---|---|---|---|---|---|
| Conservative (2 × largest root + 6 × largest child) | 435k | 159k | 420k | **477k** | 247k | 209k |
| From the means | 210k | 145k | 338k | 377k | 220k | 176k |

**The rule:** one value for every organisation, **the smallest multiple of 160k at or above 1.25 × the costliest
organisation's conservative full run**. On the dev runs that is 1.25 × 477k = 596k, so **640k**.

- At 640k no organisation binds in round 2 on the dev runs.
- Hi's whole conservative run (420k) fits, so its children are never starved the way `hi-r3`'s next round was.

**The caveat: N = 30.** The dev runs have about 6 objects, so these figures fit Hi-obj, which runs at N = 5 only. At
N = 30 a zone owner drafts about 10 objects instead of about 2, and output per draft will grow by an amount these
runs cannot show.

- **Before the Study 2 tag: one N = 30 dev run of Hi and one of Hy**, the Q2-H1 pair. That costs about US$1 at the
  dev runs' rate, and is a model-call run, so it needs the manager's go-ahead.
- Recompute the rule with those runs' units. If 640k binds in round 2 there, raise it to the next multiple by the
  same rule. That is within DEC-45 and the same in every organisation.
- The check needs an N = 30 instance, which waits on the task set (H1/H2, D10).

**Input stays at 2M.**

- The largest run used 554k (`hy-r3`).
- One call reads about 20k tokens at 6 objects. The selected spec's objects are about 500 characters each, so 24
  more objects add roughly 3k tokens to a call that reads the spec.
- At about 25k per call, even 60 calls stay under 2M.
- The N = 30 check also records input. If it passes 80% of the cap, raise input by the same rule.

**Cost at Claude Haiku 5.5's locked prices.**

- Prices: US$0.10/M input and US$0.50/M output for prompts up to 100k tokens. Every dev call was under 21k, so this
  tier applies.
- The long-context tier is 5× and would apply only to a single request over 100k.
- Worst case means every run spends both construction caps. The verifier (functional critic and ranker) cost
  US$0.0007–0.014 a run on the dev runs, so US$0.05 is allowed for it.

| Budget (in / out) | Worst case per run | Study 2 (51 runs + 4 burn-in = 55) | At the dev runs' mean (US$0.16 a run) |
|---|---|---|---|
| 2M / 320k (today) | US$0.41 | US$22.6 | US$8.8 |
| **2M / 640k (proposed)** | **US$0.57** | **US$31.4** | US$8.8 (spend follows use, not the cap) |
| 2M / 960k (if N = 30 needs the next step) | US$0.73 | US$40.2 | — |

- The guard's month-to-date (October, UTC) is US$11.19 of US$100.
- Study 2 is scheduled after Prereg-2, in another month. Its worst case fits within one month's guard, with room for
  the rest of that month's work. That month's other spend, Study 1's campaign and Study 3, is the manager's to weigh.
- The per-run US$10 cap in the stage 3 lock is far above any of these.

**Recommendation:**

- Set `CONSTRUCTION_OUTPUT_TOKENS` to 640,000 and keep 2M input, the same in every organisation.
- Correct `study2.py`'s comment ("about US$0.36 a run, 55 runs about US$20" becomes US$0.57 and US$31).
- Confirm with the N = 30 check before the tag.
- I have not changed `study2.py`.

## 3. D6: Hi-obj's owners

**The facts:**

- 03 §4.1 makes Hi-obj "one owner per object plus a Supervisor", with five object owners at N = 5. It also gives the
  reason for the count: **"Every decomposition has six agents, because agent count predicts outcomes"** (Kim et al.
  2025).
- `Study2Roles` defaults to one owner per *seed* object. The dev seed is the canonical apartment, not an N = 5
  instance: it has 6 entries in `objects`, plus 3 motif members in `kitchen_units`.
- So `hi-obj-r1` and `hi-obj-r3` ran six owners and seven agents.
- N is "the number of catalogue objects in the scene". That counts the apartment as 9 (6 objects + 3 motif members),
  while owners own only `objects` entries. Motif members are layout, the Supervisor's.

**Recommendation: five owners, one per object.**

1. **N counts the instance's `objects` entries** (what an owner can own), and **the N = 5 instances have exactly five.**
   With "one owner per object" that gives five owners plus the Supervisor, i.e. six agents, as in every other
   decomposition. This needs the task-set lane to agree. If its N counts motif members too, the N = 5 instances need
   five objects outside motifs.
2. **Hi-obj refuses an instance whose partition does not give exactly five owners.** It does so rather than silently
   running four or six. The dev seed then needs an explicit five-owner partition, or stays dev-only with a note.
3. The partition stays frozen per instance, as now.

**Effect on the contrasts:**

- **Q2-H4** (at N = 5, SC at least as good as every decomposition, Hi-obj included, on DVC and OC3):
  - With five owners, every decomposition has six agents, so the contrast compares organisations, not agent counts.
  - With six owners, Hi-obj would have seven agents and one more parallel draft a round. Its roots spent 50–58k
    output each in `hi-obj-r3`, the largest per-unit spend in the table above.
  - So OC3 would carry the extra agent's cost, and the output budget would bind sooner.
- **OC1 for Hi-obj:** with one owner per object, every object–object conflict is cross-group (E3, E4) under either
  option. Only a partition that pairs two objects under one owner would change that, and the recommendation rules
  it out.
- **Q2-H1:** none (Hi vs Hy at N = 30; Hi-obj is not in it).
- **Hi vs Hi-obj at N = 5** (descriptive): the same agent count. They differ only in grouping: three zone owners plus
  robot and lights owners, against five object owners with the Supervisor holding robot and lights.

**Code once settled:** the guard in `Study2Roles` (`runs_v2/study2.py`, not changed here), and the task set's N
definition (H2).
