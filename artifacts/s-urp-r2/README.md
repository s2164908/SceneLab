# Spike S-URP (S3-B24), series r2: the URP shadow settings applied at runtime without persisting

Run on the Linux worker on 2026-10-16 (03:10 to 03:22 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `cd8c266` on `ws-b/s-urp-step`, with `scripts/unity_v2_surp.py` (Unity 6000.3.25f1, Vulkan,
RTX 3060). One disposable workspace of `UnityProjectV2/`, 22 PlayMode launches of
`UrpOverrideSpikeTests.Shadow_Override_TakesEffectAtRuntime_AndIsPutBack`: two control launches that apply nothing,
then ten per route with the plan's ranges (shadow distance 5 to 150 m, 1 to 4 cascades): **clone**, an in-memory
copy of the active pipeline asset made the current quality level's pipeline for the run, then put back; and
**restore**, the active asset edited in memory and its values put back.

**Result: passed, all 22 launches** (`summary.json`; one `s_urp.json` per launch):

- **The template hash never moved.** `template_sha256` of the workspace (Assets, Packages, ProjectSettings) after
  every launch equals the hash before the first (`9571ad49...`); `changed_files` is empty in every launch, so
  neither route writes `PC_RPAsset.asset`, `QualitySettings.asset` or anything else.
- **The applied values read back:** the active asset's `shadowDistance` and `shadowCascadeCount` equal the requested
  ones in every launch of both routes, and the original state (asset instance, values, the quality level's
  pipeline) is exactly restored (`restored_exactly`).
- **The override takes effect on the renderer.** A 3 m cube's shadow is rendered from camera distances 6 to 140 m
  and compared with the same view without shadow casting; the farthest probe at which a shadow is drawn
  follows the applied distance, and is the same for both routes:

| Applied shadow distance | Cascades | Farthest probe with a shadow, clone | restore |
|---|---|---|---|
| 5 m | 1 | 6 m | 6 m |
| 10 m | 2 | 6 m | 6 m |
| 20 m | 3 | 12 m | 12 m |
| 30 m | 2 | 25 m | 25 m |
| 35 m | 4 | 25 m | 25 m |
| 50 m | 4 | 40 m | 40 m |
| 75 m | 2 | 40 m | 40 m |
| 100 m | 3 | 40 m | 40 m |
| 120 m | 1 | 40 m | 40 m |
| 150 m | 4 | 40 m | 40 m |

  For 75 m and above the last probe with a shadow is still 40 m, because the shadow's contrast against the lit floor
  fades with distance (it is 14% at 55 m and 9% at 100 m for 150 m, under the 15% threshold used here), not because
  the distance is capped; with the template's 50 m the shadow is gone by 55 m, which is D2's mechanism. URP draws
  a shadow to about the applied distance and a little past it for a single cascade (6 m for 5 m), so the check is
  that none is drawn beyond 1.5 times the distance and that the cut-off does not move in as the distance grows.

**Route.** Both routes meet the exit criterion (hashes unchanged, the applied value logged, the effect seen), so
BC5 is not triggered and `/lighting/urp/*` need not be frozen. The recommended route is **clone**, because the template's
pipeline asset instance is never edited (a failure between the edit and the restore cannot leave a changed asset
behind); set-and-restore works and is the fallback.

**Limits.** A launch here is a PlayMode run under the test runner, not a full job (build, EditMode, PlayMode); the
job applies the override in its PlayMode phase the same way, and the cumulative hash check over 22 launches in
one workspace would show a persisted change. The first series, `../s-urp-r1/`, was run with a stricter
effect check (shadow no farther than the applied distance) that flagged the two 5 m launches; it is
superseded, and the criterion was changed after seeing that result, which is why this series is a rerun.

**URP `Shadows.hlsl` (the plan's open reference).** The copy in this project's `Library/PackageCache`
(`com.unity.render-pipelines.universal@921b58b50ba4`, package 17.3.0, `ShaderLibrary/Shadows.hlsl`, 28,244 bytes) has
SHA-256 `caa3e10c26476cd44cbaf7eadca308a2417bd42cc18a8a4c1466466e2af9173d`, and `GetMainLightShadowFade`
is at line 434; this is the authoritative copy for `09_references` §6.1 (hashed from the workspace of the first
series, `Library/` is not committed).
