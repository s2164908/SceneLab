# A02 Unity Starter Assets: Third Person 2.0.1 (humanoid armature, Avatar, clips, Animator Controller)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: admitted.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** admitted 2026-10-19 (DEC-40); the template humanoid for the apartment and yard families; A03 stays the qualified CC0 fallback
- **Priority:** 1 (T8 in W0)
- **Kind:** humanoid

## Source

| Field | Value |
|---|---|
| kind | operator_only |
| page_url | https://assetstore.unity.com/packages/3d/characters/first-person-third-person-character-controllers-196526 |
| store_reference | Unity Asset Store listing 196526, now titled "First Person + Third Person \| Character Controllers" (Unity Technologies), version 2.0.1 released 2026-09-18, free, 76.7 MB, licence label "Non standard EULA"; its Overview names the Unity Companion License v1.4 as the licence |
| version | 2.0.1 |
| retrieved_at | 2026-10-19 |
| retrieved_by | operator (s2164908), T8 import into a scratch project; an AI agent read the listing page once (read-only) at the operator's request and added or downloaded nothing |

## Licence

| Field | Value |
|---|---|
| SPDX | LicenseRef-Unity-Companion-License-1.4 |
| tier | 2 |
| legal text | [LICENSES/UCL-1.4_unity-public-page.txt](../LICENSES/UCL-1.4_unity-public-page.txt) from https://unity.com/legal/licenses/unity-companion-license, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `32bfa0bc0b5d22d5455622d969cf9e34846f693c0baf9ecc1cad87f89db94965` |
| redistribution | unity_bundle_only |
| AI-input restriction | unresolved (OD-18; 05 §6.4(a)) |
| attribution required | True |

## Use

- `apartment_v1`: kinematic humanoid avatar
- `street_yard_v1`: kinematic humanoid avatar and the scripted pedestrian's mesh and walk clip
- Needs filled: N02, N04 ([needs](../needs.md))

## Gates

