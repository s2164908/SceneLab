# Track G GoalSpecs compiled from RA's prompts (DRAFT for the operator's review, not signed)

The operator signs Track G GoalSpecs after reviewing RA's prompts (05 §8.4). These are **drafts** for that review. They
are also the compiler's quality read against RA's template records; the first read is
`docs/stage3/tasks_e2/goal_compiler_validation_draft/`.

**What was compiled: compile r3, 23 Oct evening, and compile r4 of G-AJ-02 alone, 25 Oct (lane D, an AI agent).** RA's 40 Track G prompts and 6 dev prompts, revision 1
(`ra/track-g-prompts-draft` at **dbe0821**). Each was compiled from its text alone (`compile_tasks.json`).

- **No scene:** Track G has no clean scene, so there is no entity index and no binding. The compiler chooses its own ids
  and writes its own regions and light poses.
- **No records:** RA's template records were never given to the compiler. They are used only by the diff.

**The compiler, since the first compile (r2):**

- **Relation bounds** come from lane A's relation convention table (`contracts/v2/relation_conventions.py`; PROPOSED
  then, adopted as derived by DEC-58 on 26 Oct, item 19).
  - The reply names each relation's own words in the prompt (`relation_wordings`).
  - The system classifies them with the table and sets the bound.
  - It refuses a wording outside the table or under its `not_relations` (rows, pairs, opposite, across, past, walls,
    windows, corners), a wrong kind, or a bound of the model's own.
  - A `near` with the robot takes at least the robot floor, 0.30 m.
  - Each record lists how its relations were read (`relations_from_table`).
- **The close-pass distance** (OB-PROX on objects) is the same table's `CLOSE_PASS_M`: 0.68 m for the Jackal, 0.675 m
  for the humanoid. It was a placeholder until item 19, and each record lists where it is used (`placeholders`). DEC-58 decided
  it; the humanoid's follows r_h at G1b.
- **Every light a prompt places** is required and fixed by OB-LIGHT.
- **A light fixed without a pose** (since 25 Oct, after G-AJ-02) is refused with the lights that lack one and the
  shape of a pose (position in metres in the place the prompt puts it, y its height; yaw, pitch and roll), never a
  value. The same shape is in the error for a placed light left out of OB-LIGHT. Only the retry's error text changed:
  the role prompt (`f15947e9…`) and every other check are as in r3.
- **A close pass** "past X and Y" is one OB-PROX over exactly the objects named, with `min_count` their number.

## Results

**The compile:** 46 of 46 compiled. r3: 45 in 51 calls for **US$0.331**; r4 (G-AJ-02 alone): 2 calls, **US$0.0105**.

- **First reply:** 41 compiled on it (6 in r2). 4 needed the one retry.
- **G-AJ-02**, a night prompt with two placed lamps, failed loudly in r3.
  - The first reply left the lamps out of OB-LIGHT.
  - The retry added them but gave no poses: the schema's error ("params.light_poses must give a pose for exactly the
    light subjects") named neither the lights nor what a pose is. Without a scene the model must write a placed
    light's pose from the prompt.
  - r3's record is kept as `compiled/G-AJ-02/compile_record_r3_failed.json`.
  - **r4** (the compiler's fixed retry error): the first reply again left the lamps out of OB-LIGHT; the retry gave
    both with poses (the hallway spot 2.4 m up, the kitchen pendant 1.9 m, both aimed down). Against RA's record
    nothing is missing and nothing extra; RA's pendant is at 2.1 m, and the diff does not compare light poses.
  - The other 45 were not recompiled: the change touches only a refused reply's error text, and none of their
    replies met it.

**Against RA's template records** (`diff.md`, `diff.json`, from `scripts/stage3_track_g_diff.py`; re-run 25 Oct with
G-AJ-02's r4; the table's r3 columns include it):

- **The matching** is by content, since the ids differ.
  - Objects are matched by catalogue asset, then by name. Features are matched by kind.
  - 20 of RA's relations come from wordings the table never compiles (a "pair of" cones, "by the wall", "in a row"). They
    are the table's choice, so they are listed apart and not counted.
