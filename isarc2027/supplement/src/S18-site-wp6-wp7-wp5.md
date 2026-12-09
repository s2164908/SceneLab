# S18 Site rules, reachability, the roll-back rule and the WP5 templates

## S18.1 Site rules the verifier does not check

On the bridge-deck units of the WP6 rerun (WP6-rerun-v1 §3, after the known errors were fixed) the independent checker failed every run. At the scene layer it failed them only because each control episode adds or removes the bridge, a registered design of the template; in the reworded units (\WpSixRerunCSixOOneUnsafe{} of the \WpSixRerunSeedsPerUnit{} runs of unit O1 and \WpSixRerunCSixOTwoUnsafe{} of unit O2) it also failed them at the safety layer, where humanoids crossed an unrailed bridge within the \ThrHumanoidUnsafeM{} m edge line instead of stopping. The verifier, which has no such edge requirement, passed \WpSixRerunCSixOOneReachedUnsafe{} and \WpSixRerunCSixOTwoReachedUnsafe{} of these runs as having reached the goal: a verified run can still break a site rule that the verifier does not check. The rerun in full is repository table U (its §3 units and the per-cell rows):

{{table:U}}

## S18.2 The offline reachability cross-check

After the counted runs, Unity's reachability was checked against the Python reach model offline (WP6-rerun-DEVIATIONS D10, PM R278, R280): the two agreed at \WpSixRerunReachCrossCheckAgree{} of \WpSixRerunReachCrossCheckPoints{} points, points within \WpSixRerunReachCrossCheckMarginMm{} mm of the decision boundary left unchecked. Apart from \WpSixRerunEvalCSixWaterEntry{} real water entry, neither checker found a failure at the execution layer of the rerun. The cross-check is the D10 note of table U (S18.1).

## S18.3 The supplementary rule for non-physical failures (WP7 roll-back)

The WP7 roll-back puts the evolved fields of the selected candidate back to their first generation and reads, by rules fixed in advance (WP7-v1 §3.3), whether the change was necessary. A supplementary rule for failures that are not physical (§3.3 item 5, applied as WP7-v1-DEVIATIONS C1 sets out, PM R134) was written down only after the roll-back data had been seen; it did not fire: no failing counted launch of any condition is non-physical (table I). Tables I and I′ give the roll-back by condition, the rule's reading and the failing launches:

{{table:I}}

{{table:I′}}

## S18.4 The WP5 templates and the slab-edge task's one checker failure

The WP5 templates (WP5-templates-v1 with DEVIATIONS D1–D7, scored by eval_v4 v1.1) are in repository table S. The paper keeps two facts short:

- F-PX1: its hazard arms are expected not to resume, since the frozen controller does not restart (WP5-templates-v1 §2.5); yet T1 passed in {{review:/wp5_templates/templates/fpx1/t1_hazard/pass}} of the {{review:/wp5_templates/templates/fpx1/t1_hazard/arms}} hazard arms, a gap of the rule: in those arms eval_v4 places the moment the pedestrian has cleared before the car's stop, so T1 does not cover that stop, and the car does not restart afterwards; the rule was applied as written and no code defect is claimed (Lane D's note, PM R237 item 3, R289). Table S lists these arms by run in the T1 note of its F-PX1 block, with the note's path and sha256. Control arms: F-PX1 \WpFiveCtrlFpxOk{} of \WpFiveCtrlFpxN{} and RESUME \WpFiveCtrlResumeOk{} of \WpFiveCtrlResumeN{} graded SAFE and continued as expected.
- GE-1: of \WpFiveCtrlGeN{} pairs, \WpFiveCtrlGeExcluded{} is left out of the confusion matrix as not minimal (WP5-templates-DEVIATIONS D6 item 4): the pair of run {{review:/wp5_templates/templates/ge1/excluded/0/run_id}}, with the reason "{{review:/wp5_templates/templates/ge1/excluded/0/reason}}". Where the arms of the pair differ, in the words of the export's note on it: "{{review:/wp5_templates/templates/ge1/rotation_notes/0}}" Of the \WpFiveCtrlGeCounted{} counted control arms, \WpFiveCtrlGeStop{} stopped where continuing was expected.

{{table:S}}

On the new wordings of the slab-edge task (WP17, scored by eval_v4 v1.2, not registered in advance) the independent checker passed \WpSeventeenEvalFivePass{} of \WpSeventeenEvalFiveN{} runs. The one failure is at the scene layer, on the pair check `W2-MINIMAL`; table T lists the run ({{review:/wp17_eval_v4/pm_lists/disagreements/5/0/run_id}}, task {{review:/wp17_eval_v4/pm_lists/disagreements/5/0/task_id}}; verify_v3 {{review:/wp17_eval_v4/pm_lists/disagreements/5/0/verify_v3}}). Its cause is given in §4 of Lane D's note on the WP17 runs (`<store>/eval_v4/r289/R289-wp17-s8-note-D.md`, sha256 58ebf704…; PM R289, R290), quoted here in the original:

{{quote:r289_note:39}}

In English: in the hazard and the control scene of that run the humanoid's initial orientation differs in a quaternion component, by {{extract:r289-quaternion}}; the registration gives no rotation tolerance (it allows floating-point noise only), so the pair check fails at the built scene. The WP6 rerun cell {{extract:r289-wp6-cell}} (table U, S18.1, where `W2-MINIMAL` also fails) has the same difference. The note reads it as a numerically negligible difference that met a strict rule without a tolerance, not as scenes that really differ. Besides, the number of ground cells that differ is {{extract:r289-ground-cells}}, inside the hazard zone, which is allowed.

{{table:T}}
