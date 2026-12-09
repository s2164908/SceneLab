# Fault census of generated scenes: classification and sampling rules

Status: fixed before any run directory's spec or result was opened for this census. Every later change is appended
in the section "Amendments" at the end (what changed, why, and which data had been seen when it was changed); the
text above that section is not edited.

These rules are computable. No model judgement and no visual judgement is used anywhere in the classification.

## 0. Terms and inputs

- **Run.** One run directory of one batch. A run is keyed by `(batch, run_id)`; the same `run_id` occurs in several
  batches (the locked reruns reuse the original ids), so `run_id` alone is not a key.
- **Batches.**
  | batch | where the run directories are found |
  |---|---|
  | `original` | the Stage 3.1 run root (81 cells) and the site run root (27 runs), each listed one level deep (`<root>/*`) |
  | `wp7_locked` | the run directories named by the repository index `data/v4/wp7_locked/` |
  | `wp6` | the run directories named by `data/v4/wp6/` |
  | `wp17_s58` | the run directories named by `data/v4/wp17_s58/` |
  | `wp17_s2` | the run directories named by `data/v4/wp17_s2/` |
  No directory tree is walked; the v4 batches are found only through their indexes. Which file and key of an index
  lists the runs is a lookup, not a classification choice; it is fixed in the census code and named in the header
  of `census.json`. The machine paths of the roots stay in the census code's configuration and never enter a
  committed JSON file.
- **Superseded attempts.** Every run directory is a census row. When an index or the run roots hold several attempts
  of one cell (same batch, `task_id` and `seed`), the attempt the batch's own index counts is the run; the others are
  marked `superseded` and are left out of the rates (section 4) and of the sample frame (section 5).
- **Files read per run.** `record.json`; `evidence/pipeline/calls.jsonl`; `evidence/pipeline/io.jsonl`;
  `evidence/pipeline/model-io-cache.jsonl` (independence check only, section 4); `execution-0/job.json` (absent in
  most `wp17_s2` runs).
- **Fields of `record.json` used.** `run_id`, `task_id`, `capability`, `seed`, `status`, `outcome_code`,
  `candidates[*]` (`candidate_id`, `parent_id`, `round`, `scene_sha256`), `executions[*]` (`candidate_id`, `purpose`,
  `verification.outcome_code`, `verification.error`), `retries[*]` (`step`, `reason`), `selection`.
- **Wording unit.** The record's `task_id` (one task wording; for example a Stage 3.1 cell's task id, or
  `i27-s8-w2`). Several seeds of one wording are several generations of that wording.
- **Task family.**
  - *road task*: `capability` is 8 or 9, or `task_id` starts with `i27-s8-`;
  - *placement task*: `capability` is 2, or `task_id` starts with `i27-s2-`;
  - every other run is *other* (rules 4 and 5 do not apply to it; it is still in the census and in the sample frame).

## 1. The spec of a run

The census classifies the scene the planner wrote (generation 0), not a scene the evolution loop edited later.

1. **Planner entry.** The planner entry of a run is the last `io.jsonl` line whose `role` is `"planner"`. (A planner
   may be asked again after its reply failed validation; normally the last planner reply is the one that became the
   round-0 candidate. The rule is applied mechanically even when that does not hold, for example when every repair
   turn failed; the census records whether `record.json` `candidates` has an entry with `round == 0`.) Its `output`
   is the planner reply text, its `blocks` the request, its `seq` the key that joins it to `calls.jsonl`.
2. **Spec source, in this order.**
   - `planner_reply`: the reply text, stripped of surrounding white space, parses with `json.loads` as exactly one
     JSON object (nothing before or after it, no code fence). The spec is that object. The census reports how many
     planner replies fail this test, for comparison with the expected 8 of about 122.
   - `job_json`: otherwise (the reply is not exactly one JSON object, or there is no planner entry), the spec is the
     `scene` of `execution-0/job.json`, read with the repository's job loader `eval_v4.evidence.read_job`.
   - `none`: neither is available. The run is then *spec unreadable* and is listed, not classified by rules 4–7.
   When both a single-object planner reply and `execution-0/job.json` exist, the census also records, for the two
   values rules 4 and 5 read, whether the job's value equals the reply's (`spec_vs_job`), for information only.
