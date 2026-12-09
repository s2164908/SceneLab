# S3-B34: the draft reference yard's validation (r1)

Run on the Linux worker on **2026-10-22 between 09:35 and 10:31 local time** (under the worker lock, sharing it with other lanes) by the manager session, an AI agent. Every run is a Build, one EditMode pass and three fresh PlayMode launches (seeds 11, 22, 33) on Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU, with the Jackal's NavMesh radius at 0.455 m (DEC-46) and the capture on (S3-B30, PR #102). The scene is the draft reference yard (`catalogue/street_yard_v1/reference/`, catalogue `street_yard_v1_draft`, frozen at G2b): 16 x 24 m, two 5 cm curbs, a Jackal route from (2, 8) to (14, 14) at 0.7 m/s with a 2 kg payload (centre of mass 0.15 m), a pedestrian crossing z = 11 from 1 to 5 s, the sun at azimuth 135 and elevation 40. The machinery and the verdict rules are the apartment's (`artifacts/apartment-validation-r1/README.md`); `scripts/stage3_apartment_validation.py --family street_yard_v1` points them at the yard's fixtures (`scripts/stage3_yard_variants.py`, `scripts/stage3_yard_defects.py`).

**The seeds were nominal.** Unity has never applied `EpisodeInputsV2`'s perturbations (found on 22 Oct by the S3-B35 lane, `docs/stage3/HANDOFF.md` section 7), so each "3 of 3 seeds" here is three nominal launches: it shows determinism and the outcome on the nominal scene, not the perturbed replays that instrument validity asks for (05 section 3). The registry-gate rows are re-validated with perturbations on after S3-B35 merges.

## Results (`validation_yard.json`; `results.md`)

**Every defect the yard's registry gates can detect is detected on 3 of 3 seeds, with a clean control clean on 3 of 3 seeds**: D3 (sun parented to the robot; LPI), D14 (sun attached to the pedestrian; LPI), D10a (payload centre of mass 0.6 m on a 20 degree ramp; tip-over) and D10b (wheel friction 0.1 on a 15 degree ramp; arrival). No hard gate gives a false positive on a clean control (`gate_matrix`).

| Clean control | Arrival (seed 11) | Hard gates | Robot and prop penetration |
|---|---|---|---|
| `ref` (the reference yard) | 24.9 s | pass on 3 of 3 | 0 on 3 of 3 |
| `var-ramp20`, `var-ramp15` (a 2.4 m ramp on the road, goal on the slope) | 23.2 s, 23.1 s | pass on 3 of 3 | 0 on 3 of 3 |
| `var-pedturn` (the pedestrian turns -20 degrees after crossing) | as `ref` | pass on 3 of 3 | 0 on 3 of 3 |
| `yard-d2-control` | 24.9 s | pass on 3 of 3 | 0 on 3 of 3 |

**D14 needed a second fixture revision.** Revision 1 attached the sun to the reference's pedestrian, which only translates. A directional light carried by a translating mover keeps its direction, so the seeded scene rendered the same light as the control. LPI ignores the sun's position and so found nothing: recall 0 of 3, which is the right verdict for that scene. Revision 2 binds D14 on the `pedturn` variant, where the pedestrian turns -20 degrees in place after crossing (the apartment's cart turns by the same angle): recall 3 of 3, control clean 3 of 3. The revision is in `fixtures/v2/street_yard_v1/revisions.json`.

**D2 is not evaluated, and the shadow metric does not yet separate it.** D2 cuts the URP shadow distance to 8 m while the Jackal drives out to 14 m from `yard_fixed`. Its detecting metric, DM1a (shadow presence), is soft until its calibration (the S3-B30 remainder lane), so the table reports it as "not evaluated"; the table's wording, "needs the probe streams", predates PR #102. The capture ran and measured these values (`shadows` in each seed's `episode_check.json`):

| Run | DM1a presence (seeds 11, 22, 33) |
|---|---|
| `ref` | 0.497, 0.475, 0.497 |
| `var-ramp20` | 0.495, 0.465, 0.465 |
| `var-ramp15` | 0.497, 0.497, 0.497 |
| `var-pedturn` | 0.450, 0.450, 0.450 |
| `yard-d3-seeded` | 0.476 on all three |
| `yard-d2-control` | 0.453 on all three |
| `yard-d2-seeded` | 0.433 on all three |

Every clean yard run is below the plan's 0.6, as the S3-B30 trials found (0.46 to 0.53 outdoors: the box proxy covers more than the real shadow; the S3-B30 lane's per-part proxy, PR #109, fixes this). **Correction (22 Oct, later the same day): D2 was not applied in these runs.** The S3-B30 lane found that the template never applied the spec's `/lighting/urp` block, so every run rendered shadows at the pipeline asset's 50 m, and `yard-d2-seeded` (8 m) rendered the same scene as its control (`yard_fixed` still measured the Jackal's shadow 12.3 to 12.7 m away). The 0.02 difference is the Jackal's launch-to-launch spread, not a D2 effect, and this README's first reading (that a whole-episode presence cannot separate D2) was wrong. PR #109 applies the block and re-runs D2 and its control; every DM1 value above was measured at 50 m (`docs/stage3/HANDOFF.md` section 7). DM1b (ghost shadows) is 0.0 in every run, and no run reports an unmeasured caster.

**Not built**:
- D16 needs a GoalSpec whose OB-SHADOW names the moving object, and DM1a's calibration.
- RR1 needs a variant with a gate in the yard's fence line.
- D6's outdoor slot (R13) is a humanoid task.
- The held-out D12a (a 0.12 m curb) is generated and not run before the end (05 section 8.4).

## Determinism (`determinism.md`)

7 of the 10 run-robots give identical replays over their three fresh launches. 3 (`ref`, `var-ramp20`, `yard-d14-seeded`) take one of two first-step states and differ from step 0: the articulation Jackal's launch-to-launch spread recorded in S3-B25 and in the apartment's validation. Every gate keeps its outcome across the three launches.

## What each judged run ran on

All 10 judged runs ran on the same template, `1b881cfd`: the v2 template of `main` at `01292ae`, with the 0.455 m radius and the capture.
- 8 runs are from root `yard-val-r1`, commit `dc7dd3e`.
- `var-pedturn` and `yard-d14-seeded` revision 2 are from root `yard-val-r1-d14`, commit `dfaf92d`.

## Set aside (`set_aside_runs.md`)

- `yard-val-r1/ref.editor-flake-first-attempt`: seed 22's PlayMode launch hit the editor build backend's "closed pipe" flake, so no episode ran. It was repeated unchanged as `yard-val-r1/ref`.
- `yard-val-r1/yard-d14-seeded-rev1-translating-pedestrian`: D14 revision 1, described above. The gate it lists, `H.dyn_shadow_presence`, is DM1a's soft verdict, which every yard run fails.

## Files

- `validation_yard.json` (the table), `results.md`, `determinism.md` and `set_aside_runs.md`.
- `runs/judged/<run>/` and `runs/set_aside/<root>/<run>/`: compact evidence, as for the apartment.
- `runs/runs_index.json`: the sha256 of every seed's telemetry.

Reproduce the table with `scripts/stage3_apartment_validation.py --family street_yard_v1 table` (roots in the order `yard-val-r1`, `yard-val-r1-d14`), and the copy with `scripts/stage3_apartment_evidence.py --family street_yard_v1`.
