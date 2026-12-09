# DM3 stuck: the plan's rule against a 3 s net-displacement reading, offline (r1, 23 Oct 2026)

**Why.** Lane B's traction diagnosis (`artifacts/jackal-traction-r1/`) found that no gate sees wheel slip. A Jackal that spins its
wheels on a ramp while going nowhere jitters above `H.dyn_stuck`'s 0.05 m/s, so it is caught by arrival, not by stuck (yard D10b
too). Lane A (an AI agent) checked what the plan defines and what a "going nowhere" rule would do. No Unity, no model call.

**What the plan says.** The text pins speed:
- 05 §11, DM3: "stuck = speed < 0.05 m/s for > 3 s while not arrived".
- The motion-metrics note §2.3: "speed < 0.05 m/s for > 3 s while `remainingDistance` > `stoppingDistance`".

Spinning is DM6's business. DM6 (wheel slip, deferred under BC1, soft) ends with "spinning counts toward stuck", and D10b's
row in 05 §9.2 expects "DM3 stuck (DM6 soft)". DM6 needs per-wheel ω, which telemetry v2 does not carry.

**The comparison** (`scripts/stage3_dm3_stuck_offline.py`, `results.json`):
- **current:** `speed_m_s` under 0.05 m/s for more than 3 s, away from the goal (`verifier._stuck`).
- **window:** net planar displacement over every 3 s window under 0.15 m (the plan's 0.05 m/s × 3 s), away from the goal for the
  whole window.

The inputs:
- 308 robot-episodes with full telemetry: the apartment r2 roots (`val-r455`, `val-r7`, `val-r8`, `val-r9`, `val-d6`,
  `val-d6b`), apartment r3, yard r1, r1-d14, r2 and r3, the spec-apply audit runs, and the candidates and replays of
  `stage3-replays-r1`;
- lane B's 20 traction traces (0.1 s samples; displacement along the ramp, z).

## Result

| | current | window |
|---|---|---|
| robot-episodes stuck (of 308) | 86 | 103 (+17, none cleared) |
| non-arriving robot-episodes caught by stuck (of 99) | 81 | 92 |
| **clean controls that arrive, newly stuck** | - | **6** |
| traction traces that never arrive, caught by stuck (of 11) | 5 | 11 |
| traction traces that arrive, flagged (of 9) | 0 | 0 |

**The 6 clean controls:**
- `val-r9 var-store_route` seeds 11, 22, 33 (D4's control, revision 9);
- `apt-val-r3 var-store_route` seeds 11, 22;
- `apt-val-r3 var-cart_parks` seed 22 (D6's control).

Each arrives within the deadline. The window rule flags an ordinary corner turn of the stop-and-rotate follower: 0.24 to
0.52 m of path and a 64 to 87° turn in 3 s, but only 0.143 to 0.147 m of net displacement. At the plan's own bound the window
rule would fail clean runs, and a bound that clears them would be chosen from today's runs.

## Decision (the manager, 23 Oct)

Keep DM3 as 05 §11 writes it (instantaneous speed). A Jackal that spins without moving is detected by `H.dyn_arrival`, so the
DVC verdict of a non-arriving run is unchanged; only the gate that names the failure differs. Un-deferring DM6, with per-wheel ω
in telemetry before the G1c freeze, goes to the operator as a G1c item. Lane B's "3 of 11" non-arriving runs reaching stuck was
presumably counted on 0.02 s data; these traces are 0.1 s, so the current rule reads 5 of 11 here.
