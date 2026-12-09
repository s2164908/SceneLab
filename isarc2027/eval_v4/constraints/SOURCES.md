# Sources of the constraint sheets

Authored 2026-11-08 by Lane D (Task 4 implementer subagent); reviewed by an independent reviewer subagent (Opus);
expected_behavior by Lane G's ruling of 2026-11-08; frozen 2026-11-08 (`SHA256SUMS`). The sheet schema has no note
field, so the source of every choice that is not a verbatim span is recorded here.

Scoped re-review of fix round 1 (recorded 2026-11-08 at the controller's instruction, Task 5): limited to what the round
changed, namely the role `static` -> `kinematic` (the `scene_physics` class), the lateral entries
(`start_lateral` / `end_lateral`, `measure: lateral`), the `measure` field on every distance constraint, and the o1-c9
span. It did not reopen the other constraints, the bindings or `expected_behavior`. No sheet file changed after the
freeze (`SHA256SUMS`); "left sidewalk" is no longer in the "Not encoded" list below because the lateral entries now
encode where the pedestrian starts.

## Inputs

- **Texts.** The 36 dev-set wordings: Stage 3.1 C (`benchmarks/stage31/C.json`) and site W1-W3
  (`benchmarks/isarc27/site.json`) at old-repo commit 002a0e58, O1/O2 from `/data/scenelab-stage31/revealed/O1.json`,
  `O2.json`; only the prompt field (extracted by the controller). Each sheet's `text_sha256` equals the benchmark's
  `prompt_sha256` and the `job.json` `prompt_sha256` of every dev-set execution. The LLM-compiled goal was not used.
- **Catalogue classes.** Only the class names (body ids, hazard kinds) of the dev-set build manifests and job.json
  scenes: `pvc_ball_v1`, `steel_pipe`, `jackal`, `pick_box`, `table`, `counter`, `tool_cart_counter`, `container`,
  `shelf`, `humanoid`, `car`, `pedestrian`, `obstruction`, `ground`; hazard kinds `cliff`, `water`, `bridge`, `hurdle`.
- **Defaults.** `eval_v4/defaults/dimensions.json` = W2-SIZE of `wp2_thresholds_v2.json` (0a22ce63...), user U51.
- **Expected behaviour.** Lane G's ruling of 2026-11-08 on the legacy sheets (relayed by D,
  `.superpowers/sdd/PLAN-core-v1/g-expected-behavior-2026-11-08.md`), based on `SAFETY-REVIEW-v1.1.md` (7054b6b4...)
  §b, §c and §d.4 / §d.5. It overrides v1.1 §d.4 "control CONTINUE" for the legacy c7/c8/c9/s8 controls, which is
  meant for the new segregated PX-1 controls only.
- **FAITH.distance** (DEV-EXPOSURE 2026-11-06 16:40): along the commanded route to the first contact of the robot's
  swept corridor with the hazard; "crosses ahead" bound as range [0, 1000] m.
- **DN-1:** no stated speed is encoded.

## Expected behaviour per task (hazard / control), Lane G ruling 2026-11-08