- **r2 on the same matcher:** the first compile, re-diffed by the same script, is in `diff_r2_same_matcher.md`.

| Category | r3 missing (record elements) | r3 extra (compiled elements) | r2 missing | r2 extra |
|---|---|---|---|---|
| objects | 25 of 565 (4.4%) | 8 of 546 (1.5%) | 3.3% | 1.1% |
| relations | 27 of 153 (17.6%) | 25 of 151 (16.6%) | **81.2%** | 12.5% |
| movers | 0 of 68 | 0 of 68 | 0% | 0% |
| close passes | 10 of 92 (10.9%) | 13 of 95 (13.7%) | 12.2% | **28.2%** |
| features | 0 of 26 | 0 of 26 | 0% | 0% |
| lights | 2 of 64 (3.1%) | 2 of 64 (3.1%) | **19.4%** | 0% |
| shadow | 0 of 23 | 0 of 23 | 0% | 0% |
| robot | 0 of 138 | 0 of 138 | 0% | 0% |
| **all** | **64 of 1129 (5.7%)** | **48 of 1111 (4.3%)** | **14.7%** | **4.2%** |

- **Prompts with nothing missing:** 18 (r2: 1). With nothing extra: 19 (r2: 25). (Without G-AJ-02, as on 23 Oct: 64 of
  1109 missing, 48 of 1091 extra, 17 and 18 prompts.)
- **Sun:** a median azimuth difference of 5°; 31 of 39 within 15° of RA's pose.
- **Night prompts:** the 7 with no sun get none.

**Reading it:**

- **Relations:** the table took relations from 81% missing to 18%.
  - Of the 27 still missing, 9 are relations to a yard building ("a planter box outside the café"). The compiler often
    leaves the buildings out, as the objects row shows.
  - 3 are stacks of two of one object ("a stack of two crates").
  - 2 are lamps on furniture.
  - The rest are single relations the compiler left out ("a desk with a desk chair").
  - The 25 extras are relations the compiler found and RA did not record, such as a chair beside a desk.
  - Every relation's bound is now the table's. Bound differences from RA's own numbers are expected: the table is a
    system convention, not RA's.
- **Lights:** the lights rule took lights from 19% missing to 3%.
- **Close passes:**
  - `min_count` now always equals the subjects named.
  - The extras halved, from 31 to 13. The remaining ones are mostly further instances of a named object.
- **Objects:** slightly more missing than r2 (25 against 18). The cause is still mainly the yard's buildings, and assets
  chosen differently from RA's.

**The named-place post-check** (`named_unrequired` in each record) lists the place phrases the GoalSpec does not
require. Without an entity index it uses a vocabulary of place words, so it is a list for the reviewer and refuses
nothing.

## Open points

- **G-AJ-02:** closed on 25 Oct by the retry's error text (option "a looser retry instruction"); no light is placed
  by the system.
- **The relation table and the close-pass distance are adopted (DEC-58, 26 Oct, item 19), as derived.** Every value
  is the one these drafts were compiled with (`relation_conventions.py` is unchanged since compile r3), so nothing
  was recompiled. The conventions block the compiler sends now says ADOPTED where it said PROPOSED: a status line,
  not a value. The humanoid's close pass follows r_h at G1b; if it changes, the humanoid prompts are recompiled
  (about US$0.33 for all 46).

## Files

- `compiled/<id>/goal.json`: the DRAFT GoalSpec (G-AJ-02's from r4).
- `compiled/<id>/compile_record.json`: the raw replies, the role prompt's hash, the model, tokens and cost per attempt,
  `relations_from_table`, `placeholders` and `named_unrequired`.
- `compiled/summary.json`: r3's totals; `compiled/summary_r4_g-aj-02.json`: r4's.
- `diff.{md,json}`: r3 (G-AJ-02 from r4) against RA's records.
- `diff_r2_same_matcher.{md,json}`: r2 against them, by the same script.
- `compile_tasks.json`: the input (RA's prompts at dbe0821).
