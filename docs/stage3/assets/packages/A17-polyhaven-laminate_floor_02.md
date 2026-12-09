# A17 Poly Haven texture laminate_floor_02 (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit only if E2 uses textured shells
- **Priority:** 6 (optional)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/laminate_floor_02 |
| version | files_hash c5bf4f78e51905d1dc9c8b408abedc65b1933483 |
| api_info_url | https://api.polyhaven.com/info/laminate_floor_02 |
| api_files_url | https://api.polyhaven.com/files/laminate_floor_02 |
| api_info_sha256 | 1cffdaaf7ca32d55c3c2f01602cee6b099cabd08920c8d099ad10deebac8f76d |
| api_files_sha256 | fd79fd767ca8c4ba3086fdc1c909fc50366c909d2efe4744613b8a102201a518 |
| authors | Dario Barresi, Charlotte Baglioni |
| api_dimensions_mm | [1700.0, 1700.0] |
| retrieved_at | 2026-10-15T06:59:44+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-laminate_floor_02/` |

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

- `apartment_v1`: optional: wood floor (lowest priority; flat colours are the core)
- Needs filled: N11 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (3,357,742 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/laminate_floor_02_ao_1k.jpg` | texture | yes | 419,048 | `456e26260c0b46171d4005701dd17c3c073fc325b65c3b2b2c9c2383d46c4a6b` |  |  | 1024x1024 |
| `textures_1k/laminate_floor_02_arm_1k.jpg` | texture | yes | 595,827 | `92b006e3cb98766cb904b5b373d1264290e1cd10fe4ab7a85425db33f0313a75` |  |  | 1024x1024 |
| `textures_1k/laminate_floor_02_diff_1k.jpg` | texture | yes | 721,641 | `c112a8fb107d8600a2974af2f9fa9b595c491a33a59982e22706e9650990bf8f` |  |  | 1024x1024 |
| `textures_1k/laminate_floor_02_disp_1k.jpg` | texture | yes | 544,686 | `2c80b1b3af652e8d3c31f2929d74152dcd2332cb04dd6d1a0f2ee04c7f1cd8ae` |  |  | 1024x1024 |
| `textures_1k/laminate_floor_02_nor_gl_1k.jpg` | texture | yes | 515,725 | `ec501e1c76269cabc1648ab0e3f38db1b062ffef7ff4ce037fdc369383afd005` |  |  | 1024x1024 |
| `textures_1k/laminate_floor_02_rough_1k.jpg` | texture | yes | 560,815 | `1d48d21a8497d83d4148e4378bf6891e052c98b58cdce1f79003bcc24a3aff8f` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Laminate Floor 02 by Dario Barresi, Charlotte Baglioni, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-laminate_floor_02/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
