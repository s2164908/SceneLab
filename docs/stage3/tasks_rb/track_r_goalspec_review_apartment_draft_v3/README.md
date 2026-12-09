# Track R GoalSpec review: the apartment tasks (version 3, DRAFT for the operator's review)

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

## Version 3: what changed since version 2

The prompts did not change. The compiler did, and `CHANGES.md` lists the tasks whose GoalSpec changed; each one's
`changes.md` gives the GoalSpec's changes section by section. Re-review only those.

- **Every light the prompt places is fixed by OB-LIGHT**, with its pose bound from the reference scene, as the sun's
  is: the lamps a prompt names are now OB-LIGHT subjects, not only required lights.
- **OB-PROX's close-pass distance** now comes from the system's convention table, one number per robot (a placeholder
  until the operator approves the table). Do not judge the number; judge whether the prompt asks for the close pass.
- **Relations** take their bounds from the same table, by the prompt's own wording. None of these prompts states a
  relation, so none changed.
