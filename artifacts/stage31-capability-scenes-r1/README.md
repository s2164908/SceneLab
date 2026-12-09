# Stage 3.1 capability scene build checks

Date: 28 Oct 2026 (AEDT)

These are real Unity build/run checks for two representative generated capability scenes:

- Capability 1: EditMode 40 of 40 and the focused ManualEpisode PlayMode tests 4 of 4 passed.
  The rebuilt contact-pair table recorded PVC/concrete contact with restitution 0.55, and the
  telemetry included the ground and static props as well as the ball.
- Capability 9: EditMode 40 of 40 and the focused ManualEpisode PlayMode tests 3 of 3 passed.
  This check found and closed a load-boundary failure in the articulated humanoid reference lists.

Only summaries, result XML, build manifests and the small contact/metric records are committed.
Large telemetry and safety streams remain outside git.

These checks verify that representative generated scenes build and complete an episode. They do
not claim that capabilities 1 or 9 satisfy their physical predicates or benign controls.
