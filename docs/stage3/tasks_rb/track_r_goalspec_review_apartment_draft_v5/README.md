# Track R GoalSpec review: the apartment tasks (version 5, DRAFT for the operator's review)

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

## Version 5: what changed since version 4

No prompt and no GoalSpec changed. One thing that earlier versions called provisional is now decided:

- **OB-PROX's close-pass distance** is the system's adopted convention: the robot's navigation clearance plus 0.25 m,
  0.68 m for the wheeled robot and 0.675 m for the humanoid. It is still not the compiler's and not the prompt's, so do
  not judge the number; judge whether the prompt asks for the close pass.

Your verdict on T-A04, which version 4 rewrote (a new prompt and its GoalSpec), is still open: review T-A04 in full
against its prompt, and confirm or change any verdict you held back while the distance was undecided.
