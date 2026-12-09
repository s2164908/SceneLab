# A11 Poly Haven wooden_bookshelf_worn (FBX 1K)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 4 (S3-B28, W3)
- **Kind:** model

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/wooden_bookshelf_worn |
| version | files_hash 7db4a47cb5d2cf4dccb714c4ada6008321217fcb |
| api_info_url | https://api.polyhaven.com/info/wooden_bookshelf_worn |
| api_files_url | https://api.polyhaven.com/files/wooden_bookshelf_worn |
| api_info_sha256 | 8cae5237da85ade65ad49fca4ba6c72389ae2d9e7011f63afcc1c938d23d53f1 |
| api_files_sha256 | 3939b6a8dd4be539d6c2f7bbcbebb51b0b5ec13755266e8e3ea2b21c98411b43 |
| authors | Ulan Cabanilla |
| api_polycount | 10106 |
| api_dimensions_mm | [1374.0, 581.3, 2063.4] |
| retrieved_at | 2026-10-15T06:58:59+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-wooden_bookshelf_worn/` |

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

- `apartment_v1`: shelf / bookcase: detailed shadow caster; AgainstWall member
- Needs filled: N06 ([needs](../needs.md))

## Gates

10,106 triangles (glTF count; API polycount 10106); JPG maps 1024x1024 px; API dimensions 1.374 x 0.581 x 2.063 m (W x D x H); data only.

## Import notes for E2

- The FBX 1K references a JPG diffuse and roughness map and EXR normal (OpenGL convention, as Unity expects) and metallic maps; E2 builds the URP/Lit material. Check the FBX unit scale against the API dimensions (mm).

## Files

10 files listed; 5 to import (4,262,560 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `fbx_1k/textures/wooden_bookshelf_worn_diff_1k.jpg` | texture | yes | 799,126 | `970f60178decadd0d8fb1e5872f718350a49b027fd69469210c41ead350cba56` |  |  | 1024x1024 |
| `fbx_1k/textures/wooden_bookshelf_worn_metal_1k.exr` | texture | yes | 25,047 | `fcc874ac5bda40e6196165494961eab77226f91c8deed771c40dd3aac86022ec` |  |  |  |
| `fbx_1k/textures/wooden_bookshelf_worn_nor_gl_1k.exr` | texture | yes | 2,148,373 | `29aba81b6a68fdd77f83ef807c1fb8dfd25cf259df8f1828aaf3c9e2ac04bd5d` |  |  |  |
| `fbx_1k/textures/wooden_bookshelf_worn_rough_1k.exr` | texture | yes | 975,922 | `bf16b5f45c11bd2660eba64b6a2f053d2f5f7303ee6c11c7671bb43cba2e33ef` |  |  |  |
| `fbx_1k/wooden_bookshelf_worn_1k.fbx` | mesh | yes | 314,092 | `0e7b4870f4def36822d2466ed9e47bd5162279a64117e37a7e76eca97ae640ba` |  |  |  |
| `gltf_1k/textures/wooden_bookshelf_worn_arm_1k.jpg` | measurement_only | no | 713,979 | `41b3aca38fb55cb300d971016a597c80425da3744a6d33d82fe78f9dbe609eaa` |  |  | 1024x1024 |
| `gltf_1k/textures/wooden_bookshelf_worn_diff_1k.jpg` | measurement_only | no | 799,126 | `970f60178decadd0d8fb1e5872f718350a49b027fd69469210c41ead350cba56` |  |  | 1024x1024 |
| `gltf_1k/textures/wooden_bookshelf_worn_nor_gl_1k.jpg` | measurement_only | no | 993,276 | `90ffb1b3f7bb638d5a7e1a2b244a260d623e314a6010a6b8c23c57203e510ac9` |  |  | 1024x1024 |
| `gltf_1k/wooden_bookshelf_worn.bin` | measurement_only | no | 267,964 | `170758113b50132380ab46943f6eab18f2714460dead065aae37241a94abf0f9` |  |  |  |
| `gltf_1k/wooden_bookshelf_worn_1k.gltf` | measurement_only | no | 2,849 | `a1c5b3f1e71ae0b5eb73047e8097bceaa5f17e5d2d0d7ae1b8053d5ec0878fc6` | 10106 | 1.374 x 2.0634 x 0.5813 |  |

**Not imported:** The glTF 1K copy (with JPG maps) was downloaded only to measure triangles and size; E2 imports the FBX 1K and its textures.

## Attribution

Wooden Bookshelf Worn by Ulan Cabanilla, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-wooden_bookshelf_worn/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
