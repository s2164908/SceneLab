# A20 Unitree G1 23-DOF URDF and meshes (EXT-4 only)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: deferred.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** defer: admit only if EXT-4 runs (capacity-triggered, 07 §9.5)
- **Priority:** 7 (EXT-4 only)
- **Kind:** robot

## Source

| Field | Value |
|---|---|
| kind | github |
| page_url | https://github.com/unitreerobotics/unitree_ros |
| repository | unitreerobotics/unitree_ros |
| branch | master |
| version | master at the commit below (no release tag) |
| commit | 5994d4faef0a9cadd3287f8de0199a67eeb2a259 |
| download_url | https://raw.githubusercontent.com/unitreerobotics/unitree_ros/5994d4faef0a9cadd3287f8de0199a67eeb2a259/<path> |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/unitree-g1/files/` |

## Licence

| Field | Value |
|---|---|
| SPDX | BSD-3-Clause |
| tier | 1 |
| statement | [LICENSES/BSD-3-Clause_unitree-ros_LICENSE.txt](../LICENSES/BSD-3-Clause_unitree-ros_LICENSE.txt) from https://github.com/unitreerobotics/unitree_ros/blob/5994d4faef0a9cadd3287f8de0199a67eeb2a259/LICENSE, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `84aac59fd3246e3ddc49d1387644e8fcf43b0def4f0b9fe687f372e90446df2d` |
| redistribution | source_ok_with_notice |
| AI-input restriction | False |
| attribution required | True |

## Use

- `apartment_v1`: EXT-4 exploratory: PD-held G1 knocked over by a cart (never in DVC)
- Needs filled: N22 ([needs](../needs.md))

## Gates

29 STL meshes (about 20 MB, ASCII and binary STL); metres, Z-up; data only. FAILS the 20k-triangle cap on five meshes: left/right_wrist_roll_rubber_hand (69,696 / 69,630), torso_link (44,658), pelvis_contour_link (36,102) and pelvis (21,216). The audit reports these as warnings only because the asset is deferred.

## Facts read from the files

- g1_description has no package.xml; the repository LICENSE is BSD-3-Clause. h1_description/package.xml declares <license>TODO</license> (fetched for the record).
- g1_29dof.urdf (36 meshes) is also present; the 23-DOF model (about 1.3 m) is packaged as the smaller one.

## Import notes for E2

- URDF-Importer, offline project only, same as the Jackal. Not needed for any core study.

## Alternatives

- Unitree H1 (h1_description, package.xml licence TODO); not packaged.

## Files

