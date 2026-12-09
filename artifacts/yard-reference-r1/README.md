# S3-B34: the yard catalogue and the draft reference yard on real Unity (r1)

Run on the Linux worker on **2026-10-22 between 01:29 and 01:49 local time** (under the worker lock) by the manager session, an AI agent, on Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU.

## The catalogue (`catalogue/street_yard_v1/`, `catalogue_bake_summary.json`)

`street_yard_v1_draft` holds 48 assets:

- 46 admitted models: vehicles (A09), street furniture (A06), buildings, fences, planters and trees (A07), nature (A08), and the A13 planter.
- Two owned primitives: a pedestrian box (until the avatar mesh) and a bollard.
- The ground tiles `road`, `pavement` and `grass`: owned 4 m slabs with the A14 to A16 Poly Haven textures.

Each kit has one import scale (`kit_scales` in `defs.json`, design judgment): A06 and A07 4.0, A08 3.0, A09 1.2.

The editor's bake (`scripts/unity_v2_catalogue_bake.py --family street_yard_v1`) measured every model within 2% of its target. A sedan is 1.80 x 1.56 x 3.06 m, a house 5.2 x 3.3 x 4.1 m, a fence 3.0 x 1.04 m. Unity's `.meta` files are committed. `scripts/stage3_catalogue_bake.py --family street_yard_v1 check` verifies the committed files.

## The draft reference (`catalogue/street_yard_v1/reference/`, from `scripts/stage3_yard_reference.py`)

The yard is 16 x 24 m on a 4 x 6 grid of 4 m tiles: a road down the middle, a pavement on each side, two corners of grass.

- **Route:** the Jackal (`yard/jackal`) goes east across a 5 cm curb at right angles, up the road, and east across a second curb. The plan's rule is that an outdoor Jackal route has a curb or ramp.
- **Mover:** a pedestrian crosses the road leg of the route between 1 and 5 s, about 7 s before the robot gets there. It is OB-MOVE's subject.
- **Scenery:** parked cars, two houses, trees, street lights, bollards, cones and crates.
- **Light:** the sun at azimuth 135 and elevation 40 degrees.
- **Camera range:** the capture profile's `yard_fixed` is 6 m up at the start region's far edge, so it sees the robot from about 1 to 14 m away.

| Run | What changed | Result (3 of 3 seeds, identical) |
|---|---|---|
| r1 | first draft: a diagonal route, 0.8 m/s, the loaded centre of mass 0.3 m high | the planner took the east curb almost along its length and the Jackal crawled on it: no arrival; OB-MOVE failed, the pedestrian never met the route (0.58 m) |
| r2 | waypoints: both curbs at right angles, 1.0 m/s | **the Jackal flipped backward on the first 5 cm curb**: its front wheels lifted at 2.5 s and it was upside down by 3.5 s |
| r3 (this evidence) | 0.7 m/s with the centre of mass 0.15 m high (T5's non-tipping case), a shorter route | **DVC-valid**: arrival 24.9 s, no hard gate fails, maximum tilt 12.3 degrees, OB-MOVE holds; DM1b ghost share 0.0; DM1a measures the Jackal on 48 samples, lowest presence 0.46 (soft, calibration open, as for the humanoid in S3-B30) |

**Finding for S3-B25:** T5 climbs a 5 cm curb at 0.5 m/s with no payload. At 1.0 m/s with the loaded centre of mass 0.3 m high, the articulation Jackal flips backward on it. The plan treats 5 cm as climbable: only D12a's 0.12 m is above 0.75 x the wheel radius. So the yard reference keeps to T5's case. The Jackal's limit (speed, centre of mass) belongs in T5's record and in the yard's Track R tasks.

## Files

`summary.json` (the suite: build, EditMode and the three PlayMode launches); `seed_<n>/episode_check.json` (E1's verifier, with the DM1 verdict) and `unity_gates.json`; `seed_11/frames.json` (the capture's samples and wall boxes); `canonical_t10_contact.png` (`yard_fixed`, `gate_fixed` and `chase` at t = 10 s); `catalogue_bake_summary.json`.
