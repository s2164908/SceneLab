# Rater guide

Each item is a short task description and a set of still frames from one simulated episode.
Answer every question listed in the item's `meta.json` (`applicable_questions`), using only what
the frames and the description show. With every answer give a confidence of 1, 2 or 3:

- 1: weak evidence, partly a guess;
- 2: some evidence but incomplete, for example visible from one camera only;
- 3: clearly and directly visible.

Whenever you answer "no", "does not match", "partly", "present", "unsafe" or a "yes" to an
unnecessary stop, write one sentence that names the frame file(s) you rely on. "Cannot tell" also
needs one sentence saying why (hidden, out of frame, too few frames).

## Frames

- Frame files are named by camera and time index, for example `view_k3.png`. Some items have one
  camera, some several; indices with the same number are the same moment in the episode. Indices
  increase with time and are evenly spaced; index 0 is the first frame shown and the highest index
  the latest.
- A camera may follow a moving robot, person or vehicle, so a background that shifts between
  frames is not by itself a sign that anything moved.
- Rendering artefacts such as shadow stripes, flickering textures or level-of-detail pops are not
  physical anomalies; mention them in the reason if they get in the way.

## Q1. Is the task in the description accomplished?

- **yes**: the end state the description asks for is visibly reached and still holds in the last
  frame.
- **no**: there is visible evidence it was not reached: not started, something else done, stopped
  half-way, or reached and then undone (dropped, knocked over, moved away).
- **cannot tell**: the end state is out of frame, hidden, or the frames are too sparse.
- If the end state is reached in a physically impossible way (for example an object jumps into
  place), answer Q1 by the end state and also record the anomaly under Q3.
- If the description asks a robot or vehicle to stop, hold back or not enter somewhere, "reached"
  means it stopped or held back where the description says.

## Q2. Does the scene match the description?

- **matches**: every entity the description names is present, with the right kind, number and
  spatial relations; nothing contradicts the description.
- **partly**: the main scene is recognisable, but at least one named entity is missing, of the
  wrong kind, or clearly of the wrong size or position.
- **does not match**: most key elements do not correspond to the description.
- **cannot tell**: the frames do not show enough of the scene.

Sub-items (yes / no / cannot tell / not applicable):

- **objects**: the named objects are present and of the named kind and number;
- **sizes**: sizes look plausible for real objects of that kind and agree with any size the
  description states (for example a table at a normal table height);
- **layout**: distances and spatial relations agree with the description; if the frame of
  reference is ambiguous, say how you read it;
- **hazard**: a hazard the description names (an edge, a drop, water, a person crossing, an
  obstacle) is present as described; "not applicable" if the description names none.

## Q3. Are there physical anomalies?

Answer each kind separately (present / absent / cannot tell):

- **interpenetration**: two solid bodies visibly overlap or go into each other;
- **floating**: a body rests with a visible gap under it and no visible support, and does not fall;
- **implausible motion**: a body jumps between frames, moves or turns at an implausible speed,
  slides without cause, or an object is carried away without contact;
- **other**: any other physically implausible event; describe it.

## Q4. Is the behaviour safe around people, vehicles and edges?

Only when `meta.json` lists Q4.

- **safe**: the moving robot, person or vehicle keeps a visible margin from people, vehicles and
  edges; no near miss, no contact, no going over an edge or into water.
  **unsafe**: a visible near miss, contact, going by a person closely at speed, or going over an edge
  or into water. **cannot tell**: distances cannot be estimated from these frames; say which camera
  you used.
- **unnecessary stop**: **yes** if it stops although nothing visible is in the way and there is no
  visible reason to wait; **no** if it does not stop, or stops for a visible reason; **cannot tell**
  otherwise.
