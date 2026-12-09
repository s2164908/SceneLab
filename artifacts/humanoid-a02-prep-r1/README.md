# A02 preparation (S3-B26, T9): the radius measurement takes an asset switch, and the Tier 2 bytes are staged from outside git (a dry run on a STAND-IN, r1)

Run on the Linux worker on 2026-10-19 (01:07 to 02:35 local time, under the worker lock) by the E2 lane, an AI agent session. The code is commit `1b854f6` on `ws-a/a02-measure` (main `2863e66` plus this work), run by
`scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter <A02TurnTests|A03TurnTests>` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU).
**This is not a measurement of A02.** Unity Starter Assets is the operator's step (T8, DEC-39: by Fri 30 Oct, in a scratch project outside the repository) and its bytes stay outside git; this run
checks that the measurement and the staging work before the files exist, on a stand-in.

**The stand-in package** (outside the repository, rebuilt from the repository's A03 files): A03's `Rogue.fbx` renamed `Armature_Mesh.fbx` **without its `.meta`** (so Unity imports it as Generic), the texture, and an editor script that makes an
"Idle Walk Run Blend" controller with a blend tree on a `Speed` parameter (Idle 0, Walking_A 2.0, Running_A 6.0). It was staged with `--stage <dir>=Assets/SceneLabV2/Catalogue/A02 --stage-hashes <record>`.

| | `standin-dry-r2/` (A02TurnTests on the STAND-IN, A03's mesh and clip) | `a03-regress-r1/` (A03TurnTests after the refactor) |
|---|---|---|
| Result | passed | passed |
| Staging | 3 files, 19.5 MB, hash record checked both ways, tree hash `28e20688...` | none |
| Armature found | `Armature_Mesh.fbx`, 4,263 skinned triangles | `Rogue.fbx` |
| Avatar | found, `isHuman` true; **the test made the Generic FBX Humanoid** (`importer_made_humanoid_by_the_test`: a real package's `.meta` should make that unnecessary) | the committed import |
| Blend tree | parameter `Speed`: Idle 0, Walking_A 2.0, Running_A 6.0, so walk clip `Walking_A`, **drive speed 2.0 m/s** | 1.2 m/s (the A03 setting) |
| Routes | straight, 45 and 90 degrees: all arrived, the clip played (reach 0.517 to 0.544 m) | the same, for Walking_A, B and C |
| r_h (envelope + 0.05 m) | 0.594 m | **equal to `../humanoid-a03-turns-r4/` in all nine runs (worst difference 0.0 m)**: 0.594, 0.566, 0.579 m |

The stand-in's 0.594 m is A03's `Walking_A` number because the stand-in is A03's mesh and clip; it says nothing about A02. The dry run found one bug before it passed (a first pass failed: reading `mesh.triangles` of a model in PlayMode logs an error because the mesh is not readable; the test now counts index counts), and the stand-in's
first controller got automatic blend thresholds (0, 0.5, 1.0), which the test read correctly; the stand-in script then set them explicitly. Those first-pass files are not kept.

**The real run** (when the operator's files are in `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/`, with every `.meta`, and a hash record `{path relative to that root: sha256}` outside it):

```bash
DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests \
    --stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 \
    --stage-hashes /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json --out var/unity-v2/a02-turns-001
```

It writes `a02_turns.json` (r_h per clip for straight, 45 and 90 degree routes at the template height, with the model, the clip names, the blend-tree thresholds, the walk speed and what the test had to configure) and `summary.json` (with the staged file count, bytes and tree hash).
A merged-head rerun of both tests (after main's catalogue bake joined this branch) is queued behind the pilot; its result goes on the PR.

Files: `standin-dry-r2/{summary.json,standin_turns.json}` (the test's `a02_turns.json`, renamed after the run so that nobody reads it as an A02 result, with two keys added by hand at the top that say so; the measured content is unchanged), `a03-regress-r1/{summary.json,a03_turns.json}`.
