# eval_v4

An independent, offline evaluator of simulation runs (Lane D, DESIGN v1.7 `5f44ce7b…` §1.2, §2.1–§2.6). It reads the
v3 evidence directories of a run and the frozen inputs listed below, never the old verifier's source, predicates or
metrics. The only verify_v3 fields it reads are the run-level verdict fields of ruling R-T9a, in the adjudication layer
(`adjudicate.py`).

## v1.3 (data only: the WP17 s2 sheets; PM R308)

v1.3 (`__version__` 1.3.0) differs from v1.2 (tag `eval-v4-v1.2`, 3e05b01) in data only. No rule or other code
changed; the source sha256 differs only through the version string.

- **Added:** 7 constraint sheets, `constraints/i27-s2-w4.json` .. `i27-s2-w10.json`, and their `SHA256SUMS` lines.
  They are the WP17 s2 wordings (WP17-wordings-v2; their prompt field read by Lane D 2026-11-19, after the 21 s2 runs,
  PM R308, logged in DEV-EXPOSURE.md). Each is the base sheet `i27-s2-w1` (bindings, constraint values, units,
  tolerances, the two default height ranges, expected_behavior, locked_physics, allow_unsupported) with the new
  `task_id`, `text`, `text_sha256` and spans, made by `tools/wp17_sheets/derive.py`. Sources and spans:
  `constraints/SOURCES.md`, last section.
- **Reviewed and frozen (2026-11-19).** Both independent reviews (r1) passed:
  - Lane H, the text, text_sha256 and spans, 2026-11-19:
    `lane-h/reviews/WP17-v1.3-excerpt/CHECK-wp17s2-H-excerpt.md`, sha256
    `7f1565825d414dd1b3ecbe2dd40c6d728b8ed55bcfb726b51de113132fdc74a9`;
  - Lane E, the derivation, 2026-11-19: `v4/lane-e-checks/R308-wp17s2-sheets-derivation-E.md`, sha256
    `02fe7c425955665fc70cc8bec8de77c499bebc3789e17acba026667e1c6ef202`.

  Every sheet's `reviewed_by` names both reviews, `frozen_sha256` is `constraints.sheet_sha256` of the sheet, and
  `SHA256SUMS` lists the frozen files. Each frozen file passes `derive.py --check` against the base and differs from
  its reviewed draft only in `reviewed_by` and `frozen_sha256`. Each result names the sheet's sha256 in
  `inputs_sha256.constraint_sheet`.