Measured 2026-10-19: armature 47,884 triangles (cap 20,000: waived by the operator, DEC-40); the extracted set holds no textures (the package's largest are 2048 px, not copied); Avatar.isHuman true; clips Idle, Walk_N (2.0 m/s from the locomotion blend tree) and Run_N (6.0 m/s); r_h 0.4004 m at the template height (E2, real Unity).

## Facts read from the files

- Package in the Asset Store cache: First Person Third Person Character Controllers.unitypackage, 80,374,048 bytes, sha256 187ebcabbcbc512504410502b21d2454961df032912e9778e18486361ade6800 (207 entries; it ships no licence file).
- The licence the listing points to is the Unity Companion License v1.4; the public page's text hashes identically to our reference copy (normalised body sha256 0e091315e556039e6987c1dd35395a337c331679dbe4955445d11e9f627ff3cb).
- Extracted set for E2: 20 files (Character/Models and Character/Animations, every .meta included), 11,271,681 bytes, read-only at /data/scenelab-assets/admitted/unity-starter-assets-thirdperson/, hash record a02_extracted_hashes.json (sha256 of the copy kept next to the bytes: 1dc8d532b7d6ce970903dc2ad9bed840f9185a7f757b7526157dc6c97a0afbb5).
- Armature.fbx imports as Humanoid (animationType 3, avatar created from this model); the controller StarterAssetsThirdPerson holds the locomotion blend tree on Speed (Stand--Idle 0, Locomotion--Walk_N 2.0, Locomotion--Run_N 6.0) and a landing tree (Jump--Jump 0, Walk_N_Land 2, Run_N_Land 6).

## Import notes for E2

- E2 uses only the character model (Armature.fbx with its humanoid Avatar), the clips Idle, Walk_N and Run_N and the controller's 'Idle Walk Run Blend' locomotion tree; no scripts, textures, materials, sounds or sample environment.
- Tier 2 storage (operator, 2026-10-15): bytes outside git under /data/scenelab-assets/admitted/unity-starter-assets-thirdperson/, copied into the workspace at build with a hash check; never committed. The repository keeps the hash record (a02_extracted_hashes.json) and the T8 licence record.
- The T8 licence hash record is t8_starter_assets_licence_record.md (filled in 2026-10-19).

## Alternatives

- A03 KayKit Adventurers Rogue (CC0, recommended fallback)
- A04 Kenney Animated Characters Protagonists (CC0, no walk clip)

## Files

9 files listed; 9 to import (10,966,640 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Jump--InAir.anim.fbx` | animation | yes | 920,880 | `99806ec74b51f36a591dabbfea7d2cc10b1d9a233c3bc2088b0764f96cbc5ade` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Jump--Jump.anim.fbx` | animation | yes | 783,936 | `78fa361c2443838db77abab4776e37dd4417ad80ce10fd504b261a57db54cb17` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Locomotion--Run_N.anim.fbx` | animation | yes | 605,520 | `ab015b180e89496180a3e81a75160c9fe2b27095e6590d1f0125fcfa85bd787c` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Locomotion--Run_N_Land.anim.fbx` | animation | yes | 605,552 | `c6eb01346c8898a0256cfc27df52bba82c3b49703d19b23c2859e3e2285dcd60` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Locomotion--Run_S.anim.fbx` | animation | yes | 600,032 | `36bf882d36113820169653cfe90835664afdf3b6c5829226f9a46c3137dc85bf` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Locomotion--Walk_N.anim.fbx` | animation | yes | 652,672 | `d5d9574fb98cc9d44e654d47ea6af766c3955e4c477d289644f25dbfb52cda92` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Locomotion--Walk_N_Land.anim.fbx` | animation | yes | 652,800 | `5bf601e30e89e7601e1735a3c2ca165f370d90457e3b22ebfa366dc84ecffda5` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Animations/Stand--Idle.anim.fbx` | animation | yes | 1,123,312 | `22338f453bfd818ee35b6b4cf463c16f2257a7b61d4911ef9fffdbe342e36c6d` |  |  |  |
| `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Models/Armature.fbx` | mesh | yes | 5,021,936 | `855e05c72da761ccd2bfb2ec8e77599677d327d627ee51c0bf6a818ce958b7f1` | 47884 |  |  |

**Waiver for `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Models/Armature.fbx`:** Operator waiver, 2026-10-19 (DEC-40): the 20,000-triangle cap is waived for this one kinematic avatar (47,884 triangles measured by E2 on real Unity); the radius, clips and controller are what the benchmark uses.

**Not imported:** All scripts (C#), the Input System actions, Cinemachine rigs, textures, materials, sounds, the sample environment, KyleRobot and the First Person content.

## Attribution

Starter Assets (First Person + Third Person | Character Controllers, version 2.0.1) by Unity Technologies, used under the Unity Companion License v1.4 (the package ships no licence file; the Asset Store listing names the licence and its public text is recorded in this folder).

## Open licence questions

- 05 §6.4(a): the Store terms (4 Dec 2024) have no explicit §3.8 carve-out for Provider-licensed (UCL) assets, so Tier 2 status is uncertain under the plan's conservative reading. OD-18 query drafted (od18_unity_query_draft.md).
- UCL v1.4 §1 bars use "for competitive analysis or to develop a competing product or service"; the lane reads a research benchmark of agents as neither, but records it for the operator.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/` for E2.

- Decision: admitted
- Operator: operator (s2164908)
- Date: 2026-10-19
- Note: Decided in the manager session on 2026-10-19 (DEC-40) after T8 passed: licence UCL v1.4 (text identical to the reference copy), Humanoid Avatar, compiles after removing the package scripts, extracted set verified by hash; E2's measurement r_h 0.4004 m. The operator waived the 20,000-triangle cap for the armature (47,884). Tier 2: the bytes stay outside git under /data/scenelab-assets/admitted/unity-starter-assets-thirdperson/, copied into the workspace at build with a hash check; the repository keeps only hashes and the T8 record. Open point, unchanged: the Store terms' provider-licence uncertainty (05 section 6.4(a), OD-18).
