# A05 Kenney Furniture Kit 2.0 (34 selected models)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit
- **Priority:** 4 (S3-B28, W3)
- **Kind:** prop_kit

## Source

| Field | Value |
|---|---|
| kind | kenney |
| page_url | https://kenney.nl/assets/furniture-kit |
| version | 2.0 |
| download_url | https://kenney.nl/media/pages/assets/furniture-kit/440e0608a4-1677580847/kenney_furniture-kit.zip |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `kenney_furniture-kit.zip` |
| archive bytes | 5,130,729 |
| archive sha256 | `e67652d0932cee41683f74711c03d3e192a2af9979ef8e6b237711f5482d46b0` |
| archive file count | 1546 |
| local copy | `/data/scenelab-assets/incoming/kenney-furniture-kit/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kenney-furniture-kit_License.txt](../LICENSES/kenney-furniture-kit_License.txt) from https://kenney.nl/assets/furniture-kit, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `bc0de1a0742cb490f9ed4bae0bd284286ebb27e23149b9917c7d8c0d590b8b29` |
| statement sha256 (repository copy, LF) | `e3bd7bf3ebb68ea93d4d04e460513acd120dff1419307411779a230b1ef9d3c3` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `apartment_v1`: indoor furniture (about 20 used): living room, kitchen (AgainstWall), bedroom, store room; the parcel payload (cardboardBoxClosed)
- `street_yard_v1`: bench and trashcan as yard props
- Needs filled: N05, N07, N09, N17 ([needs](../needs.md))

## Gates

Every selected model is under 1,000 triangles (largest kitchenStove 830); no textures (material colours); stylised, not metric: doorway is 1.01 units tall and the chair 0.47 units, so the import scale is about 2.0 (E2 sets it from the 0.45 m seat rule).

## Facts read from the files

- Ships FBX, GLB (in a folder named "GLTF format"), OBJ, DAE and STL for 140 models.

## Import notes for E2

- E2: no Kenney wall, doorway or floor meshes; the shell stays owned.
- Worked-scene hairpin (05 §4.2): table + bookcaseOpen/bookcaseOpenLow (shelf).

## Files

35 files listed; 34 to import (1,113,093 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `Models/FBX format/table.fbx` | mesh | yes | 24,396 | `753e11714f74c2d476dc0eecf6de29eed66303f71eef2e194e6ef0431accce55` | 120 | 0.8415 x 0.3267 x 0.4474 |  |
| `Models/FBX format/tableCoffee.fbx` | mesh | yes | 21,919 | `638a3e9770000cf4fa89696d1ebbd559d1bd6a878fe4c7893bea6a0fdef1f0ab` | 124 | 0.661 x 0.23 x 0.4 |  |
| `Models/FBX format/tableRound.fbx` | mesh | yes | 19,706 | `2e024db523150e4661a58012ca063c22a73724e004d1805ad2ed2fc88cd03563` | 80 | 0.6928 x 0.3667 x 0.8 |  |
| `Models/FBX format/sideTable.fbx` | mesh | yes | 22,455 | `39c4d0c640b0ed8bb3b6d116600ebc7f5a9ba72219be762ea7799deba50562da` | 118 | 0.5345 x 0.3844 x 0.22 |  |
| `Models/FBX format/bookcaseOpen.fbx` | mesh | yes | 38,100 | `da2555923479f0176b48de82ebdeb2a032158bfb81645d376a501eaec46adba9` | 320 | 0.4 x 0.88 x 0.25 |  |
| `Models/FBX format/bookcaseOpenLow.fbx` | mesh | yes | 26,186 | `4f004cd8ab779a8417c7e94e349d52fb41226f2ac0cf47843eb3959aa0246e44` | 184 | 0.4 x 0.4 x 0.25 |  |
| `Models/FBX format/bookcaseClosedWide.fbx` | mesh | yes | 47,192 | `0b723a26db4cc39710ab6244ecbb4a6eef3a74c4059d7540e5f119243cebf85a` | 372 | 0.8 x 0.79 x 0.25 |  |
| `Models/FBX format/kitchenCabinet.fbx` | mesh | yes | 24,927 | `dd52037b1eabdf79ad9aa5e124bd7977c6416482cbb50ec2c6f9162f0b7216bb` | 114 | 0.43 x 0.45 x 0.45 |  |
| `Models/FBX format/kitchenCabinetDrawer.fbx` | mesh | yes | 32,928 | `713354e4032410ef05ba1979274e07fd217413bb49f0250b4ae9249ca1c0bb35` | 174 | 0.43 x 0.45 x 0.45 |  |
| `Models/FBX format/kitchenCabinetUpper.fbx` | mesh | yes | 21,803 | `10e78f6006e112530b3cf3aae331c6d7ef9593b4d807635c2daa8c8c2880766b` | 80 | 0.43 x 0.39 x 0.22 |  |
| `Models/FBX format/kitchenBar.fbx` | mesh | yes | 17,595 | `a3f2c36b74c0856ee9e2d2554deb7d1cbf72a6804a139a7f30a2cae61badea39` | 76 | 0.43 x 0.42 x 0.21 |  |
| `Models/FBX format/kitchenSink.fbx` | mesh | yes | 50,873 | `0ec1e912c5c5e361ea3038c7644ff5f67a389dcf3fa249c09143ee8884504665` | 318 | 0.43 x 0.49 x 0.45 |  |
| `Models/FBX format/kitchenStove.fbx` | mesh | yes | 110,692 | `d5f63b683ad9c2f4b849442a5c8b9afec61c66bb7a220f6ff5ee998480f84db9` | 830 | 0.43 x 0.45 x 0.45 |  |
| `Models/FBX format/kitchenFridgeLarge.fbx` | mesh | yes | 72,014 | `711170f8d02b22a57344f9f4a0ce6a6ec5f2f1ddf0846488bcd06d49ac882a79` | 436 | 0.52 x 0.92 x 0.4055 |  |
| `Models/FBX format/loungeSofa.fbx` | mesh | yes | 24,419 | `74dcf38a523390d15e1daee5f936626cee7a6174bb97bea07f6af1baf35d7711` | 128 | 0.98 x 0.46 x 0.41 |  |
| `Models/FBX format/loungeChair.fbx` | mesh | yes | 24,573 | `2aefe16eeb4d5b8905d4e09a32ab9941a2557bf9ea9d23961832043cc9580a1e` | 128 | 0.49 x 0.46 x 0.41 |  |
| `Models/FBX format/bedSingle.fbx` | mesh | yes | 40,417 | `fa8a585d757146fa6db244f627a6900e57b3ae980cda4aab0d6fba0fb0dac6a5` | 214 | 0.571 x 0.375 x 1.125 |  |
| `Models/FBX format/bedDouble.fbx` | mesh | yes | 48,952 | `7a47b53773c5565f0de0494a35395e5cfb57c26512ad62a08398d8b21c6106ec` | 264 | 0.956 x 0.375 x 1.125 |  |
| `Models/FBX format/desk.fbx` | mesh | yes | 34,207 | `eb09dd20820cf755394a27459ae05bceebbda016a0a9e295fe3b89fb7dc06322` | 198 | 0.7345 x 0.3844 x 0.3923 |  |
| `Models/FBX format/chairDesk.fbx` | mesh | yes | 94,274 | `61015377194c58d7371e30f718f9bf04332dfa8295949ad5de49f764d3f1a1ed` | 588 | 0.335 x 0.6076 x 0.3143 |  |
| `Models/FBX format/chair.fbx` | mesh | yes | 25,130 | `e7b7be9a7f4220db05a1bddd0cfa595e1d816e7446545223b3b04f6cdc566ca5` | 170 | 0.2 x 0.47 x 0.2 |  |
| `Models/FBX format/lampRoundFloor.fbx` | mesh | yes | 21,092 | `a73eb31023723d18f0801a629880a6059d7915c78ca37adf68b12013643dcfaf` | 76 | 0.152 x 0.86 x 0.1756 |  |
| `Models/FBX format/lampSquareTable.fbx` | mesh | yes | 18,047 | `b5d6e641603301405c3b8a0fffbc48381731c48cde87351d256f421b32ab75d6` | 60 | 0.12 x 0.29 x 0.12 |  |
| `Models/FBX format/rugRectangle.fbx` | mesh | yes | 13,510 | `b16a3b74ef2c16f38fe9481243c7f390bfa961346f054ed564526e340fca65b6` | 28 | 1.57 x 0.01 x 0.92 |  |
| `Models/FBX format/rugRound.fbx` | mesh | yes | 29,259 | `1d2f0aa29eb544767c9c17e98810e58845689857d34f0a465bff7dbd5892f136` | 188 | 0.92 x 0.01 x 0.92 |  |
| `Models/FBX format/pottedPlant.fbx` | mesh | yes | 23,744 | `61e963d81fbf4e0772b5b8d542a44dbb0c794affa9994b6d5715f425d71fc97d` | 60 | 0.2121 x 0.654 x 0.2415 |  |
| `Models/FBX format/plantSmall1.fbx` | mesh | yes | 25,382 | `db522e243ac7dfa923fb12c0c5fac54b733ef9f577fecb29408798c73a5a1830` | 102 | 0.0947 x 0.14 x 0.0947 |  |
| `Models/FBX format/cardboardBoxClosed.fbx` | mesh | yes | 17,427 | `b3748b9773ff622c7806867b28ef5203f10f55ab52cb50662c77839651c67d3f` | 60 | 0.2125 x 0.281 x 0.2125 |  |
| `Models/FBX format/cardboardBoxOpen.fbx` | mesh | yes | 17,511 | `25c85e9407be8b61b1d25cef414edbaf9590d76737b5068c4ab089d7c02b7b78` | 60 | 0.3719 x 0.281 x 0.2125 |  |
| `Models/FBX format/trashcan.fbx` | mesh | yes | 21,455 | `587adb36a4a29c203e0ad478370c289d758990485c05244c7943e4d5db3ae7f8` | 68 | 0.2077 x 0.4279 x 0.2341 |  |
| `Models/FBX format/coatRackStanding.fbx` | mesh | yes | 33,130 | `eef1956d3db4e2fc6444655b36b0d5dbdc10c1d3929bec6cd2e16ab3d993383b` | 190 | 0.2728 x 0.77 x 0.2728 |  |
| `Models/FBX format/televisionModern.fbx` | mesh | yes | 19,524 | `d26de9d73b6521edd1d8d32e87e308615baf8ec65356a085c09d9b6d60fbc851` | 72 | 0.6848 x 0.4547 x 0.1284 |  |
| `Models/FBX format/cabinetTelevision.fbx` | mesh | yes | 25,175 | `5090072958a4fb4e19550eff37501f2520541dbba1149570b998133e183f91c1` | 154 | 0.8 x 0.31 x 0.25 |  |
| `Models/FBX format/bench.fbx` | mesh | yes | 25,079 | `2c570d3a665509f8f246b7dae42900f07a285b2db86743f0fccce7ad6cdf262f` | 170 | 0.4 x 0.47 x 0.2 |  |
| `License.txt` | licence_statement | no | 614 | `bc0de1a0742cb490f9ed4bae0bd284286ebb27e23149b9917c7d8c0d590b8b29` |  |  |  |

**Not imported:** The archive's other formats (GLB/glTF, OBJ, DAE, STL), unselected models, preview PNGs, Overview.html and the .url shortcuts stay in the archive and are not imported. GLB copies were read (JSON only) to measure triangles and native sizes.

## Attribution

Furniture Kit by Kenney (www.kenney.nl), CC0 1.0. Credit is optional; given as a courtesy.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kenney-furniture-kit/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it.
