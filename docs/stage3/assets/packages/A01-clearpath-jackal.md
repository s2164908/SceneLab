# A01 Clearpath Jackal URDF and meshes (jackal_description 0.8.10)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 2 (T1-T3 in W1)
- **Kind:** robot

## Source

| Field | Value |
|---|---|
| kind | github |
| page_url | https://github.com/jackal/jackal |
| repository | jackal/jackal |
| branch | noetic-devel |
| version | tag 0.8.10 (jackal_description 0.8.10) |
| commit | 4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c |
| download_url | https://codeload.github.com/jackal/jackal/tar.gz/4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c.tar.gz` |
| archive bytes | 2,391,401 |
| archive sha256 | `b944c1b1f1039bff4d489c9a10297188da3d322efbb24baca1667a1176d7c028` |
| archive file count | 117 |
| local copy | `/data/scenelab-assets/incoming/clearpath-jackal/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | BSD-3-Clause |
| tier | 1 |
| statement | [LICENSES/BSD-3-Clause_clearpath-jackal_LICENSE.txt](../LICENSES/BSD-3-Clause_clearpath-jackal_LICENSE.txt) from https://github.com/jackal/jackal/blob/4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/LICENSE, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `1e72e132d03bf81cd784cafe84fd5e1bf3012f1bc9e0807b188fd98ec720014f` |
| redistribution | source_ok_with_notice |
| AI-input restriction | False |
| attribution required | True |

## Use

- `apartment_v1`: reference wheeled robot (ArticulationBody skid-steer)
- `street_yard_v1`: reference wheeled robot
- Needs filled: N01 ([needs](../needs.md))

## Gates

Meshes 992 (base), 2,672 (wheel) and 84 (fender) triangles; no textures (URDF colours); metres, Z-up; data only.

## Facts read from the files

- Mass 16.523 kg chassis + 4 x 0.477 kg wheels = 18.431 kg (matches T2's 18.43 kg).
- Chassis collision box 0.420 x 0.310 x 0.184 m, centred 0.092 m above base_link; wheel collision cylinders r = 0.098 m, width 0.040 m, at x = +-0.131 m, y = +-0.1878 m (track 0.37559 m, wheelbase 0.262 m).
- Footprint including wheels about 0.458 x 0.416 m, half-diagonal about 0.309 m: the plan's recalled 0.51 x 0.43 m chassis (half-diagonal 0.334 m, navigation radius about 0.39 m) does not match the URDF; with the plan's +0.05 m rule the radius would be about 0.36 m. T2 reads the imported collision geometry and decides; the change touches D11's 0.334 m turn-sweep geometry (05 §9.2).
- Visual meshes: jackal-base.stl (chassis, offset -0.0655 m), jackal-wheel.stl, jackal-fender.stl (front and rear, rear rotated by pi). accessory_fender.stl is used only when JACKAL_FRONT/REAR_ACCESSORY_FENDER is set and is excluded.

## Import notes for E2

- xacro expansion is E2's step in the offline import project (T1-T3). xacro evaluates ${...} expressions as Python; the lane read jackal.urdf.xacro (arithmetic only) but did not run xacro. E2 may hand-expand from the numbers above.
- Remove before expansion: the include of urdf/jackal.gazebo (Gazebo plugins), urdf/accessories.urdf.xacro (its includes need the sick_tim and lms1xx ROS packages, and every accessory defaults off), the OutdoorNav block and the JACKAL_URDF_EXTRAS / CPR_URDF_EXTRAS includes.
- Rewrite package://jackal_description/meshes/ paths to the import project's mesh folder. Sensor meshes (Hokuyo, SICK, NovAtel, Velodyne, cameras, brackets) are excluded, as 05 §5.1 requires.

## Alternatives

- ROS 2: clearpathrobotics/clearpath_common, branch humble, head 5c5ec97ee0245d8543aeb29115e01d3c0f38900e (2026-09-21), clearpath_platform_description/meshes/j100/ (j100_base.stl and j100_wheel.stl have the same byte sizes as the noetic meshes), BSD-3-Clause (Copyright 2023 clearpathrobotics). Recorded, not downloaded.
- jackal/jackal foxy-devel head 017b8b581a90873047f7d6fe438bd87513be4a76 (2023-05-31), tags 1.0.0-1.0.4. Recorded, not downloaded.

## Files

6 files listed; 4 to import (196,851 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/LICENSE` | licence_statement | no | 1,468 | `1e72e132d03bf81cd784cafe84fd5e1bf3012f1bc9e0807b188fd98ec720014f` |  |  |  |
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/jackal_description/package.xml` | metadata | no | 841 | `f201f1247ab6283da563c41852519474a29b5e7d5e1a0b23381ce7132f622e7e` |  |  |  |
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/jackal_description/urdf/jackal.urdf.xacro` | urdf | yes | 9,199 | `6ac02f6fca06415591792626f147e64110850201228624ecfabac586fc55140a` |  |  |  |
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/jackal_description/meshes/jackal-base.stl` | mesh | yes | 49,684 | `c3b5f30039d8cc3152218f743072f8bc6968484017b989bad2ed41ee2dbda818` | 992 |  |  |
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/jackal_description/meshes/jackal-wheel.stl` | mesh | yes | 133,684 | `a39bc365311f097b1328f7b39426939c98a299f1ef3d745f590168509d367fe4` | 2672 |  |  |
| `jackal-4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c/jackal_description/meshes/jackal-fender.stl` | mesh | yes | 4,284 | `adadb2ad503eed172beec9c13c1fd6c5028091f98ed291869e05fb296f8875aa` | 84 |  |  |

**Not imported:** jackal_control, jackal_msgs, jackal_navigation, jackal_tutorials, launch files, urdf/jackal.gazebo, accessories xacro and sensor meshes, and the shell scripts jackal_description/scripts/env_run(.bat) (never executed).

## Attribution

Clearpath Jackal robot description (URDF and meshes) from https://github.com/jackal/jackal, jackal_description 0.8.10, commit 4ddf9b5. Copyright 2021 Clearpath Robotics Inc. BSD-3-Clause; the licence text ships in LICENSES/.

## Open licence questions

- OD-10: does the repository-level BSD-3 licence cover the meshes? package.xml says only "BSD"; no mesh-specific notice exists. Email to Clearpath drafted (emails/clearpath_jackal_mesh_licence.md).
- The LICENSE copyright line reads 2021 while the meshes predate it; the email asks Clearpath which notice to ship.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/clearpath-jackal/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it. OD-10: the operator sends the Clearpath mesh-licence email now (emails/clearpath_jackal_mesh_licence.md); the admission stands on the repository-level BSD-3 meanwhile.