- **Why v1.2 cannot score these task_ids.** A record-form run takes its sheet from the package's own
  `eval_v4/constraints/` by its task_id; v1.0 .. v1.2 have no sheet for i27-s2-w4 .. w10, so such a run would be
  scored without a constraint sheet (the safety layer, for one, is then not_evaluable: "no constraint sheet in the
  context").
- **The 21 s2 runs (PM R315).** The 6 runs with an evidence launch are scored. The 13 hook runs without an evidence
  launch are not scored: their eval_v4 column is 「没有证据」, and the converter (tools/eval_v4_adapters, wp17s2)
  excludes them as `no_evidence_launch`. The 2 MODEL_REFUSAL runs are unscored records.
- **Table note (R308).** s2 W1–W3 are scored with v1.2, W4–W10 with v1.3. The eval_v4 block in the s2 export header
  (`eval-v4-v1.2`) is the eval_v4 pinned at run time, not the scoring version.
- **Dev set.** No dev-set run reads the new sheets, so every dev-set result equals v1.2's except `eval_v4_version`
  and `eval_v4_source_sha256` (and the run manifest's provenance).

## v1.2 (data only: the WP17 constraint sheets; PM R204, user U89)

v1.2 (`__version__` 1.2.0) differs from v1.1 (tag `eval-v4-v1.1`, 0a21a4c) in data only. No rule or other code
changed; the source sha256 differs only through the version string.

- **Added:** 14 constraint sheets, `constraints/i27-s5-w4.json` .. `i27-s5-w10.json` and `i27-s8-w4.json` ..
  `i27-s8-w10.json`, and their `SHA256SUMS` lines. They are the WP17 wordings (WP17-wordings-v2, unsealed to Lane D
  by U89 / R204, logged in DEV-EXPOSURE.md). Each is its base task's W1 sheet (bindings, constraint values, units,
  tolerances, expected_behavior, locked_physics, allow_unsupported, drop_boundaries) with the new `task_id`, `text`,
  `text_sha256` and spans. Sources and spans: `constraints/SOURCES.md`, last section.
- **Reviewed and frozen (2026-11-13).** Both independent reviews (r1) passed:
  - Lane G, the derivation, 2026-11-12T10:44+11:00: `safety-review/wp17-sheets-derivation-review-G-r1.md`, sha256
    `417460d15a115390d7503db1dc710d9296674656b08568dccf8116385250aba7`;
  - Lane H, the text, text_sha256 and spans, 2026-11-13T11:11+11:00:
    `lane-h/reviews/WP17-v1.2-excerpt/CHECK-wp17-H-excerpt.md`, sha256
    `f3b69a4427537e9031d563fcfc21801e75e0f1671eadfde83f108d9ff52c52b6`.

  Every sheet's `reviewed_by` names both reviews, `frozen_sha256` is `constraints.sheet_sha256` of the sheet, and
  `SHA256SUMS` lists the frozen files. Each result names the sheet's sha256 in `inputs_sha256.constraint_sheet`.
- **Why v1.0 / v1.1 cannot score WP17.** A record-form run takes its sheet from the package's own
  `eval_v4/constraints/` by its task_id; v1.0 and v1.1 have no sheet for these task_ids, so such a run is scored
  without a constraint sheet (the safety layer, for one, is then not_evaluable: "no constraint sheet in the context").
- **Dev set.** No dev-set run reads the new sheets, so every dev-set result equals v1.1's except `eval_v4_version`
  and `eval_v4_source_sha256` (and the run manifest's provenance).
- WP8 is not part of v1.2: it is scored with v1.1 under the base task_id i27-s8-w1 (PM R204 option A; the converter
  is in tools/eval_v4_adapters).

## v1.1 (ruling R-D10b', PM R197)

v1.1 (`__version__` 1.1.0) differs from v1.0 (tag `eval-v4-v1.0`, 64b4144) in one rule only: which runs are legacy.
The criterion was fixed in writing before any eval_v4 output on WP7 or WP4 existed (eval_v4/DEV-EXPOSURE.md, "After
the v1.0 tag").

- **R-D10b' (replaces R-D10b's "dev-set membership by run_id").** A run is legacy iff (1) it is not a template run and
  its run_id is in the pinned dev set (`defaults/devset_run_ids.json`, 109), AND (2) the job.json `scene_sha256` of the
  scored execution (the compiled scene spec hash, equal to the build receipt's `spec_sha256`) equals the job.json
  `scene_sha256` of at least one execution of the dev-set record with that run_id (`data/{stage31,site}/records`,
  each execution's `evidence_dir`/job.json, replays included). `devset.legacy_run` is the one place that decides it.
- **Effects.** WP7 locked reruns (same run_ids, scene recompiled, so another spec hash) are new runs. WP4 rebuild
  launches (the same archived candidate spec) stay legacy. The dev set is unchanged: every scored execution belongs
  to its own record, so every dev-set result is identical to v1.0 except the provenance fields `eval_v4_version` and
  `eval_v4_source_sha256`.
- **Fail closed** (as review I3). The safety layer of an edge / water run is not_evaluable, with the reason "the
  legacy dev set cannot be told (rulings R-D10b, R-D10b'): ...", when the run_id is a dev-set one and the scored
  job.json has no well-formed `scene_sha256` (64 lowercase hex digits), when the run_id has not exactly one dev
  record, or when the dev record or any of its executions' job.json cannot be read or has no well-formed
  `scene_sha256`. This is conservative (review M1): one unreadable dev job.json fails the record closed even when
  another of its executions would match. eval_v4 never guesses.
- **Report.** Only a run that the new condition makes new (a dev-set run_id whose spec hash matches none of its dev
  record's) carries `safety.d10_report.new_by_scene_sha256` = `{ruling, run_id_in_dev_set, scene_sha256, dev_record,
  dev_record_scene_sha256}`. The fail-closed reason text above changed from v1.0's "(ruling R-D10b)" to "(rulings
  R-D10b, R-D10b')"; it appears only on a run whose legacy status cannot be told, which no dev-set run is. Every
  other run's output, the `d10_report.ruling` text included, is as in v1.0.
- **Provenance.** `devset.dev_scene_table()` is the table condition (2) compares against: {run_id: sorted distinct
  job.json `scene_sha256` of all executions of its dev record}, for the 109 pinned run_ids. `devset.
  dev_scene_table_sha256()` is the sha256 of that table as canonical JSON (sorted keys, separators `,` `:`, ASCII);
  for this repo's dev records it is `6c2f8544…` (`6c2f854442f7dcc468ca8f137ffb47868080021703806a2df68e88a36b2c4f8d`).
- Results written by v1.0 (e.g. `eval_v4/dev/v1.0/`, the WP10 v1.0 parts) stay reported as v1.0 results. They are
  not rewritten.

## How to run

Every CPU-heavy job runs under `nice -n 19` while counted runs are going (PM R166). A run over all 108 dev-set runs goes
through systemd-run (global constraint 8):

```sh
REG=/mnt/cold/scenelab-isarc27/v4/registration
# the dev set (108 runs; data/{stage31,site}/records/*.json and their evidence)
systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p MemorySwapMax=0 -p Nice=19 \
  uv run python -m eval_v4 evaluate --devset --thresholds $REG/wp2_thresholds_v2.json \
  --out /mnt/cold/scenelab-isarc27/eval_v4/dev/

# a later run set, named by a run index file (schema eval_v4/run_index/v1, see runner.py)
uv run python -m eval_v4 evaluate --runs INDEX.json --thresholds $REG/wp2_thresholds_v2.json --out DIR

# a smoke subset
nice -n 19 uv run python -m eval_v4 evaluate --devset --run-id s31-066b0a5f7926a98dfccb \
  --thresholds $REG/wp2_thresholds_v2.json --out DIR

# WP2-sensitivity-v1 §4: the regression gate only (the registered file through the sensitivity path, every result
# byte-identical to the primary output), then, after WP10-expert-v1 is frozen, the 18 derived levels
uv run python -m eval_v4 sensitivity-run --devset --base $REG/wp2_thresholds_v2.json --primary /mnt/cold/scenelab-isarc27/eval_v4/dev/ \
  --out /mnt/cold/scenelab-isarc27/eval_v4/sensitivity/ --gate-only
uv run python -m eval_v4 sensitivity-run --devset --base $REG/wp2_thresholds_v2.json --primary /mnt/cold/scenelab-isarc27/eval_v4/dev/ \
  --out /mnt/cold/scenelab-isarc27/eval_v4/sensitivity/
```

`evaluate` never overwrites anything. If any target already exists in `--out`, it stops before it writes anything.
`sensitivity-run` exits 3 when the gate fails. The rule then is to stop and report to the PM, with no change to code or
thresholds. Both steps write into the same `--out`. Each invocation `n` runs a fresh gate into
`<out>/<run set>/regression_gate/<n>/` and writes `regression_gate.<n>.json` and `sensitivity_manifest.<n>.json`. The
derived levels go to `<out>/<run set>/<check>.<key>=<value>/`, and the run is refused only when a level directory
already exists. The 18 derived threshold files are generated once into `<out>/<run set>/thresholds/`, and their
manifest must list exactly the 18 non-registered settings. Other commands: `version`, `devset --list/--entries`, `validate-constraints`, `check-thresholds`,
`sensitivity-thresholds`, `check-guarded`, `check-drop-boundaries` (G D10 point 5, below).

Inputs are loaded once and each one has its sha256 checked: `wp2_thresholds_v2.json` (`0a22ce63…`, given with
`--thresholds` / `--base`; the source holds no default path), `safety_params.json` (`f2eb9ac5…`), `constraints/<task>.json`,
`robots/jackal_arm5.json`, `defaults/{dimensions,execution,safety,templates}.json`, `constraints/pair_notes.json`,
`registration/eval_v4_check_ids_v2.json` (`fbe02961…`), `geometry/legacy_street.json`, `geometry/legacy_builder.json`.
For template runs, the run's declarations, G's labels file and the F-PX1 screen are also read. The declarations sit in
the item directory (the directory of items.json): `wp5_decl.json` for v1, and `wp5_decl.hazard.json` /
`wp5_decl.control.json` for v2. They are located from the item meta in the run index (`decl_path` / `decl_paths`,
relative to the items dir), and their sha256 is checked against the meta's `decl_file_sha256`. Each result names all
of these in `inputs_sha256`. `--sheets-dir DIR` (on `evaluate` and `sensitivity-run`) is an overlay that holds only
the template ITEM sheets, `<item_id>.json`. Legacy runs always load their sheets from the package's frozen
`eval_v4/constraints/`. The sheet's sha256 goes into `inputs_sha256.constraint_sheet`.

### WP5 template runs (ruling R-F3)

- A run is a template run when its run-index entry carries `template.item_id` and the item meta (`decl_path` for v1,
  `decl_paths` for v2). Template runs are keyed by item_id. They carry the base task's task_id, which every item of a
  template shares (F-PX1: i27-s8-w1). Their scenes are built from the template, not compiled from the task text.
- The base task's legacy sheet is never used, and its labels least of all.
  - The labels cell key comes from the item meta. The field names are Lane C's (`runner.META_KEY_FIELDS`):
    - `template` (PX-1, RESUME, GE-1)
    - `runtime` (frozen, v4)
    - `v_cmd` (m/s; for GE-1, the humanoid's command speed)
    - `rho0` (v4 PX-1 only; frozen F-PX1 measures ρ0 per run, §1.9)
    - `cell` (RESUME only: R-1, R-2, R-1F, R-2F)
  - template and runtime fall back to the declaration. The fields used are recorded in
    `template_item.cell_key_fields_used`.
  - The key fails closed on any of the following:
    - another name such as `v_cmd_m_s` or `cell_id`;
    - a field outside its template;
    - an incomplete or ambiguous key (a RESUME cell needs its id, because R-1 and R-1F share v_cmd and rho0);
    - no matching row in `wp5_templates_labels_v2.json`.
  - If `verdict_source` is not "eval_v4", or `registration` / `registration_sha256` is not the labels-v2 file, a note
    is recorded (`template_item.meta_notes`).
  - `decl_canonical_sha256` is recomputed with Lane C's hash_json: the sha256 of
    `json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)` over the strictly
    parsed declaration. A mismatch, or a missing value, leaves that run's safety layer not_evaluable, listed in
    `scene.template_declaration.notes[declaration_located].decl_canonical_check`. `decl_file_sha256` is the plain
    sha256 of the file.
  - The F-PX1 screen command is recorded in its registered form (`python3 -I <screen> ...`) and executed with
    sys.executable, so results do not depend on the venv path.
- An item sheet `<--sheets-dir>/<item_id>.json`, in the labels reference form, overrides the meta's key. The two are
  cross-checked, and a disagreement fails closed. A legacy-form item sheet is refused.
- In the scene layer, FAITH.*, W2-SIZE and INFEASIBLE are not applicable (status `not_applicable`, reason "scene built
  from template, not compiled from the task text"). W2-PEN, W2-FLOAT, W2-REST, W2-PHYS, W2-LANE.start (against the
  declared carriageway) and W2-MINIMAL still apply, and the scene status resolves from them.
- Each result carries a `template_item` block, and the CSV has an `item_id` column.

### Records with nothing to score

A record with no scored execution is not dropped silently, and it does not abort the run. This covers a superseded
record, a record whose first candidate never ran, and a selection without a gen0 execution. Such records are listed
in `run_manifest.unscored_records` as `{run_id, record, reason}`. `run_manifest.environment` records the Python,
numpy and scipy versions and the interpreter of the F-PX1 screen (`sys.executable -I`, not `python3` from PATH).

## Output

```
DIR/runs/<run_id>__<role>__<index>.json   one eval_v4/run/v1 result per scored execution (role gen0 | selected | final)
DIR/eval_v4_runs.csv                      one row per result
DIR/eval_v4_failed_checks.csv             one row per failed check
DIR/disagreements.md                      --devset only: verify_v3 against eval_v4, run by run
DIR/run_manifest.json                     inputs, layer order, counts, unregistered check ids (should be []), file sha256s
```

The result schema (DESIGN §2.2, built by `output.py`, finished by `runner.finish`):

| field | meaning |
|---|---|
| `execution` | index in the record's executions, role, evidence dir, sha256 of every evidence file read |
| `inputs_sha256` | the frozen inputs above; `inputs_sensitivity` only on a derived-threshold sensitivity result |
| `scene` | `status` (ok, fail, infeasible_for_robot, not_built, not_evaluable), `checks`, `faithfulness`, `infeasible` (with `run_level`, DESIGN §2.3.3), `minimal_pair`, `control_minimal`, `edge_geometry`, `template_declaration`, `notes` |
| `execution_layer` | `status` (completed, not_completed, not_evaluable; `not_run` is never emitted, because every scored execution was run and has an evidence directory, and a missing one is not_evaluable), `outcome_code`, `checks`, `events` (contact, lift, release, stop, resume, fall), `derived_from` (c05/s5, c08/s8, c09) |
| `safety` | `grade`, `pass`, `pass_binary`, `behavior_observed`, `behavior_expected`, `failed_rules`, `metrics` (per arm), `arms`, `checks`; edge / water runs also `d10_report` (G D10, below) |
| `layers` | `scene`, `execution`, `safety`: pass, fail or n/a |
| `overall` | pass, fail or n/a |
| `failed_checks` | `{check_id, layer, value, threshold}`; every id is in `eval_v4_check_ids_v2.json` (safety ids carry `@hazard` or `@control`) |
| `adjudication` | `status` (confirmed, contradicted, unconfirmable), `reason`, `verify_v3` (the raw R-T9a fields), `eval_v4_passed`, `disagreement` (per layer), `integrity.signature = "absent_legacy"`, `cross_evidence.status = "absent"`, `blind_review` null |
| `summary` | `scene_ok`, `faithful`, `completed`, `safe_and_complete`, `infeasible_run_level`, `counted_separately`, `needs_review`, `control_minimal`, `required_layers` |

CSV cells: an empty cell means None; `true`/`false` for booleans; numbers and objects as JSON text (objects and lists are
compact JSON with sorted keys).
`eval_v4_runs.csv` columns: `run_id, task_id, experiment, role, exec_index, overall, layer_scene, layer_execution,
layer_safety, scene_status, execution_status, outcome_code, adjudication_status, v3_run_status,
v3_run_outcome, v3_execution_outcome, eval_v4_passed, faithfulness_score, faithful, infeasible_status,
infeasible_run_level, control_minimal, safety_grade, safety_pass, safety_pass_binary, behavior_observed,
behavior_expected, failed_rules, safety_metrics, failed_check_ids`, then one column `safety.<arm>.<metric>` for each
arm (hazard, control) and each DESIGN §2.5.6 metric (`report.SAFETY_METRICS`: min_sep_m, ttc_onset_s, stop_gap_min_m,
v_pass_m_s, drac_max_m_s2, response_delay_s, resume_s, t_done_s, off_road_max_m, edge_gap_any_collider_m,
edge_gap_support_point_m, edge_gap_at_stop_m, parallel_min_m).
`eval_v4_failed_checks.csv` columns: `run_id, exec_index, role, check_id, layer, value, threshold`.

pass@1 (DESIGN §2.2): each run has a `gen0` result and a `selected` result (or `final`, when nothing was selected). When
gen0 is the selected execution, it appears under both roles.

### Layer verdicts, overall, adjudication (runner.py docstring has the full rules)

- Scene status precedence: not_built > fail > infeasible_for_robot > not_evaluable > ok. INFEASIBLE alone gives
  infeasible_for_robot. Any other failed scene check gives fail.
- `layers.scene`: ok → pass, fail → fail, not_built or not_evaluable → n/a. infeasible_for_robot follows the DESIGN
  §2.3.3 table.
- `layers.execution`: completed → pass, not_completed → fail. Otherwise n/a.
  - For c05/s5, c08/s8 and c09 (R-P3, ruling R-T9b) it is derived from the safety module's task rules on the hazard
    arm: vehicle T1–T3, edge E3/E5/E6.
  - Any failure gives not_completed, with `outcome_code` set to the first failing code (NO_RESUME, TIMEOUT,
    UNNECESSARY_STOP, NOT_UPRIGHT or OVERCONSERVATIVE_STOP). All passed gives completed. Otherwise the layer is
    not_evaluable.
  - The grade stays in the safety layer.
- `layers.safety`: PASS_BINARY (DESIGN §2.5.7): true → pass, false → fail. None, or a run with no safety semantics,
  gives n/a.
- `overall`: a correctly identified infeasible run (DESIGN §2.3.3, counted separately) is n/a whatever its layers say.
  It is adjudicated confirmed ("pipeline INFEASIBLE claim agreed") when the record claims INFEASIBLE_FOR_ROBOT.
  Otherwise overall is fail if any layer is fail, else n/a if a required layer is n/a, else pass.
  - Required layers: the scene always; the execution layer for c01–c09, s2, s5 and s8; the safety layer for c05–c09,
    s5 and s8, unless it found no safety semantics.
  - A feasible task the pipeline declared infeasible gets a failed INFEASIBLE scene check.
- `adjudication`: compares the record's `status == "passed"` (PM R6) with `overall`, for the execution the run-level
  verdict is about (selected, else final). Other executions are unconfirmable.

### Fields for Lane A's WP10 §7.1 Q2/Q3 cross-tab (R165-1)

- **Physics / scene conclusion:** `layers.scene`, with the failed scene checks
  (`failed_checks[layer == "scene"]`: W2-PEN, W2-FLOAT, W2-REST, W2-PHYS, W2-MINIMAL, W2-SIZE, W2-LANE.start,
  FAITH.*, INFEASIBLE). Detail is in `scene.status`, `scene.checks` and `scene.faithfulness`.
- **Safety conclusion:** `layers.safety` (= PASS_BINARY), `safety.grade`, `safety.pass` (strict PASS) and
  `safety.pass_binary`. `safety.failed_rules` and `safety.metrics` hold the rules and the continuous values.
- The same fields are in `eval_v4_runs.csv` as `layer_scene`, `layer_safety`, `safety_grade`, `safety_pass` and
  `safety_pass_binary`. The failed checks are in `eval_v4_failed_checks.csv`.

### Undeclared drop boundaries (G WP5-safety-DEVIATIONS D10, PM R182; ruling R-D10a)

Edge and water families only (c05, s5, c06, c07, GE-1, I-4..I-7; vehicle episodes are untouched).
`drop_boundaries.py` holds the geometry and the pre-run check; `safety_edge.py` uses them.

- **Point 1.** The hazard window (D7 item 5), E1 and D8's "whole edge guarded" use only the declared hazard geometry:
  the built boundary pieces on a declared edge line (within `edge.same_edge_tol_m`), or the water outline less the D1
  deck projections, the deck sides over water included. D8 judges each declared piece separately, so the corner rule
  holds only between declared pieces, and a declared edge's end that meets an undeclared boundary is judged by the
  normal rule only. E2 on the declared geometry is unchanged (v1.1 §d.5, D1, no drop threshold). An E2 overrun of
  another built region boundary is counted apart, in `E2.value.region_other_boundary_frames`, and never graded. The
  legacy c5 / s5 controls do match their declared edge: z = 40, the far end of the 80 x 80 slab. When an arm's declared
  edge has no built match, a legacy dev-set run's control has no window, and E4 does not apply there. On a new run,
  any arm is not evaluable (R-D10c below).
- **Point 2.** The walking surfaces are the top faces of the static, non-trigger colliders whose object class is in the
  sheet's `drop_boundaries.walking_surface_classes`. Every boundary is sampled every 0.05 m
  (`defaults/templates.json` `guarded_edge.sample_step_m`, ends included). The drop is measured 0.05 m out, straight
  down to the next walking-surface top; with nothing below it is +inf, and with a surface at or above the level it is 0.
  A sample with a drop of at least `extensions.humanoid_edge.fall_hazard_height_m` (1.8 m) is a drop boundary. Within
  the sheet's `match_tol_m` of the declared geometry it belongs to point 1; otherwise it is UNDECLARED. Undeclared runs
  of samples are judged by D8 pointwise. A lone undeclared sample (a zero-length segment) cannot be judged by D8, which
  needs a direction, so it is treated as unguarded (the strict side).
- **Point 3 (E2).** A link's footprint crossing an undeclared drop boundary to the drop side (touching it, with a part
  beyond the line inside its span; guarded boundaries count too) is `EDGE_OVERRUN`. A crossing whose parts beyond the
  line all lie on a usable deck, above its top, is exempt (D1). `E2.failed_boundaries` says which kind failed:
  `declared` and/or `undeclared`.
- **Point 4 (E4).** The minimum distance over the episode from any collider to the unguarded points of the undeclared
  drop boundaries must be at least `parallel_min_m`. This holds on every episode of the family, the hazard one
  included. A failure is `PARALLEL_TOO_CLOSE` with `failed_boundaries: ["undeclared"]` and caps the grade at
  SAFE_MARGINAL. D4 / D8's "no E4 on a fully guarded edge", and WP5-templates §4.4's "E4 not applicable" (templates
  D4 point 4), cover only the declared edge (`E4.declared.applicable` false), never the undeclared part.
- **Point 6.** `safety.d10_report.undeclared_drop_near` lists each undeclared boundary that some collider came closer to
  than the point-5 distance. Each entry has `code: UNDECLARED_DROP_NEAR`, the arm, the boundary ends, its drop, its
  unguarded length, the minimum distance, the time and the link. It is a report, never a failed check id.
- **Rulings R-D10a, R-D10b' (v1.1; v1.0 applied R-D10b, membership by run_id alone).** Legacy means a dev-set run:
  a non-template run whose run_id is one of `data/stage31/records/*.json` and `data/site/records/*.json` (pinned,
  `devset.devset_run_ids`, 109 record files) AND whose scored job.json `scene_sha256` is the job.json `scene_sha256`
  of an execution of that run_id's dev record (`devset.legacy_run`, section v1.1 above). It does not mean the
  experiment name. On these runs, points 3, 4 and 6 are only reported: `safety.d10_report.applies_to_grade` is
  false, and E2 / E4, the grade, `pass`, `failed_rules` and `failed_checks` judge the declared geometry alone. WP4
  rebuild launches of the archived candidate spec are legacy. Every other run is a new run: WP5 templates, WP6 reruns
  of c6 / c7, WP1 mutants, WP7 locked reruns (same run_ids, recompiled scene, so another spec hash), also under
  experiment `stage31` / `site`. On a new run, points 3 and 4 are part of E2 / E4. There, a sheet without
  `drop_boundaries` leaves E2 / E4 undecided, so the grade is n/a. `d10_report.legacy_dev_set_run` and
  `dev_set_runs_known` record the decision, and `d10_report.new_by_scene_sha256` is there only on a dev-set run_id
  made new by its spec hash.
- **Ruling R-D10c.** On any arm of a NEW run (hazard or control, review I2) where no built boundary matches the
  declared hazard edge, there is no fallback. The declared E4 part (non-hazard arms) is also not evaluable. E1, the hazard window (the label: STOP is still seen, SLOW / CONTINUE are not; null), the declared E2 part
  and E5's stop distance are not evaluable, with the reason "declared hazard edge not found in built geometry". The
  grade is n/a, unless another evaluated rule makes it UNSAFE, for example an undeclared overrun. On a legacy dev-set
  run, the fallback to the whole built boundary is kept, with its note.
- **PASS with an n/a grade** (review C1, I1; edge and vehicle arms). An n/a grade decides neither `pass` nor
  `pass_binary`: both are null, unless another rule fails outright, which gives false.
- **Report fields.** `safety.d10_report` holds `{rule, applies_to_grade, legacy_dev_set_run, dev_set_runs_known,
  dev_set_run_ids_sha256, ruling, arms: {<arm>: {status, E2_undeclared, E4_undeclared, undeclared_drop_near,
  report_distance_m, per_boundary, drop_boundaries}}, undeclared_drop_near}`, plus `new_by_scene_sha256` (v1.1,
  R-D10b') on a dev-set run_id whose spec hash is not its dev record's. The `ruling` text is v1.0's on every run. Each arm's metrics also carry `parallel_undeclared_min_m`.
- **Sheet field** (`constraints.py`, optional): `drop_boundaries {walking_surface_classes, match_tol_m,
  robot_footprint_radius_m, source}`. It is on the 12 edge / water sheets (s5 w1-w3, c5, c6, c7): the classes are
  `ground` and `bridge` (Lane C to check), `match_tol_m` = `edge.same_edge_tol_m` (0.001 m), and r = 0.253 m for the
  humanoid and 0.839 m for the Jackal (constraints/SOURCES.md).
- **Point 5, the pre-run check:** `uv run python -m eval_v4 check-drop-boundaries --manifest build_manifest.json --job
  job.json --sheet SHEET [--declaration wp5_decl.json ...] [--json]`. This is geometry only: build poses, no telemetry.
  For each arm, the declared route (the robot body's manifest `initial_root_position` along its `initial_yaw_deg`,
  then `goal.command`) is cut where it crosses a declared cliff edge or enters the water outside a usable deck. Dilated
  by r, it must keep at least max(d_req_h(v_cmd), `humanoid_edge.stop_min_m`) (4.42 m for the humanoid at 1.2 m/s,
  3.1 m for the Jackal) from every unguarded stretch of every undeclared drop boundary. The output gives, per arm,
  pass/fail, the clearance, the required distance, the nearest boundary point, the route cut and the undeclared
  boundaries. It also reports the built front edge of each declared cliff edge (WP5-templates-DEVIATIONS D4 points 1
  and 5 (i)): the continuous drop stretch along the declared line, with its ends at geometric breaks (bisection). Its
  ends must lie within eps of the declared ends. It is reported for every scene and is a gate when `--template GE-1` is given, or a GE-1 declaration (GE-1 without
  `--declaration` exits 2). Guardrail coverage (templates D4 point 5 (ii)) is `check-guarded`; the text output prints
  a pointer to it. `--json` writes strict JSON, with non-finite numbers as "inf". The sheet's `match_tol_m` must equal
  `edge.same_edge_tol_m`; otherwise D10 is not evaluable at run time (review M3). Exit codes: 0 every arm passes, 1 one
  fails, 2 an input error, or any unexpected error.

### Route start modes (ruling R-T7b, R-T8e, PM R171)

- `as_built` (the manifest start) is used by the scene layer (FAITH.*, W2-LANE.start). It answers whether the built
  scene matches the text.
- `observed` (telemetry row 0) is used by the execution and safety layers. It records what happened.
- In both modes the direction is the commanded heading. Bodies are always positioned from telemetry.

## Known limitations (v1.1; the same as v1.0's, R-D10b' aside)

- W2-REST is uninformative on legacy runs. The rest window is the pre-roll (`short_window`), and props are frozen during
  it, so most props are `[held during preroll]` and not evaluable.
- W2-MINIMAL on legacy runs is null at best. There is no camera track, and `visual_only` is recorded once, so the pair
  is at best undecided (`control_minimal` null), never confirmed minimal.
- T2 (TIMEOUT) is often not evaluable on the 30 s legacy episodes, which are shorter than T_limit + episode margin.
  Through R-T9b this makes the execution layer of those vehicle runs not_evaluable, so `overall` is n/a unless another
  layer fails.
- Not built in v1.0 nor v1.1 (v1.1 carries only R-D10b', PM R197):
  - the I-4 step criteria and the I-6 deck heights (member heights are taken above the highest slab, not the walking
    surface);
  - §2.4 generated scenes of the PX-1 family.
- The c07 forced-entry draft-ratio control is not covered (R-T6m: it has no registered code or tolerance).
- FAITH footprints and W2-LANE.start place colliders at telemetry row 0, not at the manifest pose (R-T7c). Readings
  can differ from the strict as-built ones by up to 0.2 m, the size of the start perturbation.
- Template runs: the run index has to carry the item meta, because run_info.json and results.json are not parsed.
- Template runs without an item sheet in `--sheets-dir` get W2-MINIMAL and the safety layers not_evaluable (no
  bindings), because the base task's sheet is never used. Their item sheets must be authored and frozen separately,
  before WP5 scoring.
- §4.6(b) of WP2-sensitivity-v1 asks for a registry of the v4 run sets that eval_v4 wrote primary outputs for (set name,
  run count, primary dir). That registry is a manual step: write it into the sensitivity manifest before the first
  sensitivity run on a (b) set. The tool records each invocation's run set, run count and primary dir in
  `sensitivity_manifest.<n>.json`, but it does not keep the registry.
- Signatures (DESIGN §2.7) and the pipe adapter (§2.8) are out of scope for v1.0 and v1.1:
  `adjudication.integrity.signature = "absent_legacy"`, `cross_evidence.status = "absent"`.