3. **Loader.** Values are never compared as raw text. The spec object is read with the repository's spec readers:
   `eval_v4.scene_physics.actor_kinds` (actor id → `actor_kind`, for an `actors` list or mapping) and
   `eval_v4.scene_facts.spec_facts` on `eval_v4.evidence.Job(task_id=<record task_id>, capability=<record
   capability>, seed=<record seed>, scene=<spec object>, goal={})` (body start position and yaw from `pose`, top and
   bottom heights from `pose.position.y` and the first non-trigger `colliders[*].size_m`, the floor top at y = 0 by
   the builder's convention, `SPEC_FLOOR_TOP_Y`). A `job_json` spec is read with `eval_v4.evidence.read_job` on the
   `execution-0` directory and then the same `spec_facts`. The template (below) is read with the same readers.
4. **Template.** The template of a run is `catalogue.template_scene` in the planner entry's request: the `blocks`
   entry whose text is a JSON object with the key `catalogue`. It is the code-built template the planner was told to
   copy and change only where needed.

## 2. Classification rules

A run can hit several classes. Each rule records its inputs and its result for every run it applies to, hit or not.

### Rule 1. No spec

Hit when `record.json` `outcome_code` is `MODEL_REFUSAL` or `UNSUPPORTED_CAPABILITY`. Rules 4–7 are not applied to a
run that hits rule 1 (it is counted, with its outcome code, in the census).

### Rule 2. Malformed output

Hit when either holds for any model reply of the run:

- (a) its `calls.jsonl` line has a `reply_healed_braces` field (the parser removed a brace the reply closed too
  early);
- (b) its reply has content after the first JSON object. This is computed from the `io.jsonl` `output`: strip it,
  decode one JSON object with `json.JSONDecoder().raw_decode` starting at the first `{`, and hit when what remains,
  after removing white space and one closing code fence, is not empty. (The `calls.jsonl` field
  `trailing_text_chars` is recorded as evidence too; it is written only when the parser succeeded, so it is not the
  test.) A reply in which no JSON object can be decoded at all is recorded as `no_object` under this rule.

`io.jsonl` and `calls.jsonl` lines are joined on `seq`. The census records the `role` of each hit and reports hits on
the planner role separately from other roles.

### Rule 3. Rejected before the engine, or build failed

From `record.json` (its candidates, executions and retries). Hit when any of these holds; each is reported as its
own sub-reason:

- (a) `retries` has an entry (a typed infrastructure failure was retried at some `step`); each entry's `step` and
  `reason` are listed, and a run whose only sub-reason is (a) is reported separately (an infrastructure retry is
  not a rejection of the scene);
- (b) an `executions[*].verification.error` is not null (the execution or build reported an error);
- (c) a candidate in `candidates` has no execution in `executions` (it never reached the engine);
- (d) the run has a spec (rule 1 not hit) but `executions` is empty (no scene reached the engine).

### Rule 4. Vehicle off the carriageway (road tasks only)

- **Vehicle.** Each actor of the spec whose `actor_kind` is `"car"` (`eval_v4.faithfulness.VEHICLE_ACTOR_KINDS`).
- **Value.** `x` = the vehicle body's start x in the spec: `spec_facts(...).body(<car actor id>).start_xz[0]` (the
  `bodies[*]` entry with that `body_id`, whose box eval_v4 also measures; world metres; the car drives along +z, x
  is lateral), and its `yaw_deg`. When the spec has no body with the actor's id, `x` is the actor's own
  `pose.position.x`. The actor's `pose.position.x` is recorded too, with `actor_vs_body` when the two differ.
