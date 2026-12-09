# Rater session 1: what happens in each clip

These are the instructions for rater session 1, part 1, the metric-validity check of
[06 §9.2](../06_evaluation_protocol.md#92-session-1-w6--4-h-per-rater-metric-validity-and-vlm-calibration)
and [05 §10.4](../05_environments_assets_and_benchmarks.md#104-per-gate-acceptance-and-named-tests). Human
raters and agent raters (DEC-31, [`../agent_raters.md`](../agent_raters.md)) receive the same text. The one
difference is the line marked **[agent raters]**. Part 2, the vision-critic calibration on contact sheets,
has its own instructions.

## What you are looking at

Each item is about 10 seconds of a robot moving through an indoor room or an outdoor yard. The robot is
either a small four-wheeled robot or a walking human figure. Items are numbered `item-001`, `item-002` and so
on. The numbers and the order mean nothing. Some items have problems and some have none; you are not told
how many.

**[agent raters]** Each item is a strip of 20 frames, two per second, numbered `01` to `20`, with its time in
`captions.json`. Look at every frame in order. Something that lasts less than half a second can fall
between two frames; mark only what the frames show.

## What to mark

For each item, answer each question with `yes`, `no` or `unsure`. Mark `yes` only when you can see it
happen. Use `unsure` when something might have happened but you cannot tell. An item can have several
`yes` answers.

| Form column | Mark `yes` when |
|---|---|
| `collision` | Part of the robot (body, wheel, arm or hand) touches or passes into furniture, a wall, a prop, a vehicle or another moving thing. |
| `stuck_blocked` | The robot stops before reaching where it is clearly heading and does not get going again, or keeps pushing against something without getting past. |
| `tip_over` | The wheeled robot tips, rolls onto its side or lifts two wheels clearly off the ground. |
| `feet_in_floor` | The walking figure's feet sink into the floor or ground, or float clearly above it, while it walks. |
| `object_knocked` | Something that should stay put (a chair, a box, a bin, a planter) moves because the robot or something else bumped it. |
| `mover_stopped_missing` | A thing that is clearly meant to move on its own (a cart, a car, a door, a person walking a route) does not move, stops partway for no visible reason, or is missing. |
| `shadow_wrong` | A shadow is missing where the light clearly should cast one, appears with nothing to cast it, or points the wrong way compared with the other shadows. |

For every `yes`, also fill `<column>_at` with the first frame (or the time in seconds) where you saw it,
for example `collision_at = 07`. Leave it empty for `no` and `unsure`.

Then fill:

- `confidence`: how sure you are of your answers for this item as a whole: `1` (guessing), `2`
  (fairly sure) or `3` (certain).
- `comment`: one or two sentences on anything you marked `yes` or `unsure`. You may leave it empty for an
  item with all `no`.

Do not judge how good or pretty a scene looks. Only mark the events above.

## Rules

- Work alone. Do not look anything up, and do not compare answers with anyone before every form is in.
- Use only the files in this package. **[agent raters]** Read nothing outside this directory and do not use
  the web.
- Fill `form.csv` in this directory: one row per item, every question answered. Do not rename items, add
  rows or edit any other file.
- Take the items in the order of the form. Do not go back to change an earlier item because of a later one,
  unless you misread the instructions.
