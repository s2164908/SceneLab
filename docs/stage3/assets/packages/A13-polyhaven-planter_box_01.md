# A13 Poly Haven planter_box_01 (FBX 1K)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 4 (S3-B28, W3)
- **Kind:** model

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/planter_box_01 |
| version | files_hash e3e14427dcd99e4141916fa2a581509036657015 |
| api_info_url | https://api.polyhaven.com/info/planter_box_01 |
| api_files_url | https://api.polyhaven.com/files/planter_box_01 |
| api_info_sha256 | 8992cc17f1b2683c9b2b9af53fe510544cd0479ac633fe9b136dfb7313b76142 |
| api_files_sha256 | ab794a5c6bbcca3a1144af7e466210bfb103a37423bba2f2a3087adb31a07b4f |
| authors | James Ray Cock |
| api_polycount | 8094 |
| api_dimensions_mm | [912.6, 413.7, 425.0] |
| retrieved_at | 2026-10-15T06:59:22+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-planter_box_01/` |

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

- `apartment_v1`: planter for D11 (R14) and Row; detailed shadow caster
- Needs filled: N06, N07 ([needs](../needs.md))

## Gates

8,094 triangles (glTF count; API polycount 8094); JPG maps 1024x1024 px; API dimensions 0.913 x 0.414 x 0.425 m (W x D x H); data only.

## Import notes for E2

- The FBX 1K references a JPG diffuse and roughness map and EXR normal (OpenGL convention, as Unity expects) and metallic maps; E2 builds the URP/Lit material. Check the FBX unit scale against the API dimensions (mm).

## Files

10 files listed; 5 to import (3,687,008 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `fbx_1k/planter_box_01_1k.fbx` | mesh | yes | 294,636 | `d04f0c482c5b8ce9233714456331d70bd94a97b44e01520633764e5895c03b29` |  |  |  |
| `fbx_1k/textures/planter_box_01_diff_1k.jpg` | texture | yes | 633,117 | `5ad77068bf07ca371e18322c04641754a7758f4479e2835b93f671b4a5143bee` |  |  | 1024x1024 |
| `fbx_1k/textures/planter_box_01_metal_1k.exr` | texture | yes | 72,434 | `81b8f4aa3c1764e44bdb75f96f1714e8afe4609576ccc640d8a7c9db22e0b8d5` |  |  |  |
| `fbx_1k/textures/planter_box_01_nor_gl_1k.exr` | texture | yes | 1,585,534 | `825c7e435ea7ccfe216c4f3ba3da9414cc61e85b6274fcaa68f29f3a1754e4e5` |  |  |  |
| `fbx_1k/textures/planter_box_01_rough_1k.exr` | texture | yes | 1,101,287 | `45b27181f69acb44b91450ad94e03c1916c1217ef7579b714b61d5a4feb0b7d3` |  |  |  |
| `gltf_1k/planter_box_01.bin` | measurement_only | no | 250,580 | `cc97bc9ee05a90c78e27ca575a83eba86955e863dea8a12826f6ff02c2c11db3` |  |  |  |
| `gltf_1k/planter_box_01_1k.gltf` | measurement_only | no | 2,787 | `15c7ff7396d872e5cad6743c796ff0f42e1f3f831fd334a26aa1fdbd11834a1f` | 8094 | 0.9126 x 0.425 x 0.4137 |  |
| `gltf_1k/textures/planter_box_01_arm_1k.jpg` | measurement_only | no | 745,610 | `b80b08f88166360af32a076082daaed820f0d364a5bef0acea651485017ccbd6` |  |  | 1024x1024 |
| `gltf_1k/textures/planter_box_01_diff_1k.jpg` | measurement_only | no | 633,117 | `5ad77068bf07ca371e18322c04641754a7758f4479e2835b93f671b4a5143bee` |  |  | 1024x1024 |
| `gltf_1k/textures/planter_box_01_nor_gl_1k.jpg` | measurement_only | no | 707,323 | `7d2ad01fdfc8ea9e39af0ddc1db710380afad859dc3848302ff72d21a6e21a27` |  |  | 1024x1024 |

**Not imported:** The glTF 1K copy (with JPG maps) was downloaded only to measure triangles and size; E2 imports the FBX 1K and its textures.

## Attribution

Planter Box 01 by James Ray Cock, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-planter_box_01/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