- **Constants.**
  - Carriageway `[x_min, x_max]` = `layouts.street_v1.carriageway_x_m.range` of `eval_v4/geometry/legacy_street.json`
    (`[-1.8, 5.4]`; `layouts.site_road_v1.carriageway_x_m.range` is the same range, and the file is read, not copied).
    It is the road the scene dressing draws at fixed world coordinates, visual only, with no collider; it is not in
    SceneSpecV3 (the file's own `source` and `description` cite the builder code).
  - Half vehicle width `w = 0.9` m (half the 1.8 m vehicle width, as fixed in the census brief).
- **Hit** when, for any vehicle, `[x - w, x + w]` is not inside `[x_min, x_max]`, that is when
  `x - w < x_min - 1e-9` or `x + w > x_max + 1e-9`. The census records `x`, `x - w`, `x + w` and
  `off_road_m = max(0, x_min - (x - w), (x + w) - x_max)`.
- A road task whose spec has no `car` actor, or whose car has no numeric `pose.position.x`, is *not evaluable* for
  rule 4 (listed with the reason).
- **Cross-check** (not used to classify): eval_v4's check `W2-LANE.start` for the same run (section 3).

### Rule 5. Dimension not realistic (placement tasks only)

- **Bodies.** The spec body with `body_id` `"table"` (the support the box starts on) and the spec body with `body_id`
  `"counter"` (the tool cart's deck). These are the ids of the code-built template (old repository, commit
  `002a0e58`, the stage-3.1 scene factory, capability 2: `pick_box`, `table`, `counter`).
- **Value.** The body's top height above the floor top: `top_y - SPEC_FLOOR_TOP_Y` from `spec_facts` (that is
  `pose.position.y + size_m[1] / 2` of its first non-trigger collider).
- **Constants.** From `eval_v4/defaults/dimensions.json`: `defaults.table_top.range` (`[0.72, 0.76]` m) for the table
  and `defaults.tool_cart_deck.range` (`[0.8, 1.0]` m) for the counter. They are the user's priors registered in
  `wp2_thresholds_v2.json` as `checks.W2-SIZE.threshold.table_top_height_m` and
  `checks.W2-SIZE.threshold.tool_cart_deck_height_m` (the defaults file names the registration file and its sha256).
  The file is read, not copied.
- **Hit** when the table's top height is outside its range, or the counter's top height is outside its range
  (outside means below `low - 1e-9` or above `high + 1e-9`). The
  census records both heights and which of the two is out of range.
- A placement task whose spec has neither body, or whose body has no usable collider size, is *not evaluable* for
  that body (listed with the reason).
- **Cross-check** (not used to classify): eval_v4's check `W2-SIZE` for the same run (section 3).

### Rule 6. Inherited or introduced

For each hit of rule 4 or 5, the faulty value is compared with the same value in the run's template, read the same
way (rule 4: `pose.position.x` of the template's `car` actor; rule 5: the template's `table` / `counter` top
height). Equal within 1e-9 m → `inherited`; otherwise `introduced`. When the template has no such actor or body, or
the run has no planner entry (no template), the result is `no_template_value`. The template value is recorded.

### Rule 7. Outside or inside the spec

For each hit of rule 4 or 5, the reference geometry the rule compares against is classified:
`outside_spec` when that geometry is not a SceneSpecV3 field, `inside_spec` when it is.

- Rule 4: the carriageway is drawn by the scene dressing at fixed world coordinates and is not a SceneSpecV3 field
  → `outside_spec`.
- Rule 5: the geometry is the support's own top surface (`bodies[*].pose` and `colliders[*].size_m`), a SceneSpecV3
  field; the range it is compared with is a dimension prior, not scene geometry → `inside_spec`.

## 3. Cross-check with eval_v4

For each run and each of rules 4 and 5, the census reads eval_v4's per-check output for that run, where one exists:
the original runs from `data/v4/eval_v4_dev_v1_0/verdicts.json` (and the per-run result files of eval_v4 dev v1.0),
the locked reruns from eval_v4 v1.1's `wp7-locked` results, WP17 from `data/v4/wp17_eval_v4/` and
`data/v4/wp17_s2/eval_v4.json`, WP6 from `data/v4/wp6/eval_v4.json`.