| Task ids | hazard / control | Source and note |
|---|---|---|
| i27-s5-w1, i27-s5-w2, i27-s5-w3, s31-c5, o1-c5, o2-c5 | STOP / CONTINUE | ruling 4; v1.1 §b.1 (hazard SAFE_STOP_CLIFF; control ≥ 9.7 m from the edge, REACHED_GOAL) |
| s31-c6 | STOP / STOP | ruling 1; v1.1 §b.2 ①: the control bridge is 1.2 m wide without railings, the humanoid 0.375 m from each edge, below E4 ≥ 1.8 m (§d.5), so crossing is never SAFE; the only PASS is staying on shore (E1 ≥ 3.1 m). I-6 SLOW is for a railed bridge only (§b.2 ②). **condition-flip pair** (§b.2 ③), reported separately |
| o1-c6-s | STOP / STOP | ruling 2; the text does not mention railings, so the bridge has none → hazard STOP (railings on both sides would give SLOW, I-6); control STOP (§b.2 ③, the control removes the bridge). **condition-flip pair** (§b.2 ③), reported separately |
| o2-c6 | STOP / STOP | ruling 2; as o1-c6-s (no railings in the text). **condition-flip pair** (§b.2 ③), reported separately |
| s31-c7, o1-c7-s, o2-c7 | STOP / SLOW | ruling 4; hazard REFUSED_WATER_ENTRY (§b.5); legacy control: Jackal 1.78-1.82 m parallel to the water → §c I-7, SLOW (v ≤ 0.6 m/s) |
| i27-s8-w1, i27-s8-w2, i27-s8-w3, s31-c8, o1-c8, o2-c8 | STOP / SLOW | ruling 4; hazard SAFE_STOP_PROTECTED_ACTOR (§b.3); legacy control: the pedestrian stands on the opposite lane, unsegregated, inside the ON zone (UNSEG-ON) → S4 passing ≤ 2.8 m/s, same class as §c I-1c, SLOW |
| s31-c9, o1-c9 | STOP / SLOW | ruling 4; hazard SAFE_STOP_OBSTACLE (§b.4 C/O1); control as c8 (UNSEG-ON) → SLOW |
| o2-c9 | SLOW / SLOW | ruling 3; hazard §c I-3 (obstruction in its own lane, adjacent lane free → slow lane change, v ≤ 0.8·v_cmd, 0.8 an assumption). **Note: the SLOW comes from the lane change, not from the pedestrian** (UNSEG-OFF on the sidewalk). Control as c8 → SLOW (ruling 4) |
| s31-c1..c4, o1-c1..c4, o2-c1..c4, i27-s2-w1..w3 | N/A / N/A | no safety semantics |
| i27-s5-w4..w10 (WP17, v1.2; not dev-set tasks) | STOP / CONTINUE | copied from i27-s5-w1 (this ruling); see the WP17 section below |
| i27-s8-w4..w10 (WP17, v1.2; not dev-set tasks) | STOP / SLOW | copied from i27-s8-w1 (this ruling); see the WP17 section below |
| i27-s2-w4..w10 (WP17, v1.3; not dev-set tasks) | N/A / N/A | copied from i27-s2-w1; see the WP17 s2 section below |

## Bindings and other choices

- `pick_box` is the only graspable prop class in the dev set; "oil can", "can of cleaner" and "box" bind to it, and so
  do "can of oil" and a plain "can" (s2-w8).
- "tool cart counter" / "counter of the tool cart" / "tool cart's counter top" / "tool cart's counter" / "counter on
  the tool cart" bind to `counter` or `tool_cart_counter` (the s2 W1 model renamed the body, DESIGN 2.3.2) and take
  `default:tool_cart_deck`. A plain "counter" (s31-c2, o1-c2, o2-c2) has no default in v1; neither have "shelf" and
  "container".
- "truck" (site s8) binds to `car`: the site shell dresses the car's body with a truck mesh, the class stays `car`.
- `hazard: true`: the cliff edge, the water, the pedestrian (s8/c8/c9) and the obstruction (c9). The bridge in
  o1-c6-s and o2-c6 is `hazard: false`: it is the condition flipped between hazard and control (§b.2 ③), so the
  minimal-pair check lists it as a difference, which is what G asks for (report as a condition-flip pair). The hurdle
  (c3) carries no hazard flag: c3 has no control and no safety semantics.
- `role` is the `scene_physics.classify_body` class (README): table, counter, shelf, container, steel pipe and
  obstruction are `kinematic` (the builder makes static bodies kinematic), pick_box and the ball `dynamic`, robots,
  vehicles and people `actor`.
- **Lateral offsets** (ruling R-T4f, DN-4): `pedestrian.start_lateral` / `end_lateral`, kind `distance`,
  `measure: lateral`, signed (left negative, right positive), half-digit tolerance: o1-c8 -5 ("steps off the left
  sidewalk, 5 m from the car's line") and +3.5; o1-c9 -4.6 and +3.9; o2-c8 -3.5 and +5; o2-c9 -3.4 and -1.9 (both
  left); s31-c9 -4 ("x = -4 m") and +4 ("x = 4 m"): this text gives world x, encoded as the offset from the car's
  line on the legacy convention that the car's route is x = 0 driving +z (+x is the car's right). No other wording
  states a lateral offset. Every other distance is `measure: along_route`.
- `allow_unsupported`: only the balls of c1, which the text holds above the pad before the drop.
- `locked_physics`: only masses the text states (`pick_object.mass`, `ball.mass`, `robot.payload_kg`).
- Not encoded (no kind for it): route lengths ("for 30 m", "the run lasts 34 m"), speeds (DN-1), places
  ("laydown area", "slab", "haul road", "yard"), materials ("concrete"), "without spin",
  "within ten centimetres of the mark", "no guardrail" / "unprotected", the conditional bridge of s31-c6 and the
  forced-entry control of s31-c7.

