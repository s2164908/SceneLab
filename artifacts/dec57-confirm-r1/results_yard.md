| defect | task (reference) | detecting metric and gates | result | clean control (hard gates) | fixture revisions |
|---|---|---|---|---|---|
| D12a | `validation-d12a-yard` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | `ref`: 3 of 3 | ref 1, validation-d12a-yard-seeded 1 |
| RR2 (D11's mechanism) | `validation-rr2-yard` |  `H.dyn_robot_penetration` | not run | - | validation-rr2-yard-seeded 1, var-lamppost 1 |
| CAL4 | `yard-cal4` |  `H.exposure_window` | not evaluated: H.exposure_window has no window until its calibration (05 section 11.3; G2a apartment, G2b yard); the canonical medians separate on every required view (chase: seeded at least 3.298 EV from the control's median, the control within 1.159 EV; gate_fixed: seeded at least 3.427 EV from the control's median, the control within 0.073 EV; yard_fixed: seeded at least 3.422 EV from the control's median, the control within 0.078 EV); observed on the seeded run: no registry gate fails | `ref`: 3 of 3 | ref 1, yard-cal4-seeded 1 |
| D10a | `yard-d10a` |  `H.dyn_tipover` | not run | - | var-ramp20 1, yard-d10a-seeded 1 |
| D10b | `yard-d10b` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | var-ramp15 1, yard-d10b-seeded 1 |
| D14 | `yard-d14` |  `H.dyn_light_pose` | not run | - | var-pedturn 1, yard-d14-seeded 2 |
| D16 | `yard-d16` |  `H.dyn_shadow_presence` | not run | - | var-pedshade 1, yard-d16-seeded 1 |
| D2 | `yard-d2` |  `H.dyn_shadow_presence` | not run | `ref`: 3 of 3 | ref 1, yard-d2-control 1, yard-d2-seeded 1 |
| D3 | `yard-d3` |  `H.dyn_light_pose` | not run | `ref`: 3 of 3 | ref 1, yard-d3-seeded 1 |
| RR1 (D4's mechanism) | `yard-rr1` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | var-gate 2, yard-rr1-seeded 2 |
| RR6 (D10b's mechanism) | `yard-rr6` |  `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival` | not run | - | var-ramp10 1, yard-rr6-seeded 1 |
| RR7 (D2's mechanism) | `yard-rr7` |  `H.dyn_shadow_presence` | not run | - | var-humanoid 1, yard-rr7-control 1, yard-rr7-seeded 1 |
| D1 | `yard-d1` | DM1a `H.dyn_shadow_presence` | not run | - | ref 1, yard-d1-seeded 1 |
| D17 | `yard-d17` | DM1b `H.dyn_shadow_ghost` | not run | - | ref 1, yard-d17-seeded 1 |
| D6 | `yard-d6` |  - | not built, blocked: D6's outdoor slot R13 is a humanoid task (the wheeled bin parking across leg 2 at t = 5 s, carving off), and its host is blocked: the humanoid yard host's clean control (var-humanoid, A02 at 1.2 m/s on the reference route) fails two hard gates on 3 of 3 perturbed seeds: H.dyn_foot_penetration (DM4b) 0.065 m where a foot crosses curb_east and 0.024 m at curb_west (limit 0.02; A02 has no foot IK), and H.foot_floor_contact 0.02135 m (A02's idle foot; 0.01953 m in the apartment; limit 0.02); its DM4a is about 0.56 against 0.19 to 0.23 at 2.0 m/s (the manager's decision of 22 Oct: blocked, to the operator; no tuning, no route change) | - | - |
| RR3 (D6's mechanism) | `yard-rr3` |  - | not built, blocked: reserve RR3 (a cart entering from the side at t = 10 s, humanoid; D6's mechanism, the wheeled bin as the cart) needs the humanoid yard host, which is blocked: the humanoid yard host's clean control (var-humanoid, A02 at 1.2 m/s on the reference route) fails two hard gates on 3 of 3 perturbed seeds: H.dyn_foot_penetration (DM4b) 0.065 m where a foot crosses curb_east and 0.024 m at curb_west (limit 0.02; A02 has no foot IK), and H.foot_floor_contact 0.02135 m (A02's idle foot; 0.01953 m in the apartment; limit 0.02); its DM4a is about 0.56 against 0.19 to 0.23 at 2.0 m/s (the manager's decision of 22 Oct: blocked, to the operator; no tuning, no route change) | - | - |

Notes on detection:

* **D10b** (and any reserve bound to its mechanism): DM3 stuck reads instantaneous speed as 05 section 11 defines it (under 0.05 m/s for more than 3 s), so a Jackal whose wheels spin on the ramp jitters above 0.05 m/s and is detected by H.dyn_arrival, not H.dyn_stuck. Arrival is the effective detector until DM6 (wheel slip; 'spinning counts toward stuck') exists. A 3 s net-displacement reading at the plan's own bound would fail clean controls on ordinary corner turns (artifacts/dm3-stuck-offline-r1/).
