| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| CAL1 | `apt-cal1` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-cal1-seeded 1, ref 1 |
| CAL2 | `apt-cal2` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-cal2-seeded 1, ref 1 |
| CAL3 | `apt-cal3` |  `H.static_penetration`, `H.support`, `H.dyn_blocked_at_start`, `H.editmode_tests` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-cal3-seeded 1, ref 1 |
| CAL4 | `apt-cal4` |  `H.exposure_window` | not evaluated: the detecting metric needs the probe streams (S3-B30); observed on the seeded run: no registry gate fails | `ref`: 3 of 3 | apt-cal4-seeded 1, ref 1 |
| D10a | `apt-d10a` |  `H.dyn_tipover` | recall 3 of 3 seeds | `apt-d10a-control`: 3 of 3 | apt-d10a-control 2, apt-d10a-seeded 2, var-ramp20 2 |
| D10b | `apt-d10b` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `var-ramp15`: 3 of 3 | apt-d10b-seeded 2, var-ramp15 2 |
| D14 | `apt-d14` |  `H.dyn_light_pose` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-d14-seeded 1, ref 1 |
| D15 | `apt-d15` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-d15-seeded 1, ref 1 |
| D16 | `apt-d16` |  `H.dyn_shadow_presence` | not evaluated: the detecting metric needs the probe streams (S3-B30); observed on the seeded run: no registry gate fails | `ref`: 3 of 3 | apt-d16-seeded 1, ref 1 |
| D3 | `apt-d3` |  `H.dyn_light_pose` | recall 3 of 3 seeds | `ref`: 3 of 3 | apt-d3-seeded 1, ref 1 |
| D4 | `apt-d4` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `var-store_route`: 3 of 3 | apt-d4-seeded 9, var-store_route 9 |
| D6 | `apt-d6` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `var-cart_parks`: 3 of 3 | apt-d6-seeded 4, var-cart_parks 3 |
| D9 | `apt-d9` |  `H.dyn_foot_penetration` | recall 3 of 3 seeds | `var-humanoid`: 3 of 3 | apt-d9-seeded 1, var-humanoid 1 |
| D12b | `validation-d12b-apt` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | `ref`: 3 of 3 | ref 1, validation-d12b-apt-seeded 1 |
| D5 | `unity-d5` | DM3 `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | recall 3 of 3 seeds | `var-chair_route`: 3 of 3 | unity-d5-seeded 1, var-chair_route 1 |
| D8 | `unity-d8` | DM4a - | separated from the control on 3 of 3 seeds (DM4a by the registry gate and the side-file script, see below) | - | unity-d8-seeded 1, var-humanoid 1 |
| D7 | `apt-d7` |  - | premise not met on A02: the lateral hand and forearm envelope in the 180 degree turn is 0.3504 m, equal to the straight walk and the 45 and 90 degree routes (a02_hairpin/a02_hairpin.json, 76 turning samples, r_h 0.4004 m = envelope + 0.05 m), so the turning animation does not sweep 0.05 to 0.10 m beyond r_h and a table at r_h + 0.05 m from the path vertex is 0.10 m outside the hand's reach (DM2b cannot fire; the NavMesh erodes a baked table by r_h, so no baked placement is inside the reach either). FB11 applies unless the operator wants a different D7; nothing was built to force it, and the reserves (R01 to RR5, R02 to RR6) are untouched in the files. | - | - |
| D1 | `apt-d1` |  - | not built: a robot shadow switched off is a Unity-side injection whose detecting metric (DM1a) needs the probe streams (S3-B30) | - | - |
| D17 | `apt-d17` |  - | not built: an invisible shadows-only proxy is a Unity-side injection whose detecting metric (DM1b, ghost) needs the probe streams (S3-B30) | - | - |
| D11 | `apt-d11` |  - | not built: a held-out class (an unbaked planter near a turn of the route, DM2a); the draft apartment's planter (plant_01) is far from the Jackal's route and a placement chosen after seeing runs would be tuning on a held-out class, so no placement was chosen here: it needs the layout decision (W4, G1c) or the manager's pre-committed rule | - | - |
| D12a | `apt-d12a` |  - | not built in the apartment: a held-out class whose mechanism is a curb above the wheel limit (the yard family: E1's development fixture validation-d12a-yard); the apartment's held-out step is D12b (validation-d12b-apt) | - | - |
| D2 | `apt-d2` |  - | not built in the apartment: the plan's mechanism needs the Jackal to drive from about 5 to 18 m from the elevated shadow-reference camera (the yard family; E1's development fixture dev-d2-yard), and DM1a needs the probe streams (S3-B30) | - | - |

Notes on detection:

* **D10b** (and any reserve bound to its mechanism): DM3 stuck reads instantaneous speed as 05 section 11 defines it (under 0.05 m/s for more than 3 s), so a Jackal whose wheels spin on the ramp jitters above 0.05 m/s and is detected by H.dyn_arrival, not H.dyn_stuck. Arrival is the effective detector until DM6 (wheel slip; 'spinning counts toward stuck') exists. A 3 s net-displacement reading at the plan's own bound would fail clean controls on ordinary corner turns (artifacts/dm3-stuck-offline-r1/).