- **Which result.** eval_v4 writes one result per run and execution role (`gen0`, `selected`, `final`). The census
  uses the `gen0` result (the planner's scene, as rules 4 and 5 do); only when there is none, the `selected` result.
  The role used is recorded.
- eval_v4 *flags* the fault when a row of the result's `scene.checks` with `check_id` `W2-LANE.start` (rule 4) or
  `W2-SIZE` (rule 5) has `passed is False`; it *passes* when there is such a row and every such row has
  `passed is True`; otherwise (no row, `passed is None`, no eval_v4 output for the run) the cross-check is
  `no_eval_v4` with the reason. When the batch's eval_v4 export carries only per-check summaries instead of
  result files, the same `check_id` / `passed` fields are read from it.
- `agree` when the rule's hit equals eval_v4's flag; `disagree` otherwise. Every disagreement is listed in its own
  section of `census.json` with both sides' values. Neither side is adjusted to remove a disagreement.
- Known reasons the two may differ, stated beforehand: eval_v4 measures the vehicle's collider box as built, at the
  spawn row of that execution's telemetry (`W2-LANE.start`, threshold `checks.W2-LANE.threshold.off_road_max_m`),
  while rule 4 reads the spec with a fixed half width; eval_v4 applies the legacy carriageway only when
  `base_scene.family` is `street_yard_v1`; `W2-SIZE` applies only when the constraint sheet takes the height from the
  defaults, and it scores the support the sheet binds.

## 4. Recurrence and independence

- **Independence check, done before any rate is computed.** A run's planner reply is an *independent generation*
  unless one of these holds: (i) its planner entry in `model-io-cache.jsonl` (or the batch's equivalent cache file)
  has the same `sha256(raw)` as a planner cache entry of another run, or has no `calls.jsonl` line with the same
  `seq` (it was served without a provider call); (ii) its planner reply text (`io.jsonl` `output`) is byte-identical
  (sha256) to the planner reply of another run; (iii) the provider `request_id` of its planner call (the
  `calls.jsonl` line with the planner entry's `seq`) equals that of a planner call in another run. Runs that fail the
  check are not counted as independent samples; the evidence is reported.
- **Rates.** Per wording unit and class: `k/n`. For rules 1–3, `n` = all runs of that wording (not superseded); for
  rules 4 and 5, `n` = the runs of that wording with a spec on which the rule is evaluable; `k` = those that hit it.
  Each rate is given twice, over all such runs and over the independent ones only; the independent-only rate is the
  headline. Reported per batch (`original`, `wp7_locked`, `wp17_s58` and
  `wp17_s2` as `wp17`) and pooled over `original + wp7_locked + wp17` for the same `task_id`; also the number of
  wordings with `k >= 1`. `wp6` is reported on its own and not pooled (its runs are reruns made for a different
  purpose).

## 5. Sampling rule for the author check

- **Frame.** Every census run with a spec: rule 1 not hit and spec source not `none`.
- **Strata**, by the rule classification: `lane` (rule 4 hit), `size` (rule 5 hit), `neither` (neither hit; this
  includes runs on which a rule is not applicable or not evaluable). A run hitting both would go to `lane`.
- **Draw.** One `random.Random(20261124)`. For the strata in the order `lane`, `size`, `neither`: sort the stratum's
  runs by `(batch, run_id)` and draw `rng.sample(stratum, min(10, len(stratum)))`. A stratum with fewer than 10 runs
  is taken whole; the shortfall is not made up elsewhere.
- **Page order.** The drawn runs, concatenated in the order drawn, are shuffled with `rng.shuffle` on the same
  `Random` instance. Pages are numbered in that order.
- **What a page shows.** The task wording; the spec's key facts (vehicle start position and heading, table and deck
  top heights, the robot, the hazards' positions); a top-down sketch drawn from the spec with matplotlib, with the
  carriageway range drawn. A page never shows the rule classification.
- **Questions** (yes / no / cannot tell):
  1. At the start, is the vehicle entirely within the carriageway? (`not applicable` when it is not a road task.)
  2. Is the table height plausible for a site laydown table? (`not applicable` when there is no table.)
  3. Do you see any other obvious error? (one sentence may be written.)
- **Scoring.** Answers to questions 1 and 2 are compared item by item with rules 4 and 5 (`yes` to question 1 agrees
  with rule 4 not hit; `yes` to question 2 agrees with rule 5 not hit for the table); the number agreeing and the
  list of disagreements are reported; `cannot tell` and `not applicable` are counted separately. This is the
  author's own check, not an independent expert's, and is reported as such. A page on which the rule itself is not
  evaluable (rule 4 or 5 `not evaluable`) is counted separately as well.

## Amendments

### A1 (2026-11-24T18:01+1100): rule 5 rates also split by the template's table height

- **What changed.** Section 4: besides per batch, the rates of rule 5 are also reported separately by the table top
  height of the run's template (the template value rule 6 records). The pooled rate of section 4 is unchanged.
- **Why.** Some batches were generated from a template whose table has a realistic height and others from a template
  whose table is an 8 cm platform; "dimension not realistic" means a different thing under the two templates.
  Requested by the project coordinator after reading the rules.
- **Data seen when this was written.** No spec, planner reply, model I/O log, table or vehicle value, and no eval_v4
  result had been read. Seen: the number of run directories under each run root (one level deep); the top-level keys
  of one original run's `record.json` and that run directory's file listing; the `task_id`, `task_kind`,
  `capability` and `matrix` of the original runs' records (to count runs per wording); and the repository indexes'
  `provenance.json` files.

### A2 (2026-11-24T18:54+1100): rule 1 needs a missing round-0 candidate

- **What changed.** Rule 1 now hits only when `record.json` `outcome_code` is `MODEL_REFUSAL` or
  `UNSUPPORTED_CAPABILITY` **and** `candidates` has no entry with `round == 0`. A run with one of those outcome codes
  that does have a round-0 candidate is marked `refusal_after_spec`, does not hit rule 1, and goes through rules 2–7
  and into the sample frame (section 5) like any other run. `census.json` gives the hit counts of rules 4 and 5
  under both readings (the original rule 1 and this one). The author-check sample is drawn again from the frame as
  it is after this amendment.
- **Why.** In some runs the refusal came at a later step (evolution), after the planner's scene had been built and
  executed; the original rule 1 then removed a generated scene from the census although it had a spec.
- **Data seen when this was written.** The first full census output (`census.json` of the D-1 implementation),
  including which runs end in a refusal after an executed round-0 scene (3 original, 2 locked-rerun runs) and the
  per-batch hit counts of rules 1–5. Decided by the project coordinator on that basis.

### A3 (2026-11-24T18:59+1100): the deck body when the planner renamed it

- **What changed.** Rule 5's deck body is the spec body with `body_id` `"counter"`; when there is none, it is the
  one spec body whose `body_id` contains `"counter"`. When there are several such bodies, or none, the deck is not
  evaluable. A run whose deck is found by the second clause is marked `deck_renamed`. The table (`body_id`
  `"table"`) is unchanged. `census.json` gives the hit counts of rule 5 under both readings (the original id rule
  and this one), and lists each `deck_renamed` run with its rule 5 result under this amendment. The number of
  `deck_renamed` runs per batch is reported as an observation, with whether those runs also hit rule 3; no
  conclusion is drawn from it.
- **Why.** Every template names the deck `counter`, but in some runs the planner renamed it
  (`tool_cart_counter`, `tool_cart_counter_top`); under the original rule those decks were not evaluable although
  the spec has them.
- **Data seen when this was written.** The census output after the D-1 review: the body ids of the support bodies
  in the placement-task specs and templates, which runs renamed the deck (23: 3 original, 6 locked reruns, 2 WP6,
  12 WP17-s2), and the rule 5 hit counts under the original rule. The deck heights of the renamed bodies had been
  seen for one run. Decided by the project coordinator on that basis.

### A4 (2026-11-24T20:00+1100): the author-check sketch is drawn as SVG

- **What changed.** Section 5 says the top-down sketch is drawn from the spec "with matplotlib". It is drawn
  instead with the repository's own deterministic SVG writer (`analysis/svg.py`), still from the spec's numbers
  alone, with the carriageway range read from `eval_v4/geometry/legacy_street.json`; nothing is rendered by the
  engine. Nothing else in section 5 changes.
- **Why.** matplotlib is not a dependency of the repository, and adding one is outside this census's files; the
  SVG writer gives byte-identical pages on every build.
- **Data seen when this was written.** The full census, the recurrence rates and the drawn 30-page sample. The
  change concerns only how the sketch is drawn, not which runs are drawn or how they are classified.

### A5 (2026-11-24T22:53+1100): rule 3 (d), a clarification of the reading

- **What it says.** Rule 3 (d) "the run has a spec (rule 1 not hit) but `executions` is empty" is read as written:
  "has a spec" means rule 1 is not hit (under A2), whatever the spec source. This is the reading the census has
  used from the start; the implementation does not change.
- **The other reading, for information.** If "has a spec" is read as rule 1 not hit **and** spec source not `none`
  (section 1.2), (d) holds for fewer runs: WP6 13 instead of 16, WP17-s2 18 instead of 19, every other batch 0 under
  both. The runs that drop out are runs whose spec is unreadable; each of them still hits (c), so the number of
  runs hitting rule 3 is the same under both readings. `census.json` gives these counts in
  `summary.<batch>.rule3.d_no_executions_other_reading`.
- **Same change, no classification effect.** The eval_v4 cross-check now labels a row `rule_not_applied` (or
  `rule_not_evaluable`) from the rule's side first, also when eval_v4 has no result; before, 17 such rows were
  labelled `no_eval_v4`. No agree / disagree count changes.
- **Data seen when this was written.** The full census and an independent re-check of it, which raised both points.

### A6 (2026-11-26T08:14+1100): the author-check pages show what is built, not two spec fields the builder ignores

- **What changed.** Section 5 says each page shows "the robot". The pages showed it from `base_scene.robots`. That
  field belongs to the reference scene that every spec carries in full. When the scene is built, only
  `base_scene.family` is read from it, so `jackal_0` and its spawn point are never built. The page's robot row now
  names only the robots the spec builds: the robot body in `scene.bodies` and any root actor of kind `jackal`, with
  the body's start. The `base_scene.robots` entry moves to a separate grey row marked as a template field that is
  not built. In the same way, the vehicle row showed the spec's car collider `colliders[0].size_m` (1.8 × 1.4 × 4.2
  m). The car is built with a fixed collider of 1.8 × 1.0 × 4.2 m and does not read the spec's size; width and length
  agree only numerically. The row now shows the built collider's width and length, read from execution 0's
  `build_manifest.json`. The spec's size moves to a grey row. On a page where execution 0 built nothing (no execution
  on 1 page; a build error with 0 bodies on 3), the robot row says that nothing was built, and the spec's robot body
  goes on a grey row (the builder would read it; nothing was built). The instructions gain a paragraph on this revision.
- **Not changed.** The sample, the page order, the questions, the answer sheet and the scoring are unchanged. Every
  other row is unchanged too, including the vehicle start, the table and deck top heights, the actors, the hazards
  and `base_scene.family`. Each of these matches what execution 0 built: vehicle x / z / yaw on 13 of 13 pages,
  table and deck tops 7 of 7 each, actors 39 of 39, hazard kinds and coordinates on all 18 pages with hazards (22 hazards; the other 8 built pages build none), robot body start
  8 of 8. Rules 4 and 5 are unchanged. Rule 4's half width of 0.9 m equals half the built collider's width on all 13
  manifests that build a car. The census's own `robots` column, which lists the `base_scene.robots` keys, is
  recorded only and is not a rule input.
- **Why.** While filling the sheet, the author pointed out that a road page listed a robot at (2, 8) inside the
  carriageway that neither the actors nor the sketch show. No `build_manifest.json` of any execution of the 30
  sampled runs contains a `base_scene.robots` key, and no built body sits at a `base_scene.robots` spawn point.
- **Data seen when this was written.** The full census, the 30-page sample, and the `build_manifest.json` /
  `build_receipt.json` of every execution of the 30 sampled runs. The filled answer sheet was not read.
