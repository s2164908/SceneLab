# A09 Kenney Car Kit 3.1 (11 selected models)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** prop_kit

## Source

| Field | Value |
|---|---|
| kind | kenney |
| page_url | https://kenney.nl/assets/car-kit |
| version | 3.1 |
| download_url | https://kenney.nl/media/pages/assets/car-kit/1a312ec241-1775131960/kenney_car-kit.zip |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `kenney_car-kit.zip` |
| archive bytes | 4,814,237 |
| archive sha256 | `fac7dacac5c7874348cf19729af3ef205f3d366493edaf0a827d93f4fdf3d0c4` |
| archive file count | 259 |
| local copy | `/data/scenelab-assets/incoming/kenney-car-kit/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kenney-car-kit_License.txt](../LICENSES/kenney-car-kit_License.txt) from https://kenney.nl/assets/car-kit, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `c33b7f6453d134deae7b1b8493717d9ccfa754c25ab97f6de89b88f8fda19b00` |
| statement sha256 (repository copy, LF) | `847b37777af163f68fefce4e93fff3fb3333de5c4a9fcd3d96e92a589c6b648e` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `street_yard_v1`: parked and scripted cars, the delivery van, a box, traffic cones (Row)
- Needs filled: N16, N17 ([needs](../needs.md))

## Gates

Cars are about 2,000-2,500 triangles each; one 512 px colormap texture; sedan 2.55 units long (a real sedan is about 4.5 m, so the import scale is about 1.75).

## Import notes for E2

- Scripted cars are movers: convex or compound colliders (05 §6.2).

## Files

13 files listed; 12 to import (1,080,355 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `Models/FBX format/sedan.fbx` | mesh | yes | 114,272 | `0affa82e6b09440844b2d69dfccfa1ec962e5915b08c2740efe9abe3964ac579` | 2032 | 1.5 x 1.3 x 2.55 |  |
| `Models/FBX format/hatchback-sports.fbx` | mesh | yes | 116,032 | `ecd7df3d2be99bd0c798836031e093a02c259cfa0a4841233d4ab62e35cdd4bf` | 2088 | 1.3 x 1.1 x 2.85 |  |
| `Models/FBX format/suv.fbx` | mesh | yes | 135,104 | `d44b0558458fea1f51de83c62f5c21bf82e1feebcf1fca396a73a989bb6afb12` | 2474 | 1.5 x 1.3 x 2.7 |  |
| `Models/FBX format/van.fbx` | mesh | yes | 115,488 | `0717a81e7770300e96faa0a52910bea287f591ec8d0b956667f74819c5df0bbb` | 2082 | 1.5 x 1.35 x 2.75 |  |
| `Models/FBX format/delivery.fbx` | mesh | yes | 134,544 | `20b9d04fef940e003ef1bca4a1b3533bf443e81e43aa265972aa66a9d02bf60e` | 2476 | 1.5 x 1.65 x 3.25 |  |
| `Models/FBX format/delivery-flat.fbx` | mesh | yes | 131,216 | `c39a98fb42d3177f58b96862e20de7dbc723aca79cff2492ff253f3c0b76e61f` | 2574 | 1.5 x 1.35 x 3.25 |  |
| `Models/FBX format/truck.fbx` | mesh | yes | 116,272 | `3820fb12d04a558fe2a8eaecd988c8ee865ea3898817bf40089777d76b0c5a8e` | 2082 | 1.5 x 1.3 x 2.95 |  |
| `Models/FBX format/taxi.fbx` | mesh | yes | 115,344 | `084415c990ed48a6e05ce02da4de829b10ad0228fbe2068dfff5f4346d643a65` | 2072 | 1.5 x 1.5 x 2.75 |  |
| `Models/FBX format/box.fbx` | mesh | yes | 29,392 | `a5841846122b5c3e45e48fbb125cf35875ce02e20d586effc3db689937005548` | 124 | 0.715 x 0.715 x 0.715 |  |
| `Models/FBX format/cone.fbx` | mesh | yes | 30,144 | `dc08fcf65f6e7b6b7e22e81698a7597734e2d70e232343967cdfe45a1257bbc3` | 172 | 0.4762 x 0.5952 x 0.4762 |  |
| `Models/FBX format/cone-flat.fbx` | mesh | yes | 30,176 | `410b68ada884b0345cb7717afa9b292edfb66af1f4e20a0f79221a4eb81ba1f5` | 172 | 0.4762 x 0.281 x 0.4762 |  |
| `Models/FBX format/Textures/colormap.png` | texture | yes | 12,371 | `f3622a03a20c6696065cae9cbe391351be873508af190c2ebd1d420c055787a5` |  |  | 512x512 |
| `License.txt` | licence_statement | no | 696 | `c33b7f6453d134deae7b1b8493717d9ccfa754c25ab97f6de89b88f8fda19b00` |  |  |  |

**Not imported:** The archive's other formats (GLB/glTF, OBJ, DAE, STL), unselected models, preview PNGs, Overview.html and the .url shortcuts stay in the archive and are not imported. GLB copies were read (JSON only) to measure triangles and native sizes. The kart racers and debris models are not selected.

## Attribution

Car Kit by Kenney (www.kenney.nl), CC0 1.0. Credit is optional; given as a courtesy.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kenney-car-kit/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
