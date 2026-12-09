# Spike S-PROBE, third run (S3-B30 W0 half), 2026-10-16: both questions answered

Run on the Linux worker (00:43 to 00:45 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `5e48654` on `ws-b/s-probe`, using `scripts/unity_v2_method.py` with the method
`SceneLab.V2.Editor.Probe.SProbeSpike.Run` (Unity 6000.3.25f1, Vulkan, RTX 3060). It differs from the second
run (`../s-probe-w0-r2/`) only in how the spike places the core footprint on the image: by the render
target's own projection instead of `Camera.WorldToScreenPoint` (see the README there). As before,
`"collected": []` is by design: the probe renderer's assets are already committed, and the spike only
renders.

**Question 1: yes.** Shadow casters render into the main light's shadow map with the probe renderer's
opaque filter at Nothing (`casters_render_under_empty_filter: true`), so the ShadowProbe route works and the
on/off pair of cut BC6 is not needed on this evidence.

**Question 2: the core footprint is measurable to a distance that depends on the caster and the rig.**
The core footprint is the caster's shadow on the floor (the box projected along the light, shrunk by 30%);
every footprint pixel the probe sees is shadowed (`presence` = 1.0 wherever a footprint pixel exists),
and the measurability floor is 200 pixels. Largest tested distance at which the footprint stays at or
above the floor (pixels at the largest measurable and the first unmeasurable distance in brackets):

| Caster | Stream A, chase (640 x 360, 1.8 m) | Doorway, stream B indoors (1280 x 720, 1.6 m) | Yard, stream B outdoors (1280 x 720, 6 m, FOV 40) |
|---|---|---|---|
| Box 0.5 x 1.0 x 0.5 m | at least 5 m (677 px; no larger distance tested) | at least 12 m (209 px) | 25 m (208 px; 78 px at 35 m) |
| Robot 0.42 x 0.25 x 0.51 m (Jackal size) | 3.5 m (336 px; 131 px at 5 m) | 5 m (504 px; 126 px at 8 m) | 12 m (277 px; 105 px at 18 m) |

So a Jackal-sized shadow is measurable to 3.5 m from the chase camera, 5 m from the doorway camera and 12 m
from the yard camera: the shadow-loss defects must be placed inside these ranges, and a robot driving away
from a fixed camera leaves them first (design values, to be fixed with the capture profile). The yard rig
looks at the floor at a grazing angle: by a pinhole estimate (not measured) the footprint is about one pixel row
tall at 45 m and less beyond, a limit of the rig that comes on top of the shadow's own loss.

**Camera-distance shadow loss (D2) is real.** With the template's shadow distance of 50 m (4 cascades), the
shadowed support pixels of the 1 m box fall from 105 at 35 m to 69 at 45 m and to 0 at 55 m and 70 m, where
the 1/d^2 trend would still give about 46 pixels; the shadow fade (G) reaches 0.14 at 45 m
(`probe_stream_b_yard_70m.png` shows none). The cascade (B) is 0 at 5 m, 1 from 8 m and 2 from 25 m.

Files: `s_probe.json` (all 34 rows), `summary.json`, and four probe images: the box's shadow as R' = lerp(R, 1, G)
from the chase camera at 2.5 m, the doorway camera at 2 m, and the yard camera at 5 m and 70 m.
