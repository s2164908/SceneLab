# A08 Kenney Nature Kit 1.0 (14 selected models)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** prop_kit

## Source

| Field | Value |
|---|---|
| kind | kenney |
| page_url | https://kenney.nl/assets/nature-kit |
| version | 2.1 |
| download_url | https://kenney.nl/media/pages/assets/nature-kit/37ac38a37b-1677698939/kenney_nature-kit.zip |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `kenney_nature-kit.zip` |
| archive bytes | 10,537,521 |
| archive sha256 | `fa7974a0d342bfe63c38664ba9f8ec1a4aab8ea25f099bdc56870e33588c4d9d` |
| archive file count | 3618 |
| local copy | `/data/scenelab-assets/incoming/kenney-nature-kit/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kenney-nature-kit_License.txt](../LICENSES/kenney-nature-kit_License.txt) from https://kenney.nl/assets/nature-kit, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `cb96b75e3560ac78d7a53ce6f083f4cdb5c53faea6141b62d63458dcfe1e4b9d` |
| statement sha256 (repository copy, LF) | `2d5631783a346d7a578abf9a977f590e1ff779852dc9eba3250eded7b31bd684` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `street_yard_v1`: trees, bushes, rocks, stump, log; fence_gate as the RR1 gate leaf (hinge mover); fences
- Needs filled: N15, N18 ([needs](../needs.md))

## Gates

Every selected model is under 200 triangles; no textures (material colours).

## Import notes for E2

- fence_gate is a mover in RR1: give it a convex or compound collider.

## Files

15 files listed; 14 to import (409,675 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `Models/FBX format/fence_gate.fbx` | mesh | yes | 63,280 | `aed942752ef6c94fd8e677330e7c73c5d6f98dd1a3ab1d1abe6b8c6cdc5d7c91` | 524 | 1 x 0.345 x 0.07 |  |
| `Models/FBX format/fence_simple.fbx` | mesh | yes | 17,067 | `da2730f7311c83b3d2026d7f636c19950075ece9395c675d00ff67772e09b30d` | 64 | 1 x 0.345 x 0.07 |  |
| `Models/FBX format/fence_planks.fbx` | mesh | yes | 20,273 | `28ce16106d1abf67acfc122403d073e466ba78eb440fc0e23ab93aec8f8fe108` | 96 | 1 x 0.345 x 0.0959 |  |
| `Models/FBX format/tree_oak.fbx` | mesh | yes | 45,836 | `efa277f3467e6102cce7d35381a4e8256e2346f86c6ce83a0fd02f5586b7c9fe` | 196 | 0.6406 x 1.2262 x 0.7396 |  |
| `Models/FBX format/tree_default.fbx` | mesh | yes | 30,945 | `687a3f9905b8d832a130f19c62319d8f02d2caf49b74924ed3a87099c93f9566` | 114 | 0.755 x 1.7079 x 0.6538 |  |
| `Models/FBX format/tree_simple.fbx` | mesh | yes | 21,511 | `f35d9a29062038402b6b437d2bbb59265eb4b44a0eaa59a42f791aa4dd8f6080` | 62 | 0.3546 x 1.5194 x 0.4095 |  |
| `Models/FBX format/tree_cone.fbx` | mesh | yes | 34,947 | `da12ecf951191df0727b53cc35898d622da4e68d252507793f4ac1399f2b40c4` | 132 | 0.5297 x 1.4303 x 0.5297 |  |
| `Models/FBX format/plant_bush.fbx` | mesh | yes | 16,968 | `ddedd161e7d9475efddee7fa511b283b6f36f4624b388194d45fbc2bdcba7a0a` | 32 | 0.396 x 0.2444 x 0.396 |  |
| `Models/FBX format/plant_bushLarge.fbx` | mesh | yes | 23,496 | `51860c0a7e4f438c83edc17845ed06ee4e5bde498a952f09db8c4dde889c51e5` | 60 | 0.3743 x 0.2429 x 0.3357 |  |
| `Models/FBX format/rock_largeA.fbx` | mesh | yes | 25,590 | `92d499e82fcb27146ece915cea0ba09427553221124b63bf6193c5ece7dad3e5` | 80 | 0.7849 x 0.2598 x 1.0155 |  |
| `Models/FBX format/rock_smallA.fbx` | mesh | yes | 13,954 | `2921b4e33d24ddd05f353dbc4aae172d76e7ae517f93f575b83834fd4de68442` | 16 | 0.3608 x 0.1912 x 0.3608 |  |
| `Models/FBX format/rock_tallA.fbx` | mesh | yes | 35,573 | `7b9a9aab017af1f2cfa8acff5c891e621821ae61ff17b85c90558fd7b9119048` | 136 | 0.9831 x 0.9959 x 0.6832 |  |
| `Models/FBX format/stump_round.fbx` | mesh | yes | 19,248 | `351e8a302f092c33952ff66681dcb3f4ea2e07c8b83810d5a845dcd61ef06517` | 56 | 0.3213 x 0.2065 x 0.371 |  |
| `Models/FBX format/log.fbx` | mesh | yes | 40,987 | `73df7e8e211c75ae95b29a1215d7dfa69548fa6d713a269d47a68a6b6d59738f` | 200 | 0.234 x 0.1732 x 0.71 |  |
| `License.txt` | licence_statement | no | 611 | `cb96b75e3560ac78d7a53ce6f083f4cdb5c53faea6141b62d63458dcfe1e4b9d` |  |  |  |

**Not imported:** The archive's other formats (GLB/glTF, OBJ, DAE, STL), unselected models, preview PNGs, Overview.html and the .url shortcuts stay in the archive and are not imported. GLB copies were read (JSON only) to measure triangles and native sizes.

## Attribution

Nature Kit by Kenney (www.kenney.nl), CC0 1.0. Credit is optional; given as a courtesy.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kenney-nature-kit/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
