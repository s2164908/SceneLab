# Spike S-PROBE, first run (S3-B30 W0 half), 2026-10-15

Run on the Linux worker (20:48 to 20:50 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `e9ce4dd` on `ws-b/s-probe`, using `scripts/unity_v2_method.py` (Unity 6000.3.25f1,
Vulkan, RTX 3060). `ProbeRendererSetup` generated the probe renderer in a workspace copy; the files it wrote
are committed in `UnityProjectV2/Assets/SceneLabV2/Probe/` and `Assets/Settings/PC_RPAsset.asset`.
`SProbeSpike` then rendered the ShadowProbe for two box casters, from three camera rigs at a ladder of
distances (`s_probe.json`).

**Question 1, answered: yes.** Shadow casters still render into the main light's shadow map when the probe
renderer's opaque and transparent filters are Nothing (`casters_render_under_empty_filter: true`). Shadowed
support pixels appear at every near distance, and the probe image `probe_stream_b_doorway_2m.png` (R' =
lerp(R, 1, G)) shows the box's soft shadow on the floor. Past the template's 50 m shadow distance, no
shadowed pixel is left (`probe_stream_b_yard_70m.png`), which is the camera-distance shadow loss that
defect D2 relies on.

**Question 2, not answered by this run.** The core-footprint columns (`footprint_px`,
`shadowed_footprint_px`, `presence`, `measurable`) are wrong: the spike read the caster's `Collider.bounds`
before the physics scene synced, so both casters got the same stale box and the projected footprint missed
the shadow (presence 0 everywhere). It is fixed to use the caster's transform; the re-run is
`../s-probe-w0-r2/`. The `shadowed_support_px` column is independent of that bug and stands.
