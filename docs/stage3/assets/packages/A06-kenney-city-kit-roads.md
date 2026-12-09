# A06 Kenney City Kit (Roads) 2.2 (24 selected models)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 5 (S3-B34, W5)
- **Kind:** prop_kit

## Source

| Field | Value |
|---|---|
| kind | kenney |
| page_url | https://kenney.nl/assets/city-kit-roads |
| version | 2.2 |
| download_url | https://kenney.nl/media/pages/assets/city-kit-roads/74288c9459-1791628607/kenney_city-kit-roads.zip |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `kenney_city-kit-roads.zip` |
| archive bytes | 2,852,289 |
| archive sha256 | `374a4552115cbd11b4ec5c930ee31a533562dc78a09af249a655d03f7ea3b959` |
| archive file count | 487 |
| local copy | `/data/scenelab-assets/incoming/kenney-city-kit-roads/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kenney-city-kit-roads_License.txt](../LICENSES/kenney-city-kit-roads_License.txt) from https://kenney.nl/assets/city-kit-roads, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `d23f51360ca2cd81711bc5b09ddfb28ac94da96d7ca2dbdef12c50f33f35c353` |
| statement sha256 (repository copy, LF) | `ad241b75fee7fbd0e40f48b8569e3ca065f6ae741a01f1bd9e6472bf5b67dbd5` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `street_yard_v1`: TileGrid road and sidewalk tiles; lamp posts (RR2), signs, traffic light, cones, barrier, dumpster
- Needs filled: N12, N17, N21 ([needs](../needs.md))

## Gates

Every selected model is under 300 triangles; one 512 px colormap texture; tiles are 1.0 x 1.0 units (scale set by E2 from the car and door references).

## Import notes for E2

- The kit ships no sample layouts (05 §4.3); outdoor exemplars are owned TileGrid layouts.

## Files

26 files listed; 25 to import (695,828 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `Models/FBX format/road-straight.fbx` | mesh | yes | 25,328 | `60070ce6460b0afec112c4980bc4aa1d6c72e24402489dc4e7058395ef9acc22` | 44 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-straight-half.fbx` | mesh | yes | 25,344 | `d23d18861b3f6a5c39331659814c55e767d31b6a70519cefe58101b2328cd540` | 44 | 0.5 x 0.02 x 1 |  |
| `Models/FBX format/road-bend.fbx` | mesh | yes | 29,632 | `41512b89a53af7d710815189bd88c5df3151624289f79a027089b00e577b2c0c` | 260 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-curve.fbx` | mesh | yes | 30,496 | `47099b56184212f2f9195ba8dc11514ce8b8fe6fbc3415fdf8b7a418c7bcea41` | 308 | 2 x 0.02 x 2 |  |
| `Models/FBX format/road-crossroad.fbx` | mesh | yes | 25,552 | `cdb2b7e79cfde2b0018fe8a13dae57d565544ebe49f303a3b8ce92c3546afafe` | 116 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-intersection.fbx` | mesh | yes | 26,416 | `89b327c6cce6035628ba5bdb7147eb9636de3405d4ac10e416aa6bfb9df08635` | 84 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-end.fbx` | mesh | yes | 28,528 | `923ce86a7489025adc9ab0fc428ae5510184011244f87cb0fc305c5f4e047210` | 42 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-side.fbx` | mesh | yes | 25,504 | `976aae9097b3b824f9e296d55f648f4d9f8a07f6902419a855685e3ba4399638` | 44 | 1 x 0.02 x 1.31 |  |
| `Models/FBX format/road-side-entry.fbx` | mesh | yes | 31,408 | `dc434dcfe93bd0d1a664c2568f08c07169f27f43ebcb3e9d24ef9d4f0326959d` | 306 | 1 x 0.02 x 1.31 |  |
| `Models/FBX format/road-side-exit.fbx` | mesh | yes | 31,392 | `3508854ee4e0fff4b12614733e39e027aae26de6976b04a83773b57d1c97f6d2` | 306 | 1 x 0.02 x 1.31 |  |
| `Models/FBX format/road-driveway-single.fbx` | mesh | yes | 26,160 | `8bca834ac6130ae1a4b66feb4a3cdeb3012f85254f5e3271c91d903b90a99fb6` | 60 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-crossing.fbx` | mesh | yes | 25,088 | `429fd0307b7713de16809b2d447ba21d901a4af561d590d519e1f7362984000c` | 104 | 1 x 0.02 x 1 |  |
| `Models/FBX format/road-square.fbx` | mesh | yes | 28,272 | `fe868d0c0934715bab9753d42861dc2413e7190451945269cfa4ce2cc336f349` | 36 | 1 x 0.02 x 1 |  |
| `Models/FBX format/tile-low.fbx` | mesh | yes | 27,472 | `bad98cd278ed1bf77df00b100a18261d3743f7c039867a34e2f5c480879cb08a` | 12 | 1 x 0.02 x 1 |  |
| `Models/FBX format/tile-high.fbx` | mesh | yes | 27,488 | `d9a99199193afc7ec2481eb08e27ac90e62a973dd33e33049df79f6756125bb8` | 12 | 1 x 0.25 x 1 |  |
| `Models/FBX format/tile-slant.fbx` | mesh | yes | 27,488 | `721f8197500e4c1c394aa95a893ab9dd8846448a1a7d53e1cda52cd5b6e1d776` | 12 | 1 x 0.27 x 1 |  |
| `Models/FBX format/light-square.fbx` | mesh | yes | 26,832 | `31bbb793cc6b8d045a6b14d6ea72fc5f470b7565b109a8169d2bf75bdc47f300` | 60 | 0.05 x 0.6 x 0.2375 |  |
| `Models/FBX format/light-curved.fbx` | mesh | yes | 26,288 | `be1271595b2921444cc8402bb68c554788677c45e1a2df3263cae271525fca07` | 92 | 0.05 x 0.675 x 0.225 |  |
| `Models/FBX format/construction-cone.fbx` | mesh | yes | 26,816 | `06dffcf2a624cfc1f482449fce669e8363eb58601fa67b87a57d73f4f81eebdc` | 66 | 0.075 x 0.0938 x 0.075 |  |
| `Models/FBX format/construction-barrier.fbx` | mesh | yes | 28,112 | `ca6f00717adefcb9c5fb582e64590c0c5c59196ab7ea72426428ef5e56976d9a` | 60 | 0.1355 x 0.13 x 0.225 |  |
| `Models/FBX format/dumpster.fbx` | mesh | yes | 49,744 | `c1b2d6512a6feb77817e89789de3c4b014b7bbbd4c0de4934813df6bbd968089` | 234 | 0.275 x 0.2094 x 0.37 |  |
| `Models/FBX format/road-sign-stop.fbx` | mesh | yes | 27,264 | `d38509a907cc789a2f6bf9225357ae73a0edaee65f9a85559156ce15b517c5b0` | 104 | 0.0775 x 0.4941 x 0.1382 |  |
| `Models/FBX format/road-sign-warning.fbx` | mesh | yes | 27,808 | `6616582c23bac914d189dc3f3cbdc89cbd7a4ec435c3bebe3779b40f97e5011b` | 104 | 0.0773 x 0.4986 x 0.1472 |  |
| `Models/FBX format/traffic-light.fbx` | mesh | yes | 29,968 | `586b6f7b52aa320ee735fb4638ff5804b2c542d9f3f1f0dd53dd71e6b6bb2425` | 212 | 0.1176 x 0.515 x 0.09 |  |
| `Models/FBX format/Textures/colormap.png` | texture | yes | 11,428 | `a48e2962661ae44368ffddf3054f80ed8491d082b757dcc3011184cd9a98b185` |  |  | 512x512 |
| `License.txt` | licence_statement | no | 703 | `d23f51360ca2cd81711bc5b09ddfb28ac94da96d7ca2dbdef12c50f33f35c353` |  |  |  |

**Not imported:** The archive's other formats (GLB/glTF, OBJ, DAE, STL), unselected models, preview PNGs, Overview.html and the .url shortcuts stay in the archive and are not imported. GLB copies were read (JSON only) to measure triangles and native sizes.

## Attribution

City Kit (Roads) by Kenney (www.kenney.nl), CC0 1.0. Credit is optional; given as a courtesy.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kenney-city-kit-roads/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
