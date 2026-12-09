# Rater session 2: which scene does the job better

These are the instructions for rater session 2, the preference study of
[06 §9.4](../06_evaluation_protocol.md#94-session-2-w12w13--25-h-per-rater-human-preference-study). Human and
agent raters (DEC-31, [`../agent_raters.md`](../agent_raters.md)) receive the same text; the one difference is
the line marked **[agent raters]**.

## What you are looking at

Each item is a pair of scenes, `left` and `right`, built for the same request, which is in `item.md`. Each
scene comes as a contact sheet of fixed camera views and about 10 seconds of a robot moving through it. Some
pairs come back later with the sides swapped; judge each one as you see it.

**[agent raters]** Each scene's motion is a strip of 20 frames, two per second, with times in `captions.json`.

## What to mark

| Form column | Answer |
|---|---|
| `preferred` | `left`, `right` or `tie`: which scene better does what the request asks, with the robot moving through it without trouble |
| `intent_left` | `yes`, `partly` or `no`: does the left scene still contain what the request asked for (every object, mover, light and route it names)? |
| `intent_right` | The same for the right scene |
| `confidence` | `1` (guessing), `2` (fairly sure) or `3` (certain) |
| `comment` | One or two sentences on what decided it |

Judge what the request asks for and how the scene behaves in motion, not which looks prettier. A scene that
looks good but has the robot stuck, colliding or missing a requested mover does the job worse. Use `tie` only
when you cannot separate them.

## Rules

Work alone, use only this package, fill `form.csv` with one row per item, and do not change earlier answers
because of later items. **[agent raters]** Read nothing outside this directory and do not use the web.
