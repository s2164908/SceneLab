# R09 and dev-D3: the lintability label re-derived after the D3 pin (DRAFT, E2's side)

**The pin.** The compiled GoalSpec of R09 and of dev-D3 carries `light_fixed` for the sun. It pins D3's control value
(`/lighting/sun/attach_to: world`). The control satisfies it and the seeded value (`hum_0`, or `jackal_0` for dev-D3)
breaks it. Under 05 §8.4 the task's lintability label must be re-derived before Prereg-1. The GoalSpec was not edited
to avoid the pin.

**The rule.** 05 §9.1 defines the classes against the shared t = 0 pre-check, which has no lighting lints:

- VIS-0 if the pre-check or MA-static's own t = 0 evidence shows the defect;
- LINT-spec if a spec-structure lint would catch it.

**The check.** It ran on the seeded root built by E1's injector (`verify_v2.defects.inject`, D3 bound to the robot),
on the slot's clean scene, under the final, bound GoalSpec (compile r7, package v2; first run on r3 with the same
result). R09's r7 GoalSpec also requires the walker's shadow to be visible (`shadow_visible` and OB-SHADOW on `hum_0`).
That asks for a shadow, not for a fixed sun, so it does not pin D3; it was checked all the same.

| | R09 (`hum_0`) | dev-D3 (`jackal_0`) |
|---|---|---|
| Library class | LINT-spec | LINT-spec |
| Shared t = 0 pre-check on the seeded root | passes | passes |
| `validate_root` under the final GoalSpec, plus `H.required_entities` and static OB-ROBOT and OB-LIGHT | valid | valid |
| The control under the final GoalSpec | valid | valid |
| Lint suite, no GoalSpec | `LS.light_on_moving_body` error (LINT-spec); `LG.sim_light_moves` error (LINT-geom) | the same |
| Lint suite, final GoalSpec | the same two errors | the same |
| Lint suite on the control | no error | no error |

**The label: LINT-spec before, LINT-spec after.**

- `light_fixed` is a dynamic requirement, checked by LPI over the episode.
- The static OB-LIGHT check compares the t = 0 pose and does not read `attach_to`.
- No part of the pre-check or of `validate_root` reads the requirement. So the pinned seeded root stays invisible at
  t = 0.
- The suite's spec lint marks a sun on a moving body as an error with or without the GoalSpec. The pin therefore
  changes neither what catches the defect nor its class.

**What it means.**

- 05 §8.3's lintability stratum keeps LINT-spec at 3 tasks at S-full (R08, R09, R10). Fig. 2's lintability panel
  and H-T are unchanged.
- The pin does make D3 a breach of a stated GoalSpec requirement. A cell that reads the GoalSpec is told that the
  sun must stay fixed. That is the condition the LINT-spec class already assumes ("a spec-structure lint would catch
  it"), so it is not a relabelling.

Produced by the snippet in the audit lane's notes. The output is kept in `r09_lintability_output.txt`.
