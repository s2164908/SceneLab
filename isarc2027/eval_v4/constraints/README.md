# Constraint sheets (`eval_v4/constraints/v1`)

One JSON file per task wording, named `<task_id>.json`: the 36 dev-set wordings are stored, reviewed and frozen
(2026-11-08); `SHA256SUMS` lists the sha256 of every sheet file. v1.2 adds the 14 WP17 wordings `i27-s5-w4..w10` and
`i27-s8-w4..w10` (not dev-set tasks; each its base W1 sheet with the new text and spans), drafted 2026-11-12,
reviewed by Lane G and Lane H and frozen 2026-11-13 (`SOURCES.md`, WP17 section). v1.3 adds the 7 WP17 s2
wordings `i27-s2-w4..w10` (not dev-set tasks; each the base sheet `i27-s2-w1` with the new text and spans, made by
`tools/wp17_sheets/derive.py`), drafted, reviewed by Lane H and Lane E and frozen 2026-11-19 (`SOURCES.md`, last
section). Load one with
`eval_v4.sheets.load_sheet_for_task(task_id)`, which checks it against `SHA256SUMS` and returns the file's sha256.
A changed sheet is a new version: re-review, re-freeze, rewrite `SHA256SUMS`.

A sheet ties each phrase of the task text to something the verifier can check:

- `schema`: `"eval_v4/constraints/v1"`; `task_id`; `text` (verbatim task text); `text_sha256` (sha256 of `text`, UTF-8).
- `bindings`: named roles in the scene (`^[a-z][a-z0-9_]*$`). Each has `catalogue_classes` (non-empty list),
  and optionally `role` (`dynamic`, `kinematic`, `static`, `actor`) and `hazard` (boolean).
- `constraints`: each has `id` (starts with `<subject>.`), `kind` (`class`, `size`, `mass`, `distance`, `drop`),
  `subject` (a binding name) and `source`. `source` is `text` (then `span` must occur verbatim in `text`),
  `default:<name>` or `capability:<name>` (no `span`). Kind `class` carries no number. Other kinds carry exactly
  one of `value` (optional `tol` >= 0) or `range` `[lo, hi]`, and `unit` (`m`, or `kg` for mass).
  Kind `distance` also requires `measure`: `along_route` (FAITH.distance, DN-3) or `lateral` (signed perpendicular
  offset from the robot's commanded route line, left negative, right positive; DN-4). Other kinds take no `measure`.
- `locked_physics`: `<binding>.<field>` with field in mass, friction, bounciness, density, drag; or `robot.<field>`.
- `allow_unsupported`: bindings exempt from the support check.
- `expected_behavior`: `hazard` and `control`, each one of STOP, SLOW, CONTINUE, NEAR_STOP, N/A (every legacy sheet);
  or, for a WP5 template wording (G WP5-templates-v1 §1.7), a reference `{"file", "sha256", "key"}` to G's labels file:
  `file` = `wp5_templates_labels_v2.json`, `sha256` = `77b7e6617e26c91088dcafef3a0834c46501bbd66b23619fede6629a881be7b7`
  (WP5-templates-DEVIATIONS D3), `key` the cell: `template` (PX-1, RESUME, GE-1) and `runtime` (frozen, v4), plus
  `rho0` for a PX-1 v4 cell, `cell` (R-1, R-2, R-1F, R-2F) for RESUME, optionally `v_cmd_m_s` (cross-checked against the
  run's job.json, DN-1; never a constraint). The frozen runtime has no rho0. eval_v4 takes the cell key from here; a
  runner-supplied cell that disagrees is refused (templates.cell_from_sheet).
- `authored_by`, `reviewed_by` (null until reviewed), `frozen_sha256` (null until frozen; then it must equal the
  sheet's sha256 computed with `frozen_sha256` set to null, canonical JSON).

Unknown keys are errors. Validate with `uv run python -m eval_v4 validate-constraints FILE...`.

## Conventions of the stored sheets (Task 4)

The schema does not carry notes; the sources of every choice below are in `SOURCES.md`.

- **Constraint ids name the quantity** after `<subject>.`: `class`; `mass` (body mass), `payload_mass` (robot's carried
  load); `top_height` (support top above the ground top); `height` (hurdle top above the ground); `depth_along_route`
  (hurdle extent along the route); `length_along_route` (water extent along the route, "across" / "wide");
  `depth` (water: surface to bed); `width` (bridge deck, across the route); `distance` (`measure: along_route`,
  FAITH.distance: along the commanded route to the first contact of the robot's swept corridor with the hazard, from
  the robot origin or its front-most collider point, DN-3); `start_lateral` / `end_lateral` (`measure: lateral`:
  where the pedestrian starts and ends, signed offset from the route line); `drop` (cliff: ground top at the edge to
  the level below); `drop_height` (ball: initial bottom above the support top below it).
- **Tolerance of a stated number** is half a unit in its last written digit ("15 m" -> 0.5, "3.5 m" -> 0.05,
  "0.30 m" -> 0.005, "0.4 kg" -> 0.05). "crosses ahead" is `range [0, 1000]` m. No speed is ever a constraint (DN-1).
- **Bindings** use the catalogue classes seen in the dev set (body ids of the build manifests and job.json scenes);
  hazard bodies (ids `hazard_<n>`) are bound by their kind (`cliff`, `water`, `bridge`, `hurdle`), which is the
  manifest body's `role` and the `as_built.hazards[].kind`. `role` is the class `eval_v4.scene_physics.classify_body`
  gives the bound body, not the raw manifest role: `actor` for robots and every actor of a non-prop kind (Jackal,
  humanoid, car, pedestrian; also the static Jackal of the ball drop, a robot id); `dynamic` for a dynamic prop (a
  `bodies` body with manifest role `dynamic`, e.g. `pick_box`, or a prop actor such as the dropped ball);
  `kinematic` for a kinematic prop (any other `bodies` body: the builder makes `static` bodies kinematic, e.g. table,
  counter, shelf, container, steel pipe, obstruction; or a prop actor with role `kinematic_actor`). `static` is not
  used by the stored sheets. Hazards and the ground carry no role.
- **Defaults** come from `eval_v4/defaults/dimensions.json` (`default:table_top`, `default:tool_cart_deck`) and are used
  only where the text gives no size; a counter, shelf or container has no default in v1.
