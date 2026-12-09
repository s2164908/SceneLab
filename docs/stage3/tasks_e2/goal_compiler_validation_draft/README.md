# The v2 goal compiler against the hand-written GoalSpecs (DRAFT; compile r3, 23 Oct)

The compiler's quality, read against the four hand-written GoalSpecs:

- the apartment and yard reference GoalSpecs, `catalogue/*/reference/goal.json`;
- the canonical fixtures, `fixtures/v2/goals/*_canonical.json`.

Each was compiled from its own prompt, then bound to its own scene (`bind_track_r`). All four scenes are valid roots
under their bound GoalSpecs. The compile took 4 of 4 tasks in 6 calls and cost US$0.019. There were two retries: a
parcel named as an entity, and an OB-LIGHT that left the sun's pose empty while naming the sun. Earlier runs cost US$0.023
(r1) and US$0.016 (r2). The section-by-section differences are in `diff.md`. The recurring ones:

- **`protected_feature_ranges`:** never written. The hand-written GoalSpecs pin thresholds and curbs to [0, 0.05] and
  [0, 0.08] m, and those prompts state no height. The role prompt forbids inferring a value, so this follows from it.
- **OB-PROX:** missing for a threshold the prompt does not name.
- **Extras:** an extra `shadow_visible` in three of four.
- **Missing hard constraints:** the apartment reference misses the west window and the store room among its required
  entities.
- **Fewer `required_views`:** the hand-written GoalSpecs always add `chase`.
- **Relations:** the hand-written `on` and `near` relations are missing. Their prompts do not state them.
