# Track R clean tasks after DEC-49 and DEC-50 (lane B's `ws-b/dec49-dec50` 5e1b610, merged 23 Oct)

DEC-49 makes every Jackal-route doorway 1.2 m. DEC-50 adds the step rule: the Jackal's follower makes no in-place turn
while a wheel is on a threshold or a curb. The recheck covers all 11 Track R clean scenes, on the merged fixtures. RR5's
variant and fixtures are regenerated on the 1.2 m doorways, as revision 2 in the apartment registry.

- **The GoalSpecs do not change.** All 11 have the same entity index as before, since door widths are not in it, and
  the same bound GoalSpec, since spawns, goals and light poses did not move. Packages v3 and v4 stand.
- **The acceptance passes 11 of 11**, with no waiver: static (`validate_root` with the pre-check, `H.required_entities`,
  and the static OB-ROBOT and OB-LIGHT checks), and the route in motion.
- **The route check** (`clean_task_check_post_dec49.md`, L-sim on the spec routes) is unchanged.
  - Every OB-MOVE and OB-PROX distance is the same, R11's longer store-door leaf (1.1 m) included.
  - Every bound box is in the same room, with the same clearance.
- **What this cannot see.** The recorded clean episodes (r4's and RR5's) are of the pre-DEC-49 scenes, so the check now
  marks them stale and does not read them.
  - The route check follows the spec's waypoints, so neither DEC-50's follower behaviour nor the NavMesh path through
    the wider doorways is checked here.
  - Both need fresh clean episodes on the DEC-49/50 template, from the next re-validation. Then
    `scripts/stage3_clean_task_check.py --runs <that root>` and the package build's `--runs` read them.
