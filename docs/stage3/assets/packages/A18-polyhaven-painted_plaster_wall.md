# A18 Poly Haven texture painted_plaster_wall (1K JPG maps)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit only if E2 uses textured shells
- **Priority:** 6 (optional)
- **Kind:** texture

## Source

| Field | Value |
|---|---|
| kind | polyhaven |
| page_url | https://polyhaven.com/a/painted_plaster_wall |
| version | files_hash 77e9d68a3359a2815a60a62fd3f0eba0f2f41994 |
| api_info_url | https://api.polyhaven.com/info/painted_plaster_wall |
| api_files_url | https://api.polyhaven.com/files/painted_plaster_wall |
| api_info_sha256 | 945c95e39d5901376148872935fc688ea2c1651395a196153844877fc737cb5e |
| api_files_sha256 | 1bd19a9d80f00ff073f4a9a8e99375286f31604728fd5835b0d1c1d8add3fdd6 |
| authors | Amal Kumar |
| api_dimensions_mm | [2000, 2000] |
| retrieved_at | 2026-10-15T06:59:48+00:00 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/polyhaven-painted_plaster_wall/` |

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

- `apartment_v1`: optional: painted plaster walls (lowest priority)
- Needs filled: N11 ([needs](../needs.md))

## Gates

1024 x 1024 maps (within the 1,024 px limit; ground tiles may go to 2,048 px if E2 asks).

## Import notes for E2

- Maps: diff (base colour), nor_gl (normal, OpenGL convention), rough, arm (AO/rough/metal packed), ao, disp. URP/Lit needs base colour, normal and a metallic/smoothness map that E2 derives from rough (smoothness = 1 - roughness).

## Files

6 files listed; 6 to import (3,476,266 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `textures_1k/painted_plaster_wall_ao_1k.jpg` | texture | yes | 555,806 | `4f2080ec7cf0f30b3947c54e707507802acb1b4247afc8cdd35f60d34b54e4a0` |  |  | 1024x1024 |
| `textures_1k/painted_plaster_wall_arm_1k.jpg` | texture | yes | 511,105 | `2f13ed444e3e8f13087bca0890969d30795ed074bcfb11737d1ad6f5f0b53992` |  |  | 1024x1024 |
| `textures_1k/painted_plaster_wall_diff_1k.jpg` | texture | yes | 686,726 | `440310f05af089f2c93353167573403cbc3f805948203237b5d26431eeb9e19c` |  |  | 1024x1024 |
| `textures_1k/painted_plaster_wall_disp_1k.jpg` | texture | yes | 467,406 | `5cccd078f36dfcfeefb75d8070a37a3948cf2e23013a6df61fb63547b15f6684` |  |  | 1024x1024 |
| `textures_1k/painted_plaster_wall_nor_gl_1k.jpg` | texture | yes | 900,461 | `8eb01647d126eb5341e2c325821ad48c8ca11349dbef53447c95422c5d91cc9d` |  |  | 1024x1024 |
| `textures_1k/painted_plaster_wall_rough_1k.jpg` | texture | yes | 354,762 | `e0564c297b22ab1cf4ef02a82157b84ce3b92eb4fd49d9c64b7256a8b300af82` |  |  | 1024x1024 |

**Not imported:** disp (height) is optional; PNG and EXR variants were not downloaded.

## Attribution

Painted Plaster Wall by Amal Kumar, from Poly Haven (polyhaven.com), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/polyhaven-painted_plaster_wall/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
