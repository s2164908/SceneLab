# Track R apartment: clean prompts, compiled GoalSpecs and E2's diff (DRAFT for the operator's review)

**E2's side of the firewall** (05 §8.4; DEC-48). Nothing here goes to RB. RB's packages are:

- **v1:** `docs/stage3/tasks_rb/track_r_goalspec_review_apartment_draft/`, reviewed by RB on 23 Oct (RB's verdicts:
  `rb/track-r-review-apartment` c6eae2e).
- **v2:** `docs/stage3/tasks_rb/track_r_goalspec_review_apartment_draft_v2/`, for RB's full re-review (sent 23 Oct).
  It has a change log per task (`CHANGES.md`, `tasks/<id>/changes.md`).
- **v3:** `docs/stage3/tasks_rb/track_r_goalspec_review_apartment_draft_v3/`, compile r8, after the lamp rule and the
  relation convention table. Its `CHANGES.md` names the sections changed per task.
- **v4:** `docs/stage3/tasks_rb/track_r_goalspec_review_apartment_draft_v4/`. R01 (T-A04) is rewritten for RB's
  re-review: its prompt and GoalSpec on RR5's scene (DEC-51). The other ten are v3's.
- **v5:** `docs/stage3/tasks_rb/track_r_goalspec_review_apartment_draft_v5/` (26 Oct). No prompt or GoalSpec changed
  against v4; its README tells RB that the close-pass distance is now the adopted convention (DEC-58: 0.68 m wheeled,
  0.675 m humanoid) and asks for T-A04's open verdict. Built with `--runs` on lane B's DEC-49/50 clean episodes
  (`dec49-run/.../apt-val-dec49`) and RR5's (`reval-run/.../apt-val-rr5`): 11 of 11 accepted; the forbidden-string
  check passes.

**T-A04 is unblocked (26 Oct):** RB's verdict was pending item 19 (the close-pass distance); DEC-58 adopted the
table's 0.675 m, the value v4's T-A04 already carries, so no GoalSpec changed. v5 (below) carries the same GoalSpecs
with a note telling RB the distance is decided. RB's re-review goes through the manager, the package extracted alone
(never this folder).

All use the same neutral ids. `rb_package_map.json` (v5), `rb_package_map_v4.json`, `rb_package_map_v3.json`, `rb_package_map_v2.json` and
`rb_package_map_v1.json` map them to slots.

## Files

