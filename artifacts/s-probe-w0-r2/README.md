# Spike S-PROBE, second run (S3-B30 W0 half), 2026-10-15

Run on the Linux worker (23:06 to 23:07 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `8f4f0db` on `ws-b/s-probe` (the footprint fix of the first run), using
`scripts/unity_v2_method.py` with the single method `SceneLab.V2.Editor.Probe.SProbeSpike.Run`
(Unity 6000.3.25f1, Vulkan, RTX 3060). Unlike the first run it did not regenerate the probe renderer: the
generated assets are already committed in `UnityProjectV2/Assets/SceneLabV2/Probe/`, so `summary.json`
reports `"collected": []` on purpose. The first run named them with `--collect`; this one had nothing to
collect and the job passed no `--collect`.

**Question 1 stays answered: yes.** `casters_render_under_empty_filter` is `true`, and
`shadowed_support_px` matches the shadow in every near row (`probe_stream_b_doorway_2m.png`).

**Question 2 is still not answered, and the cause is a second spike bug.** `footprint_px` is now above zero
(the stale-`Collider.bounds` bug is gone), but `shadowed_footprint_px` is 0 and `presence` is 0.0 in all 34
rows, although `shadowed_support_px` shows the shadow is there (5,530 px at 2.5 m, stream A). Projecting
the core footprint with a plain pinhole model of the render (`probe_stream_a_chase_2.5m.png`) puts it
inside the shadow, with 3,685 px; the spike logged 5,606 px, 1.52 times as many, at pixels that are not the
shadow's. The spike located the footprint with `Camera.WorldToScreenPoint`, which uses the camera's own
pixel rect, and a camera rendering through a `SingleCameraRequest` does not take that rect from the render
target. The fix (projection by hand with the target's size, `5e48654`) and its run are in
`../s-probe-w0-r3/`. Until then the footprint columns of this run, and the 200-pixel measurability cut-off
read from them, are not valid; `support_px` and `shadowed_support_px` are.
