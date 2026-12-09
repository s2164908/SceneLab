# A14 Poly Haven texture asphalt_02 (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/asphalt_02 |
| version | files_hash 2839a331f389f6ad1e30a78f24db58369d92f742 |
| api_info_url | https://api.polyhaven.com/info/asphalt_02 |
| api_files_url | https://api.polyhaven.com/files/asphalt_02 |
| api_info_sha256 | 57c2531983a8cb39898ac92bddf3da84f0550128b23bcc33212b16b270ff2848 |
| api_files_sha256 | 1249520977b7ba990db96a9b4dea2d7d5b8ff6d70c61a7d348310e92f68130d2 |
| authors | Rob Tuytel |
| api_dimensions_mm | [3000.0, 3000] |
| retrieved_at | 2026-10-15T06:59:26+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-asphalt_02/` |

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

- `street_yard_v1`: ground: asphalt (road and yard surface)
- Needs filled: N20 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (3,700,910 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/asphalt_02_ao_1k.jpg` | texture | yes | 533,336 | `c7397b4187c53203592c68d1d52ce92cc42981c2154b15b9a685f2b5205a260d` |  |  | 1024x1024 |
| `textures_1k/asphalt_02_arm_1k.jpg` | texture | yes | 296,770 | `56bd8e591a3db579846fcb5185f60b0651e0bd4ea85c3529c339e6746243c9cf` |  |  | 1024x1024 |
| `textures_1k/asphalt_02_diff_1k.jpg` | texture | yes | 731,707 | `1aa5ce99f58a625c71d48cfc3e68b65ca85ccb00f39e045c0a928608a0ea25ed` |  |  | 1024x1024 |
| `textures_1k/asphalt_02_disp_1k.jpg` | texture | yes | 354,943 | `9e651a0fdb6f9749e9cd7a85b0f470b76c4b1a96837bd7ff30fb5f6bea92d3f1` |  |  | 1024x1024 |
| `textures_1k/asphalt_02_nor_gl_1k.jpg` | texture | yes | 1,240,122 | `42a1c381b53204e83a982db2864479a30bc127bbdeebb1006f8ee51bff099df3` |  |  | 1024x1024 |
| `textures_1k/asphalt_02_rough_1k.jpg` | texture | yes | 544,032 | `70ba3edc65525eb4dc366cf010ca7ae0bd34e0251ff0225c2dad627a873d0712` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Asphalt 02 by Rob Tuytel, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-asphalt_02/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
