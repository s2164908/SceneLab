# S3-B28 slice 2: the builder's static gates on the built bodies, against the Python pre-check (r1)

Run on the Linux worker on 2026-10-19 (04:06 to 04:16 local time, under the worker lock) by the E2 lane, an AI agent session. The code is commit `f72d4d5` on `ws-b/apartment-gates` (main `8893907` plus slice 2; `UnityProjectV2` hashes to `b1b13f7c2ebc...` in every launch),
run by `scripts/unity_v2_suite.py` (Build and EditMode only, no PlayMode) under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU): seven launches of about 85 s.

**What is measured.** `StaticGates` (`Runtime/Spec`, a pure C# port of `scenelab.contracts.v2.precheck`: box overlap, out of bounds, support on the floor, on an instance and on a wall, the straight route corridor) runs at the end of P5 on the bodies the builder BUILT
(each object's and motif member's collider box in the world, each robot's catalogue footprint at its holder's pose) and writes `static_findings`, `builder_placement_mismatches` and `static_bodies_checked` into the P5 phase record. `scripts/unity_v2_static_gates_check.py` reads a run's `build_phases.json` and
computes `precheck_errors` on the spec and catalogue the run was given; they must agree, and no body may be placed more than 1 mm or 0.01 degrees from the spec's own body.

| Run (spec, catalogue) | Build, EditMode | Bodies | Placement mismatches | Unity findings | Python findings | Agree |
|---|---|---|---|---|---|---|
| `gates-ref-1p0`: the draft reference apartment, door 1.0 m (`catalogue/apartment_v1`) | passed, 38 of 38 | 28 | 0 | none | none | yes |
| `gates-ref-1p3`: the same layout, every door 1.3 m (catalogue rebuilt for the door leaf) | passed, 38 of 38 | 28 | 0 | none | none | yes |
| `gates-dev-apartment`: `apartment_canonical`, development catalogue | passed, 38 of 38 | 10 | 0 | none | none | yes |
| `gates-dev-yard`: `street_yard_canonical`, development catalogue | passed, 38 of 38 | 11 | 0 | none | none | yes |
| `gates-seed-cal2`: E1's seeded root `dev-cal2-apartment` (a chair lifted off the floor) | passed, 38 of 38 | 10 | 0 | `support` on the chair | the same | yes |
| `gates-seed-cal3`: `dev-cal3-apartment` (a robot spawn moved) | passed, 38 of 38 | 10 | 0 | `corridor` and `overlap` on the cart | the same | yes |
| `gates-seed-d15`: `dev-d15-apartment` (a door narrowed to 0.40 m, defect D15) | passed, 38 of 38 | 10 | 0 | `corridor` on the Jackal's route (doorway too narrow) | the same | yes |

So the **draft reference apartment passes the static gates in the built scene at both door widths** (no finding, every body where the spec puts it), the seeded defects are found in the built scene as Python finds them in the spec, and EditMode now runs 38 tests, the two new ones being
`StaticGatesTests.BuiltBodies_AreTheSpecsBodies_AndFindTheSameProblems` and `ASeededLiftAndAShove_AreFoundInTheBuiltScene_AsTheSpecFindsThem`. The second test builds the supplied spec twice more, with a static object lifted 0.3 m off the floor and then put 3 m beyond the shell's east edge, and requires the built scene to show the `support` and the `out_of_bounds` finding exactly as the spec does.

**The broad parity sweep** is offline (`tests/unity_v2/test_static_gates.py`, compiled from the same C# by the offline tool): the C# findings (code and pointer) equal Python's on 3,255 cases: the canonical fixtures, the draft reference apartment, the 30 seeded and control specs of E1's defect fixtures
(`fixtures/v2/defects`, S3-B13) and, for each of the 34 bases, up to 120 seeded perturbations that the schema accepts (3,221 in all: objects moved, lifted, turned, scaled and re-supported, robots and routes moved, doors narrowed). 2,371 cases have findings (support 1,654, corridor 1,991, out of bounds 1,215, overlap 608) and 884 are clean. No gap in the Python pre-check turned up.

**Not covered.** The gates are the t = 0 pre-check's: no turn sweep, no mover schedule, no lighting lint (the frozen lint suite and the capture-based gates are separate, S3-B30, S3-B36). The robot's footprint is the catalogue box, not the articulation's colliders. The built bodies are compared with the spec's by 1 mm, so a model whose collision box is not the catalogue's would show as a mismatch, not as a finding.

Files: `results.json`, and per run `static_gates.json` (the comparison), `summary.json`, `build_receipt.json`, `build_phases.json`.
