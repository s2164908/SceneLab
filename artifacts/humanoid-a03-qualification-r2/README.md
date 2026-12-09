# S3-B26: qualification of the CC0 humanoid fallback A03 (KayKit Adventurers 1.0 Rogue), run r2

Run on the Linux worker on 2026-10-15 (23:05 to 23:06 local time, under the worker lock) by the E2 lane, an AI
agent session, from commit `4253581` on `ws-a/humanoid`: `scripts/unity_v2_method.py` with the editor method
`SceneLab.V2.Editor.Catalogue.HumanoidCatalogueImport.QualifyFromCommandLine` (Unity 6000.3.25f1, Vulkan,
RTX 3060). The model and its texture are the admitted bytes of asset A03 (CC0; `docs/stage3/assets/packages/
A03-kaykit-adventurers.md`), imported into `UnityProjectV2/Assets/SceneLabV2/Catalogue/A03/` in `7f1c76b`
with the import settings written by Unity from `HumanoidCatalogueImport.Configure` (the first run, r1, on
`24dd3ea`, did both and collected the `.meta` files; r2 only re-qualifies, which is why its `summary.json`
reports `"collected": []`: there was nothing new to copy back).

**Result: qualified** (`cc0_fallback_qualification.json`, `"qualified": true`):

- `Avatar.isHuman` and `isValid`; 12 limb and hand capsules bind to its bones (`bound_capsules`).
- Clips: `Walking_A`, `Walking_B`, `Walking_C` (in place, looping, 1.07 s), `Idle`, `Running_A/B`, `T-Pose`
  and 69 more; six props (`Knife`, `Knife_Offhand`, the crossbows, `Throwable`, `Rogue_Cape`) are hidden.
  `walk_clip_average_speed_m_s` is 0 because the clip is played in place: the driver supplies the motion.
- The figure is 2.37 m tall at import scale, so it is scaled by 0.759 to the template's 1.8 m (4,263 visible
  triangles).
- **The envelope is wider than the placeholder's.** Sampled on `Walking_A` (straight walking only; T9
  measures turns), the lateral hand and forearm reach is 0.681 m at import scale, 0.517 m at the template
  height, so `r_h` = envelope + 0.05 m = 0.567 m, above the placeholder's 0.45 m and above the plan's
  0.35 to 0.45 m estimate (05 section 5.2). With the door rule this gives a 1.23 m door; above 0.50 m the
  plan says to widen doors and rebuild the reference layouts before G1c. This is a first measurement on one
  clip; G1b fixes `r_h` after T9, and the Starter Assets avatar (A02, the operator's T8) may differ.
