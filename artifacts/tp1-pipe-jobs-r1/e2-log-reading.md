<!-- Written by the E2 lane (an AI agent) on 2026-10-16 and committed unchanged by the ops lane with the TP1 evidence. The scripts it names (tp1_unplaced.py, tp1_imports.py, tp1_gaps.py) and tp1_unplaced.json are in the shared notes folder, not in git. -->

# S3-B03, E2's half: what the TP1 editor logs leave unplaced, and what a warm Library does not remove

Written 2026-10-16 by the E2 lane (an AI agent). Input: the ten measured jobs of `s3-ops-tp1-r1` (`/data/scenelab-evidence/tp1-pipe-r1`, read only)
and the ops lane's labels (`src/scenelab/ops/tp1.py` at `6425cf5` on `ws-e/tp1-probe`, applied unchanged; the per-job `timing.json` gives each launch's spawn
time). Scripts, in this folder: `tp1_unplaced.py` (every unplaced instant with the log lines on both sides; needs the ops checkout), `tp1_imports.py`
(what the import is made of), `tp1_gaps.py` (all gaps between consecutive log lines, labels aside). Output of the first: `tp1_unplaced.json` (70 gaps a job, 10 jobs).
Nothing here needed the GPU or the lock.

## 1. The 6.3 s a job that no label places (5.3% of the production wall) is 20 small, repeatable editor transitions, none of them outside the editor

It reproduces the ops memo's 6.28 s (build 1.67, EditMode 2.10, PlayMode 2.51). Every job has the same ones, in the same places, so it is not noise:

| Transition (log line before, log line after) | Seconds a job | Gaps a job |
|---|---|---|
| `Application.AssetDatabase Initial Refresh End` to the next `Asset Pipeline Refresh ... RefreshV2(ForceSynchronousImport)`, or in the build launch to the first `Start importing Assets/SceneLab/Prefabs` (the editor starts the command-line request, the test runner or the build method) | **2.16** (0.86 in EditMode, 0.86 in PlayMode, 0.44 in build) | 2.7 |
| start-up: from the Vulkan and subsystem set-up lines to `Begin MonoManager ReloadAssembly` / `Registering precompiled unity dll's` | 1.43 | 3.0 |
| `Saving results to` (the test results file) to the first teardown line (EditMode) or to `Refreshing native plugins` (PlayMode: leaving play mode) | 0.99 (0.49 and 0.50) | 2.0 |
| the last `Asset Pipeline Refresh ... StopAssetImportingV2` to `[Physics::Module] Cleanup current backend` (the save and the exit) | 0.91 (build 0.65) | 2.0 |
| the rest (a refresh to the test run's start, between two refreshes, `ProjectSettings` re-import) | 0.78 | 8.3 |

By size, 4.1 gaps a job of 0.5 s or more make 3.15 s and 6.2 gaps of 0.2 to 0.5 s make 2.66 s; the 5 gaps under 0.05 s are 0.14 s. The largest single gap
in any job is 1.1 s. **Nothing is waiting outside the editor, and nothing is a stall:** the 94.7% fine reading is limited by what the editor's own markers
do not bracket, which is the editor's fixed overhead per launch (about 2.1 s a launch: 0.7 s after the initial refresh, 0.5 s start-up, 0.3 to 0.5 s each side
of the test run). It is 3 launches' worth, so **it scales with the number of launches, not with the scene**: a job that used one launch would carry a third of it.

## 2. The build launch's import is not mostly asset import, and a warm Library still re-imports the same 68 package assets in every launch

From the editor's own `Start importing ... in N seconds` lines, per job (means over 10 jobs):

| Launch | `InitialRefreshV2` (the refresh the log reports) | Sum of the per-asset import times | Assets imported |
|---|---|---|---|
| build (empty Library) | 40.7 s | **14.0 s** | 3,812 |
| EditMode (Library from the build launch) | 6.6 s | 3.6 s | 68 |
| PlayMode | 6.4 s | 3.6 s | 70 |

(a) In the build launch **the per-asset import times account for only 14.0 of the 40.7 s of the initial refresh**; the other 26.7 s is the asset pipeline's
own work around 3,812 assets (the log does not itemise it, so I do not say what it is made of). The per-asset times are 5.9 s `ScriptedImporter` (270 assets: the
`.shadergraph` and URP assets), 3.7 s `TextureImporter` (1,119), 2.1 s `ShaderImporter` (98), 0.6 s `DefaultImporter` (1,314 assets); by package
`com.unity.render-pipelines.universal` 4.9 s, `com.unity.shadergraph` 4.4 s, `render-pipelines.core` 1.8 s, `collab-proxy` 1.1 s. The project's own `Assets/` is
4 assets and 0.04 s.
(b) **Every later launch re-imports the same 68 assets, 3.5 s each time, with a full Library in place**: 19 URP and 12 Shader Graph `ScriptedImporter`
assets (`BuiltIn Lit Basic.shadergraph` 0.44 s, `SpeedTree8_PBRLit.shadergraph` 0.30 s, the Arnold material, the cross-pipeline templates) and 21 `NativeFormatImporter`
URP assets, in `Packages/`. They are in the EditMode and PlayMode logs of all ten jobs and the set is the same in each. So a Library snapshot (S3-B32's R2) can remove
the build launch's empty-Library refresh and the package resolve (the 9.45 s in the build launch is a single unlogged `Done resolving packages` interval; the
resolve is 0.2 s in the later launches, which see a populated `PackageCache`), but **not 3.5 s a launch of re-import**, about 10 s of a 117 s job if three
launches remain, and each launch's refresh still costs about 6.5 s.
This is a reading of logs, not a test: whether those assets stay dirty after a snapshot, or whether a different Editor setting keeps them clean, is R2's to measure.
The v2 template (`UnityProjectV2`, URP 17.3.0) uses the same packages, so the same set is expected; I have not read its launches this way because they ran without
`-timestamps`.

## 3. What this implies for S3-B32

- What a launch costs before and after its tests is a fixed price paid three times: about 2.1 s of unplaced transitions (section 1), the placed start-up (0.7 s) and
  shutdown (2.9 s on average, 4.1 s after PlayMode), and a 6.5 s initial refresh that includes the 3.5 s of re-import above. That is about 12 s a launch, against 12.7 s of tests in the
  whole job. Merging EditMode and PlayMode into one launch (R5) would therefore save about one such price, 12 s; I would measure it with these readings in hand
  rather than assume it.
- If a Library snapshot made the build launch look like the later ones (a 6.5 s refresh and a 0.2 s package resolve instead of 40.7 s and 9.5 s), the saving
  read off the logs is about 43 s a job, about 33 s net of the 10 s cold copy of E2's snapshot check (`artifacts/tp1-snapshot-check-r2/`): an upper bound, because
  script compilation (7.7 s) and the domain reloads are not changed by the snapshot, and a per-job copy of 1.75 GB also competes with the pilot for the disk.
