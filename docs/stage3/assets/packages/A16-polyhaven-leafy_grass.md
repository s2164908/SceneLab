# A16 Poly Haven texture leafy_grass (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/leafy_grass |
| version | files_hash 90fd49a21ddface404d32d9956c3a9f3ca8e0679 |
| api_info_url | https://api.polyhaven.com/info/leafy_grass |
| api_files_url | https://api.polyhaven.com/files/leafy_grass |
| api_info_sha256 | 42319a9a40b8f8e01402b3cbf3bf3d7b08bae0d253a5a00818cf8d617cc98c4f |
| api_files_sha256 | 705daf71157e399391d094d14cd9e932d5c337bb2c3044bb91823145162afc83 |
| authors | Charlotte Baglioni |
| api_dimensions_mm | [2000, 2000] |
| retrieved_at | 2026-10-15T06:59:40+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-leafy_grass/` |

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

- `street_yard_v1`: ground: grass
- Needs filled: N20 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (5,981,966 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/leafy_grass_ao_1k.jpg` | texture | yes | 1,056,302 | `0a53eeb9a89531b5d2ceb42f5d86f320396612844dc376c8f0d6d93d6e14cefa` |  |  | 1024x1024 |
| `textures_1k/leafy_grass_arm_1k.jpg` | texture | yes | 1,010,081 | `95432451cb2693794459fe7ea339ea9ffdb5959c40373740f80a4aa1703f089d` |  |  | 1024x1024 |
| `textures_1k/leafy_grass_diff_1k.jpg` | texture | yes | 1,195,394 | `cfa40bc9d9417d1852db8753a8d5917f110c40101179f63543c382e39bc05e4a` |  |  | 1024x1024 |
| `textures_1k/leafy_grass_disp_1k.jpg` | texture | yes | 742,755 | `3c78000885796046cc90cec2a61abea0f65cd8fb6585ac2a7b5987f73c5aa98e` |  |  | 1024x1024 |
| `textures_1k/leafy_grass_nor_gl_1k.jpg` | texture | yes | 1,466,049 | `832328216adc0a7e1f70a31d5ee48c9ab7f2152d83816122736cf42ac4b2ebd6` |  |  | 1024x1024 |
| `textures_1k/leafy_grass_rough_1k.jpg` | texture | yes | 511,385 | `0c2a1d91aacb8e54a496051b59854e51e456fe858abeade778e308359ef16463` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Leafy Grass by Charlotte Baglioni, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-leafy_grass/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