35 files listed; 31 to import (20,122,048 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `LICENSE` | licence_statement | no | 1,558 | `84aac59fd3246e3ddc49d1387644e8fcf43b0def4f0b9fe687f372e90446df2d` |  |  |  |
| `README.md` | metadata | no | 5,504 | `765b9d3e1fc64be2cd5e33beab19dbfe00a8e7935505b2820c63e7fe6fb3a35a` |  |  |  |
| `robots/g1_description/README.md` | metadata | no | 6,818 | `0f3d66629ca904b3d01d8b20186b26d17cca513d7217f66649dc68523aa94f43` |  |  |  |
| `robots/g1_description/g1_23dof.urdf` | urdf | yes | 28,832 | `5d5a7380ec2f747e82dfd7c61fe70515715d413c3521a02911ef5dd9a007e374` |  |  |  |
| `robots/g1_description/g1_29dof.urdf` | urdf | yes | 35,180 | `e1dc89366bf96aa33ba4ef211884f6d81320ddd2ac6f8b1ad82986e64008be31` |  |  |  |
| `robots/g1_description/meshes/head_link.STL` | mesh | yes | 932,784 | `005fb67fbd3eff94aa8bf4a6e83238174e9f91b6721f7111594322f223724411` | 18654 |  |  |
| `robots/g1_description/meshes/left_ankle_pitch_link.STL` | mesh | yes | 71,184 | `d49e3abc6f5b12e532062cd575b87b5ef40cd2a3fc18f54a1ca5bba4f773d51d` | 1422 |  |  |
| `robots/g1_description/meshes/left_ankle_roll_link.STL` | mesh | yes | 653,384 | `c4092af943141d4d9f74232f3cfa345afc6565f46a077793b8ae0e68b39dc33f` | 13066 |  |  |
| `robots/g1_description/meshes/left_elbow_link.STL` | mesh | yes | 88,784 | `fa752198accd104d5c4c3a01382e45165b944fbbc5acce085059223324e5bed3` | 1774 |  |  |
| `robots/g1_description/meshes/left_hip_pitch_link.STL` | mesh | yes | 181,684 | `4725168105ee768ee31638ef22b53f6be2d7641bfd7cfefe803488d884776fa4` | 3632 |  |  |
| `robots/g1_description/meshes/left_hip_roll_link.STL` | mesh | yes | 192,184 | `91f25922ee8a7c3152790051bebad17b4d9cd243569c38fe340285ff93a97acf` | 3842 |  |  |
| `robots/g1_description/meshes/left_hip_yaw_link.STL` | mesh | yes | 296,284 | `a16d88aa6ddac8083aa7ad55ed317bea44b1fa003d314fba88965b7ed0f3b55b` | 5924 |  |  |
| `robots/g1_description/meshes/left_knee_link.STL` | mesh | yes | 854,884 | `8d92b9e3d3a636761150bb8025e32514c4602b91c7028d523ee42b3e632de477` | 17096 |  |  |
| `robots/g1_description/meshes/left_shoulder_pitch_link.STL` | mesh | yes | 176,784 | `f0d1cfd02fcf0d42f95e678eeca33da3afbcc366ffba5c052847773ec4f31d52` | 3534 |  |  |
| `robots/g1_description/meshes/left_shoulder_roll_link.STL` | mesh | yes | 400,284 | `fb9df21687773522598dc384f1a2945c7519f11cbc8bd372a49170316d6eee88` | 8004 |  |  |
| `robots/g1_description/meshes/left_shoulder_yaw_link.STL` | mesh | yes | 249,184 | `1aa97e9748e924336567992181f78c7cd0652fd52a4afcca3df6b2ef6f9e712e` | 4982 |  |  |
| `robots/g1_description/meshes/left_wrist_roll_rubber_hand.STL` | mesh | yes | 3,484,884 | `e81030abd023bd9e4a308ef376d814a2c12d684d8a7670c335bbd5cd7809c909` | 69696 |  |  |
| `robots/g1_description/meshes/logo_link.STL` | mesh | yes | 243,384 | `8571a0a19bc4916fa55f91449f51d5fdefd751000054865a842449429d5f155b` | 4866 |  |  |
| `robots/g1_description/meshes/pelvis.STL` | mesh | yes | 1,060,884 | `5ba6bbc888e630550140d3c26763f10206da8c8bd30ed886b8ede41c61f57a31` | 21216 |  |  |
| `robots/g1_description/meshes/pelvis_contour_link.STL` | mesh | yes | 1,805,184 | `5cc5c2c7a312329e3feeb2b03d3fc09fc29705bd01864f6767e51be959662420` | 36102 |  |  |
| `robots/g1_description/meshes/right_ankle_pitch_link.STL` | mesh | yes | 71,184 | `15be426539ec1be70246d4d82a168806db64a41301af8b35c197a33348c787a9` | 1422 |  |  |
| `robots/g1_description/meshes/right_ankle_roll_link.STL` | mesh | yes | 653,784 | `4b66222ea56653e627711b56d0a8949b4920da5df091da0ceb343f54e884e3a5` | 13074 |  |  |
| `robots/g1_description/meshes/right_elbow_link.STL` | mesh | yes | 88,784 | `1be925d7aa268bb8fddf5362b9173066890c7d32092c05638608126e59d1e2ab` | 1774 |  |  |
| `robots/g1_description/meshes/right_hip_pitch_link.STL` | mesh | yes | 181,284 | `e4f3c99d7f4a7d34eadbef9461fc66e3486cb5442db1ec50c86317d459f1a9c6` | 3624 |  |  |
| `robots/g1_description/meshes/right_hip_roll_link.STL` | mesh | yes | 192,684 | `4c254ef66a356f492947f360dd931965477b631e3fcc841f91ccc46d945d54f6` | 3852 |  |  |
| `robots/g1_description/meshes/right_hip_yaw_link.STL` | mesh | yes | 296,284 | `e479c2936ca2057e9eb2f7dff6c189b7419d7b8484dea0b298cbb36a2a6aa668` | 5924 |  |  |
| `robots/g1_description/meshes/right_knee_link.STL` | mesh | yes | 852,284 | `63c4008449c9bbe701a6e2b557b7a252e90cf3a5abcf54cee46862b9a69f8ec8` | 17044 |  |  |
| `robots/g1_description/meshes/right_shoulder_pitch_link.STL` | mesh | yes | 176,784 | `24cdb387e0128dfe602770a81c56cdce3a0181d34d039a11d1aaf8819b7b8c02` | 3534 |  |  |
| `robots/g1_description/meshes/right_shoulder_roll_link.STL` | mesh | yes | 401,884 | `962b97c48f9ce9e8399f45dd9522e0865d19aa9fd299406b2d475a8fc4a53e81` | 8036 |  |  |
| `robots/g1_description/meshes/right_shoulder_yaw_link.STL` | mesh | yes | 249,984 | `a0b76489271da0c72461a344c9ffb0f0c6e64f019ea5014c1624886c442a2fe5` | 4998 |  |  |
| `robots/g1_description/meshes/right_wrist_roll_rubber_hand.STL` | mesh | yes | 3,481,584 | `0729aff1ac4356f9314de13a46906267642e58bc47f0d8a7f17f6590a6242ccf` | 69630 |  |  |
| `robots/g1_description/meshes/torso_link.STL` | mesh | yes | 2,232,984 | `e96d023f0368a4e3450b86ca5d4f10227d8141156a373e7da8cb3c93266523e0` | 44658 |  |  |
| `robots/g1_description/meshes/waist_support_link.STL` | mesh | yes | 150,484 | `1fae9e1bb609848a1667d32eed8d6083ae443538a306843056a2a660f1b2926a` | 3008 |  |  |
| `robots/g1_description/meshes/waist_yaw_link.STL` | mesh | yes | 336,284 | `2883f20e03f09b669b5b4ce10677ee6b5191c0934b584d7cbaef2d0662856ffb` | 6724 |  |  |
| `robots/h1_description/package.xml` | metadata | no | 470 | `623794a21ba9fcd4495fe21725ccc9347494c20f82e18ac3018828bc88221c2f` |  |  |  |

**Not imported:** MJCF (.xml) files, images, the other URDF variants, the inspire_hand files and the Jupyter notebook (never executed).

## Attribution

Unitree G1 robot description (g1_23dof.urdf and meshes) from https://github.com/unitreerobotics/unitree_ros, commit 5994d4f. Copyright (c) 2016-2022 HangZhou YuShu TECHNOLOGY CO.,LTD. ("Unitree Robotics"). BSD-3-Clause; the licence text ships in LICENSES/.

## Open licence questions

- OD-10: does the repository BSD-3 cover the meshes, and what about h1_description's TODO licence? Email to Unitree drafted (emails/unitree_mesh_licence.md).
- If EXT-4 runs: decimate the five over-cap meshes offline (a derived work, allowed by BSD-3 with the notice) or grant an EXT-4-only exception to the triangle cap (EXT-4 never enters DVC).

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/unitree-g1/` for E2.

- Decision: (not yet decided)
- Operator: 
- Date: 
- Note: 2026-10-15, operator (s2164908): deferred until EXT-4 triggers. Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it. OD-10: the Unitree email waits until EXT-4 triggers.
