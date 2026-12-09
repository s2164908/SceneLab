# A04 Kenney Animated Characters Protagonists 1.1 (plan-named CC0 fallback)

Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`; edit the manifest, not this page.

**Status: rejected.** Prepared by s3-procure, the stage 3 procurement lane (WS-F), an AI agent session on 2026-10-15. Nothing counts as admitted until the operator signs the block at the end (DEC-35).

- **Recommendation:** do not admit unless A02 and A03 are both rejected
- **Priority:** 3
- **Kind:** humanoid

## Source

| Field | Value |
|---|---|
| kind | kenney |
| page_url | https://kenney.nl/assets/animated-characters-protagonists |
| version | 1.1 |
| download_url | https://kenney.nl/media/pages/assets/animated-characters-protagonists/608191acc4-1774773108/kenney_animated-characters-protagonists.zip |
| retrieved_at | 2026-10-15 |
| retrieved_by | s3-procure (AI agent lane) |
| archive | `kenney_animated-characters-protagonists.zip` |
| archive bytes | 581,441 |
| archive sha256 | `ec3787de70fa2200256848d74201b10f6b6c3126594e9857bf989753312c2b84` |
| archive file count | 16 |
| local copy | `/data/scenelab-assets/incoming/kenney-animated-characters-protagonists/extracted/` |

## Licence

| Field | Value |
|---|---|
| SPDX | CC0-1.0 |
| tier | 1 |
| statement | [LICENSES/kenney-animated-characters-protagonists_License.txt](../LICENSES/kenney-animated-characters-protagonists_License.txt) from https://kenney.nl/assets/animated-characters-protagonists, retrieved 2026-10-15 |
| statement sha256 (as fetched) | `68280323c6dca1f532c71fb248a6f344abed39a574278a2edfa27801aea3d0cd` |
| statement sha256 (repository copy, LF) | `336ffb1ae74c21ecb37a800a72a3dba2723ac6bae169463ee1b75b253c8919e7` |
| legal text | [LICENSES/CC0-1.0_legalcode.txt](../LICENSES/CC0-1.0_legalcode.txt) from https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt, retrieved 2026-10-15 |
| legal text sha256 (as fetched) | `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499` |
| redistribution | source_ok |
| AI-input restriction | False |
| attribution required | False |

## Use

- `both`: second CC0 humanoid fallback
- Needs filled: N02 ([needs](../needs.md))

## Gates

FBX only (no GLB to measure): triangle count to read at import; skins are small PNGs.

## Facts read from the files

- Rig bone names (read from the binary FBX strings): Root, Hips, Spine, Neck, Head, Left/RightShoulder, Arm, ForeArm, Hand, fingers, UpLeg, Leg, Foot, plus IK and control bones. Looks humanoid-mappable.
- Clips: idle, run and jump only. There is NO walk clip, which T9 and 05 §5.2 need (walk speed is the clip's natural speed).
- Survivors 1.x and Retro 1.x use the same model and the same three clips; their archives were downloaded to /data/scenelab-assets/considered/ and are not packaged.

## Import notes for E2

- A walk would have to be a slowed run clip (a visible artefact) or a retargeted clip from another CC0 source.

## Alternatives

- A03 KayKit Adventurers Rogue

## Files

9 files listed; 8 to import (2,079,309 bytes).

| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |
|---|---|---|---|---|---|---|---|
| `License.txt` | licence_statement | no | 699 | `68280323c6dca1f532c71fb248a6f344abed39a574278a2edfa27801aea3d0cd` |  |  |  |
| `Model/characterMedium.fbx` | mesh | yes | 167,212 | `18835fef534eede635b081ee7fe647d01a885550a591d2e6bf071010906167d8` |  |  |  |
| `Animations/idle.fbx` | animation | yes | 608,188 | `c8a24e0294376ee5a195c56752a13310e1c0b5f8588a4db50e094120e3e4cc74` |  |  |  |
| `Animations/run.fbx` | animation | yes | 572,732 | `e635461fc8dace85ec67a7f7941e949a7c3f108b51ae4d2da1557e6e01749df8` |  |  |  |
| `Animations/jump.fbx` | animation | yes | 562,796 | `b88429077a7a1af5d3f55f43cfd8ce0f7441b4f6f7bb15a8070d7ed15d275f74` |  |  |  |
| `Skins/criminalMaleA.png` | texture | yes | 35,033 | `e2f66e682c95253fbb45206ab44bdb4fe61b03af3481abbd0e4344a6958a0530` |  |  | 1024x1024 |
| `Skins/cyborgFemaleA.png` | texture | yes | 51,570 | `321b7ba2d81b8b6380d0b0320ebf1117341bfd61ad73711dd8bf9094c26e14d6` |  |  | 1024x1024 |
| `Skins/skaterFemaleA.png` | texture | yes | 40,073 | `de575f5075a8991907a4807fea3ef291b8e57778c6c4f4ada990abe7582026df` |  |  | 1024x1024 |
| `Skins/skaterMaleA.png` | texture | yes | 41,705 | `cabeed9d1be58037cc1cf3e29fdb42a0cb6af15bebeed877c41a758a932d14f8` |  |  | 1024x1024 |

**Not imported:** Preview.png, Skins/Source (SVG), the .url shortcuts.

## Attribution

Animated Characters Protagonists by Kenney (www.kenney.nl), CC0 1.0. Credit is optional.

## Open licence questions

None.

## Operator admission

Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, your name, the date, and a note), set `status` to the same word, re-run `render` and the audit, and commit. An admitted asset's files are then copied read-only to `/data/scenelab-assets/admitted/kenney-animated-characters-protagonists/` for E2.

- Decision: rejected
- Operator: operator (s2164908)
- Date: 2026-10-15
- Note: Decided in the manager session ("Stage 3 implementation setup") and relayed to the procurement lane, which recorded it. Not admitted: no walk clip; KayKit (A03) is the CC0 fallback (OD-11).
