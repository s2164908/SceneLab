# Track R GoalSpec review: the apartment tasks (version 4, DRAFT for the operator's review)

**For RB.** Each `tasks/<id>/` holds one task: the clean prompt a user wrote (`prompt.md`) and the GoalSpec v2 the goal
compiler made from that prompt alone (`goalspec.json`, a DRAFT). Review each GoalSpec against its prompt only.

**Bound fields.** The robot's start and goal regions (`OB-ROBOT`'s `start_region` and `goal_region`) and the light poses
(`OB-LIGHT`'s `sun` and `light_poses`) are bound from the reference scene by a fixed rule, not compiled from the prompt.
Check them only for plausibility against the prompt (is the trip where the prompt puts it; is the sun roughly where the
prompt's words put it); everything else is the compiler's reading of the prompt.

- Does it require what the prompt asks for: the robot, the moving objects, the rooms of the trip, the lights, any
  feature the robot crosses, the payload, a shadow the prompt wants seen?
- Does it require anything the prompt does not ask for: a value, a range, a relation or an obligation with no basis
  in the prompt?
- Are the start and goal regions plausibly where the prompt starts and ends the trip, and is the robot the one the
  prompt names?

Write a verdict per task (accept, or the changes you would make and why). The tasks are in no particular order.

## Version 4: what changed since version 3

One task changed, and `CHANGES.md` names it. Its prompt now describes a different walk past the furniture, and its
GoalSpec follows the prompt. Re-review only that task. Nothing else in the compiler or the other prompts changed.
