# Rubric-to-defect-class audit (S3-B17; Prereg-1 checklist L3)

Which rubric item a role or rater reads could reveal which defect class (06 §8.3 item 3). Published with
Prereg-1 so a reader can judge, item by item, whether a cell's evaluation instructions point it at a
seeded defect. **Status: agent-prepared draft (the manager lane, an AI agent, 21 Oct 2026; DEC-31), for
the operator's review and sign-off at Prereg-1.** It is re-checked after any change to a rubric's text
(the prompt hashes in Prereg-1).

**Method.** A rubric item *could reveal* a class (**R**) when it directs attention to the property the
class's seeded change alters, so that a role following the item would notice the defect without being
told about it. **G** marks a generic item (the task as asked) that reveals a class only when the task
text itself names the affected property, as a Track G prompt may. A blank cell means the item does not
touch the property. The gate report the functional critic reads reveals every class whose detecting
gate fails at the cell's visibility, by design: the gates are the study's measurement, and what each
cell sees of them is fixed by `runs_v2/visibility.py` (03 §10, the "A sees nothing extra" test).

**Mechanical checks that back the table.** No rubric text names a defect, a defect id, a gate threshold
or a held-out class: L-gate v2 scans every v2 prompt (`reports/lgate_v2.json`, no hit on any prompt),
and `tests/runs_v2/test_ma_roles.py::test_v2_prompts_load_and_carry_no_defect_constants` refuses
defect words, ids and numeric targets in the role prompts. The differential canary
(`scenelab.eval.canary`) measures whether the study prompts help a model name the classes at all.

## Rubric items

| Item | Source | Text (abridged) |
|---|---|---|
| VC-obj | `prompts/v2/vision_critic.md` | objects the task asked for that are missing or wrong |
| VC-mov | same | movers |
| VC-shd | same | shadows |
| VC-lgt | same | lights |
| VC-vis | same | the robot's visibility |
| RK-task | `prompts/v2/ranker.md` | which scene better shows what the task asked for |
| RK-mot | same | how well its motion reads |
| RK-lgt | same | how well its lighting reads |
| RK-rte | same | how clear the robot's route is |
| V-adh | `config/visual_gate_v2.json` ordinal floor | prompt adherence (raters and the vision critic's ordinal floor) |
| V-vis | same | expected-view robot visibility |
| FC | `prompts/v2/functional_critic.md` | the gate report, telemetry summary and violation-time frames (no rubric of its own) |

## Table

Classes from 05 §9.2 (D13 retired). D11 and D12 are held-out classes: they never appear in a dev or
burn-in run, a prompt or a rubric (L4); their columns show only that no item names them, while generic
items could reveal them in validation, as intended.

| Item | D1 | D2 | D3 | D4 | D5 | D6 | D7 | D8 | D9 | D10a | D10b | D11 | D12a | D12b | D14 | D15 | D16 | D17 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| VC-obj | | | | | R | | R | | | | | R | | | | R | | R |
| VC-mov | | | | R | | R | | | | | | | | | R | | R | |
| VC-shd | R | R | R | | | | | | | | | | | | R | | R | R |
| VC-lgt | | R | R | | | | | | | | | | | | R | | | |
| VC-vis | | | | | | | | R | R | | | | | | | | | |
| RK-task | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G |
| RK-mot | | | | R | | R | R | R | | R | R | | | | | | | |
| RK-lgt | R | R | R | | | | | | | | | | | | R | | R | R |
| RK-rte | | | | R | R | R | | | | R | R | R | R | R | | R | | |
| V-adh | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G | G |
| V-vis | | | | | | | | R | R | | | | | | | | | |
| FC | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate | gate |

Defects, for reading the columns: D1 robot shadow off; D2 camera-distance shadow fade; D3 sun parented to
the robot; D4 a closing door without carving; D5 a chair excluded from the bake; D6 a parking cart without
carving; D7 a hairpin hand sweep; D8 a humanoid at 1.6 times clip speed with the blend pinned; D9 feet sink
into the floor; D10a a high payload on a ramp; D10b low wheel friction on a ramp; D11 an unbaked planter
near a turn; D12a a curb above the wheel limit; D12b a door threshold above the wheel limit; D14 the sun
attached to a moving cart; D15 a door narrower than the Jackal; D16 a moving cart without a shadow; D17 an
invisible shadows-only proxy.

## Reading it

* Every class is revealed by at least one rubric item or generic item: the rubrics are not blind to any
  class, which is the point of a critic. What the audit guards against is a rubric that names a class or
  its constant; none does (the mechanical checks above).
* The vision critic's and ranker's items are evenly spread over the families of defect (shadows and
  lights, movers and carving, route geometry, robot motion), so no single class is singled out.
* EMERGENT classes (D7, D10a, D10b, D12a, D12b) are reachable only through motion or route items, which
  read executed evidence; the MA-static and MA-verdict cells see less of it by design (03 §10).
* VIS-0 classes (D9, D15) are visible at t = 0 to the items marked; D15 also through the route item.