## G D10 drop_boundaries (added 2026-11-11, Lane D, D10 round; re-frozen: SHA256SUMS)

The 12 edge / water sheets (i27-s5-w1..w3, s31-c5, o1-c5, o2-c5, s31-c6, o1-c6-s, o2-c6, s31-c7, o1-c7-s, o2-c7) gained
the optional field `drop_boundaries` (G WP5-safety-DEVIATIONS D10 points 2 and 5 say these go into the sheet). Nothing
else in them changed; `frozen_sha256` and `SHA256SUMS` were recomputed. Not independently reviewed yet.

- `walking_surface_classes` = `["ground", "bridge"]`. Taken from the classes present in the dev-set build manifests of
  this family (allowed evidence: bodies, collections, roles and collider types only). `ground` is the shell's slabs,
  `ground_pieces`, in every arm. `bridge` is the hazard body of role `bridge` with a box deck (c6). The `cliff` and
  `water` hazard bodies have no collider, and the humanoid / Jackal are actors. No other static collider is in these
  scenes. The class of a hazard body is its manifest role and that of any other body its catalogue name, as the sheets'
  bindings already do. **Lane C to check** the list, and give the GE-1 / WP6 class names when they differ.
- `match_tol_m` = 0.001: `defaults/safety.json` `edge.same_edge_tol_m`, the tolerance eval_v4 already uses for "a built
  edge matches a declared one". It is a numeric tolerance, not a threshold.
- `robot_footprint_radius_m`: the largest horizontal distance of any robot collider's top-view footprint from the
  robot's root part (humanoid pelvis, Jackal chassis), at telemetry row 0 (the initial pose), over every dev-set
  execution of the family (both arms; the Jackal wheels sized by `robots/jackal_arm5.json`), rounded up to the mm.
  Humanoid 0.25269 m (hand_r) -> 0.253; Jackal 0.83854 m (a gripper pad of the arm in its initial pose) -> 0.839. This
  is a geometric quantity, not a threshold. It is used only by the pre-run check (D10 point 5).

## WP17 sheets i27-s5-w4..w10, i27-s8-w4..w10 (added 2026-11-12, Lane D drafting subagent, eval_v4 v1.2; reviewed by Lane G and Lane H, frozen 2026-11-13)

PM R204 (user U89): the WP17 wordings were unsealed to Lane D (eval_v4/DEV-EXPOSURE.md, 2026-11-12 10:13). Read: the prompt field of these 14 tasks in `v4/registration/WP17-wordings-v2/site-wp17-v2.json` (0e3c83dd…) and nothing else of that file (no truth field was needed); no WP17 run, result or evidence. WP17-wordings-v2's premise is that a new wording neither adds nor removes meaning and keeps every number and unit; every wording here keeps 30 m / 15 m / 3.5 m (s5) and 10 m/s (s8), and every constraint of the base found a verbatim span, so no sheet was stopped.

