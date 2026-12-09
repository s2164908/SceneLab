# A19 Poly Haven texture floor_tiles_06 (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit only if E2 uses textured shells
- **Priority:** 6 (optional)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/floor_tiles_06 |
| version | files_hash 22b151bef1f180591e0d306e551fb15e4bdf2990 |
| api_info_url | https://api.polyhaven.com/info/floor_tiles_06 |
| api_files_url | https://api.polyhaven.com/files/floor_tiles_06 |
| api_info_sha256 | bbafc7ae91c84b89d1b428a835fe0c7655d13edd9421e4eee04500004e15d2a9 |
| api_files_sha256 | 6c9e760e24c62b4e2ffa81315359e93409e68c1f6081a63c9a36da9d62489c73 |
| authors | Rob Tuytel |
| api_dimensions_mm | [3000, 3000] |
| retrieved_at | 2026-10-15T06:59:53+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-floor_tiles_06/` |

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

- `apartment_v1`: optional: kitchen tile (lowest priority)
- Needs filled: N11 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (931,240 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/floor_tiles_06_ao_1k.jpg` | texture | yes | 196,815 | `b83b09eb794060185d73d6395b87d2df411830b11073474a8e330d373e86ee45` |  |  | 1024x1024 |
| `textures_1k/floor_tiles_06_arm_1k.jpg` | texture | yes | 54,871 | `c2f22a181363d4b64fbdbc57c65492eaeac1d09a761b1cbc00dfd4dfc72b003d` |  |  | 1024x1024 |
| `textures_1k/floor_tiles_06_diff_1k.jpg` | texture | yes | 356,257 | `ac159ca6072e30dd9d5c65e2d6eae7bb55a7dc9f06e6d141e9119390563511c2` |  |  | 1024x1024 |
| `textures_1k/floor_tiles_06_disp_1k.jpg` | texture | yes | 87,985 | `610a2f545ab3557df67c1c9d0cf06507f3e422f2652874dad38c62ba63d1056a` |  |  | 1024x1024 |
| `textures_1k/floor_tiles_06_nor_gl_1k.jpg` | texture | yes | 121,299 | `efaff964d5688dd52ea3b876d5dac63ffee76d8d7270e30c11c81095246d5fdd` |  |  | 1024x1024 |
| `textures_1k/floor_tiles_06_rough_1k.jpg` | texture | yes | 114,013 | `9c1996177892f220bcfdbc44675d0cd404482cfa80b1c577c7bcc100637ef8b6` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Floor Tiles 06 by Rob Tuytel, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-floor_tiles_06/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
