# obprox-close-pass-recheck-r1: OB-PROX's fixtures against DEC-58's close pass

Lane D (an AI agent), 26 Oct 2026. **Offline; no Unity launch.** The manager asked whether DEC-58's close pass (0.68 m
for the Jackal, 0.675 m for the humanoid, replacing the 0.5 m that 05 §9.7's OB-PROX row assumed) flips any
validation verdict.

**Which fixtures carry an OB-PROX on an object.** OB-PROX on a shell feature is a crossing (distance 0) whatever the
close pass is, so only the objects matter. The goals checked:

- every reference and variant goal in both families (`catalogue/*/reference/goal.json`,
  `fixtures/v2/*/variants/*/goal.json`);
- the canonical goals.

Exactly one has an OB-PROX on an object: `store_route` (and its diagnostic copy `store_route_nothr`), with
`door_store_leaf` at a hand-written 0.7 m, for the Jackal. It serves D4's control and D4's and CAL1's seeded roots.
CAL1 runs on the reference goal (`thr_living`, a crossing), so it is unaffected.

05 §9.7's "new" OB-PROX fixtures (the route kept more than 0.5 m from the requested objects) **are not built yet**.

**The distances.** `obprox_recheck.py` recomputes `verify_v2.obligations.ob_prox` on lane B's DEC-49/50 confirmation
episodes: `dec49-run/var/unity-v2/apt-val-dec49`, perturbed seeds 11/22/33, the current template. The verifier records
no OB-PROX value on a passing run, which is why it is recomputed here. Full numbers are in `obprox_distances.json`.

| Run | Seed 11 | Seed 22 | Seed 33 | Limit in the goal | DEC-58 close pass |
|---|---|---|---|---|---|
| `var-store_route` (D4's control) | 0.000 m | 0.101 m | 0.058 m | 0.7 m: pass | 0.68 m: pass |
| `apt-d4-seeded` | 0.203 m | 0.202 m | 0.202 m | 0.7 m: pass | 0.68 m: pass |

**No verdict flips.** Every distance is below 0.5 m as well, and no row falls between 0.5 m and the new limit. No
re-run is needed.

**For the fixtures still to build:** 05 §9.7's row now says the seeded route is kept beyond the close pass (0.68 m for
the Jackal, 0.675 m for the humanoid), not 0.5 m.

**Not changed:** `store_route`'s hand-written 0.7 m. It is a validation fixture's goal, not a compiled one. Moving it to
0.68 m would revise the fixture with no verdict change, which is the manager's call.
