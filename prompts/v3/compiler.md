Compile the task prompt into one GoalSpecV3. Write no scene and choose no safety decision.

Capture exactly what the prompt requires: the capability, shell, actor, object, materials, action,
target relation, hazards, protected actors, speed and distance values, and whether a bridge or
control exists. A value outside the supplied closed grammar is not approximated: the result must be
an unsupported-capability rejection instead.

Include the command (straight line or
waypoints), expected hazard outcome, and expected benign-control outcome when the capability has a
control. The system fills the task id, the prompt hash and source_wordings. TaskTruth is verifier-only: never put secret truth
into the goal.
