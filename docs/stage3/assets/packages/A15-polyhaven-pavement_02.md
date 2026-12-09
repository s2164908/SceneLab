# A15 Poly Haven texture pavement_02 (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/pavement_02 |
| version | files_hash 118276f4f44c24ffcff3c88664b905160bf0c243 |
| api_info_url | https://api.polyhaven.com/info/pavement_02 |
| api_files_url | https://api.polyhaven.com/files/pavement_02 |
| api_info_sha256 | 44e3454167974cca6266e10697e91820c2c3c13bc1f0d5fdccb54fbe497b0470 |
| api_files_sha256 | cebed8b53703a41f4184d60f63291d8fbc65c35999c0a4393a2623fac5f06ce2 |
| authors | Dario Barresi, Charlotte Baglioni |
| api_dimensions_mm | [2120.0, 2120.0] |
| retrieved_at | 2026-10-15T06:59:37+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-pavement_02/` |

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

- `street_yard_v1`: ground: pavement / concrete (sidewalk)
- Needs filled: N20 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (4,781,073 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/pavement_02_ao_1k.jpg` | texture | yes | 977,487 | `2a55b8792cca4624985cf26e7376cbf023f294e3268cc839c37bc1fa51d4bf39` |  |  | 1024x1024 |
| `textures_1k/pavement_02_arm_1k.jpg` | texture | yes | 874,480 | `3788c9299f45167a8438af0975004a81bc7d350a770d295be3d9f4a666283ccf` |  |  | 1024x1024 |
| `textures_1k/pavement_02_diff_1k.jpg` | texture | yes | 1,178,347 | `791d39aadbd48b483468d2ed68d21efce5be197c1d91cf7f3fad7e561c8e7675` |  |  | 1024x1024 |
| `textures_1k/pavement_02_disp_1k.jpg` | texture | yes | 437,642 | `3a78c4cad9ada166dc7f536f9c0734087fdc66365decc647964553226a65d8ba` |  |  | 1024x1024 |
| `textures_1k/pavement_02_nor_gl_1k.jpg` | texture | yes | 738,746 | `a7c962384c155498d1878cda1dca7a4ad738cb15fdb06e3c3ec11238be355b37` |  |  | 1024x1024 |
| `textures_1k/pavement_02_rough_1k.jpg` | texture | yes | 574,371 | `128302c7d47c1273c8e1e1891d11556ebef8aa317f9b5bb111b49aba0dedc7d2` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Pavement 02 by Dario Barresi, Charlotte Baglioni, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-pavement_02/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
