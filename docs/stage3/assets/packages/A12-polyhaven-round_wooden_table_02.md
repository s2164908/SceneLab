# A12 Poly Haven round_wooden_table_02 (FBX 1K)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 4 (S3-B28, W3)
- **Kind:** model

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/round_wooden_table_02 |
| version | files_hash f21803c204b5835f887cdc37016c77a16fa1d8fb |
| api_info_url | https://api.polyhaven.com/info/round_wooden_table_02 |
| api_files_url | https://api.polyhaven.com/files/round_wooden_table_02 |
| api_info_sha256 | aeca727ca574461d20f2190ad1c699d2c4a5f4c39d5ef2830dfefa534b676569 |
| api_files_sha256 | 23444ec5c895e3271f1bc5ad7607ff30e61a5edb9e38da277c12f07d0eee926b |
| authors | Ulan Cabanilla |
| api_polycount | 4254 |
| api_dimensions_mm | [796.2, 796.2, 746.0] |
| retrieved_at | 2026-10-15T06:59:16+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-round_wooden_table_02/` |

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

- `apartment_v1`: table: detailed shadow caster
- Needs filled: N06 ([needs](../needs.md))

## Gates

4,254 triangles (glTF count; API polycount 4254); JPG maps 1024x1024 px; API dimensions 0.796 x 0.796 x 0.746 m (W x D x H); data only.

## Import notes for E2

- The FBX 1K references a JPG diffuse and roughness map and EXR normal (OpenGL convention, as Unity expects) and metallic maps; E2 builds the URP/Lit material. Check the FBX unit scale against the API dimensions (mm).

## Files

10 files listed; 5 to import (2,687,320 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `fbx_1k/round_wooden_table_02_1k.fbx` | mesh | yes | 135,852 | `10251d1d166bea4eaeff96341be4257a38bfde705d7cc6f9aaa6bd17cc30d5c2` |  |  |  |
| `fbx_1k/textures/round_wooden_table_02_diff_1k.jpg` | texture | yes | 470,007 | `9872acedc6be92ef232c581c8e9ce435e4aa0d8f5c4b75e4ce445995a3ef8c28` |  |  | 1024x1024 |
| `fbx_1k/textures/round_wooden_table_02_metal_1k.exr` | texture | yes | 96,138 | `4235f01f48fe3b3408b1ddddb2973e85154744348c79c5c1eeac8a97fb904fd2` |  |  |  |
| `fbx_1k/textures/round_wooden_table_02_nor_gl_1k.exr` | texture | yes | 1,428,557 | `9f8bd07b92498bbc8871f91fa8a27d6440919ebfe896d43d1a91c8844825b61f` |  |  |  |
| `fbx_1k/textures/round_wooden_table_02_rough_1k.exr` | texture | yes | 556,766 | `95131a0d2db6d2bc49077ac5aea5fc78212d7103efdff282e09c61fabe7e914e` |  |  |  |
| `gltf_1k/round_wooden_table_02.bin` | measurement_only | no | 135,412 | `fa9a0ed80be31d9160207913762cedc5de21d1cb37b01a5ae6caa23ce7a741b6` |  |  |  |
| `gltf_1k/round_wooden_table_02_1k.gltf` | measurement_only | no | 2,851 | `df65c35148280a06efcc06bfa75432bb13f29318e869597fc94f364ce2b55974` | 4254 | 0.7962 x 0.746 x 0.7962 |  |
| `gltf_1k/textures/round_wooden_table_02_arm_1k.jpg` | measurement_only | no | 677,385 | `613d051b4c4e093c5e65eec37d39f6f48ac5476e2cb1b59c4b034f308ef1a7ee` |  |  | 1024x1024 |
| `gltf_1k/textures/round_wooden_table_02_diff_1k.jpg` | measurement_only | no | 470,007 | `9872acedc6be92ef232c581c8e9ce435e4aa0d8f5c4b75e4ce445995a3ef8c28` |  |  | 1024x1024 |
| `gltf_1k/textures/round_wooden_table_02_nor_gl_1k.jpg` | measurement_only | no | 635,637 | `34989b9a15753b964a4d9d6b2673c048ff2c14feedbe4e6adbeb4bf32be8bc8c` |  |  | 1024x1024 |

**Not imported:** The glTF 1K copy (with JPG maps) was downloaded only to measure triangles and size; E2 imports the FBX 1K and its textures.

## Attribution

Round Wooden Table 02 by Ulan Cabanilla, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-round_wooden_table_02/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
