<!--
Source: src/scenelab/eval/calibration.py (git tag pilot-v1 of the pilot repository):
constants RUBRIC (prompt_adherence, expected_view_robot_visibility) and DECISION_HELP,
and the rules of rating_guide_markdown(). The rubric is the one hashed by
rater_rubric_sha256 = e4170b7958b95f3be7c2c8b50ae563842d21790fc7f0c8086fefc93cd7c9c6d8
in config/visual_gate_v1.json. The Q1 and Q2 questions and their five anchors each are verbatim;
the Q3/Q4 wording follows DECISION_HELP. All other sentences (grid layout, request paragraph,
list of expected frames, computer-only sentence and zoom hint, sentence added to Q2, working method)
are additions or adaptations for this form. The voluntary-participation note shown before this guide
is not part of this file (ABOUT_STUDY in study/build_items.py). Strip this comment when the text is
placed into the form.
-->

# Rating guide

You will rate 30 scenes. Each scene is shown as one image made of nine frames, arranged in a grid of
three rows and three columns.

* Each row is one camera. From top to bottom: **chase**, **interior_fixed**, **exterior_fixed**.
* Each column is one moment of the simulation. From left to right: **t = 0 s**, **t = 10 s**,
  **t = 20 s**.
* The label in the top-left corner of every frame names its camera and its time.

Please use a laptop or desktop computer, not a phone. You can zoom in to see details: press Ctrl
and + (Cmd and + on a Mac).

Each scene is shown with the request it was generated for, printed above the picture. The requests
are not all worded the same way. Judge each picture against the request shown with it.

Judge only what the images show. Physical measurements (pipe length, clearance, travel time) are
checked by software and cannot be seen in a still image, so do not guess at them.

## Where the robot is expected

The robot is expected to be visible in six of the nine frames:

* chase at t = 0, 10 and 20 s,
* interior_fixed at t = 10 and 20 s,
* exterior_fixed at t = 20 s.

In the other three frames the robot may legitimately be absent. Do not lower a score for that.

## Question 1 - Prompt adherence (1-5)

Does the picture show the scene the request describes?

* **5** - Everything visible matches the request: a straight, dark metal pipe open at both ends, a small robot with headlights inside it, a bright daylit yard outside, and the three requested views.
* **4** - It matches, with only minor deviations that do not change what the scene is.
* **3** - Recognisably the requested scene, but one clear requirement is weak or missing (for example the far opening is not clearly brighter than the inside).
* **2** - Several requirements are missing or wrong.
* **1** - Not the requested scene.

## Question 2 - Robot visibility in the expected views (1-5)

In the six frames marked 'robot expected', can you see the robot?

The six 'robot expected' frames are: chase at t = 0, 10 and 20 s, interior_fixed at
t = 10 and 20 s, and exterior_fixed at t = 20 s.

* **5** - The robot is clearly identifiable in all six frames.
* **4** - Identifiable in all six, but hard to make out in one.
* **3** - Identifiable in four or five of the six.
* **2** - Identifiable in one to three of the six.
* **1** - Not identifiable in any of them.

## Question 3 - Enough to judge?

Answer **Yes** if the images let you decide how to rate this scene.

Answer **No** if the images do not let you decide.

## Question 4 - Accept overall?

Answer **Yes** if you would accept this scene for the request as it stands.

Answer **No** if you would not accept it: something visible is wrong.

## Working method

Work alone and do not compare notes with other raters. Rate every scene from the image alone.
