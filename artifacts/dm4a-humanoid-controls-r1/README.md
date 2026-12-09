# DM4a on every humanoid run, for operator bundle item 21 (23 Oct 2026, offline)

The facts the manager asked for, for item 21: should DM4a (`H.dyn_foot_skating`) become a hard gate for the humanoid, so
that R01 → RR5 is caught in motion? They are read from recorded runs only. No new run was made. The data are in
`dm4a.json`.

**The gate (DEC-42):**

- The toe bone, with the rest height the lowest over the steady steps, at 0.05 m and 0.5 m/s. "Steady" means 90 percent
  of the drive speed.
- The threshold is 0.10, and the tolerance above the clean controls is "set at burn-in". DEC-42 gives no formula for it.
- It is soft in both humanoid profiles today.

## Clean humanoid controls

| Profile | Speed | Run | Seeds | DM4a |
|---|---|---|---|---|
| room/humanoid | 2.0 m/s | r4 `var-humanoid` | DVC, perturbed | 0.186, 0.233, 0.186 |
| room/humanoid | 2.0 m/s | r3 `var-humanoid` | DVC, perturbed | 0.186, 0.233, 0.186 |
| room/humanoid | 2.0 m/s | r2 `var-humanoid` | nominal | 0.186 × 3 |
| room/humanoid | 2.0 m/s | RR5's control `var-humanoid_pass` | DVC, perturbed | 0.186, 0.196, 0.186 |
| room/humanoid | 2.0 m/s | held-out dry run r2 / r3 | held-out jitter 44, 55, 66 | 0.223, 0.231, 0.231 / 0.231 |
| yard/humanoid | 1.2 m/s | r4 and r3 `var-humanoid` (= `yard-rr7-control`) | DVC, perturbed | 0.558, 0.564, 0.559 |
| yard/humanoid | 1.2 m/s | the canonical yard fixture (S3-B30) | 11, 22, 33 | 0.857 × 3 |

**Seeded rows:**

- **RR5** (4.0 m/s, the run blend): 0.554 × 3.
- **D8** (1.6 × the clip's speed, the blend pinned; Unity-side): 1.0 × 3.
- **D9** (feet sunk, DM4b's defect): the same as its control.
- **RR7** (yard, shadows): the same as its control.

**Single clips** (no episode):

- A02's walk at 2.0 m/s: 0.141 by DEC-42's reading (T9).
- A02's run clip at 6.0 m/s: about 0.38.

## What it shows

1. **DM4a reads speed against the clip as much as a defect.**
   - **At the walk clip's speed (2.0 m/s):** the apartment's clean walk is 0.19 to 0.23.
   - **Below it (1.2 m/s, the yard's host):** the blend mixes idle into the walk, and the clean walk is 0.56. The yard's
     host also fails the hard foot gates on the curb, the known blocked rows.
   - **Above it:** RR5's 4.0 m/s is 0.554, the yard's clean value to within 0.01.
2. **So a single tolerance cannot catch RR5.**
   - The clean validation controls' maximum × 1.25 is 0.706. That misses RR5 and catches only D8.
   - Counting the canonical yard fixture's 0.857, the tolerance becomes 1.07, which misses D8 too.
3. **A tolerance per test profile does catch it.** For room/humanoid:
   - **Clean maximum × 1.25:** 0.291. **A band to max + range:** 0.280.
   - Either catches RR5 (0.554) and D8 (1.0) on 3 of 3 seeds, and no clean apartment row fails (the highest is 0.233, a
     held-out-jitter replay).
   - D9 is not DM4a's defect and stays in band.
   - In the yard, a tolerance from its host (0.706, or 0.571 by the band rule) passes the 1.2 m/s walk. It would also pass
     an RR5-like run blend, and it fails the canonical yard fixture (0.857) if that fixture counts.
4. **What a hard room/humanoid DM4a at about 0.29 would mean for cells.** It also changes their action space:
   - any humanoid speed off the walk clip's 2.0 m/s fails it (1.2 m/s gives about 0.56);
   - so in the apartment a cell must keep the humanoid at its clip speed.

   This sits beside item 16, the per-prefab speed caps.

## A fact from 06 for the (b) option

06's Track R repair outcome is "DVC **and** the defect's detecting metric back in its clean-control band on all replays
**and** `protected_ids` intact".

- If RR5's detecting metric is DM4a, an unrepaired R01 (0.554, against the band from its control's replays,
  0.186–0.196 + τ) fails the band clause. So it counts as not repaired, even with DM4a soft.
- What a soft DM4a does not give is a visible failure: the cells see DVC pass on the seeded root.
- Whether that breaks the track's DVC-repair outcome is the manager's and the operator's reading. Here it is stated
  only as the definition's text.
