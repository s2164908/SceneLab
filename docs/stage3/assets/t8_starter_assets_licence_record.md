# T8 licence hash record: Unity Starter Assets, Third Person 2.0.1

Smoke test T8 (05 §5.5, week W0, backlog S3-B26): "Import Starter Assets 2.0.1 into a staging
project. Pass: compiles; licence text hashed; `Avatar.isHuman`; owned prefab extracted." OD-10 adds
that Starter Assets is confirmed at T8, and OD-11 picks the humanoid source at G1a (Fri 6 Nov).
Package page: [A02](packages/A02-unity-starter-assets-thirdperson.md).

**Decided 2026-10-15 (operator, in the manager session):** the operator imports Starter Assets into
their Unity account and runs T8; the bytes stay outside git and are copied in at build; A02 stays
pending until this record is filled in.

**This is the operator's step.** The procurement lane is an AI agent and does not open, query or
download anything from the Unity Asset Store (its terms ban automated access, §3.3). The lane
prepared this form; every value below is filled in by the operator. Until it is filled in and A02's
admission record is signed, Starter Assets is not admitted.

## What E2 needs from the package (E2, 2026-10-15)

| Item | Needed | Notes |
|---|---|---|
| Armature mesh (FBX) | yes | The humanoid body |
| Its Avatar | yes | `Avatar.isHuman` must be true |
| Clips Idle, Walk, Run | yes | T8 reads the walk speed from the blend-tree thresholds (05 §5.2) |
| Animator Controller "Idle Walk Run Blend" | yes | The walk blend tree |
| Scripts (C#), Input System actions, Cinemachine rigs | **no** | They need `com.unity.inputsystem` and Cinemachine, which the template will not add |
| Playground scene, environment meshes, First Person content | no | |

## Steps

1. Open Unity 6000.3.25f1 under the licence chosen at OD-5, and create a **new scratch project**
   outside the repository, for example `/data/scenelab-assets/staging/t8-starter-assets/` (URP
   template). Never `UnityProject/` (pinned by the pilot's runtime lock) and never `UnityProjectV2/`.
   Hold the worker lock while the editor is open and log the start, as for every Unity launch
   (for example, start the editor or Unity Hub as the command that `flock` runs):

   ```bash
   L="$HOME/.local/state/scenelab"
   echo "$(date -Is) START operator t8-starter-assets" >> $L/worker-usage.log
   ```

2. Package Manager, My Assets: add "Starter Assets: Third Person" (listing 196526; on 2026-10-15
   the plan's research recorded v2.0.1 of 17 Sep 2026, 76.7 MB, free, labelled "Non standard
   EULA"). Download version 2.0.1.
3. Before importing, hash the downloaded package from the Asset Store cache (on Linux under
   `~/.local/share/unity3d/Asset Store-5.x/`):

   ```bash
   find ~/.local/share/unity3d/"Asset Store-5.x" -iname '*starter*assets*' -name '*.unitypackage' -exec sha256sum {} \; -exec stat -c '%s bytes %n' {} \;
   ```

4. Import selectively: in the Import Unity Package dialog, untick the script, Input System and
   Cinemachine folders, so the staging project compiles without those packages ("compiles"
   criterion). Record what was ticked.
5. Find the licence file(s) the package ships (for example a `LICENSE.md`, `License.md` or
   `Third Party Notices.md` under its folder), hash each one, and compare its text with the
   reference copy of UCL v1.4 in [`LICENSES/UCL-1.4_unity-public-page.txt`](LICENSES/UCL-1.4_unity-public-page.txt)
   (taken from Unity's public licence page; sha256 of that LF copy is in the manifest under
   `licences.ucl-1.4-public-page`).

   ```bash
   cd /data/scenelab-assets/staging/t8-starter-assets && find Assets -iname '*licen*' -o -iname '*notice*' | while read -r f; do sha256sum "$f"; head -3 "$f"; done
   ```

6. Check `Avatar.isHuman` on the armature's Avatar, read the Idle, Walk and Run thresholds of
   "Idle Walk Run Blend", and save an owned prefab with the armature, Avatar and controller only.
7. Hash every file E2 will use: the character model, the clips and the controller **with every `.meta`** (the controller
   refers to the clips by GUID and the FBX's `.meta` holds the humanoid import settings). The package's own folder is
   `Assets/Starter Assets/` (with a space; the listing, renamed since the plan, is now "First Person + Third Person |
   Character Controllers"), and the set E2 needs is `Assets/Starter Assets/Runtime/ThirdPersonController/Character/Models`
   and `.../Animations`. Not needed (and left out, so that E2's "most triangles" armature search cannot pick the robot):
   textures, materials, sounds, scripts, the sample environment and `KyleRobot.fbx`. The 19 Oct extraction was a
   dry-run listing of that set, then a copy that hashes every file and makes the result read-only.
8. Log the end line (`END operator t8-starter-assets rc=...`), fill in the record below, and sign
   A02's admission record in the manifest (decision, name, date, and a note).
9. Copy the extracted set (step 7) to `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/`, keeping the
   package's own `Assets/...` layout, no symlinks and no extra files, and make the copy read-only. Write ONE hash record
   `{path relative to that root: sha256}` for every file under it, `.meta` included, **outside** the tree, next to it, at
   `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json` (the runner checks it both ways and stops
   before Unity starts on an extra, a missing or a differing file). The bytes stay outside git (operator decision, 2026-10-15);
   the repository keeps only the hash record ([`a02_extracted_hashes.json`](a02_extracted_hashes.json)) and this record.

## Record (filled in 2026-10-19)

The operator did every Asset Store step and the import; the manager session read the listing page once, read-only, at
the operator's request, and prepared the hashes and the extraction. Everything else below was read from the imported files,
the Editor log and Unity's public licence page.

| Field | Value |
|---|---|
| Date and operator | 2026-10-19, the operator (s2164908) |
| Unity editor and licence (OD-5) | 6000.3.25f1, Personal |
| Listing title, id and version seen | "First Person + Third Person \| Character Controllers" (the package planned here as Starter Assets: Third Person), listing 196526, Unity Technologies, version 2.0.1, released 2026-09-18, 76.7 MB, free |
| Licence label shown on the listing | "Non standard EULA" |
| Licence statement shown in Package Manager or the import dialog | none seen; the listing's Overview says "Licensing: ... Review the full licence for usage and redistribution terms: Unity Companion License" (link to Unity's public page, v1.4, dated 10.29.2024) |
| `.unitypackage` path in the cache | `~/.local/share/unity3d/Asset Store-5.x/Unity Technologies/3D ModelsCharacters/First Person Third Person Character Controllers.unitypackage` |
| `.unitypackage` bytes and sha256 | 80,374,048 bytes; `187ebcabbcbc512504410502b21d2454961df032912e9778e18486361ade6800` |
| Licence file path(s) inside the package | none: the package has 207 entries and no licence, notice or EULA file (only a `TutorialInfo/Readme.asset`) |
| Licence file sha256 (each) | n/a (no file); the public page's normalised body (5,849 characters) hashes to `0e091315e556039e6987c1dd35395a337c331679dbe4955445d11e9f627ff3cb` |
| Same text as UCL v1.4 (`LICENSES/UCL-1.4_unity-public-page.txt`)? | yes: identical after whitespace normalisation (same hash as the reference copy) |
| Folders ticked at import | everything: the package's `Assets/Starter Assets/` folders (Editor, Runtime with Common, InputSystem, Mobile, Settings, SpaceRobotKyle and ThirdPersonController, Sample, TutorialInfo) |
| Compiles without Input System and Cinemachine? | as imported, no: three `CS0234` errors ('Cinemachine' missing) in `StarterAssetsDeployMenu.cs`, because the scripts were imported (the URP template already carries Input System 1.20.0, not Cinemachine). After removing the package's script folders (`Editor`, `Runtime/Common`, `Runtime/InputSystem`, `Runtime/ThirdPersonController/Scripts`, `Unity.StarterAssets.asmdef`) a batch launch compiled with no error (exit code 0, log `t8-compile-check.log`) |
| `Avatar.isHuman` | true: `Armature.fbx.meta` has `animationType: 3` (Humanoid) created from the model, and E2's PlayMode run on real Unity found the Avatar and read `isHuman` true |
| Idle, Walk and Run thresholds (m/s) of "Idle Walk Run Blend" | Speed parameter: `Stand--Idle` 0, `Locomotion--Walk_N` 2.0, `Locomotion--Run_N` 6.0 (a second tree, the landing state, holds `Jump--Jump` 0, `Walk_N_Land` 2, `Run_N_Land` 6) |
| Files extracted for E2, with sha256 | 20 files (`Character/Models/Armature.fbx`, the eight `*.anim.fbx` clips and `StarterAssetsThirdPerson.controller`, each with its `.meta`), 11,271,681 bytes, read-only at `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/`; every hash is in [`a02_extracted_hashes.json`](a02_extracted_hashes.json) |
| Triangle count of the armature mesh; largest texture (px) | 47,884 triangles (E2, real Unity; the manifest cap is 20,000, waived by the operator, DEC-40); largest texture in the package's character folder 2048 x 2048 (not copied: the extracted set holds no textures) |
| Tier 2 storage | Decided 2026-10-15: outside git (`/data/scenelab-assets/`), copied in at build; the repository keeps only hashes and this record |
| Result | T8 pass. The operator admitted A02 on 2026-10-19 with a documented waiver of the triangle cap and chose it as the template humanoid (DEC-40); E2's measurement r_h = 0.4004 m |

## If T8 fails, or the licence is not UCL

The CC0 fallback is qualified in W1 (S3-B26): the lane recommends
[A03 KayKit Adventurers Rogue](packages/A03-kaykit-adventurers.md) over
[A04 Kenney Animated Characters](packages/A04-kenney-animated-characters-protagonists.md), which has
no walk clip. If the licence shown is the standard Asset Store EULA rather than UCL, Starter Assets
is Tier 3 and is excluded (05 §6.1); OD-11 then picks the fallback.

## Open points recorded with the record

- 05 §6.4(a): the Store terms (updated 4 Dec 2024) have no explicit §3.8 carve-out for
  provider-licensed assets, so the Tier 2 status stays uncertain under the plan's conservative
  reading even if the text is UCL. The optional OD-18 question is drafted in
  [`od18_unity_query_draft.md`](od18_unity_query_draft.md).
- UCL v1.4 §1 permits use "in connection with the authoring and/or distribution of applications,
  software, or other content under a valid Unity ... Engine License" and bars use for competitive
  analysis or to develop a competing product. The lane reads a research benchmark of scene-building
  agents as neither; the OD-18 query asks.
