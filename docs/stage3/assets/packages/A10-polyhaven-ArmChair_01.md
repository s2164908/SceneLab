# A10 Poly Haven ArmChair_01 (FBX 1K)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 4 (S3-B28, W3)
- **Kind:** model

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/ArmChair_01 |
| version | files_hash 8a04a102d4a1e1a480bc4288384d4a2dfd649608 |
| api_info_url | https://api.polyhaven.com/info/ArmChair_01 |
| api_files_url | https://api.polyhaven.com/files/ArmChair_01 |
| api_info_sha256 | 83339949fa9245cddfbd2ec97768d708f7994b74ad4c2b85017ee4cec060897a |
| api_files_sha256 | cb73da530292cad49b3d68521284f365ea80cf35df35e9afdf2f30c8d2d2b37d |
| authors | Kirill Sannikov |
| api_polycount | 5626 |
| api_dimensions_mm | [848.4, 765.8, 1065.1] |
| retrieved_at | 2026-10-15T06:58:52+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-ArmChair_01/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/PolyHaven_license-page.txt](../LICENSES/PolyHaven_license-page.txt) from https://polyhaven.com/license, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `233a928d5733283f17a4636d64b5849fd76f597ebcbe9c4288dc6fbee182fc9a` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `apartment_v1`: armchair: detailed indoor shadow caster
- Needs filled: N06 ([needs](../needs.md))

## Gates

5,626 triangles (glTF count; API polycount 5626); JPG maps 1024x1024 px; API dimensions 0.848 x 0.766 x 1.065 m (W x D x H); data only.

## Import notes for E2

- The FBX 1K references a JPG diffuse and roughness map and EXR normal (OpenGL convention, as Unity expects) and metallic maps; E2 builds the URP/Lit material. Check the FBX unit scale against the API dimensions (mm).

## Files

10 files listed; 5 to import (2,610,290 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `fbx_1k/ArmChair_01_1k.fbx` | mesh | yes | 251,612 | `055113eb7a583d827b5ce3fd2251cf391ee0b9fb924bc36c55e846f121959e37` |  |  |  |
| `fbx_1k/textures/Armchair_01_diff_1k.jpg` | texture | yes | 184,246 | `db30fc9ab61ac50c91ab7573583d2855a2910df1ecade02b89e3e8ab8d4e4c2d` |  |  | 1024x1024 |
| `fbx_1k/textures/Armchair_01_metallic_1k.exr` | texture | yes | 4,784 | `b88f1b9344bbbe330342b7eaed575e99c6cebd0c59c7c898793876d106cbc357` |  |  |  |
| `fbx_1k/textures/Armchair_01_nor_gl_1k.exr` | texture | yes | 2,069,578 | `cc438c7521b06122ca9a02f2452e401cbcabbb4e9886848969132dd3aee58c47` |  |  |  |
| `fbx_1k/textures/Armchair_01_roughness_1k.jpg` | texture | yes | 100,070 | `c39efcacd7ed717b259106ff5309d6a1188d5cb8e706a36f149e1a3e5eef8d13` |  |  | 1024x1024 |
| `gltf_1k/ArmChair_01.bin` | measurement_only | no | 154,012 | `42a4206ea8bb3f7c3c1500ca3e408e084e8687cd3cc9cbf095b3344e215e0db6` |  |  |  |
| `gltf_1k/ArmChair_01_1k.gltf` | measurement_only | no | 2,643 | `91e39d5b35f36c8074b7b6432f6fd77f5f1a257c4d6af3924c0b263eb674286b` | 5626 | 0.8484 x 1.0651 x 0.7658 |  |
| `gltf_1k/textures/Armchair_01_arm_1k.jpg` | measurement_only | no | 138,327 | `d272c68e8180f2a381314ac0cef5a9165d15d951a0558cb40a17af71cf6a51c6` |  |  | 1024x1024 |
| `gltf_1k/textures/Armchair_01_diff_1k.jpg` | measurement_only | no | 184,246 | `db30fc9ab61ac50c91ab7573583d2855a2910df1ecade02b89e3e8ab8d4e4c2d` |  |  | 1024x1024 |
| `gltf_1k/textures/Armchair_01_nor_gl_1k.jpg` | measurement_only | no | 289,916 | `f5e4a43a12e79537e53e27c2bd4c5296b3e191cd6b301afce9fafd9d38238dde` |  |  | 1024x1024 |

**Not imported:** The glTF 1K copy (with JPG maps) was downloaded only to measure triangles and size; E2 imports the FBX 1K and its textures.

## Attribution

Arm Chair 01 by Kirill Sannikov, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-ArmChair_01/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
