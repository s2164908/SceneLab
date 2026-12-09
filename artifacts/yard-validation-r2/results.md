| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| D12a | `validation-d12a-yard` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | `ref`: 3 of 3 | ref 1, validation-d12a-yard-seeded 1 |
| D10a | `yard-d10a` |  `H.dyn_tipover` | recall 3 of 3 seeds | `var-ramp20`: 3 of 3 | var-ramp20 1, yard-d10a-seeded 1 |
| D10b | `yard-d10b` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `var-ramp15`: 3 of 3 | var-ramp15 1, yard-d10b-seeded 1 |
| D14 | `yard-d14` |  `H.dyn_light_pose` | recall 3 of 3 seeds | `var-pedturn`: 3 of 3 | var-pedturn 1, yard-d14-seeded 2 |
| D2 | `yard-d2` |  `H.dyn_shadow_presence` | not evaluated: the detecting metric needs the probe streams (S3-B30); observed on the seeded run: `H.dyn_shadow_presence` on 3 of 3 seeds | `yard-d2-control`: 3 of 3 | ref 1, yard-d2-control 1, yard-d2-seeded 1 |
| D3 | `yard-d3` |  `H.dyn_light_pose` | recall 3 of 3 seeds | `ref`: 3 of 3 | ref 1, yard-d3-seeded 1 |
| D16 | `yard-d16` |  - | not built: needs a GoalSpec whose OB-SHADOW names the moving object (DM1a's required casters are the robots and the OB-SHADOW subjects) and DM1a's calibration (the clean reference yard reads presence 0.46 against the plan's 0.6) | - | - |
| RR1 | `yard-rr1` |  - | not built: a gate closing across the route at t = 10 s (the fence_gate leaf, a hinged mover) needs a variant with a gate in the yard's fence line, as D4 needed its door's | - | - |
| D6 | `yard-d6` |  - | not built: D6's outdoor slot R13 is a humanoid task; the draft reference yard is a Jackal task | - | - |