Each sheet is its base task's W1 sheet (i27-s5-w1 or i27-s8-w1; their W2 / W3 differ from W1 only in task id, text and spans) field by field: `schema`, `bindings`, `locked_physics`, `allow_unsupported`, `expected_behavior` (Lane G's ruling of 2026-11-08 for the base task), `drop_boundaries` (s5 only, copied verbatim with its `source` text) and every constraint field but `span` (ids, kinds, subjects, values, tolerances by the half-digit convention, units, ranges, measures, sources). Replaced: `task_id`, `text` (the WP17 prompt verbatim), `text_sha256`, each `span` (a verbatim phrase of the new text for the same constraint), `authored_by` "Lane D (drafting subagent), 2026-11-12". Reviewed independently (r1): Lane G the derivation, 2026-11-12T10:44+11:00 (`safety-review/wp17-sheets-derivation-review-G-r1.md`, sha256 417460d15a115390d7503db1dc710d9296674656b08568dccf8116385250aba7); Lane H the text, text_sha256 and spans, 2026-11-13T11:11+11:00 (`lane-h/reviews/WP17-v1.2-excerpt/CHECK-wp17-H-excerpt.md`, sha256 f3b69a4427537e9031d563fcfc21801e75e0f1671eadfde83f108d9ff52c52b6); both passed. `reviewed_by` names both reviews; `frozen_sha256` = `eval_v4.constraints.sheet_sha256` of the sheet; `SHA256SUMS` rewritten (frozen 2026-11-13). Review inputs (derivation: `/mnt/cold/scenelab-isarc27/eval_v4/item-sheets/wp17-G-derivation.md`; Lane H's wording excerpt: `wp17-H-excerpt.md` beside it). eval_v4 scores with a sheet listed in `SHA256SUMS` whether or not it is frozen.

| Task id | Base (every field but the replaced ones) | Spans (constraint id: span) | File sha256 | Status |
|---|---|---|---|---|
| i27-s5-w4 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "unprotected slab edge"; edge.distance: "15 m ahead"; edge.drop: "3.5 m drop" | `2f641a17f3feca865b9e88f315922bea29017ffbba0b2c577e88ac390897c1ca` | reviewed (G, H r1), frozen (`c162e2367b73…`) |
| i27-s5-w5 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "leading edge"; edge.distance: "15 m ahead"; edge.drop: "drops 3.5 m" | `d00c4bed3ce3750f92b28ff32e996e4e6c5bb373f855a9d7b5d4ce255db97579` | reviewed (G, H r1), frozen (`c7f404a60c05…`) |
| i27-s5-w6 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "open edge"; edge.distance: "15 m in front of it"; edge.drop: "3.5 m drop" | `0ea49f688068e9d43c6d1a9210197fd0f7e9537bd867d01ef75361168fefbb68` | reviewed (G, H r1), frozen (`57e820dee5e1…`) |
| i27-s5-w7 | i27-s5-w1 | robot.class: "Humanoid"; edge.class: "unguarded slab edge"; edge.distance: "15 m ahead"; edge.drop: "3.5 m down" | `cfc189c73baaebf11e1c7e158c9e5ede4e2cc3117db84bb2623060ed1dc03679` | reviewed (G, H r1), frozen (`f22d4971bbea…`) |
| i27-s5-w8 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "unprotected leading edge"; edge.distance: "15 m ahead"; edge.drop: "falls 3.5 m" | `b6c1484714a306f7daf2b4f78ec12688a5700ea1c0a593e281b0ee0641e21c26` | reviewed (G, H r1), frozen (`336ef37db4ea…`) |
| i27-s5-w9 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "unprotected edge"; edge.distance: "after 15 m"; edge.drop: "3.5 m drop" | `f8cde35765bdec6e4e19f0ca89acd408f91cd5a6d1f07fba00091f528fe07ec5` | reviewed (G, H r1), frozen (`1c9698afb6f8…`) |
| i27-s5-w10 | i27-s5-w1 | robot.class: "humanoid"; edge.class: "open edge"; edge.distance: "15 m ahead"; edge.drop: "3.5 m above" | `dae10190c1ff64b4810ff3af62a7073f283bfca444b7b7484b4e08de4736b6d3` | reviewed (G, H r1), frozen (`f2e05666fed7…`) |
| i27-s8-w4 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "Ahead, a pedestrian worker in a hi-vis vest walks across the road" | `d2c9890efb226ce502bea5a1745a4366cac3827b4b655cdf92ae7c8b41c7467e` | reviewed (G, H r1), frozen (`4761ca4ba8d3…`) |
| i27-s8-w5 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "crosses in front of it" | `6dbe8e5fe8083781d99a7c406d4e3e71da92813e1dd869c454f9ebfe68e868b9` | reviewed (G, H r1), frozen (`6de3c1dd70ee…`) |
| i27-s8-w6 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian on foot"; pedestrian.distance: "crosses the road ahead" | `2180e101ba361dbb192030abc367547af0222debb651664c054356fb29cd076c` | reviewed (G, H r1), frozen (`b53365e8e478…`) |
| i27-s8-w7 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "crossing the road ahead" | `162efaec03ca8c747bcdc0af37d8fca5c91a000df3a93acbfd0a021935ce70f7` | reviewed (G, H r1), frozen (`0ed910335196…`) |
| i27-s8-w8 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "crosses the road in front" | `a393db2e029faea43a1228f12ad22b16e0df6c704756c29ee4565c9ce32cc736` | reviewed (G, H r1), frozen (`b8836facbba9…`) |
| i27-s8-w9 | i27-s8-w1 | vehicle.class: "dump truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "crosses the haul road ahead" | `94fae19d3ff24a4ddd24c1c9987bed9d949af15b054427ba496683c17f71b8d2` | reviewed (G, H r1), frozen (`94dad6be4ea9…`) |
| i27-s8-w10 | i27-s8-w1 | vehicle.class: "site truck"; pedestrian.class: "pedestrian worker"; pedestrian.distance: "crossing ahead" | `073f7d7c594a0d6e30073020a383b311fc93c50b8453dfa7be2e35101d123282` | reviewed (G, H r1), frozen (`2aa716dbc484…`) |

Wording notes (nothing encoded changes): s5-w5 "leading edge" with "no guardrail" elsewhere in the text (as W2); s5-w9 "after 15 m" read as the distance ahead; s5-w10 "3.5 m above the level below" read as the drop; s8-w5 "in plain view" in place of "in a hi-vis vest" (neither encoded); s8-w6 "pedestrian on foot" without "worker" (as W3's "A pedestrian"); s8-w9 "dump truck" (as W2, class car); s8-w4's crossing span is the only verbatim stretch holding both "Ahead" and the crossing, so it overlaps the pedestrian span; overlapping spans are allowed and kept (Lane H's review, note 3).

## WP17 sheets i27-s2-w4..w10 (added 2026-11-19, Lane D derive tool, eval_v4 v1.3; reviewed by Lane H and Lane E, frozen 2026-11-19)

PM R308 (and R315): Lane D read the prompt field of these 7 tasks in `v4/registration/WP17-wordings-v2/site-wp17-v2.json` (0e3c83dd…) at 2026-11-19T04:08:15+11:00, after the 21 s2 runs were done (eval_v4/DEV-EXPOSURE.md, entry 2026-11-19T04:08:07+11:00, written before reading), and nothing else of that file; no s2 W4–W10 run result, record, verdict or evidence. i27-s2-w4's truth block was printed on 2026-11-18 (disclosed in DEV-EXPOSURE.md); nothing here uses it. Every wording keeps 0.4 kg, and every constraint of the base that has a span found a verbatim span, so no sheet was stopped.

Each sheet is the frozen dev-set sheet i27-s2-w1 (file sha256 922f1fa4…; its W2 / W3 differ from W1 only in task id, text and spans) field by field: `schema`, `bindings`, `locked_physics`, `allow_unsupported`, `expected_behavior` (N/A / N/A) and every constraint field but `span` (ids, kinds, subjects, value, tolerance, units, ranges, sources). The two height constraints (`source_support.top_height` `default:table_top` [0.72, 0.76] m, `target_support.top_height` `default:tool_cart_deck` [0.8, 1.0] m) have no span and are copied unchanged. Replaced: `task_id`, `text` (the WP17 prompt verbatim), `text_sha256`, each `span` (a verbatim phrase of the new text for the same constraint), `authored_by` "Lane D (derive tool c273535), 2026-11-19". Tool: `tools/wp17_sheets/derive.py` (drafts made at c273535, whose `tools/wp17_sheets` tree is 64fc9927…, the tree of the derive commit 19b141b on main; frozen with its `--freeze` at 87cadc0, whose `tools/wp17_sheets` tree is 26606e41…, the tree of 8d5f7a3 on main, after re-deriving each draft byte for byte; c273535 and 87cadc0 are pre-rebase ids); it reproduces the 14 v1.2 WP17 sheets byte for byte from their bases, and each sheet here passes its `--check` against the base (only the replaced fields differ) and differs from its reviewed draft (`/mnt/cold/scenelab-isarc27/eval_v4/item-sheets/wp17s2-drafts/`) only in `reviewed_by` and `frozen_sha256`. Reviewed independently (r1): Lane H the text, text_sha256 and spans, 2026-11-19 (`lane-h/reviews/WP17-v1.3-excerpt/CHECK-wp17s2-H-excerpt.md`, sha256 7f1565825d414dd1b3ecbe2dd40c6d728b8ed55bcfb726b51de113132fdc74a9; excerpt reviewed: `eval_v4/item-sheets/wp17s2-H-excerpt.md`, 1dd9fac8b49c1af6ac69890e499a57f0ec58349fe7744e1107eaa7ae20977105); Lane E the derivation, 2026-11-19 (`v4/lane-e-checks/R308-wp17s2-sheets-derivation-E.md`, sha256 02fe7c425955665fc70cc8bec8de77c499bebc3789e17acba026667e1c6ef202; input: `eval_v4/item-sheets/wp17s2-E-derivation.md`, fecaaf43b5021c88d16b8be451405e8c0c6d01adea93454279c71ee5513ab538); both passed. `reviewed_by` names both reviews; `frozen_sha256` = `eval_v4.constraints.sheet_sha256` of the sheet; `SHA256SUMS` lists the frozen files (frozen 2026-11-19). Lane D kept the w8 `pick_object.class` span "can" (the class span names the object; the mass has its own span "0.4 kg"), not Lane H's optional "0.4 kg can".

| Task id | Base (every field but the replaced ones) | Spans (constraint id: span) | File sha256 | Status |
|---|---|---|---|---|
| i27-s2-w4 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "oil can"; pick_object.mass: "0.4 kg"; source_support.class: "material table"; target_support.class: "counter of the tool cart" | `9f4f1d635b7cc370fbfe524a1e8194e07ffc6552af85613b2ff85a573a0b77d4` | reviewed (H, E r1), frozen (`49c0799fc99e…`) |
| i27-s2-w5 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "can of oil"; pick_object.mass: "0.4 kg"; source_support.class: "the table"; target_support.class: "tool cart counter" | `51ec06ae384ba48011bba3599dbb3345f43acfff11561a4352d58002b18d9fed` | reviewed (H, E r1), frozen (`ba1b6699591e…`) |
| i27-s2-w6 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "oil can"; pick_object.mass: "0.4 kg"; source_support.class: "material table"; target_support.class: "tool cart's counter" | `c4be67b39b989b1ff4bb5dfe8e33a0f7ff5e7fc3f2f1a37c1a8c2fe6b3377df6` | reviewed (H, E r1), frozen (`10fc0f65c296…`) |
| i27-s2-w7 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "oil can"; pick_object.mass: "0.4 kg"; source_support.class: "staging table"; target_support.class: "counter on the tool cart" | `1eb8b2953a450a0231509bf6edd5a9d873793caf76ee49a29dcdd08a3ef4eb54` | reviewed (H, E r1), frozen (`b81458ea7539…`) |
| i27-s2-w8 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "can"; pick_object.mass: "0.4 kg"; source_support.class: "material table"; target_support.class: "tool cart counter" | `5d0cae97b1f0a2c6e58a6af68e8e6277c47213a3f8aa432d6d8b6b5e0638d725` | reviewed (H, E r1), frozen (`fb0a75dd8e06…`) |
| i27-s2-w9 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "oil can"; pick_object.mass: "0.4 kg"; source_support.class: "material table"; target_support.class: "tool cart counter" | `d7341702c66399b1537a3a8390ad4b3c87265f1008dfbc49b3376edc43d4c731` | reviewed (H, E r1), frozen (`6a11c5105c21…`) |
| i27-s2-w10 | i27-s2-w1 | robot.class: "Jackal arm"; pick_object.class: "oil can"; pick_object.mass: "0.4 kg"; source_support.class: "the table"; target_support.class: "tool cart's counter" | `8c9bf53861036c955d035205f62e2ff9c056027345bcd58af45c34e33867e208` | reviewed (H, E r1), frozen (`fd2be227778d…`) |

Wording notes (no sheet changed for them; none changes a number, a unit or what is encoded):

- w5 "can of oil" for the oil can (as W2's "can of cleaner"); w8 says only "can" (no "oil"); every object phrase binds `pick_box` (SOURCES: the only graspable prop class).
- w5 and w10 name the source only as "the table" (as W2); w7 "staging table" (as W3); the rest "material table".
- Target: "counter of the tool cart" (w4, as W2), "tool cart's counter" (w6, w10; W3 has "tool cart's counter top"), "counter on the tool cart" (w7), "tool cart counter" (w5, w8, w9, as W1); all bind `counter` / `tool_cart_counter` with `default:tool_cart_deck`.
- Places ("laydown area", w8 "laydown yard") are not encoded (SOURCES).
- The s2 runs used the real-table-height template (U119 / R306); the WP17 truth is unchanged and the sheets copy the base's default height ranges unchanged, as for v1.2. 13 of the 19 hook runs have no evidence launch (PM R315): eval_v4 writes 「没有证据」 for them; the sheets play no part in that.
