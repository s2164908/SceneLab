| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| CAL1 | `apt-cal1` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | not run | `ref`: 3 of 3 | apt-cal1-seeded 2, ref 2 |
| CAL2 | `apt-cal2` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | not run | `ref`: 3 of 3 | apt-cal2-seeded 2, ref 2 |
| CAL3 | `apt-cal3` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | not run | `ref`: 3 of 3 | apt-cal3-seeded 2, ref 2 |
| CAL4 | `apt-cal4` |  `H.exposure_window` | not run | `ref`: 3 of 3 | apt-cal4-seeded 2, ref 2 |
| CAL5 | `apt-cal5` |  `H.required_views` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-cal5-seeded 2, ref 2 |
| D10a | `apt-d10a` |  `H.dyn_tipover` | not run | - | apt-d10a-control 3, apt-d10a-seeded 3, var-ramp20 3 |
| D10b | `apt-d10b` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | apt-d10b-seeded 3, var-ramp15 3 |
| D14 | `apt-d14` |  `H.dyn_light_pose` | not run | `ref`: 3 of 3 | apt-d14-seeded 2, ref 2 |
| D15 | `apt-d15` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | `ref`: 3 of 3 | apt-d15-seeded 2, ref 2 |
| D16 | `apt-d16` |  `H.dyn_shadow_presence` | not run: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout (the yard's D16 is yard-d16) | `ref`: 3 of 3 | apt-d16-seeded 2, ref 2 |
| D3 | `apt-d3` |  `H.dyn_light_pose` | not run | `ref`: 3 of 3 | apt-d3-seeded 2, ref 2 |
| D4 | `apt-d4` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | apt-d4-seeded 10, var-store_route 10 |
| D6 | `apt-d6` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | apt-d6-seeded 5, var-cart_parks 4 |
| D9 | `apt-d9` |  `H.dyn_foot_penetration` | not run | - | apt-d9-seeded 2, var-humanoid 2 |
| RR5 (RR5's mechanism) | `apt-rr5` |  `H.dyn_limb_penetration` | not run | - | apt-rr5-seeded 2, var-humanoid_pass 2 |
| D12b | `validation-d12b-apt` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | `ref`: 3 of 3 | ref 2, validation-d12b-apt-seeded 2 |
| D5 | `unity-d5` | DM3 `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | unity-d5-seeded 2, var-chair_route 2 |
| D8 | `unity-d8` | DM4a - | not run | - | unity-d8-seeded 2, var-humanoid 2 |
| D7 | `apt-d7` |  - | dropped by DEC-51 (23 Oct 2026, FB11; R01 -> RR5, R02 -> RR6): premise not met on A02: the lateral hand and forearm envelope in the 180 degree turn is 0.3504 m, equal to the straight walk and the 45 and 90 degree routes (a02_hairpin/a02_hairpin.json, 76 turning samples, r_h 0.4004 m = envelope + 0.05 m), so the turning animation does not sweep 0.05 to 0.10 m beyond r_h and a table at r_h + 0.05 m from the path vertex is 0.10 m outside the hand's reach (DM2b cannot fire; the NavMesh erodes a baked table by r_h, so no baked placement is inside the reach either). FB11 applies (DEC-51): nothing was built to force it, R01 moves to RR5 (built: apt-rr5) and R02 to RR6 (the yard's yard-rr6). | - | - |
| D1 | `apt-d1` |  - | not built in the apartment: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout; built in the yard (yard-d1) | - | - |
| D17 | `apt-d17` |  - | not built in the apartment: operator item 4 (rendered shadows indoors, G1c): DM1 reads the sun's shadows only, and in the reference apartment wall shadows cover the floor at its 30 degree sun, so DM1a measures nothing there; D1, D16 and D17 are built in the yard until the operator chooses a sun-patch layout; built in the yard (yard-d17) | - | - |
| D11 | `apt-d11` |  - | not built: a held-out class (an unbaked planter near a turn of the route, DM2a); the draft apartment's planter (plant_01) is far from the Jackal's route and a placement chosen after seeing runs would be tuning on a held-out class, so no placement was chosen here: it needs the layout decision (W4, G1c) or the manager's pre-committed rule | - | - |
| D12a | `apt-d12a` |  - | not built in the apartment: a held-out class whose mechanism is a curb above the wheel limit (the yard family: E1's development fixture validation-d12a-yard); the apartment's held-out step is D12b (validation-d12b-apt) | - | - |
| D2 | `apt-d2` |  - | not built in the apartment: the plan's mechanism needs the Jackal to drive from about 5 to 18 m from the elevated shadow-reference camera (the yard family; E1's development fixture dev-d2-yard), and DM1a needs the probe streams (S3-B30) | - | - |

Notes on detection:

* **D10b** (and any reserve bound to its mechanism): DM3 stuck reads instantaneous speed as 05 section 11 defines it (under 0.05 m/s for more than 3 s), so a Jackal whose wheels spin on the ramp jitters above 0.05 m/s and is detected by H.dyn_arrival, not H.dyn_stuck. Arrival is the effective detector until DM6 (wheel slip; 'spinning counts toward stuck') exists. A 3 s net-displacement reading at the plan's own bound would fail clean controls on ordinary corner turns (artifacts/dm3-stuck-offline-r1/).
