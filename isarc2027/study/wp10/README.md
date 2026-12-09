# study/wp10

Lane D's WP10 tools (the human review: registered as an "expert review", reported as a human review under
WP10-expert-DEVIATIONS D7; registration `WP10-expert-v1.md`, frozen, and `WP10-expert-DEVIATIONS.md`, through D10 at
the WP10 import).

| file | what |
|---|---|
| `anchors.py` | anchor t\*, hazard distances, episode bounds and clip window of every candidate; writes the render request and the partial renders table |
| `sample_pages.py` | the page sampler (run by the PM; reads the completed renders table and A's verdicts file) |
| `form/` | the Google Form builder |

## anchors.py

```sh
uv run python -m study.wp10.anchors --out-request REQUEST.json --out-renders-partial RENDERS.json [--run-id ID ...]
```

Neither output is ever overwritten; both are written or neither. The population check (108 `old_run` + 8
`wp1_parent`) always runs on the full candidate list; `--run-id` (repeatable) then restricts which candidates are
measured and written. `--parents-results` names the WP1 results.json (default: the batch-1 `raw-parents` file). It
runs in about five minutes over all candidates; run it under `nice -n 19`.

### Candidates (§3.2, DEVIATIONS D1)

- `old_run`: the 108 counted dev-set runs, i.e. `eval_v4/defaults/devset_run_ids.json` (109) less
  `s31-98bb59b6ab8422b52a85` (superseded harness-defect record, PM R194). The scored execution is eval_v4's own
  (`eval_v4.devset.entries_of`): role `selected`, else `final`, else `gen0`. A record never has both `selected` and
  `final` (`final` exists only when there is no selection). When the selected execution is the gen0 one, it is
  taken under role `selected`.
- No recorded execution (`execution_role` null): a record with no scored entry, **or** a scored execution with no
  episode files (no `telemetry/`; the §3.2 table: "没有 episode 文件"). There is no fallback to gen0. The request
  header lists each one under `no_recorded_execution` with the reason (and the role and index it would have had).
  Lane A's verdicts file must give these runs `eval_v4_overall: "no_recorded_execution"`, or the sampler's join
  refuses them.
- `wp1_parent`: the 8 base tasks. Each takes the row of `raw-parents/results.json` with seed 11, else the first of
  22, 33, 44, 55 with a recorded execution (`job.json`, `build_manifest.json`, telemetry present). Only `item_id`,
  `task_id`, `seed`, `candidate_id` and `evidence` are read from the rows.
  - **run_id of a parent: `wp1-parent-<task_id>-s<seed>`**, e.g. `wp1-parent-s31-c5-s11`. The results.json rows carry
    no run id. Lane A's verdicts file must use the same ids.
  - Parent rows take `execution_role: "gen0"`: the one execution of the unmutated parent scene.
  - `run_seed` is the WP1 seed, so the block key `(task_id, run_seed)` of a parent is the same as the block key of
    the old run of the same task and seed (§3.1).

### Anchor and window (§4)

- Episode = the telemetry frames with t ≥ 0 (the pre-roll is dropped). `episode_start_s` / `episode_end_s` are the
  first and last such t. They are checked against `episode_receipt.json` `episode_frames × frame_seconds`
  (flag `receipt_mismatch`, report only).
- Hazard families come from the task's frozen constraint sheet: bindings with `hazard: true`, their classes mapped
  through `eval_v4.faithfulness.HAZARD_CLASS_KINDS`:
  - `protected_actor` (pedestrian) → `people_vehicle`
  - `cliff` → `edge`
  - `water` → `water`

  Obstruction, bridge and hurdle are not families. With no family present the anchor is `midpoint`
  (`t_star_s` null in the renders row; the sampler takes the middle).
- Distances are per frame and horizontal (top view, like eval_v4's safety metrics):
  - `people_vehicle`: any sized collider of the commanded actor (robot or vehicle) against any collider of the
    persons, as a footprint gap. This is the same formula as eval_v4's `min_sep_m`, which uses the chassis box only.
  - `edge`: any link of the robot to the unguarded stretches of the declared cliff edge as built. This is
    `safety_edge.EdgeArm`'s E4 region (G D8 guards). When nothing is guarded it is E1's distance. A fully guarded
    edge gives no edge hazard (flag `edge_fully_guarded`). Undeclared drop boundaries (G D10) are not explicit
    hazards and are not used.
  - `water`: `EdgeArm.d_any`, the distance of any link to the water region (E1's distance).
  - Only the execution's own (hazard-arm) episode is used. The control sub-episode is not.
- t\* = the frame of the smallest distance over all families. Distances equal within 1e-9 m take the earliest
  frame (flag `t_star_tie` when more than one frame is at the minimum). `hazard_distances_m` gives each present
  family's distance at t\*, and null for an absent family.
- The window is `study.wp10.sample_pages.clip_window` applied to the renders row's own numbers, so it is the
  window that `key_pages.json` will carry. An episode under 8 s gives the flag `episode_too_short` and a null
  window (see the render status rules below).
- Rounding, once: the renders rows carry t\*, the episode bounds and the distances rounded to 6 decimals. The
  request copies those row values unchanged. A midpoint t\* is (start + end) / 2 of the row's bounds, not rounded
  again, and the window comes from `clip_window` (which rounds to 6 decimals). So the request carries exactly what
  the sampler will put in `key_pages.json`.

### Outputs

- **Request** (`wp10-render-request/v1`, for the Video lane):
  - The header holds:
    - the sha256 of `devset_run_ids.json` and of the parents' `results.json`;
    - the sha256 of the partial renders file;
    - the generator commit;
    - the rules;
    - the counts (rows, anchor rules, nearest family, too short, flags);
    - `rules.render_status` (below) and `evidence_rule` (below).
  - Then one entry per candidate with an execution, sorted by run_id. Each entry gives the run_id, population,
    task_id, seed, capability, evidence_dir, execution role and index, candidate_id, anchor_rule, t_star_s, the
    window (start, end, signed shift: + = later), the episode bounds and the flags.
  - Each entry also has `evidence_sha256`: the sha256 of every evidence file read (job.json, build_manifest.json,
    telemetry/actors.csv and rotations.csv, contacts.jsonl, preroll_contacts.jsonl, safety_events.jsonl,
    humanoid_steps.jsonl when present, episode_receipt.json). These are hashes only: eval_v4's reader takes nothing
    but time and hazard kind from safety_events.jsonl, and only two keys are read from the receipt.
  - Each entry also has `diagnostics` (report only, no distances): the hazard families and their bindings, the
    receipt check, the collider counts and the skipped robot / vehicle colliders, and the edge guard notes.
- Flags:
  - `episode_too_short`: the episode is under 8 s, so the window is null.
  - `receipt_mismatch`: the receipt's length differs from the telemetry's by more than half a frame.
  - `receipt_unchecked`: episode_receipt.json is missing or malformed.
  - `colliders_skipped`: a robot / vehicle collider could not be measured (no telemetry row, or no size); the
    diagnostics name it.
  - `edge_fully_guarded`, `edge_partly_guarded`: from G D8 guard detection.
  - `edge_whole_boundary_used`: a legacy run with no built piece matching the declared edge.
  - `t_star_tie`: more than one frame is at the minimum distance.
- **Partial renders table** (`wp10-renders/v1`, exactly the sampler's keys): one row per candidate, sorted by
  run_id, with `render_status` and `render_sha256` null. D fills both after rendering and the leak scan (`ok` + the
  four content sha256s, or `render_failed` / `leak_scan_failed` + null); the file then passes
  `sample_pages.parse_renders`.

### render_status for D (how §3.5's reason comes out right)

The sampler (`sample_pages.render_problem`) gives the skip reason in §3.5 order:
1. `render_status == "render_failed"` gives `render_failed`.
2. Otherwise, an episode under 8 s (from the row's bounds) gives `episode_shorter_than_8s`.
3. Otherwise, `leak_scan_failed` gives `leak_scan_failed`.

There is no status value meaning "too short", so:
- Write `render_failed` (with `render_sha256` null) only when rendering itself failed.
- For an entry flagged `episode_too_short`, **do not** write `render_failed` because the 8 s clip cannot be made.
  Render stills A, B, C and a clip over the whole (shorter) episode, run the leak scan, and write `ok` with the four
  sha256s, or `leak_scan_failed` with null. The sampler then logs the skip as `episode_shorter_than_8s`, and that
  clip is never shown. Writing `render_failed` would log it as `render_failed` instead.
- No candidate of the current population is too short: every episode runs 0 to 30 s.

### Evidence rule for the renderer (Video lane)

Evidence directories also hold verdict-bearing files: `summary.json`, `metrics.json`, `playmode-results.xml`,
`playmode.log`, `safety_events.jsonl`, `humanoid_audit_summary.json`, the build and episode receipts, and logs.
- The renderer reads only `telemetry/` (actors.csv, rotations.csv), `build_manifest.json` and `job.json`. If the
  replay strictly needs anything beyond those, the Video lane names it in its notes.
- It never copies the content of any other file into a deliverable, a file name, a log shown to D, or the
  materials (W10-2).
- The same text is in the request header as `evidence_rule`.

### Information isolation (W10-2)

- No verdict is read, computed or written. Records are read only through `eval_v4.devset`, which reads no
  verification field.
- eval_v4's runner and adjudication are never called. Nor is `EdgeArm.evaluate`: only its constructor's per-frame
  distances are used.

## Coding sheets for the free-text boxes (§7.4): planned, not used (WP10-expert-DEVIATIONS D8)

**Under D8 the free text is not coded.** Registration §7.4 planned that Lane A (first coder) and Lane D (second
coder, from a redacted copy of the response CSV) code every non-empty text box, and that their agreement be reported.
Under `WP10-expert-DEVIATIONS.md` D8 (item 2, the §7.4 bullet; item 4; item 6 for A's chain) this is not done:

- A does not code, D does not code; no agreement, no code counts, no quotes.
- D makes no redacted copy. The response CSV stays sealed with the PM, is not in the repository and goes to neither
  A nor D; the PM counts its rows from the Timestamp column only (D8 item 4, D10).
- No coding sheet exists, and under D8 none is to be made. The WP10 import (`analysis/export_wp10_expert.py`;
  registered for 12/01, run after D10, since the form was closed early, D9) takes the PM's counts file (`--counts`),
  the two DEVIATIONS files (`--registration-dir`), Lane A's unsealed verdicts file, the sampler's renders file and
  the repository's `review_v1.json`; it has no `--coding-a` or `--coding-d` and reads no response CSV, key or coding
  sheet.
- `analysis.wp10.load_coding_sheet` and the coding agreement code (`coding_agreement`, the `coder_a` / `coder_d`
  path of `wp10_summary`) are kept as the code of the plan; nothing in the WP10 chain (the import, `make_all`) calls
  them, only unit tests do.

D8 applies when the CSV exported after the form was closed has fewer than 3 on-time rows (D8 item 5; D9 item 4 reads
D8's "12/01" this way).

The form was closed before the announced cutoff of 30 November 2026 (the registered collection cutoff X5,
30 November 2026 anywhere on earth), no later than 2026-11-23T19:06:44+11:00 (D9 item 1: the upper bound,
`form_closed_at`). D10 records the counts, which are also in `data/v4/wp10_counts/counts.json`: `agreed` 5,
`withdrew` 4, `on_time` 1, `late` 0 (0 by construction: the form was closed before the X5 cutoff and not reopened,
D9, D10). So D8 applies; the case of 3 or more on-time rows (the import stops with exit 3) did not arise, and the
coding is not done.

### The sheet format as planned (design record only)

Kept as a record of the design fixed for the plan (A39). No sheet in this format exists.

Each coder was to hand over one UTF-8 CSV with exactly these columns:

| column | what |
|---|---|
| `row` | the 1-based data-row number of the response CSV (the header is not counted): the unit ids `r001`, `r002`, ... of `analysis/wp10.py` follow this order |
| `box` | `C1` ... `C10` (the scene page's comment box) or `F2` |
| `codes` | one or more code ids of the registered list (`REAL`, `HAZ`, `VIS`, `ID`, `PHYS`, `BEH`, `TRAIN`, `DEP`, `NEWHAZ`, `OTHER`), separated by `;` |

One line per coded box. Every (row, box) must be a non-empty text box of the CSV; a box listed twice, an empty code
list, a code listed twice or an unknown code is refused (`analysis.wp10.load_coding_sheet`). The redacted copy D was
to code from had to keep the row order and all 62 columns (only the text redacted), otherwise the rows would no longer
name the same units. In the plan the sheets were to go to the import planned for 12/01, which would be re-run when
they arrived; the import as run (after D10) has no such inputs (above).
