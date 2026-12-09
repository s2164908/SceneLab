# A03 KayKit Character Pack: Adventurers 1.0, Rogue (CC0 humanoid fallback)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admit as the CC0 fallback (qualify in W1)
- **Priority:** 1 (fallback qualified in W1, alongside T8)
- **Kind:** humanoid

## Source

| Field | Value |
|---|---|
| kind | github |
| page_url | https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0 |
| repository | KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0 |
| branch | main |
| version | 1.0 |
| commit | 672074b73ba276876a19e8816ecdc5241817ab47 |
| download_url | https://raw.githubusercontent.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/672074b73ba276876a19e8816ecdc5241817ab47/<path> |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| local copy | `/data/scenelab-assets/incoming/kaykit-adventurers/files/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kaykit-adventurers_LICENSE.txt](../LICENSES/kaykit-adventurers_LICENSE.txt) from https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/LICENSE.txt, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `ae322141814056dda0deea7540d74c41d87aee1da319977cd1bd84ee5a923629` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `apartment_v1`: kinematic humanoid avatar if OD-11 picks the CC0 fallback
- `street_yard_v1`: avatar and pedestrian mesh if OD-11 picks the CC0 fallback
- Needs filled: N02, N04 ([needs](../needs.md))

## Gates

6,377 triangles for the whole GLB including accessory meshes (under 20k); one 1024 x 1024 texture; data only. Native height to check at import (glTF metres).

## Facts read from the files

- Skeleton (41 joints): root, hips, spine, chest, head, upperarm/lowerarm/wrist/hand(.l/.r), upperleg/lowerleg/foot/toes(.l/.r), plus IK and roll control bones. Humanoid mapping looks possible; Avatar.isHuman is unverified (W1).
- 75 clips include Idle (1.07 s), Walking_A, Walking_B (1.07 s each), Walking_C, Running_A (0.8 s), Running_B and T-Pose.
- The Rogue GLB carries accessory meshes that must be hidden or stripped: Knife, Knife_Offhand, 1H_Crossbow, 2H_Crossbow, Throwable and Rogue_Cape (the cape would widen the swept envelope).

## Import notes for E2

- Import Rogue.fbx (E2: FBX first). The GLB copy is kept only as the measured reference.
- Departure from 05 §5.2, which names "a CC0 Kenney rigged character": the current Kenney humanoid-rigged packs ship no walk clip (see A04), so the lane recommends KayKit for the fallback.

## Alternatives

- A04 Kenney Animated Characters Protagonists

## Files

8 files listed; 2 to import (19,545,834 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `LICENSE.txt` | licence_statement | no | 891 | `ae322141814056dda0deea7540d74c41d87aee1da319977cd1bd84ee5a923629` |  |  |  |
| `addons/kaykit_character_pack_adventures/Characters/fbx/Rogue.fbx` | mesh | yes | 19,529,164 | `93a9ee0a67ae69b2d815050234acad2004c3b8af7d294b916e52609c8195eb71` |  |  |  |
| `addons/kaykit_character_pack_adventures/Characters/fbx/rogue_texture.png` | texture | yes | 16,670 | `a4032e877c3b91939f5cdbb630349c1998fdbc3211bbd587c111125500fe4cc5` |  |  | 1024x1024 |
| `addons/kaykit_character_pack_adventures/Characters/gltf/Rogue.glb` | measurement_only | no | 3,616,284 | `e825437cd4d2ee9c1960b517a74a69101e33eb409ae7fa8cedc7134a998fbb7d` | 6377 |  |  |
| `addons/kaykit_character_pack_adventures/Characters/gltf/rogue_texture.png` | measurement_only | no | 16,670 | `a4032e877c3b91939f5cdbb630349c1998fdbc3211bbd587c111125500fe4cc5` |  |  | 1024x1024 |
| `addons/kaykit_character_pack_adventures/LICENSE.txt` | licence_statement | no | 891 | `ae322141814056dda0deea7540d74c41d87aee1da319977cd1bd84ee5a923629` |  |  |  |
| `README.md` | provenance | no | 2,535 | `ad13df6a5b31102f870d3165db796a641b8c1d93599547a84bb4575c8536c7f8` |  |  |  |
| `addons/kaykit_character_pack_adventures/Samples/rogue.png` | preview | no | 568,255 | `23f93b3daab995d7997ced62f817c620c69ad6eba2169cbde0ca39b49c7d6818` |  |  |  |

**Not imported:** README.md and Samples/rogue.png (provenance only); the other characters, weapons and accessories in the repository.

## Attribution

KayKit Character Pack: Adventurers 1.0 by Kay Lousberg (www.kaylousberg.com), CC0 1.0. Credit is optional; given as a courtesy.

## Open licence questions

- Stylised fantasy character: acceptable as "a kinematic humanoid avatar standing in for a humanoid robot"? (operator)

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kaykit-adventurers/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it. OD-11: KayKit Adventurers Rogue is the CC0 humanoid fallback, accepting the departure from 05 §5.2 ("a CC0 Kenney rigged character").
