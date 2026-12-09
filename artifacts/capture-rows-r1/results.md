# capture-rows-r1: this batch's rows (the validation script's results table, filtered)

## apartment

| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| CAL4 | `apt-cal4` |  `H.exposure_window` | not evaluated: H.exposure_window has no window until its calibration (05 section 11.3; G2a apartment, G2b yard); the canonical medians separate on every required view (chase: seeded at least 3.472 EV from the control's median, the control within 1.5 EV; doorway_fixed: seeded at least 3.445 EV from the control's median, the control within 0.055 EV; room_fixed: seeded at least 3.468 EV from the control's median, the control within 0.431 EV); observed on the seeded run: no registry gate fails | `ref`: 3 of 3 | apt-cal4-seeded 2, ref 2 |
| D16 | `apt-d16` |  `H.dyn_shadow_presence` | not run: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout (the yard's D16 is yard-d16) | `ref`: 3 of 3 | apt-d16-seeded 2, ref 2 |
| D1 | `apt-d1` |  - | not built in the apartment: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout; built in the yard (yard-d1) | - | - |
| D17 | `apt-d17` |  - | not built in the apartment: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout; built in the yard (yard-d17) | - | - |

## yard

| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| CAL4 | `yard-cal4` |  `H.exposure_window` | not evaluated: H.exposure_window has no window until its calibration (05 section 11.3; G2a apartment, G2b yard); the canonical medians separate on every required view (chase: seeded at least 3.292 EV from the control's median, the control within 1.153 EV; gate_fixed: seeded at least 3.427 EV from the control's median, the control within 0.073 EV; yard_fixed: seeded at least 3.422 EV from the control's median, the control within 0.078 EV); observed on the seeded run: no registry gate fails | `ref`: 3 of 3 | ref 1, yard-cal4-seeded 1 |
| D1 | `yard-d1` | DM1a `H.dyn_shadow_presence` | not evaluated: DM1a is soft until its promotion (05 section 9.6); observed on the seeded run: `H.dyn_shadow_presence` on 3 of 3 seeds | `ref`: 3 of 3 | ref 1, yard-d1-seeded 1 |
| D17 | `yard-d17` | DM1b `H.dyn_shadow_ghost` | not evaluated: DM1b is soft until its promotion (05 section 9.6); observed on the seeded run: `H.dyn_shadow_ghost` on 3 of 3 seeds | `ref`: 3 of 3 | ref 1, yard-d17-seeded 1 |
