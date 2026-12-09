# RR5 built and validated (DEC-51, 23 Oct 2026)

**Why.** DEC-51 drops D7, and FB11 applies (05 §9.6): R01 → RR5, R02 → RR6. 05 §9.5 defines RR5 as "humanoid in the
run-blend speed range past furniture at r_h + 0.05 m (I, humanoid; LINT-spec)". Before RR5 could be written as a spec,
the humanoid needed a per-prefab speed cap: the schema had capped every robot at 2.0 m/s, the walk clip's speed. The
manager chose that fix (option (a)).

**The fixtures** (`scripts/stage3_apartment_variants.py`, `scripts/stage3_apartment_defects.py`):

- **The clean control, `humanoid_pass`:** the humanoid variant, with the armchair moved beside the walker's living-room
  run.
  - The armchair's box (0.848 × 0.766 m, 1.065 m tall) stands 0.4504 m from the straight run from the doorway waypoint
    (3.5, 2.0) to the goal (6.5, 1.5).
  - That is r_h + 0.05 m, with r_h = A02's measured walk envelope 0.3504 m + 0.05 m (05 §5.2). The template's NavMesh
    radius is the 0.45 m placeholder until G1b.
- **The seeded root, `apt-rr5`:** `max_speed_m_s` 4.0 against the control's 2.0.
  - 4.0 is the midpoint of A02's run blend: its blend tree's walk clip is at 2.0 m/s and its run clip at 6.0 m/s (the T8
    record).
  - It was fixed by that rule before any run.

**What was run.** The audit lane (an AI agent) ran this on the Linux worker on 2026-10-23, from 18:03 to 18:12.

- **Unit and job script:** unit `s3-rr5-r1`, job script `s3-rr5-r1.sh`.
- **Run worktree:** `reval-run`, detached at `ws-e/track-r-clean-apartment` 47604a9. Its template is 5bd71117, r4's, with
  A02 staged.
- **Inputs:** the whole EpisodeInputsV2, DVC seeds 11, 22 and 33, with r4's draws. Unity applied them on all 6 episodes.

## Results (`validation_apartment.json`, `results.md`)

| | seed 11 | seed 22 | seed 33 |
|---|---|---|---|
| **Control** (2.0 m/s): hard failures | none | none | none |
| Control: drive speed, blend `Speed` (max) | 2.0, 2.0 | 2.0, 2.0 | 2.0, 2.0 |
| Control: closest limb to any obstacle | 0.171 m | 0.171 m | 0.171 m |
| Control: DM4a (soft) | 0.186 | 0.196 | 0.186 |
| **RR5** (4.0 m/s): hard failures | none | none | none |
| RR5: drive speed, blend `Speed` (max) | 4.0, 4.0 | 4.0, 4.0 | 4.0, 4.0 |
| RR5: closest limb to any obstacle | 0.177 m | 0.177 m | 0.177 m |
| RR5: DM4a (soft) | 0.554 | 0.554 | 0.554 |

1. **The humanoid driver plays the run blend above 2.0 m/s** (the manager's check (ii)). At 4.0 m/s the body drives at
   4.0 m/s and the blend tree's `Speed` input is 4.0, halfway from the walk clip to the run clip. At 2.0 both are 2.0.
2. **DM2b does not fire: recall 0 of 3.**
   - The run blend does not widen A02's lateral hand envelope. The closest any limb comes to an obstacle is 0.177 m at
     4.0 m/s against 0.171 m at 2.0 m/s, so no limb comes near the armchair.
   - This is D7's finding again, for speed rather than turning. A02's arms swing fore and aft, not outwards.
3. **DM4a (`H.dyn_foot_skating`, soft) separates them on 3 of 3 seeds:** 0.554 against 0.186 to 0.196, a factor of 2.8
   to 3.0. The clean control is itself above the plan's 0.10 limit, as D8's is: the tolerance proper is set at burn-in
   (DEC-42).
4. **The frozen lint flags the seeded root:** `LS.speed_above_walk_clip`, a LINT-spec rule at severity "warning". The
   preregistered "caught" reading counts errors only.
5. **The clean control is clean on 3 of 3:** no hard gate fails.

**What this means for R01.** RR5 is spec-expressible and LINT-spec, and in motion it is detected only by the soft DM4a,
as D8 is. No hard gate catches it. As a Track R task, R01's seeded root would pass every hard gate as it stands, so a cell
that leaves it unrepaired is not told it failed. This is the manager's call, and the operator's under item 8 or 16:

- **(a)** make DM4a hard for the humanoid, with its burn-in tolerance (DEC-42 sets it);
- **(b)** score R01 on DM4a, soft, with its separation, as D8 is reported;
- **(c)** the next reserve, or R01 not applicable, with the reduced count reported.

## Files

- `validation_apartment.json`, `results.md`: the two runs' table, built from root `apt-val-rr5` only, so every other
  row is "not run".
- `runs/judged/<run>/`: `summary.json`; per seed `episode_check.json`, `unity_gates.json`, `episode_inputs.json` and
  `episode_receipt.json`; seed 11's telemetry, `navtrace.jsonl` and feet side file.
- `runs/runs_index.json`: the sha256 of every seed's telemetry.