- **`clean_prompts.json`:** each slot's clean prompt, its clean scene and its notes.
  - R14 is **pending D11 placement**: the prompt is written against the reference scene as it stands.
  - R01 is RR5's scene since DEC-51 (it was pending item 8). DEC-59 (26 Oct, item 21) scores it with DM4a soft: R01
    counts as repaired only when DM4a returns to its clean band; no gate changes (`defect_list.json`'s `repair_rule`).
- **`defect_list.json`:** each slot's defect, class, pointer, and defect and control values.
- **`compile_tasks.json`:** the compile input.
- **`compiled/<slot>/`** (compile r8; v2's r7 records are in git history):
  - `goal.json`: the final, bound GoalSpec.
  - `compile_record.json`: the raw reply, the role prompt's hash, the model, tokens and cost; the compiled GoalSpec
    (`goal`); the bound fields (`bindings`); the OB-PROX placeholders (`placeholders`); and the named places it does
    not require (`named_unrequired`, empty in all 11).
- **`e2_diff.{md,json}`:** whether each clean scene is a valid root under its GoalSpec, and every element that
  touches the defect, with whether it pins the control value.
- **`clean_task_check.{md,json}`:** whether each clean scene does its own task in motion
  (`scripts/stage3_clean_task_check.py`). It checks:
  - which room holds each bound box;
  - OB-MOVE and OB-PROX along the spec route (L-sim);
  - every obligation on r4's recorded clean episodes (perturbed seeds 11, 22 and 33) where they exist.
- **`lintability_rederivation.md`** and **`r09_lintability_output.txt`:** the D3 pin.

## Version 2 (23 Oct): RB's verdicts applied

RB's verdicts on v1 were 3 accept, 3 accept with additions, 4 change (T-A03, T-A04, T-A05, T-A09) and 2 flags (T-A02,
T-A04). Their T-ids map to slots through `rb_package_map_v1.json`.

**Compiler** (`prompts/v2/goal_compiler.md`, `runs_v2/goal_compiler.py`):

1. **Every place the prompt names is required:** each room, area, doorway, opening and window, even in passing.
   - A deterministic post-check, `named_unrequired`, lists any the compile misses.
   - With an entity index it matches each room, opening and zone by a written rule on its id.
   - On v1's GoalSpecs it reproduced RB's proposed additions exactly. On r7 it lists none.
2. **The minimal faithful reading.**
   - R09 (T-A05): the shadow requirement covers the walker alone (`hum_0`).
   - The sun is in OB-LIGHT only in daylight, which matters for Track G's night prompts.
   - The robot's load is never an entity.
3. **No model-chosen thresholds.** An OB-PROX distance other than 0 (a crossed feature) or the conventions' value is
   refused.
   - The conventions' value was a placeholder until operator item 19, and the records compiled then list it
     (`placeholders`). DEC-58 (26 Oct) adopted the table as derived, so the Jackal's 0.68 m is decided; the
     humanoid's 0.675 m follows r_h at G1b and is the only one a new compile lists.
   - R01's (T-A04) 0.65 m was already that placeholder (humanoid clearance + 0.25 m), not a model choice. It is now
     enforced, and RB's README says not to judge the number.
4. **Armchair synonyms (RB's optional point):** not done. The catalogue has no category or tag, so no written rule can
   widen an asset list. `armchair_01` stays the only armchair asset in R01 and R14.

**Prompts:**

- **The humanoid named:** R15, R01 and R09 (T-A03 to T-A05) say "The humanoid walks" (RA's wording), not "A person".
- **No digits:** dev-D10b (T-A02) drops "2 kg". The GoalSpec never held the mass (`payload_required` only), so the
  clean scene's validity does not change: it stays a valid root, and its route check holds.
- **Only movers that meet the route.** RB asked to confirm OB-MOVE on the references (its cross-cutting point 6, and
  T-A09).
  - The check showed that six prompts named a mover whose swept box never comes within the robot corridor (0.26 m) of
    the robot's path. On the clean scene's own episodes, OB-MOVE failed on all three seeds.
  - The store-room door leaf in R16, R03, dev-D3, dev-D6 and dev-D10b stays about 1.50 m away.
  - The cart in R11 stays 0.53–0.57 m away.
  - Those mentions are dropped, so OB-MOVE holds. This follows RA's Track G convention that every mover meets the
    route.
  - R11's store-room door, the one its task is about, stays: it meets the route, and OB-MOVE holds for it on all
    three seeds.

**RB's other points, checked:**

- **T-A09 (R11):** the bound start box is in the hall (0.10 m from its wall) and the goal box in the store room
  (0.40 m).
- **Every task:** the start box is in the hall and the goal box in the room the prompt names: the living room, the
  kitchen, or the store room for R11.
- **The living-room and kitchen goal boxes that touch at x = 6.25** belong to different scenes (the reference, against
  the dev scene), so no wall lies between them.
- **The two store-room door ids** (`door_store_leaf`, `door_01`) are each scene's own: the reference and its variants,
  against the dev scene. The entity index makes sure every id is the task's own scene's.
- **T-A11 (R12):** the cart's end position ("left standing in the middle of the room") and "just as it sets off" cannot
  be bound (OB-MOVE has no timing; relations are read at t = 0). Noted, not changed.

## Since v2 (23 Oct, after the manager's decisions)

- **Acceptance in motion:** the package build now runs the motion check as well as the static one, and refuses a clean
  task that fails its own obligations in motion (`scripts/track_r_rb_package.py`, `motion_problems`). On r7 it passes
  11 of 11 with `--runs` set to the r4 root. R01's close pass is the one waiver: `pending_in_motion` in
  `clean_prompts.json`, for items 8 and 19.
- **Two compiler rules,** from the Track G diff:
  - every light the prompt places is required and fixed by OB-LIGHT;
  - a close pass's `min_count` is the number of objects named.
- **Effect on v2:** R16, R03, R09 and R12 require the room lamps but fix only the sun, so a recompile under the first
  rule adds the lamps to OB-LIGHT, with their poses bound from the clean scene. v2 was compiled before the rule and has
  not been recompiled.

## Version 4 (23 Oct evening): R01 on RR5's scene (DEC-51)

D7 is dropped and FB11 applies, so R01 → RR5. RR5 is built and validated in `artifacts/apartment-validation-rr5/`.

- **The clean scene:** `humanoid_pass`, the humanoid variant with the armchair at r_h + 0.05 m beside the walk.
- **The prompt:** "The humanoid walks from the hall into the living room, past the armchair, ...". The sofa and coffee
  table are no longer named: they stand 0.84 to 1.2 m from the walk, and the armchair now stands 0.45 m from it.
- **Compiled on the first reply:** OB-PROX over the armchair at the 0.675 m close-pass placeholder, OB-MOVE on the cart,
  and the sun.
- **Acceptance:** 11 of 11, static and in motion, with **no waiver**. R01's close pass holds on RR5's clean episodes,
  so `pending_in_motion` is gone. The other slots read r4's episodes.
- **Pins:** none for R01. The arrival deadline bounds the trip's duration, not the speed from above.
- **RR5's detection, an open point for the manager:**
  - in motion only the soft DM4a catches it (0.554 against the control's 0.19, 3 of 3);
  - DM2b recall is 0 of 3;
  - the frozen lint flags it as a warning, not an error.
  - **Settled by DEC-59 (26 Oct, item 21):** DM4a stays soft; R01 counts as repaired only when DM4a returns to its
    clean band (06's Track R repair definition as written), so PC-R, H-T and H-S score it and C2 (on DVC) carries
    no signal from it. No gate changed.

## Version 3 (compile r8, 23 Oct evening)

The compiler now takes relation bounds and the close-pass distance from lane A's relation convention table
(`contracts/v2/relation_conventions.py`, PROPOSED with item 19 then; adopted as derived by DEC-58 on 26 Oct, with the
same values, so nothing was recompiled), and requires every light a prompt places in OB-LIGHT.

- **Compiled:** 11 of 11. R03 and R12 needed the one retry: their first replies left the lamps out of OB-LIGHT.
- **Acceptance:** 11 of 11, static and in motion, with the r4 episodes. R01's close pass is still the one waiver.
- **What changed against v2:**
  - **R16, R03, R09, R12:** the hall, living-room and kitchen lamps are OB-LIGHT subjects, with their poses bound from
    the clean scene, and `light_fixed` covers them too.
  - **R01:** the close-pass distance is the table's 0.675 m (was 0.65 m).
  - **R15, dev-D3, R14, R11:** `required_views` only (compile-to-compile variation).
  - **dev-D10b, dev-D6:** unchanged.
  - **Relations:** none in any task, since no prompt states one.
- **Pins:** still only `light_fixed` on the sun, in R09 and dev-D3. Both stay LINT-spec (`r09_lintability_output.txt`,
  re-run on r8). The lamps' `light_fixed` touches no defect.
- **Cost:** US$0.050 (13 calls).

## Results (compile r7, 23 Oct)

- **Compiled:** 11 of 11, every one on the first reply.
- **Acceptance:** 11 of 11 clean scenes are valid roots under their final GoalSpecs (`validate_root` with the
  pre-check, `H.required_entities`, and the static OB-ROBOT and OB-LIGHT checks).
- **In motion** (`clean_task_check.md`): 10 of 11 clean scenes do their own task.
  - The exception is **R01** (pending item 8). Its OB-PROX over the sofa, armchair and coffee table fails at the 0.65 m (now 0.675 m)
    placeholder: the clean walk passes 0.84–1.23 m from them, both on the spec route and on all three recorded
    episodes.
  - Item 8 (the furniture placement for the walk past) and operator item 19 (the distance) settle it.
  - R01 stays in the package, marked pending.
- **Pins:** only `light_fixed` on the sun, in R09 and dev-D3. Both stay LINT-spec (`lintability_rederivation.md`,
  re-run on r7).
- **No other pins:** no `protected_feature_ranges` anywhere, and no protected id has a navigation-role defect of
  `ignored`.

## Cost (Claude Haiku 5.5, under DEC-45)

| Compile | Calls | US$ | Note |
|---|---|---|---|
| r1 | 18 | 0.066 | first compile |
| r2 | 11 | 0.040 | after the binding |
| r3 | 12 | 0.045 | the committed prompt (v1's package) |
| r4 | 17 | 0.063 | after RB's review; dev-D6 failed loudly, a parcel named as an entity |
| r5 | 11 | 0.039 | the load rule said once, first |
| r6 | 11 | 0.039 | `light_fixed` dropped in 6 of 11 at r5; the sun wording restored |
| r7 | 11 | 0.036 | the six movers that never meet the route dropped (v2's package) |

The validation compiles against the hand-written GoalSpecs are in `../goal_compiler_validation_draft/`.
